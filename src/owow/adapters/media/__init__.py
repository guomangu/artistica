"""Bounded, dependency-free media signature and structure probes.

These functions inspect headers only. They do not decode pixels or audio,
parse full mesh geometry, render scenes, or produce transformed artifacts.
"""

from .contracts import media_probe_manifest
from .probe import MediaProbeResult, probe_media

__all__ = ["MediaProbeResult", "media_probe_manifest", "probe_media"]
