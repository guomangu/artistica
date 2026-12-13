"""Typed, dependency-free objects used by the graph registry and planner.

Serialized objects use the field names from ``owow/schemas/*.schema.json``.  The
planner's result types are intentionally separate from persisted schema
objects: planned outputs have no URI or bytes until a later system creates
them.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Mapping

SCHEMA_VERSION = "1.0.0"

ROUTE_PRIORITY_METRICS = (
    "blockers",
    "preservation",
    "external_cost",
    "duration",
    "peak_memory",
    "steps",
)
DEFAULT_ROUTE_PRIORITIES = ("blockers", "external_cost", "duration")
_RESOURCE_POLICY_KEYS = frozenset(
    {
        "max_memory_mb",
        "max_cpu_threads",
        "allow_network",
        "allow_gpu",
        "max_external_cost_minor_units",
        "currency",
        "route_priorities",
    }
)


class _UnsetValue:
    __slots__ = ()


_UNSET = _UnsetValue()
_SHA256_RE = re.compile(r"[a-fA-F0-9]{64}\Z")
_NAMESPACED_EXTENSION_KEY_RE = re.compile(
    r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$"
)
_SEMVER_LIKE_VERSION_RE = re.compile(
    r"([0-9]+)\.([0-9]+)\.([0-9]+)(?:([-+])([0-9A-Za-z.-]+))?\Z"
)
_TRANSFORM_CONTRACT_DIRECTIONS = frozenset(
    {"analyze", "synthesize", "convert", "package"}
)
_REVERSIBILITY_LOSS_PROFILES = frozenset(
    {"none", "known_loss", "lossy", "unknown"}
)
_EXECUTION_OUTPUT_POLICIES = frozenset({"new_artifact", "new_version"})
_REQUIREMENT_ACCESS_LEVELS = frozenset({"not_required", "optional", "required"})
_PROVENANCE_ORIGINS = frozenset({"imported", "generated", "derived", "unknown"})
_ARTIFACT_OWNERS = frozenset({"human", "framework", "plugin", "external"})
_ARTIFACT_OVERWRITE_POLICIES = frozenset(
    {"never", "new_artifact", "new_version"}
)
_ARTIFACT_MAPPING_FIELDS = frozenset(
    {
        "schema_version",
        "artifact_id",
        "kind",
        "media_type",
        "format",
        "uri",
        "size_bytes",
        "sha256",
        "owner",
        "locked",
        "overwrite_policy",
        "created_at",
        "metadata",
        "provenance",
        "extensions",
    }
)
_PROVENANCE_MAPPING_FIELDS = frozenset(
    {
        "origin",
        "source_artifact_ids",
        "transform_run_id",
        "source_uri",
        "imported_at",
        "content_hash_algorithm",
    }
)
_PLUGIN_REF_MAPPING_FIELDS = frozenset({"plugin_id", "version", "entrypoint"})
_ARTIFACT_PORT_MAPPING_FIELDS = frozenset(
    {
        "port_id",
        "role",
        "kinds",
        "media_types",
        "formats",
        "min_artifacts",
        "max_artifacts",
        "optional",
    }
)
_REQUIREMENTS_MAPPING_FIELDS = frozenset(
    {
        "capabilities",
        "packages",
        "network",
        "gpu",
        "minimum_memory_mb",
        "notes",
    }
)
_PLUGIN_REQUIREMENT_MAPPING_FIELDS = frozenset(
    {"name", "version_constraint", "optional", "purpose"}
)
_COST_PROFILE_MAPPING_FIELDS = frozenset(
    {
        "estimated_seconds",
        "peak_memory_mb",
        "external_cost_minor_units",
        "currency",
        "estimate_basis",
    }
)
_REVERSIBILITY_MAPPING_FIELDS = frozenset(
    {"reversible", "inverse_contract_id", "loss_profile", "losses", "notes"}
)
_EXECUTION_PROFILE_MAPPING_FIELDS = frozenset(
    {
        "deterministic",
        "output_policy",
        "side_effects",
        "cacheable",
        "timeout_seconds",
    }
)
_TRANSFORM_CONTRACT_MAPPING_FIELDS = frozenset(
    {
        "schema_version",
        "contract_id",
        "version",
        "plugin",
        "direction",
        "inputs",
        "outputs",
        "capabilities",
        "requirements",
        "cost_profile",
        "reversibility",
        "execution",
        "description",
        "parameter_schema_uri",
        "extensions",
    }
)
_PLUGIN_DESCRIPTOR_MAPPING_FIELDS = frozenset(
    {"plugin_id", "version", "capabilities", "entrypoint", "enabled", "metadata"}
)


def _strings(value: Any) -> tuple[str, ...]:
    if type(value) not in (list, tuple):
        raise ValueError("La valeur doit être une liste ou un tuple de chaînes.")
    if any(type(item) is not str for item in value):
        raise ValueError("Chaque élément doit être une chaîne exacte.")
    return tuple(value)


def _requirements_notes(value: Any) -> tuple[str, ...]:
    notes = _strings(value)
    if any(len(note) > 1000 for note in notes):
        raise ValueError("Requirements.notes contient une chaîne de plus de 1000 caractères.")
    return notes


def _transform_contract_capabilities(value: Any) -> tuple[str, ...]:
    if type(value) not in (list, tuple):
        raise ValueError(
            "TransformContract.capabilities doit être une liste ou un tuple de chaînes."
        )
    capabilities = tuple(value)
    if any(
        type(capability) is not str
        or not capability
        or len(capability) > 160
        for capability in capabilities
    ):
        raise ValueError(
            "TransformContract.capabilities contient une chaîne invalide."
        )
    if not capabilities:
        raise ValueError("TransformContract.capabilities ne peut pas être vide.")
    if len(set(capabilities)) != len(capabilities):
        raise ValueError("TransformContract.capabilities ne peut pas contenir de doublons.")
    return capabilities


def _nonempty_port_items(value: Any, field_name: str) -> tuple[Any, ...]:
    if type(value) not in (list, tuple):
        raise ValueError(f"{field_name} doit être une liste ou un tuple de ports.")
    items = tuple(value)
    if not items:
        raise ValueError(f"{field_name} ne peut pas être vide.")
    return items


def _transform_contract_ports(value: Any, field_name: str) -> tuple["ArtifactPort", ...]:
    items = _nonempty_port_items(value, field_name)
    if any(type(item) is not ArtifactPort for item in items):
        raise ValueError(f"{field_name} doit contenir uniquement des ArtifactPort exacts.")
    return items


def _transform_contract_ports_from_dict(
    value: Any, field_name: str
) -> tuple["ArtifactPort", ...]:
    items = _nonempty_port_items(value, field_name)
    return tuple(ArtifactPort.from_dict(item) for item in items)


def _mapping(value: Any) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError("La valeur doit être un objet de mapping.")
    if any(type(key) is not str for key in value):
        raise ValueError("Les clés de l'objet doivent être des chaînes exactes.")
    return dict(value)


def _closed_mapping(
    value: Any, field_name: str, allowed_fields: frozenset[str]
) -> dict[str, Any]:
    """Return a mapping whose keys match one closed serialized object."""
    data = _mapping(value)
    if set(data).difference(allowed_fields):
        raise ValueError(f"{field_name} contient un champ inconnu.")
    return data


def _namespaced_extensions(value: Any, field_name: str) -> dict[str, dict[str, Any]]:
    """Copy extensions whose names match the schema and whose values are objects."""
    data = _mapping(value)
    result: dict[str, dict[str, Any]] = {}
    for key, extension_value in data.items():
        if _NAMESPACED_EXTENSION_KEY_RE.fullmatch(key) is None:
            raise ValueError(f"{field_name} contient un namespace invalide.")
        result[key] = _mapping(extension_value)
    return result


def _require_boolean(value: Any, field_name: str) -> None:
    """Reject non-JSON booleans instead of interpreting their truthiness."""
    if type(value) is not bool:
        raise ValueError(f"{field_name} doit être un booléen exact.")


def _require_string(value: Any, field_name: str) -> str:
    """Reject non-string values instead of coercing them during decoding."""
    if type(value) is not str:
        raise ValueError(f"{field_name} doit être une chaîne exacte.")
    return value


def _validate_transform_contract_header(
    schema_version: Any,
    contract_id: Any,
    version: Any,
    direction: Any,
) -> None:
    """Enforce the top-level TransformContract schema fields consistently."""
    schema_value = _require_string(schema_version, "TransformContract.schema_version")
    if schema_value != SCHEMA_VERSION:
        raise ValueError("TransformContract.schema_version doit être 1.0.0.")
    contract_id_value = _require_string(contract_id, "TransformContract.contract_id")
    if not 1 <= len(contract_id_value) <= 200:
        raise ValueError("TransformContract.contract_id doit contenir de 1 à 200 caractères.")
    version_value = _require_string(version, "TransformContract.version")
    if _SEMVER_LIKE_VERSION_RE.fullmatch(version_value) is None:
        raise ValueError("TransformContract.version ne correspond pas au motif du schéma.")
    direction_value = _require_string(direction, "TransformContract.direction")
    if direction_value not in _TRANSFORM_CONTRACT_DIRECTIONS:
        raise ValueError("TransformContract.direction est invalide.")


def _validate_reversibility(
    reversible: Any,
    loss_profile: Any,
    inverse_contract_id: Any,
    losses: Any,
    notes: Any,
) -> tuple[str, ...]:
    """Validate the schema fields and cross-rules of a reversibility object."""
    _require_boolean(reversible, "Reversibility.reversible")
    profile = _require_string(loss_profile, "Reversibility.loss_profile")
    if profile not in _REVERSIBILITY_LOSS_PROFILES:
        raise ValueError("Reversibility.loss_profile est invalide.")

    if inverse_contract_id is not None:
        inverse_contract_id = _require_string(
            inverse_contract_id, "Reversibility.inverse_contract_id"
        )
        if not 1 <= len(inverse_contract_id) <= 200:
            raise ValueError(
                "Reversibility.inverse_contract_id doit contenir de 1 à 200 caractères."
            )

    loss_values = _strings(losses)
    if any(not 1 <= len(loss) <= 300 for loss in loss_values):
        raise ValueError(
            "Chaque Reversibility.losses doit contenir de 1 à 300 caractères."
        )

    if notes is not None:
        notes = _require_string(notes, "Reversibility.notes")
        if len(notes) > 2000:
            raise ValueError("Reversibility.notes dépasse 2000 caractères.")

    if reversible and inverse_contract_id is None:
        raise ValueError("Une réversibilité exacte doit déclarer inverse_contract_id.")
    if reversible and profile != "none":
        raise ValueError("Une réversibilité exacte doit utiliser loss_profile=none.")
    if not reversible and profile == "none":
        raise ValueError("Une opération irréversible ne peut pas utiliser loss_profile=none.")
    if profile in {"known_loss", "lossy"} and not loss_values:
        raise ValueError("Les profils known_loss et lossy exigent au moins une perte.")
    if profile == "none" and loss_values:
        raise ValueError("loss_profile=none ne peut pas déclarer de pertes.")
    return loss_values


def _validate_execution_output_policy(value: Any) -> str:
    """Validate the required output policy from the execution schema enum."""
    policy = _require_string(value, "ExecutionProfile.output_policy")
    if policy not in _EXECUTION_OUTPUT_POLICIES:
        raise ValueError("ExecutionProfile.output_policy est invalide.")
    return policy


def _validate_requirement_access(value: Any, field_name: str) -> str:
    """Validate a network/GPU requirement against the schema enum."""
    requirement = _require_string(value, field_name)
    if requirement not in _REQUIREMENT_ACCESS_LEVELS:
        raise ValueError(f"{field_name} doit être not_required, optional ou required.")
    return requirement


def _validate_artifact_owner_policy(
    owner: Any, locked: Any, overwrite_policy: Any
) -> None:
    owner_value = _require_string(owner, "Artifact.owner")
    policy_value = _require_string(overwrite_policy, "Artifact.overwrite_policy")
    _require_boolean(locked, "Artifact.locked")
    if owner_value not in _ARTIFACT_OWNERS:
        raise ValueError("Artifact.owner contient une valeur inconnue.")
    if policy_value not in _ARTIFACT_OVERWRITE_POLICIES:
        raise ValueError("Artifact.overwrite_policy contient une valeur inconnue.")
    if owner_value == "human":
        if locked is not True:
            raise ValueError("Un Artifact détenu par human doit être verrouillé.")
        if policy_value != "never":
            raise ValueError("Un Artifact détenu par human doit utiliser overwrite_policy=never.")


def _validate_artifact_header(
    schema_version: Any,
    artifact_id: Any,
    kind: Any,
    media_type: Any,
    format: Any,
    uri: Any,
) -> None:
    schema_value = _require_string(schema_version, "Artifact.schema_version")
    if schema_value != SCHEMA_VERSION:
        raise ValueError("Version de schéma Artifact non prise en charge.")
    for field_name, value, maximum in (
        ("artifact_id", artifact_id, 200),
        ("kind", kind, 160),
        ("media_type", media_type, 200),
        ("format", format, 80),
    ):
        text = _require_string(value, f"Artifact.{field_name}")
        if not text or len(text) > maximum:
            raise ValueError(
                f"Artifact.{field_name} doit être une chaîne non vide d'au plus {maximum} caractères."
            )
    uri_value = _require_string(uri, "Artifact.uri")
    if not uri_value:
        raise ValueError("Artifact.uri doit être une chaîne non vide.")


def _require_sha256(value: Any, field_name: str) -> str:
    value = _require_string(value, field_name)
    if _SHA256_RE.fullmatch(value) is None:
        raise ValueError(f"{field_name} doit être une empreinte SHA-256 hexadécimale.")
    return value


def _integer_value(value: Any, field_name: str, *, minimum: int) -> int:
    """Validate an integer-valued JSON number and return its int form."""
    if type(value) is int:
        if value < minimum:
            raise ValueError(
                f"{field_name} doit être un entier supérieur ou égal à {minimum}."
            )
        return value
    if (
        type(value) is not float
        or not math.isfinite(value)
        or not value.is_integer()
        or value < minimum
    ):
        raise ValueError(
            f"{field_name} doit être un entier supérieur ou égal à {minimum}."
        )
    return int(value)


def _optional_integer(
    data: Mapping[str, Any], field_name: str, *, minimum: int
) -> int | None:
    """Return None only when absent; explicit null remains invalid."""
    if field_name not in data:
        return None
    return _integer_value(data[field_name], field_name, minimum=minimum)


def _nonnegative_number_value(value: Any, field_name: str) -> int | float:
    """Validate a finite, non-negative JSON integer or floating-point value."""
    if type(value) not in (int, float) or value < 0:
        raise ValueError(f"{field_name} doit être un nombre positif ou nul.")
    # Integers are finite by definition; checking them through math.isfinite
    # could first coerce a very large integer to float and overflow.
    if type(value) is float and not math.isfinite(value):
        raise ValueError(f"{field_name} doit être fini.")
    return value


def _optional_nonnegative_number(
    data: Mapping[str, Any], field_name: str
) -> int | float | None:
    """Return None only when absent; explicit null remains invalid."""
    if field_name not in data:
        return None
    return _nonnegative_number_value(data[field_name], field_name)


def _validate_provenance_fields(
    origin: Any,
    source_artifact_ids: Any,
    transform_run_id: Any,
    source_uri: Any,
    imported_at: Any,
    content_hash_algorithm: Any,
) -> tuple[str, ...]:
    """Validate Provenance's declared scalar fields and return canonical IDs."""
    origin_value = _require_string(origin, "Provenance.origin")
    if origin_value not in _PROVENANCE_ORIGINS:
        raise ValueError("Provenance.origin est invalide.")

    source_ids = _strings(source_artifact_ids)
    if any(not 1 <= len(item) <= 200 for item in source_ids):
        raise ValueError(
            "Chaque Provenance.source_artifact_ids doit contenir de 1 à 200 caractères."
        )
    if len(set(source_ids)) != len(source_ids):
        raise ValueError("Provenance.source_artifact_ids ne peut pas contenir de doublons.")

    if transform_run_id is not None:
        run_id = _require_string(transform_run_id, "Provenance.transform_run_id")
        if not 1 <= len(run_id) <= 200:
            raise ValueError(
                "Provenance.transform_run_id doit contenir de 1 à 200 caractères."
            )

    for field_name, value in (
        ("source_uri", source_uri),
        ("imported_at", imported_at),
    ):
        if value is not None and not _require_string(
            value, f"Provenance.{field_name}"
        ):
            raise ValueError(f"Provenance.{field_name} ne peut pas être vide.")

    if content_hash_algorithm is not None:
        algorithm = _require_string(
            content_hash_algorithm, "Provenance.content_hash_algorithm"
        )
        if algorithm != "sha256":
            raise ValueError("Provenance.content_hash_algorithm doit être sha256.")

    return source_ids


