"""Declarative adapter manifests and lazy, explicit adapter registration.

Manifest discovery reads bounded JSON metadata only. It never imports an
adapter implementation, infers a format from a filename, or executes an
operation. Native handlers are registered separately by their owning module.
"""

from __future__ import annotations

import hashlib
import hmac
import importlib.machinery
import importlib.metadata
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

from ..graph.registry import (
    PluginRegistry,
    RegistryError,
    TransformRegistry,
    _version_sort_key,
)
from ..graph.types import PluginDescriptor, PluginRequirement, TransformContract
from ..storage.hashing import sha256_json

_MANIFEST_VERSION = "1.0.0"
_MAX_MANIFEST_BYTES = 1_048_576
_MAX_PLUGIN_SOURCE_FILE_BYTES = 16 * 1024 * 1024
_MAX_PLUGIN_SOURCE_TREE_BYTES = 64 * 1024 * 1024
_MAX_PLUGIN_SOURCE_FILES = 2_048
_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}$")
_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")


def _entrypoint_source(module_name: str) -> dict[str, Any]:
    """Fingerprint a local Python package without importing it.

    The package tree is limited to 2,048 regular files, 16 MiB per file, and
    64 MiB total. The only omitted entries are Python's ``__pycache__``
    directories; symlinks, namespace packages and files outside the resolved
    package root fail closed.
    """

    search_path: Sequence[str] | None = None
    fullname = ""
    spec: Any = None
    top_level_spec: Any = None
    for part in module_name.split("."):
        fullname = f"{fullname}.{part}" if fullname else part
        spec = importlib.machinery.PathFinder.find_spec(fullname, search_path)
        if spec is None:
            raise AdapterUnavailableError(f"Impossible de résoudre la source de l'entrypoint {module_name}.")
        search_path = spec.submodule_search_locations
        if fullname != module_name and search_path is None:
            raise AdapterUnavailableError(f"Le parent de l'entrypoint {module_name} n'est pas un package.")
        if top_level_spec is None:
            top_level_spec = spec
    origin = getattr(spec, "origin", None)
    if not isinstance(origin, str) or not origin.endswith(".py"):
        raise AdapterUnavailableError("L'entrypoint doit être un fichier source Python inspectable sans import.")
    raw_path = Path(origin)
    if raw_path.is_symlink() or any(parent.is_symlink() for parent in raw_path.parents):
        raise AdapterUnavailableError("L'entrypoint ne peut pas traverser un symlink.")
    path = raw_path.resolve(strict=True)
    top_locations = getattr(top_level_spec, "submodule_search_locations", None)
    if top_locations is None:
        raise AdapterUnavailableError("L'entrypoint doit appartenir à un package local, pas à un module isolé.")
    raw_roots = [Path(item) for item in top_locations]
    if any(root.is_symlink() or any(parent.is_symlink() for parent in root.parents) for root in raw_roots):
        raise AdapterUnavailableError("La racine du package ne peut pas traverser un symlink.")
    roots = [root.resolve(strict=True) for root in raw_roots]
    if len(roots) != 1 or not roots[0].is_dir():
        raise AdapterUnavailableError("Le package doit avoir une racine source locale unique.")
    package_root = roots[0]
    if not path.is_relative_to(package_root):
        raise AdapterUnavailableError("La source de l'entrypoint sort de la racine du package.")
    source_paths: list[Path] = []
    def fail_walk(error: OSError) -> None:
        raise AdapterUnavailableError("Une partie de l'arbre source du plugin est illisible.") from error

    for directory, subdirectories, filenames in os.walk(
        package_root, followlinks=False, onerror=fail_walk
    ):
        directory_path = Path(directory)
        for name in tuple(subdirectories):
            candidate = directory_path / name
            if candidate.is_symlink():
                raise AdapterUnavailableError("Un package plugin contenant des symlinks ne peut pas être empreinté.")
        subdirectories[:] = sorted(name for name in subdirectories if name != "__pycache__")
        for name in sorted(filenames):
            candidate = directory_path / name
            if candidate.is_symlink():
                raise AdapterUnavailableError("Un package plugin contenant des symlinks ne peut pas être empreinté.")
            source_paths.append(candidate)
            if len(source_paths) > _MAX_PLUGIN_SOURCE_FILES:
                raise AdapterUnavailableError("Le package dépasse le nombre maximal de fichiers.")
    entries: list[dict[str, str]] = []
    total_bytes = 0
    entrypoint_sha256: str | None = None
    for candidate in sorted(source_paths):
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(package_root) or resolved.is_symlink():
            raise AdapterUnavailableError("Une source du package sort de sa racine ou est un symlink.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        try:
            fd = os.open(resolved, flags)
        except OSError as exc:
            raise AdapterUnavailableError("Une source du package est illisible ou a changé.") from exc
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_size > _MAX_PLUGIN_SOURCE_FILE_BYTES:
                raise AdapterUnavailableError("Chaque fichier plugin doit être régulier et inférieur à 16 Mio.")
            total_bytes += before.st_size
            if total_bytes > _MAX_PLUGIN_SOURCE_TREE_BYTES:
                raise AdapterUnavailableError("Le code source du package dépasse 64 Mio.")
            digest = hashlib.sha256()
            with os.fdopen(fd, "rb", closefd=False) as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            after = os.fstat(fd)
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
            ):
                raise AdapterUnavailableError("Une source du package a changé pendant son empreinte.")
            file_sha256 = digest.hexdigest()
            relative = resolved.relative_to(package_root).as_posix()
            entries.append({"path": relative, "sha256": file_sha256})
            if resolved == path:
                entrypoint_sha256 = file_sha256
        finally:
            os.close(fd)
    if entrypoint_sha256 is None:
        raise AdapterUnavailableError("La source de l'entrypoint est absente de l'arbre empreinté.")
    return {
        "entrypoint_path": path,
        "entrypoint_sha256": entrypoint_sha256,
        "package_root": package_root,
        "package_files": entries,
        "package_source_sha256": sha256_json(entries),
        "package_file_count": len(entries),
        "package_source_bytes": total_bytes,
    }


