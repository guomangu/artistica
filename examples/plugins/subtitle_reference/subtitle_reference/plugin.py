"""Strict, bounded SRT ↔ WebVTT subtitle text conversion.

This optional adapter uses only the Python standard library. It preserves the
supported cue text and millisecond timing, while normalizing container syntax,
line endings, entity escaping, and SRT counters. It does not interpret prose,
style markup, or subtitle presentation metadata.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SRT_TO_WEBVTT = "text.convert.srt-to-webvtt"
OP_WEBVTT_TO_SRT = "text.convert.webvtt-to-srt"
OP_AUDIO_TRANSCRIPT_TO_WEBVTT = "text.convert.audio-transcript-to-webvtt"
OP_AUDIO_TRANSCRIPT_PATCH = "text.correct.audio-transcript-patch"

_MAX_INPUT_BYTES = 1 * 1024 * 1024
_MAX_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_CORRECTED_TRANSCRIPT_BYTES = 1 * 1024 * 1024
_MAX_CUES = 4_096
_MAX_CORRECTIONS = 4_096
_MAX_CUE_TEXT_BYTES = 16 * 1024
_MAX_TRANSCRIPT_DURATION_MS = 359_999_999
_MAX_CONFIDENCE_PPM = 1_000_000
_READ_CHUNK_BYTES = 64 * 1024
_OUTPUT_CHUNK_BYTES = 64 * 1024
_UTF8_BOM = b"\xef\xbb\xbf"

_SRT_TIMING = re.compile(
    r"([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3}) --> "
    r"([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})\Z"
)
_WEBVTT_TIMING = re.compile(
    r"([0-9]{2}):([0-5][0-9]):([0-5][0-9])\.([0-9]{3}) --> "
    r"([0-9]{2}):([0-5][0-9]):([0-5][0-9])\.([0-9]{3})\Z"
)
_CORRECTION_POINTER = re.compile(
    r"/segments/(0|[1-9][0-9]*)(?:/words/(0|[1-9][0-9]*))?/(text|start_ms|end_ms)\Z"
)
_CORRECTION_WORDS_POINTER = re.compile(r"/segments/(0|[1-9][0-9]*)/words\Z")
_ASS_OVERRIDE = re.compile(r"\{\\[^{}\n]*\}")


class SubtitleAdapterError(ValueError):
    """An input is outside the adapter's declared strict subtitle profile."""