@dataclass(frozen=True, slots=True)
class Provenance:
    origin: str = "unknown"
    source_artifact_ids: tuple[str, ...] = ()
    transform_run_id: str | None = None
    source_uri: str | None = None
    imported_at: str | None = None
    content_hash_algorithm: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "source_artifact_ids",
            _validate_provenance_fields(
                self.origin,
                self.source_artifact_ids,
                self.transform_run_id,
                self.source_uri,
                self.imported_at,
                self.content_hash_algorithm,
            ),
        )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "Provenance":
        data = _mapping(value)
        if set(data).difference(_PROVENANCE_MAPPING_FIELDS):
            raise ValueError("Artifact.provenance contient un champ inconnu.")
        if "source_artifact_ids" not in data:
            raise ValueError("Provenance.source_artifact_ids est obligatoire.")
        for field_name in (
            "transform_run_id",
            "source_uri",
            "imported_at",
            "content_hash_algorithm",
        ):
            if field_name in data and data[field_name] is None:
                raise ValueError(f"Provenance.{field_name} ne peut pas être null.")
        return cls(
            origin=data.get("origin", "unknown"),
            source_artifact_ids=data["source_artifact_ids"],
            transform_run_id=data.get("transform_run_id"),
            source_uri=data.get("source_uri"),
            imported_at=data.get("imported_at"),
            content_hash_algorithm=data.get("content_hash_algorithm"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "origin": self.origin,
            "source_artifact_ids": list(self.source_artifact_ids),
        }
        for key in ("transform_run_id", "source_uri", "imported_at", "content_hash_algorithm"):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        return result


@dataclass(frozen=True, slots=True)
class Artifact:
    schema_version: str
    artifact_id: str
    kind: str
    media_type: str
    format: str
    uri: str
    owner: str
    locked: bool
    overwrite_policy: str
    created_at: str
    provenance: Provenance
    size_bytes: int | None = None
    sha256: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)
    extensions: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.provenance, Provenance):
            raise ValueError("Artifact.provenance doit être une instance de Provenance.")
        object.__setattr__(
            self,
            "created_at",
            _require_string(self.created_at, "Artifact.created_at"),
        )
        object.__setattr__(self, "metadata", _mapping(self.metadata))
        object.__setattr__(
            self,
            "extensions",
            _namespaced_extensions(self.extensions, "Artifact.extensions"),
        )
        _validate_artifact_header(
            self.schema_version,
            self.artifact_id,
            self.kind,
            self.media_type,
            self.format,
            self.uri,
        )
        _validate_artifact_owner_policy(
            self.owner, self.locked, self.overwrite_policy
        )
        if self.size_bytes is not None:
            object.__setattr__(
                self,
                "size_bytes",
                _integer_value(self.size_bytes, "Artifact.size_bytes", minimum=0),
            )
        if self.sha256 is not None:
            object.__setattr__(
                self, "sha256", _require_sha256(self.sha256, "Artifact.sha256")
            )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "Artifact":
        data = _mapping(value)
        if set(data).difference(_ARTIFACT_MAPPING_FIELDS):
            raise ValueError("Artifact contient un champ inconnu.")
        return cls(
            schema_version=data["schema_version"],
            artifact_id=data["artifact_id"],
            kind=data["kind"],
            media_type=data["media_type"],
            format=data["format"],
            uri=data["uri"],
            owner=data["owner"],
            locked=data["locked"],
            overwrite_policy=data["overwrite_policy"],
            created_at=data["created_at"],
            provenance=Provenance.from_dict(data["provenance"]),
            size_bytes=_optional_integer(data, "size_bytes", minimum=0),
            sha256=(
                _require_sha256(data["sha256"], "Artifact.sha256")
                if "sha256" in data
                else None
            ),
            metadata=_mapping(data.get("metadata", {})),
            extensions=_namespaced_extensions(
                data.get("extensions", {}), "Artifact.extensions"
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "schema_version": self.schema_version,
            "artifact_id": self.artifact_id,
            "kind": self.kind,
            "media_type": self.media_type,
            "format": self.format,
            "uri": self.uri,
            "owner": self.owner,
            "locked": self.locked,
            "overwrite_policy": self.overwrite_policy,
            "created_at": self.created_at,
            "provenance": self.provenance.to_dict(),
        }
        for key in ("size_bytes", "sha256"):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        if self.metadata:
            result["metadata"] = dict(self.metadata)
        if self.extensions:
            result["extensions"] = dict(self.extensions)
        return result


@dataclass(frozen=True, slots=True)
class PluginRef:
    plugin_id: str
    version: str
    entrypoint: str | None = None

    def __post_init__(self) -> None:
        plugin_id = _require_string(self.plugin_id, "PluginRef.plugin_id")
        if not 1 <= len(plugin_id) <= 160:
            raise ValueError("PluginRef.plugin_id doit contenir de 1 à 160 caractères.")
        version = _require_string(self.version, "PluginRef.version")
        if not 1 <= len(version) <= 80:
            raise ValueError("PluginRef.version doit contenir de 1 à 80 caractères.")
        if self.entrypoint is not None:
            entrypoint = _require_string(self.entrypoint, "PluginRef.entrypoint")
            if not 1 <= len(entrypoint) <= 300:
                raise ValueError("PluginRef.entrypoint doit contenir de 1 à 300 caractères.")

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PluginRef":
        data = _closed_mapping(value, "PluginRef", _PLUGIN_REF_MAPPING_FIELDS)
        if "entrypoint" in data and data["entrypoint"] is None:
            raise ValueError("PluginRef.entrypoint ne peut pas être null.")
        return cls(
            plugin_id=data["plugin_id"],
            version=data["version"],
            entrypoint=data.get("entrypoint"),
        )

    def to_dict(self) -> dict[str, Any]:
        result = {"plugin_id": self.plugin_id, "version": self.version}
        if self.entrypoint is not None:
            result["entrypoint"] = self.entrypoint
        return result


@dataclass(frozen=True, slots=True)
class ArtifactPort:
    port_id: str
    kinds: tuple[str, ...]
    role: str | None = None
    media_types: tuple[str, ...] = ()
    formats: tuple[str, ...] = ()
    min_artifacts: int = 1
    max_artifacts: int | None = None
    optional: bool = False

    def __post_init__(self) -> None:
        port_id = _require_string(self.port_id, "ArtifactPort.port_id")
        if not 1 <= len(port_id) <= 120:
            raise ValueError("ArtifactPort.port_id doit contenir de 1 à 120 caractères.")
        object.__setattr__(self, "port_id", port_id)

        kinds = _strings(self.kinds)
        if not kinds:
            raise ValueError("ArtifactPort.kinds doit contenir au moins une valeur.")
        if any(not 1 <= len(kind) <= 160 for kind in kinds):
            raise ValueError("Chaque ArtifactPort.kind doit contenir de 1 à 160 caractères.")
        if len(set(kinds)) != len(kinds):
            raise ValueError("ArtifactPort.kinds ne peut pas contenir de doublons.")
        object.__setattr__(self, "kinds", kinds)

        if self.role is not None:
            role = _require_string(self.role, "ArtifactPort.role")
            if len(role) > 200:
                raise ValueError("ArtifactPort.role dépasse 200 caractères.")
            object.__setattr__(self, "role", role)

        for field_name, maximum_length in (("media_types", 200), ("formats", 80)):
            values = _strings(getattr(self, field_name))
            if any(not 1 <= len(value) <= maximum_length for value in values):
                raise ValueError(
                    f"Chaque ArtifactPort.{field_name} doit contenir de 1 à "
                    f"{maximum_length} caractères."
                )
            if len(set(values)) != len(values):
                raise ValueError(f"ArtifactPort.{field_name} ne peut pas contenir de doublons.")
            object.__setattr__(self, field_name, values)

        _require_boolean(self.optional, "ArtifactPort.optional")
        object.__setattr__(
            self,
            "min_artifacts",
            _integer_value(
                self.min_artifacts,
                "ArtifactPort.min_artifacts",
                minimum=1,
            ),
        )
        if self.max_artifacts is not None:
            object.__setattr__(
                self,
                "max_artifacts",
                _integer_value(
                    self.max_artifacts,
                    "ArtifactPort.max_artifacts",
                    minimum=1,
                ),
            )
            if self.max_artifacts < self.min_artifacts:
                raise ValueError(
                    "ArtifactPort.max_artifacts doit être supérieur ou égal à min_artifacts."
                )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ArtifactPort":
        data = _closed_mapping(value, "ArtifactPort", _ARTIFACT_PORT_MAPPING_FIELDS)
        for field_name in ("role", "media_types", "formats"):
            if field_name in data and data[field_name] is None:
                raise ValueError(f"ArtifactPort.{field_name} ne peut pas être null.")
        minimum = _optional_integer(data, "min_artifacts", minimum=1)
        maximum = data.get("max_artifacts")
        if maximum is not None:
            maximum = _integer_value(maximum, "ArtifactPort.max_artifacts", minimum=1)
        return cls(
            port_id=_require_string(data["port_id"], "ArtifactPort.port_id"),
            kinds=_strings(data["kinds"]),
            role=data.get("role"),
            media_types=_strings(data.get("media_types", ())),
            formats=_strings(data.get("formats", ())),
            min_artifacts=1 if minimum is None else minimum,
            max_artifacts=maximum,
            optional=data.get("optional", False),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "port_id": self.port_id,
            "kinds": list(self.kinds),
            "min_artifacts": self.min_artifacts,
            "optional": self.optional,
        }
        if self.role is not None:
            result["role"] = self.role
        if self.media_types:
            result["media_types"] = list(self.media_types)
        if self.formats:
            result["formats"] = list(self.formats)
        if self.max_artifacts is not None:
            result["max_artifacts"] = self.max_artifacts
        return result


@dataclass(frozen=True, slots=True)
class PluginRequirement:
    name: str
    version_constraint: str | None = None
    optional: bool = False
    purpose: str | None = None

    def __post_init__(self) -> None:
        name = _require_string(self.name, "PluginRequirement.name")
        if not name or len(name) > 160:
            raise ValueError("PluginRequirement.name doit contenir de 1 à 160 caractères.")
        if self.version_constraint is not None:
            version_constraint = _require_string(
                self.version_constraint, "PluginRequirement.version_constraint"
            )
            if len(version_constraint) > 200:
                raise ValueError("PluginRequirement.version_constraint dépasse 200 caractères.")
        if self.purpose is not None:
            purpose = _require_string(self.purpose, "PluginRequirement.purpose")
            if len(purpose) > 1000:
                raise ValueError("PluginRequirement.purpose dépasse 1000 caractères.")
        _require_boolean(self.optional, "PluginRequirement.optional")

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PluginRequirement":
        data = _closed_mapping(
            value, "PluginRequirement", _PLUGIN_REQUIREMENT_MAPPING_FIELDS
        )
        for field_name in ("version_constraint", "purpose"):
            if field_name in data and data[field_name] is None:
                raise ValueError(f"PluginRequirement.{field_name} ne peut pas être null.")
        return cls(
            name=data["name"],
            version_constraint=data.get("version_constraint"),
            optional=data.get("optional", False),
            purpose=data.get("purpose"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"name": self.name, "optional": self.optional}
        if self.version_constraint is not None:
            result["version_constraint"] = self.version_constraint
        if self.purpose is not None:
            result["purpose"] = self.purpose
        return result


@dataclass(frozen=True, slots=True)
class Requirements:
    capabilities: tuple[str, ...] = ()
    packages: tuple[PluginRequirement, ...] = ()
    network: str = "not_required"
    gpu: str = "not_required"
    minimum_memory_mb: int | None = None
    notes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if type(self.packages) not in (list, tuple):
            raise ValueError(
                "Requirements.packages doit être une liste ou un tuple de PluginRequirement."
            )
        if any(type(package) is not PluginRequirement for package in self.packages):
            raise ValueError(
                "Requirements.packages doit contenir uniquement des PluginRequirement exacts."
            )
        object.__setattr__(self, "packages", tuple(self.packages))
        object.__setattr__(
            self,
            "network",
            _validate_requirement_access(self.network, "Requirements.network"),
        )
        object.__setattr__(
            self,
            "gpu",
            _validate_requirement_access(self.gpu, "Requirements.gpu"),
        )
        if type(self.capabilities) not in (list, tuple):
            raise ValueError(
                "Requirements.capabilities doit être une liste ou un tuple de chaînes."
            )
        if any(
            type(capability) is not str
            or not capability
            or len(capability) > 160
            for capability in self.capabilities
        ):
            raise ValueError(
                "Requirements.capabilities contient une chaîne invalide."
            )
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError(
                "Requirements.capabilities ne peut pas contenir de doublons."
            )
        object.__setattr__(self, "capabilities", tuple(self.capabilities))
        object.__setattr__(self, "notes", _requirements_notes(self.notes))
        if self.minimum_memory_mb is not None:
            object.__setattr__(
                self,
                "minimum_memory_mb",
                _integer_value(
                    self.minimum_memory_mb,
                    "Requirements.minimum_memory_mb",
                    minimum=128,
                ),
            )

    @classmethod
    def from_dict(
        cls, value: Mapping[str, Any] | _UnsetValue = _UNSET
    ) -> "Requirements":
        if value is _UNSET:
            return cls()
        data = _closed_mapping(value, "Requirements", _REQUIREMENTS_MAPPING_FIELDS)
        package_values = data.get("packages", [])
        if type(package_values) not in (list, tuple):
            raise ValueError("Requirements.packages doit être une liste ou un tuple.")
        packages = tuple(PluginRequirement.from_dict(item) for item in package_values)
        return cls(
            capabilities=data.get("capabilities", []),
            packages=packages,
            network=data.get("network", "not_required"),
            gpu=data.get("gpu", "not_required"),
            minimum_memory_mb=_optional_integer(
                data, "minimum_memory_mb", minimum=128
            ),
            notes=data.get("notes", []),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "capabilities": list(self.capabilities),
            "packages": [package.to_dict() for package in self.packages],
            "network": self.network,
            "gpu": self.gpu,
        }
        if self.minimum_memory_mb is not None:
            result["minimum_memory_mb"] = self.minimum_memory_mb
        if self.notes:
            result["notes"] = list(self.notes)
        return result


@dataclass(frozen=True, slots=True)
class CostProfile:
    estimated_seconds: int | float | None = None
    peak_memory_mb: int | None = None
    external_cost_minor_units: int | None = None
    currency: str | None = None
    estimate_basis: str | None = None

    def __post_init__(self) -> None:
        if self.currency is not None:
            currency = _require_string(self.currency, "CostProfile.currency")
            if re.fullmatch(r"[A-Z]{3}", currency) is None:
                raise ValueError(
                    "CostProfile.currency doit être un code de trois lettres majuscules."
                )
            object.__setattr__(self, "currency", currency)
        if self.estimate_basis is not None:
            estimate_basis = _require_string(
                self.estimate_basis, "CostProfile.estimate_basis"
            )
            if len(estimate_basis) > 1000:
                raise ValueError("CostProfile.estimate_basis dépasse 1000 caractères.")
            object.__setattr__(self, "estimate_basis", estimate_basis)
        if self.estimated_seconds is not None:
            object.__setattr__(
                self,
                "estimated_seconds",
                _nonnegative_number_value(
                    self.estimated_seconds, "CostProfile.estimated_seconds"
                ),
            )
        for field_name in ("peak_memory_mb", "external_cost_minor_units"):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(
                    self,
                    field_name,
                    _integer_value(
                        value,
                        f"CostProfile.{field_name}",
                        minimum=0,
                    ),
                )

    @classmethod
    def from_dict(
        cls, value: Mapping[str, Any] | _UnsetValue = _UNSET
    ) -> "CostProfile":
        if value is _UNSET:
            return cls()
        data = _closed_mapping(value, "CostProfile", _COST_PROFILE_MAPPING_FIELDS)
        for field_name in ("currency", "estimate_basis"):
            if field_name in data and data[field_name] is None:
                raise ValueError(f"CostProfile.{field_name} ne peut pas être null.")
        return cls(
            estimated_seconds=_optional_nonnegative_number(
                data, "estimated_seconds"
            ),
            peak_memory_mb=_optional_integer(
                data, "peak_memory_mb", minimum=0
            ),
            external_cost_minor_units=_optional_integer(
                data, "external_cost_minor_units", minimum=0
            ),
            currency=data.get("currency"),
            estimate_basis=data.get("estimate_basis"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key in (
            "estimated_seconds",
            "peak_memory_mb",
            "external_cost_minor_units",
            "currency",
            "estimate_basis",
        ):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        return result


@dataclass(frozen=True, slots=True)
class Reversibility:
    reversible: bool
    loss_profile: str
    inverse_contract_id: str | None = None
    losses: tuple[str, ...] = ()
    notes: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "losses",
            _validate_reversibility(
                self.reversible,
                self.loss_profile,
                self.inverse_contract_id,
                self.losses,
                self.notes,
            ),
        )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "Reversibility":
        data = _closed_mapping(value, "Reversibility", _REVERSIBILITY_MAPPING_FIELDS)
        for field_name in ("inverse_contract_id", "notes"):
            if field_name in data and data[field_name] is None:
                raise ValueError(f"Reversibility.{field_name} ne peut pas être null.")
        return cls(
            reversible=data["reversible"],
            loss_profile=data["loss_profile"],
            inverse_contract_id=data.get("inverse_contract_id"),
            losses=data.get("losses", ()),
            notes=data.get("notes"),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "reversible": self.reversible,
            "loss_profile": self.loss_profile,
        }
        if self.inverse_contract_id is not None:
            result["inverse_contract_id"] = self.inverse_contract_id
        if self.losses:
            result["losses"] = list(self.losses)
        if self.notes is not None:
            result["notes"] = self.notes
        return result


@dataclass(frozen=True, slots=True)
class ExecutionProfile:
    deterministic: bool
    output_policy: str
    side_effects: bool
    cacheable: bool = False
    timeout_seconds: int | None = None

    def __post_init__(self) -> None:
        _require_boolean(self.deterministic, "ExecutionProfile.deterministic")
        object.__setattr__(
            self,
            "output_policy",
            _validate_execution_output_policy(self.output_policy),
        )
        _require_boolean(self.side_effects, "ExecutionProfile.side_effects")
        _require_boolean(self.cacheable, "ExecutionProfile.cacheable")
        if self.timeout_seconds is not None:
            object.__setattr__(
                self,
                "timeout_seconds",
                _integer_value(
                    self.timeout_seconds,
                    "ExecutionProfile.timeout_seconds",
                    minimum=1,
                ),
            )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ExecutionProfile":
        data = _closed_mapping(
            value, "ExecutionProfile", _EXECUTION_PROFILE_MAPPING_FIELDS
        )
        return cls(
            deterministic=data["deterministic"],
            output_policy=data["output_policy"],
            side_effects=data["side_effects"],
            cacheable=data.get("cacheable", False),
            timeout_seconds=_optional_integer(
                data, "timeout_seconds", minimum=1
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "deterministic": self.deterministic,
            "output_policy": self.output_policy,
            "side_effects": self.side_effects,
            "cacheable": self.cacheable,
        }
        if self.timeout_seconds is not None:
            result["timeout_seconds"] = self.timeout_seconds
        return result


@dataclass(frozen=True, slots=True)
class TransformContract:
    schema_version: str
    contract_id: str
    version: str
    plugin: PluginRef
    direction: str
    inputs: tuple[ArtifactPort, ...]
    outputs: tuple[ArtifactPort, ...]
    capabilities: tuple[str, ...]
    reversibility: Reversibility
    execution: ExecutionProfile
    description: str | None = None
    requirements: Requirements = field(default_factory=Requirements)
    cost_profile: CostProfile = field(default_factory=CostProfile)
    parameter_schema_uri: str | None = None
    extensions: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        expected_objects = (
            ("plugin", PluginRef),
            ("reversibility", Reversibility),
            ("execution", ExecutionProfile),
            ("requirements", Requirements),
            ("cost_profile", CostProfile),
        )
        for field_name, expected_type in expected_objects:
            if not isinstance(getattr(self, field_name), expected_type):
                raise ValueError(
                    f"TransformContract.{field_name} doit être une instance de "
                    f"{expected_type.__name__}."
                )
        _validate_transform_contract_header(
            self.schema_version,
            self.contract_id,
            self.version,
            self.direction,
        )
        for field_name in ("inputs", "outputs"):
            object.__setattr__(
                self,
                field_name,
                _transform_contract_ports(
                    getattr(self, field_name), f"TransformContract.{field_name}"
                ),
            )
        object.__setattr__(
            self,
            "capabilities",
            _transform_contract_capabilities(self.capabilities),
        )
        if self.description is not None:
            description = _require_string(
                self.description, "TransformContract.description"
            )
            if len(description) > 10000:
                raise ValueError("TransformContract.description dépasse 10000 caractères.")
        if self.parameter_schema_uri is not None:
            _require_string(
                self.parameter_schema_uri, "TransformContract.parameter_schema_uri"
            )
        object.__setattr__(
            self,
            "extensions",
            _namespaced_extensions(
                self.extensions, "TransformContract.extensions"
            ),
        )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "TransformContract":
        data = _closed_mapping(
            value, "TransformContract", _TRANSFORM_CONTRACT_MAPPING_FIELDS
        )
        for field_name in ("description", "parameter_schema_uri"):
            if field_name in data and data[field_name] is None:
                raise ValueError(f"TransformContract.{field_name} ne peut pas être null.")
        return cls(
            schema_version=data["schema_version"],
            contract_id=data["contract_id"],
            version=data["version"],
            plugin=PluginRef.from_dict(data["plugin"]),
            direction=data["direction"],
            inputs=_transform_contract_ports_from_dict(
                data.get("inputs", _UNSET), "TransformContract.inputs"
            ),
            outputs=_transform_contract_ports_from_dict(
                data.get("outputs", _UNSET), "TransformContract.outputs"
            ),
            capabilities=data["capabilities"],
            reversibility=Reversibility.from_dict(data["reversibility"]),
            execution=ExecutionProfile.from_dict(data["execution"]),
            description=data.get("description"),
            requirements=Requirements.from_dict(data.get("requirements", _UNSET)),
            cost_profile=CostProfile.from_dict(data.get("cost_profile", _UNSET)),
            parameter_schema_uri=data.get("parameter_schema_uri"),
            extensions=_namespaced_extensions(
                data.get("extensions", {}), "TransformContract.extensions"
            ),
        )

    @property
    def plugin_id(self) -> str:
        return self.plugin.plugin_id

    @property
    def plugin_version(self) -> str:
        return self.plugin.version

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "schema_version": self.schema_version,
            "contract_id": self.contract_id,
            "version": self.version,
            "plugin": self.plugin.to_dict(),
            "direction": self.direction,
            "inputs": [port.to_dict() for port in self.inputs],
            "outputs": [port.to_dict() for port in self.outputs],
            "capabilities": list(self.capabilities),
            "requirements": self.requirements.to_dict(),
            "cost_profile": self.cost_profile.to_dict(),
            "reversibility": self.reversibility.to_dict(),
            "execution": self.execution.to_dict(),
        }
        if self.description is not None:
            result["description"] = self.description
        if self.parameter_schema_uri is not None:
            result["parameter_schema_uri"] = self.parameter_schema_uri
        if self.extensions:
            result["extensions"] = dict(self.extensions)
        return result


@dataclass(frozen=True, slots=True)
class PluginDescriptor:
    plugin_id: str
    version: str
    capabilities: tuple[str, ...] = ()
    entrypoint: str | None = None
    enabled: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "plugin_id",
            _require_string(self.plugin_id, "PluginDescriptor.plugin_id"),
        )
        object.__setattr__(
            self,
            "version",
            _require_string(self.version, "PluginDescriptor.version"),
        )
        object.__setattr__(self, "capabilities", _strings(self.capabilities))
        if self.entrypoint is not None:
            object.__setattr__(
                self,
                "entrypoint",
                _require_string(self.entrypoint, "PluginDescriptor.entrypoint"),
            )
        _require_boolean(self.enabled, "PluginDescriptor.enabled")
        object.__setattr__(self, "metadata", _mapping(self.metadata))

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "PluginDescriptor":
        data = _closed_mapping(
            value, "PluginDescriptor", _PLUGIN_DESCRIPTOR_MAPPING_FIELDS
        )
        return cls(
            plugin_id=data["plugin_id"],
            version=data["version"],
            capabilities=data.get("capabilities", []),
            entrypoint=data.get("entrypoint"),
            enabled=data.get("enabled", True),
            metadata=data.get("metadata", {}),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "plugin_id": self.plugin_id,
            "version": self.version,
            "capabilities": list(self.capabilities),
            "enabled": self.enabled,
        }
        if self.entrypoint:
            result["entrypoint"] = self.entrypoint
        if self.metadata:
            result["metadata"] = dict(self.metadata)
        return result


@dataclass(frozen=True, slots=True)
class ResourcePolicy:
    max_memory_mb: int = 8192
    max_cpu_threads: int | None | _UnsetValue = field(default=_UNSET, repr=False)
    allow_network: bool = False
    allow_gpu: bool = False
    max_external_cost_minor_units: int = 0
    currency: str | None | _UnsetValue = field(default=_UNSET, repr=False)
    route_priorities: tuple[str, ...] = DEFAULT_ROUTE_PRIORITIES

    @classmethod
    def from_dict(cls, value: Mapping[str, Any] | None) -> "ResourcePolicy":
        if value is None:
            # A missing policy is the planner's historical default. Manifest
            # parsing distinguishes an absent key from an explicit JSON null.
            return cls()
        if not isinstance(value, Mapping):
            raise ValueError("La politique de ressources doit être un objet.")
        data = dict(value)
        if set(data) - _RESOURCE_POLICY_KEYS:
            raise ValueError("La politique de ressources contient un champ inconnu.")

        def exact_integer(name: str, default: int, minimum: int, maximum: int | None = None) -> int:
            if name not in data:
                return default
            item = data[name]
            if type(item) is not int or item < minimum or (maximum is not None and item > maximum):
                raise ValueError("La politique de ressources contient un entier invalide.")
            return item

        def exact_boolean(name: str, default: bool) -> bool:
            if name not in data:
                return default
            item = data[name]
            if type(item) is not bool:
                raise ValueError("La politique de ressources contient un booléen invalide.")
            return item

        kwargs: dict[str, Any] = {
            "max_memory_mb": exact_integer("max_memory_mb", 8192, 128),
            "allow_network": exact_boolean("allow_network", False),
            "allow_gpu": exact_boolean("allow_gpu", False),
            "max_external_cost_minor_units": exact_integer(
                "max_external_cost_minor_units", 0, 0
            ),
        }
        if "max_cpu_threads" in data:
            kwargs["max_cpu_threads"] = exact_integer("max_cpu_threads", 1, 1, 128)
        if "currency" in data:
            kwargs["currency"] = data["currency"]
        if "route_priorities" in data:
            priorities_value = data["route_priorities"]
            if (
                type(priorities_value) is not list
                or not priorities_value
                or len(priorities_value) > len(ROUTE_PRIORITY_METRICS)
                or any(type(item) is not str or item not in ROUTE_PRIORITY_METRICS for item in priorities_value)
                or len(set(priorities_value)) != len(priorities_value)
            ):
                raise ValueError("La liste des priorités de route est invalide.")
            kwargs["route_priorities"] = tuple(priorities_value)
        return cls(**kwargs)

    def __post_init__(self) -> None:
        if type(self.max_memory_mb) is not int or self.max_memory_mb < 128:
            raise ValueError("max_memory_mb doit être un entier supérieur ou égal à 128.")
        if self.max_cpu_threads is _UNSET:
            object.__setattr__(self, "max_cpu_threads", None)
        elif type(self.max_cpu_threads) is not int or not 1 <= self.max_cpu_threads <= 128:
            raise ValueError("max_cpu_threads doit être un entier entre 1 et 128.")
        if type(self.allow_network) is not bool:
            raise ValueError("allow_network doit être un booléen.")
        if type(self.allow_gpu) is not bool:
            raise ValueError("allow_gpu doit être un booléen.")
        if (
            type(self.max_external_cost_minor_units) is not int
            or self.max_external_cost_minor_units < 0
        ):
            raise ValueError("max_external_cost_minor_units doit être un entier positif ou nul.")
        if self.currency is _UNSET:
            object.__setattr__(self, "currency", None)
        elif type(self.currency) is not str or re.fullmatch(r"[A-Z]{3}", self.currency) is None:
            raise ValueError("currency doit être un code de trois lettres majuscules.")
        priorities = self.route_priorities
        if (
            type(priorities) is not tuple
            or not priorities
            or len(priorities) > len(ROUTE_PRIORITY_METRICS)
            or any(type(item) is not str or item not in ROUTE_PRIORITY_METRICS for item in priorities)
            or len(set(priorities)) != len(priorities)
        ):
            raise ValueError("La liste des priorités de route est invalide.")

    @classmethod
    def from_manifest(cls, manifest: Mapping[str, Any]) -> "ResourcePolicy":
        if "resource_policy" not in manifest:
            return cls()
        value = manifest["resource_policy"]
        if not isinstance(value, Mapping):
            raise ValueError("resource_policy doit être un objet lorsqu'il est présent.")
        return cls.from_dict(value)

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "max_memory_mb": self.max_memory_mb,
            "allow_network": self.allow_network,
            "allow_gpu": self.allow_gpu,
            "max_external_cost_minor_units": self.max_external_cost_minor_units,
        }
        if self.max_cpu_threads is not None:
            result["max_cpu_threads"] = self.max_cpu_threads
        if self.currency is not None:
            result["currency"] = self.currency
        if self.route_priorities != DEFAULT_ROUTE_PRIORITIES:
            result["route_priorities"] = list(self.route_priorities)
        return result


@dataclass(frozen=True, slots=True)
class ArtifactTarget:
    kind: str
    media_type: str | None | _UnsetValue = field(default=_UNSET, repr=False)
    format: str | None | _UnsetValue = field(default=_UNSET, repr=False)
    role: str | None | _UnsetValue = field(default=_UNSET, repr=False)
    required_capabilities: tuple[str, ...] | _UnsetValue = field(default=_UNSET, repr=False)

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ArtifactTarget":
        if not isinstance(value, Mapping):
            raise ValueError("La cible d'artefact doit être un objet.")
        allowed = {"kind", "media_type", "format", "role", "required_capabilities"}
        if any(type(key) is not str for key in value) or set(value) - allowed:
            raise ValueError("La cible d'artefact contient des champs inconnus.")
        if "kind" not in value:
            raise ValueError("kind est obligatoire pour une cible d'artefact.")

        kwargs: dict[str, Any] = {"kind": value["kind"]}
        for key in ("media_type", "format", "role"):
            if key in value:
                kwargs[key] = value[key]
        if "required_capabilities" in value:
            capabilities = value["required_capabilities"]
            if type(capabilities) is not list:
                raise ValueError("required_capabilities doit être une liste de chaînes.")
            kwargs["required_capabilities"] = tuple(capabilities)
        return cls(**kwargs)

    def __post_init__(self) -> None:
        limits = {"kind": 160, "media_type": 200, "format": 80, "role": 160}
        for name, maximum in limits.items():
            value = getattr(self, name)
            if name != "kind" and value is _UNSET:
                object.__setattr__(self, name, None)
                continue
            if type(value) is not str or len(value) > maximum or (name != "role" and not value):
                raise ValueError(f"{name} doit être une chaîne conforme à sa longueur autorisée.")

        capabilities = self.required_capabilities
        if capabilities is _UNSET:
            object.__setattr__(self, "required_capabilities", ())
            return
        if type(capabilities) is not tuple:
            raise ValueError("required_capabilities doit être un tuple de chaînes.")
        if any(type(item) is not str or not item or len(item) > 160 for item in capabilities):
            raise ValueError("required_capabilities contient une chaîne invalide.")
        if len(set(capabilities)) != len(capabilities):
            raise ValueError("required_capabilities ne peut pas contenir de doublons.")

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"kind": self.kind}
        for key in ("media_type", "format", "role"):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        if self.required_capabilities:
            result["required_capabilities"] = list(self.required_capabilities)
        return result