def source_tree_sha256(module_name: str) -> str:
    """Return a bounded hash of a local regular-file package tree, without import."""

    return str(_entrypoint_source(module_name)["package_source_sha256"])


class AdapterManifestError(ValueError):
    """An adapter manifest is malformed or internally inconsistent."""


class AdapterUnavailableError(RuntimeError):
    """A declared adapter operation has no registered implementation."""


class ArtifactReader(Protocol):
    """Minimal forward-only source used to avoid loading large artifacts."""

    def read(self, size: int) -> bytes: ...


AdapterInput = ArtifactReader


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    """Stable per-step identity supplied to explicitly registered handlers."""

    run_id: str
    idempotency_key: str
    plan_sha256: str
    sequence: int
    contract_id: str
    contract_version: str

    def __post_init__(self) -> None:
        for name in ("run_id", "idempotency_key", "plan_sha256", "contract_id", "contract_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise ValueError(f"ExecutionContext.{name} doit être une chaîne non vide.")
        if not isinstance(self.sequence, int) or isinstance(self.sequence, bool) or self.sequence < 0:
            raise ValueError("ExecutionContext.sequence doit être un entier positif ou nul.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "idempotency_key": self.idempotency_key,
            "plan_sha256": self.plan_sha256,
            "sequence": self.sequence,
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
        }


@dataclass(frozen=True, slots=True)
class AdapterOutputBatch:
    """Explicit independent output streams for one artifact port.

    Each stream creates one artifact. It is intentionally distinct from an
    ``Iterable[bytes]``, whose items are chunks of a single artifact.
    """

    streams: tuple[Iterable[bytes], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.streams, tuple) or not self.streams:
            raise ValueError("AdapterOutputBatch.streams doit être un tuple non vide.")
        if any(isinstance(stream, (bytes, bytearray, str)) for stream in self.streams):
            raise ValueError("Chaque stream doit être un itérateur de chunks bytes distinct.")


AdapterOutput = Iterable[bytes] | AdapterOutputBatch
AdapterHandler = Callable[
    [Mapping[str, Sequence[AdapterInput]], Mapping[str, Any], ExecutionContext], Mapping[str, AdapterOutput]
]


def _strings(value: Any, label: str, *, minimum: int = 0) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) < minimum:
        raise AdapterManifestError(f"{label} doit être une liste de chaînes.")
    if any(not isinstance(item, str) or not item or len(item) > 200 for item in value):
        raise AdapterManifestError(f"{label} contient une chaîne vide ou trop longue.")
    if len(set(value)) != len(value):
        raise AdapterManifestError(f"{label} ne peut pas contenir de doublons.")
    return tuple(value)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise AdapterManifestError(f"{label} doit être un objet JSON.")
    return value


def _strict_fields(
    value: Mapping[str, Any], *, label: str, required: set[str], allowed: set[str]
) -> None:
    missing = required.difference(value)
    extra = set(value).difference(allowed)
    if missing:
        raise AdapterManifestError(f"{label}: champs absents : {', '.join(sorted(missing))}.")
    if extra:
        raise AdapterManifestError(f"{label}: champs inconnus : {', '.join(sorted(extra))}.")


