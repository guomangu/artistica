"""Public adapter metadata API; optional/native implementations stay lazy."""

from __future__ import annotations

from .base import (
    AdapterHandler,
    AdapterInput,
    AdapterManifest,
    AdapterManifestError,
    AdapterOperation,
    AdapterRegistry,
    AdapterUnavailableError,
    ArtifactReader,
    FormatInspection,
    discover_adapter_manifests,
    load_adapter_manifest,
)


def register_native_text_adapters(registry: AdapterRegistry | None = None) -> AdapterRegistry:
    """Explicitly register standard-library text/JSON/CSV/SVG metadata.

    Importing ``owow.adapters`` alone does not import the native operation
    module. Calling this function installs handler references but still does
    not execute any transformation.
    """

    from .native_text import register_native_text_adapters as register

    return register(registry)


__all__ = [
    "AdapterHandler",
    "AdapterInput",
    "AdapterManifest",
    "AdapterManifestError",
    "AdapterOperation",
    "AdapterRegistry",
    "AdapterUnavailableError",
    "ArtifactReader",
    "FormatInspection",
    "discover_adapter_manifests",
    "load_adapter_manifest",
    "register_native_text_adapters",
]
