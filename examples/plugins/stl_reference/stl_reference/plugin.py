"""Strict ASCII/binary STL ↔ embedded triangle-mesh glTF adapter.

This reference implementation uses only Python's standard library. It accepts
one narrow binary STL profile, one narrow ASCII STL profile, and the project's
strict embedded glTF mesh profile; it does not render, repair, scale, or infer
printable geometry.
"""

from __future__ import annotations

import base64
import binascii
import json
import math
import re
import struct
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_STL_TO_GLTF = "scene3d.synthesize.binary-stl-to-gltf"
OP_GLTF_TO_STL = "scene3d.analyze.embedded-gltf-to-binary-stl"
OP_ASCII_STL_TO_GLTF = "scene3d.synthesize.ascii-stl-to-gltf"
OP_GLTF_TO_ASCII_STL = "scene3d.analyze.embedded-gltf-to-ascii-stl"

_GLTF_VERSION = "2.0"
_STL_HEADER_BYTES = 80
_STL_RECORD_BYTES = 50
_STL_FIXED_BYTES = 84
_MIN_TRIANGLES = 1
_MAX_TRIANGLES = 10_000
_MIN_VERTICES = 3
_MAX_VERTICES = 10_000
_MAX_STL_BYTES = _STL_FIXED_BYTES + _STL_RECORD_BYTES * _MAX_TRIANGLES
_MAX_ASCII_STL_BYTES = 8 * 1024 * 1024
_MAX_ASCII_LINES = 100_000
_MAX_ASCII_LINE_BYTES = 64 * 1024
_MAX_ASCII_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_GLTF_BYTES = 8 * 1024 * 1024
_MAX_BUFFER_BYTES = 4 * 1024 * 1024
_MAX_COORDINATE_ABS = 1_000_000.0
_READ_CHUNK_BYTES = 64 * 1024
_DATA_URI_PREFIX = "data:application/octet-stream;base64,"

