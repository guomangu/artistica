"""Bounded Wavefront OBJ ↔ embedded glTF triangle-mesh adapter.

This plugin accepts a deliberately narrow text OBJ profile and the strict
``embedded-triangle-mesh-v1`` glTF profile. It uses only Python's standard
library, never imports another example plugin, and performs no rendering.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import math
import re
import struct
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_OBJ_TO_GLTF = "scene3d.synthesize.wavefront-obj-to-gltf"
OP_GLTF_TO_OBJ = "scene3d.analyze.embedded-gltf-to-wavefront-obj"

_GLTF_VERSION = "2.0"
_DATA_URI_PREFIX = "data:application/octet-stream;base64,"
_MAX_TEXT_BYTES = 8 * 1024 * 1024
_MAX_GLTF_BYTES = 8 * 1024 * 1024
_MAX_BUFFER_BYTES = 4 * 1024 * 1024
_MAX_LINE_BYTES = 64 * 1024
_MAX_PHYSICAL_LINES = 100_000
_MIN_VERTICES = 3
_MAX_VERTICES = 10_000
_MIN_TRIANGLES = 1
_MAX_TRIANGLES = 10_000
_MAX_COORDINATE_ABS = 1_000_000.0
_CHUNK_BYTES = 64 * 1024

_FLOAT32_COMPONENT_TYPE = 5126
_UINT16_COMPONENT_TYPE = 5123
_ARRAY_BUFFER_TARGET = 34962
_ELEMENT_ARRAY_BUFFER_TARGET = 34963
_TRIANGLES_MODE = 4
_NUMBER_TOKEN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")


class WavefrontAdapterError(ValueError):
    """An artifact falls outside the declared OBJ/glTF subset."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the handler bindings without reading artifacts or loading tools."""

    return {
        OP_OBJ_TO_GLTF: _obj_to_gltf_handler,
        OP_GLTF_TO_OBJ: _gltf_to_obj_handler,
    }


