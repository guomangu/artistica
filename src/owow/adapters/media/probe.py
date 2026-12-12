"""Bounded structural probes for selected image, audio, and 3D containers.

Only signatures, fixed headers, and small bounded metadata prefixes are read.
No decoder, renderer, codec, network client, or optional package is imported.
"""

from __future__ import annotations

import json
import os
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO, Mapping

DEFAULT_MAX_SCAN_BYTES = 1_048_576
MAX_ALLOWED_SCAN_BYTES = 8_388_608
_MAX_JPEG_MARKERS = 128
_MAX_CONTAINER_CHUNKS = 64
_STL_ASCII_SAMPLE_BYTES = 65_536
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_GLTF_BINARY_MAGIC = b"glTF"


@dataclass(frozen=True, slots=True)
class MediaProbeResult:
    """Metadata observed without decoding the media payload."""

    format: str
    media_type: str
    kind: str
    recognized: bool
    confidence: str
    file_size_bytes: int | None
    bytes_read: int
    metadata: Mapping[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    probe_only: bool = True

    @property
    def opaque(self) -> bool:
        return not self.recognized

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "media_type": self.media_type,
            "kind": self.kind,
            "recognized": self.recognized,
            "opaque": self.opaque,
            "confidence": self.confidence,
            "file_size_bytes": self.file_size_bytes,
            "bytes_read": self.bytes_read,
            "metadata": dict(self.metadata),
            "warnings": list(self.warnings),
            "probe_only": self.probe_only,
        }


class _BoundedReader:
    """Seekable reader enforcing both a total read budget and an offset cap."""

    def __init__(self, stream: BinaryIO, *, file_size: int | None, budget: int) -> None:
        self.stream = stream
        self.file_size = file_size
        self.budget = budget
        self.bytes_read = 0
        self.truncated = False
        self.offset_limit = min(file_size, budget) if file_size is not None else budget

    def read_at(self, offset: int, size: int) -> bytes:
        if offset < 0 or size < 0:
            return b""
        remaining_budget = self.budget - self.bytes_read
        remaining_offset = self.offset_limit - offset
        allowed = min(size, remaining_budget, max(0, remaining_offset))
        if allowed < size:
            self.truncated = True
        if allowed <= 0:
            return b""
        self.stream.seek(offset)
        data = self.stream.read(allowed)
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("Le flux doit être ouvert en mode binaire.")
        result = bytes(data[:allowed])
        self.bytes_read += len(result)
        if len(result) < allowed:
            self.truncated = True
        return result


def probe_media(
    source: str | os.PathLike[str] | BinaryIO,
    *,
    max_scan_bytes: int = DEFAULT_MAX_SCAN_BYTES,
) -> MediaProbeResult:
    """Inspect a path or seekable binary stream without using its filename.

    ``max_scan_bytes`` caps total bytes read and the highest inspected offset.
    The stream position is restored before returning. File extensions are never
    consulted, so an unknown or mismatched format remains opaque.
    """

    if not isinstance(max_scan_bytes, int) or isinstance(max_scan_bytes, bool):
        raise TypeError("max_scan_bytes doit être un entier.")
    if max_scan_bytes < 32 or max_scan_bytes > MAX_ALLOWED_SCAN_BYTES:
        raise ValueError(
            f"max_scan_bytes doit être compris entre 32 et {MAX_ALLOWED_SCAN_BYTES}."
        )

    if isinstance(source, (str, os.PathLike)):
        path = Path(source)
        size = path.stat().st_size
        with path.open("rb") as stream:
            return _probe_stream(stream, file_size=size, budget=max_scan_bytes)

    try:
        original_position = source.tell()
        source.seek(0, os.SEEK_END)
        size = source.tell()
        source.seek(original_position, os.SEEK_SET)
    except (AttributeError, OSError, ValueError) as exc:
        raise ValueError("Le flux du sondage doit être binaire et seekable.") from exc

    try:
        return _probe_stream(source, file_size=size, budget=max_scan_bytes)
    finally:
        source.seek(original_position, os.SEEK_SET)


