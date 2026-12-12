"""Bounded standard-library bridge between SVG primitives and canonical PDF.

The inverse accepts only byte-for-byte PDFs emitted by this profile. It is not
a general PDF parser, renderer, or document importer.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_PRIMITIVES_TO_PDF = "scene2d.synthesize.primitives-to-pdf"
OP_PDF_TO_PRIMITIVES = "scene2d.analyze.pdf-to-primitives"
OP_ANNOTATED_PRIMITIVES_TO_PDF = "scene2d.synthesize.annotated-primitives-to-pdf"
OP_PDF_TO_ANNOTATED_PRIMITIVES = "scene2d.analyze.pdf-to-annotated-primitives"
OP_MULTIPAGE_VECTOR_TO_PDF = "scene2d.synthesize.multipage-vector-to-pdf"
OP_PDF_TO_MULTIPAGE_VECTOR = "scene2d.analyze.pdf-to-multipage-vector"
OP_REPORT_TO_PDF = "scene2d.synthesize.report-to-pdf"
OP_PDF_TO_REPORT = "scene2d.analyze.pdf-to-report"

_MAX_JSON_BYTES = 8 * 1024 * 1024
_MAX_PDF_BYTES = 8 * 1024 * 1024
_MAX_SHAPES = 1_000
_MAX_POINTS = 10_000
_MAX_TEXT_LABELS = 256
_MAX_TEXT_BYTES = 64 * 1024
_MAX_COORDINATE = 1_000_000.0
_MAX_PAGE_POINTS = 14_400.0
_READ_CHUNK_BYTES = 64 * 1024
_JSON_CHUNK_BYTES = 64 * 1024
_PDF_PROFILE = b"owow-svg-primitive-pdf-v1"
_ANNOTATED_PDF_PROFILE = b"owow-svg-annotated-pdf-v1"
_MULTIPAGE_PDF_PROFILE = b"pdf-1.7-owow-multipage-vector-v1"
_REPORT_PDF_PROFILE = b"pdf-1.7-owow-report-v1"
_MAX_DOCUMENT_PAGES = 32
_MIN_DOCUMENT_PAGES = 2
_MAX_DOCUMENT_SHAPES = 8_000
_MAX_DOCUMENT_POINTS = 100_000
_MAX_REPORT_TABLES_PER_PAGE = 4
_MAX_REPORT_TABLES = 128
_MAX_REPORT_ROWS = 128
_MAX_REPORT_COLUMNS = 16
_MAX_REPORT_CELLS = 16_384
_MIN_REPORT_FONT_SIZE = 4.0
_MAX_REPORT_FONT_SIZE = 24.0
_REPORT_CELL_PADDING = 2.0
# The standard Type 1 Courier faces use a fixed 600/1000-em advance with WinAnsi.
_REPORT_COURIER_WIDTH = 0.6
_PDF_SOURCE_PATTERN = re.compile(rb"/OWOWSourceHex <([0-9A-F]*)>")
_PDF_HEADER = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n"
_BEZIER_KAPPA = 0.5522847498307936

_SHAPE_REQUIRED: dict[str, set[str]] = {
    "rect": {"x", "y", "width", "height"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"},
    "polygon": {"points"},
    "polyline": {"points"},
}
_SHAPE_OPTIONAL: dict[str, set[str]] = {
    "rect": {"rx", "ry"},
    "circle": set(),
    "ellipse": set(),
    "line": set(),
    "polygon": set(),
    "polyline": set(),
}
_SHARED_ATTRIBUTES = {"fill", "stroke", "stroke-width", "opacity"}
_COLORS: dict[str, tuple[int, int, int]] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "red": (255, 0, 0),
    "green": (0, 128, 0),
    "blue": (0, 0, 255),
}


class PdfVectorAdapterError(ValueError):
    """An artifact is invalid or outside the canonical PDF vector profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return explicit operations without loading tools or probing the host."""

    return {
        OP_PRIMITIVES_TO_PDF: _primitives_to_pdf_handler,
        OP_PDF_TO_PRIMITIVES: _pdf_to_primitives_handler,
        OP_ANNOTATED_PRIMITIVES_TO_PDF: _annotated_primitives_to_pdf_handler,
        OP_PDF_TO_ANNOTATED_PRIMITIVES: _pdf_to_annotated_primitives_handler,
        OP_MULTIPAGE_VECTOR_TO_PDF: _multipage_vector_to_pdf_handler,
        OP_PDF_TO_MULTIPAGE_VECTOR: _pdf_to_multipage_vector_handler,
        OP_REPORT_TO_PDF: _report_to_pdf_handler,
        OP_PDF_TO_REPORT: _pdf_to_report_handler,
    }


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise PdfVectorAdapterError("Les ports ne correspondent pas au profil PDF vectoriel.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise PdfVectorAdapterError("Cette opération exige exactement un artefact d'entrée.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise PdfVectorAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _readers_for_ports(
    inputs: Mapping[str, Sequence[AdapterInput]], port_ids: set[str]
) -> dict[str, AdapterInput]:
    if not isinstance(inputs, Mapping) or set(inputs) != port_ids:
        raise PdfVectorAdapterError("Les ports ne correspondent pas au profil PDF annoté.")
    result: dict[str, AdapterInput] = {}
    for port_id in port_ids:
        readers = inputs.get(port_id)
        if not isinstance(readers, Sequence) or len(readers) != 1:
            raise PdfVectorAdapterError("Chaque port exige exactement un artefact d'entrée.")
        reader = readers[0]
        if not callable(getattr(reader, "read", None)):
            raise PdfVectorAdapterError("Un lecteur d'entrée est invalide.")
        result[port_id] = reader
    return result


def _read_limited(reader: AdapterInput, limit: int, label: str) -> bytes:
    data = bytearray()
    while True:
        amount = min(_READ_CHUNK_BYTES, limit + 1 - len(data))
        if amount <= 0:
            raise PdfVectorAdapterError(f"{label} dépasse son plafond de {limit} octets.")
        try:
            block = reader.read(amount)
        except Exception as exc:
            raise PdfVectorAdapterError(f"La lecture de {label} a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > amount:
            raise PdfVectorAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not block:
            return bytes(data)
        data.extend(block)
        if len(data) > limit:
            raise PdfVectorAdapterError(f"{label} dépasse son plafond de {limit} octets.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PdfVectorAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise PdfVectorAdapterError(f"La constante JSON non standard {value} est refusée.")


def _parse_json_float(value: str) -> float:
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise PdfVectorAdapterError("Un nombre JSON n'est pas représentable.") from exc
    if not math.isfinite(number):
        raise PdfVectorAdapterError("Les nombres JSON non finis sont refusés.")
    significand = value.split("e", 1)[0].split("E", 1)[0]
    if number == 0.0 and any(character in "123456789" for character in significand):
        raise PdfVectorAdapterError("Un nombre JSON non nul sous-déborde la plage PDF.")
    return number


def _canonical_json(value: Any) -> bytes:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise PdfVectorAdapterError("La scène JSON ne peut pas être canonisée.") from exc
    if len(encoded) > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("La scène JSON dépasse 8 Mio.")
    return encoded


def _parse_json(payload: bytes) -> Any:
    try:
        return json.loads(
            payload.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_json_object,
            parse_float=_parse_json_float,
            parse_constant=_reject_json_constant,
        )
    except PdfVectorAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise PdfVectorAdapterError("La scène JSON n'est pas un document UTF-8 valide.") from exc


def _number(value: Any, label: str, *, positive: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PdfVectorAdapterError(f"{label} doit être un nombre JSON.")
    if isinstance(value, int) and abs(value) > _MAX_COORDINATE:
        raise PdfVectorAdapterError(f"{label} dépasse ±1000000.")
    try:
        number = float(value)
    except (OverflowError, ValueError) as exc:
        raise PdfVectorAdapterError(f"{label} n'est pas représentable.") from exc
    if not math.isfinite(number) or abs(number) > _MAX_COORDINATE:
        raise PdfVectorAdapterError(f"{label} doit rester fini dans ±1000000.")
    if positive and number <= 0:
        raise PdfVectorAdapterError(f"{label} doit être strictement positif.")
    return number


def _paint(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise PdfVectorAdapterError(f"{label} doit être une couleur simple.")
    if value == "none":
        return value
    if value == "transparent":
        raise PdfVectorAdapterError("La transparence SVG n'est pas prise en charge par ce profil PDF.")
    if value in _COLORS:
        return value
    if len(value) == 7 and value.startswith("#") and all(
        character in "0123456789abcdefABCDEF" for character in value[1:]
    ):
        return value
    raise PdfVectorAdapterError(f"La couleur {label} est hors du profil PDF vectoriel.")


def _validate_shape(shape: Any, attributes: Any, index: int) -> tuple[str, dict[str, Any]]:
    if not isinstance(shape, str) or shape not in _SHAPE_REQUIRED:
        raise PdfVectorAdapterError(f"La primitive {index} n'est pas prise en charge.")
    if not isinstance(attributes, dict) or not attributes:
        raise PdfVectorAdapterError(f"Les attributs de la primitive {index} sont invalides.")
    allowed = _SHAPE_REQUIRED[shape] | _SHAPE_OPTIONAL[shape] | _SHARED_ATTRIBUTES
    if set(attributes) - allowed:
        raise PdfVectorAdapterError(f"Un attribut de la primitive {index} est hors profil.")
    if not _SHAPE_REQUIRED[shape].issubset(attributes):
        raise PdfVectorAdapterError(f"Il manque un attribut requis à la primitive {index}.")

    normalized = dict(attributes)
    for name in _SHAPE_REQUIRED[shape] | _SHAPE_OPTIONAL[shape]:
        if name not in normalized:
            continue
        value = normalized[name]
        if name == "points":
            if not isinstance(value, list) or len(value) % 2:
                raise PdfVectorAdapterError(f"Les points de la primitive {index} doivent former des paires.")
            minimum = 6 if shape == "polygon" else 4
            if len(value) < minimum:
                raise PdfVectorAdapterError(f"La primitive {shape} exige au moins {minimum // 2} points.")
            for point_index, coordinate in enumerate(value):
                _number(coordinate, f"points[{point_index}]")
        else:
            positive = name in {"width", "height", "r"} or (shape == "ellipse" and name in {"rx", "ry"})
            number = _number(value, f"{shape}.{name}", positive=positive)
            if shape == "rect" and name in {"rx", "ry"} and number != 0:
                raise PdfVectorAdapterError("Les rectangles arrondis rx/ry ne sont pas pris en charge.")

    for name in ("fill", "stroke"):
        if name in normalized:
            normalized[name] = _paint(normalized[name], name)
    if "stroke-width" in normalized:
        _number(normalized["stroke-width"], "stroke-width", positive=True)
    if "opacity" in normalized:
        opacity = _number(normalized["opacity"], "opacity")
        if opacity != 1:
            raise PdfVectorAdapterError("Seule une opacité exactement égale à 1 est prise en charge.")
    return shape, normalized


def _parse_scene(payload: bytes) -> dict[str, Any]:
    if len(payload) > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("La scène JSON dépasse 8 Mio.")
    value = _parse_json(payload)
    if not isinstance(value, dict) or set(value) != {"width", "height", "elements"}:
        raise PdfVectorAdapterError("La scène doit contenir exactement width, height et elements.")
    width = _number(value["width"], "width", positive=True)
    height = _number(value["height"], "height", positive=True)
    if width > _MAX_PAGE_POINTS or height > _MAX_PAGE_POINTS:
        raise PdfVectorAdapterError("La page PDF ne peut dépasser 14400 points par côté.")
    elements = value["elements"]
    if not isinstance(elements, list) or len(elements) > _MAX_SHAPES:
        raise PdfVectorAdapterError("La scène doit contenir au plus 1000 primitives.")
    point_pairs = 0
    normalized_elements: list[dict[str, Any]] = []
    for index, item in enumerate(elements):
        if not isinstance(item, dict) or set(item) != {"type", "attributes"}:
            raise PdfVectorAdapterError(f"elements[{index}] doit contenir type et attributes.")
        shape, attributes = _validate_shape(item["type"], item["attributes"], index)
        if shape in {"polygon", "polyline"}:
            point_pairs += len(attributes["points"]) // 2
            if point_pairs > _MAX_POINTS:
                raise PdfVectorAdapterError("La scène dépasse 10000 paires de points.")
        normalized_elements.append({"type": shape, "attributes": attributes})
    return {"width": value["width"], "height": value["height"], "elements": normalized_elements}


def _pdf_number(value: float | int) -> str:
    if isinstance(value, int):
        return str(value)
    if not math.isfinite(value):
        raise PdfVectorAdapterError("Une coordonnée PDF n'est pas finie.")
    text = format(Decimal(repr(value)), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        return "0"
    return text


def _rgb(value: str) -> tuple[int, int, int] | None:
    if value == "none":
        return None
    if value in _COLORS:
        return _COLORS[value]
    return tuple(int(value[index : index + 2], 16) for index in (1, 3, 5))


def _rgb_operator(value: str, *, stroke: bool) -> str:
    rgb = _rgb(value)
    if rgb is None:
        return ""
    operator = "RG" if stroke else "rg"
    components = " ".join(_pdf_number(component / 255.0) for component in rgb)
    return f"{components} {operator}\n"


def _point(x: Any, y: Any, page_height: float) -> tuple[float, float]:
    coordinate_x = _number(x, "x")
    coordinate_y = _number(page_height - _number(y, "y"), "y après conversion PDF")
    return coordinate_x, coordinate_y


def _shape_path(shape: str, attributes: Mapping[str, Any], page_height: float) -> str:
    if shape == "rect":
        x = _number(attributes["x"], "rect.x")
        source_y = _number(attributes["y"], "rect.y")
        width = _number(attributes["width"], "rect.width", positive=True)
        height = _number(attributes["height"], "rect.height", positive=True)
        y = _number(page_height - source_y - height, "rect.y après conversion PDF")
        _number(x + width, "rect.x plus width")
        _number(y + height, "rect.y plus height")
        return f"{_pdf_number(x)} {_pdf_number(y)} {_pdf_number(width)} {_pdf_number(height)} re\n"

    if shape in {"circle", "ellipse"}:
        cx = _number(attributes["cx"], f"{shape}.cx")
        cy = _number(page_height - _number(attributes["cy"], f"{shape}.cy"), f"{shape}.cy après conversion PDF")
        if shape == "circle":
            rx = ry = _number(attributes["r"], "circle.r", positive=True)
        else:
            rx = _number(attributes["rx"], "ellipse.rx", positive=True)
            ry = _number(attributes["ry"], "ellipse.ry", positive=True)
        _number(cx + rx, f"{shape}.x maximal")
        _number(cx - rx, f"{shape}.x minimal")
        _number(cy + ry, f"{shape}.y maximal")
        _number(cy - ry, f"{shape}.y minimal")
        kx = rx * _BEZIER_KAPPA
        ky = ry * _BEZIER_KAPPA
        right = cx + rx
        left = cx - rx
        top = cy + ry
        bottom = cy - ry
        return (
            f"{_pdf_number(right)} {_pdf_number(cy)} m\n"
            f"{_pdf_number(right)} {_pdf_number(cy + ky)} "
            f"{_pdf_number(cx + kx)} {_pdf_number(top)} {_pdf_number(cx)} {_pdf_number(top)} c\n"
            f"{_pdf_number(cx - kx)} {_pdf_number(top)} "
            f"{_pdf_number(left)} {_pdf_number(cy + ky)} {_pdf_number(left)} {_pdf_number(cy)} c\n"
            f"{_pdf_number(left)} {_pdf_number(cy - ky)} "
            f"{_pdf_number(cx - kx)} {_pdf_number(bottom)} {_pdf_number(cx)} {_pdf_number(bottom)} c\n"
            f"{_pdf_number(cx + kx)} {_pdf_number(bottom)} "
            f"{_pdf_number(right)} {_pdf_number(cy - ky)} {_pdf_number(right)} {_pdf_number(cy)} c\nh\n"
        )

    if shape == "line":
        x1, y1 = _point(attributes["x1"], attributes["y1"], page_height)
        x2, y2 = _point(attributes["x2"], attributes["y2"], page_height)
        return f"{_pdf_number(x1)} {_pdf_number(y1)} m\n{_pdf_number(x2)} {_pdf_number(y2)} l\n"

    points = attributes["points"]
    x, y = _point(points[0], points[1], page_height)
    commands = [f"{_pdf_number(x)} {_pdf_number(y)} m\n"]
    for offset in range(2, len(points), 2):
        x, y = _point(points[offset], points[offset + 1], page_height)
        commands.append(f"{_pdf_number(x)} {_pdf_number(y)} l\n")
    if shape == "polygon":
        commands.append("h\n")
    return "".join(commands)


def _render_page(scene: Mapping[str, Any]) -> bytes:
    page_height = _number(scene["height"], "height", positive=True)
    content: list[str] = []
    for item in scene["elements"]:
        shape = item["type"]
        attributes = item["attributes"]
        fill = attributes.get("fill", "black")
        stroke = attributes.get("stroke", "none")
        stroke_width = _number(attributes.get("stroke-width", 1), "stroke-width", positive=True)
        has_fill = fill != "none" and shape != "line"
        has_stroke = stroke != "none"
        content.append("q\n")
        if has_fill:
            content.append(_rgb_operator(fill, stroke=False))
        if has_stroke:
            content.append(_rgb_operator(stroke, stroke=True))
            content.append(f"{_pdf_number(stroke_width)} w\n")
        content.append(_shape_path(shape, attributes, page_height))
        if has_fill and has_stroke:
            content.append("B\n")
        elif has_fill:
            content.append("f\n")
        elif has_stroke:
            content.append("S\n")
        else:
            content.append("n\n")
        content.append("Q\n")
    encoded = "".join(content).encode("ascii")
    if len(encoded) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le flux vectoriel PDF dépasse 8 Mio.")
    return encoded


def _parse_text_annotations(payload: bytes) -> dict[str, Any]:
    if len(payload) > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("Les annotations JSON dépassent 8 Mio.")
    value = _parse_json(payload)
    if not isinstance(value, dict) or set(value) != {"labels"}:
        raise PdfVectorAdapterError("Les annotations doivent contenir exactement labels.")
    labels = value["labels"]
    if not isinstance(labels, list) or len(labels) > _MAX_TEXT_LABELS:
        raise PdfVectorAdapterError("Les annotations doivent contenir au plus 256 labels.")

    encoded_total = 0
    normalized: list[dict[str, Any]] = []
    for index, label in enumerate(labels):
        if not isinstance(label, dict):
            raise PdfVectorAdapterError(f"labels[{index}] doit être un objet.")
        keys = frozenset(label)
        required = {"x", "y", "text", "font_size"}
        if keys not in {frozenset(required), frozenset(required | {"color"})}:
            raise PdfVectorAdapterError(
                f"labels[{index}] doit contenir x, y, text, font_size et color optionnel."
            )
        _number(label["x"], f"labels[{index}].x")
        _number(label["y"], f"labels[{index}].y")
        font_size = _number(label["font_size"], f"labels[{index}].font_size", positive=True)
        if not 1 <= font_size <= 72:
            raise PdfVectorAdapterError("La taille du texte doit rester entre 1 et 72 points.")
        text = label["text"]
        if not isinstance(text, str) or not text:
            raise PdfVectorAdapterError(f"labels[{index}].text doit être une chaîne non vide.")
        if any(unicodedata.category(character) in {"Cc", "Cf", "Cs"} for character in text):
            raise PdfVectorAdapterError("Les caractères de contrôle ou de formatage sont refusés.")
        try:
            encoded = text.encode("cp1252", errors="strict")
        except UnicodeEncodeError as exc:
            raise PdfVectorAdapterError(
                "Le texte doit être représentable par l'encodage PDF WinAnsi/CP1252."
            ) from exc
        encoded_total += len(encoded)
        if encoded_total > _MAX_TEXT_BYTES:
            raise PdfVectorAdapterError("Les annotations dépassent 65536 octets CP1252.")

        normalized_label = {
            "x": label["x"],
            "y": label["y"],
            "text": text,
            "font_size": label["font_size"],
        }
        if "color" in label:
            color = _paint(label["color"], "color")
            if color == "none":
                raise PdfVectorAdapterError("Une annotation texte doit avoir une couleur visible.")
            normalized_label["color"] = color
        normalized.append(normalized_label)
    return {"labels": normalized}


def _render_text_annotations(annotations: Mapping[str, Any], page_height: float) -> bytes:
    content: list[str] = []
    for label in annotations["labels"]:
        x = _number(label["x"], "label.x")
        y = _number(page_height - _number(label["y"], "label.y"), "label.y après conversion PDF")
        font_size = _number(label["font_size"], "font_size", positive=True)
        color = label.get("color", "black")
        text_bytes = label["text"].encode("cp1252", errors="strict")
        content.extend(
            (
                "q\n",
                _rgb_operator(color, stroke=False),
                "BT\n/F1 ",
                _pdf_number(font_size),
                " Tf\n",
                _pdf_number(x),
                " ",
                _pdf_number(y),
                " Td\n<",
                text_bytes.hex().upper(),
                "> Tj\nET\nQ\n",
            )
        )
    encoded = "".join(content).encode("ascii")
    if len(encoded) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le flux texte PDF dépasse 8 Mio.")
    return encoded


def _parse_multipage_document(payload: bytes) -> dict[str, Any]:
    if len(payload) > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("Le document JSON dépasse 8 Mio.")
    value = _parse_json(payload)
    if not isinstance(value, dict) or set(value) != {"pages"}:
        raise PdfVectorAdapterError("Le document doit contenir exactement pages.")
    pages = value["pages"]
    if (
        not isinstance(pages, list)
        or not _MIN_DOCUMENT_PAGES <= len(pages) <= _MAX_DOCUMENT_PAGES
    ):
        raise PdfVectorAdapterError("Le document doit contenir de 2 à 32 pages ordonnées.")

    normalized_pages: list[dict[str, Any]] = []
    total_shapes = 0
    total_points = 0
    total_labels = 0
    total_text_bytes = 0
    page_dimensions: tuple[float, float] | None = None
    for index, page in enumerate(pages):
        if not isinstance(page, dict) or set(page) != {"scene", "annotations"}:
            raise PdfVectorAdapterError(
                f"pages[{index}] doit contenir exactement scene et annotations."
            )
        scene_payload = _canonical_json(page["scene"])
        annotations_payload = _canonical_json(page["annotations"])
        scene = _parse_scene(scene_payload)
        annotations = _parse_text_annotations(annotations_payload)

        dimensions = (
            _number(scene["width"], f"pages[{index}].scene.width", positive=True),
            _number(scene["height"], f"pages[{index}].scene.height", positive=True),
        )
        if page_dimensions is None:
            page_dimensions = dimensions
        elif dimensions != page_dimensions:
            raise PdfVectorAdapterError("Toutes les pages doivent avoir les mêmes dimensions.")

        total_shapes += len(scene["elements"])
        total_points += sum(
            len(item["attributes"]["points"]) // 2
            for item in scene["elements"]
            if item["type"] in {"polygon", "polyline"}
        )
        total_labels += len(annotations["labels"])
        total_text_bytes += sum(
            len(label["text"].encode("cp1252", errors="strict"))
            for label in annotations["labels"]
        )
        if total_shapes > _MAX_DOCUMENT_SHAPES:
            raise PdfVectorAdapterError("Le document dépasse 8000 primitives.")
        if total_points > _MAX_DOCUMENT_POINTS:
            raise PdfVectorAdapterError("Le document dépasse 100000 paires polygon/polyline.")
        if total_labels > _MAX_TEXT_LABELS:
            raise PdfVectorAdapterError("Le document dépasse 256 labels.")
        if total_text_bytes > _MAX_TEXT_BYTES:
            raise PdfVectorAdapterError("Le document dépasse 65536 octets CP1252.")
        normalized_pages.append({"scene": scene, "annotations": annotations})

    return {"pages": normalized_pages}


def _build_annotated_pdf(
    scene: Mapping[str, Any], annotations: Mapping[str, Any]
) -> tuple[bytes, bytes, bytes]:
    scene_json = _canonical_json(scene)
    annotations_json = _canonical_json(annotations)
    source_json = _canonical_json({"annotations": annotations, "scene": scene})
    source_hex = source_json.hex().upper().encode("ascii")
    if len(source_hex) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le PDF dépasserait 8 Mio avec sa source JSON intégrée.")
    page_height = _number(scene["height"], "height", positive=True)
    stream = _render_page(scene) + _render_text_annotations(annotations, page_height)
    if len(source_hex) + len(stream) + 2_500 > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le PDF dépasserait 8 Mio avec ses primitives et annotations.")

    info = (
        b"<< /Producer (OWOW PDF annotated vector reference) /Creator (OWOW) "
        b"/OWOWProfile (owow-svg-annotated-pdf-v1) /OWOWSourceHex <"
        + source_hex
        + b"> >>"
    )
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "
            + _pdf_number(_number(scene["width"], "width", positive=True)).encode("ascii")
            + b" "
            + _pdf_number(_number(scene["height"], "height", positive=True)).encode("ascii")
            + b"] /Resources << /Font << /F1 6 0 R >> >> /Contents 4 0 R >>"
        ),
        b"<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"endstream",
        info,
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    )
    output = bytearray(_PDF_HEADER)
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
        if len(output) > _MAX_PDF_BYTES:
            raise PdfVectorAdapterError("La sortie PDF annotée dépasse 8 Mio.")

    xref_offset = len(output)
    output.extend(b"xref\n0 7\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        b"trailer\n<< /Size 7 /Root 1 0 R /Info 5 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii")
        + b"\n%%EOF\n"
    )
    if len(output) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("La sortie PDF annotée dépasse 8 Mio.")
    return bytes(output), scene_json, annotations_json


def _annotated_primitives_to_pdf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Create a bounded canonical PDF page with separately supplied text labels."""

    del context
    _no_parameters(parameters)
    readers = _readers_for_ports(inputs, {"scene", "annotations"})
    scene_payload = _read_limited(readers["scene"], _MAX_JSON_BYTES, "La scène JSON")
    annotation_payload = _read_limited(readers["annotations"], _MAX_JSON_BYTES, "Les annotations JSON")
    scene = _parse_scene(scene_payload)
    annotations = _parse_text_annotations(annotation_payload)
    pdf, _, _ = _build_annotated_pdf(scene, annotations)
    return {"pdf": _chunks(pdf)}


