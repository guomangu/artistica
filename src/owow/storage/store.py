"""Local JSON/SQLite storage for project manifests and artifact provenance.

This module stores metadata only. It never invokes a plugin or transform, and it
does not download remote artifacts. Local content is hashed incrementally so
large media files do not need to be loaded into memory.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping
from urllib.parse import unquote, urlsplit

from .errors import (
    ArtifactChangedError,
    ArtifactConflictError,
    ArtifactIntegrityError,
    InvalidRecordError,
    InvalidRunTransitionError,
    ProjectNotInitializedError,
    ProtectedArtifactError,
    UnknownArtifactError,
    UnknownCheckpointError,
    UnknownRunError,
)
from .hashing import canonical_json_bytes, sha256_file, sha256_json

_SCHEMA_VERSION = 1
_JSON_SCHEMA_VERSION = "1.0.0"
_PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")
_EXTENSION_KEY_RE = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$")
_MANIFEST_FIELDS = {
    "schema_version", "project_id", "title", "description", "created_at",
    "updated_at", "artifact_ids", "desired_outputs", "required_capabilities",
    "excluded_plugins", "human_input_policy", "checkpoint_ids",
    "transform_run_ids", "resource_policy", "extensions",
}
_ARTIFACT_FIELDS = {
    "schema_version", "artifact_id", "kind", "media_type", "format", "uri",
    "size_bytes", "sha256", "owner", "locked", "overwrite_policy",
    "created_at", "metadata", "provenance", "extensions",
}
_RUN_FIELDS = {
    "schema_version", "run_id", "project_id", "contract_id", "contract_version",
    "plugin_id", "plugin_version", "status", "input_artifact_ids",
    "output_artifact_ids", "parameter_sha256", "input_sha256", "created_at",
    "started_at", "finished_at", "checkpoint_id", "cache", "loss_report",
    "resource_usage", "failure", "extensions",
}
_RUN_STATUSES = {
    "planned", "running", "succeeded", "failed", "cancelled", "blocked",
    "stale", "skipped_cache",
}
_RUN_TRANSITIONS = {
    "planned": {"running", "blocked", "cancelled", "skipped_cache", "stale"},
    "running": {"succeeded", "failed", "blocked", "cancelled", "stale"},
    "succeeded": {"stale"},
    "failed": {"stale"},
    "blocked": {"stale"},
    "cancelled": {"stale"},
    "skipped_cache": {"stale"},
    "stale": set(),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _validate_datetime(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise InvalidRecordError(f"{label} doit être une date RFC 3339.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise InvalidRecordError(f"{label} doit être une date RFC 3339.") from exc
    if parsed.tzinfo is None:
        raise InvalidRecordError(f"{label} doit inclure son fuseau horaire.")
    return value


def _json_copy(value: Any) -> Any:
    try:
        return json.loads(canonical_json_bytes(value))
    except (TypeError, ValueError) as exc:
        raise InvalidRecordError(f"Valeur non sérialisable en JSON : {exc}") from exc


def _require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, Mapping):
        raise InvalidRecordError(f"{label} doit être un objet JSON.")
    copied = _json_copy(dict(value))
    if not isinstance(copied, dict):
        raise InvalidRecordError(f"{label} doit être un objet JSON.")
    return copied


def _check_fields(
    value: Mapping[str, Any], *, label: str, required: set[str], allowed: set[str]
) -> None:
    missing = required.difference(value)
    extra = set(value).difference(allowed)
    if missing:
        raise InvalidRecordError(f"{label}: champs requis absents : {', '.join(sorted(missing))}.")
    if extra:
        raise InvalidRecordError(f"{label}: champs inconnus : {', '.join(sorted(extra))}.")


def _check_id(value: Any, label: str, *, max_length: int = 200) -> str:
    if not isinstance(value, str) or not value or len(value) > max_length:
        raise InvalidRecordError(f"{label} doit être une chaîne de 1 à {max_length} caractères.")
    return value


def _check_unique_strings(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise InvalidRecordError(f"{label} doit être une liste de chaînes non vides.")
    if len(set(value)) != len(value):
        raise InvalidRecordError(f"{label} ne peut pas contenir de doublons.")
    return value


def _validate_extensions(value: Any, label: str) -> None:
    if not isinstance(value, dict):
        raise InvalidRecordError(f"{label} doit être un objet.")
    for key, payload in value.items():
        if not isinstance(key, str) or not _EXTENSION_KEY_RE.fullmatch(key) or not isinstance(payload, dict):
            raise InvalidRecordError(f"{label} doit utiliser des clés namespace.category avec des objets JSON.")


def _validate_resource_policy(value: Any) -> None:
    if not isinstance(value, dict):
        raise InvalidRecordError("ProjectManifest.resource_policy doit être un objet.")
    allowed = {
        "max_memory_mb", "max_cpu_threads", "allow_network", "allow_gpu",
        "max_external_cost_minor_units", "currency",
    }
    _check_fields(value, label="resource_policy", required=set(), allowed=allowed)
    for field in ("max_memory_mb", "max_cpu_threads", "max_external_cost_minor_units"):
        if field in value and (
            not isinstance(value[field], int) or isinstance(value[field], bool) or value[field] < 0
        ):
            raise InvalidRecordError(f"resource_policy.{field} doit être un entier positif ou nul.")
    if "max_memory_mb" in value and value["max_memory_mb"] < 128:
        raise InvalidRecordError("resource_policy.max_memory_mb doit être au moins 128 MB.")
    if "max_cpu_threads" in value and value["max_cpu_threads"] < 1:
        raise InvalidRecordError("resource_policy.max_cpu_threads doit être au moins 1.")
    if "max_cpu_threads" in value and value["max_cpu_threads"] > 128:
        raise InvalidRecordError("resource_policy.max_cpu_threads ne peut pas dépasser 128.")
    if "allow_network" in value and not isinstance(value["allow_network"], bool):
        raise InvalidRecordError("resource_policy.allow_network doit être booléen.")
    if "allow_gpu" in value and not isinstance(value["allow_gpu"], bool):
        raise InvalidRecordError("resource_policy.allow_gpu doit être booléen.")
    if "currency" in value and (
        not isinstance(value["currency"], str) or not re.fullmatch(r"[A-Z]{3}", value["currency"])
    ):
        raise InvalidRecordError("resource_policy.currency doit être un code devise ISO à trois lettres.")


class ProjectStore:
    """Persistent local registry for one OWOW project.

    The versioned ``project-manifest.json`` is an atomic snapshot for people and
    tools. SQLite is the transactional index for artifact lineage, run events,
    checkpoints, stale state, and cache lookup.
    """

    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).expanduser().resolve()
        self.state_dir = self.project_dir / ".owow"
        self.database_path = self.state_dir / "index.sqlite3"
        self.manifest_path = self.project_dir / "project-manifest.json"

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if not self.database_path.exists():
            raise ProjectNotInitializedError("Le registre SQLite n'est pas initialisé.")
        connection = sqlite3.connect(str(self.database_path), timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        try:
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _begin(connection: sqlite3.Connection) -> None:
        connection.execute("BEGIN IMMEDIATE")

    def _migrate(self, connection: sqlite3.Connection) -> None:
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version > _SCHEMA_VERSION:
            raise InvalidRecordError(
                f"Index OWOW version {version} plus récent que la version prise en charge {_SCHEMA_VERSION}."
            )
        if version == _SCHEMA_VERSION:
            return
        self._begin(connection)
        connection.execute(
            "CREATE TABLE IF NOT EXISTS project_manifest ("
            "project_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS artifacts ("
            "artifact_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, uri_key TEXT NOT NULL, "
            "sha256 TEXT, owner TEXT NOT NULL, locked INTEGER NOT NULL, stale INTEGER NOT NULL DEFAULT 0, "
            "payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS artifacts_uri_idx ON artifacts(project_id, uri_key)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS artifact_lineage ("
            "project_id TEXT NOT NULL, source_artifact_id TEXT NOT NULL, "
            "derived_artifact_id TEXT NOT NULL, transform_run_id TEXT, "
            "PRIMARY KEY(project_id, source_artifact_id, derived_artifact_id))"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS transform_runs ("
            "run_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, contract_id TEXT NOT NULL, "
            "contract_version TEXT NOT NULL, plugin_id TEXT, plugin_version TEXT, "
            "status TEXT NOT NULL, cache_eligible INTEGER NOT NULL DEFAULT 0, "
            "cache_state TEXT NOT NULL DEFAULT 'not_eligible', cache_key_sha256 TEXT, "
            "stale INTEGER NOT NULL DEFAULT 0, payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS transform_runs_cache_idx "
            "ON transform_runs(project_id, contract_id, contract_version, cache_key_sha256, status)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS run_artifacts ("
            "project_id TEXT NOT NULL, run_id TEXT NOT NULL, role TEXT NOT NULL, "
            "artifact_id TEXT NOT NULL, position INTEGER NOT NULL, sha256 TEXT, "
            "PRIMARY KEY(project_id, run_id, role, position))"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS run_artifacts_artifact_idx "
            "ON run_artifacts(project_id, artifact_id, role)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS run_events ("
            "project_id TEXT NOT NULL, run_id TEXT NOT NULL, sequence INTEGER NOT NULL, "
            "status TEXT NOT NULL, event_json TEXT NOT NULL, created_at TEXT NOT NULL, "
            "PRIMARY KEY(project_id, run_id, sequence))"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS checkpoints ("
            "checkpoint_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, run_id TEXT NOT NULL, "
            "contract_id TEXT NOT NULL, contract_version TEXT NOT NULL, checkpoint_format TEXT NOT NULL, "
            "checkpoint_version TEXT NOT NULL, state_uri TEXT NOT NULL, state_sha256 TEXT NOT NULL, "
            "payload_json TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        connection.execute("PRAGMA user_version = 1")
        connection.commit()

    def initialize(self, manifest: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Create the local index and initialize its versioned project manifest.

        Existing metadata is never silently replaced. If a JSON snapshot exists
        without an index, it is imported; otherwise a manifest mapping is
        required for a new project.
        """
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.database_path), timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            self._migrate(connection)
            existing = connection.execute(
                "SELECT payload_json FROM project_manifest ORDER BY project_id LIMIT 1"
            ).fetchone()
            if existing:
                stored = json.loads(existing[0])
                if manifest is not None:
                    requested = self._normalize_manifest(manifest)
                    if requested["project_id"] != stored["project_id"]:
                        raise InvalidRecordError("Le manifeste fourni appartient à un autre projet.")
                self._write_manifest_snapshot(stored)
                return stored

            candidate: Mapping[str, Any] | None = manifest
            if candidate is None and self.manifest_path.is_file():
                try:
                    candidate = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise InvalidRecordError(f"Lecture du manifeste existant impossible : {exc}") from exc
            if candidate is None:
                raise ProjectNotInitializedError("Un manifeste de projet est requis pour initialiser le registre.")
            normalized = self._normalize_manifest(candidate)
            self._begin(connection)
            self._save_manifest_in_transaction(connection, normalized)
            connection.commit()
            self._write_manifest_snapshot(normalized)
            return normalized
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

    def _normalize_manifest(self, manifest: Mapping[str, Any]) -> dict[str, Any]:
        value = _require_mapping(manifest, "ProjectManifest")
        if set(value).difference(_MANIFEST_FIELDS):
            _check_fields(value, label="ProjectManifest", required=set(), allowed=_MANIFEST_FIELDS)
        value.setdefault("schema_version", _JSON_SCHEMA_VERSION)
        if value["schema_version"] != _JSON_SCHEMA_VERSION:
            raise InvalidRecordError("Version de schéma ProjectManifest non prise en charge.")
        project_id = _check_id(value.get("project_id"), "project_id", max_length=64)
        if not _PROJECT_ID_RE.fullmatch(project_id):
            raise InvalidRecordError("project_id contient des caractères non autorisés.")
        value["project_id"] = project_id
        title = value.get("title")
        if not isinstance(title, str) or not title.strip() or len(title) > 240:
            raise InvalidRecordError("ProjectManifest.title doit contenir 1 à 240 caractères.")
        value["title"] = title.strip()
        value.setdefault("created_at", _utc_now())
        _validate_datetime(value["created_at"], "ProjectManifest.created_at")
        value.setdefault("artifact_ids", [])
        value.setdefault("desired_outputs", [])
        value.setdefault(
            "human_input_policy",
            {"default_locked": True, "overwrite_mode": "never", "unlock_requires_explicit_action": True},
        )
        value.setdefault("required_capabilities", [])
        value.setdefault("excluded_plugins", [])
        value.setdefault("checkpoint_ids", [])
        value.setdefault("transform_run_ids", [])
        value["artifact_ids"] = _check_unique_strings(value["artifact_ids"], "artifact_ids")
        value["required_capabilities"] = _check_unique_strings(
            value["required_capabilities"], "required_capabilities"
        )
        value["excluded_plugins"] = _check_unique_strings(value["excluded_plugins"], "excluded_plugins")
        value["checkpoint_ids"] = _check_unique_strings(value["checkpoint_ids"], "checkpoint_ids")
        value["transform_run_ids"] = _check_unique_strings(value["transform_run_ids"], "transform_run_ids")
        if not isinstance(value["desired_outputs"], list) or any(
            not isinstance(item, dict) or not isinstance(item.get("kind"), str) or not item["kind"]
            for item in value["desired_outputs"]
        ):
            raise InvalidRecordError("desired_outputs doit contenir des cibles ayant chacune un kind.")
        target_fields = {"kind", "media_type", "format", "role", "required_capabilities"}
        for index, target in enumerate(value["desired_outputs"]):
            _check_fields(target, label=f"desired_outputs[{index}]", required={"kind"}, allowed=target_fields)
            for field, limit in (("kind", 160), ("media_type", 200), ("format", 80), ("role", 160)):
                if field in target:
                    _check_id(target[field], f"desired_outputs[{index}].{field}", max_length=limit)
            if "required_capabilities" in target:
                _check_unique_strings(target["required_capabilities"], f"desired_outputs[{index}].required_capabilities")
        policy = value["human_input_policy"]
        if not isinstance(policy, dict) or policy.get("default_locked") is not True or policy.get("overwrite_mode") != "never":
            raise ProtectedArtifactError("human_input_policy doit verrouiller les entrées humaines et interdire l'écrasement.")
        _check_fields(
            policy,
            label="human_input_policy",
            required={"default_locked", "overwrite_mode"},
            allowed={"default_locked", "overwrite_mode", "unlock_requires_explicit_action"},
        )
        if "unlock_requires_explicit_action" in policy and policy["unlock_requires_explicit_action"] is not True:
            raise ProtectedArtifactError("Le déverrouillage d'une entrée humaine doit rester explicite.")
        for field in ("description",):
            if field in value and (not isinstance(value[field], str) or len(value[field]) > 20000):
                raise InvalidRecordError(f"ProjectManifest.{field} est invalide.")
        if "resource_policy" in value:
            _validate_resource_policy(value["resource_policy"])
        if "extensions" in value:
            _validate_extensions(value["extensions"], "ProjectManifest.extensions")
        value.setdefault("updated_at", value["created_at"])
        _validate_datetime(value["updated_at"], "ProjectManifest.updated_at")
        return value

    def _save_manifest_in_transaction(
        self, connection: sqlite3.Connection, manifest: Mapping[str, Any]
    ) -> None:
        project_id = str(manifest["project_id"])
        row = connection.execute(
            "SELECT project_id FROM project_manifest LIMIT 1"
        ).fetchone()
        if row and row[0] != project_id:
            raise InvalidRecordError("Un registre local ne peut contenir qu'un seul project_id.")
        connection.execute(
            "INSERT INTO project_manifest(project_id, payload_json, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(project_id) DO UPDATE SET payload_json=excluded.payload_json, updated_at=excluded.updated_at",
            (project_id, canonical_json_bytes(manifest).decode("utf-8"), manifest.get("updated_at", _utc_now())),
        )

    def _write_manifest_snapshot(self, manifest: Mapping[str, Any]) -> None:
        data = canonical_json_bytes(manifest) + b"\n"
        self.project_dir.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(prefix=".project-manifest-", suffix=".tmp", dir=self.project_dir)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.manifest_path)
            try:
                directory_fd = os.open(self.project_dir, os.O_RDONLY)
                try:
                    os.fsync(directory_fd)
                finally:
                    os.close(directory_fd)
            except OSError:
                pass
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass

    def load_manifest(self) -> dict[str, Any]:
        """Return the manifest snapshot stored transactionally in SQLite."""
        with self._connection() as connection:
            row = connection.execute("SELECT payload_json FROM project_manifest LIMIT 1").fetchone()
        if row is None:
            raise ProjectNotInitializedError("Le manifeste du projet n'existe pas dans le registre.")
        manifest = self._normalize_manifest(json.loads(row[0]))
        if not self.manifest_path.is_file() or self.manifest_path.read_bytes() != canonical_json_bytes(manifest) + b"\n":
            self._write_manifest_snapshot(manifest)
        return manifest

    def save_manifest(self, manifest: Mapping[str, Any]) -> dict[str, Any]:
        """Atomically replace project-level metadata without changing its ID."""
        value = self._normalize_manifest(manifest)
        with self._connection() as connection:
            self._begin(connection)
            existing = connection.execute("SELECT project_id FROM project_manifest LIMIT 1").fetchone()
            if existing is None:
                raise ProjectNotInitializedError("Appelez initialize avant save_manifest.")
            if existing[0] != value["project_id"]:
                raise InvalidRecordError("project_id ne peut pas être remplacé après initialisation.")
            value["updated_at"] = _utc_now()
            self._save_manifest_in_transaction(connection, value)
            connection.commit()
        self._write_manifest_snapshot(value)
        return value

    def _local_path(self, uri: str) -> Path | None:
        """Resolve an in-project local file URI; never fetch remote content."""
        parsed = urlsplit(uri)
        if parsed.scheme and parsed.scheme != "file":
            return None
        if parsed.scheme == "file":
            if parsed.netloc not in ("", "localhost"):
                return None
            candidate = Path(unquote(parsed.path))
            if not candidate.is_absolute():
                candidate = self.project_dir / candidate
        else:
            candidate = Path(unquote(parsed.path))
            if not candidate.is_absolute():
                candidate = self.project_dir / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.project_dir)
        except ValueError as exc:
            raise InvalidRecordError("Les URI de fichiers locaux doivent rester dans le dossier du projet.") from exc
        return resolved

    def _normalize_artifact(self, artifact: Mapping[str, Any]) -> tuple[dict[str, Any], str]:
        value = _require_mapping(artifact, "Artifact")
        extra = set(value).difference(_ARTIFACT_FIELDS)
        if extra:
            _check_fields(value, label="Artifact", required=set(), allowed=_ARTIFACT_FIELDS)
        value.setdefault("schema_version", _JSON_SCHEMA_VERSION)
        if value["schema_version"] != _JSON_SCHEMA_VERSION:
            raise InvalidRecordError("Version de schéma Artifact non prise en charge.")
        for field, limit in (("artifact_id", 200), ("kind", 160), ("media_type", 200), ("format", 80), ("uri", 4096)):
            value[field] = _check_id(value.get(field), field, max_length=limit)
        owner = value.get("owner")
        if not isinstance(owner, str) or owner not in {"human", "framework", "plugin", "external"}:
            raise InvalidRecordError("Artifact.owner doit être human, framework, plugin ou external.")
        if owner == "human":
            # The store strengthens, rather than weakens, the schema's human lock.
            value["locked"] = True
            value["overwrite_policy"] = "never"
        else:
            value.setdefault("locked", False)
            value.setdefault("overwrite_policy", "new_artifact")
        if not isinstance(value["locked"], bool):
            raise InvalidRecordError("Artifact.locked doit être booléen.")
        if value["overwrite_policy"] not in {"never", "new_artifact", "new_version"}:
            raise InvalidRecordError("Artifact.overwrite_policy n'est pas reconnu.")
        value.setdefault("created_at", _utc_now())
        _validate_datetime(value["created_at"], "Artifact.created_at")
        value.setdefault("metadata", {})
        value.setdefault(
            "provenance",
            {
                "origin": "imported" if owner in {"human", "external"} else "generated",
                "source_artifact_ids": [],
            },
        )
        if not isinstance(value["metadata"], dict):
            raise InvalidRecordError("Artifact.metadata doit être un objet.")
        provenance = value["provenance"]
        if not isinstance(provenance, dict) or provenance.get("origin") not in {
            "imported", "generated", "derived", "unknown"
        }:
            raise InvalidRecordError("Artifact.provenance.origin n'est pas reconnu.")
        provenance_fields = {
            "origin", "source_artifact_ids", "transform_run_id", "source_uri",
            "imported_at", "content_hash_algorithm",
        }
        if set(provenance).difference(provenance_fields):
            _check_fields(provenance, label="Artifact.provenance", required=set(), allowed=provenance_fields)
        provenance.setdefault("source_artifact_ids", [])
        _check_fields(
            provenance,
            label="Artifact.provenance",
            required={"origin", "source_artifact_ids"},
            allowed=provenance_fields,
        )
        source_ids = _check_unique_strings(provenance["source_artifact_ids"], "provenance.source_artifact_ids")
        if "transform_run_id" in provenance:
            _check_id(provenance["transform_run_id"], "provenance.transform_run_id")
        if "source_uri" in provenance:
            _check_id(provenance["source_uri"], "provenance.source_uri", max_length=4096)
        if "imported_at" in provenance:
            _validate_datetime(provenance["imported_at"], "Artifact.provenance.imported_at")
        if "content_hash_algorithm" in provenance and provenance["content_hash_algorithm"] != "sha256":
            raise InvalidRecordError("Seul SHA-256 est pris en charge pour les empreintes de contenu.")
        if "extensions" in value:
            _validate_extensions(value["extensions"], "Artifact.extensions")

        local_path = self._local_path(value["uri"])
        uri_key = str(local_path) if local_path is not None else value["uri"]
        if "sha256" in value and (
            not isinstance(value["sha256"], str) or not _SHA256_RE.fullmatch(value["sha256"])
        ):
            raise InvalidRecordError("Artifact.sha256 doit être un hash SHA-256 hexadécimal.")
        if "sha256" in value:
            value["sha256"] = value["sha256"].lower()
        if local_path is not None and local_path.is_file():
            actual_hash, actual_size = sha256_file(local_path)
            supplied_hash = value.get("sha256")
            supplied_size = value.get("size_bytes")
            if supplied_hash is not None and supplied_hash.lower() != actual_hash:
                raise ArtifactIntegrityError("Le SHA-256 déclaré ne correspond pas au fichier local.")
            if supplied_size is not None and supplied_size != actual_size:
                raise ArtifactIntegrityError("La taille déclarée ne correspond pas au fichier local.")
            value["sha256"] = actual_hash
            value["size_bytes"] = actual_size
            provenance.setdefault("content_hash_algorithm", "sha256")
        if "size_bytes" in value and (
            not isinstance(value["size_bytes"], int) or isinstance(value["size_bytes"], bool) or value["size_bytes"] < 0
        ):
            raise InvalidRecordError("Artifact.size_bytes doit être un entier positif ou nul.")
        if source_ids and provenance["origin"] in {"derived", "generated"}:
            # Existing sources are required for an auditable lineage chain.
            for source_id in source_ids:
                if self.get_artifact(source_id) is None:
                    raise UnknownArtifactError(source_id)
        return value, uri_key

    def _manifest_with_id(self, field: str, value: str, connection: sqlite3.Connection) -> None:
        row = connection.execute("SELECT payload_json FROM project_manifest LIMIT 1").fetchone()
        if row is None:
            raise ProjectNotInitializedError("Le registre ne contient pas encore de manifeste.")
        manifest = json.loads(row[0])
        identifiers = manifest.setdefault(field, [])
        if value not in identifiers:
            identifiers.append(value)
        manifest["updated_at"] = _utc_now()
        self._save_manifest_in_transaction(connection, self._normalize_manifest(manifest))

    def register_artifact(self, artifact: Mapping[str, Any]) -> dict[str, Any]:
        """Record an artifact and its source edges; local files are hashed in chunks.

        Registration never copies, removes, or modifies content bytes. A repeated
        ID is accepted only when its immutable JSON record is identical.
        """
        value, uri_key = self._normalize_artifact(artifact)
        artifact_id = value["artifact_id"]
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            self._begin(connection)
            existing = connection.execute(
                "SELECT payload_json FROM artifacts WHERE project_id=? AND artifact_id=?",
                (project_id, artifact_id),
            ).fetchone()
            if existing:
                stored = json.loads(existing[0])
                candidate = dict(value)
                candidate["created_at"] = stored.get("created_at")
                if stored != candidate:
                    raise ArtifactConflictError(
                        f"artifact_id {artifact_id!r} existe déjà avec un contenu immuable différent."
                    )
                connection.commit()
                return stored
            same_uri = connection.execute(
                "SELECT artifact_id, sha256, owner, locked FROM artifacts WHERE project_id=? AND uri_key=?",
                (project_id, uri_key),
            ).fetchone()
            if same_uri:
                if same_uri["owner"] == "human" or same_uri["locked"]:
                    raise ProtectedArtifactError("Une URI déjà verrouillée ne peut pas devenir la destination d'un autre artefact.")
                raise ArtifactConflictError(
                    f"L'URI est déjà associée à l'artefact {same_uri['artifact_id']!r}; créez un nouveau fichier/version."
                )
            provenance = value["provenance"]
            for source_id in provenance.get("source_artifact_ids", []):
                if connection.execute(
                    "SELECT 1 FROM artifacts WHERE project_id=? AND artifact_id=?", (project_id, source_id)
                ).fetchone() is None:
                    raise UnknownArtifactError(source_id)
            connection.execute(
                "INSERT INTO artifacts(artifact_id,project_id,uri_key,sha256,owner,locked,stale,payload_json,created_at) "
                "VALUES(?,?,?,?,?,?,0,?,?)",
                (
                    artifact_id, project_id, uri_key, value.get("sha256"), value["owner"],
                    int(value["locked"]), canonical_json_bytes(value).decode("utf-8"), value["created_at"],
                ),
            )
            for source_id in provenance.get("source_artifact_ids", []):
                connection.execute(
                    "INSERT INTO artifact_lineage(project_id,source_artifact_id,derived_artifact_id,transform_run_id) "
                    "VALUES(?,?,?,?)",
                    (project_id, source_id, artifact_id, provenance.get("transform_run_id")),
                )
            self._manifest_with_id("artifact_ids", artifact_id, connection)
            connection.commit()
        self._write_manifest_snapshot(self.load_manifest())
        return value

    def get_artifact(self, artifact_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT payload_json FROM artifacts WHERE artifact_id=?", (artifact_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def list_artifacts(self, *, include_stale: bool = True) -> list[dict[str, Any]]:
        project_id = self.load_manifest()["project_id"]
        query = "SELECT payload_json FROM artifacts WHERE project_id=?"
        args: tuple[Any, ...] = (project_id,)
        if not include_stale:
            query += " AND stale=0"
        query += " ORDER BY created_at, artifact_id"
        with self._connection() as connection:
            rows = connection.execute(query, args).fetchall()
        return [json.loads(row[0]) for row in rows]

    def artifact_is_stale(self, artifact_id: str) -> bool:
        with self._connection() as connection:
            row = connection.execute("SELECT stale FROM artifacts WHERE artifact_id=?", (artifact_id,)).fetchone()
        if row is None:
            raise UnknownArtifactError(artifact_id)
        return bool(row[0])

    def _artifact_row(self, connection: sqlite3.Connection, artifact_id: str) -> sqlite3.Row:
        row = connection.execute(
            "SELECT * FROM artifacts WHERE artifact_id=?", (artifact_id,)
        ).fetchone()
        if row is None:
            raise UnknownArtifactError(artifact_id)
        return row

    def _invalidate_from_conn(
        self, connection: sqlite3.Connection, project_id: str, artifact_id: str
    ) -> tuple[str, ...]:
        """Mark an artifact and its transitively derived runs/outputs stale."""
        queue = [artifact_id]
        seen_artifacts: set[str] = set()
        seen_runs: set[str] = set()
        while queue:
            current_id = queue.pop(0)
            if current_id in seen_artifacts:
                continue
            seen_artifacts.add(current_id)
            connection.execute(
                "UPDATE artifacts SET stale=1 WHERE project_id=? AND artifact_id=?",
                (project_id, current_id),
            )
            derived_rows = connection.execute(
                "SELECT derived_artifact_id FROM artifact_lineage "
                "WHERE project_id=? AND source_artifact_id=?",
                (project_id, current_id),
            ).fetchall()
            queue.extend(row[0] for row in derived_rows if row[0] not in seen_artifacts)
            consuming_runs = connection.execute(
                "SELECT run_id FROM run_artifacts WHERE project_id=? AND role='input' AND artifact_id=?",
                (project_id, current_id),
            ).fetchall()
            for run_row in consuming_runs:
                run_id = run_row[0]
                run = connection.execute(
                    "SELECT status, cache_state, payload_json, stale FROM transform_runs "
                    "WHERE project_id=? AND run_id=?",
                    (project_id, run_id),
                ).fetchone()
                if run is None:
                    continue
                if run_id not in seen_runs:
                    seen_runs.add(run_id)
                    output_rows = connection.execute(
                        "SELECT artifact_id FROM run_artifacts WHERE project_id=? AND run_id=? AND role='output'",
                        (project_id, run_id),
                    ).fetchall()
                    queue.extend(row[0] for row in output_rows if row[0] not in seen_artifacts)
                if run["status"] != "stale":
                    next_sequence = connection.execute(
                        "SELECT COALESCE(MAX(sequence), -1) + 1 FROM run_events "
                        "WHERE project_id=? AND run_id=?",
                        (project_id, run_id),
                    ).fetchone()[0]
                    event = {"reason": "input_artifact_changed", "artifact_id": current_id}
                    connection.execute(
                        "UPDATE transform_runs SET status='stale', stale=1, cache_state='invalidated' "
                        "WHERE project_id=? AND run_id=?",
                        (project_id, run_id),
                    )
                    connection.execute(
                        "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) "
                        "VALUES(?,?,?,?,?,?)",
                        (project_id, run_id, next_sequence, "stale", canonical_json_bytes(event).decode("utf-8"), _utc_now()),
                    )
        return tuple(sorted(seen_artifacts))

    def invalidate_descendants(self, artifact_id: str) -> tuple[str, ...]:
        """Invalidate cached results and descendants of a known source artifact."""
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            self._begin(connection)
            self._artifact_row(connection, artifact_id)
            affected = self._invalidate_from_conn(connection, project_id, artifact_id)
            connection.commit()
        return affected

    def verify_artifact(self, artifact_id: str) -> str | None:
        """Verify a local artifact's stored hash; invalidate derivations on drift.

        A remote/opaque URI is never fetched. Its recorded hash may still be used
        as a cache key only when the caller can guarantee that the URI is stable.
        """
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            row = self._artifact_row(connection, artifact_id)
            value = json.loads(row["payload_json"])
            stored_hash = value.get("sha256")
            stale = bool(row["stale"])
            local_path = self._local_path(value["uri"])
        if stale:
            raise ArtifactChangedError(f"L'artefact {artifact_id!r} est déjà marqué comme périmé.")
        if local_path is None:
            return stored_hash
        if not local_path.is_file():
            with self._connection() as connection:
                self._begin(connection)
                self._invalidate_from_conn(connection, project_id, artifact_id)
                connection.commit()
            raise ArtifactChangedError(f"Le fichier local de l'artefact {artifact_id!r} est absent.")
        current_hash, current_size = sha256_file(local_path)
        if stored_hash is None or current_hash != stored_hash or current_size != value.get("size_bytes"):
            with self._connection() as connection:
                self._begin(connection)
                self._invalidate_from_conn(connection, project_id, artifact_id)
                connection.commit()
            raise ArtifactChangedError(
                f"Le contenu de {artifact_id!r} a changé depuis son enregistrement; ses dérivés sont périmés."
            )
        return current_hash

    def _normalize_run(self, run: Mapping[str, Any]) -> dict[str, Any]:
        value = _require_mapping(run, "TransformRun")
        extra = set(value).difference(_RUN_FIELDS)
        if extra:
            _check_fields(value, label="TransformRun", required=set(), allowed=_RUN_FIELDS)
        value.setdefault("schema_version", _JSON_SCHEMA_VERSION)
        if value["schema_version"] != _JSON_SCHEMA_VERSION:
            raise InvalidRecordError("Version de schéma TransformRun non prise en charge.")
        required = {
            "run_id", "project_id", "contract_id", "contract_version", "status",
            "input_artifact_ids", "output_artifact_ids", "created_at", "cache",
        }
        _check_fields(value, label="TransformRun", required=required, allowed=_RUN_FIELDS)
        for field in ("run_id", "project_id", "contract_id", "contract_version"):
            value[field] = _check_id(value[field], field, max_length=200 if field != "project_id" else 64)
        if not _PROJECT_ID_RE.fullmatch(value["project_id"]):
            raise InvalidRecordError("TransformRun.project_id contient des caractères non autorisés.")
        if not isinstance(value["status"], str) or value["status"] not in _RUN_STATUSES:
            raise InvalidRecordError("TransformRun.status n'est pas reconnu.")
        value["input_artifact_ids"] = _check_unique_strings(value["input_artifact_ids"], "input_artifact_ids")
        value["output_artifact_ids"] = _check_unique_strings(value["output_artifact_ids"], "output_artifact_ids")
        for field in ("input_artifact_ids", "output_artifact_ids"):
            for artifact_id in value[field]:
                _check_id(artifact_id, field)
        _validate_datetime(value["created_at"], "TransformRun.created_at")
        for field in ("started_at", "finished_at"):
            if field in value:
                _validate_datetime(value[field], f"TransformRun.{field}")
        cache = value["cache"]
        if not isinstance(cache, dict) or not isinstance(cache.get("eligible"), bool):
            raise InvalidRecordError("TransformRun.cache doit préciser eligible et state.")
        _check_fields(
            cache,
            label="TransformRun.cache",
            required={"eligible", "state"},
            allowed={"eligible", "state", "key_sha256", "basis"},
        )
        if not isinstance(cache.get("state"), str) or cache.get("state") not in {"not_checked", "miss", "hit", "not_eligible", "invalidated"}:
            raise InvalidRecordError("TransformRun.cache.state n'est pas reconnu.")
        if "key_sha256" in cache and (
            not isinstance(cache["key_sha256"], str) or not _SHA256_RE.fullmatch(cache["key_sha256"])
        ):
            raise InvalidRecordError("TransformRun.cache.key_sha256 doit être un SHA-256.")
        if "basis" in cache:
            basis_values = cache["basis"]
            valid_basis = {"contract_version", "input_hashes", "parameters", "plugin_version", "environment"}
            if (
                not isinstance(basis_values, list)
                or any(not isinstance(item, str) or item not in valid_basis for item in basis_values)
                or len(set(basis_values)) != len(basis_values)
            ):
                raise InvalidRecordError("TransformRun.cache.basis contient des valeurs invalides.")
        if cache["eligible"]:
            if "key_sha256" not in cache:
                raise InvalidRecordError("Un run éligible au cache doit avoir un key_sha256.")
            basis = cache.get("basis")
            required_basis = {"contract_version", "input_hashes", "parameters", "plugin_version"}
            if (
                not isinstance(basis, list)
                or not basis
                or any(not isinstance(item, str) for item in basis)
                or len(set(basis)) != len(basis)
                or not required_basis.issubset(basis)
            ):
                raise InvalidRecordError("Un run éligible au cache doit documenter sa basis.")
            if "parameter_sha256" not in value:
                raise InvalidRecordError("Un run éligible au cache doit inclure parameter_sha256.")
            if "input_hashes" in basis and "input_sha256" not in value:
                raise InvalidRecordError("Un run éligible au cache doit inclure tous les input_sha256.")
        if "parameter_sha256" in value and (
            not isinstance(value["parameter_sha256"], str) or not _SHA256_RE.fullmatch(value["parameter_sha256"])
        ):
            raise InvalidRecordError("TransformRun.parameter_sha256 doit être un SHA-256.")
        if "input_sha256" in value:
            hashes = value["input_sha256"]
            if not isinstance(hashes, list) or len(hashes) != len(value["input_artifact_ids"]):
                raise InvalidRecordError("input_sha256 doit correspondre à input_artifact_ids.")
            if any(not isinstance(item, str) or not _SHA256_RE.fullmatch(item) for item in hashes):
                raise InvalidRecordError("Chaque input_sha256 doit être un SHA-256.")
        for field in ("plugin_id", "plugin_version", "checkpoint_id"):
            if field in value:
                field_limit = 80 if field == "plugin_version" else 160 if field == "plugin_id" else 200
                _check_id(value[field], field, max_length=field_limit)
        if "loss_report" in value:
            if not isinstance(value["loss_report"], list):
                raise InvalidRecordError("TransformRun.loss_report doit être une liste.")
            for item in value["loss_report"]:
                if not isinstance(item, dict):
                    raise InvalidRecordError("TransformRun.loss_report[] doit être un objet.")
                _check_fields(
                    item,
                    label="TransformRun.loss_report[]",
                    required={"category", "impact"},
                    allowed={"category", "impact", "description", "affected_artifact_ids"},
                )
                _check_id(item["category"], "loss_report.category", max_length=120)
                if not isinstance(item["impact"], str) or item["impact"] not in {"none", "estimated", "lost", "unknown"}:
                    raise InvalidRecordError("TransformRun.loss_report[].impact n'est pas reconnu.")
                if "description" in item and (
                    not isinstance(item["description"], str) or len(item["description"]) > 2000
                ):
                    raise InvalidRecordError("TransformRun.loss_report[].description est invalide.")
                if "affected_artifact_ids" in item:
                    _check_unique_strings(item["affected_artifact_ids"], "loss_report.affected_artifact_ids")
        if "resource_usage" in value:
            usage = value["resource_usage"]
            allowed_usage = {"elapsed_ms", "peak_memory_mb", "cpu_threads", "external_cost_minor_units", "currency"}
            if not isinstance(usage, dict):
                raise InvalidRecordError("TransformRun.resource_usage doit être un objet.")
            _check_fields(usage, label="TransformRun.resource_usage", required=set(), allowed=allowed_usage)
            for field in allowed_usage.difference({"currency"}):
                if field in usage and (
                    not isinstance(usage[field], int) or isinstance(usage[field], bool) or usage[field] < 0
                ):
                    raise InvalidRecordError(f"TransformRun.resource_usage.{field} doit être un entier positif ou nul.")
            if "currency" in usage and (
                not isinstance(usage["currency"], str) or not re.fullmatch(r"[A-Z]{3}", usage["currency"])
            ):
                raise InvalidRecordError("TransformRun.resource_usage.currency doit être un code devise ISO.")
        if "failure" in value:
            if not isinstance(value["failure"], dict):
                raise InvalidRecordError("TransformRun.failure doit être un objet.")
            _check_fields(
                value["failure"], label="TransformRun.failure", required={"code", "message"},
                allowed={"code", "message", "retryable"},
            )
            _check_id(value["failure"]["code"], "TransformRun.failure.code", max_length=120)
            if not isinstance(value["failure"]["message"], str) or not value["failure"]["message"] or len(value["failure"]["message"]) > 4000:
                raise InvalidRecordError("TransformRun.failure.message doit contenir 1 à 4000 caractères.")
            if "retryable" in value["failure"] and not isinstance(value["failure"]["retryable"], bool):
                raise InvalidRecordError("TransformRun.failure.retryable doit être booléen.")
        if "extensions" in value:
            _validate_extensions(value["extensions"], "TransformRun.extensions")
        return value

    def _cache_details(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any],
        environment: Mapping[str, Any] | None,
    ) -> tuple[dict[str, Any], list[str] | None, str | None, str]:
        contract_value = _require_mapping(contract, "TransformContract")
        plugin = contract_value.get("plugin")
        execution = contract_value.get("execution")
        if not isinstance(plugin, dict) or not isinstance(execution, dict):
            raise InvalidRecordError("TransformContract doit inclure plugin et execution.")
        contract_id = _check_id(contract_value.get("contract_id"), "TransformContract.contract_id")
        contract_version = _check_id(contract_value.get("version"), "TransformContract.version", max_length=80)
        if not isinstance(execution.get("deterministic"), bool):
            raise InvalidRecordError("TransformContract.execution.deterministic doit être booléen.")
        if "cacheable" in execution and not isinstance(execution["cacheable"], bool):
            raise InvalidRecordError("TransformContract.execution.cacheable doit être booléen.")
        parameter_hash = sha256_json(parameters)
        input_hashes: list[str] = []
        all_hashes_available = True
        for artifact_id in input_artifact_ids:
            artifact = self.get_artifact(artifact_id)
            if artifact is None:
                raise UnknownArtifactError(artifact_id)
            if self.artifact_is_stale(artifact_id):
                raise ArtifactChangedError(f"L'artefact {artifact_id!r} est périmé.")
            try:
                current_hash = self.verify_artifact(artifact_id)
            except ArtifactChangedError:
                all_hashes_available = False
                raise
            local_path = self._local_path(artifact["uri"])
            if local_path is None and artifact.get("metadata", {}).get("content_addressed") is not True:
                # A remote URI is not re-fetched to prove that its bytes stayed stable.
                all_hashes_available = False
            if current_hash is None:
                all_hashes_available = False
            else:
                input_hashes.append(current_hash)
        if len(input_hashes) != len(input_artifact_ids):
            all_hashes_available = False
        deterministic = execution.get("deterministic") is True
        cacheable = execution.get("cacheable") is True
        eligible = deterministic and cacheable and all_hashes_available
        basis = ["contract_version", "input_hashes", "parameters", "plugin_version"]
        if environment is not None:
            basis.append("environment")
        plugin_id = _check_id(plugin.get("plugin_id"), "plugin.plugin_id")
        plugin_version = _check_id(plugin.get("version"), "plugin.version", max_length=80)
        key_payload = {
            "contract_id": contract_id,
            "contract_version": contract_version,
            "plugin_id": plugin_id,
            "plugin_version": plugin_version,
            "input_artifact_ids": input_artifact_ids,
            "input_sha256": input_hashes,
            "parameter_sha256": parameter_hash,
        }
        if environment is not None:
            key_payload["environment"] = _json_copy(environment)
        key = sha256_json(key_payload) if eligible else None
        cache = {
            "eligible": eligible,
            "state": "not_checked" if eligible else "not_eligible",
        }
        if eligible and key:
            cache["key_sha256"] = key
            cache["basis"] = basis
        return cache, input_hashes if all_hashes_available else None, key, parameter_hash

    def prepare_transform_run(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None = None,
        *,
        output_artifact_ids: list[str] | None = None,
        environment: Mapping[str, Any] | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Build a planned TransformRun and cache descriptor without executing it."""
        contract_value = _require_mapping(contract, "TransformContract")
        input_ids = _check_unique_strings(input_artifact_ids, "input_artifact_ids")
        output_ids = _check_unique_strings(output_artifact_ids or [], "output_artifact_ids")
        params = _require_mapping(parameters or {}, "parameters")
        cache, input_hashes, _, parameter_hash = self._cache_details(
            contract_value, input_ids, params, environment
        )
        plugin = contract_value["plugin"]
        run: dict[str, Any] = {
            "schema_version": _JSON_SCHEMA_VERSION,
            "run_id": run_id or str(uuid.uuid4()),
            "project_id": self.load_manifest()["project_id"],
            "contract_id": contract_value["contract_id"],
            "contract_version": contract_value["version"],
            "plugin_id": plugin["plugin_id"],
            "plugin_version": plugin["version"],
            "status": "planned",
            "input_artifact_ids": input_ids,
            "output_artifact_ids": output_ids,
            "parameter_sha256": parameter_hash,
            "created_at": _utc_now(),
            "cache": cache,
        }
        if input_hashes is not None:
            run["input_sha256"] = input_hashes
        return run

    def record_run(self, run: Mapping[str, Any]) -> dict[str, Any]:
        """Persist an immutable run request and append its initial status event."""
        value = self._normalize_run(run)
        project_id = self.load_manifest()["project_id"]
        if value["project_id"] != project_id:
            raise InvalidRecordError("TransformRun.project_id ne correspond pas au registre.")
        input_hashes: list[str | None] = []
        with self._connection() as connection:
            self._begin(connection)
            for artifact_id in value["input_artifact_ids"]:
                row = connection.execute(
                    "SELECT sha256, stale FROM artifacts WHERE project_id=? AND artifact_id=?",
                    (project_id, artifact_id),
                ).fetchone()
                if row is None:
                    raise UnknownArtifactError(artifact_id)
                if row["stale"]:
                    raise ArtifactChangedError(f"L'artefact d'entrée {artifact_id!r} est périmé.")
                input_hashes.append(row["sha256"])
            if value.get("input_sha256") is not None:
                declared = value["input_sha256"]
                if any(stored is None or stored.lower() != declared[index].lower() for index, stored in enumerate(input_hashes)):
                    raise ArtifactIntegrityError("Les hashes d'entrée du run ne correspondent pas au registre.")
            if value["status"] == "succeeded":
                for artifact_id in value["output_artifact_ids"]:
                    if connection.execute(
                        "SELECT 1 FROM artifacts WHERE project_id=? AND artifact_id=? AND stale=0",
                        (project_id, artifact_id),
                    ).fetchone() is None:
                        raise UnknownArtifactError(artifact_id)
            previous = connection.execute(
                "SELECT payload_json FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, value["run_id"]),
            ).fetchone()
            serialized = canonical_json_bytes(value).decode("utf-8")
            if previous:
                if previous[0] != serialized:
                    raise ArtifactConflictError(f"run_id {value['run_id']!r} existe avec un contenu différent.")
                connection.commit()
                return json.loads(previous[0])
            cache = value["cache"]
            connection.execute(
                "INSERT INTO transform_runs(run_id,project_id,contract_id,contract_version,plugin_id,plugin_version,"
                "status,cache_eligible,cache_state,cache_key_sha256,stale,payload_json,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,0,?,?)",
                (
                    value["run_id"], project_id, value["contract_id"], value["contract_version"],
                    value.get("plugin_id"), value.get("plugin_version"), value["status"],
                    int(cache["eligible"]), cache["state"], cache.get("key_sha256"), serialized, value["created_at"],
                ),
            )
            for role, artifact_ids in (
                ("input", value["input_artifact_ids"]),
                ("output", value["output_artifact_ids"]),
            ):
                for position, artifact_id in enumerate(artifact_ids):
                    if role == "input":
                        current_hash = input_hashes[position]
                    else:
                        output_row = connection.execute(
                            "SELECT sha256 FROM artifacts WHERE project_id=? AND artifact_id=?",
                            (project_id, artifact_id),
                        ).fetchone()
                        current_hash = output_row[0] if output_row else None
                    connection.execute(
                        "INSERT INTO run_artifacts(project_id,run_id,role,artifact_id,position,sha256) VALUES(?,?,?,?,?,?)",
                        (project_id, value["run_id"], role, artifact_id, position, current_hash),
                    )
            connection.execute(
                "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) VALUES(?,?,?,?,?,?)",
                (project_id, value["run_id"], 0, value["status"], "{}", value["created_at"]),
            )
            self._manifest_with_id("transform_run_ids", value["run_id"], connection)
            if "checkpoint_id" in value:
                self._manifest_with_id("checkpoint_ids", value["checkpoint_id"], connection)
            connection.commit()
        self._write_manifest_snapshot(self.load_manifest())
        return value

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT status, cache_state, stale, payload_json FROM transform_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
        if row is None:
            return None
        value = json.loads(row["payload_json"])
        value["status"] = row["status"]
        value["cache"]["state"] = row["cache_state"]
        return value

    def list_runs(self, *, status: str | None = None) -> list[dict[str, Any]]:
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            if status is None:
                rows = connection.execute(
                    "SELECT run_id FROM transform_runs WHERE project_id=? ORDER BY created_at, run_id",
                    (project_id,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT run_id FROM transform_runs WHERE project_id=? AND status=? ORDER BY created_at, run_id",
                    (project_id, status),
                ).fetchall()
        return [value for row in rows if (value := self.get_run(row[0])) is not None]

    def transition_run(
        self, run_id: str, status: str, *, updates: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """Append a run status event and update its current state.

        Input contract/version/hash fields remain fixed after the initial record;
        status, resource/failure reports, output IDs, and timestamps may advance.
        """
        if status not in _RUN_STATUSES:
            raise InvalidRecordError(f"Statut de run inconnu : {status}.")
        mutable_fields = {
            "failure", "resource_usage", "loss_report", "output_artifact_ids",
            "started_at", "finished_at", "checkpoint_id",
        }
        changes = _require_mapping(updates or {}, "TransformRun updates")
        if set(changes).difference(mutable_fields):
            raise InvalidRecordError("Une transition ne peut pas modifier le contrat, les entrées ou les paramètres.")
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            self._begin(connection)
            row = connection.execute(
                "SELECT status, cache_state, payload_json FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchone()
            if row is None:
                raise UnknownRunError(run_id)
            if status not in _RUN_TRANSITIONS.get(row["status"], set()):
                raise InvalidRunTransitionError(f"Transition interdite : {row['status']} → {status}.")
            value = json.loads(row["payload_json"])
            value.update(changes)
            value["status"] = status
            value = self._normalize_run(value)
            if status == "succeeded":
                for artifact_id in value["output_artifact_ids"]:
                    if connection.execute(
                        "SELECT 1 FROM artifacts WHERE project_id=? AND artifact_id=? AND stale=0",
                        (project_id, artifact_id),
                    ).fetchone() is None:
                        raise UnknownArtifactError(artifact_id)
            if "output_artifact_ids" in changes:
                connection.execute(
                    "DELETE FROM run_artifacts WHERE project_id=? AND run_id=? AND role='output'",
                    (project_id, run_id),
                )
                for position, artifact_id in enumerate(value["output_artifact_ids"]):
                    art = connection.execute(
                        "SELECT sha256 FROM artifacts WHERE project_id=? AND artifact_id=?",
                        (project_id, artifact_id),
                    ).fetchone()
                    connection.execute(
                        "INSERT INTO run_artifacts(project_id,run_id,role,artifact_id,position,sha256) VALUES(?,?,?,?,?,?)",
                        (project_id, run_id, "output", artifact_id, position, art[0] if art else None),
                    )
            if "checkpoint_id" in changes:
                self._manifest_with_id("checkpoint_ids", changes["checkpoint_id"], connection)
            cache_state = "invalidated" if status == "stale" else row["cache_state"]
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence), -1) + 1 FROM run_events WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchone()[0]
            event = {"updates": changes}
            connection.execute(
                "UPDATE transform_runs SET status=?, cache_state=?, stale=? , payload_json=? "
                "WHERE project_id=? AND run_id=?",
                (status, cache_state, int(status == "stale"), canonical_json_bytes(value).decode("utf-8"), project_id, run_id),
            )
            connection.execute(
                "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) VALUES(?,?,?,?,?,?)",
                (project_id, run_id, sequence, status, canonical_json_bytes(event).decode("utf-8"), _utc_now()),
            )
            connection.commit()
        self._write_manifest_snapshot(self.load_manifest())
        return value

    def record_checkpoint(self, checkpoint: Mapping[str, Any]) -> dict[str, Any]:
        """Persist a checkpoint reference and hash; checkpoint bytes stay untouched."""
        value = _require_mapping(checkpoint, "Checkpoint")
        required = {
            "checkpoint_id", "project_id", "run_id", "contract_id", "contract_version",
            "checkpoint_format", "checkpoint_version", "state_uri",
        }
        allowed = required | {"state_sha256", "created_at", "metadata", "extensions"}
        _check_fields(value, label="Checkpoint", required=required, allowed=allowed)
        for field in ("checkpoint_id", "project_id", "run_id", "contract_id", "contract_version", "checkpoint_format", "checkpoint_version", "state_uri"):
            _check_id(value[field], field, max_length=4096 if field == "state_uri" else 200)
        project_id = self.load_manifest()["project_id"]
        if value["project_id"] != project_id:
            raise InvalidRecordError("Checkpoint.project_id ne correspond pas au registre.")
        value.setdefault("created_at", _utc_now())
        value.setdefault("metadata", {})
        value.setdefault("extensions", {})
        if not isinstance(value["metadata"], dict) or not isinstance(value["extensions"], dict):
            raise InvalidRecordError("Checkpoint metadata/extensions doivent être des objets.")
        state_path = self._local_path(value["state_uri"])
        if state_path is None or not state_path.is_file():
            raise InvalidRecordError("Le checkpoint doit référencer un fichier local existant.")
        actual_hash, actual_size = sha256_file(state_path)
        if "state_sha256" in value and (
            not isinstance(value["state_sha256"], str) or not _SHA256_RE.fullmatch(value["state_sha256"])
        ):
            raise InvalidRecordError("Checkpoint.state_sha256 doit être un SHA-256 hexadécimal.")
        if "state_sha256" in value and value["state_sha256"].lower() != actual_hash:
            raise ArtifactIntegrityError("Le hash du checkpoint ne correspond pas à son fichier.")
        value["state_sha256"] = actual_hash
        run = self.get_run(value["run_id"])
        if run is None:
            raise UnknownRunError(value["run_id"])
        if run["contract_id"] != value["contract_id"] or run["contract_version"] != value["contract_version"]:
            raise InvalidRecordError("Le contrat du checkpoint doit correspondre au run référencé.")
        with self._connection() as connection:
            self._begin(connection)
            existing = connection.execute(
                "SELECT payload_json FROM checkpoints WHERE project_id=? AND checkpoint_id=?",
                (project_id, value["checkpoint_id"]),
            ).fetchone()
            serialized = canonical_json_bytes(value).decode("utf-8")
            if existing:
                if existing[0] != serialized:
                    raise ArtifactConflictError("Un checkpoint immuable existe déjà sous cet ID.")
                connection.commit()
                return json.loads(existing[0])
            connection.execute(
                "INSERT INTO checkpoints(checkpoint_id,project_id,run_id,contract_id,contract_version,checkpoint_format,checkpoint_version,state_uri,state_sha256,payload_json,created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    value["checkpoint_id"], project_id, value["run_id"], value["contract_id"],
                    value["contract_version"], value["checkpoint_format"], value["checkpoint_version"],
                    value["state_uri"], actual_hash, serialized, value["created_at"],
                ),
            )
            self._manifest_with_id("checkpoint_ids", value["checkpoint_id"], connection)
            connection.commit()
        self._write_manifest_snapshot(self.load_manifest())
        return value

    def get_checkpoint(self, checkpoint_id: str) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT payload_json FROM checkpoints WHERE checkpoint_id=?", (checkpoint_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def verify_checkpoint(self, checkpoint_id: str) -> dict[str, Any]:
        """Verify checkpoint bytes before a future resume; never loads state into memory."""
        checkpoint = self.get_checkpoint(checkpoint_id)
        if checkpoint is None:
            raise UnknownCheckpointError(checkpoint_id)
        path = self._local_path(checkpoint["state_uri"])
        if path is None or not path.is_file():
            changed = True
        else:
            actual_hash, _ = sha256_file(path)
            changed = actual_hash != checkpoint["state_sha256"]
        if changed:
            run = self.get_run(checkpoint["run_id"])
            if run is not None and run["status"] != "stale":
                try:
                    self.transition_run(checkpoint["run_id"], "stale")
                except InvalidRunTransitionError:
                    pass
            raise ArtifactIntegrityError(
                f"Les octets du checkpoint {checkpoint_id!r} sont absents ou ne correspondent plus au SHA-256 enregistré."
            )
        return checkpoint

    def latest_checkpoint(self, run_id: str) -> dict[str, Any] | None:
        """Return the newest checkpoint for a run after verifying its recorded hash."""
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            row = connection.execute(
                "SELECT checkpoint_id FROM checkpoints WHERE project_id=? AND run_id=? "
                "ORDER BY created_at DESC, checkpoint_id DESC LIMIT 1",
                (project_id, run_id),
            ).fetchone()
        return self.verify_checkpoint(row[0]) if row else None

    def find_cached_run(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None = None,
        *,
        environment: Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        """Return a matching succeeded run only when all cache keys still agree."""
        input_ids = _check_unique_strings(input_artifact_ids, "input_artifact_ids")
        params = _require_mapping(parameters or {}, "parameters")
        cache, _, key, _ = self._cache_details(contract, input_ids, params, environment)
        if not cache["eligible"] or not key:
            return None
        project_id = self.load_manifest()["project_id"]
        contract_value = _require_mapping(contract, "TransformContract")
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT run_id FROM transform_runs WHERE project_id=? AND contract_id=? AND contract_version=? "
                "AND cache_key_sha256=? AND cache_eligible=1 AND status='succeeded' AND stale=0 "
                "ORDER BY created_at DESC",
                (project_id, contract_value.get("contract_id"), contract_value.get("version"), key),
            ).fetchall()
        for row in rows:
            run = self.get_run(row[0])
            if run is None:
                continue
            if not run.get("output_artifact_ids"):
                continue
            if run.get("plugin_id") != contract_value["plugin"]["plugin_id"] or run.get("plugin_version") != contract_value["plugin"]["version"]:
                continue
            current_inputs = run.get("input_artifact_ids", [])
            if current_inputs != input_ids:
                continue
            all_outputs_current = True
            for output_id in run.get("output_artifact_ids", []):
                try:
                    output = self.get_artifact(output_id)
                    if output is None:
                        all_outputs_current = False
                        break
                    if (
                        self._local_path(output["uri"]) is None
                        and output.get("metadata", {}).get("content_addressed") is not True
                    ):
                        all_outputs_current = False
                        break
                    if self._local_path(output["uri"]) is None and not output.get("sha256"):
                        all_outputs_current = False
                        break
                    self.verify_artifact(output_id)
                    if self.artifact_is_stale(output_id):
                        all_outputs_current = False
                        break
                except (ArtifactChangedError, UnknownArtifactError):
                    all_outputs_current = False
                    break
            if all_outputs_current:
                result = _json_copy(run)
                result["cache"]["state"] = "hit"
                return result
        return None