def _probe_stream(stream: BinaryIO, *, file_size: int | None, budget: int) -> MediaProbeResult:
    reader = _BoundedReader(stream, file_size=file_size, budget=budget)
    header = reader.read_at(0, 12)

    if header.startswith(_PNG_SIGNATURE):
        return _probe_png(reader)
    if header.startswith(b"\xff\xd8"):
        return _probe_jpeg(reader)
    if len(header) >= 12 and header[:4] in (b"RIFF", b"RIFX") and header[8:12] == b"WAVE":
        return _probe_wav(reader, big_endian=header[:4] == b"RIFX")
    if header.startswith(_GLTF_BINARY_MAGIC):
        return _probe_glb(reader)
    json_prefix = header.lstrip()
    if json_prefix.startswith(b"{") or json_prefix.startswith(b"\xef\xbb\xbf{"):
        gltf = _probe_gltf_json(reader, prefix=header)
        if gltf is not None:
            return gltf
    stl = _probe_stl(reader)
    if stl is not None:
        return stl
    return _result(
        reader,
        format="unknown",
        media_type="application/octet-stream",
        kind="unknown",
        recognized=False,
        confidence="none",
        warnings=("format non reconnu par signature ou structure; conservé opaque",),
    )


def _result(
    reader: _BoundedReader,
    *,
    format: str,
    media_type: str,
    kind: str,
    recognized: bool,
    confidence: str,
    metadata: Mapping[str, Any] | None = None,
    warnings: tuple[str, ...] = (),
) -> MediaProbeResult:
    reported_warnings = list(warnings)
    if reader.truncated and "sondage borné avant la fin des données" not in reported_warnings:
        reported_warnings.append("sondage borné avant la fin des données")
    return MediaProbeResult(
        format=format,
        media_type=media_type,
        kind=kind,
        recognized=recognized,
        confidence=confidence,
        file_size_bytes=reader.file_size,
        bytes_read=reader.bytes_read,
        metadata=dict(metadata or {}),
        warnings=tuple(reported_warnings),
    )


def _probe_png(reader: _BoundedReader) -> MediaProbeResult:
    warnings: list[str] = []
    ihdr = reader.read_at(8, 8)
    if len(ihdr) != 8:
        warnings.append("en-tête IHDR incomplet")
        return _result(reader, format="png", media_type="image/png", kind="image.raster", recognized=True, confidence="signature", warnings=tuple(warnings))
    chunk_length, chunk_type = struct.unpack(">I4s", ihdr)
    if chunk_type != b"IHDR" or chunk_length != 13:
        warnings.append("structure IHDR absente ou invalide")
        return _result(reader, format="png", media_type="image/png", kind="image.raster", recognized=True, confidence="signature", warnings=tuple(warnings))
    payload = reader.read_at(16, 13)
    if len(payload) != 13:
        warnings.append("données IHDR incomplètes")
        return _result(reader, format="png", media_type="image/png", kind="image.raster", recognized=True, confidence="signature", warnings=tuple(warnings))
    width, height, bit_depth, color_type, compression, filtering, interlace = struct.unpack(
        ">IIBBBBB", payload
    )
    if width == 0 or height == 0:
        warnings.append("dimensions PNG nulles")
    if compression != 0 or filtering != 0 or interlace not in (0, 1):
        warnings.append("valeurs IHDR hors des valeurs structurelles connues")
    chunk_names: list[str] = ["IHDR"]
    animated = False
    offset = 33
    chunk_limit = min(reader.offset_limit, 1_048_576)
    for _ in range(_MAX_CONTAINER_CHUNKS - 1):
        if offset + 8 > chunk_limit:
            break
        raw = reader.read_at(offset, 8)
        if len(raw) != 8:
            break
        length, name = struct.unpack(">I4s", raw)
        try:
            label = name.decode("ascii")
        except UnicodeDecodeError:
            warnings.append("nom de chunk PNG non ASCII")
            break
        chunk_names.append(label)
        if name == b"acTL":
            animated = True
        if name == b"IEND":
            break
        next_offset = offset + 12 + length
        if next_offset <= offset or next_offset > chunk_limit:
            break
        offset = next_offset
    metadata = {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "interlace": interlace,
        "chunks_observed": chunk_names,
        "animated_flag_observed": animated,
        "pixel_data_decoded": False,
    }
    return _result(
        reader,
        format="png",
        media_type="image/png",
        kind="image.raster",
        recognized=True,
        confidence="structure",
        metadata=metadata,
        warnings=tuple(warnings),
    )


