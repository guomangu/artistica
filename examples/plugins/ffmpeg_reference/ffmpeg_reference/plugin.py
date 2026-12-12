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
OP_MUX_AUDIO = "video.synthesize.png-sequence-wav-to-mp4"
OP_EXTRACT_AUDIO = "audio.analyze.mp4-stream-to-pcm16-wav"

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
        OP_MUX_AUDIO: _mux_audio_handler,
        OP_EXTRACT_AUDIO: _extract_audio_handler,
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
