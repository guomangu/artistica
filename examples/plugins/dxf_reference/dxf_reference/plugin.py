"""Bounded ASCII DXF R12 AC1009 ↔ canonical 2D geometry adapter.

The adapter intentionally supports only POINT, LINE, CIRCLE, ARC, and simple
2D POLYLINE entities. It uses the Python standard library, performs no CAD
operations, and never reads external drawing resources.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_DXF_TO_GEOMETRY = "scene2d.analyze.dxf-r12-to-geometry-ir"
OP_GEOMETRY_TO_DXF = "scene2d.synthesize.geometry-ir-to-dxf-r12"

_SCHEMA_VERSION = "1.0.0"
_MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
_MAX_LINE_BYTES = 65_536
_MAX_PHYSICAL_LINES = 100_000
_MAX_ENTITIES = 10_000
_MAX_POLYLINE_VERTICES = 10_000
_MAX_COORDINATE_ABS = 1_000_000.0
_READ_CHUNK_BYTES = 64 * 1024
_OUTPUT_CHUNK_BYTES = 64 * 1024
_NUMBER_TOKEN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\Z")
_GROUP_CODE = re.compile(r"[0-9]{1,4}\Z")

_COMMON_CODES = frozenset({8, 6, 62, 39, 210, 220, 230})
_DXF_PREFIX = (
    (0, "SECTION"),
    (2, "HEADER"),
    (9, "$ACADVER"),
    (1, "AC1009"),
    (0, "ENDSEC"),
    (0, "SECTION"),
    (2, "ENTITIES"),
)
_DXF_SUFFIX = ((0, "ENDSEC"), (0, "EOF"))


def _significand_is_nonzero(token: str) -> bool:
    significand = token.split("e", 1)[0].split("E", 1)[0]
    return any(character in "123456789" for character in significand)


class DxfAdapterError(ValueError):
    """An artifact is malformed or outside the declared DXF/IR subset."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the opt-in handlers without probing or loading any dependency."""

    return {
        OP_DXF_TO_GEOMETRY: _dxf_to_geometry_handler,
        OP_GEOMETRY_TO_DXF: _geometry_to_dxf_handler,
    }


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise DxfAdapterError("Les ports d'entrée ne correspondent pas au contrat DXF 2D.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise DxfAdapterError("Cette opération exige exactement un artefact source.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise DxfAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _read_bounded(reader: AdapterInput) -> bytes:
    data = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_ARTIFACT_BYTES + 1 - len(data))
        if request <= 0:
            raise DxfAdapterError("L'artefact source dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise DxfAdapterError("La lecture de l'artefact source a échoué.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise DxfAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > _MAX_ARTIFACT_BYTES:
            raise DxfAdapterError("L'artefact source dépasse la limite de 8 Mio.")
        data.extend(chunk)


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise DxfAdapterError("Cette opération n'accepte aucun paramètre libre.")


def _json_constant(value: str) -> None:
    raise DxfAdapterError(f"La constante JSON {value} n'est pas finie.")


def _json_float(token: str) -> float:
    try:
        value = float(token)
    except (OverflowError, ValueError) as exc:
        raise DxfAdapterError("Un nombre JSON dépasse la plage binaire prise en charge.") from exc
    if not math.isfinite(value) or (value == 0 and _significand_is_nonzero(token)):
        raise DxfAdapterError("Un nombre JSON est non fini ou sous-déborde la plage binaire prise en charge.")
    return value


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise DxfAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _load_json(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_json_constant,
            parse_float=_json_float,
        )
    except DxfAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise DxfAdapterError("L'entrée géométrique doit être un JSON UTF-8 pris en charge.") from exc


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise DxfAdapterError(f"{label} doit être un objet JSON.")
    return value


def _require_array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise DxfAdapterError(f"{label} doit être un tableau JSON.")
    return value


def _require_keys(value: Any, label: str, required: set[str]) -> dict[str, Any]:
    obj = _require_object(value, label)
    if set(obj) != required:
        raise DxfAdapterError(f"{label} contient des champs absents ou hors profil.")
    return obj


def _finite_number(value: Any, label: str, *, limit: float = _MAX_COORDINATE_ABS) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DxfAdapterError(f"{label} doit être un nombre JSON fini.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise DxfAdapterError(f"{label} dépasse la plage numérique prise en charge.") from exc
    if not math.isfinite(number) or abs(number) > limit:
        raise DxfAdapterError(f"{label} doit être fini et dans les bornes du profil.")
    return number


def _coordinate_pair(value: Any, label: str) -> list[float]:
    pair = _require_array(value, label)
    if len(pair) != 2:
        raise DxfAdapterError(f"{label} doit contenir exactement X et Y.")
    return [
        _finite_number(pair[0], f"{label}.x"),
        _finite_number(pair[1], f"{label}.y"),
    ]


def _validate_geometry(value: Any) -> dict[str, Any]:
    root = _require_keys(value, "La géométrie", {"schema_version", "entities"})
    if root["schema_version"] != _SCHEMA_VERSION:
        raise DxfAdapterError("schema_version doit être exactement 1.0.0.")
    entities = _require_array(root["entities"], "entities")
    if len(entities) > _MAX_ENTITIES:
        raise DxfAdapterError("La géométrie dépasse 10 000 entités.")

    normalized: list[dict[str, Any]] = []
    total_polyline_vertices = 0
    for index, value in enumerate(entities):
        entity = _require_object(value, f"entities[{index}]")
        entity_type = entity.get("type")
        if entity_type == "point":
            item = _require_keys(entity, f"entities[{index}]", {"type", "position"})
            normalized.append({"type": "point", "position": _coordinate_pair(item["position"], "position")})
        elif entity_type == "line":
            item = _require_keys(entity, f"entities[{index}]", {"type", "start", "end"})
            normalized.append(
                {
                    "type": "line",
                    "start": _coordinate_pair(item["start"], "start"),
                    "end": _coordinate_pair(item["end"], "end"),
                }
            )
        elif entity_type == "circle":
            item = _require_keys(entity, f"entities[{index}]", {"type", "center", "radius"})
            radius = _finite_number(item["radius"], "radius")
            if radius <= 0:
                raise DxfAdapterError("Le rayon du cercle doit être strictement positif.")
            normalized.append(
                {"type": "circle", "center": _coordinate_pair(item["center"], "center"), "radius": radius}
            )
        elif entity_type == "arc":
            item = _require_keys(
                entity,
                f"entities[{index}]",
                {"type", "center", "radius", "start_angle_deg", "end_angle_deg"},
            )
            radius = _finite_number(item["radius"], "radius")
            start = _finite_number(item["start_angle_deg"], "start_angle_deg", limit=360.0)
            end = _finite_number(item["end_angle_deg"], "end_angle_deg", limit=360.0)
            if radius <= 0 or not 0 <= start < 360 or not 0 <= end < 360 or start == end:
                raise DxfAdapterError("L'arc exige un rayon positif et deux angles distincts dans [0, 360).")
            normalized.append(
                {
                    "type": "arc",
                    "center": _coordinate_pair(item["center"], "center"),
                    "radius": radius,
                    "start_angle_deg": start,
                    "end_angle_deg": end,
                }
            )
        elif entity_type == "polyline":
            item = _require_keys(entity, f"entities[{index}]", {"type", "vertices", "closed"})
            if not isinstance(item["closed"], bool):
                raise DxfAdapterError("polyline.closed doit être un booléen.")
            vertices_value = _require_array(item["vertices"], "polyline.vertices")
            minimum = 3 if item["closed"] else 2
            if not minimum <= len(vertices_value) <= _MAX_POLYLINE_VERTICES:
                raise DxfAdapterError("Une polyligne a un nombre de sommets hors profil.")
            total_polyline_vertices += len(vertices_value)
            if total_polyline_vertices > _MAX_POLYLINE_VERTICES:
                raise DxfAdapterError("La géométrie dépasse 10 000 sommets de polyligne au total.")
            normalized.append(
                {
                    "type": "polyline",
                    "vertices": [
                        _coordinate_pair(vertex, "polyline.vertices[]") for vertex in vertices_value
                    ],
                    "closed": item["closed"],
                }
            )
        else:
            raise DxfAdapterError(f"entities[{index}] utilise un type hors sous-ensemble.")
    return {"schema_version": _SCHEMA_VERSION, "entities": normalized}


def _format_number(value: float) -> str:
    # repr() is the shortest decimal that round-trips to the same binary64.
    result = repr(value)
    if len(result) > 32:
        raise DxfAdapterError("Une valeur numérique dépasse la forme décimale du profil.")
    return result


def _canonical_dxf(geometry: dict[str, Any]) -> bytes:
    lines = [
        "0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "0", "ENDSEC",
        "0", "SECTION", "2", "ENTITIES",
    ]
    for entity in geometry["entities"]:
        kind = entity["type"]
        if kind == "point":
            x, y = entity["position"]
            lines.extend(("0", "POINT", "10", _format_number(x), "20", _format_number(y)))
        elif kind == "line":
            x1, y1 = entity["start"]
            x2, y2 = entity["end"]
            lines.extend(
                ("0", "LINE", "10", _format_number(x1), "20", _format_number(y1),
                 "11", _format_number(x2), "21", _format_number(y2))
            )
        elif kind == "circle":
            x, y = entity["center"]
            lines.extend(
                ("0", "CIRCLE", "10", _format_number(x), "20", _format_number(y),
                 "40", _format_number(entity["radius"]))
            )
        elif kind == "arc":
            x, y = entity["center"]
            lines.extend(
                ("0", "ARC", "10", _format_number(x), "20", _format_number(y),
                 "40", _format_number(entity["radius"]), "50", _format_number(entity["start_angle_deg"]),
                 "51", _format_number(entity["end_angle_deg"]))
            )
        elif kind == "polyline":
            lines.extend(("0", "POLYLINE", "66", "1", "70", "1" if entity["closed"] else "0"))
            for x, y in entity["vertices"]:
                lines.extend(("0", "VERTEX", "10", _format_number(x), "20", _format_number(y)))
            lines.extend(("0", "SEQEND"))
        else:  # _validate_geometry makes this unreachable; keep serialization fail-closed.
            raise DxfAdapterError("Une entité ne peut pas être sérialisée en DXF R12.")
    lines.extend(("0", "ENDSEC", "0", "EOF"))
    if len(lines) > _MAX_PHYSICAL_LINES:
        raise DxfAdapterError("Le DXF généré dépasse 100 000 lignes physiques.")
    if any(len(line.encode("ascii")) > _MAX_LINE_BYTES for line in lines):
        raise DxfAdapterError("Une ligne du DXF généré dépasse 65 536 octets.")
    encoded = ("\n".join(lines) + "\n").encode("ascii")
    if len(encoded) > _MAX_ARTIFACT_BYTES:
        raise DxfAdapterError("Le DXF généré dépasse la limite de 8 Mio.")
    return encoded


def _parse_dxf_lines(raw: bytes) -> list[tuple[int, str]]:
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise DxfAdapterError("Le fichier DXF dépasse la limite de 8 Mio.")
    try:
        text = raw.decode("ascii", errors="strict")
    except UnicodeDecodeError as exc:
        raise DxfAdapterError("Le profil DXF accepte uniquement du texte ASCII.") from exc
    if "\r" in text.replace("\r\n", ""):
        raise DxfAdapterError("Les fins de ligne DXF doivent être LF ou CRLF, sans CR isolé.")
    normalized = text.replace("\r\n", "\n")
    physical = normalized.split("\n")
    if physical and physical[-1] == "":
        physical.pop()
    if len(physical) > _MAX_PHYSICAL_LINES:
        raise DxfAdapterError("Le DXF dépasse 100 000 lignes physiques.")
    if not physical:
        raise DxfAdapterError("Le fichier DXF est vide.")

    pairs: list[tuple[int, str]] = []
    if len(physical) % 2:
        raise DxfAdapterError("Le DXF doit contenir des paires code-groupe/valeur complètes.")
    for index in range(0, len(physical), 2):
        code_line, value_line = physical[index], physical[index + 1]
        line_number = index + 1
        if len(code_line.encode("ascii")) > _MAX_LINE_BYTES or len(value_line.encode("ascii")) > _MAX_LINE_BYTES:
            raise DxfAdapterError(f"Une ligne DXF dépasse 65 536 octets (ligne {line_number}).")
        for character in code_line + value_line:
            ordinal = ord(character)
            if (ordinal < 32 and character != "\t") or ordinal == 127:
                raise DxfAdapterError(f"Un caractère de contrôle est refusé (ligne {line_number}).")
        code_token = code_line.strip(" \t")
        if _GROUP_CODE.fullmatch(code_token) is None:
            raise DxfAdapterError(f"Le code de groupe est invalide (ligne {line_number}).")
        code = int(code_token)
        if code > 1071:
            raise DxfAdapterError(f"Le code de groupe est hors profil (ligne {line_number}).")
        value = value_line.strip(" \t")
        if not value:
            raise DxfAdapterError(f"Une valeur de groupe vide est hors profil (ligne {line_number + 1}).")
        pairs.append((code, value))
    return pairs


def _check_exact_prefix_suffix(pairs: list[tuple[int, str]]) -> list[tuple[int, str]]:
    if len(pairs) < len(_DXF_PREFIX) + len(_DXF_SUFFIX):
        raise DxfAdapterError("Le DXF doit contenir le wrapper HEADER/ENTITIES R12 canonique.")
    if tuple(pairs[: len(_DXF_PREFIX)]) != _DXF_PREFIX:
        raise DxfAdapterError("Le DXF doit contenir uniquement HEADER avec $ACADVER=AC1009 avant ENTITIES.")
    if tuple(pairs[-len(_DXF_SUFFIX) :]) != _DXF_SUFFIX:
        raise DxfAdapterError("Le DXF doit se terminer par ENDSEC puis EOF, sans données finales.")
    return pairs[len(_DXF_PREFIX) : -len(_DXF_SUFFIX)]


def _split_entity_records(pairs: list[tuple[int, str]]) -> list[tuple[str, list[tuple[int, str]]]]:
    if not pairs:
        return []
    if pairs[0][0] != 0:
        raise DxfAdapterError("La section ENTITIES doit commencer par une entité.")
    records: list[tuple[str, list[tuple[int, str]]]] = []
    current_name: str | None = None
    current_attrs: list[tuple[int, str]] = []
    for code, value in pairs:
        if code == 0:
            if current_name is not None:
                records.append((current_name, current_attrs))
            current_name = value
            current_attrs = []
        else:
            if current_name is None:
                raise DxfAdapterError("Un attribut d'entité apparaît avant un code de groupe 0.")
            current_attrs.append((code, value))
    if current_name is not None:
        records.append((current_name, current_attrs))
    return records


def _attrs(record_name: str, values: list[tuple[int, str]], allowed: set[int]) -> dict[int, str]:
    result: dict[int, str] = {}
    for code, value in values:
        if code not in allowed:
            raise DxfAdapterError(f"Le code de groupe {code} n'est pas représentable dans {record_name}.")
        if code in result:
            raise DxfAdapterError(f"Le code de groupe {code} est répété dans {record_name}.")
        result[code] = value
    return result


def _validate_common(record_name: str, attrs: dict[int, str]) -> None:
    if 8 in attrs and attrs[8] != "0":
        raise DxfAdapterError(f"{record_name}: seul le calque 0 est représentable.")
    if 6 in attrs and attrs[6] != "BYLAYER":
        raise DxfAdapterError(f"{record_name}: seul le type de ligne BYLAYER est représentable.")
    if 62 in attrs and attrs[62] != "256":
        raise DxfAdapterError(f"{record_name}: seule la couleur BYLAYER (256) est représentable.")
    if 39 in attrs and _parse_number(attrs[39], f"{record_name}.thickness") != 0:
        raise DxfAdapterError(f"{record_name}: une épaisseur non nulle est hors profil.")
    defaults = {210: 0.0, 220: 0.0, 230: 1.0}
    for code, expected in defaults.items():
        if code in attrs and _parse_number(attrs[code], f"{record_name}.extrusion") != expected:
            raise DxfAdapterError(f"{record_name}: seule l'extrusion par défaut (0,0,1) est représentable.")


def _parse_number(token: str, label: str, *, limit: float = _MAX_COORDINATE_ABS) -> float:
    if _NUMBER_TOKEN.fullmatch(token) is None:
        raise DxfAdapterError(f"{label} doit être un nombre décimal complet.")
    try:
        number = float(token)
    except (OverflowError, ValueError) as exc:
        raise DxfAdapterError(f"{label} dépasse la plage numérique du profil.") from exc
    if not math.isfinite(number) or abs(number) > limit:
        raise DxfAdapterError(f"{label} doit être fini et dans les bornes du profil.")
    if number == 0 and _significand_is_nonzero(token):
        raise DxfAdapterError(f"{label} sous-déborde la plage numérique binaire prise en charge.")
    return number


def _number_field(attrs: dict[int, str], code: int, label: str, *, default: float | None = None) -> float:
    if code not in attrs:
        if default is None:
            raise DxfAdapterError(f"Le code de groupe {code} requis manque pour {label}.")
        return default
    return _parse_number(attrs[code], label)


def _check_z(attrs: dict[int, str], code: int, label: str) -> None:
    if code in attrs and _parse_number(attrs[code], label) != 0:
        raise DxfAdapterError(f"{label}: les coordonnées non planes sont refusées.")


def _parse_single_entity(name: str, values: list[tuple[int, str]]) -> dict[str, Any]:
    specific: dict[str, tuple[set[int], set[int]]] = {
        "POINT": ({10, 20}, {30}),
        "LINE": ({10, 20, 11, 21}, {30, 31}),
        "CIRCLE": ({10, 20, 40}, {30}),
        "ARC": ({10, 20, 40, 50, 51}, {30}),
    }
    if name not in specific:
        raise DxfAdapterError("Un type d'entité est hors sous-ensemble DXF R12.")
    required, optional = specific[name]
    attrs = _attrs(name, values, set(required | optional | _COMMON_CODES))
    if not required.issubset(attrs):
        raise DxfAdapterError(f"L'entité {name} ne contient pas tous ses codes géométriques requis.")
    _validate_common(name, attrs)
    _check_z(attrs, 30, f"{name}.z")
    if name == "POINT":
        return {
            "type": "point",
            "position": [_number_field(attrs, 10, "POINT.x"), _number_field(attrs, 20, "POINT.y")],
        }
    if name == "LINE":
        _check_z(attrs, 31, "LINE.end.z")
        return {
            "type": "line",
            "start": [_number_field(attrs, 10, "LINE.start.x"), _number_field(attrs, 20, "LINE.start.y")],
            "end": [_number_field(attrs, 11, "LINE.end.x"), _number_field(attrs, 21, "LINE.end.y")],
        }
    center = [_number_field(attrs, 10, f"{name}.center.x"), _number_field(attrs, 20, f"{name}.center.y")]
    radius = _number_field(attrs, 40, f"{name}.radius")
    if radius <= 0:
        raise DxfAdapterError(f"{name}: le rayon doit être strictement positif.")
    if name == "CIRCLE":
        return {"type": "circle", "center": center, "radius": radius}
    start = _number_field(attrs, 50, "ARC.start_angle", default=math.nan)
    end = _number_field(attrs, 51, "ARC.end_angle", default=math.nan)
    if not (0 <= start < 360 and 0 <= end < 360) or start == end:
        raise DxfAdapterError("ARC: les angles doivent être distincts et appartenir à [0, 360).")
    return {
        "type": "arc",
        "center": center,
        "radius": radius,
        "start_angle_deg": start,
        "end_angle_deg": end,
    }


def _parse_polyline(records: list[tuple[str, list[tuple[int, str]]]], start_index: int) -> tuple[dict[str, Any], int]:
    name, values = records[start_index]
    attrs = _attrs(name, values, {10, 20, 30, 66, 70} | _COMMON_CODES)
    if attrs.get(66) != "1":
        raise DxfAdapterError("POLYLINE exige group code 66 égal à 1.")
    _validate_common(name, attrs)
    if _number_field(attrs, 10, "POLYLINE.dummy.x", default=0.0) != 0 or _number_field(
        attrs, 20, "POLYLINE.dummy.y", default=0.0
    ) != 0:
        raise DxfAdapterError("POLYLINE: le point dummy doit rester à l'origine.")
    _check_z(attrs, 30, "POLYLINE.elevation")
    flags_token = attrs.get(70, "0")
    if flags_token not in {"0", "1"}:
        raise DxfAdapterError("POLYLINE: seuls les flags ouverts (0) et fermés (1) sont représentables.")
    closed = flags_token == "1"
    vertices: list[list[float]] = []
    cursor = start_index + 1
    while cursor < len(records) and records[cursor][0] == "VERTEX":
        _, vertex_values = records[cursor]
        vertex_attrs = _attrs("VERTEX", vertex_values, {10, 20, 30, 40, 41, 42, 70} | _COMMON_CODES)
        _validate_common("VERTEX", vertex_attrs)
        if 10 not in vertex_attrs or 20 not in vertex_attrs:
            raise DxfAdapterError("VERTEX exige des coordonnées X et Y.")
        _check_z(vertex_attrs, 30, "VERTEX.z")
        if vertex_attrs.get(70, "0") != "0":
            raise DxfAdapterError("VERTEX: seuls les sommets planaires simples (flag 0) sont représentables.")
        for code in (40, 41, 42):
            if code in vertex_attrs and _parse_number(vertex_attrs[code], f"VERTEX.{code}") != 0:
                label = "un bulge non nul" if code == 42 else "une largeur non nulle"
                raise DxfAdapterError(f"VERTEX: {label} est hors profil.")
        vertices.append(
            [_number_field(vertex_attrs, 10, "VERTEX.x"), _number_field(vertex_attrs, 20, "VERTEX.y")]
        )
        if len(vertices) > _MAX_POLYLINE_VERTICES:
            raise DxfAdapterError("Les polylignes dépassent 10 000 sommets au total.")
        cursor += 1
    if cursor >= len(records) or records[cursor][0] != "SEQEND":
        raise DxfAdapterError("POLYLINE doit se terminer par SEQEND après ses sommets.")
    _, seqend_values = records[cursor]
    seqend_attrs = _attrs("SEQEND", seqend_values, _COMMON_CODES)
    _validate_common("SEQEND", seqend_attrs)
    minimum = 3 if closed else 2
    if len(vertices) < minimum:
        raise DxfAdapterError("POLYLINE ne contient pas assez de sommets pour son état ouvert/fermé.")
    return {"type": "polyline", "vertices": vertices, "closed": closed}, cursor + 1


def _dxf_to_geometry(raw: bytes) -> bytes:
    pairs = _parse_dxf_lines(raw)
    body = _check_exact_prefix_suffix(pairs)
    records = _split_entity_records(body)
    entities: list[dict[str, Any]] = []
    total_vertices = 0
    index = 0
    while index < len(records):
        name, values = records[index]
        if name == "POLYLINE":
            entity, index = _parse_polyline(records, index)
            total_vertices += len(entity["vertices"])
            if total_vertices > _MAX_POLYLINE_VERTICES:
                raise DxfAdapterError("Le DXF dépasse 10 000 sommets de polyligne au total.")
        elif name in {"VERTEX", "SEQEND"}:
            raise DxfAdapterError(f"L'enregistrement {name} apparaît hors d'une POLYLINE.")
        else:
            entity = _parse_single_entity(name, values)
            index += 1
        entities.append(entity)
        if len(entities) > _MAX_ENTITIES:
            raise DxfAdapterError("Le DXF dépasse 10 000 entités.")
    normalized = _validate_geometry({"schema_version": _SCHEMA_VERSION, "entities": entities})
    try:
        result = json.dumps(
            normalized,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise DxfAdapterError("La géométrie ne peut pas être sérialisée en JSON UTF-8.") from exc
    if len(result) > _MAX_ARTIFACT_BYTES:
        raise DxfAdapterError("La géométrie JSON générée dépasse 8 Mio.")
    return result


def _chunks(data: bytes) -> Iterator[bytes]:
    for offset in range(0, len(data), _OUTPUT_CHUNK_BYTES):
        yield data[offset : offset + _OUTPUT_CHUNK_BYTES]


def _dxf_to_geometry_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    _context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    _no_parameters(parameters)
    raw = _read_bounded(_one_reader(inputs, "dxf"))
    # Parse and encode completely before returning a stream to the runtime.
    return {"geometry": _chunks(_dxf_to_geometry(raw))}


def _geometry_to_dxf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    _context: ExecutionContext,
) -> Mapping[str, Iterator[bytes]]:
    _no_parameters(parameters)
    raw = _read_bounded(_one_reader(inputs, "geometry"))
    geometry = _validate_geometry(_load_json(raw))
    # The complete canonical artifact is staged before its chunks are exposed.
    return {"dxf": _chunks(_canonical_dxf(geometry))}
