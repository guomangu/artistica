"""Declarative adapter manifests and lazy, explicit adapter registration.

Manifest discovery reads bounded JSON metadata only. It never imports an
adapter implementation, infers a format from a filename, or executes an
operation. Native handlers are registered separately by their owning module.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Protocol, Sequence

from ..graph.registry import PluginRegistry, RegistryError, TransformRegistry
from ..graph.types import PluginDescriptor, PluginRequirement, TransformContract

_MANIFEST_VERSION = "1.0.0"
_MAX_MANIFEST_BYTES = 1_048_576
_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}$")
_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?$")


class AdapterManifestError(ValueError):
    """An adapter manifest is malformed or internally inconsistent."""


class AdapterUnavailableError(RuntimeError):
    """A declared adapter operation has no registered implementation."""


class ArtifactReader(Protocol):
    """Minimal forward-only source used to avoid loading large artifacts."""

    def read(self, size: int) -> bytes: ...


AdapterInput = ArtifactReader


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
    [Mapping[str, Sequence[AdapterInput]], Mapping[str, Any]], Mapping[str, AdapterOutput]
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

    def __post_init__(self) -> None:
        if not isinstance(self.implementation_available, bool):
            raise AdapterManifestError("implementation_available doit être booléen.")
        if not isinstance(self.input_mode, str):
            raise AdapterManifestError("input_mode doit être une chaîne.")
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
    try:
        if not manifest_path.is_file():
            raise AdapterManifestError(f"Manifeste absent ou non lisible : {manifest_path}.")
        with manifest_path.open("rb") as source:
            payload = source.read(_MAX_MANIFEST_BYTES + 1)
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
        return sorted(matches, key=lambda manifest: manifest.version)[-1] if matches else None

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

    def native_handler(
        self, adapter_id: str, version: str, operation_id: str
    ) -> AdapterHandler | None:
        """Return a registered handler reference; this does not call it."""

        return self._handlers.get((adapter_id, version, operation_id))

    def load_plugin_explicitly(self, adapter_id: str, version: str | None = None) -> Any:
        """Ask the graph plugin registry to import code after explicit consent."""

        if self.get(adapter_id, version) is None:
            raise AdapterUnavailableError(f"Adaptateur inconnu : {adapter_id}.")
        try:
            return self.transforms.plugins.load_explicitly(adapter_id, version)
        except RegistryError as exc:
            raise AdapterUnavailableError(str(exc)) from exc
