"""Bounded standard-library SVG-to-primitive-spec analysis.

This adapter accepts only flat primitive SVG documents. It does not render,
resolve references, load another plugin, or infer semantics from unsupported
SVG features. Its JSON result is the exact input shape expected by OWOW's
native ``svg.synthesize.primitives`` operation.
"""

from __future__ import annotations

import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SVG_TO_PRIMITIVES = "scene2d.analyze.svg-to-primitives"

_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
_MAX_INPUT_BYTES = 8 * 1024 * 1024
_MAX_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_SHAPES = 1_000
_MAX_POINTS = 10_000
_MAX_XML_DEPTH = 16
_READ_CHUNK_BYTES = 64 * 1024
_JSON_CHUNK_BYTES = 64 * 1024
_MAX_ABSOLUTE_NUMBER = 1_000_000.0

_NUMBER_TOKEN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_XML_DECLARATION = re.compile(r"\A<\?xml(?:[ \t\r\n])([^?]*)\?>")
_XML_ENCODING = re.compile(r"\bencoding\s*=\s*(['\"])(.*?)\1", re.IGNORECASE | re.DOTALL)
_SVG_SHAPE_ATTRIBUTES: dict[str, set[str]] = {
    "rect": {"x", "y", "width", "height", "rx", "ry"},
    "circle": {"cx", "cy", "r"},
    "ellipse": {"cx", "cy", "rx", "ry"},
    "line": {"x1", "y1", "x2", "y2"},
    "polygon": {"points"},
    "polyline": {"points"},
}
_SVG_SHARED_ATTRIBUTES = {"fill", "stroke", "stroke-width", "opacity"}
_SVG_SAFE_PAINTS = {"none", "black", "white", "red", "green", "blue", "transparent"}
_XML_WHITESPACE = " \t\r\n"


