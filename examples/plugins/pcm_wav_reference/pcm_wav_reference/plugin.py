"""Bounded, deterministic PCM16 WAV adapter using only Python's stdlib.

The score operation makes simple integer-phase square-wave cues, while the
other operations extract and repackage uncompressed PCM samples without
changing their bytes. No playback device, codec, or semantic audio analysis is
used.
"""

from __future__ import annotations

import io
import json
import struct
import sys
import wave
from array import array
from collections.abc import Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SCORE_TO_WAV = "audio.synthesize.score-json-to-pcm16-wav"
OP_WAV_TO_SAMPLES = "audio.analyze.pcm16-wav-to-samples"
OP_SAMPLES_TO_WAV = "audio.synthesize.pcm16-samples-to-canonical-wav"

_SCHEMA_VERSION = "1.0.0"
_PCM_PROFILE = "owow.pcm16-wav.v1"
_SAMPLE_FORMAT = "pcm-s16le"

_MIN_SAMPLE_RATE = 8_000
_MAX_SAMPLE_RATE = 48_000
_MAX_DURATION_MS = 30_000
_MAX_CHANNELS = 2
_MIN_CHANNELS = 1
_SAMPLE_WIDTH_BYTES = 2
_MAX_EVENTS = 64
_MIN_FREQUENCY_HZ = 20
_MAX_FREQUENCY_HZ = 4_000
_MAX_AMPLITUDE = 12_000

_MAX_SCORE_BYTES = 1 * 1024 * 1024
_MAX_METADATA_BYTES = 16 * 1024
_MAX_PCM_BYTES = 5_760_000
_MAX_WAV_BYTES = 8 * 1024 * 1024
_MAX_EVENT_SAMPLE_VALUES = 2_880_000
_READ_CHUNK_BYTES = 64 * 1024

_RIFF_HEADER_BYTES = 12
_CHUNK_HEADER_BYTES = 8
_WAV_FORMAT_PCM = 1
_WAV_FMT_BYTES = 16
_WAV_BITS_PER_SAMPLE = 16


class PcmWavAdapterError(ValueError):
    """The input or work is outside the declared PCM16 WAV profile."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the operation mapping without inspecting any artifact."""

    return {
        OP_SCORE_TO_WAV: _score_to_wav_handler,
        OP_WAV_TO_SAMPLES: _wav_to_samples_handler,
        OP_SAMPLES_TO_WAV: _samples_to_wav_handler,
    }