def _probe_jpeg(reader: _BoundedReader) -> MediaProbeResult:
    offset = 2
    sof_markers = set(range(0xC0, 0xC4)) | set(range(0xC5, 0xC8)) | set(range(0xC9, 0xCC)) | set(range(0xCD, 0xD0))
    metadata: dict[str, Any] = {"dimensions_found": False, "pixels_decoded": False}
    warnings: list[str] = []
    markers_seen = 0
    scan_limit = min(reader.offset_limit, 1_048_576)

    while offset < scan_limit and markers_seen < _MAX_JPEG_MARKERS:
        prefix = reader.read_at(offset, 1)
        if prefix != b"\xff":
            warnings.append("marqueur JPEG inattendu avant SOS")
            break
        while prefix == b"\xff" and offset + 1 < scan_limit:
            marker_byte = reader.read_at(offset + 1, 1)
            if not marker_byte:
                break
            if marker_byte != b"\xff":
                break
            offset += 1
        marker_data = reader.read_at(offset + 1, 1)
        if len(marker_data) != 1:
            warnings.append("marqueur JPEG incomplet")
            break
        marker = marker_data[0]
        markers_seen += 1
        offset += 2
        if marker in (0xD9, 0xDA):
            if marker == 0xDA:
                metadata["scan_header_reached"] = True
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        length_data = reader.read_at(offset, 2)
        if len(length_data) != 2:
            warnings.append("longueur de segment JPEG absente")
            break
        segment_length = struct.unpack(">H", length_data)[0]
        if segment_length < 2:
            warnings.append("longueur de segment JPEG invalide")
            break
        payload_offset = offset + 2
        payload_length = segment_length - 2
        if marker in sof_markers and payload_length >= 6:
            frame = reader.read_at(payload_offset, 6)
            if len(frame) == 6:
                precision, height, width, components = struct.unpack(">BHHB", frame)
                metadata.update(
                    {
                        "width": width,
                        "height": height,
                        "sample_precision_bits": precision,
                        "components": components,
                        "dimensions_found": True,
                        "sof_marker": f"0x{marker:02x}",
                    }
                )
                break
        next_offset = payload_offset + payload_length
        if next_offset <= offset or next_offset > scan_limit:
            break
        offset = next_offset

    if not metadata["dimensions_found"]:
        warnings.append("dimensions JPEG non trouvées dans les marqueurs bornés avant SOS")
    return _result(
        reader,
        format="jpeg",
        media_type="image/jpeg",
        kind="image.raster",
        recognized=True,
        confidence="structure" if metadata["dimensions_found"] else "signature",
        metadata=metadata,
        warnings=tuple(warnings),
    )


