"""Deterministic, standard-library operations for textual source formats.

Handlers consume forward-only bounded readers and return output chunks. They do
not open paths, invoke external tools, or render media. JSON/CSV/SVG parsing is
limited by the byte quotas declared in each TransformContract extension.
"""

from __future__ import annotations

import csv
import codecs
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from collections import Counter
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

from ..graph.types import (
    ArtifactPort,
    CostProfile,
    ExecutionProfile,
    PluginRef,
    Reversibility,
    TransformContract,
    SCHEMA_VERSION,
)
from .base import AdapterHandler, AdapterInput, AdapterManifest, AdapterOperation, AdapterRegistry, ExecutionContext

NATIVE_TEXT_ADAPTER_ID = "owow.native.text"
NATIVE_TEXT_ADAPTER_VERSION = "1.0.0"


class NativeAdapterInputError(ValueError):
    """The supplied value does not match the declared native operation input."""


_STREAM_CHUNK_BYTES = 64 * 1024
_MAX_JSON_INPUT_BYTES = 8 * 1024 * 1024
_MAX_CSV_INPUT_BYTES = 2 * 1024 * 1024
_MAX_SVG_INPUT_BYTES = 16 * 1024 * 1024
_MAX_BUFFERED_OUTPUT_BYTES = 16 * 1024 * 1024
_MAX_CSV_COLUMNS = 10_000
_MAX_CSV_ROWS = 100_000
_MAX_CSV_CELLS = 1_000_000


