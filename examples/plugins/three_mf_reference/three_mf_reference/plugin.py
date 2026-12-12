"""Bounded standard-library 3MF Core mesh ↔ embedded glTF adapter.

This opt-in plugin accepts only one closed, outward-oriented triangle mesh.
It does not repair geometry, resolve resources, infer units, render, or certify
that a mesh is printable or free of self-intersections.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import math
import re
import struct
import zipfile
import zlib
import xml.etree.ElementTree as ET
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_GLTF_TO_3MF = "scene3d.synthesize.embedded-gltf-to-3mf-core"
OP_3MF_TO_GLTF = "scene3d.analyze.3mf-core-to-embedded-gltf"

_GLTF_VERSION = "2.0"
_GLTF_LIMIT = 8 * 1024 * 1024
_BUFFER_LIMIT = 4 * 1024 * 1024
_ZIP_LIMIT = 8 * 1024 * 1024
_MODEL_XML_LIMIT = 8 * 1024 * 1024
_SMALL_XML_LIMIT = 16 * 1024
_READ_CHUNK = 64 * 1024
_MIN_MESH_ITEMS = 4
_MAX_MESH_ITEMS = 10_000
_MAX_METERS = 1_000_000.0
_MAX_MILLIMETERS = 1_000_000_000.0
_DATA_URI = "data:application/octet-stream;base64,"
_POSITION_COMPONENT = 5126
_INDEX_COMPONENT = 5123
_ARRAY_BUFFER = 34962
_ELEMENT_ARRAY_BUFFER = 34963
_TRIANGLES = 4

_CORE_NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
_CONTENT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_START_PART_REL = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
_MODEL_CONTENT_TYPE = "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"
_RELS_CONTENT_TYPE = "application/vnd.openxmlformats-package.relationships+xml"
_PARTS = ("[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model")
_UNITS_TO_METERS = {
    "micron": 0.000001,
    "millimeter": 0.001,
    "centimeter": 0.01,
    "inch": 0.0254,
    "foot": 0.3048,
    "meter": 1.0,
}
_INTEGER = re.compile(r"(?:0|[1-9][0-9]*)\Z")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")


class ThreeMFAdapterError(ValueError):
    """An artifact does not satisfy the declared 3MF/glTF mesh profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return explicitly registered handlers without probing or importing tools."""

    return {
        OP_GLTF_TO_3MF: _gltf_to_3mf_handler,
        OP_3MF_TO_GLTF: _three_mf_to_gltf_handler,
    }


def _one_input(inputs: Mapping[str, Sequence[AdapterInput]], port: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port}:
        raise ThreeMFAdapterError("Les ports d'entrée ne correspondent pas au contrat 3MF/glTF.")
    readers = inputs.get(port)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise ThreeMFAdapterError("Cette opération exige exactement un artefact d'entrée.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise ThreeMFAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _read_limited(reader: AdapterInput, maximum: int, label: str) -> bytes:
    data = bytearray()
    while True:
        amount = min(_READ_CHUNK, maximum + 1 - len(data))
        if amount <= 0:
            raise ThreeMFAdapterError(f"{label} dépasse son plafond d'octets.")
        try:
            block = reader.read(amount)
        except Exception as exc:
            raise ThreeMFAdapterError(f"La lecture de {label} a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > amount:
            raise ThreeMFAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not block:
            return bytes(data)
        data.extend(block)
        if len(data) > maximum:
            raise ThreeMFAdapterError(f"{label} dépasse son plafond d'octets.")


def _chunks(data: bytes) -> Iterable[bytes]:
    for offset in range(0, len(data), _READ_CHUNK):
        yield data[offset : offset + _READ_CHUNK]


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise ThreeMFAdapterError("Cette opération n'accepte aucun paramètre libre ou chemin externe.")


def _json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ThreeMFAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _json_constant(value: str) -> None:
    raise ThreeMFAdapterError(f"La constante JSON {value} n'est pas finie.")


def _json(data: bytes) -> Any:
    try:
        return json.loads(
            data.decode("utf-8"), object_pairs_hook=_json_object, parse_constant=_json_constant
        )
    except ThreeMFAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ThreeMFAdapterError("Le glTF doit être un document JSON UTF-8 pris en charge.") from exc


def _obj(
    value: Any,
    label: str,
    required: set[str],
    optional: set[str] | frozenset[str] = frozenset(),
) -> dict[str, Any]:
    if not isinstance(value, dict) or not required.issubset(value) or not set(value).issubset(required | set(optional)):
        raise ThreeMFAdapterError(f"{label} ne correspond pas au sous-ensemble déclaré.")
    return value


def _array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise ThreeMFAdapterError(f"{label} doit être une liste JSON.")
    return value


def _integer(value: Any, label: str, low: int, high: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ThreeMFAdapterError(f"{label} est hors limites ou n'est pas un entier.")
    return value


def _finite(value: Any, label: str) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ThreeMFAdapterError(f"{label} doit être un nombre JSON fini.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ThreeMFAdapterError(f"{label} ne peut pas être représenté par un nombre fini.") from exc
    if not math.isfinite(result):
        raise ThreeMFAdapterError(f"{label} doit être fini.")
    return result


def _decode_mesh_buffer(value: dict[str, Any]) -> bytes:
    uri = value.get("uri")
    if not isinstance(uri, str) or not uri.startswith(_DATA_URI):
        raise ThreeMFAdapterError("Seul un buffer base64 embedded data:application/octet-stream est accepté.")
    payload = uri[len(_DATA_URI) :]
    if len(payload) > 4 * ((_BUFFER_LIMIT + 2) // 3):
        raise ThreeMFAdapterError("Le buffer base64 dépasse le plafond glTF.")
    try:
        binary = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ThreeMFAdapterError("Le buffer glTF embedded contient du base64 invalide.") from exc
    if not binary or len(binary) > _BUFFER_LIMIT or base64.b64encode(binary).decode("ascii") != payload:
        raise ThreeMFAdapterError("Le buffer glTF doit être base64 canonique et mesurer de 1 à 4 Mio.")
    return binary


def _decode_gltf(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    if not data or len(data) > _GLTF_LIMIT:
        raise ThreeMFAdapterError("Le glTF doit contenir au plus 8 Mio.")
    doc = _obj(
        _json(data), "Le glTF",
        {"accessors", "asset", "bufferViews", "buffers", "meshes", "nodes", "scene", "scenes"},
    )
    asset = _obj(doc["asset"], "asset", {"version"}, {"generator"})
    if asset["version"] != _GLTF_VERSION or (
        "generator" in asset and (not isinstance(asset["generator"], str) or len(asset["generator"]) > 256)
    ):
        raise ThreeMFAdapterError("Seul le profil glTF 2.0 déclaré est accepté.")
    if _integer(doc["scene"], "scene", 0, 0) != 0:
        raise ThreeMFAdapterError("La scène par défaut doit être la scène 0.")
    scenes, nodes, meshes = (_array(doc[key], key) for key in ("scenes", "nodes", "meshes"))
    buffers, views, accessors = (_array(doc[key], key) for key in ("buffers", "bufferViews", "accessors"))
    if (len(scenes), len(nodes), len(meshes), len(buffers), len(views), len(accessors)) != (1, 1, 1, 1, 2, 2):
        raise ThreeMFAdapterError("Le profil exige une scène, node, mesh, buffer, deux views et deux accessors.")
    scene = _obj(scenes[0], "scenes[0]", {"nodes"})
    scene_nodes = _array(scene["nodes"], "scenes[0].nodes")
    if len(scene_nodes) != 1 or _integer(scene_nodes[0], "scene node", 0, 0) != 0:
        raise ThreeMFAdapterError("La scène doit référencer uniquement le node 0.")
    node = _obj(nodes[0], "nodes[0]", {"mesh"})
    if _integer(node["mesh"], "nodes[0].mesh", 0, 0) != 0:
        raise ThreeMFAdapterError("Le node doit référencer uniquement le mesh 0.")
    mesh = _obj(meshes[0], "meshes[0]", {"primitives"})
    primitives = _array(mesh["primitives"], "mesh.primitives")
    if len(primitives) != 1:
        raise ThreeMFAdapterError("Le profil exige exactement une primitive.")
    primitive = _obj(primitives[0], "primitive", {"attributes", "indices", "mode"})
    attributes = _obj(primitive["attributes"], "attributes", {"POSITION"})
    if _integer(attributes["POSITION"], "POSITION accessor", 0, 0) != 0:
        raise ThreeMFAdapterError("La primitive doit référencer uniquement POSITION accessor 0.")
    if _integer(primitive["indices"], "indices accessor", 1, 1) != 1 or _integer(
        primitive["mode"], "primitive.mode", _TRIANGLES, _TRIANGLES
    ) != _TRIANGLES:
        raise ThreeMFAdapterError("Le mesh doit être une primitive TRIANGLES avec indices accessor 1.")

    buffer_decl = _obj(buffers[0], "buffers[0]", {"uri", "byteLength"})
    raw = _decode_mesh_buffer(buffer_decl)
    if _integer(buffer_decl["byteLength"], "buffers[0].byteLength", 1, _BUFFER_LIMIT) != len(raw):
        raise ThreeMFAdapterError("La longueur du buffer ne correspond pas à byteLength.")
    position_view = _obj(views[0], "bufferViews[0]", {"buffer", "byteOffset", "byteLength", "target"})
    index_view = _obj(views[1], "bufferViews[1]", {"buffer", "byteOffset", "byteLength", "target"})
    if _integer(position_view["buffer"], "position.buffer", 0, 0) != 0 or _integer(
        index_view["buffer"], "indices.buffer", 0, 0
    ) != 0:
        raise ThreeMFAdapterError("Les buffer views doivent référencer le buffer 0.")
    pos_offset = _integer(position_view["byteOffset"], "position.byteOffset", 0, _BUFFER_LIMIT)
    pos_size = _integer(position_view["byteLength"], "position.byteLength", 1, _BUFFER_LIMIT)
    idx_offset = _integer(index_view["byteOffset"], "indices.byteOffset", 0, _BUFFER_LIMIT)
    idx_size = _integer(index_view["byteLength"], "indices.byteLength", 1, _BUFFER_LIMIT)
    if _integer(position_view["target"], "position.target", _ARRAY_BUFFER, _ARRAY_BUFFER) != _ARRAY_BUFFER or _integer(
        index_view["target"], "indices.target", _ELEMENT_ARRAY_BUFFER, _ELEMENT_ARRAY_BUFFER
    ) != _ELEMENT_ARRAY_BUFFER:
        raise ThreeMFAdapterError("Les buffer views doivent cibler ARRAY_BUFFER et ELEMENT_ARRAY_BUFFER.")
    if pos_offset != 0 or pos_size % 12 or idx_offset != pos_size or idx_offset % 4 or idx_size % 2:
        raise ThreeMFAdapterError("Les buffer views doivent être contiguës et alignées au profil.")
    if idx_offset + idx_size != len(raw):
        raise ThreeMFAdapterError("Les buffer views doivent couvrir exactement le buffer embedded.")
    pos_accessor = _obj(accessors[0], "accessors[0]", {"bufferView", "componentType", "count", "type", "min", "max"})
    idx_accessor = _obj(accessors[1], "accessors[1]", {"bufferView", "componentType", "count", "type"})
    if _integer(pos_accessor["bufferView"], "position.bufferView", 0, 0) != 0 or _integer(
        pos_accessor["componentType"], "position.componentType", _POSITION_COMPONENT, _POSITION_COMPONENT
    ) != _POSITION_COMPONENT:
        raise ThreeMFAdapterError("POSITION doit utiliser des float32 dans bufferView 0.")
    vertex_count = _integer(pos_accessor["count"], "position.count", _MIN_MESH_ITEMS, _MAX_MESH_ITEMS)
    if pos_accessor["type"] != "VEC3" or pos_size != vertex_count * 12:
        raise ThreeMFAdapterError("POSITION doit contenir exactement ses sommets VEC3.")
    if _integer(idx_accessor["bufferView"], "indices.bufferView", 1, 1) != 1 or _integer(
        idx_accessor["componentType"], "indices.componentType", _INDEX_COMPONENT, _INDEX_COMPONENT
    ) != _INDEX_COMPONENT:
        raise ThreeMFAdapterError("Les indices doivent être des uint16 dans bufferView 1.")
    index_count = _integer(idx_accessor["count"], "indices.count", 3 * _MIN_MESH_ITEMS, 3 * _MAX_MESH_ITEMS)
    if idx_accessor["type"] != "SCALAR" or index_count % 3 or idx_size != index_count * 2:
        raise ThreeMFAdapterError("L'accessor indices doit contenir trois uint16 par triangle.")
    triangle_count = index_count // 3
    if not _MIN_MESH_ITEMS <= triangle_count <= _MAX_MESH_ITEMS:
        raise ThreeMFAdapterError("Le profil 3MF exige de 4 à 10 000 triangles.")

    vertices = list(struct.iter_unpack("<fff", raw[pos_offset : pos_offset + pos_size]))
    if any(not math.isfinite(c) or abs(c) > _MAX_METERS for point in vertices for c in point):
        raise ThreeMFAdapterError("Une position glTF est non finie ou dépasse ±1 000 000 mètres.")
    actual_min = [min(point[axis] for point in vertices) for axis in range(3)]
    actual_max = [max(point[axis] for point in vertices) for axis in range(3)]
    _bounds(pos_accessor["min"], actual_min, "accessors[0].min")
    _bounds(pos_accessor["max"], actual_max, "accessors[0].max")
    flat = [item[0] for item in struct.iter_unpack("<H", raw[idx_offset : idx_offset + idx_size])]
    if any(index >= vertex_count for index in flat):
        raise ThreeMFAdapterError("Un indice glTF référence un sommet absent.")
    faces = [tuple(flat[i : i + 3]) for i in range(0, len(flat), 3)]
    if any(len(set(face)) != 3 for face in faces):
        raise ThreeMFAdapterError("Les triangles dégénérés par indices répétés sont hors profil.")
    return vertices, faces


def _bounds(value: Any, expected: Sequence[float], label: str) -> None:
    if not isinstance(value, list) or len(value) != 3:
        raise ThreeMFAdapterError(f"{label} doit contenir trois valeurs.")
    actual = [_finite(component, label) for component in value]
    if actual != list(expected):
        raise ThreeMFAdapterError(f"{label} ne correspond pas aux positions du buffer.")


def _float32(point: Sequence[float], label: str) -> tuple[float, float, float]:
    try:
        packed = struct.pack("<fff", *point)
    except (OverflowError, struct.error) as exc:
        raise ThreeMFAdapterError(f"{label} ne peut pas être quantifiée en float32.") from exc
    result = struct.unpack("<fff", packed)
    if any(not math.isfinite(v) or abs(v) > _MAX_METERS for v in result):
        raise ThreeMFAdapterError(f"{label} sort des limites après quantification float32.")
    return result


def _validate_mesh(vertices: Sequence[tuple[float, float, float]], faces: Sequence[tuple[int, int, int]]) -> None:
    if not _MIN_MESH_ITEMS <= len(vertices) <= _MAX_MESH_ITEMS:
        raise ThreeMFAdapterError("Le profil 3MF exige de 4 à 10 000 sommets.")
    if not _MIN_MESH_ITEMS <= len(faces) <= _MAX_MESH_ITEMS:
        raise ThreeMFAdapterError("Le profil 3MF exige de 4 à 10 000 triangles.")

    edge_incidents: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    face_adjacency: list[list[int]] = [[] for _ in faces]
    for face_number, face in enumerate(faces):
        if len(face) != 3 or len(set(face)) != 3 or any(
            not isinstance(i, int) or isinstance(i, bool) or i < 0 or i >= len(vertices) for i in face
        ):
            raise ThreeMFAdapterError("Une face contient des indices invalides ou répétés.")
        a, b, c = (vertices[i] for i in face)
        ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
        normal = (
            ab[1] * ac[2] - ab[2] * ac[1],
            ab[2] * ac[0] - ab[0] * ac[2],
            ab[0] * ac[1] - ab[1] * ac[0],
        )
        if not all(math.isfinite(v) for v in normal) or normal == (0.0, 0.0, 0.0):
            raise ThreeMFAdapterError("Les faces dégénérées ou non finies sont hors profil.")
        for start, end in ((face[0], face[1]), (face[1], face[2]), (face[2], face[0])):
            edge = (min(start, end), max(start, end))
            direction = 1 if start < end else -1
            edge_incidents[edge].append((face_number, direction))

    for edge, incidents in edge_incidents.items():
        if len(incidents) != 2 or incidents[0][1] == incidents[1][1]:
            raise ThreeMFAdapterError("Chaque arête doit avoir exactement deux faces de directions opposées.")
        first, second = incidents[0][0], incidents[1][0]
        face_adjacency[first].append(second)
        face_adjacency[second].append(first)

    seen: set[int] = set()
    for seed in range(len(faces)):
        if seed in seen:
            continue
        component: list[int] = []
        queue = deque([seed])
        seen.add(seed)
        while queue:
            current = queue.popleft()
            component.append(current)
            for neighbor in face_adjacency[current]:
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append(neighbor)
        reference = vertices[faces[component[0]][0]]
        volume_terms: list[float] = []
        for face_number in component:
            a, b, c = (vertices[index] for index in faces[face_number])
            ar = tuple(a[i] - reference[i] for i in range(3))
            br = tuple(b[i] - reference[i] for i in range(3))
            cr = tuple(c[i] - reference[i] for i in range(3))
            cross = (br[1] * cr[2] - br[2] * cr[1], br[2] * cr[0] - br[0] * cr[2], br[0] * cr[1] - br[1] * cr[0])
            volume_terms.append((ar[0] * cross[0] + ar[1] * cross[1] + ar[2] * cross[2]) / 6.0)
        volume = math.fsum(volume_terms)
        if not math.isfinite(volume) or volume <= 0.0:
            raise ThreeMFAdapterError(
                "Chaque composante edge-connected doit avoir un volume signé positif; les coques négatives de cavités internes sont hors profil."
            )


def _make_gltf(vertices: Sequence[tuple[float, float, float]], faces: Sequence[tuple[int, int, int]]) -> bytes:
    _validate_mesh(vertices, faces)
    positions = bytearray()
    for point in vertices:
        if any(not math.isfinite(v) or abs(v) > _MAX_METERS for v in point):
            raise ThreeMFAdapterError("Une position glTF dépasse ±1 000 000 mètres.")
        positions.extend(struct.pack("<fff", *point))
    indices = bytearray()
    for face in faces:
        indices.extend(struct.pack("<HHH", *face))
    binary = bytes(positions + indices)
    if len(binary) > _BUFFER_LIMIT:
        raise ThreeMFAdapterError("Le buffer glTF embedded dépasse 4 Mio.")
    doc = {
        "accessors": [
            {"bufferView": 0, "componentType": _POSITION_COMPONENT, "count": len(vertices), "type": "VEC3",
             "min": [min(p[a] for p in vertices) for a in range(3)],
             "max": [max(p[a] for p in vertices) for a in range(3)]},
            {"bufferView": 1, "componentType": _INDEX_COMPONENT, "count": len(faces) * 3, "type": "SCALAR"},
        ],
        "asset": {"version": _GLTF_VERSION, "generator": "OWOW 3MF Core mesh adapter 0.1.0"},
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(positions), "target": _ARRAY_BUFFER},
            {"buffer": 0, "byteOffset": len(positions), "byteLength": len(indices), "target": _ELEMENT_ARRAY_BUFFER},
        ],
        "buffers": [{"uri": _DATA_URI + base64.b64encode(binary).decode("ascii"), "byteLength": len(binary)}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "mode": _TRIANGLES}]}],
        "nodes": [{"mesh": 0}], "scene": 0, "scenes": [{"nodes": [0]}],
    }
    result = json.dumps(doc, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(result) > _GLTF_LIMIT:
        raise ThreeMFAdapterError("Le document glTF dépasse 8 Mio.")
    return result


def _zip_parts(data: bytes) -> dict[str, bytes]:
    if not data or len(data) > _ZIP_LIMIT:
        raise ThreeMFAdapterError("Le conteneur 3MF doit contenir de 1 à 8 Mio.")
    # Validate a single, non-ZIP64 EOCD and its central-directory boundaries.
    eocd = data.rfind(b"PK\x05\x06")
    if eocd < 0 or eocd + 22 > len(data):
        raise ThreeMFAdapterError("Le conteneur OPC ZIP est incomplet.")
    sig, disk, cd_disk, disk_count, total_count, cd_size, cd_offset, comment_len = struct.unpack_from("<4s4H2LH", data, eocd)
    if sig != b"PK\x05\x06" or comment_len != 0 or eocd + 22 != len(data):
        raise ThreeMFAdapterError("Le ZIP doit avoir une fin canonique sans commentaire ni données ajoutées.")
    if disk or cd_disk or disk_count != 3 or total_count != 3 or cd_offset + cd_size != eocd:
        raise ThreeMFAdapterError("Le ZIP doit contenir exactement trois membres non fractionnés.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data), mode="r", allowZip64=False)
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if len(infos) != 3 or len(set(names)) != 3 or set(names) != set(_PARTS):
            raise ThreeMFAdapterError("Le package OPC doit contenir exactement les trois parties déclarées, sans doublon.")
        if archive.comment or archive.start_dir != cd_offset:
            raise ThreeMFAdapterError("Le répertoire central ZIP est hors profil.")
        central_cursor = cd_offset
        for info in infos:
            if central_cursor + 46 > eocd:
                raise ThreeMFAdapterError("Un enregistrement du répertoire central ZIP est tronqué.")
            central = struct.unpack_from("<4s6H3I5H2I", data, central_cursor)
            (
                central_sig, _made_by, _needed, flags, method, _time, _date,
                crc, comp_size, file_size, name_len, extra_len, comment_len,
                disk_start, _internal_attr, _external_attr, local_offset,
            ) = central
            name_start = central_cursor + 46
            name_end = name_start + name_len
            record_end = name_end + extra_len + comment_len
            try:
                expected_name = info.filename.encode("ascii")
            except UnicodeEncodeError as exc:
                raise ThreeMFAdapterError("Les noms des membres ZIP doivent être ASCII.") from exc
            if (
                central_sig != b"PK\x01\x02"
                or extra_len != 0
                or comment_len != 0
                or disk_start != 0
                or record_end > eocd
                or data[name_start:name_end] != expected_name
                or flags != info.flag_bits
                or method != info.compress_type
                or crc != info.CRC
                or comp_size != info.compress_size
                or file_size != info.file_size
                or local_offset != info.header_offset
            ):
                raise ThreeMFAdapterError("Un enregistrement central ZIP est incohérent ou contient des champs supplémentaires.")
            central_cursor = record_end
        if central_cursor != eocd or central_cursor - cd_offset != cd_size:
            raise ThreeMFAdapterError("Le répertoire central ZIP contient du padding ou des données non indexées.")
        spans: list[tuple[int, int]] = []
        for info in infos:
            if info.is_dir() or info.flag_bits != 0 or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise ThreeMFAdapterError("Répertoire, chiffrement, flags ou méthode ZIP hors profil.")
            cap = _SMALL_XML_LIMIT if info.filename != _PARTS[2] else _MODEL_XML_LIMIT
            if info.file_size < 1 or info.file_size > cap or info.compress_size > _ZIP_LIMIT:
                raise ThreeMFAdapterError("Une partie OPC dépasse son plafond déclaré.")
            if info.extra or info.comment:
                raise ThreeMFAdapterError("Champs ZIP supplémentaires ou commentaires de membre hors profil.")
            offset = info.header_offset
            if offset < 0 or offset + 30 > cd_offset:
                raise ThreeMFAdapterError("Un en-tête local ZIP est hors limites.")
            local = struct.unpack_from("<4s5H3I2H", data, offset)
            (local_sig, _needed, flags, method, _time, _date, crc, comp_size, file_size, name_len, extra_len) = local
            name_start = offset + 30
            data_start = name_start + name_len + extra_len
            if (local_sig != b"PK\x03\x04" or flags != info.flag_bits or method != info.compress_type
                    or crc != info.CRC or comp_size != info.compress_size or file_size != info.file_size
                    or extra_len != 0 or name_len != len(info.filename.encode("ascii"))
                    or data[name_start:name_start + name_len] != info.filename.encode("ascii")):
                raise ThreeMFAdapterError("Les en-têtes locaux ZIP ne correspondent pas au répertoire central.")
            end = data_start + comp_size
            if end > cd_offset:
                raise ThreeMFAdapterError("Une donnée ZIP chevauche le répertoire central.")
            spans.append((offset, end))
        spans.sort()
        if (not spans or spans[0][0] != 0 or spans[-1][1] != cd_offset
                or any(spans[index][1] != spans[index + 1][0] for index in range(len(spans) - 1))):
            raise ThreeMFAdapterError("Les membres ZIP doivent être contigus, sans chevauchement ni données cachées.")
        total_size = 0
        result: dict[str, bytes] = {}
        for info in infos:
            cap = _SMALL_XML_LIMIT if info.filename != _PARTS[2] else _MODEL_XML_LIMIT
            part = bytearray()
            with archive.open(info, "r") as stream:
                while True:
                    block = stream.read(min(_READ_CHUNK, cap + 1 - len(part)))
                    if not block:
                        break
                    part.extend(block)
                    total_size += len(block)
                    if len(part) > cap or total_size > _ZIP_LIMIT:
                        raise ThreeMFAdapterError("Le contenu décompressé OPC dépasse son plafond.")
            if len(part) != info.file_size:
                raise ThreeMFAdapterError("La taille décompressée ne correspond pas à l'en-tête ZIP.")
            result[info.filename] = bytes(part)
        archive.close()
        return result
    except ThreeMFAdapterError:
        raise
    except (zipfile.BadZipFile, EOFError, OSError, RuntimeError, ValueError, struct.error, zlib.error) as exc:
        raise ThreeMFAdapterError("Le conteneur OPC ZIP est invalide, tronqué ou son CRC est incorrect.") from exc


def _parse_xml(data: bytes, label: str) -> ET.Element:
    if not data or len(data) > (_MODEL_XML_LIMIT if label == "modèle 3MF" else _SMALL_XML_LIMIT):
        raise ThreeMFAdapterError(f"Le {label} XML dépasse son plafond.")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ThreeMFAdapterError(f"Le {label} doit être encodé en UTF-8 sans BOM.") from exc
    upper = text.upper()
    if text.startswith("\ufeff") or "<!DOCTYPE" in upper or "<!ENTITY" in upper or "&" in text:
        raise ThreeMFAdapterError(f"DTD, entités, références d'entité et BOM sont refusés dans le {label}.")
    declaration = re.match(r"\s*<\?xml\s+[^?]*\?>", text, flags=re.IGNORECASE)
    if declaration is not None:
        encoding = re.search(r"\bencoding\s*=\s*(['\"])([^'\"]+)\1", declaration.group(0), flags=re.IGNORECASE)
        if encoding is not None and encoding.group(2).lower() != "utf-8":
            raise ThreeMFAdapterError(f"Le {label} doit déclarer UTF-8 lorsqu'une déclaration XML est présente.")
    expected_namespace = {
        "modèle 3MF": _CORE_NS,
        "types de contenu OPC": _CONTENT_NS,
        "relations OPC": _REL_NS,
    }[label]
    try:
        iterator = ET.iterparse(
            io.BytesIO(data), events=("start-ns", "start", "end", "comment", "pi")
        )
        depth = 0
        for event, value in iterator:
            if event == "start-ns":
                _prefix, namespace = value
                if namespace != expected_namespace:
                    raise ThreeMFAdapterError(f"Un namespace XML additionnel ou étranger est hors profil dans {label}.")
            elif event == "start":
                depth += 1
                if depth > 16:
                    raise ThreeMFAdapterError("La profondeur XML dépasse le profil structurel borné.")
            elif event == "end":
                depth -= 1
            else:
                raise ThreeMFAdapterError(f"Commentaires et instructions de traitement XML sont hors profil dans {label}.")
        root = iterator.root
    except ThreeMFAdapterError:
        raise
    except (ET.ParseError, ValueError, RecursionError) as exc:
        raise ThreeMFAdapterError(f"Le {label} XML est mal formé.") from exc
    _element_tree_text_only(root)
    return root


def _element_tree_text_only(root: ET.Element) -> None:
    pending: list[tuple[ET.Element, int]] = [(root, 0)]
    while pending:
        element, depth = pending.pop()
        if depth > 16:
            raise ThreeMFAdapterError("La profondeur XML dépasse le profil structurel borné.")
        if not isinstance(element.tag, str):
            raise ThreeMFAdapterError("Les commentaires et instructions de traitement XML sont hors profil.")
        if element.text and element.text.strip():
            raise ThreeMFAdapterError("Le contenu textuel libre XML est hors profil.")
        for child in list(element):
            if not isinstance(child.tag, str) or (child.tail and child.tail.strip()):
                raise ThreeMFAdapterError("Commentaires, instructions et texte libre XML sont hors profil.")
            pending.append((child, depth + 1))


def _expect_tag(element: ET.Element, tag: str, attrs: set[str]) -> None:
    if element.tag != tag or set(element.attrib) != attrs:
        raise ThreeMFAdapterError("Un élément ou attribut XML est absent ou hors du sous-ensemble déclaré.")


def _children(element: ET.Element, tags: Sequence[str]) -> list[ET.Element]:
    values = list(element)
    if [child.tag for child in values] != list(tags):
        raise ThreeMFAdapterError("Les éléments XML ne suivent pas l'ordre strict déclaré.")
    return values


def _parse_content_types(data: bytes) -> None:
    root = _parse_xml(data, "types de contenu OPC")
    _expect_tag(root, f"{{{_CONTENT_NS}}}Types", set())
    children = list(root)
    if len(children) != 2:
        raise ThreeMFAdapterError("Le manifeste OPC doit déclarer uniquement les deux types par défaut.")
    expected = {
        (f"{{{_CONTENT_NS}}}Default", "rels", _RELS_CONTENT_TYPE),
        (f"{{{_CONTENT_NS}}}Default", "model", _MODEL_CONTENT_TYPE),
    }
    actual: set[tuple[str, str, str]] = set()
    for child in children:
        _expect_tag(child, f"{{{_CONTENT_NS}}}Default", {"Extension", "ContentType"})
        actual.add((child.tag, child.attrib["Extension"], child.attrib["ContentType"]))
    if actual != expected:
        raise ThreeMFAdapterError("Les types OPC doivent déclarer uniquement les parties rels et model du profil.")


def _parse_relationships(data: bytes) -> None:
    root = _parse_xml(data, "relations OPC")
    _expect_tag(root, f"{{{_REL_NS}}}Relationships", set())
    children = _children(root, [f"{{{_REL_NS}}}Relationship"])
    relation = children[0]
    _expect_tag(relation, f"{{{_REL_NS}}}Relationship", {"Id", "Type", "Target"})
    if relation.attrib["Id"] != "rel0" or relation.attrib["Type"] != _START_PART_REL or relation.attrib["Target"] != "/3D/3dmodel.model":
        raise ThreeMFAdapterError("La relation OPC doit être une relation StartPart interne vers le modèle déclaré.")


def _parse_uint(text: str, label: str, maximum: int) -> int:
    if len(text) > 16 or _INTEGER.fullmatch(text) is None:
        raise ThreeMFAdapterError(f"{label} doit être un entier non négatif du profil.")
    value = int(text)
    if value > maximum:
        raise ThreeMFAdapterError(f"{label} dépasse son plafond.")
    return value


def _parse_coordinate(text: str) -> float:
    if len(text) > 128 or _DECIMAL.fullmatch(text) is None:
        raise ThreeMFAdapterError("Une coordonnée 3MF n'est pas un nombre du profil.")
    try:
        value = float(text)
    except (ValueError, OverflowError) as exc:
        raise ThreeMFAdapterError("Une coordonnée 3MF n'est pas représentable.") from exc
    if not math.isfinite(value):
        raise ThreeMFAdapterError("Les coordonnées 3MF doivent être finies.")
    return value


def _parse_model(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], str]:
    root = _parse_xml(data, "modèle 3MF")
    if root.tag != f"{{{_CORE_NS}}}model" or set(root.attrib) - {"unit"}:
        raise ThreeMFAdapterError("La racine 3MF ou ses attributs sont hors profil Core.")
    unit = root.attrib.get("unit", "millimeter")
    if unit not in _UNITS_TO_METERS:
        raise ThreeMFAdapterError("L'unité 3MF n'est pas prise en charge.")
    resources, build = _children(root, [f"{{{_CORE_NS}}}resources", f"{{{_CORE_NS}}}build"])
    _expect_tag(resources, f"{{{_CORE_NS}}}resources", set())
    _expect_tag(build, f"{{{_CORE_NS}}}build", set())
    obj = _children(resources, [f"{{{_CORE_NS}}}object"])[0]
    _expect_tag(obj, f"{{{_CORE_NS}}}object", {"id", "type"})
    if obj.attrib["id"] != "1" or obj.attrib["type"] != "model":
        raise ThreeMFAdapterError("Le profil exige l'objet model stable d'identifiant 1.")
    mesh = _children(obj, [f"{{{_CORE_NS}}}mesh"])[0]
    _expect_tag(mesh, f"{{{_CORE_NS}}}mesh", set())
    vertices_node, triangles_node = _children(mesh, [f"{{{_CORE_NS}}}vertices", f"{{{_CORE_NS}}}triangles"])
    _expect_tag(vertices_node, f"{{{_CORE_NS}}}vertices", set())
    _expect_tag(triangles_node, f"{{{_CORE_NS}}}triangles", set())
    vertex_nodes = list(vertices_node)
    triangle_nodes = list(triangles_node)
    if not _MIN_MESH_ITEMS <= len(vertex_nodes) <= _MAX_MESH_ITEMS:
        raise ThreeMFAdapterError("Le mesh 3MF exige de 4 à 10 000 sommets.")
    if not _MIN_MESH_ITEMS <= len(triangle_nodes) <= _MAX_MESH_ITEMS:
        raise ThreeMFAdapterError("Le mesh 3MF exige de 4 à 10 000 triangles.")
    vertices: list[tuple[float, float, float]] = []
    for vertex in vertex_nodes:
        _expect_tag(vertex, f"{{{_CORE_NS}}}vertex", {"x", "y", "z"})
        vertices.append(tuple(_parse_coordinate(vertex.attrib[axis]) for axis in ("x", "y", "z")))
    faces: list[tuple[int, int, int]] = []
    for triangle in triangle_nodes:
        _expect_tag(triangle, f"{{{_CORE_NS}}}triangle", {"v1", "v2", "v3"})
        faces.append(tuple(_parse_uint(triangle.attrib[key], key, len(vertices) - 1) for key in ("v1", "v2", "v3")))
    item = _children(build, [f"{{{_CORE_NS}}}item"])[0]
    _expect_tag(item, f"{{{_CORE_NS}}}item", {"objectid"})
    if item.attrib["objectid"] != "1":
        raise ThreeMFAdapterError("Le build doit référencer uniquement l'objet mesh 1 sans transformation.")
    return vertices, faces, unit


def _load_3mf(data: bytes) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], str]:
    parts = _zip_parts(data)
    _parse_content_types(parts[_PARTS[0]])
    _parse_relationships(parts[_PARTS[1]])
    return _parse_model(parts[_PARTS[2]])


def _gltf_to_3mf_mesh(
    vertices: Sequence[tuple[float, float, float]], faces: Sequence[tuple[int, int, int]]
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    transformed: list[tuple[float, float, float]] = []
    for x, y, z in vertices:
        point = (-x * 1000.0, -z * 1000.0, y * 1000.0)
        if any(not math.isfinite(v) or abs(v) > _MAX_MILLIMETERS for v in point):
            raise ThreeMFAdapterError("La conversion vers 3MF dépasse ±1 000 000 mètres physiques.")
        transformed.append(point)
    reflected = [(face[0], face[2], face[1]) for face in faces]
    _validate_mesh(transformed, reflected)
    return transformed, reflected


def _three_mf_to_gltf_mesh(
    vertices: Sequence[tuple[float, float, float]], faces: Sequence[tuple[int, int, int]], unit: str
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    scale = _UNITS_TO_METERS[unit]
    transformed: list[tuple[float, float, float]] = []
    for x, y, z in vertices:
        meters = (-x * scale, z * scale, -y * scale)
        if any(not math.isfinite(v) or abs(v) > _MAX_METERS for v in meters):
            raise ThreeMFAdapterError("Une position convertie dépasse ±1 000 000 mètres.")
        transformed.append(meters)
    reflected = [(face[0], face[2], face[1]) for face in faces]
    # Validate signed volume and edge orientation before float32 rounding so a
    # quantization cannot turn a rejected inward shell into an accepted one.
    _validate_mesh(transformed, reflected)
    transformed = [_float32(point, "Une position 3MF") for point in transformed]
    _validate_mesh(transformed, reflected)
    return transformed, reflected


def _fmt(number: float) -> str:
    return format(number, ".17g")


def _model_xml(vertices: Sequence[tuple[float, float, float]], faces: Sequence[tuple[int, int, int]]) -> bytes:
    pieces = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<model xmlns="{_CORE_NS}" unit="millimeter">',
        '<resources><object id="1" type="model"><mesh><vertices>',
    ]
    pieces.extend(f'<vertex x="{_fmt(x)}" y="{_fmt(y)}" z="{_fmt(z)}"/>' for x, y, z in vertices)
    pieces.append('</vertices><triangles>')
    pieces.extend(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces)
    pieces.append('</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
    data = "".join(pieces).encode("utf-8")
    if len(data) > _MODEL_XML_LIMIT:
        raise ThreeMFAdapterError("Le modèle XML 3MF dépasse 8 Mio.")
    return data


def _zip_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 0
    info.create_version = 20
    info.extract_version = 20
    info.external_attr = 0
    info.internal_attr = 0
    info.extra = b""
    info.comment = b""
    return info


def _make_3mf(vertices: Sequence[tuple[float, float, float]], faces: Sequence[tuple[int, int, int]]) -> bytes:
    _validate_mesh(vertices, faces)
    content_types = (
        f'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="{_CONTENT_NS}">'
        f'<Default Extension="rels" ContentType="{_RELS_CONTENT_TYPE}"/>'
        f'<Default Extension="model" ContentType="{_MODEL_CONTENT_TYPE}"/></Types>'
    ).encode("utf-8")
    relationships = (
        f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{_REL_NS}">'
        f'<Relationship Id="rel0" Type="{_START_PART_REL}" Target="/3D/3dmodel.model"/>'
        '</Relationships>'
    ).encode("utf-8")
    model = _model_xml(vertices, faces)
    if len(content_types) > _SMALL_XML_LIMIT or len(relationships) > _SMALL_XML_LIMIT:
        raise ThreeMFAdapterError("Un manifeste ou une relation OPC dépasse 16 Kio.")
    output = io.BytesIO()
    with zipfile.ZipFile(output, mode="w", compression=zipfile.ZIP_STORED, allowZip64=False) as archive:
        archive.comment = b""
        archive.writestr(_zip_info(_PARTS[0]), content_types)
        archive.writestr(_zip_info(_PARTS[1]), relationships)
        archive.writestr(_zip_info(_PARTS[2]), model)
    encoded = output.getvalue()
    if len(encoded) > _ZIP_LIMIT:
        raise ThreeMFAdapterError("Le package 3MF généré dépasse 8 Mio.")
    return encoded


def _gltf_to_3mf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any], context: ExecutionContext
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_limited(_one_input(inputs, "gltf"), _GLTF_LIMIT, "Le document glTF")
    vertices, faces = _decode_gltf(raw)
    output_vertices, output_faces = _gltf_to_3mf_mesh(vertices, faces)
    return {"3mf": _chunks(_make_3mf(output_vertices, output_faces))}


def _three_mf_to_gltf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any], context: ExecutionContext
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    raw = _read_limited(_one_input(inputs, "3mf"), _ZIP_LIMIT, "Le conteneur 3MF")
    vertices, faces, unit = _load_3mf(raw)
    output_vertices, output_faces = _three_mf_to_gltf_mesh(vertices, faces, unit)
    return {"gltf": _chunks(_make_gltf(output_vertices, output_faces))}