def _pdf_to_annotated_primitives_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Recover scene and labels only from this exact canonical PDF profile."""

    del context
    _no_parameters(parameters)
    payload = _read_limited(_one_reader(inputs, "pdf"), _MAX_PDF_BYTES, "Le PDF annoté")
    if not payload.startswith(_PDF_HEADER):
        raise PdfVectorAdapterError("Seul un PDF 1.7 annoté canonique OWOW est accepté.")
    profile = b"/OWOWProfile (" + _ANNOTATED_PDF_PROFILE + b")"
    source_match = _PDF_SOURCE_PATTERN.search(payload)
    if (
        payload.count(profile) != 1
        or source_match is None
        or _PDF_SOURCE_PATTERN.search(payload, source_match.end()) is not None
    ):
        raise PdfVectorAdapterError("Le PDF annoté ne porte pas l'unique marqueur canonique attendu.")
    source_hex = source_match.group(1)
    if len(source_hex) % 2 or len(source_hex) // 2 > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("La source du PDF annoté est mal formée ou dépasse 8 Mio.")
    try:
        source_json = bytes.fromhex(source_hex.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PdfVectorAdapterError("La source hexadécimale du PDF annoté est mal formée.") from exc
    bundle = _parse_json(source_json)
    if not isinstance(bundle, dict) or set(bundle) != {"scene", "annotations"}:
        raise PdfVectorAdapterError("La source du PDF annoté doit contenir scene et annotations.")
    scene = _parse_scene(_canonical_json(bundle["scene"]))
    annotations = _parse_text_annotations(_canonical_json(bundle["annotations"]))
    canonical_bundle = _canonical_json({"annotations": annotations, "scene": scene})
    if canonical_bundle != source_json:
        raise PdfVectorAdapterError("La source intégrée n'est pas canonique pour ce profil PDF annoté.")
    expected, scene_json, annotations_json = _build_annotated_pdf(scene, annotations)
    if expected != payload:
        raise PdfVectorAdapterError("Le PDF annoté est modifié ou hors profil canonique.")
    return {"scene": _chunks(scene_json), "annotations": _chunks(annotations_json)}


def _build_multipage_pdf(document: Mapping[str, Any], source_json: bytes) -> bytes:
    pages = document["pages"]
    page_count = len(pages)
    source_hex = source_json.hex().upper().encode("ascii")
    if len(source_hex) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le PDF dépasserait 8 Mio avec sa source JSON intégrée.")

    first_scene = pages[0]["scene"]
    page_width = _pdf_number(
        _number(first_scene["width"], "width", positive=True)
    ).encode("ascii")
    page_height = _pdf_number(
        _number(first_scene["height"], "height", positive=True)
    ).encode("ascii")
    page_objects: list[bytes] = []
    content_objects: list[bytes] = []
    for index, page in enumerate(pages):
        scene = page["scene"]
        annotations = page["annotations"]
        stream = _render_page(scene) + _render_text_annotations(
            annotations, _number(scene["height"], "height", positive=True)
        )
        if len(stream) > _MAX_PDF_BYTES:
            raise PdfVectorAdapterError(f"Le flux de la page {index + 1} dépasse 8 Mio.")
        content_object_number = page_count + 3 + index
        page_objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "
            + page_width
            + b" "
            + page_height
            + b"] /Resources << /Font << /F1 "
            + str(2 * page_count + 4).encode("ascii")
            + b" 0 R >> >> /Contents "
            + str(content_object_number).encode("ascii")
            + b" 0 R >>"
        )
        content_objects.append(
            b"<< /Length "
            + str(len(stream)).encode("ascii")
            + b" >>\nstream\n"
            + stream
            + b"endstream"
        )

    kids = b" ".join(
        f"{3 + index} 0 R".encode("ascii") for index in range(page_count)
    )
    info_object_number = 2 * page_count + 3
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids ["
        + kids
        + b"] /Count "
        + str(page_count).encode("ascii")
        + b" >>",
        *page_objects,
        *content_objects,
        (
            b"<< /Producer (OWOW PDF multipage vector reference) /Creator (OWOW) "
            b"/OWOWProfile ("
            + _MULTIPAGE_PDF_PROFILE
            + b") /OWOWSourceHex <"
            + source_hex
            + b"> >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    expected_object_count = 2 * page_count + 4
    if len(objects) != expected_object_count:
        raise PdfVectorAdapterError("Le nombre d'objets du PDF multipage est incohérent.")

    output = bytearray(_PDF_HEADER)
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
        if len(output) > _MAX_PDF_BYTES:
            raise PdfVectorAdapterError("La sortie PDF multipage dépasse 8 Mio.")

    xref_offset = len(output)
    size = expected_object_count + 1
    output.extend(f"xref\n0 {size}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        b"trailer\n<< /Size "
        + str(size).encode("ascii")
        + b" /Root 1 0 R /Info "
        + str(info_object_number).encode("ascii")
        + b" 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii")
        + b"\n%%EOF\n"
    )
    if len(output) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("La sortie PDF multipage dépasse 8 Mio.")
    return bytes(output)


def _multipage_vector_to_pdf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Create a bounded canonical PDF 1.7 document with ordered vector pages."""

    del context
    _no_parameters(parameters)
    payload = _read_limited(
        _one_reader(inputs, "document"), _MAX_JSON_BYTES, "Le document JSON"
    )
    document = _parse_multipage_document(payload)
    canonical = _canonical_json(document)
    return {"pdf": _chunks(_build_multipage_pdf(document, canonical))}