def _one_input(
    inputs: Mapping[str, Sequence[AdapterInput]], port_id: str
) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise WavefrontAdapterError("Les ports d'entrée ne correspondent pas au contrat OBJ/glTF.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise WavefrontAdapterError("Cette opération exige exactement un artefact d'entrée.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise WavefrontAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _read_bounded(reader: AdapterInput, maximum: int, label: str) -> bytes:
    """Read a forward-only source in bounded chunks and reject an overrun."""

    data = bytearray()
    while True:
        request = min(_CHUNK_BYTES, maximum + 1 - len(data))
        if request <= 0:
            raise WavefrontAdapterError(f"{label} dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise WavefrontAdapterError(f"Impossible de lire {label}.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise WavefrontAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > maximum:
            raise WavefrontAdapterError(f"{label} dépasse la limite de 8 Mio.")
        data.extend(chunk)


def _json_constant(value: str) -> None:
    raise WavefrontAdapterError(f"La constante JSON {value} n'est pas finie.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WavefrontAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _load_json(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_json_constant,
        )
    except WavefrontAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise WavefrontAdapterError("Le glTF doit être un document JSON UTF-8 pris en charge.") from exc


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise WavefrontAdapterError(f"{label} doit être un objet JSON.")
    return value


def _require_keys(
    value: Any,
    label: str,
    required: set[str],
    optional: set[str] | None = None,
) -> dict[str, Any]:
    obj = _require_object(value, label)
    allowed = required | (optional or set())
    if not required.issubset(obj) or not set(obj).issubset(allowed):
        raise WavefrontAdapterError(f"{label} contient des champs absents ou hors sous-ensemble.")
    return obj


def _require_array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise WavefrontAdapterError(f"{label} doit être un tableau JSON.")
    return value


def _require_int(value: Any, label: str, minimum: int, maximum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise WavefrontAdapterError(f"{label} doit être un entier dans le profil déclaré.")
    return value


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise WavefrontAdapterError(f"{label} doit être un nombre JSON fini.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise WavefrontAdapterError(f"{label} dépasse la plage numérique prise en charge.") from exc
    if not math.isfinite(number):
        raise WavefrontAdapterError(f"{label} doit être fini.")
    return number


def _json_bytes(value: Any) -> bytes:
    try:
        result = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise WavefrontAdapterError("Le glTF ne peut pas être sérialisé en JSON UTF-8.") from exc
    if len(result) > _MAX_GLTF_BYTES:
        raise WavefrontAdapterError("Le document glTF dépasse 8 Mio.")
    return result


def _output_chunks(raw: bytes) -> Iterator[bytes]:
    for offset in range(0, len(raw), _CHUNK_BYTES):
        yield raw[offset : offset + _CHUNK_BYTES]


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise WavefrontAdapterError("Cette opération n'accepte aucun paramètre libre.")


def _parse_obj(raw: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if len(raw) > _MAX_TEXT_BYTES:
        raise WavefrontAdapterError("Le fichier OBJ dépasse 8 Mio.")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise WavefrontAdapterError("Le fichier OBJ doit être du texte UTF-8 valide.") from exc
    if "\ufeff" in text:
        raise WavefrontAdapterError("Les marques BOM UTF-8 ne font pas partie du profil OBJ strict.")
    text = text.replace("\r\n", "\n")
    if "\r" in text:
        raise WavefrontAdapterError("Les fins de ligne OBJ doivent être LF ou CRLF, sans CR isolé.")

    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for line_number, raw_line in enumerate(io.StringIO(text), start=1):
        if line_number > _MAX_PHYSICAL_LINES:
            raise WavefrontAdapterError("Le fichier OBJ dépasse 100 000 lignes physiques.")
        line = raw_line[:-1] if raw_line.endswith("\n") else raw_line
        line_bytes = len(line.encode("utf-8"))
        if line_bytes > _MAX_LINE_BYTES:
            raise WavefrontAdapterError(f"La ligne {line_number} dépasse 64 Kio.")
        stripped = line.strip(" \t")
        if not stripped:
            continue
        if stripped.startswith("#"):
            continue
        if line.rstrip(" \t").endswith("\\"):
            raise WavefrontAdapterError(f"La continuation de ligne OBJ est refusée (ligne {line_number}).")
        if not stripped.isascii():
            raise WavefrontAdapterError(f"Les directives géométriques doivent être ASCII (ligne {line_number}).")
        tokens = stripped.split()
        record = tokens[0]
        if record == "v":
            if len(tokens) != 4:
                raise WavefrontAdapterError(f"Une ligne v exige exactement trois coordonnées (ligne {line_number}).")
            if len(vertices) >= _MAX_VERTICES:
                raise WavefrontAdapterError("Le fichier OBJ dépasse 10 000 sommets.")
            point: list[float] = []
            for token in tokens[1:]:
                if _NUMBER_TOKEN.fullmatch(token) is None:
                    raise WavefrontAdapterError(f"Une coordonnée v n'est pas numérique (ligne {line_number}).")
                try:
                    source_value = float(token)
                except (OverflowError, ValueError) as exc:
                    raise WavefrontAdapterError(f"Une coordonnée v est invalide (ligne {line_number}).") from exc
                if not math.isfinite(source_value) or abs(source_value) > _MAX_COORDINATE_ABS:
                    raise WavefrontAdapterError(f"Une coordonnée v est non finie ou dépasse ±1 000 000 (ligne {line_number}).")
                try:
                    packed = struct.pack("<f", source_value)
                    value = struct.unpack("<f", packed)[0]
                except (OverflowError, struct.error) as exc:
                    raise WavefrontAdapterError(f"Une coordonnée v dépasse float32 (ligne {line_number}).") from exc
                if not math.isfinite(value) or abs(value) > _MAX_COORDINATE_ABS:
                    raise WavefrontAdapterError(f"Une coordonnée float32 est hors limites (ligne {line_number}).")
                point.append(value)
            vertices.append((point[0], point[1], point[2]))
            continue

        if record == "f":
            if len(tokens) != 4:
                raise WavefrontAdapterError(f"Une ligne f exige exactement trois indices (ligne {line_number}).")
            if len(faces) >= _MAX_TRIANGLES:
                raise WavefrontAdapterError("Le fichier OBJ dépasse 10 000 triangles.")
            indices: list[int] = []
            for token in tokens[1:]:
                if not token.isascii() or not token.isdigit():
                    raise WavefrontAdapterError(f"Les indices f doivent être positifs et sans slash (ligne {line_number}).")
                significant = token.lstrip("0")
                if not significant or len(significant) > 5:
                    raise WavefrontAdapterError(f"L'indice f est nul ou hors limites (ligne {line_number}).")
                one_based = int(significant)
                if not 1 <= one_based <= len(vertices):
                    raise WavefrontAdapterError(f"L'indice f doit référencer un sommet déjà défini (ligne {line_number}).")
                indices.append(one_based - 1)
            faces.append((indices[0], indices[1], indices[2]))
            continue

        raise WavefrontAdapterError(
            f"La directive OBJ {record!r} est hors profil et refusée (ligne {line_number})."
        )

    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise WavefrontAdapterError("Le maillage OBJ doit contenir 3 à 10 000 sommets.")
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise WavefrontAdapterError("Le maillage OBJ doit contenir 1 à 10 000 triangles.")
    return vertices, faces


def _mesh_gltf(vertices: list[tuple[float, float, float]], faces: list[tuple[int, int, int]]) -> bytes:
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise WavefrontAdapterError("Le maillage doit contenir 3 à 10 000 sommets.")
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise WavefrontAdapterError("Le maillage doit contenir 1 à 10 000 triangles.")

    position_buffer = bytearray()
    for vertex in vertices:
        for component in vertex:
            if not math.isfinite(component) or abs(component) > _MAX_COORDINATE_ABS:
                raise WavefrontAdapterError("Une position dépasse la plage OBJ déclarée.")
            position_buffer.extend(struct.pack("<f", component))
    index_buffer = bytearray()
    for triangle in faces:
        if len(triangle) != 3:
            raise WavefrontAdapterError("Chaque face doit être triangulaire.")
        for index in triangle:
            if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(vertices):
                raise WavefrontAdapterError("Un indice de face est hors limites.")
            index_buffer.extend(struct.pack("<H", index))

    binary = bytes(position_buffer + index_buffer)
    if not binary or len(binary) > _MAX_BUFFER_BYTES:
        raise WavefrontAdapterError("Le buffer embedded doit être positif et inférieur à 4 Mio.")
    position_values = [list(vertex) for vertex in vertices]
    minimum = [min(vertex[axis] for vertex in position_values) for axis in range(3)]
    maximum = [max(vertex[axis] for vertex in position_values) for axis in range(3)]
    document = {
        "accessors": [
            {
                "bufferView": 0,
                "componentType": _FLOAT32_COMPONENT_TYPE,
                "count": len(vertices),
                "type": "VEC3",
                "min": minimum,
                "max": maximum,
            },
            {
                "bufferView": 1,
                "componentType": _UINT16_COMPONENT_TYPE,
                "count": len(faces) * 3,
                "type": "SCALAR",
            },
        ],
        "asset": {"version": _GLTF_VERSION, "generator": "OWOW Wavefront reference 0.1.0"},
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(position_buffer),
                "target": _ARRAY_BUFFER_TARGET,
            },
            {
                "buffer": 0,
                "byteOffset": len(position_buffer),
                "byteLength": len(index_buffer),
                "target": _ELEMENT_ARRAY_BUFFER_TARGET,
            },
        ],
        "buffers": [
            {"uri": _DATA_URI_PREFIX + base64.b64encode(binary).decode("ascii"), "byteLength": len(binary)}
        ],
        "meshes": [
            {
                "primitives": [
                    {"attributes": {"POSITION": 0}, "indices": 1, "mode": _TRIANGLES_MODE}
                ]
            }
        ],
        "nodes": [{"mesh": 0}],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
    }
    return _json_bytes(document)


def _decode_buffer(value: Any) -> bytes:
    uri = _require_object(value, "buffers[0]").get("uri")
    if not isinstance(uri, str) or not uri.startswith(_DATA_URI_PREFIX):
        raise WavefrontAdapterError("Seul un buffer data:application/octet-stream;base64 embedded est accepté.")
    encoded = uri[len(_DATA_URI_PREFIX) :]
    if len(encoded) > 4 * ((_MAX_BUFFER_BYTES + 2) // 3):
        raise WavefrontAdapterError("Le buffer base64 dépasse la limite déclarée.")
    try:
        binary = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise WavefrontAdapterError("Le buffer base64 est invalide.") from exc
    if not binary or len(binary) > _MAX_BUFFER_BYTES:
        raise WavefrontAdapterError("Le buffer embedded doit être positif et ne pas dépasser 4 Mio.")
    return binary


def _validate_bounds(value: Any, actual: list[float], label: str) -> None:
    bounds = _require_array(value, label)
    if len(bounds) != 3:
        raise WavefrontAdapterError(f"{label} doit contenir trois nombres.")
    parsed = [_finite_number(component, label) for component in bounds]
    if parsed != actual:
        raise WavefrontAdapterError(f"{label} ne correspond pas au buffer POSITION.")


def _parse_embedded_gltf(document: Any) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    root = _require_keys(
        document,
        "Le glTF",
        {"asset", "scene", "scenes", "nodes", "meshes", "buffers", "bufferViews", "accessors"},
    )
    asset = _require_keys(root["asset"], "asset", {"version"}, {"generator"})
    if asset["version"] != _GLTF_VERSION:
        raise WavefrontAdapterError("Seule la version glTF 2.0 est acceptée.")
    if "generator" in asset and (not isinstance(asset["generator"], str) or len(asset["generator"]) > 256):
        raise WavefrontAdapterError("asset.generator est hors profil.")

    if _require_int(root["scene"], "scene", 0, 0) != 0:
        raise WavefrontAdapterError("La scène par défaut doit être 0.")
    scenes = _require_array(root["scenes"], "scenes")
    nodes = _require_array(root["nodes"], "nodes")
    meshes = _require_array(root["meshes"], "meshes")
    buffers = _require_array(root["buffers"], "buffers")
    views = _require_array(root["bufferViews"], "bufferViews")
    accessors = _require_array(root["accessors"], "accessors")
    if (len(scenes), len(nodes), len(meshes), len(buffers), len(views), len(accessors)) != (1, 1, 1, 1, 2, 2):
        raise WavefrontAdapterError("Le profil exige 1 scène, node, mesh et buffer, plus 2 views/accessors.")
    scene = _require_keys(scenes[0], "scenes[0]", {"nodes"})
    scene_nodes = _require_array(scene["nodes"], "scenes[0].nodes")
    if len(scene_nodes) != 1 or _require_int(scene_nodes[0], "scene node", 0, 0) != 0:
        raise WavefrontAdapterError("La scène doit référencer uniquement le node 0.")
    node = _require_keys(nodes[0], "nodes[0]", {"mesh"})
    if _require_int(node["mesh"], "nodes[0].mesh", 0, 0) != 0:
        raise WavefrontAdapterError("Le node doit référencer uniquement le mesh 0.")
    mesh = _require_keys(meshes[0], "meshes[0]", {"primitives"})
    primitives = _require_array(mesh["primitives"], "meshes[0].primitives")
    if len(primitives) != 1:
        raise WavefrontAdapterError("Le mesh doit avoir une primitive unique.")
    primitive = _require_keys(primitives[0], "primitive", {"attributes", "indices", "mode"})
    attributes = _require_keys(primitive["attributes"], "primitive.attributes", {"POSITION"})
    if _require_int(attributes["POSITION"], "POSITION accessor", 0, 0) != 0:
        raise WavefrontAdapterError("La primitive doit utiliser POSITION accessor 0.")
    if _require_int(primitive["indices"], "indices accessor", 1, 1) != 1:
        raise WavefrontAdapterError("La primitive doit utiliser indices accessor 1.")
    if _require_int(primitive["mode"], "primitive.mode", _TRIANGLES_MODE, _TRIANGLES_MODE) != _TRIANGLES_MODE:
        raise WavefrontAdapterError("Seule la primitive TRIANGLES est prise en charge.")

    buffer = _require_keys(buffers[0], "buffers[0]", {"uri", "byteLength"})
    declared_bytes = _require_int(buffer["byteLength"], "buffers[0].byteLength", 1, _MAX_BUFFER_BYTES)
    binary = _decode_buffer(buffer)
    if declared_bytes != len(binary):
        raise WavefrontAdapterError("La longueur du buffer ne correspond pas à byteLength.")

    position_view = _require_keys(views[0], "bufferViews[0]", {"buffer", "byteOffset", "byteLength", "target"})
    index_view = _require_keys(views[1], "bufferViews[1]", {"buffer", "byteOffset", "byteLength", "target"})
    if _require_int(position_view["buffer"], "position buffer", 0, 0) != 0:
        raise WavefrontAdapterError("bufferViews[0] doit référencer le buffer 0.")
    if _require_int(index_view["buffer"], "index buffer", 0, 0) != 0:
        raise WavefrontAdapterError("bufferViews[1] doit référencer le buffer 0.")
    position_offset = _require_int(position_view["byteOffset"], "position byteOffset", 0, _MAX_BUFFER_BYTES)
    position_length = _require_int(position_view["byteLength"], "position byteLength", 1, _MAX_BUFFER_BYTES)
    index_offset = _require_int(index_view["byteOffset"], "index byteOffset", 0, _MAX_BUFFER_BYTES)
    index_length = _require_int(index_view["byteLength"], "index byteLength", 1, _MAX_BUFFER_BYTES)
    if _require_int(position_view["target"], "position target", _ARRAY_BUFFER_TARGET, _ARRAY_BUFFER_TARGET) != _ARRAY_BUFFER_TARGET:
        raise WavefrontAdapterError("Le premier bufferView doit être une source de positions.")
    if _require_int(index_view["target"], "index target", _ELEMENT_ARRAY_BUFFER_TARGET, _ELEMENT_ARRAY_BUFFER_TARGET) != _ELEMENT_ARRAY_BUFFER_TARGET:
        raise WavefrontAdapterError("Le second bufferView doit être une source d'indices.")
    if position_offset != 0 or position_offset % 4:
        raise WavefrontAdapterError("Les positions doivent commencer à l'offset aligné zéro.")
    if index_offset != position_length or index_offset % 4:
        raise WavefrontAdapterError("Les indices doivent suivre les positions à un offset multiple de quatre.")
    if position_offset + position_length != index_offset or index_offset + index_length != len(binary):
        raise WavefrontAdapterError("Les bufferViews doivent couvrir exactement le buffer embedded.")
    if position_length % 12 or index_length % 2:
        raise WavefrontAdapterError("Les bufferViews ne sont pas alignés sur les composants.")

    position_accessor = _require_keys(
        accessors[0], "accessors[0]", {"bufferView", "componentType", "count", "type", "min", "max"}
    )
    index_accessor = _require_keys(
        accessors[1], "accessors[1]", {"bufferView", "componentType", "count", "type"}
    )
    if _require_int(position_accessor["bufferView"], "POSITION bufferView", 0, 0) != 0:
        raise WavefrontAdapterError("POSITION doit référencer bufferView 0.")
    if _require_int(position_accessor["componentType"], "POSITION componentType", _FLOAT32_COMPONENT_TYPE, _FLOAT32_COMPONENT_TYPE) != _FLOAT32_COMPONENT_TYPE:
        raise WavefrontAdapterError("POSITION doit utiliser float32.")
    vertex_count = _require_int(position_accessor["count"], "POSITION count", _MIN_VERTICES, _MAX_VERTICES)
    if position_accessor["type"] != "VEC3" or position_length != vertex_count * 12:
        raise WavefrontAdapterError("POSITION doit couvrir exactement les sommets VEC3.")
    if _require_int(index_accessor["bufferView"], "indices bufferView", 1, 1) != 1:
        raise WavefrontAdapterError("L'accesseur indices doit référencer bufferView 1.")
    if _require_int(index_accessor["componentType"], "indices componentType", _UINT16_COMPONENT_TYPE, _UINT16_COMPONENT_TYPE) != _UINT16_COMPONENT_TYPE:
        raise WavefrontAdapterError("Les indices doivent utiliser uint16.")
    index_count = _require_int(index_accessor["count"], "indices count", 3, _MAX_TRIANGLES * 3)
    if index_accessor["type"] != "SCALAR" or index_count % 3 or index_length != index_count * 2:
        raise WavefrontAdapterError("L'accesseur indices doit contenir trois uint16 par triangle.")
    triangle_count = index_count // 3
    if not _MIN_TRIANGLES <= triangle_count <= _MAX_TRIANGLES:
        raise WavefrontAdapterError("Le nombre de triangles dépasse 10 000.")

    position_data = binary[position_offset : position_offset + position_length]
    decoded_positions = list(struct.iter_unpack("<fff", position_data))
    vertices = [tuple(point) for point in decoded_positions]
    if any(
        not math.isfinite(value) or abs(value) > _MAX_COORDINATE_ABS
        for point in vertices for value in point
    ):
        raise WavefrontAdapterError("Une position glTF est non finie ou dépasse ±1 000 000.")
    minimum = [min(point[axis] for point in vertices) for axis in range(3)]
    maximum = [max(point[axis] for point in vertices) for axis in range(3)]
    _validate_bounds(position_accessor["min"], minimum, "accessors[0].min")
    _validate_bounds(position_accessor["max"], maximum, "accessors[0].max")

    raw_indices = binary[index_offset : index_offset + index_length]
    flat_indices = [record[0] for record in struct.iter_unpack("<H", raw_indices)]
    if any(index >= vertex_count for index in flat_indices):
        raise WavefrontAdapterError("Le buffer indices référence un sommet absent.")
    faces = [
        (flat_indices[offset], flat_indices[offset + 1], flat_indices[offset + 2])
        for offset in range(0, len(flat_indices), 3)
    ]
    return vertices, faces


def _obj_document(vertices: list[tuple[float, float, float]], faces: list[tuple[int, int, int]]) -> bytes:
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise WavefrontAdapterError("Le glTF doit contenir 3 à 10 000 sommets.")
    if not _MIN_TRIANGLES <= len(faces) <= _MAX_TRIANGLES:
        raise WavefrontAdapterError("Le glTF doit contenir 1 à 10 000 triangles.")
    lines: list[str] = []
    for x, y, z in vertices:
        # Nine significant digits suffice to round-trip an IEEE-754 float32.
        lines.append(f"v {x:.9g} {y:.9g} {z:.9g}\n")
    for a, b, c in faces:
        lines.append(f"f {a + 1} {b + 1} {c + 1}\n")
    try:
        encoded = "".join(lines).encode("ascii")
    except UnicodeEncodeError as exc:
        raise WavefrontAdapterError("Le fichier OBJ canonique ne peut pas être encodé en ASCII.") from exc
    if len(encoded) > _MAX_TEXT_BYTES:
        raise WavefrontAdapterError("Le fichier OBJ produit dépasse 8 Mio.")
    return encoded


def _obj_to_gltf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_bounded(_one_input(inputs, "obj"), _MAX_TEXT_BYTES, "Le fichier OBJ")
    vertices, faces = _parse_obj(raw)
    return {"gltf": _output_chunks(_mesh_gltf(vertices, faces))}


def _gltf_to_obj_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_bounded(_one_input(inputs, "gltf"), _MAX_GLTF_BYTES, "Le document glTF")
    vertices, faces = _parse_embedded_gltf(_load_json(raw))
    return {"obj": _output_chunks(_obj_document(vertices, faces))}