@dataclass(frozen=True, slots=True)
class _Cue:
    start_ms: int
    end_ms: int
    text: str


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the opt-in handlers without reading data or loading dependencies."""

    return {
        OP_SRT_TO_WEBVTT: _srt_to_webvtt_handler,
        OP_WEBVTT_TO_SRT: _webvtt_to_srt_handler,
        OP_AUDIO_TRANSCRIPT_TO_WEBVTT: _audio_transcript_to_webvtt_handler,
        OP_AUDIO_TRANSCRIPT_PATCH: _audio_transcript_patch_handler,
    }


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise SubtitleAdapterError("Les ports ne correspondent pas au contrat de sous-titres.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise SubtitleAdapterError("Cette opération exige exactement un artefact d'entrée.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise SubtitleAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise SubtitleAdapterError("Cette conversion n'accepte aucun paramètre libre.")


def _read_bounded(reader: AdapterInput) -> bytes:
    """Read a forward-only input, detecting oversize data with one extra byte."""

    data = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_INPUT_BYTES + 1 - len(data))
        if request <= 0:
            raise SubtitleAdapterError("Le fichier de sous-titres dépasse 1 Mio.")
        try:
            block = reader.read(request)
        except Exception as exc:
            raise SubtitleAdapterError("La lecture de l'artefact de sous-titres a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > request:
            raise SubtitleAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not block:
            return bytes(data)
        if len(data) + len(block) > _MAX_INPUT_BYTES:
            raise SubtitleAdapterError("Le fichier de sous-titres dépasse 1 Mio.")
        data.extend(block)


def _decode_document(raw: bytes, label: str) -> str:
    if len(raw) > _MAX_INPUT_BYTES:
        raise SubtitleAdapterError(f"{label} dépasse 1 Mio.")
    if raw.startswith(_UTF8_BOM):
        raw = raw[len(_UTF8_BOM) :]
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SubtitleAdapterError(f"{label} doit être encodé en UTF-8 valide.") from exc

    text = text.replace("\r\n", "\n")
    if "\r" in text:
        raise SubtitleAdapterError("Seuls les fins de ligne LF et CRLF sont acceptés.")
    if "\ufeff" in text:
        raise SubtitleAdapterError("Le BOM UTF-8 est autorisé uniquement au début du fichier.")
    if any(
        character != "\n"
        and (ord(character) < 0x20 or 0x7F <= ord(character) <= 0x9F)
        for character in text
    ):
        raise SubtitleAdapterError("Les caractères de contrôle sont refusés dans le fichier.")
    return text


def _blocks(lines: Sequence[str], *, allow_empty: bool, label: str) -> list[list[str]]:
    """Split on empty physical lines, allowing repeated separators and EOF LF."""

    if not lines or all(line == "" for line in lines):
        if allow_empty:
            return []
        raise SubtitleAdapterError(f"{label} ne contient aucun cue.")
    if lines[0] == "":
        raise SubtitleAdapterError(f"{label} ne peut pas commencer par une ligne vide.")

    result: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line == "":
            if current:
                result.append(current)
                current = []
            continue
        current.append(line)
    if current:
        result.append(current)
    return result


def _parse_counter(value: str, previous: str | None) -> str:
    if not value or any(character < "0" or character > "9" for character in value):
        raise SubtitleAdapterError("Le compteur SRT doit être un entier décimal positif.")
    normalized = value.lstrip("0")
    if not normalized:
        raise SubtitleAdapterError("Le compteur SRT doit être strictement positif.")
    if previous is not None:
        if len(normalized) < len(previous) or (
            len(normalized) == len(previous) and normalized <= previous
        ):
            raise SubtitleAdapterError("Les compteurs SRT doivent être strictement croissants.")
    return normalized


def _timestamp_part_to_ms(hours: str, minutes: str, seconds: str, milliseconds: str) -> int:
    # The regular expression enforces two ASCII hour digits and 00–59 for
    # minutes/seconds, so every accepted timestamp is finite and <= 99:59:59.999.
    return (
        int(hours) * 3_600_000
        + int(minutes) * 60_000
        + int(seconds) * 1_000
        + int(milliseconds)
    )


def _parse_timing(line: str, *, webvtt: bool) -> tuple[int, int]:
    match = (_WEBVTT_TIMING if webvtt else _SRT_TIMING).fullmatch(line)
    if match is None:
        format_name = "WebVTT" if webvtt else "SRT"
        raise SubtitleAdapterError(
            f"La ligne de temps {format_name} doit être exacte, avec HH≤99 et les millisecondes requises."
        )
    values = match.groups()
    start_ms = _timestamp_part_to_ms(*values[:4])
    end_ms = _timestamp_part_to_ms(*values[4:])
    if start_ms >= end_ms:
        raise SubtitleAdapterError("La fin du cue doit être strictement postérieure à son début.")
    return start_ms, end_ms


def _validate_plain_cue_text(text: str, *, label: str) -> int:
    if not text or not text.strip():
        raise SubtitleAdapterError(f"{label} doit contenir du texte non vide.")
    if any(not line.strip() for line in text.split("\n")):
        raise SubtitleAdapterError(f"{label} ne peut pas contenir de ligne vide ou blanche.")
    if "<" in text or ">" in text:
        raise SubtitleAdapterError(f"{label} refuse le markup HTML/WebVTT.")
    if _ASS_OVERRIDE.search(text):
        raise SubtitleAdapterError(f"{label} refuse les directives de style ASS.")
    try:
        size = len(text.encode("utf-8", errors="strict"))
    except UnicodeEncodeError as exc:
        raise SubtitleAdapterError(f"{label} n'est pas un texte UTF-8 valide.") from exc
    if size > _MAX_CUE_TEXT_BYTES:
        raise SubtitleAdapterError(f"{label} dépasse 16 Kio en UTF-8.")
    return size


def _parse_srt(raw: bytes) -> list[_Cue]:
    text = _decode_document(raw, "Le fichier SRT")
    if not text:
        return []
    blocks = _blocks(text.split("\n"), allow_empty=False, label="Le fichier SRT")
    if len(blocks) > _MAX_CUES:
        raise SubtitleAdapterError("Le fichier SRT dépasse 4 096 cues.")

    cues: list[_Cue] = []
    previous_counter: str | None = None
    previous_end_ms = -1
    for block in blocks:
        if len(block) < 3:
            raise SubtitleAdapterError("Chaque bloc SRT exige un compteur, une ligne de temps et du texte.")
        previous_counter = _parse_counter(block[0], previous_counter)
        start_ms, end_ms = _parse_timing(block[1], webvtt=False)
        if start_ms < previous_end_ms:
            raise SubtitleAdapterError("Les cues SRT doivent être ordonnés et non chevauchants.")
        cue_text = "\n".join(block[2:])
        _validate_plain_cue_text(cue_text, label="Le texte SRT")
        cues.append(_Cue(start_ms, end_ms, cue_text))
        previous_end_ms = end_ms
    return cues


def _decode_webvtt_entities(text: str) -> str:
    """Decode only WebVTT's supported literal ampersand entity, never HTML."""

    output: list[str] = []
    cursor = 0
    while cursor < len(text):
        if text[cursor] != "&":
            output.append(text[cursor])
            cursor += 1
            continue
        if not text.startswith("&amp;", cursor):
            raise SubtitleAdapterError("Seule la référence WebVTT exacte &amp; est acceptée.")
        output.append("&")
        cursor += len("&amp;")
    return "".join(output)