def _requirements(value: Any, label: str) -> tuple[PluginRequirement, ...]:
    if value is None:
        return ()
    if not isinstance(value, list):
        raise AdapterManifestError(f"{label} doit être une liste.")
    result: list[PluginRequirement] = []
    for index, item in enumerate(value):
        data = _mapping(item, f"{label}[{index}]")
        try:
            result.append(PluginRequirement.from_dict(data))
        except (KeyError, TypeError, ValueError) as exc:
            raise AdapterManifestError(f"Dépendance invalide dans {label}[{index}].") from exc
        if not result[-1].name or len(result[-1].name) > 160:
            raise AdapterManifestError(f"Nom de dépendance invalide dans {label}[{index}].")
    return tuple(result)


@dataclass(frozen=True, slots=True)
class AdapterOperation:
    """One declared operation and the transform contract seen by the planner."""

    operation_id: str
    contract: TransformContract
    implementation_available: bool
    dependencies: tuple[PluginRequirement, ...] = ()
    description: str | None = None
    input_mode: str = "stream"
    max_input_bytes: int | None = None
    supports_idempotency_key: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.implementation_available, bool):
            raise AdapterManifestError("implementation_available doit être booléen.")
        if not isinstance(self.input_mode, str):
            raise AdapterManifestError("input_mode doit être une chaîne.")
        if not isinstance(self.supports_idempotency_key, bool):
            raise AdapterManifestError("supports_idempotency_key doit être booléen.")
        if self.input_mode not in {"stream", "bounded-buffer"}:
            raise AdapterManifestError("input_mode doit être stream ou bounded-buffer.")
        if self.input_mode == "bounded-buffer":
            if not isinstance(self.max_input_bytes, int) or isinstance(self.max_input_bytes, bool) or self.max_input_bytes < 1:
                raise AdapterManifestError("bounded-buffer exige max_input_bytes positif.")
        elif self.max_input_bytes is not None:
            raise AdapterManifestError("max_input_bytes n'est valide que pour bounded-buffer.")

    @property
    def direction(self) -> str:
        return self.contract.direction

    @property
    def capabilities(self) -> tuple[str, ...]:
        return self.contract.capabilities

    @property
    def formats(self) -> tuple[str, ...]:
        return tuple(
            sorted(
                {
                    format_id
                    for port in (*self.contract.inputs, *self.contract.outputs)
                    for format_id in port.formats
                }
            )
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "operation_id": self.operation_id,
            "direction": self.direction,
            "formats": list(self.formats),
            "capabilities": list(self.capabilities),
            "implementation_available": self.implementation_available,
            "supports_idempotency_key": self.supports_idempotency_key,
            "dependencies": [item.to_dict() for item in self.dependencies],
            "contract": self.contract.to_dict(),
            "input_mode": self.input_mode,
        }
        if self.max_input_bytes is not None:
            result["max_input_bytes"] = self.max_input_bytes
        if self.description is not None:
            result["description"] = self.description
        return result

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AdapterOperation":
        data = _mapping(value, "operation")
        _strict_fields(
            data,
            label="operation",
            required={"operation_id", "contract", "implementation_available"},
            allowed={
                "operation_id", "contract", "implementation_available", "dependencies",
                "description", "direction", "formats", "capabilities", "input_mode", "max_input_bytes",
                "supports_idempotency_key",
            },
        )
        operation_id = data["operation_id"]
        if not isinstance(operation_id, str) or not _ID_RE.fullmatch(operation_id):
            raise AdapterManifestError("operation.operation_id est invalide.")
        if not isinstance(data["implementation_available"], bool):
            raise AdapterManifestError("operation.implementation_available doit être booléen.")
        try:
            contract = TransformContract.from_dict(_mapping(data["contract"], "operation.contract"))
        except (KeyError, TypeError, ValueError) as exc:
            raise AdapterManifestError(f"Contrat invalide dans l'opération {operation_id}.") from exc
        dependencies = _requirements(data.get("dependencies", []), f"{operation_id}.dependencies")
        description = data.get("description")
        if description is not None and (not isinstance(description, str) or len(description) > 2000):
            raise AdapterManifestError(f"Description invalide dans l'opération {operation_id}.")
        result = cls(
            operation_id=operation_id,
            contract=contract,
            implementation_available=data["implementation_available"],
            dependencies=dependencies,
            description=description,
            input_mode=data.get("input_mode", "stream"),
            max_input_bytes=data.get("max_input_bytes"),
            supports_idempotency_key=data.get("supports_idempotency_key", False),
        )
        for field_name, actual in (
            ("direction", result.direction),
            ("formats", result.formats),
            ("capabilities", result.capabilities),
        ):
            declared = data.get(field_name)
            if declared is not None:
                if field_name == "direction":
                    if declared != actual:
                        raise AdapterManifestError(f"{operation_id}.{field_name} contredit son contrat.")
                elif _strings(declared, f"{operation_id}.{field_name}") != actual:
                    raise AdapterManifestError(f"{operation_id}.{field_name} contredit son contrat.")
        return result