def _read_bounded(reader: AdapterInput, maximum: int, label: str) -> bytes:
    data = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, maximum + 1 - len(data))
        if request <= 0:
            raise PcmWavAdapterError(f"{label} dépasse la limite déclarée.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise PcmWavAdapterError(f"Impossible de lire {label}.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise PcmWavAdapterError("Le lecteur a retourné un bloc invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > maximum:
            raise PcmWavAdapterError(f"{label} dépasse la limite déclarée.")
        data.extend(chunk)


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise PcmWavAdapterError("Les ports d'entrée ne correspondent pas au contrat.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise PcmWavAdapterError(f"Le port {port_id} exige exactement un artefact.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise PcmWavAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _reader_by_port(
    inputs: Mapping[str, Sequence[AdapterInput]], required_ports: set[str]
) -> dict[str, AdapterInput]:
    if not isinstance(inputs, Mapping) or set(inputs) != required_ports:
        raise PcmWavAdapterError("Les ports d'entrée ne correspondent pas au contrat.")
    result: dict[str, AdapterInput] = {}
    for port_id in sorted(required_ports):
        readers = inputs[port_id]
        if not isinstance(readers, Sequence) or len(readers) != 1:
            raise PcmWavAdapterError(f"Le port {port_id} exige exactement un artefact.")
        reader = readers[0]
        if not callable(getattr(reader, "read", None)):
            raise PcmWavAdapterError("Le lecteur d'entrée est invalide.")
        result[port_id] = reader
    return result


def _reject_json_constant(_value: str) -> None:
    raise PcmWavAdapterError("Les constantes JSON non finies sont refusées.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise PcmWavAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _decode_json(raw: bytes, label: str) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )
    except PcmWavAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise PcmWavAdapterError(f"{label} n'est pas un document JSON UTF-8 pris en charge.") from exc


def _encode_json(value: Any, maximum: int, label: str) -> bytes:
    try:
        raw = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise PcmWavAdapterError(f"Impossible de sérialiser {label}.") from exc
    if len(raw) > maximum:
        raise PcmWavAdapterError(f"{label} dépasse la limite déclarée.")
    return raw


def _require_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise PcmWavAdapterError(f"{label} doit être un objet JSON.")
    return value


def _require_keys(value: Any, label: str, keys: set[str]) -> dict[str, Any]:
    result = _require_object(value, label)
    if set(result) != keys:
        raise PcmWavAdapterError(f"{label} contient des champs absents ou hors profil.")
    return result


def _require_array(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise PcmWavAdapterError(f"{label} doit être un tableau JSON.")
    return value


def _require_int(value: Any, label: str, minimum: int, maximum: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise PcmWavAdapterError(f"{label} doit être un entier dans les limites déclarées.")
    return value


def _validate_rate_channels(sample_rate: Any, channels: Any) -> tuple[int, int]:
    rate = _require_int(sample_rate, "sample_rate", _MIN_SAMPLE_RATE, _MAX_SAMPLE_RATE)
    channel_count = _require_int(channels, "channels", _MIN_CHANNELS, _MAX_CHANNELS)
    return rate, channel_count


def _ms_to_frames(milliseconds: int, sample_rate: int) -> int:
    """Convert integer milliseconds to frames with deterministic half-up rounding."""

    return (milliseconds * sample_rate + 500) // 1_000


def _empty_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise PcmWavAdapterError("Cette opération n'accepte aucun paramètre libre.")


def _score_to_pcm(score: Any) -> tuple[bytes, int, int, int]:
    spec = _require_keys(
        score,
        "La partition JSON",
        {"schema_version", "sample_rate", "channels", "duration_ms", "events"},
    )
    if spec["schema_version"] != _SCHEMA_VERSION:
        raise PcmWavAdapterError("La version de partition JSON n'est pas prise en charge.")
    sample_rate, channels = _validate_rate_channels(spec["sample_rate"], spec["channels"])
    duration_ms = _require_int(spec["duration_ms"], "duration_ms", 1, _MAX_DURATION_MS)
    frame_count = _ms_to_frames(duration_ms, sample_rate)
    if not 1 <= frame_count <= sample_rate * (_MAX_DURATION_MS // 1_000):
        raise PcmWavAdapterError("La durée convertie en échantillons est hors profil.")
    sample_value_count = frame_count * channels
    if sample_value_count * _SAMPLE_WIDTH_BYTES > _MAX_PCM_BYTES:
        raise PcmWavAdapterError("Les échantillons PCM dépassent 5 760 000 octets.")

    events = _require_array(spec["events"], "events")
    if not 1 <= len(events) <= _MAX_EVENTS:
        raise PcmWavAdapterError("La partition doit contenir de 1 à 64 événements.")

    parsed_events: list[tuple[int, int, int, int]] = []
    total_event_sample_values = 0
    maximum_frequency = min(_MAX_FREQUENCY_HZ, sample_rate // 2)
    for position, event_value in enumerate(events):
        event = _require_keys(
            event_value,
            f"events[{position}]",
            {"start_ms", "duration_ms", "frequency_hz", "amplitude"},
        )
        start_ms = _require_int(event["start_ms"], "start_ms", 0, _MAX_DURATION_MS)
        event_duration_ms = _require_int(event["duration_ms"], "duration_ms", 1, _MAX_DURATION_MS)
        frequency = _require_int(
            event["frequency_hz"], "frequency_hz", _MIN_FREQUENCY_HZ, maximum_frequency
        )
        amplitude = _require_int(event["amplitude"], "amplitude", 1, _MAX_AMPLITUDE)
        start_frame = _ms_to_frames(start_ms, sample_rate)
        event_frames = _ms_to_frames(event_duration_ms, sample_rate)
        if event_frames < 1 or start_frame + event_frames > frame_count:
            raise PcmWavAdapterError("Un événement dépasse la durée de la partition.")
        total_event_sample_values += event_frames * channels
        if total_event_sample_values > _MAX_EVENT_SAMPLE_VALUES:
            raise PcmWavAdapterError("Le travail des événements dépasse 2 880 000 valeurs PCM.")
        parsed_events.append((start_frame, event_frames, frequency, amplitude))

    accumulator = array("i", [0])
    if accumulator.itemsize < 4:
        raise PcmWavAdapterError("La plateforme ne fournit pas un accumulateur entier 32 bits sûr.")
    accumulator *= sample_value_count
    for start_frame, event_frames, frequency, amplitude in parsed_events:
        for offset in range(event_frames):
            phase = (offset * frequency) % sample_rate
            sample = amplitude if 2 * phase < sample_rate else -amplitude
            base = (start_frame + offset) * channels
            for channel in range(channels):
                accumulator[base + channel] += sample

    pcm_array = array(
        "h",
        (max(-32_768, min(32_767, sample)) for sample in accumulator),
    )
    if pcm_array.itemsize != _SAMPLE_WIDTH_BYTES:
        raise PcmWavAdapterError("La plateforme ne fournit pas un échantillon entier de 16 bits.")
    if sys.byteorder != "little":
        pcm_array.byteswap()
    pcm = pcm_array.tobytes()
    if len(pcm) != sample_value_count * _SAMPLE_WIDTH_BYTES or len(pcm) > _MAX_PCM_BYTES:
        raise PcmWavAdapterError("La taille du PCM généré ne correspond pas au profil.")
    return pcm, sample_rate, channels, frame_count


def _write_canonical_wave(pcm: bytes, sample_rate: int, channels: int) -> bytes:
    block_align = channels * _SAMPLE_WIDTH_BYTES
    if not pcm or len(pcm) % block_align or len(pcm) > _MAX_PCM_BYTES:
        raise PcmWavAdapterError("La longueur des échantillons PCM est invalide.")
    frame_count = len(pcm) // block_align
    if frame_count > sample_rate * (_MAX_DURATION_MS // 1_000):
        raise PcmWavAdapterError("La durée PCM dépasse 30 secondes.")
    output = io.BytesIO()
    try:
        with wave.open(output, "wb") as writer:
            writer.setparams(
                (
                    channels,
                    _SAMPLE_WIDTH_BYTES,
                    sample_rate,
                    frame_count,
                    "NONE",
                    "not compressed",
                )
            )
            writer.writeframes(pcm)
        wav_bytes = output.getvalue()
    except (wave.Error, OSError, OverflowError, struct.error, ValueError) as exc:
        raise PcmWavAdapterError("Impossible de construire le WAV PCM canonique.") from exc
    finally:
        output.close()
    if len(wav_bytes) > _MAX_WAV_BYTES or len(wav_bytes) != 44 + len(pcm):
        raise PcmWavAdapterError("Le WAV canonique dépasse la limite ou la structure déclarée.")
    return wav_bytes


def _parse_strict_wave(raw: bytes) -> tuple[bytes, int, int, int]:
    if not 44 <= len(raw) <= _MAX_WAV_BYTES:
        raise PcmWavAdapterError("Le fichier WAV est vide ou dépasse 8 Mio.")
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise PcmWavAdapterError("Seul un conteneur RIFF/WAVE little-endian est pris en charge.")
    declared_riff_size = struct.unpack_from("<I", raw, 4)[0]
    if declared_riff_size != len(raw) - 8:
        raise PcmWavAdapterError("La taille RIFF déclarée ne correspond pas au fichier.")

    offset = _RIFF_HEADER_BYTES
    chunks: list[tuple[bytes, bytes]] = []
    while offset < len(raw):
        if offset + _CHUNK_HEADER_BYTES > len(raw):
            raise PcmWavAdapterError("L'en-tête d'un chunk WAV est tronqué.")
        chunk_id = raw[offset : offset + 4]
        chunk_size = struct.unpack_from("<I", raw, offset + 4)[0]
        chunk_start = offset + _CHUNK_HEADER_BYTES
        chunk_end = chunk_start + chunk_size
        if chunk_end > len(raw):
            raise PcmWavAdapterError("Un chunk WAV dépasse la taille RIFF.")
        if chunk_size % 2:
            raise PcmWavAdapterError("Les chunks impairs avec octet de padding sont hors profil.")
        if chunk_id not in {b"fmt ", b"data"}:
            raise PcmWavAdapterError("Seuls les chunks fmt et data sont acceptés.")
        if any(existing_id == chunk_id for existing_id, _ in chunks):
            raise PcmWavAdapterError("Les chunks fmt et data doivent être uniques.")
        chunks.append((chunk_id, raw[chunk_start:chunk_end]))
        offset = chunk_end
    if offset != len(raw) or [chunk_id for chunk_id, _ in chunks] != [b"fmt ", b"data"]:
        raise PcmWavAdapterError("Le profil exige uniquement fmt puis data, sans octets finaux.")

    format_chunk = chunks[0][1]
    if len(format_chunk) != _WAV_FMT_BYTES:
        raise PcmWavAdapterError("Le chunk fmt doit faire exactement 16 octets; extensible est refusé.")
    format_tag, channels, sample_rate, byte_rate, block_align, bits_per_sample = struct.unpack(
        "<HHIIHH", format_chunk
    )
    if format_tag != _WAV_FORMAT_PCM:
        raise PcmWavAdapterError("Seul WAVE_FORMAT_PCM entier non compressé est pris en charge.")
    sample_rate, channels = _validate_rate_channels(sample_rate, channels)
    expected_block_align = channels * _SAMPLE_WIDTH_BYTES
    if bits_per_sample != _WAV_BITS_PER_SAMPLE:
        raise PcmWavAdapterError("Seul le PCM signé 16 bits est pris en charge.")
    if block_align != expected_block_align or byte_rate != sample_rate * expected_block_align:
        raise PcmWavAdapterError("Les champs byte_rate ou block_align sont incohérents.")

    pcm = chunks[1][1]
    if not pcm or len(pcm) > _MAX_PCM_BYTES or len(pcm) % expected_block_align:
        raise PcmWavAdapterError("La longueur des données PCM est vide, hors budget ou non alignée.")
    frame_count = len(pcm) // expected_block_align
    if frame_count > sample_rate * (_MAX_DURATION_MS // 1_000):
        raise PcmWavAdapterError("La durée WAV dépasse 30 secondes.")
    return pcm, sample_rate, channels, frame_count


def _metadata(sample_rate: int, channels: int, frame_count: int, pcm_byte_length: int) -> dict[str, Any]:
    return {
        "schema_version": _SCHEMA_VERSION,
        "profile": _PCM_PROFILE,
        "sample_format": _SAMPLE_FORMAT,
        "sample_rate": sample_rate,
        "channels": channels,
        "sample_width_bytes": _SAMPLE_WIDTH_BYTES,
        "frame_count": frame_count,
        "pcm_byte_length": pcm_byte_length,
    }


def _metadata_fields(value: Any) -> tuple[int, int, int, int]:
    item = _require_keys(
        value,
        "Les métadonnées PCM",
        {
            "schema_version",
            "profile",
            "sample_format",
            "sample_rate",
            "channels",
            "sample_width_bytes",
            "frame_count",
            "pcm_byte_length",
        },
    )
    if item["schema_version"] != _SCHEMA_VERSION or item["profile"] != _PCM_PROFILE:
        raise PcmWavAdapterError("Le profil ou la version des métadonnées PCM n'est pas pris en charge.")
    if item["sample_format"] != _SAMPLE_FORMAT:
        raise PcmWavAdapterError("Seul le format pcm-s16le est pris en charge.")
    sample_rate, channels = _validate_rate_channels(item["sample_rate"], item["channels"])
    sample_width = _require_int(
        item["sample_width_bytes"], "sample_width_bytes", _SAMPLE_WIDTH_BYTES, _SAMPLE_WIDTH_BYTES
    )
    frame_count = _require_int(item["frame_count"], "frame_count", 1, sample_rate * 30)
    pcm_byte_length = _require_int(item["pcm_byte_length"], "pcm_byte_length", 1, _MAX_PCM_BYTES)
    if sample_width != _SAMPLE_WIDTH_BYTES or pcm_byte_length != frame_count * channels * sample_width:
        raise PcmWavAdapterError("La longueur PCM ne correspond pas aux métadonnées d'images.")
    return sample_rate, channels, frame_count, pcm_byte_length


def _score_to_wav_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, tuple[bytes, ...]]:
    del context
    _empty_parameters(parameters)
    score_reader = _one_reader(inputs, "score")
    score_raw = _read_bounded(score_reader, _MAX_SCORE_BYTES, "La partition JSON")
    score = _decode_json(score_raw, "La partition JSON")
    pcm, sample_rate, channels, _frame_count = _score_to_pcm(score)
    wav_bytes = _write_canonical_wave(pcm, sample_rate, channels)
    return {"wav": (wav_bytes,)}


def _wav_to_samples_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, tuple[bytes, ...]]:
    del context
    _empty_parameters(parameters)
    wav_reader = _one_reader(inputs, "wav")
    wav_raw = _read_bounded(wav_reader, _MAX_WAV_BYTES, "Le fichier WAV")
    pcm, sample_rate, channels, frame_count = _parse_strict_wave(wav_raw)
    metadata_bytes = _encode_json(
        _metadata(sample_rate, channels, frame_count, len(pcm)),
        _MAX_METADATA_BYTES,
        "Les métadonnées PCM",
    )
    return {"samples": (pcm,), "metadata": (metadata_bytes,)}


def _samples_to_wav_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, tuple[bytes, ...]]:
    del context
    _empty_parameters(parameters)
    readers = _reader_by_port(inputs, {"samples", "metadata"})
    pcm = _read_bounded(readers["samples"], _MAX_PCM_BYTES, "Les échantillons PCM")
    metadata_bytes = _read_bounded(readers["metadata"], _MAX_METADATA_BYTES, "Les métadonnées PCM")
    metadata = _decode_json(metadata_bytes, "Les métadonnées PCM")
    sample_rate, channels, frame_count, expected_bytes = _metadata_fields(metadata)
    if len(pcm) != expected_bytes or len(pcm) != frame_count * channels * _SAMPLE_WIDTH_BYTES:
        raise PcmWavAdapterError("La taille des échantillons ne correspond pas aux métadonnées.")
    wav_bytes = _write_canonical_wave(pcm, sample_rate, channels)
    return {"wav": (wav_bytes,)}