def _parse_webvtt(raw: bytes) -> list[_Cue]:
    text = _decode_document(raw, "Le fichier WebVTT")
    lines = text.split("\n")
    if len(lines) < 3 or lines[0] != "WEBVTT" or lines[1] != "":
        raise SubtitleAdapterError("WebVTT exige l'en-tête exact WEBVTT suivi d'une ligne vide.")
    content_lines = lines[2:]
    if all(line == "" for line in content_lines):
        if text != "WEBVTT\n\n":
            raise SubtitleAdapterError("Un WebVTT sans cue doit être exactement WEBVTT suivi d'une ligne vide.")
        return []
    blocks = _blocks(content_lines, allow_empty=False, label="Le fichier WebVTT")
    if len(blocks) > _MAX_CUES:
        raise SubtitleAdapterError("Le fichier WebVTT dépasse 4 096 cues.")

    cues: list[_Cue] = []
    previous_end_ms = -1
    for block in blocks:
        if len(block) < 2:
            raise SubtitleAdapterError("Chaque cue WebVTT exige une ligne de temps et du texte.")
        start_ms, end_ms = _parse_timing(block[0], webvtt=True)
        if start_ms < previous_end_ms:
            raise SubtitleAdapterError("Les cues WebVTT doivent être ordonnés et non chevauchants.")
        encoded_text = "\n".join(block[1:])
        _validate_plain_cue_text(encoded_text, label="Le texte WebVTT")
        cue_text = "\n".join(_decode_webvtt_entities(line) for line in block[1:])
        cue_size = _validate_plain_cue_text(cue_text, label="Le texte WebVTT décodé")
        if cue_size > _MAX_CUE_TEXT_BYTES:
            raise SubtitleAdapterError("Le texte WebVTT décodé dépasse 16 Kio en UTF-8.")
        cues.append(_Cue(start_ms, end_ms, cue_text))
        previous_end_ms = end_ms
    return cues


def _format_timestamp(milliseconds: int, *, webvtt: bool) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1_000)
    if not 0 <= hours <= 99:
        raise SubtitleAdapterError("Une heure convertie sort de la plage 00–99.")
    separator = "." if webvtt else ","
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}{separator}{millis:03d}"


def _encode_output(text: str) -> bytes:
    try:
        raw = text.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise SubtitleAdapterError("La sortie ne peut pas être encodée en UTF-8.") from exc
    if len(raw) > _MAX_OUTPUT_BYTES:
        raise SubtitleAdapterError("La sortie dépasse 8 Mio.")
    return raw


def _to_webvtt(cues: Sequence[_Cue]) -> bytes:
    blocks: list[str] = []
    total_output_text_bytes = 0
    for cue in cues:
        escaped_text = cue.text.replace("&", "&amp;")
        output_size = len(escaped_text.encode("utf-8"))
        if output_size > _MAX_CUE_TEXT_BYTES:
            raise SubtitleAdapterError("Le texte WebVTT converti dépasse 16 Kio par cue.")
        total_output_text_bytes += output_size
        if total_output_text_bytes > _MAX_OUTPUT_BYTES:
            raise SubtitleAdapterError("Le texte WebVTT converti dépasse le plafond global.")
        timing = (
            f"{_format_timestamp(cue.start_ms, webvtt=True)} --> "
            f"{_format_timestamp(cue.end_ms, webvtt=True)}"
        )
        blocks.append(f"{timing}\n{escaped_text}")
    body = "\n\n".join(blocks)
    document = "WEBVTT\n\n" + body
    return _encode_output(document)