@dataclass(frozen=True, slots=True)
class AdapterManifest:
    """Validated declarative metadata for one versioned adapter."""

    adapter_id: str
    version: str
    formats: tuple[str, ...]
    capabilities: tuple[str, ...]
    operations: tuple[AdapterOperation, ...]
    entrypoint: str | None = None
    description: str | None = None
    schema_version: str = _MANIFEST_VERSION

    def __post_init__(self) -> None:
        self._validate()

    def _validate(self) -> None:
        if self.schema_version != _MANIFEST_VERSION:
            raise AdapterManifestError(f"Version de manifeste non prise en charge : {self.schema_version}.")
        if not _ID_RE.fullmatch(self.adapter_id):
            raise AdapterManifestError("adapter_id est invalide.")
        if not _VERSION_RE.fullmatch(self.version):
            raise AdapterManifestError("version doit être une version sémantique explicite.")
        if not self.formats or len(set(self.formats)) != len(self.formats):
            raise AdapterManifestError("formats doit déclarer au moins un identifiant unique.")
        if not self.capabilities or len(set(self.capabilities)) != len(self.capabilities):
            raise AdapterManifestError("capabilities doit déclarer au moins une capacité unique.")
        if not self.operations:
            raise AdapterManifestError("operations doit contenir au moins une opération.")
        operation_ids: set[str] = set()
        used_contracts: set[tuple[str, str]] = set()
        declared_formats = set(self.formats)
        declared_capabilities = set(self.capabilities)
        for operation in self.operations:
            if operation.operation_id in operation_ids:
                raise AdapterManifestError(f"Identifiant d'opération dupliqué : {operation.operation_id}.")
            operation_ids.add(operation.operation_id)
            contract = operation.contract
            if contract.plugin_id != self.adapter_id or contract.plugin_version != self.version:
                raise AdapterManifestError(
                    f"Le contrat {contract.contract_id} référence un autre adaptateur/version."
                )
            if self.entrypoint and contract.plugin.entrypoint and self.entrypoint != contract.plugin.entrypoint:
                raise AdapterManifestError(f"Entrypoint contradictoire dans {operation.operation_id}.")
            if (contract.contract_id, contract.version) in used_contracts:
                raise AdapterManifestError(f"Contrat dupliqué dans le manifeste : {contract.contract_id}.")
            used_contracts.add((contract.contract_id, contract.version))
            TransformRegistry._validate_contract(contract)
            if not set(operation.capabilities).issubset(declared_capabilities):
                raise AdapterManifestError(
                    f"L'opération {operation.operation_id} déclare une capacité absente du manifeste."
                )
            if not set(operation.formats).issubset(declared_formats):
                raise AdapterManifestError(
                    f"L'opération {operation.operation_id} utilise un format absent du manifeste."
                )
            adapter_limits = contract.extensions.get("owow.adapter", {})
            if not isinstance(adapter_limits, Mapping):
                raise AdapterManifestError(f"Extensions adapter invalides dans {operation.operation_id}.")
            if adapter_limits.get("input_mode", "stream") != operation.input_mode:
                raise AdapterManifestError(
                    f"input_mode de {operation.operation_id} contredit l'extension du contrat."
                )
            if adapter_limits.get("max_input_bytes") != operation.max_input_bytes:
                raise AdapterManifestError(
                    f"max_input_bytes de {operation.operation_id} contredit l'extension du contrat."
                )
        if self.entrypoint is not None:
            if not isinstance(self.entrypoint, str) or ":" not in self.entrypoint:
                raise AdapterManifestError("entrypoint doit utiliser la forme module:attribut.")
            module_name, attribute_name = self.entrypoint.split(":", 1)
            if not module_name or not attribute_name or len(self.entrypoint) > 300:
                raise AdapterManifestError("entrypoint est invalide.")
        if self.description is not None and (
            not isinstance(self.description, str) or len(self.description) > 10000
        ):
            raise AdapterManifestError("description dépasse 10000 caractères ou n'est pas du texte.")

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "schema_version": self.schema_version,
            "adapter_id": self.adapter_id,
            "version": self.version,
            "formats": list(self.formats),
            "capabilities": list(self.capabilities),
            "operations": [operation.to_dict() for operation in self.operations],
        }
        if self.entrypoint is not None:
            result["entrypoint"] = self.entrypoint
        if self.description is not None:
            result["description"] = self.description
        return result

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AdapterManifest":
        data = _mapping(value, "adapter manifest")
        _strict_fields(
            data,
            label="adapter manifest",
            required={"schema_version", "adapter_id", "version", "formats", "capabilities", "operations"},
            allowed={
                "schema_version", "adapter_id", "version", "formats", "capabilities",
                "operations", "entrypoint", "description",
            },
        )
        if not isinstance(data["schema_version"], str):
            raise AdapterManifestError("schema_version doit être une chaîne.")
        if not isinstance(data["adapter_id"], str) or not isinstance(data["version"], str):
            raise AdapterManifestError("adapter_id et version doivent être des chaînes.")
        if not isinstance(data["operations"], list):
            raise AdapterManifestError("operations doit être une liste.")
        return cls(
            adapter_id=data["adapter_id"],
            version=data["version"],
            formats=_strings(data["formats"], "formats", minimum=1),
            capabilities=_strings(data["capabilities"], "capabilities", minimum=1),
            operations=tuple(AdapterOperation.from_dict(item) for item in data["operations"]),
            entrypoint=data.get("entrypoint"),
            description=data.get("description"),
            schema_version=data["schema_version"],
        )


