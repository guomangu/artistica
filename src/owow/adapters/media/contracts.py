"""Public capability inventory for native probes and optional media plugins.

The returned mapping is deliberately not a TransformContract: a structural
probe reports metadata and is not, by itself, a content conversion registered
in the graph planner. Optional operations are declarations only. This module
imports no plugin implementation and makes no availability checks.
"""

from __future__ import annotations

from typing import Any


_FORMATS = (
    {
        "format": "png",
        "media_type": "image/png",
        "mime_type": "image/png",
        "kind": "image.raster",
        "detection": "signature",
        "probe": "IHDR dimensions, bit depth, color type, interlace, observed chunk names",
        "limits": "No CRC verification, chunk payload parsing, or pixel decoding.",
        "description": "PNG signature and bounded header inspection.",
    },
    {
        "format": "jpeg",
        "media_type": "image/jpeg",
        "mime_type": "image/jpeg",
        "kind": "image.raster",
        "detection": "signature",
        "probe": "SOF dimensions and component count, if found before SOS",
        "limits": "Marker scan is capped at 128 markers and a 1 MiB offset; no pixel decoding.",
        "description": "JPEG header inspection stops before compressed scan data.",
    },
    {
        "format": "wav",
        "media_type": "audio/wav",
        "mime_type": "audio/wav",
        "kind": "audio.recording",
        "detection": "RIFF/WAVE signature",
        "probe": "fmt chunk fields and declared data chunk length",
        "limits": "Scans at most 64 chunks within a 1 MiB offset; no sample decoding.",
        "description": "RIFF/WAVE structure inspection; encoded samples remain opaque.",
    },
    {
        "format": "gltf",
        "media_type": "model/gltf+json",
        "mime_type": "model/gltf+json",
        "kind": "scene.3d",
        "detection": "bounded JSON structure",
        "probe": "asset version, top-level scene section names and list counts",
        "limits": "The complete JSON document must fit in the configured byte budget; no external buffers are loaded.",
        "description": "glTF JSON index inspection without geometry decoding.",
    },
    {
        "format": "glb",
        "media_type": "model/gltf-binary",
        "mime_type": "model/gltf-binary",
        "kind": "scene.3d",
        "detection": "signature",
        "probe": "GLB header, chunk types and bounded JSON chunk summary",
        "limits": "Chunk scan is capped at 64 chunks and a 1 MiB offset; BIN data and geometry are not read.",
        "description": "GLB container inspection without loading buffers or meshes.",
    },
    {
        "format": "stl",
        "media_type": "model/stl",
        "mime_type": "model/stl",
        "kind": "scene.mesh",
        "detection": "binary size structure or bounded ASCII structure",
        "probe": "Binary triangle count from exact file size, or ASCII facet records observed in a prefix",
        "limits": "ASCII scan is capped at 65,536 bytes; vertices and triangle geometry are not decoded.",
        "description": "STL representation identification, not mesh analysis.",
    },
)


def media_probe_manifest() -> dict[str, Any]:
    """Return JSON-shaped adapter metadata without importing optional plugins."""

    return {
        "adapter_id": "owow.media.structural-probe",
        "version": "1.0.0",
        "probe_only": True,
        "formats": [dict(item) for item in _FORMATS],
        "capabilities": ["media.probe.signature", "media.probe.structure"],
        "operations": [
            {
                "operation_id": "media.probe.structural",
                "direction": "probe_only",
                "formats": [item["format"] for item in _FORMATS],
                "capabilities": ["media.probe.signature", "media.probe.structure"],
                "implementation_available": True,
                "loaded": False,
                "dependencies": [],
                "description": (
                    "Lecture seule et bornée des signatures et de quelques métadonnées "
                    "de structure; aucun décodage de contenu."
                ),
            },
            {
                "operation_id": "image.decode-pixels",
                "direction": "analyze",
                "formats": ["png", "jpeg"],
                "capabilities": ["image.pixels.decode"],
                "plugin_id": "owow.optional.image-codec",
                "implementation_available": False,
                "loaded": False,
                "dependencies": [{"name": "Pillow", "optional": True}],
                "description": "Décodage des pixels absent du noyau; adaptateur externe requis.",
            },
            {
                "operation_id": "audio.decode-samples",
                "direction": "analyze",
                "formats": ["wav"],
                "capabilities": ["audio.samples.decode"],
                "plugin_id": "owow.optional.audio-codec",
                "implementation_available": False,
                "loaded": False,
                "dependencies": [{"name": "soundfile", "optional": True}],
                "description": "Le sondage lit l'en-tête WAV; il ne décode pas les échantillons audio.",
            },
            {
                "operation_id": "scene3d.extract-geometry",
                "direction": "analyze",
                "formats": ["gltf", "glb", "stl"],
                "capabilities": ["scene3d.geometry.decode"],
                "plugin_id": "owow.optional.scene3d",
                "implementation_available": False,
                "loaded": False,
                "dependencies": [{"name": "trimesh", "optional": True}],
                "description": "Le sondage ne lit pas les sommets, matériaux ou scènes complètes.",
            },
            {
                "operation_id": "video.render",
                "direction": "synthesize",
                "formats": ["mp4"],
                "capabilities": ["video.render"],
                "plugin_id": "owow.optional.video-renderer",
                "implementation_available": False,
                "loaded": False,
                "dependencies": [
                    {"name": "ffmpeg", "optional": True},
                    {"name": "blender", "optional": True},
                ],
                "description": "Aucun rendu vidéo ou scène 3D n'est fourni par le noyau.",
            },
        ],
        "unknown_format_policy": "opaque",
        "extension_is_evidence": False,
        "max_scan_bytes_default": 1_048_576,
        "max_scan_bytes_maximum": 8_388_608,
    }
