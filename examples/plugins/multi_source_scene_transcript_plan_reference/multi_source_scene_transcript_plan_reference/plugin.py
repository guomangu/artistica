"""Strict local validation for a hash-bound multi-source scene timeline plan.

This optional adapter pairs independently supplied MP4 streams and J149
catalogs by exact content hashes, then validates explicit user placements
against a transcript. It never probes, decodes, transforms, or stages media.
Video timestamps remain exact per-source PTS/time_base pairs.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_MULTI_SOURCE_PLAN = "video.package.multi-source-scene-transcript-edit-plan"
PLAN_FORMAT = "owow-multi-source-scene-transcript-edit-plan-v1"
REPORT_FORMAT = "owow-multi-source-scene-transcript-edit-plan-report-v1"

_MIN_SOURCES = 2
_MAX_SOURCES = 8
_MIN_ENTRIES = 2
_MAX_ENTRIES = 256
_MAX_VIDEO_BYTES_PER_SOURCE = 128 * 1024 * 1024
_MAX_VIDEO_BYTES_TOTAL = 512 * 1024 * 1024
_MAX_INTERVAL_REPORT_BYTES = 256 * 1024
_MAX_INTERVAL_REPORT_BYTES_TOTAL = 2 * 1024 * 1024
_MAX_TRANSCRIPT_BYTES = 1 * 1024 * 1024
_MAX_PLAN_BYTES = 512 * 1024
_MAX_TOTAL_INPUT_BYTES = 540_540_928
_MAX_REPORT_BYTES = 1 * 1024 * 1024
_MAX_CATALOG_CANDIDATES = 32
_MAX_TRANSCRIPT_SEGMENTS = 4096
_MAX_TRANSCRIPT_WORDS = 4096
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


class MultiSourceScenePlanError(ValueError):
    """An input is outside the strict multi-source scene plan profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Expose the opt-in handler without reading data or external tools."""

    return {OP_MULTI_SOURCE_PLAN: _multi_source_plan_handler}


def _multi_source_plan_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Sequence[bytes]]:
    """Validate source/catalogue pairings and one manually ordered timeline."""

    del context
    if not isinstance(parameters, Mapping) or parameters:
        raise MultiSourceScenePlanError("J152 n'accepte aucun paramètre libre.")
    readers = _readers_by_port(inputs)
    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS

    raw_transcript = _read_bounded(
        readers["transcript"][0], _MAX_TRANSCRIPT_BYTES, deadline, "Le transcript",
    )
    raw_plan = _read_bounded(readers["plan"][0], _MAX_PLAN_BYTES, deadline, "Le plan source")
    if not raw_transcript or not raw_plan:
        raise MultiSourceScenePlanError("Le transcript et le plan source doivent être non vides.")
    transcript_sha256 = hashlib.sha256(raw_transcript).hexdigest()
    plan_sha256 = hashlib.sha256(raw_plan).hexdigest()
    transcript = _decode_json_object(raw_transcript, "Le transcript")
    plan = _decode_json_object(raw_plan, "Le plan source")
    transcript_duration_ms = _validate_transcript(transcript)

    raw_reports: list[tuple[str, dict[str, Any], bytes]] = []
    report_bytes_total = 0
    for report_index, reader in enumerate(readers["interval_reports"]):
        raw_report = _read_bounded(
            reader, _MAX_INTERVAL_REPORT_BYTES, deadline, f"Le rapport J149 {report_index}",
        )
        if not raw_report:
            raise MultiSourceScenePlanError("Un rapport J149 est vide.")
        report_bytes_total += len(raw_report)
        if report_bytes_total > _MAX_INTERVAL_REPORT_BYTES_TOTAL:
            raise MultiSourceScenePlanError("Les rapports J149 dépassent 2 Mio cumulés.")
        report_sha256 = hashlib.sha256(raw_report).hexdigest()
        report_value = _decode_json_object(raw_report, f"Le rapport J149 {report_index}")
        catalog = _validate_interval_report(report_value)
        raw_reports.append((report_sha256, catalog, raw_report))

    catalog_by_source: dict[str, dict[str, Any]] = {}
    catalog_hashes: set[str] = set()
    for report_sha256, catalog, _ in raw_reports:
        source_sha256 = catalog["source_sha256"]
        if source_sha256 in catalog_by_source:
            raise MultiSourceScenePlanError("Plusieurs catalogues J149 référencent le même hash MP4.")
        if report_sha256 in catalog_hashes:
            raise MultiSourceScenePlanError("Un catalogue J149 identique est fourni plusieurs fois.")
        catalog_hashes.add(report_sha256)
        catalog_by_source[source_sha256] = {
            "interval_report_sha256": report_sha256,
            **catalog,
        }

    plan_sources, plan_entries, report_sources = _validate_plan(
        plan,
        transcript=transcript,
        transcript_sha256=transcript_sha256,
        catalog_by_source=catalog_by_source,
    )

    other_inputs_bytes = len(raw_transcript) + len(raw_plan) + report_bytes_total
    if other_inputs_bytes > _MAX_TOTAL_INPUT_BYTES:
        raise MultiSourceScenePlanError("Les entrées JSON dépassent leur budget cumulé.")
    video_bytes_total = 0
    video_hashes: set[str] = set()
    for source_index, reader in enumerate(readers["videos"]):
        remaining_video_bytes = _MAX_VIDEO_BYTES_TOTAL - video_bytes_total
        remaining_input_bytes = _MAX_TOTAL_INPUT_BYTES - other_inputs_bytes - video_bytes_total
        maximum = min(
            _MAX_VIDEO_BYTES_PER_SOURCE,
            remaining_video_bytes,
            remaining_input_bytes,
        )
        if maximum < 1:
            raise MultiSourceScenePlanError("Les MP4 dépassent le budget cumulé de 512 Mio.")
        source_sha256, source_size = _hash_video_input(reader, maximum, deadline, source_index)
        video_bytes_total += source_size
        if source_sha256 in video_hashes:
            raise MultiSourceScenePlanError("Les MP4 identiques ne peuvent pas être associés sans ambiguïté.")
        video_hashes.add(source_sha256)
    if video_hashes != set(catalog_by_source):
        raise MultiSourceScenePlanError("Les MP4 et rapports J149 ne forment pas une bijection de hashes source.")
    if other_inputs_bytes + video_bytes_total > _MAX_TOTAL_INPUT_BYTES:
        raise MultiSourceScenePlanError("Les entrées dépassent le budget total de 540540928 octets.")
    if set(plan_sources) != video_hashes:
        raise MultiSourceScenePlanError("La liste sources du plan doit couvrir exactement les MP4 fournis.")
    _check_deadline(deadline)

    report = {
        "format": REPORT_FORMAT,
        "schema_version": "1.0.0",
        "transcript_sha256": transcript_sha256,
        "edit_plan_sha256": plan_sha256,
        "transcript_duration_ms": transcript_duration_ms,
        "sources": report_sources,
        "entries": plan_entries,
    }
    try:
        serialized = json.dumps(
            report, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
        raise MultiSourceScenePlanError("Le rapport J152 ne peut pas être encodé en JSON UTF-8 strict.") from exc
    if len(serialized) > _MAX_REPORT_BYTES:
        raise MultiSourceScenePlanError("Le rapport J152 dépasse 1 Mio.")
    _check_deadline(deadline)
    return {"report": (serialized,)}


def _readers_by_port(
    inputs: Mapping[str, Sequence[AdapterInput]],
) -> dict[str, tuple[AdapterInput, ...]]:
    required = {"videos", "interval_reports", "transcript", "plan"}
    if not isinstance(inputs, Mapping) or set(inputs) != required:
        raise MultiSourceScenePlanError("Les ports ne correspondent pas au contrat J152.")
    result: dict[str, tuple[AdapterInput, ...]] = {}
    for port_id in ("videos", "interval_reports"):
        readers = inputs.get(port_id)
        if (
            not isinstance(readers, Sequence)
            or isinstance(readers, (str, bytes))
            or not _MIN_SOURCES <= len(readers) <= _MAX_SOURCES
        ):
            raise MultiSourceScenePlanError(f"Le port {port_id!r} exige de 2 à 8 artefacts.")
        if any(not callable(getattr(reader, "read", None)) for reader in readers):
            raise MultiSourceScenePlanError(f"Le port {port_id!r} contient un lecteur invalide.")
        result[port_id] = tuple(readers)
    if len(result["videos"]) != len(result["interval_reports"]):
        raise MultiSourceScenePlanError("Chaque MP4 doit avoir exactement un rapport J149 correspondant.")
    for port_id in ("transcript", "plan"):
        readers = inputs.get(port_id)
        if (
            not isinstance(readers, Sequence)
            or isinstance(readers, (str, bytes))
            or len(readers) != 1
            or not callable(getattr(readers[0], "read", None))
        ):
            raise MultiSourceScenePlanError(f"Le port {port_id!r} exige exactement une entrée.")
        result[port_id] = (readers[0],)
    return result


def _read_bounded(reader: AdapterInput, maximum: int, deadline: float, label: str) -> bytes:
    data = bytearray()
    while True:
        _check_deadline(deadline)
        request = min(_READ_CHUNK_BYTES, maximum + 1 - len(data))
        if request <= 0:
            raise MultiSourceScenePlanError(f"{label} dépasse sa limite de taille.")
        try:
            block = reader.read(request)
        except Exception as exc:
            raise MultiSourceScenePlanError(f"La lecture de {label} a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > request:
            raise MultiSourceScenePlanError(f"Le lecteur de {label} a retourné un bloc invalide.")
        if not block:
            return bytes(data)
        if len(data) + len(block) > maximum:
            raise MultiSourceScenePlanError(f"{label} dépasse sa limite de taille.")
        data.extend(block)


def _hash_video_input(
    reader: AdapterInput,
    maximum: int,
    deadline: float,
    source_ordinal: int,
) -> tuple[str, int]:
    total = 0
    digest = hashlib.sha256()
    while True:
        _check_deadline(deadline)
        request = min(_READ_CHUNK_BYTES, maximum + 1 - total)
        if request <= 0:
            raise MultiSourceScenePlanError("Un MP4 dépasse sa limite individuelle ou le budget global.")
        try:
            block = reader.read(request)
        except Exception as exc:
            raise MultiSourceScenePlanError(f"La lecture du MP4 source {source_ordinal} a échoué.") from exc
        if not isinstance(block, bytes) or len(block) > request:
            raise MultiSourceScenePlanError("Un lecteur MP4 a retourné un bloc invalide.")
        if not block:
            if total == 0:
                raise MultiSourceScenePlanError("Un MP4 source est vide.")
            return digest.hexdigest(), total
        if total + len(block) > maximum:
            raise MultiSourceScenePlanError("Un MP4 dépasse sa limite individuelle ou le budget global.")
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
    except (UnicodeDecodeError, json.JSONDecodeError, MultiSourceScenePlanError, RecursionError) as exc:
        raise MultiSourceScenePlanError(f"{label} doit être un objet JSON UTF-8 strict sans clé dupliquée.") from exc
    if not isinstance(value, dict):
        raise MultiSourceScenePlanError(f"{label} doit avoir un objet JSON à sa racine.")
    return value


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MultiSourceScenePlanError("Les objets JSON ne peuvent pas contenir de clés dupliquées.")
        result[key] = value
    return result


def _reject_nonfinite(value: str) -> None:
    raise MultiSourceScenePlanError(f"La constante JSON non finie {value!r} est interdite.")


def _fields(value: Mapping[str, Any], required: set[str], label: str) -> None:
    if set(value) != required:
        raise MultiSourceScenePlanError(f"Les champs de {label} ne correspondent pas au format fermé attendu.")


def _integer(value: Any, minimum: int, maximum: int, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise MultiSourceScenePlanError(f"{label} doit être un entier dans la plage déclarée.")
    return value


def _sha256(value: Any, label: str) -> str:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise MultiSourceScenePlanError(f"{label} doit être un SHA-256 hexadécimal minuscule.")
    return value


def _time_base(value: Any) -> tuple[str, int, int]:
    if not isinstance(value, str) or len(value) > 25:
        raise MultiSourceScenePlanError("Le time_base doit être une chaîne rationnelle positive.")
    match = _TIME_BASE.fullmatch(value)
    if match is None:
        raise MultiSourceScenePlanError("Le time_base doit être une fraction positive canonique.")
    numerator, denominator = (int(part) for part in match.groups())
    return value, numerator, denominator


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
        raise MultiSourceScenePlanError("Seul le rapport J149 version 1.0.0 est accepté.")
    source_sha256 = _sha256(report["source_sha256"], "Le hash source J149")
    scene_report_sha256 = _sha256(report["scene_report_sha256"], "Le hash du rapport J147")
    preview_report_sha256 = _sha256(report["preview_report_sha256"], "Le hash du rapport J148")
    video_stream_index = _integer(report["video_stream_index"], 0, 7, "L'index de flux vidéo")
    time_base, time_base_num, time_base_den = _time_base(report["time_base"])
    stream_start_pts = _integer(report["stream_start_pts"], _INT64_MIN, _INT64_MAX, "Le PTS initial du flux")
    stream_duration_ts = _integer(report["stream_duration_ts"], 1, _INT64_MAX, "La durée du flux en ticks")
    stream_end_pts = stream_start_pts + stream_duration_ts
    if stream_end_pts > _INT64_MAX:
        raise MultiSourceScenePlanError("La fin du flux J149 dépasse la plage PTS signée 64 bits.")

    intervals = report["intervals"]
    if not isinstance(intervals, list) or not 1 <= len(intervals) <= _MAX_CATALOG_CANDIDATES:
        raise MultiSourceScenePlanError("Chaque catalogue J149 doit contenir de 1 à 32 intervalles.")
    interval_by_candidate: dict[int, dict[str, Any]] = {}
    previous_candidate_index = -1
    previous_start_pts: int | None = None
    for interval in intervals:
        if not isinstance(interval, dict):
            raise MultiSourceScenePlanError("Chaque intervalle J149 doit être un objet.")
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
            raise MultiSourceScenePlanError("Les indexes du catalogue J149 doivent être strictement croissants.")
        start_pts = _integer(interval["start_pts"], _INT64_MIN, _INT64_MAX, "Le PTS de début J149")
        end_pts = _integer(interval["end_pts_exclusive"], _INT64_MIN, _INT64_MAX, "Le PTS de fin J149")
        duration_pts = _integer(interval["duration_pts"], 1, _UINT64_MAX, "La durée J149 en ticks")
        if end_pts <= start_pts or duration_pts != end_pts - start_pts:
            raise MultiSourceScenePlanError("La durée J149 doit égaler exactement end_pts_exclusive - start_pts.")
        if not stream_start_pts <= start_pts < end_pts <= stream_end_pts:
            raise MultiSourceScenePlanError("L'intervalle J149 sort des bornes mesurées du flux.")
        if previous_start_pts is not None and start_pts <= previous_start_pts:
            raise MultiSourceScenePlanError("Les PTS de début J149 doivent être strictement croissants.")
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
        "time_base_num": time_base_num,
        "time_base_den": time_base_den,
        "stream_start_pts": stream_start_pts,
        "stream_duration_ts": stream_duration_ts,
        "interval_by_candidate": interval_by_candidate,
    }


def _validate_transcript(transcript: Mapping[str, Any]) -> int:
    _fields(transcript, {"schema_version", "duration_ms", "segments"}, "transcript")
    if transcript["schema_version"] != "1.0.0":
        raise MultiSourceScenePlanError("Seul le transcript owow-audio-transcript-v1 version 1.0.0 est accepté.")
    duration_ms = _integer(
        transcript["duration_ms"], 0, _MAX_TRANSCRIPT_DURATION_MS, "La durée du transcript",
    )
    segments = transcript["segments"]
    if not isinstance(segments, list) or len(segments) > _MAX_TRANSCRIPT_SEGMENTS:
        raise MultiSourceScenePlanError("Le transcript doit contenir au plus 4096 segments.")

    previous_segment_end = 0
    total_words = 0
    for segment in segments:
        if not isinstance(segment, dict):
            raise MultiSourceScenePlanError("Chaque segment du transcript doit être un objet.")
        allowed = {"start_ms", "end_ms", "text", "words", "speaker_id", "confidence_ppm"}
        if not {"start_ms", "end_ms", "text"}.issubset(segment) or not set(segment).issubset(allowed):
            raise MultiSourceScenePlanError("Les champs du segment transcript sont incomplets ou inconnus.")
        start_ms = _integer(segment["start_ms"], 0, duration_ms, "Le début du segment")
        end_ms = _integer(segment["end_ms"], 0, duration_ms, "La fin du segment")
        _nonempty_text(segment["text"], "Le texte du segment")
        if start_ms >= end_ms or start_ms < previous_segment_end:
            raise MultiSourceScenePlanError("Les segments doivent être positifs, ordonnés et sans chevauchement.")
        previous_segment_end = end_ms
        if "speaker_id" in segment:
            _nonempty_text(segment["speaker_id"], "speaker_id")
        if "confidence_ppm" in segment:
            _integer(segment["confidence_ppm"], 0, _MAX_CONFIDENCE_PPM, "La confiance segmentaire")
        if "words" not in segment:
            continue
        words = segment["words"]
        if not isinstance(words, list) or len(words) > _MAX_TRANSCRIPT_WORDS:
            raise MultiSourceScenePlanError("Chaque tableau words doit contenir au plus 4096 éléments.")
        total_words += len(words)
        if total_words > _MAX_TRANSCRIPT_WORDS:
            raise MultiSourceScenePlanError("Le transcript dépasse 4096 mots annotés cumulés.")
        previous_word_end = start_ms
        for word in words:
            if not isinstance(word, dict):
                raise MultiSourceScenePlanError("Chaque annotation de mot doit être un objet.")
            word_allowed = {"start_ms", "end_ms", "text", "confidence_ppm"}
            if not {"start_ms", "end_ms", "text"}.issubset(word) or not set(word).issubset(word_allowed):
                raise MultiSourceScenePlanError("Les champs d'une annotation de mot sont incomplets ou inconnus.")
            word_start_ms = _integer(word["start_ms"], start_ms, end_ms, "Le début du mot")
            word_end_ms = _integer(word["end_ms"], start_ms, end_ms, "La fin du mot")
            _nonempty_text(word["text"], "Le texte du mot")
            if word_start_ms >= word_end_ms or word_start_ms < previous_word_end:
                raise MultiSourceScenePlanError("Les mots doivent être positifs, ordonnés et contenus dans leur segment.")
            previous_word_end = word_end_ms
            if "confidence_ppm" in word:
                _integer(word["confidence_ppm"], 0, _MAX_CONFIDENCE_PPM, "La confiance du mot")
    return duration_ms


def _nonempty_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise MultiSourceScenePlanError(f"{label} doit être une chaîne non vide.")
    return value


def _validate_plan(
    plan: Mapping[str, Any],
    *,
    transcript: Mapping[str, Any],
    transcript_sha256: str,
    catalog_by_source: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    _fields(
        plan,
        {"format", "schema_version", "transcript_sha256", "sources", "entries"},
        "plan source J152",
    )
    if plan["format"] != PLAN_FORMAT or plan["schema_version"] != "1.0.0":
        raise MultiSourceScenePlanError("Le plan doit être owow-multi-source-scene-transcript-edit-plan-v1 version 1.0.0.")
    if _sha256(plan["transcript_sha256"], "Le hash transcript du plan") != transcript_sha256:
        raise MultiSourceScenePlanError("Le plan source ne correspond pas au transcript exact.")

    source_rows = plan["sources"]
    if not isinstance(source_rows, list) or not _MIN_SOURCES <= len(source_rows) <= _MAX_SOURCES:
        raise MultiSourceScenePlanError("Le plan doit déclarer de 2 à 8 sources explicites.")
    if len(source_rows) != len(catalog_by_source):
        raise MultiSourceScenePlanError("Le plan doit déclarer exactement chaque paire MP4/J149 fournie.")
    source_records: dict[str, dict[str, Any]] = {}
    plan_source_by_index: dict[int, dict[str, Any]] = {}
    report_sources: list[dict[str, Any]] = []
    for expected_index, row in enumerate(source_rows):
        if not isinstance(row, dict):
            raise MultiSourceScenePlanError("Chaque source de plan doit être un objet.")
        _fields(
            row,
            {"source_index", "source_sha256", "interval_report_sha256", "video_stream_index", "time_base"},
            "source du plan",
        )
        source_index = _integer(row["source_index"], 0, _MAX_SOURCES - 1, "L'index de source")
        if source_index != expected_index:
            raise MultiSourceScenePlanError("Les source_index doivent suivre explicitement la position dans sources.")
        source_sha256 = _sha256(row["source_sha256"], "Le hash MP4 du plan")
        if source_sha256 in source_records:
            raise MultiSourceScenePlanError("Les sources du plan doivent avoir des hashes MP4 distincts.")
        catalog = catalog_by_source.get(source_sha256)
        if catalog is None:
            raise MultiSourceScenePlanError("La source du plan ne correspond à aucun MP4/J149 fourni.")
        interval_report_sha256 = _sha256(row["interval_report_sha256"], "Le hash J149 du plan")
        if interval_report_sha256 != catalog["interval_report_sha256"]:
            raise MultiSourceScenePlanError("Le plan source lie un autre rapport J149 pour cette vidéo.")
        video_stream_index = _integer(row["video_stream_index"], 0, 7, "L'index de flux du plan")
        if video_stream_index != catalog["video_stream_index"]:
            raise MultiSourceScenePlanError("L'index de flux du plan ne correspond pas à son rapport J149.")
        time_base, _, _ = _time_base(row["time_base"])
        if time_base != catalog["time_base"]:
            raise MultiSourceScenePlanError("Le time_base du plan ne correspond pas à son rapport J149.")
        source_record = {
            "source_index": source_index,
            "source_sha256": source_sha256,
            "interval_report_sha256": interval_report_sha256,
            "video_stream_index": video_stream_index,
            "time_base": time_base,
            "scene_report_sha256": catalog["scene_report_sha256"],
            "preview_report_sha256": catalog["preview_report_sha256"],
            "stream_start_pts": catalog["stream_start_pts"],
            "stream_duration_ts": catalog["stream_duration_ts"],
        }
        source_records[source_sha256] = {"source": source_record, "catalog": catalog}
        plan_source_by_index[source_index] = source_records[source_sha256]
        report_sources.append(source_record)
    if set(source_records) != set(catalog_by_source):
        raise MultiSourceScenePlanError("Les sources du plan doivent couvrir exactement les catalogues J149 fournis.")

    entries = plan["entries"]
    if not isinstance(entries, list) or not _MIN_ENTRIES <= len(entries) <= _MAX_ENTRIES:
        raise MultiSourceScenePlanError("Le plan doit contenir de 2 à 256 entrées de scène.")
    segments = transcript["segments"]
    duration_ms = transcript["duration_ms"]
    result: list[dict[str, Any]] = []
    used_source_indexes: set[int] = set()
    previous_timeline_start_ms = -1
    previous_end_scaled: int | None = None
    previous_time_base_den: int | None = None
    for entry in entries:
        if not isinstance(entry, dict):
            raise MultiSourceScenePlanError("Chaque entrée de plan doit être un objet.")
        _fields(
            entry,
            {
                "source_index", "candidate_index", "segment_index", "word_index", "anchor_edge",
                "offset_ms", "timeline_start_ms",
            },
            "entrée du plan",
        )
        source_index = _integer(entry["source_index"], 0, len(source_rows) - 1, "L'index de source d'entrée")
        source_record = plan_source_by_index[source_index]
        catalog = source_record["catalog"]
        candidate_index = _integer(entry["candidate_index"], 0, 4095, "L'index candidat")
        interval = catalog["interval_by_candidate"].get(candidate_index)
        if interval is None:
            raise MultiSourceScenePlanError("Un candidat n'existe pas dans le catalogue J149 de cette source.")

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
            raise MultiSourceScenePlanError("anchor_edge doit être explicitement start ou end.")
        anchor_ms = anchor["start_ms"] if anchor_edge == "start" else anchor["end_ms"]
        offset_ms = _integer(entry["offset_ms"], -_MAX_OFFSET_MS, _MAX_OFFSET_MS, "L'offset éditable")
        timeline_start_ms = _integer(entry["timeline_start_ms"], 0, duration_ms, "La position timeline éditable")
        if timeline_start_ms != anchor_ms + offset_ms:
            raise MultiSourceScenePlanError("timeline_start_ms doit égaler exactement anchor_ms + offset_ms.")
        if timeline_start_ms <= previous_timeline_start_ms:
            raise MultiSourceScenePlanError("Les positions timeline doivent être strictement croissantes.")

        time_base_num = catalog["time_base_num"]
        time_base_den = catalog["time_base_den"]
        start_scaled = timeline_start_ms * time_base_den
        end_scaled = start_scaled + interval["duration_pts"] * time_base_num * 1000
        if end_scaled > duration_ms * time_base_den:
            raise MultiSourceScenePlanError("L'intervalle vidéo dépasse la durée du transcript.")
        if (
            previous_end_scaled is not None
            and previous_time_base_den is not None
            and timeline_start_ms * previous_time_base_den < previous_end_scaled
        ):
            raise MultiSourceScenePlanError("Les intervalles vidéo placés sur le track unique se chevauchent.")

        result.append({
            "source_index": source_index,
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
        used_source_indexes.add(source_index)
        previous_timeline_start_ms = timeline_start_ms
        previous_end_scaled = end_scaled
        previous_time_base_den = time_base_den

    if len(used_source_indexes) < _MIN_SOURCES:
        raise MultiSourceScenePlanError("Le montage doit utiliser au moins deux sources distinctes.")
    return source_records, result, report_sources


def _check_deadline(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise MultiSourceScenePlanError("L'opération J152 a dépassé son délai global coopératif de 600 secondes.")
