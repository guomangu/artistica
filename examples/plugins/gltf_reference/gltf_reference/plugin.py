"""Bounded, deterministic glTF 2.0 triangle-mesh adapter.

The adapter consumes a strict JSON geometry specification or a strict subset
of autonomous glTF 2.0 documents. It uses only Python's standard library and
never renders or interprets free-form text.
"""

from __future__ import annotations

import base64
import binascii
import json
import math
import struct
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SYNTHESIZE = "scene3d.synthesize.mesh-spec-to-gltf"
OP_ANALYZE = "scene3d.analyze.embedded-triangle-mesh"

_SPEC_VERSION = "1.0.0"
_GLTF_VERSION = "2.0"
_PROFILE = "owow.embedded-triangle-mesh.v1"
_DATA_URI_PREFIX = "data:application/octet-stream;base64,"

_MAX_SPEC_BYTES = 1 * 1024 * 1024
_MAX_GLTF_BYTES = 8 * 1024 * 1024
_MAX_BUFFER_BYTES = 4 * 1024 * 1024
_MAX_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_REPORT_BYTES = 1 * 1024 * 1024
_MAX_VERTICES = 10_000
_MIN_VERTICES = 3
_MAX_TRIANGLES = 10_000
_MIN_TRIANGLES = 1
_READ_CHUNK_BYTES = 64 * 1024
_OUTPUT_CHUNK_BYTES = 64 * 1024

_FLOAT32_COMPONENT_TYPE = 5126
_UINT16_COMPONENT_TYPE = 5123
_ARRAY_BUFFER_TARGET = 34962
_ELEMENT_ARRAY_BUFFER_TARGET = 34963
_TRIANGLES_MODE = 4


class GltfAdapterError(ValueError):
    """An artifact is outside the adapter's explicitly supported subset."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the operation mapping without inspecting any artifact."""

    return {
        OP_SYNTHESIZE: _synthesize_handler,
        OP_ANALYZE: _analyze_handler,
    }