def _pdf_to_multipage_vector_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Recover the canonical multipage spec only from this exact profile."""

    del context
    _no_parameters(parameters)
    payload = _read_limited(_one_reader(inputs, "pdf"), _MAX_PDF_BYTES, "Le PDF multipage")
    if not payload.startswith(_PDF_HEADER):
        raise PdfVectorAdapterError("Seul un PDF 1.7 multipage canonique OWOW est accepté.")
    profile = b"/OWOWProfile (" + _MULTIPAGE_PDF_PROFILE + b")"
    source_match = _PDF_SOURCE_PATTERN.search(payload)
    if (
        payload.count(profile) != 1
        or source_match is None
        or _PDF_SOURCE_PATTERN.search(payload, source_match.end()) is not None
    ):
        raise PdfVectorAdapterError(
            "Le PDF multipage ne porte pas l'unique marqueur canonique attendu."
        )
    source_hex = source_match.group(1)
    if len(source_hex) % 2 or len(source_hex) // 2 > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError(
            "La source du PDF multipage est mal formée ou dépasse 8 Mio."
        )
    try:
        source_json = bytes.fromhex(source_hex.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PdfVectorAdapterError(
            "La source hexadécimale du PDF multipage est mal formée."
        ) from exc
    document = _parse_multipage_document(source_json)
    canonical = _canonical_json(document)
    if canonical != source_json:
        raise PdfVectorAdapterError(
            "La source intégrée n'est pas le JSON canonique du profil multipage."
        )
    expected = _build_multipage_pdf(document, canonical)
    if expected != payload:
        raise PdfVectorAdapterError("Le PDF multipage est modifié ou hors profil canonique.")
    return {"document": _chunks(canonical)}


def _build_pdf(scene: Mapping[str, Any], source_json: bytes) -> bytes:
    source_hex = source_json.hex().upper().encode("ascii")
    if len(source_hex) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le PDF dépasserait 8 Mio avec sa source JSON intégrée.")
    stream = _render_page(scene)
    if len(source_hex) + len(stream) + 2_048 > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le PDF dépasserait 8 Mio avec sa géométrie et sa source intégrée.")

    info = (
        b"<< /Producer (OWOW PDF vector reference) /Creator (OWOW) "
        b"/OWOWProfile (owow-svg-primitive-pdf-v1) /OWOWSourceHex <"
        + source_hex
        + b"> >>"
    )
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "
            + _pdf_number(_number(scene["width"], "width", positive=True)).encode("ascii")
            + b" "
            + _pdf_number(_number(scene["height"], "height", positive=True)).encode("ascii")
            + b"] /Resources << >> /Contents 4 0 R >>"
        ),
        b"<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"endstream",
        info,
    )
    output = bytearray(_PDF_HEADER)
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
        if len(output) > _MAX_PDF_BYTES:
            raise PdfVectorAdapterError("La sortie PDF dépasse 8 Mio.")

    xref_offset = len(output)
    output.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        b"trailer\n<< /Size 6 /Root 1 0 R /Info 5 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii")
        + b"\n%%EOF\n"
    )
    if len(output) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("La sortie PDF dépasse 8 Mio.")
    return bytes(output)


def _chunks(data: bytes) -> Iterable[bytes]:
    for offset in range(0, len(data), _JSON_CHUNK_BYTES):
        yield data[offset : offset + _JSON_CHUNK_BYTES]
    if not data:
        yield b""


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise PdfVectorAdapterError("Cette opération n'accepte aucun paramètre libre ou chemin externe.")


def _primitives_to_pdf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Create one canonical PDF vector page from an explicit primitive spec."""

    del context
    _no_parameters(parameters)
    source_json = _read_limited(_one_reader(inputs, "scene"), _MAX_JSON_BYTES, "La scène JSON")
    scene = _parse_scene(source_json)
    canonical = _canonical_json(scene)
    return {"pdf": _chunks(_build_pdf(scene, canonical))}