class SvgPrimitiveAdapterError(ValueError):
    """The SVG is malformed or outside the declared primitive profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return this optional plugin's handler mapping without probing anything."""

    return {OP_SVG_TO_PRIMITIVES: _svg_to_primitives_handler}


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]]) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {"document"}:
        raise SvgPrimitiveAdapterError("Les ports ne correspondent pas au contrat SVG.")
    readers = inputs.get("document")
    if not isinstance(readers, Sequence) or isinstance(readers, (str, bytes)) or len(readers) != 1:
        raise SvgPrimitiveAdapterError("Le port document exige exactement un artefact SVG.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise SvgPrimitiveAdapterError("L'artefact SVG doit fournir un lecteur binaire borné.")
    return reader


def _read_bounded(reader: AdapterInput) -> bytes:
    """Read at most the declared input limit plus one detection byte."""

    payload = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_INPUT_BYTES + 1 - len(payload))
        if request <= 0:
            raise SvgPrimitiveAdapterError("Le document SVG dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise SvgPrimitiveAdapterError("La lecture du document SVG a échoué.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise SvgPrimitiveAdapterError("Le lecteur SVG a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(payload)
        if len(payload) + len(chunk) > _MAX_INPUT_BYTES:
            raise SvgPrimitiveAdapterError("Le document SVG dépasse la limite de 8 Mio.")
        payload.extend(chunk)


def _check_xml_encoding_and_markup(text: str) -> None:
    """Reject non-UTF-8 declarations, DTD/entity declarations and PIs.

    Comments are intentionally skipped here; they carry no supported scene
    information and are discarded by the parser. Other declarations, such as
    CDATA or DTD syntax, are outside this narrow profile.
    """

    declaration = _XML_DECLARATION.match(text)
    if declaration:
        encoding = _XML_ENCODING.search(declaration.group(1))
        if encoding and encoding.group(2).lower() != "utf-8":
            raise SvgPrimitiveAdapterError("Seul XML UTF-8 est accepté.")

    offset = 0
    while True:
        opening = text.find("<", offset)
        if opening < 0:
            return
        if text.startswith("<!--", opening):
            closing = text.find("-->", opening + 4)
            if closing < 0:
                raise SvgPrimitiveAdapterError("Un commentaire XML n'est pas terminé.")
            offset = closing + 3
            continue
        if text.startswith("<?", opening):
            if opening == 0 and declaration is not None:
                offset = declaration.end()
                continue
            raise SvgPrimitiveAdapterError("Les instructions de traitement XML sont refusées.")
        if text.startswith("<!", opening):
            raise SvgPrimitiveAdapterError("Les déclarations XML, DTD, entités et CDATA sont refusées.")
        offset = opening + 1


def _xml_whitespace_only(value: str | None) -> bool:
    return value is None or all(character in _XML_WHITESPACE for character in value)


def _local_name_and_namespace(tag: Any) -> tuple[str, str | None]:
    if not isinstance(tag, str):
        raise SvgPrimitiveAdapterError("Un nœud XML hors profil a été rencontré.")
    if tag.startswith("{"):
        namespace, separator, local_name = tag[1:].partition("}")
        if not separator or not namespace:
            raise SvgPrimitiveAdapterError("Un nom d'élément XML est invalide.")
        return local_name, namespace
    return tag, None


def _parse_number(token: str, label: str, *, positive: bool = False, nonnegative: bool = False) -> float:
    if not isinstance(token, str) or not _NUMBER_TOKEN.fullmatch(token):
        raise SvgPrimitiveAdapterError(f"{label} doit être un nombre décimal sans unité.")
    try:
        value = float(token)
    except (OverflowError, ValueError) as exc:
        raise SvgPrimitiveAdapterError(f"{label} dépasse la plage numérique prise en charge.") from exc
    significand = token.split("e", 1)[0].split("E", 1)[0]
    nonzero_significand = any(character in "123456789" for character in significand)
    if not math.isfinite(value) or abs(value) > _MAX_ABSOLUTE_NUMBER:
        raise SvgPrimitiveAdapterError(f"{label} doit être fini et dans ±1000000.")
    if value == 0.0 and nonzero_significand:
        raise SvgPrimitiveAdapterError(f"{label} sous-déborde vers zéro et est refusé.")
    if positive and value <= 0.0:
        raise SvgPrimitiveAdapterError(f"{label} doit être strictement positif.")
    if nonnegative and value < 0.0:
        raise SvgPrimitiveAdapterError(f"{label} doit être positif ou nul.")
    return value


def _number_list(value: str, label: str, *, maximum_values: int) -> list[float]:
    """Parse strict decimal values separated by one comma or XML whitespace."""

    numbers: list[float] = []
    index = 0
    length = len(value)
    while index < length and value[index] in _XML_WHITESPACE:
        index += 1
    if index == length:
        raise SvgPrimitiveAdapterError(f"{label} ne peut pas être vide.")

    while index < length:
        match = _NUMBER_TOKEN.match(value, index)
        if match is None:
            raise SvgPrimitiveAdapterError(f"{label} contient un token numérique invalide.")
        numbers.append(_parse_number(match.group(0), label))
        if len(numbers) > maximum_values:
            raise SvgPrimitiveAdapterError(f"{label} dépasse le nombre maximal de valeurs.")
        index = match.end()
        if index == length:
            break

        separator_start = index
        while index < length and value[index] in _XML_WHITESPACE:
            index += 1
        had_whitespace = index > separator_start
        had_comma = index < length and value[index] == ","
        if had_comma:
            index += 1
            while index < length and value[index] in _XML_WHITESPACE:
                index += 1
        elif not had_whitespace:
            raise SvgPrimitiveAdapterError(f"{label} doit séparer les nombres par virgule ou espace.")

        if index == length:
            if had_comma:
                raise SvgPrimitiveAdapterError(f"{label} ne peut pas finir par une virgule.")
            break
        if value[index] == ",":
            raise SvgPrimitiveAdapterError(f"{label} ne peut pas contenir deux virgules consécutives.")

    return numbers


def _view_box_matches(value: str, width: float, height: float) -> bool:
    numbers = _number_list(value, "viewBox", maximum_values=4)
    return len(numbers) == 4 and numbers == [0.0, 0.0, width, height]


def _parse_paint(name: str, value: str) -> str:
    if name not in {"fill", "stroke"}:
        raise SvgPrimitiveAdapterError("Un attribut de peinture inconnu a été rencontré.")
    if value in _SVG_SAFE_PAINTS:
        return value
    if len(value) == 7 and value.startswith("#") and all(char in "0123456789abcdefABCDEF" for char in value[1:]):
        return value
    raise SvgPrimitiveAdapterError(f"La peinture {name} n'est pas dans la palette simple admise.")


def _shape_attributes(shape: str, raw_attributes: Mapping[str, str], points_total: int) -> tuple[dict[str, Any], int]:
    geometry = _SVG_SHAPE_ATTRIBUTES[shape]
    allowed = geometry | _SVG_SHARED_ATTRIBUTES
    names = set(raw_attributes)
    if not names.issubset(allowed):
        raise SvgPrimitiveAdapterError(f"Attribut inconnu dans la primitive {shape}.")

    required = {
        "rect": {"x", "y", "width", "height"},
        "circle": {"cx", "cy", "r"},
        "ellipse": {"cx", "cy", "rx", "ry"},
        "line": {"x1", "y1", "x2", "y2"},
        "polygon": {"points"},
        "polyline": {"points"},
    }[shape]
    if not required.issubset(names):
        raise SvgPrimitiveAdapterError(f"La primitive {shape} omet un attribut géométrique requis.")

    normalized: dict[str, Any] = {}
    for name, value in raw_attributes.items():
        if name in {"fill", "stroke"}:
            normalized[name] = _parse_paint(name, value)
        elif name == "points":
            remaining_values = max(0, 2 * (_MAX_POINTS - points_total))
            numbers = _number_list(value, "points", maximum_values=remaining_values)
            if len(numbers) % 2:
                raise SvgPrimitiveAdapterError("points doit contenir des paires X/Y complètes.")
            point_count = len(numbers) // 2
            minimum = 3 if shape == "polygon" else 2
            if point_count < minimum:
                raise SvgPrimitiveAdapterError(
                    f"{shape} exige au moins {minimum} paires de points."
                )
            points_total += point_count
            if points_total > _MAX_POINTS:
                raise SvgPrimitiveAdapterError("Le document dépasse 10000 points au total.")
            normalized[name] = numbers
        else:
            positive = (
                name in {"width", "height"} and shape == "rect"
            ) or (name == "r" and shape == "circle") or (
                name in {"rx", "ry"} and shape == "ellipse"
            ) or name == "stroke-width"
            nonnegative = name in {"rx", "ry"} and shape == "rect"
            number = _parse_number(value, name, positive=positive, nonnegative=nonnegative)
            if name == "opacity" and not 0.0 <= number <= 1.0:
                raise SvgPrimitiveAdapterError("opacity doit rester dans l'intervalle [0, 1].")
            normalized[name] = number
    return normalized, points_total


def _parse_svg(payload: bytes) -> dict[str, Any]:
    if payload.startswith(b"\xef\xbb\xbf"):
        raise SvgPrimitiveAdapterError("Le BOM UTF-8 SVG est refusé.")
    try:
        text = payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SvgPrimitiveAdapterError("Le SVG doit être encodé en UTF-8 strict.") from exc
    _check_xml_encoding_and_markup(text)

    root: ET.Element | None = None
    depth = 0
    shape_count = 0
    try:
        for event, item in ET.iterparse(
            io.BytesIO(payload), events=("start", "end", "start-ns", "comment", "pi")
        ):
            if event == "start-ns":
                _prefix, namespace = item
                if namespace not in {"", _SVG_NAMESPACE}:
                    raise SvgPrimitiveAdapterError("Un namespace XML étranger est refusé.")
            elif event == "pi":
                raise SvgPrimitiveAdapterError("Les instructions de traitement XML sont refusées.")
            elif event == "comment":
                # Comments are non-semantic for this IR and are deliberately discarded.
                continue
            elif event == "start":
                depth += 1
                if depth > _MAX_XML_DEPTH:
                    raise SvgPrimitiveAdapterError("La profondeur XML dépasse 16.")
                if depth == 1:
                    root = item
                elif depth == 2:
                    shape_count += 1
                    if shape_count > _MAX_SHAPES:
                        raise SvgPrimitiveAdapterError("Le document dépasse 1000 formes.")
                else:
                    raise SvgPrimitiveAdapterError("Les formes imbriquées sont refusées.")
            elif event == "end":
                depth -= 1
    except SvgPrimitiveAdapterError:
        raise
    except (ET.ParseError, ValueError, RecursionError) as exc:
        raise SvgPrimitiveAdapterError("Le document SVG est XML invalide ou trop complexe.") from exc
    if root is None or depth != 0:
        raise SvgPrimitiveAdapterError("Le document SVG ne contient pas une racine XML complète.")

    root_name, root_namespace = _local_name_and_namespace(root.tag)
    if root_name != "svg" or root_namespace not in {None, _SVG_NAMESPACE}:
        raise SvgPrimitiveAdapterError("La racine doit être svg, sans namespace ou dans le namespace SVG.")
    root_attributes = set(root.attrib)
    if any(name.startswith("{") for name in root_attributes):
        raise SvgPrimitiveAdapterError("Les attributs XML namespacés sont refusés.")
    if not {"width", "height"}.issubset(root_attributes) or not root_attributes.issubset(
        {"width", "height", "viewBox"}
    ):
        raise SvgPrimitiveAdapterError("La racine accepte uniquement width, height et viewBox optionnel.")
    width = _parse_number(root.attrib["width"], "width", positive=True)
    height = _parse_number(root.attrib["height"], "height", positive=True)
    if "viewBox" in root.attrib and not _view_box_matches(root.attrib["viewBox"], width, height):
        raise SvgPrimitiveAdapterError("viewBox doit être numériquement égal à `0 0 width height`.")
    if not _xml_whitespace_only(root.text):
        raise SvgPrimitiveAdapterError("Le SVG ne peut contenir que des formes, sans texte.")

    elements: list[dict[str, Any]] = []
    points_total = 0
    for child in list(root):
        shape, namespace = _local_name_and_namespace(child.tag)
        if namespace != root_namespace:
            raise SvgPrimitiveAdapterError("Les éléments doivent utiliser le namespace de la racine.")
        if shape not in _SVG_SHAPE_ATTRIBUTES:
            raise SvgPrimitiveAdapterError(f"L'élément SVG {shape} est hors du profil primitif.")
        if list(child):
            raise SvgPrimitiveAdapterError("Les éléments primitifs doivent être directement plats.")
        if not _xml_whitespace_only(child.text) or not _xml_whitespace_only(child.tail):
            raise SvgPrimitiveAdapterError("Les primitives ne peuvent contenir que des attributs, sans texte.")
        if any(name.startswith("{") for name in child.attrib):
            raise SvgPrimitiveAdapterError("Les attributs XML namespacés sont refusés.")
        normalized_attributes, points_total = _shape_attributes(shape, child.attrib, points_total)
        if not normalized_attributes:
            raise SvgPrimitiveAdapterError("Une primitive doit contenir au moins un attribut.")
        elements.append({"type": shape, "attributes": normalized_attributes})

    return {"width": width, "height": height, "elements": elements}


def _canonical_json_chunks(value: Any) -> tuple[bytes, ...]:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    if len(encoded) > _MAX_OUTPUT_BYTES:
        raise SvgPrimitiveAdapterError("La sortie JSON dépasse la limite de 8 Mio.")
    return tuple(encoded[index : index + _JSON_CHUNK_BYTES] for index in range(0, len(encoded), _JSON_CHUNK_BYTES)) or (b"",)


def _svg_to_primitives_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, tuple[bytes, ...]]:
    """Analyze one strict SVG into a new native-primitive JSON artifact."""

    del context
    if not isinstance(parameters, Mapping) or parameters:
        raise SvgPrimitiveAdapterError("Cette opération SVG n'accepte aucun paramètre.")
    value = _parse_svg(_read_bounded(_one_reader(inputs)))
    return {"scene": _canonical_json_chunks(value)}
