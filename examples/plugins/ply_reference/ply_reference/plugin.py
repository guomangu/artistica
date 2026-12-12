"""Bounded ASCII PLY ↔ Wavefront OBJ triangle-mesh adapter.

This optional plugin implements a narrow, local geometry profile using only
Python's standard library. It does not import another example plugin, infer
units, or render meshes.
"""

from __future__ import annotations

import io
import math
import re
import struct
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_PLY_TO_OBJ = "scene3d.convert.ascii-ply-to-wavefront-obj"
OP_OBJ_TO_PLY = "scene3d.convert.wavefront-obj-to-ascii-ply"

_MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
_MAX_LINE_BYTES = 65_536
_MAX_PHYSICAL_LINES = 100_000
_MIN_VERTICES = 3
_MAX_VERTICES = 10_000
_MIN_TRIANGLES = 1
_MAX_TRIANGLES = 10_000
_MAX_COORDINATE_ABS = 1_000_000.0
_READ_CHUNK_BYTES = 64 * 1024
_OUTPUT_CHUNK_BYTES = 64 * 1024
_NUMBER_TOKEN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
_UNSIGNED_INTEGER = re.compile(r"[0-9]+\Z")
_PLY_VERTEX_ELEMENT = re.compile(r"element vertex ([0-9]+)\Z")
_PLY_FACE_ELEMENT = re.compile(r"element face ([0-9]+)\Z")
_PLY_VERTEX_PROPERTY = re.compile(r"property (float|float32|double|float64) ([xyz])\Z")
_PLY_COMMENT = re.compile(r"comment(?: ([\x20-\x7e]*))?\Z")


class PlyAdapterError(ValueError):
    """An artifact is malformed or outside the declared PLY/OBJ profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the opt-in handlers without probing or loading dependencies."""

    return {
        OP_PLY_TO_OBJ: _ply_to_obj_handler,
        OP_OBJ_TO_PLY: _obj_to_ply_handler,
    }


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise PlyAdapterError("Les ports d'entrée ne correspondent pas au contrat PLY/OBJ.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise PlyAdapterError("Cette opération exige exactement un artefact source.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise PlyAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _read_bounded(reader: AdapterInput) -> bytes:
    data = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_ARTIFACT_BYTES + 1 - len(data))
        if request <= 0:
            raise PlyAdapterError("L'artefact source dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise PlyAdapterError("La lecture de l'artefact source a échoué.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise PlyAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > _MAX_ARTIFACT_BYTES:
            raise PlyAdapterError("L'artefact source dépasse la limite de 8 Mio.")
        data.extend(chunk)


def _decimal_is_nonzero(token: str) -> bool:
    significand = token.split("e", 1)[0].split("E", 1)[0]
    return any(character in "123456789" for character in significand)


def _parse_decimal64(token: str, label: str, *, reject_underflow: bool) -> float:
    if _NUMBER_TOKEN.fullmatch(token) is None:
        raise PlyAdapterError(f"{label} doit être un token décimal complet.")
    try:
        value = float(token)
    except (OverflowError, ValueError) as exc:
        raise PlyAdapterError(f"{label} dépasse la plage binary64.") from exc
    if not math.isfinite(value):
        raise PlyAdapterError(f"{label} doit être fini.")
    if reject_underflow and value == 0.0 and _decimal_is_nonzero(token):
        raise PlyAdapterError(f"{label} sous-déborde vers zéro.")
    if abs(value) > _MAX_COORDINATE_ABS:
        raise PlyAdapterError(f"{label} dépasse ±1 000 000.")
    return value


def _parse_ply_coordinate(token: str, scalar_type: str, label: str) -> float:
    value = _parse_decimal64(token, label, reject_underflow=True)
    if scalar_type in {"float", "float32"}:
        try:
            value = struct.unpack("<f", struct.pack("<f", value))[0]
        except (OverflowError, struct.error) as exc:
            raise PlyAdapterError(f"{label} dépasse la plage float32.") from exc
        if not math.isfinite(value) or abs(value) > _MAX_COORDINATE_ABS:
            raise PlyAdapterError(f"{label} dépasse la plage float32 ou ±1 000 000.")
        if value == 0.0 and _decimal_is_nonzero(token):
            raise PlyAdapterError(f"{label} sous-déborde vers zéro en float32.")
    return value


def _parse_bounded_integer(token: str, maximum: int, label: str) -> int:
    if _UNSIGNED_INTEGER.fullmatch(token) is None:
        raise PlyAdapterError(f"{label} doit être un entier décimal non signé.")
    significant = token.lstrip("0")
    if not significant:
        return 0
    if len(significant) > len(str(maximum)):
        raise PlyAdapterError(f"{label} dépasse la limite déclarée.")
    value = int(significant)
    if value > maximum:
        raise PlyAdapterError(f"{label} dépasse la limite déclarée.")
    return value


def _decode_text_lines(raw: bytes, label: str) -> list[str]:
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise PlyAdapterError(f"{label} dépasse 8 Mio.")
    try:
        text = raw.decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise PlyAdapterError(f"{label} doit être ASCII strict.") from exc
    normalized = text.replace("\r\n", "\n")
    if "\r" in normalized:
        raise PlyAdapterError(f"{label}: seules les fins de ligne LF/CRLF sont admises.")
    lines = normalized.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) > _MAX_PHYSICAL_LINES:
        raise PlyAdapterError(f"{label} dépasse 100 000 lignes physiques.")
    for line_number, line in enumerate(lines, start=1):
        if len(line.encode("ascii")) > _MAX_LINE_BYTES:
            raise PlyAdapterError(f"{label}: la ligne {line_number} dépasse 65 536 octets.")
        if any((ord(char) < 32 and char != "\t") or ord(char) == 127 for char in line):
            raise PlyAdapterError(f"{label}: un caractère de contrôle est refusé ligne {line_number}.")
    return lines