@dataclass(frozen=True, slots=True)
class PortMatch:
    port_id: str
    artifact_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"port_id": self.port_id, "artifact_ids": list(self.artifact_ids)}


@dataclass(frozen=True, slots=True)
class PlannedArtifact:
    artifact_id: str
    kind: str
    kind_options: tuple[str, ...]
    media_type: str | None
    format: str | None
    media_type_options: tuple[str, ...]
    format_options: tuple[str, ...]
    port_id: str
    source_contract_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "kind": self.kind,
            "kind_options": list(self.kind_options),
            "media_type": self.media_type,
            "format": self.format,
            "media_type_options": list(self.media_type_options),
            "format_options": list(self.format_options),
            "port_id": self.port_id,
            "source_contract_id": self.source_contract_id,
            "status": "planned",
        }


@dataclass(frozen=True, slots=True)
class PlanBlocker:
    code: str
    message: str
    contract_id: str | None = None
    plugin_id: str | None = None
    details: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.contract_id:
            result["contract_id"] = self.contract_id
        if self.plugin_id:
            result["plugin_id"] = self.plugin_id
        if self.details:
            result["details"] = dict(self.details)
        return result


@dataclass(frozen=True, slots=True)
class PlanStep:
    sequence: int
    contract_id: str
    contract_version: str
    plugin_id: str
    plugin_version: str
    direction: str
    input_matches: tuple[PortMatch, ...]
    outputs: tuple[PlannedArtifact, ...]
    capabilities: tuple[str, ...]
    requirements: Requirements
    cost_profile: CostProfile
    reversibility: Reversibility
    execution: ExecutionProfile
    blockers: tuple[PlanBlocker, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "plugin_id": self.plugin_id,
            "plugin_version": self.plugin_version,
            "direction": self.direction,
            "input_matches": [match.to_dict() for match in self.input_matches],
            "outputs": [item.to_dict() for item in self.outputs],
            "capabilities": list(self.capabilities),
            "requirements": self.requirements.to_dict(),
            "cost_profile": self.cost_profile.to_dict(),
            "reversibility": self.reversibility.to_dict(),
            "execution": self.execution.to_dict(),
            "blockers": [blocker.to_dict() for blocker in self.blockers],
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True, slots=True)
class PlanResult:
    status: str
    target: ArtifactTarget
    steps: tuple[PlanStep, ...]
    blockers: tuple[PlanBlocker, ...] = ()
    warnings: tuple[str, ...] = ()
    source_artifact_ids: tuple[str, ...] = ()
    selection_priorities: tuple[str, ...] = DEFAULT_ROUTE_PRIORITIES

    @property
    def ready(self) -> bool:
        return self.status == "ready"

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "target": self.target.to_dict(),
            "steps": [step.to_dict() for step in self.steps],
            "blockers": [blocker.to_dict() for blocker in self.blockers],
            "warnings": list(self.warnings),
            "source_artifact_ids": list(self.source_artifact_ids),
            "selection_priorities": list(self.selection_priorities),
        }
