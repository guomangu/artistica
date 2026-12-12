"""Bounded stdlib rasterizer for a strict standalone glTF triangle profile.

The handler emits 24 fixed-point, orthographic RGB PNG views as an explicit
artifact batch. It does not interpret text, import scene materials, or render
general glTF content.
"""

from __future__ import annotations

import base64
import binascii
import json
import math
import struct
import zlib
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from owow.adapters.base import (
    AdapterHandler,
    AdapterInput,
    AdapterOutputBatch,
    ExecutionContext,
)


OP_RENDER = "scene3d.render.gltf-to-png-sequence"

_GLTF_VERSION = "2.0"
_PROFILE = "owow.embedded-triangle-mesh.v1"
_DATA_URI_PREFIX = "data:application/octet-stream;base64,"

_MAX_GLTF_BYTES = 8 * 1024 * 1024
_MAX_BUFFER_BYTES = 4 * 1024 * 1024
_MAX_VERTICES = 10_000
_MAX_TRIANGLES = 256
_MAX_COORDINATE_ABS = 1_000_000

_FRAME_COUNT = 24
_WIDTH = 320
_HEIGHT = 320
_MARGIN = 20
_MAX_PIXEL_CANDIDATES = 500_000
_MAX_PNG_BYTES = 512 * 1024
_MAX_BATCH_BYTES = 12 * 1024 * 1024

_Q = 1_000_000
_FIT_RADIUS_PIXELS = (_WIDTH - 2 * _MARGIN) // 2
_FRAME_CENTER = _WIDTH // 2

_FLOAT32_COMPONENT_TYPE = 5126
_UINT16_COMPONENT_TYPE = 5123
_ARRAY_BUFFER_TARGET = 34962
_ELEMENT_ARRAY_BUFFER_TARGET = 34963
_TRIANGLES_MODE = 4

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_BACKGROUND_RGB = (244, 246, 250)
_FACE_BASE_RGB = (42, 112, 184)

# Quantized once in source so projection is independent of runtime trig/libm.
# Values are (cos(angle), sin(angle)) at fifteen-degree increments, scaled by Q.
_ORBIT_COS_SIN: tuple[tuple[int, int], ...] = (
    (1_000_000, 0),
    (965_926, 258_819),
    (866_025, 500_000),
    (707_107, 707_107),
    (500_000, 866_025),
    (258_819, 965_926),
    (0, 1_000_000),
    (-258_819, 965_926),
    (-500_000, 866_025),
    (-707_107, 707_107),
    (-866_025, 500_000),
    (-965_926, 258_819),
    (-1_000_000, 0),
    (-965_926, -258_819),
    (-866_025, -500_000),
    (-707_107, -707_107),
    (-500_000, -866_025),
    (-258_819, -965_926),
    (0, -1_000_000),
    (258_819, -965_926),
    (500_000, -866_025),
    (707_107, -707_107),
    (866_025, -500_000),
    (965_926, -258_819),
)


class GltfRasterizerError(ValueError):
    """The input or work is outside the explicitly supported render profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the operation mapping without inspecting project artifacts."""

    return {OP_RENDER: _render_handler}