def _probe_wav(reader: _BoundedReader, *, big_endian: bool) -> MediaProbeResult:
    endian = ">" if big_endian else "<"
    header = reader.read_at(0, 12)
    if len(header) != 12:
        return _result(reader, format="wav", media_type="audio/wav", kind="audio.recording", recognized=True, confidence="signature", warnings=("en-tête RIFF/WAVE incomplet",))
    riff_length = struct.unpack(endian + "I", header[4:8])[0]
    declared_end = 8 + riff_length
    file_end = min(declared_end, reader.file_size) if reader.file_size is not None else declared_end
    scan_end = min(file_end, reader.offset_limit, 1_048_576)
    offset = 12
    metadata: dict[str, Any] = {"container": "RIFX" if big_endian else "RIFF", "riff_declared_bytes": riff_length, "sample_data_decoded": False}
    warnings: list[str] = []
    chunks: list[str] = []

    for _ in range(_MAX_CONTAINER_CHUNKS):
        if offset + 8 > scan_end:
            break
        chunk_header = reader.read_at(offset, 8)
        if len(chunk_header) != 8:
            warnings.append("en-tête de chunk WAV incomplet")
            break
        chunk_id, chunk_length = struct.unpack(endian + "4sI", chunk_header)
        try:
            chunk_name = chunk_id.decode("ascii")
        except UnicodeDecodeError:
            warnings.append("identifiant de chunk WAV non ASCII")
            break
        chunks.append(chunk_name)
        payload_offset = offset + 8
        if chunk_id == b"fmt ":
            fmt = reader.read_at(payload_offset, min(chunk_length, 40))
            if len(fmt) < 16:
                warnings.append("chunk fmt WAV trop court")
            else:
                audio_format, channels, sample_rate, byte_rate, block_align, bits = struct.unpack(
                    endian + "HHIIHH", fmt[:16]
                )
                metadata.update(
                    {
                        "audio_format_code": audio_format,
                        "channels": channels,
                        "sample_rate_hz": sample_rate,
                        "byte_rate": byte_rate,
                        "block_align": block_align,
                        "bits_per_sample": bits,
                    }
                )
                if audio_format == 0xFFFE:
                    metadata["format_extension"] = "WAVE_FORMAT_EXTENSIBLE"
        elif chunk_id == b"data":
            metadata["data_bytes_declared"] = chunk_length
        next_offset = payload_offset + chunk_length + (chunk_length & 1)
        if next_offset <= offset or next_offset > scan_end:
            break
        offset = next_offset

    metadata["chunks_observed"] = chunks
    if "audio_format_code" not in metadata:
        warnings.append("chunk fmt absent dans la zone sondée")
    if "data_bytes_declared" not in metadata:
        warnings.append("chunk data absent dans la zone sondée")
    return _result(
        reader,
        format="wav",
        media_type="audio/wav",
        kind="audio.recording",
        recognized=True,
        confidence="structure" if "audio_format_code" in metadata else "signature",
        metadata=metadata,
        warnings=tuple(warnings),
    )


def _probe_glb(reader: _BoundedReader) -> MediaProbeResult:
    header = reader.read_at(0, 12)
    metadata: dict[str, Any] = {"geometry_decoded": False, "buffers_loaded": False}
    warnings: list[str] = []
    if len(header) != 12:
        return _result(reader, format="glb", media_type="model/gltf-binary", kind="scene.3d", recognized=True, confidence="signature", warnings=("en-tête GLB incomplet",))
    _, version, total_length = struct.unpack("<4sII", header)
    metadata.update({"glb_version": version, "declared_length_bytes": total_length})
    if version != 2:
        warnings.append("version GLB différente de 2; aucun parsing de contenu effectué")
    if reader.file_size is not None and total_length != reader.file_size:
        warnings.append("longueur GLB déclarée différente de la taille du fichier")
    declared_end = min(total_length, reader.file_size) if reader.file_size is not None else total_length
    scan_end = min(declared_end, reader.offset_limit, 1_048_576)
    offset = 12
    chunk_summaries: list[dict[str, Any]] = []
    json_metadata: dict[str, Any] | None = None

    for _ in range(_MAX_CONTAINER_CHUNKS):
        if offset + 8 > scan_end:
            break
        raw = reader.read_at(offset, 8)
        if len(raw) != 8:
            warnings.append("en-tête de chunk GLB incomplet")
            break
        chunk_length, chunk_type = struct.unpack("<II", raw)
        payload_offset = offset + 8
        if payload_offset + chunk_length > declared_end:
            warnings.append("chunk GLB dépasse la longueur déclarée")
            break
        chunk_summaries.append({"type": _glb_chunk_name(chunk_type), "length_bytes": chunk_length})
        if chunk_type == 0x4E4F534A:
            remaining = reader.budget - reader.bytes_read
            if chunk_length <= remaining and payload_offset + chunk_length <= scan_end:
                raw_json = reader.read_at(payload_offset, chunk_length).rstrip(b"\x00 \t\r\n")
                json_metadata = _gltf_json_summary(raw_json)
                if json_metadata is None:
                    warnings.append("chunk JSON GLB invalide ou incomplet dans le budget de lecture")
            else:
                warnings.append("chunk JSON GLB trop grand pour le budget structurel")
            break
        next_offset = payload_offset + chunk_length
        if next_offset <= offset or next_offset > scan_end:
            break
        offset = next_offset

    metadata["chunks_observed"] = chunk_summaries
    if json_metadata is not None:
        metadata["gltf"] = json_metadata
    else:
        warnings.append("métadonnées glTF internes non lues; aucun buffer ni géométrie inspecté")
    return _result(
        reader,
        format="glb",
        media_type="model/gltf-binary",
        kind="scene.3d",
        recognized=True,
        confidence="structure" if json_metadata is not None else "signature",
        metadata=metadata,
        warnings=tuple(warnings),
    )


