"""Bounded, opt-in FFmpeg adapter using only preinstalled system binaries.

This module deliberately performs no explicit binary lookup, subprocess launch,
network access, or artifact I/O at import time. Runtime work starts only when a
registered handler is invoked after the OWOW plugin activation consent gate.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import stat
import subprocess
import tempfile
import threading
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from owow.adapters.base import (
    AdapterHandler,
    AdapterInput,
    ExecutionContext,
)


OP_SYNTHESIZE = "video.synthesize.png-sequence-to-mp4"
OP_ANALYZE = "video.analyze.metadata-and-frame"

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

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_MP4_BRANDS = {b"ftyp"}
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
            stderr=subprocess.DEVNULL,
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


def _check_png_header(header: bytes) -> tuple[int, int]:
    if len(header) < 24 or header[:8] != _PNG_SIGNATURE:
        raise FFmpegAdapterError("Une image d'entrée n'est pas un PNG reconnu.")
    if int.from_bytes(header[8:12], "big") != 13 or header[12:16] != b"IHDR":
        raise FFmpegAdapterError("L'image PNG ne possède pas un en-tête IHDR simple valide.")
    width = int.from_bytes(header[16:20], "big")
    height = int.from_bytes(header[20:24], "big")
    if width < 1 or height < 1 or width > _MAX_WIDTH or height > _MAX_HEIGHT:
        raise FFmpegAdapterError("Les dimensions PNG dépassent le profil maximal 1920×1080.")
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


def _copy_video_input(reader: AdapterInput, path: Path, deadline: float) -> int:
    header = _read_exact(reader, 12)
    if header[4:8] not in _MP4_BRANDS:
        raise FFmpegAdapterError("L'entrée n'a pas une signature de conteneur MP4 reconnue.")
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