def _reject_constant(_value: str) -> None:
    raise GltfRasterizerError("Les constantes JSON non finies sont refusées.")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise GltfRasterizerError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _read_bounded(reader: AdapterInput) -> bytes:
    data = bytearray()
    while True:
        request = min(64 * 1024, _MAX_GLTF_BYTES + 1 - len(data))
        if request <= 0:
            raise GltfRasterizerError("Le glTF dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise GltfRasterizerError("Impossible de lire l'artefact glTF.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise GltfRasterizerError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > _MAX_GLTF_BYTES:
            raise GltfRasterizerError("Le glTF dépasse la limite de 8 Mio.")
        data.extend(chunk)


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise GltfRasterizerError(f"{label} doit être un objet JSON.")
    return value


def _require_keys(value: Any, label: str, required: set[str], optional: set[str] | None = None) -> dict[str, Any]:
    obj = _require_object(value, label)
    allowed = required | (optional or set())
    if not required.issubset(obj) or not set(obj).issubset(allowed):
        raise GltfRasterizerError(f"{label} contient des champs absents ou hors profil.")
    return obj


def _require_array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise GltfRasterizerError(f"{label} doit être un tableau JSON.")
    return value


def _require_int(value: Any, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise GltfRasterizerError(f"{label} doit être un entier dans le profil déclaré.")
    return value


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise GltfRasterizerError(f"{label} doit être un nombre JSON fini.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise GltfRasterizerError(f"{label} dépasse la plage numérique prise en charge.") from exc
    if not math.isfinite(result):
        raise GltfRasterizerError(f"{label} doit être fini.")
    return result


def _decode_json(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except GltfRasterizerError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise GltfRasterizerError("Le glTF n'est pas un document JSON UTF-8 pris en charge.") from exc


def _decode_buffer(value: Any) -> bytes:
    buffer = _require_keys(value, "buffers[0]", {"uri", "byteLength"})
    byte_length = _require_int(buffer["byteLength"], "buffers[0].byteLength", 1, _MAX_BUFFER_BYTES)
    uri = buffer["uri"]
    if not isinstance(uri, str) or not uri.startswith(_DATA_URI_PREFIX):
        raise GltfRasterizerError("Seul le buffer base64 autonome du profil glTF est pris en charge.")
    payload = uri[len(_DATA_URI_PREFIX) :]
    maximum_encoded = 4 * ((_MAX_BUFFER_BYTES + 2) // 3)
    if len(payload) > maximum_encoded:
        raise GltfRasterizerError("Le buffer base64 dépasse la limite de 4 Mio.")
    try:
        decoded = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise GltfRasterizerError("Le buffer base64 embarqué est invalide.") from exc
    if len(decoded) != byte_length or len(decoded) > _MAX_BUFFER_BYTES:
        raise GltfRasterizerError("La longueur du buffer embarqué ne correspond pas au manifeste glTF.")
    return decoded


def _check_bound(value: Any, expected: Sequence[float], label: str) -> None:
    bounds = _require_array(value, label)
    if len(bounds) != 3:
        raise GltfRasterizerError(f"{label} doit contenir trois nombres.")
    parsed = [_finite_number(component, label) for component in bounds]
    if parsed != list(expected):
        raise GltfRasterizerError(f"{label} ne correspond pas aux données du buffer.")


def _parse_mesh(document: Any) -> tuple[list[tuple[int, int, int]], list[tuple[int, int, int]]]:
    root = _require_keys(
        document,
        "Le glTF",
        {"asset", "scene", "scenes", "nodes", "meshes", "buffers", "bufferViews", "accessors"},
    )
    asset = _require_keys(root["asset"], "asset", {"version"}, {"generator"})
    if asset["version"] != _GLTF_VERSION:
        raise GltfRasterizerError("Seule la version glTF 2.0 est prise en charge.")
    if "generator" in asset and (not isinstance(asset["generator"], str) or len(asset["generator"]) > 256):
        raise GltfRasterizerError("asset.generator est hors profil.")
    if _require_int(root["scene"], "scene", 0, 0) != 0:
        raise GltfRasterizerError("La scène par défaut doit être la scène 0.")

    scenes = _require_array(root["scenes"], "scenes")
    nodes = _require_array(root["nodes"], "nodes")
    meshes = _require_array(root["meshes"], "meshes")
    buffers = _require_array(root["buffers"], "buffers")
    views = _require_array(root["bufferViews"], "bufferViews")
    accessors = _require_array(root["accessors"], "accessors")
    if (len(scenes), len(nodes), len(meshes), len(buffers), len(views), len(accessors)) != (1, 1, 1, 1, 2, 2):
        raise GltfRasterizerError("Le profil exige scène, node, mesh et buffer uniques avec deux views/accessors.")

    scene = _require_keys(scenes[0], "scenes[0]", {"nodes"})
    scene_nodes = _require_array(scene["nodes"], "scenes[0].nodes")
    if len(scene_nodes) != 1 or _require_int(scene_nodes[0], "scenes[0].nodes[0]", 0, 0) != 0:
        raise GltfRasterizerError("La scène doit référencer uniquement le node 0.")
    node = _require_keys(nodes[0], "nodes[0]", {"mesh"})
    if _require_int(node["mesh"], "nodes[0].mesh", 0, 0) != 0:
        raise GltfRasterizerError("Le node doit référencer uniquement le mesh 0.")

    mesh = _require_keys(meshes[0], "meshes[0]", {"primitives"})
    primitives = _require_array(mesh["primitives"], "meshes[0].primitives")
    if len(primitives) != 1:
        raise GltfRasterizerError("Le profil exige exactement une primitive.")
    primitive = _require_keys(primitives[0], "primitive", {"attributes", "indices", "mode"})
    attributes = _require_keys(primitive["attributes"], "primitive.attributes", {"POSITION"})
    if _require_int(attributes["POSITION"], "attributes.POSITION", 0, 0) != 0:
        raise GltfRasterizerError("La primitive doit référencer uniquement l'accessor POSITION 0.")
    if _require_int(primitive["indices"], "primitive.indices", 1, 1) != 1:
        raise GltfRasterizerError("La primitive doit référencer uniquement l'accessor indices 1.")
    if _require_int(primitive["mode"], "primitive.mode", _TRIANGLES_MODE, _TRIANGLES_MODE) != _TRIANGLES_MODE:
        raise GltfRasterizerError("Seules les primitives TRIANGLES sont prises en charge.")

    binary = _decode_buffer(buffers[0])
    position_view = _require_keys(views[0], "bufferViews[0]", {"buffer", "byteOffset", "byteLength", "target"})
    index_view = _require_keys(views[1], "bufferViews[1]", {"buffer", "byteOffset", "byteLength", "target"})
    if _require_int(position_view["buffer"], "bufferViews[0].buffer", 0, 0) != 0:
        raise GltfRasterizerError("bufferViews[0] doit référencer le buffer 0.")
    if _require_int(index_view["buffer"], "bufferViews[1].buffer", 0, 0) != 0:
        raise GltfRasterizerError("bufferViews[1] doit référencer le buffer 0.")
    position_offset = _require_int(position_view["byteOffset"], "bufferViews[0].byteOffset", 0, _MAX_BUFFER_BYTES)
    position_length = _require_int(position_view["byteLength"], "bufferViews[0].byteLength", 1, _MAX_BUFFER_BYTES)
    index_offset = _require_int(index_view["byteOffset"], "bufferViews[1].byteOffset", 0, _MAX_BUFFER_BYTES)
    index_length = _require_int(index_view["byteLength"], "bufferViews[1].byteLength", 1, _MAX_BUFFER_BYTES)
    if _require_int(position_view["target"], "bufferViews[0].target", _ARRAY_BUFFER_TARGET, _ARRAY_BUFFER_TARGET) != _ARRAY_BUFFER_TARGET:
        raise GltfRasterizerError("bufferViews[0] doit être une source de positions.")
    if _require_int(index_view["target"], "bufferViews[1].target", _ELEMENT_ARRAY_BUFFER_TARGET, _ELEMENT_ARRAY_BUFFER_TARGET) != _ELEMENT_ARRAY_BUFFER_TARGET:
        raise GltfRasterizerError("bufferViews[1] doit être une source d'indices.")
    if position_offset != 0 or position_offset % 4:
        raise GltfRasterizerError("bufferViews[0] doit démarrer à l'offset aligné zéro.")
    if index_offset != position_length or index_offset % 4:
        raise GltfRasterizerError("bufferViews[1] doit suivre les positions à un offset multiple de quatre.")
    if index_offset + index_length != len(binary) or position_length % 12 or index_length % 2:
        raise GltfRasterizerError("Les plages des bufferViews ne couvrent pas exactement les composants alignés.")

    position_accessor = _require_keys(
        accessors[0], "accessors[0]", {"bufferView", "componentType", "count", "type", "min", "max"}
    )
    index_accessor = _require_keys(
        accessors[1], "accessors[1]", {"bufferView", "componentType", "count", "type"}
    )
    if _require_int(position_accessor["bufferView"], "accessors[0].bufferView", 0, 0) != 0:
        raise GltfRasterizerError("L'accessor POSITION doit référencer bufferView 0.")
    if _require_int(position_accessor["componentType"], "accessors[0].componentType", _FLOAT32_COMPONENT_TYPE, _FLOAT32_COMPONENT_TYPE) != _FLOAT32_COMPONENT_TYPE:
        raise GltfRasterizerError("Les positions doivent être des float32.")
    vertex_count = _require_int(position_accessor["count"], "accessors[0].count", 3, _MAX_VERTICES)
    if position_accessor["type"] != "VEC3" or position_length != vertex_count * 12:
        raise GltfRasterizerError("L'accessor POSITION doit couvrir exactement les sommets VEC3.")
    if _require_int(index_accessor["bufferView"], "accessors[1].bufferView", 1, 1) != 1:
        raise GltfRasterizerError("L'accessor indices doit référencer bufferView 1.")
    if _require_int(index_accessor["componentType"], "accessors[1].componentType", _UINT16_COMPONENT_TYPE, _UINT16_COMPONENT_TYPE) != _UINT16_COMPONENT_TYPE:
        raise GltfRasterizerError("Les indices doivent être des uint16.")
    index_count = _require_int(index_accessor["count"], "accessors[1].count", 3, _MAX_TRIANGLES * 3)
    if index_accessor["type"] != "SCALAR" or index_count % 3 or index_length != index_count * 2:
        raise GltfRasterizerError("L'accessor indices doit contenir trois uint16 par triangle.")
    triangle_count = index_count // 3
    if not 1 <= triangle_count <= _MAX_TRIANGLES:
        raise GltfRasterizerError("Le rasteriseur accepte de 1 à 256 triangles.")

    decoded_positions = list(struct.iter_unpack("<fff", binary[position_offset : position_offset + position_length]))
    positions: list[tuple[int, int, int]] = []
    float_positions: list[tuple[float, float, float]] = []
    for point in decoded_positions:
        if any(not math.isfinite(component) or abs(component) > _MAX_COORDINATE_ABS for component in point):
            raise GltfRasterizerError("Chaque coordonnée doit être finie et comprise entre -1 000 000 et 1 000 000.")
        float_point = (float(point[0]), float(point[1]), float(point[2]))
        float_positions.append(float_point)
        positions.append(tuple(round(component * _Q) for component in float_point))

    minimum = [min(point[axis] for point in float_positions) for axis in range(3)]
    maximum = [max(point[axis] for point in float_positions) for axis in range(3)]
    _check_bound(position_accessor["min"], minimum, "accessors[0].min")
    _check_bound(position_accessor["max"], maximum, "accessors[0].max")

    indices = [item[0] for item in struct.iter_unpack("<H", binary[index_offset : index_offset + index_length])]
    if any(index >= vertex_count for index in indices):
        raise GltfRasterizerError("Le buffer d'indices référence un sommet absent.")
    triangles = [tuple(indices[offset : offset + 3]) for offset in range(0, len(indices), 3)]
    for a, b, c in triangles:
        p0, p1, p2 = positions[a], positions[b], positions[c]
        e1 = tuple(p1[axis] - p0[axis] for axis in range(3))
        e2 = tuple(p2[axis] - p0[axis] for axis in range(3))
        normal = (
            e1[1] * e2[2] - e1[2] * e2[1],
            e1[2] * e2[0] - e1[0] * e2[2],
            e1[0] * e2[1] - e1[1] * e2[0],
        )
        if normal == (0, 0, 0):
            raise GltfRasterizerError("Les triangles dégénérés sont hors profil.")
    return positions, triangles


def _round_div(numerator: int, denominator: int) -> int:
    if denominator <= 0:
        raise GltfRasterizerError("Échelle de projection invalide.")
    if numerator < 0:
        return -((-numerator + denominator // 2) // denominator)
    return (numerator + denominator // 2) // denominator


def _center_and_radius(positions: Sequence[tuple[int, int, int]]) -> tuple[tuple[int, int, int], int]:
    low = tuple(min(point[axis] for point in positions) for axis in range(3))
    high = tuple(max(point[axis] for point in positions) for axis in range(3))
    center = tuple((low[axis] + high[axis]) // 2 for axis in range(3))
    radius_squared = max(
        sum((point[axis] - center[axis]) ** 2 for axis in range(3)) for point in positions
    )
    radius = math.isqrt(radius_squared)
    if radius * radius < radius_squared:
        radius += 1
    if radius == 0:
        raise GltfRasterizerError("Le maillage doit occuper un volume non nul.")
    return center, radius


def _face_normal(a: Sequence[int], b: Sequence[int], c: Sequence[int]) -> tuple[int, int, int]:
    e1 = tuple(b[axis] - a[axis] for axis in range(3))
    e2 = tuple(c[axis] - a[axis] for axis in range(3))
    return (
        e1[1] * e2[2] - e1[2] * e2[1],
        e1[2] * e2[0] - e1[0] * e2[2],
        e1[0] * e2[1] - e1[1] * e2[0],
    )


def _project(
    positions: Sequence[tuple[int, int, int]], center: Sequence[int], radius: int, cosine: int, sine: int
) -> list[tuple[int, int, int]]:
    projected: list[tuple[int, int, int]] = []
    for point in positions:
        dx, dy, dz = (point[axis] - center[axis] for axis in range(3))
        camera_x = _round_div(dx * cosine + dz * sine, _Q)
        depth = _round_div(-dx * sine + dz * cosine, _Q)
        pixel_x = _FRAME_CENTER + _round_div(camera_x * _FIT_RADIUS_PIXELS, radius)
        pixel_y = _FRAME_CENTER - _round_div(dy * _FIT_RADIUS_PIXELS, radius)
        projected.append((pixel_x, pixel_y, depth))
    return projected


def _edge(a: tuple[int, int, int], b: tuple[int, int, int], x: int, y: int) -> int:
    return (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])


def _top_left(a: tuple[int, int, int], b: tuple[int, int, int]) -> bool:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    return dy < 0 or (dy == 0 and dx > 0)


def _shade(normal: Sequence[int], cosine: int, sine: int) -> tuple[int, int, int]:
    nx, ny, nz = normal
    rotated_x = _round_div(nx * cosine + nz * sine, _Q)
    rotated_z = _round_div(-nx * sine + nz * cosine, _Q)
    magnitude = abs(rotated_x) + abs(ny) + abs(rotated_z)
    if magnitude == 0:
        raise GltfRasterizerError("Une normale de triangle est nulle.")
    light = abs(rotated_x + 2 * ny + 3 * rotated_z)
    illumination_q = min(_Q, (light * _Q) // (3 * magnitude))
    brightness = 72 + (183 * illumination_q) // _Q
    return tuple((component * brightness) // 255 for component in _FACE_BASE_RGB)


def _draw_frame(
    positions: Sequence[tuple[int, int, int]],
    triangles: Sequence[tuple[int, int, int]],
    normals: Sequence[tuple[int, int, int]],
    center: Sequence[int],
    radius: int,
    cosine: int,
    sine: int,
) -> bytes:
    projected = _project(positions, center, radius, cosine, sine)
    pixels = bytearray(_BACKGROUND_RGB * (_WIDTH * _HEIGHT))
    depth_buffer: list[int | None] = [None] * (_WIDTH * _HEIGHT)
    candidates = 0

    for triangle, normal in zip(triangles, normals):
        projected_vertices = [projected[index] for index in triangle]
        vertices = [(vertex[0] * 2, vertex[1] * 2, vertex[2]) for vertex in projected_vertices]
        area = _edge(vertices[0], vertices[1], vertices[2][0], vertices[2][1])
        if area == 0:
            continue
        if area < 0:
            vertices[1], vertices[2] = vertices[2], vertices[1]
            area = -area
        min_x = max(0, min(vertex[0] for vertex in vertices) // 2)
        max_x = min(_WIDTH - 1, (max(vertex[0] for vertex in vertices) - 1) // 2)
        min_y = max(0, min(vertex[1] for vertex in vertices) // 2)
        max_y = min(_HEIGHT - 1, (max(vertex[1] for vertex in vertices) - 1) // 2)
        if min_x > max_x or min_y > max_y:
            continue
        box_candidates = (max_x - min_x + 1) * (max_y - min_y + 1)
        candidates += box_candidates
        if candidates > _MAX_PIXEL_CANDIDATES:
            raise GltfRasterizerError("Une frame dépasse 500 000 pixels candidats testés.")

        color = _shade(normal, cosine, sine)
        color_bytes = bytes(color)
        v0, v1, v2 = vertices
        z0, z1, z2 = v0[2], v1[2], v2[2]
        top_left_edges = (_top_left(v1, v2), _top_left(v2, v0), _top_left(v0, v1))
        for y in range(min_y, max_y + 1):
            sample_y = y * 2 + 1
            for x in range(min_x, max_x + 1):
                sample_x = x * 2 + 1
                # Doubled integer coordinates represent exact half-pixel centres.
                w0 = _edge(v1, v2, sample_x, sample_y)
                w1 = _edge(v2, v0, sample_x, sample_y)
                w2 = _edge(v0, v1, sample_x, sample_y)
                if (
                    w0 < 0 or (w0 == 0 and not top_left_edges[0])
                    or w1 < 0 or (w1 == 0 and not top_left_edges[1])
                    or w2 < 0 or (w2 == 0 and not top_left_edges[2])
                ):
                    continue
                z = _round_div(w0 * z0 + w1 * z1 + w2 * z2, area)
                slot = y * _WIDTH + x
                old_depth = depth_buffer[slot]
                if old_depth is not None and z <= old_depth:
                    continue
                depth_buffer[slot] = z
                offset = slot * 3
                pixels[offset : offset + 3] = color_bytes

    raw = bytearray()
    stride = _WIDTH * 3
    for y in range(_HEIGHT):
        raw.append(0)  # PNG filter: None.
        raw.extend(pixels[y * stride : (y + 1) * stride])
    try:
        compressed = zlib.compress(bytes(raw), level=6)
    except Exception as exc:
        raise GltfRasterizerError("Impossible d'encoder une frame PNG.") from exc
    png = _encode_png_chunk(b"IHDR", struct.pack(">IIBBBBB", _WIDTH, _HEIGHT, 8, 2, 0, 0, 0))
    png = _PNG_SIGNATURE + png + _encode_png_chunk(b"IDAT", compressed) + _encode_png_chunk(b"IEND", b"")
    if len(png) > _MAX_PNG_BYTES:
        raise GltfRasterizerError("Une image PNG dépasse la limite de 512 Kio.")
    return png


def _encode_png_chunk(kind: bytes, data: bytes) -> bytes:
    checksum = binascii.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def _rasterize_all(positions: Sequence[tuple[int, int, int]], triangles: Sequence[tuple[int, int, int]]) -> tuple[bytes, ...]:
    center, radius = _center_and_radius(positions)
    normals = tuple(_face_normal(positions[a], positions[b], positions[c]) for a, b, c in triangles)
    frames: list[bytes] = []
    total_bytes = 0
    for cosine, sine in _ORBIT_COS_SIN:
        frame = _draw_frame(positions, triangles, normals, center, radius, cosine, sine)
        total_bytes += len(frame)
        if total_bytes > _MAX_BATCH_BYTES:
            raise GltfRasterizerError("La séquence PNG dépasse la limite totale de 12 Mio.")
        frames.append(frame)
    if len(frames) != _FRAME_COUNT:
        raise GltfRasterizerError("Le rasteriseur n'a pas produit exactement 24 frames.")
    return tuple(frames)


def _render_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, AdapterOutputBatch]:
    del context
    if not isinstance(parameters, Mapping) or parameters:
        raise GltfRasterizerError("Cette opération n'accepte aucun paramètre libre.")
    if not isinstance(inputs, Mapping) or set(inputs) != {"gltf"}:
        raise GltfRasterizerError("Le contrat exige uniquement le port d'entrée gltf.")
    readers = inputs.get("gltf")
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise GltfRasterizerError("Le rendu exige exactement un artefact glTF.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise GltfRasterizerError("Le lecteur de l'artefact glTF est invalide.")

    document = _decode_json(_read_bounded(reader))
    positions, triangles = _parse_mesh(document)
    frames = _rasterize_all(positions, triangles)
    # Materialize all outputs before returning; the runtime only starts staging
    # after this batch exists. Each tuple contains one artifact's PNG byte chunk.
    streams = tuple((frame,) for frame in frames)
    return {"frames": AdapterOutputBatch(streams=streams)}
