"""Strict, bounded timeline-sync ↔ canonical karaoke cues ↔ ASS adapter.

This optional plugin uses only Python's standard library. It preserves the
declared cue text, speaker, and centisecond timing profile, and does not render
or interpret audio, phonemes, beat grids, or general ASS presentation data.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_TIMELINE_TO_CUES = "text.karaoke.timeline-sync-to-cues"
OP_CUES_TO_ASS = "text.karaoke.cues-to-ass"
OP_ASS_TO_CUES = "text.karaoke.ass-to-cues"

_IR_SCHEMA_VERSION = "1.0.0"
_TIMELINE_SCHEMA_VERSION = "2.0.0"
_MAX_INPUT_BYTES = 1 * 1024 * 1024
_MAX_OUTPUT_BYTES = 8 * 1024 * 1024
_MAX_WORDS = 4096
_MAX_WORD_TEXT_BYTES = 1024
_MAX_DURATION_CS = 36_000_000  # exclusive: 100 hours
_MAX_LANES = 8
_MAX_PHONEMES_PER_WORD = 128
_MAX_PHONEME_BYTES = 64
_READ_CHUNK_BYTES = 64 * 1024
_OUTPUT_CHUNK_BYTES = 64 * 1024
_UTF8_BOM = b"\xef\xbb\xbf"

_TIMELINE_ROOT_KEYS = frozenset(
    {
        "schema_version",
        "audio_source",
        "bpm",
        "duration_sec",
        "beats",
        "downbeats",
        "sections",
        "words",
        "shot_cut_grid",
    }
)
_TIMELINE_REQUIRED_KEYS = frozenset({"schema_version", "duration_sec", "words"})
_WORD_REQUIRED_KEYS = frozenset({"word", "start", "end"})
_WORD_OPTIONAL_KEYS = frozenset({"phonemes", "speaker"})
_IR_ROOT_KEYS = frozenset({"schema_version", "duration_cs", "cues"})
_CUE_KEYS = frozenset({"text", "start_cs", "end_cs", "speaker"})

_SPEAKER_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_ASS_TIME = re.compile(r"(?:0|[1-9][0-9]?):[0-5][0-9]:[0-5][0-9]\.[0-9]{2}\Z")
_ASS_DURATION = re.compile(r"OWOWDurationCS:(0|[1-9][0-9]*)\Z")
_ASS_LANE_STYLE = re.compile(r"OWOW_Lane(0[1-8])\Z")
_ASS_KARAOKE_TEXT = re.compile(r"\{\\kf([1-9][0-9]*)\}([^\r\n]*)\Z")

_ASS_STYLE_FORMAT = (
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
    "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
    "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
    "MarginL, MarginR, MarginV, Encoding"
)
_ASS_EVENT_FORMAT = (
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
)
_ASS_SCRIPT_PREFIX = (
    "[Script Info]",
    "ScriptType: v4.00+",
    "PlayResX: 1280",
    "PlayResY: 720",
)
_ASS_STYLE_LINE_PREFIX = "Style: "
_ASS_DIALOGUE_LINE_PREFIX = "Dialogue: "


class KaraokeAdapterError(ValueError):
    """An artifact falls outside the declared karaoke cue/ASS profile."""


@dataclass(frozen=True, slots=True)
class _JsonInteger:
    token: str


@dataclass(frozen=True, slots=True)
class _Cue:
    text: str
    start_cs: int
    end_cs: int
    speaker: str | None


def handlers() -> Mapping[str, AdapterHandler]:
    """Bind the three explicit transformations without loading dependencies."""

    return {
        OP_TIMELINE_TO_CUES: _timeline_to_cues_handler,
        OP_CUES_TO_ASS: _cues_to_ass_handler,
        OP_ASS_TO_CUES: _ass_to_cues_handler,
    }


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise KaraokeAdapterError("Les ports ne correspondent pas au contrat karaoké.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise KaraokeAdapterError("Cette opération exige exactement un artefact source.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise KaraokeAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise KaraokeAdapterError("Ces transformations n'acceptent aucun paramètre libre.")


def _read_bounded(reader: AdapterInput) -> bytes:
    """Read a forward-only artifact and reject an overrun before parsing."""

    data = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_INPUT_BYTES + 1 - len(data))
        if request <= 0:
            raise KaraokeAdapterError("L'entrée dépasse la limite de 1 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise KaraokeAdapterError("La lecture de l'artefact source a échoué.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise KaraokeAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > _MAX_INPUT_BYTES:
            raise KaraokeAdapterError("L'entrée dépasse la limite de 1 Mio.")
        data.extend(chunk)


def _json_integer(token: str) -> _JsonInteger:
    return _JsonInteger(token)


def _reject_json_constant(value: str) -> None:
    raise KaraokeAdapterError(f"La constante JSON {value} n'est pas finie.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise KaraokeAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _load_json(raw: bytes, label: str) -> Any:
    if len(raw) > _MAX_INPUT_BYTES:
        raise KaraokeAdapterError(f"{label} dépasse la limite de 1 Mio.")
    if raw.startswith(_UTF8_BOM):
        raw = raw[len(_UTF8_BOM) :]
    try:
        text = raw.decode("utf-8", errors="strict")
        return json.loads(
            text,
            object_pairs_hook=_unique_json_object,
            parse_int=_json_integer,
            parse_float=Decimal,
            parse_constant=_reject_json_constant,
        )
    except KaraokeAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ArithmeticError, ValueError) as exc:
        raise KaraokeAdapterError(f"{label} doit être un document JSON UTF-8 pris en charge.") from exc


def _decimal_number(value: Any, label: str) -> Decimal:
    if isinstance(value, bool):
        raise KaraokeAdapterError(f"{label} doit être un nombre JSON fini.")
    try:
        if isinstance(value, Decimal):
            result = value
        elif isinstance(value, _JsonInteger):
            result = Decimal(value.token)
        else:
            raise KaraokeAdapterError(f"{label} doit être un nombre JSON fini.")
    except (ArithmeticError, ValueError) as exc:
        raise KaraokeAdapterError(f"{label} doit être un nombre JSON fini.") from exc
    if not result.is_finite():
        raise KaraokeAdapterError(f"{label} doit être un nombre JSON fini.")
    return result


def _integer_value(value: Any, label: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise KaraokeAdapterError(f"{label} doit être un entier dans le profil déclaré.")
    if isinstance(value, _JsonInteger):
        token = value.token
        if not re.fullmatch(r"(?:0|[1-9][0-9]*)", token) or len(token) > 8:
            raise KaraokeAdapterError(f"{label} doit être un entier dans le profil déclaré.")
        parsed = int(token)
    elif type(value) is int:
        parsed = value
    else:
        raise KaraokeAdapterError(f"{label} doit être un entier dans le profil déclaré.")
    if not minimum <= parsed <= maximum:
        raise KaraokeAdapterError(f"{label} sort des limites déclarées.")
    return parsed


def _seconds_to_centiseconds(value: Decimal, label: str) -> int:
    """Round a nonnegative, bounded Decimal exactly with ROUND_HALF_UP.

    Work from Decimal's coefficient and apply Decimal ROUND_HALF_UP semantics
    directly, so very long fractional JSON numbers do not depend on the
    process-wide Decimal context precision.
    """

    if not value.is_finite() or value < 0 or value >= Decimal("360000"):
        raise KaraokeAdapterError(f"{label} doit être fini et strictement inférieur à 100 heures.")
    if value.is_zero():
        return 0
    sign, digits, exponent = value.as_tuple()
    if sign:
        raise KaraokeAdapterError(f"{label} ne peut pas être négatif.")
    digit_text = "".join(str(digit) for digit in digits)
    shift = exponent + 2  # multiply seconds by 100
    if shift >= 0:
        coefficient = digit_text.lstrip("0")
        scaled_integer = int(coefficient or "0") * (10**shift)
    else:
        split = len(digit_text) + shift
        if split > 0:
            integer_digits = digit_text[:split].lstrip("0")
            scaled_integer = int(integer_digits or "0")
            discarded = digit_text[split:]
            if discarded and discarded[0] >= "5":
                scaled_integer += 1
        elif split == 0:
            scaled_integer = 1 if digit_text[0] >= "5" else 0
        else:
            scaled_integer = 0
    if scaled_integer >= _MAX_DURATION_CS:
        raise KaraokeAdapterError(f"{label} arrondi doit rester strictement inférieur à 100 heures.")
    return scaled_integer


def _utf8_size(value: str, label: str, maximum: int) -> int:
    try:
        size = len(value.encode("utf-8", errors="strict"))
    except UnicodeEncodeError as exc:
        raise KaraokeAdapterError(f"{label} n'est pas un texte UTF-8 valide.") from exc
    if size > maximum:
        raise KaraokeAdapterError(f"{label} dépasse {maximum} octets UTF-8.")
    return size


def _validate_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value or not value.strip():
        raise KaraokeAdapterError(f"{label} doit contenir du texte non vide.")
    _utf8_size(value, label, _MAX_WORD_TEXT_BYTES)
    if any(
        character in "{}<>\\\r\n"
        or (ord(character) < 0x20)
        or 0x7F <= ord(character) <= 0x9F
        or character in "\u2028\u2029"
        or character == "\ufeff"
        for character in value
    ):
        raise KaraokeAdapterError(f"{label} contient une directive ASS ou un séparateur/contrôle refusé.")
    return value


def _validate_speaker(value: Any, label: str, *, nullable: bool) -> str | None:
    if value is None and nullable:
        return None
    if not isinstance(value, str) or _SPEAKER_ID.fullmatch(value) is None:
        raise KaraokeAdapterError(
            f"{label} doit être un identifiant ASCII sûr de 1 à 64 caractères."
        )
    return value


def _validate_phonemes(value: Any) -> None:
    if not isinstance(value, list) or len(value) > _MAX_PHONEMES_PER_WORD:
        raise KaraokeAdapterError("phonemes doit être une liste bornée de chaînes.")
    for phoneme in value:
        if not isinstance(phoneme, str) or not phoneme:
            raise KaraokeAdapterError("Chaque phonème ignoré doit être une chaîne non vide.")
        _utf8_size(phoneme, "Un phonème ignoré", _MAX_PHONEME_BYTES)
        if any(ord(character) < 0x20 or 0x7F <= ord(character) <= 0x9F for character in phoneme):
            raise KaraokeAdapterError("Les contrôles sont refusés dans phonemes.")


def _assign_lanes(cues: Sequence[_Cue]) -> tuple[int, ...]:
    lane_ends: list[int | None] = [None] * _MAX_LANES
    assigned: list[int] = []
    previous_start = -1
    for cue in cues:
        if cue.start_cs < previous_start:
            raise KaraokeAdapterError("Les cues doivent être ordonnés par start_cs non décroissant.")
        previous_start = cue.start_cs
        lane = next(
            (index for index, end_cs in enumerate(lane_ends) if end_cs is None or end_cs <= cue.start_cs),
            None,
        )
        if lane is None:
            raise KaraokeAdapterError("Plus de huit cues sont actifs simultanément.")
        lane_ends[lane] = cue.end_cs
        assigned.append(lane + 1)
    return tuple(assigned)


def _validate_cues(cues: Sequence[_Cue], duration_cs: int) -> tuple[_Cue, ...]:
    if not isinstance(cues, Sequence) or len(cues) > _MAX_WORDS:
        raise KaraokeAdapterError("La piste dépasse 4 096 cues.")
    result: list[_Cue] = []
    previous_start = -1
    for cue in cues:
        if not isinstance(cue, _Cue):
            raise KaraokeAdapterError("Un cue canonique est invalide.")
        _validate_text(cue.text, "Le texte d'un cue")
        start_cs = _integer_value(cue.start_cs, "start_cs", minimum=0, maximum=_MAX_DURATION_CS - 1)
        end_cs = _integer_value(cue.end_cs, "end_cs", minimum=1, maximum=_MAX_DURATION_CS - 1)
        if start_cs >= end_cs or end_cs > duration_cs:
            raise KaraokeAdapterError("Chaque cue doit être positif et tenir dans la durée déclarée.")
        if start_cs < previous_start:
            raise KaraokeAdapterError("Les cues doivent être ordonnés par start_cs non décroissant.")
        previous_start = start_cs
        speaker = _validate_speaker(cue.speaker, "speaker", nullable=True)
        result.append(_Cue(cue.text, start_cs, end_cs, speaker))
    _assign_lanes(result)
    return tuple(result)


def _parse_timeline(raw: bytes) -> tuple[int, tuple[_Cue, ...]]:
    root = _load_json(raw, "timeline_sync")
    if not isinstance(root, dict) or not _TIMELINE_REQUIRED_KEYS.issubset(root):
        raise KaraokeAdapterError("timeline_sync doit contenir schema_version, duration_sec et words.")
    if set(root) - _TIMELINE_ROOT_KEYS:
        raise KaraokeAdapterError("timeline_sync contient des champs racine inconnus.")
    if root.get("schema_version") != _TIMELINE_SCHEMA_VERSION:
        raise KaraokeAdapterError("Seul timeline_sync schema_version 2.0.0 est pris en charge.")

    duration_seconds = _decimal_number(root.get("duration_sec"), "duration_sec")
    if duration_seconds <= 0 or duration_seconds >= Decimal("360000"):
        raise KaraokeAdapterError("duration_sec doit être strictement positif et inférieur à 100 heures.")
    duration_cs = _seconds_to_centiseconds(duration_seconds, "duration_sec")
    if duration_cs <= 0:
        raise KaraokeAdapterError("duration_sec doit rester positif après l'arrondi au centième.")

    words = root.get("words")
    if not isinstance(words, list) or len(words) > _MAX_WORDS:
        raise KaraokeAdapterError("words doit contenir au plus 4 096 entrées.")
    cues: list[_Cue] = []
    previous_start_seconds: Decimal | None = None
    previous_start_cs = -1
    for word in words:
        if not isinstance(word, dict) or not _WORD_REQUIRED_KEYS.issubset(word):
            raise KaraokeAdapterError("Chaque mot doit contenir word, start et end.")
        if set(word) - _WORD_REQUIRED_KEYS - _WORD_OPTIONAL_KEYS:
            raise KaraokeAdapterError("Un mot contient des champs hors profil.")
        text = _validate_text(word.get("word"), "Le texte d'un mot")
        start_seconds = _decimal_number(word.get("start"), "start")
        end_seconds = _decimal_number(word.get("end"), "end")
        if start_seconds < 0 or end_seconds <= start_seconds or end_seconds > duration_seconds:
            raise KaraokeAdapterError("Chaque intervalle de mot doit être positif et tenir dans duration_sec.")
        if previous_start_seconds is not None and start_seconds < previous_start_seconds:
            raise KaraokeAdapterError("Les mots timeline_sync doivent rester dans l'ordre non décroissant.")
        previous_start_seconds = start_seconds
        start_cs = _seconds_to_centiseconds(start_seconds, "start")
        end_cs = _seconds_to_centiseconds(end_seconds, "end")
        if start_cs >= end_cs:
            raise KaraokeAdapterError("Un mot devient nul après l'arrondi HALF_UP au centième.")
        if start_cs < previous_start_cs:
            raise KaraokeAdapterError("Les débuts arrondis doivent rester non décroissants.")
        previous_start_cs = start_cs

        if "phonemes" in word:
            _validate_phonemes(word["phonemes"])
        speaker = None
        if "speaker" in word:
            speaker = _validate_speaker(word["speaker"], "speaker", nullable=False)
        cues.append(_Cue(text, start_cs, end_cs, speaker))

    validated = _validate_cues(cues, duration_cs)
    return duration_cs, validated


def _parse_ir(raw: bytes) -> tuple[int, tuple[_Cue, ...]]:
    root = _load_json(raw, "Le document cues canonique")
    if not isinstance(root, dict) or set(root) != _IR_ROOT_KEYS:
        raise KaraokeAdapterError("Le document cues doit contenir exactement schema_version, duration_cs et cues.")
    if root.get("schema_version") != _IR_SCHEMA_VERSION:
        raise KaraokeAdapterError("Le schéma cues doit avoir schema_version 1.0.0.")
    duration_cs = _integer_value(
        root.get("duration_cs"),
        "duration_cs",
        minimum=1,
        maximum=_MAX_DURATION_CS - 1,
    )
    raw_cues = root.get("cues")
    if not isinstance(raw_cues, list) or len(raw_cues) > _MAX_WORDS:
        raise KaraokeAdapterError("cues doit contenir au plus 4 096 entrées.")
    cues: list[_Cue] = []
    for item in raw_cues:
        if not isinstance(item, dict) or set(item) != _CUE_KEYS:
            raise KaraokeAdapterError("Chaque cue doit contenir exactement text, start_cs, end_cs et speaker.")
        cues.append(
            _Cue(
                _validate_text(item.get("text"), "Le texte d'un cue"),
                _integer_value(item.get("start_cs"), "start_cs", minimum=0, maximum=_MAX_DURATION_CS - 1),
                _integer_value(item.get("end_cs"), "end_cs", minimum=1, maximum=_MAX_DURATION_CS - 1),
                _validate_speaker(item.get("speaker"), "speaker", nullable=True),
            )
        )
    return duration_cs, _validate_cues(cues, duration_cs)


def _serialize_ir(duration_cs: int, cues: Sequence[_Cue]) -> bytes:
    validated = _validate_cues(cues, duration_cs)
    document = {
        "schema_version": _IR_SCHEMA_VERSION,
        "duration_cs": duration_cs,
        "cues": [
            {
                "text": cue.text,
                "start_cs": cue.start_cs,
                "end_cs": cue.end_cs,
                "speaker": cue.speaker,
            }
            for cue in validated
        ],
    }
    try:
        raw = (json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    except (UnicodeEncodeError, ValueError) as exc:
        raise KaraokeAdapterError("Le JSON cues ne peut pas être sérialisé dans le profil UTF-8.") from exc
    if len(raw) > _MAX_OUTPUT_BYTES:
        raise KaraokeAdapterError("La sortie cues dépasse 8 Mio.")
    return raw


def _format_ass_time(value_cs: int) -> str:
    hours, remainder = divmod(value_cs, 360_000)
    minutes, remainder = divmod(remainder, 6_000)
    seconds, centiseconds = divmod(remainder, 100)
    if not 0 <= hours < 100:
        raise KaraokeAdapterError("Un timestamp ASS sort de la plage de moins de 100 heures.")
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"


def _parse_ass_time(value: str) -> int:
    if _ASS_TIME.fullmatch(value) is None:
        raise KaraokeAdapterError("Le timestamp ASS n'appartient pas au profil H:MM:SS.cc.")
    hours, minutes, seconds, centiseconds = re.fullmatch(
        r"([0-9]{1,2}):([0-5][0-9]):([0-5][0-9])\.([0-9]{2})", value
    ).groups()
    result = int(hours) * 360_000 + int(minutes) * 6_000 + int(seconds) * 100 + int(centiseconds)
    if _format_ass_time(result) != value:
        raise KaraokeAdapterError("Le timestamp ASS n'est pas écrit sous forme canonique.")
    return result


def _format_style(lane: int) -> str:
    margin_v = 40 + 64 * (lane - 1)
    return (
        f"Style: OWOW_Lane{lane:02d},Arial,48,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,"
        f"0,0,0,0,100,100,0,0,1,2,0,2,40,40,{margin_v},1"
    )


def _format_ass(duration_cs: int, cues: Sequence[_Cue]) -> bytes:
    validated = _validate_cues(cues, duration_cs)
    lanes = _assign_lanes(validated)
    lines = [
        *_ASS_SCRIPT_PREFIX,
        f"OWOWDurationCS:{duration_cs}",
        "",
        "[V4+ Styles]",
        _ASS_STYLE_FORMAT,
        *(_format_style(lane) for lane in range(1, _MAX_LANES + 1)),
        "",
        "[Events]",
        _ASS_EVENT_FORMAT,
    ]
    for cue, lane in zip(validated, lanes, strict=True):
        start = _format_ass_time(cue.start_cs)
        end = _format_ass_time(cue.end_cs)
        speaker = cue.speaker or ""
        duration = cue.end_cs - cue.start_cs
        lines.append(
            f"Dialogue: {lane - 1},{start},{end},OWOW_Lane{lane:02d},{speaker},0,0,0,,{{\\kf{duration}}}{cue.text}"
        )
    try:
        raw = ("\n".join(lines) + "\n").encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise KaraokeAdapterError("L'ASS ne peut pas être encodé en UTF-8.") from exc
    if len(raw) > _MAX_OUTPUT_BYTES:
        raise KaraokeAdapterError("La sortie ASS dépasse 8 Mio.")
    return raw


def _parse_ass(raw: bytes) -> tuple[int, tuple[_Cue, ...]]:
    if len(raw) > _MAX_INPUT_BYTES:
        raise KaraokeAdapterError("L'ASS dépasse la limite de 1 Mio.")
    if raw.startswith(_UTF8_BOM):
        raise KaraokeAdapterError("L'ASS canonique est UTF-8 sans BOM.")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise KaraokeAdapterError("L'ASS doit être encodé en UTF-8 valide.") from exc
    if "\r" in text or "\ufeff" in text or any(ord(char) < 0x20 and char != "\n" for char in text):
        raise KaraokeAdapterError("L'ASS canonique autorise seulement les fins de ligne LF et refuse les contrôles.")
    lines = text.split("\n")
    if not lines or lines[-1] != "":
        raise KaraokeAdapterError("L'ASS canonique doit se terminer par une ligne LF.")
    lines.pop()
    # All eight lane styles are present even when the track has no cues.
    if len(lines) < 19:
        raise KaraokeAdapterError("L'ASS ne contient pas les sections canoniques requises.")
    if tuple(lines[: len(_ASS_SCRIPT_PREFIX)]) != _ASS_SCRIPT_PREFIX:
        raise KaraokeAdapterError("La section Script Info ASS n'est pas canonique.")
    duration_match = _ASS_DURATION.fullmatch(lines[len(_ASS_SCRIPT_PREFIX)])
    if duration_match is None:
        raise KaraokeAdapterError("L'ASS doit contenir l'extension OWOWDurationCS exacte.")
    duration_token = duration_match.group(1)
    if len(duration_token) > 8:
        raise KaraokeAdapterError("OWOWDurationCS dépasse la limite de durée.")
    duration_cs = int(duration_token)
    if not 1 <= duration_cs < _MAX_DURATION_CS:
        raise KaraokeAdapterError("OWOWDurationCS doit être strictement positif et inférieur à 100 heures.")

    cursor = len(_ASS_SCRIPT_PREFIX) + 1
    if lines[cursor] != "" or lines[cursor + 1] != "[V4+ Styles]" or lines[cursor + 2] != _ASS_STYLE_FORMAT:
        raise KaraokeAdapterError("La section Styles ASS n'appartient pas au profil canonique.")
    cursor += 3
    style_lines: list[str] = []
    while cursor < len(lines) and lines[cursor].startswith(_ASS_STYLE_LINE_PREFIX):
        style_lines.append(lines[cursor])
        cursor += 1
    if cursor >= len(lines) or lines[cursor] != "":
        raise KaraokeAdapterError("La section Styles ASS contient une directive hors profil.")
    cursor += 1
    if cursor + 1 >= len(lines) or lines[cursor] != "[Events]" or lines[cursor + 1] != _ASS_EVENT_FORMAT:
        raise KaraokeAdapterError("La section Events ASS n'appartient pas au profil canonique.")
    cursor += 2
    dialogue_lines = lines[cursor:]
    if any(not line.startswith(_ASS_DIALOGUE_LINE_PREFIX) for line in dialogue_lines):
        raise KaraokeAdapterError("Seuls les événements Dialogue canoniques sont acceptés.")

    cues: list[_Cue] = []
    observed_lanes: list[int] = []
    for line in dialogue_lines:
        fields = line[len(_ASS_DIALOGUE_LINE_PREFIX) :].split(",", 9)
        if len(fields) != 10:
            raise KaraokeAdapterError("Un Dialogue ASS doit avoir les dix champs canoniques.")
        layer_text, start_text, end_text, style, name, margin_l, margin_r, margin_v, effect, event_text = fields
        if layer_text not in {str(index) for index in range(_MAX_LANES)}:
            raise KaraokeAdapterError("Le layer Dialogue sort des huit lanes.")
        style_match = _ASS_LANE_STYLE.fullmatch(style)
        if style_match is None:
            raise KaraokeAdapterError("Le style Dialogue n'est pas un style de lane OWOW.")
        lane = int(style_match.group(1))
        if layer_text != str(lane - 1) or margin_l != "0" or margin_r != "0" or margin_v != "0" or effect != "":
            raise KaraokeAdapterError("Les champs Dialogue ne correspondent pas au profil OWOW.")
        if name == "":
            speaker = None
        else:
            speaker = _validate_speaker(name, "speaker ASS", nullable=False)
        start_cs = _parse_ass_time(start_text)
        end_cs = _parse_ass_time(end_text)
        if not 0 <= start_cs < end_cs <= duration_cs:
            raise KaraokeAdapterError("Un Dialogue ASS dépasse sa durée ou a un intervalle nul.")
        karaoke_match = _ASS_KARAOKE_TEXT.fullmatch(event_text)
        if karaoke_match is None:
            raise KaraokeAdapterError("Chaque Dialogue ASS doit contenir un unique override \\kf au mot complet.")
        if len(karaoke_match.group(1)) > 8 or int(karaoke_match.group(1)) != end_cs - start_cs:
            raise KaraokeAdapterError("La durée \\kf doit correspondre exactement à end-start en centisecondes.")
        cue_text = _validate_text(karaoke_match.group(2), "Le texte Dialogue ASS")
        cues.append(_Cue(cue_text, start_cs, end_cs, speaker))
        observed_lanes.append(lane)

    validated = _validate_cues(cues, duration_cs)
    expected_lanes = _assign_lanes(validated)
    if tuple(observed_lanes) != expected_lanes:
        raise KaraokeAdapterError("Les lanes ASS ne sont pas affectées dans l'ordre OWOW déterministe.")
    expected_styles = [_format_style(lane) for lane in range(1, _MAX_LANES + 1)]
    if style_lines != expected_styles:
        raise KaraokeAdapterError("L'ASS doit contenir exactement les huit styles de lane OWOW canoniques.")

    # A byte-for-byte regeneration closes the accepted ASS profile: unknown
    # headers, styles, comments, overrides, and alternate field spellings fail.
    if _format_ass(duration_cs, validated) != raw:
        raise KaraokeAdapterError("L'ASS ne correspond pas exactement à sa sérialisation canonique OWOW.")
    return duration_cs, validated


def _chunks(data: bytes) -> Iterable[bytes]:
    for offset in range(0, len(data), _OUTPUT_CHUNK_BYTES):
        yield data[offset : offset + _OUTPUT_CHUNK_BYTES]


def _timeline_to_cues_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    duration_cs, cues = _parse_timeline(_read_bounded(_one_reader(inputs, "timeline_sync")))
    return {"cues": _chunks(_serialize_ir(duration_cs, cues))}


def _cues_to_ass_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    duration_cs, cues = _parse_ir(_read_bounded(_one_reader(inputs, "cues")))
    return {"ass": _chunks(_format_ass(duration_cs, cues))}


def _ass_to_cues_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    duration_cs, cues = _parse_ass(_read_bounded(_one_reader(inputs, "ass")))
    return {"cues": _chunks(_serialize_ir(duration_cs, cues))}
