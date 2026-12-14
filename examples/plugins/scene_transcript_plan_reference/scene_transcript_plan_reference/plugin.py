"""Strict local validation for an editable scene/transcript placement plan.

The handler never decodes, probes, transforms, or stages video. It hashes the
exact video input stream and validates the user-authored plan against the
hash-bound J149 interval catalog and a J137 transcript. All timing values stay
in their source integer units: video PTS plus rational time_base, and transcript
milliseconds. The result is a provenance report, not a rendered timeline.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SCENE_TRANSCRIPT_PLAN = "video.package.selected-scene-transcript-edit-plan"
PLAN_FORMAT = "owow-scene-transcript-edit-plan-v1"
REPORT_FORMAT = "owow-scene-transcript-edit-plan-report-v1"

_MAX_VIDEO_BYTES = 128 * 1024 * 1024
_MAX_INTERVAL_REPORT_BYTES = 256 * 1024
_MAX_TRANSCRIPT_BYTES = 1024 * 1024
_MAX_PLAN_BYTES = 256 * 1024
_MAX_REPORT_BYTES = 256 * 1024
_MAX_SCENE_ENTRIES = 32
_MAX_SEGMENTS = 4096
_MAX_WORDS = 4096
_MAX_TRANSCRIPT_DURATION_MS = 359_999_999
_MAX_CONFIDENCE_PPM = 1_000_000
_MAX_OFFSET_MS = 86_400_000
_READ_CHUNK_BYTES = 64 * 1024
_OPERATION_TIMEOUT_SECONDS = 600.0
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_TIME_BASE = re.compile(r"([1-9][0-9]{0,11})/([1-9][0-9]{0,11})\Z")
_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1
_UINT64_MAX = (1 << 64) - 1


class SceneTranscriptPlanError(ValueError):
    """An input is outside the strict scene/transcript plan profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Expose the opt-in handler without reading data or external tools."""

    return {OP_SCENE_TRANSCRIPT_PLAN: _scene_transcript_plan_handler}


def _scene_transcript_plan_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Sequence[bytes]]:
    """Validate a user-edited plan and return one closed provenance report."""

    del context
    if not isinstance(parameters, Mapping) or parameters:
        raise SceneTranscriptPlanError("J151 n'accepte aucun paramètre libre.")
    readers = _exact_ports(inputs)
    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS

    raw_interval_report = _read_bounded(
        readers["interval_report"], _MAX_INTERVAL_REPORT_BYTES, deadline, "Le rapport J149",
    )
    raw_transcript = _read_bounded(
        readers["transcript"], _MAX_TRANSCRIPT_BYTES, deadline, "Le transcript",
    )
    raw_plan = _read_bounded(readers["plan"], _MAX_PLAN_BYTES, deadline, "Le plan source")
    if not raw_interval_report or not raw_transcript or not raw_plan:
        raise SceneTranscriptPlanError("Les rapports, le transcript et le plan doivent être non vides.")

    interval_report_sha256 = hashlib.sha256(raw_interval_report).hexdigest()
    transcript_sha256 = hashlib.sha256(raw_transcript).hexdigest()
    plan_sha256 = hashlib.sha256(raw_plan).hexdigest()
    interval_report = _decode_json_object(raw_interval_report, "Le rapport J149")
    transcript = _decode_json_object(raw_transcript, "Le transcript")
    plan = _decode_json_object(raw_plan, "Le plan source")

    catalog = _validate_interval_report(interval_report)
    transcript_duration_ms = _validate_transcript(transcript)
    plan_entries = _validate_plan(
        plan,
        source_sha256=catalog["source_sha256"],
        interval_report_sha256=interval_report_sha256,
        transcript_sha256=transcript_sha256,
        video_stream_index=catalog["video_stream_index"],
        time_base=catalog["time_base"],
        interval_by_candidate=catalog["interval_by_candidate"],
        transcript=transcript,
    )

    source_sha256 = _hash_video_input(readers["video"], deadline)
    if source_sha256 != catalog["source_sha256"]:
        raise SceneTranscriptPlanError("Le MP4 exact ne correspond pas au hash du catalogue J149.")
    _check_deadline(deadline)

    report = {
        "format": REPORT_FORMAT,
        "schema_version": "1.0.0",
        "source_sha256": source_sha256,
        "interval_report_sha256": interval_report_sha256,
        "transcript_sha256": transcript_sha256,
        "edit_plan_sha256": plan_sha256,
        "scene_report_sha256": catalog["scene_report_sha256"],
        "preview_report_sha256": catalog["preview_report_sha256"],
        "video_stream_index": catalog["video_stream_index"],
        "time_base": catalog["time_base"],
        "transcript_duration_ms": transcript_duration_ms,
        "entries": plan_entries,
    }
    try:
        serialized = json.dumps(
            report, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise SceneTranscriptPlanError("Le rapport J151 ne peut pas être encodé en JSON UTF-8 strict.") from exc
    if len(serialized) > _MAX_REPORT_BYTES:
        raise SceneTranscriptPlanError("Le rapport J151 dépasse 256 Kio.")
    _check_deadline(deadline)
    return {"report": (serialized,)}


def _exact_ports(inputs: Mapping[str, Sequence[AdapterInput]]) -> dict[str, AdapterInput]:
    required = {"video", "interval_report", "transcript", "plan"}
    if not isinstance(inputs, Mapping) or set(inputs) != required:
        raise SceneTranscriptPlanError("Les ports ne correspondent pas au contrat J151.")
    result: dict[str, AdapterInput] = {}
    for port_id in required:
        readers = inputs.get(port_id)
        if not isinstance(readers, Sequence) or isinstance(readers, (str, bytes)) or len(readers) != 1:
            raise SceneTranscriptPlanError(f"Le port {port_id!r} exige exactement une entrée.")
        reader = readers[0]
        if not callable(getattr(reader, "read", None)):
            raise SceneTranscriptPlanError(f"Le lecteur du port {port_id!r} est invalide.")
        result[port_id] = reader
    return result


def _read_bounded(reader: AdapterInput, maximum: int, deadline: float, label: str) -> bytes:
    data = bytearray()
    while True:
        _check_deadline(deadline)
        request = min(_READ_CHUNK_BYTES, maximum + 1 - len(data))
        if request <= 0:
            raise SceneTranscriptPlanError(f"{label} dépasse sa limite de taille.")
        try:
            block = reader.read(request)
        except Exception as exc:
            raise SceneTranscriptPlanError(f"La lecture de {label} a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > request:
            raise SceneTranscriptPlanError(f"Le lecteur de {label} a retourné un bloc invalide.")
        if not block:
            return bytes(data)
        if len(data) + len(block) > maximum:
            raise SceneTranscriptPlanError(f"{label} dépasse sa limite de taille.")
        data.extend(block)


def _hash_video_input(reader: AdapterInput, deadline: float) -> str:
    total = 0
    digest = hashlib.sha256()
    while True:
        _check_deadline(deadline)
        request = min(_READ_CHUNK_BYTES, _MAX_VIDEO_BYTES + 1 - total)
        if request <= 0:
            raise SceneTranscriptPlanError("Le MP4 dépasse 128 Mio.")
        try:
            block = reader.read(request)
        except Exception as exc:
            raise SceneTranscriptPlanError("La lecture en flux du MP4 a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > request:
            raise SceneTranscriptPlanError("Le lecteur MP4 a retourné un bloc invalide.")
        if not block:
            if total == 0:
                raise SceneTranscriptPlanError("Le MP4 source est vide.")
            return digest.hexdigest()
        if total + len(block) > _MAX_VIDEO_BYTES:
            raise SceneTranscriptPlanError("Le MP4 dépasse 128 Mio.")
        total += len(block)
        digest.update(block)


def _decode_json_object(raw: bytes, label: str) -> dict[str, Any]:
    try:
        text = raw.decode("utf-8", errors="strict")
        value = json.loads(
            text,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_nonfinite,
        )
    except (UnicodeDecodeError, json.JSONDecodeError, SceneTranscriptPlanError, RecursionError) as exc:
        raise SceneTranscriptPlanError(f"{label} doit être un objet JSON UTF-8 strict sans clé dupliquée.") from exc
    if not isinstance(value, dict):
        raise SceneTranscriptPlanError(f"{label} doit avoir un objet JSON à sa racine.")
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SceneTranscriptPlanError("Les objets JSON ne peuvent pas contenir de clés dupliquées.")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise SceneTranscriptPlanError(f"La constante JSON non finie {value!r} est interdite.")


def _fields(value: Mapping[str, Any], required: set[str], label: str) -> None:
    if set(value) != required:
        raise SceneTranscriptPlanError(f"Les champs de {label} ne correspondent pas au format fermé attendu.")


def _integer(value: Any, minimum: int, maximum: int, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise SceneTranscriptPlanError(f"{label} doit être un entier dans la plage déclarée.")
    return value


def _sha256(value: Any, label: str) -> str:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise SceneTranscriptPlanError(f"{label} doit être un SHA-256 hexadécimal minuscule.")
    return value


def _time_base(value: Any) -> str:
    if not isinstance(value, str) or len(value) > 32:
        raise SceneTranscriptPlanError("Le time_base doit être une chaîne rationnelle positive.")
    match = _TIME_BASE.fullmatch(value)
    if match is None:
        raise SceneTranscriptPlanError("Le time_base doit être une fraction positive canonique.")
    numerator, denominator = (int(part) for part in match.groups())
    if numerator > (1 << 63) - 1 or denominator > (1 << 63) - 1:
        raise SceneTranscriptPlanError("Le time_base dépasse la plage entière acceptée.")
    return value


def _validate_interval_report(report: Mapping[str, Any]) -> dict[str, Any]:
    _fields(
        report,
        {
            "schema_version", "source_sha256", "scene_report_sha256", "preview_report_sha256",
            "video_stream_index", "time_base", "stream_start_pts", "stream_duration_ts", "intervals",
        },
        "rapport d'intervalles J149",
    )
    if report["schema_version"] != "1.0.0":
        raise SceneTranscriptPlanError("Seul le rapport J149 version 1.0.0 est accepté.")
    source_sha256 = _sha256(report["source_sha256"], "Le hash source J149")
    scene_report_sha256 = _sha256(report["scene_report_sha256"], "Le hash du rapport J147")
    preview_report_sha256 = _sha256(report["preview_report_sha256"], "Le hash du rapport J148")
    video_stream_index = _integer(report["video_stream_index"], 0, 7, "L'index de flux vidéo")
    time_base = _time_base(report["time_base"])
    stream_start_pts = _integer(report["stream_start_pts"], _INT64_MIN, _INT64_MAX, "Le PTS initial du flux")
    stream_duration_ts = _integer(report["stream_duration_ts"], 1, _INT64_MAX, "La durée du flux en ticks")
    stream_end_pts = stream_start_pts + stream_duration_ts
    if stream_end_pts > _INT64_MAX:
        raise SceneTranscriptPlanError("La fin du flux J149 dépasse la plage PTS signée 64 bits.")
    intervals = report["intervals"]
    if not isinstance(intervals, list) or not 1 <= len(intervals) <= _MAX_SCENE_ENTRIES:
        raise SceneTranscriptPlanError("Le catalogue J149 doit contenir de 1 à 32 intervalles.")

    interval_by_candidate: dict[int, dict[str, Any]] = {}
    previous_candidate_index = -1
    previous_start_pts: int | None = None
    for interval in intervals:
        if not isinstance(interval, dict):
            raise SceneTranscriptPlanError("Chaque intervalle J149 doit être un objet.")
        _fields(
            interval,
            {
                "candidate_index", "start_pts", "end_pts_exclusive", "duration_pts", "preview_sha256",
                "width_px", "height_px",
            },
            "intervalle J149",
        )
        candidate_index = _integer(interval["candidate_index"], 0, 4095, "L'index de candidat J149")
        if candidate_index <= previous_candidate_index:
            raise SceneTranscriptPlanError("Les indexes du catalogue J149 doivent être strictement croissants.")
        start_pts = _integer(interval["start_pts"], _INT64_MIN, _INT64_MAX, "Le PTS de début J149")
        end_pts = _integer(interval["end_pts_exclusive"], _INT64_MIN, _INT64_MAX, "Le PTS de fin J149")
        duration_pts = _integer(interval["duration_pts"], 1, _UINT64_MAX, "La durée J149 en ticks")
        if end_pts <= start_pts or duration_pts != end_pts - start_pts:
            raise SceneTranscriptPlanError("La durée J149 doit égaler exactement end_pts_exclusive - start_pts.")
        if not stream_start_pts <= start_pts < end_pts <= stream_end_pts:
            raise SceneTranscriptPlanError("L'intervalle J149 sort des bornes mesurées du flux.")
        if previous_start_pts is not None and start_pts <= previous_start_pts:
            raise SceneTranscriptPlanError("Les PTS de début J149 doivent être strictement croissants.")
        preview_sha256 = _sha256(interval["preview_sha256"], "Le hash PNG J148")
        width_px = _integer(interval["width_px"], 1, 1920, "La largeur PNG J148")
        height_px = _integer(interval["height_px"], 1, 1920, "La hauteur PNG J148")
        interval_by_candidate[candidate_index] = {
            "candidate_index": candidate_index,
            "start_pts": start_pts,
            "end_pts_exclusive": end_pts,
            "duration_pts": duration_pts,
            "preview_sha256": preview_sha256,
            "width_px": width_px,
            "height_px": height_px,
        }
        previous_candidate_index = candidate_index
        previous_start_pts = start_pts

    return {
        "source_sha256": source_sha256,
        "scene_report_sha256": scene_report_sha256,
        "preview_report_sha256": preview_report_sha256,
        "video_stream_index": video_stream_index,
        "time_base": time_base,
        "interval_by_candidate": interval_by_candidate,
    }


def _validate_transcript(transcript: Mapping[str, Any]) -> int:
    _fields(transcript, {"schema_version", "duration_ms", "segments"}, "transcript")
    if transcript["schema_version"] != "1.0.0":
        raise SceneTranscriptPlanError("Seul le transcript owow-audio-transcript-v1 version 1.0.0 est accepté.")
    duration_ms = _integer(
        transcript["duration_ms"], 0, _MAX_TRANSCRIPT_DURATION_MS, "La durée du transcript",
    )
    segments = transcript["segments"]
    if not isinstance(segments, list) or len(segments) > _MAX_SEGMENTS:
        raise SceneTranscriptPlanError("Le transcript doit contenir au plus 4096 segments.")

    previous_segment_end = 0
    total_words = 0
    for segment_index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            raise SceneTranscriptPlanError("Chaque segment du transcript doit être un objet.")
        allowed = {"start_ms", "end_ms", "text", "words", "speaker_id", "confidence_ppm"}
        if not {"start_ms", "end_ms", "text"}.issubset(segment) or not set(segment).issubset(allowed):
            raise SceneTranscriptPlanError("Les champs du segment transcript sont incomplets ou inconnus.")
        start_ms = _integer(segment["start_ms"], 0, duration_ms, "Le début du segment")
        end_ms = _integer(segment["end_ms"], 0, duration_ms, "La fin du segment")
        _nonempty_text(segment["text"], "Le texte du segment")
        if start_ms >= end_ms or start_ms < previous_segment_end:
            raise SceneTranscriptPlanError("Les segments doivent être positifs, ordonnés et sans chevauchement.")
        previous_segment_end = end_ms
        if "speaker_id" in segment:
            _nonempty_text(segment["speaker_id"], "speaker_id")
        if "confidence_ppm" in segment:
            _integer(segment["confidence_ppm"], 0, _MAX_CONFIDENCE_PPM, "La confiance segmentaire")
        if "words" not in segment:
            continue
        words = segment["words"]
        if not isinstance(words, list) or len(words) > _MAX_WORDS:
            raise SceneTranscriptPlanError("Chaque tableau words doit contenir au plus 4096 éléments.")
        total_words += len(words)
        if total_words > _MAX_WORDS:
            raise SceneTranscriptPlanError("Le transcript dépasse 4096 mots annotés cumulés.")
        previous_word_end = start_ms
        for word_index, word in enumerate(words):
            if not isinstance(word, dict):
                raise SceneTranscriptPlanError("Chaque annotation de mot doit être un objet.")
            word_allowed = {"start_ms", "end_ms", "text", "confidence_ppm"}
            if not {"start_ms", "end_ms", "text"}.issubset(word) or not set(word).issubset(word_allowed):
                raise SceneTranscriptPlanError("Les champs d'une annotation de mot sont incomplets ou inconnus.")
            word_start_ms = _integer(word["start_ms"], start_ms, end_ms, "Le début du mot")
            word_end_ms = _integer(word["end_ms"], start_ms, end_ms, "La fin du mot")
            _nonempty_text(word["text"], "Le texte du mot")
            if word_start_ms >= word_end_ms or word_start_ms < previous_word_end:
                raise SceneTranscriptPlanError("Les mots doivent être positifs, ordonnés et contenus dans leur segment.")
            previous_word_end = word_end_ms
            if "confidence_ppm" in word:
                _integer(word["confidence_ppm"], 0, _MAX_CONFIDENCE_PPM, "La confiance du mot")
    return duration_ms


def _nonempty_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise SceneTranscriptPlanError(f"{label} doit être une chaîne non vide.")
    return value


def _validate_plan(
    plan: Mapping[str, Any],
    *,
    source_sha256: str,
    interval_report_sha256: str,
    transcript_sha256: str,
    video_stream_index: int,
    time_base: str,
    interval_by_candidate: Mapping[int, Mapping[str, Any]],
    transcript: Mapping[str, Any],
) -> list[dict[str, Any]]:
    _fields(
        plan,
        {
            "format", "schema_version", "source_sha256", "interval_report_sha256", "transcript_sha256",
            "video_stream_index", "time_base", "entries",
        },
        "plan source J151",
    )
    if plan["format"] != PLAN_FORMAT or plan["schema_version"] != "1.0.0":
        raise SceneTranscriptPlanError("Le plan doit être owow-scene-transcript-edit-plan-v1 version 1.0.0.")
    if _sha256(plan["source_sha256"], "Le hash source du plan") != source_sha256:
        raise SceneTranscriptPlanError("Le plan source ne correspond pas au MP4 référencé par J149.")
    if _sha256(plan["interval_report_sha256"], "Le hash J149 du plan") != interval_report_sha256:
        raise SceneTranscriptPlanError("Le plan source référence un autre rapport J149.")
    if _sha256(plan["transcript_sha256"], "Le hash transcript du plan") != transcript_sha256:
        raise SceneTranscriptPlanError("Le plan source référence un autre transcript.")
    if _integer(plan["video_stream_index"], 0, 7, "L'index flux du plan") != video_stream_index:
        raise SceneTranscriptPlanError("L'index de flux du plan ne correspond pas à J149.")
    if _time_base(plan["time_base"]) != time_base:
        raise SceneTranscriptPlanError("Le time_base du plan ne correspond pas à J149.")

    entries = plan["entries"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= _MAX_SCENE_ENTRIES:
        raise SceneTranscriptPlanError("Le plan doit contenir de 1 à 32 entrées explicites.")
    segments = transcript["segments"]
    time_base_match = _TIME_BASE.fullmatch(time_base)
    if time_base_match is None:
        raise SceneTranscriptPlanError("Le time_base J149 est invalide pour le placement exact.")
    time_base_num, time_base_den = (int(part) for part in time_base_match.groups())
    transcript_end_scaled = transcript["duration_ms"] * time_base_den
    result: list[dict[str, Any]] = []
    seen_candidate_indexes: set[int] = set()
    previous_timeline_start_ms = -1
    previous_timeline_end_scaled: int | None = None
    for entry in entries:
        if not isinstance(entry, dict):
            raise SceneTranscriptPlanError("Chaque entrée de plan doit être un objet.")
        _fields(
            entry,
            {
                "candidate_index", "segment_index", "word_index", "anchor_edge", "offset_ms",
                "timeline_start_ms",
            },
            "entrée du plan",
        )
        candidate_index = _integer(entry["candidate_index"], 0, 4095, "L'index candidat planifié")
        if candidate_index in seen_candidate_indexes:
            raise SceneTranscriptPlanError("Les indexes de scène du plan doivent être uniques.")
        interval = interval_by_candidate.get(candidate_index)
        if interval is None:
            raise SceneTranscriptPlanError("Un index du plan n'existe pas dans le catalogue J149.")
        segment_index = _integer(entry["segment_index"], 0, len(segments) - 1, "L'index de segment transcript")
        segment = segments[segment_index]
        word_index = entry["word_index"]
        if word_index is None:
            anchor = segment
        else:
            word_index = _integer(word_index, 0, len(segment.get("words", [])) - 1, "L'index de mot transcript")
            anchor = segment["words"][word_index]
        anchor_edge = entry["anchor_edge"]
        if not isinstance(anchor_edge, str) or anchor_edge not in {"start", "end"}:
            raise SceneTranscriptPlanError("anchor_edge doit être explicitement start ou end.")
        anchor_ms = anchor["start_ms"] if anchor_edge == "start" else anchor["end_ms"]
        offset_ms = _integer(entry["offset_ms"], -_MAX_OFFSET_MS, _MAX_OFFSET_MS, "L'offset éditable")
        timeline_start_ms = _integer(
            entry["timeline_start_ms"], 0, transcript["duration_ms"], "La position timeline éditable",
        )
        if timeline_start_ms != anchor_ms + offset_ms:
            raise SceneTranscriptPlanError("timeline_start_ms doit égaler exactement anchor_ms + offset_ms.")
        if timeline_start_ms <= previous_timeline_start_ms:
            raise SceneTranscriptPlanError("Les positions timeline doivent être strictement croissantes selon l'ordre du plan.")
        timeline_start_scaled = timeline_start_ms * time_base_den
        timeline_end_scaled = timeline_start_scaled + interval["duration_pts"] * time_base_num * 1000
        if timeline_end_scaled > transcript_end_scaled:
            raise SceneTranscriptPlanError("L'intervalle vidéo dépasse la durée du transcript sur la timeline.")
        if previous_timeline_end_scaled is not None and timeline_start_scaled < previous_timeline_end_scaled:
            raise SceneTranscriptPlanError("Les intervalles vidéo placés sur la timeline ne doivent pas se chevaucher.")

        result.append({
            "candidate_index": candidate_index,
            "start_pts": interval["start_pts"],
            "end_pts_exclusive": interval["end_pts_exclusive"],
            "duration_pts": interval["duration_pts"],
            "preview_sha256": interval["preview_sha256"],
            "width_px": interval["width_px"],
            "height_px": interval["height_px"],
            "segment_index": segment_index,
            "word_index": word_index,
            "anchor_edge": anchor_edge,
            "anchor_ms": anchor_ms,
            "offset_ms": offset_ms,
            "timeline_start_ms": timeline_start_ms,
        })
        seen_candidate_indexes.add(candidate_index)
        previous_timeline_start_ms = timeline_start_ms
        previous_timeline_end_scaled = timeline_end_scaled
    return result


def _check_deadline(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise SceneTranscriptPlanError("L'opération J151 a dépassé son délai global de 600 secondes.")