def load_adapter_manifest(path: str | Path) -> AdapterManifest:
    """Read and validate one JSON manifest without importing its entrypoint."""

    manifest_path = Path(path).expanduser()
    payload: bytes
    try:
        path_stat = os.lstat(manifest_path)
        if not stat.S_ISREG(path_stat.st_mode):
            raise AdapterManifestError("Le manifeste doit être un fichier régulier local.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(manifest_path, flags)
        try:
            opened_stat = os.fstat(fd)
            if (
                not stat.S_ISREG(opened_stat.st_mode)
                or (opened_stat.st_dev, opened_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino)
            ):
                raise AdapterManifestError("Le manifeste doit être un fichier régulier local.")
            with os.fdopen(fd, "rb", closefd=False) as source:
                payload = source.read(_MAX_MANIFEST_BYTES + 1)
        finally:
            os.close(fd)
        if len(payload) > _MAX_MANIFEST_BYTES:
            raise AdapterManifestError("Le manifeste dépasse la limite de 1 Mio.")
        value = json.loads(payload.decode("utf-8", errors="strict"))
    except AdapterManifestError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise AdapterManifestError(f"Impossible de lire le manifeste {manifest_path}.") from exc
    return AdapterManifest.from_dict(_mapping(value, "adapter manifest"))


def discover_adapter_manifests(paths: Iterable[str | Path]) -> tuple[AdapterManifest, ...]:
    """Discover explicit ``*.owow-adapter.json`` files without importing code.

    Directory scanning is non-recursive and deterministic. A caller may also
    pass a manifest file directly. No filename extension is used to infer which
    formats the manifest supports.
    """

    candidates: list[Path] = []
    if isinstance(paths, (str, Path)):
        paths = (paths,)
    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if path.is_dir():
            candidates.extend(sorted(path.glob("*.owow-adapter.json")))
        elif path.is_file():
            candidates.append(path)
        else:
            raise AdapterManifestError(f"Chemin de découverte absent : {path}.")
    manifests = tuple(load_adapter_manifest(path) for path in sorted(set(candidates)))
    identities = [(manifest.adapter_id, manifest.version) for manifest in manifests]
    if len(set(identities)) != len(identities):
        raise AdapterManifestError("Plusieurs manifestes déclarent le même adaptateur et la même version.")
    return manifests


@dataclass(frozen=True, slots=True)
class FormatInspection:
    format: str
    opaque: bool
    operations: tuple[tuple[str, str, str, bool], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "format": self.format,
            "opaque": self.opaque,
            "operations": [
                {
                    "adapter_id": adapter_id,
                    "version": version,
                    "operation_id": operation_id,
                    "implementation_available": available,
                }
                for adapter_id, version, operation_id, available in self.operations
            ],
        }


class AdapterRegistry:
    """Adapter metadata plus pure handler references; plugins remain lazy."""

    def __init__(self, transforms: TransformRegistry | None = None) -> None:
        self.transforms = transforms or TransformRegistry()
        self._manifests: dict[tuple[str, str], AdapterManifest] = {}
        self._handlers: dict[tuple[str, str, str], AdapterHandler] = {}
        self._activated_fingerprints: dict[tuple[str, str], str] = {}

    def register_manifest(
        self,
        manifest: AdapterManifest | Mapping[str, Any],
        *,
        handlers: Mapping[str, AdapterHandler] | None = None,
    ) -> AdapterManifest:
        """Register validated contracts and optional native handlers.

        This method does not load plugin code. Handlers are callable references
        supplied by a native module; registration never calls them.
        """

        item = manifest if isinstance(manifest, AdapterManifest) else AdapterManifest.from_dict(manifest)
        key = (item.adapter_id, item.version)
        if key in self._manifests:
            raise AdapterManifestError(f"Adaptateur déjà enregistré : {item.adapter_id}@{item.version}.")
        supplied = dict(handlers or {})
        if any(not callable(handler) for handler in supplied.values()):
            raise AdapterManifestError("Chaque handler doit être appelable.")
        has_plugin_entrypoint = bool(item.entrypoint) or any(
            operation.contract.plugin.entrypoint for operation in item.operations
        )
        if supplied and (item.adapter_id != "owow.native.text" or has_plugin_entrypoint):
            raise AdapterManifestError(
                "Les handlers de plugins externes doivent être liés par activate_plugin_explicitly après consentement."
            )
        operation_ids = {operation.operation_id for operation in item.operations}
        unknown = set(supplied).difference(operation_ids)
        if unknown:
            raise AdapterManifestError("Handler sans opération déclarée : " + ", ".join(sorted(unknown)))
        available_operations = tuple(
            operation for operation in item.operations if operation.implementation_available
        )
        active_capabilities = {
            capability
            for operation in available_operations
            for capability in operation.capabilities
        }
        unavailable_capabilities = set(item.capabilities).difference(active_capabilities)
        for operation in item.operations:
            if operation.operation_id in supplied and not operation.implementation_available:
                raise AdapterManifestError(
                    f"{operation.operation_id} a un handler mais le manifeste le marque indisponible."
                )
            has_entrypoint = bool(item.entrypoint or operation.contract.plugin.entrypoint)
            if operation.implementation_available and operation.operation_id not in supplied and not has_entrypoint:
                raise AdapterUnavailableError(
                    f"{operation.operation_id} se déclare disponible, mais aucun handler n'est fourni."
                )
        for operation in available_operations:
            contract = operation.contract
            if self.transforms.get(contract.contract_id, contract.version) is not None:
                raise AdapterManifestError(f"Contrat déjà enregistré : {contract.contract_id}@{contract.version}.")
        plugin_entrypoint = item.entrypoint or next(
            (
                operation.contract.plugin.entrypoint
                for operation in available_operations
                if operation.contract.plugin.entrypoint
            ),
            None,
        )
        plugin = self.transforms.plugins.get(item.adapter_id, item.version)
        if plugin is None:
            self.transforms.plugins.register(
                PluginDescriptor(
                    plugin_id=item.adapter_id,
                    version=item.version,
                    capabilities=tuple(sorted(active_capabilities)),
                    entrypoint=plugin_entrypoint,
                    enabled=bool(available_operations),
                )
            )
        else:
            plugin_capabilities = set(plugin.capabilities)
            missing = active_capabilities.difference(plugin_capabilities)
            falsely_available = unavailable_capabilities.intersection(plugin_capabilities)
            if missing:
                raise AdapterManifestError(
                    f"Le registre plugin ne déclare pas les capacités actives de {item.adapter_id}: "
                    + ", ".join(sorted(missing))
                )
            if plugin.enabled and falsely_available:
                raise AdapterManifestError(
                    f"Le registre plugin expose des capacités sans opération disponible : "
                    + ", ".join(sorted(falsely_available))
                )
        for operation in available_operations:
            contract = operation.contract
            try:
                self.transforms.register(contract, require_plugin_descriptor=True)
            except RegistryError as exc:
                raise AdapterManifestError(str(exc)) from exc
        self._manifests[key] = item
        for operation_id, handler in supplied.items():
            self._handlers[(item.adapter_id, item.version, operation_id)] = handler
        return item

    def get(self, adapter_id: str, version: str | None = None) -> AdapterManifest | None:
        if version is not None:
            return self._manifests.get((adapter_id, version))
        matches = [manifest for (name, _), manifest in self._manifests.items() if name == adapter_id]
        return (
            max(matches, key=lambda manifest: _version_sort_key(manifest.version))
            if matches
            else None
        )

    def all(self) -> tuple[AdapterManifest, ...]:
        return tuple(self._manifests[key] for key in sorted(self._manifests))

    def inspect_format(self, format_id: str) -> FormatInspection:
        """Match exact declarations and mark formats opaque if no operation is available."""

        matches = tuple(
            sorted(
                (
                    manifest.adapter_id,
                    manifest.version,
                    operation.operation_id,
                    operation.implementation_available,
                )
                for manifest in self._manifests.values()
                for operation in manifest.operations
                if format_id in operation.formats
            )
        )
        return FormatInspection(
            format=format_id,
            opaque=not any(available for _, _, _, available in matches),
            operations=matches,
        )

    def activation_fingerprint(self, adapter_id: str, version: str) -> dict[str, Any]:
        """Describe plugin code/dependency versions without importing the plugin."""

        manifest = self.get(adapter_id, version)
        if manifest is None:
            raise AdapterUnavailableError(f"Adaptateur inconnu : {adapter_id}@{version}.")
        entrypoints = {
            operation.contract.plugin.entrypoint
            for operation in manifest.operations
            if operation.contract.plugin.entrypoint
        }
        if manifest.entrypoint:
            entrypoints.add(manifest.entrypoint)
        if len(entrypoints) != 1:
            raise AdapterUnavailableError("Le manifeste doit déclarer un entrypoint unique pour son activation.")
        entrypoint = next(iter(entrypoints))
        module_name, attribute_name = entrypoint.split(":", 1)
        source_fingerprint = _entrypoint_source(module_name)
        dependency_names = sorted(
            {
                requirement.name
                for operation in manifest.operations
                for requirement in (
                    *operation.dependencies,
                    *operation.contract.requirements.packages,
                )
            }
        )
        dependency_versions: dict[str, str] = {}
        for name in dependency_names:
            try:
                dependency_versions[name] = importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                dependency_versions[name] = "missing"
        missing_required = sorted(
            {
                requirement.name
                for operation in manifest.operations
                for requirement in (
                    *operation.dependencies,
                    *operation.contract.requirements.packages,
                )
                if not requirement.optional and dependency_versions.get(requirement.name) == "missing"
            }
        )
        if missing_required:
            raise AdapterUnavailableError(
                "Dépendances requises absentes : " + ", ".join(missing_required)
            )
        manifest_sha256 = sha256_json(manifest.to_dict())
        fingerprint_payload = {
            "schema": "owow.plugin.activation-fingerprint.v1",
            "adapter_id": adapter_id,
            "version": version,
            "manifest_sha256": manifest_sha256,
            "entrypoint": entrypoint,
            "entrypoint_module": module_name,
            "entrypoint_attribute": attribute_name,
            "entrypoint_path": str(source_fingerprint["entrypoint_path"]),
            "entrypoint_sha256": source_fingerprint["entrypoint_sha256"],
            "package_root": str(source_fingerprint["package_root"]),
            "package_files": source_fingerprint["package_files"],
            "package_source_sha256": source_fingerprint["package_source_sha256"],
            "package_file_count": source_fingerprint["package_file_count"],
            "package_source_bytes": source_fingerprint["package_source_bytes"],
            "dependency_versions": dependency_versions,
        }
        fingerprint_sha256 = sha256_json(fingerprint_payload)
        consent_digest = sha256_json(
            {
                "action": "activate_plugin",
                "fingerprint_sha256": fingerprint_sha256,
            }
        )
        return {
            **fingerprint_payload,
            "fingerprint_sha256": fingerprint_sha256,
            "consent_digest": consent_digest,
        }

    def activate_plugin_explicitly(
        self,
        adapter_id: str,
        version: str,
        *,
        consent_digest: str,
    ) -> dict[str, Any]:
        """Import and bind exactly the handlers covered by an explicit digest consent."""

        before = self.activation_fingerprint(adapter_id, version)
        if not isinstance(consent_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", consent_digest) or not hmac.compare_digest(
            consent_digest, before["consent_digest"]
        ):
            raise AdapterUnavailableError("Le digest de consentement ne correspond pas au code et manifeste actuels.")
        manifest = self.get(adapter_id, version)
        if manifest is None:  # Defensive against mutation between fingerprinting and lookup.
            raise AdapterUnavailableError(f"Adaptateur inconnu : {adapter_id}@{version}.")
        try:
            provider = self.transforms.plugins.load_explicitly(adapter_id, version)
        except RegistryError as exc:
            raise AdapterUnavailableError(str(exc)) from exc
        module_name = str(before["entrypoint_module"])
        module = sys.modules.get(module_name)
        module_path = getattr(module, "__file__", None)
        if not isinstance(module_path, str) or Path(module_path).resolve() != Path(str(before["entrypoint_path"])):
            raise AdapterUnavailableError("Le module importé ne correspond pas à la source explicitement consentie.")
        handlers = provider() if callable(provider) else provider
        if not isinstance(handlers, Mapping):
            raise AdapterUnavailableError("L'entrypoint doit fournir un mapping operation_id → handler.")
        available_ids = {
            operation.operation_id for operation in manifest.operations if operation.implementation_available
        }
        if set(handlers) != available_ids:
            raise AdapterUnavailableError(
                "Les handlers de l'entrypoint doivent correspondre exactement aux opérations disponibles du manifeste."
            )
        if any(not isinstance(operation_id, str) or not callable(handler) for operation_id, handler in handlers.items()):
            raise AdapterUnavailableError("Chaque handler du mapping doit être appelable et lié à un ID texte.")
        after = self.activation_fingerprint(adapter_id, version)
        if not hmac.compare_digest(before["fingerprint_sha256"], after["fingerprint_sha256"]):
            raise AdapterUnavailableError("Le code, le manifeste ou les dépendances ont changé pendant l'activation.")
        for operation_id, handler in handlers.items():
            self._handlers[(adapter_id, version, operation_id)] = handler
        self._activated_fingerprints[(adapter_id, version)] = after["fingerprint_sha256"]
        return {
            "adapter_id": adapter_id,
            "version": version,
            "fingerprint_sha256": after["fingerprint_sha256"],
            "consent_digest": after["consent_digest"],
            "activated_operations": sorted(handlers),
        }

    def validate_active_plugins(
        self, identities: Iterable[tuple[str, str]] | None = None
    ) -> None:
        """Revalidate code and dependency fingerprints before each execution."""

        selected = set(identities) if identities is not None else None
        for (adapter_id, version), expected in tuple(self._activated_fingerprints.items()):
            if selected is not None and (adapter_id, version) not in selected:
                continue
            try:
                current = self.activation_fingerprint(adapter_id, version)
            except Exception as exc:
                self._invalidate_activation(adapter_id, version)
                raise AdapterUnavailableError(
                    f"Le plugin {adapter_id}@{version} ne peut plus être vérifié avant exécution."
                ) from exc
            if not hmac.compare_digest(expected, current["fingerprint_sha256"]):
                self._invalidate_activation(adapter_id, version)
                raise AdapterUnavailableError(
                    f"Le fingerprint du plugin {adapter_id}@{version} a changé depuis le consentement."
                )

    def _invalidate_activation(self, adapter_id: str, version: str) -> None:
        self._activated_fingerprints.pop((adapter_id, version), None)
        for key in tuple(self._handlers):
            if key[0] == adapter_id and key[1] == version:
                self._handlers.pop(key, None)

    def load_plugin_explicitly(
        self,
        adapter_id: str,
        version: str,
        *,
        consent_digest: str,
    ) -> Any:
        """Import plugin entrypoint only after code-bound explicit consent.

        This method returns the entrypoint object without binding handlers;
        `activate_plugin_explicitly` is the safer end-to-end lifecycle.
        """

        before = self.activation_fingerprint(adapter_id, version)
        if not isinstance(consent_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", consent_digest) or not hmac.compare_digest(
            consent_digest, before["consent_digest"]
        ):
            raise AdapterUnavailableError("Le digest de consentement ne correspond pas au code et manifeste actuels.")
        try:
            provider = self.transforms.plugins.load_explicitly(adapter_id, version)
        except RegistryError as exc:
            raise AdapterUnavailableError(str(exc)) from exc
        module = sys.modules.get(str(before["entrypoint_module"]))
        module_path = getattr(module, "__file__", None)
        if not isinstance(module_path, str) or Path(module_path).resolve() != Path(str(before["entrypoint_path"])):
            raise AdapterUnavailableError("Le module importé ne correspond pas à la source explicitement consentie.")
        after = self.activation_fingerprint(adapter_id, version)
        if not hmac.compare_digest(before["fingerprint_sha256"], after["fingerprint_sha256"]):
            raise AdapterUnavailableError("Le code ou les dépendances ont changé pendant l'import explicite.")
        return provider

    def native_handler(
        self, adapter_id: str, version: str, operation_id: str
    ) -> AdapterHandler | None:
        """Return a registered handler reference; this does not call it."""

        return self._handlers.get((adapter_id, version, operation_id))