def _glb_chunk_name(chunk_type: int) -> str:
    if chunk_type == 0x4E4F534A:
        return "JSON"
    if chunk_type == 0x004E4942:
        return "BIN"
    return f"0x{chunk_type:08x}"


def _gltf_json_summary(raw_json: bytes) -> dict[str, Any] | None:
    try:
        document = json.loads(raw_json.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
        return None
    if not isinstance(document, dict):
        return None
    asset = document.get("asset")
    if not isinstance(asset, dict) or not isinstance(asset.get("version"), str):
        return None
    sections = ("scenes", "nodes", "meshes", "buffers", "accessors", "materials")
    summary: dict[str, Any] = {
        "asset_version": asset["version"],
        "top_level_sections": [name for name in sections if isinstance(document.get(name), list)],
        "geometry_decoded": False,
        "external_buffers_loaded": False,
    }
    for name in sections:
        value = document.get(name)
        if isinstance(value, list):
            summary[f"{name}_count"] = len(value)
    extensions = document.get("extensionsUsed")
    if isinstance(extensions, list) and all(isinstance(item, str) for item in extensions[:64]):
        summary["extensions_used"] = extensions[:64]
    return summary


def _probe_gltf_json(reader: _BoundedReader, *, prefix: bytes) -> MediaProbeResult | None:
    if reader.file_size is not None and reader.file_size > reader.budget:
        return None
    desired_size = reader.file_size
    if desired_size is None:
        tail = reader.read_at(len(prefix), reader.budget - len(prefix))
    else:
        tail = reader.read_at(len(prefix), max(0, desired_size - len(prefix)))
    raw = prefix + tail
    if desired_size is not None and len(raw) != desired_size:
        return None
    summary = _gltf_json_summary(raw)
    if summary is None:
        return None
    return _result(
        reader,
        format="gltf",
        media_type="model/gltf+json",
        kind="scene.3d",
        recognized=True,
        confidence="structure",
        metadata=summary,
        warnings=("document glTF inspecté; aucun buffer externe ni géométrie chargés",),
    )


def _probe_stl(reader: _BoundedReader) -> MediaProbeResult | None:
    if reader.file_size is not None and reader.file_size >= 84:
        header = reader.read_at(0, 84)
        if len(header) == 84:
            triangle_count = struct.unpack("<I", header[80:84])[0]
            expected_size = 84 + 50 * triangle_count
            if triangle_count > 0 and expected_size == reader.file_size:
                return _result(
                    reader,
                    format="stl",
                    media_type="model/stl",
                    kind="scene.mesh",
                    recognized=True,
                    confidence="structure",
                    metadata={
                        "encoding": "binary",
                        "triangle_count_declared": triangle_count,
                        "geometry_decoded": False,
                        "attribute_records_loaded": False,
                    },
                )

    sample = reader.read_at(0, min(_STL_ASCII_SAMPLE_BYTES, reader.budget))
    lower = sample.lower()
    stripped = lower.lstrip()
    required_tokens = (b"facet normal", b"outer loop", b"vertex", b"endfacet")
    if stripped.startswith(b"solid") and all(token in lower for token in required_tokens):
        facets_seen = lower.count(b"facet normal")
        complete_scan = reader.file_size is not None and len(sample) == reader.file_size
        metadata: dict[str, Any] = {
            "encoding": "ascii",
            "facet_records_observed": facets_seen,
            "sample_complete": complete_scan,
            "geometry_decoded": False,
        }
        if complete_scan:
            metadata["facet_records_total"] = facets_seen
        warning = () if complete_scan else ("compte de facettes limité à l'échantillon borné",)
        return _result(
            reader,
            format="stl",
            media_type="model/stl",
            kind="scene.mesh",
            recognized=True,
            confidence="structure",
            metadata=metadata,
            warnings=warning,
        )
    return None