def _input(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    values = inputs.get(port_id, ())
    if len(values) != 1:
        raise NativeAdapterInputError(f"Le port {port_id} attend exactement un artefact.")
    value = values[0]
    if not callable(getattr(value, "read", None)):
        raise NativeAdapterInputError(f"Le port {port_id} doit fournir un lecteur binaire borné.")
    return value


def _inputs(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> tuple[AdapterInput, ...]:
    values = tuple(inputs.get(port_id, ()))
    if not values or len(values) > 1000 or any(not callable(getattr(value, "read", None)) for value in values):
        raise NativeAdapterInputError(f"Le port {port_id} attend des lecteurs binaires.")
    return values


def _chunks(source: AdapterInput) -> Iterator[bytes]:
    """Read only fixed-size chunks and reject readers that ignore the bound."""

    while True:
        try:
            chunk = source.read(_STREAM_CHUNK_BYTES)
        except Exception as exc:
            raise NativeAdapterInputError("La lecture du contenu a échoué.") from exc
        if not isinstance(chunk, bytes):
            raise NativeAdapterInputError("Le lecteur doit retourner des octets.")
        if not chunk:
            return
        if len(chunk) > _STREAM_CHUNK_BYTES:
            raise NativeAdapterInputError("Le lecteur a dépassé la taille de lecture demandée.")
        yield chunk


def _read_limited(source: AdapterInput, limit: int, label: str) -> bytes:
    """Materialize only small declared inputs, reading at most limit + 1 bytes."""

    chunks: list[bytes] = []
    total = 0
    while True:
        request = min(_STREAM_CHUNK_BYTES, limit + 1 - total)
        if request <= 0:
            raise NativeAdapterInputError(f"{label} dépasse la limite de {limit} octets.")
        try:
            chunk = source.read(request)
        except Exception as exc:
            raise NativeAdapterInputError(f"La lecture de {label} a échoué.") from exc
        if not isinstance(chunk, bytes):
            raise NativeAdapterInputError("Le lecteur doit retourner des octets.")
        if len(chunk) > request:
            raise NativeAdapterInputError("Le lecteur a dépassé la taille de lecture demandée.")
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise NativeAdapterInputError(f"{label} dépasse la limite de {limit} octets.")
        chunks.append(chunk)
    return b"".join(chunks)


def _decode_utf8(payload: bytes, label: str) -> str:
    try:
        return payload.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise NativeAdapterInputError(f"{label} n'est pas un texte UTF-8 valide.") from exc


def _reject_json_constant(value: str) -> None:
    raise NativeAdapterInputError(f"La constante JSON non standard {value} est refusée.")


def _parse_json(payload: bytes, label: str = "JSON") -> Any:
    text = _decode_utf8(payload, label)
    try:
        return json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise NativeAdapterInputError(f"{label} est invalide ou trop profondément imbriqué.") from exc


def _canonical_json(value: Any) -> Iterator[bytes]:
    """Encode in bounded chunks and abort before output exceeds its quota."""

    encoder = json.JSONEncoder(
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )

    def chunks() -> Iterator[bytes]:
        buffer = bytearray()
        total = 0
        try:
            for text_chunk in encoder.iterencode(value):
                encoded = text_chunk.encode("utf-8")
                total += len(encoded)
                if total > _MAX_BUFFERED_OUTPUT_BYTES:
                    raise NativeAdapterInputError("La sortie JSON dépasse la limite de 16 Mio.")
                offset = 0
                while offset < len(encoded):
                    available = _STREAM_CHUNK_BYTES - len(buffer)
                    take = min(available, len(encoded) - offset)
                    buffer.extend(encoded[offset : offset + take])
                    offset += take
                    if len(buffer) == _STREAM_CHUNK_BYTES:
                        yield bytes(buffer)
                        buffer.clear()
            if buffer:
                yield bytes(buffer)
        except NativeAdapterInputError:
            raise
        except (TypeError, ValueError, RecursionError) as exc:
            raise NativeAdapterInputError("La valeur ne peut pas être encodée en JSON strict.") from exc

    return chunks()


def _one_json_output(port_id: str, value: Any) -> Mapping[str, Iterable[bytes]]:
    return {port_id: _canonical_json(value)}


def analyze_text_statistics(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Extract byte, Unicode code-point, line, and whitespace-word counts."""

    source = _input(inputs, "document")
    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    byte_count = character_count = newline_count = word_count = 0
    in_word = False
    last_character = ""

    def consume(text: str) -> None:
        nonlocal character_count, newline_count, word_count, in_word, last_character
        character_count += len(text)
        newline_count += text.count("\n")
        for character in text:
            if character.isspace():
                in_word = False
            elif not in_word:
                word_count += 1
                in_word = True
        if text:
            last_character = text[-1]

    try:
        for chunk in _chunks(source):
            byte_count += len(chunk)
            consume(decoder.decode(chunk, final=False))
        consume(decoder.decode(b"", final=True))
    except UnicodeDecodeError as exc:
        raise NativeAdapterInputError("Le document n'est pas un texte UTF-8 valide.") from exc
    lines = newline_count + (1 if character_count and last_character != "\n" else 0)
    return _one_json_output(
        "statistics",
        {
            "analysis": "utf8_text_statistics",
            "byte_count": byte_count,
            "character_count": character_count,
            "line_count": lines,
            "word_count": word_count,
        },
    )


def synthesize_text_concat(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Join UTF-8 fragments in the caller's declared order."""

    options = parameters or {}
    separator = options.get("separator", "\n")
    if not isinstance(separator, str) or len(separator) > 10000:
        raise NativeAdapterInputError("separator doit être un texte de 10000 caractères au plus.")
    fragments = _inputs(inputs, "fragments")

    def joined_chunks() -> Iterator[bytes]:
        for index, fragment in enumerate(fragments):
            if index:
                yield separator.encode("utf-8")
            decoder = codecs.getincrementaldecoder("utf-8")("strict")
            try:
                for chunk in _chunks(fragment):
                    # Validate each fragment as text while preserving its exact UTF-8 bytes.
                    decoder.decode(chunk, final=False)
                    yield chunk
                decoder.decode(b"", final=True)
            except UnicodeDecodeError as exc:
                raise NativeAdapterInputError("Un fragment n'est pas un texte UTF-8 valide.") from exc

    return {"document": joined_chunks()}


def analyze_json_structure(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Summarize JSON structure without claiming domain-level interpretation."""

    payload = _read_limited(_input(inputs, "document"), _MAX_JSON_INPUT_BYTES, "Le document JSON")
    value = _parse_json(payload)
    kinds: Counter[str] = Counter()
    maximum_depth = 0
    visited = 0
    stack: list[tuple[Any, int]] = [(value, 0)]
    while stack:
        current, depth = stack.pop()
        visited += 1
        if visited > 250_000:
            raise NativeAdapterInputError("Le document JSON dépasse 250000 valeurs structurelles.")
        maximum_depth = max(maximum_depth, depth)
        if isinstance(current, dict):
            kinds["object"] += 1
            stack.extend((child, depth + 1) for child in current.values())
        elif isinstance(current, list):
            kinds["array"] += 1
            stack.extend((child, depth + 1) for child in current)
        elif current is None:
            kinds["null"] += 1
        elif isinstance(current, bool):
            kinds["boolean"] += 1
        elif isinstance(current, (int, float)):
            kinds["number"] += 1
        elif isinstance(current, str):
            kinds["string"] += 1
        else:  # defensive: json.loads should not produce other values
            raise NativeAdapterInputError("Le document contient une valeur JSON non prise en charge.")
    return _one_json_output(
        "report",
        {
            "analysis": "json_structure",
            "maximum_depth": maximum_depth,
            "node_count": visited,
            "value_counts": dict(sorted(kinds.items())),
        },
    )


def synthesize_json_array(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Create a JSON array from one or more independently valid JSON values."""

    values = []
    remaining = _MAX_JSON_INPUT_BYTES
    for source in _inputs(inputs, "items"):
        payload = _read_limited(source, remaining, "Les éléments JSON")
        remaining -= len(payload)
        values.append(_parse_json(payload, "Un élément"))
    return _one_json_output("array", values)


def convert_json_canonical(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Normalize JSON whitespace and object-key order into compact UTF-8 JSON."""

    payload = _read_limited(_input(inputs, "document"), _MAX_JSON_INPUT_BYTES, "Le document JSON")
    return {"canonical": _canonical_json(_parse_json(payload))}


def _csv_rows(source: AdapterInput) -> tuple[list[str], list[list[str]]]:
    payload = _read_limited(source, _MAX_CSV_INPUT_BYTES, "Le CSV")
    text = _decode_utf8(payload, "Le CSV")
    try:
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = next(reader)
        if not header or any(not name for name in header):
            raise NativeAdapterInputError("Le CSV doit commencer par des en-têtes non vides.")
        if header[0].startswith("\ufeff"):
            raise NativeAdapterInputError("Un BOM UTF-8 CSV doit être retiré explicitement avant conversion.")
        if len(header) > _MAX_CSV_COLUMNS:
            raise NativeAdapterInputError(f"Le CSV dépasse la limite de {_MAX_CSV_COLUMNS} colonnes.")
        if len(set(header)) != len(header):
            raise NativeAdapterInputError("Les noms d'en-tête CSV doivent être uniques.")
        rows: list[list[str]] = []
        cell_count = len(header)
        for line_number, row in enumerate(reader, start=2):
            if len(row) != len(header):
                raise NativeAdapterInputError(
                    f"La ligne CSV {line_number} a {len(row)} champs, attendu {len(header)}."
                )
            rows.append(row)
            cell_count += len(row)
            if len(rows) > _MAX_CSV_ROWS or cell_count > _MAX_CSV_CELLS:
                raise NativeAdapterInputError("Le CSV dépasse la limite de lignes ou cellules en mémoire.")
        return header, rows
    except StopIteration as exc:
        raise NativeAdapterInputError("Le CSV est vide.") from exc
    except csv.Error as exc:
        raise NativeAdapterInputError("La syntaxe du CSV est invalide.") from exc


def analyze_csv_table(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Report CSV headers and row counts; does not infer a domain schema."""

    headers, rows = _csv_rows(_input(inputs, "table"))
    return _one_json_output(
        "report",
        {
            "analysis": "csv_table_structure",
            "column_count": len(headers),
            "columns": headers,
            "row_count": len(rows),
        },
    )


def convert_csv_to_json_records(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Convert RFC-style CSV cells to JSON string-valued records."""

    headers, rows = _csv_rows(_input(inputs, "table"))
    records = [dict(zip(headers, row)) for row in rows]
    return _one_json_output("records", records)


def synthesize_csv_from_json_records(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Synthesize CSV from a JSON array whose records contain only string cells."""

    payload = _read_limited(_input(inputs, "records"), _MAX_JSON_INPUT_BYTES, "Les lignes JSON")
    records = _parse_json(payload, "Les lignes JSON")
    if not isinstance(records, list):
        raise NativeAdapterInputError("records doit être un tableau JSON d'objets.")
    options = parameters or {}
    if not records:
        columns = options.get("columns")
        if not isinstance(columns, list) or not columns or any(
            not isinstance(column, str) or not column for column in columns
        ):
            raise NativeAdapterInputError("Pour un tableau vide, parameters.columns doit donner les en-têtes.")
        if len(columns) > _MAX_CSV_COLUMNS or any(len(column) > _MAX_CSV_INPUT_BYTES for column in columns):
            raise NativeAdapterInputError("Les colonnes dépassent les limites CSV.")
        headers = list(columns)
    else:
        if any(not isinstance(record, dict) for record in records):
            raise NativeAdapterInputError("Chaque élément de records doit être un objet JSON.")
        headers = list(records[0])
        if not headers or any(not isinstance(header, str) or not header for header in headers):
            raise NativeAdapterInputError("Chaque objet doit avoir des clés texte non vides.")
        if len(headers) > _MAX_CSV_COLUMNS:
            raise NativeAdapterInputError(f"Les enregistrements dépassent {_MAX_CSV_COLUMNS} colonnes.")
        if len(set(headers)) != len(headers):
            raise NativeAdapterInputError("Les colonnes JSON doivent être uniques.")
        expected = set(headers)
        for index, record in enumerate(records):
            if set(record) != expected or any(not isinstance(record[key], str) for key in headers):
                raise NativeAdapterInputError(
                    f"L'enregistrement {index} doit contenir les mêmes colonnes en valeurs texte."
                )
    if len(set(headers)) != len(headers) or any(not isinstance(item, str) for item in headers):
        raise NativeAdapterInputError("Les colonnes doivent être des chaînes uniques.")
    if len(records) > _MAX_CSV_ROWS or len(headers) * max(1, len(records)) > _MAX_CSV_CELLS:
        raise NativeAdapterInputError("Les enregistrements JSON dépassent les limites CSV de lignes ou cellules.")
    def csv_chunks() -> Iterator[bytes]:
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
        total = 0

        def encode_row(row: Sequence[str]) -> bytes:
            nonlocal total
            writer.writerow(row)
            encoded = output.getvalue().encode("utf-8")
            output.seek(0)
            output.truncate(0)
            total += len(encoded)
            if total > _MAX_BUFFERED_OUTPUT_BYTES:
                raise NativeAdapterInputError("La sortie CSV dépasse la limite de 16 Mio.")
            return encoded

        header_chunk = encode_row(headers)
        if header_chunk:
            yield header_chunk
        for record in records:
            encoded = encode_row([record[column] for column in headers])
            if encoded:
                yield encoded

    return {"table": csv_chunks()}


_SVG_NAMESPACE = "http://www.w3.org/2000/svg"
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


def _svg_root(source: AdapterInput) -> ET.Element:
    payload = _read_limited(source, _MAX_SVG_INPUT_BYTES, "Le document SVG")
    if re.search(br"<!\s*(?:doctype|entity)\b", payload, flags=re.IGNORECASE):
        raise NativeAdapterInputError("DOCTYPE et entités XML ne sont pas acceptés.")
    try:
        root = ET.fromstring(payload)
    except (ET.ParseError, ValueError, RecursionError) as exc:
        raise NativeAdapterInputError("Le document SVG est un XML invalide.") from exc
    namespace, separator, local_name = root.tag.rpartition("}")
    if local_name.lower() != "svg" or (separator and namespace.lstrip("{") != _SVG_NAMESPACE):
        raise NativeAdapterInputError("La racine XML doit être un élément SVG.")
    return root


def analyze_svg_structure(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Inspect SVG element counts and viewport metadata without rendering or fetching."""

    root = _svg_root(_input(inputs, "document"))
    counts: Counter[str] = Counter()
    node_count = 0
    external_reference_count = 0
    for node in root.iter():
        node_count += 1
        if node_count > 250_000:
            raise NativeAdapterInputError("Le SVG dépasse 250000 éléments structurels.")
        counts[node.tag.rsplit("}", 1)[-1]] += 1
        for key, value in node.attrib.items():
            if key.rsplit("}", 1)[-1] == "href" and (
                value.startswith(("http://", "https://", "//", "data:"))
            ):
                external_reference_count += 1
    return _one_json_output(
        "report",
        {
            "analysis": "svg_structure_only",
            "element_counts": dict(sorted(counts.items())),
            "external_reference_count": external_reference_count,
            "node_count": node_count,
            "viewport": {
                key: root.attrib[key]
                for key in ("width", "height", "viewBox")
                if key in root.attrib
            },
        },
    )


def _number(value: Any, label: str, *, positive: bool = False) -> str:
    valid_number = (
        isinstance(value, int) and not isinstance(value, bool)
    ) or (isinstance(value, float) and math.isfinite(value))
    if not valid_number:
        raise NativeAdapterInputError(f"{label} doit être un nombre fini.")
    if abs(value) > 1_000_000 or (positive and value <= 0):
        raise NativeAdapterInputError(f"{label} est hors limites.")
    return str(value)


def _svg_attribute(name: str, value: Any) -> str:
    if name in {"fill", "stroke"}:
        if not isinstance(value, str):
            raise NativeAdapterInputError(f"Attribut {name} doit être une couleur simple.")
        if value in _SVG_SAFE_PAINTS:
            return value
        if len(value) == 7 and value.startswith("#") and all(char in "0123456789abcdefABCDEF" for char in value[1:]):
            return value
        raise NativeAdapterInputError(f"Couleur SVG non prise en charge : {value}.")
    if name in {"stroke-width", "opacity"}:
        rendered = _number(value, name, positive=name == "stroke-width")
        if name == "opacity" and not 0 <= value <= 1:
            raise NativeAdapterInputError("opacity doit rester dans l'intervalle [0, 1].")
        return rendered
    return _number(value, name)


def synthesize_svg_primitives(
    inputs: Mapping[str, Sequence[AdapterInput]], parameters: Mapping[str, Any] | None = None
) -> Mapping[str, Iterable[bytes]]:
    """Create an SVG from a small explicit primitive description; never render it."""

    payload = _read_limited(_input(inputs, "scene"), _MAX_JSON_INPUT_BYTES, "La description SVG")
    description = _parse_json(payload, "La description SVG")
    if not isinstance(description, dict):
        raise NativeAdapterInputError("La description SVG doit être un objet JSON.")
    width = _number(description.get("width"), "width", positive=True)
    height = _number(description.get("height"), "height", positive=True)
    elements = description.get("elements")
    if not isinstance(elements, list) or len(elements) > 1000:
        raise NativeAdapterInputError("elements doit contenir au plus 1000 primitives.")
    root = ET.Element(
        f"{{{_SVG_NAMESPACE}}}svg",
        {"width": width, "height": height, "viewBox": f"0 0 {width} {height}"},
    )
    for index, item in enumerate(elements):
        if not isinstance(item, dict):
            raise NativeAdapterInputError(f"elements[{index}] doit être un objet.")
        shape = item.get("type")
        attributes = item.get("attributes", {})
        if not isinstance(shape, str) or shape not in _SVG_SHAPE_ATTRIBUTES or not isinstance(attributes, dict):
            raise NativeAdapterInputError(f"Primitive SVG non prise en charge à l'index {index}.")
        allowed = _SVG_SHAPE_ATTRIBUTES[shape] | _SVG_SHARED_ATTRIBUTES
        if not attributes or not set(attributes).issubset(allowed):
            raise NativeAdapterInputError(f"Attribut non pris en charge dans elements[{index}].")
        rendered: dict[str, str] = {}
        for name, value in attributes.items():
            if name == "points":
                if not isinstance(value, list) or len(value) < 2 or len(value) % 2:
                    raise NativeAdapterInputError("points doit être une liste plate de paires de nombres.")
                if shape == "polygon" and len(value) < 6:
                    raise NativeAdapterInputError("polygon exige au moins trois points.")
                rendered[name] = " ".join(
                    f"{_number(value[offset], 'x')} ,{_number(value[offset + 1], 'y')}"
                    for offset in range(0, len(value), 2)
                )
            else:
                rendered[name] = _svg_attribute(name, value)
        ET.SubElement(root, f"{{{_SVG_NAMESPACE}}}{shape}", rendered)
    encoded = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    if len(encoded) > _MAX_BUFFERED_OUTPUT_BYTES:
        raise NativeAdapterInputError("La sortie SVG dépasse la limite mémoire de 16 Mio.")
    return {"document": (encoded,)}


def _port(
    port_id: str,
    kind: str,
    media_type: str,
    format_id: str,
    *,
    min_artifacts: int = 1,
    max_artifacts: int | None = 1,
) -> ArtifactPort:
    return ArtifactPort(
        port_id=port_id,
        kinds=(kind,),
        media_types=(media_type,),
        formats=(format_id,),
        min_artifacts=min_artifacts,
        max_artifacts=max_artifacts,
    )


def _contract(
    contract_id: str,
    direction: str,
    inputs: tuple[ArtifactPort, ...],
    outputs: tuple[ArtifactPort, ...],
    capability: str,
    description: str,
    losses: tuple[str, ...],
    input_mode: str,
    max_input_bytes: int | None,
) -> TransformContract:
    adapter_limits: dict[str, Any] = {"input_mode": input_mode}
    if max_input_bytes is not None:
        adapter_limits["max_input_bytes"] = max_input_bytes
    return TransformContract(
        schema_version=SCHEMA_VERSION,
        contract_id=contract_id,
        version="1.0.0",
        plugin=PluginRef(NATIVE_TEXT_ADAPTER_ID, NATIVE_TEXT_ADAPTER_VERSION),
        direction=direction,
        inputs=inputs,
        outputs=outputs,
        capabilities=(capability,),
        reversibility=Reversibility(reversible=False, loss_profile="known_loss", losses=losses),
        execution=ExecutionProfile(
            deterministic=True,
            output_policy="new_artifact",
            side_effects=False,
            cacheable=True,
        ),
        cost_profile=CostProfile(external_cost_minor_units=0),
        description=description,
        extensions={"owow.adapter": adapter_limits},
    )


def native_text_manifest() -> AdapterManifest:
    """Return the bounded set of deterministic native textual contracts."""

    text_input = _port("document", "text_document", "text/plain", "utf-8")
    text_output = _port("document", "text_document", "text/plain", "utf-8")
    text_fragments = _port(
        "fragments", "text_fragment", "text/plain", "utf-8", min_artifacts=1, max_artifacts=1000
    )
    json_input = _port("document", "json_document", "application/json", "json")
    json_report = _port("statistics", "analysis_report", "application/json", "json")
    json_doc_report = _port("report", "analysis_report", "application/json", "json")
    json_items = _port("items", "json_value", "application/json", "json", min_artifacts=1, max_artifacts=1000)
    csv_input = _port("table", "csv_table", "text/csv", "rfc4180-utf8")
    records_input = _port("records", "json_records", "application/json", "json")
    svg_input = _port("document", "svg_document", "image/svg+xml", "svg+xml")
    svg_scene_input = _port("scene", "svg_primitive_spec", "application/json", "json")
    svg_output = _port("document", "svg_document", "image/svg+xml", "svg+xml")

    definitions = (
        (
            "text.analyze.statistics",
            "owow.native.text.analyze.statistics",
            "analyze",
            (text_input,),
            (json_report,),
            "native.text.analyze",
            "Compte octets, caractères Unicode, lignes et mots séparés par des espaces.",
            ("Le rapport ne permet pas de restituer le texte source.",),
        ),
        (
            "text.synthesize.concat",
            "owow.native.text.synthesize.concat",
            "synthesize",
            (text_fragments,),
            (text_output,),
            "native.text.synthesize",
            "Joint une suite de fragments UTF-8 dans l'ordre fourni.",
            ("Les frontières d'artefacts sont remplacées par un séparateur.",),
        ),
        (
            "json.analyze.structure",
            "owow.native.json.analyze.structure",
            "analyze",
            (json_input,),
            (json_doc_report,),
            "native.json.analyze",
            "Compte les types de valeurs JSON et la profondeur maximale sans interprétation métier.",
            ("Le rapport structural ne conserve pas le document JSON source.",),
        ),
        (
            "json.synthesize.array",
            "owow.native.json.synthesize.array",
            "synthesize",
            (json_items,),
            (_port("array", "json_array", "application/json", "json"),),
            "native.json.synthesize",
            "Assemble une ou plusieurs valeurs JSON valides dans un tableau JSON.",
            ("Les identifiants et frontières des artefacts sources ne figurent pas dans le tableau.",),
        ),
        (
            "json.convert.canonicalize",
            "owow.native.json.convert.canonicalize",
            "convert",
            (json_input,),
            (_port("canonical", "canonical_json_document", "application/json", "canonical-json"),),
            "native.json.convert",
            "Trie les clés et compacte un document JSON selon une représentation déterministe.",
            ("Espaces, ordre lexical des clés et graphie des nombres ne sont pas préservés.",),
        ),
        (
            "csv.analyze.table",
            "owow.native.csv.analyze.table",
            "analyze",
            (csv_input,),
            (_port("report", "analysis_report", "application/json", "json"),),
            "native.csv.analyze",
            "Lit les en-têtes et compte les lignes d'une table CSV UTF-8 à en-tête unique.",
            ("Le rapport ne permet pas de restituer la table source.",),
        ),
        (
            "csv.convert.to-json-records",
            "owow.native.csv.convert",
            "convert",
            (csv_input,),
            (_port("records", "json_records", "application/json", "json"),),
            "native.csv.convert",
            "Convertit les cellules CSV en chaînes dans un tableau d'objets JSON.",
            ("Les guillemets, délimiteurs lexicaux et fins de ligne originales ne sont pas préservés.",),
        ),
        (
            "csv.synthesize.from-json-records",
            "owow.native.csv.synthesize",
            "synthesize",
            (records_input,),
            (_port("table", "csv_table", "text/csv", "rfc4180-utf8"),),
            "native.csv.synthesize",
            "Écrit des enregistrements JSON à cellules texte en CSV RFC 4180 UTF-8.",
            ("Le format des objets JSON et les types non texte sont hors du domaine accepté.",),
        ),
        (
            "svg.analyze.structure",
            "owow.native.svg.analyze",
            "analyze",
            (svg_input,),
            (_port("report", "analysis_report", "application/json", "json"),),
            "native.svg.analyze",
            "Sonde XML/SVG : compte les éléments et relève la fenêtre; ne calcule pas la géométrie.",
            ("Le rapport structural ne préserve ni géométrie ni rendu visuel.",),
        ),
        (
            "svg.synthesize.primitives",
            "owow.native.svg.synthesize",
            "synthesize",
            (svg_scene_input,),
            (svg_output,),
            "native.svg.synthesize",
            "Produit du SVG XML à partir des primitives rect, circle, ellipse, line, polygon et polyline.",
            ("Styles, texte, chemins, filtres, animations et autres éléments ne sont pas générés.",),
        ),
    )
    buffered_limits = {
        "json.analyze.structure": _MAX_JSON_INPUT_BYTES,
        "json.synthesize.array": _MAX_JSON_INPUT_BYTES,
        "json.convert.canonicalize": _MAX_JSON_INPUT_BYTES,
        "csv.analyze.table": _MAX_CSV_INPUT_BYTES,
        "csv.convert.to-json-records": _MAX_CSV_INPUT_BYTES,
        "csv.synthesize.from-json-records": _MAX_JSON_INPUT_BYTES,
        "svg.analyze.structure": _MAX_SVG_INPUT_BYTES,
        "svg.synthesize.primitives": _MAX_JSON_INPUT_BYTES,
    }
    operations = tuple(
        AdapterOperation(
            operation_id=operation_id,
            contract=_contract(
                contract_id,
                direction,
                inputs,
                outputs,
                capability,
                description,
                losses,
                "bounded-buffer" if operation_id in buffered_limits else "stream",
                buffered_limits.get(operation_id),
            ),
            implementation_available=True,
            description=description,
            input_mode="bounded-buffer" if operation_id in buffered_limits else "stream",
            max_input_bytes=buffered_limits.get(operation_id),
        )
        for operation_id, contract_id, direction, inputs, outputs, capability, description, losses in definitions
    )
    formats = (
        "utf-8",
        "json",
        "canonical-json",
        "rfc4180-utf8",
        "svg+xml",
    )
    capabilities = tuple(sorted({capability for item in operations for capability in item.capabilities}))
    return AdapterManifest(
        adapter_id=NATIVE_TEXT_ADAPTER_ID,
        version=NATIVE_TEXT_ADAPTER_VERSION,
        formats=formats,
        capabilities=capabilities,
        operations=operations,
        description="Opérations déterministes standard-library pour texte, JSON, CSV et SVG structural.",
    )


def _with_execution_context(handler: Callable[..., Mapping[str, Iterable[bytes]]]) -> AdapterHandler:
    """Adapt a pure, side-effect-free native handler to the contextual API."""

    def invoke(
        inputs: Mapping[str, Sequence[AdapterInput]],
        parameters: Mapping[str, Any],
        context: ExecutionContext,
    ) -> Mapping[str, Iterable[bytes]]:
        del context
        return handler(inputs, parameters)

    return invoke


_NATIVE_HANDLERS: dict[str, AdapterHandler] = {
    "text.analyze.statistics": _with_execution_context(analyze_text_statistics),
    "text.synthesize.concat": _with_execution_context(synthesize_text_concat),
    "json.analyze.structure": _with_execution_context(analyze_json_structure),
    "json.synthesize.array": _with_execution_context(synthesize_json_array),
    "json.convert.canonicalize": _with_execution_context(convert_json_canonical),
    "csv.analyze.table": _with_execution_context(analyze_csv_table),
    "csv.convert.to-json-records": _with_execution_context(convert_csv_to_json_records),
    "csv.synthesize.from-json-records": _with_execution_context(synthesize_csv_from_json_records),
    "svg.analyze.structure": _with_execution_context(analyze_svg_structure),
    "svg.synthesize.primitives": _with_execution_context(synthesize_svg_primitives),
}


def register_native_text_adapters(registry: AdapterRegistry | None = None) -> AdapterRegistry:
    """Register native metadata and handler references without calling them."""

    adapter_registry = registry or AdapterRegistry()
    adapter_registry.register_manifest(native_text_manifest(), handlers=_NATIVE_HANDLERS)
    return adapter_registry
