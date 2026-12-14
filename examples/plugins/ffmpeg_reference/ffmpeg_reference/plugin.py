"""Bounded, opt-in FFmpeg adapter using only preinstalled system binaries.

This module deliberately performs no explicit binary lookup, subprocess launch,
network access, or artifact I/O at import time. Runtime work starts only when a
registered handler is invoked after the OWOW plugin activation consent gate.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shutil
import signal
import stat
import struct
import subprocess
import tempfile
import threading
import time
import zlib
from decimal import Decimal, InvalidOperation
from math import gcd
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from owow.adapters.base import (
    AdapterHandler,
    AdapterInput,
    AdapterOutputBatch,
    ExecutionContext,
)


OP_SYNTHESIZE = "video.synthesize.png-sequence-to-mp4"
OP_ANALYZE = "video.analyze.metadata-and-frame"
OP_MUX_AUDIO = "video.synthesize.png-sequence-wav-to-mp4"
OP_EXTRACT_AUDIO = "audio.analyze.mp4-stream-to-pcm16-wav"
OP_EXTRACT_AAC_WINDOW = "audio.analyze.aac-adts-window-to-pcm16-wav"
OP_ANALYZE_AAC_LOUDNESS = "audio.analyze.aac-adts-loudness-r128"
OP_NORMALIZE_AAC_LOUDNESS = "audio.process.aac-adts-r128-normalize-linear"
OP_MUX_WEBVTT = "video.synthesize.webvtt-to-mp4"
OP_EXTRACT_WEBVTT = "video.analyze.mp4-subtitles-to-webvtt"
OP_BURN_WEBVTT = "video.synthesize.webvtt-to-burned-mp4"
OP_EXTRACT_FRAME_SEQUENCE = "video.analyze.mp4-to-png-sequence"
OP_ANALYZE_SCENE_CUTS = "video.analyze.mp4-scene-cuts"
OP_PREVIEW_SCENE_CUTS = "video.analyze.mp4-selected-scene-previews"
OP_CATALOG_SCENE_INTERVALS = "video.analyze.mp4-selected-scene-intervals"
OP_RENDER_SCENE_INTERVAL_CLIPS = "video.synthesize.selected-scene-intervals-to-mp4"
OP_RENDER_MULTI_SOURCE_AV_PREVIEW = "video.synthesize.multi-source-scene-transcript-plan-to-mp4"
OP_MUX_J155_SILENT_VIDEO_WAV = "video.synthesize.j155-silent-mp4-wav-to-mp4"
OP_PACKAGE_J156_FASTSTART = "video.synthesize.j156-fragmented-mp4-to-faststart-mp4"

_MAX_FRAMES = 120
_MAX_FRAME_BYTES = 32 * 1024 * 1024
_MAX_SEQUENCE_BYTES = 128 * 1024 * 1024
_MAX_VIDEO_INPUT_BYTES = 128 * 1024 * 1024
_MAX_VIDEO_OUTPUT_BYTES = 256 * 1024 * 1024
_MAX_VIDEO_DURATION = Decimal("300")
_MAX_SYNTH_DURATION = Decimal("5")
_MAX_WIDTH = 1920
_MAX_HEIGHT = 1080
_MAX_STREAMS = 8
_MAX_METADATA_BYTES = 1024 * 1024
_MAX_SAMPLE_BYTES = 16 * 1024 * 1024
_READ_CHUNK = 64 * 1024
_STREAM_QUEUE_SIZE = 2
_OPERATION_TIMEOUT_SECONDS = 60.0
_MAX_PCM_WAV_BYTES = 8 * 1024 * 1024
_MAX_PCM_BYTES = 5_760_000
_MIN_AUDIO_SAMPLE_RATE = 8_000
_MAX_AUDIO_SAMPLE_RATE = 48_000
_MAX_AUDIO_DURATION = Decimal("30")
_AUDIO_MUX_SEQUENCE_BYTES = _MAX_SEQUENCE_BYTES + _MAX_PCM_WAV_BYTES
_AUDIO_EXTRACT_TEMP_BYTES = 160 * 1024 * 1024
_AAC_LOUDNESS_TIMEOUT_SECONDS = 600.0
_AAC_LOUDNESS_OUTPUT_BYTES = 64 * 1024
_MAX_AAC_LOUDNESS_REPORT_BYTES = 4096
_MAX_AAC_LOUDNESS_DECIMAL_CHARS = 32
_AAC_NORMALIZATION_TIMEOUT_SECONDS = 600.0
_AAC_NORMALIZATION_PROCESS_OUTPUT_BYTES = 64 * 1024
_MAX_AAC_NORMALIZED_WAV_BYTES = 128 * 1024 * 1024
_MAX_AAC_NORMALIZATION_REPORT_BYTES = 4096
_LOUDNESS_DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_DURATION_DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_MAX_WEBVTT_BYTES = 1024 * 1024
_MAX_WEBVTT_CUES = 4096
_MAX_WEBVTT_CUE_TEXT_BYTES = 16 * 1024
_WEBVTT_MUX_TEMP_BYTES = _MAX_VIDEO_INPUT_BYTES + _MAX_WEBVTT_BYTES
_MAX_WEBVTT_OUTPUT_STREAMS = _MAX_STREAMS + 1
_MAX_BURNED_WEBVTT_OUTPUT_BYTES = 63 * 1024 * 1024
_BURNED_WEBVTT_TEMP_BYTES = 64 * 1024 * 1024
_FFMPEG_CAPABILITY_OUTPUT_BYTES = 1024 * 1024
_BURNED_VIDEO_WIDTH = 640
_BURNED_VIDEO_HEIGHT = 360
_BURNED_VIDEO_FPS = 24
_MAX_BURNED_VIDEO_FRAMES = 30 * _BURNED_VIDEO_FPS
_FRAME_SEQUENCE_COUNT = 120
_FRAME_SEQUENCE_WINDOW_MS = 5_000
_FRAME_SEQUENCE_FPS = 24
_FRAME_SEQUENCE_TEMP_BYTES = _MAX_VIDEO_INPUT_BYTES + _MAX_SEQUENCE_BYTES
_SCENE_CUT_TIMEOUT_SECONDS = 600.0
# 4096 event/frame pairs at <=256 bytes per line use at most 2 MiB; reserve
# the remaining 1 MiB for one showinfo config line and bounded FFmpeg diagnostics.
_SCENE_CUT_CAPTURE_BYTES = 3 * 1024 * 1024
_SCENE_CUT_CANDIDATE_LINE_BYTES_MAX = 256
_SCENE_CUT_NON_EVENT_BYTES_MAX = 1024 * 1024
_SCENE_CUT_REPORT_BYTES = 512 * 1024
_SCENE_CUT_CANDIDATES_MAX = 4096
_SCENE_PREVIEW_CANDIDATES_MAX = 32
_SCENE_PREVIEW_FRAME_BYTES = 16 * 1024 * 1024
_SCENE_PREVIEW_TOTAL_BYTES = 128 * 1024 * 1024
_SCENE_PREVIEW_TEMP_BYTES = 256 * 1024 * 1024
_SCENE_PREVIEW_REPORT_BYTES = 256 * 1024
_SCENE_PREVIEW_LOG_BYTES_PER_FRAME = 32 * 1024
_SCENE_PREVIEW_LOG_BYTES_MAX = _SCENE_PREVIEW_CANDIDATES_MAX * _SCENE_PREVIEW_LOG_BYTES_PER_FRAME
_SCENE_PREVIEW_MAX_EXACT_DOUBLE_INT = 1 << 53
_SCENE_PREVIEW_TIMEOUT_SECONDS = 600.0
_SCENE_INTERVALS_TIMEOUT_SECONDS = 600.0
_SCENE_INTERVALS_REPORT_BYTES = 256 * 1024
_SCENE_INTERVALS_INPUT_BYTES = (
    _MAX_VIDEO_INPUT_BYTES + _SCENE_CUT_REPORT_BYTES + _SCENE_PREVIEW_REPORT_BYTES + _SCENE_PREVIEW_TOTAL_BYTES
)
_SCENE_INTERVALS_INT64_MIN = -(1 << 63)
_SCENE_INTERVALS_INT64_MAX = (1 << 63) - 1
_SCENE_INTERVALS_UINT64_MAX = (1 << 64) - 1
_SCENE_CLIP_CANDIDATES_MAX = 32
_SCENE_CLIP_REPORT_INPUT_BYTES = 256 * 1024
_SCENE_CLIP_REPORT_OUTPUT_BYTES = 256 * 1024
_SCENE_CLIP_OUTPUT_BYTES_PER_CLIP = 256 * 1024 * 1024
_SCENE_CLIP_OUTPUT_BYTES_TOTAL = 512 * 1024 * 1024
_SCENE_CLIP_TEMP_BYTES = _MAX_VIDEO_INPUT_BYTES + _SCENE_CLIP_OUTPUT_BYTES_TOTAL
_SCENE_CLIP_TIMEOUT_SECONDS = 3600.0
_SCENE_CLIP_LOG_BYTES_PER_PROCESS = 64 * 1024
_SCENE_CLIP_LOG_BYTES_TOTAL = 2 * 1024 * 1024
_SCENE_CLIP_PROBE_BYTES = 64 * 1024
_SCENE_CLIP_MAX_EXACT_DOUBLE_INT = 1 << 53
_SCENE_CLIP_AV_TIME_BASE = 1_000_000
_SCENE_CLIP_AV_TIME_BASE_INT64_MAX = (1 << 63) - 1
_SCENE_CLIP_ENCODING_PROFILE = "ffmpeg-mpeg4-qv5-yuv420p-fragmented-mp4"
_SCENE_CLIP_TIMESTAMP_ORIGIN = "zero_based_after_source_pts_trim"
_J153_PROFILE_ID = "owow-av-mpeg4-q5-yuv420p-bt709-sdr-aac128-v1"
_J153_TIMEOUT_SECONDS = 3600.0
_J153_VIDEO_BYTES_PER_SOURCE = 128 * 1024 * 1024
_J153_VIDEO_BYTES_TOTAL = 512 * 1024 * 1024
_J153_INTERVAL_REPORT_BYTES = 256 * 1024
_J153_INTERVAL_REPORT_BYTES_TOTAL = 2 * 1024 * 1024
_J153_TRANSCRIPT_BYTES = 1 * 1024 * 1024
_J153_PLAN_BYTES = 512 * 1024
_J153_EDIT_REPORT_BYTES = 1 * 1024 * 1024
_J153_WAV_BYTES = 128 * 1024 * 1024
_J153_NORMALIZATION_REPORT_BYTES = 4096
_J153_TOTAL_INPUT_BYTES = 675_811_328
_J153_OUTPUT_BYTES = 256 * 1024 * 1024
_J153_REPORT_BYTES = 512 * 1024
_J153_FILTER_GRAPH_BYTES = 512 * 1024
_J153_STAGING_BYTES = 896 * 1024 * 1024 + _J153_FILTER_GRAPH_BYTES
_J153_SCENE_COUNT_MAX = 128
_J153_AUDIO_DURATION_MAX_SECONDS = 300
_J153_OUTPUT_FRAME_COUNT_MAX = 9000
_J153_FFPROBE_BYTES = 1024 * 1024
_J153_FFMPEG_LISTING_BYTES = 1024 * 1024
_J153_FFMPEG_STDERR_BYTES = 2 * 1024 * 1024
_J153_CAPTURED_PROCESS_BYTES_MAX = 16 * 1024 * 1024
_J153_MEMORY_ESTIMATE_MB = 1024
_J153_AAC_FRAME_SAMPLES = 1024
_J153_AAC_BITRATE_KBPS = 128
_J153_VIDEO_QSCALE = 5
_J153_VIDEO_PIX_FMT = "yuv420p"
_J153_COLOR_NAME = "bt709"
_J156_TIMEOUT_SECONDS = 600.0
_J156_VIDEO_INPUT_BYTES = 256 * 1024 * 1024
_J156_WAV_INPUT_BYTES = 128 * 1024 * 1024
_J156_PLAN_BYTES = 1 * 1024 * 1024
_J156_J155_REPORT_BYTES = 4 * 1024 * 1024
_J156_VIDEO_OUTPUT_BYTES = 272 * 1024 * 1024
_J156_REPORT_BYTES = 4 * 1024 * 1024
_J156_INPUT_BYTES_TOTAL = 407_896_064  # 389 MiB including the two JSON inputs.
_J156_OUTPUT_BYTES_TOTAL = 289_406_976  # 272 MiB video plus a 4 MiB report.
_J156_STAGING_MEDIA_BYTES = 687_865_856  # input video + WAV + output MP4; report is JSON-buffered.
_J156_JSON_BUFFER_BYTES = 9 * 1024 * 1024
_J156_PROCESS_OUTPUT_BYTES = 1024 * 1024
_J156_PROCESS_CAPTURE_BYTES_TOTAL = 4 * 1024 * 1024
_J156_LISTING_OUTPUT_BYTES = 512 * 1024
_J156_PROCESS_COUNT_MAX = 6
_J156_AAC_BITRATE_BPS = 320_000
_J156_AAC_FRAME_SAMPLES = 1024
_J156_VIDEO_FRAME_COUNT_MAX = 9000
_J156_AAC_BITRATE_MAX_BPS = 512_000
_J156_SAMPLE_RATE_MIN = 8_000
_J156_SAMPLE_RATE_MAX = 48_000
_J156_MAX_DURATION_MS = 300_000
_J156_INT64_MIN = -(1 << 63)
_J156_INT64_MAX = (1 << 63) - 1
_J156_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_J157_TIMEOUT_SECONDS = 600.0
_J157_VIDEO_INPUT_BYTES = 272 * 1024 * 1024
_J157_VIDEO_OUTPUT_BYTES = 272 * 1024 * 1024
_J157_REPORT_BYTES = 4 * 1024 * 1024
_J157_INPUT_BYTES_TOTAL = _J157_VIDEO_INPUT_BYTES + _J157_REPORT_BYTES
_J157_OUTPUT_BYTES_TOTAL = _J157_VIDEO_OUTPUT_BYTES + _J157_REPORT_BYTES
_J157_STAGING_MEDIA_BYTES = _J157_VIDEO_INPUT_BYTES + _J157_VIDEO_OUTPUT_BYTES
_J157_JSON_BUFFER_BYTES = 8 * 1024 * 1024
_J157_LISTING_BYTES = 512 * 1024
_J157_PROBE_BYTES = 256 * 1024
_J157_REMUX_STDERR_BYTES = 1024 * 1024
_J157_CAPTURE_BYTES_TOTAL = 4 * 1024 * 1024
_J157_PROCESS_COUNT_MAX = 6
_J157_MAX_DURATION_SECONDS = 300
_J157_FRAME_COUNT_MAX = 9000
_J157_BOX_COUNT_MAX = 32768
_J157_REPORT_FORMAT = "owow-j157-faststart-package-report-v1"
_J157_METADATA_POLICY = "container_tags_chapters_not_preserved_reader_compatibility_not_universal"
_J157_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_J153_ALLOWED_SOURCE_PIX_FMTS = {
    "yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv444p", "yuvj444p",
    "nv12", "nv21", "yuyv422", "uyvy422",
}
_J153_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_J153_CANONICAL_INTEGER = re.compile(r"(?:0|-?[1-9][0-9]*)\Z")
_SCENE_CUT_DECIMAL = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_SCENE_CUT_SIGNED_DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?\Z")
_SCENE_CUT_TIME_BASE = re.compile(r"([1-9][0-9]{0,11})/([1-9][0-9]{0,11})\Z")
_SCENE_CUT_EVENT_LINE = re.compile(
    r"^\[Parsed_scdet_[0-9]{1,3} @ [^\]\r\n]{1,48}\] lavfi\.scd\.score: "
    r"([0-9][0-9.]{0,31}), lavfi\.scd\.time: (-?[0-9][0-9.]{0,31})$"
)
_SCENE_CUT_SHOWINFO_CONFIG_LINE = re.compile(
    r"^\[(Parsed_showinfo_[0-9]{1,3} @ [^\]\r\n]{1,48})\] config in time_base: "
    r"([0-9]{1,12}/[0-9]{1,12}), frame_rate: [^\s,]{1,32}(?:,.*)?$"
)
_SCENE_CUT_SHOWINFO_FRAME_LINE = re.compile(
    r"^\[(Parsed_showinfo_[0-9]{1,3} @ [^\]\r\n]{1,48})\] n:\s*([0-9]{1,20})"
    r"\s+pts:\s*(-?(?:0|[1-9][0-9]{0,18}))\s+pts_time:"
    r"(-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?)(?:\s+.*)?$"
)
_WEBVTT_TIMESTAMP = re.compile(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9])\.([0-9]{3})\Z")

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_MP4_BRANDS = {b"ftyp"}
_ISO_MP4_BRANDS = {
    "isom", "iso2", "iso3", "iso4", "iso5", "iso6", "iso7", "iso8", "iso9",
    "mp41", "mp42", "avc1", "dash", "M4V ", "M4A ", "M4B ", "M4P ",
    "M4VH", "M4VP", "F4V ", "F4P ", "MSNV",
}
_EOF = object()


class FFmpegAdapterError(RuntimeError):
    """A bounded operation could not be completed safely."""


def handlers() -> Mapping[str, AdapterHandler]:
    """Return operation bindings without probing system tools.

    Each operation resolves only the executables it needs when its handler is
    invoked after explicit activation. This keeps synthesis available when
    ffmpeg exists but ffprobe does not.
    """

    return {
        OP_SYNTHESIZE: _synthesize_handler,
        OP_ANALYZE: _analyze_handler,
        OP_MUX_AUDIO: _mux_audio_handler,
        OP_EXTRACT_AUDIO: _extract_audio_handler,
        OP_EXTRACT_AAC_WINDOW: _extract_aac_window_handler,
        OP_ANALYZE_AAC_LOUDNESS: _analyze_aac_loudness_handler,
        OP_NORMALIZE_AAC_LOUDNESS: _normalize_aac_loudness_handler,
        OP_MUX_WEBVTT: _mux_webvtt_handler,
        OP_EXTRACT_WEBVTT: _extract_webvtt_handler,
        OP_BURN_WEBVTT: _burn_webvtt_handler,
        OP_EXTRACT_FRAME_SEQUENCE: _extract_frame_sequence_handler,
        OP_ANALYZE_SCENE_CUTS: _analyze_scene_cuts_handler,
        OP_PREVIEW_SCENE_CUTS: _preview_scene_cuts_handler,
        OP_CATALOG_SCENE_INTERVALS: _catalog_scene_intervals_handler,
        OP_RENDER_SCENE_INTERVAL_CLIPS: _render_scene_interval_clips_handler,
        OP_RENDER_MULTI_SOURCE_AV_PREVIEW: _render_multi_source_av_preview_handler,
        OP_MUX_J155_SILENT_VIDEO_WAV: _mux_j155_silent_video_wav_handler,
        OP_PACKAGE_J156_FASTSTART: _package_j156_faststart_handler,
    }


def _resolve_binary(name: str) -> str:
    """Resolve an executable only from an explicit operation invocation."""

    candidate = shutil.which(name)
    if not candidate:
        raise FFmpegAdapterError(f"L'exécutable système requis ({name}) est absent.")
    try:
        path = Path(candidate).resolve(strict=True)
        mode = path.stat().st_mode
    except (OSError, RuntimeError) as exc:
        raise FFmpegAdapterError(f"L'exécutable système requis ({name}) est inaccessible.") from exc
    if not stat.S_ISREG(mode) or not os.access(path, os.X_OK):
        raise FFmpegAdapterError(f"L'exécutable système requis ({name}) n'est pas un fichier exécutable régulier.")
    return str(path)


def _minimal_environment(executable: str, temp_dir: str) -> dict[str, str]:
    # Do not pass user-controlled FFmpeg options, report paths, preload hooks, or
    # proxy variables into the child. Dynamic library lookup remains a property
    # of the system installation and is not sandboxed by this plugin.
    return {
        "PATH": str(Path(executable).parent),
        "HOME": temp_dir,
        "TMPDIR": temp_dir,
        "LANG": "C",
        "LC_ALL": "C",
    }


def _remaining(deadline: float) -> float:
    value = deadline - time.monotonic()
    if value <= 0:
        raise FFmpegAdapterError("La durée maximale de l'opération FFmpeg est dépassée.")
    return value


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if os.name == "posix" and process.pid is not None:
        # Kill the process group even if its leader already exited; a decoder
        # helper inheriting stdout must not survive the operation timeout.
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (OSError, ProcessLookupError):
            pass
        try:
            process.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
    elif process.poll() is None:
        try:
            process.terminate()
        except (OSError, ProcessLookupError):
            pass
        try:
            process.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except (OSError, ProcessLookupError):
                pass
    if process.poll() is None:
        try:
            process.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            pass


def _stream_stdout(
    executable: str,
    arguments: Sequence[str],
    *,
    cwd: str,
    deadline: float,
    max_bytes: int,
    capture_stderr: bool = False,
) -> Iterator[bytes]:
    """Yield child stdout with bounded buffering and a deadline for the child.

    A single reader thread drains the pipe into a two-chunk queue. The consumer
    applies back-pressure; only a fixed number of 64 KiB chunks can be buffered.
    Closing the iterator terminates the child, and its POSIX process group where
    available. This does not impose an RSS or CPU quota on the decoder.
    """

    _remaining(deadline)
    try:
        process = subprocess.Popen(
            [executable, *arguments],
            cwd=cwd,
            env=_minimal_environment(executable, cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if capture_stderr else subprocess.DEVNULL,
            shell=False,
            close_fds=True,
            start_new_session=(os.name == "posix"),
        )
    except OSError as exc:
        raise FFmpegAdapterError("Le processus multimédia n'a pas pu démarrer.") from exc

    assert process.stdout is not None
    chunks: queue.Queue[object] = queue.Queue(maxsize=_STREAM_QUEUE_SIZE)
    stop_reader = threading.Event()
    reader_errors: list[BaseException] = []

    def drain_stdout() -> None:
        try:
            while not stop_reader.is_set():
                chunk = process.stdout.read(_READ_CHUNK)
                if not chunk:
                    break
                while not stop_reader.is_set():
                    try:
                        chunks.put(chunk, timeout=0.1)
                        break
                    except queue.Full:
                        continue
        except BaseException as exc:  # noqa: BLE001 - communicated as a safe adapter error
            reader_errors.append(exc)
        finally:
            while not stop_reader.is_set():
                try:
                    chunks.put(_EOF, timeout=0.1)
                    break
                except queue.Full:
                    continue

    reader = threading.Thread(target=drain_stdout, name="owow-ffmpeg-stdout", daemon=True)
    reader.start()
    total = 0
    finished = False
    try:
        while True:
            timeout = min(0.1, _remaining(deadline))
            try:
                item = chunks.get(timeout=timeout)
            except queue.Empty:
                if process.poll() is not None and not reader.is_alive():
                    break
                continue
            if item is _EOF:
                finished = True
                break
            if not isinstance(item, bytes):
                raise FFmpegAdapterError("Le flux de sortie du processus est invalide.")
            total += len(item)
            if total > max_bytes:
                raise FFmpegAdapterError("La sortie dépasse la limite d'octets de l'opération.")
            yield item

        try:
            return_code = process.wait(timeout=_remaining(deadline))
        except subprocess.TimeoutExpired as exc:
            raise FFmpegAdapterError("Le délai maximal du sous-processus est dépassé.") from exc
        if reader_errors:
            raise FFmpegAdapterError("La lecture de la sortie du sous-processus a échoué.") from reader_errors[0]
        if not finished:
            raise FFmpegAdapterError("Le flux de sortie du sous-processus s'est interrompu.")
        if return_code != 0:
            raise FFmpegAdapterError("Le processus multimédia a échoué; ses détails système sont masqués.")
        if total == 0:
            raise FFmpegAdapterError("Le processus multimédia n'a produit aucune sortie.")
    except (FFmpegAdapterError, GeneratorExit):
        _stop_process(process)
        raise
    finally:
        stop_reader.set()
        if process.poll() is None:
            _stop_process(process)
        try:
            process.stdout.close()
        except OSError:
            pass
        reader.join(timeout=1.0)


def _stream_stdout_bounded_stderr(
    executable: str,
    arguments: Sequence[str],
    *,
    cwd: str,
    deadline: float,
    max_stdout_bytes: int,
    max_stderr_bytes: int,
    stderr_capture: bytearray,
) -> Iterator[bytes]:
    """Stream binary stdout while draining a separately capped diagnostic pipe."""

    _remaining(deadline)
    try:
        process = subprocess.Popen(
            [executable, *arguments],
            cwd=cwd,
            env=_minimal_environment(executable, cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=False,
            close_fds=True,
            start_new_session=(os.name == "posix"),
        )
    except OSError as exc:
        raise FFmpegAdapterError("Le processus multimédia n'a pas pu démarrer.") from exc

    assert process.stdout is not None and process.stderr is not None
    events: queue.Queue[tuple[str, object]] = queue.Queue(maxsize=4)
    stop_reader = threading.Event()
    reader_errors: list[BaseException] = []
    eof = object()

    def drain_pipe(kind: str, source: Any) -> None:
        try:
            while not stop_reader.is_set():
                chunk = source.read(_READ_CHUNK)
                if not chunk:
                    break
                while not stop_reader.is_set():
                    try:
                        events.put((kind, chunk), timeout=0.1)
                        break
                    except queue.Full:
                        continue
        except BaseException as exc:  # noqa: BLE001 - relayed to the owning thread
            reader_errors.append(exc)
        finally:
            while not stop_reader.is_set():
                try:
                    events.put((kind, eof), timeout=0.1)
                    break
                except queue.Full:
                    continue

    readers = (
        threading.Thread(target=drain_pipe, args=("stdout", process.stdout), name="owow-ffmpeg-stdout", daemon=True),
        threading.Thread(target=drain_pipe, args=("stderr", process.stderr), name="owow-ffmpeg-stderr", daemon=True),
    )
    for reader in readers:
        reader.start()

    completed: set[str] = set()
    stdout_total = 0
    try:
        while len(completed) < 2:
            timeout = min(0.1, _remaining(deadline))
            try:
                kind, item = events.get(timeout=timeout)
            except queue.Empty:
                if process.poll() is not None and not any(reader.is_alive() for reader in readers):
                    break
                continue
            if item is eof:
                completed.add(kind)
                continue
            if not isinstance(item, bytes):
                raise FFmpegAdapterError("Le processus multimédia a produit un bloc non binaire.")
            if kind == "stdout":
                stdout_total += len(item)
                if stdout_total > max_stdout_bytes:
                    raise FFmpegAdapterError("Les images sélectionnées dépassent leur plafond total.")
                yield item
            else:
                if len(stderr_capture) + len(item) > max_stderr_bytes:
                    raise FFmpegAdapterError("Les journaux FFmpeg dépassent leur plafond combiné.")
                stderr_capture.extend(item)

        try:
            return_code = process.wait(timeout=_remaining(deadline))
        except subprocess.TimeoutExpired as exc:
            raise FFmpegAdapterError("Le délai maximal du sous-processus est dépassé.") from exc
        if reader_errors:
            raise FFmpegAdapterError("La lecture des sorties du sous-processus a échoué.") from reader_errors[0]
        if completed != {"stdout", "stderr"}:
            raise FFmpegAdapterError("Les pipes du processus multimédia se sont interrompus.")
        if return_code != 0:
            raise FFmpegAdapterError("Le processus multimédia a échoué; ses détails système sont masqués.")
        if stdout_total == 0:
            raise FFmpegAdapterError("Le processus multimédia n'a produit aucune image sélectionnée.")
    except (FFmpegAdapterError, GeneratorExit):
        _stop_process(process)
        raise
    finally:
        stop_reader.set()
        if process.poll() is None:
            _stop_process(process)
        for pipe in (process.stdout, process.stderr):
            try:
                pipe.close()
            except OSError:
                pass
        for reader in readers:
            reader.join(timeout=1.0)


def _ffmpeg_listing(ffmpeg: str, option: str, cwd: str, deadline: float) -> str:
    chunks = _stream_stdout(
        ffmpeg,
        ["-hide_banner", option],
        cwd=cwd,
        deadline=deadline,
        max_bytes=_FFMPEG_CAPABILITY_OUTPUT_BYTES,
        capture_stderr=True,
    )
    try:
        return b"".join(chunks).decode("utf-8", errors="replace")
    except UnicodeError as exc:
        raise FFmpegAdapterError("La liste des capacités FFmpeg est illisible.") from exc


def _preflight_burned_webvtt_capabilities(ffmpeg: str, cwd: str, deadline: float) -> None:
    filters = _ffmpeg_listing(ffmpeg, "-filters", cwd, deadline)
    filter_lines = filters.splitlines()
    has_subtitles_libass = any(
        re.search(r"^\s*[A-Za-z.]{3}\s+subtitles\s+V->V\b", line)
        and "libass" in line.lower()
        for line in filter_lines
    )
    has_color_source = any(
        re.search(r"^\s*[A-Za-z.]{3}\s+color\s+(?:\|->V|V->V)\b", line)
        for line in filter_lines
    )
    if not has_subtitles_libass:
        raise FFmpegAdapterError("Le filtre subtitles avec libass n'est pas disponible dans cette installation FFmpeg.")
    if not has_color_source:
        raise FFmpegAdapterError("La source vidéo color n'est pas disponible dans cette installation FFmpeg.")
    del filters, filter_lines

    devices = _ffmpeg_listing(ffmpeg, "-devices", cwd, deadline)
    if not any(
        len(fields := line.split()) >= 2 and fields[0].startswith("D") and fields[1] == "lavfi"
        for line in devices.splitlines()
    ):
        raise FFmpegAdapterError("Le périphérique d'entrée lavfi n'est pas disponible dans cette installation FFmpeg.")
    del devices

    encoders = _ffmpeg_listing(ffmpeg, "-encoders", cwd, deadline)
    video_encoder = False
    subtitle_encoder = False
    for line in encoders.splitlines():
        fields = line.split()
        if len(fields) >= 2:
            video_encoder = video_encoder or (
                fields[1] == "mpeg4" and fields[0].startswith("V")
            )
            subtitle_encoder = subtitle_encoder or (
                fields[1] == "mov_text" and fields[0].startswith("S")
            )
    if not video_encoder or not subtitle_encoder:
        raise FFmpegAdapterError("Les encodeurs vidéo mpeg4 et sous-titres mov_text doivent être disponibles.")
    del encoders

    muxers = _ffmpeg_listing(ffmpeg, "-muxers", cwd, deadline)
    muxer_available = False
    for line in muxers.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] == "E" and fields[1] == "mp4":
            muxer_available = True
            break
    if not muxer_available:
        raise FFmpegAdapterError("Le muxer MP4 n'est pas disponible dans cette installation FFmpeg.")


def _read_chunk(source: AdapterInput, requested: int) -> bytes:
    try:
        chunk = source.read(requested)
    except Exception as exc:
        raise FFmpegAdapterError("La lecture d'un artefact source a échoué.") from exc
    if not isinstance(chunk, bytes) or len(chunk) > requested:
        raise FFmpegAdapterError("Le lecteur source a retourné un bloc invalide ou trop grand.")
    return chunk


def _read_exact(source: AdapterInput, amount: int) -> bytes:
    parts: list[bytes] = []
    remaining = amount
    while remaining:
        part = _read_chunk(source, remaining)
        if not part:
            break
        parts.append(part)
        remaining -= len(part)
    result = b"".join(parts)
    if len(result) != amount:
        raise FFmpegAdapterError("L'en-tête du fichier source est tronqué.")
    return result


def _check_png_header(
    header: bytes,
    *,
    max_width: int = _MAX_WIDTH,
    max_height: int = _MAX_HEIGHT,
    max_pixels: int = _MAX_WIDTH * _MAX_HEIGHT,
    require_rgb24_8bit: bool = False,
) -> tuple[int, int]:
    if len(header) < 24 or header[:8] != _PNG_SIGNATURE:
        raise FFmpegAdapterError("Une image d'entrée n'est pas un PNG reconnu.")
    if int.from_bytes(header[8:12], "big") != 13 or header[12:16] != b"IHDR":
        raise FFmpegAdapterError("L'image PNG ne possède pas un en-tête IHDR simple valide.")
    width = int.from_bytes(header[16:20], "big")
    height = int.from_bytes(header[20:24], "big")
    if (
        width < 1 or height < 1 or width > max_width or height > max_height
        or width * height > max_pixels
    ):
        raise FFmpegAdapterError("Les dimensions PNG dépassent le profil maximal déclaré.")
    if require_rgb24_8bit:
        if len(header) < 29:
            raise FFmpegAdapterError("L'en-tête IHDR est trop court pour vérifier le profil RGB24.")
        bit_depth, color_type, compression_method, filter_method, interlace_method = header[24:29]
        if bit_depth != 8 or color_type != 2:
            raise FFmpegAdapterError("Chaque aperçu PNG doit être en truecolor RGB 8 bits.")
        if compression_method != 0 or filter_method != 0 or interlace_method not in {0, 1}:
            raise FFmpegAdapterError("Les méthodes de compression/filtre/interlace IHDR PNG sont invalides.")
    return width, height


def _copy_png_sequence(
    readers: Sequence[AdapterInput],
    directory: str,
    deadline: float,
) -> tuple[int, int, int]:
    if not 1 <= len(readers) <= _MAX_FRAMES:
        raise FFmpegAdapterError("La séquence doit contenir entre 1 et 120 images PNG.")
    expected_size: tuple[int, int] | None = None
    total_bytes = 0
    for index, reader in enumerate(readers, start=1):
        _remaining(deadline)
        header = _read_exact(reader, 24)
        size = _check_png_header(header)
        if expected_size is None:
            expected_size = size
        elif size != expected_size:
            raise FFmpegAdapterError("Toutes les images doivent avoir les mêmes dimensions.")
        path = Path(directory) / f"frame-{index:06d}.png"
        frame_bytes = 0
        try:
            with path.open("xb") as target:
                target.write(header)
                frame_bytes += len(header)
                total_bytes += len(header)
                while True:
                    _remaining(deadline)
                    chunk = _read_chunk(reader, _READ_CHUNK)
                    if not chunk:
                        break
                    frame_bytes += len(chunk)
                    total_bytes += len(chunk)
                    if frame_bytes > _MAX_FRAME_BYTES:
                        raise FFmpegAdapterError("Une image PNG dépasse 32 Mio.")
                    if total_bytes > _MAX_SEQUENCE_BYTES:
                        raise FFmpegAdapterError("La séquence PNG dépasse 128 Mio au total.")
                    target.write(chunk)
        except OSError as exc:
            raise FFmpegAdapterError("Les images ne peuvent pas être préparées dans le stockage temporaire.") from exc
        if frame_bytes < 33:
            raise FFmpegAdapterError("Une image PNG est trop courte pour être décodée.")
    if expected_size is None:
        raise FFmpegAdapterError("Aucune image PNG n'a été fournie.")
    return len(readers), total_bytes, expected_size[0] * expected_size[1]


def _copy_video_input(
    reader: AdapterInput,
    path: Path,
    deadline: float,
    *,
    hasher: Any | None = None,
) -> int:
    header = _read_exact(reader, 12)
    if header[4:8] not in _MP4_BRANDS:
        raise FFmpegAdapterError("L'entrée n'a pas une signature de conteneur MP4 reconnue.")
    if hasher is not None:
        hasher.update(header)
    total = len(header)
    try:
        with path.open("xb") as target:
            target.write(header)
            while True:
                _remaining(deadline)
                chunk = _read_chunk(reader, _READ_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_VIDEO_INPUT_BYTES:
                    raise FFmpegAdapterError("La vidéo d'entrée dépasse 128 Mio.")
                if hasher is not None:
                    hasher.update(chunk)
                target.write(chunk)
    except OSError as exc:
        raise FFmpegAdapterError("La vidéo ne peut pas être préparée dans le stockage temporaire.") from exc
    return total


def _inputs_for(
    inputs: Mapping[str, Sequence[AdapterInput]],
    *,
    port: str,
    minimum: int,
    maximum: int,
) -> tuple[AdapterInput, ...]:
    if set(inputs) != {port}:
        raise FFmpegAdapterError("Les ports d'entrée ne correspondent pas au contrat vidéo.")
    readers = inputs.get(port)
    if not isinstance(readers, Sequence) or not minimum <= len(readers) <= maximum:
        raise FFmpegAdapterError("La cardinalité des entrées ne respecte pas le contrat vidéo.")
    return tuple(readers)


def _require_no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise FFmpegAdapterError("Cette opération n'accepte aucun paramètre libre ou chemin externe.")


def _validate_mp4_stream(chunks: Iterable[bytes]) -> Iterator[bytes]:
    prefix = bytearray()
    iterator = iter(chunks)
    for chunk in iterator:
        if not isinstance(chunk, bytes):
            raise FFmpegAdapterError("Le processus multimédia a produit un bloc non binaire.")
        if len(prefix) < 12:
            take = min(12 - len(prefix), len(chunk))
            prefix.extend(chunk[:take])
            remaining = chunk[take:]
            if len(prefix) < 12:
                continue
            if prefix[4:8] not in _MP4_BRANDS:
                raise FFmpegAdapterError("La sortie ne possède pas une signature MP4 reconnue.")
            yield bytes(prefix)
            prefix.clear()
            if remaining:
                yield remaining
        else:
            yield chunk
    if prefix:
        raise FFmpegAdapterError("La sortie MP4 est tronquée.")


def _validate_png_stream(chunks: Iterable[bytes]) -> Iterator[bytes]:
    prefix = bytearray()
    iterator = iter(chunks)
    for chunk in iterator:
        if not isinstance(chunk, bytes):
            raise FFmpegAdapterError("Le processus multimédia a produit un bloc non binaire.")
        if len(prefix) < 24:
            take = min(24 - len(prefix), len(chunk))
            prefix.extend(chunk[:take])
            remaining = chunk[take:]
            if len(prefix) == 24:
                _check_png_header(bytes(prefix))
                yield bytes(prefix)
                prefix.clear()
            if remaining:
                yield remaining
        else:
            yield chunk
    if prefix:
        raise FFmpegAdapterError("La sortie PNG est tronquée.")


class _PNGPipeReader:
    """Read PNG boundaries from the bounded stdout chunks without coalescing a sequence."""

    def __init__(self, chunks: Iterable[bytes], deadline: float) -> None:
        self.chunks = iter(chunks)
        self.deadline = deadline
        self.buffer = bytearray()
        self.finished = False

    def _fill(self) -> None:
        if self.finished:
            return
        _remaining(self.deadline)
        try:
            chunk = next(self.chunks)
        except StopIteration:
            self.finished = True
            return
        if not isinstance(chunk, bytes) or len(chunk) > _READ_CHUNK:
            raise FFmpegAdapterError("Le flux PNG du processus est invalide ou trop grand.")
        self.buffer.extend(chunk)

    def read_exact(self, amount: int, *, allow_eof: bool = False) -> bytes | None:
        if amount < 0 or amount > _READ_CHUNK:
            raise FFmpegAdapterError("La taille d'une lecture PNG interne est invalide.")
        while len(self.buffer) < amount and not self.finished:
            self._fill()
        if allow_eof and not self.buffer and self.finished:
            return None
        if len(self.buffer) < amount:
            raise FFmpegAdapterError("Le flux PNG est tronqué entre deux chunks.")
        result = bytes(self.buffer[:amount])
        del self.buffer[:amount]
        return result

    def read_some(self, maximum: int) -> bytes:
        if maximum < 1 or maximum > _READ_CHUNK:
            raise FFmpegAdapterError("La taille d'une lecture PNG interne est invalide.")
        if not self.buffer and not self.finished:
            self._fill()
        if not self.buffer:
            return b""
        amount = min(maximum, len(self.buffer))
        result = bytes(self.buffer[:amount])
        del self.buffer[:amount]
        return result

    def close(self) -> None:
        close = getattr(self.chunks, "close", None)
        if callable(close):
            close()


def _stage_png_sequence(
    chunks: Iterable[bytes],
    directory: Path,
    *,
    source_bytes: int,
    deadline: float,
    expected_count: int = _FRAME_SEQUENCE_COUNT,
    max_frame_bytes: int = _MAX_FRAME_BYTES,
    max_total_bytes: int = _MAX_SEQUENCE_BYTES,
    max_width: int = _MAX_WIDTH,
    max_height: int = _MAX_HEIGHT,
    max_pixels: int = _MAX_WIDTH * _MAX_HEIGHT,
    require_rgb24_8bit: bool = False,
    max_staging_bytes: int = _FRAME_SEQUENCE_TEMP_BYTES,
) -> tuple[tuple[Path, ...], tuple[int, int], int]:
    """Split, CRC-check, and stage the full sequence; close FFmpeg on every exit path."""

    source = _PNGPipeReader(chunks, deadline)
    try:
        return _stage_png_sequence_from_reader(
            source,
            directory,
            source_bytes=source_bytes,
            deadline=deadline,
            expected_count=expected_count,
            max_frame_bytes=max_frame_bytes,
            max_total_bytes=max_total_bytes,
            max_width=max_width,
            max_height=max_height,
            max_pixels=max_pixels,
            require_rgb24_8bit=require_rgb24_8bit,
            max_staging_bytes=max_staging_bytes,
        )
    finally:
        source.close()


def _stage_png_sequence_from_reader(
    source: _PNGPipeReader,
    directory: Path,
    *,
    source_bytes: int,
    deadline: float,
    expected_count: int = _FRAME_SEQUENCE_COUNT,
    max_frame_bytes: int = _MAX_FRAME_BYTES,
    max_total_bytes: int = _MAX_SEQUENCE_BYTES,
    max_width: int = _MAX_WIDTH,
    max_height: int = _MAX_HEIGHT,
    max_pixels: int = _MAX_WIDTH * _MAX_HEIGHT,
    require_rgb24_8bit: bool = False,
    max_staging_bytes: int = _FRAME_SEQUENCE_TEMP_BYTES,
) -> tuple[tuple[Path, ...], tuple[int, int], int]:
    """Validate PNG signatures, chunk boundaries/CRCs, dimensions and sequence count."""

    staged: list[Path] = []
    total_bytes = 0
    dimensions: tuple[int, int] | None = None

    while True:
        signature = source.read_exact(len(_PNG_SIGNATURE), allow_eof=True)
        if signature is None:
            break
        if len(staged) >= expected_count:
            raise FFmpegAdapterError("FFmpeg a produit plus d'images PNG que le nombre sélectionné.")
        if signature != _PNG_SIGNATURE:
            raise FFmpegAdapterError("La séquence FFmpeg contient une image PNG mal formée.")

        path = directory / f"frame-{len(staged) + 1:03d}.png"
        frame_bytes = 0
        width_height: tuple[int, int] | None = None
        saw_idat = False
        idat_closed = False
        idat_bytes = 0
        saw_iend = False
        first_chunk = True

        try:
            with path.open("xb") as target:
                def write_checked(data: bytes) -> None:
                    nonlocal frame_bytes, total_bytes
                    next_frame_bytes = frame_bytes + len(data)
                    next_total_bytes = total_bytes + len(data)
                    if next_frame_bytes > max_frame_bytes:
                        raise FFmpegAdapterError("Une image extraite dépasse le plafond par image.")
                    if next_total_bytes > max_total_bytes:
                        raise FFmpegAdapterError("La séquence extraite dépasse le plafond cumulé.")
                    if source_bytes + next_total_bytes > max_staging_bytes:
                        raise FFmpegAdapterError("Le staging temporaire dépasse le plafond déclaré.")
                    written = target.write(data)
                    if written != len(data):
                        raise FFmpegAdapterError("L'écriture temporaire d'un PNG extrait est incomplète.")
                    frame_bytes = next_frame_bytes
                    total_bytes = next_total_bytes

                write_checked(signature)
                while not saw_iend:
                    _remaining(deadline)
                    chunk_header = source.read_exact(8)
                    assert chunk_header is not None
                    length = int.from_bytes(chunk_header[:4], "big")
                    chunk_type = chunk_header[4:8]
                    if any(not (65 <= byte <= 90 or 97 <= byte <= 122) for byte in chunk_type):
                        raise FFmpegAdapterError("Le PNG extrait contient un type de chunk invalide.")
                    if frame_bytes + 12 + length > max_frame_bytes:
                        raise FFmpegAdapterError("Une image extraite dépasserait le plafond par image.")
                    if total_bytes + 12 + length > max_total_bytes:
                        raise FFmpegAdapterError("La séquence extraite dépasserait le plafond cumulé.")
                    if source_bytes + total_bytes + 12 + length > max_staging_bytes:
                        raise FFmpegAdapterError("Le staging temporaire dépasserait le plafond déclaré.")
                    if first_chunk:
                        if chunk_type != b"IHDR" or length != 13:
                            raise FFmpegAdapterError("Chaque PNG extrait doit commencer par un IHDR valide.")
                    elif chunk_type == b"IHDR":
                        raise FFmpegAdapterError("Le PNG extrait contient plusieurs chunks IHDR.")
                    if chunk_type in {b"acTL", b"fcTL", b"fdAT"}:
                        raise FFmpegAdapterError("Les PNG animés ne sont pas pris en charge.")
                    if saw_idat and chunk_type != b"IDAT":
                        idat_closed = True
                    if chunk_type == b"IDAT" and idat_closed:
                        raise FFmpegAdapterError("Les chunks IDAT du PNG extrait ne sont pas contigus.")
                    if chunk_type == b"IEND" and length != 0:
                        raise FFmpegAdapterError("Le chunk IEND du PNG extrait doit être vide.")

                    write_checked(chunk_header)
                    checksum = zlib.crc32(chunk_type)
                    if chunk_type == b"IHDR":
                        data = source.read_exact(13)
                        assert data is not None
                        write_checked(data)
                        checksum = zlib.crc32(data, checksum)
                        width_height = _check_png_header(
                            signature + chunk_header + data,
                            max_width=max_width,
                            max_height=max_height,
                            max_pixels=max_pixels,
                            require_rgb24_8bit=require_rgb24_8bit,
                        )
                        if dimensions is None:
                            dimensions = width_height
                        elif width_height != dimensions:
                            raise FFmpegAdapterError("Les frames extraites doivent avoir les mêmes dimensions.")
                    else:
                        remaining = length
                        while remaining:
                            block = source.read_some(min(_READ_CHUNK, remaining))
                            if not block:
                                raise FFmpegAdapterError("Le contenu d'un chunk PNG extrait est tronqué.")
                            write_checked(block)
                            checksum = zlib.crc32(block, checksum)
                            remaining -= len(block)
                    crc_bytes = source.read_exact(4)
                    assert crc_bytes is not None
                    write_checked(crc_bytes)
                    if int.from_bytes(crc_bytes, "big") != (checksum & 0xFFFFFFFF):
                        raise FFmpegAdapterError("La somme de contrôle d'un chunk PNG extrait est invalide.")

                    if chunk_type == b"IDAT":
                        saw_idat = True
                        idat_bytes += length
                    elif chunk_type == b"IEND":
                        if not saw_idat or idat_bytes == 0:
                            raise FFmpegAdapterError("Le PNG extrait ne contient pas de données image complètes.")
                        saw_iend = True
                    first_chunk = False
                if width_height is None or frame_bytes < 45:
                    raise FFmpegAdapterError("Le PNG extrait est incomplet ou trop court.")
        except OSError as exc:
            raise FFmpegAdapterError("Les PNG extraits ne peuvent pas être préparés dans le stockage temporaire.") from exc
        staged.append(path)

    if len(staged) != expected_count or dimensions is None:
        raise FFmpegAdapterError("FFmpeg n'a pas produit le nombre exact de PNG structurellement complets demandé.")
    return tuple(staged), dimensions, total_bytes


def _synthesize_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _require_no_parameters(parameters)
    frames = _inputs_for(inputs, port="frames", minimum=1, maximum=_MAX_FRAMES)
    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    executable = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-frames-") as temp_dir:
            frame_count, _, _ = _copy_png_sequence(frames, temp_dir, deadline)
            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-protocol_whitelist", "file,pipe",
                "-threads", "1",
                "-filter_threads", "1", "-filter_complex_threads", "1",
                "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
                "-framerate", "24", "-start_number", "1",
                "-f", "image2", "-i", "frame-%06d.png",
                "-frames:v", str(frame_count), "-t", str(_MAX_SYNTH_DURATION),
                "-an", "-c:v", "mpeg4", "-q:v", "5", "-threads", "1",
                "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1",
            ]
            chunks = _stream_stdout(
                executable,
                arguments,
                cwd=temp_dir,
                deadline=deadline,
                max_bytes=_MAX_VIDEO_OUTPUT_BYTES,
            )
            yield from _validate_mp4_stream(chunks)

    return {"video": output()}


def _parse_decimal(value: Any) -> Decimal | None:
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return None
    if len(str(value)) > 32:
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() and result >= 0 else None


def _bounded_text(value: Any, maximum: int = 128) -> str | None:
    if not isinstance(value, str) or not value or len(value) > maximum:
        return None
    if any(ord(char) < 32 or ord(char) > 126 for char in value):
        return None
    return value


def _probe_document(raw: bytes) -> tuple[bytes, Decimal]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise FFmpegAdapterError("ffprobe n'a pas produit de métadonnées JSON valides.") from exc
    if not isinstance(value, Mapping):
        raise FFmpegAdapterError("La réponse ffprobe n'a pas la forme attendue.")
    format_value = value.get("format")
    streams_value = value.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams_value, list):
        raise FFmpegAdapterError("La réponse ffprobe ne contient pas les sections format et streams.")
    if not 1 <= len(streams_value) <= _MAX_STREAMS:
        raise FFmpegAdapterError("La vidéo doit contenir entre 1 et 8 flux.")

    duration = _parse_decimal(format_value.get("duration"))
    clean_streams: list[dict[str, Any]] = []
    has_video = False
    for item in streams_value:
        if not isinstance(item, Mapping):
            raise FFmpegAdapterError("ffprobe a retourné une entrée de flux invalide.")
        codec_type = _bounded_text(item.get("codec_type"), 32)
        codec_name = _bounded_text(item.get("codec_name"), 64)
        if codec_type is None or codec_name is None:
            raise FFmpegAdapterError("ffprobe a retourné des identifiants de codec invalides.")
        clean: dict[str, Any] = {"type": codec_type, "codec": codec_name}
        if codec_type == "video":
            has_video = True
            width, height = item.get("width"), item.get("height")
            if (
                not isinstance(width, int) or isinstance(width, bool)
                or not isinstance(height, int) or isinstance(height, bool)
                or not 1 <= width <= _MAX_WIDTH
                or not 1 <= height <= _MAX_HEIGHT
            ):
                raise FFmpegAdapterError("Les dimensions vidéo dépassent le profil maximal 1920×1080.")
            clean.update({"width": width, "height": height})
            stream_duration = _parse_decimal(item.get("duration"))
            if duration is None and stream_duration is not None:
                duration = stream_duration
            frame_rate = _bounded_text(item.get("avg_frame_rate"), 32)
            if frame_rate is not None:
                clean["average_frame_rate"] = frame_rate
            frame_count = item.get("nb_frames")
            if isinstance(frame_count, str) and frame_count.isdigit() and len(frame_count) <= 12:
                clean["frame_count"] = int(frame_count)
        clean_streams.append(clean)
    if not has_video:
        raise FFmpegAdapterError("Aucun flux vidéo décodable n'a été détecté.")
    if duration is None or duration > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError("La durée vidéo doit être mesurable et ne pas dépasser 300 secondes.")
    format_name = _bounded_text(format_value.get("format_name"))
    metadata = {
        "format": {"name": format_name or "unknown", "duration_seconds": str(duration)},
        "sampled_at_seconds": str(duration / Decimal(2)),
        "streams": clean_streams,
    }
    encoded = json.dumps(metadata, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(encoded) > _MAX_METADATA_BYTES:
        raise FFmpegAdapterError("Les métadonnées JSON dépassent 1 Mio.")
    return encoded, duration


class _AnalysisState:
    """Owns the single bounded input spool used by two sequential outputs."""

    def __init__(self, source: AdapterInput, deadline: float) -> None:
        self.deadline = deadline
        self.temp = tempfile.TemporaryDirectory(prefix="owow-ffmpeg-analysis-")
        self.directory = self.temp.name
        self.video_path = Path(self.directory) / "input.mp4"
        self.output_count = 0
        self.closed = False
        self.probed = False
        self.duration: Decimal | None = None
        try:
            self._copy_source(source)
        except BaseException:
            self.close()
            raise

    def _copy_source(self, source: AdapterInput) -> None:
        _copy_video_input(source, self.video_path, self.deadline)
        _remaining(self.deadline)

    def _stream(self, chunks: Iterable[bytes]) -> Iterator[bytes]:
        try:
            yield from chunks
        except BaseException:
            self.close()
            raise
        finally:
            self.output_count += 1
            if self.output_count >= 2:
                self.close()

    def metadata(self, ffprobe: str) -> Iterator[bytes]:
        arguments = [
            "-v", "error", "-protocol_whitelist", "file,pipe",
            "-threads", "1",
            "-show_entries",
            "format=format_name,duration:stream=codec_type,codec_name,width,height,avg_frame_rate,duration,nb_frames",
            "-show_format", "-show_streams", "-of", "json", str(self.video_path),
        ]
        raw = b"".join(
            _stream_stdout(
                ffprobe,
                arguments,
                cwd=self.directory,
                deadline=self.deadline,
                max_bytes=_MAX_METADATA_BYTES,
            )
        )
        encoded, duration = _probe_document(raw)
        self.duration = duration
        self.probed = True
        yield encoded

    def sampled_frame(self, ffmpeg: str) -> Iterator[bytes]:
        if not self.probed or self.duration is None:
            raise FFmpegAdapterError("La frame échantillonnée exige le résultat ffprobe validé.")
        timestamp = format(self.duration / Decimal(2), "f")
        arguments = [
            "-nostdin", "-hide_banner", "-loglevel", "error",
            "-protocol_whitelist", "file,pipe",
            "-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1",
            "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT), "-ss", timestamp,
            "-i", str(self.video_path), "-map", "0:v:0",
            "-vf", "scale=w='min(1920,iw)':h='min(1080,ih)':force_original_aspect_ratio=decrease",
            "-frames:v", "1", "-an", "-c:v", "png", "-threads", "1",
            "-f", "image2pipe", "pipe:1",
        ]
        chunks = _stream_stdout(
            ffmpeg,
            arguments,
            cwd=self.directory,
            deadline=self.deadline,
            max_bytes=_MAX_SAMPLE_BYTES,
        )
        yield from _validate_png_stream(chunks)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temp.cleanup()

    def __del__(self) -> None:
        self.close()


def _analyze_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _require_no_parameters(parameters)
    readers = _inputs_for(inputs, port="video", minimum=1, maximum=1)
    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")
    state = _AnalysisState(readers[0], deadline)
    return {
        "metadata": state._stream(state.metadata(ffprobe)),
        "sampled_frame": state._stream(state.sampled_frame(ffmpeg)),
    }


def _validate_scene_cut_parameters(parameters: Mapping[str, Any]) -> tuple[int, int]:
    expected = {"video_stream_index", "threshold_milli"}
    if not isinstance(parameters, Mapping) or set(parameters) != expected:
        raise FFmpegAdapterError(
            "L'analyse de scènes exige exactement video_stream_index et threshold_milli explicites."
        )
    stream_index = parameters["video_stream_index"]
    threshold_milli = parameters["threshold_milli"]
    if (
        type(stream_index) is not int or not 0 <= stream_index < _MAX_STREAMS
        or type(threshold_milli) is not int or not 0 <= threshold_milli <= 100_000
    ):
        raise FFmpegAdapterError(
            "L'index de flux doit être un entier de 0 à 7 et threshold_milli un entier de 0 à 100000."
        )
    return stream_index, threshold_milli


def _scene_cut_decimal(value: Any, *, label: str, maximum: Decimal) -> Decimal:
    if (
        type(value) is not str
        or not 1 <= len(value) <= 32
        or _SCENE_CUT_DECIMAL.fullmatch(value) is None
    ):
        raise FFmpegAdapterError(f"{label} doit être une chaîne décimale finie au format strict.")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise FFmpegAdapterError(f"{label} n'est pas une décimale valide.") from exc
    if not result.is_finite() or result < 0 or result > maximum:
        raise FFmpegAdapterError(f"{label} doit être comprise entre 0 et {maximum}.")
    return result


def _canonical_scene_decimal(value: Decimal) -> str:
    if value == 0:
        return "0"
    encoded = format(value, "f")
    if "." in encoded:
        encoded = encoded.rstrip("0").rstrip(".")
    return encoded or "0"


def _scene_cut_signed_decimal(value: Any, *, label: str) -> Decimal:
    if (
        type(value) is not str
        or not 1 <= len(value) <= 32
        or _SCENE_CUT_SIGNED_DECIMAL.fullmatch(value) is None
    ):
        raise FFmpegAdapterError(f"{label} doit être une chaîne décimale signée finie et bornée.")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise FFmpegAdapterError(f"{label} n'est pas une décimale valide.") from exc
    if not result.is_finite():
        raise FFmpegAdapterError(f"{label} doit être une décimale finie.")
    return result


def _canonical_scene_time_base(value: Any) -> str:
    if type(value) is not str or len(value) > 27:
        raise FFmpegAdapterError("ffprobe n'a pas fourni un time_base rationnel borné.")
    match = _SCENE_CUT_TIME_BASE.fullmatch(value)
    if match is None:
        raise FFmpegAdapterError("Le time_base du flux choisi n'est pas un rationnel positif strict.")
    numerator, denominator = int(match.group(1)), int(match.group(2))
    common = gcd(numerator, denominator)
    if common <= 0:
        raise FFmpegAdapterError("Le time_base du flux choisi est invalide.")
    return f"{numerator // common}/{denominator // common}"


def _scene_cut_source_properties(
    raw: bytes,
    *,
    selected_index: int,
) -> tuple[Decimal, str]:
    value = _strict_ffprobe_json(raw)
    format_value = value.get("format")
    streams = value.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams, list):
        raise FFmpegAdapterError("ffprobe n'a pas fourni le conteneur MP4 et ses flux.")
    if not 1 <= len(streams) <= _MAX_STREAMS:
        raise FFmpegAdapterError("Le MP4 doit contenir de 1 à 8 flux.")

    format_name = _bounded_text(format_value.get("format_name"), 128)
    if format_name is None or "mp4" not in format_name.split(","):
        raise FFmpegAdapterError("ffprobe n'a pas reconnu un conteneur MP4 pris en charge.")
    tags = format_value.get("tags")
    if not isinstance(tags, Mapping):
        raise FFmpegAdapterError("ffprobe n'a pas fourni les marques du conteneur MP4.")
    major_brand = _bounded_text(tags.get("major_brand"), 4)
    compatible_value = tags.get("compatible_brands", "")
    compatible_brands = _bounded_text(compatible_value, 128) if compatible_value else ""
    if major_brand is None or len(major_brand) != 4 or major_brand == "qt  ":
        raise FFmpegAdapterError("Le conteneur QuickTime MOV ou une marque MP4 non reconnue est refusé.")
    if compatible_brands and "," in compatible_brands:
        brand_values = {brand for brand in compatible_brands.split(",") if len(brand) == 4}
    else:
        brand_values = {
            compatible_brands[offset:offset + 4]
            for offset in range(0, len(compatible_brands) - 3, 4)
        }
    if major_brand not in _ISO_MP4_BRANDS and not (brand_values & _ISO_MP4_BRANDS):
        raise FFmpegAdapterError("La marque du conteneur n'appartient pas au profil ISO MP4 accepté.")

    format_duration = _scene_cut_decimal(
        format_value.get("duration"),
        label="La durée du conteneur MP4",
        maximum=_MAX_VIDEO_DURATION,
    )
    if format_duration <= 0:
        raise FFmpegAdapterError("La durée du conteneur MP4 doit être positive.")

    indexes: set[int] = set()
    selected_stream: Mapping[str, Any] | None = None
    for stream in streams:
        if not isinstance(stream, Mapping):
            raise FFmpegAdapterError("ffprobe a fourni une description de flux invalide.")
        index = stream.get("index")
        codec_type = _bounded_text(stream.get("codec_type"), 32)
        if (
            type(index) is not int or not 0 <= index < _MAX_STREAMS
            or index in indexes or codec_type is None
        ):
            raise FFmpegAdapterError("ffprobe a fourni un index global ou un type de flux invalide.")
        indexes.add(index)
        if index == selected_index:
            if codec_type != "video":
                raise FFmpegAdapterError("video_stream_index doit désigner un flux vidéo global.")
            selected_stream = stream
    if selected_stream is None:
        raise FFmpegAdapterError("video_stream_index ne désigne aucun flux MP4 présent.")

    stream_duration = _scene_cut_decimal(
        selected_stream.get("duration"),
        label="La durée du flux vidéo choisi",
        maximum=_MAX_VIDEO_DURATION,
    )
    if stream_duration <= 0:
        raise FFmpegAdapterError("La durée du flux vidéo choisi doit être positive.")
    duration = min(format_duration, stream_duration)
    time_base = _canonical_scene_time_base(selected_stream.get("time_base"))
    return duration, time_base


def _scene_cut_score_milli(value: str) -> int:
    score = _scene_cut_decimal(value, label="Le score scdet", maximum=Decimal("100"))
    sign, digits, exponent = score.as_tuple()
    coefficient = int("".join(str(digit) for digit in digits) or "0")
    scaled_exponent = exponent + 3
    if scaled_exponent >= 0:
        scaled = coefficient * (10 ** scaled_exponent)
    else:
        divisor = 10 ** (-scaled_exponent)
        scaled, remainder = divmod(coefficient, divisor)
        if remainder:
            raise FFmpegAdapterError("Le score scdet ne peut pas être représenté exactement en milli-unités.")
    if sign or not 0 <= scaled <= 100_000:
        raise FFmpegAdapterError("Le score scdet dépasse la plage 0–100.")
    return scaled


def _scene_cut_events(
    raw: bytes,
    *,
    duration: Decimal,
    threshold_milli: int,
    source_time_base: str,
) -> list[dict[str, Any]]:
    if not raw or len(raw) > _SCENE_CUT_CAPTURE_BYTES:
        raise FFmpegAdapterError("La capture FFmpeg est vide ou dépasse 3 Mio.")
    if not raw.endswith(b"\n"):
        raise FFmpegAdapterError("La capture FFmpeg se termine par une ligne tronquée.")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("La capture FFmpeg n'est pas un texte UTF-8 valide.") from exc

    events: list[tuple[Decimal, int]] = []
    frames: list[tuple[int, int, Decimal]] = []
    showinfo_configs: list[tuple[str, str]] = []
    scdet_contexts: set[str] = set()
    showinfo_contexts: set[str] = set()
    candidate_line_bytes = 0
    for line in text.splitlines():
        if "lavfi.scd." not in line:
            if "Parsed_showinfo_" not in line:
                continue

        if "lavfi.scd." in line:
            if len(line.encode("utf-8")) + 1 > _SCENE_CUT_CANDIDATE_LINE_BYTES_MAX:
                raise FFmpegAdapterError("Une ligne événement scdet dépasse sa limite de 256 octets.")
            match = _SCENE_CUT_EVENT_LINE.fullmatch(line)
            if match is None:
                raise FFmpegAdapterError("Une ligne événement scdet est ambiguë, répétée ou tronquée.")
            score_milli = _scene_cut_score_milli(match.group(1))
            if score_milli < threshold_milli:
                raise FFmpegAdapterError("Un événement scdet est inférieur au seuil déclaré.")
            timestamp = _scene_cut_signed_decimal(
                match.group(2),
                label="Le timestamp scdet",
            )
            if timestamp >= duration:
                raise FFmpegAdapterError("Un timestamp scdet dépasse la durée mesurée.")
            if events and timestamp <= events[-1][0]:
                raise FFmpegAdapterError("Les événements scdet ne sont pas strictement ordonnés et uniques.")
            if len(events) >= _SCENE_CUT_CANDIDATES_MAX:
                raise FFmpegAdapterError("La vidéo dépasse la limite de 4096 candidats de scène.")
            events.append((timestamp, score_milli))
            scdet_contexts.add(line[1:line.index("]")])
            candidate_line_bytes += len(line.encode("utf-8")) + 1
            continue

        if "Parsed_showinfo_" not in line:
            continue
        if len(line.encode("utf-8")) + 1 > _SCENE_CUT_CANDIDATE_LINE_BYTES_MAX:
            raise FFmpegAdapterError("Une ligne frame showinfo dépasse sa limite de 256 octets.")
        config_match = _SCENE_CUT_SHOWINFO_CONFIG_LINE.fullmatch(line)
        if config_match is not None:
            config_context, configured_time_base = config_match.groups()
            canonical_time_base = _canonical_scene_time_base(configured_time_base)
            showinfo_configs.append((config_context, canonical_time_base))
            showinfo_contexts.add(config_context)
            continue

        frame_match = _SCENE_CUT_SHOWINFO_FRAME_LINE.fullmatch(line)
        if frame_match is None:
            raise FFmpegAdapterError("Une ligne showinfo est ambiguë, répétée ou tronquée.")
        frame_context, frame_index_text, pts_text, pts_time_text = frame_match.groups()
        frame_index = int(frame_index_text)
        pts = int(pts_text)
        if frame_index != len(frames):
            raise FFmpegAdapterError("Les numéros de frames showinfo ne sont pas consécutifs depuis zéro.")
        if not -(1 << 63) <= pts <= (1 << 63) - 1:
            raise FFmpegAdapterError("Le PTS showinfo dépasse la plage entière signée int64.")
        pts_time = _scene_cut_signed_decimal(pts_time_text, label="Le pts_time showinfo")
        if frames and pts <= frames[-1][1]:
            raise FFmpegAdapterError("Les PTS showinfo sont répétés ou non strictement ordonnés.")
        if len(frames) >= _SCENE_CUT_CANDIDATES_MAX:
            raise FFmpegAdapterError("Showinfo dépasse la limite de 4096 frames candidates.")
        frames.append((frame_index, pts, pts_time))
        showinfo_contexts.add(frame_context)
        candidate_line_bytes += len(line.encode("utf-8")) + 1

    if len(showinfo_configs) != 1:
        raise FFmpegAdapterError("La chaîne showinfo doit produire exactement une configuration time_base.")
    config_context, filter_time_base = showinfo_configs[0]
    if showinfo_contexts != {config_context}:
        raise FFmpegAdapterError("Les lignes showinfo proviennent de contextes de filtre multiples ou ambigus.")
    if _canonical_scene_time_base(source_time_base) != filter_time_base:
        raise FFmpegAdapterError("Le time_base effectif de la chaîne showinfo diffère du flux source.")
    if len(scdet_contexts) > 1:
        raise FFmpegAdapterError("Les événements scdet proviennent de contextes de filtre multiples ou ambigus.")
    if len(events) != len(frames):
        raise FFmpegAdapterError("Le nombre de frames showinfo ne correspond pas au nombre d'événements scdet.")
    if len(raw) - candidate_line_bytes > _SCENE_CUT_NON_EVENT_BYTES_MAX:
        raise FFmpegAdapterError("Les journaux FFmpeg hors événements dépassent leur budget combiné de 1 Mio.")

    time_base_numerator, time_base_denominator = (int(value) for value in source_time_base.split("/", 1))
    duration_numerator, duration_denominator = _decimal_ratio(duration)
    candidates: list[dict[str, Any]] = []
    previous_timestamp: Decimal | None = None
    for (timestamp, score_milli), (_frame_index, pts, pts_time) in zip(events, frames):
        if timestamp != pts_time:
            raise FFmpegAdapterError("Le timestamp scdet ne correspond pas au pts_time showinfo de sa frame.")
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            raise FFmpegAdapterError("Les timestamps d'affichage scdet ne sont pas strictement ordonnés.")
        frame_time_numerator = pts * time_base_numerator
        if frame_time_numerator * duration_denominator >= duration_numerator * time_base_denominator:
            raise FFmpegAdapterError("Le PTS showinfo dépasse la durée mesurée du flux vidéo.")
        candidates.append({
            "timestamp_seconds": _canonical_scene_decimal(timestamp),
            "score_milli": score_milli,
            "pts": pts,
        })
        previous_timestamp = timestamp
    return candidates


def _analyze_scene_cuts_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Return bounded, hash-bound scdet scene markers without derived media."""
    del context
    stream_index, threshold_milli = _validate_scene_cut_parameters(parameters)
    ports = _exact_ports(inputs, {"video"})
    if len(ports["video"]) != 1:
        raise FFmpegAdapterError("L'analyse de scènes exige exactement un MP4 source.")

    deadline = time.monotonic() + _SCENE_CUT_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")
    with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-scene-cuts-") as temp_dir:
        directory = Path(temp_dir)
        video_path = directory / "input.mp4"
        source_hasher = hashlib.sha256()
        source_bytes = _copy_video_input(
            ports["video"][0],
            video_path,
            deadline,
            hasher=source_hasher,
        )
        if source_bytes <= 12:
            raise FFmpegAdapterError("Le MP4 source est vide ou trop court pour son conteneur.")

        probe_arguments = [
            "-nostdin", "-v", "error", "-xerror",
            "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-show_entries",
            "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,time_base,duration",
            "-show_format", "-show_streams", "-of", "json", str(video_path),
        ]
        raw_probe = b"".join(
            _stream_stdout(
                ffprobe,
                probe_arguments,
                cwd=temp_dir,
                deadline=deadline,
                max_bytes=_MAX_METADATA_BYTES,
            )
        )
        duration, time_base = _scene_cut_source_properties(raw_probe, selected_index=stream_index)

        threshold_whole, threshold_fraction = divmod(threshold_milli, 1000)
        threshold_text = f"{threshold_whole}.{threshold_fraction:03d}"
        ffmpeg_arguments = [
            "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats", "-xerror",
            "-protocol_whitelist", "file,pipe", "-threads", "1", "-filter_threads", "1",
            "-copyts", "-i", str(video_path), "-map", f"0:{stream_index}",
            "-an", "-sn", "-dn", "-vf",
            f"scdet=threshold={threshold_text}:metadata=1:sc_pass=1,showinfo=checksum=0",
            "-f", "null", "-",
        ]
        captured = b"".join(
            _stream_stdout(
                ffmpeg,
                ffmpeg_arguments,
                cwd=temp_dir,
                deadline=deadline,
                max_bytes=_SCENE_CUT_CAPTURE_BYTES,
                capture_stderr=True,
            )
        )
        candidates = _scene_cut_events(
            captured,
            duration=duration,
            threshold_milli=threshold_milli,
            source_time_base=time_base,
        )
        report = {
            "schema_version": "1.1.0",
            "source_sha256": source_hasher.hexdigest(),
            "source_duration_seconds": _canonical_scene_decimal(duration),
            "video_stream_index": stream_index,
            "time_base": time_base,
            "threshold_milli": threshold_milli,
            "candidates": candidates,
        }
        try:
            serialized = json.dumps(
                report,
                ensure_ascii=True,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport scdet ne peut pas être encodé en JSON UTF-8.") from exc
        if len(serialized) > _SCENE_CUT_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport scdet dépasse 512 Kio.")
        _remaining(deadline)
        return {"report": (serialized,)}


def _validate_scene_preview_parameters(parameters: Mapping[str, Any]) -> list[int]:
    if not isinstance(parameters, Mapping) or set(parameters) != {"candidate_indexes"}:
        raise FFmpegAdapterError("L'aperçu exige uniquement candidate_indexes explicite.")
    indexes = parameters["candidate_indexes"]
    if type(indexes) is not list or not 1 <= len(indexes) <= _SCENE_PREVIEW_CANDIDATES_MAX:
        raise FFmpegAdapterError("candidate_indexes doit contenir de 1 à 32 indexes explicites.")
    previous = -1
    for index in indexes:
        if type(index) is not int or index < 0 or index <= previous:
            raise FFmpegAdapterError("Les indexes candidats doivent être des entiers exacts, distincts et strictement ordonnés.")
        previous = index
    return indexes


def _read_scene_preview_report(reader: AdapterInput, deadline: float) -> bytes:
    data = bytearray()
    while True:
        _remaining(deadline)
        chunk = _read_chunk(reader, min(_READ_CHUNK, _SCENE_CUT_REPORT_BYTES + 1 - len(data)))
        if not chunk:
            return bytes(data)
        data.extend(chunk)
        if len(data) > _SCENE_CUT_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport scdet dépasse 512 Kio.")


def _strict_scene_preview_json(raw: bytes) -> Mapping[str, Any]:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    def reject_constant(_value: str) -> None:
        raise ValueError("non-finite number")

    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=object_pairs,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FFmpegAdapterError("Le rapport scdet n'est pas un JSON UTF-8 strict valide.") from exc
    if not isinstance(value, Mapping):
        raise FFmpegAdapterError("Le rapport scdet doit être un objet JSON.")
    return value


def _validate_scene_preview_report(
    raw: bytes,
    candidate_indexes: Sequence[int],
) -> tuple[Mapping[str, Any], tuple[Mapping[str, Any], ...]]:
    report = _strict_scene_preview_json(raw)
    expected_fields = {
        "schema_version", "source_sha256", "source_duration_seconds",
        "video_stream_index", "time_base", "threshold_milli", "candidates",
    }
    if set(report) != expected_fields or report.get("schema_version") != "1.1.0":
        raise FFmpegAdapterError("L'aperçu exige la forme fermée d'un rapport scdet J147 schema_version 1.1.0.")
    source_sha256 = report.get("source_sha256")
    if type(source_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}", source_sha256) is None:
        raise FFmpegAdapterError("Le hash source du rapport scdet est invalide.")
    duration_text = report.get("source_duration_seconds")
    duration = _scene_cut_decimal(
        duration_text,
        label="La durée du rapport scdet",
        maximum=_MAX_VIDEO_DURATION,
    )
    if duration <= 0 or _canonical_scene_decimal(duration) != duration_text:
        raise FFmpegAdapterError("La durée du rapport scdet n'est pas canonique ou positive.")
    stream_index = report.get("video_stream_index")
    if type(stream_index) is not int or not 0 <= stream_index < _MAX_STREAMS:
        raise FFmpegAdapterError("L'index de flux du rapport scdet est invalide.")
    time_base = report.get("time_base")
    canonical_time_base = _canonical_scene_time_base(time_base)
    if canonical_time_base != time_base:
        raise FFmpegAdapterError("Le time_base du rapport scdet n'est pas canonique.")
    threshold_milli = report.get("threshold_milli")
    if type(threshold_milli) is not int or not 0 <= threshold_milli <= 100_000:
        raise FFmpegAdapterError("Le seuil du rapport scdet est invalide.")
    candidates = report.get("candidates")
    if type(candidates) is not list or len(candidates) > _SCENE_CUT_CANDIDATES_MAX:
        raise FFmpegAdapterError("La liste de candidats du rapport scdet dépasse sa limite de 4096.")

    previous_pts: int | None = None
    previous_timestamp: Decimal | None = None
    for candidate in candidates:
        if not isinstance(candidate, Mapping) or set(candidate) != {"timestamp_seconds", "score_milli", "pts"}:
            raise FFmpegAdapterError("Un candidat scdet ne respecte pas ses clés fermées v1.1.")
        timestamp_text = candidate.get("timestamp_seconds")
        timestamp = _scene_cut_signed_decimal(timestamp_text, label="Le timestamp d'affichage scdet")
        if _canonical_scene_decimal(timestamp) != timestamp_text or timestamp >= duration:
            raise FFmpegAdapterError("Le timestamp d'affichage scdet n'est pas canonique ou dépasse la durée.")
        score_milli = candidate.get("score_milli")
        if type(score_milli) is not int or not threshold_milli <= score_milli <= 100_000:
            raise FFmpegAdapterError("Le score entier d'un candidat scdet est invalide.")
        pts = candidate.get("pts")
        if type(pts) is not int or not -(1 << 63) <= pts <= (1 << 63) - 1:
            raise FFmpegAdapterError("Le PTS d'un candidat doit être un entier signé int64 exact.")
        if previous_pts is not None and pts <= previous_pts:
            raise FFmpegAdapterError("Les PTS candidats du rapport ne sont pas strictement ordonnés.")
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            raise FFmpegAdapterError("Les timestamps d'affichage des candidats ne sont pas strictement ordonnés.")
        previous_pts = pts
        previous_timestamp = timestamp

    if not candidates or candidate_indexes[-1] >= len(candidates):
        raise FFmpegAdapterError("Un index choisi ne désigne aucun candidat du rapport scdet.")
    selected = tuple(candidates[index] for index in candidate_indexes)
    if any(abs(candidate["pts"]) > _SCENE_PREVIEW_MAX_EXACT_DOUBLE_INT for candidate in selected):
        raise FFmpegAdapterError("Un PTS choisi dépasse la plage exactement représentable par select AVExpr.")
    return report, selected


def _scene_preview_seek_timestamp(pts: int, time_base: str) -> str:
    numerator_text, denominator_text = time_base.split("/", 1)
    numerator, denominator = int(numerator_text), int(denominator_text)
    # Floor at AV_TIME_BASE precision so the demux seek cannot move past the
    # exact source PTS. This remains a hint only; select(pts) is authoritative.
    seek_microseconds = (pts * numerator * 1_000_000) // denominator
    if not -(1 << 63) <= seek_microseconds <= (1 << 63) - 1:
        raise FFmpegAdapterError("Le PTS dépasse la plage signée microseconde du parseur seek FFmpeg.")
    sign = "-" if seek_microseconds < 0 else ""
    whole, fractional = divmod(abs(seek_microseconds), 1_000_000)
    return f"{sign}{whole}.{fractional:06d}"


def _scene_preview_showinfo_pts(raw: bytes, source_time_base: str) -> int:
    if not raw or len(raw) > _SCENE_PREVIEW_LOG_BYTES_PER_FRAME or not raw.endswith(b"\n"):
        raise FFmpegAdapterError("Les journaux showinfo sont absents, tronqués ou trop volumineux.")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("Les journaux FFmpeg ne sont pas en UTF-8 strict.") from exc

    configs: list[tuple[str, str]] = []
    frames: list[tuple[str, int, int]] = []
    for line in text.splitlines():
        if "Parsed_showinfo_" not in line:
            continue
        if len(line.encode("utf-8")) + 1 > 4096:
            raise FFmpegAdapterError("Une ligne showinfo dépasse 4096 octets.")
        config_match = _SCENE_CUT_SHOWINFO_CONFIG_LINE.fullmatch(line)
        if config_match is not None:
            context, time_base = config_match.groups()
            configs.append((context, _canonical_scene_time_base(time_base)))
            continue
        frame_match = _SCENE_CUT_SHOWINFO_FRAME_LINE.fullmatch(line)
        if frame_match is None:
            raise FFmpegAdapterError("Une ligne showinfo est ambiguë ou tronquée.")
        context, frame_index_text, pts_text, _pts_time_text = frame_match.groups()
        frame_index, pts = int(frame_index_text), int(pts_text)
        if frame_index != 0 or not -(1 << 63) <= pts <= (1 << 63) - 1:
            raise FFmpegAdapterError("La frame showinfo n'a pas un index/PTS valide.")
        if abs(pts) > _SCENE_PREVIEW_MAX_EXACT_DOUBLE_INT:
            raise FFmpegAdapterError("Le PTS showinfo dépasse la plage exacte de select AVExpr.")
        frames.append((context, frame_index, pts))

    if len(configs) != 1 or len(frames) != 1:
        raise FFmpegAdapterError("Chaque extraction doit produire une configuration et exactement une frame showinfo.")
    config_context, filter_time_base = configs[0]
    frame_context, _frame_index, pts = frames[0]
    if frame_context != config_context or filter_time_base != source_time_base:
        raise FFmpegAdapterError("Le time_base showinfo ne correspond pas au flux vidéo source.")
    return pts


def _sha256_file(path: Path, *, maximum: int, deadline: float) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    try:
        with path.open("rb") as source:
            while True:
                _remaining(deadline)
                chunk = source.read(_READ_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > maximum:
                    raise FFmpegAdapterError("Une image sélectionnée dépasse 16 Mio.")
                digest.update(chunk)
    except OSError as exc:
        raise FFmpegAdapterError("Une image sélectionnée ne peut pas être hachée.") from exc
    if total < 45:
        raise FFmpegAdapterError("Une image sélectionnée est incomplète.")
    return digest.hexdigest(), total


def _preview_scene_cuts_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, AdapterOutputBatch | Iterable[bytes]]:
    """Return only explicitly selected, exact-PTS PNG previews plus provenance."""
    del context
    candidate_indexes = _validate_scene_preview_parameters(parameters)
    ports = _exact_ports(inputs, {"video", "scene_report"})
    if len(ports["video"]) != 1 or len(ports["scene_report"]) != 1:
        raise FFmpegAdapterError("L'aperçu exige exactement un MP4 et un rapport scdet.")

    deadline = time.monotonic() + _SCENE_PREVIEW_TIMEOUT_SECONDS
    raw_report = _read_scene_preview_report(ports["scene_report"][0], deadline)
    if not raw_report:
        raise FFmpegAdapterError("Le rapport scdet est vide.")
    report, selected_candidates = _validate_scene_preview_report(raw_report, candidate_indexes)
    seek_timestamps = tuple(
        _scene_preview_seek_timestamp(candidate["pts"], report["time_base"])
        for candidate in selected_candidates
    )

    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")
    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(
        prefix="owow-ffmpeg-scene-preview-"
    )
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        video_path = directory / "input.mp4"
        source_hasher = hashlib.sha256()
        source_bytes = _copy_video_input(
            ports["video"][0],
            video_path,
            deadline,
            hasher=source_hasher,
        )
        if source_bytes <= 12:
            raise FFmpegAdapterError("Le MP4 source est vide ou trop court pour son conteneur.")
        source_sha256 = source_hasher.hexdigest()
        if source_sha256 != report["source_sha256"]:
            raise FFmpegAdapterError("Le rapport scdet appartient à des octets MP4 différents.")

        stream_index = report["video_stream_index"]
        probe_arguments = [
            "-nostdin", "-v", "error", "-xerror",
            "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-show_entries",
            "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,time_base,duration,width,height",
            "-show_format", "-show_streams", "-of", "json", str(video_path),
        ]
        raw_probe = b"".join(_stream_stdout(
            ffprobe,
            probe_arguments,
            cwd=str(directory),
            deadline=deadline,
            max_bytes=_MAX_METADATA_BYTES,
        ))
        duration, source_time_base = _scene_cut_source_properties(raw_probe, selected_index=stream_index)
        if duration != _scene_cut_decimal(
            report["source_duration_seconds"],
            label="La durée du rapport scdet",
            maximum=_MAX_VIDEO_DURATION,
        ):
            raise FFmpegAdapterError("La durée mesurée du MP4 ne correspond pas au rapport scdet.")
        if source_time_base != report["time_base"]:
            raise FFmpegAdapterError("Le time_base du flux vidéo courant ne correspond pas au rapport scdet.")
        probe_value = _strict_ffprobe_json(raw_probe)
        matching_streams = [
            stream for stream in probe_value["streams"]
            if isinstance(stream, Mapping) and stream.get("index") == stream_index
        ]
        if len(matching_streams) != 1:
            raise FFmpegAdapterError("ffprobe n'a pas identifié sans ambiguïté le flux vidéo choisi.")
        width, height = matching_streams[0].get("width"), matching_streams[0].get("height")
        if (
            type(width) is not int or type(height) is not int
            or not 1 <= width <= _MAX_WIDTH or not 1 <= height <= _MAX_HEIGHT
        ):
            raise FFmpegAdapterError("Les dimensions source dépassent la limite preview 1920×1080.")

        png_paths: list[Path] = []
        png_records: list[dict[str, Any]] = []
        total_png_bytes = 0
        total_log_bytes = 0
        for index, candidate, seek_timestamp in zip(
            candidate_indexes,
            selected_candidates,
            seek_timestamps,
        ):
            pts = candidate["pts"]
            remaining_total = _SCENE_PREVIEW_TOTAL_BYTES - total_png_bytes
            if remaining_total <= 0 or source_bytes + total_png_bytes >= _SCENE_PREVIEW_TEMP_BYTES:
                raise FFmpegAdapterError("Le lot d'images dépasse son budget de stockage temporaire.")
            candidate_directory = directory / f"candidate-{index:04d}"
            candidate_directory.mkdir(mode=0o700)
            select_expression = f"eq(pts\\,{pts})"
            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats", "-xerror",
                "-protocol_whitelist", "file,pipe", "-threads", "1", "-filter_threads", "1",
                "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
                "-copyts", "-seek_timestamp", "1", "-accurate_seek",
                "-ss", seek_timestamp, "-t", "3", "-i", str(video_path),
                "-map", f"0:{stream_index}", "-an", "-sn", "-dn",
                "-vf", f"select={select_expression},showinfo=checksum=0",
                "-fps_mode", "passthrough", "-frames:v", "2",
                "-pix_fmt", "rgb24", "-c:v", "png", "-threads", "1",
                "-f", "image2pipe", "pipe:1",
            ]
            stderr_capture = bytearray()
            output = _stream_stdout_bounded_stderr(
                ffmpeg,
                arguments,
                cwd=str(candidate_directory),
                deadline=deadline,
                max_stdout_bytes=min(_SCENE_PREVIEW_FRAME_BYTES, remaining_total),
                max_stderr_bytes=_SCENE_PREVIEW_LOG_BYTES_PER_FRAME,
                stderr_capture=stderr_capture,
            )
            local_limit = min(_SCENE_PREVIEW_FRAME_BYTES, remaining_total)
            paths, dimensions, staged_bytes = _stage_png_sequence(
                output,
                candidate_directory,
                source_bytes=source_bytes + total_png_bytes,
                deadline=deadline,
                expected_count=1,
                max_frame_bytes=_SCENE_PREVIEW_FRAME_BYTES,
                max_total_bytes=local_limit,
                max_width=_MAX_WIDTH,
                max_height=_MAX_WIDTH,
                max_pixels=_MAX_WIDTH * _MAX_HEIGHT,
                require_rgb24_8bit=True,
                max_staging_bytes=_SCENE_PREVIEW_TEMP_BYTES,
            )
            actual_pts = _scene_preview_showinfo_pts(bytes(stderr_capture), source_time_base)
            if actual_pts != pts:
                raise FFmpegAdapterError("Le PTS showinfo extrait diffère du PTS exact demandé.")
            if len(paths) != 1 or staged_bytes > remaining_total:
                raise FFmpegAdapterError("Le lot PNG ne correspond pas au candidat sélectionné.")
            image_sha256, image_bytes = _sha256_file(
                paths[0],
                maximum=_SCENE_PREVIEW_FRAME_BYTES,
                deadline=deadline,
            )
            total_png_bytes += image_bytes
            total_log_bytes += len(stderr_capture)
            if total_png_bytes > _SCENE_PREVIEW_TOTAL_BYTES or total_log_bytes > _SCENE_PREVIEW_LOG_BYTES_MAX:
                raise FFmpegAdapterError("Le lot dépasse son budget d'images ou de journaux.")
            png_paths.append(paths[0])
            png_records.append({
                "candidate_index": index,
                "pts": pts,
                "image_sha256": image_sha256,
                "width_px": dimensions[0],
                "height_px": dimensions[1],
            })

        result_report = {
            "schema_version": "1.0.0",
            "source_sha256": source_sha256,
            "scene_report_sha256": hashlib.sha256(raw_report).hexdigest(),
            "video_stream_index": stream_index,
            "time_base": source_time_base,
            "candidate_indexes": candidate_indexes,
            "frames": png_records,
        }
        try:
            serialized_report = json.dumps(
                result_report,
                ensure_ascii=True,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport d'aperçus ne peut pas être encodé en JSON UTF-8.") from exc
        if len(serialized_report) > _SCENE_PREVIEW_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport d'aperçus dépasse 256 Kio.")
        _remaining(deadline)
        lease = _PNGSequenceLease(temporary, png_paths, deadline)
        temporary = None
        return {
            "frames": AdapterOutputBatch(tuple(lease.stream(path) for path in png_paths)),
            "report": (serialized_report,),
        }
    finally:
        if temporary is not None:
            temporary.cleanup()


def _read_scene_interval_input(
    reader: AdapterInput,
    *,
    maximum: int,
    deadline: float,
    label: str,
) -> bytes:
    data = bytearray()
    while True:
        _remaining(deadline)
        chunk = _read_chunk(reader, min(_READ_CHUNK, maximum + 1 - len(data)))
        if not chunk:
            return bytes(data)
        data.extend(chunk)
        if len(data) > maximum:
            raise FFmpegAdapterError(f"{label} dépasse sa limite d'octets.")


def _validate_scene_interval_scene_report(raw: bytes) -> Mapping[str, Any]:
    report = _strict_scene_preview_json(raw)
    expected_fields = {
        "schema_version", "source_sha256", "source_duration_seconds",
        "video_stream_index", "time_base", "threshold_milli", "candidates",
    }
    if set(report) != expected_fields or report.get("schema_version") != "1.1.0":
        raise FFmpegAdapterError("Le catalogue exige le rapport J147 fermé schema_version 1.1.0.")
    source_sha256 = report.get("source_sha256")
    if type(source_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}", source_sha256) is None:
        raise FFmpegAdapterError("Le hash source du rapport J147 est invalide.")
    duration_text = report.get("source_duration_seconds")
    duration = _scene_cut_decimal(
        duration_text,
        label="La durée du rapport J147",
        maximum=_MAX_VIDEO_DURATION,
    )
    if duration <= 0 or _canonical_scene_decimal(duration) != duration_text:
        raise FFmpegAdapterError("La durée du rapport J147 n'est pas canonique ou positive.")
    stream_index = report.get("video_stream_index")
    if type(stream_index) is not int or not 0 <= stream_index < _MAX_STREAMS:
        raise FFmpegAdapterError("L'index de flux global du rapport J147 est invalide.")
    time_base = report.get("time_base")
    if _canonical_scene_time_base(time_base) != time_base:
        raise FFmpegAdapterError("Le time_base du rapport J147 n'est pas canonique.")
    threshold_milli = report.get("threshold_milli")
    if type(threshold_milli) is not int or not 0 <= threshold_milli <= 100_000:
        raise FFmpegAdapterError("Le seuil du rapport J147 est invalide.")
    candidates = report.get("candidates")
    if type(candidates) is not list or not 1 <= len(candidates) <= _SCENE_CUT_CANDIDATES_MAX:
        raise FFmpegAdapterError("Le rapport J147 doit contenir de 1 à 4096 candidats.")

    previous_pts: int | None = None
    previous_timestamp: Decimal | None = None
    for candidate in candidates:
        if not isinstance(candidate, Mapping) or set(candidate) != {"timestamp_seconds", "score_milli", "pts"}:
            raise FFmpegAdapterError("Un candidat J147 ne respecte pas ses clés fermées v1.1.")
        timestamp_text = candidate.get("timestamp_seconds")
        timestamp = _scene_cut_signed_decimal(timestamp_text, label="Le timestamp d'affichage J147")
        if _canonical_scene_decimal(timestamp) != timestamp_text or timestamp >= duration:
            raise FFmpegAdapterError("Un timestamp d'affichage J147 n'est pas canonique ou dépasse la durée.")
        score_milli = candidate.get("score_milli")
        if type(score_milli) is not int or not threshold_milli <= score_milli <= 100_000:
            raise FFmpegAdapterError("Un score entier du rapport J147 est invalide.")
        pts = candidate.get("pts")
        if type(pts) is not int or not _SCENE_INTERVALS_INT64_MIN <= pts <= _SCENE_INTERVALS_INT64_MAX:
            raise FFmpegAdapterError("Un PTS J147 doit être un int64 signé exact.")
        if previous_pts is not None and pts <= previous_pts:
            raise FFmpegAdapterError("Les PTS du rapport J147 ne sont pas strictement ordonnés.")
        if previous_timestamp is not None and timestamp <= previous_timestamp:
            raise FFmpegAdapterError("Les timestamps d'affichage J147 ne sont pas strictement ordonnés.")
        previous_pts = pts
        previous_timestamp = timestamp
    return report


def _validate_scene_interval_preview_report(
    raw: bytes,
    *,
    scene_report: Mapping[str, Any],
    scene_report_sha256: str,
) -> tuple[Mapping[str, Any], tuple[Mapping[str, Any], ...]]:
    report = _strict_scene_preview_json(raw)
    expected_fields = {
        "schema_version", "source_sha256", "scene_report_sha256", "video_stream_index",
        "time_base", "candidate_indexes", "frames",
    }
    if set(report) != expected_fields or report.get("schema_version") != "1.0.0":
        raise FFmpegAdapterError("Le catalogue exige le rapport d'aperçus fermé J148 schema_version 1.0.0.")
    source_sha256 = report.get("source_sha256")
    if type(source_sha256) is not str or source_sha256 != scene_report.get("source_sha256"):
        raise FFmpegAdapterError("Le rapport J148 ne référence pas le hash source du rapport J147.")
    if type(report.get("scene_report_sha256")) is not str or report.get("scene_report_sha256") != scene_report_sha256:
        raise FFmpegAdapterError("Le rapport J148 ne référence pas les octets exacts du rapport J147.")
    if (
        type(report.get("video_stream_index")) is not int
        or report.get("video_stream_index") != scene_report.get("video_stream_index")
    ):
        raise FFmpegAdapterError("L'index vidéo global des rapports J147 et J148 diffère.")
    if (
        type(report.get("time_base")) is not str
        or report.get("time_base") != scene_report.get("time_base")
    ):
        raise FFmpegAdapterError("Le time_base des rapports J147 et J148 diffère.")

    candidate_indexes = report.get("candidate_indexes")
    frames = report.get("frames")
    if (
        type(candidate_indexes) is not list
        or not 1 <= len(candidate_indexes) <= _SCENE_PREVIEW_CANDIDATES_MAX
        or type(frames) is not list
        or len(frames) != len(candidate_indexes)
    ):
        raise FFmpegAdapterError("Les indexes et frames du rapport J148 doivent former un lot de 1 à 32.")
    previous_index = -1
    verified_frames: list[Mapping[str, Any]] = []
    candidates = scene_report["candidates"]
    for index, frame in zip(candidate_indexes, frames):
        if type(index) is not int or index < 0 or index <= previous_index or index >= len(candidates):
            raise FFmpegAdapterError("Les indexes J148 doivent être zéro-based, valides et strictement ordonnés.")
        expected_frame_fields = {"candidate_index", "pts", "image_sha256", "width_px", "height_px"}
        if not isinstance(frame, Mapping) or set(frame) != expected_frame_fields:
            raise FFmpegAdapterError("Une frame du rapport J148 ne respecte pas ses clés fermées.")
        candidate = candidates[index]
        if (
            type(frame.get("candidate_index")) is not int
            or frame.get("candidate_index") != index
            or type(frame.get("pts")) is not int
            or frame.get("pts") != candidate["pts"]
        ):
            raise FFmpegAdapterError("L'index/PTS d'une preview J148 ne correspond pas au candidat J147.")
        image_sha256 = frame.get("image_sha256")
        if type(image_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}", image_sha256) is None:
            raise FFmpegAdapterError("Le hash d'une image déclarée dans J148 est invalide.")
        width, height = frame.get("width_px"), frame.get("height_px")
        if (
            type(width) is not int or type(height) is not int
            or not 1 <= width <= _MAX_WIDTH or not 1 <= height <= _MAX_WIDTH
            or width * height > _MAX_WIDTH * _MAX_HEIGHT
        ):
            raise FFmpegAdapterError("Les dimensions déclarées d'une preview J148 sont hors profil.")
        if abs(candidate["pts"]) > _SCENE_PREVIEW_MAX_EXACT_DOUBLE_INT:
            raise FFmpegAdapterError("Le PTS preview dépasse la plage exacte attestée par J148.")
        verified_frames.append(frame)
        previous_index = index
    return report, tuple(verified_frames)


def _validate_scene_interval_png(
    reader: AdapterInput,
    *,
    deadline: float,
    maximum_bytes: int,
) -> tuple[str, int, int, int]:
    """Hash and structurally validate one PNG in bounded memory without staging it."""
    digest = hashlib.sha256()
    total = 0

    def read_exact(amount: int) -> bytes:
        nonlocal total
        if amount < 0 or amount > _READ_CHUNK:
            raise FFmpegAdapterError("Une longueur de chunk PNG J149 est invalide.")
        if amount > maximum_bytes - total:
            raise FFmpegAdapterError("Une preview PNG dépasserait son budget d'octets restant.")
        parts: list[bytes] = []
        remaining = amount
        while remaining:
            _remaining(deadline)
            chunk = _read_chunk(reader, min(remaining, _READ_CHUNK))
            if not chunk:
                raise FFmpegAdapterError("Une preview PNG J148 est tronquée.")
            total += len(chunk)
            if total > maximum_bytes:
                raise FFmpegAdapterError("Une preview PNG J148 dépasse 16 Mio.")
            digest.update(chunk)
            parts.append(chunk)
            remaining -= len(chunk)
        return b"".join(parts)

    signature = read_exact(len(_PNG_SIGNATURE))
    if signature != _PNG_SIGNATURE:
        raise FFmpegAdapterError("Une preview J148 n'a pas une signature PNG valide.")
    dimensions: tuple[int, int] | None = None
    first_chunk = True
    saw_idat = False
    idat_closed = False
    idat_bytes = 0
    saw_iend = False
    while not saw_iend:
        _remaining(deadline)
        chunk_header = read_exact(8)
        length = int.from_bytes(chunk_header[:4], "big")
        chunk_type = chunk_header[4:8]
        if any(not (65 <= byte <= 90 or 97 <= byte <= 122) for byte in chunk_type):
            raise FFmpegAdapterError("Une preview PNG contient un type de chunk invalide.")
        if total + length + 4 > maximum_bytes:
            raise FFmpegAdapterError("Une preview PNG dépasserait 16 Mio.")
        if first_chunk:
            if chunk_type != b"IHDR" or length != 13:
                raise FFmpegAdapterError("Chaque preview PNG doit commencer par un IHDR valide.")
        elif chunk_type == b"IHDR":
            raise FFmpegAdapterError("Une preview PNG contient plusieurs chunks IHDR.")
        if chunk_type in {b"acTL", b"fcTL", b"fdAT"}:
            raise FFmpegAdapterError("Les PNG animés ne sont pas pris en charge.")
        if saw_idat and chunk_type != b"IDAT":
            idat_closed = True
        if chunk_type == b"IDAT" and idat_closed:
            raise FFmpegAdapterError("Les chunks IDAT de la preview PNG ne sont pas contigus.")
        if chunk_type == b"IEND" and length != 0:
            raise FFmpegAdapterError("Le chunk IEND PNG doit être vide.")

        checksum = zlib.crc32(chunk_type)
        if chunk_type == b"IHDR":
            data = read_exact(13)
            dimensions = _check_png_header(
                signature + chunk_header + data,
                max_width=_MAX_WIDTH,
                max_height=_MAX_WIDTH,
                max_pixels=_MAX_WIDTH * _MAX_HEIGHT,
                require_rgb24_8bit=True,
            )
            checksum = zlib.crc32(data, checksum)
        else:
            remaining = length
            while remaining:
                block = read_exact(min(_READ_CHUNK, remaining))
                checksum = zlib.crc32(block, checksum)
                remaining -= len(block)
            if chunk_type == b"IDAT":
                saw_idat = True
                idat_bytes += length
        crc_bytes = read_exact(4)
        if int.from_bytes(crc_bytes, "big") != (checksum & 0xFFFFFFFF):
            raise FFmpegAdapterError("La CRC d'une preview PNG J148 est invalide.")
        if chunk_type == b"IEND":
            if not saw_idat or idat_bytes == 0:
                raise FFmpegAdapterError("La preview PNG ne contient pas de données image complètes.")
            saw_iend = True
        first_chunk = False

    if dimensions is None or total < 45:
        raise FFmpegAdapterError("La preview PNG est incomplète.")
    _remaining(deadline)
    if _read_chunk(reader, 1):
        raise FFmpegAdapterError("Une preview PNG contient des octets après IEND.")
    return digest.hexdigest(), dimensions[0], dimensions[1], total


def _scene_interval_source_properties(
    raw: bytes,
    *,
    selected_index: int,
) -> tuple[Decimal, str, int, int, int, int]:
    duration, time_base = _scene_cut_source_properties(raw, selected_index=selected_index)
    value = _strict_ffprobe_json(raw)
    streams = value.get("streams")
    if not isinstance(streams, list):
        raise FFmpegAdapterError("ffprobe n'a pas retourné la liste des flux vidéo.")
    matches = [
        stream for stream in streams
        if isinstance(stream, Mapping) and stream.get("index") == selected_index
    ]
    if len(matches) != 1:
        raise FFmpegAdapterError("ffprobe n'a pas identifié sans ambiguïté le flux vidéo global.")
    stream = matches[0]
    start_pts = stream.get("start_pts")
    duration_ts = stream.get("duration_ts")
    if type(start_pts) is not int or not _SCENE_INTERVALS_INT64_MIN <= start_pts <= _SCENE_INTERVALS_INT64_MAX:
        raise FFmpegAdapterError("ffprobe doit fournir un start_pts entier signé int64 exact.")
    if (
        type(duration_ts) is not int or not 1 <= duration_ts <= _SCENE_INTERVALS_INT64_MAX
    ):
        raise FFmpegAdapterError("ffprobe doit fournir un duration_ts positif int64 exact.")
    stream_end_pts = start_pts + duration_ts
    if not _SCENE_INTERVALS_INT64_MIN <= stream_end_pts <= _SCENE_INTERVALS_INT64_MAX:
        raise FFmpegAdapterError("start_pts + duration_ts dépasse la plage PTS int64 du flux.")
    if _canonical_scene_time_base(stream.get("time_base")) != time_base:
        raise FFmpegAdapterError("Le time_base du flux choisi n'est pas cohérent avec ffprobe.")
    width, height = stream.get("width"), stream.get("height")
    if (
        type(width) is not int or type(height) is not int
        or not 1 <= width <= _MAX_WIDTH or not 1 <= height <= _MAX_HEIGHT
    ):
        raise FFmpegAdapterError("Les dimensions vidéo source dépassent le profil 1920×1080.")
    return duration, time_base, start_pts, duration_ts, width, height


def _catalog_scene_intervals_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Return exact, hash-bound scene intervals without modifying or rendering media."""
    del context
    _require_no_parameters(parameters)
    ports = _exact_ports(inputs, {"video", "scene_report", "preview_report", "previews"})
    if (
        len(ports["video"]) != 1
        or len(ports["scene_report"]) != 1
        or len(ports["preview_report"]) != 1
        or not 1 <= len(ports["previews"]) <= _SCENE_PREVIEW_CANDIDATES_MAX
    ):
        raise FFmpegAdapterError("J149 exige un MP4, deux rapports et 1 à 32 PNGs d'aperçu.")

    deadline = time.monotonic() + _SCENE_INTERVALS_TIMEOUT_SECONDS
    raw_scene_report = _read_scene_interval_input(
        ports["scene_report"][0],
        maximum=_SCENE_CUT_REPORT_BYTES,
        deadline=deadline,
        label="Le rapport J147",
    )
    raw_preview_report = _read_scene_interval_input(
        ports["preview_report"][0],
        maximum=_SCENE_PREVIEW_REPORT_BYTES,
        deadline=deadline,
        label="Le rapport J148",
    )
    scene_report_sha256 = hashlib.sha256(raw_scene_report).hexdigest()
    preview_report_sha256 = hashlib.sha256(raw_preview_report).hexdigest()
    scene_report = _validate_scene_interval_scene_report(raw_scene_report)
    preview_report, preview_frames = _validate_scene_interval_preview_report(
        raw_preview_report,
        scene_report=scene_report,
        scene_report_sha256=scene_report_sha256,
    )
    if len(ports["previews"]) != len(preview_frames):
        raise FFmpegAdapterError("Le nombre de PNGs ne correspond pas au rapport d'aperçus J148.")

    ffprobe = _resolve_binary("ffprobe")
    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(
        prefix="owow-ffmpeg-scene-intervals-"
    )
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        video_path = directory / "input.mp4"
        source_hasher = hashlib.sha256()
        source_bytes = _copy_video_input(
            ports["video"][0],
            video_path,
            deadline,
            hasher=source_hasher,
        )
        if source_bytes <= 12:
            raise FFmpegAdapterError("Le MP4 source est vide ou trop court pour son conteneur.")
        source_sha256 = source_hasher.hexdigest()
        if source_sha256 != scene_report["source_sha256"] or source_sha256 != preview_report["source_sha256"]:
            raise FFmpegAdapterError("Les rapports J147/J148 ne correspondent pas aux octets exacts du MP4.")

        stream_index = scene_report["video_stream_index"]
        probe_arguments = [
            "-nostdin", "-v", "error", "-xerror",
            "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-show_entries",
            "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,time_base,duration,duration_ts,start_pts,width,height",
            "-show_format", "-show_streams", "-of", "json", str(video_path),
        ]
        raw_probe = b"".join(_stream_stdout(
            ffprobe,
            probe_arguments,
            cwd=str(directory),
            deadline=deadline,
            max_bytes=_MAX_METADATA_BYTES,
        ))
        source_duration, time_base, stream_start_pts, stream_duration_ts, _width, _height = (
            _scene_interval_source_properties(raw_probe, selected_index=stream_index)
        )
        scene_duration = _scene_cut_decimal(
            scene_report["source_duration_seconds"],
            label="La durée du rapport J147",
            maximum=_MAX_VIDEO_DURATION,
        )
        if source_duration != scene_duration:
            raise FFmpegAdapterError("La durée MP4 mesurée ne correspond pas au rapport J147.")
        if time_base != scene_report["time_base"] or time_base != preview_report["time_base"]:
            raise FFmpegAdapterError("Le time_base ffprobe diffère des rapports J147/J148.")
        stream_end_pts = stream_start_pts + stream_duration_ts
        candidates = scene_report["candidates"]
        for candidate in candidates:
            if not stream_start_pts <= candidate["pts"] < stream_end_pts:
                raise FFmpegAdapterError("Un candidat J147 se trouve hors de la plage PTS du flux mesuré.")

        intervals: list[dict[str, Any]] = []
        total_preview_bytes = 0
        for frame_record, preview_reader in zip(preview_frames, ports["previews"]):
            candidate_index = frame_record["candidate_index"]
            start_pts = candidates[candidate_index]["pts"]
            if candidate_index + 1 < len(candidates):
                end_pts_exclusive = candidates[candidate_index + 1]["pts"]
            else:
                end_pts_exclusive = stream_end_pts
            if not _SCENE_INTERVALS_INT64_MIN <= end_pts_exclusive <= _SCENE_INTERVALS_INT64_MAX:
                raise FFmpegAdapterError("Une borne PTS de fin dépasse l'int64 exact du flux.")
            duration_pts = end_pts_exclusive - start_pts
            if not 1 <= duration_pts <= _SCENE_INTERVALS_UINT64_MAX:
                raise FFmpegAdapterError("La durée PTS de l'intervalle est vide ou dépasse uint64 exact.")

            remaining_preview_bytes = _SCENE_PREVIEW_TOTAL_BYTES - total_preview_bytes
            if remaining_preview_bytes <= 0:
                raise FFmpegAdapterError("Les previews PNG cumulées dépassent 128 Mio.")
            image_sha256, width, height, image_bytes = _validate_scene_interval_png(
                preview_reader,
                deadline=deadline,
                maximum_bytes=min(_SCENE_PREVIEW_FRAME_BYTES, remaining_preview_bytes),
            )
            if image_sha256 != frame_record["image_sha256"]:
                raise FFmpegAdapterError("Le hash PNG ne correspond pas à la preview déclarée par J148.")
            if width != frame_record["width_px"] or height != frame_record["height_px"]:
                raise FFmpegAdapterError("Les dimensions PNG réelles diffèrent de celles du rapport J148.")
            total_preview_bytes += image_bytes
            if total_preview_bytes > _SCENE_PREVIEW_TOTAL_BYTES:
                raise FFmpegAdapterError("Les previews PNG cumulées dépassent 128 Mio.")
            intervals.append({
                "candidate_index": candidate_index,
                "start_pts": start_pts,
                "end_pts_exclusive": end_pts_exclusive,
                "duration_pts": duration_pts,
                "preview_sha256": image_sha256,
                "width_px": width,
                "height_px": height,
            })

        total_input_bytes = source_bytes + len(raw_scene_report) + len(raw_preview_report) + total_preview_bytes
        if total_input_bytes > _SCENE_INTERVALS_INPUT_BYTES:
            raise FFmpegAdapterError("Les entrées J149 cumulées dépassent le cap global déclaré.")
        result = {
            "schema_version": "1.0.0",
            "source_sha256": source_sha256,
            "scene_report_sha256": scene_report_sha256,
            "preview_report_sha256": preview_report_sha256,
            "video_stream_index": stream_index,
            "time_base": time_base,
            "stream_start_pts": stream_start_pts,
            "stream_duration_ts": stream_duration_ts,
            "intervals": intervals,
        }
        try:
            serialized = json.dumps(
                result,
                ensure_ascii=True,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le catalogue d'intervalles ne peut pas être encodé en JSON UTF-8.") from exc
        if len(serialized) > _SCENE_INTERVALS_REPORT_BYTES:
            raise FFmpegAdapterError("Le catalogue d'intervalles dépasse 256 Kio.")
        _remaining(deadline)
        return {"report": (serialized,)}
    finally:
        if temporary is not None:
            temporary.cleanup()


def _validate_scene_clip_parameters(parameters: Mapping[str, Any]) -> list[int]:
    if not isinstance(parameters, Mapping) or set(parameters) != {"candidate_indexes"}:
        raise FFmpegAdapterError("L'extraction de clips exige uniquement candidate_indexes explicite.")
    indexes = parameters["candidate_indexes"]
    if type(indexes) is not list or not 1 <= len(indexes) <= _SCENE_CLIP_CANDIDATES_MAX:
        raise FFmpegAdapterError("candidate_indexes doit contenir de 1 à 32 indexes explicites.")
    previous = -1
    for index in indexes:
        if type(index) is not int or index < 0 or index <= previous:
            raise FFmpegAdapterError("Les indexes candidats doivent être des entiers exacts, distincts et strictement croissants.")
        previous = index
    return list(indexes)


def _validate_scene_clip_interval_report(raw: bytes) -> tuple[Mapping[str, Any], tuple[Mapping[str, Any], ...]]:
    report = _strict_scene_preview_json(raw)
    expected_fields = {
        "schema_version", "source_sha256", "scene_report_sha256", "preview_report_sha256",
        "video_stream_index", "time_base", "stream_start_pts", "stream_duration_ts", "intervals",
    }
    if set(report) != expected_fields or report.get("schema_version") != "1.0.0":
        raise FFmpegAdapterError("L'extraction exige le catalogue fermé J149 schema_version 1.0.0.")
    for key in ("source_sha256", "scene_report_sha256", "preview_report_sha256"):
        value = report.get(key)
        if type(value) is not str or re.fullmatch(r"[0-9a-f]{64}", value) is None:
            raise FFmpegAdapterError(f"Le hash {key} du catalogue J149 est invalide.")
    stream_index = report.get("video_stream_index")
    if type(stream_index) is not int or not 0 <= stream_index < _MAX_STREAMS:
        raise FFmpegAdapterError("L'index de flux global du catalogue J149 est invalide.")
    time_base = report.get("time_base")
    if _canonical_scene_time_base(time_base) != time_base:
        raise FFmpegAdapterError("Le time_base du catalogue J149 n'est pas canonique.")
    stream_start_pts = report.get("stream_start_pts")
    stream_duration_ts = report.get("stream_duration_ts")
    if type(stream_start_pts) is not int or not _SCENE_INTERVALS_INT64_MIN <= stream_start_pts <= _SCENE_INTERVALS_INT64_MAX:
        raise FFmpegAdapterError("stream_start_pts doit être un int64 signé exact.")
    if type(stream_duration_ts) is not int or not 1 <= stream_duration_ts <= _SCENE_INTERVALS_INT64_MAX:
        raise FFmpegAdapterError("stream_duration_ts doit être un int64 positif exact.")
    stream_end_pts = stream_start_pts + stream_duration_ts
    if not _SCENE_INTERVALS_INT64_MIN <= stream_end_pts <= _SCENE_INTERVALS_INT64_MAX:
        raise FFmpegAdapterError("La plage PTS du catalogue J149 dépasse int64.")

    intervals_value = report.get("intervals")
    if type(intervals_value) is not list or not 1 <= len(intervals_value) <= _SCENE_CLIP_CANDIDATES_MAX:
        raise FFmpegAdapterError("Le catalogue J149 doit contenir de 1 à 32 intervalles.")
    validated: list[Mapping[str, Any]] = []
    previous_index = -1
    previous_start: int | None = None
    previous_end: int | None = None
    for interval in intervals_value:
        if not isinstance(interval, Mapping) or set(interval) != {
            "candidate_index", "start_pts", "end_pts_exclusive", "duration_pts",
            "preview_sha256", "width_px", "height_px",
        }:
            raise FFmpegAdapterError("Un intervalle J149 ne respecte pas ses clés fermées.")
        candidate_index = interval.get("candidate_index")
        start_pts = interval.get("start_pts")
        end_pts = interval.get("end_pts_exclusive")
        duration_pts = interval.get("duration_pts")
        if type(candidate_index) is not int or not 0 <= candidate_index < _SCENE_CUT_CANDIDATES_MAX or candidate_index <= previous_index:
            raise FFmpegAdapterError("Les indexes des intervalles J149 doivent être valides et strictement ordonnés.")
        if (
            type(start_pts) is not int or not _SCENE_INTERVALS_INT64_MIN <= start_pts <= _SCENE_INTERVALS_INT64_MAX
            or type(end_pts) is not int or not _SCENE_INTERVALS_INT64_MIN <= end_pts <= _SCENE_INTERVALS_INT64_MAX
        ):
            raise FFmpegAdapterError("Les bornes d'intervalle J149 doivent être des int64 exacts.")
        if type(duration_pts) is not int or not 1 <= duration_pts <= _SCENE_INTERVALS_UINT64_MAX:
            raise FFmpegAdapterError("duration_pts doit être un uint64 strictement positif.")
        if end_pts - start_pts != duration_pts or not stream_start_pts <= start_pts < end_pts <= stream_end_pts:
            raise FFmpegAdapterError("Les bornes/durée de l'intervalle J149 sont incohérentes avec le flux source.")
        if previous_start is not None and start_pts <= previous_start:
            raise FFmpegAdapterError("Les intervalles J149 ne sont pas strictement ordonnés.")
        if previous_end is not None and start_pts < previous_end:
            raise FFmpegAdapterError("Les intervalles J149 se chevauchent.")
        preview_sha256 = interval.get("preview_sha256")
        if type(preview_sha256) is not str or re.fullmatch(r"[0-9a-f]{64}", preview_sha256) is None:
            raise FFmpegAdapterError("Le hash de preview J149 est invalide.")
        width, height = interval.get("width_px"), interval.get("height_px")
        if (
            type(width) is not int or type(height) is not int
            or not 1 <= width <= _MAX_WIDTH or not 1 <= height <= _MAX_WIDTH
            or width * height > _MAX_WIDTH * _MAX_HEIGHT
        ):
            raise FFmpegAdapterError("Les dimensions de preview J149 sont hors profil.")
        validated.append(interval)
        previous_index, previous_start, previous_end = candidate_index, start_pts, end_pts
    return report, tuple(validated)


def _preflight_scene_clip_capabilities(ffmpeg: str, cwd: str, deadline: float) -> None:
    encoders = _ffmpeg_listing(ffmpeg, "-encoders", cwd, deadline)
    has_mpeg4 = any(
        len(fields := line.split()) >= 2 and fields[0].startswith("V") and fields[1] == "mpeg4"
        for line in encoders.splitlines()
    )
    if not has_mpeg4:
        raise FFmpegAdapterError("L'encodeur natif mpeg4 requis pour le profil J150 est absent.")
    muxers = _ffmpeg_listing(ffmpeg, "-muxers", cwd, deadline)
    if not any(
        len(fields := line.split()) >= 2 and fields[0] == "E" and fields[1] == "mp4"
        for line in muxers.splitlines()
    ):
        raise FFmpegAdapterError("Le muxer MP4 requis pour le profil J150 est absent.")


def _scene_clip_seek_values(start_pts: int, duration_pts: int, time_base: str) -> tuple[str, str]:
    if abs(start_pts) > _SCENE_CLIP_MAX_EXACT_DOUBLE_INT or duration_pts > _SCENE_CLIP_MAX_EXACT_DOUBLE_INT:
        raise FFmpegAdapterError("L'intervalle dépasse la précision entière garantie par le profil de filtre J150.")
    numerator_text, denominator_text = time_base.split("/", 1)
    numerator, denominator = int(numerator_text), int(denominator_text)
    seek_us = (start_pts * numerator * _SCENE_CLIP_AV_TIME_BASE) // denominator
    if not -_SCENE_CLIP_AV_TIME_BASE_INT64_MAX - 1 <= seek_us <= _SCENE_CLIP_AV_TIME_BASE_INT64_MAX:
        raise FFmpegAdapterError("Le seek J150 dépasse l'entier AV_TIME_BASE signé int64.")
    duration_numerator = duration_pts * numerator * _SCENE_CLIP_AV_TIME_BASE
    duration_us = (duration_numerator + denominator - 1) // denominator + _SCENE_CLIP_AV_TIME_BASE
    if not 0 < duration_us <= 301 * _SCENE_CLIP_AV_TIME_BASE:
        raise FFmpegAdapterError("La fenêtre de lecture J150 dépasse la durée source bornée de 301 secondes.")

    def format_us(value: int) -> str:
        sign = "-" if value < 0 else ""
        whole, fraction = divmod(abs(value), _SCENE_CLIP_AV_TIME_BASE)
        return f"{sign}{whole}.{fraction:06d}"

    return format_us(seek_us), format_us(duration_us)


def _validate_scene_clip_output_probe(raw: bytes) -> tuple[str, int, int, str]:
    value = _strict_ffprobe_json(raw)
    container = value.get("format")
    container_name = container.get("format_name") if isinstance(container, Mapping) else None
    if type(container_name) is not str or "mp4" not in container_name.split(","):
        raise FFmpegAdapterError("La sortie J150 n'est pas reconnue comme conteneur MP4.")
    streams = value.get("streams")
    if type(streams) is not list or len(streams) != 1 or not isinstance(streams[0], Mapping):
        raise FFmpegAdapterError("Chaque clip J150 doit contenir exactement un flux vidéo et aucun audio/sous-titre.")
    stream = streams[0]
    if stream.get("codec_type") != "video" or stream.get("codec_name") != "mpeg4":
        raise FFmpegAdapterError("Le flux clip J150 ne correspond pas au codec mpeg4 déclaré.")
    if stream.get("pix_fmt") != "yuv420p":
        raise FFmpegAdapterError("Le flux clip J150 n'utilise pas le format yuv420p déclaré.")
    start_pts = stream.get("start_pts")
    if type(start_pts) is not int or start_pts != 0:
        raise FFmpegAdapterError("Le premier PTS de sortie J150 doit être exactement zéro.")
    time_base = stream.get("time_base")
    canonical_time_base = _canonical_scene_time_base(time_base)
    width, height = stream.get("width"), stream.get("height")
    if (
        type(width) is not int or type(height) is not int
        or not 1 <= width <= _MAX_WIDTH or not 1 <= height <= _MAX_WIDTH
        or width * height > _MAX_WIDTH * _MAX_HEIGHT
    ):
        raise FFmpegAdapterError("Les dimensions mesurées du clip J150 dépassent le profil de preview.")
    return canonical_time_base, width, height, "mpeg4"


def _validate_scene_clip_filter_probe(raw: bytes, *, source_time_base: str, expected_pts: int) -> None:
    try:
        lines = raw.decode("utf-8", errors="strict").splitlines()
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("Le journal showinfo J150 n'est pas UTF-8 strict.") from exc
    configs: list[tuple[str, str]] = []
    frames: list[tuple[str, int, int]] = []
    for line in lines:
        if "Parsed_showinfo_" not in line:
            continue
        if len(line.encode("utf-8")) + 1 > 256:
            raise FFmpegAdapterError("Une ligne showinfo J150 dépasse 256 octets.")
        config_match = _SCENE_CUT_SHOWINFO_CONFIG_LINE.fullmatch(line)
        if config_match is not None:
            context, time_base = config_match.groups()
            configs.append((context, _canonical_scene_time_base(time_base)))
            continue
        frame_match = _SCENE_CUT_SHOWINFO_FRAME_LINE.fullmatch(line)
        if frame_match is None:
            raise FFmpegAdapterError("Une ligne showinfo J150 est ambiguë ou tronquée.")
        context, index_text, pts_text, pts_time_text = frame_match.groups()
        frame_index, pts = int(index_text), int(pts_text)
        _scene_cut_signed_decimal(pts_time_text, label="Le pts_time showinfo J150")
        if not _SCENE_INTERVALS_INT64_MIN <= pts <= _SCENE_INTERVALS_INT64_MAX:
            raise FFmpegAdapterError("Le PTS showinfo J150 dépasse int64 signé.")
        frames.append((context, frame_index, pts))
    if len(configs) != 1 or len(frames) != 1:
        raise FFmpegAdapterError("Le préflight J150 exige une config time_base et une frame showinfo exactes.")
    config_context, filter_time_base = configs[0]
    frame_context, frame_index, frame_pts = frames[0]
    if config_context != frame_context or frame_index != 0:
        raise FFmpegAdapterError("La ligne showinfo J150 ne correspond pas à sa configuration de filtre.")
    if filter_time_base != source_time_base:
        raise FFmpegAdapterError("Le time_base effectif du pad FFmpeg diffère du time_base source J149.")
    if frame_pts != expected_pts:
        raise FFmpegAdapterError("Le seek J150 n'a pas préservé exactement le PTS de départ demandé.")


def _stage_scene_clip(
    chunks: Iterable[bytes],
    path: Path,
    *,
    maximum_bytes: int,
    deadline: float,
) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    validated_chunks = _validate_mp4_stream(chunks)
    try:
        with path.open("xb") as target:
            for chunk in validated_chunks:
                _remaining(deadline)
                total += len(chunk)
                if total > maximum_bytes:
                    raise FFmpegAdapterError("Une sortie MP4 J150 dépasse son plafond de taille.")
                digest.update(chunk)
                target.write(chunk)
    except OSError as exc:
        raise FFmpegAdapterError("Un clip MP4 ne peut pas être stagé dans le budget temporaire.") from exc
    if total < 32:
        raise FFmpegAdapterError("Le clip MP4 J150 est vide ou tronqué.")
    try:
        if path.stat().st_size != total:
            raise FFmpegAdapterError("La taille du clip MP4 a changé après son staging.")
    except OSError as exc:
        raise FFmpegAdapterError("La taille du clip MP4 stagé ne peut pas être vérifiée.") from exc
    return digest.hexdigest(), total


class _SceneClipBatchLease:
    """Keep the complete, verified clip batch alive until every artifact is read."""

    def __init__(
        self,
        temporary: tempfile.TemporaryDirectory,
        records: Sequence[Mapping[str, Any]],
        deadline: float,
    ) -> None:
        self.temporary = temporary
        self.records = tuple(records)
        self.remaining = len(self.records)
        self.deadline = deadline
        self.closed = False

    def stream(self, path: Path, record: Mapping[str, Any]) -> "_SceneClipBatchStream":
        return _SceneClipBatchStream(self, path, record)

    def mark_complete(self) -> None:
        if self.closed:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self.close()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temporary.cleanup()

    def __del__(self) -> None:
        self.close()


class _SceneClipBatchStream:
    """Recheck output size and hash while a completed MP4 batch is staged."""

    def __init__(self, lease: _SceneClipBatchLease, path: Path, record: Mapping[str, Any]) -> None:
        self.lease = lease
        self.path = path
        self.record = record
        self.source: Any = None
        self.total = 0
        self.digest = hashlib.sha256()
        self.closed = False
        self.completed = False

    def __iter__(self) -> "_SceneClipBatchStream":
        return self

    def __next__(self) -> bytes:
        if self.closed:
            raise StopIteration
        if self.lease.closed:
            self.close()
            raise FFmpegAdapterError("Le staging du lot J150 a été fermé avant lecture complète.")
        try:
            if self.source is None:
                expected_size = self.record["output_bytes"]
                if self.path.stat().st_size != expected_size or expected_size > _SCENE_CLIP_OUTPUT_BYTES_PER_CLIP:
                    raise FFmpegAdapterError("La taille d'un clip J150 a changé ou dépasse son plafond.")
                self.source = self.path.open("rb")
            _remaining(self.lease.deadline)
            chunk = self.source.read(_READ_CHUNK)
        except OSError as exc:
            self.close()
            raise FFmpegAdapterError("Un clip J150 temporaire ne peut pas être lu.") from exc
        except BaseException:
            self.close()
            raise
        if chunk:
            self.total += len(chunk)
            if self.total > self.record["output_bytes"]:
                self.close()
                raise FFmpegAdapterError("Un clip J150 dépasse la taille validée pendant son staging.")
            self.digest.update(chunk)
            return chunk
        if self.total != self.record["output_bytes"] or self.digest.hexdigest() != self.record["output_sha256"]:
            self.close()
            raise FFmpegAdapterError("Le hash ou la taille d'un clip J150 a changé pendant son staging.")
        self.completed = True
        self.close()
        raise StopIteration

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self.source is not None:
                self.source.close()
        finally:
            if self.completed:
                self.lease.mark_complete()
            else:
                self.lease.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def _render_scene_interval_clips_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, AdapterOutputBatch | Iterable[bytes]]:
    """Encode independently reviewable MP4 proxies for explicit J149 intervals.

    Source PTS ranges are trimmed exactly. `setpts` then rebases each encoded
    proxy to zero; source and J149 artifacts remain immutable. The lossy MPEG-4
    output is never a mastering source: its report maps the requested source
    interval to a measured proxy but does not promise source-equivalent frame
    count or exact output-end coverage. A future final render must use the
    original MP4 and the catalog PTS ranges, never these proxies.
    """
    del context
    candidate_indexes = _validate_scene_clip_parameters(parameters)
    ports = _exact_ports(inputs, {"video", "interval_report"})
    if len(ports["video"]) != 1 or len(ports["interval_report"]) != 1:
        raise FFmpegAdapterError("J150 exige un MP4 et un catalogue d'intervalles J149.")

    deadline = time.monotonic() + _SCENE_CLIP_TIMEOUT_SECONDS
    raw_report = _read_scene_interval_input(
        ports["interval_report"][0],
        maximum=_SCENE_CLIP_REPORT_INPUT_BYTES,
        deadline=deadline,
        label="Le catalogue J149",
    )
    if not raw_report:
        raise FFmpegAdapterError("Le catalogue J149 est vide.")
    report_sha256 = hashlib.sha256(raw_report).hexdigest()
    interval_report, intervals = _validate_scene_clip_interval_report(raw_report)
    interval_by_index = {interval["candidate_index"]: interval for interval in intervals}
    if any(index not in interval_by_index for index in candidate_indexes):
        raise FFmpegAdapterError("Chaque index demandé doit exister dans le catalogue J149.")
    selected_intervals = tuple(interval_by_index[index] for index in candidate_indexes)

    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")
    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(prefix="owow-ffmpeg-scene-clips-")
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        video_path = directory / "source.mp4"
        source_hasher = hashlib.sha256()
        source_bytes = _copy_video_input(ports["video"][0], video_path, deadline, hasher=source_hasher)
        if source_bytes <= 12:
            raise FFmpegAdapterError("Le MP4 source est vide ou trop court pour son conteneur.")
        source_sha256 = source_hasher.hexdigest()
        if source_sha256 != interval_report["source_sha256"]:
            raise FFmpegAdapterError("Le catalogue J149 ne correspond pas aux octets exacts du MP4 source.")

        probe_arguments = [
            "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-show_entries",
            "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,time_base,duration,duration_ts,start_pts,width,height",
            "-show_format", "-show_streams", "-of", "json", str(video_path),
        ]
        raw_probe = b"".join(_stream_stdout(
            ffprobe, probe_arguments, cwd=str(directory), deadline=deadline, max_bytes=_MAX_METADATA_BYTES,
        ))
        duration, time_base, stream_start_pts, stream_duration_ts, _source_width, _source_height = (
            _scene_interval_source_properties(raw_probe, selected_index=interval_report["video_stream_index"])
        )
        if (
            time_base != interval_report["time_base"]
            or stream_start_pts != interval_report["stream_start_pts"]
            or stream_duration_ts != interval_report["stream_duration_ts"]
        ):
            raise FFmpegAdapterError("Le flux/time_base/PTS mesuré ne correspond pas au catalogue J149.")
        if duration <= 0 or duration > _MAX_VIDEO_DURATION:
            raise FFmpegAdapterError("La durée mesurée du MP4 sort du profil vidéo J149.")

        clip_jobs: list[tuple[Mapping[str, Any], str, str]] = []
        for interval in selected_intervals:
            start_pts = interval["start_pts"]
            end_pts = interval["end_pts_exclusive"]
            if abs(end_pts) > _SCENE_CLIP_MAX_EXACT_DOUBLE_INT:
                raise FFmpegAdapterError("La borne end_pts_exclusive dépasse la précision exacte du profil setpts.")
            seek_text, input_duration_text = _scene_clip_seek_values(
                start_pts, interval["duration_pts"], time_base,
            )
            clip_jobs.append((interval, seek_text, input_duration_text))

        _preflight_scene_clip_capabilities(ffmpeg, str(directory), deadline)
        total_output_bytes = 0
        total_log_bytes = 0
        output_paths: list[Path] = []
        output_records: list[dict[str, Any]] = []
        for interval, seek_text, input_duration_text in clip_jobs:
            _remaining(deadline)
            start_pts = interval["start_pts"]
            end_pts = interval["end_pts_exclusive"]
            duration_pts = interval["duration_pts"]
            remaining_output_bytes = _SCENE_CLIP_OUTPUT_BYTES_TOTAL - total_output_bytes
            output_limit = min(_SCENE_CLIP_OUTPUT_BYTES_PER_CLIP, remaining_output_bytes)
            if output_limit < 32:
                raise FFmpegAdapterError("Le budget agrégé des clips MP4 J150 est épuisé.")
            remaining_log_bytes = _SCENE_CLIP_LOG_BYTES_TOTAL - total_log_bytes
            log_limit = min(_SCENE_CLIP_LOG_BYTES_PER_PROCESS, remaining_log_bytes)
            if log_limit <= 0:
                raise FFmpegAdapterError("Le budget cumulé des journaux FFmpeg J150 est épuisé.")

            output_path = directory / f"clip-{interval['candidate_index']:04d}.mp4"
            filter_graph = (
                f"[0:{interval_report['video_stream_index']}]split=2[clip_source][probe_source];"
                f"[probe_source]trim=start_pts={start_pts}:end_pts={end_pts},"
                "select=eq(n\\,0),showinfo=checksum=0[probe];"
                f"[clip_source]trim=start_pts={start_pts}:end_pts={end_pts},"
                "setpts=PTS-STARTPTS,format=pix_fmts=yuv420p[clip]"
            )
            ffmpeg_arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats", "-xerror",
                "-protocol_whitelist", "file,pipe",
                "-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1",
                "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
                "-copyts", "-seek_timestamp", "1", "-accurate_seek", "-ss", seek_text,
                "-t", input_duration_text, "-autorotate", "-i", str(video_path),
                "-filter_complex", filter_graph,
                "-map", "[probe]", "-frames:v", "1", "-f", "null", os.devnull,
                "-map", "[clip]", "-fps_mode", "passthrough", "-an", "-sn", "-dn",
                "-c:v", "mpeg4", "-q:v", "5", "-bf", "0", "-threads", "1",
                "-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1",
            ]
            stderr_capture = bytearray()
            bounded_output = _stream_stdout_bounded_stderr(
                ffmpeg,
                ffmpeg_arguments,
                cwd=str(directory),
                deadline=deadline,
                max_stdout_bytes=output_limit,
                max_stderr_bytes=log_limit,
                stderr_capture=stderr_capture,
            )
            output_sha256, output_bytes = _stage_scene_clip(
                bounded_output,
                output_path,
                maximum_bytes=output_limit,
                deadline=deadline,
            )
            _validate_scene_clip_filter_probe(
                bytes(stderr_capture),
                source_time_base=time_base,
                expected_pts=start_pts,
            )
            total_output_bytes += output_bytes
            total_log_bytes += len(stderr_capture)
            output_probe_arguments = [
                "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-show_entries",
                "format=format_name:stream=index,codec_type,codec_name,pix_fmt,time_base,start_pts,width,height",
                "-show_format", "-show_streams", "-of", "json", str(output_path),
            ]
            raw_output_probe = b"".join(_stream_stdout(
                ffprobe,
                output_probe_arguments,
                cwd=str(directory),
                deadline=deadline,
                max_bytes=_SCENE_CLIP_PROBE_BYTES,
            ))
            output_time_base, width, height, video_codec = _validate_scene_clip_output_probe(raw_output_probe)
            output_records.append({
                "candidate_index": interval["candidate_index"],
                "start_pts": start_pts,
                "end_pts_exclusive": end_pts,
                "duration_pts": duration_pts,
                "output_sha256": output_sha256,
                "output_bytes": output_bytes,
                "timestamp_origin": _SCENE_CLIP_TIMESTAMP_ORIGIN,
                "width_px": width,
                "height_px": height,
                "output_time_base": output_time_base,
                "output_start_pts": 0,
                "video_codec": video_codec,
                "pixel_format": "yuv420p",
            })
            output_paths.append(output_path)

        if total_output_bytes > _SCENE_CLIP_OUTPUT_BYTES_TOTAL:
            raise FFmpegAdapterError("Les sorties MP4 J150 dépassent 512 Mio au total.")
        result = {
            "schema_version": "1.0.0",
            "source_sha256": source_sha256,
            "interval_report_sha256": report_sha256,
            "scene_report_sha256": interval_report["scene_report_sha256"],
            "preview_report_sha256": interval_report["preview_report_sha256"],
            "video_stream_index": interval_report["video_stream_index"],
            "time_base": time_base,
            "encoding_profile": _SCENE_CLIP_ENCODING_PROFILE,
            "timestamp_origin": _SCENE_CLIP_TIMESTAMP_ORIGIN,
            "candidate_indexes": candidate_indexes,
            "clips": output_records,
        }
        try:
            serialized_report = json.dumps(
                result, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport J150 ne peut pas être encodé en JSON UTF-8 strict.") from exc
        if len(serialized_report) > _SCENE_CLIP_REPORT_OUTPUT_BYTES:
            raise FFmpegAdapterError("Le rapport J150 dépasse 256 Kio.")
        _remaining(deadline)
        lease = _SceneClipBatchLease(temporary, output_records, deadline)
        temporary = None
        return {
            "clips": AdapterOutputBatch(tuple(lease.stream(path, record) for path, record in zip(output_paths, output_records))),
            "report": (serialized_report,),
        }
    finally:
        if temporary is not None:
            temporary.cleanup()


def _j153_fields(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    if not isinstance(value, Mapping) or set(value) != expected:
        raise FFmpegAdapterError(f"Les champs de {label} ne correspondent pas au format fermé J153.")


def _j153_int(value: Any, minimum: int, maximum: int, label: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FFmpegAdapterError(f"{label} doit être un entier exact dans la plage déclarée.")
    return value


def _j153_hash(value: Any, label: str) -> str:
    if type(value) is not str or _J153_SHA256.fullmatch(value) is None:
        raise FFmpegAdapterError(f"{label} doit être un SHA-256 minuscule de 64 caractères hexadécimaux.")
    return value


def _j153_text(value: Any, maximum: int, label: str) -> str:
    if type(value) is not str or not 1 <= len(value) <= maximum or not value.isascii():
        raise FFmpegAdapterError(f"{label} doit être une chaîne ASCII non vide et bornée.")
    return value


def _j153_validate_parameters(parameters: Mapping[str, Any]) -> dict[str, Any]:
    expected = {
        "profile_id", "width_px", "height_px", "fps_num", "fps_den",
        "pixel_format", "fit_mode", "gap_color",
    }
    if not isinstance(parameters, Mapping) or set(parameters) != expected:
        raise FFmpegAdapterError("J153 exige le profil, les dimensions, le FPS, le pixel format, le fit et la couleur explicitement.")
    if parameters["profile_id"] != _J153_PROFILE_ID:
        raise FFmpegAdapterError("Le profil J153 n'est pas disponible dans cette version du plugin.")
    width = _j153_int(parameters["width_px"], 160, _MAX_WIDTH, "width_px")
    height = _j153_int(parameters["height_px"], 90, _MAX_HEIGHT, "height_px")
    if width % 2 or height % 2:
        raise FFmpegAdapterError("Les dimensions yuv420p doivent être paires.")
    fps_num = _j153_int(parameters["fps_num"], 1, 30_000, "fps_num")
    fps_den = _j153_int(parameters["fps_den"], 1, 1001, "fps_den")
    if gcd(fps_num, fps_den) != 1 or fps_num < fps_den or fps_num > 30 * fps_den:
        raise FFmpegAdapterError("Le FPS doit être une fraction réduite comprise entre 1 et 30 images/seconde.")
    if parameters["pixel_format"] != _J153_VIDEO_PIX_FMT:
        raise FFmpegAdapterError("Le profil J153 prend uniquement en charge yuv420p SDR BT.709.")
    if parameters["fit_mode"] != "contain":
        raise FFmpegAdapterError("J153 utilise uniquement contain avec padding; aucun crop n'est pris en charge.")
    gap_color = parameters["gap_color"]
    if type(gap_color) is not str or re.fullmatch(r"#[0-9A-F]{6}", gap_color) is None:
        raise FFmpegAdapterError("gap_color doit être une couleur explicite canonique #RRGGBB majuscule sans canal alpha.")
    return {
        "profile_id": _J153_PROFILE_ID,
        "width_px": width,
        "height_px": height,
        "fps_num": fps_num,
        "fps_den": fps_den,
        "pixel_format": _J153_VIDEO_PIX_FMT,
        "fit_mode": "contain",
        "gap_color": gap_color,
    }


def _j153_ratio(numerator: int, denominator: int, unit: str) -> dict[str, str]:
    if denominator <= 0:
        raise FFmpegAdapterError("Un dénominateur de rapport J153 doit être strictement positif.")
    common = gcd(abs(numerator), denominator)
    numerator //= common
    denominator //= common
    return {"numerator": str(numerator), "denominator": str(denominator), "unit": unit}


def _j153_round_nonnegative(numerator: int, denominator: int) -> int:
    if numerator < 0 or denominator <= 0:
        raise FFmpegAdapterError("Une frontière J153 ne peut être quantifiée qu'à partir d'un temps non négatif.")
    quotient, remainder = divmod(numerator, denominator)
    return quotient + (1 if remainder * 2 >= denominator else 0)


def _j153_wav_metrics(path: Path, *, expected_hash: str, deadline: float) -> dict[str, int | str]:
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or path.is_symlink():
            raise FFmpegAdapterError("L'audio J145 doit être un WAV PCM16 temporaire régulier.")
        with path.open("rb") as source:
            header = source.read(44)
        if len(header) != 44 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise FFmpegAdapterError("L'audio J145 doit être un WAV RIFF/WAVE PCM16 classique.")
        if int.from_bytes(header[4:8], "little") != before.st_size - 8:
            raise FFmpegAdapterError("La taille RIFF ne correspond pas au WAV J145 complet.")
        if header[12:16] != b"fmt " or int.from_bytes(header[16:20], "little") != 16:
            raise FFmpegAdapterError("Le WAV J145 doit utiliser l'unique chunk fmt PCM classique de 16 octets.")
        format_tag, channels, sample_rate, byte_rate, block_align, bits = struct.unpack("<HHIIHH", header[20:36])
        if format_tag != 1 or bits != 16 or channels not in (1, 2):
            raise FFmpegAdapterError("Le WAV J145 doit contenir du PCM16 mono ou stéréo.")
        if not 8000 <= sample_rate <= 192000:
            raise FFmpegAdapterError("La fréquence d'entrée J145 doit être comprise entre 8 et 192 kHz.")
        expected_align = channels * 2
        if block_align != expected_align or byte_rate != sample_rate * expected_align:
            raise FFmpegAdapterError("Le WAV J145 a des champs byte-rate ou block-align incohérents.")
        if header[36:40] != b"data":
            raise FFmpegAdapterError("Le profil J153 refuse tout chunk WAV additionnel ou non canonique.")
        data_bytes = int.from_bytes(header[40:44], "little")
        if (
            before.st_size != 44 + data_bytes or data_bytes <= 0
            or data_bytes > _J153_WAV_BYTES - 44 or data_bytes % expected_align
        ):
            raise FFmpegAdapterError("Le WAV J145 est tronqué, vide, hors limite ou sans frames PCM complètes.")
        frame_count = data_bytes // expected_align
        if frame_count > sample_rate * _J153_AUDIO_DURATION_MAX_SECONDS:
            raise FFmpegAdapterError("L'audio J145 dépasse la durée maximale de 300 secondes.")
        _remaining(deadline)
        digest, hashed_bytes = _sha256_file(path, maximum=_J153_WAV_BYTES, deadline=deadline)
        after = path.lstat()
        if digest != expected_hash:
            raise FFmpegAdapterError("Le WAV J145 a changé après son hashage.")
        if hashed_bytes != before.st_size or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            raise FFmpegAdapterError("Le WAV J145 a changé pendant sa validation.")
    except OSError as exc:
        raise FFmpegAdapterError("Le WAV J145 ne peut pas être validé depuis son staging temporaire.") from exc
    return {
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "pcm_frame_count": frame_count,
        "pcm_data_bytes": data_bytes,
        "wav_bytes": before.st_size,
        "duration_numerator": frame_count,
        "duration_denominator": sample_rate,
    }


def _j153_validate_normalization_report(
    raw: bytes,
    *,
    wav_sha256: str,
    wav: Mapping[str, Any],
) -> tuple[dict[str, Any], str]:
    if not raw or len(raw) > _J153_NORMALIZATION_REPORT_BYTES:
        raise FFmpegAdapterError("Le rapport de normalisation J145 est vide ou dépasse 4 Kio.")
    report_sha256 = hashlib.sha256(raw).hexdigest()
    report = _strict_ffprobe_json(raw)
    _j153_fields(
        report,
        {
            "schema_version", "source_sha256", "source_report_sha256", "output_wav_sha256",
            "source_duration_seconds", "channels", "sample_rate_hz", "metric_scale", "targets",
            "normalization_type", "metrics",
        },
        "rapport de normalisation J145",
    )
    if report["schema_version"] != "1.0.0":
        raise FFmpegAdapterError("J153 exige le rapport de normalisation J145 version 1.0.0.")
    source_aac_sha256 = _j153_hash(report["source_sha256"], "Le hash AAC source du rapport J145")
    _j153_hash(report["source_report_sha256"], "Le hash du rapport R128 amont J145")
    if _j153_hash(report["output_wav_sha256"], "Le hash WAV du rapport J145") != wav_sha256:
        raise FFmpegAdapterError("Le rapport J145 ne lie pas les octets exacts du WAV PCM16 fourni.")
    if report["normalization_type"] != "linear" or report["metric_scale"] != "centi":
        raise FFmpegAdapterError("J153 accepte uniquement un rapport J145 linéaire en unités centi.")
    if type(report["channels"]) is not int or report["channels"] != wav["channels"]:
        raise FFmpegAdapterError("Les canaux du rapport J145 ne correspondent pas au WAV.")
    if type(report["sample_rate_hz"]) is not int or report["sample_rate_hz"] != wav["sample_rate_hz"]:
        raise FFmpegAdapterError("La cadence du rapport J145 ne correspond pas au WAV.")
    duration_text = report["source_duration_seconds"]
    duration = _strict_duration_string(duration_text, label="La durée AAC liée au rapport J145")
    if duration > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError("La durée source du rapport J145 dépasse 300 secondes.")
    # This decimal is report metadata only. Exact playback duration below is
    # always derived from PCM frame_count / sample_rate_hz, never this string.
    targets = report["targets"]
    _j153_fields(targets, {"target_i_centi_lufs", "target_lra_centi_lu", "target_tp_centi_dbtp"}, "cibles J145")
    ranges = {
        "target_i_centi_lufs": (-7000, -500),
        "target_lra_centi_lu": (100, 5000),
        "target_tp_centi_dbtp": (-900, 0),
    }
    for key, (minimum, maximum) in ranges.items():
        _j153_int(targets[key], minimum, maximum, f"J145 {key}")
    metrics = report["metrics"]
    _j153_fields(
        metrics,
        {"output_i", "output_lra", "output_tp", "output_thresh", "target_offset"},
        "métriques J145",
    )
    metric_ranges = {
        "output_i": (-10000, 10000),
        "output_lra": (0, 10000),
        "output_tp": (-10000, 10000),
        "output_thresh": (-10000, 10000),
        "target_offset": (-10000, 10000),
    }
    for key, (minimum, maximum) in metric_ranges.items():
        _j153_int(metrics[key], minimum, maximum, f"J145 {key}")
    return dict(report), report_sha256


def _j153_validate_transcript(raw: bytes) -> tuple[Mapping[str, Any], int, str]:
    if not raw or len(raw) > _J153_TRANSCRIPT_BYTES:
        raise FFmpegAdapterError("Le transcript est vide ou dépasse 1 Mio.")
    digest = hashlib.sha256(raw).hexdigest()
    transcript = _strict_scene_preview_json(raw)
    _j153_fields(transcript, {"schema_version", "duration_ms", "segments"}, "transcript")
    if transcript["schema_version"] != "1.0.0":
        raise FFmpegAdapterError("J153 exige le transcript owow-audio-transcript-v1 version 1.0.0.")
    duration_ms = _j153_int(transcript["duration_ms"], 0, 359_999_999, "duration_ms du transcript")
    segments = transcript["segments"]
    if type(segments) is not list or len(segments) > 4096:
        raise FFmpegAdapterError("Le transcript doit contenir au plus 4096 segments.")
    previous_end = 0
    total_words = 0
    for segment in segments:
        if not isinstance(segment, Mapping):
            raise FFmpegAdapterError("Chaque segment transcript doit être un objet.")
        allowed = {"start_ms", "end_ms", "text", "words", "speaker_id", "confidence_ppm"}
        if not {"start_ms", "end_ms", "text"}.issubset(segment) or not set(segment).issubset(allowed):
            raise FFmpegAdapterError("Les champs du segment transcript sont incomplets ou inconnus.")
        start = _j153_int(segment["start_ms"], 0, duration_ms, "Début de segment")
        end = _j153_int(segment["end_ms"], 0, duration_ms, "Fin de segment")
        if start >= end or start < previous_end:
            raise FFmpegAdapterError("Les segments transcript doivent être positifs, ordonnés et non chevauchants.")
        text = segment["text"]
        if type(text) is not str or not text:
            raise FFmpegAdapterError("Le texte d'un segment transcript doit être non vide.")
        previous_end = end
        if "speaker_id" in segment and (type(segment["speaker_id"]) is not str or not segment["speaker_id"]):
            raise FFmpegAdapterError("speaker_id doit être une chaîne non vide lorsqu'il est présent.")
        if "confidence_ppm" in segment:
            _j153_int(segment["confidence_ppm"], 0, 1_000_000, "Confiance du segment")
        if "words" not in segment:
            continue
        words = segment["words"]
        if type(words) is not list or len(words) > 4096:
            raise FFmpegAdapterError("Un tableau words dépasse le plafond 4096.")
        total_words += len(words)
        if total_words > 4096:
            raise FFmpegAdapterError("Le transcript dépasse 4096 annotations de mots cumulées.")
        previous_word_end = start
        for word in words:
            if not isinstance(word, Mapping):
                raise FFmpegAdapterError("Chaque annotation words doit être un objet.")
            word_allowed = {"start_ms", "end_ms", "text", "confidence_ppm"}
            if not {"start_ms", "end_ms", "text"}.issubset(word) or not set(word).issubset(word_allowed):
                raise FFmpegAdapterError("Les champs d'une annotation de mot sont incomplets ou inconnus.")
            word_start = _j153_int(word["start_ms"], start, end, "Début de mot")
            word_end = _j153_int(word["end_ms"], start, end, "Fin de mot")
            if word_start >= word_end or word_start < previous_word_end:
                raise FFmpegAdapterError("Les mots doivent être positifs, ordonnés et contenus dans leur segment.")
            if type(word["text"]) is not str or not word["text"]:
                raise FFmpegAdapterError("Le texte d'un mot doit être non vide.")
            previous_word_end = word_end
            if "confidence_ppm" in word:
                _j153_int(word["confidence_ppm"], 0, 1_000_000, "Confiance du mot")
    return transcript, duration_ms, digest


def _j153_validate_source_probe(raw: bytes, *, source: Mapping[str, Any]) -> dict[str, Any]:
    stream_index = _j153_int(source["video_stream_index"], 0, _MAX_STREAMS - 1, "Index de flux J152")
    duration, time_base, start_pts, duration_ts, width, height = _scene_interval_source_properties(
        raw, selected_index=stream_index,
    )
    if time_base != source["time_base"]:
        raise FFmpegAdapterError("Le time_base ffprobe diffère du catalogue J149/plan J152.")
    value = _strict_ffprobe_json(raw)
    stream_matches = [
        stream for stream in value["streams"]
        if isinstance(stream, Mapping) and stream.get("index") == stream_index
    ]
    if len(stream_matches) != 1:
        raise FFmpegAdapterError("ffprobe n'a pas identifié le flux J153 sans ambiguïté.")
    stream = stream_matches[0]
    pixel_format = _j153_text(stream.get("pix_fmt"), 32, "pixel_format source")
    color_primaries = _j153_text(stream.get("color_primaries"), 32, "color_primaries source")
    color_transfer = _j153_text(stream.get("color_transfer"), 32, "color_transfer source")
    color_space = _j153_text(stream.get("color_space"), 32, "color_space source")
    color_range = _j153_text(stream.get("color_range"), 16, "color_range source")
    field_order = _j153_text(stream.get("field_order"), 32, "field_order source")
    sample_aspect_ratio = _j153_text(stream.get("sample_aspect_ratio"), 32, "sample_aspect_ratio source")
    if sample_aspect_ratio != "1:1":
        raise FFmpegAdapterError("J153 refuse les sources anamorphiques ou sans SAR explicite 1:1.")
    if color_primaries != _J153_COLOR_NAME or color_transfer != _J153_COLOR_NAME or color_space != _J153_COLOR_NAME:
        raise FFmpegAdapterError("J153 refuse les sources HDR, BT.601 ou sans tags BT.709 explicites; aucun retag n'est tenté.")
    if field_order != "progressive":
        raise FFmpegAdapterError("J153 exige une vidéo explicitement progressive; le désentrelacement est hors profil.")
    if pixel_format not in _J153_ALLOWED_SOURCE_PIX_FMTS:
        raise FFmpegAdapterError("Le pixel format source n'appartient pas à la whitelist 8 bits SDR BT.709.")
    if color_range not in {"tv", "pc"}:
        raise FFmpegAdapterError("J153 refuse une plage couleur source inconnue.")
    if pixel_format.startswith("yuvj") and color_range != "pc":
        raise FFmpegAdapterError("Les formats yuvj* pleine plage doivent porter color_range=pc.")
    side_data = stream.get("side_data_list", [])
    if type(side_data) is not list:
        raise FFmpegAdapterError("Les side data vidéo J153 sont ambigus.")
    for side_record in side_data:
        if not isinstance(side_record, Mapping) or side_record.get("side_data_type") != "Display Matrix":
            raise FFmpegAdapterError("J153 refuse les side data vidéo non pris en charge.")
        rotation = side_record.get("rotation")
        if type(rotation) not in (int, float) or rotation != 0:
            raise FFmpegAdapterError("J153 refuse les matrices d'affichage rotées ou non mesurées.")
    stream_tags = stream.get("tags", {})
    if not isinstance(stream_tags, Mapping):
        raise FFmpegAdapterError("Les tags du flux source J153 sont ambigus.")
    if "rotate" in stream_tags:
        legacy_rotation = _scene_cut_signed_decimal(stream_tags["rotate"], label="Le tag legacy rotate J153")
        if legacy_rotation != 0:
            raise FFmpegAdapterError("J153 refuse les tags legacy rotate non nuls.")
    if duration <= 0 or duration > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError("La durée vidéo source dépasse le profil J149 de 300 secondes.")
    return {
        "time_base": time_base,
        "stream_start_pts": start_pts,
        "stream_duration_ts": duration_ts,
        "width_px": width,
        "height_px": height,
        "pixel_format": pixel_format,
        "color_primaries": color_primaries,
        "color_transfer": color_transfer,
        "color_space": color_space,
        "color_range": color_range,
        "field_order": field_order,
        "sample_aspect_ratio": sample_aspect_ratio,
        "display_rotation_degrees": 0,
    }


def _j153_validate_filter_time_bases(
    raw: bytes,
    *,
    expected_sources: Sequence[tuple[str, int]],
) -> None:
    if not raw or len(raw) > _J153_FFMPEG_STDERR_BYTES or not raw.endswith(b"\n"):
        raise FFmpegAdapterError("Les diagnostics showinfo J153 sont absents, tronqués ou hors limite.")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("Les diagnostics showinfo J153 doivent être en UTF-8 strict.") from exc
    configs: dict[str, list[str]] = {}
    frames: dict[str, list[tuple[int, int]]] = {}
    for line in text.splitlines():
        if "Parsed_showinfo_" not in line:
            continue
        if len(line.encode("utf-8")) + 1 > 4096:
            raise FFmpegAdapterError("Une ligne showinfo J153 dépasse 4096 octets.")
        config = _SCENE_CUT_SHOWINFO_CONFIG_LINE.fullmatch(line)
        if config is not None:
            context, time_base = config.groups()
            configs.setdefault(context, []).append(_canonical_scene_time_base(time_base))
            continue
        frame = _SCENE_CUT_SHOWINFO_FRAME_LINE.fullmatch(line)
        if frame is None:
            raise FFmpegAdapterError("Une ligne showinfo J153 est ambiguë ou tronquée.")
        context, index_text, pts_text, pts_time_text = frame.groups()
        frame_index, pts = int(index_text), int(pts_text)
        if frame_index != 0 or not _SCENE_INTERVALS_INT64_MIN <= pts <= _SCENE_INTERVALS_INT64_MAX:
            raise FFmpegAdapterError("Une frame de contrôle J153 a un index/PTS invalide.")
        _scene_cut_signed_decimal(pts_time_text, label="pts_time showinfo J153")
        frames.setdefault(context, []).append((frame_index, pts))
    if set(configs) != set(frames) or len(configs) != len(expected_sources):
        raise FFmpegAdapterError("Les configs showinfo J153 ne couvrent pas exactement les sources sélectionnées.")

    def showinfo_ordinal(context: str) -> int:
        match = re.match(r"^Parsed_showinfo_([0-9]{1,3}) @ ", context)
        if match is None:
            raise FFmpegAdapterError("Le contexte showinfo J153 n'a pas d'index FFmpeg canonique.")
        return int(match.group(1))

    ordered_contexts = sorted(configs, key=showinfo_ordinal)
    if [showinfo_ordinal(context) for context in ordered_contexts] != list(range(len(expected_sources))):
        raise FFmpegAdapterError("Les indexes showinfo J153 ne sont pas uniques et contigus.")
    for context, (expected_time_base, expected_start_pts) in zip(ordered_contexts, expected_sources):
        if (
            type(expected_start_pts) is not int
            or not _SCENE_INTERVALS_INT64_MIN <= expected_start_pts <= _SCENE_INTERVALS_INT64_MAX
            or configs[context] != [expected_time_base]
            or frames[context] != [(0, expected_start_pts)]
        ):
            raise FFmpegAdapterError("Le time_base ou le premier PTS showinfo J153 diffère du flux J149/ffprobe.")


def _j153_preflight_capabilities(ffmpeg: str, cwd: str, deadline: float) -> tuple[int, str]:
    captured = 0
    filters = _ffmpeg_listing(ffmpeg, "-filters", cwd, deadline)
    captured += len(filters.encode("utf-8"))
    filter_names = {
        "color", "trim", "select", "showinfo", "split", "scale", "pad", "setsar", "fps",
        "format", "settb", "setpts", "concat", "aresample",
    }
    available_filters = {
        match.group(1)
        for line in filters.splitlines()
        if (match := re.match(r"^\s*[A-Za-z.]{3}\s+([A-Za-z0-9_]+)\s+", line)) is not None
    }
    if not filter_names.issubset(available_filters):
        raise FFmpegAdapterError("Le build FFmpeg ne fournit pas tous les filtres requis pour le profil J153.")
    encoders = _ffmpeg_listing(ffmpeg, "-encoders", cwd, deadline)
    captured += len(encoders.encode("utf-8"))
    encoder_rows = [line.split() for line in encoders.splitlines()]
    if not any(len(row) >= 2 and row[0].startswith("V") and row[1] == "mpeg4" for row in encoder_rows):
        raise FFmpegAdapterError("L'encodeur natif MPEG-4 Part 2 requis par J153 est absent.")
    if not any(len(row) >= 2 and row[0].startswith("A") and row[1] == "aac" for row in encoder_rows):
        raise FFmpegAdapterError("L'encodeur AAC natif requis par J153 est absent.")
    muxers = _ffmpeg_listing(ffmpeg, "-muxers", cwd, deadline)
    captured += len(muxers.encode("utf-8"))
    if not any(len(row := line.split()) >= 2 and row[0] == "E" and row[1] == "mp4" for line in muxers.splitlines()):
        raise FFmpegAdapterError("Le muxer MP4 requis par J153 est absent.")
    muxer_help_chunks = _stream_stdout(
        ffmpeg,
        ["-hide_banner", "-h", "muxer=mp4"],
        cwd=cwd,
        deadline=deadline,
        max_bytes=_J153_FFMPEG_LISTING_BYTES,
        capture_stderr=True,
    )
    try:
        muxer_help = b"".join(muxer_help_chunks).decode("utf-8", errors="replace")
    except UnicodeError as exc:
        raise FFmpegAdapterError("L'aide du muxer MP4 est illisible.") from exc
    captured += len(muxer_help.encode("utf-8"))
    if "video_track_timescale" not in muxer_help:
        raise FFmpegAdapterError("Le muxer MP4 n'expose pas video_track_timescale; le time_base CFR exact n'est pas garanti.")
    full_help_chunks = _stream_stdout(
        ffmpeg,
        ["-hide_banner", "-h", "full"],
        cwd=cwd,
        deadline=deadline,
        max_bytes=_J153_FFMPEG_LISTING_BYTES,
        capture_stderr=True,
    )
    full_help = b"".join(full_help_chunks).decode("utf-8", errors="replace")
    captured += len(full_help.encode("utf-8"))
    filter_graph_input_mode = (
        "filter_complex_script"
        if re.search(r"(?m)^\s*-filter_complex_script\b", full_help) is not None
        else "slash_filter_complex"
    )
    if captured > 5 * _J153_FFMPEG_LISTING_BYTES:
        raise FFmpegAdapterError("Les listes de capacités FFmpeg dépassent le budget cumulé déclaré.")
    return captured, filter_graph_input_mode


def _j153_validate_output_probe(
    raw: bytes,
    *,
    parameters: Mapping[str, Any],
    expected_frames: int,
    expected_channels: int,
    audio_input_frames: int,
    audio_input_rate: int,
) -> dict[str, Any]:
    value = _strict_ffprobe_json(raw)
    format_value = value.get("format")
    streams = value.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams, list) or len(streams) != 2:
        raise FFmpegAdapterError("Le proxy J153 doit être un MP4 contenant exactement une vidéo et un audio.")
    format_name = format_value.get("format_name")
    if type(format_name) is not str or "mp4" not in format_name.split(","):
        raise FFmpegAdapterError("La sortie J153 n'est pas reconnue comme conteneur MP4.")
    videos = [stream for stream in streams if isinstance(stream, Mapping) and stream.get("codec_type") == "video"]
    audios = [stream for stream in streams if isinstance(stream, Mapping) and stream.get("codec_type") == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise FFmpegAdapterError("La sortie J153 ne peut contenir que ses deux flux vidéo/audio explicites.")
    video, audio = videos[0], audios[0]
    if video.get("codec_name") != "mpeg4" or video.get("pix_fmt") != _J153_VIDEO_PIX_FMT:
        raise FFmpegAdapterError("Le flux vidéo J153 ne correspond pas au profil MPEG-4/yuv420p déclaré.")
    width = _j153_int(video.get("width"), 160, _MAX_WIDTH, "Largeur vidéo de sortie")
    height = _j153_int(video.get("height"), 90, _MAX_HEIGHT, "Hauteur vidéo de sortie")
    if width != parameters["width_px"] or height != parameters["height_px"]:
        raise FFmpegAdapterError("Les dimensions vidéo mesurées diffèrent du profil explicitement demandé.")
    for key in ("color_primaries", "color_transfer", "color_space"):
        if video.get(key) != _J153_COLOR_NAME:
            raise FFmpegAdapterError("Les tags couleur vidéo de sortie ne sont pas explicitement BT.709.")
    if video.get("color_range") != "tv":
        raise FFmpegAdapterError("La sortie vidéo doit être explicitement limitée TV/BT.709.")
    video_start = video.get("start_pts")
    if type(video_start) is not int or video_start != 0:
        raise FFmpegAdapterError("La sortie vidéo J153 doit commencer exactement au PTS zéro.")
    video_time_base = _canonical_scene_time_base(video.get("time_base"))
    frame_rate = video.get("avg_frame_rate")
    if type(frame_rate) is not str or _canonical_scene_time_base(frame_rate) != f"{parameters['fps_num']}/{parameters['fps_den']}":
        raise FFmpegAdapterError("La cadence moyenne du flux vidéo diffère du FPS explicite demandé.")
    frame_count_text = video.get("nb_read_frames")
    if type(frame_count_text) is not str or not frame_count_text.isascii() or not frame_count_text.isdigit():
        raise FFmpegAdapterError("ffprobe -count_frames doit fournir nb_read_frames exact pour le proxy CFR.")
    frame_count = int(frame_count_text)
    if frame_count != expected_frames or not 1 <= frame_count <= _J153_OUTPUT_FRAME_COUNT_MAX:
        raise FFmpegAdapterError("Le compte de frames vidéo mesuré diffère de la grille de sortie planifiée.")
    container_frame_count = video.get("nb_frames")
    if type(container_frame_count) is str and container_frame_count.isascii() and container_frame_count.isdigit():
        if int(container_frame_count) != frame_count:
            raise FFmpegAdapterError("nb_frames du conteneur diffère du comptage réel ffprobe -count_frames.")
    video_duration_ts = _j153_int(video.get("duration_ts"), 1, (1 << 63) - 1, "duration_ts vidéo")
    video_num, video_den = (int(part) for part in video_time_base.split("/", 1))
    if video_duration_ts * video_num * parameters["fps_num"] != frame_count * parameters["fps_den"] * video_den:
        raise FFmpegAdapterError("La durée vidéo ffprobe ne correspond pas exactement au nombre de frames/FPS.")

    if audio.get("codec_name") != "aac":
        raise FFmpegAdapterError("Le flux audio proxy doit utiliser l'encodeur AAC explicitement sélectionné.")
    if _j153_int(audio.get("sample_rate"), 1, 192000, "Cadence audio de sortie") != 48000:
        raise FFmpegAdapterError("Le flux AAC J153 doit être rééchantillonné explicitement à 48 kHz.")
    if _j153_int(audio.get("channels"), 1, 2, "Canaux audio de sortie") != expected_channels:
        raise FFmpegAdapterError("Le nombre de canaux AAC mesuré ne correspond pas au WAV J145.")
    audio_start = audio.get("start_pts")
    if type(audio_start) is not int or audio_start != 0:
        raise FFmpegAdapterError("La sortie audio J153 doit commencer exactement au PTS zéro.")
    audio_time_base = _canonical_scene_time_base(audio.get("time_base"))
    audio_duration_ts = _j153_int(audio.get("duration_ts"), 1, (1 << 63) - 1, "duration_ts AAC")
    audio_num, audio_den = (int(part) for part in audio_time_base.split("/", 1))
    if audio_duration_ts * audio_num > 300 * audio_den:
        raise FFmpegAdapterError("La durée de la piste AAC de sortie dépasse 300 secondes.")
    audio_delta_num = audio_duration_ts * audio_num * audio_input_rate - audio_input_frames * audio_den
    audio_delta_den = audio_den * audio_input_rate
    if abs(audio_delta_num) * 48000 > _J153_AAC_FRAME_SAMPLES * audio_delta_den:
        raise FFmpegAdapterError("La durée AAC muxée diffère du WAV de plus d'un access unit AAC de 1024 samples.")
    video_minus_input_num = video_duration_ts * video_num * audio_input_rate - audio_input_frames * video_den
    video_minus_input_den = video_den * audio_input_rate
    video_minus_mux_num = video_duration_ts * video_num * audio_den - audio_duration_ts * audio_num * video_den
    video_minus_mux_den = video_den * audio_den
    maximum_av_delta_num = parameters["fps_den"] * 48000 + _J153_AAC_FRAME_SAMPLES * parameters["fps_num"]
    maximum_av_delta_den = parameters["fps_num"] * 48000
    if abs(video_minus_mux_num) * maximum_av_delta_den > maximum_av_delta_num * video_minus_mux_den:
        raise FFmpegAdapterError("L'écart vidéo/audio muxé dépasse une frame vidéo plus un access unit AAC.")
    return {
        "width_px": width,
        "height_px": height,
        "frame_count": frame_count,
        "video_duration_ts": video_duration_ts,
        "video_time_base": video_time_base,
        "audio_duration_ts": audio_duration_ts,
        "audio_time_base": audio_time_base,
        "audio_sample_rate_hz": 48000,
        "audio_channels": expected_channels,
        "video_minus_input_audio_delta": _j153_ratio(video_minus_input_num, video_minus_input_den, "seconds"),
        "video_minus_muxed_audio_delta": _j153_ratio(video_minus_mux_num, video_minus_mux_den, "seconds"),
        "muxed_audio_minus_input_delta": _j153_ratio(audio_delta_num, audio_delta_den, "seconds"),
    }


class _J153ProxyLease:
    """Keep the atomic, verified J153 MP4 in temporary storage while it is staged."""

    def __init__(self, temporary: tempfile.TemporaryDirectory, path: Path, *, expected_bytes: int, sha256: str, deadline: float) -> None:
        self.temporary = temporary
        self.path = path
        self.expected_bytes = expected_bytes
        self.sha256 = sha256
        self.deadline = deadline
        self.closed = False

    def stream(self) -> "_J153ProxyStream":
        return _J153ProxyStream(self)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temporary.cleanup()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


class _J153ProxyStream:
    def __init__(self, lease: _J153ProxyLease) -> None:
        self.lease = lease
        self.source: Any = None
        self.total = 0
        self.digest = hashlib.sha256()
        self.closed = False
        self.completed = False

    def __iter__(self) -> "_J153ProxyStream":
        return self

    def __next__(self) -> bytes:
        if self.closed:
            raise StopIteration
        if self.lease.closed:
            self.close()
            raise FFmpegAdapterError("Le staging temporaire du proxy J153 a été fermé trop tôt.")
        try:
            if self.source is None:
                stat_value = self.lease.path.stat()
                if stat_value.st_size != self.lease.expected_bytes or stat_value.st_size > _J153_OUTPUT_BYTES:
                    raise FFmpegAdapterError("La taille du proxy J153 a changé après sa validation.")
                self.source = self.lease.path.open("rb")
            _remaining(self.lease.deadline)
            chunk = self.source.read(_READ_CHUNK)
        except OSError as exc:
            self.close()
            raise FFmpegAdapterError("Le proxy J153 temporaire ne peut pas être lu.") from exc
        except BaseException:
            self.close()
            raise
        if chunk:
            self.total += len(chunk)
            if self.total > self.lease.expected_bytes or self.total > _J153_OUTPUT_BYTES:
                self.close()
                raise FFmpegAdapterError("Le proxy J153 dépasse son plafond pendant le staging.")
            self.digest.update(chunk)
            return chunk
        if self.total != self.lease.expected_bytes or self.digest.hexdigest() != self.lease.sha256:
            self.close()
            raise FFmpegAdapterError("Le hash ou la taille du proxy J153 a changé pendant le staging.")
        self.completed = True
        self.close()
        raise StopIteration

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self.source is not None:
                self.source.close()
        finally:
            self.lease.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def _j153_validate_edit_plan(
    raw_plan: bytes,
    raw_edit_report: bytes,
    *,
    transcript: Mapping[str, Any],
    transcript_sha256: str,
    catalogs_by_source: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]], str, str]:
    if not raw_plan or len(raw_plan) > _J153_PLAN_BYTES:
        raise FFmpegAdapterError("Le plan éditable J152 est vide ou dépasse 512 Kio.")
    if not raw_edit_report or len(raw_edit_report) > _J153_EDIT_REPORT_BYTES:
        raise FFmpegAdapterError("Le rapport J152 est vide ou dépasse 1 Mio.")
    plan_sha256 = hashlib.sha256(raw_plan).hexdigest()
    edit_report_sha256 = hashlib.sha256(raw_edit_report).hexdigest()
    plan = _strict_scene_preview_json(raw_plan)
    _j153_fields(plan, {"format", "schema_version", "transcript_sha256", "sources", "entries"}, "plan source J152")
    if plan["format"] != "owow-multi-source-scene-transcript-edit-plan-v1" or plan["schema_version"] != "1.0.0":
        raise FFmpegAdapterError("J153 exige le plan J152 v1.0.0.")
    if _j153_hash(plan["transcript_sha256"], "Hash transcript du plan") != transcript_sha256:
        raise FFmpegAdapterError("Le plan J152 ne lie pas les octets exacts du transcript fourni.")

    report = _strict_scene_preview_json(raw_edit_report)
    _j153_fields(
        report,
        {"format", "schema_version", "transcript_sha256", "edit_plan_sha256", "transcript_duration_ms", "sources", "entries"},
        "rapport J152",
    )
    if report["format"] != "owow-multi-source-scene-transcript-edit-plan-report-v1" or report["schema_version"] != "1.0.0":
        raise FFmpegAdapterError("J153 exige le rapport J152 fermé v1.0.0.")
    if _j153_hash(report["transcript_sha256"], "Hash transcript du rapport J152") != transcript_sha256:
        raise FFmpegAdapterError("Le rapport J152 ne lie pas les octets exacts du transcript fourni.")
    if _j153_hash(report["edit_plan_sha256"], "Hash du plan dans le rapport J152") != plan_sha256:
        raise FFmpegAdapterError("Le rapport J152 ne lie pas les octets exacts du plan source fourni.")
    transcript_duration = _j153_int(
        report["transcript_duration_ms"], 0, 359_999_999, "Durée du transcript J152",
    )
    if transcript_duration != transcript["duration_ms"]:
        raise FFmpegAdapterError("La durée du transcript J152 diffère du transcript fourni.")

    source_rows = plan["sources"]
    report_sources = report["sources"]
    if (
        type(source_rows) is not list or not 2 <= len(source_rows) <= _MAX_STREAMS
        or len(source_rows) != len(catalogs_by_source)
        or type(report_sources) is not list or len(report_sources) != len(source_rows)
    ):
        raise FFmpegAdapterError("Le plan/rapport J152 doit couvrir 2–8 sources MP4/catalogue exactement.")
    sources_by_index: dict[int, dict[str, Any]] = {}
    plan_source_hashes: set[str] = set()
    for expected_index, row in enumerate(source_rows):
        _j153_fields(
            row,
            {"source_index", "source_sha256", "interval_report_sha256", "video_stream_index", "time_base"},
            "source du plan J152",
        )
        source_index = _j153_int(row["source_index"], 0, _MAX_STREAMS - 1, "source_index J152")
        if source_index != expected_index:
            raise FFmpegAdapterError("Les source_index J152 doivent suivre leur position explicite dans le plan.")
        source_sha256 = _j153_hash(row["source_sha256"], "Hash MP4 du plan J152")
        if source_sha256 in plan_source_hashes:
            raise FFmpegAdapterError("Les hashes MP4 source du plan J152 doivent être distincts.")
        plan_source_hashes.add(source_sha256)
        catalog = catalogs_by_source.get(source_sha256)
        if catalog is None:
            raise FFmpegAdapterError("Une source du plan J152 n'a pas de catalogue J149 associé par hash.")
        interval_report_sha256 = _j153_hash(row["interval_report_sha256"], "Hash J149 du plan J152")
        if interval_report_sha256 != catalog["interval_report_sha256"]:
            raise FFmpegAdapterError("Le plan J152 pointe vers un autre rapport J149.")
        video_stream_index = _j153_int(row["video_stream_index"], 0, _MAX_STREAMS - 1, "Flux vidéo du plan J152")
        if video_stream_index != catalog["video_stream_index"]:
            raise FFmpegAdapterError("L'index de flux plan J152 diffère du catalogue J149.")
        time_base = _canonical_scene_time_base(row["time_base"])
        if time_base != row["time_base"] or time_base != catalog["time_base"]:
            raise FFmpegAdapterError("Le time_base du plan J152 diffère du catalogue J149.")
        report_row = report_sources[expected_index]
        expected_report_row = {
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
        _j153_fields(report_row, set(expected_report_row), "source du rapport J152")
        if any(type(report_row[key]) is not type(expected) or report_row[key] != expected for key, expected in expected_report_row.items()):
            raise FFmpegAdapterError("Une source du rapport J152 ne correspond pas au plan et au catalogue J149 exacts.")
        sources_by_index[source_index] = {
            **expected_report_row,
            "catalog": catalog,
        }
    if plan_source_hashes != set(catalogs_by_source):
        raise FFmpegAdapterError("Le plan J152 ne couvre pas bijectivement les catalogues J149 fournis.")

    entries = plan["entries"]
    report_entries = report["entries"]
    if (
        type(entries) is not list or not 2 <= len(entries) <= _J153_SCENE_COUNT_MAX
        or type(report_entries) is not list or len(report_entries) != len(entries)
    ):
        raise FFmpegAdapterError("J153 exige 2–128 lignes de montage J152 déjà validées.")
    segments = transcript["segments"]
    used_sources: set[int] = set()
    resolved: list[dict[str, Any]] = []
    previous_start_ms = -1
    previous_end_scaled: int | None = None
    previous_time_base_den: int | None = None
    for montage_index, (entry, report_entry) in enumerate(zip(entries, report_entries)):
        _j153_fields(
            entry,
            {"source_index", "candidate_index", "segment_index", "word_index", "anchor_edge", "offset_ms", "timeline_start_ms"},
            "entrée du plan J152",
        )
        source_index = _j153_int(entry["source_index"], 0, len(source_rows) - 1, "source_index d'entrée J152")
        source = sources_by_index[source_index]
        candidate_index = _j153_int(entry["candidate_index"], 0, 4095, "candidate_index J152")
        interval = next(
            (item for item in source["catalog"]["intervals"] if item["candidate_index"] == candidate_index),
            None,
        )
        if interval is None:
            raise FFmpegAdapterError("Une entrée J152 cite un candidat absent de son catalogue J149.")
        if (
            abs(interval["start_pts"]) > _SCENE_CLIP_MAX_EXACT_DOUBLE_INT
            or abs(interval["end_pts_exclusive"]) > _SCENE_CLIP_MAX_EXACT_DOUBLE_INT
            or interval["duration_pts"] > _SCENE_CLIP_MAX_EXACT_DOUBLE_INT
        ):
            raise FFmpegAdapterError("L'intervalle J149 dépasse la précision exacte du setpts FFmpeg et doit être refusé avant encodage.")
        segment_index = _j153_int(entry["segment_index"], 0, max(0, len(segments) - 1), "segment_index J152")
        if segment_index >= len(segments):
            raise FFmpegAdapterError("Une ancre J152 cite un segment absent du transcript.")
        segment = segments[segment_index]
        word_index = entry["word_index"]
        if word_index is None:
            anchor = segment
        else:
            words = segment.get("words", [])
            word_index = _j153_int(word_index, 0, max(0, len(words) - 1), "word_index J152")
            if word_index >= len(words):
                raise FFmpegAdapterError("Une ancre J152 cite un mot absent du segment choisi.")
            anchor = words[word_index]
        anchor_edge = entry["anchor_edge"]
        if anchor_edge not in {"start", "end"}:
            raise FFmpegAdapterError("anchor_edge J152 doit être start ou end.")
        anchor_ms = anchor["start_ms"] if anchor_edge == "start" else anchor["end_ms"]
        offset_ms = _j153_int(entry["offset_ms"], -86_400_000, 86_400_000, "offset_ms J152")
        timeline_start_ms = _j153_int(entry["timeline_start_ms"], 0, transcript_duration, "timeline_start_ms J152")
        if timeline_start_ms != anchor_ms + offset_ms or timeline_start_ms <= previous_start_ms:
            raise FFmpegAdapterError("Le placement J152 doit égaler ancre+offset et suivre l'ordre du montage.")
        tb_num, tb_den = (int(part) for part in source["time_base"].split("/", 1))
        start_scaled = timeline_start_ms * tb_den
        end_scaled = start_scaled + interval["duration_pts"] * tb_num * 1000
        if end_scaled > transcript_duration * tb_den:
            raise FFmpegAdapterError("Une fin de scène J152 dépasse la durée déclarée du transcript.")
        if previous_end_scaled is not None and timeline_start_ms * int(previous_time_base_den) < previous_end_scaled:
            raise FFmpegAdapterError("Les scènes J152 se chevauchent sur la piste unique.")
        expected_report_entry = {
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
        }
        _j153_fields(report_entry, set(expected_report_entry), "entrée du rapport J152")
        if any(type(report_entry[key]) is not type(expected) or report_entry[key] != expected for key, expected in expected_report_entry.items()):
            raise FFmpegAdapterError("Une entrée du rapport J152 ne correspond pas au plan/transcript/catalogue exact.")
        resolved.append({
            "montage_index": montage_index,
            **expected_report_entry,
            "source_time_base": source["time_base"],
        })
        used_sources.add(source_index)
        previous_start_ms = timeline_start_ms
        previous_end_scaled = end_scaled
        previous_time_base_den = tb_den
    if len(used_sources) < 2:
        raise FFmpegAdapterError("Le plan J152 doit utiliser au moins deux sources vidéo distinctes.")
    return sources_by_index, resolved, plan_sha256, edit_report_sha256


def _j153_rounding_error_ratio(frame_value: int, ideal_num: int, ideal_den: int) -> dict[str, str]:
    return _j153_ratio(frame_value * ideal_den - ideal_num, ideal_den, "frames")


def _j153_frame_boundaries(
    entries: Sequence[Mapping[str, Any]],
    *,
    fps_num: int,
    fps_den: int,
    audio_frames: int,
    sample_rate: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    total_frames = _j153_round_nonnegative(audio_frames * fps_num, sample_rate * fps_den)
    if not 1 <= total_frames <= _J153_OUTPUT_FRAME_COUNT_MAX:
        raise FFmpegAdapterError("La durée audio ne peut pas être représentée par 1–9000 frames de proxy.")
    output_entries: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    cursor = 0
    for index, entry in enumerate(entries):
        source_num, source_den = (int(part) for part in entry["source_time_base"].split("/", 1))
        start_num = entry["timeline_start_ms"] * fps_num
        start_den = 1000 * fps_den
        end_num = (entry["timeline_start_ms"] * source_den + entry["duration_pts"] * source_num * 1000) * fps_num
        end_den = 1000 * source_den * fps_den
        start_frame = _j153_round_nonnegative(start_num, start_den)
        end_frame = _j153_round_nonnegative(end_num, end_den)
        if end_frame <= start_frame:
            raise FFmpegAdapterError("Une scène devient vide après arrondi absolu aux frontières de frame cible.")
        if start_frame < cursor:
            raise FFmpegAdapterError("L'arrondi des frontières de scène crée un chevauchement vidéo.")
        if end_frame > total_frames:
            raise FFmpegAdapterError("Une scène arrondie dépasse la grille de frames correspondant au WAV exact.")
        if start_frame > cursor:
            position = "leading" if not output_entries else "between"
            gaps.append({
                "position": position,
                "before_entry_index": index,
                "start_frame": cursor,
                "end_frame_exclusive": start_frame,
                "frame_count": start_frame - cursor,
            })
        start_error = _j153_rounding_error_ratio(start_frame, start_num, start_den)
        end_error = _j153_rounding_error_ratio(end_frame, end_num, end_den)
        # Compare quantized duration with the exact source duration in output frames.
        ideal_duration_num = entry["duration_pts"] * source_num * fps_num
        ideal_duration_den = source_den * fps_den
        duration_error = _j153_ratio(
            (end_frame - start_frame) * ideal_duration_den - ideal_duration_num,
            ideal_duration_den,
            "frames",
        )
        output_entries.append({
            **entry,
            "output_start_frame": start_frame,
            "output_end_frame_exclusive": end_frame,
            "start_rounding_error_frames": start_error,
            "end_rounding_error_frames": end_error,
            "duration_rounding_error_frames": duration_error,
        })
        cursor = end_frame
    if cursor < total_frames:
        gaps.append({
            "position": "trailing",
            "before_entry_index": None,
            "start_frame": cursor,
            "end_frame_exclusive": total_frames,
            "frame_count": total_frames - cursor,
        })
    if len(gaps) > _J153_SCENE_COUNT_MAX + 1:
        raise FFmpegAdapterError("Le plan quantifié dépasse le plafond 129 gaps J153.")
    return output_entries, gaps, total_frames


def _j153_stage_output(
    chunks: Iterable[bytes],
    path: Path,
    *,
    deadline: float,
) -> tuple[str, int]:
    total = 0
    digest = hashlib.sha256()
    try:
        with path.open("xb") as target:
            for chunk in _validate_mp4_stream(chunks):
                _remaining(deadline)
                total += len(chunk)
                if total > _J153_OUTPUT_BYTES:
                    raise FFmpegAdapterError("La sortie MP4 J153 dépasse 256 Mio.")
                target.write(chunk)
                digest.update(chunk)
    except OSError as exc:
        raise FFmpegAdapterError("Le proxy MP4 ne peut pas être stagé dans la limite déclarée.") from exc
    if total < 32 or path.stat().st_size != total:
        raise FFmpegAdapterError("Le proxy MP4 J153 est vide, tronqué ou de taille incohérente.")
    return digest.hexdigest(), total


def _render_multi_source_av_preview_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, AdapterOutputBatch | Iterable[bytes]]:
    """Render a bounded, lossy audiovisual review proxy from a hash-bound J152 plan."""
    del context
    profile = _j153_validate_parameters(parameters)
    ports = _exact_ports(
        inputs,
        {"videos", "interval_reports", "transcript", "edit_plan", "edit_report", "audio", "normalization_report"},
    )
    video_readers = ports["videos"]
    report_readers = ports["interval_reports"]
    if not 2 <= len(video_readers) <= _MAX_STREAMS or len(report_readers) != len(video_readers):
        raise FFmpegAdapterError("J153 exige 2–8 MP4 et autant de catalogues J149 indépendamment ordonnés.")
    for port in ("transcript", "edit_plan", "edit_report", "audio", "normalization_report"):
        if len(ports[port]) != 1:
            raise FFmpegAdapterError(f"Le port {port} exige exactement une entrée.")

    deadline = time.monotonic() + _J153_TIMEOUT_SECONDS
    raw_transcript = _read_bounded_artifact(
        ports["transcript"][0], maximum=_J153_TRANSCRIPT_BYTES, deadline=deadline, label="Le transcript",
    )
    raw_plan = _read_bounded_artifact(
        ports["edit_plan"][0], maximum=_J153_PLAN_BYTES, deadline=deadline, label="Le plan éditable J152",
    )
    raw_edit_report = _read_bounded_artifact(
        ports["edit_report"][0], maximum=_J153_EDIT_REPORT_BYTES, deadline=deadline, label="Le rapport J152",
    )
    raw_normalization_report = _read_bounded_artifact(
        ports["normalization_report"][0],
        maximum=_J153_NORMALIZATION_REPORT_BYTES,
        deadline=deadline,
        label="Le rapport de normalisation J145",
    )
    if not all((raw_transcript, raw_plan, raw_edit_report, raw_normalization_report)):
        raise FFmpegAdapterError("Le transcript, plan et rapports J152/J145 doivent être non vides.")
    transcript, transcript_duration_ms, transcript_sha256 = _j153_validate_transcript(raw_transcript)
    if transcript_duration_ms > 300_000:
        raise FFmpegAdapterError("Le profil J153 limite le transcript à 300 secondes.")

    catalogs_by_source: dict[str, dict[str, Any]] = {}
    report_hashes: set[str] = set()
    report_bytes_total = 0
    for ordinal, reader in enumerate(report_readers):
        raw_catalog = _read_bounded_artifact(
            reader,
            maximum=_J153_INTERVAL_REPORT_BYTES,
            deadline=deadline,
            label=f"Le catalogue J149 {ordinal}",
        )
        if not raw_catalog:
            raise FFmpegAdapterError("Un catalogue J149 est vide.")
        report_bytes_total += len(raw_catalog)
        if report_bytes_total > _J153_INTERVAL_REPORT_BYTES_TOTAL:
            raise FFmpegAdapterError("Les catalogues J149 dépassent 2 Mio cumulés.")
        report_sha256 = hashlib.sha256(raw_catalog).hexdigest()
        if report_sha256 in report_hashes:
            raise FFmpegAdapterError("Un rapport J149 identique est fourni plusieurs fois.")
        report_hashes.add(report_sha256)
        catalog, intervals = _validate_scene_clip_interval_report(raw_catalog)
        source_sha256 = _j153_hash(catalog["source_sha256"], "Hash MP4 du catalogue J149")
        if source_sha256 in catalogs_by_source:
            raise FFmpegAdapterError("Plusieurs catalogues J149 revendiquent les mêmes octets MP4.")
        catalogs_by_source[source_sha256] = {
            **dict(catalog),
            "interval_report_sha256": report_sha256,
            "intervals": intervals,
        }

    sources_by_index, plan_entries, plan_sha256, edit_report_sha256 = _j153_validate_edit_plan(
        raw_plan,
        raw_edit_report,
        transcript=transcript,
        transcript_sha256=transcript_sha256,
        catalogs_by_source=catalogs_by_source,
    )
    wav_sha256 = ""
    wav_report_sha256 = ""
    source_aac_sha256 = ""
    video_bytes_total = 0
    input_json_bytes = (
        len(raw_transcript) + len(raw_plan) + len(raw_edit_report)
        + len(raw_normalization_report) + report_bytes_total
    )
    if input_json_bytes > _J153_TOTAL_INPUT_BYTES:
        raise FFmpegAdapterError("Les rapports JSON dépassent le budget d'entrée J153.")
    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(prefix="owow-ffmpeg-av-preview-")
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        staged_videos_by_hash: dict[str, Path] = {}
        for ordinal, reader in enumerate(video_readers):
            remaining = _J153_VIDEO_BYTES_TOTAL - video_bytes_total
            maximum = min(_J153_VIDEO_BYTES_PER_SOURCE, remaining, _J153_TOTAL_INPUT_BYTES - input_json_bytes - video_bytes_total)
            if maximum < 1:
                raise FFmpegAdapterError("Les MP4 dépassent le plafond agrégé J153.")
            path = directory / f"source-{ordinal:02d}.mp4"
            hasher = hashlib.sha256()
            size = _copy_bounded_reader(
                reader, path, maximum=maximum, deadline=deadline, label=f"Le MP4 source {ordinal}", hasher=hasher,
            )
            if size <= 12:
                raise FFmpegAdapterError("Un MP4 source est vide ou trop court pour son conteneur.")
            video_bytes_total += size
            source_sha256 = hasher.hexdigest()
            if source_sha256 in staged_videos_by_hash:
                raise FFmpegAdapterError("Deux ports vidéo J153 contiennent des octets identiques ambigus.")
            if source_sha256 not in catalogs_by_source:
                raise FFmpegAdapterError("Un MP4 ne possède pas de catalogue J149 associé par hash exact.")
            staged_videos_by_hash[source_sha256] = path
        if set(staged_videos_by_hash) != set(catalogs_by_source):
            raise FFmpegAdapterError("MP4 et catalogues J149 ne forment pas une bijection de hashes.")

        wav_path = directory / "normalized.wav"
        wav_hasher = hashlib.sha256()
        wav_bytes = _copy_bounded_reader(
            ports["audio"][0], wav_path, maximum=_J153_WAV_BYTES, deadline=deadline,
            label="Le WAV PCM16 normalisé J145", hasher=wav_hasher,
        )
        if wav_bytes <= 44:
            raise FFmpegAdapterError("Le WAV PCM16 J145 est vide.")
        wav_sha256 = wav_hasher.hexdigest()
        wav_metrics = _j153_wav_metrics(wav_path, expected_hash=wav_sha256, deadline=deadline)
        wav_report, wav_report_sha256 = _j153_validate_normalization_report(
            raw_normalization_report, wav_sha256=wav_sha256, wav=wav_metrics,
        )
        source_aac_sha256 = wav_report["source_sha256"]
        audio_frames = int(wav_metrics["pcm_frame_count"])
        sample_rate = int(wav_metrics["sample_rate_hz"])
        channels = int(wav_metrics["channels"])
        fps_num, fps_den = profile["fps_num"], profile["fps_den"]
        transcript_delta_num = audio_frames * 1000 - transcript_duration_ms * sample_rate
        if abs(transcript_delta_num) * fps_num > 1000 * sample_rate * fps_den:
            raise FFmpegAdapterError("La durée exacte PCM et la durée du transcript diffèrent de plus d'une frame vidéo.")
        output_entries, gaps, output_frame_count = _j153_frame_boundaries(
            plan_entries,
            fps_num=fps_num,
            fps_den=fps_den,
            audio_frames=audio_frames,
            sample_rate=sample_rate,
        )
        if len(output_entries) > _J153_SCENE_COUNT_MAX:
            raise FFmpegAdapterError("Le lot J153 dépasse 128 placements de scène.")
        if video_bytes_total + wav_bytes > _J153_STAGING_BYTES:
            raise FFmpegAdapterError("Les sources vidéo et WAV dépassent la limite de staging J153.")
        if input_json_bytes + video_bytes_total + wav_bytes > _J153_TOTAL_INPUT_BYTES:
            raise FFmpegAdapterError("Les entrées MP4, WAV et JSON dépassent le total exact de 675811328 octets.")

        ffprobe = _resolve_binary("ffprobe")
        ffmpeg = _resolve_binary("ffmpeg")
        total_captured = 0
        metadata_by_hash: dict[str, dict[str, Any]] = {}
        for source_sha256, source in ((sources["source_sha256"], sources) for sources in sources_by_index.values()):
            path = staged_videos_by_hash.get(source_sha256)
            if path is None:
                raise FFmpegAdapterError("Une source J152 ne possède pas son fichier MP4 exact.")
            probe_arguments = [
                "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-show_entries",
            "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,time_base,duration,duration_ts,start_pts,width,height,sample_aspect_ratio,pix_fmt,color_range,color_space,color_transfer,color_primaries,field_order:stream_tags=rotate:stream_side_data=side_data_type,rotation",
                "-show_format", "-show_streams", "-of", "json", str(path),
            ]
            raw_probe = b"".join(_stream_stdout(
                ffprobe, probe_arguments, cwd=str(directory), deadline=deadline, max_bytes=_J153_FFPROBE_BYTES,
            ))
            total_captured += len(raw_probe)
            catalog = source["catalog"]
            metadata = _j153_validate_source_probe(raw_probe, source=source)
            if (
                metadata["time_base"] != catalog["time_base"]
                or metadata["stream_start_pts"] != catalog["stream_start_pts"]
                or metadata["stream_duration_ts"] != catalog["stream_duration_ts"]
            ):
                raise FFmpegAdapterError("Le flux source ffprobe diffère des bornes/time_base exacts du catalogue J149.")
            metadata_by_hash[source_sha256] = metadata
        if len(metadata_by_hash) != len(sources_by_index):
            raise FFmpegAdapterError("Les métadonnées ffprobe ne couvrent pas toutes les sources J152.")

        listing_bytes, filter_graph_input_mode = _j153_preflight_capabilities(ffmpeg, str(directory), deadline)
        total_captured += listing_bytes
        if total_captured > 13 * 1024 * 1024:
            raise FFmpegAdapterError("Les métadonnées et listes de capacités dépassent le budget J153 pré-encodage.")

        video_input_hashes = [source["source_sha256"] for source in sources_by_index.values()]
        input_index_by_hash = {source_sha256: index for index, source_sha256 in enumerate(video_input_hashes)}
        audio_input_index = len(video_input_hashes)
        color_input_index = audio_input_index + 1
        labels: list[str] = []
        filter_parts: list[str] = []
        used_source_indices = {entry["source_index"] for entry in output_entries}
        entries_by_source: dict[int, list[dict[str, Any]]] = {}
        for entry in output_entries:
            entries_by_source.setdefault(entry["source_index"], []).append(entry)
        for source_index in sorted(used_source_indices):
            source = sources_by_index[source_index]
            source_hash = source["source_sha256"]
            input_index = input_index_by_hash[source_hash]
            selected_count = len(entries_by_source[source_index])
            split_labels = [f"sc{source_index}_{slot}" for slot in range(selected_count)]
            probe_input = f"tb_in_{source_index}"
            pad_refs = "".join(f"[{label}]" for label in split_labels + [probe_input])
            filter_parts.append(
                f"[{input_index}:{source['video_stream_index']}]split={selected_count + 1}{pad_refs}"
            )
            filter_parts.append(
                f"[{probe_input}]select=eq(n\\,0),showinfo=checksum=0,scale=16:16,setsar=1,"
                f"format=yuv420p,settb=expr=1/25,setpts=N[tb_frame_{source_index}]"
            )
            labels.append(f"[tb_frame_{source_index}]")
            for entry, split_label in zip(entries_by_source[source_index], split_labels):
                interval = next(
                    item for item in source["catalog"]["intervals"]
                    if item["candidate_index"] == entry["candidate_index"]
                )
                in_range = "pc" if metadata_by_hash[source_hash]["color_range"] == "pc" else "tv"
                clip_label = f"scene_{entry['montage_index']}"
                filter_parts.append(
                    f"[{split_label}]trim=start_pts={interval['start_pts']}:end_pts={interval['end_pts_exclusive']},"
                    "setpts=PTS-STARTPTS,"
                    f"scale={profile['width_px']}:{profile['height_px']}:flags=lanczos:"
                    "force_original_aspect_ratio=decrease:force_divisible_by=2:"
                    f"in_color_matrix=bt709:out_color_matrix=bt709:in_range={in_range}:out_range=tv,"
                    f"pad={profile['width_px']}:{profile['height_px']}:(ow-iw)/2:(oh-ih)/2:color=0x{profile['gap_color'][1:]},"
                    f"setsar=1,fps=fps={fps_num}/{fps_den}:round=near,format=yuv420p,"
                    f"trim=end_frame={entry['output_end_frame_exclusive'] - entry['output_start_frame']},"
                    f"settb=expr={fps_den}/{fps_num},setpts=N[{clip_label}]"
                )
        filter_parts.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=0[tb_join]")

        gap_labels: dict[tuple[str, int | None], str] = {}
        if gaps:
            raw_gap_labels = [f"gap_source_{index}" for index in range(len(gaps))]
            if len(raw_gap_labels) == 1:
                gap_source_refs = [f"[{color_input_index}:v]"]
            else:
                filter_parts.append(
                    f"[{color_input_index}:v]split={len(raw_gap_labels)}"
                    + "".join(f"[{label}]" for label in raw_gap_labels)
                )
                gap_source_refs = [f"[{label}]" for label in raw_gap_labels]
            for gap_index, (gap, source_ref) in enumerate(zip(gaps, gap_source_refs)):
                gap_label = f"gap_{gap_index}"
                gap_labels[(gap["position"], gap["before_entry_index"])] = gap_label
                filter_parts.append(
                    f"{source_ref}format=rgb24,scale={profile['width_px']}:{profile['height_px']}:"
                    f"out_color_matrix=bt709:out_range=tv,format=yuv420p,trim=end_frame={gap['frame_count']},"
                    f"settb=expr={fps_den}/{fps_num},setpts=N[{gap_label}]"
                )
        timeline_segments: list[str] = []
        for entry in output_entries:
            leading_key = ("leading", 0)
            between_key = ("between", entry["montage_index"])
            if entry["montage_index"] == 0 and leading_key in gap_labels:
                timeline_segments.append(f"[{gap_labels[leading_key]}]")
            if between_key in gap_labels:
                timeline_segments.append(f"[{gap_labels[between_key]}]")
            scene_label = f"scene_{entry['montage_index']}"
            timeline_segments.append(f"[{scene_label}]")
        trailing_key = ("trailing", None)
        if trailing_key in gap_labels:
            timeline_segments.append(f"[{gap_labels[trailing_key]}]")
        if not timeline_segments:
            raise FFmpegAdapterError("Le plan J153 ne génère aucune frame de sortie.")
        filter_parts.append(
            "".join(timeline_segments) + f"concat=n={len(timeline_segments)}:v=1:a=0[vout]"
        )
        filter_graph = ";".join(filter_parts)
        filter_graph_bytes = filter_graph.encode("utf-8", errors="strict")
        if len(filter_graph_bytes) > _J153_FILTER_GRAPH_BYTES:
            raise FFmpegAdapterError("Le filtergraph J153 dépasse 512 Kio.")
        if video_bytes_total + wav_bytes + len(filter_graph_bytes) > _J153_STAGING_BYTES:
            raise FFmpegAdapterError("Les sources et le script de filtergraph dépassent 896 Mio + 512 Kio de staging cumulés.")
        filter_graph_path = directory / "filtergraph.txt"
        try:
            with filter_graph_path.open("xb") as script_file:
                script_file.write(filter_graph_bytes)
        except OSError as exc:
            raise FFmpegAdapterError("Le script temporaire du filtergraph J153 ne peut pas être écrit.") from exc

        output_path = directory / "preview.mp4"
        ffmpeg_arguments: list[str] = [
            "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats", "-xerror",
            "-copyts", "-protocol_whitelist", "file,pipe", "-threads", "1", "-filter_threads", "1",
            "-filter_complex_threads", "1", "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
        ]
        for source_hash in video_input_hashes:
            ffmpeg_arguments.extend((
                "-threads", "1", "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
                "-noautorotate", "-protocol_whitelist", "file,pipe",
                "-i", str(staged_videos_by_hash[source_hash]),
            ))
        ffmpeg_arguments.extend(("-threads", "1", "-protocol_whitelist", "file,pipe", "-i", str(wav_path)))
        ffmpeg_arguments.extend((
            "-f", "lavfi", "-i",
            f"color=c=0x{profile['gap_color'][1:]}:s={profile['width_px']}x{profile['height_px']}:"
            f"r={fps_num}/{fps_den}:d=300",
            "-filter_complex_script" if filter_graph_input_mode == "filter_complex_script" else "-/filter_complex",
            str(filter_graph_path),
        ))
        used_tb_frames = len(used_source_indices)
        ffmpeg_arguments.extend((
            "-map", "[tb_join]", "-frames:v", str(used_tb_frames), "-f", "null", os.devnull,
            "-map", "[vout]", "-map", f"{audio_input_index}:a:0", "-fps_mode", "passthrough",
            "-c:v", "mpeg4", "-q:v", str(_J153_VIDEO_QSCALE), "-bf", "0", "-threads", "1",
            "-pix_fmt", _J153_VIDEO_PIX_FMT, "-color_primaries", "bt709", "-color_trc", "bt709",
            "-colorspace", "bt709", "-color_range", "tv", "-c:a", "aac", "-b:a", "128k",
            "-af", "aresample=48000", "-ar", "48000", "-ac", str(channels), "-threads:a", "1", "-map_metadata", "-1",
            "-map_chapters", "-1", "-video_track_timescale", str(fps_num),
            "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1",
        ))
        stderr_capture = bytearray()
        chunks = _stream_stdout_bounded_stderr(
            ffmpeg,
            ffmpeg_arguments,
            cwd=str(directory),
            deadline=deadline,
            max_stdout_bytes=_J153_OUTPUT_BYTES,
            max_stderr_bytes=_J153_FFMPEG_STDERR_BYTES,
            stderr_capture=stderr_capture,
        )
        output_sha256, output_bytes = _j153_stage_output(chunks, output_path, deadline=deadline)
        total_captured += len(stderr_capture)
        _j153_validate_filter_time_bases(
            bytes(stderr_capture),
            expected_sources=[
                (sources_by_index[index]["time_base"], sources_by_index[index]["stream_start_pts"])
                for index in sorted(used_source_indices)
            ],
        )
        if total_captured > _J153_CAPTURED_PROCESS_BYTES_MAX:
            raise FFmpegAdapterError("La sortie cumulée des processus dépasse 16 Mio.")
        raw_output_probe = b"".join(_stream_stdout(
            ffprobe,
            [
                "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-count_frames",
                "-show_entries",
                "format=format_name,duration:stream=index,codec_type,codec_name,pix_fmt,width,height,color_range,color_space,color_transfer,color_primaries,avg_frame_rate,time_base,start_pts,duration_ts,nb_frames,nb_read_frames,sample_rate,channels,bit_rate",
                "-show_format", "-show_streams", "-of", "json", str(output_path),
            ],
            cwd=str(directory),
            deadline=deadline,
            max_bytes=_J153_FFPROBE_BYTES,
        ))
        total_captured += len(raw_output_probe)
        if total_captured > _J153_CAPTURED_PROCESS_BYTES_MAX:
            raise FFmpegAdapterError("Les captures de processus dépassent 16 Mio au total.")
        measured_output = _j153_validate_output_probe(
            raw_output_probe,
            parameters=profile,
            expected_frames=output_frame_count,
            expected_channels=channels,
            audio_input_frames=audio_frames,
            audio_input_rate=sample_rate,
        )
        if video_bytes_total + wav_bytes + output_bytes + len(filter_graph_bytes) > _J153_STAGING_BYTES:
            raise FFmpegAdapterError("Les sources, WAV, script et proxy dépassent 896 Mio + 512 Kio de staging cumulés.")
        sources_report: list[dict[str, Any]] = []
        for source_index in range(len(sources_by_index)):
            source = sources_by_index[source_index]
            metadata = metadata_by_hash[source["source_sha256"]]
            sources_report.append({
                "source_index": source_index,
                "source_sha256": source["source_sha256"],
                "interval_report_sha256": source["interval_report_sha256"],
                "video_stream_index": source["video_stream_index"],
                "time_base": source["time_base"],
                "width_px": metadata["width_px"],
                "height_px": metadata["height_px"],
                "pixel_format": metadata["pixel_format"],
                "color_primaries": metadata["color_primaries"],
                "color_transfer": metadata["color_transfer"],
                "color_space": metadata["color_space"],
                "color_range": metadata["color_range"],
                "field_order": metadata["field_order"],
                "sample_aspect_ratio": metadata["sample_aspect_ratio"],
                "display_rotation_degrees": metadata["display_rotation_degrees"],
            })
        output_report = {
            "format": "owow-multi-source-audiovisual-preview-report-v1",
            "schema_version": "1.0.0",
            "edit_plan_sha256": plan_sha256,
            "edit_report_sha256": edit_report_sha256,
            "transcript_sha256": transcript_sha256,
            "normalized_wav_sha256": wav_sha256,
            "normalization_report_sha256": wav_report_sha256,
            "source_aac_sha256": source_aac_sha256,
            "transcript_duration_ms": transcript_duration_ms,
            "sources": sources_report,
            "entries": output_entries,
            "gaps": [
                {**gap, "color": profile["gap_color"]}
                for gap in gaps
            ],
            "audio": {
                "source_aac_sha256": source_aac_sha256,
                "normalized_wav_sha256": wav_sha256,
                "normalization_report_sha256": wav_report_sha256,
                "normalization_type": "linear",
                "pcm_sample_rate_hz": sample_rate,
                "channels": channels,
                "pcm_frame_count": audio_frames,
                "pcm_data_bytes": wav_metrics["pcm_data_bytes"],
                "declared_source_duration_seconds": wav_report["source_duration_seconds"],
                "exact_duration_numerator": str(audio_frames // gcd(audio_frames, sample_rate)),
                "exact_duration_denominator": str(sample_rate // gcd(audio_frames, sample_rate)),
                "transcript_duration_ms": transcript_duration_ms,
                "duration_delta_vs_transcript": _j153_ratio(
                    audio_frames * 1000 - transcript_duration_ms * sample_rate,
                    sample_rate * 1000,
                    "seconds",
                ),
            },
            "output": {
                "sha256": output_sha256,
                "bytes": output_bytes,
                "container": "mp4",
                "video_codec": "mpeg4",
                "video_qscale": _J153_VIDEO_QSCALE,
                "pixel_format": _J153_VIDEO_PIX_FMT,
                "color_primaries": "bt709",
                "color_transfer": "bt709",
                "color_space": "bt709",
                "color_range": "tv",
                "width_px": measured_output["width_px"],
                "height_px": measured_output["height_px"],
                "fps_num": fps_num,
                "fps_den": fps_den,
                "frame_count": measured_output["frame_count"],
                "video_duration_ts": measured_output["video_duration_ts"],
                "video_time_base": measured_output["video_time_base"],
                "audio_codec": "aac",
                "audio_bitrate_kbps": _J153_AAC_BITRATE_KBPS,
                "audio_input_sample_rate_hz": sample_rate,
                "audio_sample_rate_hz": measured_output["audio_sample_rate_hz"],
                "audio_channels": measured_output["audio_channels"],
                "audio_duration_ts": measured_output["audio_duration_ts"],
                "audio_time_base": measured_output["audio_time_base"],
                "video_minus_input_audio_delta": measured_output["video_minus_input_audio_delta"],
                "video_minus_muxed_audio_delta": measured_output["video_minus_muxed_audio_delta"],
                "muxed_audio_minus_input_delta": measured_output["muxed_audio_minus_input_delta"],
                "profile_id": profile["profile_id"],
                "fit_mode": profile["fit_mode"],
                "gap_color": profile["gap_color"],
                "filter_graph_input_mode": filter_graph_input_mode,
            },
        }
        try:
            serialized_report = json.dumps(
                output_report, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport J153 ne peut pas être encodé en JSON UTF-8 strict.") from exc
        if len(serialized_report) > _J153_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport hash-bound J153 dépasse 512 Kio.")
        if output_bytes + len(serialized_report) > _J153_OUTPUT_BYTES + _J153_REPORT_BYTES:
            raise FFmpegAdapterError("Les artefacts J153 dépassent le budget total de sortie.")
        _remaining(deadline)
        lease = _J153ProxyLease(
            temporary, output_path, expected_bytes=output_bytes, sha256=output_sha256, deadline=deadline,
        )
        temporary = None
        return {"video": lease.stream(), "report": (serialized_report,)}
    finally:
        if temporary is not None:
            temporary.cleanup()


def _j156_int(value: Any, minimum: int, maximum: int, label: str) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise FFmpegAdapterError(f"{label} doit être un entier exact compris entre {minimum} et {maximum}.")
    return value


def _j156_sha256(value: Any, label: str) -> str:
    if type(value) is not str or _J156_SHA256.fullmatch(value) is None:
        raise FFmpegAdapterError(f"{label} doit être un SHA-256 minuscule canonique.")
    return value


def _j156_ratio(numerator: int, denominator: int, unit: str) -> dict[str, str]:
    if type(numerator) is not int or type(denominator) is not int or denominator <= 0:
        raise FFmpegAdapterError("Un rapport J156 exige des entiers exacts et un dénominateur positif.")
    common = gcd(abs(numerator), denominator)
    return {
        "numerator": str(numerator // common),
        "denominator": str(denominator // common),
        "unit": unit,
    }


def _j156_round_ratio_away_from_zero(numerator: int, denominator: int) -> int:
    if type(numerator) is not int or type(denominator) is not int or denominator <= 0:
        raise FFmpegAdapterError("Une quantification J156 exige un rationnel exact avec dénominateur positif.")
    sign = -1 if numerator < 0 else 1
    quotient, remainder = divmod(abs(numerator), denominator)
    if remainder * 2 >= denominator:
        quotient += 1
    return sign * quotient


_J156_PLAN_FIELDS = {
    "format", "schema_version", "working_video_sha256", "selected_audio_track_sha256",
    "video_stream_index", "audio_stream_index", "video_duration_ms", "audio_duration_ms",
    "audio_offset_ms", "prior_plan_sha256", "prior_video_sha256", "prior_report_sha256",
    "declared_use", "declared_use_description", "targets", "settings", "segments", "gaps",
    "selected_segment_ids",
}
_J156_REPORT_FIELDS = {
    "format", "schema_version", "plan_sha256", "working_video_sha256", "selected_audio_track_sha256",
    "prior_plan_sha256", "prior_video_sha256", "prior_report_sha256", "output_video_sha256",
    "video_stream_index", "audio_stream_index", "video_duration_ms", "audio_duration_ms",
    "audio_offset_ms", "selected_segment_ids", "processed_segment_ids", "reused_segment_ids",
    "preserved_segment_ids", "gaps", "audio_mappings", "applied_settings", "applied_parameters",
    "provider", "engine", "model", "components", "license_gate", "losses", "automatic_scores",
    "visual_review", "singing_quality_review", "output_video_bytes", "output_duration_ms",
    "output_audio_policy", "declared_use", "declared_use_description", "license_review",
}


def _j156_strict_json(raw: bytes, label: str) -> Mapping[str, Any]:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    def reject_constant(_value: str) -> None:
        raise ValueError("non-finite number")

    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=object_pairs,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise FFmpegAdapterError(f"{label} n'est pas un objet JSON UTF-8 strict valide.") from exc
    if not isinstance(value, Mapping):
        raise FFmpegAdapterError(f"{label} doit être un objet JSON.")
    return value


def _j156_validate_j155_binding(
    raw_plan: bytes,
    raw_report: bytes,
    *,
    video_sha256: str,
    video_bytes: int,
    wav_sha256: str,
    wav_sample_rate: int,
    wav_channels: int,
    wav_frame_count: int,
) -> tuple[Mapping[str, Any], Mapping[str, Any], str, str]:
    plan_sha256 = hashlib.sha256(raw_plan).hexdigest()
    report_sha256 = hashlib.sha256(raw_report).hexdigest()
    plan = _j156_strict_json(raw_plan, "Le plan J155")
    report = _j156_strict_json(raw_report, "Le rapport J155")
    if set(plan) != _J156_PLAN_FIELDS or plan.get("format") != "owow-segmented-lipsync-correction-plan-v1" or plan.get("schema_version") != "1.0.0":
        raise FFmpegAdapterError("Le plan J155 doit respecter exactement le schéma versionné et fermé.")
    if set(report) != _J156_REPORT_FIELDS or report.get("format") != "owow-segmented-lipsync-correction-report-v1" or report.get("schema_version") != "1.0.0":
        raise FFmpegAdapterError("Le rapport J155 doit respecter exactement le schéma versionné et fermé.")

    plan_video_sha = _j156_sha256(plan["working_video_sha256"], "Le hash working_video du plan J155")
    plan_audio_sha = _j156_sha256(plan["selected_audio_track_sha256"], "Le hash audio du plan J155")
    if _j156_sha256(report["plan_sha256"], "Le hash plan du rapport J155") != plan_sha256:
        raise FFmpegAdapterError("Le rapport J155 ne lie pas les octets exacts du plan fourni.")
    if _j156_sha256(report["output_video_sha256"], "Le hash vidéo du rapport J155") != video_sha256:
        raise FFmpegAdapterError("Le rapport J155 ne lie pas les octets exacts de la vidéo silencieuse fournie.")
    if _j156_sha256(report["selected_audio_track_sha256"], "Le hash audio du rapport J155") != plan_audio_sha:
        raise FFmpegAdapterError("Le rapport J155 et le plan ne lient pas le même audio sélectionné.")
    if plan_audio_sha != wav_sha256:
        raise FFmpegAdapterError("Le WAV PCM16 doit être exactement l'audio hashé par le plan J155.")
    if _j156_sha256(report["working_video_sha256"], "Le hash vidéo de travail du rapport J155") != plan_video_sha:
        raise FFmpegAdapterError("Le rapport J155 et le plan ne lient pas la même vidéo de travail.")

    int_fields = {
        "video_stream_index": (0, _MAX_STREAMS - 1),
        "audio_stream_index": (0, _MAX_STREAMS - 1),
        "video_duration_ms": (1, _J156_MAX_DURATION_MS),
        "audio_duration_ms": (1, _J156_MAX_DURATION_MS),
        "audio_offset_ms": (-_J156_MAX_DURATION_MS, _J156_MAX_DURATION_MS),
    }
    for key, (minimum, maximum) in int_fields.items():
        plan_value = _j156_int(plan[key], minimum, maximum, f"{key} du plan J155")
        report_value = _j156_int(report[key], minimum, maximum, f"{key} du rapport J155")
        if plan_value != report_value:
            raise FFmpegAdapterError(f"Le champ {key} diffère entre plan et rapport J155.")
    video_duration_ms = plan["video_duration_ms"]
    audio_duration_ms = plan["audio_duration_ms"]
    offset_ms = plan["audio_offset_ms"]
    if _j156_round_ratio_away_from_zero(wav_frame_count * 1000, wav_sample_rate) != audio_duration_ms:
        raise FFmpegAdapterError("Les frames WAV PCM16 ne correspondent pas à la durée audio déclarée par J155.")
    if type(plan["declared_use"]) is not str or plan["declared_use"] not in {"commercial", "noncommercial"}:
        raise FFmpegAdapterError("Le declared_use J155 est absent ou invalide.")
    description = plan["declared_use_description"]
    if type(description) is not str or not 1 <= len(description) <= 512:
        raise FFmpegAdapterError("Le contexte declared_use_description J155 dépasse sa limite UTF-8.")
    try:
        description_bytes = description.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise FFmpegAdapterError("Le contexte declared_use_description J155 n'est pas un texte UTF-8 strict.") from exc
    if len(description_bytes) > 512:
        raise FFmpegAdapterError("Le contexte declared_use_description J155 dépasse sa limite UTF-8.")
    if report["declared_use"] != plan["declared_use"] or report["declared_use_description"] != description:
        raise FFmpegAdapterError("L'usage déclaré du rapport J155 diffère du plan.")
    if report["output_audio_policy"] != "video_only_no_audio" or report["license_gate"] != "approved":
        raise FFmpegAdapterError("Le rapport J155 doit déclarer une sortie silencieuse et une revue de licence approuvée.")
    license_review = report["license_review"]
    license_review_fields = {
        "manual_approval", "approved_by", "reviewed_at_utc", "rationale",
        "approval_reference", "prior_context_action",
    }
    if not isinstance(license_review, Mapping) or set(license_review) != license_review_fields:
        raise FFmpegAdapterError("L'objet license_review fermé du rapport J155 est absent ou mal formé.")
    if license_review["manual_approval"] is not True:
        raise FFmpegAdapterError("Le rapport J155 ne contient pas une approbation manuelle explicite.")
    for key, maximum in (("approved_by", 128), ("rationale", 2048), ("approval_reference", 512)):
        field_value = license_review[key]
        if type(field_value) is not str or not 1 <= len(field_value) <= maximum:
            raise FFmpegAdapterError(f"Le champ license_review.{key} du rapport J155 est invalide.")
    reviewed_at = license_review["reviewed_at_utc"]
    if (
        type(reviewed_at) is not str or len(reviewed_at) > 64
        or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", reviewed_at) is None
    ):
        raise FFmpegAdapterError("license_review.reviewed_at_utc doit être un timestamp UTC ISO fini en Z.")
    if license_review["prior_context_action"] not in {
        "not_applicable", "matched_prior", "reapproved_prior_context",
    }:
        raise FFmpegAdapterError("license_review.prior_context_action est invalide.")
    if _j156_int(report["output_video_bytes"], 1, _J156_VIDEO_INPUT_BYTES, "output_video_bytes J155") != video_bytes:
        raise FFmpegAdapterError("La taille vidéo fournie diffère du rapport J155.")
    _j156_int(report["output_duration_ms"], 1, _J156_MAX_DURATION_MS, "output_duration_ms J155")

    prior_keys = ("prior_plan_sha256", "prior_video_sha256", "prior_report_sha256")
    prior_values: list[str | None] = []
    for key in prior_keys:
        plan_value = plan[key]
        report_value = report[key]
        if plan_value is None:
            if report_value is not None:
                raise FFmpegAdapterError("Le rapport J155 annonce un artefact de reprise absent du plan.")
            prior_values.append(None)
        else:
            plan_hash = _j156_sha256(plan_value, f"{key} du plan J155")
            if _j156_sha256(report_value, f"{key} du rapport J155") != plan_hash:
                raise FFmpegAdapterError("Les hashes d'artefacts antérieurs J155 ne concordent pas.")
            prior_values.append(plan_hash)
    if any(value is None for value in prior_values) and any(value is not None for value in prior_values):
        raise FFmpegAdapterError("Les trois hashes de reprise J155 doivent être tous nuls ou tous présents.")

    segments = plan["segments"]
    gaps = plan["gaps"]
    if type(segments) is not list or not 1 <= len(segments) <= 4096 or type(gaps) is not list or len(gaps) > 4097:
        raise FFmpegAdapterError("Le plan J155 dépasse les plafonds de segments ou gaps.")
    raw_targets = plan["targets"]
    if type(raw_targets) is not list or not 1 <= len(raw_targets) <= 128:
        raise FFmpegAdapterError("Le plan J155 doit déclarer entre 1 et 128 cibles de face.")
    target_ids = {
        target.get("target_id") for target in raw_targets
        if isinstance(target, Mapping) and set(target) == {"target_id", "target_kind", "reference_box_ppm"}
        and type(target.get("target_id")) is str and target.get("target_kind") == "face_track"
    }
    if not target_ids or len(target_ids) != len(raw_targets):
        raise FFmpegAdapterError("Le plan J155 doit déclarer au moins une cible de face.")
    for target in raw_targets:
        box = target["reference_box_ppm"]
        if not isinstance(box, Mapping) or set(box) != {"x_ppm", "y_ppm", "width_ppm", "height_ppm"}:
            raise FFmpegAdapterError("Une boîte de référence de cible J155 est mal formée.")
        x = _j156_int(box["x_ppm"], 0, 1_000_000, "x_ppm cible J155")
        y = _j156_int(box["y_ppm"], 0, 1_000_000, "y_ppm cible J155")
        width = _j156_int(box["width_ppm"], 1, 1_000_000, "width_ppm cible J155")
        height = _j156_int(box["height_ppm"], 1, 1_000_000, "height_ppm cible J155")
        if x + width > 1_000_000 or y + height > 1_000_000:
            raise FFmpegAdapterError("La boîte de référence J155 sort du cadre normalisé.")
    settings = plan["settings"]
    settings_fields = {
        "correction_strength_ppm", "identity_preservation_ppm",
        "expression_preservation_ppm", "temporal_smoothing_ppm",
    }
    if not isinstance(settings, Mapping) or set(settings) != settings_fields:
        raise FFmpegAdapterError("Les réglages globaux du plan J155 ne respectent pas les clés fermées.")
    for key in settings_fields:
        _j156_int(settings[key], 0, 1_000_000, f"Réglage J155 {key}")
    applied_settings = report["applied_settings"]
    if (
        not isinstance(applied_settings, Mapping) or set(applied_settings) != settings_fields
        or any(type(applied_settings[key]) is not int or applied_settings[key] != settings[key] for key in settings_fields)
    ):
        raise FFmpegAdapterError("Les réglages appliqués du rapport J155 diffèrent du plan hash-lié.")
    intervals: list[tuple[int, int]] = []
    segment_ids: list[str] = []
    for segment in segments:
        if not isinstance(segment, Mapping) or set(segment) != {"segment_id", "start_ms", "end_ms", "target_id"}:
            raise FFmpegAdapterError("Un segment J155 ne respecte pas ses clés fermées.")
        segment_id = segment["segment_id"]
        if type(segment_id) is not str or not 1 <= len(segment_id) <= 32 or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", segment_id) is None:
            raise FFmpegAdapterError("Un segment J155 contient un ID invalide.")
        start = _j156_int(segment["start_ms"], 0, video_duration_ms, "start_ms du segment J155")
        end = _j156_int(segment["end_ms"], 1, video_duration_ms, "end_ms du segment J155")
        if start >= end or segment["target_id"] not in target_ids:
            raise FFmpegAdapterError("Un segment J155 a des bornes ou une cible incohérentes.")
        segment_ids.append(segment_id)
        intervals.append((start, end))
        mapped_start_ms = start + offset_ms
        mapped_end_ms = end + offset_ms
        if mapped_start_ms < 0 or mapped_end_ms > audio_duration_ms:
            raise FFmpegAdapterError("Le mapping audio du plan J155 sort de l'axe du WAV PCM16 lié.")
        mapped_start_sample = _j156_round_ratio_away_from_zero(mapped_start_ms * wav_sample_rate, 1000)
        mapped_end_sample = _j156_round_ratio_away_from_zero(mapped_end_ms * wav_sample_rate, 1000)
        if not 0 <= mapped_start_sample < mapped_end_sample <= wav_frame_count:
            raise FFmpegAdapterError("Le mapping J155 arrondi à la grille PCM16 sort des frames WAV disponibles.")
    if len(set(segment_ids)) != len(segment_ids) or any(
        intervals[index][0] >= intervals[index + 1][0] or intervals[index][1] > intervals[index + 1][0]
        for index in range(len(intervals) - 1)
    ):
        raise FFmpegAdapterError("Les segments J155 doivent avoir des IDs uniques et rester ordonnés/non chevauchants.")
    normalized_gaps: list[tuple[int, int]] = []
    for gap in gaps:
        if not isinstance(gap, Mapping) or set(gap) != {"start_ms", "end_ms"}:
            raise FFmpegAdapterError("Un gap J155 ne respecte pas ses clés fermées.")
        start = _j156_int(gap["start_ms"], 0, video_duration_ms, "start_ms du gap J155")
        end = _j156_int(gap["end_ms"], 1, video_duration_ms, "end_ms du gap J155")
        if start >= end:
            raise FFmpegAdapterError("Un gap J155 doit avoir une durée positive.")
        normalized_gaps.append((start, end))
    full_timeline = sorted(intervals + normalized_gaps)
    cursor = 0
    for start, end in full_timeline:
        if start != cursor:
            raise FFmpegAdapterError("Les segments et gaps J155 ne partitionnent pas exactement la durée vidéo.")
        cursor = end
    if cursor != video_duration_ms:
        raise FFmpegAdapterError("La partition J155 ne couvre pas la fin de la durée vidéo.")
    selected_ids = plan["selected_segment_ids"]
    if (
        type(selected_ids) is not list or not 1 <= len(selected_ids) <= 4096
        or any(type(value) is not str for value in selected_ids)
        or len(set(selected_ids)) != len(selected_ids) or not set(selected_ids).issubset(segment_ids)
    ):
        raise FFmpegAdapterError("selected_segment_ids doit être un sous-ensemble explicite et unique du plan J155.")
    if report["selected_segment_ids"] != selected_ids or report["processed_segment_ids"] != selected_ids:
        raise FFmpegAdapterError("Le rapport J155 ne confirme pas exactement la portée traitée du plan.")
    reused = report["reused_segment_ids"]
    preserved = report["preserved_segment_ids"]
    if any(type(items) is not list or len(items) > 4096 or any(type(item) is not str for item in items) for items in (reused, preserved)):
        raise FFmpegAdapterError("Les partitions d'IDs J155 sont mal formées.")
    partitions = [set(selected_ids), set(reused), set(preserved)]
    if (
        any(len(partition) != len(items) for partition, items in zip(partitions, (selected_ids, reused, preserved)))
        or partitions[0] & partitions[1] or partitions[0] & partitions[2] or partitions[1] & partitions[2]
        or set.union(*partitions) != set(segment_ids)
    ):
        raise FFmpegAdapterError("processed/reused/preserved J155 ne partitionnent pas les IDs du plan.")
    has_prior = prior_values[0] is not None
    prior_action = license_review["prior_context_action"]
    if reused and not has_prior:
        raise FFmpegAdapterError("Des IDs J155 ne peuvent pas être réutilisés sans les artefacts antérieurs liés.")
    if (not has_prior or not reused) and prior_action != "not_applicable":
        raise FFmpegAdapterError("L'action de contexte licence J155 doit être not_applicable sans reprise réutilisée.")
    if has_prior and reused and prior_action not in {"matched_prior", "reapproved_prior_context"}:
        raise FFmpegAdapterError("La réutilisation J155 exige une action licence explicite de contexte antérieur.")
    report_gaps = report["gaps"]
    if type(report_gaps) is not list or len(report_gaps) != len(gaps):
        raise FFmpegAdapterError("Les gaps du rapport J155 diffèrent du plan hash-lié.")
    for planned_gap, reported_gap in zip(gaps, report_gaps):
        if not isinstance(reported_gap, Mapping) or set(reported_gap) != {"start_ms", "end_ms"}:
            raise FFmpegAdapterError("Un gap du rapport J155 est mal formé.")
        if (
            type(reported_gap["start_ms"]) is not int or type(reported_gap["end_ms"]) is not int
            or dict(reported_gap) != dict(planned_gap)
        ):
            raise FFmpegAdapterError("Les bornes d'un gap du rapport J155 diffèrent du plan.")
    mappings = report["audio_mappings"]
    if type(mappings) is not list or len(mappings) != len(segments):
        raise FFmpegAdapterError("Le rapport J155 ne contient pas un mapping audio par segment.")
    for segment, mapping in zip(segments, mappings):
        if not isinstance(mapping, Mapping) or set(mapping) != {
            "segment_id", "video_start_ms", "video_end_ms", "audio_start_ms", "audio_end_ms",
        }:
            raise FFmpegAdapterError("Un mapping audio du rapport J155 est mal formé.")
        start, end = segment["start_ms"], segment["end_ms"]
        numeric_mapping_keys = ("video_start_ms", "video_end_ms", "audio_start_ms", "audio_end_ms")
        if any(type(mapping.get(key)) is not int for key in numeric_mapping_keys) or mapping != {
            "segment_id": segment["segment_id"], "video_start_ms": start, "video_end_ms": end,
            "audio_start_ms": start + offset_ms, "audio_end_ms": end + offset_ms,
        }:
            raise FFmpegAdapterError("Un mapping audio du rapport J155 diffère du plan et de l'offset explicite.")
    return plan, report, plan_sha256, report_sha256


def _j156_wav_metrics(path: Path, *, expected_sha256: str, deadline: float) -> dict[str, int]:
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or path.is_symlink() or not 44 < before.st_size <= _J156_WAV_INPUT_BYTES:
            raise FFmpegAdapterError("Le WAV J156 doit être un fichier temporaire régulier de 44 octets à 128 Mio.")
        with path.open("rb") as source:
            header = source.read(44)
        if len(header) != 44 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise FFmpegAdapterError("Le port audio exige un WAV RIFF/WAVE PCM16 classique.")
        if int.from_bytes(header[4:8], "little") != before.st_size - 8:
            raise FFmpegAdapterError("La taille RIFF déclarée ne correspond pas au WAV PCM16 complet.")
        if header[12:16] != b"fmt " or int.from_bytes(header[16:20], "little") != 16 or header[36:40] != b"data":
            raise FFmpegAdapterError("Le WAV doit contenir seulement le chunk fmt classique suivi de data.")
        format_tag, channels, sample_rate, byte_rate, block_align, bits = struct.unpack("<HHIIHH", header[20:36])
        if format_tag != 1 or bits != 16 or channels not in (1, 2):
            raise FFmpegAdapterError("Le WAV J156 doit être du PCM entier 16 bits mono ou stéréo.")
        if not _J156_SAMPLE_RATE_MIN <= sample_rate <= _J156_SAMPLE_RATE_MAX:
            raise FFmpegAdapterError("La fréquence WAV doit être comprise entre 8 et 48 kHz.")
        expected_align = channels * 2
        if block_align != expected_align or byte_rate != sample_rate * expected_align:
            raise FFmpegAdapterError("Les champs byte-rate et block-align du WAV sont incohérents.")
        data_bytes = int.from_bytes(header[40:44], "little")
        if before.st_size != 44 + data_bytes or data_bytes <= 0 or data_bytes % expected_align:
            raise FFmpegAdapterError("Le chunk PCM WAV est vide, tronqué, additionnel ou sans frames complètes.")
        frame_count = data_bytes // expected_align
        if frame_count > sample_rate * (_J156_MAX_DURATION_MS // 1000):
            raise FFmpegAdapterError("Le WAV PCM16 dépasse 300 secondes.")
        digest, hashed_bytes = _sha256_file(path, maximum=_J156_WAV_INPUT_BYTES, deadline=deadline)
        after = path.lstat()
        if digest != expected_sha256 or hashed_bytes != before.st_size or (
            before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns
        ) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise FFmpegAdapterError("Le WAV PCM16 a changé après son hashage ou pendant sa validation.")
    except OSError as exc:
        raise FFmpegAdapterError("Le WAV PCM16 temporaire est inaccessible.") from exc
    return {
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "pcm_frame_count": frame_count,
        "pcm_data_bytes": data_bytes,
        "wav_bytes": before.st_size,
    }


def _j156_probe_video(raw: bytes) -> dict[str, Any]:
    value = _strict_ffprobe_json(raw)
    streams = value.get("streams")
    if type(streams) is not list or len(streams) != 1 or not isinstance(streams[0], Mapping):
        raise FFmpegAdapterError("La vidéo silencieuse J155 doit contenir exactement un flux vidéo.")
    stream = streams[0]
    if stream.get("index") != 0 or stream.get("codec_type") != "video":
        raise FFmpegAdapterError("La vidéo silencieuse J155 doit exposer un unique flux vidéo global 0.")
    duration, time_base, start_pts, duration_ts, width, height = _scene_interval_source_properties(
        raw, selected_index=0,
    )
    codec_name = _bounded_text(stream.get("codec_name"), 32)
    if codec_name is None:
        raise FFmpegAdapterError("Le codec vidéo source J155 est absent ou invalide.")
    frame_text = stream.get("nb_read_frames")
    if type(frame_text) is not str or len(frame_text) > 8 or re.fullmatch(r"[1-9][0-9]*", frame_text) is None:
        raise FFmpegAdapterError("ffprobe -count_frames doit fournir un nombre exact de frames vidéo J155.")
    frame_count = int(frame_text)
    if frame_count > _J156_VIDEO_FRAME_COUNT_MAX:
        raise FFmpegAdapterError("La vidéo J155 dépasse le plafond de 9000 frames mesurées.")
    if not _J156_INT64_MIN <= start_pts <= _J156_INT64_MAX or not 1 <= duration_ts <= _J156_INT64_MAX:
        raise FFmpegAdapterError("Les timestamps durée vidéo J155 doivent être des entiers int64 exacts.")
    if not _J156_INT64_MIN <= start_pts + duration_ts <= _J156_INT64_MAX:
        raise FFmpegAdapterError("La fin PTS vidéo J155 dépasse la plage int64.")
    num_text, den_text = time_base.split("/", 1)
    duration_num, duration_den = duration_ts * int(num_text), int(den_text)
    if duration_num <= 0 or duration_num > _J156_MAX_DURATION_MS * duration_den:
        raise FFmpegAdapterError("La durée vidéo exacte J155 dépasse 300 secondes.")
    if frame_count * duration_den > 30 * duration_num:
        raise FFmpegAdapterError("La cadence vidéo moyenne J155 dépasse le profil maximal de 30 images/seconde.")
    duration_ms = _j156_round_ratio_away_from_zero(duration_num * 1000, duration_den)
    if duration_ms < 1:
        raise FFmpegAdapterError("La durée vidéo exacte J155 est inférieure à une milliseconde.")
    return {
        "codec_name": codec_name,
        "width_px": width,
        "height_px": height,
        "start_pts": start_pts,
        "duration_ts": duration_ts,
        "time_base": time_base,
        "frame_count": frame_count,
        "duration_num": duration_num,
        "duration_den": duration_den,
        "duration_ms": duration_ms,
        "format_duration_seconds": str(duration),
    }


def _j156_preflight(ffmpeg: str, cwd: str, deadline: float) -> tuple[int, int]:
    def bounded_listing(option: str) -> str:
        chunks = _stream_stdout(
            ffmpeg,
            ["-hide_banner", option],
            cwd=cwd,
            deadline=deadline,
            max_bytes=_J156_LISTING_OUTPUT_BYTES,
            capture_stderr=True,
        )
        try:
            return b"".join(chunks).decode("utf-8", errors="replace")
        except UnicodeError as exc:
            raise FFmpegAdapterError("Une liste de capacité FFmpeg J156 est illisible.") from exc

    filters = bounded_listing("-filters")
    required_filters = {"atrim", "adelay", "apad", "asetpts"}
    available_filters = {
        match.group(1)
        for line in filters.splitlines()
        if (match := re.match(r"^\s*[A-Za-z.]{3}\s+([A-Za-z0-9_]+)\s+", line)) is not None
    }
    if not required_filters.issubset(available_filters):
        raise FFmpegAdapterError("Le build FFmpeg ne fournit pas tous les filtres audio requis pour J156.")
    encoders = bounded_listing("-encoders")
    if not any(
        len(fields := line.split()) >= 2 and fields[0].startswith("A") and fields[1] == "aac"
        for line in encoders.splitlines()
    ):
        raise FFmpegAdapterError("L'encodeur AAC natif requis pour J156 est absent du build FFmpeg.")
    muxers = bounded_listing("-muxers")
    if not any(
        len(fields := line.split()) >= 2 and fields[0] == "E" and fields[1] == "mp4"
        for line in muxers.splitlines()
    ):
        raise FFmpegAdapterError("Le muxer MP4 requis pour J156 est absent du build FFmpeg.")
    captured = sum(len(item.encode("utf-8")) for item in (filters, encoders, muxers))
    return captured, 3


def _j156_validate_output_probe(
    raw: bytes,
    *,
    source_video: Mapping[str, Any],
    expected_audio_frames: int,
    expected_rate: int,
    expected_channels: int,
) -> dict[str, Any]:
    value = _strict_ffprobe_json(raw)
    format_value, streams = value.get("format"), value.get("streams")
    if not isinstance(format_value, Mapping) or type(streams) is not list or len(streams) != 2:
        raise FFmpegAdapterError("Le MP4 final J156 doit contenir exactement une vidéo et un audio AAC.")
    format_name = format_value.get("format_name")
    if type(format_name) is not str or "mp4" not in format_name.split(","):
        raise FFmpegAdapterError("La sortie J156 n'est pas un conteneur MP4 reconnu.")
    videos = [item for item in streams if isinstance(item, Mapping) and item.get("codec_type") == "video"]
    audios = [item for item in streams if isinstance(item, Mapping) and item.get("codec_type") == "audio"]
    if len(videos) != 1 or len(audios) != 1:
        raise FFmpegAdapterError("La sortie J156 ne peut contenir que les deux flux explicitement mappés.")
    video, audio = videos[0], audios[0]
    if video.get("index") != 0 or video.get("codec_name") != source_video["codec_name"]:
        raise FFmpegAdapterError("Le flux vidéo J156 n'a pas conservé le codec vidéo source stream-copy.")
    if video.get("width") != source_video["width_px"] or video.get("height") != source_video["height_px"]:
        raise FFmpegAdapterError("Le mux J156 a modifié les dimensions vidéo source.")
    if video.get("start_pts") != 0:
        raise FFmpegAdapterError("La vidéo muxée J156 doit commencer au PTS zéro après rebasing explicite.")
    output_duration_ts = video.get("duration_ts")
    output_time_base = _canonical_scene_time_base(video.get("time_base"))
    output_num, output_den = (int(part) for part in output_time_base.split("/", 1))
    if type(output_duration_ts) is not int or not 1 <= output_duration_ts <= _J156_INT64_MAX:
        raise FFmpegAdapterError("La durée PTS de sortie vidéo J156 est absente ou invalide.")
    if output_duration_ts * output_num * source_video["duration_den"] != source_video["duration_num"] * output_den:
        raise FFmpegAdapterError("Le stream-copy J156 a modifié la durée exacte de la vidéo.")
    frame_text = video.get("nb_read_frames")
    if type(frame_text) is not str or re.fullmatch(r"[1-9][0-9]*", frame_text) is None:
        raise FFmpegAdapterError("ffprobe -count_frames n'a pas mesuré les frames vidéo J156.")
    video_frames = int(frame_text)
    if video_frames != source_video["frame_count"] or video_frames > _J156_VIDEO_FRAME_COUNT_MAX:
        raise FFmpegAdapterError("Le nombre de frames vidéo diffère après le mux stream-copy.")

    if audio.get("index") != 1 or audio.get("codec_name") != "aac" or audio.get("profile") != "LC":
        raise FFmpegAdapterError("Le second flux de sortie J156 doit être encodé en AAC-LC natif.")
    if audio.get("start_pts") != 0:
        raise FFmpegAdapterError("La piste AAC J156 doit commencer au PTS zéro.")
    audio_rate_value = audio.get("sample_rate")
    if type(audio_rate_value) is str and re.fullmatch(r"[1-9][0-9]{0,5}", audio_rate_value) is not None:
        audio_rate_value = int(audio_rate_value)
    audio_rate = _j156_int(audio_rate_value, _J156_SAMPLE_RATE_MIN, _J156_SAMPLE_RATE_MAX, "sample_rate AAC")
    audio_channels = _j156_int(audio.get("channels"), 1, 2, "channels AAC")
    if audio_rate != expected_rate or audio_channels != expected_channels:
        raise FFmpegAdapterError("La cadence ou le nombre de canaux AAC diffère du WAV PCM16 lié.")
    measured_bitrate_value = audio.get("bit_rate")
    if (
        type(measured_bitrate_value) is not str
        or re.fullmatch(r"[1-9][0-9]{0,8}", measured_bitrate_value) is None
    ):
        raise FFmpegAdapterError("ffprobe n'a pas mesuré un bitrate AAC entier positif explicite.")
    measured_bitrate_bps = int(measured_bitrate_value)
    if measured_bitrate_bps > _J156_AAC_BITRATE_MAX_BPS:
        raise FFmpegAdapterError("Le bitrate AAC mesuré dépasse le plafond de 512000 b/s.")
    audio_time_base = _canonical_scene_time_base(audio.get("time_base"))
    audio_num, audio_den = (int(part) for part in audio_time_base.split("/", 1))
    audio_duration_ts = audio.get("duration_ts")
    if type(audio_duration_ts) is not int or not 1 <= audio_duration_ts <= _J156_INT64_MAX:
        raise FFmpegAdapterError("La durée de la piste AAC J156 est absente ou invalide.")
    aac_frame_text = audio.get("nb_read_frames")
    if type(aac_frame_text) is not str or re.fullmatch(r"[1-9][0-9]*", aac_frame_text) is None:
        raise FFmpegAdapterError("ffprobe -count_frames n'a pas mesuré les frames AAC J156.")
    aac_frame_count = int(aac_frame_text)
    maximum_aac_frames = (expected_audio_frames + _J156_AAC_FRAME_SAMPLES - 1) // _J156_AAC_FRAME_SAMPLES + 2
    if not 1 <= aac_frame_count <= maximum_aac_frames:
        raise FFmpegAdapterError("Le nombre d'access units AAC dépasse la borne calculée depuis les samples attendus.")
    audio_sample_delta_num = audio_duration_ts * audio_num * expected_rate - expected_audio_frames * audio_den
    if abs(audio_sample_delta_num) > _J156_AAC_FRAME_SAMPLES * audio_den:
        raise FFmpegAdapterError("La durée AAC muxée diffère de la PCM préparée de plus d'un access unit de 1024 samples.")
    audio_video_delta_num = audio_duration_ts * audio_num * output_den - output_duration_ts * output_num * audio_den
    audio_video_delta_den = audio_den * output_den
    audio_video_sample_delta_num = audio_video_delta_num * expected_rate
    if abs(audio_video_delta_num) * expected_rate > (
        _J156_AAC_FRAME_SAMPLES * audio_video_delta_den
    ):
        raise FFmpegAdapterError("L'écart exact de durée AAC/vidéo dépasse un access unit AAC.")
    return {
        "video_start_pts": 0,
        "video_duration_ts": output_duration_ts,
        "video_time_base": output_time_base,
        "video_frame_count": video_frames,
        "audio_start_pts": 0,
        "audio_duration_ts": audio_duration_ts,
        "audio_time_base": audio_time_base,
        "aac_frame_count": aac_frame_count,
        "audio_sample_rate_hz": audio_rate,
        "audio_channels": audio_channels,
        "profile": "LC",
        "target_audio_bitrate_bps": _J156_AAC_BITRATE_BPS,
        "measured_audio_bitrate_bps": measured_bitrate_bps,
        "aac_access_unit_samples": _J156_AAC_FRAME_SAMPLES,
        "maximum_duration_delta_samples": _J156_AAC_FRAME_SAMPLES,
        "maximum_duration_delta_ratio": _j156_ratio(_J156_AAC_FRAME_SAMPLES, expected_rate, "seconds"),
        "audio_minus_video_sample_delta": _j156_ratio(audio_video_sample_delta_num, audio_video_delta_den, "samples"),
        "aac_minus_pcm_sample_delta": _j156_ratio(audio_sample_delta_num, audio_den, "samples"),
        "audio_minus_video_duration": _j156_ratio(audio_video_delta_num, audio_video_delta_den, "seconds"),
    }


class _J156MuxLease:
    """Keep the fully validated J156 MP4 in temporary storage while its artifact is staged."""

    def __init__(self, temporary: tempfile.TemporaryDirectory, path: Path, *, expected_bytes: int, sha256: str, deadline: float) -> None:
        self.temporary = temporary
        self.path = path
        self.expected_bytes = expected_bytes
        self.sha256 = sha256
        self.deadline = deadline
        self.closed = False

    def stream(self) -> "_J156MuxStream":
        return _J156MuxStream(self)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temporary.cleanup()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


class _J156MuxStream:
    def __init__(self, lease: _J156MuxLease) -> None:
        self.lease = lease
        self.source: Any = None
        self.total = 0
        self.digest = hashlib.sha256()
        self.closed = False

    def __iter__(self) -> "_J156MuxStream":
        return self

    def __next__(self) -> bytes:
        if self.closed:
            raise StopIteration
        if self.lease.closed:
            self.close()
            raise FFmpegAdapterError("Le staging temporaire J156 a été fermé avant lecture complète.")
        try:
            if self.source is None:
                info = self.lease.path.stat()
                if info.st_size != self.lease.expected_bytes or info.st_size > _J156_VIDEO_OUTPUT_BYTES:
                    raise FFmpegAdapterError("La taille du MP4 J156 a changé après validation.")
                self.source = self.lease.path.open("rb")
            _remaining(self.lease.deadline)
            chunk = self.source.read(_READ_CHUNK)
        except OSError as exc:
            self.close()
            raise FFmpegAdapterError("Le MP4 J156 temporaire est inaccessible au staging.") from exc
        if chunk:
            self.total += len(chunk)
            if self.total > self.lease.expected_bytes or self.total > _J156_VIDEO_OUTPUT_BYTES:
                self.close()
                raise FFmpegAdapterError("Le MP4 J156 dépasse son plafond pendant le staging.")
            self.digest.update(chunk)
            return chunk
        if self.total != self.lease.expected_bytes or self.digest.hexdigest() != self.lease.sha256:
            self.close()
            raise FFmpegAdapterError("Le hash ou la taille du MP4 J156 a changé pendant le staging.")
        self.close()
        raise StopIteration

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self.source is not None:
                self.source.close()
        finally:
            self.lease.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def _mux_j155_silent_video_wav_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Attach only the exact hash-bound J155 PCM16 WAV to its silent MP4."""
    del context
    _require_no_parameters(parameters)
    ports = _exact_ports(inputs, {"video", "plan", "report", "audio"})
    if any(len(ports[name]) != 1 for name in ("video", "plan", "report", "audio")):
        raise FFmpegAdapterError("J156 exige exactement un MP4, plan J155, rapport J155 et WAV PCM16.")

    deadline = time.monotonic() + _J156_TIMEOUT_SECONDS
    raw_plan = _read_bounded_artifact(ports["plan"][0], maximum=_J156_PLAN_BYTES, deadline=deadline, label="Le plan J155")
    raw_j155_report = _read_bounded_artifact(
        ports["report"][0], maximum=_J156_J155_REPORT_BYTES, deadline=deadline, label="Le rapport J155",
    )
    if not raw_plan or not raw_j155_report:
        raise FFmpegAdapterError("Le plan et le rapport J155 doivent être non vides.")
    plan_sha256 = hashlib.sha256(raw_plan).hexdigest()
    j155_report_sha256 = hashlib.sha256(raw_j155_report).hexdigest()

    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(prefix="owow-ffmpeg-j156-audio-mux-")
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        video_path = directory / "j155-silent.mp4"
        video_hasher = hashlib.sha256()
        video_bytes = _copy_bounded_reader(
            ports["video"][0], video_path, maximum=_J156_VIDEO_INPUT_BYTES, deadline=deadline,
            label="La vidéo silencieuse J155", hasher=video_hasher,
        )
        if video_bytes < 12:
            raise FFmpegAdapterError("Le MP4 silencieux J155 est vide ou tronqué.")
        try:
            with video_path.open("rb") as source:
                if source.read(12)[4:8] not in _MP4_BRANDS:
                    raise FFmpegAdapterError("L'entrée vidéo J156 n'a pas de signature MP4 reconnue.")
        except OSError as exc:
            raise FFmpegAdapterError("Le MP4 silencieux J155 est inaccessible après staging.") from exc
        video_sha256 = video_hasher.hexdigest()

        wav_path = directory / "selected-audio.wav"
        wav_hasher = hashlib.sha256()
        wav_bytes = _copy_bounded_reader(
            ports["audio"][0], wav_path, maximum=_J156_WAV_INPUT_BYTES, deadline=deadline,
            label="Le WAV PCM16 J155", hasher=wav_hasher,
        )
        if wav_bytes <= 44:
            raise FFmpegAdapterError("Le WAV PCM16 lié à J155 est vide.")
        wav_sha256 = wav_hasher.hexdigest()
        wav_metrics = _j156_wav_metrics(wav_path, expected_sha256=wav_sha256, deadline=deadline)
        plan, j155_report, plan_sha256, j155_report_sha256 = _j156_validate_j155_binding(
            raw_plan, raw_j155_report,
            video_sha256=video_sha256,
            video_bytes=video_bytes,
            wav_sha256=wav_sha256,
            wav_sample_rate=wav_metrics["sample_rate_hz"],
            wav_channels=wav_metrics["channels"],
            wav_frame_count=wav_metrics["pcm_frame_count"],
        )
        input_total = video_bytes + wav_bytes + len(raw_plan) + len(raw_j155_report)
        if input_total > _J156_INPUT_BYTES_TOTAL:
            raise FFmpegAdapterError("Les entrées J156 dépassent le total de 389 Mio.")
        if video_bytes + wav_bytes > _J156_STAGING_MEDIA_BYTES:
            raise FFmpegAdapterError("Les entrées média dépassent le staging J156.")

        ffprobe = _resolve_binary("ffprobe")
        ffmpeg = _resolve_binary("ffmpeg")
        captured_bytes = 0
        probe_args = [
            "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
            "-count_frames", "-show_entries",
            "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,codec_name,time_base,start_pts,duration_ts,duration,width,height,avg_frame_rate,nb_frames,nb_read_frames",
            "-show_format", "-show_streams", "-of", "json", str(video_path),
        ]
        raw_video_probe = b"".join(_stream_stdout(
            ffprobe, probe_args, cwd=str(directory), deadline=deadline, max_bytes=256 * 1024,
        ))
        captured_bytes += len(raw_video_probe)
        source_video = _j156_probe_video(raw_video_probe)
        if source_video["duration_ms"] != j155_report["output_duration_ms"]:
            raise FFmpegAdapterError("La durée vidéo mesurée ne correspond pas au rapport J155.")

        sample_rate = wav_metrics["sample_rate_hz"]
        channels = wav_metrics["channels"]
        input_frames = wav_metrics["pcm_frame_count"]
        offset_ms = plan["audio_offset_ms"]
        offset_numerator = offset_ms * sample_rate
        offset_samples = _j156_round_ratio_away_from_zero(offset_numerator, 1000)
        offset_residual = _j156_ratio(offset_numerator - offset_samples * 1000, 1000, "samples")
        video_duration_num, video_duration_den = source_video["duration_num"], source_video["duration_den"]
        output_pcm_frames = _j156_round_ratio_away_from_zero(video_duration_num * sample_rate, video_duration_den)
        duration_rounding_residual = _j156_ratio(
            video_duration_num * sample_rate - output_pcm_frames * video_duration_den,
            video_duration_den,
            "samples",
        )
        if not 1 <= output_pcm_frames <= sample_rate * 300:
            raise FFmpegAdapterError("Le nombre PCM cible calculé depuis la durée vidéo dépasse 300 secondes.")
        if offset_samples >= 0:
            leading_discarded = offset_samples
            leading_silence = 0
            if leading_discarded >= input_frames:
                raise FFmpegAdapterError("L'offset J155 retirerait toute la piste audio; aucun chevauchement n'est conservé.")
            source_copied = min(input_frames - leading_discarded, output_pcm_frames)
            trailing_discarded = input_frames - leading_discarded - source_copied
            trailing_silence = output_pcm_frames - source_copied
            audio_filter_prefix = f"atrim=start_sample={offset_samples},asetpts=PTS-STARTPTS"
        else:
            leading_silence = -offset_samples
            leading_discarded = 0
            if leading_silence >= output_pcm_frames:
                raise FFmpegAdapterError("L'offset négatif place tout le WAV après la durée vidéo.")
            source_copied = min(input_frames, output_pcm_frames - leading_silence)
            if source_copied <= 0:
                raise FFmpegAdapterError("L'offset négatif ne laisse aucun sample source dans la vidéo.")
            trailing_discarded = input_frames - source_copied
            trailing_silence = output_pcm_frames - leading_silence - source_copied
            audio_filter_prefix = f"asetpts=PTS-STARTPTS,adelay={leading_silence}S:all=1"
        audio_filter = (
            f"[1:a:0]{audio_filter_prefix},apad=whole_len={output_pcm_frames},"
            f"atrim=end_sample={output_pcm_frames},asetpts=NB_CONSUMED_SAMPLES/SR/TB[aout]"
        )

        listing_bytes, preflight_processes = _j156_preflight(ffmpeg, str(directory), deadline)
        if 1 + preflight_processes + 1 + 1 > _J156_PROCESS_COUNT_MAX:
            raise FFmpegAdapterError("Le nombre de sous-processus J156 dépasse le plafond de six.")
        captured_bytes += listing_bytes
        if captured_bytes > _J156_PROCESS_CAPTURE_BYTES_TOTAL:
            raise FFmpegAdapterError("Le préflight J156 dépasse 4 Mio de sorties capturées cumulées.")
        output_path = directory / "muxed.mp4"
        ffmpeg_args = [
            "-nostdin", "-hide_banner", "-loglevel", "info", "-nostats", "-xerror",
            "-copyts", "-start_at_zero", "-filter_threads", "1", "-filter_complex_threads", "1",
            "-protocol_whitelist", "file,pipe", "-threads", "1", "-i", str(video_path),
            "-protocol_whitelist", "file,pipe", "-threads", "1", "-i", str(wav_path),
            "-filter_complex", audio_filter,
            "-map", "0:0", "-map", "[aout]", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1",
            "-c:v", "copy", "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "320k",
            "-ar", str(sample_rate), "-ac", str(channels),
            "-threads:v", "1", "-threads:a", "1", "-avoid_negative_ts", "make_zero",
            "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1",
        ]
        stderr_capture = bytearray()
        output_size = 0
        output_digest = hashlib.sha256()
        try:
            with output_path.open("xb") as target:
                process_chunks = _stream_stdout_bounded_stderr(
                    ffmpeg, ffmpeg_args, cwd=str(directory), deadline=deadline,
                    max_stdout_bytes=_J156_VIDEO_OUTPUT_BYTES,
                    max_stderr_bytes=_J156_PROCESS_OUTPUT_BYTES,
                    stderr_capture=stderr_capture,
                )
                for chunk in _validate_mp4_stream(process_chunks):
                    _remaining(deadline)
                    output_size += len(chunk)
                    if output_size > _J156_VIDEO_OUTPUT_BYTES:
                        raise FFmpegAdapterError("Le MP4 final J156 dépasse 272 Mio.")
                    target.write(chunk)
                    output_digest.update(chunk)
        except OSError as exc:
            raise FFmpegAdapterError("Le MP4 final J156 ne peut pas être écrit dans le staging temporaire.") from exc
        if output_size < 12 or output_path.stat().st_size != output_size:
            raise FFmpegAdapterError("Le processus AAC n'a pas produit un MP4 complet.")
        output_sha256 = output_digest.hexdigest()
        captured_bytes += len(stderr_capture)
        if captured_bytes > _J156_PROCESS_CAPTURE_BYTES_TOTAL:
            raise FFmpegAdapterError("Les sorties subprocess J156 dépassent 4 Mio au total.")

        output_probe_args = [
            "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
            "-count_frames", "-show_entries",
            "format=format_name,duration:stream=index,codec_type,codec_name,profile,time_base,start_pts,duration_ts,width,height,avg_frame_rate,nb_frames,nb_read_frames,sample_rate,channels,bit_rate",
            "-show_format", "-show_streams", "-of", "json", str(output_path),
        ]
        raw_output_probe = b"".join(_stream_stdout(
            ffprobe, output_probe_args, cwd=str(directory), deadline=deadline, max_bytes=256 * 1024,
        ))
        captured_bytes += len(raw_output_probe)
        if captured_bytes > _J156_PROCESS_CAPTURE_BYTES_TOTAL:
            raise FFmpegAdapterError("Les probes J156 dépassent 4 Mio de sorties capturées cumulées.")
        output_probe = _j156_validate_output_probe(
            raw_output_probe,
            source_video=source_video,
            expected_audio_frames=output_pcm_frames,
            expected_rate=sample_rate,
            expected_channels=channels,
        )
        if output_size + video_bytes + wav_bytes > _J156_STAGING_MEDIA_BYTES:
            raise FFmpegAdapterError("Le staging média dépasse 656 Mio (MP4 source + WAV + MP4 final).")
        if output_size + _J156_REPORT_BYTES > _J156_OUTPUT_BYTES_TOTAL:
            raise FFmpegAdapterError("Les artefacts J156 dépassent 276 Mio de sortie totale.")
        output_report = {
            "format": "owow-j156-silent-video-audio-mux-report-v1",
            "schema_version": "1.0.0",
            "video_sha256": video_sha256,
            "plan_sha256": plan_sha256,
            "j155_report_sha256": j155_report_sha256,
            "audio_wav_sha256": wav_sha256,
            "working_video_sha256": plan["working_video_sha256"],
            "selected_audio_track_sha256": plan["selected_audio_track_sha256"],
            "video_stream_index": plan["video_stream_index"],
            "audio_stream_index": plan["audio_stream_index"],
            "video_duration_ms": plan["video_duration_ms"],
            "audio_duration_ms": plan["audio_duration_ms"],
            "audio_offset_ms": offset_ms,
            "video": {
                "codec_name": source_video["codec_name"],
                "width_px": source_video["width_px"],
                "height_px": source_video["height_px"],
                "start_pts": source_video["start_pts"],
                "duration_ts": source_video["duration_ts"],
                "time_base": source_video["time_base"],
                "frame_count": source_video["frame_count"],
            },
            "audio": {
                "sample_rate_hz": sample_rate,
                "channels": channels,
                "input_pcm_frame_count": input_frames,
                "input_duration_ratio": _j156_ratio(input_frames, sample_rate, "seconds"),
                "offset_samples": offset_samples,
                "offset_rounding_residual_samples": offset_residual,
                "leading_samples_discarded": leading_discarded,
                "leading_silence_samples": leading_silence,
                "source_samples_copied": source_copied,
                "trailing_samples_discarded": trailing_discarded,
                "trailing_silence_samples": trailing_silence,
                "output_pcm_frame_count": output_pcm_frames,
                "output_duration_ratio": _j156_ratio(output_pcm_frames, sample_rate, "seconds"),
                "output_duration_rounding_residual_samples": duration_rounding_residual,
            },
            "output": {
                "sha256": output_sha256,
                "bytes": output_size,
                "container": "mp4",
                "container_profile": "fragmented_mp4_review",
                "video_codec": source_video["codec_name"],
                "audio_codec": "aac",
                **output_probe,
            },
        }
        try:
            serialized_report = json.dumps(
                output_report, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport J156 ne peut pas être sérialisé en JSON strict.") from exc
        if len(serialized_report) > _J156_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport fermé J156 dépasse 4 Mio.")
        if len(raw_plan) + len(raw_j155_report) + len(serialized_report) > _J156_JSON_BUFFER_BYTES:
            raise FFmpegAdapterError("Les buffers JSON J156 dépassent 9 Mio.")
        if output_size + len(serialized_report) > _J156_OUTPUT_BYTES_TOTAL:
            raise FFmpegAdapterError("La vidéo et le rapport J156 dépassent 276 Mio au total.")
        _remaining(deadline)
        lease = _J156MuxLease(
            temporary, output_path, expected_bytes=output_size, sha256=output_sha256, deadline=deadline,
        )
        temporary = None
        return {"video": lease.stream(), "report": (serialized_report,)}
    finally:
        if temporary is not None:
            temporary.cleanup()


def _j157_validate_approval(parameters: Mapping[str, Any]) -> tuple[str, str]:
    if not isinstance(parameters, Mapping) or set(parameters) != {"approval"}:
        raise FFmpegAdapterError("J157 exige uniquement une approbation explicite liée aux deux hashes.")
    approval = parameters.get("approval")
    if not isinstance(approval, Mapping) or set(approval) != {"approved", "video_sha256", "report_sha256"}:
        raise FFmpegAdapterError("L'approbation J157 doit contenir exactement approved et les deux SHA-256.")
    if approval.get("approved") is not True:
        raise FFmpegAdapterError("Le remux J157 exige une approbation humaine explicite à true.")
    video_sha256 = approval.get("video_sha256")
    report_sha256 = approval.get("report_sha256")
    if type(video_sha256) is not str or _J157_SHA256.fullmatch(video_sha256) is None:
        raise FFmpegAdapterError("Le SHA-256 approuvé du MP4 J156 doit être canonique.")
    if type(report_sha256) is not str or _J157_SHA256.fullmatch(report_sha256) is None:
        raise FFmpegAdapterError("Le SHA-256 approuvé du rapport J156 doit être canonique.")
    return video_sha256, report_sha256


_J157_J156_REPORT_FIELDS = {
    "format", "schema_version", "video_sha256", "plan_sha256", "j155_report_sha256",
    "audio_wav_sha256", "working_video_sha256", "selected_audio_track_sha256",
    "video_stream_index", "audio_stream_index", "video_duration_ms", "audio_duration_ms",
    "audio_offset_ms", "video", "audio", "output",
}
_J157_J156_OUTPUT_FIELDS = {
    "sha256", "bytes", "container", "container_profile", "video_codec", "audio_codec",
    "video_start_pts", "video_duration_ts", "video_time_base", "video_frame_count",
    "audio_start_pts", "audio_duration_ts", "audio_time_base", "aac_frame_count",
    "audio_sample_rate_hz", "audio_channels", "profile", "target_audio_bitrate_bps",
    "measured_audio_bitrate_bps", "aac_access_unit_samples", "maximum_duration_delta_samples",
    "maximum_duration_delta_ratio", "audio_minus_video_sample_delta", "aac_minus_pcm_sample_delta",
    "audio_minus_video_duration",
}
_J157_J156_VIDEO_FIELDS = {
    "codec_name", "width_px", "height_px", "start_pts", "duration_ts", "time_base", "frame_count",
}
_J157_J156_AUDIO_FIELDS = {
    "sample_rate_hz", "channels", "input_pcm_frame_count", "input_duration_ratio", "offset_samples",
    "offset_rounding_residual_samples", "leading_samples_discarded", "leading_silence_samples",
    "source_samples_copied", "trailing_samples_discarded", "trailing_silence_samples",
    "output_pcm_frame_count", "output_duration_ratio", "output_duration_rounding_residual_samples",
}


def _j157_read_j156_report(
    raw: bytes,
    *,
    video_sha256: str,
    video_bytes: int,
) -> Mapping[str, Any]:
    report = _j156_strict_json(raw, "Le rapport J156")
    if set(report) != _J157_J156_REPORT_FIELDS:
        raise FFmpegAdapterError("Le rapport J156 ne respecte pas ses clés fermées.")
    if report.get("format") != "owow-j156-silent-video-audio-mux-report-v1" or report.get("schema_version") != "1.0.0":
        raise FFmpegAdapterError("J157 accepte uniquement le rapport J156 versionné 1.0.0.")
    for key in (
        "video_sha256", "plan_sha256", "j155_report_sha256", "audio_wav_sha256",
        "working_video_sha256", "selected_audio_track_sha256",
    ):
        _j156_sha256(report.get(key), f"Le hash {key} du rapport J156")
    _j156_int(report.get("video_stream_index"), 0, _MAX_STREAMS - 1, "video_stream_index du rapport J156")
    _j156_int(report.get("audio_stream_index"), 0, _MAX_STREAMS - 1, "audio_stream_index du rapport J156")
    _j156_int(report.get("video_duration_ms"), 1, _J157_MAX_DURATION_SECONDS * 1000, "video_duration_ms du rapport J156")
    _j156_int(report.get("audio_duration_ms"), 1, _J157_MAX_DURATION_SECONDS * 1000, "audio_duration_ms du rapport J156")
    _j156_int(report.get("audio_offset_ms"), -_J157_MAX_DURATION_SECONDS * 1000, _J157_MAX_DURATION_SECONDS * 1000, "audio_offset_ms du rapport J156")
    output = report.get("output")
    if not isinstance(output, Mapping) or set(output) != _J157_J156_OUTPUT_FIELDS:
        raise FFmpegAdapterError("La sortie fermée du rapport J156 est absente ou mal formée.")
    video_record, audio_record = report.get("video"), report.get("audio")
    if (
        not isinstance(video_record, Mapping) or set(video_record) != _J157_J156_VIDEO_FIELDS
        or not isinstance(audio_record, Mapping) or set(audio_record) != _J157_J156_AUDIO_FIELDS
    ):
        raise FFmpegAdapterError("Les objets vidéo/audio fermés du rapport J156 sont mal formés.")
    _j157_validate_report_video_record(video_record)
    _j157_validate_report_audio_record(audio_record)
    if (
        _j156_sha256(output.get("sha256"), "Le hash de sortie du rapport J156") != video_sha256
        or _j156_int(output.get("bytes"), 1, _J157_VIDEO_INPUT_BYTES, "output.bytes du rapport J156") != video_bytes
        or output.get("container") != "mp4"
        or output.get("container_profile") != "fragmented_mp4_review"
    ):
        raise FFmpegAdapterError("Le rapport ne lie pas les octets exacts d'un MP4 J156 fragmented_mp4_review.")
    if output.get("audio_codec") != "aac" or output.get("profile") != "LC":
        raise FFmpegAdapterError("Le rapport J156 ne décrit pas le flux AAC-LC attendu.")
    _j156_sha256(report.get("video_sha256"), "Le hash vidéo amont du rapport J156")
    return report


def _j157_ratio(value: Any, label: str, unit: str) -> tuple[int, int]:
    if not isinstance(value, Mapping) or set(value) != {"numerator", "denominator", "unit"}:
        raise FFmpegAdapterError(f"{label} doit être une fraction JSON fermée.")
    numerator_text, denominator_text = value.get("numerator"), value.get("denominator")
    if (
        type(numerator_text) is not str or _J153_CANONICAL_INTEGER.fullmatch(numerator_text) is None
        or type(denominator_text) is not str or re.fullmatch(r"[1-9][0-9]*", denominator_text) is None
        or len(numerator_text) > 64 or len(denominator_text) > 64
        or value.get("unit") != unit
    ):
        raise FFmpegAdapterError(f"{label} doit avoir des entiers rationnels canoniques et l'unité {unit}.")
    numerator, denominator = int(numerator_text), int(denominator_text)
    if gcd(abs(numerator), denominator) != 1:
        raise FFmpegAdapterError(f"{label} doit être réduit au plus simple ratio.")
    return numerator, denominator


def _j157_validate_report_video_record(record: Mapping[str, Any]) -> None:
    codec_name = _bounded_text(record.get("codec_name"), 32)
    if codec_name is None:
        raise FFmpegAdapterError("Le codec vidéo imbriqué au rapport J156 est invalide.")
    _j156_int(record.get("width_px"), 1, _MAX_WIDTH, "largeur vidéo du rapport J156")
    _j156_int(record.get("height_px"), 1, _MAX_HEIGHT, "hauteur vidéo du rapport J156")
    _j156_int(record.get("start_pts"), _J156_INT64_MIN, _J156_INT64_MAX, "PTS vidéo du rapport J156")
    _j156_int(record.get("duration_ts"), 1, _J156_INT64_MAX, "durée vidéo du rapport J156")
    _j156_int(record.get("frame_count"), 1, _J157_FRAME_COUNT_MAX, "compte vidéo du rapport J156")
    if _canonical_scene_time_base(record.get("time_base")) != record.get("time_base"):
        raise FFmpegAdapterError("Le time_base vidéo du rapport J156 n'est pas canonique.")


def _j157_validate_report_audio_record(record: Mapping[str, Any]) -> None:
    sample_rate = _j156_int(record.get("sample_rate_hz"), _J156_SAMPLE_RATE_MIN, _J156_SAMPLE_RATE_MAX, "sample_rate_hz du rapport J156")
    _j156_int(record.get("channels"), 1, 2, "channels du rapport J156")
    input_frames = _j156_int(record.get("input_pcm_frame_count"), 1, _J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX, "input_pcm_frame_count du rapport J156")
    output_frames = _j156_int(record.get("output_pcm_frame_count"), 1, _J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX, "output_pcm_frame_count du rapport J156")
    _j156_int(record.get("offset_samples"), -_J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX, _J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX, "offset_samples du rapport J156")
    for key in (
        "leading_samples_discarded", "leading_silence_samples", "source_samples_copied",
        "trailing_samples_discarded", "trailing_silence_samples",
    ):
        _j156_int(record.get(key), 0, _J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX, f"{key} du rapport J156")
    if _j157_ratio(record.get("input_duration_ratio"), "input_duration_ratio", "seconds") != (input_frames // gcd(input_frames, sample_rate), sample_rate // gcd(input_frames, sample_rate)):
        raise FFmpegAdapterError("La durée PCM initiale du rapport J156 ne correspond pas à ses samples/rate.")
    if _j157_ratio(record.get("output_duration_ratio"), "output_duration_ratio", "seconds") != (output_frames // gcd(output_frames, sample_rate), sample_rate // gcd(output_frames, sample_rate)):
        raise FFmpegAdapterError("La durée PCM cible du rapport J156 ne correspond pas à ses samples/rate.")
    _j157_ratio(record.get("offset_rounding_residual_samples"), "offset_rounding_residual_samples", "samples")
    _j157_ratio(record.get("output_duration_rounding_residual_samples"), "output_duration_rounding_residual_samples", "samples")


def _j157_probe_streams(raw: bytes) -> dict[str, Any]:
    value = _strict_ffprobe_json(raw)
    format_value, streams = value.get("format"), value.get("streams")
    if not isinstance(format_value, Mapping) or type(streams) is not list or len(streams) != 2:
        raise FFmpegAdapterError("Le MP4 J156/J157 doit contenir exactement deux flux.")
    format_name = format_value.get("format_name")
    if type(format_name) is not str or "mp4" not in format_name.split(","):
        raise FFmpegAdapterError("ffprobe ne reconnaît pas le conteneur MP4.")
    if any(not isinstance(stream, Mapping) for stream in streams):
        raise FFmpegAdapterError("ffprobe a décrit un flux MP4 invalide.")
    video, audio = streams
    if (
        type(video.get("index")) is not int or video.get("index") != 0 or video.get("codec_type") != "video"
        or type(audio.get("index")) is not int or audio.get("index") != 1 or audio.get("codec_type") != "audio"
    ):
        raise FFmpegAdapterError("Le MP4 doit avoir exactement un flux vidéo global 0 puis un AAC global 1.")
    video_codec = _bounded_text(video.get("codec_name"), 32)
    audio_codec = _bounded_text(audio.get("codec_name"), 32)
    if video_codec is None or audio_codec is None:
        raise FFmpegAdapterError("Les codecs source/sortie MP4 sont absents ou invalides.")
    video_time_base = _canonical_scene_time_base(video.get("time_base"))
    audio_time_base = _canonical_scene_time_base(audio.get("time_base"))
    video_start = _j156_int(video.get("start_pts"), _J156_INT64_MIN, _J156_INT64_MAX, "PTS de départ vidéo")
    video_duration = _j156_int(video.get("duration_ts"), 1, _J156_INT64_MAX, "durée PTS vidéo")
    audio_start = _j156_int(audio.get("start_pts"), _J156_INT64_MIN, _J156_INT64_MAX, "PTS de départ AAC")
    audio_duration = _j156_int(audio.get("duration_ts"), 1, _J156_INT64_MAX, "durée PTS AAC")
    width = _j156_int(video.get("width"), 1, _MAX_WIDTH, "largeur vidéo")
    height = _j156_int(video.get("height"), 1, _MAX_HEIGHT, "hauteur vidéo")
    if width * height > _MAX_WIDTH * _MAX_HEIGHT:
        raise FFmpegAdapterError("La résolution vidéo dépasse le profil J156 de 1920×1080 pixels.")
    video_frames_text = video.get("nb_read_frames")
    audio_frames_text = audio.get("nb_read_frames")
    if type(video_frames_text) is not str or re.fullmatch(r"[1-9][0-9]{0,7}", video_frames_text) is None:
        raise FFmpegAdapterError("ffprobe -count_frames n'a pas mesuré les frames vidéo.")
    if type(audio_frames_text) is not str or re.fullmatch(r"[1-9][0-9]{0,7}", audio_frames_text) is None:
        raise FFmpegAdapterError("ffprobe -count_frames n'a pas mesuré les access units AAC.")
    video_frames, audio_frames = int(video_frames_text), int(audio_frames_text)
    if not 1 <= video_frames <= _J157_FRAME_COUNT_MAX:
        raise FFmpegAdapterError("Le compte réel de frames vidéo est hors du profil borné J157.")
    maximum_audio_frames = (_J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX + _J156_AAC_FRAME_SAMPLES - 1) // _J156_AAC_FRAME_SAMPLES + 2
    if not 1 <= audio_frames <= maximum_audio_frames:
        raise FFmpegAdapterError("Le compte réel de frames AAC dépasse le profil 300 s/48 kHz.")
    video_duration_num, video_duration_den = (int(part) for part in video_time_base.split("/", 1))
    audio_duration_num, audio_duration_den = (int(part) for part in audio_time_base.split("/", 1))
    video_duration_num *= video_duration
    audio_duration_num *= audio_duration
    if (
        video_duration_num <= 0 or video_duration_num > _J157_MAX_DURATION_SECONDS * video_duration_den
        or audio_duration_num <= 0 or audio_duration_num > (_J157_MAX_DURATION_SECONDS + 1) * audio_duration_den
    ):
        raise FFmpegAdapterError("La durée mesurée des flux est invalide ou dépasse le profil J157.")
    if video_frames * video_duration_den > 30 * video_duration_num:
        raise FFmpegAdapterError("La cadence vidéo moyenne dépasse 30 images/seconde par arithmétique rationnelle exacte.")
    sample_rate_text = audio.get("sample_rate")
    if type(sample_rate_text) is not str or re.fullmatch(r"[1-9][0-9]{0,5}", sample_rate_text) is None:
        raise FFmpegAdapterError("La fréquence AAC doit être un entier décimal canonique.")
    sample_rate = _j156_int(int(sample_rate_text), _J156_SAMPLE_RATE_MIN, _J156_SAMPLE_RATE_MAX, "fréquence AAC")
    channels = _j156_int(audio.get("channels"), 1, 2, "canaux AAC")
    profile = audio.get("profile")
    if audio_codec != "aac" or profile != "LC":
        raise FFmpegAdapterError("Le flux audio MP4 doit être AAC-LC.")
    if video_start != 0 or audio_start != 0:
        raise FFmpegAdapterError("Les deux flux J156 doivent commencer au PTS zéro.")
    return {
        "stream_count": 2,
        "other_stream_count": 0,
        "video": {
            "stream_index": 0,
            "codec_name": video_codec,
            "width_px": width,
            "height_px": height,
            "start_pts": video_start,
            "duration_ts": video_duration,
            "time_base": video_time_base,
            "frame_count": video_frames,
        },
        "audio": {
            "stream_index": 1,
            "codec_name": audio_codec,
            "profile": profile,
            "start_pts": audio_start,
            "duration_ts": audio_duration,
            "time_base": audio_time_base,
            "frame_count": audio_frames,
            "sample_rate_hz": sample_rate,
            "channels": channels,
        },
    }


def _j157_validate_j156_metrics(report: Mapping[str, Any], probe: Mapping[str, Any]) -> None:
    output = report["output"]
    video = probe["video"]
    audio = probe["audio"]
    checks = {
        "video_codec": video["codec_name"],
        "video_start_pts": video["start_pts"],
        "video_duration_ts": video["duration_ts"],
        "video_time_base": video["time_base"],
        "video_frame_count": video["frame_count"],
        "audio_start_pts": audio["start_pts"],
        "audio_duration_ts": audio["duration_ts"],
        "audio_time_base": audio["time_base"],
        "aac_frame_count": audio["frame_count"],
        "audio_sample_rate_hz": audio["sample_rate_hz"],
        "audio_channels": audio["channels"],
        "audio_codec": audio["codec_name"],
        "profile": audio["profile"],
    }
    for key, expected in checks.items():
        value = output.get(key)
        if type(expected) is int:
            _j156_int(value, expected, expected, f"{key} du rapport J156")
        elif value != expected:
            raise FFmpegAdapterError("Les PTS, durées, time_base, codecs ou compteurs diffèrent du rapport J156.")
    measured_bitrate = _j156_int(
        output.get("measured_audio_bitrate_bps"), 1, _J156_AAC_BITRATE_MAX_BPS,
        "bitrate AAC mesuré du rapport J156",
    )
    _j156_int(output.get("video_frame_count"), 1, _J157_FRAME_COUNT_MAX, "video_frame_count du rapport J156")
    _j156_int(output.get("aac_frame_count"), 1, (_J157_MAX_DURATION_SECONDS * _J156_SAMPLE_RATE_MAX + 1023) // 1024 + 2, "aac_frame_count du rapport J156")
    _j156_int(output.get("target_audio_bitrate_bps"), _J156_AAC_BITRATE_BPS, _J156_AAC_BITRATE_BPS, "cible bitrate AAC du rapport J156")
    _j156_int(output.get("aac_access_unit_samples"), _J156_AAC_FRAME_SAMPLES, _J156_AAC_FRAME_SAMPLES, "aac_access_unit_samples du rapport J156")
    _j156_int(output.get("maximum_duration_delta_samples"), _J156_AAC_FRAME_SAMPLES, _J156_AAC_FRAME_SAMPLES, "maximum_duration_delta_samples du rapport J156")
    for key, unit in (
        ("maximum_duration_delta_ratio", "seconds"),
        ("audio_minus_video_sample_delta", "samples"),
        ("aac_minus_pcm_sample_delta", "samples"),
        ("audio_minus_video_duration", "seconds"),
    ):
        _j157_ratio(output.get(key), key, unit)
    source_video_record = report["video"]
    if (
        source_video_record["codec_name"] != output["video_codec"]
        or source_video_record["width_px"] != probe["video"]["width_px"]
        or source_video_record["height_px"] != probe["video"]["height_px"]
        or source_video_record["frame_count"] != output["video_frame_count"]
    ):
        raise FFmpegAdapterError("La vidéo J156 source et sa sortie stream-copy ont des identités contradictoires.")
    source_audio_record = report["audio"]
    if (
        source_audio_record["sample_rate_hz"] != output["audio_sample_rate_hz"]
        or source_audio_record["channels"] != output["audio_channels"]
    ):
        raise FFmpegAdapterError("Le sample rate/canaux du PCM rapporté diffèrent de la sortie AAC J156.")
    sample_rate = source_audio_record["sample_rate_hz"]
    input_pcm_frames = source_audio_record["input_pcm_frame_count"]
    output_pcm_frames = source_audio_record["output_pcm_frame_count"]
    video_time_num, video_time_den = (int(part) for part in video["time_base"].split("/", 1))
    audio_time_num, audio_time_den = (int(part) for part in audio["time_base"].split("/", 1))
    video_duration_num = video["duration_ts"] * video_time_num
    audio_duration_num = audio["duration_ts"] * audio_time_num
    expected_output_pcm_frames = _j156_round_ratio_away_from_zero(
        video_duration_num * sample_rate, video_time_den,
    )
    if output_pcm_frames != expected_output_pcm_frames:
        raise FFmpegAdapterError("Les frames PCM préparées par J156 ne correspondent pas à la durée PTS vidéo exacte.")
    output_rounding_residual = _j156_ratio(
        video_duration_num * sample_rate - output_pcm_frames * video_time_den,
        video_time_den,
        "samples",
    )
    if source_audio_record["output_duration_rounding_residual_samples"] != output_rounding_residual:
        raise FFmpegAdapterError("Le résidu d'arrondi PCM J156 ne correspond pas à la durée vidéo exacte.")
    offset_numerator = report["audio_offset_ms"] * sample_rate
    expected_offset_samples = _j156_round_ratio_away_from_zero(offset_numerator, 1000)
    if source_audio_record["offset_samples"] != expected_offset_samples:
        raise FFmpegAdapterError("Les samples d'offset J156 ne correspondent pas à son offset milliseconde exact.")
    offset_residual = _j156_ratio(
        offset_numerator - expected_offset_samples * 1000,
        1000,
        "samples",
    )
    if source_audio_record["offset_rounding_residual_samples"] != offset_residual:
        raise FFmpegAdapterError("Le résidu d'arrondi de l'offset J156 est incohérent.")
    if expected_offset_samples >= 0:
        leading_discarded = expected_offset_samples
        leading_silence = 0
        if leading_discarded >= input_pcm_frames:
            raise FFmpegAdapterError("L'offset J156 retirerait tous les samples de la piste.")
        source_copied = min(input_pcm_frames - leading_discarded, output_pcm_frames)
        trailing_discarded = input_pcm_frames - leading_discarded - source_copied
        trailing_silence = output_pcm_frames - source_copied
    else:
        leading_silence = -expected_offset_samples
        leading_discarded = 0
        if leading_silence >= output_pcm_frames:
            raise FFmpegAdapterError("L'offset J156 place tous les samples audio hors de la vidéo.")
        source_copied = min(input_pcm_frames, output_pcm_frames - leading_silence)
        trailing_discarded = input_pcm_frames - source_copied
        trailing_silence = output_pcm_frames - leading_silence - source_copied
    sample_accounting = {
        "leading_samples_discarded": leading_discarded,
        "leading_silence_samples": leading_silence,
        "source_samples_copied": source_copied,
        "trailing_samples_discarded": trailing_discarded,
        "trailing_silence_samples": trailing_silence,
    }
    if any(source_audio_record[key] != expected for key, expected in sample_accounting.items()):
        raise FFmpegAdapterError("Le compte rendu des trims/paddings PCM J156 ne correspond pas aux samples calculés.")
    video_audio_delta_num = audio_duration_num * video_time_den - video_duration_num * audio_time_den
    video_audio_delta_den = audio_time_den * video_time_den
    expected_video_audio_delta = _j156_ratio(video_audio_delta_num, video_audio_delta_den, "seconds")
    expected_video_audio_samples = _j156_ratio(
        video_audio_delta_num * sample_rate, video_audio_delta_den, "samples",
    )
    expected_aac_pcm_samples = _j156_ratio(
        audio_duration_num * sample_rate - output_pcm_frames * audio_time_den,
        audio_time_den,
        "samples",
    )
    expected_maximum_delta = _j156_ratio(_J156_AAC_FRAME_SAMPLES, sample_rate, "seconds")
    if (
        output["audio_minus_video_duration"] != expected_video_audio_delta
        or output["audio_minus_video_sample_delta"] != expected_video_audio_samples
        or output["aac_minus_pcm_sample_delta"] != expected_aac_pcm_samples
        or output["maximum_duration_delta_ratio"] != expected_maximum_delta
    ):
        raise FFmpegAdapterError("Les ratios de durée AAC/vidéo du rapport J156 ne correspondent pas aux PTS mesurés.")
    if abs(video_audio_delta_num) * sample_rate > _J156_AAC_FRAME_SAMPLES * video_audio_delta_den:
        raise FFmpegAdapterError("L'écart AAC/vidéo J156 dépasse un access unit de 1024 samples.")
    if abs(audio_duration_num * sample_rate - output_pcm_frames * audio_time_den) > (
        _J156_AAC_FRAME_SAMPLES * audio_time_den
    ):
        raise FFmpegAdapterError("L'écart AAC/PCM J156 dépasse un access unit de 1024 samples.")
    for field in ("start_pts", "duration_ts"):
        record_value = source_video_record[field]
        record_num, record_den = (int(part) for part in source_video_record["time_base"].split("/", 1))
        output_num, output_den = (int(part) for part in output["video_time_base"].split("/", 1))
        output_value = output["video_start_pts" if field == "start_pts" else "video_duration_ts"]
        if record_value * record_num * output_den != output_value * output_num * record_den:
            raise FFmpegAdapterError("La vidéo J156 source et le flux stream-copy n'ont pas les mêmes PTS rationnels.")
    video_duration_num_text, video_duration_den_text = probe["video"]["time_base"].split("/", 1)
    expected_video_duration_ms = _j156_round_ratio_away_from_zero(
        probe["video"]["duration_ts"] * int(video_duration_num_text) * 1000,
        int(video_duration_den_text),
    )
    declared_video_duration_ms = _j156_int(
        report.get("video_duration_ms"), 1, _J157_MAX_DURATION_SECONDS * 1000, "durée vidéo du rapport J156",
    )
    if declared_video_duration_ms != expected_video_duration_ms:
        raise FFmpegAdapterError("La durée milliseconde déclarée par J156 diffère de sa durée PTS exacte.")
    declared_audio_duration_ms = _j156_int(
        report.get("audio_duration_ms"), 1, _J157_MAX_DURATION_SECONDS * 1000, "durée audio du rapport J156",
    )
    expected_audio_duration_ms = _j156_round_ratio_away_from_zero(
        source_audio_record["input_pcm_frame_count"] * 1000,
        source_audio_record["sample_rate_hz"],
    )
    if declared_audio_duration_ms != expected_audio_duration_ms:
        raise FFmpegAdapterError("La durée audio milliseconde déclarée par J156 diffère de ses samples PCM exacts.")


def _j157_scan_mp4_boxes(path: Path, *, expected_bytes: int, deadline: float) -> tuple[tuple[bytes, int], ...]:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size != expected_bytes:
            raise FFmpegAdapterError("Le fichier MP4 temporaire a un type ou une taille inattendus.")
        boxes: list[tuple[bytes, int]] = []
        with path.open("rb") as source:
            offset = 0
            while offset < expected_bytes:
                _remaining(deadline)
                if len(boxes) >= _J157_BOX_COUNT_MAX or expected_bytes - offset < 8:
                    raise FFmpegAdapterError("La table des boîtes MP4 est tronquée ou dépasse son plafond.")
                source.seek(offset)
                header = source.read(8)
                if len(header) != 8:
                    raise FFmpegAdapterError("Une boîte MP4 n'a pas son en-tête complet.")
                size = struct.unpack(">I", header[:4])[0]
                box_type = header[4:8]
                header_bytes = 8
                if size == 1:
                    extended = source.read(8)
                    if len(extended) != 8:
                        raise FFmpegAdapterError("Une boîte MP4 étendue est tronquée.")
                    size = struct.unpack(">Q", extended)[0]
                    header_bytes = 16
                elif size == 0:
                    size = expected_bytes - offset
                if box_type == b"uuid":
                    header_bytes += 16
                if size < header_bytes or size > expected_bytes - offset:
                    raise FFmpegAdapterError("Une taille de boîte MP4 sort du fichier borné.")
                boxes.append((box_type, offset))
                offset += size
    except OSError as exc:
        raise FFmpegAdapterError("Les boîtes du MP4 temporaire sont inaccessibles.") from exc
    if not boxes or boxes[0][0] != b"ftyp":
        raise FFmpegAdapterError("Le MP4 doit commencer par une boîte ftyp.")
    return tuple(boxes)


def _j157_validate_fragmented_structure(boxes: Sequence[tuple[bytes, int]]) -> None:
    positions = {kind: [offset for box, offset in boxes if box == kind] for kind in (b"moov", b"moof", b"mdat")}
    if len(positions[b"moov"]) != 1 or not positions[b"moof"] or not positions[b"mdat"]:
        raise FFmpegAdapterError("La source doit être un MP4 fragmenté avec moov, moof et mdat observés.")
    if positions[b"moov"][0] >= positions[b"moof"][0]:
        raise FFmpegAdapterError("Le moov de la source J156 doit précéder les fragments moof.")


def _j157_validate_faststart_structure(boxes: Sequence[tuple[bytes, int]]) -> None:
    positions = {kind: [offset for box, offset in boxes if box == kind] for kind in (b"moov", b"moof", b"mdat")}
    if len(positions[b"moov"]) != 1 or positions[b"moof"] or not positions[b"mdat"]:
        raise FFmpegAdapterError("La sortie doit avoir un seul moov, au moins un mdat et aucune boîte moof.")
    if positions[b"moov"][0] >= positions[b"mdat"][0]:
        raise FFmpegAdapterError("Le moov du MP4 faststart doit précéder le premier mdat.")


def _j157_staging_tree_size(root: Path, deadline: float) -> int:
    total = 0
    entry_count = 0
    pending = [root]
    try:
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for entry in entries:
                    _remaining(deadline)
                    entry_count += 1
                    if entry_count > 4096:
                        raise FFmpegAdapterError("Le staging J157 contient trop d'entrées temporaires.")
                    metadata = entry.stat(follow_symlinks=False)
                    if stat.S_ISDIR(metadata.st_mode):
                        pending.append(Path(entry.path))
                    elif stat.S_ISREG(metadata.st_mode):
                        total += metadata.st_size
                        if total > _J157_STAGING_MEDIA_BYTES:
                            raise FFmpegAdapterError("Le staging J157 dépasse son plafond de 544 Mio.")
                    else:
                        raise FFmpegAdapterError("Le staging J157 contient un fichier spécial inattendu.")
    except FFmpegAdapterError:
        raise
    except OSError as exc:
        raise FFmpegAdapterError("La taille du staging J157 ne peut pas être contrôlée.") from exc
    return total


def _j157_run_seekable_remux(
    executable: str,
    arguments: Sequence[str],
    *,
    cwd: str,
    staging_root: Path,
    output_path: Path,
    deadline: float,
    max_output_bytes: int,
    max_stderr_bytes: int,
) -> bytearray:
    if os.path.lexists(output_path):
        raise FFmpegAdapterError("Le chemin de sortie J157 doit être absent avant le mux seekable.")
    try:
        process = subprocess.Popen(
            [executable, *arguments],
            cwd=cwd,
            env=_minimal_environment(executable, cwd),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            shell=False,
            close_fds=True,
            start_new_session=(os.name == "posix"),
        )
    except OSError as exc:
        raise FFmpegAdapterError("Le processus de remux J157 n'a pas pu démarrer.") from exc
    assert process.stderr is not None
    captured = bytearray()
    lock = threading.Lock()
    overflow = threading.Event()
    reader_errors: list[BaseException] = []

    def drain_stderr() -> None:
        try:
            while True:
                chunk = process.stderr.read(_READ_CHUNK)
                if not chunk:
                    return
                with lock:
                    if len(captured) + len(chunk) > max_stderr_bytes:
                        overflow.set()
                    else:
                        captured.extend(chunk)
        except BaseException as exc:  # noqa: BLE001 - relayed to the owner thread
            reader_errors.append(exc)

    reader = threading.Thread(target=drain_stderr, name="owow-j157-stderr", daemon=True)
    reader.start()
    try:
        while process.poll() is None:
            remaining = _remaining(deadline)
            if overflow.is_set():
                raise FFmpegAdapterError("Le stderr du remux J157 dépasse son plafond de 1 Mio.")
            try:
                info = output_path.lstat()
            except FileNotFoundError:
                info = None
            except OSError as exc:
                raise FFmpegAdapterError("La taille de sortie J157 ne peut pas être contrôlée.") from exc
            if info is not None:
                if not stat.S_ISREG(info.st_mode) or info.st_size > max_output_bytes:
                    raise FFmpegAdapterError("Le fichier seekable J157 dépasse son plafond ou n'est pas régulier.")
            _j157_staging_tree_size(staging_root, deadline)
            time.sleep(min(0.05, remaining))
        try:
            return_code = process.wait(timeout=_remaining(deadline))
        except subprocess.TimeoutExpired as exc:
            raise FFmpegAdapterError("Le délai global du remux J157 est dépassé.") from exc
        reader.join(timeout=1.0)
        if reader.is_alive() or reader_errors:
            raise FFmpegAdapterError("La capture stderr du remux J157 ne s'est pas terminée proprement.")
        if overflow.is_set():
            raise FFmpegAdapterError("Le stderr du remux J157 dépasse son plafond de 1 Mio.")
        if return_code != 0:
            raise FFmpegAdapterError("Le remux J157 a échoué; aucun fallback ou artefact partiel n'est publié.")
        try:
            info = output_path.lstat()
        except OSError as exc:
            raise FFmpegAdapterError("Le remux J157 n'a pas créé son fichier temporaire seekable.") from exc
        if not stat.S_ISREG(info.st_mode) or not 12 <= info.st_size <= max_output_bytes:
            raise FFmpegAdapterError("Le remux J157 n'a pas produit un MP4 seekable dans les limites.")
    except (FFmpegAdapterError, GeneratorExit):
        _stop_process(process)
        raise
    finally:
        if process.poll() is None:
            _stop_process(process)
        try:
            process.stderr.close()
        except OSError:
            pass
        reader.join(timeout=1.0)
    return captured


class _J157PackageLease:
    def __init__(self, temporary: tempfile.TemporaryDirectory, path: Path, *, expected_bytes: int, sha256: str, deadline: float) -> None:
        self.temporary = temporary
        self.path = path
        self.expected_bytes = expected_bytes
        self.sha256 = sha256
        self.deadline = deadline
        self.closed = False

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temporary.cleanup()

    def stream(self) -> Iterator[bytes]:
        total = 0
        digest = hashlib.sha256()
        try:
            info = self.path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size != self.expected_bytes or info.st_size > _J157_VIDEO_OUTPUT_BYTES:
                raise FFmpegAdapterError("Le MP4 J157 a changé après sa validation.")
            with self.path.open("rb") as source:
                while True:
                    _remaining(self.deadline)
                    chunk = source.read(_READ_CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > self.expected_bytes or total > _J157_VIDEO_OUTPUT_BYTES:
                        raise FFmpegAdapterError("Le MP4 J157 dépasse son plafond pendant le staging.")
                    digest.update(chunk)
                    yield chunk
            if total != self.expected_bytes or digest.hexdigest() != self.sha256:
                raise FFmpegAdapterError("Le hash ou la taille du MP4 J157 a changé pendant le staging.")
        except OSError as exc:
            raise FFmpegAdapterError("Le MP4 J157 temporaire est inaccessible pendant le staging.") from exc
        finally:
            self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def _j157_stream_probe_arguments(path: Path) -> list[str]:
    return [
        "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe", "-threads", "1",
        "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT), "-count_frames", "-show_entries",
        "format=format_name:stream=index,codec_type,codec_name,profile,time_base,start_pts,duration_ts,width,height,nb_read_frames,sample_rate,channels",
        "-show_format", "-show_streams", "-of", "json", str(path),
    ]


def _j157_time_value(stream: Mapping[str, Any]) -> tuple[int, int, int]:
    start = stream["start_pts"]
    duration = stream["duration_ts"]
    numerator_text, denominator_text = stream["time_base"].split("/", 1)
    numerator, denominator = int(numerator_text), int(denominator_text)
    return start * numerator, duration * numerator, denominator


def _j157_stream_dicts_equal(source: Mapping[str, Any], output: Mapping[str, Any]) -> None:
    source_video, output_video = source["video"], output["video"]
    source_audio, output_audio = source["audio"], output["audio"]
    for key in ("codec_name", "width_px", "height_px", "frame_count"):
        if source_video[key] != output_video[key]:
            raise FFmpegAdapterError(f"Le flux vidéo stream-copy a modifié {key}.")
    for key in ("codec_name", "profile", "sample_rate_hz", "channels", "frame_count"):
        if source_audio[key] != output_audio[key]:
            raise FFmpegAdapterError(f"Le flux audio stream-copy a modifié {key}.")
    for left, right, label in (
        (source_video, output_video, "vidéo"),
        (source_audio, output_audio, "AAC"),
    ):
        source_start, source_duration, source_den = _j157_time_value(left)
        output_start, output_duration, output_den = _j157_time_value(right)
        if source_start * output_den != output_start * source_den:
            raise FFmpegAdapterError(f"L'origine PTS rationnelle du flux {label} a changé au remux.")
        if source_duration * output_den != output_duration * source_den:
            raise FFmpegAdapterError(f"La durée rationnelle du flux {label} a changé au remux.")


def _j157_source_report_view(
    video_sha256: str,
    report_sha256: str,
    video_bytes: int,
    probe: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "video_sha256": video_sha256,
        "report_sha256": report_sha256,
        "bytes": video_bytes,
        "container_profile": "fragmented_mp4_review",
        "stream_count": probe["stream_count"],
        "other_stream_count": probe["other_stream_count"],
        "fragmented_structure": {
            "moov_before_moof": True,
            "moof_present": True,
            "mdat_present": True,
        },
        "video": probe["video"],
        "audio": probe["audio"],
    }


def _j157_output_report_view(
    output_sha256: str,
    output_bytes: int,
    probe: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "sha256": output_sha256,
        "bytes": output_bytes,
        "container": "mp4",
        "container_profile": "mp4_faststart",
        "stream_count": probe["stream_count"],
        "other_stream_count": probe["other_stream_count"],
        "faststart": {
            "moov_before_mdat": True,
            "moof_absent": True,
        },
        "video": probe["video"],
        "audio": probe["audio"],
    }


def _package_j156_faststart_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Stream-copy an approved J156 review fMP4 into a seekable faststart MP4."""
    del context
    approved_video_sha256, approved_report_sha256 = _j157_validate_approval(parameters)
    ports = _exact_ports(inputs, {"video", "report"})
    if len(ports["video"]) != 1 or len(ports["report"]) != 1:
        raise FFmpegAdapterError("J157 exige exactement le MP4 J156 et son rapport hash-lié.")

    deadline = time.monotonic() + _J157_TIMEOUT_SECONDS
    raw_report = _read_bounded_artifact(
        ports["report"][0], maximum=_J157_REPORT_BYTES, deadline=deadline, label="Le rapport J156",
    )
    if not raw_report:
        raise FFmpegAdapterError("Le rapport J156 ne peut pas être vide.")
    report_sha256 = hashlib.sha256(raw_report).hexdigest()
    if report_sha256 != approved_report_sha256:
        raise FFmpegAdapterError("L'approbation ne correspond pas aux octets exacts du rapport J156.")

    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(prefix="owow-ffmpeg-j157-faststart-")
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        input_path = directory / "approved-review.mp4"
        input_hasher = hashlib.sha256()
        input_bytes = _copy_bounded_reader(
            ports["video"][0], input_path, maximum=_J157_VIDEO_INPUT_BYTES, deadline=deadline,
            label="Le MP4 fragmented de revue J156", hasher=input_hasher,
        )
        if not 12 <= input_bytes <= _J157_VIDEO_INPUT_BYTES:
            raise FFmpegAdapterError("Le MP4 J156 est vide ou dépasse 272 Mio.")
        video_sha256 = input_hasher.hexdigest()
        if video_sha256 != approved_video_sha256:
            raise FFmpegAdapterError("L'approbation ne correspond pas aux octets exacts du MP4 J156.")
        try:
            with input_path.open("rb") as source_file:
                if source_file.read(12)[4:8] not in _MP4_BRANDS:
                    raise FFmpegAdapterError("La source J156 n'a pas une signature MP4 reconnue.")
        except OSError as exc:
            raise FFmpegAdapterError("Le MP4 J156 temporaire est inaccessible.") from exc
        if input_bytes + len(raw_report) > _J157_INPUT_BYTES_TOTAL:
            raise FFmpegAdapterError("Les entrées J157 dépassent 276 Mio.")
        if input_bytes > _J157_STAGING_MEDIA_BYTES:
            raise FFmpegAdapterError("Le staging média J157 dépasse 544 Mio.")

        source_report = _j157_read_j156_report(
            raw_report, video_sha256=video_sha256, video_bytes=input_bytes,
        )
        ffprobe = _resolve_binary("ffprobe")
        ffmpeg = _resolve_binary("ffmpeg")
        captured_bytes = 0
        process_count = 0
        raw_source_probe = b"".join(_stream_stdout(
            ffprobe, _j157_stream_probe_arguments(input_path), cwd=str(directory), deadline=deadline,
            max_bytes=_J157_PROBE_BYTES,
        ))
        process_count += 1
        captured_bytes += len(raw_source_probe)
        source_probe = _j157_probe_streams(raw_source_probe)
        _j157_validate_j156_metrics(source_report, source_probe)
        source_boxes = _j157_scan_mp4_boxes(input_path, expected_bytes=input_bytes, deadline=deadline)
        _j157_validate_fragmented_structure(source_boxes)

        muxers_raw = b"".join(_stream_stdout(
            ffmpeg, ["-hide_banner", "-muxers"], cwd=str(directory), deadline=deadline,
            max_bytes=_J157_LISTING_BYTES, capture_stderr=True,
        ))
        process_count += 1
        captured_bytes += len(muxers_raw)
        try:
            muxers = muxers_raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise FFmpegAdapterError("La liste des muxeurs J157 n'est pas UTF-8.") from exc
        if not any(
            len(fields := line.split()) >= 2 and fields[0] == "E" and fields[1] == "mp4"
            for line in muxers.splitlines()
        ):
            raise FFmpegAdapterError("Le build FFmpeg n'annonce pas le muxeur MP4 requis par J157.")

        mp4_help_raw = b"".join(_stream_stdout(
            ffmpeg, ["-hide_banner", "-h", "muxer=mp4"], cwd=str(directory), deadline=deadline,
            max_bytes=_J157_LISTING_BYTES, capture_stderr=True,
        ))
        process_count += 1
        captured_bytes += len(mp4_help_raw)
        try:
            mp4_help = mp4_help_raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise FFmpegAdapterError("L'aide du muxeur MP4 J157 n'est pas UTF-8.") from exc
        if not re.search(r"(?im)^\s*faststart\b", mp4_help):
            raise FFmpegAdapterError("Le build FFmpeg n'annonce pas faststart pour le muxeur MP4.")

        version_raw = b"".join(_stream_stdout(
            ffmpeg, ["-hide_banner", "-version"], cwd=str(directory), deadline=deadline,
            max_bytes=_J157_LISTING_BYTES, capture_stderr=True,
        ))
        process_count += 1
        captured_bytes += len(version_raw)
        try:
            version_text = version_raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise FFmpegAdapterError("La version FFmpeg J157 n'est pas UTF-8.") from exc
        version_line = version_text.splitlines()[0] if version_text.splitlines() else ""
        if not version_line.startswith("ffmpeg version ") or len(version_line.encode("utf-8")) > 256:
            raise FFmpegAdapterError("La ligne de version FFmpeg J157 est absente ou dépasse 256 caractères.")

        if process_count + 2 > _J157_PROCESS_COUNT_MAX:
            raise FFmpegAdapterError("Le nombre de sous-processus J157 dépasse le plafond de six.")
        if captured_bytes > _J157_CAPTURE_BYTES_TOTAL:
            raise FFmpegAdapterError("Les captures de listings/probes J157 dépassent 4 Mio.")
        output_path = directory / "faststart.mp4"
        if os.path.lexists(output_path):
            raise FFmpegAdapterError("Le fichier de sortie temporaire J157 doit être absent.")
        remux_arguments = [
            "-nostdin", "-hide_banner", "-loglevel", "error", "-nostats", "-xerror", "-copyts",
            "-protocol_whitelist", "file,pipe", "-threads", "1", "-i", str(input_path),
            "-map", "0:0", "-map", "0:1", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1",
            "-c:v", "copy", "-c:a", "copy", "-threads", "1", "-fs", str(_J157_VIDEO_OUTPUT_BYTES),
            "-movflags", "+faststart", "-f", "mp4", "-n", str(output_path),
        ]
        remux_stderr = _j157_run_seekable_remux(
            ffmpeg, remux_arguments, cwd=str(directory), staging_root=directory, output_path=output_path, deadline=deadline,
            max_output_bytes=_J157_VIDEO_OUTPUT_BYTES, max_stderr_bytes=_J157_REMUX_STDERR_BYTES,
        )
        process_count += 1
        captured_bytes += len(remux_stderr)
        try:
            output_info = output_path.lstat()
        except OSError as exc:
            raise FFmpegAdapterError("Le MP4 seekable J157 a disparu après le remux.") from exc
        if not stat.S_ISREG(output_info.st_mode):
            raise FFmpegAdapterError("Le MP4 seekable J157 n'est plus un fichier régulier.")
        output_bytes = output_info.st_size
        if input_bytes + output_bytes > _J157_STAGING_MEDIA_BYTES:
            raise FFmpegAdapterError("Le staging média source+sortie dépasse 544 Mio.")

        output_boxes = _j157_scan_mp4_boxes(output_path, expected_bytes=output_bytes, deadline=deadline)
        _j157_validate_faststart_structure(output_boxes)
        raw_output_probe = b"".join(_stream_stdout(
            ffprobe, _j157_stream_probe_arguments(output_path), cwd=str(directory), deadline=deadline,
            max_bytes=_J157_PROBE_BYTES,
        ))
        process_count += 1
        captured_bytes += len(raw_output_probe)
        if process_count != 6 or captured_bytes > _J157_CAPTURE_BYTES_TOTAL:
            raise FFmpegAdapterError("Les processus/captures J157 dépassent leur plafond documenté.")
        output_probe = _j157_probe_streams(raw_output_probe)
        _j157_stream_dicts_equal(source_probe, output_probe)

        input_recheck_sha256, input_recheck_bytes = _sha256_file(
            input_path, maximum=_J157_VIDEO_INPUT_BYTES, deadline=deadline,
        )
        output_sha256, output_recheck_bytes = _sha256_file(
            output_path, maximum=_J157_VIDEO_OUTPUT_BYTES, deadline=deadline,
        )
        if input_recheck_sha256 != video_sha256 or input_recheck_bytes != input_bytes:
            raise FFmpegAdapterError("Les octets du MP4 J156 ont changé pendant le remux.")
        if output_recheck_bytes != output_bytes:
            raise FFmpegAdapterError("La taille du MP4 faststart a changé après validation.")
        if output_bytes + _J157_REPORT_BYTES > _J157_OUTPUT_BYTES_TOTAL:
            raise FFmpegAdapterError("La sortie MP4 et son rapport dépassent 276 Mio.")
        if input_bytes + output_bytes > _J157_STAGING_MEDIA_BYTES:
            raise FFmpegAdapterError("Le staging média J157 dépasse 544 Mio.")
        output_report = {
            "format": _J157_REPORT_FORMAT,
            "schema_version": "1.0.0",
            "approval": {
                "approved": True,
                "video_sha256": video_sha256,
                "report_sha256": report_sha256,
            },
            "source": _j157_source_report_view(video_sha256, report_sha256, input_bytes, source_probe),
            "output": _j157_output_report_view(output_sha256, output_bytes, output_probe),
            "ffmpeg_version": version_line,
            "metadata_policy": _J157_METADATA_POLICY,
        }
        try:
            serialized_report = json.dumps(
                output_report, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport J157 ne peut pas être sérialisé en JSON strict.") from exc
        if len(serialized_report) > _J157_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport J157 dépasse 4 Mio.")
        if len(raw_report) + len(serialized_report) > _J157_JSON_BUFFER_BYTES:
            raise FFmpegAdapterError("Les buffers JSON J157 dépassent 8 Mio.")
        tree_bytes = _j157_staging_tree_size(directory, deadline)
        if tree_bytes > _J157_STAGING_MEDIA_BYTES:
            raise FFmpegAdapterError("Le staging temporaire J157 dépasse 544 Mio.")
        _remaining(deadline)
        lease = _J157PackageLease(
            temporary, output_path, expected_bytes=output_bytes, sha256=output_sha256, deadline=deadline,
        )
        temporary = None
        return {"video": lease.stream(), "report": (serialized_report,)}
    finally:
        if temporary is not None:
            temporary.cleanup()


def _validate_frame_window(parameters: Mapping[str, Any]) -> int:
    if not isinstance(parameters, Mapping) or set(parameters) != {"window_start_ms"}:
        raise FFmpegAdapterError("L'extraction exige uniquement un début de fenêtre window_start_ms explicite.")
    start_ms = parameters["window_start_ms"]
    if (
        not isinstance(start_ms, int)
        or isinstance(start_ms, bool)
        or not 0 <= start_ms <= int(_MAX_VIDEO_DURATION * 1000) - _FRAME_SEQUENCE_WINDOW_MS
    ):
        raise FFmpegAdapterError("Le début de fenêtre doit être un entier de millisecondes dans le profil vidéo.")
    return start_ms


class _PNGSequenceLease:
    """Keep the verified temporary sequence alive while the runtime stages its batch."""

    def __init__(self, temporary: tempfile.TemporaryDirectory, paths: Sequence[Path], deadline: float) -> None:
        self.temporary = temporary
        self.remaining = len(paths)
        self.deadline = deadline
        self.closed = False

    def stream(self, path: Path) -> "_PNGSequenceStream":
        return _PNGSequenceStream(self, path)

    def mark_complete(self) -> None:
        if self.closed:
            return
        self.remaining -= 1
        if self.remaining <= 0:
            self.close()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temporary.cleanup()

    def __del__(self) -> None:
        self.close()


class _PNGSequenceStream:
    """File-backed output iterator with explicit cancellation and abandonment cleanup."""

    def __init__(self, lease: _PNGSequenceLease, path: Path) -> None:
        self.lease = lease
        self.path = path
        self.source: Any = None
        self.closed = False
        self.completed = False

    def __iter__(self) -> "_PNGSequenceStream":
        return self

    def __next__(self) -> bytes:
        if self.closed:
            raise StopIteration
        if self.lease.closed:
            self.close()
            raise FFmpegAdapterError("Le staging du lot PNG a été fermé avant la lecture complète.")
        try:
            if self.source is None:
                self.source = self.path.open("rb")
            _remaining(self.lease.deadline)
            chunk = self.source.read(_READ_CHUNK)
        except OSError as exc:
            self.close()
            raise FFmpegAdapterError("Une image PNG stagée ne peut pas être lue.") from exc
        except BaseException:
            self.close()
            raise
        if chunk:
            return chunk
        self.completed = True
        self.close()
        raise StopIteration

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self.source is not None:
                self.source.close()
        finally:
            if self.completed:
                self.lease.mark_complete()
            else:
                self.lease.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


class _AACNormalizedWavLease:
    """Keep a fully validated WAV in temporary storage until its artifact is staged."""

    def __init__(
        self,
        temporary: tempfile.TemporaryDirectory,
        path: Path,
        *,
        maximum_bytes: int,
        expected_bytes: int,
        deadline: float,
    ) -> None:
        self.temporary = temporary
        self.path = path
        self.maximum_bytes = maximum_bytes
        self.expected_bytes = expected_bytes
        self.deadline = deadline
        self.closed = False

    def stream(self) -> "_AACNormalizedWavStream":
        return _AACNormalizedWavStream(self)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.temporary.cleanup()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


class _AACNormalizedWavStream:
    """Bounded file-backed WAV stream with cancellation and cleanup handling."""

    def __init__(self, lease: _AACNormalizedWavLease) -> None:
        self.lease = lease
        self.source: Any = None
        self.total = 0
        self.closed = False
        self.completed = False

    def __iter__(self) -> "_AACNormalizedWavStream":
        return self

    def __next__(self) -> bytes:
        if self.closed:
            raise StopIteration
        if self.lease.closed:
            self.close()
            raise FFmpegAdapterError("Le staging du WAV normalisé a été fermé avant lecture complète.")
        try:
            if self.source is None:
                initial_size = self.lease.path.stat().st_size
                if initial_size != self.lease.expected_bytes or initial_size > self.lease.maximum_bytes:
                    raise FFmpegAdapterError("Le WAV a changé après sa validation ou dépasse son plafond.")
                self.source = self.lease.path.open("rb")
            _remaining(self.lease.deadline)
            chunk = self.source.read(_READ_CHUNK)
        except OSError as exc:
            self.close()
            raise FFmpegAdapterError("Le WAV normalisé temporaire ne peut pas être lu.") from exc
        except BaseException:
            self.close()
            raise
        if chunk:
            self.total += len(chunk)
            if self.total > self.lease.maximum_bytes or self.total > self.lease.expected_bytes:
                self.close()
                raise FFmpegAdapterError("Le WAV normalisé temporaire dépasse sa limite validée.")
            return chunk
        if self.total != self.lease.expected_bytes:
            self.close()
            raise FFmpegAdapterError("Le WAV normalisé temporaire est incomplet pendant son staging.")
        self.completed = True
        self.close()
        raise StopIteration

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            if self.source is not None:
                self.source.close()
        finally:
            # There is only one output stream backed by this temporary tree.
            self.lease.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def _extract_frame_sequence_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, AdapterOutputBatch]:
    del context
    start_ms = _validate_frame_window(parameters)
    readers = _inputs_for(inputs, port="video", minimum=1, maximum=1)
    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")
    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(
        prefix="owow-ffmpeg-frame-sequence-"
    )
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        video_path = directory / "input.mp4"
        source_bytes = _copy_video_input(readers[0], video_path, deadline)
        raw_probe = _probe_mp4_file(ffprobe, video_path, str(directory), deadline)
        duration, _ = _probe_webvtt_video(raw_probe)
        window_end_ms = start_ms + _FRAME_SEQUENCE_WINDOW_MS
        if Decimal(window_end_ms) / Decimal(1000) > duration:
            raise FFmpegAdapterError("La vidéo ne contient pas la fenêtre complète de cinq secondes demandée.")

        window_start_seconds = format(Decimal(start_ms) / Decimal(1000), "f")
        arguments = [
            "-nostdin", "-hide_banner", "-loglevel", "error",
            "-protocol_whitelist", "file,pipe",
            "-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1",
            "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
            "-ss", window_start_seconds, "-i", str(video_path),
            "-t", "5", "-map", "0:v:0",
            "-vf",
            f"fps={_FRAME_SEQUENCE_FPS},scale=w='min(1920,iw)':h='min(1080,ih)':force_original_aspect_ratio=decrease",
            "-frames:v", str(_FRAME_SEQUENCE_COUNT), "-an", "-sn", "-dn",
            "-c:v", "png", "-threads", "1",
            "-f", "image2pipe", "pipe:1",
        ]
        output = _stream_stdout(
            ffmpeg,
            arguments,
            cwd=str(directory),
            deadline=deadline,
            max_bytes=_MAX_SEQUENCE_BYTES,
        )
        paths, _, _ = _stage_png_sequence(
            output,
            directory,
            source_bytes=source_bytes,
            deadline=deadline,
        )
        _remaining(deadline)
        lease = _PNGSequenceLease(temporary, paths, deadline)
        temporary = None
        return {"frames": AdapterOutputBatch(tuple(lease.stream(path) for path in paths))}
    finally:
        if temporary is not None:
            temporary.cleanup()


def _exact_ports(
    inputs: Mapping[str, Sequence[AdapterInput]],
    expected: set[str],
) -> Mapping[str, Sequence[AdapterInput]]:
    if not isinstance(inputs, Mapping) or set(inputs) != expected:
        raise FFmpegAdapterError("Les ports d'entrée ne correspondent pas au contrat audiovisuel.")
    for port_id, readers in inputs.items():
        if not isinstance(readers, Sequence) or any(
            not callable(getattr(reader, "read", None)) for reader in readers
        ):
            raise FFmpegAdapterError(f"Les lecteurs du port {port_id} sont invalides.")
    return inputs


def _copy_bounded_reader(
    reader: AdapterInput,
    path: Path,
    *,
    maximum: int,
    deadline: float,
    label: str,
    hasher: Any | None = None,
) -> int:
    total = 0
    try:
        with path.open("xb") as target:
            while True:
                _remaining(deadline)
                chunk = _read_chunk(reader, min(_READ_CHUNK, maximum + 1 - total))
                if not chunk:
                    return total
                total += len(chunk)
                if total > maximum:
                    raise FFmpegAdapterError(f"{label} dépasse sa limite d'octets.")
                if hasher is not None:
                    hasher.update(chunk)
                target.write(chunk)
    except OSError as exc:
        raise FFmpegAdapterError(f"{label} ne peut pas être préparé dans le stockage temporaire.") from exc


def _parse_pcm16_wav_file(path: Path) -> tuple[int, int, int, int]:
    """Check the exact J12 classic RIFF/WAVE PCM16 profile without decoding."""

    try:
        size = path.stat().st_size
        with path.open("rb") as source:
            header = source.read(12)
            if len(header) != 12 or header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                raise FFmpegAdapterError("Le WAV doit utiliser le conteneur RIFF/WAVE classique.")
            if int.from_bytes(header[4:8], "little") != size - 8:
                raise FFmpegAdapterError("La taille RIFF déclarée ne correspond pas au WAV complet.")

            fmt_header = source.read(8)
            if len(fmt_header) != 8 or fmt_header[:4] != b"fmt ":
                raise FFmpegAdapterError("Le WAV exige un chunk fmt suivi immédiatement de data.")
            if int.from_bytes(fmt_header[4:8], "little") != 16:
                raise FFmpegAdapterError("Seul le chunk fmt PCM classique de 16 octets est pris en charge.")
            fmt = source.read(16)
            if len(fmt) != 16:
                raise FFmpegAdapterError("Le chunk fmt WAV est tronqué.")
            format_tag, channels, sample_rate, byte_rate, block_align, bits = struct.unpack("<HHIIHH", fmt)
            if format_tag != 1 or bits != 16:
                raise FFmpegAdapterError("Le WAV doit contenir du PCM entier signé 16 bits.")
            if channels not in (1, 2) or not _MIN_AUDIO_SAMPLE_RATE <= sample_rate <= _MAX_AUDIO_SAMPLE_RATE:
                raise FFmpegAdapterError("Le WAV doit être mono/stéréo à une cadence de 8–48 kHz.")
            expected_align = channels * 2
            if block_align != expected_align or byte_rate != sample_rate * expected_align:
                raise FFmpegAdapterError("Les champs byte-rate et block-align du WAV sont incohérents.")

            data_header = source.read(8)
            if len(data_header) != 8 or data_header[:4] != b"data":
                raise FFmpegAdapterError("Le profil WAV exige un unique chunk data après fmt.")
            data_size = int.from_bytes(data_header[4:8], "little")
            if size != 44 + data_size or data_size <= 0:
                raise FFmpegAdapterError("Le WAV contient un chunk additionnel, des octets finaux ou des données tronquées.")
            if data_size > _MAX_PCM_BYTES or data_size % expected_align:
                raise FFmpegAdapterError("La taille PCM dépasse le profil ou ne contient pas des frames complètes.")
            if size > _MAX_PCM_WAV_BYTES:
                raise FFmpegAdapterError("Le WAV dépasse la limite de 8 Mio.")
    except OSError as exc:
        raise FFmpegAdapterError("Le WAV temporaire est inaccessible.") from exc

    frame_count = data_size // expected_align
    if frame_count > sample_rate * 30:
        raise FFmpegAdapterError("Le WAV dépasse la durée maximale de 30 secondes.")
    return sample_rate, channels, frame_count, data_size


def _mux_audio_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _require_no_parameters(parameters)
    ports = _exact_ports(inputs, {"frames", "audio"})
    frames = ports["frames"]
    audio_readers = ports["audio"]
    if not 1 <= len(frames) <= _MAX_FRAMES or len(audio_readers) != 1:
        raise FFmpegAdapterError("Mux vidéo exige 1–120 PNG et exactement un WAV PCM16.")

    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    executable = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-av-mux-") as temp_dir:
            frame_count, frames_bytes, _ = _copy_png_sequence(frames, temp_dir, deadline)
            if frames_bytes > _MAX_SEQUENCE_BYTES:
                raise FFmpegAdapterError("La séquence PNG dépasse 128 Mio au total.")
            wav_path = Path(temp_dir) / "audio.wav"
            wav_bytes = _copy_bounded_reader(
                audio_readers[0],
                wav_path,
                maximum=_MAX_PCM_WAV_BYTES,
                deadline=deadline,
                label="Le WAV source",
            )
            if frames_bytes + wav_bytes > _AUDIO_MUX_SEQUENCE_BYTES:
                raise FFmpegAdapterError("Les entrées cumulées dépassent le budget temporaire du mux.")
            sample_rate, _channels, pcm_frames, _pcm_bytes = _parse_pcm16_wav_file(wav_path)
            if pcm_frames * 24 != frame_count * sample_rate:
                raise FFmpegAdapterError(
                    "La durée PCM doit être exactement égale à la durée des images à 24 fps; aucune coupe ou extension n'est faite."
                )
            if frame_count > int(_MAX_SYNTH_DURATION * 24):
                raise FFmpegAdapterError("La séquence dépasse 5 secondes à 24 fps.")

            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-protocol_whitelist", "file,pipe",
                "-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1",
                "-max_pixels", str(_MAX_WIDTH * _MAX_HEIGHT),
                "-framerate", "24", "-start_number", "1",
                "-f", "image2", "-i", "frame-%06d.png",
                "-protocol_whitelist", "file,pipe", "-threads", "1", "-i", "audio.wav",
                "-map", "0:v:0", "-map", "1:a:0", "-sn", "-dn",
                "-frames:v", str(frame_count),
                "-c:v", "mpeg4", "-q:v", "5", "-threads", "1",
                "-c:a", "aac", "-b:a", "128k",
                "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1",
            ]
            chunks = _stream_stdout(
                executable,
                arguments,
                cwd=temp_dir,
                deadline=deadline,
                max_bytes=_MAX_VIDEO_OUTPUT_BYTES,
            )
            yield from _validate_mp4_stream(chunks)

    return {"video": output()}


def _strict_ffprobe_json(raw: bytes) -> Mapping[str, Any]:
    def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate key")
            result[key] = value
        return result

    def reject_constant(_value: str) -> None:
        raise ValueError("non-finite number")

    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=object_pairs,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise FFmpegAdapterError("ffprobe n'a pas produit un JSON strict valide.") from exc
    if not isinstance(value, Mapping):
        raise FFmpegAdapterError("La réponse ffprobe n'a pas la forme attendue.")
    return value


def _selected_audio_stream(raw: bytes, stream_index: int) -> Decimal:
    value = _strict_ffprobe_json(raw)
    format_value = value.get("format")
    streams = value.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams, list) or not 1 <= len(streams) <= _MAX_STREAMS:
        raise FFmpegAdapterError("ffprobe doit décrire un conteneur avec 1–8 flux.")
    format_duration = _parse_decimal(format_value.get("duration"))
    if format_duration is None or format_duration <= 0 or format_duration > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError("La durée du MP4 doit être mesurable et ne pas dépasser 300 secondes.")

    seen_indices: set[int] = set()
    selected: Mapping[str, Any] | None = None
    has_video = False
    for item in streams:
        if not isinstance(item, Mapping):
            raise FFmpegAdapterError("ffprobe a retourné un flux invalide.")
        index = item.get("index")
        codec_type = item.get("codec_type")
        if not isinstance(index, int) or isinstance(index, bool) or index < 0 or index in seen_indices:
            raise FFmpegAdapterError("ffprobe a retourné un index de flux invalide ou dupliqué.")
        seen_indices.add(index)
        if not isinstance(codec_type, str) or not 1 <= len(codec_type) <= 32 or not codec_type.isascii():
            raise FFmpegAdapterError("ffprobe a retourné un type de flux invalide.")
        duration_value = item.get("duration")
        if duration_value is not None and duration_value != "N/A":
            stream_duration = _parse_decimal(duration_value)
            if stream_duration is None or stream_duration > _MAX_VIDEO_DURATION:
                raise FFmpegAdapterError("ffprobe a retourné une durée de flux non finie ou hors limite.")
        if codec_type == "video":
            has_video = True
            width, height = item.get("width"), item.get("height")
            if (
                not isinstance(width, int) or isinstance(width, bool)
                or not isinstance(height, int) or isinstance(height, bool)
                or not 1 <= width <= _MAX_WIDTH or not 1 <= height <= _MAX_HEIGHT
            ):
                raise FFmpegAdapterError("Les dimensions vidéo dépassent le profil maximal 1920×1080.")
        if index == stream_index:
            selected = item
    if not has_video:
        raise FFmpegAdapterError("L'entrée ne contient aucun flux vidéo exploitable.")
    if selected is None or selected.get("codec_type") != "audio":
        raise FFmpegAdapterError("L'index explicite ne désigne pas un flux audio de ce MP4.")

    selected_duration = _parse_decimal(selected.get("duration"))
    if selected_duration is None or selected_duration <= 0 or selected_duration > _MAX_AUDIO_DURATION:
        raise FFmpegAdapterError("La piste audio sélectionnée doit déclarer une durée de 0–30 secondes.")
    source_rate = selected.get("sample_rate")
    source_channels = selected.get("channels")
    if (
        not isinstance(source_rate, (str, int))
        or isinstance(source_rate, bool)
        or not str(source_rate).isascii()
        or not str(source_rate).isdigit()
        or len(str(source_rate)) > 6
        or not 1 <= int(source_rate) <= 192_000
        or not isinstance(source_channels, int)
        or isinstance(source_channels, bool)
        or not 1 <= source_channels <= 8
    ):
        raise FFmpegAdapterError("La piste source dépasse le profil d'entrée maximal (192 kHz, 8 canaux).")
    return selected_duration


def _validate_extraction_parameters(parameters: Mapping[str, Any]) -> tuple[int, int, int]:
    if not isinstance(parameters, Mapping) or set(parameters) != {"audio_stream_index", "sample_rate", "channels"}:
        raise FFmpegAdapterError("L'extraction exige audio_stream_index, sample_rate et channels explicites.")
    stream_index = parameters["audio_stream_index"]
    sample_rate = parameters["sample_rate"]
    channels = parameters["channels"]
    if (
        not isinstance(stream_index, int) or isinstance(stream_index, bool)
        or not 0 <= stream_index < _MAX_STREAMS
    ):
        raise FFmpegAdapterError("L'index audio explicite doit être compris entre 0 et 7.")
    if (
        not isinstance(sample_rate, int) or isinstance(sample_rate, bool)
        or not _MIN_AUDIO_SAMPLE_RATE <= sample_rate <= _MAX_AUDIO_SAMPLE_RATE
        or not isinstance(channels, int) or isinstance(channels, bool)
        or channels not in (1, 2)
    ):
        raise FFmpegAdapterError("Les paramètres de flux, cadence ou canaux dépassent le profil PCM16 J12.")
    return stream_index, sample_rate, channels


def _validate_aac_window_parameters(parameters: Mapping[str, Any]) -> tuple[int, int, int, int]:
    expected = {"start_ms", "duration_ms", "sample_rate", "channels"}
    if not isinstance(parameters, Mapping) or set(parameters) != expected:
        raise FFmpegAdapterError(
            "L'extraction AAC exige exactement start_ms, duration_ms, sample_rate et channels."
        )
    start_ms = parameters["start_ms"]
    duration_ms = parameters["duration_ms"]
    sample_rate = parameters["sample_rate"]
    channels = parameters["channels"]
    if (
        not isinstance(start_ms, int) or isinstance(start_ms, bool)
        or not 0 <= start_ms <= int(_MAX_VIDEO_DURATION * 1000)
        or not isinstance(duration_ms, int) or isinstance(duration_ms, bool)
        or not 1 <= duration_ms <= int(_MAX_AUDIO_DURATION * 1000)
        or start_ms + duration_ms > int(_MAX_VIDEO_DURATION * 1000)
    ):
        raise FFmpegAdapterError(
            "La fenêtre AAC exige start_ms entre 0 et 300000 et duration_ms entre 1 et 30000."
        )
    if (
        not isinstance(sample_rate, int) or isinstance(sample_rate, bool)
        or not _MIN_AUDIO_SAMPLE_RATE <= sample_rate <= _MAX_AUDIO_SAMPLE_RATE
        or not isinstance(channels, int) or isinstance(channels, bool)
        or channels not in (1, 2)
    ):
        raise FFmpegAdapterError("La cadence ou le nombre de canaux dépasse le profil PCM16 J12.")
    if start_ms * sample_rate % 1000 or duration_ms * sample_rate % 1000:
        raise FFmpegAdapterError(
            "Les bornes en millisecondes doivent tomber exactement sur des frames PCM de la cadence demandée."
        )
    return start_ms, duration_ms, sample_rate, channels


def _aac_adts_source_properties(raw: bytes) -> tuple[Decimal, int, int]:
    """Require one probed raw-ADTS AAC stream and return bounded metadata."""
    value = _strict_ffprobe_json(raw)
    format_value = value.get("format")
    streams = value.get("streams")
    if not isinstance(format_value, Mapping) or format_value.get("format_name") != "aac":
        raise FFmpegAdapterError("L'entrée doit être un flux AAC ADTS brut, pas un conteneur M4A/MP4.")
    if not isinstance(streams, list) or len(streams) != 1:
        raise FFmpegAdapterError("L'AAC ADTS doit contenir exactement un flux audio.")
    stream = streams[0]
    if (
        not isinstance(stream, Mapping)
        or stream.get("index") != 0
        or isinstance(stream.get("index"), bool)
        or stream.get("codec_type") != "audio"
        or stream.get("codec_name") != "aac"
    ):
        raise FFmpegAdapterError("L'unique flux doit être une piste audio AAC indexée 0.")

    format_duration = _parse_decimal(format_value.get("duration"))
    if format_duration is None or format_duration <= 0 or format_duration > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError("La durée AAC doit être mesurable et ne pas dépasser 300 secondes.")
    stream_duration_value = stream.get("duration")
    effective_duration = format_duration
    if stream_duration_value is not None and stream_duration_value != "N/A":
        stream_duration = _parse_decimal(stream_duration_value)
        if stream_duration is None or stream_duration <= 0 or stream_duration > _MAX_VIDEO_DURATION:
            raise FFmpegAdapterError("ffprobe a retourné une durée de flux AAC invalide ou hors limite.")
        effective_duration = min(effective_duration, stream_duration)

    source_rate = stream.get("sample_rate")
    source_channels = stream.get("channels")
    if (
        not isinstance(source_rate, (str, int))
        or isinstance(source_rate, bool)
        or not str(source_rate).isascii()
        or not str(source_rate).isdigit()
        or len(str(source_rate)) > 6
        or not 1 <= int(source_rate) <= 192_000
        or not isinstance(source_channels, int)
        or isinstance(source_channels, bool)
        or not 1 <= source_channels <= 8
    ):
        raise FFmpegAdapterError("La piste AAC source dépasse le profil (192 kHz, 8 canaux).")

    return effective_duration, int(source_rate), source_channels


def _aac_adts_properties(
    raw: bytes,
    *,
    start_ms: int,
    duration_ms: int,
) -> tuple[Decimal, int, int]:
    """Validate the existing AAC ADTS window profile without changing it."""
    effective_duration, source_rate, source_channels = _aac_adts_source_properties(raw)
    window_end_ms = start_ms + duration_ms
    if Decimal(window_end_ms) > effective_duration * 1000:
        raise FFmpegAdapterError("La fenêtre AAC dépasse la durée mesurée; aucune coupe silencieuse n'est faite.")
    return effective_duration, source_rate, source_channels


def _strict_duration_string(value: Any, *, label: str) -> Decimal:
    if (
        type(value) is not str
        or not 1 <= len(value) <= _MAX_AAC_LOUDNESS_DECIMAL_CHARS
        or _DURATION_DECIMAL.fullmatch(value) is None
    ):
        raise FFmpegAdapterError(f"{label} doit être une chaîne décimale finie au format strict.")
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise FFmpegAdapterError(f"{label} n'est pas une durée décimale valide.") from exc
    if not result.is_finite() or result <= 0 or result > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError(f"{label} doit être positive et ne pas dépasser 300 secondes.")
    return result


def _canonical_aac_duration(raw_probe: bytes, expected: Decimal) -> str:
    """Return the exact, fixed-point ffprobe duration used by the report."""
    value = _strict_ffprobe_json(raw_probe)
    format_value = value.get("format")
    streams = value.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams, list) or len(streams) != 1:
        raise FFmpegAdapterError("ffprobe n'a pas décrit un conteneur ADTS et son unique flux.")
    duration = _strict_duration_string(format_value.get("duration"), label="La durée du conteneur AAC")
    stream_duration_raw = streams[0].get("duration") if isinstance(streams[0], Mapping) else None
    if stream_duration_raw not in (None, "N/A"):
        stream_duration = _strict_duration_string(
            stream_duration_raw,
            label="La durée du flux AAC",
        )
        duration = min(duration, stream_duration)
    if duration != expected:
        raise FFmpegAdapterError("La durée ffprobe n'a pas une représentation décimale cohérente.")
    canonical = format(duration, "f")
    if "." in canonical:
        canonical = canonical.rstrip("0").rstrip(".")
    if not canonical or len(canonical) > _MAX_AAC_LOUDNESS_DECIMAL_CHARS:
        raise FFmpegAdapterError("La durée AAC canonique dépasse la limite du rapport.")
    return canonical


def _decimal_centi_units(value: Decimal) -> int:
    """Scale a Decimal by 100 exactly, without context rounding."""
    sign, digits, exponent = value.as_tuple()
    coefficient = int("".join(str(digit) for digit in digits) or "0")
    scaled_exponent = exponent + 2
    if scaled_exponent >= 0:
        result = coefficient * (10 ** scaled_exponent)
    else:
        divisor = 10 ** (-scaled_exponent)
        result, remainder = divmod(coefficient, divisor)
        if remainder:
            raise FFmpegAdapterError("Une mesure loudnorm n'est pas exacte en centi-unités.")
    return -result if sign else result


def _loudnorm_report_object(raw: bytes) -> Mapping[str, Any]:
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("La sortie loudnorm n'est pas un texte UTF-8 valide.") from exc
    if not text or len(raw) > _AAC_LOUDNESS_OUTPUT_BYTES:
        raise FFmpegAdapterError("La sortie loudnorm est vide ou dépasse 64 Kio.")

    objects: list[Mapping[str, Any]] = []
    start: int | None = None
    depth = 0
    in_string = False
    escaped = False
    for index, character in enumerate(text):
        if depth == 0:
            if character == "{":
                start = index
                depth = 1
                in_string = False
                escaped = False
            elif character == "}":
                raise FFmpegAdapterError("La sortie loudnorm contient une accolade JSON ambiguë.")
            continue
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0 and start is not None:
                def object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
                    result: dict[str, Any] = {}
                    for key, value in pairs:
                        if key in result:
                            raise ValueError("duplicate key")
                        result[key] = value
                    return result

                def reject_constant(_value: str) -> None:
                    raise ValueError("non-finite number")

                try:
                    candidate = json.loads(
                        text[start:index + 1],
                        object_pairs_hook=object_pairs,
                        parse_constant=reject_constant,
                    )
                except (ValueError, RecursionError) as exc:
                    raise FFmpegAdapterError("Le rapport JSON loudnorm est invalide ou dupliqué.") from exc
                if not isinstance(candidate, Mapping):
                    raise FFmpegAdapterError("Le rapport loudnorm doit être un objet JSON.")
                objects.append(candidate)
                start = None
    if depth or in_string:
        raise FFmpegAdapterError("Le rapport JSON loudnorm est tronqué.")
    if len(objects) != 1:
        raise FFmpegAdapterError("La sortie FFmpeg doit contenir exactement un rapport JSON loudnorm.")
    report = objects[0]
    if not {"input_i", "input_lra", "input_tp", "input_thresh"}.issubset(report):
        raise FFmpegAdapterError("Le rapport JSON ne contient pas les quatre mesures loudnorm requises.")
    return report


def _loudnorm_metrics(raw: bytes) -> dict[str, int | None]:
    report = _loudnorm_report_object(raw)
    metrics: dict[str, int | None] = {}
    for key in ("input_i", "input_lra", "input_tp", "input_thresh"):
        text_value = report.get(key)
        if (
            type(text_value) is not str
            or not 1 <= len(text_value) <= _MAX_AAC_LOUDNESS_DECIMAL_CHARS
        ):
            raise FFmpegAdapterError(f"La mesure loudnorm {key} doit être une chaîne décimale bornée.")
        if text_value in {"-inf", "N/A"}:
            metrics[key] = None
            continue
        if _LOUDNESS_DECIMAL.fullmatch(text_value) is None:
            raise FFmpegAdapterError(f"La mesure loudnorm {key} n'est pas une décimale finie autorisée.")
        try:
            decimal_value = Decimal(text_value)
        except InvalidOperation as exc:
            raise FFmpegAdapterError(f"La mesure loudnorm {key} est invalide.") from exc
        if not decimal_value.is_finite():
            raise FFmpegAdapterError(f"La mesure loudnorm {key} doit être finie ou explicitement non mesurable.")
        minimum = Decimal("0") if key == "input_lra" else Decimal("-100")
        maximum = Decimal("100")
        if decimal_value < minimum or decimal_value > maximum:
            raise FFmpegAdapterError(f"La mesure loudnorm {key} dépasse la plage déclarée.")
        metrics[key] = _decimal_centi_units(decimal_value)
    return metrics


def _read_bounded_artifact(
    reader: AdapterInput,
    *,
    maximum: int,
    deadline: float,
    label: str,
) -> bytes:
    data = bytearray()
    while True:
        _remaining(deadline)
        requested = min(_READ_CHUNK, maximum + 1 - len(data))
        chunk = _read_chunk(reader, requested)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > maximum:
            raise FFmpegAdapterError(f"{label} dépasse sa limite d'octets.")
    return bytes(data)


def _validate_aac_r128_normalization_parameters(
    parameters: Mapping[str, Any],
) -> tuple[int, int, int]:
    expected = {
        "target_i_centi_lufs",
        "target_lra_centi_lu",
        "target_tp_centi_dbtp",
    }
    if not isinstance(parameters, Mapping) or set(parameters) != expected:
        raise FFmpegAdapterError("La normalisation exige exactement les trois cibles R128 explicites.")
    target_i = parameters["target_i_centi_lufs"]
    target_lra = parameters["target_lra_centi_lu"]
    target_tp = parameters["target_tp_centi_dbtp"]
    if (
        type(target_i) is not int or not -7000 <= target_i <= -500
        or type(target_lra) is not int or not 100 <= target_lra <= 5000
        or type(target_tp) is not int or not -900 <= target_tp <= 0
    ):
        raise FFmpegAdapterError("Les cibles doivent être des entiers centi-unités dans leurs plages déclarées.")
    return target_i, target_lra, target_tp


def _centi_units_decimal_text(value: int) -> str:
    """Format exact hundredths as a decimal string without float conversion."""
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    whole, fraction = divmod(absolute, 100)
    return f"{sign}{whole}.{fraction:02d}"


def _validated_aac_loudness_source_report(
    raw: bytes,
    *,
    source_sha256: str,
    canonical_duration: str,
    channels: int,
) -> tuple[dict[str, int], str]:
    if not raw or len(raw) > _MAX_AAC_LOUDNESS_REPORT_BYTES:
        raise FFmpegAdapterError("Le rapport source R128 est vide ou dépasse 4 Kio.")
    report_sha256 = hashlib.sha256(raw).hexdigest()
    report = _strict_ffprobe_json(raw)
    expected_keys = {
        "schema_version",
        "source_duration_seconds",
        "source_sha256",
        "channels",
        "metric_scale",
        "metrics",
    }
    if set(report) != expected_keys:
        raise FFmpegAdapterError("Le rapport source R128 v1.1 n'a pas ses clés exactes.")
    if report["schema_version"] != "1.1.0":
        raise FFmpegAdapterError("La normalisation exige un rapport source R128 v1.1.0.")
    if report["source_sha256"] != source_sha256:
        raise FFmpegAdapterError("Le rapport R128 est périmé ou concerne un autre fichier AAC.")
    if report["source_duration_seconds"] != canonical_duration:
        raise FFmpegAdapterError("La durée du rapport R128 ne correspond pas à la durée AAC ffprobe.")
    if type(report["channels"]) is not int or report["channels"] != channels:
        raise FFmpegAdapterError("Le nombre de canaux du rapport R128 ne correspond pas à ffprobe.")
    if channels not in (1, 2) or report["metric_scale"] != "centi":
        raise FFmpegAdapterError("Le rapport R128 n'utilise pas le profil centi mono/stéréo attendu.")
    metrics_value = report["metrics"]
    metric_keys = {"input_i", "input_lra", "input_tp", "input_thresh"}
    if not isinstance(metrics_value, Mapping) or set(metrics_value) != metric_keys:
        raise FFmpegAdapterError("Le rapport R128 doit contenir exactement les quatre métriques d'entrée.")
    metrics: dict[str, int] = {}
    ranges = {
        "input_i": (-10000, 10000),
        "input_lra": (0, 10000),
        "input_tp": (-10000, 10000),
        "input_thresh": (-10000, 10000),
    }
    for key, (minimum, maximum) in ranges.items():
        value = metrics_value[key]
        if type(value) is not int or not minimum <= value <= maximum:
            raise FFmpegAdapterError(f"Le rapport R128 a une mesure {key} absente, nulle ou hors plage.")
        metrics[key] = value
    return metrics, report_sha256


def _decimal_ratio(value: Decimal) -> tuple[int, int]:
    """Represent a finite positive Decimal exactly as a numerator/denominator."""
    sign, digits, exponent = value.as_tuple()
    if sign:
        raise FFmpegAdapterError("La durée AAC doit être positive.")
    numerator = int("".join(str(digit) for digit in digits) or "0")
    denominator = 1
    if exponent >= 0:
        numerator *= 10 ** exponent
    else:
        denominator = 10 ** (-exponent)
    if numerator <= 0:
        raise FFmpegAdapterError("La durée AAC doit être positive.")
    return numerator, denominator


def _duration_frame_bounds(duration: Decimal, sample_rate: int) -> tuple[int, int, int]:
    """Return exact floor, ceil and nearest frame counts without Decimal rounding."""
    numerator, denominator = _decimal_ratio(duration)
    scaled = numerator * sample_rate
    floor_frames, remainder = divmod(scaled, denominator)
    ceil_frames = floor_frames + (1 if remainder else 0)
    nearest_frames = floor_frames + (1 if remainder * 2 >= denominator else 0)
    return floor_frames, ceil_frames, nearest_frames


def _normalization_report_metrics(
    raw: bytes,
    *,
    source_metrics: Mapping[str, int],
    target_tp_centi_dbtp: int,
) -> tuple[str, dict[str, int]]:
    report = _loudnorm_report_object(raw)
    expected_keys = {
        "input_i", "input_lra", "input_tp", "input_thresh",
        "output_i", "output_lra", "output_tp", "output_thresh",
        "normalization_type", "target_offset",
    }
    if set(report) != expected_keys:
        raise FFmpegAdapterError("Le rapport FFmpeg de normalisation a des champs absents ou inconnus.")
    if report["normalization_type"] != "linear":
        raise FFmpegAdapterError("FFmpeg n'a pas appliqué le mode linear demandé; aucun WAV n'est publié.")

    input_metrics = _loudnorm_metrics(raw)
    if input_metrics != dict(source_metrics):
        raise FFmpegAdapterError("Les métriques d'entrée FFmpeg ne correspondent pas au rapport R128 fourni.")

    metric_ranges = {
        "output_i": (-10000, 10000),
        "output_lra": (0, 10000),
        "output_tp": (-10000, 10000),
        "output_thresh": (-10000, 10000),
        "target_offset": (-10000, 10000),
    }
    output_metrics: dict[str, int] = {}
    for key, (minimum, maximum) in metric_ranges.items():
        value = report[key]
        if (
            type(value) is not str
            or not 1 <= len(value) <= _MAX_AAC_LOUDNESS_DECIMAL_CHARS
            or value in {"-inf", "N/A"}
            or _LOUDNESS_DECIMAL.fullmatch(value) is None
        ):
            raise FFmpegAdapterError(f"La mesure FFmpeg {key} est absente, non finie ou invalide.")
        try:
            decimal_value = Decimal(value)
        except InvalidOperation as exc:
            raise FFmpegAdapterError(f"La mesure FFmpeg {key} est invalide.") from exc
        if not decimal_value.is_finite():
            raise FFmpegAdapterError(f"La mesure FFmpeg {key} doit être finie.")
        centi_value = _decimal_centi_units(decimal_value)
        if not minimum <= centi_value <= maximum:
            raise FFmpegAdapterError(f"La mesure FFmpeg {key} dépasse sa plage centi déclarée.")
        output_metrics[key] = centi_value
    if output_metrics["output_tp"] > target_tp_centi_dbtp:
        raise FFmpegAdapterError("Le true peak PCM dépasse la cible TP; aucun WAV n'est publié.")
    return "linear", output_metrics


def _analyze_aac_loudness_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Measure R128-related loudnorm input fields without publishing audio."""
    del context
    _require_no_parameters(parameters)
    readers = _inputs_for(inputs, port="audio", minimum=1, maximum=1)
    deadline = time.monotonic() + _AAC_LOUDNESS_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-aac-loudness-") as temp_dir:
            source_path = Path(temp_dir) / "input.aac"
            source_hasher = hashlib.sha256()
            source_bytes = _copy_bounded_reader(
                readers[0],
                source_path,
                maximum=_MAX_VIDEO_INPUT_BYTES,
                deadline=deadline,
                label="Le flux AAC source",
                hasher=source_hasher,
            )
            if source_bytes <= 0:
                raise FFmpegAdapterError("Le flux AAC source est vide.")

            probe_arguments = [
                "-nostdin", "-xerror", "-v", "error", "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-show_entries",
                "format=format_name,duration:stream=index,codec_type,codec_name,duration,sample_rate,channels",
                "-show_format", "-show_streams", "-of", "json", str(source_path),
            ]
            raw_probe = b"".join(
                _stream_stdout(
                    ffprobe,
                    probe_arguments,
                    cwd=temp_dir,
                    deadline=deadline,
                    max_bytes=_MAX_METADATA_BYTES,
                )
            )
            duration, _sample_rate, channels = _aac_adts_source_properties(raw_probe)
            if channels not in (1, 2):
                raise FFmpegAdapterError("L'analyse R128 exige une unique piste AAC ADTS mono ou stéréo.")
            canonical_duration = _canonical_aac_duration(raw_probe, duration)

            ffmpeg_arguments = [
                "-nostdin", "-xerror", "-hide_banner", "-loglevel", "info", "-nostats",
                "-protocol_whitelist", "file,pipe", "-threads", "1", "-filter_threads", "1",
                "-i", str(source_path), "-map", "0:0", "-vn", "-sn", "-dn",
                "-af", "loudnorm=dual_mono=false:print_format=json", "-threads", "1", "-f", "null", "-",
            ]
            loudnorm_output = b"".join(
                _stream_stdout(
                    ffmpeg,
                    ffmpeg_arguments,
                    cwd=temp_dir,
                    deadline=deadline,
                    max_bytes=_AAC_LOUDNESS_OUTPUT_BYTES,
                    capture_stderr=True,
                )
            )
            metrics = _loudnorm_metrics(loudnorm_output)
            result = {
                "schema_version": "1.1.0",
                "source_duration_seconds": canonical_duration,
                "source_sha256": source_hasher.hexdigest(),
                "channels": channels,
                "metric_scale": "centi",
                "metrics": metrics,
            }
            try:
                serialized = json.dumps(
                    result,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                ).encode("utf-8", errors="strict")
            except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
                raise FFmpegAdapterError("Le rapport R128 ne peut pas être encodé en JSON UTF-8.") from exc
            if len(serialized) > _MAX_AAC_LOUDNESS_REPORT_BYTES:
                raise FFmpegAdapterError("Le rapport R128 dépasse 4 Kio.")
            _remaining(deadline)
            yield serialized

    return {"report": output()}


def _validate_normalized_wav_file(
    path: Path,
    *,
    sample_rate: int,
    channels: int,
    duration: Decimal,
    maximum_pcm_bytes: int,
    maximum_wav_bytes: int,
    deadline: float,
) -> tuple[int, int, str]:
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or path.is_symlink():
            raise FFmpegAdapterError("La sortie normalisée doit être un fichier WAV temporaire régulier.")
        file_size = before.st_size
        if not 44 < file_size <= maximum_wav_bytes:
            raise FFmpegAdapterError("Le WAV PCM16 est vide ou dépasse le plafond calculé.")
        digest = hashlib.sha256()
        total_bytes = 0
        with path.open("rb") as source:
            header = source.read(44)
            if len(header) != 44:
                raise FFmpegAdapterError("Le header du WAV PCM16 est tronqué.")
            digest.update(header)
            total_bytes += len(header)
            if header[:4] != b"RIFF" or header[8:12] != b"WAVE":
                raise FFmpegAdapterError("FFmpeg n'a pas produit un conteneur RIFF/WAVE classique.")
            if int.from_bytes(header[4:8], "little") != file_size - 8:
                raise FFmpegAdapterError("La taille RIFF déclarée ne correspond pas au WAV complet.")
            if header[12:16] != b"fmt " or int.from_bytes(header[16:20], "little") != 16:
                raise FFmpegAdapterError("Le WAV doit contenir le chunk fmt PCM classique de 16 octets.")
            format_tag, wav_channels, wav_rate, byte_rate, block_align, bits = struct.unpack(
                "<HHIIHH", header[20:36]
            )
            if format_tag != 1 or bits != 16:
                raise FFmpegAdapterError("La sortie doit être du PCM entier signé 16 bits.")
            if wav_channels != channels or wav_rate != sample_rate:
                raise FFmpegAdapterError("Le WAV a changé le nombre de canaux ou la cadence source.")
            expected_align = channels * 2
            if block_align != expected_align or byte_rate != sample_rate * expected_align:
                raise FFmpegAdapterError("Le byte-rate ou block-align du WAV est incohérent.")
            if header[36:40] != b"data":
                raise FFmpegAdapterError("Le WAV doit contenir un unique chunk data après fmt.")
            data_bytes = int.from_bytes(header[40:44], "little")
            if (
                file_size != 44 + data_bytes
                or data_bytes <= 0
                or data_bytes > maximum_pcm_bytes
                or data_bytes % expected_align
            ):
                raise FFmpegAdapterError("Le chunk PCM est vide, tronqué, additionnel ou hors limite.")
            frames = data_bytes // expected_align
            floor_frames, maximum_frames, _nearest_frames = _duration_frame_bounds(duration, sample_rate)
            if not floor_frames <= frames <= maximum_frames:
                raise FFmpegAdapterError("La durée/quantité de frames WAV ne correspond pas à la durée source.")

            while True:
                _remaining(deadline)
                chunk = source.read(_READ_CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
                total_bytes += len(chunk)
                if total_bytes > maximum_wav_bytes:
                    raise FFmpegAdapterError("Le WAV temporaire dépasse sa limite en lecture.")
        after = path.lstat()
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ):
            raise FFmpegAdapterError("Le WAV temporaire a changé pendant sa validation.")
        if total_bytes != file_size:
            raise FFmpegAdapterError("La lecture du WAV ne contient pas tous les octets déclarés.")
    except OSError as exc:
        raise FFmpegAdapterError("Le WAV PCM16 temporaire est inaccessible.") from exc
    return file_size, frames, digest.hexdigest()


def _normalize_aac_loudness_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    """Apply bounded linear R128 gain from a hash-bound v1.1 analysis report."""
    del context
    target_i, target_lra, target_tp = _validate_aac_r128_normalization_parameters(parameters)
    ports = _exact_ports(inputs, {"audio", "analysis_report"})
    if len(ports["audio"]) != 1 or len(ports["analysis_report"]) != 1:
        raise FFmpegAdapterError("La normalisation exige exactement une source AAC et un rapport R128.")

    deadline = time.monotonic() + _AAC_NORMALIZATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")
    temporary: tempfile.TemporaryDirectory | None = tempfile.TemporaryDirectory(
        prefix="owow-ffmpeg-aac-r128-normalize-"
    )
    try:
        assert temporary is not None
        directory = Path(temporary.name)
        source_path = directory / "input.aac"
        source_hasher = hashlib.sha256()
        source_bytes = _copy_bounded_reader(
            ports["audio"][0],
            source_path,
            maximum=_MAX_VIDEO_INPUT_BYTES,
            deadline=deadline,
            label="Le flux AAC source",
            hasher=source_hasher,
        )
        if source_bytes <= 0:
            raise FFmpegAdapterError("Le flux AAC source est vide.")
        source_sha256 = source_hasher.hexdigest()
        analysis_report_raw = _read_bounded_artifact(
            ports["analysis_report"][0],
            maximum=_MAX_AAC_LOUDNESS_REPORT_BYTES,
            deadline=deadline,
            label="Le rapport d'analyse R128",
        )

        probe_arguments = [
            "-nostdin", "-xerror", "-v", "error", "-protocol_whitelist", "file,pipe", "-threads", "1",
            "-show_entries",
            "format=format_name,duration:stream=index,codec_type,codec_name,duration,sample_rate,channels",
            "-show_format", "-show_streams", "-of", "json", str(source_path),
        ]
        raw_probe = b"".join(
            _stream_stdout(
                ffprobe,
                probe_arguments,
                cwd=str(directory),
                deadline=deadline,
                max_bytes=_MAX_METADATA_BYTES,
            )
        )
        duration, sample_rate, channels = _aac_adts_source_properties(raw_probe)
        if channels not in (1, 2):
            raise FFmpegAdapterError("La normalisation exige un fichier AAC ADTS mono ou stéréo.")
        canonical_duration = _canonical_aac_duration(raw_probe, duration)
        source_metrics, source_report_sha256 = _validated_aac_loudness_source_report(
            analysis_report_raw,
            source_sha256=source_sha256,
            canonical_duration=canonical_duration,
            channels=channels,
        )

        _floor_frames, maximum_frames, _nearest_frames = _duration_frame_bounds(duration, sample_rate)
        maximum_pcm_bytes = maximum_frames * channels * 2
        maximum_wav_bytes = 44 + maximum_pcm_bytes
        if maximum_pcm_bytes <= 0 or maximum_wav_bytes > _MAX_AAC_NORMALIZED_WAV_BYTES:
            raise FFmpegAdapterError("Le WAV PCM16 calculé pour la durée/cadence dépasse 128 Mio.")

        target_i_text = _centi_units_decimal_text(target_i)
        target_lra_text = _centi_units_decimal_text(target_lra)
        target_tp_text = _centi_units_decimal_text(target_tp)
        measured_i_text = _centi_units_decimal_text(source_metrics["input_i"])
        measured_lra_text = _centi_units_decimal_text(source_metrics["input_lra"])
        measured_tp_text = _centi_units_decimal_text(source_metrics["input_tp"])
        measured_thresh_text = _centi_units_decimal_text(source_metrics["input_thresh"])
        loudnorm_filter = (
            "loudnorm="
            f"I={target_i_text}:LRA={target_lra_text}:TP={target_tp_text}:"
            f"measured_I={measured_i_text}:measured_LRA={measured_lra_text}:"
            f"measured_TP={measured_tp_text}:measured_thresh={measured_thresh_text}:"
            "linear=true:dual_mono=false:print_format=json"
        )
        output_path = directory / "normalized.wav"
        ffmpeg_arguments = [
            "-nostdin", "-xerror", "-hide_banner", "-loglevel", "info", "-nostats",
            "-protocol_whitelist", "file,pipe", "-threads", "1", "-filter_threads", "1",
            "-i", str(source_path), "-map", "0:0", "-vn", "-sn", "-dn",
            "-map_metadata", "-1", "-map_chapters", "-1", "-af", loudnorm_filter,
            "-ar", str(sample_rate), "-ac", str(channels), "-c:a", "pcm_s16le", "-threads", "1",
            "-t", canonical_duration, "-fs", str(maximum_wav_bytes), "-f", "wav", str(output_path),
        ]
        ffmpeg_output = b"".join(
            _stream_stdout(
                ffmpeg,
                ffmpeg_arguments,
                cwd=str(directory),
                deadline=deadline,
                max_bytes=_AAC_NORMALIZATION_PROCESS_OUTPUT_BYTES,
                capture_stderr=True,
            )
        )
        normalization_type, output_metrics = _normalization_report_metrics(
            ffmpeg_output,
            source_metrics=source_metrics,
            target_tp_centi_dbtp=target_tp,
        )
        output_wav_bytes, _frames, output_wav_sha256 = _validate_normalized_wav_file(
            output_path,
            sample_rate=sample_rate,
            channels=channels,
            duration=duration,
            maximum_pcm_bytes=maximum_pcm_bytes,
            maximum_wav_bytes=maximum_wav_bytes,
            deadline=deadline,
        )

        normalization_report = {
            "schema_version": "1.0.0",
            "source_sha256": source_sha256,
            "source_report_sha256": source_report_sha256,
            "output_wav_sha256": output_wav_sha256,
            "source_duration_seconds": canonical_duration,
            "channels": channels,
            "sample_rate_hz": sample_rate,
            "metric_scale": "centi",
            "targets": {
                "target_i_centi_lufs": target_i,
                "target_lra_centi_lu": target_lra,
                "target_tp_centi_dbtp": target_tp,
            },
            "normalization_type": normalization_type,
            "metrics": {
                "output_i": output_metrics["output_i"],
                "output_lra": output_metrics["output_lra"],
                "output_tp": output_metrics["output_tp"],
                "output_thresh": output_metrics["output_thresh"],
                "target_offset": output_metrics["target_offset"],
            },
        }
        try:
            serialized_report = json.dumps(
                normalization_report,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":"),
            ).encode("utf-8", errors="strict")
        except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as exc:
            raise FFmpegAdapterError("Le rapport de normalisation ne peut pas être encodé en JSON UTF-8.") from exc
        if len(serialized_report) > _MAX_AAC_NORMALIZATION_REPORT_BYTES:
            raise FFmpegAdapterError("Le rapport de normalisation dépasse 4 Kio.")
        _remaining(deadline)

        lease = _AACNormalizedWavLease(
            temporary,
            output_path,
            maximum_bytes=maximum_wav_bytes,
            expected_bytes=output_wav_bytes,
            deadline=deadline,
        )
        temporary = None
        return {
            "wav": lease.stream(),
            "normalization_report": (serialized_report,),
        }
    finally:
        if temporary is not None:
            temporary.cleanup()


def _file_chunks(
    path: Path,
    *,
    maximum: int,
    deadline: float,
    expected_bytes: int,
) -> Iterator[bytes]:
    try:
        initial_size = path.stat().st_size
    except OSError as exc:
        raise FFmpegAdapterError("Le fichier média temporaire est inaccessible.") from exc
    if initial_size != expected_bytes or initial_size > maximum:
        raise FFmpegAdapterError("La taille du fichier temporaire ne correspond pas au PCM validé.")

    total = 0
    try:
        with path.open("rb") as source:
            while True:
                _remaining(deadline)
                chunk = source.read(_READ_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > maximum:
                    raise FFmpegAdapterError("Le fichier temporaire dépasse la limite d'octets.")
                yield chunk
    except OSError as exc:
        raise FFmpegAdapterError("Le fichier média temporaire ne peut pas être lu.") from exc
    if total != expected_bytes:
        raise FFmpegAdapterError("La lecture du fichier temporaire ne contient pas tous les bytes PCM validés.")


def _pcm16_wav_header(sample_rate: int, channels: int, data_bytes: int) -> bytes:
    if data_bytes <= 0 or data_bytes > _MAX_PCM_BYTES or data_bytes % (channels * 2):
        raise FFmpegAdapterError("La sortie PCM16 est vide, trop grande ou mal alignée.")
    block_align = channels * 2
    byte_rate = sample_rate * block_align
    return (
        b"RIFF"
        + struct.pack("<I", 36 + data_bytes)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, channels, sample_rate, byte_rate, block_align, 16)
        + b"data"
        + struct.pack("<I", data_bytes)
    )


def _extract_audio_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    stream_index, sample_rate, channels = _validate_extraction_parameters(parameters)
    ports = _exact_ports(inputs, {"video"})
    readers = ports["video"]
    if len(readers) != 1:
        raise FFmpegAdapterError("L'extraction exige exactement un MP4.")

    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-audio-extract-") as temp_dir:
            video_path = Path(temp_dir) / "input.mp4"
            video_bytes = _copy_video_input(readers[0], video_path, deadline)
            probe_arguments = [
                "-v", "error", "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-show_entries",
                "format=duration:stream=index,codec_type,width,height,duration,sample_rate,channels",
                "-show_format", "-show_streams", "-of", "json", str(video_path),
            ]
            raw_probe = b"".join(
                _stream_stdout(
                    ffprobe,
                    probe_arguments,
                    cwd=temp_dir,
                    deadline=deadline,
                    max_bytes=_MAX_METADATA_BYTES,
                )
            )
            selected_duration = _selected_audio_stream(raw_probe, stream_index)
            if selected_duration > _MAX_AUDIO_DURATION:
                raise FFmpegAdapterError("La piste audio dépasse 30 secondes; aucune coupe n'est autorisée.")

            pcm_limit = min(_MAX_PCM_BYTES, sample_rate * channels * 2 * 30)
            wav_limit = min(_MAX_PCM_WAV_BYTES, pcm_limit + 44)
            if video_bytes + pcm_limit > _AUDIO_EXTRACT_TEMP_BYTES:
                raise FFmpegAdapterError("Les fichiers temporaires dépassent le budget d'extraction.")
            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-i", str(video_path),
                "-map", f"0:{stream_index}", "-vn", "-sn", "-dn",
                "-ac", str(channels), "-ar", str(sample_rate), "-c:a", "pcm_s16le",
                "-threads", "1", "-f", "s16le", "pipe:1",
            ]
            pcm_path = Path(temp_dir) / "audio.pcm"
            pcm_bytes = 0
            try:
                with pcm_path.open("xb") as target:
                    for chunk in _stream_stdout(
                        ffmpeg,
                        arguments,
                        cwd=temp_dir,
                        deadline=deadline,
                        max_bytes=pcm_limit,
                    ):
                        _remaining(deadline)
                        pcm_bytes += len(chunk)
                        if pcm_bytes > pcm_limit:
                            raise FFmpegAdapterError("Le PCM décodé dépasse le plafond du profil J12.")
                        target.write(chunk)
            except OSError as exc:
                raise FFmpegAdapterError("Le PCM décodé ne peut pas être préparé temporairement.") from exc
            block_align = channels * 2
            if pcm_bytes <= 0 or pcm_bytes % block_align:
                raise FFmpegAdapterError("Le PCM décodé est vide ou ne contient pas des frames complètes.")
            frame_count = pcm_bytes // block_align
            if frame_count > sample_rate * 30:
                raise FFmpegAdapterError("La piste audio dépasse 30 secondes après rééchantillonnage.")
            if abs(Decimal(frame_count) - selected_duration * sample_rate) > 1:
                raise FFmpegAdapterError("La sortie PCM est incomplète ou dépasse la durée de la piste sélectionnée.")
            header = _pcm16_wav_header(sample_rate, channels, pcm_bytes)
            if len(header) + pcm_bytes > wav_limit or len(header) + pcm_bytes > _MAX_PCM_WAV_BYTES:
                raise FFmpegAdapterError("Le WAV PCM16 dépasse le plafond de sortie.")
            yield header
            yield from _file_chunks(
                pcm_path,
                maximum=pcm_limit,
                deadline=deadline,
                expected_bytes=pcm_bytes,
            )

    return {"wav": output()}


def _extract_aac_window_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    start_ms, duration_ms, sample_rate, channels = _validate_aac_window_parameters(parameters)
    ports = _exact_ports(inputs, {"audio"})
    readers = ports["audio"]
    if len(readers) != 1:
        raise FFmpegAdapterError("L'extraction AAC exige exactement un artefact audio ADTS.")

    start_frame = start_ms * sample_rate // 1000
    frame_count = duration_ms * sample_rate // 1000
    pcm_bytes_expected = frame_count * channels * 2
    if frame_count <= 0 or pcm_bytes_expected > _MAX_PCM_BYTES:
        raise FFmpegAdapterError("La fenêtre AAC dépasse le plafond du profil PCM16 J12.")
    wav_limit = min(_MAX_PCM_WAV_BYTES, pcm_bytes_expected + 44)

    # One deadline covers source staging, ffprobe (which may scan the complete
    # ADTS file), decoding, and final publication from the temporary PCM file.
    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-aac-window-") as temp_dir:
            source_path = Path(temp_dir) / "input.aac"
            source_bytes = _copy_bounded_reader(
                readers[0],
                source_path,
                maximum=_MAX_VIDEO_INPUT_BYTES,
                deadline=deadline,
                label="Le flux AAC source",
            )
            if source_bytes <= 0:
                raise FFmpegAdapterError("Le flux AAC source est vide.")
            if source_bytes + pcm_bytes_expected > _AUDIO_EXTRACT_TEMP_BYTES:
                raise FFmpegAdapterError("Les fichiers temporaires dépassent le budget d'extraction AAC.")

            probe_arguments = [
                "-v", "error", "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-show_entries",
                "format=format_name,duration:stream=index,codec_type,codec_name,duration,sample_rate,channels",
                "-show_format", "-show_streams", "-of", "json", str(source_path),
            ]
            raw_probe = b"".join(
                _stream_stdout(
                    ffprobe,
                    probe_arguments,
                    cwd=temp_dir,
                    deadline=deadline,
                    max_bytes=_MAX_METADATA_BYTES,
                )
            )
            _duration, _source_rate, _source_channels = _aac_adts_properties(
                raw_probe,
                start_ms=start_ms,
                duration_ms=duration_ms,
            )

            channel_layout = "mono" if channels == 1 else "stereo"
            audio_filter = (
                f"aresample={sample_rate},"
                f"aformat=sample_fmts=s16:sample_rates={sample_rate}:channel_layouts={channel_layout},"
                f"atrim=start_sample={start_frame}:end_sample={start_frame + frame_count},"
                "asetpts=N/SR/TB"
            )
            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-protocol_whitelist", "file,pipe", "-threads", "1", "-filter_threads", "1",
                "-i", str(source_path),
                "-map", "0:0", "-vn", "-sn", "-dn", "-af", audio_filter,
                "-ac", str(channels), "-ar", str(sample_rate), "-c:a", "pcm_s16le",
                "-threads", "1", "-f", "s16le", "pipe:1",
            ]
            pcm_path = Path(temp_dir) / "window.pcm"
            pcm_bytes = 0
            try:
                with pcm_path.open("xb") as target:
                    for chunk in _stream_stdout(
                        ffmpeg,
                        arguments,
                        cwd=temp_dir,
                        deadline=deadline,
                        max_bytes=pcm_bytes_expected,
                    ):
                        _remaining(deadline)
                        pcm_bytes += len(chunk)
                        if pcm_bytes > pcm_bytes_expected:
                            raise FFmpegAdapterError("Le PCM décodé dépasse le nombre exact de frames demandé.")
                        target.write(chunk)
            except OSError as exc:
                raise FFmpegAdapterError("Le PCM décodé ne peut pas être préparé temporairement.") from exc

            block_align = channels * 2
            if pcm_bytes != pcm_bytes_expected or pcm_bytes % block_align:
                raise FFmpegAdapterError(
                    "Le décodeur n'a pas produit exactement les frames PCM demandées; aucune sortie partielle n'est publiée."
                )
            actual_frames = pcm_bytes // block_align
            if actual_frames != frame_count:
                raise FFmpegAdapterError("Le nombre de frames PCM ne correspond pas à la fenêtre explicite.")
            header = _pcm16_wav_header(sample_rate, channels, pcm_bytes)
            if len(header) + pcm_bytes > wav_limit or len(header) + pcm_bytes > _MAX_PCM_WAV_BYTES:
                raise FFmpegAdapterError("Le WAV PCM16 dépasse le plafond de sortie J12.")
            yield header
            yield from _file_chunks(
                pcm_path,
                maximum=pcm_bytes_expected,
                deadline=deadline,
                expected_bytes=pcm_bytes,
            )

    return {"wav": output()}


def _webvtt_timestamp_milliseconds(value: str) -> int:
    match = _WEBVTT_TIMESTAMP.fullmatch(value)
    if match is None:
        raise FFmpegAdapterError("Un horodatage WebVTT ne respecte pas le profil strict.")
    hours, minutes, seconds, milliseconds = match.groups()
    return (((int(hours) * 60) + int(minutes)) * 60 + int(seconds)) * 1000 + int(milliseconds)


def _validate_webvtt(raw: bytes, video_duration: Decimal) -> int:
    """Validate the intentionally small plain-text WebVTT profile."""

    if not isinstance(raw, bytes) or len(raw) > _MAX_WEBVTT_BYTES:
        raise FFmpegAdapterError("Le document WebVTT dépasse la limite de 1 Mio.")
    try:
        document = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("Le document WebVTT doit être du texte UTF-8 valide.") from exc
    document = document.replace("\r\n", "\n")
    if "\r" in document or "\x00" in document:
        raise FFmpegAdapterError("Le document WebVTT contient un séparateur ou caractère interdit.")
    lines = document.split("\n")
    if len(lines) < 2 or lines[0] != "WEBVTT" or lines[1] != "":
        raise FFmpegAdapterError("Le document doit commencer par WEBVTT suivi d'une ligne vide.")

    cue_count = 0
    total_text_bytes = 0
    previous_start_ms = -1
    previous_end_ms = -1
    cursor = 2
    while cursor < len(lines):
        while cursor < len(lines) and lines[cursor] == "":
            cursor += 1
        if cursor >= len(lines):
            break
        cue_lines: list[str] = []
        while cursor < len(lines) and lines[cursor] != "":
            cue_lines.append(lines[cursor])
            cursor += 1
        if cue_lines[0] in {"NOTE", "STYLE", "REGION"} or cue_lines[0].startswith(("NOTE ", "STYLE ", "REGION ")):
            raise FFmpegAdapterError("Les blocs NOTE, STYLE et REGION ne sont pas pris en charge.")
        if len(cue_lines) < 2 or " --> " not in cue_lines[0]:
            raise FFmpegAdapterError("Chaque cue WebVTT doit avoir un horodatage strict et du texte brut.")
        timing = cue_lines[0].split(" --> ")
        if len(timing) != 2:
            raise FFmpegAdapterError("La ligne temporelle WebVTT est ambiguë.")
        start_ms = _webvtt_timestamp_milliseconds(timing[0])
        end_ms = _webvtt_timestamp_milliseconds(timing[1])
        if start_ms >= end_ms:
            raise FFmpegAdapterError("La fin de chaque cue doit être postérieure à son début.")
        if start_ms < previous_start_ms or start_ms < previous_end_ms:
            raise FFmpegAdapterError("Les cues doivent être ordonnés et non chevauchants.")
        if Decimal(end_ms) / Decimal(1000) > video_duration:
            raise FFmpegAdapterError("Un cue WebVTT dépasse la durée de la vidéo.")

        cue_text = "\n".join(cue_lines[1:])
        if not cue_text:
            raise FFmpegAdapterError("Un cue WebVTT ne peut pas avoir un texte vide.")
        if any(
            char in "<>"
            or (ord(char) < 32 and char != "\t")
            or 127 <= ord(char) <= 159
            or char == "\ufeff"
            for char in cue_text
        ):
            raise FFmpegAdapterError("Seul le texte brut UTF-8 est accepté; markup et contrôles sont refusés.")
        cue_size = len(cue_text.encode("utf-8"))
        if cue_size > _MAX_WEBVTT_CUE_TEXT_BYTES:
            raise FFmpegAdapterError("Le texte d'un cue WebVTT dépasse 16 Kio.")
        total_text_bytes += cue_size
        if total_text_bytes > _MAX_WEBVTT_BYTES:
            raise FFmpegAdapterError("Le texte WebVTT cumulé dépasse 1 Mio.")
        cue_count += 1
        if cue_count > _MAX_WEBVTT_CUES:
            raise FFmpegAdapterError("Le document WebVTT dépasse 4096 cues.")
        previous_start_ms = start_ms
        previous_end_ms = end_ms
    return cue_count


def _webvtt_last_cue_end_ms(raw: bytes) -> int:
    """Return the final cue end after `_validate_webvtt` has checked the file."""

    try:
        document = raw.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        raise FFmpegAdapterError("Le document WebVTT doit être du texte UTF-8 valide.") from exc
    lines = document.split("\n")
    cursor = 2
    last_end_ms: int | None = None
    while cursor < len(lines):
        while cursor < len(lines) and lines[cursor] == "":
            cursor += 1
        if cursor >= len(lines):
            break
        cue_lines: list[str] = []
        while cursor < len(lines) and lines[cursor] != "":
            cue_lines.append(lines[cursor])
            cursor += 1
        if not cue_lines or " --> " not in cue_lines[0]:
            raise FFmpegAdapterError("Le document WebVTT ne contient pas un cue final valide.")
        timing = cue_lines[0].split(" --> ")
        if len(timing) != 2:
            raise FFmpegAdapterError("La ligne temporelle WebVTT est ambiguë.")
        last_end_ms = _webvtt_timestamp_milliseconds(timing[1])
    if last_end_ms is None or last_end_ms <= 0:
        raise FFmpegAdapterError("Le rendu exige au moins un cue WebVTT de durée positive.")
    return last_end_ms


def _validate_burned_webvtt_cues(raw: bytes) -> None:
    """Reject ASS override syntax and cues invisible at all 24 fps frame PTS."""

    document = raw.decode("utf-8-sig").replace("\r\n", "\n")
    lines = document.split("\n")
    cursor = 2
    while cursor < len(lines):
        while cursor < len(lines) and lines[cursor] == "":
            cursor += 1
        if cursor >= len(lines):
            break
        # `_validate_webvtt` guarantees a strict timing line followed by plain
        # text, without cue identifiers or markup.
        timing = lines[cursor].split(" --> ")
        if len(timing) != 2:
            raise FFmpegAdapterError("Un cue destiné au rendu a une ligne temporelle ambiguë.")
        start_ms = _webvtt_timestamp_milliseconds(timing[0])
        end_ms = _webvtt_timestamp_milliseconds(timing[1])
        start_frame = (start_ms * _BURNED_VIDEO_FPS + 999) // 1000
        end_frame = (end_ms * _BURNED_VIDEO_FPS + 999) // 1000
        if start_frame >= end_frame:
            raise FFmpegAdapterError("Chaque cue doit couvrir au moins un instant d'image à 24 fps.")
        cursor += 1
        while cursor < len(lines) and lines[cursor] != "":
            if any(character in lines[cursor] for character in "{}\\"):
                raise FFmpegAdapterError(
                    "Les cues destinés au rendu refusent les accolades et antislashs pour éviter les directives ASS."
                )
            cursor += 1


def _temporary_tree_size(root: Path, deadline: float, maximum: int) -> int:
    """Bound aggregate regular-file staging, including any local font cache."""

    total = 0
    entry_count = 0
    pending = [root]
    try:
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for entry in entries:
                    _remaining(deadline)
                    entry_count += 1
                    if entry_count > 4096:
                        raise FFmpegAdapterError("Le stockage temporaire contient trop d'entrées.")
                    metadata = entry.stat(follow_symlinks=False)
                    if stat.S_ISDIR(metadata.st_mode):
                        pending.append(Path(entry.path))
                    elif stat.S_ISREG(metadata.st_mode):
                        total += metadata.st_size
                        if total > maximum:
                            raise FFmpegAdapterError("Le stockage temporaire dépasse 64 Mio.")
                    else:
                        raise FFmpegAdapterError("Le stockage temporaire contient un fichier spécial inattendu.")
    except FFmpegAdapterError:
        raise
    except OSError as exc:
        raise FFmpegAdapterError("Le stockage temporaire ne peut pas être vérifié de façon bornée.") from exc
    return total


def _validate_burned_webvtt_mp4(
    raw_probe: bytes,
    *,
    frame_count: int,
    last_cue_end_ms: int,
) -> None:
    parsed = _strict_ffprobe_json(raw_probe)
    format_value = parsed.get("format")
    streams = parsed.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams, list) or len(streams) != 2:
        raise FFmpegAdapterError("La sortie doit avoir exactement un flux vidéo et un flux mov_text.")
    format_duration = _parse_decimal(format_value.get("duration"))
    if format_duration is None or format_duration <= 0 or format_duration > Decimal("30"):
        raise FFmpegAdapterError("La sortie MP4 doit durer au plus 30 secondes.")
    video_streams = [stream for stream in streams if isinstance(stream, Mapping) and stream.get("codec_type") == "video"]
    subtitle_streams = [stream for stream in streams if isinstance(stream, Mapping) and stream.get("codec_type") == "subtitle"]
    if len(video_streams) != 1 or len(subtitle_streams) != 1:
        raise FFmpegAdapterError("La sortie doit être silencieuse et contenir une seule piste mov_text.")

    video = video_streams[0]
    subtitle = subtitle_streams[0]
    if (
        video.get("index") != 0
        or isinstance(video.get("index"), bool)
        or subtitle.get("index") != 1
        or isinstance(subtitle.get("index"), bool)
        or video.get("codec_name") != "mpeg4"
        or video.get("width") != _BURNED_VIDEO_WIDTH
        or video.get("height") != _BURNED_VIDEO_HEIGHT
        or video.get("pix_fmt") != "yuv420p"
        or video.get("avg_frame_rate") != "24/1"
        or video.get("r_frame_rate") != "24/1"
        or subtitle.get("codec_name") != "mov_text"
    ):
        raise FFmpegAdapterError("La sortie MP4 ne correspond pas au profil vidéo mpeg4/mov_text 640×360 à 24 fps.")

    video_duration = _parse_decimal(video.get("duration"))
    expected_duration = Decimal(frame_count) / Decimal(_BURNED_VIDEO_FPS)
    cue_duration = Decimal(last_cue_end_ms) / Decimal(1000)
    if (
        video_duration is None
        or video_duration <= 0
        or video_duration > Decimal("30")
        or abs(video_duration - expected_duration) > Decimal("0.001")
        or abs(format_duration - expected_duration) > Decimal("0.001")
        or video_duration < cue_duration
        or format_duration < cue_duration
    ):
        raise FFmpegAdapterError("La sortie MP4 est incomplète ou ne couvre pas le dernier cue.")
    frames = video.get("nb_frames")
    if isinstance(frames, str) and frames.isdigit() and int(frames) != frame_count:
        raise FFmpegAdapterError("Le nombre de frames MP4 ne correspond pas à la durée calculée.")


def _probe_webvtt_video(raw: bytes) -> tuple[Decimal, list[Mapping[str, Any]]]:
    value = _strict_ffprobe_json(raw)
    format_value = value.get("format")
    streams = value.get("streams")
    if not isinstance(format_value, Mapping) or not isinstance(streams, list):
        raise FFmpegAdapterError("ffprobe n'a pas décrit le conteneur et ses flux vidéo.")
    if not 1 <= len(streams) <= _MAX_STREAMS:
        raise FFmpegAdapterError("Le MP4 doit contenir entre 1 et 8 flux.")
    duration = _parse_decimal(format_value.get("duration"))
    if duration is None or duration <= 0 or duration > _MAX_VIDEO_DURATION:
        raise FFmpegAdapterError("La durée MP4 doit être finie, positive et ne pas dépasser 300 secondes.")
    format_name = _bounded_text(format_value.get("format_name"), 128)
    if format_name is None or "mp4" not in set(format_name.split(",")):
        raise FFmpegAdapterError("ffprobe n'a pas reconnu un conteneur MP4 pris en charge.")
    tags = format_value.get("tags")
    if not isinstance(tags, Mapping):
        raise FFmpegAdapterError("ffprobe n'a pas fourni la marque principale du conteneur MP4.")
    major_brand = _bounded_text(tags.get("major_brand"), 4)
    compatible_value = tags.get("compatible_brands", "")
    compatible_brands = _bounded_text(compatible_value, 128) if compatible_value else ""
    if major_brand is None or len(major_brand) != 4 or major_brand == "qt  ":
        raise FFmpegAdapterError("Le conteneur QuickTime MOV ou une marque MP4 non reconnue est refusé.")
    if compatible_brands:
        if "," in compatible_brands:
            brand_values = {brand for brand in compatible_brands.split(",") if len(brand) == 4}
        else:
            brand_values = {
                compatible_brands[offset:offset + 4]
                for offset in range(0, len(compatible_brands) - 3, 4)
            }
    else:
        brand_values = set()
    if major_brand not in _ISO_MP4_BRANDS and not (brand_values & _ISO_MP4_BRANDS):
        raise FFmpegAdapterError("La marque du conteneur n'appartient pas au profil ISO MP4 accepté.")

    indices: set[int] = set()
    video_count = 0
    video_duration: Decimal | None = None
    for item in streams:
        if not isinstance(item, Mapping):
            raise FFmpegAdapterError("ffprobe a retourné un flux vidéo invalide.")
        index = item.get("index")
        codec_type = _bounded_text(item.get("codec_type"), 32)
        codec_name = _bounded_text(item.get("codec_name"), 64)
        if (
            not isinstance(index, int) or isinstance(index, bool)
            or index < 0 or index in indices
            or codec_type is None or codec_name is None
        ):
            raise FFmpegAdapterError("ffprobe a retourné un index ou codec invalide.")
        indices.add(index)
        if index >= _MAX_STREAMS:
            raise FFmpegAdapterError("L'index de flux est hors du profil borné.")
        stream_duration_value = item.get("duration")
        if stream_duration_value is not None and stream_duration_value != "N/A":
            stream_duration = _parse_decimal(stream_duration_value)
            if stream_duration is None or stream_duration > _MAX_VIDEO_DURATION:
                raise FFmpegAdapterError("La durée d'un flux MP4 est invalide ou dépasse 300 secondes.")
        if codec_type == "video":
            video_count += 1
            width, height = item.get("width"), item.get("height")
            if (
                not isinstance(width, int) or isinstance(width, bool)
                or not isinstance(height, int) or isinstance(height, bool)
                or not 1 <= width <= _MAX_WIDTH
                or not 1 <= height <= _MAX_HEIGHT
            ):
                raise FFmpegAdapterError("Les dimensions vidéo dépassent le profil maximal 1920×1080.")
            video_duration = _parse_decimal(item.get("duration"))
            if video_duration is None or video_duration <= 0 or video_duration > _MAX_VIDEO_DURATION:
                raise FFmpegAdapterError(
                    "La durée du flux vidéo doit être présente, finie, positive et ne pas dépasser 300 secondes."
                )
    if video_count != 1:
        raise FFmpegAdapterError("Le profil MP4 exige exactement un flux vidéo.")
    if video_duration is None:
        raise FFmpegAdapterError("ffprobe n'a pas fourni la durée du flux vidéo unique.")
    return min(duration, video_duration), streams


def _probe_mp4_file(ffprobe: str, video_path: Path, temp_dir: str, deadline: float) -> bytes:
    arguments = [
        "-v", "error", "-protocol_whitelist", "file,pipe", "-threads", "1",
        "-show_entries",
        "format=format_name,duration:format_tags=major_brand,compatible_brands:stream=index,codec_type,codec_name,width,height,duration,avg_frame_rate,r_frame_rate,nb_frames,pix_fmt",
        "-show_format", "-show_streams", "-of", "json", str(video_path),
    ]
    return b"".join(
        _stream_stdout(
            ffprobe,
            arguments,
            cwd=temp_dir,
            deadline=deadline,
            max_bytes=_MAX_METADATA_BYTES,
        )
    )


def _validate_subtitle_stream_index(parameters: Mapping[str, Any]) -> int:
    if not isinstance(parameters, Mapping) or set(parameters) != {"subtitle_stream_index"}:
        raise FFmpegAdapterError("L'extraction exige uniquement subtitle_stream_index explicite.")
    stream_index = parameters["subtitle_stream_index"]
    if (
        not isinstance(stream_index, int) or isinstance(stream_index, bool)
        or not 0 <= stream_index < _MAX_STREAMS
    ):
        raise FFmpegAdapterError("L'index global du flux de sous-titres doit être compris entre 0 et 7.")
    return stream_index


def _read_staged_webvtt(path: Path, expected_bytes: int, deadline: float) -> bytes:
    if expected_bytes > _MAX_WEBVTT_BYTES:
        raise FFmpegAdapterError("Le document WebVTT dépasse la limite de 1 Mio.")
    parts: list[bytes] = []
    total = 0
    try:
        with path.open("rb") as source:
            while True:
                _remaining(deadline)
                chunk = source.read(min(_READ_CHUNK, _MAX_WEBVTT_BYTES + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > _MAX_WEBVTT_BYTES:
                    raise FFmpegAdapterError("Le document WebVTT dépasse la limite de 1 Mio.")
                parts.append(chunk)
    except OSError as exc:
        raise FFmpegAdapterError("Le document WebVTT temporaire est inaccessible.") from exc
    if total != expected_bytes:
        raise FFmpegAdapterError("La copie du document WebVTT temporaire est incohérente.")
    return b"".join(parts)


def _mux_webvtt_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _require_no_parameters(parameters)
    ports = _exact_ports(inputs, {"video", "captions"})
    video_readers = ports["video"]
    caption_readers = ports["captions"]
    if len(video_readers) != 1 or len(caption_readers) != 1:
        raise FFmpegAdapterError("Le mux exige exactement un MP4 et un document WebVTT.")

    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-webvtt-mux-") as temp_dir:
            video_path = Path(temp_dir) / "input.mp4"
            video_bytes = _copy_video_input(video_readers[0], video_path, deadline)
            vtt_path = Path(temp_dir) / "captions.vtt"
            vtt_bytes = _copy_bounded_reader(
                caption_readers[0],
                vtt_path,
                maximum=_MAX_WEBVTT_BYTES,
                deadline=deadline,
                label="Le document WebVTT",
            )
            if video_bytes + vtt_bytes > _WEBVTT_MUX_TEMP_BYTES:
                raise FFmpegAdapterError("Les entrées dépassent le budget temporaire du mux de sous-titres.")
            raw_vtt = _read_staged_webvtt(vtt_path, vtt_bytes, deadline)
            raw_probe = _probe_mp4_file(ffprobe, video_path, temp_dir, deadline)
            duration, streams = _probe_webvtt_video(raw_probe)
            source_audio_count = sum(item.get("codec_type") == "audio" for item in streams)
            if source_audio_count + 2 > _MAX_WEBVTT_OUTPUT_STREAMS:
                raise FFmpegAdapterError("La sortie dépasserait la limite de 9 flux audio/vidéo/sous-titres.")
            _validate_webvtt(raw_vtt, duration)

            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-i", str(video_path),
                "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-f", "webvtt", "-i", str(vtt_path),
                "-map", "0:v:0", "-map", "0:a?", "-map", "1:s:0",
                "-c:v", "copy", "-c:a", "copy", "-c:s", "mov_text",
                "-map_metadata", "-1", "-map_chapters", "-1",
                "-threads", "1",
                "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1",
            ]
            chunks = _stream_stdout(
                ffmpeg,
                arguments,
                cwd=temp_dir,
                deadline=deadline,
                max_bytes=_MAX_VIDEO_OUTPUT_BYTES,
            )
            yield from _validate_mp4_stream(chunks)

    return {"video": output()}


def _extract_webvtt_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    stream_index = _validate_subtitle_stream_index(parameters)
    ports = _exact_ports(inputs, {"video"})
    video_readers = ports["video"]
    if len(video_readers) != 1:
        raise FFmpegAdapterError("L'extraction exige exactement un MP4.")

    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    ffprobe = _resolve_binary("ffprobe")
    ffmpeg = _resolve_binary("ffmpeg")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-webvtt-extract-") as temp_dir:
            video_path = Path(temp_dir) / "input.mp4"
            _copy_video_input(video_readers[0], video_path, deadline)
            raw_probe = _probe_mp4_file(ffprobe, video_path, temp_dir, deadline)
            duration, streams = _probe_webvtt_video(raw_probe)
            selected = next(
                (
                    item for item in streams
                    if item.get("index") == stream_index
                ),
                None,
            )
            if selected is None or selected.get("codec_type") != "subtitle":
                raise FFmpegAdapterError("L'index global explicite ne désigne pas un flux de sous-titres.")
            if selected.get("codec_name") != "mov_text":
                raise FFmpegAdapterError("Seul le codec textuel mov_text est pris en charge; les flux bitmap sont refusés.")

            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-protocol_whitelist", "file,pipe", "-threads", "1",
                "-i", str(video_path),
                "-map", f"0:{stream_index}", "-vn", "-an", "-dn",
                "-c:s", "webvtt", "-threads", "1", "-f", "webvtt", "pipe:1",
            ]
            raw_vtt = b"".join(
                _stream_stdout(
                    ffmpeg,
                    arguments,
                    cwd=temp_dir,
                    deadline=deadline,
                    max_bytes=_MAX_WEBVTT_BYTES,
                )
            )
            _validate_webvtt(raw_vtt, duration)
            yield raw_vtt

    return {"captions": output()}


def _burn_webvtt_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _require_no_parameters(parameters)
    ports = _exact_ports(inputs, {"captions"})
    readers = ports["captions"]
    if len(readers) != 1:
        raise FFmpegAdapterError("Le rendu exige exactement un document WebVTT.")

    deadline = time.monotonic() + _OPERATION_TIMEOUT_SECONDS
    # Resolve prerequisites at invocation, but do not probe or launch tools at
    # manifest discovery/planning time.
    ffmpeg = _resolve_binary("ffmpeg")
    ffprobe = _resolve_binary("ffprobe")

    def output() -> Iterator[bytes]:
        with tempfile.TemporaryDirectory(prefix="owow-ffmpeg-webvtt-render-") as temp_dir:
            directory = Path(temp_dir)
            vtt_path = directory / "captions.vtt"
            output_path = directory / "burned.mp4"
            vtt_size = _copy_bounded_reader(
                readers[0],
                vtt_path,
                maximum=_MAX_WEBVTT_BYTES,
                deadline=deadline,
                label="Le document WebVTT",
            )
            raw_vtt = _read_staged_webvtt(vtt_path, vtt_size, deadline)
            cue_count = _validate_webvtt(raw_vtt, Decimal("30"))
            if cue_count == 0:
                raise FFmpegAdapterError("Le rendu vidéo exige au moins un cue WebVTT.")
            _validate_burned_webvtt_cues(raw_vtt)
            last_cue_end_ms = _webvtt_last_cue_end_ms(raw_vtt)
            frame_count = (
                last_cue_end_ms * _BURNED_VIDEO_FPS + 999
            ) // 1000
            if not 1 <= frame_count <= _MAX_BURNED_VIDEO_FRAMES:
                raise FFmpegAdapterError("La durée WebVTT arrondie dépasse 30 secondes.")
            _temporary_tree_size(directory, deadline, _BURNED_WEBVTT_TEMP_BYTES)
            _preflight_burned_webvtt_capabilities(ffmpeg, temp_dir, deadline)
            _temporary_tree_size(directory, deadline, _BURNED_WEBVTT_TEMP_BYTES)

            arguments = [
                "-nostdin", "-hide_banner", "-loglevel", "error",
                "-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1",
                "-f", "lavfi", "-i",
                f"color=c=black:s={_BURNED_VIDEO_WIDTH}x{_BURNED_VIDEO_HEIGHT}:r={_BURNED_VIDEO_FPS}:d=30",
                "-protocol_whitelist", "file,pipe", "-f", "webvtt", "-i", "captions.vtt",
                "-map", "0:v:0", "-map", "1:s:0",
                "-vf", "subtitles=filename=captions.vtt:charenc=UTF-8",
                "-frames:v", str(frame_count), "-r", str(_BURNED_VIDEO_FPS),
                "-an", "-c:v", "mpeg4", "-q:v", "5", "-pix_fmt", "yuv420p",
                "-c:s", "mov_text", "-map_metadata", "-1", "-map_chapters", "-1",
                "-threads", "1",
                "-movflags", "frag_keyframe+empty_moov+default_base_moof",
                "-f", "mp4", "pipe:1",
            ]
            process_chunks = _stream_stdout(
                ffmpeg,
                arguments,
                cwd=temp_dir,
                deadline=deadline,
                max_bytes=_MAX_BURNED_WEBVTT_OUTPUT_BYTES,
            )
            validated_chunks = _validate_mp4_stream(process_chunks)
            output_size = 0
            try:
                with output_path.open("xb", buffering=0) as target:
                    for chunk in validated_chunks:
                        _remaining(deadline)
                        output_size += len(chunk)
                        if output_size > _MAX_BURNED_WEBVTT_OUTPUT_BYTES:
                            raise FFmpegAdapterError("La vidéo sous-titrée dépasse 63 Mio.")
                        if vtt_size + output_size > _BURNED_WEBVTT_TEMP_BYTES:
                            raise FFmpegAdapterError("Le WebVTT et le MP4 dépassent le budget temporaire de 64 Mio.")
                        written = target.write(chunk)
                        if written != len(chunk):
                            raise FFmpegAdapterError("Le MP4 temporaire n'a pas été écrit intégralement.")
                        _temporary_tree_size(directory, deadline, _BURNED_WEBVTT_TEMP_BYTES)
                    target.flush()
            except OSError as exc:
                raise FFmpegAdapterError("La vidéo sous-titrée ne peut pas être staged de façon bornée.") from exc
            finally:
                close_validated = getattr(validated_chunks, "close", None)
                if callable(close_validated):
                    close_validated()
                close_process = getattr(process_chunks, "close", None)
                if callable(close_process):
                    close_process()

            try:
                staged_size = output_path.stat().st_size
            except OSError as exc:
                raise FFmpegAdapterError("Le MP4 temporaire est inaccessible après génération.") from exc
            if output_size <= 0 or staged_size != output_size:
                raise FFmpegAdapterError("Le MP4 temporaire est vide ou tronqué.")
            _temporary_tree_size(directory, deadline, _BURNED_WEBVTT_TEMP_BYTES)
            raw_probe = _probe_mp4_file(ffprobe, output_path, temp_dir, deadline)
            _probe_webvtt_video(raw_probe)
            _validate_burned_webvtt_mp4(
                raw_probe,
                frame_count=frame_count,
                last_cue_end_ms=last_cue_end_ms,
            )
            _temporary_tree_size(directory, deadline, _BURNED_WEBVTT_TEMP_BYTES)
            yield from _file_chunks(
                output_path,
                maximum=_MAX_BURNED_WEBVTT_OUTPUT_BYTES,
                deadline=deadline,
                expected_bytes=output_size,
            )

    return {"video": output()}