_POSITION_COMPONENT_TYPE = 5126
_INDEX_COMPONENT_TYPE = 5123
_ARRAY_BUFFER_TARGET = 34962
_ELEMENT_ARRAY_BUFFER_TARGET = 34963
_TRIANGLES_MODE = 4
_CANONICAL_HEADER = b"OWOW binary STL v1"
_ASCII_NUMBER = re.compile(r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?\Z")
_ASCII_NAME = re.compile(r"(solid|endsolid)(?:[ \t]+(.*))?\Z")


class BinarySTLAdapterError(ValueError):
    """An artifact does not satisfy the declared binary STL/glTF profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the opt-in handler map without inspecting inputs or dependencies."""

    return {
        OP_STL_TO_GLTF: _binary_stl_to_gltf_handler,
        OP_GLTF_TO_STL: _gltf_to_binary_stl_handler,
        OP_ASCII_STL_TO_GLTF: _ascii_stl_to_gltf_handler,
        OP_GLTF_TO_ASCII_STL: _gltf_to_ascii_stl_handler,
    }


def _one_input(
    inputs: Mapping[str, Sequence[AdapterInput]], port_id: str
) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise BinarySTLAdapterError("Les ports d'entrée ne correspondent pas au contrat STL/glTF.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise BinarySTLAdapterError("Cette opération exige exactement un artefact d'entrée.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise BinarySTLAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _read_limited(reader: AdapterInput, maximum: int, label: str) -> bytes:
    """Read a forward-only artifact with one extra byte to detect over-limit data."""

    collected = bytearray()
    while True:
        amount = min(_READ_CHUNK_BYTES, maximum + 1 - len(collected))
        if amount <= 0:
            raise BinarySTLAdapterError(f"{label} dépasse le plafond déclaré.")
        try:
            block = reader.read(amount)
        except Exception as exc:
            raise BinarySTLAdapterError(f"La lecture de {label} a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > amount:
            raise BinarySTLAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not block:
            return bytes(collected)
        if len(collected) + len(block) > maximum:
            raise BinarySTLAdapterError(f"{label} dépasse le plafond déclaré.")
        collected.extend(block)


def _chunks(data: bytes) -> Iterable[bytes]:
    for offset in range(0, len(data), _READ_CHUNK_BYTES):
        yield data[offset : offset + _READ_CHUNK_BYTES]


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise BinarySTLAdapterError("Cette opération n'accepte aucun paramètre libre ou chemin externe.")


def _parse_binary_stl(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if len(data) < _STL_FIXED_BYTES:
        raise BinarySTLAdapterError("Le fichier ne contient pas l'en-tête et le compteur STL binaire complets.")

    header = data[:_STL_HEADER_BYTES]
    upper_header = header.upper()
    if b"COLOR=" in upper_header or b"MATERIAL=" in upper_header:
        raise BinarySTLAdapterError("Les conventions de couleur ou matériau dans l'en-tête STL sont hors profil.")

    triangle_count = struct.unpack_from("<I", data, _STL_HEADER_BYTES)[0]
    if not _MIN_TRIANGLES <= triangle_count <= _MAX_TRIANGLES:
        raise BinarySTLAdapterError("Le compteur STL doit déclarer de 1 à 10 000 triangles.")
    expected_size = _STL_FIXED_BYTES + _STL_RECORD_BYTES * triangle_count
    if len(data) != expected_size:
        if len(data) < expected_size:
            raise BinarySTLAdapterError("Le fichier STL binaire est tronqué par rapport au compteur déclaré.")
        raise BinarySTLAdapterError("Le fichier STL contient des octets au-delà des facettes déclarées.")

    vertices: list[tuple[float, float, float]] = []
    indices_by_bits: dict[bytes, int] = {}
    faces: list[tuple[int, int, int]] = []
    for face_index in range(triangle_count):
        record_offset = _STL_FIXED_BYTES + face_index * _STL_RECORD_BYTES
        values = struct.unpack_from("<12f", data, record_offset)
        if any(not math.isfinite(value) for value in values):
            raise BinarySTLAdapterError("Une normale ou coordonnée STL n'est pas finie.")
        if struct.unpack_from("<H", data, record_offset + 48)[0] != 0:
            raise BinarySTLAdapterError("Les attribute byte counts STL non nuls sont hors profil.")

        face_indices: list[int] = []
        for corner in range(3):
            byte_start = record_offset + 12 + corner * 12
            bits = data[byte_start : byte_start + 12]
            point = struct.unpack_from("<fff", data, byte_start)
            if any(abs(component) > _MAX_COORDINATE_ABS for component in point):
                raise BinarySTLAdapterError("Une coordonnée STL dépasse la limite absolue de 1 000 000.")

            existing = indices_by_bits.get(bits)
            if existing is None:
                if len(vertices) >= _MAX_VERTICES:
                    raise BinarySTLAdapterError("Le maillage contient plus de 10 000 sommets distincts.")
                existing = len(vertices)
                indices_by_bits[bits] = existing
                vertices.append(point)
            face_indices.append(existing)
        faces.append((face_indices[0], face_indices[1], face_indices[2]))

    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise BinarySTLAdapterError("Le profil glTF exige de 3 à 10 000 sommets distincts.")
    return vertices, faces


def _ascii_physical_lines(data: bytes) -> list[str]:
    if not data or len(data) > _MAX_ASCII_STL_BYTES:
        raise BinarySTLAdapterError("Le STL ASCII doit contenir de 1 à 8 Mio.")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError as exc:
        raise BinarySTLAdapterError("Le STL ASCII doit être du texte 7-bit sans BOM.") from exc

    for offset, character in enumerate(text):
        if character == "\r" and (offset + 1 >= len(text) or text[offset + 1] != "\n"):
            raise BinarySTLAdapterError("Seuls les fins de ligne LF et CRLF sont acceptés.")

    raw_lines = text.split("\n")
    if text.endswith("\n"):
        raw_lines.pop()
    if len(raw_lines) > _MAX_ASCII_LINES:
        raise BinarySTLAdapterError("Le STL ASCII dépasse 100 000 lignes physiques.")

    lines: list[str] = []
    for line_number, raw_line in enumerate(raw_lines, start=1):
        line = raw_line[:-1] if raw_line.endswith("\r") else raw_line
        if len(line) > _MAX_ASCII_LINE_BYTES:
            raise BinarySTLAdapterError(f"La ligne {line_number} du STL ASCII dépasse 64 Kio.")
        lines.append(line)
    return lines


def _ascii_nonblank_lines(data: bytes) -> list[tuple[int, str]]:
    return [
        (line_number, line.strip(" \t"))
        for line_number, line in enumerate(_ascii_physical_lines(data), start=1)
        if line.strip(" \t")
    ]


def _parse_ascii_solid_name(line: str, expected_keyword: str, line_number: int) -> str | None:
    match = _ASCII_NAME.fullmatch(line)
    if match is None or match.group(1) != expected_keyword:
        raise BinarySTLAdapterError(
            f"La ligne {line_number} doit être {expected_keyword} avec un nom optionnel."
        )
    name = match.group(2)
    if name is None:
        return None
    name = name.strip(" \t")
    if not name:
        return None
    if any(not (0x20 <= ord(character) <= 0x7E) for character in name):
        raise BinarySTLAdapterError(f"Le nom à la ligne {line_number} doit être ASCII imprimable.")
    return name


def _ascii_tokens(line: str) -> list[str]:
    return re.split(r"[ \t]+", line.strip(" \t"))


def _parse_ascii_number(token: str, label: str) -> float:
    if _ASCII_NUMBER.fullmatch(token) is None:
        raise BinarySTLAdapterError(f"{label} n'est pas un nombre décimal du profil ASCII STL.")
    try:
        value = float(token)
    except (OverflowError, ValueError) as exc:
        raise BinarySTLAdapterError(f"{label} n'est pas un nombre décimal valide.") from exc
    if not math.isfinite(value):
        raise BinarySTLAdapterError(f"{label} doit être fini.")
    return value


def _quantize_ascii_vertex(tokens: Sequence[str], line_number: int) -> tuple[tuple[float, float, float], bytes]:
    if len(tokens) != 4 or tokens[0] != "vertex":
        raise BinarySTLAdapterError(f"La ligne {line_number} doit contenir exactement un vertex et trois nombres.")
    coordinates = tuple(
        _parse_ascii_number(token, f"La coordonnée à la ligne {line_number}")
        for token in tokens[1:]
    )
    if any(abs(component) > _MAX_COORDINATE_ABS for component in coordinates):
        raise BinarySTLAdapterError("Une coordonnée STL ASCII dépasse la limite absolue de 1 000 000.")
    try:
        bits = struct.pack("<fff", *coordinates)
    except (OverflowError, struct.error) as exc:
        raise BinarySTLAdapterError("Une coordonnée ne peut pas être quantifiée en float32.") from exc
    point = struct.unpack("<fff", bits)
    if any(not math.isfinite(component) or abs(component) > _MAX_COORDINATE_ABS for component in point):
        raise BinarySTLAdapterError("Une coordonnée float32 est non finie ou dépasse la limite du profil.")
    return point, bits


def _parse_ascii_stl(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    lines = _ascii_nonblank_lines(data)
    if not lines:
        raise BinarySTLAdapterError("Le STL ASCII est vide ou ne contient que des lignes blanches.")

    cursor = 0
    first_line_number, first_line = lines[cursor]
    solid_name = _parse_ascii_solid_name(first_line, "solid", first_line_number)
    cursor += 1

    vertices: list[tuple[float, float, float]] = []
    vertex_ids: dict[bytes, int] = {}
    faces: list[tuple[int, int, int]] = []
    ended = False

    while cursor < len(lines):
        line_number, line = lines[cursor]
        tokens = _ascii_tokens(line)
        if tokens[0] == "endsolid":
            end_name = _parse_ascii_solid_name(line, "endsolid", line_number)
            if end_name is not None and end_name != solid_name:
                raise BinarySTLAdapterError("Un nom endsolid fourni doit correspondre au nom solid.")
            cursor += 1
            ended = True
            if cursor != len(lines):
                raise BinarySTLAdapterError("Aucune donnée n'est permise après endsolid.")
            break

        if len(tokens) != 5 or tokens[0] != "facet" or tokens[1] != "normal":
            raise BinarySTLAdapterError(f"La ligne {line_number} doit être `facet normal` suivi de trois nombres.")
        normal = tuple(
            _parse_ascii_number(token, f"La normale à la ligne {line_number}")
            for token in tokens[2:]
        )
        if any(not math.isfinite(component) for component in normal):
            raise BinarySTLAdapterError(f"La normale de la ligne {line_number} doit être finie.")
        cursor += 1

        if cursor >= len(lines) or _ascii_tokens(lines[cursor][1]) != ["outer", "loop"]:
            raise BinarySTLAdapterError("Chaque facette doit commencer son unique boucle avec `outer loop`.")
        cursor += 1

        face_indices: list[int] = []
        for _ in range(3):
            if cursor >= len(lines):
                raise BinarySTLAdapterError("Une facette STL ASCII doit contenir exactement trois sommets.")
            vertex_line_number, vertex_line = lines[cursor]
            point, bits = _quantize_ascii_vertex(_ascii_tokens(vertex_line), vertex_line_number)
            vertex_id = vertex_ids.get(bits)
            if vertex_id is None:
                if len(vertices) >= _MAX_VERTICES:
                    raise BinarySTLAdapterError("Le maillage contient plus de 10 000 sommets float32 distincts.")
                vertex_id = len(vertices)
                vertex_ids[bits] = vertex_id
                vertices.append(point)
            face_indices.append(vertex_id)
            cursor += 1

        if cursor >= len(lines) or _ascii_tokens(lines[cursor][1]) != ["endloop"]:
            raise BinarySTLAdapterError("Chaque facette doit se terminer par `endloop` après trois sommets.")
        cursor += 1
        if cursor >= len(lines) or _ascii_tokens(lines[cursor][1]) != ["endfacet"]:
            raise BinarySTLAdapterError("Chaque facette doit se terminer par `endfacet`.")
        cursor += 1

        faces.append((face_indices[0], face_indices[1], face_indices[2]))
        if len(faces) > _MAX_TRIANGLES:
            raise BinarySTLAdapterError("Le STL ASCII dépasse 10 000 facettes.")

    if not ended:
        raise BinarySTLAdapterError("Le STL ASCII doit terminer par un `endsolid` correspondant.")
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise BinarySTLAdapterError("Le STL ASCII doit contenir de 1 à 10 000 facettes.")
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise BinarySTLAdapterError("Le profil glTF exige de 3 à 10 000 sommets float32 distincts.")
    return vertices, faces


def _make_gltf(
    vertices: Sequence[tuple[float, float, float]],
    faces: Sequence[tuple[int, int, int]],
    generator: str = "OWOW binary STL adapter 0.1.0",
) -> bytes:
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise BinarySTLAdapterError("Le maillage exige de 3 à 10 000 sommets.")
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise BinarySTLAdapterError("Le maillage exige de 1 à 10 000 triangles.")

    position_data = bytearray()
    for point in vertices:
        if len(point) != 3 or any(not math.isfinite(value) or abs(value) > _MAX_COORDINATE_ABS for value in point):
            raise BinarySTLAdapterError("Une position ne respecte pas le profil float32 borné.")
        try:
            position_data.extend(struct.pack("<fff", *point))
        except (OverflowError, struct.error) as exc:
            raise BinarySTLAdapterError("Une position ne peut pas être encodée en float32.") from exc

    index_data = bytearray()
    for face in faces:
        if len(face) != 3 or any(
            not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(vertices)
            for index in face
        ):
            raise BinarySTLAdapterError("Une face référence un sommet absent.")
        try:
            index_data.extend(struct.pack("<HHH", *face))
        except struct.error as exc:
            raise BinarySTLAdapterError("Un indice ne peut pas être encodé en uint16.") from exc

    binary = bytes(position_data + index_data)
    if not binary or len(binary) > _MAX_BUFFER_BYTES:
        raise BinarySTLAdapterError("Le buffer glTF embedded dépasse 4 Mio ou est vide.")
    bounds_min = [min(point[axis] for point in vertices) for axis in range(3)]
    bounds_max = [max(point[axis] for point in vertices) for axis in range(3)]
    document = {
        "accessors": [
            {
                "bufferView": 0,
                "componentType": _POSITION_COMPONENT_TYPE,
                "count": len(vertices),
                "type": "VEC3",
                "min": bounds_min,
                "max": bounds_max,
            },
            {
                "bufferView": 1,
                "componentType": _INDEX_COMPONENT_TYPE,
                "count": len(faces) * 3,
                "type": "SCALAR",
            },
        ],
        "asset": {"version": _GLTF_VERSION, "generator": generator},
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(position_data),
                "target": _ARRAY_BUFFER_TARGET,
            },
            {
                "buffer": 0,
                "byteOffset": len(position_data),
                "byteLength": len(index_data),
                "target": _ELEMENT_ARRAY_BUFFER_TARGET,
            },
        ],
        "buffers": [
            {
                "uri": _DATA_URI_PREFIX + base64.b64encode(binary).decode("ascii"),
                "byteLength": len(binary),
            }
        ],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": 0},
                        "indices": 1,
                        "mode": _TRIANGLES_MODE,
                    }
                ]
            }
        ],
        "nodes": [{"mesh": 0}],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
    }
    try:
        encoded = json.dumps(
            document,
            ensure_ascii=True,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (ValueError, UnicodeEncodeError) as exc:
        raise BinarySTLAdapterError("Le profil glTF ne peut pas être sérialisé en JSON UTF-8.") from exc
    if len(encoded) > _MAX_GLTF_BYTES:
        raise BinarySTLAdapterError("Le document glTF dépasse 8 Mio.")
    return encoded


def _fail_json_constant(value: str) -> None:
    raise BinarySTLAdapterError(f"La constante JSON {value} n'est pas finie.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise BinarySTLAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _load_gltf_json(data: bytes) -> Any:
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_fail_json_constant,
        )
    except BinarySTLAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise BinarySTLAdapterError("Le glTF doit être un document JSON UTF-8 pris en charge.") from exc


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise BinarySTLAdapterError(f"{label} doit être un objet JSON.")
    return value


def _require_keys(
    value: Any,
    label: str,
    required: set[str],
    optional: set[str] | None = None,
) -> dict[str, Any]:
    result = _require_object(value, label)
    allowed = required | (optional or set())
    if not required.issubset(result) or not set(result).issubset(allowed):
        raise BinarySTLAdapterError(f"{label} ne correspond pas au sous-ensemble déclaré.")
    return result


def _require_array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise BinarySTLAdapterError(f"{label} doit être une liste JSON.")
    return value


def _require_integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise BinarySTLAdapterError(f"{label} est hors limites ou n'est pas un entier.")
    return value


def _require_finite(value: Any, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise BinarySTLAdapterError(f"{label} doit être un nombre JSON fini.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise BinarySTLAdapterError(f"{label} n'est pas représentable comme nombre fini.") from exc
    if not math.isfinite(result):
        raise BinarySTLAdapterError(f"{label} n'est pas fini.")
    return result


def _decode_buffer(buffer: Mapping[str, Any]) -> bytes:
    uri = buffer.get("uri")
    if not isinstance(uri, str) or not uri.startswith(_DATA_URI_PREFIX):
        raise BinarySTLAdapterError("Seul un buffer base64 embedded data:application/octet-stream est accepté.")
    payload = uri[len(_DATA_URI_PREFIX) :]
    encoded_limit = 4 * ((_MAX_BUFFER_BYTES + 2) // 3)
    if len(payload) > encoded_limit:
        raise BinarySTLAdapterError("Le buffer base64 dépasse la limite glTF.")
    try:
        decoded = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BinarySTLAdapterError("Le buffer embedded contient du base64 invalide.") from exc
    if not decoded or len(decoded) > _MAX_BUFFER_BYTES:
        raise BinarySTLAdapterError("Le buffer embedded doit contenir de 1 à 4 Mio.")
    if base64.b64encode(decoded).decode("ascii") != payload:
        raise BinarySTLAdapterError("Le buffer embedded doit utiliser un encodage base64 canonique.")
    return decoded


def _validate_bounds(value: Any, expected: Sequence[float], label: str) -> None:
    bounds = _require_array(value, label)
    if len(bounds) != 3:
        raise BinarySTLAdapterError(f"{label} doit contenir exactement trois valeurs.")
    actual = [_require_finite(component, label) for component in bounds]
    if actual != list(expected):
        raise BinarySTLAdapterError(f"{label} ne correspond pas aux valeurs du buffer.")


def _decode_embedded_mesh(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    document = _require_keys(
        _load_gltf_json(data),
        "Le glTF",
        {"accessors", "asset", "bufferViews", "buffers", "meshes", "nodes", "scene", "scenes"},
    )

    asset = _require_keys(document["asset"], "asset", {"version"}, {"generator"})
    if asset["version"] != _GLTF_VERSION:
        raise BinarySTLAdapterError("Seul le profil glTF 2.0 est accepté.")
    if "generator" in asset and (
        not isinstance(asset["generator"], str) or len(asset["generator"]) > 256
    ):
        raise BinarySTLAdapterError("asset.generator est hors du profil.")
    if _require_integer(document["scene"], "scene", 0, 0) != 0:
        raise BinarySTLAdapterError("La scène glTF par défaut doit être la scène 0.")

    scenes = _require_array(document["scenes"], "scenes")
    nodes = _require_array(document["nodes"], "nodes")
    meshes = _require_array(document["meshes"], "meshes")
    buffers = _require_array(document["buffers"], "buffers")
    views = _require_array(document["bufferViews"], "bufferViews")
    accessors = _require_array(document["accessors"], "accessors")
    if (len(scenes), len(nodes), len(meshes), len(buffers), len(views), len(accessors)) != (1, 1, 1, 1, 2, 2):
        raise BinarySTLAdapterError("Le profil exige une scène, node, mesh, buffer, deux views et deux accessors.")

    scene = _require_keys(scenes[0], "scenes[0]", {"nodes"})
    scene_nodes = _require_array(scene["nodes"], "scenes[0].nodes")
    if len(scene_nodes) != 1 or _require_integer(scene_nodes[0], "scenes[0].nodes[0]", 0, 0) != 0:
        raise BinarySTLAdapterError("La scène doit référencer uniquement le node 0.")
    node = _require_keys(nodes[0], "nodes[0]", {"mesh"})
    if _require_integer(node["mesh"], "nodes[0].mesh", 0, 0) != 0:
        raise BinarySTLAdapterError("Le node doit référencer uniquement le mesh 0.")

    mesh = _require_keys(meshes[0], "meshes[0]", {"primitives"})
    primitives = _require_array(mesh["primitives"], "meshes[0].primitives")
    if len(primitives) != 1:
        raise BinarySTLAdapterError("Le profil exige exactement une primitive.")
    primitive = _require_keys(primitives[0], "primitive", {"attributes", "indices", "mode"})
    attributes = _require_keys(primitive["attributes"], "primitive.attributes", {"POSITION"})
    if _require_integer(attributes["POSITION"], "POSITION accessor", 0, 0) != 0:
        raise BinarySTLAdapterError("La primitive doit utiliser l'accessor POSITION 0.")
    if _require_integer(primitive["indices"], "indices accessor", 1, 1) != 1:
        raise BinarySTLAdapterError("La primitive doit utiliser l'accessor indices 1.")
    if _require_integer(primitive["mode"], "primitive.mode", _TRIANGLES_MODE, _TRIANGLES_MODE) != _TRIANGLES_MODE:
        raise BinarySTLAdapterError("Seules les primitives TRIANGLES sont prises en charge.")

    buffer = _require_keys(buffers[0], "buffers[0]", {"uri", "byteLength"})
    raw_buffer = _decode_buffer(buffer)
    declared_size = _require_integer(buffer["byteLength"], "buffers[0].byteLength", 1, _MAX_BUFFER_BYTES)
    if len(raw_buffer) != declared_size:
        raise BinarySTLAdapterError("La longueur du buffer ne correspond pas au champ byteLength.")

    position_view = _require_keys(views[0], "bufferViews[0]", {"buffer", "byteOffset", "byteLength", "target"})
    index_view = _require_keys(views[1], "bufferViews[1]", {"buffer", "byteOffset", "byteLength", "target"})
    if _require_integer(position_view["buffer"], "bufferViews[0].buffer", 0, 0) != 0:
        raise BinarySTLAdapterError("La vue POSITION doit référencer le buffer 0.")
    if _require_integer(index_view["buffer"], "bufferViews[1].buffer", 0, 0) != 0:
        raise BinarySTLAdapterError("La vue indices doit référencer le buffer 0.")
    position_offset = _require_integer(position_view["byteOffset"], "position.byteOffset", 0, _MAX_BUFFER_BYTES)
    position_size = _require_integer(position_view["byteLength"], "position.byteLength", 1, _MAX_BUFFER_BYTES)
    index_offset = _require_integer(index_view["byteOffset"], "indices.byteOffset", 0, _MAX_BUFFER_BYTES)
    index_size = _require_integer(index_view["byteLength"], "indices.byteLength", 1, _MAX_BUFFER_BYTES)
    if _require_integer(position_view["target"], "position.target", _ARRAY_BUFFER_TARGET, _ARRAY_BUFFER_TARGET) != _ARRAY_BUFFER_TARGET:
        raise BinarySTLAdapterError("La vue POSITION doit cibler ARRAY_BUFFER.")
    if _require_integer(index_view["target"], "indices.target", _ELEMENT_ARRAY_BUFFER_TARGET, _ELEMENT_ARRAY_BUFFER_TARGET) != _ELEMENT_ARRAY_BUFFER_TARGET:
        raise BinarySTLAdapterError("La vue indices doit cibler ELEMENT_ARRAY_BUFFER.")
    if position_offset != 0 or position_size % 12:
        raise BinarySTLAdapterError("La vue des positions doit couvrir des VEC3 float32 alignés.")
    if index_offset != position_size or index_offset % 4 or index_size % 2:
        raise BinarySTLAdapterError("La vue des indices doit suivre les positions et rester alignée.")
    if index_offset + index_size != len(raw_buffer):
        raise BinarySTLAdapterError("Les deux vues doivent couvrir le buffer sans trous ni octets libres.")

    position_accessor = _require_keys(
        accessors[0],
        "accessors[0]",
        {"bufferView", "componentType", "count", "type", "min", "max"},
    )
    index_accessor = _require_keys(
        accessors[1],
        "accessors[1]",
        {"bufferView", "componentType", "count", "type"},
    )
    if _require_integer(position_accessor["bufferView"], "position.bufferView", 0, 0) != 0:
        raise BinarySTLAdapterError("L'accessor POSITION doit utiliser la vue 0.")
    if _require_integer(position_accessor["componentType"], "position.componentType", _POSITION_COMPONENT_TYPE, _POSITION_COMPONENT_TYPE) != _POSITION_COMPONENT_TYPE:
        raise BinarySTLAdapterError("POSITION doit utiliser des float32.")
    vertex_count = _require_integer(position_accessor["count"], "position.count", _MIN_VERTICES, _MAX_VERTICES)
    if position_accessor["type"] != "VEC3" or position_size != vertex_count * 12:
        raise BinarySTLAdapterError("POSITION doit couvrir exactement ses sommets VEC3.")

    if _require_integer(index_accessor["bufferView"], "indices.bufferView", 1, 1) != 1:
        raise BinarySTLAdapterError("L'accessor indices doit utiliser la vue 1.")
    if _require_integer(index_accessor["componentType"], "indices.componentType", _INDEX_COMPONENT_TYPE, _INDEX_COMPONENT_TYPE) != _INDEX_COMPONENT_TYPE:
        raise BinarySTLAdapterError("Les indices doivent être des uint16.")
    index_count = _require_integer(index_accessor["count"], "indices.count", 3, 3 * _MAX_TRIANGLES)
    if index_accessor["type"] != "SCALAR" or index_count % 3 or index_size != index_count * 2:
        raise BinarySTLAdapterError("L'accessor indices doit contenir trois uint16 par triangle.")
    triangle_count = index_count // 3
    if not _MIN_TRIANGLES <= triangle_count <= _MAX_TRIANGLES:
        raise BinarySTLAdapterError("Le nombre de triangles dépasse 10 000.")

    position_bytes = raw_buffer[position_offset : position_offset + position_size]
    index_bytes = raw_buffer[index_offset : index_offset + index_size]
    vertices = list(struct.iter_unpack("<fff", position_bytes))
    if any(not math.isfinite(component) for point in vertices for component in point):
        raise BinarySTLAdapterError("POSITION contient une valeur float32 non finie.")
    if any(abs(component) > _MAX_COORDINATE_ABS for point in vertices for component in point):
        raise BinarySTLAdapterError("Une position dépasse la limite absolue de 1 000 000.")
    actual_min = [min(point[axis] for point in vertices) for axis in range(3)]
    actual_max = [max(point[axis] for point in vertices) for axis in range(3)]
    _validate_bounds(position_accessor["min"], actual_min, "accessors[0].min")
    _validate_bounds(position_accessor["max"], actual_max, "accessors[0].max")

    flat_indices = [entry[0] for entry in struct.iter_unpack("<H", index_bytes)]
    if any(index >= vertex_count for index in flat_indices):
        raise BinarySTLAdapterError("Le buffer indices référence un sommet absent.")
    faces = [
        (flat_indices[offset], flat_indices[offset + 1], flat_indices[offset + 2])
        for offset in range(0, len(flat_indices), 3)
    ]
    return vertices, faces


def _facet_normal(
    a: tuple[float, float, float],
    b: tuple[float, float, float],
    c: tuple[float, float, float],
) -> tuple[float, float, float]:
    first = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    second = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    cross = (
        first[1] * second[2] - first[2] * second[1],
        first[2] * second[0] - first[0] * second[2],
        first[0] * second[1] - first[1] * second[0],
    )
    magnitude = math.sqrt(sum(component * component for component in cross))
    if magnitude == 0.0:
        return (0.0, 0.0, 0.0)
    if not math.isfinite(magnitude):
        raise BinarySTLAdapterError("La normale recalculée n'est pas finie.")
    return (cross[0] / magnitude, cross[1] / magnitude, cross[2] / magnitude)


def _write_binary_stl(
    vertices: Sequence[tuple[float, float, float]],
    faces: Sequence[tuple[int, int, int]],
) -> bytes:
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise BinarySTLAdapterError("La sortie STL exige de 1 à 10 000 triangles.")
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise BinarySTLAdapterError("La sortie STL exige de 3 à 10 000 sommets.")
    output = bytearray(_CANONICAL_HEADER.ljust(_STL_HEADER_BYTES, b"\x00"))
    output.extend(struct.pack("<I", len(faces)))
    for face in faces:
        if len(face) != 3 or any(
            not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(vertices)
            for index in face
        ):
            raise BinarySTLAdapterError("La géométrie glTF contient un indice de sommet invalide.")
        first, second, third = (vertices[index] for index in face)
        normal = _facet_normal(first, second, third)
        try:
            output.extend(struct.pack("<12fH", *normal, *first, *second, *third, 0))
        except (OverflowError, struct.error) as exc:
            raise BinarySTLAdapterError("Un enregistrement ne peut pas être encodé en STL binaire.") from exc
    if len(output) != _STL_FIXED_BYTES + len(faces) * _STL_RECORD_BYTES or len(output) > _MAX_STL_BYTES:
        raise BinarySTLAdapterError("La sortie STL binaire ne respecte pas sa longueur exacte.")
    return bytes(output)


def _format_ascii_stl_number(value: float) -> str:
    if not math.isfinite(value):
        raise BinarySTLAdapterError("Un nombre de sortie ASCII STL doit être fini.")
    return format(value, ".9g")


def _write_ascii_stl(
    vertices: Sequence[tuple[float, float, float]],
    faces: Sequence[tuple[int, int, int]],
) -> bytes:
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise BinarySTLAdapterError("La sortie ASCII STL exige de 1 à 10 000 facettes.")
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise BinarySTLAdapterError("La sortie ASCII STL exige de 3 à 10 000 sommets.")

    output = bytearray()

    def append_line(line: str) -> None:
        try:
            encoded = line.encode("ascii") + b"\n"
        except UnicodeEncodeError as exc:
            raise BinarySTLAdapterError("La sortie ASCII STL doit rester sur 7 bits.") from exc
        if len(output) + len(encoded) > _MAX_ASCII_OUTPUT_BYTES:
            raise BinarySTLAdapterError("La sortie ASCII STL dépasse 8 Mio.")
        output.extend(encoded)

    append_line("solid OWOW")
    for face in faces:
        if len(face) != 3 or any(
            not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(vertices)
            for index in face
        ):
            raise BinarySTLAdapterError("La géométrie glTF contient un indice de sommet invalide.")
        first, second, third = (vertices[index] for index in face)
        normal = _facet_normal(first, second, third)
        append_line(
            "  facet normal "
            + " ".join(_format_ascii_stl_number(component) for component in normal)
        )
        append_line("    outer loop")
        for point in (first, second, third):
            if len(point) != 3 or any(
                not math.isfinite(component) or abs(component) > _MAX_COORDINATE_ABS
                for component in point
            ):
                raise BinarySTLAdapterError("Une position ne respecte pas le profil ASCII STL.")
            append_line(
                "      vertex "
                + " ".join(_format_ascii_stl_number(component) for component in point)
            )
        append_line("    endloop")
        append_line("  endfacet")
    append_line("endsolid OWOW")
    return bytes(output)


def _binary_stl_to_gltf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_limited(_one_input(inputs, "stl"), _MAX_STL_BYTES, "Le STL binaire")
    vertices, faces = _parse_binary_stl(raw)
    return {"gltf": _chunks(_make_gltf(vertices, faces))}


def _gltf_to_binary_stl_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_limited(_one_input(inputs, "gltf"), _MAX_GLTF_BYTES, "Le document glTF")
    vertices, faces = _decode_embedded_mesh(raw)
    return {"stl": _chunks(_write_binary_stl(vertices, faces))}


def _ascii_stl_to_gltf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_limited(_one_input(inputs, "stl"), _MAX_ASCII_STL_BYTES, "Le STL ASCII")
    vertices, faces = _parse_ascii_stl(raw)
    return {
        "gltf": _chunks(
            _make_gltf(vertices, faces, generator="OWOW ASCII STL adapter 0.1.0")
        )
    }


def _gltf_to_ascii_stl_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_limited(_one_input(inputs, "gltf"), _MAX_GLTF_BYTES, "Le document glTF")
    vertices, faces = _decode_embedded_mesh(raw)
    return {"stl": _chunks(_write_ascii_stl(vertices, faces))}