def _pdf_to_primitives_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Recover the embedded spec from this profile's PDF; never parse arbitrary PDF."""

    del context
    _no_parameters(parameters)
    payload = _read_limited(_one_reader(inputs, "pdf"), _MAX_PDF_BYTES, "Le PDF")
    if not payload.startswith(_PDF_HEADER):
        raise PdfVectorAdapterError("Seul un PDF 1.7 canonique OWOW est accepté; aucun PDF général n'est analysé.")
    profile = b"/OWOWProfile (" + _PDF_PROFILE + b")"
    source_match = _PDF_SOURCE_PATTERN.search(payload)
    if (
        payload.count(profile) != 1
        or source_match is None
        or _PDF_SOURCE_PATTERN.search(payload, source_match.end()) is not None
    ):
        raise PdfVectorAdapterError("Le PDF ne porte pas l'unique marqueur canonique de ce profil.")
    source_hex = source_match.group(1)
    if len(source_hex) % 2 or len(source_hex) // 2 > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("La source intégrée du PDF est mal formée ou dépasse 8 Mio.")
    try:
        source_json = bytes.fromhex(source_hex.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PdfVectorAdapterError("La source hexadécimale du PDF est mal formée.") from exc
    scene = _parse_scene(source_json)
    canonical = _canonical_json(scene)
    if canonical != source_json:
        raise PdfVectorAdapterError("La source embarquée n'est pas le JSON canonique de ce profil.")
    expected = _build_pdf(scene, canonical)
    if expected != payload:
        raise PdfVectorAdapterError("Le PDF est modifié ou hors profil; aucun lecteur PDF général n'est fourni.")
    return {"scene": _chunks(canonical)}


def _parse_report_document(payload: bytes) -> dict[str, Any]:
    """Validate a fixed-grid, text-only report document for the report profile."""

    if len(payload) > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("Le document JSON dépasse 8 Mio.")
    value = _parse_json(payload)
    if not isinstance(value, dict) or set(value) != {"pages"}:
        raise PdfVectorAdapterError("Le rapport doit contenir exactement pages.")
    pages = value["pages"]
    if (
        not isinstance(pages, list)
        or not _MIN_DOCUMENT_PAGES <= len(pages) <= _MAX_DOCUMENT_PAGES
    ):
        raise PdfVectorAdapterError("Le rapport doit contenir de 2 à 32 pages ordonnées.")

    normalized_pages: list[dict[str, Any]] = []
    page_dimensions: tuple[float, float] | None = None
    total_shapes = 0
    total_points = 0
    total_labels = 0
    total_tables = 0
    total_cells = 0
    total_text_bytes = 0

    for page_index, page in enumerate(pages):
        if not isinstance(page, dict) or set(page) != {"scene", "annotations", "tables"}:
            raise PdfVectorAdapterError(
                f"pages[{page_index}] doit contenir exactement scene, annotations et tables."
            )
        scene = _parse_scene(_canonical_json(page["scene"]))
        annotations = _parse_text_annotations(_canonical_json(page["annotations"]))
        dimensions = (
            _number(scene["width"], f"pages[{page_index}].scene.width", positive=True),
            _number(scene["height"], f"pages[{page_index}].scene.height", positive=True),
        )
        if page_dimensions is None:
            page_dimensions = dimensions
        elif dimensions != page_dimensions:
            raise PdfVectorAdapterError("Toutes les pages du rapport doivent avoir les mêmes dimensions.")

        total_shapes += len(scene["elements"])
        total_points += sum(
            len(item["attributes"]["points"]) // 2
            for item in scene["elements"]
            if item["type"] in {"polygon", "polyline"}
        )
        total_labels += len(annotations["labels"])
        total_text_bytes += sum(
            len(label["text"].encode("cp1252", errors="strict"))
            for label in annotations["labels"]
        )
        if total_shapes > _MAX_DOCUMENT_SHAPES:
            raise PdfVectorAdapterError("Le rapport dépasse 8000 primitives.")
        if total_points > _MAX_DOCUMENT_POINTS:
            raise PdfVectorAdapterError("Le rapport dépasse 100000 paires de points.")
        if total_labels > _MAX_TEXT_LABELS:
            raise PdfVectorAdapterError("Le rapport dépasse 256 labels.")
        if total_text_bytes > _MAX_TEXT_BYTES:
            raise PdfVectorAdapterError(
                "Le rapport dépasse 65536 octets CP1252 entre labels et cellules."
            )

        tables = page["tables"]
        if (
            not isinstance(tables, list)
            or len(tables) > _MAX_REPORT_TABLES_PER_PAGE
        ):
            raise PdfVectorAdapterError("Chaque page accepte au plus quatre tables.")
        total_tables += len(tables)
        if total_tables > _MAX_REPORT_TABLES:
            raise PdfVectorAdapterError("Le rapport dépasse 128 tables.")

        normalized_tables: list[dict[str, Any]] = []
        for table_index, table in enumerate(tables):
            label = f"pages[{page_index}].tables[{table_index}]"
            required = {
                "x",
                "y",
                "column_widths",
                "row_heights",
                "cells",
                "header_rows",
                "font_size",
                "alignments",
            }
            if not isinstance(table, dict) or set(table) != required:
                raise PdfVectorAdapterError(
                    f"{label} doit contenir exactement x, y, column_widths, row_heights, cells, "
                    "header_rows, font_size et alignments."
                )
            x = _number(table["x"], f"{label}.x")
            y = _number(table["y"], f"{label}.y")
            if x < 0 or y < 0:
                raise PdfVectorAdapterError(f"{label} doit commencer dans la page.")

            column_widths = table["column_widths"]
            row_heights = table["row_heights"]
            cells = table["cells"]
            alignments = table["alignments"]
            if (
                not isinstance(column_widths, list)
                or not 1 <= len(column_widths) <= _MAX_REPORT_COLUMNS
            ):
                raise PdfVectorAdapterError(f"{label} doit avoir de 1 à 16 colonnes.")
            if (
                not isinstance(row_heights, list)
                or not 1 <= len(row_heights) <= _MAX_REPORT_ROWS
            ):
                raise PdfVectorAdapterError(f"{label} doit avoir de 1 à 128 lignes.")
            if not isinstance(cells, list) or len(cells) != len(row_heights):
                raise PdfVectorAdapterError(f"{label}.cells doit avoir une ligne par row_height.")
            if not isinstance(alignments, list) or len(alignments) != len(column_widths):
                raise PdfVectorAdapterError(f"{label}.alignments doit avoir une valeur par colonne.")
            if any(
                not isinstance(alignment, str)
                or alignment not in {"left", "center", "right"}
                for alignment in alignments
            ):
                raise PdfVectorAdapterError(f"{label}.alignments accepte left, center ou right.")
            header_rows = table["header_rows"]
            if type(header_rows) is not int or header_rows not in {0, 1}:
                raise PdfVectorAdapterError(f"{label}.header_rows doit valoir 0 ou 1.")

            font_size = _number(table["font_size"], f"{label}.font_size", positive=True)
            if not _MIN_REPORT_FONT_SIZE <= font_size <= _MAX_REPORT_FONT_SIZE:
                raise PdfVectorAdapterError(f"{label}.font_size doit rester entre 4 et 24 points.")

            normalized_widths: list[float | int] = []
            for column_index, width in enumerate(column_widths):
                number = _number(width, f"{label}.column_widths[{column_index}]", positive=True)
                if number <= 2 * _REPORT_CELL_PADDING:
                    raise PdfVectorAdapterError(f"{label}.column_widths doit dépasser 4 points.")
                normalized_widths.append(width)

            normalized_heights: list[float | int] = []
            for row_index, height in enumerate(row_heights):
                number = _number(height, f"{label}.row_heights[{row_index}]", positive=True)
                if number < font_size + 2 * _REPORT_CELL_PADDING:
                    raise PdfVectorAdapterError(
                        f"{label}.row_heights[{row_index}] doit valoir font_size + au moins 4 points."
                    )
                normalized_heights.append(height)

            table_width = math.fsum(float(width) for width in normalized_widths)
            table_height = math.fsum(float(height) for height in normalized_heights)
            if not math.isfinite(table_width) or not math.isfinite(table_height):
                raise PdfVectorAdapterError(f"{label} a des dimensions totales non finies.")
            if x + table_width > dimensions[0] or y + table_height > dimensions[1]:
                raise PdfVectorAdapterError(f"{label} doit tenir entièrement dans la page.")

            normalized_cells: list[list[str]] = []
            for row_index, row in enumerate(cells):
                if not isinstance(row, list) or len(row) != len(column_widths):
                    raise PdfVectorAdapterError(
                        f"{label}.cells[{row_index}] doit contenir une cellule par colonne."
                    )
                normalized_row: list[str] = []
                for column_index, text in enumerate(row):
                    if not isinstance(text, str):
                        raise PdfVectorAdapterError(
                            f"{label}.cells[{row_index}][{column_index}] doit être du texte."
                        )
                    if any(unicodedata.category(character) in {"Cc", "Cf", "Cs"} for character in text):
                        raise PdfVectorAdapterError("Les contrôles et caractères de formatage sont refusés.")
                    try:
                        encoded = text.encode("cp1252", errors="strict")
                    except UnicodeEncodeError as exc:
                        raise PdfVectorAdapterError(
                            "Chaque cellule doit être représentable en CP1252/WinAnsi."
                        ) from exc
                    text_width = len(encoded) * _REPORT_COURIER_WIDTH * font_size
                    usable_width = float(normalized_widths[column_index]) - 2 * _REPORT_CELL_PADDING
                    if text_width > usable_width:
                        raise PdfVectorAdapterError(
                            f"{label}.cells[{row_index}][{column_index}] dépasse la largeur fixe de sa cellule."
                        )
                    total_text_bytes += len(encoded)
                    total_cells += 1
                    if total_text_bytes > _MAX_TEXT_BYTES:
                        raise PdfVectorAdapterError(
                            "Le rapport dépasse 65536 octets CP1252 entre labels et cellules."
                        )
                    if total_cells > _MAX_REPORT_CELLS:
                        raise PdfVectorAdapterError("Le rapport dépasse 16384 cellules.")
                    normalized_row.append(text)
                normalized_cells.append(normalized_row)

            normalized_tables.append(
                {
                    "x": table["x"],
                    "y": table["y"],
                    "column_widths": normalized_widths,
                    "row_heights": normalized_heights,
                    "cells": normalized_cells,
                    "header_rows": header_rows,
                    "font_size": table["font_size"],
                    "alignments": list(alignments),
                }
            )
        normalized_pages.append(
            {"scene": scene, "annotations": annotations, "tables": normalized_tables}
        )

    if total_text_bytes > _MAX_TEXT_BYTES:
        raise PdfVectorAdapterError("Le rapport dépasse 65536 octets CP1252 entre labels et cellules.")
    return {"pages": normalized_pages}


def _render_report_tables(tables: Sequence[Mapping[str, Any]], page_height: float) -> bytes:
    """Render bounded fixed-grid tables using the standard Courier PDF fonts."""

    content: list[str] = []
    for table in tables:
        widths = [float(width) for width in table["column_widths"]]
        heights = [float(height) for height in table["row_heights"]]
        x = float(table["x"])
        top = float(table["y"])
        table_width = math.fsum(widths)
        table_height = math.fsum(heights)

        content.extend(
            (
                "q\n1 1 1 rg\n",
                _pdf_number(x),
                " ",
                _pdf_number(page_height - top - table_height),
                " ",
                _pdf_number(table_width),
                " ",
                _pdf_number(table_height),
                " re f\nQ\n",
            )
        )
        content.append("q\n0 G\n0.5 w\n")

        row_offset = 0.0
        for row_height in heights:
            pdf_y = page_height - (top + row_offset)
            content.extend(
                (
                    _pdf_number(x),
                    " ",
                    _pdf_number(pdf_y),
                    " m\n",
                    _pdf_number(x + table_width),
                    " ",
                    _pdf_number(pdf_y),
                    " l S\n",
                )
            )
            row_offset += row_height
        bottom_y = page_height - (top + table_height)
        content.extend(
            (
                _pdf_number(x),
                " ",
                _pdf_number(bottom_y),
                " m\n",
                _pdf_number(x + table_width),
                " ",
                _pdf_number(bottom_y),
                " l S\n",
            )
        )

        column_offset = 0.0
        for width in widths:
            pdf_x = x + column_offset
            content.extend(
                (
                    _pdf_number(pdf_x),
                    " ",
                    _pdf_number(page_height - top),
                    " m\n",
                    _pdf_number(pdf_x),
                    " ",
                    _pdf_number(bottom_y),
                    " l S\n",
                )
            )
            column_offset += width
        right_x = x + table_width
        content.extend(
            (
                _pdf_number(right_x),
                " ",
                _pdf_number(page_height - top),
                " m\n",
                _pdf_number(right_x),
                " ",
                _pdf_number(bottom_y),
                " l S\nQ\n",
            )
        )

        row_top = top
        for row_index, row in enumerate(table["cells"]):
            row_height = heights[row_index]
            column_left = x
            font_name = "/F3" if table["header_rows"] == 1 and row_index == 0 else "/F2"
            font_size = float(table["font_size"])
            for column_index, text in enumerate(row):
                width = widths[column_index]
                encoded = text.encode("cp1252", errors="strict")
                text_width = len(encoded) * _REPORT_COURIER_WIDTH * font_size
                alignment = table["alignments"][column_index]
                if alignment == "left":
                    text_x = column_left + _REPORT_CELL_PADDING
                elif alignment == "center":
                    text_x = column_left + (width - text_width) / 2
                else:
                    text_x = column_left + width - _REPORT_CELL_PADDING - text_width
                baseline_from_top = (
                    row_top
                    + (row_height - (0.629 + 0.157) * font_size) / 2
                    + 0.629 * font_size
                )
                baseline_y = page_height - baseline_from_top
                content.extend(
                    (
                        "q\n0 g\nBT\n",
                        font_name,
                        " ",
                        _pdf_number(font_size),
                        " Tf\n",
                        _pdf_number(text_x),
                        " ",
                        _pdf_number(baseline_y),
                        " Td\n<",
                        encoded.hex().upper(),
                        "> Tj\nET\nQ\n",
                    )
                )
                column_left += width
            row_top += row_height

    encoded_content = "".join(content).encode("ascii")
    if len(encoded_content) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Les tables dépassent 8 Mio de flux PDF.")
    return encoded_content


def _build_report_pdf(document: Mapping[str, Any], source_json: bytes) -> bytes:
    """Build a canonical multipage report without changing older PDF profiles."""

    pages = document["pages"]
    page_count = len(pages)
    source_hex = source_json.hex().upper().encode("ascii")
    if len(source_hex) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("Le PDF dépasserait 8 Mio avec sa source JSON intégrée.")
    first_scene = pages[0]["scene"]
    page_width = _pdf_number(_number(first_scene["width"], "width", positive=True)).encode("ascii")
    page_height_number = _number(first_scene["height"], "height", positive=True)
    page_height = _pdf_number(page_height_number).encode("ascii")
    page_objects: list[bytes] = []
    content_objects: list[bytes] = []
    font_dictionary = (
        b"/F1 "
        + str(2 * page_count + 4).encode("ascii")
        + b" 0 R /F2 "
        + str(2 * page_count + 5).encode("ascii")
        + b" 0 R /F3 "
        + str(2 * page_count + 6).encode("ascii")
        + b" 0 R"
    )
    for index, page in enumerate(pages):
        scene = page["scene"]
        height = _number(scene["height"], "height", positive=True)
        stream = (
            _render_page(scene)
            + _render_text_annotations(page["annotations"], height)
            + _render_report_tables(page["tables"], height)
        )
        if len(stream) > _MAX_PDF_BYTES:
            raise PdfVectorAdapterError(f"Le flux de la page {index + 1} dépasse 8 Mio.")
        content_number = page_count + 3 + index
        page_objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 "
            + page_width
            + b" "
            + page_height
            + b"] /Resources << /Font << "
            + font_dictionary
            + b" >> >> /Contents "
            + str(content_number).encode("ascii")
            + b" 0 R >>"
        )
        content_objects.append(
            b"<< /Length "
            + str(len(stream)).encode("ascii")
            + b" >>\nstream\n"
            + stream
            + b"endstream"
        )

    kids = b" ".join(f"{3 + index} 0 R".encode("ascii") for index in range(page_count))
    info_number = 2 * page_count + 3
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [" + kids + b"] /Count " + str(page_count).encode("ascii") + b" >>",
        *page_objects,
        *content_objects,
        (
            b"<< /Producer (OWOW PDF report reference) /Creator (OWOW) /OWOWProfile ("
            + _REPORT_PDF_PROFILE
            + b") /OWOWSourceHex <"
            + source_hex
            + b"> >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>",
    ]
    object_count = 2 * page_count + 6
    if len(objects) != object_count:
        raise PdfVectorAdapterError("Le nombre d'objets du rapport PDF est incohérent.")

    output = bytearray(_PDF_HEADER)
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode("ascii"))
        output.extend(body)
        output.extend(b"\nendobj\n")
        if len(output) > _MAX_PDF_BYTES:
            raise PdfVectorAdapterError("La sortie PDF du rapport dépasse 8 Mio.")

    xref_offset = len(output)
    xref_size = object_count + 1
    output.extend(f"xref\n0 {xref_size}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.extend(
        b"trailer\n<< /Size "
        + str(xref_size).encode("ascii")
        + b" /Root 1 0 R /Info "
        + str(info_number).encode("ascii")
        + b" 0 R >>\nstartxref\n"
        + str(xref_offset).encode("ascii")
        + b"\n%%EOF\n"
    )
    if len(output) > _MAX_PDF_BYTES:
        raise PdfVectorAdapterError("La sortie PDF du rapport dépasse 8 Mio.")
    return bytes(output)