def _header_integer(match: re.Match[str] | None, label: str, minimum: int, maximum: int) -> int:
    if match is None:
        raise PlyAdapterError(f"L'en-tête PLY attend {label} dans sa position canonique.")
    value = _parse_bounded_integer(match.group(1), maximum, label)
    if value < minimum:
        raise PlyAdapterError(f"{label} est inférieur au minimum du profil.")
    return value


def _parse_ply(raw: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    lines = _decode_text_lines(raw, "Le fichier PLY")
    if len(lines) < 13 or lines[0] != "ply" or lines[1] != "format ascii 1.0":
        raise PlyAdapterError("Le PLY doit commencer par `ply` puis `format ascii 1.0`.")

    cursor = 2
    while cursor < len(lines) and lines[cursor].startswith("comment"):
        if _PLY_COMMENT.fullmatch(lines[cursor]) is None:
            raise PlyAdapterError("Une ligne comment PLY doit être ASCII imprimable et bornée.")
        cursor += 1

    if cursor >= len(lines):
        raise PlyAdapterError("L'élément vertex manque dans l'en-tête PLY.")
    vertex_match = _PLY_VERTEX_ELEMENT.fullmatch(lines[cursor])
    vertex_count = _header_integer(vertex_match, "vertex count", _MIN_VERTICES, _MAX_VERTICES)
    cursor += 1

    scalar_types: list[str] = []
    for expected_name in ("x", "y", "z"):
        if cursor >= len(lines):
            raise PlyAdapterError("Les propriétés XYZ manquent dans l'en-tête PLY.")
        prop_match = _PLY_VERTEX_PROPERTY.fullmatch(lines[cursor])
        if prop_match is None or prop_match.group(2) != expected_name:
            raise PlyAdapterError("Les seules propriétés vertex admises sont X, Y, Z dans cet ordre.")
        scalar_types.append(prop_match.group(1))
        cursor += 1

    if cursor >= len(lines):
        raise PlyAdapterError("L'élément face manque dans l'en-tête PLY.")
    face_match = _PLY_FACE_ELEMENT.fullmatch(lines[cursor])
    face_count = _header_integer(face_match, "face count", _MIN_TRIANGLES, _MAX_TRIANGLES)
    cursor += 1

    if cursor >= len(lines) or lines[cursor] != "property list uchar int vertex_indices":
        raise PlyAdapterError("La seule propriété face admise est list uchar int vertex_indices.")
    cursor += 1
    if cursor >= len(lines) or lines[cursor] != "end_header":
        raise PlyAdapterError("L'en-tête PLY doit se terminer par `end_header`.")
    cursor += 1

    expected_line_count = cursor + vertex_count + face_count
    if len(lines) != expected_line_count:
        raise PlyAdapterError("Le nombre de lignes de données PLY ne correspond pas aux éléments déclarés.")

    vertices: list[tuple[float, float, float]] = []
    for vertex_index in range(vertex_count):
        line = lines[cursor + vertex_index]
        tokens = line.strip(" \t").split()
        if len(tokens) != 3:
            raise PlyAdapterError(f"Le sommet PLY {vertex_index} doit avoir exactement X/Y/Z.")
        vertices.append(
            tuple(
                _parse_ply_coordinate(token, scalar_types[axis], f"vertex[{vertex_index}].{'xyz'[axis]}")
                for axis, token in enumerate(tokens)
            )  # type: ignore[arg-type]
        )

    face_offset = cursor + vertex_count
    faces: list[tuple[int, int, int]] = []
    for face_index in range(face_count):
        line = lines[face_offset + face_index]
        tokens = line.strip(" \t").split()
        if len(tokens) != 4 or _parse_bounded_integer(tokens[0], 255, "face list count") != 3:
            raise PlyAdapterError(f"La face PLY {face_index} doit être un triangle `3 i j k`.")
        indices = tuple(
            _parse_bounded_integer(token, vertex_count - 1, f"face[{face_index}].index")
            for token in tokens[1:]
        )
        faces.append(indices)  # type: ignore[arg-type]

    return vertices, faces


def _parse_obj(raw: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise PlyAdapterError("Le fichier OBJ dépasse 8 Mio.")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise PlyAdapterError("Le fichier OBJ doit être UTF-8 valide.") from exc
    if "\ufeff" in text:
        raise PlyAdapterError("Les marques BOM UTF-8 sont refusées dans le profil OBJ.")
    normalized = text.replace("\r\n", "\n")
    if "\r" in normalized:
        raise PlyAdapterError("Le fichier OBJ doit employer LF ou CRLF, sans CR isolé.")

    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for line_number, raw_line in enumerate(io.StringIO(normalized), start=1):
        if line_number > _MAX_PHYSICAL_LINES:
            raise PlyAdapterError("Le fichier OBJ dépasse 100 000 lignes physiques.")
        line = raw_line[:-1] if raw_line.endswith("\n") else raw_line
        try:
            line_length = len(line.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise PlyAdapterError("Une ligne OBJ contient un caractère Unicode invalide.") from exc
        if line_length > _MAX_LINE_BYTES:
            raise PlyAdapterError(f"La ligne OBJ {line_number} dépasse 65 536 octets.")
        stripped = line.strip(" \t")
        if not stripped or stripped.startswith("#"):
            continue
        if any((ord(char) < 32 and char != "\t") or ord(char) == 127 for char in line):
            raise PlyAdapterError(f"Un caractère de contrôle OBJ est refusé ligne {line_number}.")
        if line.rstrip(" \t").endswith("\\"):
            raise PlyAdapterError(f"La continuation de ligne OBJ est refusée (ligne {line_number}).")
        if not stripped.isascii():
            raise PlyAdapterError(f"Les directives géométriques OBJ doivent être ASCII (ligne {line_number}).")
        tokens = stripped.split()
        if not tokens:
            raise PlyAdapterError(f"Une ligne OBJ non vide ne contient pas de directive (ligne {line_number}).")
        if tokens[0] == "v":
            if len(tokens) != 4:
                raise PlyAdapterError(f"Une ligne v exige exactement trois coordonnées (ligne {line_number}).")
            if len(vertices) >= _MAX_VERTICES:
                raise PlyAdapterError("Le fichier OBJ dépasse 10 000 sommets.")
            point = tuple(
                _parse_decimal64(token, f"OBJ v[{line_number}].{'xyz'[axis]}", reject_underflow=False)
                for axis, token in enumerate(tokens[1:])
            )
            vertices.append(point)  # type: ignore[arg-type]
            continue
        if tokens[0] == "f":
            if len(tokens) != 4:
                raise PlyAdapterError(f"Une ligne f exige exactement trois indices (ligne {line_number}).")
            if len(faces) >= _MAX_TRIANGLES:
                raise PlyAdapterError("Le fichier OBJ dépasse 10 000 triangles.")
            indices: list[int] = []
            for token in tokens[1:]:
                if not token.isascii() or not token.isdigit():
                    raise PlyAdapterError("Les indices OBJ doivent être positifs et sans slash.")
                significant = token.lstrip("0")
                if not significant or len(significant) > 5:
                    raise PlyAdapterError("Un indice OBJ est nul ou hors limites.")
                one_based = int(significant)
                if not 1 <= one_based <= len(vertices):
                    raise PlyAdapterError("Un indice OBJ doit référencer un sommet déjà défini.")
                indices.append(one_based - 1)
            faces.append((indices[0], indices[1], indices[2]))
            continue
        raise PlyAdapterError(f"La directive OBJ hors profil est refusée (ligne {line_number}).")

    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise PlyAdapterError("Le maillage OBJ doit contenir 3 à 10 000 sommets.")
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise PlyAdapterError("Le maillage OBJ doit contenir 1 à 10 000 triangles.")
    return vertices, faces


def _format_number(value: float) -> str:
    return repr(value)


def _encode_lines(lines: list[str], label: str) -> bytes:
    if len(lines) > _MAX_PHYSICAL_LINES:
        raise PlyAdapterError(f"{label} dépasse 100 000 lignes physiques.")
    for line_number, line in enumerate(lines, start=1):
        try:
            line_bytes = line.encode("ascii")
        except UnicodeEncodeError as exc:
            raise PlyAdapterError(f"{label}: ligne {line_number} hors ASCII.") from exc
        if len(line_bytes) > _MAX_LINE_BYTES:
            raise PlyAdapterError(f"{label}: ligne {line_number} dépasse 65 536 octets.")
    try:
        encoded = ("\n".join(lines) + "\n").encode("ascii")
    except UnicodeEncodeError as exc:
        raise PlyAdapterError(f"{label} ne peut pas être encodé en ASCII.") from exc
    if len(encoded) > _MAX_ARTIFACT_BYTES:
        raise PlyAdapterError(f"{label} dépasse 8 Mio.")
    return encoded


def _ply_to_obj(vertices: list[tuple[float, float, float]], faces: list[tuple[int, int, int]]) -> bytes:
    lines: list[str] = []
    for x, y, z in vertices:
        lines.append(f"v {_format_number(x)} {_format_number(y)} {_format_number(z)}")
    for a, b, c in faces:
        lines.append(f"f {a + 1} {b + 1} {c + 1}")
    return _encode_lines(lines, "Le fichier OBJ généré")


def _obj_to_ply(vertices: list[tuple[float, float, float]], faces: list[tuple[int, int, int]]) -> bytes:
    lines = [
        "ply",
        "format ascii 1.0",
        f"element vertex {len(vertices)}",
        "property double x",
        "property double y",
        "property double z",
        f"element face {len(faces)}",
        "property list uchar int vertex_indices",
        "end_header",
    ]
    lines.extend(f"{_format_number(x)} {_format_number(y)} {_format_number(z)}" for x, y, z in vertices)
    lines.extend(f"3 {a} {b} {c}" for a, b, c in faces)
    return _encode_lines(lines, "Le fichier PLY généré")


def _output_chunks(raw: bytes) -> Iterator[bytes]:
    for offset in range(0, len(raw), _OUTPUT_CHUNK_BYTES):
        yield raw[offset : offset + _OUTPUT_CHUNK_BYTES]


def _ply_to_obj_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    _context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    if not isinstance(parameters, Mapping) or parameters:
        raise PlyAdapterError("Cette opération n'accepte aucun paramètre libre.")
    raw = _read_bounded(_one_reader(inputs, "ply"))
    vertices, faces = _parse_ply(raw)
    output = _ply_to_obj(vertices, faces)
    return {"obj": _output_chunks(output)}


def _obj_to_ply_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    _context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    if not isinstance(parameters, Mapping) or parameters:
        raise PlyAdapterError("Cette opération n'accepte aucun paramètre libre.")
    raw = _read_bounded(_one_reader(inputs, "obj"))
    vertices, faces = _parse_obj(raw)
    output = _obj_to_ply(vertices, faces)
    return {"ply": _output_chunks(output)}