def _to_srt(cues: Sequence[_Cue]) -> bytes:
    blocks: list[str] = []
    for number, cue in enumerate(cues, start=1):
        timing = (
            f"{_format_timestamp(cue.start_ms, webvtt=False)} --> "
            f"{_format_timestamp(cue.end_ms, webvtt=False)}"
        )
        blocks.append(f"{number}\n{timing}\n{cue.text}")
    return _encode_output("\n\n".join(blocks))


def _chunks(data: bytes) -> Iterable[bytes]:
    for offset in range(0, len(data), _OUTPUT_CHUNK_BYTES):
        yield data[offset : offset + _OUTPUT_CHUNK_BYTES]


def _srt_to_webvtt_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    reader = _one_reader(inputs, "srt")
    cues = _parse_srt(_read_bounded(reader))
    return {"webvtt": _chunks(_to_webvtt(cues))}


def _webvtt_to_srt_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    reader = _one_reader(inputs, "webvtt")
    cues = _parse_webvtt(_read_bounded(reader))
    return {"srt": _chunks(_to_srt(cues))}


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate members instead of silently choosing one value."""

    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SubtitleAdapterError("Le document JSON contient une clé dupliquée.")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise SubtitleAdapterError(f"La constante JSON non standard {value} est refusée.")


def _parse_transcript_json(raw: bytes) -> dict[str, Any]:
    if len(raw) > _MAX_INPUT_BYTES:
        raise SubtitleAdapterError("Le JSON du transcript dépasse 1 Mio.")
    try:
        source = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SubtitleAdapterError("Le JSON du transcript doit être encodé en UTF-8 valide.") from exc
    if source.startswith("\ufeff"):
        raise SubtitleAdapterError("Le JSON du transcript ne peut pas commencer par un BOM.")
    try:
        value = json.loads(
            source,
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )
    except SubtitleAdapterError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise SubtitleAdapterError("Le document du transcript n'est pas un JSON valide.") from exc
    if not isinstance(value, dict):
        raise SubtitleAdapterError("Le document du transcript doit être un objet JSON.")
    return value


def _require_exact_keys(
    value: Mapping[str, Any],
    *,
    required: set[str],
    optional: set[str] | None = None,
    label: str,
) -> None:
    allowed = required | (optional or set())
    if not required.issubset(value) or not set(value).issubset(allowed):
        raise SubtitleAdapterError(f"Les clés de {label} ne correspondent pas au schéma fermé.")


def _transcript_integer(value: Any, *, minimum: int, maximum: int, label: str) -> int:
    # bool is an int subclass in Python, so test its exact type deliberately.
    if type(value) is not int or not minimum <= value <= maximum:
        raise SubtitleAdapterError(f"{label} doit être un entier dans la plage déclarée.")
    return value


def _transcript_text(value: Any, *, label: str) -> str:
    if not isinstance(value, str):
        raise SubtitleAdapterError(f"{label} doit être une chaîne UTF-8.")
    _validate_plain_cue_text(value, label=label)
    return value


def _validate_transcript_word(
    value: Any,
    *,
    duration_ms: int,
    label: str,
) -> tuple[int, int, str]:
    if not isinstance(value, dict):
        raise SubtitleAdapterError(f"{label} doit être un objet JSON.")
    _require_exact_keys(
        value,
        required={"start_ms", "end_ms", "text"},
        optional={"confidence_ppm"},
        label=label,
    )
    start_ms = _transcript_integer(
        value["start_ms"],
        minimum=0,
        maximum=_MAX_TRANSCRIPT_DURATION_MS,
        label=f"{label}.start_ms",
    )
    end_ms = _transcript_integer(
        value["end_ms"],
        minimum=0,
        maximum=_MAX_TRANSCRIPT_DURATION_MS,
        label=f"{label}.end_ms",
    )
    if start_ms >= end_ms or end_ms > duration_ms:
        raise SubtitleAdapterError(f"Les bornes de {label} doivent croître et rester dans la durée.")
    text = _transcript_text(value["text"], label=f"Le texte de {label}")
    if "confidence_ppm" in value:
        _transcript_integer(
            value["confidence_ppm"], minimum=0, maximum=_MAX_CONFIDENCE_PPM,
            label=f"{label}.confidence_ppm",
        )
    return start_ms, end_ms, text


def _parse_audio_transcript(raw: bytes, *, granularity: str) -> list[_Cue]:
    document = _parse_transcript_json(raw)
    _require_exact_keys(
        document,
        required={"schema_version", "duration_ms", "segments"},
        label="la racine du transcript",
    )
    if document["schema_version"] != "1.0.0":
        raise SubtitleAdapterError("Le transcript doit déclarer schema_version 1.0.0.")
    duration_ms = _transcript_integer(
        document["duration_ms"], minimum=0, maximum=_MAX_TRANSCRIPT_DURATION_MS,
        label="duration_ms",
    )
    segments = document["segments"]
    if not isinstance(segments, list) or len(segments) > _MAX_CUES:
        raise SubtitleAdapterError("segments doit être une liste bornée à 4 096 éléments.")

    cues: list[_Cue] = []
    previous_segment_end_ms = -1
    total_annotated_words = 0
    for index, segment in enumerate(segments):
        label = f"segments[{index}]"
        if not isinstance(segment, dict):
            raise SubtitleAdapterError(f"{label} doit être un objet JSON.")
        _require_exact_keys(
            segment,
            required={"start_ms", "end_ms", "text"},
            optional={"words", "speaker_id", "confidence_ppm"},
            label=label,
        )
        start_ms = _transcript_integer(
            segment["start_ms"],
            minimum=0,
            maximum=_MAX_TRANSCRIPT_DURATION_MS,
            label=f"{label}.start_ms",
        )
        end_ms = _transcript_integer(
            segment["end_ms"],
            minimum=0,
            maximum=_MAX_TRANSCRIPT_DURATION_MS,
            label=f"{label}.end_ms",
        )
        if start_ms >= end_ms or end_ms > duration_ms:
            raise SubtitleAdapterError(f"Les bornes de {label} doivent croître et rester dans la durée.")
        if start_ms < previous_segment_end_ms:
            raise SubtitleAdapterError("Les segments doivent être ordonnés et non chevauchants.")
        segment_text = _transcript_text(segment["text"], label=f"Le texte de {label}")
        if "speaker_id" in segment:
            speaker_id = segment["speaker_id"]
            if not isinstance(speaker_id, str) or not speaker_id or any(
                ord(character) < 0x20 or 0x7F <= ord(character) <= 0x9F for character in speaker_id
            ):
                raise SubtitleAdapterError(f"{label}.speaker_id doit être une chaîne non vide sans contrôles.")
            try:
                speaker_id.encode("utf-8", errors="strict")
            except UnicodeEncodeError as exc:
                raise SubtitleAdapterError(f"{label}.speaker_id doit être une chaîne UTF-8 valide.") from exc
        if "confidence_ppm" in segment:
            _transcript_integer(
                segment["confidence_ppm"], minimum=0, maximum=_MAX_CONFIDENCE_PPM,
                label=f"{label}.confidence_ppm",
            )

        words_value = segment.get("words")
        if "words" in segment:
            if not isinstance(words_value, list):
                raise SubtitleAdapterError(f"{label}.words doit être une liste JSON.")
            previous_word_end_ms = -1
            validated_words: list[_Cue] = []
            for word_index, word in enumerate(words_value):
                word_label = f"{label}.words[{word_index}]"
                word_start_ms, word_end_ms, word_text = _validate_transcript_word(
                    word, duration_ms=duration_ms, label=word_label
                )
                if word_start_ms < start_ms or word_end_ms > end_ms:
                    raise SubtitleAdapterError(f"Les mots de {label} doivent rester dans leur segment.")
                if word_start_ms < previous_word_end_ms:
                    raise SubtitleAdapterError("Les mots doivent être ordonnés et non chevauchants.")
                previous_word_end_ms = word_end_ms
                total_annotated_words += 1
                if total_annotated_words > _MAX_CUES:
                    raise SubtitleAdapterError("Le transcript dépasse 4 096 mots annotés au total.")
                validated_words.append(_Cue(word_start_ms, word_end_ms, word_text))
            if granularity == "word":
                if not validated_words:
                    raise SubtitleAdapterError("Le mode word exige au moins un mot par segment.")
                cues.extend(validated_words)
        elif granularity == "word":
            raise SubtitleAdapterError("Le mode word exige des mots pour chaque segment.")

        if granularity == "segment":
            cues.append(_Cue(start_ms, end_ms, segment_text))
        previous_segment_end_ms = end_ms

    if len(cues) > _MAX_CUES:
        raise SubtitleAdapterError("L'export WebVTT dépasse 4 096 cues.")
    return cues


def _audio_transcript_to_webvtt_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    if not isinstance(parameters, Mapping) or set(parameters) != {"granularity"}:
        raise SubtitleAdapterError("Cette conversion exige uniquement le paramètre granularity.")
    granularity = parameters["granularity"]
    if not isinstance(granularity, str) or granularity not in {"segment", "word"}:
        raise SubtitleAdapterError("granularity doit être explicitement segment ou word.")
    reader = _one_reader(inputs, "transcript")
    cues = _parse_audio_transcript(_read_bounded(reader), granularity=granularity)
    return {"webvtt": _chunks(_to_webvtt(cues))}


def _two_readers(
    inputs: Mapping[str, Sequence[AdapterInput]],
    first_port: str,
    second_port: str,
) -> tuple[AdapterInput, AdapterInput]:
    expected_ports = {first_port, second_port}
    if not isinstance(inputs, Mapping) or set(inputs) != expected_ports:
        raise SubtitleAdapterError("Les ports ne correspondent pas au contrat de correction.")
    readers: list[AdapterInput] = []
    for port_id in (first_port, second_port):
        values = inputs.get(port_id)
        if not isinstance(values, Sequence) or len(values) != 1:
            raise SubtitleAdapterError("La correction exige un artefact par entrée.")
        reader = values[0]
        if not callable(getattr(reader, "read", None)):
            raise SubtitleAdapterError("Le lecteur d'entrée de correction est invalide.")
        readers.append(reader)
    return readers[0], readers[1]


def _parse_correction_patch(raw: bytes) -> dict[str, Any]:
    if len(raw) > _MAX_INPUT_BYTES:
        raise SubtitleAdapterError("Le patch de correction dépasse 1 Mio.")
    try:
        source = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise SubtitleAdapterError("Le patch de correction doit être en UTF-8 valide.") from exc
    if source.startswith("\ufeff"):
        raise SubtitleAdapterError("Le patch de correction ne peut pas commencer par un BOM.")
    try:
        patch = json.loads(
            source,
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )
    except SubtitleAdapterError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise SubtitleAdapterError("Le patch de correction n'est pas un JSON valide.") from exc
    if not isinstance(patch, dict):
        raise SubtitleAdapterError("Le patch de correction doit être un objet JSON.")
    _require_exact_keys(
        patch,
        required={"schema_version", "source_sha256", "corrections"},
        label="la racine du patch de correction",
    )
    patch_version = patch["schema_version"]
    if type(patch_version) is not str or patch_version not in {"1.0.0", "1.1.0"}:
        raise SubtitleAdapterError("Le patch doit déclarer schema_version 1.0.0 ou 1.1.0.")
    digest = patch["source_sha256"]
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise SubtitleAdapterError("source_sha256 doit contenir 64 chiffres hexadécimaux minuscules.")
    corrections = patch["corrections"]
    if not isinstance(corrections, list) or not 1 <= len(corrections) <= _MAX_CORRECTIONS:
        raise SubtitleAdapterError("corrections doit contenir de 1 à 4 096 éléments, sans patch vide.")

    seen_paths: set[str] = set()
    words_array_paths: set[str] = set()
    words_leaf_parents: set[str] = set()
    for index, correction in enumerate(corrections):
        label = f"corrections[{index}]"
        if not isinstance(correction, dict):
            raise SubtitleAdapterError(f"{label} doit être un objet JSON.")
        _require_exact_keys(
            correction,
            required={"path", "expected", "value"},
            label=label,
        )
        path = correction["path"]
        scalar_match = _CORRECTION_POINTER.fullmatch(path) if isinstance(path, str) else None
        words_match = (
            _CORRECTION_WORDS_POINTER.fullmatch(path)
            if patch_version == "1.1.0" and isinstance(path, str)
            else None
        )
        if scalar_match is None and words_match is None:
            raise SubtitleAdapterError(
                f"{label}.path n'est pas autorisé pour le schéma {patch_version}."
            )
        if path in seen_paths:
            raise SubtitleAdapterError("Le patch ne peut pas corriger deux fois le même chemin.")
        seen_paths.add(path)
        if words_match is not None:
            segment_token = words_match.group(1)
            if len(segment_token) > 4:
                raise SubtitleAdapterError("L'indice JSON Pointer ne vise aucun segment existant.")
            if path in words_leaf_parents:
                raise SubtitleAdapterError("Une liste words et l'un de ses mots ne peuvent pas être corrigés ensemble.")
            words_array_paths.add(path)
        else:
            segment_token, word_token, _field = scalar_match.groups()
            if len(segment_token) > 4 or (word_token is not None and len(word_token) > 4):
                raise SubtitleAdapterError("L'indice JSON Pointer ne vise aucun élément existant.")
            if word_token is not None:
                words_parent = f"/segments/{segment_token}/words"
                if words_parent in words_array_paths:
                    raise SubtitleAdapterError("Une liste words et l'un de ses mots ne peuvent pas être corrigés ensemble.")
                words_leaf_parents.add(words_parent)
    return patch


def _correction_path_parts(path: str) -> tuple[int, int | None, str]:
    words_match = _CORRECTION_WORDS_POINTER.fullmatch(path)
    if words_match is not None:
        segment_token = words_match.group(1)
        if len(segment_token) > 4:
            raise SubtitleAdapterError("L'indice JSON Pointer ne vise aucun segment existant.")
        return int(segment_token), None, "words"
    match = _CORRECTION_POINTER.fullmatch(path)
    if match is None:
        raise SubtitleAdapterError("Le chemin du patch n'est pas autorisé.")
    segment_token, word_token, field = match.groups()
    # Transcript arrays have at most 4,096 items, so a longer canonical index
    # cannot identify an existing target and need not be converted to int.
    if len(segment_token) > 4 or (word_token is not None and len(word_token) > 4):
        raise SubtitleAdapterError("L'indice JSON Pointer ne vise aucun élément existant.")
    segment_index = int(segment_token)
    word_index = int(word_token) if word_token is not None else None
    return segment_index, word_index, field


def _source_target(
    document: Mapping[str, Any],
    segment_index: int,
    word_index: int | None,
    field: str,
) -> Any:
    segments = document["segments"]
    if segment_index >= len(segments):
        raise SubtitleAdapterError("Le JSON Pointer vise un segment inexistant.")
    segment = segments[segment_index]
    if word_index is None:
        if field == "words":
            return segment.get("words")
        return segment[field]
    words = segment.get("words")
    if not isinstance(words, list) or word_index >= len(words):
        raise SubtitleAdapterError("Le JSON Pointer vise un mot inexistant.")
    word = words[word_index]
    return word[field]


def _validated_correction_values(
    patch: Mapping[str, Any],
    source_document: Mapping[str, Any],
) -> list[tuple[int, int | None, str, Any]]:
    corrections: list[tuple[int, int | None, str, Any]] = []
    duration_ms = source_document["duration_ms"]
    for index, correction in enumerate(patch["corrections"]):
        path = correction["path"]
        segment_index, word_index, field = _correction_path_parts(path)
        current = _source_target(source_document, segment_index, word_index, field)
        expected = correction["expected"]
        value = correction["value"]
        if field == "words":
            if current is None:
                if expected is not None:
                    raise SubtitleAdapterError(
                        f"corrections[{index}].expected doit être null si le champ words source est absent."
                    )
            elif isinstance(current, list):
                if not isinstance(expected, list):
                    raise SubtitleAdapterError(
                        f"corrections[{index}].expected doit être le tableau words exact de la source."
                    )
                _validate_correction_words(expected, duration_ms=duration_ms, label=f"corrections[{index}].expected")
                if not _strict_json_value_equal(current, expected):
                    raise SubtitleAdapterError(f"corrections[{index}] ne correspond pas au tableau words source.")
            else:
                raise SubtitleAdapterError("Le champ words source a une forme inattendue.")
            if value is not None and not isinstance(value, list):
                raise SubtitleAdapterError(f"corrections[{index}].value doit être un tableau de mots ou null.")
            if isinstance(value, list):
                _validate_correction_words(value, duration_ms=duration_ms, label=f"corrections[{index}].value")
        elif field == "text":
            if type(current) is not str or type(expected) is not str or type(value) is not str:
                raise SubtitleAdapterError(f"corrections[{index}] doit fournir des chaînes pour {field}.")
            _transcript_text(expected, label=f"corrections[{index}].expected")
            _transcript_text(value, label=f"corrections[{index}].value")
        else:
            if type(current) is not int or type(expected) is not int or type(value) is not int:
                raise SubtitleAdapterError(f"corrections[{index}] doit fournir des entiers stricts pour {field}.")
            _transcript_integer(
                expected,
                minimum=0,
                maximum=_MAX_TRANSCRIPT_DURATION_MS,
                label=f"corrections[{index}].expected",
            )
            _transcript_integer(
                value,
                minimum=0,
                maximum=_MAX_TRANSCRIPT_DURATION_MS,
                label=f"corrections[{index}].value",
            )
        if type(current) is not type(expected) or not _strict_json_value_equal(current, expected):
            raise SubtitleAdapterError(f"corrections[{index}] ne correspond pas à la valeur source attendue.")
        if _strict_json_value_equal(expected, value):
            raise SubtitleAdapterError(f"corrections[{index}] ne modifie pas la valeur source (no-op).")
        corrections.append((segment_index, word_index, field, value))
    return corrections


def _validate_correction_words(value: list[Any], *, duration_ms: int, label: str) -> None:
    if len(value) > _MAX_CUES:
        raise SubtitleAdapterError(f"{label} dépasse 4 096 mots dans un tableau local.")
    for word_index, word in enumerate(value):
        _validate_transcript_word(word, duration_ms=duration_ms, label=f"{label}[{word_index}]")


def _strict_json_value_equal(left: Any, right: Any) -> bool:
    """Compare JSON values recursively without Python's bool/int equivalence."""

    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return set(left) == set(right) and all(
            _strict_json_value_equal(left[key], right[key]) for key in left
        )
    if isinstance(left, list):
        return len(left) == len(right) and all(
            _strict_json_value_equal(left_value, right_value)
            for left_value, right_value in zip(left, right)
        )
    return left == right