def _report_to_pdf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Create a bounded canonical PDF report with fixed-grid tables."""

    del context
    _no_parameters(parameters)
    payload = _read_limited(
        _one_reader(inputs, "document"), _MAX_JSON_BYTES, "Le document de rapport JSON"
    )
    document = _parse_report_document(payload)
    canonical = _canonical_json(document)
    return {"pdf": _chunks(_build_report_pdf(document, canonical))}


def _pdf_to_report_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Recover the report IR only from this exact canonical PDF profile."""

    del context
    _no_parameters(parameters)
    payload = _read_limited(_one_reader(inputs, "pdf"), _MAX_PDF_BYTES, "Le PDF rapport")
    if not payload.startswith(_PDF_HEADER):
        raise PdfVectorAdapterError("Seul un PDF 1.7 canonique de rapport OWOW est accepté.")
    profile = b"/OWOWProfile (" + _REPORT_PDF_PROFILE + b")"
    source_match = _PDF_SOURCE_PATTERN.search(payload)
    if (
        payload.count(profile) != 1
        or source_match is None
        or _PDF_SOURCE_PATTERN.search(payload, source_match.end()) is not None
    ):
        raise PdfVectorAdapterError("Le PDF rapport ne porte pas l'unique marqueur canonique attendu.")
    source_hex = source_match.group(1)
    if len(source_hex) % 2 or len(source_hex) // 2 > _MAX_JSON_BYTES:
        raise PdfVectorAdapterError("La source du PDF rapport est mal formée ou dépasse 8 Mio.")
    try:
        source_json = bytes.fromhex(source_hex.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PdfVectorAdapterError("La source hexadécimale du PDF rapport est mal formée.") from exc
    document = _parse_report_document(source_json)
    canonical = _canonical_json(document)
    if canonical != source_json:
        raise PdfVectorAdapterError("La source intégrée n'est pas le JSON canonique du profil rapport.")
    expected = _build_report_pdf(document, canonical)
    if expected != payload:
        raise PdfVectorAdapterError("Le PDF rapport est modifié ou hors profil canonique.")
    return {"document": _chunks(canonical)}