def _one_input(
    inputs: Mapping[str, Sequence[AdapterInput]], port_id: str
) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise GltfAdapterError("Les ports d'entrée ne correspondent pas au contrat glTF.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise GltfAdapterError("Cette opération exige exactement un artefact d'entrée.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise GltfAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _read_bounded(reader: AdapterInput, maximum: int, label: str) -> bytes:
    """Read a forward-only artifact in fixed chunks and fail before overrun."""

    data = bytearray()
    while True:
        request_size = min(_READ_CHUNK_BYTES, maximum + 1 - len(data))
        if request_size <= 0:
            raise GltfAdapterError(f"{label} dépasse la limite d'octets déclarée.")
        try:
            chunk = reader.read(request_size)
        except Exception as exc:
            raise GltfAdapterError(f"Impossible de lire {label}.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request_size:
            raise GltfAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > maximum:
            raise GltfAdapterError(f"{label} dépasse la limite d'octets déclarée.")
        data.extend(chunk)


def _reject_constant(_value: str) -> None:
    raise GltfAdapterError("Les constantes JSON non finies ne sont pas acceptées.")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise GltfAdapterError("Les clés JSON dupliquées ne sont pas acceptées.")
        result[key] = value
    return result


def _load_json(raw: bytes, label: str) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except GltfAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise GltfAdapterError(f"{label} n'est pas un document JSON UTF-8 pris en charge.") from exc


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise GltfAdapterError(f"{label} doit être un objet JSON.")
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
        raise GltfAdapterError(f"{label} contient des champs absents ou hors sous-ensemble.")
    return obj


def _require_array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise GltfAdapterError(f"{label} doit être un tableau JSON.")
    return value


def _require_int(value: Any, label: str, minimum: int, maximum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise GltfAdapterError(f"{label} doit être un entier dans les limites déclarées.")
    return value


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GltfAdapterError(f"{label} doit être un nombre JSON fini.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise GltfAdapterError(f"{label} dépasse la plage numérique prise en charge.") from exc
    if not math.isfinite(number):
        raise GltfAdapterError(f"{label} doit être fini.")
    return number


def _json_bytes(value: Any, maximum: int, label: str) -> bytes:
    try:
        result = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise GltfAdapterError(f"Impossible de sérialiser {label}.") from exc
    if len(result) > maximum:
        raise GltfAdapterError(f"{label} dépasse la limite d'octets déclarée.")
    return result


def _chunks(data: bytes) -> Iterator[bytes]:
    for offset in range(0, len(data), _OUTPUT_CHUNK_BYTES):
        yield data[offset : offset + _OUTPUT_CHUNK_BYTES]


def _require_empty_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise GltfAdapterError("Cette opération n'accepte aucun paramètre libre.")


def _parse_mesh_spec(
    value: Any,
) -> tuple[bytes, bytes, int, int, list[list[float]]]:
    spec = _require_keys(
        value,
        "La spécification du maillage",
        {"schema_version", "vertices", "triangles"},
    )
    if spec["schema_version"] != _SPEC_VERSION:
        raise GltfAdapterError("La version de spécification du maillage n'est pas prise en charge.")

    vertices = _require_array(spec["vertices"], "vertices")
    triangles = _require_array(spec["triangles"], "triangles")
    if not _MIN_VERTICES <= len(vertices) <= _MAX_VERTICES:
        raise GltfAdapterError("Le maillage doit contenir de 3 à 10 000 sommets.")
    if not _MIN_TRIANGLES <= len(triangles) <= _MAX_TRIANGLES:
        raise GltfAdapterError("Le maillage doit contenir de 1 à 10 000 triangles.")

    position_bytes = bytearray()
    packed_vertices: list[list[float]] = []
    for vertex_index, vertex in enumerate(vertices):
        coordinates = _require_array(vertex, f"vertices[{vertex_index}]")
        if len(coordinates) != 3:
            raise GltfAdapterError("Chaque sommet doit contenir exactement trois coordonnées.")
        packed: list[float] = []
        for axis_index, coordinate in enumerate(coordinates):
            value_float = _finite_number(coordinate, f"vertices[{vertex_index}][{axis_index}]")
            try:
                encoded = struct.pack("<f", value_float)
                quantized = struct.unpack("<f", encoded)[0]
            except (OverflowError, struct.error) as exc:
                raise GltfAdapterError("Une coordonnée dépasse la plage float32.") from exc
            if not math.isfinite(quantized):
                raise GltfAdapterError("Une coordonnée dépasse la plage float32.")
            packed.append(quantized)
            position_bytes.extend(encoded)
        packed_vertices.append(packed)

    index_bytes = bytearray()
    for triangle_index, triangle in enumerate(triangles):
        indices = _require_array(triangle, f"triangles[{triangle_index}]")
        if len(indices) != 3:
            raise GltfAdapterError("Chaque face doit contenir exactement trois indices.")
        for index in indices:
            index_value = _require_int(index, "Indice de sommet", 0, len(vertices) - 1)
            try:
                index_bytes.extend(struct.pack("<H", index_value))
            except struct.error as exc:
                raise GltfAdapterError("Un indice dépasse le format uint16.") from exc

    if len(position_bytes) + len(index_bytes) > _MAX_BUFFER_BYTES:
        raise GltfAdapterError("Le buffer glTF dépasse 4 Mio.")
    return (
        bytes(position_bytes),
        bytes(index_bytes),
        len(vertices),
        len(triangles),
        packed_vertices,
    )


def _mesh_document(spec: Any) -> bytes:
    position_bytes, index_bytes, vertex_count, triangle_count, vertices = _parse_mesh_spec(spec)
    binary = position_bytes + index_bytes
    encoded = base64.b64encode(binary).decode("ascii")
    bounds_min = [min(vertex[axis] for vertex in vertices) for axis in range(3)]
    bounds_max = [max(vertex[axis] for vertex in vertices) for axis in range(3)]
    index_count = triangle_count * 3

    document = {
        "accessors": [
            {
                "bufferView": 0,
                "componentType": _FLOAT32_COMPONENT_TYPE,
                "count": vertex_count,
                "type": "VEC3",
                "min": bounds_min,
                "max": bounds_max,
            },
            {
                "bufferView": 1,
                "componentType": _UINT16_COMPONENT_TYPE,
                "count": index_count,
                "type": "SCALAR",
            },
        ],
        "asset": {"version": _GLTF_VERSION, "generator": "OWOW glTF reference 0.1.0"},
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(position_bytes),
                "target": _ARRAY_BUFFER_TARGET,
            },
            {
                "buffer": 0,
                "byteOffset": len(position_bytes),
                "byteLength": len(index_bytes),
                "target": _ELEMENT_ARRAY_BUFFER_TARGET,
            },
        ],
        "buffers": [
            {
                "uri": _DATA_URI_PREFIX + encoded,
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
    return _json_bytes(document, _MAX_OUTPUT_BYTES, "Le document glTF généré")


def _validate_bounds(value: Any, actual: Sequence[float], label: str) -> None:
    bounds = _require_array(value, label)
    if len(bounds) != 3:
        raise GltfAdapterError(f"{label} doit contenir trois nombres.")
    parsed = [_finite_number(item, label) for item in bounds]
    if parsed != list(actual):
        raise GltfAdapterError(f"{label} ne correspond pas aux données du buffer.")


def _decode_embedded_buffer(value: Any) -> bytes:
    uri = _require_object(value, "buffers[0]").get("uri")
    if not isinstance(uri, str) or not uri.startswith(_DATA_URI_PREFIX):
        raise GltfAdapterError("Seul un buffer data:application/octet-stream;base64 autonome est pris en charge.")
    payload = uri[len(_DATA_URI_PREFIX) :]
    maximum_encoded = 4 * ((_MAX_BUFFER_BYTES + 2) // 3)
    if len(payload) > maximum_encoded:
        raise GltfAdapterError("Le buffer base64 dépasse la limite déclarée.")
    try:
        data = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise GltfAdapterError("Le buffer base64 est invalide.") from exc
    if not data or len(data) > _MAX_BUFFER_BYTES:
        raise GltfAdapterError("Le buffer embarqué doit contenir au plus 4 Mio de données.")
    return data


def _validate_gltf_subset(value: Any) -> dict[str, Any]:
    root = _require_keys(
        value,
        "Le document glTF",
        {"asset", "scene", "scenes", "nodes", "meshes", "buffers", "bufferViews", "accessors"},
    )
    asset = _require_keys(root["asset"], "asset", {"version"}, {"generator"})
    if asset["version"] != _GLTF_VERSION:
        raise GltfAdapterError("Seule la version glTF 2.0 est prise en charge.")
    if "generator" in asset and (
        not isinstance(asset["generator"], str) or len(asset["generator"]) > 256
    ):
        raise GltfAdapterError("asset.generator est hors sous-ensemble.")

    if _require_int(root["scene"], "scene", 0, 0) != 0:
        raise GltfAdapterError("La scène par défaut doit être la scène 0.")
    scenes = _require_array(root["scenes"], "scenes")
    nodes = _require_array(root["nodes"], "nodes")
    meshes = _require_array(root["meshes"], "meshes")
    buffers = _require_array(root["buffers"], "buffers")
    views = _require_array(root["bufferViews"], "bufferViews")
    accessors = _require_array(root["accessors"], "accessors")
    if (len(scenes), len(nodes), len(meshes), len(buffers), len(views), len(accessors)) != (1, 1, 1, 1, 2, 2):
        raise GltfAdapterError("Le profil exige une scène, un node, un mesh, un buffer, deux bufferViews et deux accessors.")

    scene = _require_keys(scenes[0], "scenes[0]", {"nodes"})
    scene_nodes = _require_array(scene["nodes"], "scenes[0].nodes")
    if len(scene_nodes) != 1 or _require_int(scene_nodes[0], "scenes[0].nodes[0]", 0, 0) != 0:
        raise GltfAdapterError("La scène doit référencer uniquement le node 0.")
    node = _require_keys(nodes[0], "nodes[0]", {"mesh"})
    if _require_int(node["mesh"], "nodes[0].mesh", 0, 0) != 0:
        raise GltfAdapterError("Le node doit référencer uniquement le mesh 0.")

    mesh = _require_keys(meshes[0], "meshes[0]", {"primitives"})
    primitives = _require_array(mesh["primitives"], "meshes[0].primitives")
    if len(primitives) != 1:
        raise GltfAdapterError("Le profil exige une primitive unique par mesh.")
    primitive = _require_keys(primitives[0], "primitive", {"attributes", "indices", "mode"})
    attributes = _require_keys(primitive["attributes"], "primitive.attributes", {"POSITION"})
    if _require_int(attributes["POSITION"], "attributes.POSITION", 0, 0) != 0:
        raise GltfAdapterError("La primitive doit utiliser l'accessor POSITION 0.")
    if _require_int(primitive["indices"], "primitive.indices", 1, 1) != 1:
        raise GltfAdapterError("La primitive doit utiliser l'accessor indices 1.")
    if _require_int(primitive["mode"], "primitive.mode", _TRIANGLES_MODE, _TRIANGLES_MODE) != _TRIANGLES_MODE:
        raise GltfAdapterError("Seules les primitives TRIANGLES sont prises en charge.")

    buffer = _require_keys(buffers[0], "buffers[0]", {"uri", "byteLength"})
    declared_buffer_bytes = _require_int(buffer["byteLength"], "buffers[0].byteLength", 1, _MAX_BUFFER_BYTES)
    binary = _decode_embedded_buffer(buffer)
    if len(binary) != declared_buffer_bytes:
        raise GltfAdapterError("La longueur déclarée du buffer ne correspond pas aux données base64.")

    position_view = _require_keys(
        views[0], "bufferViews[0]", {"buffer", "byteOffset", "byteLength", "target"}
    )
    index_view = _require_keys(
        views[1], "bufferViews[1]", {"buffer", "byteOffset", "byteLength", "target"}
    )
    if _require_int(position_view["buffer"], "bufferViews[0].buffer", 0, 0) != 0:
        raise GltfAdapterError("bufferViews[0] doit référencer le buffer 0.")
    if _require_int(index_view["buffer"], "bufferViews[1].buffer", 0, 0) != 0:
        raise GltfAdapterError("bufferViews[1] doit référencer le buffer 0.")
    position_offset = _require_int(position_view["byteOffset"], "bufferViews[0].byteOffset", 0, _MAX_BUFFER_BYTES)
    position_length = _require_int(position_view["byteLength"], "bufferViews[0].byteLength", 1, _MAX_BUFFER_BYTES)
    index_offset = _require_int(index_view["byteOffset"], "bufferViews[1].byteOffset", 0, _MAX_BUFFER_BYTES)
    index_length = _require_int(index_view["byteLength"], "bufferViews[1].byteLength", 1, _MAX_BUFFER_BYTES)
    position_target = _require_int(
        position_view["target"], "bufferViews[0].target", _ARRAY_BUFFER_TARGET, _ARRAY_BUFFER_TARGET
    )
    index_target = _require_int(
        index_view["target"], "bufferViews[1].target", _ELEMENT_ARRAY_BUFFER_TARGET, _ELEMENT_ARRAY_BUFFER_TARGET
    )
    if position_offset != 0 or position_offset % 4 or position_target != _ARRAY_BUFFER_TARGET:
        raise GltfAdapterError("bufferViews[0] n'est pas un buffer de positions conforme au profil.")
    if index_offset != position_length or index_offset % 4 or index_target != _ELEMENT_ARRAY_BUFFER_TARGET:
        raise GltfAdapterError("bufferViews[1] n'est pas un buffer d'indices aligné conforme au profil.")
    if position_offset + position_length != index_offset or index_offset + index_length != len(binary):
        raise GltfAdapterError("Les plages des bufferViews ne couvrent pas exactement le buffer.")
    if position_length % 12 or index_length % 2:
        raise GltfAdapterError("Les longueurs des bufferViews ne sont pas alignées sur les composants.")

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
    if _require_int(position_accessor["bufferView"], "accessors[0].bufferView", 0, 0) != 0:
        raise GltfAdapterError("L'accessor POSITION doit référencer bufferView 0.")
    if _require_int(position_accessor["componentType"], "accessors[0].componentType", _FLOAT32_COMPONENT_TYPE, _FLOAT32_COMPONENT_TYPE) != _FLOAT32_COMPONENT_TYPE:
        raise GltfAdapterError("Les positions doivent utiliser des float32.")
    vertex_count = _require_int(position_accessor["count"], "accessors[0].count", _MIN_VERTICES, _MAX_VERTICES)
    if position_accessor["type"] != "VEC3" or position_length != vertex_count * 12:
        raise GltfAdapterError("L'accessor POSITION doit couvrir exactement ses sommets VEC3.")

    if _require_int(index_accessor["bufferView"], "accessors[1].bufferView", 1, 1) != 1:
        raise GltfAdapterError("L'accessor indices doit référencer bufferView 1.")
    if _require_int(index_accessor["componentType"], "accessors[1].componentType", _UINT16_COMPONENT_TYPE, _UINT16_COMPONENT_TYPE) != _UINT16_COMPONENT_TYPE:
        raise GltfAdapterError("Les indices doivent utiliser des uint16.")
    index_count = _require_int(index_accessor["count"], "accessors[1].count", 3, _MAX_TRIANGLES * 3)
    if index_accessor["type"] != "SCALAR" or index_count % 3 or index_length != index_count * 2:
        raise GltfAdapterError("L'accessor indices doit contenir trois uint16 par triangle.")
    triangle_count = index_count // 3
    if not _MIN_TRIANGLES <= triangle_count <= _MAX_TRIANGLES:
        raise GltfAdapterError("Le nombre de triangles dépasse le profil déclaré.")

    position_data = binary[position_offset : position_offset + position_length]
    index_data = binary[index_offset : index_offset + index_length]
    decoded_positions = list(struct.iter_unpack("<fff", position_data))
    if any(not math.isfinite(component) for point in decoded_positions for component in point):
        raise GltfAdapterError("Le buffer POSITION contient une valeur float32 non finie.")
    minimum = [min(point[axis] for point in decoded_positions) for axis in range(3)]
    maximum = [max(point[axis] for point in decoded_positions) for axis in range(3)]
    _validate_bounds(position_accessor["min"], minimum, "accessors[0].min")
    _validate_bounds(position_accessor["max"], maximum, "accessors[0].max")

    indices = [item[0] for item in struct.iter_unpack("<H", index_data)]
    if any(index >= vertex_count for index in indices):
        raise GltfAdapterError("Le buffer indices référence un sommet absent.")

    return {
        "schema_version": _SPEC_VERSION,
        "profile": _PROFILE,
        "asset_version": _GLTF_VERSION,
        "scene_count": 1,
        "node_count": 1,
        "mesh_count": 1,
        "primitive_mode": "TRIANGLES",
        "vertex_count": vertex_count,
        "triangle_count": triangle_count,
        "position_bounds": {"min": minimum, "max": maximum},
        "embedded_buffer_bytes": len(binary),
        "extensions": [],
        "limitations": [
            "Rapport structurel limité au profil autonome embedded-triangle-mesh.v1.",
            "Aucun matériau, texture, animation, caméra, GLB ou ressource externe n'est interprété.",
            "Les données de géométrie restent disponibles dans l'artefact source glTF.",
        ],
    }


def _synthesize_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    del context
    _require_empty_parameters(parameters)
    source = _one_input(inputs, "spec")
    raw = _read_bounded(source, _MAX_SPEC_BYTES, "La spécification JSON")
    spec = _load_json(raw, "La spécification JSON")
    output = _mesh_document(spec)
    if len(output) > _MAX_OUTPUT_BYTES:
        raise GltfAdapterError("Le glTF généré dépasse 8 Mio.")
    return {"gltf": _chunks(output)}


def _analyze_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    del context
    _require_empty_parameters(parameters)
    source = _one_input(inputs, "gltf")
    raw = _read_bounded(source, _MAX_GLTF_BYTES, "Le document glTF")
    document = _load_json(raw, "Le document glTF")
    report = _validate_gltf_subset(document)
    encoded = _json_bytes(report, _MAX_REPORT_BYTES, "Le rapport d'analyse")
    return {"report": _chunks(encoded)}