def _apply_transcript_corrections(
    source_raw: bytes,
    patch_raw: bytes,
) -> bytes:
    # Validate the source transcript before inspecting any target path.
    _parse_audio_transcript(source_raw, granularity="segment")
    source_document = _parse_transcript_json(source_raw)
    patch = _parse_correction_patch(patch_raw)
    if patch["source_sha256"] != hashlib.sha256(source_raw).hexdigest():
        raise SubtitleAdapterError("Le patch est périmé : source_sha256 ne correspond pas aux octets reçus.")
    corrections = _validated_correction_values(patch, source_document)

    corrected = copy.deepcopy(source_document)
    for segment_index, word_index, field, value in corrections:
        segment = corrected["segments"][segment_index]
        if field == "words":
            if value is None:
                segment.pop("words", None)
            else:
                segment["words"] = copy.deepcopy(value)
        else:
            target = segment if word_index is None else segment["words"][word_index]
            target[field] = value

    try:
        output = json.dumps(
            corrected,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise SubtitleAdapterError("Le transcript corrigé ne peut pas être sérialisé en UTF-8.") from exc
    if len(output) > _MAX_CORRECTED_TRANSCRIPT_BYTES:
        raise SubtitleAdapterError("Le transcript corrigé dépasse 1 Mio.")
    # Re-parse and validate every segment and any supplied word record before
    # exposing a new artifact. Segment granularity keeps words optional.
    _parse_audio_transcript(output, granularity="segment")
    return output


def _audio_transcript_patch_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Apply a strict hash-bound correction patch without changing either input."""

    del context
    _no_parameters(parameters)
    transcript_reader, patch_reader = _two_readers(inputs, "transcript", "patch")
    transcript_raw = _read_bounded(transcript_reader)
    patch_raw = _read_bounded(patch_reader)
    corrected_raw = _apply_transcript_corrections(transcript_raw, patch_raw)
    return {"corrected_transcript": _chunks(corrected_raw)}
