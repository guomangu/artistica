"""Local JSON/SQLite storage for project manifests and artifact provenance.

This module stores metadata only. It never invokes a plugin or transform, and it
does not download remote artifacts. Local content is hashed incrementally so
large media files do not need to be loaded into memory.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sqlite3
import tempfile
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, BinaryIO, Iterator, Mapping
from urllib.parse import unquote, urlsplit

from .errors import (
    ArtifactChangedError,
    ArtifactConflictError,
    ArtifactIntegrityError,
    InvalidRecordError,
    InvalidRunTransitionError,
    ProjectAlreadyInitializedError,
    ProjectNotInitializedError,
    ProtectedArtifactError,
    UnknownArtifactError,
    UnknownCheckpointError,
    UnknownRunError,
)
from .hashing import canonical_json_bytes, sha256_file, sha256_json

_SCHEMA_VERSION = 2
_JSON_SCHEMA_VERSION = "1.0.0"
_PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")
_HUMAN_IMPORT_CHUNK_BYTES = 1024 * 1024
_EXTENSION_KEY_RE = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$")
_RESOURCE_POLICY_ROUTE_PRIORITIES = frozenset({
    "blockers", "preservation", "external_cost", "duration", "peak_memory", "steps",
})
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
    "started_at", "finished_at", "checkpoint_id", "cache", "cached_from_run_id", "loss_report",
    "resource_usage", "failure", "extensions",
}
_RUN_STATUSES = {
    "planned", "running", "succeeded", "failed", "cancelled", "blocked",
    "stale", "skipped_cache",
}
_RUN_TRANSITIONS = {
    "planned": {"running", "blocked", "cancelled", "stale"},
    "running": {"succeeded", "failed", "blocked", "cancelled", "stale"},
    "succeeded": {"stale"},
    "failed": {"stale"},
    "blocked": {"stale"},
    "cancelled": {"stale"},
    "skipped_cache": {"stale"},
    "stale": set(),
}
_CACHE_ENVIRONMENT_FIELDS = frozenset({
    "runtime_version", "runtime_code_sha256", "python_implementation", "python_version", "python_abi", "platform_tag",
    "adapter_id", "adapter_version", "adapter_definition_sha256", "adapter_handler_sha256",
    "plugin_id", "plugin_version", "plugin_code_sha256", "dependency_fingerprint_sha256",
})
_CACHE_ENVIRONMENT_HASH_FIELDS = frozenset({
    "runtime_code_sha256", "adapter_definition_sha256", "adapter_handler_sha256", "plugin_code_sha256",
    "dependency_fingerprint_sha256",
})
_RUNTIME_EVENT_TYPES = {
    "approval.required", "approved", "denied", "step.started", "step.succeeded",
    "step.failed", "step.blocked", "step.skipped", "output.published", "cache.reused", "runtime.resumed",
    "runtime.publish_failed", "runtime.checkpoint_failed", "checkpoint.recorded",
}
_RUNTIME_STATE_FIELDS = {
    "plan_sha256", "next_step_index", "source_artifacts", "outputs",
    "step_parameters_sha256", "contracts", "adapters", "planned_to_artifact_ids",
}


class _BoundedArtifactReader:
    """Read-only facade limiting memory per read while allowing streaming loops."""

    def __init__(self, stream: BinaryIO, max_read_bytes: int) -> None:
        self._stream = stream
        self._max_read_bytes = max_read_bytes

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self._max_read_bytes
        return self._stream.read(min(size, self._max_read_bytes))

    def read1(self, size: int = -1) -> bytes:
        return self.read(size)

    def readline(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = self._max_read_bytes
        return self._stream.readline(min(size, self._max_read_bytes))

    def readinto(self, buffer: Any) -> int | None:
        view = memoryview(buffer)
        return self._stream.readinto(view[: self._max_read_bytes])

    def readinto1(self, buffer: Any) -> int | None:
        return self.readinto(buffer)

    def seek(self, offset: int, whence: int = os.SEEK_SET) -> int:
        return self._stream.seek(offset, whence)

    def tell(self) -> int:
        return self._stream.tell()

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def __iter__(self) -> "_BoundedArtifactReader":
        return self

    def __next__(self) -> bytes:
        line = self.readline()
        if not line:
            raise StopIteration
        return line


def _hash_open_stream(stream: BinaryIO) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    stream.seek(0, os.SEEK_SET)
    while True:
        block = stream.read(1024 * 1024)
        if not block:
            break
        size += len(block)
        digest.update(block)
    stream.seek(0, os.SEEK_SET)
    return digest.hexdigest(), size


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


def _normalize_cache_environment(value: Any) -> dict[str, str] | None:
    """Return the complete, canonical cache environment or mark it ineligible.

    Cache key v2 is only reusable when every runtime, adapter, plugin, and
    dependency fingerprint is present. Unknown fields are refused so an
    unstable or misspelled mapping cannot silently become cache evidence.
    """
    if not isinstance(value, Mapping) or set(value) != _CACHE_ENVIRONMENT_FIELDS:
        return None
    normalized: dict[str, str] = {}
    for field in _CACHE_ENVIRONMENT_FIELDS:
        item = value[field]
        limit = 80 if field in {"runtime_version", "python_version", "adapter_version", "plugin_version"} else 160
        if not isinstance(item, str) or not item or item != item.strip() or len(item) > limit:
            return None
        if any(ord(character) < 0x20 or 0x7F <= ord(character) <= 0x9F for character in item):
            return None
        if field == "python_abi" and item == "unknown":
            return None
        if field in {
            "runtime_version", "python_implementation", "python_version", "python_abi", "platform_tag",
            "adapter_id", "adapter_version", "plugin_id", "plugin_version",
        }:
            _check_id(item, f"cache environment.{field}", max_length=limit)
        if field in _CACHE_ENVIRONMENT_HASH_FIELDS:
            if _SHA256_RE.fullmatch(item) is None:
                return None
            item = item.lower()
        normalized[field] = item
    return normalized


def _check_unique_strings(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise InvalidRecordError(f"{label} doit être une liste de chaînes non vides.")
    if len(set(value)) != len(value):
        raise InvalidRecordError(f"{label} ne peut pas contenir de doublons.")
    return value


def _check_manifest_unique_strings(value: Any, label: str, *, max_length: int) -> list[str]:
    """Apply the ProjectManifest schema's per-item bound without changing shared list validation."""
    items = _check_unique_strings(value, label)
    if any(len(item) > max_length for item in items):
        raise InvalidRecordError(f"{label} ne peut pas contenir de chaîne de plus de {max_length} caractères.")
    return items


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
        "max_external_cost_minor_units", "currency", "route_priorities",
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
    if "route_priorities" in value:
        priorities = value["route_priorities"]
        if (
            type(priorities) is not list
            or not 1 <= len(priorities) <= 6
            or any(type(item) is not str or item not in _RESOURCE_POLICY_ROUTE_PRIORITIES for item in priorities)
            or len(set(priorities)) != len(priorities)
        ):
            raise InvalidRecordError(
                "resource_policy.route_priorities doit être une liste non vide de 1 à 6 priorités uniques connues."
            )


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

    def _assert_state_paths(self) -> None:
        """Reject redirected or non-regular local SQLite state paths."""
        try:
            if self.state_dir.is_symlink():
                raise InvalidRecordError("Le dossier .owow ne peut pas être un lien symbolique.")
            if self.state_dir.exists():
                state_info = self.state_dir.lstat()
                if not stat.S_ISDIR(state_info.st_mode):
                    raise InvalidRecordError("Le chemin .owow doit être un dossier local.")
                self.state_dir.resolve(strict=True).relative_to(self.project_dir)
            if self.database_path.is_symlink():
                raise InvalidRecordError("La base SQLite ne peut pas être un lien symbolique.")
            if self.database_path.exists() and not stat.S_ISREG(self.database_path.lstat().st_mode):
                raise InvalidRecordError("index.sqlite3 doit être un fichier régulier.")
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = Path(f"{self.database_path}{suffix}")
                if sidecar.is_symlink():
                    raise InvalidRecordError("Les fichiers auxiliaires SQLite ne peuvent pas être des liens symboliques.")
                if sidecar.exists() and not stat.S_ISREG(sidecar.lstat().st_mode):
                    raise InvalidRecordError("Les fichiers auxiliaires SQLite doivent être réguliers.")
        except InvalidRecordError:
            raise
        except (OSError, ValueError, RuntimeError) as exc:
            raise InvalidRecordError("Les chemins du registre SQLite doivent rester dans le projet.") from exc

    def _assert_manifest_path(self) -> None:
        """Refuse a symlink or special file at the managed manifest path."""
        try:
            if self.manifest_path.is_symlink():
                raise InvalidRecordError("project-manifest.json ne peut pas être un lien symbolique.")
            if self.manifest_path.exists() and not stat.S_ISREG(self.manifest_path.lstat().st_mode):
                raise InvalidRecordError("project-manifest.json doit être un fichier régulier.")
        except InvalidRecordError:
            raise
        except (OSError, RuntimeError) as exc:
            raise InvalidRecordError("Le chemin du manifeste doit être un fichier local régulier.") from exc

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        self._assert_state_paths()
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
        # A pause request is a one-shot control marker keyed by the exact plan
        # digest. It contains no command payload, user text, or artifact data.
        connection.execute(
            "CREATE TABLE IF NOT EXISTS plan_pause_requests ("
            "project_id TEXT NOT NULL, "
            "plan_sha256 TEXT NOT NULL CHECK(length(plan_sha256)=64 AND plan_sha256 NOT GLOB '*[^0-9a-f]*'), "
            "requested_at TEXT NOT NULL, "
            "PRIMARY KEY(project_id, plan_sha256))"
        )
        connection.execute("CREATE INDEX IF NOT EXISTS plan_pause_requested_idx "
                           "ON plan_pause_requests(project_id, requested_at)")
        connection.execute("PRAGMA user_version = 2")
        connection.commit()

    def initialize(self, manifest: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Create the local index and initialize its versioned project manifest.

        Existing metadata is never silently replaced. If a JSON snapshot exists
        without an index, it is imported; otherwise a manifest mapping is
        required for a new project.
        """
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self._assert_manifest_path()
        self._assert_state_paths()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._assert_state_paths()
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

            candidate: Mapping[str, Any] | None = None
            if self.manifest_path.is_file():
                try:
                    candidate = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise InvalidRecordError(f"Lecture du manifeste existant impossible : {exc}") from exc
                if manifest is not None:
                    requested = self._normalize_manifest(manifest)
                    stored_snapshot = self._normalize_manifest(candidate)
                    if any(
                        requested[field] != stored_snapshot[field]
                        for field in manifest
                        if field in stored_snapshot
                    ):
                        raise InvalidRecordError(
                            "Le manifeste JSON existant diffère du mapping fourni; aucun remplacement implicite n'est permis."
                        )
            elif manifest is not None:
                candidate = manifest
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

    def initialize_new(self, manifest: Mapping[str, Any]) -> dict[str, Any]:
        """Create a fresh project without importing or replacing existing state.

        Unlike :meth:`initialize`, this strict entry point refuses any existing
        ``.owow`` directory or managed manifest. It creates the SQLite file
        exclusively and publishes the first manifest snapshot without replace.
        Existing project files outside those managed paths are left untouched.
        """
        normalized = self._normalize_manifest(manifest)
        self.project_dir.mkdir(parents=True, exist_ok=True)
        self._assert_manifest_path()
        self._assert_state_paths()

        if self.manifest_path.exists() or self.manifest_path.is_symlink():
            raise ProjectAlreadyInitializedError(
                "Un manifeste ou un registre OWOW existe déjà; initialisation refusée."
            )
        if self.state_dir.exists() or self.state_dir.is_symlink():
            raise ProjectAlreadyInitializedError(
                "Un manifeste ou un registre OWOW existe déjà; initialisation refusée."
            )

        try:
            self.state_dir.mkdir(mode=0o700)
        except FileExistsError as exc:
            raise ProjectAlreadyInitializedError(
                "Un manifeste ou un registre OWOW existe déjà; initialisation refusée."
            ) from exc
        self._assert_state_paths()

        flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        try:
            database_fd = os.open(self.database_path, flags, 0o600)
        except FileExistsError as exc:
            raise ProjectAlreadyInitializedError(
                "Un manifeste ou un registre OWOW existe déjà; initialisation refusée."
            ) from exc

        try:
            created_info = os.fstat(database_fd)
            os.fsync(database_fd)
        finally:
            os.close(database_fd)
        self._assert_state_paths()
        current_info = self.database_path.lstat()
        if (current_info.st_dev, current_info.st_ino) != (created_info.st_dev, created_info.st_ino):
            raise InvalidRecordError("Le fichier du registre a changé pendant l'initialisation.")

        connection = sqlite3.connect(str(self.database_path), timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            self._migrate(connection)
            self._begin(connection)
            self._save_manifest_in_transaction(connection, normalized)
            connection.commit()
        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise
        finally:
            connection.close()

        self._write_new_manifest_snapshot(normalized)
        return normalized

    def _write_new_manifest_snapshot(self, manifest: Mapping[str, Any]) -> None:
        """Publish the initial snapshot atomically, refusing an existing path."""
        self._assert_manifest_path()
        data = canonical_json_bytes(manifest) + b"\n"
        descriptor, temp_name = tempfile.mkstemp(
            prefix=".project-manifest-", suffix=".tmp", dir=self.project_dir
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temp_name, self.manifest_path)
            except FileExistsError as exc:
                raise ProjectAlreadyInitializedError(
                    "Un manifeste ou un registre OWOW existe déjà; initialisation refusée."
                ) from exc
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
        value["artifact_ids"] = _check_manifest_unique_strings(
            value["artifact_ids"], "artifact_ids", max_length=200
        )
        value["required_capabilities"] = _check_manifest_unique_strings(
            value["required_capabilities"], "required_capabilities", max_length=160
        )
        value["excluded_plugins"] = _check_manifest_unique_strings(
            value["excluded_plugins"], "excluded_plugins", max_length=160
        )
        value["checkpoint_ids"] = _check_manifest_unique_strings(
            value["checkpoint_ids"], "checkpoint_ids", max_length=200
        )
        value["transform_run_ids"] = _check_manifest_unique_strings(
            value["transform_run_ids"], "transform_run_ids", max_length=200
        )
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
                _check_manifest_unique_strings(
                    target["required_capabilities"],
                    f"desired_outputs[{index}].required_capabilities",
                    max_length=160,
                )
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
        self._assert_manifest_path()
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
        self._assert_manifest_path()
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

    def _cache_local_regular_file(self, uri: str) -> Path | None:
        """Resolve a local cache file only when every path component is regular.

        Unlike `_local_path`, this rejects symlinks in every component and does
        not silently follow a mutable alias to different bytes. This is a
        point-in-time check; callers still verify the bytes before reuse.
        """
        parsed = urlsplit(uri)
        if parsed.scheme and parsed.scheme != "file":
            return None
        if parsed.scheme == "file" and parsed.netloc not in ("", "localhost"):
            return None
        candidate = Path(unquote(parsed.path))
        if not candidate.is_absolute():
            candidate = self.project_dir / candidate
        candidate = Path(os.path.abspath(candidate))
        try:
            relative = candidate.relative_to(self.project_dir)
        except (OSError, ValueError, RuntimeError):
            return None
        if not relative.parts:
            return None
        current = self.project_dir
        try:
            for index, component in enumerate(relative.parts):
                current = current / component
                entry = current.lstat()
                if stat.S_ISLNK(entry.st_mode):
                    return None
                if index < len(relative.parts) - 1:
                    if not stat.S_ISDIR(entry.st_mode):
                        return None
                elif not stat.S_ISREG(entry.st_mode):
                    return None
        except (OSError, RuntimeError):
            return None
        return candidate

    @staticmethod
    def _human_relative_parts(relative_path: str) -> tuple[str, ...]:
        """Validate the unambiguous POSIX-relative spelling accepted by import."""
        if (
            not isinstance(relative_path, str)
            or not relative_path
            or len(relative_path) > 4096
            or relative_path != relative_path.strip()
            or "\\" in relative_path
            or "%" in relative_path
            or ":" in relative_path
            or "?" in relative_path
            or "#" in relative_path
            or any(unicodedata.category(char).startswith("C") for char in relative_path)
        ):
            raise InvalidRecordError("Le chemin source doit être un chemin relatif local non ambigu.")
        posix_path = PurePosixPath(relative_path)
        windows_path = PureWindowsPath(relative_path)
        if posix_path.is_absolute() or windows_path.is_absolute() or windows_path.drive:
            raise InvalidRecordError("Le chemin source doit être relatif au projet.")
        parts = tuple(relative_path.split("/"))
        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise InvalidRecordError("Le chemin source ne peut contenir de composant vide, . ou .. .")
        if parts[0] == ".owow" or (len(parts) == 1 and parts[0] == "project-manifest.json"):
            raise InvalidRecordError("Les fichiers internes du projet ne peuvent pas être enregistrés comme source.")
        return parts

    @staticmethod
    def _file_stability_signature(info: os.stat_result) -> tuple[int, ...]:
        return (
            info.st_dev,
            info.st_ino,
            info.st_mode,
            info.st_size,
            getattr(info, "st_mtime_ns", int(info.st_mtime * 1_000_000_000)),
            getattr(info, "st_ctime_ns", int(info.st_ctime * 1_000_000_000)),
        )

    @staticmethod
    def _directory_identity(info: os.stat_result) -> tuple[int, int, int]:
        return (info.st_dev, info.st_ino, info.st_mode)

    def _reject_managed_state_alias(self, file_info: os.stat_result) -> None:
        """Avoid importing a hard-link to files the store itself will mutate."""
        managed_paths = (
            self.manifest_path,
            self.database_path,
            Path(f"{self.database_path}-wal"),
            Path(f"{self.database_path}-shm"),
            Path(f"{self.database_path}-journal"),
        )
        for managed_path in managed_paths:
            try:
                managed_info = managed_path.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise InvalidRecordError("L'état géré du projet ne peut pas être vérifié.") from exc
            if (
                stat.S_ISREG(managed_info.st_mode)
                and (managed_info.st_dev, managed_info.st_ino) == (file_info.st_dev, file_info.st_ino)
            ):
                raise InvalidRecordError("Un fichier d'état géré du projet ne peut pas être importé comme source.")

    def _assert_human_path_snapshot(
        self,
        parts: tuple[str, ...],
        directory_infos: tuple[os.stat_result, ...],
        file_info: os.stat_result,
    ) -> None:
        """Re-walk the path without following links and compare opened identities."""
        current = self.project_dir
        try:
            root_info = current.lstat()
            if not stat.S_ISDIR(root_info.st_mode) or self._directory_identity(root_info) != self._directory_identity(directory_infos[0]):
                raise ArtifactIntegrityError("Le chemin du projet a changé pendant l'enregistrement.")
            for index, component in enumerate(parts[:-1], start=1):
                current = current / component
                component_info = current.lstat()
                if (
                    not stat.S_ISDIR(component_info.st_mode)
                    or stat.S_ISLNK(component_info.st_mode)
                    or self._directory_identity(component_info) != self._directory_identity(directory_infos[index])
                ):
                    raise ArtifactIntegrityError("Le chemin source a changé pendant l'enregistrement.")
            current = current / parts[-1]
            path_info = current.lstat()
        except ArtifactIntegrityError:
            raise
        except OSError as exc:
            raise ArtifactIntegrityError("Le chemin source a changé pendant l'enregistrement.") from exc
        if (
            not stat.S_ISREG(path_info.st_mode)
            or stat.S_ISLNK(path_info.st_mode)
            or self._file_stability_signature(path_info) != self._file_stability_signature(file_info)
        ):
            raise ArtifactIntegrityError("Le fichier source a changé pendant l'enregistrement.")

    def _hash_stable_human_file(self, parts: tuple[str, ...]) -> tuple[Path, str, int]:
        """Hash a regular project file through one read-only, checked descriptor."""
        root_info = self.project_dir.lstat()
        if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode):
            raise InvalidRecordError("La racine du projet doit être un dossier local régulier.")

        nofollow = getattr(os, "O_NOFOLLOW", 0)
        nonblock = getattr(os, "O_NONBLOCK", 0)
        cloexec = getattr(os, "O_CLOEXEC", 0)
        directory_flag = getattr(os, "O_DIRECTORY", 0)
        root_flags = os.O_RDONLY | directory_flag | nofollow | cloexec
        file_flags = os.O_RDONLY | nofollow | nonblock | cloexec | getattr(os, "O_BINARY", 0)
        path = self.project_dir.joinpath(*parts)
        directory_infos: list[os.stat_result] = [root_info]
        descriptors: list[int] = []
        file_descriptor: int | None = None
        try:
            root_fd = os.open(self.project_dir, root_flags)
            descriptors.append(root_fd)
            opened_root = os.fstat(root_fd)
            if (
                not stat.S_ISDIR(opened_root.st_mode)
                or self._directory_identity(opened_root) != self._directory_identity(root_info)
            ):
                raise ArtifactIntegrityError("La racine du projet a changé pendant l'enregistrement.")
            directory_infos[0] = opened_root

            if os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd:
                parent_fd = root_fd
                for component in parts[:-1]:
                    before_dir = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                    if not stat.S_ISDIR(before_dir.st_mode) or stat.S_ISLNK(before_dir.st_mode):
                        raise InvalidRecordError("Chaque répertoire source doit être un dossier local sans lien symbolique.")
                    next_fd = os.open(
                        component,
                        os.O_RDONLY | directory_flag | nofollow | cloexec,
                        dir_fd=parent_fd,
                    )
                    descriptors.append(next_fd)
                    opened_dir = os.fstat(next_fd)
                    if (
                        not stat.S_ISDIR(opened_dir.st_mode)
                        or self._directory_identity(opened_dir) != self._directory_identity(before_dir)
                    ):
                        raise ArtifactIntegrityError("Un répertoire source a changé pendant l'ouverture.")
                    directory_infos.append(opened_dir)
                    parent_fd = next_fd

                file_name = parts[-1]
                before_file = os.stat(file_name, dir_fd=parent_fd, follow_symlinks=False)
                if not stat.S_ISREG(before_file.st_mode) or stat.S_ISLNK(before_file.st_mode):
                    raise InvalidRecordError("Le fichier source doit être un fichier régulier sans lien symbolique.")
                self._reject_managed_state_alias(before_file)
                file_descriptor = os.open(file_name, file_flags, dir_fd=parent_fd)
            else:
                current = self.project_dir
                for component in parts[:-1]:
                    current = current / component
                    before_dir = current.lstat()
                    if not stat.S_ISDIR(before_dir.st_mode) or stat.S_ISLNK(before_dir.st_mode):
                        raise InvalidRecordError("Chaque répertoire source doit être un dossier local sans lien symbolique.")
                    directory_infos.append(before_dir)
                before_file = path.lstat()
                if not stat.S_ISREG(before_file.st_mode) or stat.S_ISLNK(before_file.st_mode):
                    raise InvalidRecordError("Le fichier source doit être un fichier régulier sans lien symbolique.")
                self._reject_managed_state_alias(before_file)
                file_descriptor = os.open(path, file_flags)

            opened_file = os.fstat(file_descriptor)
            if (
                not stat.S_ISREG(opened_file.st_mode)
                or self._file_stability_signature(opened_file) != self._file_stability_signature(before_file)
            ):
                raise ArtifactIntegrityError("Le fichier source a changé pendant l'ouverture.")
            self._reject_managed_state_alias(opened_file)

            digest = hashlib.sha256()
            byte_count = 0
            while True:
                block = os.read(file_descriptor, _HUMAN_IMPORT_CHUNK_BYTES)
                if not block:
                    break
                byte_count += len(block)
                digest.update(block)

            after_file = os.fstat(file_descriptor)
            if (
                self._file_stability_signature(opened_file) != self._file_stability_signature(after_file)
                or byte_count != after_file.st_size
            ):
                raise ArtifactIntegrityError("Le fichier source a changé pendant le calcul de son hash.")
            if os.open in os.supports_dir_fd and os.stat in os.supports_dir_fd:
                parent_fd = descriptors[-1]
                path_after = os.stat(parts[-1], dir_fd=parent_fd, follow_symlinks=False)
            else:
                path_after = path.lstat()
            if self._file_stability_signature(path_after) != self._file_stability_signature(after_file):
                raise ArtifactIntegrityError("Le chemin source a changé pendant le calcul de son hash.")
            self._assert_human_path_snapshot(parts, tuple(directory_infos), after_file)
            return path, digest.hexdigest(), byte_count
        except (InvalidRecordError, ArtifactIntegrityError):
            raise
        except OSError as exc:
            raise InvalidRecordError("Le fichier source local est indisponible ou non pris en charge.") from exc
        finally:
            if file_descriptor is not None:
                os.close(file_descriptor)
            for descriptor in reversed(descriptors):
                os.close(descriptor)

    def _normalize_artifact(
        self,
        artifact: Mapping[str, Any],
        *,
        verified_local: tuple[Path, str, int] | None = None,
    ) -> tuple[dict[str, Any], str]:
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

        if verified_local is None:
            local_path = self._local_path(value["uri"])
            uri_key = str(local_path) if local_path is not None else value["uri"]
        else:
            local_path, verified_hash, verified_size = verified_local
            if (
                not local_path.is_absolute()
                or not _SHA256_RE.fullmatch(verified_hash)
                or not isinstance(verified_size, int)
                or isinstance(verified_size, bool)
                or verified_size < 0
            ):
                raise InvalidRecordError("Les preuves du fichier humain ne sont pas valides.")
            uri_key = str(local_path)
        if "sha256" in value and (
            not isinstance(value["sha256"], str) or not _SHA256_RE.fullmatch(value["sha256"])
        ):
            raise InvalidRecordError("Artifact.sha256 doit être un hash SHA-256 hexadécimal.")
        if "sha256" in value:
            value["sha256"] = value["sha256"].lower()
        if verified_local is not None:
            actual_hash, actual_size = verified_hash, verified_size
            supplied_hash = value.get("sha256")
            supplied_size = value.get("size_bytes")
            if supplied_hash is not None and supplied_hash.lower() != actual_hash:
                raise ArtifactIntegrityError("Le SHA-256 déclaré ne correspond pas au fichier local.")
            if supplied_size is not None and supplied_size != actual_size:
                raise ArtifactIntegrityError("La taille déclarée ne correspond pas au fichier local.")
            value["sha256"] = actual_hash.lower()
            value["size_bytes"] = actual_size
            provenance.setdefault("content_hash_algorithm", "sha256")
        elif local_path is not None and local_path.is_file():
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
        return self._register_normalized_artifact(value, uri_key)

    def register_human_file(
        self,
        relative_path: str,
        *,
        artifact_id: str,
        kind: str,
        media_type: str,
        format: str,
    ) -> dict[str, Any]:
        """Register a project-local regular file as immutable human input.

        The source path is a strict POSIX-relative spelling. Hashing reads the
        already-open file descriptor in bounded blocks and verifies the file
        identity and metadata before and after the read. The source bytes are
        never copied, moved, opened for writing, or modified.
        """
        parts = self._human_relative_parts(relative_path)
        artifact_id = _check_id(artifact_id, "artifact_id")
        kind = _check_id(kind, "kind", max_length=160)
        media_type = _check_id(media_type, "media_type", max_length=200)
        format = _check_id(format, "format", max_length=80)
        normalized_uri = PurePosixPath(*parts).as_posix()
        local_path, actual_hash, actual_size = self._hash_stable_human_file(parts)
        # Inspect and hash the source before manifest repair can replace a
        # stale snapshot that might itself share this file's inode.
        self.load_manifest()
        imported_at = _utc_now()
        artifact = {
            "schema_version": _JSON_SCHEMA_VERSION,
            "artifact_id": artifact_id,
            "kind": kind,
            "media_type": media_type,
            "format": format,
            "uri": normalized_uri,
            "size_bytes": actual_size,
            "sha256": actual_hash,
            "owner": "human",
            "locked": True,
            "overwrite_policy": "never",
            "created_at": imported_at,
            "metadata": {},
            "provenance": {
                "origin": "imported",
                "source_artifact_ids": [],
                "source_uri": normalized_uri,
                "imported_at": imported_at,
                "content_hash_algorithm": "sha256",
            },
        }
        value, uri_key = self._normalize_artifact(
            artifact,
            verified_local=(local_path, actual_hash, actual_size),
        )
        existing = self.get_artifact(artifact_id)
        if existing is not None:
            candidate = dict(value)
            candidate["created_at"] = existing.get("created_at")
            candidate_provenance = dict(candidate["provenance"])
            candidate_provenance["imported_at"] = existing.get("provenance", {}).get("imported_at")
            candidate["provenance"] = candidate_provenance
            if existing == candidate:
                return existing
            raise ArtifactConflictError("Cet artifact_id existe déjà avec un enregistrement différent.")
        return self._register_normalized_artifact(value, uri_key)

    def import_human_file(
        self,
        source_path: str | Path,
        relative_copy_to: str,
        *,
        artifact_id: str,
        kind: str,
        media_type: str,
        format: str,
    ) -> dict[str, Any]:
        """Copy a stable external local file into this project and register it.

        Source and destination components are opened relative to directory file
        descriptors with no-follow flags. The source is never modified. The
        destination must be new; only the file created by this call is removed
        on failure, and only while its device/inode identity still matches.
        Newly created destination parent directories may remain empty after an
        error.
        """

        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
            raise InvalidRecordError("L’import local sûr n’est pas pris en charge sur ce système.")
        if any(
            operation not in os.supports_dir_fd
            for operation in (os.open, os.stat, os.mkdir, os.unlink)
        ):
            raise InvalidRecordError("L’import local sûr exige les opérations de fichiers relatives à un dossier.")

        artifact_id = _check_id(artifact_id, "artifact_id")
        kind = _check_id(kind, "kind", max_length=160)
        media_type = _check_id(media_type, "media_type", max_length=200)
        format = _check_id(format, "format", max_length=80)
        destination_parts = self._human_relative_parts(relative_copy_to)
        if self.get_artifact(artifact_id) is not None:
            raise ArtifactConflictError("Cet artifact_id existe déjà.")
        self.load_manifest()

        try:
            raw_source = os.fspath(source_path)
        except (TypeError, ValueError) as exc:
            raise InvalidRecordError("La source doit être un chemin local valide.") from exc
        if (
            not isinstance(raw_source, str)
            or not raw_source
            or raw_source != raw_source.strip()
            or len(raw_source) > 4096
            or any(character in raw_source for character in ("\\", "%", ":", "?", "#", "\x00"))
            or any(unicodedata.category(character).startswith("C") for character in raw_source)
            or "://" in raw_source
        ):
            raise InvalidRecordError("La source doit être un chemin local non ambigu, sans URI distante.")
        parsed_source = urlsplit(raw_source)
        if parsed_source.scheme or parsed_source.netloc:
            raise InvalidRecordError("Les URI et sources distantes ne peuvent pas être importées.")
        expanded_source = os.path.expanduser(raw_source)
        if not expanded_source or len(expanded_source) > 4096 or expanded_source.startswith("//"):
            raise InvalidRecordError("Le chemin de source est invalide ou ambigu.")
        source_is_absolute = expanded_source.startswith("/")
        source_components = expanded_source.split("/")
        if source_is_absolute:
            source_components = source_components[1:]
        if not source_components or any(component in {"", "."} for component in source_components):
            raise InvalidRecordError("Le chemin source contient un composant vide ou ambigu.")
        source_components_tuple = tuple(source_components)
        source_for_uri = Path(os.path.abspath(expanded_source))
        try:
            source_uri = source_for_uri.as_uri()
            _check_id(source_uri, "provenance.source_uri", max_length=4096)
        except (OSError, RuntimeError, ValueError) as exc:
            raise InvalidRecordError("Le chemin source ne peut pas être enregistré comme URI locale.") from exc

        destination_uri = PurePosixPath(*destination_parts).as_posix()
        destination_path = self.project_dir.joinpath(*destination_parts)
        for existing in self.list_artifacts():
            existing_uri = existing.get("uri")
            if not isinstance(existing_uri, str):
                continue
            try:
                existing_local = self._local_path(existing_uri)
            except InvalidRecordError:
                continue
            if existing_local == destination_path:
                raise ArtifactConflictError("Le chemin de destination est déjà associé à un artefact.")

        nofollow = os.O_NOFOLLOW
        cloexec = getattr(os, "O_CLOEXEC", 0)
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | nofollow | cloexec
        source_flags = os.O_RDONLY | nofollow | getattr(os, "O_NONBLOCK", 0) | cloexec | getattr(os, "O_BINARY", 0)
        destination_flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | nofollow | cloexec | getattr(os, "O_BINARY", 0)

        source_directories: list[int] = []
        destination_directories: list[int] = []
        source_fd: int | None = None
        destination_fd: int | None = None
        created_destination: os.stat_result | None = None
        destination_parent_fd: int | None = None
        artifact_record: dict[str, Any] | None = None
        try:
            source_root_fd = os.open("/" if source_is_absolute else ".", directory_flags)
            source_directories.append(source_root_fd)
            source_directory_infos: list[os.stat_result] = [os.fstat(source_root_fd)]
            for component in source_components_tuple[:-1]:
                parent_fd = source_directories[-1]
                before_directory: os.stat_result | None = None
                if component != "..":
                    before_directory = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                    if not stat.S_ISDIR(before_directory.st_mode) or stat.S_ISLNK(before_directory.st_mode):
                        raise InvalidRecordError("Chaque dossier source doit être un dossier régulier sans lien symbolique.")
                next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
                opened_directory = os.fstat(next_fd)
                if (
                    not stat.S_ISDIR(opened_directory.st_mode)
                    or (before_directory is not None and self._directory_identity(opened_directory) != self._directory_identity(before_directory))
                ):
                    os.close(next_fd)
                    raise ArtifactIntegrityError("Un dossier source a changé pendant son ouverture.")
                source_directories.append(next_fd)
                source_directory_infos.append(opened_directory)

            source_parent_fd = source_directories[-1]
            source_name = source_components_tuple[-1]
            source_path_info = os.stat(source_name, dir_fd=source_parent_fd, follow_symlinks=False)
            if not stat.S_ISREG(source_path_info.st_mode) or stat.S_ISLNK(source_path_info.st_mode):
                raise InvalidRecordError("La source doit être un fichier régulier sans lien symbolique.")
            self._reject_managed_state_alias(source_path_info)
            source_fd = os.open(source_name, source_flags, dir_fd=source_parent_fd)
            source_before = os.fstat(source_fd)
            if (
                not stat.S_ISREG(source_before.st_mode)
                or self._file_stability_signature(source_before) != self._file_stability_signature(source_path_info)
            ):
                raise ArtifactIntegrityError("La source a changé pendant son ouverture.")
            self._reject_managed_state_alias(source_before)

            root_info = self.project_dir.lstat()
            if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode):
                raise InvalidRecordError("La racine du projet doit être un dossier régulier.")
            root_fd = os.open(self.project_dir, directory_flags)
            destination_directories.append(root_fd)
            destination_directory_infos: list[os.stat_result] = [os.fstat(root_fd)]
            if self._directory_identity(destination_directory_infos[0]) != self._directory_identity(root_info):
                raise ArtifactIntegrityError("La racine du projet a changé pendant l’ouverture.")
            for component in destination_parts[:-1]:
                parent_fd = destination_directories[-1]
                try:
                    before_directory = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                except FileNotFoundError:
                    try:
                        os.mkdir(component, 0o700, dir_fd=parent_fd)
                    except FileExistsError:
                        pass
                    before_directory = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                if not stat.S_ISDIR(before_directory.st_mode) or stat.S_ISLNK(before_directory.st_mode):
                    raise InvalidRecordError("Chaque dossier de destination doit être un dossier régulier sans lien symbolique.")
                next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
                opened_directory = os.fstat(next_fd)
                if self._directory_identity(opened_directory) != self._directory_identity(before_directory):
                    os.close(next_fd)
                    raise ArtifactIntegrityError("Un dossier de destination a changé pendant son ouverture.")
                destination_directories.append(next_fd)
                destination_directory_infos.append(opened_directory)

            destination_parent_fd = destination_directories[-1]
            destination_name = destination_parts[-1]
            try:
                os.stat(destination_name, dir_fd=destination_parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ArtifactConflictError("Le fichier de destination existe déjà.")
            destination_fd = os.open(destination_name, destination_flags, 0o600, dir_fd=destination_parent_fd)
            created_destination = os.fstat(destination_fd)
            if not stat.S_ISREG(created_destination.st_mode):
                raise ArtifactIntegrityError("Le fichier de destination créé n’est pas régulier.")

            digest = hashlib.sha256()
            copied_size = 0
            while True:
                block = os.read(source_fd, _HUMAN_IMPORT_CHUNK_BYTES)
                if not block:
                    break
                digest.update(block)
                copied_size += len(block)
                view = memoryview(block)
                while view:
                    written = os.write(destination_fd, view)
                    if written <= 0:
                        raise OSError("Écriture locale incomplète.")
                    view = view[written:]
            os.fsync(destination_fd)
            copied_hash = digest.hexdigest()

            source_after = os.fstat(source_fd)
            if (
                self._file_stability_signature(source_before) != self._file_stability_signature(source_after)
                or copied_size != source_after.st_size
            ):
                raise ArtifactIntegrityError("La source a changé pendant sa copie.")

            def recheck_source_path() -> None:
                current_fd = os.dup(source_directories[0])
                try:
                    for index, component in enumerate(source_components_tuple[:-1], start=1):
                        parent_fd = current_fd
                        if component != "..":
                            before_directory = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                            if not stat.S_ISDIR(before_directory.st_mode) or stat.S_ISLNK(before_directory.st_mode):
                                raise ArtifactIntegrityError("Un dossier source a changé pendant la copie.")
                        next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
                        opened_directory = os.fstat(next_fd)
                        if self._directory_identity(opened_directory) != self._directory_identity(source_directory_infos[index]):
                            os.close(next_fd)
                            raise ArtifactIntegrityError("Un dossier source a changé pendant la copie.")
                        os.close(current_fd)
                        current_fd = next_fd
                    path_after = os.stat(source_name, dir_fd=current_fd, follow_symlinks=False)
                    if (
                        not stat.S_ISREG(path_after.st_mode)
                        or stat.S_ISLNK(path_after.st_mode)
                        or self._file_stability_signature(path_after) != self._file_stability_signature(source_after)
                    ):
                        raise ArtifactIntegrityError("Le chemin source a changé pendant la copie.")
                except (ArtifactIntegrityError, InvalidRecordError):
                    raise
                except OSError as exc:
                    raise ArtifactIntegrityError("Le chemin source a changé pendant la copie.") from exc
                finally:
                    os.close(current_fd)

            recheck_source_path()

            destination_after_write = os.fstat(destination_fd)
            if (
                not stat.S_ISREG(destination_after_write.st_mode)
                or destination_after_write.st_size != copied_size
                or (destination_after_write.st_dev, destination_after_write.st_ino)
                != (created_destination.st_dev, created_destination.st_ino)
            ):
                raise ArtifactIntegrityError("La copie locale a changé pendant l’écriture.")
            os.lseek(destination_fd, 0, os.SEEK_SET)
            copied_digest = hashlib.sha256()
            verified_size = 0
            while True:
                block = os.read(destination_fd, _HUMAN_IMPORT_CHUNK_BYTES)
                if not block:
                    break
                copied_digest.update(block)
                verified_size += len(block)
            destination_after_read = os.fstat(destination_fd)
            if (
                self._file_stability_signature(destination_after_write)
                != self._file_stability_signature(destination_after_read)
                or verified_size != copied_size
                or copied_digest.hexdigest() != copied_hash
            ):
                raise ArtifactIntegrityError("La copie locale ne correspond pas à la source vérifiée.")

            destination_path_info = os.stat(destination_name, dir_fd=destination_parent_fd, follow_symlinks=False)
            if self._file_stability_signature(destination_path_info) != self._file_stability_signature(destination_after_read):
                raise ArtifactIntegrityError("Le chemin de destination a changé pendant sa copie.")
            self._assert_human_path_snapshot(
                destination_parts,
                tuple(destination_directory_infos),
                destination_after_read,
            )

            imported_at = _utc_now()
            artifact = {
                "schema_version": _JSON_SCHEMA_VERSION,
                "artifact_id": artifact_id,
                "kind": kind,
                "media_type": media_type,
                "format": format,
                "uri": destination_uri,
                "size_bytes": copied_size,
                "sha256": copied_hash,
                "owner": "human",
                "locked": True,
                "overwrite_policy": "never",
                "created_at": imported_at,
                "metadata": {},
                "provenance": {
                    "origin": "imported",
                    "source_artifact_ids": [],
                    "source_uri": source_uri,
                    "imported_at": imported_at,
                    "content_hash_algorithm": "sha256",
                },
            }
            artifact_record, uri_key = self._normalize_artifact(
                artifact,
                verified_local=(destination_path, copied_hash, copied_size),
            )
            self._register_normalized_artifact(artifact_record, uri_key)
            return artifact_record
        except BaseException:
            if (
                destination_fd is not None
                and created_destination is not None
                and destination_parent_fd is not None
            ):
                try:
                    self._cleanup_unreferenced_human_import_copy(
                        destination_path,
                        destination_parts[-1],
                        destination_parent_fd,
                        created_destination,
                    )
                except BaseException:
                    # The registry state could not be verified. Preserve the
                    # copy rather than risk unlinking another artifact's URI.
                    pass
            raise
        finally:
            if destination_fd is not None:
                os.close(destination_fd)
            if source_fd is not None:
                os.close(source_fd)
            for descriptor in reversed(destination_directories):
                os.close(descriptor)
            for descriptor in reversed(source_directories):
                os.close(descriptor)

    def _cleanup_unreferenced_human_import_copy(
        self,
        destination_path: Path,
        destination_name: str,
        destination_parent_fd: int,
        created_destination: os.stat_result,
    ) -> bool:
        """Remove an owned import copy only while no artifact references it.

        The immediate SQLite write transaction serializes this check with
        artifact registration in this project. Any invalid or unresolvable URI
        raises; the caller treats that as uncertain and preserves the file.
        """

        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            self._begin(connection)
            rows = connection.execute(
                "SELECT payload_json FROM artifacts WHERE project_id=?",
                (project_id,),
            ).fetchall()
            for row in rows:
                artifact = json.loads(row["payload_json"])
                uri = artifact.get("uri")
                if not isinstance(uri, str):
                    raise InvalidRecordError("Une URI d’artefact ne peut pas être vérifiée pour le nettoyage.")
                local_path = self._local_path(uri)
                if local_path == destination_path:
                    connection.rollback()
                    return False

            try:
                current_destination = os.stat(
                    destination_name,
                    dir_fd=destination_parent_fd,
                    follow_symlinks=False,
                )
            except FileNotFoundError:
                connection.commit()
                return False
            if (
                not stat.S_ISREG(current_destination.st_mode)
                or (current_destination.st_dev, current_destination.st_ino)
                != (created_destination.st_dev, created_destination.st_ino)
            ):
                connection.commit()
                return False
            os.unlink(destination_name, dir_fd=destination_parent_fd)
            connection.commit()
            return True

    def _register_normalized_artifact(self, value: dict[str, Any], uri_key: str) -> dict[str, Any]:
        """Persist a validated artifact record and its lineage transactionally."""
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
            # Exact idempotent records returned above do not depend on the
            # current file still existing; this check protects new inserts.
            if value.get("owner") == "human":
                uri = value.get("uri")
                parsed_uri = urlsplit(uri) if isinstance(uri, str) else None
                if (
                    parsed_uri is not None
                    and not parsed_uri.scheme
                    and not parsed_uri.netloc
                    and not Path(uri).is_absolute()
                ):
                    # Human files registered by path are hashed before this
                    # transaction starts. Reopen and hash again while holding
                    # BEGIN IMMEDIATE so a concurrent import cleanup cannot
                    # remove the file between that initial hash and insertion.
                    parts = self._human_relative_parts(uri)
                    current_path, current_hash, current_size = self._hash_stable_human_file(parts)
                    if (
                        current_path != Path(uri_key)
                        or current_hash != value.get("sha256")
                        or current_size != value.get("size_bytes")
                    ):
                        raise ArtifactIntegrityError(
                            "Le fichier humain local a changé depuis sa validation initiale."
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

        A remote/opaque URI is never fetched. Its recorded hash is informational;
        J5 cache eligibility excludes remote URIs until a trusted content-addressed
        storage contract can validate the URI against its digest.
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
            allowed={"eligible", "state", "key_sha256", "basis", "key_version", "environment"},
        )
        key_version = cache.get("key_version", 1)
        if not isinstance(key_version, int) or isinstance(key_version, bool) or key_version not in {1, 2}:
            raise InvalidRecordError("TransformRun.cache.key_version n'est pas prise en charge.")
        if not isinstance(cache.get("state"), str) or cache.get("state") not in {"not_checked", "miss", "hit", "not_eligible", "invalidated"}:
            raise InvalidRecordError("TransformRun.cache.state n'est pas reconnu.")
        if "key_sha256" in cache and (
            not isinstance(cache["key_sha256"], str) or not _SHA256_RE.fullmatch(cache["key_sha256"])
        ):
            raise InvalidRecordError("TransformRun.cache.key_sha256 doit être un SHA-256.")
        if "basis" in cache:
            basis_values = cache["basis"]
            valid_basis = {
                "contract_version", "contract_definition", "input_hashes", "parameters",
                "plugin_version", "plugin_definition", "environment",
            }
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
            if key_version >= 2:
                required_basis.update({"contract_definition", "plugin_definition", "environment"})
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
            if key_version >= 2:
                environment = _normalize_cache_environment(cache.get("environment"))
                if environment is None or environment != cache.get("environment"):
                    raise InvalidRecordError("Un run éligible key-v2 doit contenir l'environnement stable complet.")
        if "cached_from_run_id" in value:
            _check_id(value["cached_from_run_id"], "TransformRun.cached_from_run_id")
            if value["status"] not in {"skipped_cache", "stale"}:
                raise InvalidRecordError("cached_from_run_id n'est permis que sur un run skipped_cache ou stale.")
        if value["status"] == "skipped_cache":
            cache = value["cache"]
            if (
                "cached_from_run_id" not in value
                or not value["output_artifact_ids"]
                or cache.get("eligible") is not True
                or cache.get("state") != "hit"
                or cache.get("key_version") != 2
            ):
                raise InvalidRecordError("Un run skipped_cache doit référencer une source vérifiée key-v2 et ses sorties.")
        if value["status"] == "stale" and "cached_from_run_id" in value:
            cache = value["cache"]
            if (
                not value["output_artifact_ids"]
                or cache.get("eligible") is not True
                or cache.get("state") != "invalidated"
                or cache.get("key_version") != 2
            ):
                raise InvalidRecordError("Un run cache devenu stale doit conserver sa source et son cache key-v2 invalidé.")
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
        *,
        parameter_sha256: str | None = None,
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
        if not isinstance(execution.get("side_effects"), bool):
            raise InvalidRecordError("TransformContract.execution.side_effects doit être booléen.")
        if "cacheable" in execution and not isinstance(execution["cacheable"], bool):
            raise InvalidRecordError("TransformContract.execution.cacheable doit être booléen.")
        parameter_hash = (
            self._validate_runtime_parameter_sha256(parameter_sha256)
            if parameter_sha256 is not None
            else sha256_json(parameters)
        )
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
            parsed_uri = urlsplit(artifact["uri"])
            remote_uri = bool(parsed_uri.scheme and parsed_uri.scheme != "file") or (
                parsed_uri.scheme == "file" and parsed_uri.netloc not in ("", "localhost")
            )
            if remote_uri:
                # A free-form metadata flag is not proof that a remote object
                # is immutable/content addressed. Cache only local files until
                # a storage contract can validate remote CAS digests.
                all_hashes_available = False
            elif self._cache_local_regular_file(artifact["uri"]) is None:
                # Directories, symlinks, missing paths, and paths outside the
                # project are not safe cache inputs even if metadata claims a
                # content address.
                all_hashes_available = False
            if current_hash is None:
                all_hashes_available = False
            else:
                input_hashes.append(current_hash)
        if len(input_hashes) != len(input_artifact_ids):
            all_hashes_available = False
        deterministic = execution.get("deterministic") is True
        cacheable = execution.get("cacheable") is True
        cache_environment = _normalize_cache_environment(environment)
        plugin_id = _check_id(plugin.get("plugin_id"), "plugin.plugin_id")
        plugin_version = _check_id(plugin.get("version"), "plugin.version", max_length=80)
        if cache_environment is not None and (
            cache_environment["plugin_id"] != plugin_id
            or cache_environment["plugin_version"] != plugin_version
        ):
            cache_environment = None
        eligible = (
            deterministic
            and cacheable
            and execution["side_effects"] is False
            and all_hashes_available
            and cache_environment is not None
        )
        basis = [
            "contract_version", "contract_definition", "input_hashes", "parameters",
            "plugin_version", "plugin_definition",
        ]
        if cache_environment is not None:
            basis.append("environment")
        contract_sha256 = sha256_json(contract_value)
        plugin_sha256 = sha256_json(plugin)
        key_payload = {
            "key_version": 2,
            "contract_id": contract_id,
            "contract_version": contract_version,
            "contract_sha256": contract_sha256,
            "plugin_id": plugin_id,
            "plugin_version": plugin_version,
            "plugin_sha256": plugin_sha256,
            "input_artifact_ids": input_artifact_ids,
            "input_sha256": input_hashes,
            "parameter_sha256": parameter_hash,
        }
        if cache_environment is not None:
            key_payload["environment"] = cache_environment
        key = sha256_json(key_payload) if eligible else None
        cache = {
            "eligible": eligible,
            "state": "not_checked" if eligible else "not_eligible",
            "key_version": 2,
        }
        if eligible and key:
            cache["key_sha256"] = key
            cache["basis"] = basis
            cache["environment"] = cache_environment
        return cache, input_hashes if all_hashes_available else None, key, parameter_hash

    @staticmethod
    def _validate_runtime_parameter_sha256(value: Any) -> str:
        """Validate the private digest passed by a bounded RuntimeEngine snapshot."""
        if (
            type(value) is not str
            or len(value) != 64
            or _SHA256_RE.fullmatch(value) is None
            or value != value.lower()
        ):
            raise InvalidRecordError("runtime parameter SHA-256 invalide.")
        return value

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
        return self._prepare_transform_run(
            contract,
            input_artifact_ids,
            parameters,
            output_artifact_ids=output_artifact_ids,
            environment=environment,
            run_id=run_id,
        )

    def _prepare_transform_run_with_parameter_sha256(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None,
        *,
        parameter_sha256: str,
        output_artifact_ids: list[str] | None = None,
        environment: Mapping[str, Any] | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        digest = self._validate_runtime_parameter_sha256(parameter_sha256)
        return self._prepare_transform_run(
            contract,
            input_artifact_ids,
            parameters,
            output_artifact_ids=output_artifact_ids,
            environment=environment,
            run_id=run_id,
            parameter_sha256=digest,
        )

    def _prepare_transform_run(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None = None,
        *,
        output_artifact_ids: list[str] | None = None,
        environment: Mapping[str, Any] | None = None,
        run_id: str | None = None,
        parameter_sha256: str | None = None,
    ) -> dict[str, Any]:
        contract_value = _require_mapping(contract, "TransformContract")
        input_ids = _check_unique_strings(input_artifact_ids, "input_artifact_ids")
        output_ids = _check_unique_strings(output_artifact_ids or [], "output_artifact_ids")
        params = _require_mapping(parameters or {}, "parameters")
        cache, input_hashes, _, parameter_hash = self._cache_details(
            contract_value,
            input_ids,
            params,
            environment,
            parameter_sha256=parameter_sha256,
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
        if value["status"] == "skipped_cache" or "cached_from_run_id" in value:
            raise InvalidRunTransitionError(
                "Utilisez record_cached_run pour enregistrer un cache hit vérifié."
            )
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
            if status == "running":
                approval_rows = connection.execute(
                    "SELECT sequence, event_json FROM run_events WHERE project_id=? AND run_id=? ORDER BY sequence",
                    (project_id, run_id),
                ).fetchall()
                events = [json.loads(item["event_json"]) for item in approval_rows]
                required_index = next(
                    (index for index in range(len(events) - 1, -1, -1) if events[index].get("event_type") == "approval.required"),
                    None,
                )
                if required_index is not None:
                    required_event = events[required_index]
                    digest = required_event.get("details", {}).get("approval_digest")
                    decisions = [
                        event.get("event_type")
                        for event in events[required_index + 1 :]
                        if event.get("event_type") in {"approved", "denied"}
                        and event.get("details", {}).get("approval_digest") == digest
                    ]
                    if not decisions or decisions[-1] != "approved":
                        raise InvalidRunTransitionError(
                            "Un run avec approbation requise doit rester planned jusqu'au digest approuvé."
                        )
            value = json.loads(row["payload_json"])
            value.update(changes)
            value["status"] = status
            if status == "stale":
                value["cache"]["state"] = "invalidated"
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
        _validate_datetime(value["created_at"], "Checkpoint.created_at")
        value["metadata"] = _require_mapping(value.get("metadata", {}), "Checkpoint.metadata")
        value["extensions"] = _require_mapping(value.get("extensions", {}), "Checkpoint.extensions")
        _validate_extensions(value["extensions"], "Checkpoint.extensions")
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
                stored_checkpoint = json.loads(existing[0])
                candidate = dict(value)
                candidate["created_at"] = stored_checkpoint.get("created_at")
                if stored_checkpoint != candidate:
                    raise ArtifactConflictError("Un checkpoint immuable existe déjà sous cet ID.")
                connection.commit()
                return stored_checkpoint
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
        """Return the run's current checkpoint pointer, after verifying its hash."""
        project_id = self.load_manifest()["project_id"]
        run = self.get_run(run_id)
        if run is None:
            raise UnknownRunError(run_id)
        with self._connection() as connection:
            if run.get("checkpoint_id"):
                row = connection.execute(
                    "SELECT checkpoint_id FROM checkpoints WHERE project_id=? AND run_id=? AND checkpoint_id=?",
                    (project_id, run_id, run["checkpoint_id"]),
                ).fetchone()
            else:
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
        """Return a matching succeeded run only when every cache fact is verified.

        Invalid or incomplete candidate evidence is a cache miss. A hit returns
        the run plus an ephemeral ``verified_outputs`` list; that extra response
        key is never persisted. The runtime still compares outputs with its
        current planned ports.
        """
        return self._find_cached_run(
            contract,
            input_artifact_ids,
            parameters,
            environment=environment,
        )

    def _find_cached_run_with_parameter_sha256(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None,
        *,
        parameter_sha256: str,
        environment: Mapping[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        digest = self._validate_runtime_parameter_sha256(parameter_sha256)
        return self._find_cached_run(
            contract,
            input_artifact_ids,
            parameters,
            environment=environment,
            parameter_sha256=digest,
        )

    def _find_cached_run(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None = None,
        *,
        environment: Mapping[str, Any] | None = None,
        parameter_sha256: str | None = None,
    ) -> dict[str, Any] | None:
        input_ids = _check_unique_strings(input_artifact_ids, "input_artifact_ids")
        params = _require_mapping(parameters or {}, "parameters")
        try:
            cache, input_hashes, key, parameter_hash = self._cache_details(
                contract,
                input_ids,
                params,
                environment,
                parameter_sha256=parameter_sha256,
            )
        except (
            ArtifactChangedError,
            InvalidRecordError,
            OSError,
            TypeError,
            UnknownArtifactError,
            ValueError,
        ):
            return None
        if not cache["eligible"] or not key or input_hashes is None:
            return None
        project_id = self.load_manifest()["project_id"]
        contract_value = _require_mapping(contract, "TransformContract")
        plugin = contract_value.get("plugin")
        if not isinstance(plugin, Mapping):
            return None
        contract_id = contract_value.get("contract_id")
        contract_version = contract_value.get("version")
        plugin_id = plugin.get("plugin_id")
        plugin_version = plugin.get("version")
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT run_id, cache_key_sha256, cache_eligible, cache_state, stale, status "
                "FROM transform_runs WHERE project_id=? AND contract_id=? AND contract_version=? "
                "AND cache_key_sha256=? AND cache_eligible=1 AND status='succeeded' AND stale=0 "
                "ORDER BY created_at DESC",
                (project_id, contract_id, contract_version, key),
            ).fetchall()
        for row in rows:
            try:
                run = self.get_run(row["run_id"])
                if run is None:
                    continue
                run_cache = run.get("cache")
                if not isinstance(run_cache, Mapping):
                    continue
                if (
                    row["status"] != "succeeded"
                    or row["stale"]
                    or not row["cache_eligible"]
                    or row["cache_state"] == "invalidated"
                    or row["cache_key_sha256"] != key
                    or run.get("status") != "succeeded"
                    or run.get("contract_id") != contract_id
                    or run.get("contract_version") != contract_version
                    or run.get("plugin_id") != plugin_id
                    or run.get("plugin_version") != plugin_version
                    or run.get("input_artifact_ids") != input_ids
                    or run.get("input_sha256") != input_hashes
                    or run.get("parameter_sha256") != parameter_hash
                    or run_cache.get("eligible") is not True
                    or run_cache.get("key_version") != 2
                    or run_cache.get("key_sha256") != key
                    or run_cache.get("basis") != cache.get("basis")
                    or run_cache.get("environment") != cache.get("environment")
                    or run_cache.get("state") == "invalidated"
                ):
                    continue
                output_ids = run.get("output_artifact_ids")
                if not isinstance(output_ids, list) or not output_ids or len(set(output_ids)) != len(output_ids):
                    continue

                # The denormalized run record and normalized lineage index must
                # agree exactly, including order and the hashes captured when
                # each edge was persisted.
                with self._connection() as connection:
                    links = connection.execute(
                        "SELECT role, position, artifact_id, sha256 FROM run_artifacts "
                        "WHERE project_id=? AND run_id=? ORDER BY role, position",
                        (project_id, run["run_id"]),
                    ).fetchall()
                input_links = [item for item in links if item["role"] == "input"]
                output_links = [item for item in links if item["role"] == "output"]
                if (
                    len(input_links) + len(output_links) != len(links)
                    or [item["artifact_id"] for item in input_links] != input_ids
                    or [item["sha256"] for item in input_links] != input_hashes
                    or [item["artifact_id"] for item in output_links] != output_ids
                    or [item["position"] for item in input_links] != list(range(len(input_ids)))
                    or [item["position"] for item in output_links] != list(range(len(output_ids)))
                ):
                    continue

                outputs: list[dict[str, Any]] = []
                candidate_is_valid = True
                expected_origin = "derived" if input_ids else "generated"
                for output_link in output_links:
                    output_id = output_link["artifact_id"]
                    output = self.get_artifact(output_id)
                    if not isinstance(output, Mapping) or self.artifact_is_stale(output_id):
                        candidate_is_valid = False
                        break
                    digest = output.get("sha256")
                    size = output.get("size_bytes")
                    provenance = output.get("provenance")
                    metadata = output.get("metadata")
                    if (
                        output.get("schema_version") != _JSON_SCHEMA_VERSION
                        or output.get("artifact_id") != output_id
                        or output.get("owner") not in {"framework", "plugin"}
                        or output.get("locked") is not True
                        or output.get("overwrite_policy") != "never"
                        or not isinstance(digest, str)
                        or _SHA256_RE.fullmatch(digest) is None
                        or not isinstance(size, int)
                        or isinstance(size, bool)
                        or size < 0
                        or not isinstance(provenance, Mapping)
                        or provenance.get("origin") != expected_origin
                        or provenance.get("transform_run_id") != run["run_id"]
                        or provenance.get("source_artifact_ids") != input_ids
                        or provenance.get("content_hash_algorithm") != "sha256"
                        or not isinstance(metadata, Mapping)
                        or (output_link["sha256"] is not None and output_link["sha256"] != digest)
                    ):
                        candidate_is_valid = False
                        break

                    uri = output.get("uri")
                    if not isinstance(uri, str):
                        candidate_is_valid = False
                        break
                    parsed_uri = urlsplit(uri)
                    remote_uri = bool(parsed_uri.scheme and parsed_uri.scheme != "file") or (
                        parsed_uri.scheme == "file" and parsed_uri.netloc not in ("", "localhost")
                    )
                    if remote_uri:
                        # The store has no trusted CAS adapter contract yet;
                        # do not reuse remote outputs based on mutable metadata.
                        candidate_is_valid = False
                        break
                    else:
                        local_path = self._cache_local_regular_file(uri)
                        if local_path is None:
                            candidate_is_valid = False
                            break
                        file_info = local_path.lstat()
                        if not stat.S_ISREG(file_info.st_mode) or file_info.st_size != size:
                            candidate_is_valid = False
                            break

                    actual_digest = self.verify_artifact(output_id)
                    if actual_digest != digest or self.artifact_is_stale(output_id):
                        candidate_is_valid = False
                        break
                    outputs.append(_json_copy(output))

                if not candidate_is_valid or len(outputs) != len(output_ids):
                    continue
                # Check that every output's position link carries the exact
                # verified digest, not a null or stale lineage hash.
                if [item["sha256"] for item in output_links] != [item["sha256"] for item in outputs]:
                    continue
                result = _json_copy(run)
                result["cache"]["state"] = "hit"
                result["verified_outputs"] = outputs
                return result
            except Exception:
                # Invalid cache evidence must not prevent a fresh transform; it
                # merely disqualifies this candidate from reuse.
                continue
        return None

    def record_cached_run(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None = None,
        *,
        environment: Mapping[str, Any] | None = None,
        cached_from_run_id: str,
        run_id: str,
    ) -> dict[str, Any] | None:
        """Atomically record a new skipped-cache run from a verified source run.

        The caller supplies only the source run ID, never output mappings or
        cache evidence. This method rebuilds the key-v2 plan, re-finds and
        verifies that exact successful source and its output bytes, then writes
        the new skip record and lineage links in one SQLite transaction. A miss
        (including an existing requested run ID) returns ``None`` without
        changing the registry.
        """
        return self._record_cached_run(
            contract,
            input_artifact_ids,
            parameters,
            environment=environment,
            cached_from_run_id=cached_from_run_id,
            run_id=run_id,
        )

    def _record_cached_run_with_parameter_sha256(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None,
        *,
        parameter_sha256: str,
        environment: Mapping[str, Any] | None = None,
        cached_from_run_id: str,
        run_id: str,
    ) -> dict[str, Any] | None:
        digest = self._validate_runtime_parameter_sha256(parameter_sha256)
        return self._record_cached_run(
            contract,
            input_artifact_ids,
            parameters,
            environment=environment,
            cached_from_run_id=cached_from_run_id,
            run_id=run_id,
            parameter_sha256=digest,
        )

    def _record_cached_run(
        self,
        contract: Mapping[str, Any],
        input_artifact_ids: list[str],
        parameters: Mapping[str, Any] | None = None,
        *,
        environment: Mapping[str, Any] | None = None,
        cached_from_run_id: str,
        run_id: str,
        parameter_sha256: str | None = None,
    ) -> dict[str, Any] | None:
        source_id = _check_id(cached_from_run_id, "cached_from_run_id")
        new_run_id = _check_id(run_id, "run_id")
        cache_environment = _normalize_cache_environment(environment)
        if cache_environment is None:
            return None
        contract_value = _require_mapping(contract, "TransformContract")
        input_ids = _check_unique_strings(input_artifact_ids, "input_artifact_ids")
        params = _require_mapping(parameters or {}, "parameters")
        if parameter_sha256 is None:
            planned = self.prepare_transform_run(
                contract_value,
                input_ids,
                params,
                environment=cache_environment,
                run_id=new_run_id,
            )
        else:
            planned = self._prepare_transform_run_with_parameter_sha256(
                contract_value,
                input_ids,
                params,
                parameter_sha256=parameter_sha256,
                environment=cache_environment,
                run_id=new_run_id,
            )
        planned_cache = planned["cache"]
        if (
            planned_cache.get("eligible") is not True
            or planned_cache.get("key_version") != 2
            or not planned_cache.get("key_sha256")
            or planned["run_id"] == source_id
        ):
            return None
        execution = contract_value.get("execution")
        requirements = contract_value.get("requirements", {})
        cost_profile = contract_value.get("cost_profile", {})
        extensions = contract_value.get("extensions", {})
        gate = extensions.get("owow.execution", {}) if isinstance(extensions, Mapping) else None
        if (
            not isinstance(execution, Mapping)
            or not isinstance(requirements, Mapping)
            or not isinstance(cost_profile, Mapping)
            or not isinstance(gate, Mapping)
            or not isinstance(gate.get("requires_human_approval", False), bool)
        ):
            return None
        network_requirement = requirements.get("network", "not_required")
        gpu_requirement = requirements.get("gpu", "not_required")
        if (
            not isinstance(network_requirement, str)
            or not isinstance(gpu_requirement, str)
            or network_requirement not in {"not_required", "optional", "required"}
            or gpu_requirement not in {"not_required", "optional", "required"}
        ):
            return None
        external_cost = cost_profile.get("external_cost_minor_units")
        if (
            not isinstance(external_cost, int)
            or isinstance(external_cost, bool)
            or external_cost < 0
        ):
            return None
        approval_required = (
            gate.get("requires_human_approval", False)
            or external_cost > 0
            or network_requirement in {"optional", "required"}
            or gpu_requirement in {"optional", "required"}
            or execution.get("side_effects") is True
        )
        contract_plugin = contract_value.get("plugin")
        declared_ports = contract_value.get("outputs")
        if (
            not isinstance(contract_plugin, Mapping)
            or contract_plugin.get("plugin_id") != cache_environment["plugin_id"]
            or contract_plugin.get("version") != cache_environment["plugin_version"]
            or not isinstance(declared_ports, list)
            or not declared_ports
        ):
            return None
        output_ports: dict[str, Mapping[str, Any]] = {}
        for port in declared_ports:
            if not isinstance(port, Mapping):
                return None
            port_id = port.get("port_id")
            if not isinstance(port_id, str) or not port_id or port_id in output_ports:
                return None
            output_ports[port_id] = port

        if parameter_sha256 is None:
            candidate = self.find_cached_run(
                contract_value,
                input_ids,
                params,
                environment=cache_environment,
            )
        else:
            candidate = self._find_cached_run_with_parameter_sha256(
                contract_value,
                input_ids,
                params,
                parameter_sha256=parameter_sha256,
                environment=cache_environment,
            )
        if not isinstance(candidate, Mapping) or candidate.get("run_id") != source_id:
            return None
        output_ids = candidate.get("output_artifact_ids")
        verified_outputs = candidate.get("verified_outputs")
        if (
            not isinstance(output_ids, list)
            or not output_ids
            or not isinstance(verified_outputs, list)
            or [item.get("artifact_id") for item in verified_outputs if isinstance(item, Mapping)] != output_ids
            or len(verified_outputs) != len(output_ids)
        ):
            return None

        value = _json_copy(planned)
        value.update(
            {
                "status": "skipped_cache",
                "output_artifact_ids": output_ids,
                "cached_from_run_id": source_id,
                "finished_at": _utc_now(),
            }
        )
        value["cache"]["state"] = "hit"
        value = self._normalize_run(value)
        project_id = self.load_manifest()["project_id"]
        input_hashes = value.get("input_sha256")
        if not isinstance(input_hashes, list) or len(input_hashes) != len(input_ids):
            return None

        with self._connection() as connection:
            self._begin(connection)
            target_row = connection.execute(
                "SELECT status,stale,payload_json FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, value["run_id"]),
            ).fetchone()
            existing_target = target_row is not None
            if not existing_target and approval_required:
                return None
            if existing_target:
                # Resume may leave the exact deterministic run ID planned while
                # awaiting approval. Finalize only that exact planned identity;
                # never rewrite a run that reached another state.
                if target_row["status"] != "planned" or target_row["stale"]:
                    return None
                target = self._normalize_run(json.loads(target_row["payload_json"]))
                target_cache = target.get("cache", {})
                if (
                    target["run_id"] != value["run_id"]
                    or target["project_id"] != project_id
                    or target["contract_id"] != planned["contract_id"]
                    or target["contract_version"] != planned["contract_version"]
                    or target.get("plugin_id") != planned.get("plugin_id")
                    or target.get("plugin_version") != planned.get("plugin_version")
                    or target["input_artifact_ids"] != input_ids
                    or target.get("input_sha256") != input_hashes
                    or target.get("parameter_sha256") != planned.get("parameter_sha256")
                    or target_cache.get("eligible") is not True
                    or target_cache.get("state") != "not_checked"
                    or target_cache.get("key_version") != 2
                    or target_cache.get("key_sha256") != planned_cache["key_sha256"]
                    or target_cache.get("basis") != planned_cache.get("basis")
                    or target_cache.get("environment") != cache_environment
                    or target.get("cached_from_run_id") is not None
                    or target.get("started_at") is not None
                    or target.get("finished_at") is not None
                ):
                    return None
                target_links = connection.execute(
                    "SELECT role,position,artifact_id,sha256 FROM run_artifacts "
                    "WHERE project_id=? AND run_id=? ORDER BY role,position",
                    (project_id, value["run_id"]),
                ).fetchall()
                target_inputs = [item for item in target_links if item["role"] == "input"]
                target_outputs = [item for item in target_links if item["role"] == "output"]
                if (
                    len(target_inputs) + len(target_outputs) != len(target_links)
                    or target_outputs
                    or [item["artifact_id"] for item in target_inputs] != input_ids
                    or [item["sha256"] for item in target_inputs] != input_hashes
                    or [item["position"] for item in target_inputs] != list(range(len(input_ids)))
                    or target["output_artifact_ids"]
                ):
                    return None

                event_rows = connection.execute(
                    "SELECT sequence,event_json FROM run_events WHERE project_id=? AND run_id=? ORDER BY sequence",
                    (project_id, value["run_id"]),
                ).fetchall()
                approval_requests = [
                    (item["sequence"], json.loads(item["event_json"]))
                    for item in event_rows
                    if json.loads(item["event_json"]).get("event_type") == "approval.required"
                ]
                approval_decisions = [
                    (item["sequence"], json.loads(item["event_json"]))
                    for item in event_rows
                    if json.loads(item["event_json"]).get("event_type") in {"approved", "denied"}
                ]
                target_extensions = target.get("extensions", {})
                target_runtime = (
                    target_extensions.get("owow.runtime", {})
                    if isinstance(target_extensions, Mapping)
                    else {}
                )
                target_digest = (
                    target_runtime.get("approval_digest")
                    if isinstance(target_runtime, Mapping)
                    else None
                )
                has_approval_gate = approval_required or bool(approval_requests) or bool(approval_decisions)
                if has_approval_gate:
                    if (
                        not isinstance(target_digest, str)
                        or _SHA256_RE.fullmatch(target_digest) is None
                        or len(approval_requests) != 1
                        or len(approval_decisions) != 1
                    ):
                        return None
                    request_sequence, request = approval_requests[0]
                    request_details = request.get("details")
                    decision_sequence, decision = approval_decisions[0]
                    decision_details = decision.get("details")
                    if not isinstance(request_details, Mapping) or not isinstance(decision_details, Mapping):
                        return None
                    request_digest = request_details.get("approval_digest")
                    decision_digest = decision_details.get("approval_digest")
                    if (
                        not isinstance(request_digest, str)
                        or _SHA256_RE.fullmatch(request_digest) is None
                        or request_digest != target_digest
                        or decision_sequence <= request_sequence
                        or decision_digest != target_digest
                        or decision.get("event_type") != "approved"
                    ):
                        return None
                elif target_digest is not None:
                    return None

                value = _json_copy(target)
                value.update(
                    {
                        "status": "skipped_cache",
                        "output_artifact_ids": output_ids,
                        "cached_from_run_id": source_id,
                        "finished_at": _utc_now(),
                    }
                )
                value["cache"]["state"] = "hit"
                value = self._normalize_run(value)

            source_row = connection.execute(
                "SELECT status,cache_eligible,cache_state,cache_key_sha256,stale,payload_json "
                "FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, source_id),
            ).fetchone()
            if (
                source_row is None
                or source_row["status"] != "succeeded"
                or not source_row["cache_eligible"]
                or source_row["cache_state"] == "invalidated"
                or source_row["stale"]
                or source_row["cache_key_sha256"] != planned_cache["key_sha256"]
            ):
                return None
            source = json.loads(source_row["payload_json"])
            source_cache = source.get("cache")
            if (
                not isinstance(source_cache, Mapping)
                or source.get("status") != "succeeded"
                or source.get("contract_id") != value["contract_id"]
                or source.get("contract_version") != value["contract_version"]
                or source.get("plugin_id") != value.get("plugin_id")
                or source.get("plugin_version") != value.get("plugin_version")
                or source.get("plugin_id") != cache_environment["plugin_id"]
                or source.get("plugin_version") != cache_environment["plugin_version"]
                or source.get("input_artifact_ids") != input_ids
                or source.get("input_sha256") != input_hashes
                or source.get("parameter_sha256") != value["parameter_sha256"]
                or source_cache.get("eligible") is not True
                or source_cache.get("key_version") != 2
                or source_cache.get("key_sha256") != planned_cache["key_sha256"]
                or source_cache.get("basis") != planned_cache.get("basis")
                or source_cache.get("environment") != cache_environment
            ):
                return None

            current_input_hashes: list[str | None] = []
            for artifact_id in input_ids:
                row = connection.execute(
                    "SELECT sha256,stale,payload_json FROM artifacts WHERE project_id=? AND artifact_id=?",
                    (project_id, artifact_id),
                ).fetchone()
                if row is None or row["stale"]:
                    return None
                try:
                    input_artifact = json.loads(row["payload_json"])
                    uri = input_artifact.get("uri")
                    if not isinstance(uri, str):
                        return None
                    local_path = self._cache_local_regular_file(uri)
                    if local_path is None:
                        return None
                    actual_hash, actual_size = sha256_file(local_path)
                except (OSError, TypeError, ValueError, json.JSONDecodeError):
                    return None
                expected_hash = input_artifact.get("sha256")
                expected_size = input_artifact.get("size_bytes")
                if (
                    not isinstance(expected_hash, str)
                    or _SHA256_RE.fullmatch(expected_hash) is None
                    or row["sha256"] != expected_hash
                    or actual_hash != expected_hash
                    or not isinstance(expected_size, int)
                    or isinstance(expected_size, bool)
                    or actual_size != expected_size
                ):
                    return None
                current_input_hashes.append(actual_hash)
            if [item.lower() if isinstance(item, str) else None for item in current_input_hashes] != input_hashes:
                return None

            source_links = connection.execute(
                "SELECT role,position,artifact_id,sha256 FROM run_artifacts "
                "WHERE project_id=? AND run_id=? ORDER BY role,position",
                (project_id, source_id),
            ).fetchall()
            source_inputs = [item for item in source_links if item["role"] == "input"]
            source_outputs = [item for item in source_links if item["role"] == "output"]
            if (
                len(source_inputs) + len(source_outputs) != len(source_links)
                or [item["artifact_id"] for item in source_inputs] != input_ids
                or [item["sha256"] for item in source_inputs] != input_hashes
                or [item["position"] for item in source_inputs] != list(range(len(input_ids)))
                or [item["artifact_id"] for item in source_outputs] != output_ids
                or [item["position"] for item in source_outputs] != list(range(len(output_ids)))
                or [item["sha256"] for item in source_outputs]
                != [item.get("sha256") for item in verified_outputs]
            ):
                return None

            output_hashes: list[str] = []
            for output_id, expected in zip(output_ids, verified_outputs):
                row = connection.execute(
                    "SELECT sha256,stale,payload_json FROM artifacts WHERE project_id=? AND artifact_id=?",
                    (project_id, output_id),
                ).fetchone()
                if row is None or row["stale"]:
                    return None
                artifact = json.loads(row["payload_json"])
                provenance = artifact.get("provenance")
                metadata = artifact.get("metadata")
                port_id = metadata.get("port_id") if isinstance(metadata, Mapping) else None
                port = output_ports.get(port_id) if isinstance(port_id, str) else None
                if (
                    artifact.get("sha256") != expected.get("sha256")
                    or row["sha256"] != expected.get("sha256")
                    or artifact.get("owner") not in {"framework", "plugin"}
                    or artifact.get("locked") is not True
                    or artifact.get("overwrite_policy") != "never"
                    or not isinstance(provenance, Mapping)
                    or provenance.get("transform_run_id") != source_id
                    or provenance.get("source_artifact_ids") != input_ids
                    or provenance.get("content_hash_algorithm") != "sha256"
                    or not isinstance(metadata, Mapping)
                    or metadata.get("contract_id") != contract_value.get("contract_id")
                    or metadata.get("port_id") not in output_ports
                    or metadata.get("adapter_id") != cache_environment["adapter_id"]
                    or metadata.get("adapter_version") != cache_environment["adapter_version"]
                    or not isinstance(port, Mapping)
                    or artifact.get("kind") not in port.get("kinds", [])
                    or (port.get("media_types") and artifact.get("media_type") not in port["media_types"])
                    or (port.get("formats") and artifact.get("format") not in port["formats"])
                ):
                    return None
                local_path = self._cache_local_regular_file(artifact.get("uri", ""))
                if local_path is None:
                    return None
                actual_hash, actual_size = sha256_file(local_path)
                if actual_hash != expected.get("sha256") or actual_size != expected.get("size_bytes"):
                    return None
                output_hashes.append(actual_hash)

            cache = value["cache"]
            serialized = canonical_json_bytes(value).decode("utf-8")
            if existing_target:
                updated = connection.execute(
                    "UPDATE transform_runs SET status='skipped_cache',cache_eligible=1,cache_state='hit',"
                    "cache_key_sha256=?,stale=0,payload_json=? "
                    "WHERE project_id=? AND run_id=? AND status='planned' AND stale=0",
                    (cache["key_sha256"], serialized, project_id, value["run_id"]),
                )
                if updated.rowcount != 1:
                    return None
                artifacts_to_link = (("output", output_ids, output_hashes),)
            else:
                connection.execute(
                    "INSERT INTO transform_runs(run_id,project_id,contract_id,contract_version,plugin_id,plugin_version,"
                    "status,cache_eligible,cache_state,cache_key_sha256,stale,payload_json,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,0,?,?)",
                    (
                        value["run_id"], project_id, value["contract_id"], value["contract_version"],
                        value.get("plugin_id"), value.get("plugin_version"), "skipped_cache", 1, "hit",
                        cache["key_sha256"], serialized, value["created_at"],
                    ),
                )
                artifacts_to_link = (
                    ("input", input_ids, input_hashes),
                    ("output", output_ids, output_hashes),
                )
            for role, artifact_ids, hashes in artifacts_to_link:
                for position, (artifact_id, digest) in enumerate(zip(artifact_ids, hashes)):
                    connection.execute(
                        "INSERT INTO run_artifacts(project_id,run_id,role,artifact_id,position,sha256) "
                        "VALUES(?,?,?,?,?,?)",
                        (project_id, value["run_id"], role, artifact_id, position, digest),
                    )
            event = {
                "event_type": "cache.reused",
                "cached_from_run_id": source_id,
                "cache_key_sha256": cache["key_sha256"],
            }
            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence),-1)+1 FROM run_events WHERE project_id=? AND run_id=?",
                (project_id, value["run_id"]),
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) VALUES(?,?,?,?,?,?)",
                (project_id, value["run_id"], sequence, "skipped_cache", canonical_json_bytes(event).decode("utf-8"), value["finished_at"]),
            )
            if not existing_target:
                self._manifest_with_id("transform_run_ids", value["run_id"], connection)
            connection.commit()
        self._write_manifest_snapshot(self.load_manifest())
        return value

    @staticmethod
    def _normalize_plan_sha256(plan_sha256: str) -> str:
        if not isinstance(plan_sha256, str) or _SHA256_RE.fullmatch(plan_sha256) is None:
            raise InvalidRecordError("plan_sha256 doit être un SHA-256 hexadécimal.")
        return plan_sha256.lower()

    def request_plan_pause(self, plan_sha256: str) -> dict[str, Any]:
        """Record an idempotent one-shot pause request for an exact plan."""
        digest = self._normalize_plan_sha256(plan_sha256)
        project_id = self.load_manifest()["project_id"]
        requested_at = _utc_now()
        with self._connection() as connection:
            self._begin(connection)
            connection.execute(
                "INSERT OR IGNORE INTO plan_pause_requests(project_id, plan_sha256, requested_at) "
                "VALUES(?,?,?)",
                (project_id, digest, requested_at),
            )
            row = connection.execute(
                "SELECT requested_at FROM plan_pause_requests WHERE project_id=? AND plan_sha256=?",
                (project_id, digest),
            ).fetchone()
            connection.commit()
        if row is None:
            raise InvalidRecordError("La demande de pause n'a pas pu être persistée.")
        return {"plan_sha256": digest, "requested_at": row["requested_at"]}

    def consume_plan_pause_request(self, plan_sha256: str) -> bool:
        """Atomically consume the pending pause marker for an exact plan."""
        digest = self._normalize_plan_sha256(plan_sha256)
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            self._begin(connection)
            row = connection.execute(
                "SELECT 1 FROM plan_pause_requests WHERE project_id=? AND plan_sha256=?",
                (project_id, digest),
            ).fetchone()
            if row is None:
                connection.commit()
                return False
            connection.execute(
                "DELETE FROM plan_pause_requests WHERE project_id=? AND plan_sha256=?",
                (project_id, digest),
            )
            connection.commit()
        return True

    @contextmanager
    def open_artifact_reader(
        self, artifact_id: str, *, max_read_bytes: int = 1024 * 1024
    ) -> Iterator[_BoundedArtifactReader]:
        """Open a verified, local artifact through a read-only bounded facade.

        Each read call is capped at ``max_read_bytes``. Repeated reads may stream
        the whole file; this bounds per-call memory, not plugin CPU/RSS or total
        bytes processed. Remote URIs are never fetched.
        """
        if not isinstance(max_read_bytes, int) or isinstance(max_read_bytes, bool) or max_read_bytes <= 0:
            raise InvalidRecordError("max_read_bytes doit être un entier strictement positif.")
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            row = connection.execute(
                "SELECT payload_json, stale FROM artifacts WHERE project_id=? AND artifact_id=?",
                (project_id, artifact_id),
            ).fetchone()
        if row is None:
            raise UnknownArtifactError(artifact_id)
        if row["stale"]:
            raise ArtifactChangedError(f"L'artefact {artifact_id!r} est déjà périmé.")
        artifact = json.loads(row["payload_json"])
        path = self._local_path(artifact["uri"])
        if path is None:
            raise InvalidRecordError("Le lecteur storage n'ouvre que les artefacts locaux au projet.")
        if not path.is_file():
            self.invalidate_descendants(artifact_id)
            raise ArtifactChangedError(f"Le fichier local de l'artefact {artifact_id!r} est absent.")
        try:
            stream = path.open("rb")
        except OSError as exc:
            raise ArtifactChangedError(f"Ouverture de l'artefact {artifact_id!r} impossible.") from exc
        try:
            actual_hash, actual_size = _hash_open_stream(stream)
            if (
                not artifact.get("sha256")
                or actual_hash != artifact["sha256"]
                or actual_size != artifact.get("size_bytes")
            ):
                stream.close()
                self.invalidate_descendants(artifact_id)
                raise ArtifactChangedError(
                    f"Le contenu de {artifact_id!r} ne correspond plus à son hash enregistré."
                )
            try:
                yield _BoundedArtifactReader(stream, max_read_bytes)
            finally:
                final_hash, final_size = _hash_open_stream(stream)
                stream.close()
                if final_hash != artifact["sha256"] or final_size != artifact.get("size_bytes"):
                    self.invalidate_descendants(artifact_id)
                    raise ArtifactChangedError(
                        f"Le contenu de {artifact_id!r} a changé pendant sa lecture."
                    )
        except BaseException:
            if not stream.closed:
                stream.close()
            raise

    def append_run_event(
        self,
        run_id: str,
        event_type: str,
        details: Mapping[str, Any],
        *,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Append a step or approval event without changing the TransformRun status.

        Approval events use the existing ``run_events`` journal and mirror the
        latest decision under the schema-compatible ``extensions.owow.runtime``
        object. A required approval therefore leaves the run in ``planned``.
        """
        if not isinstance(event_type, str) or event_type not in _RUNTIME_EVENT_TYPES:
            raise InvalidRecordError(f"Type d'événement runtime inconnu : {event_type}.")
        payload = _require_mapping(details, "Runtime event details")
        project_id = self.load_manifest()["project_id"]
        normalized: dict[str, Any]
        if event_type == "approval.required":
            normalized = self._normalize_approval_request(payload)
        elif event_type in {"approved", "denied"}:
            normalized = self._normalize_approval_decision(payload)
        elif event_type.startswith("step."):
            sequence = payload.get("sequence")
            if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
                raise InvalidRecordError("Un événement d'étape exige un sequence entier positif ou nul.")
            if "step_id" in payload:
                _check_id(payload["step_id"], "step_id", max_length=200)
            normalized = payload
        else:
            normalized = payload

        if event_id is None:
            event_id = "evt-" + sha256_json(
                {"run_id": run_id, "event_type": event_type, "details": normalized}
            )[:40]
        event_id = _check_id(event_id, "event_id", max_length=200)
        event_json = {
            "event_id": event_id,
            "event_type": event_type,
            "details": normalized,
        }
        serialized_event = canonical_json_bytes(event_json).decode("utf-8")

        with self._connection() as connection:
            self._begin(connection)
            row = connection.execute(
                "SELECT status, payload_json FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchone()
            if row is None:
                raise UnknownRunError(run_id)
            current_status = row["status"]
            run = json.loads(row["payload_json"])
            prior_events = connection.execute(
                "SELECT sequence, status, event_json, created_at FROM run_events "
                "WHERE project_id=? AND run_id=? ORDER BY sequence",
                (project_id, run_id),
            ).fetchall()
            for previous in prior_events:
                previous_event = json.loads(previous["event_json"])
                if previous_event.get("event_id") == event_id:
                    if previous["event_json"] != serialized_event:
                        raise ArtifactConflictError("event_id runtime existe avec un contenu différent.")
                    connection.commit()
                    return {
                        **event_json,
                        "sequence": previous["sequence"],
                        "status": previous["status"],
                        "created_at": previous["created_at"],
                    }

            approval_update: dict[str, Any] | None = None
            if event_type == "approval.required":
                if current_status != "planned":
                    raise InvalidRunTransitionError("Une approbation ne peut être requise que pour un run planned.")
                if normalized["contract_id"] != run["contract_id"] or normalized["contract_version"] != run["contract_version"]:
                    raise InvalidRecordError("Le digest d'approbation doit cibler le contrat/version du run.")
                prior_request = next(
                    (
                        json.loads(item["event_json"])
                        for item in reversed(prior_events)
                        if json.loads(item["event_json"]).get("event_type") == "approval.required"
                    ),
                    None,
                )
                if prior_request is not None:
                    prior_digest = prior_request.get("details", {}).get("approval_digest")
                    if prior_digest == normalized["approval_digest"]:
                        raise InvalidRunTransitionError("Cette approbation est déjà requise pour le run.")
                approval_update = {
                    "approval_id": normalized["approval_id"],
                    "approval_digest": normalized["approval_digest"],
                    "state": "required",
                }
            elif event_type in {"approved", "denied"}:
                if current_status != "planned":
                    raise InvalidRunTransitionError("Une décision d'approbation exige un run encore planned.")
                matching_request = None
                for item in reversed(prior_events):
                    prior_event = json.loads(item["event_json"])
                    if (
                        prior_event.get("event_type") == "approval.required"
                        and prior_event.get("details", {}).get("approval_digest") == normalized["approval_digest"]
                    ):
                        matching_request = prior_event
                        break
                if matching_request is None:
                    raise InvalidRecordError("La décision ne correspond à aucune approbation requise de ce run.")
                required_id = matching_request["details"].get("approval_id")
                if normalized.get("approval_id", required_id) != required_id:
                    raise InvalidRecordError("approval_id ne correspond pas à la demande associée au digest.")
                for item in prior_events:
                    prior_event = json.loads(item["event_json"])
                    if (
                        prior_event.get("event_type") in {"approved", "denied"}
                        and prior_event.get("details", {}).get("approval_digest") == normalized["approval_digest"]
                    ):
                        prior_decision = prior_event.get("event_type")
                        if prior_decision == event_type:
                            connection.commit()
                            return {
                                **prior_event,
                                "sequence": item["sequence"],
                                "status": item["status"],
                                "created_at": item["created_at"],
                            }
                        raise InvalidRunTransitionError("Une décision terminale existe déjà pour ce digest.")
                normalized.setdefault("approval_id", required_id)
                event_json["details"] = normalized
                serialized_event = canonical_json_bytes(event_json).decode("utf-8")
                approval_update = {
                    "approval_id": required_id,
                    "approval_digest": normalized["approval_digest"],
                    "state": event_type,
                }

            sequence = connection.execute(
                "SELECT COALESCE(MAX(sequence), -1) + 1 FROM run_events WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchone()[0]
            created_at = _utc_now()
            connection.execute(
                "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (project_id, run_id, sequence, current_status, serialized_event, created_at),
            )
            if approval_update is not None:
                extensions = run.setdefault("extensions", {})
                runtime_extension = extensions.setdefault("owow.runtime", {})
                runtime_extension["approval"] = {**approval_update, "recorded_at": created_at}
                connection.execute(
                    "UPDATE transform_runs SET payload_json=? WHERE project_id=? AND run_id=?",
                    (canonical_json_bytes(run).decode("utf-8"), project_id, run_id),
                )
            connection.commit()
        return {
            **event_json,
            "sequence": sequence,
            "status": current_status,
            "created_at": created_at,
        }

    @staticmethod
    def _normalize_approval_request(details: Mapping[str, Any]) -> dict[str, Any]:
        required = {
            "plan_sha256", "sequence", "contract_id", "contract_version", "capabilities", "cost_profile",
        }
        allowed = required | {"approval_reasons", "approval_id", "approval_digest"}
        _check_fields(details, label="approval.required", required=required, allowed=allowed)
        plan_hash = details["plan_sha256"]
        if not isinstance(plan_hash, str) or not _SHA256_RE.fullmatch(plan_hash):
            raise InvalidRecordError("approval.required.plan_sha256 doit être un SHA-256.")
        sequence = details["sequence"]
        if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
            raise InvalidRecordError("approval.required.sequence doit être entier positif ou nul.")
        contract_id = _check_id(details["contract_id"], "approval.required.contract_id")
        contract_version = _check_id(details["contract_version"], "approval.required.contract_version", max_length=80)
        capabilities = _check_unique_strings(details["capabilities"], "approval.required.capabilities")
        capabilities = sorted(capabilities)
        approval_reasons = details.get("approval_reasons", [])
        valid_approval_reasons = {
            "human_approval_required", "external_cost", "network_access", "gpu_access", "side_effects",
        }
        if (
            not isinstance(approval_reasons, list)
            or any(not isinstance(reason, str) or reason not in valid_approval_reasons for reason in approval_reasons)
            or len(set(approval_reasons)) != len(approval_reasons)
        ):
            raise InvalidRecordError(
                "approval.required.approval_reasons doit être une liste unique de raisons connues."
            )
        approval_reasons = sorted(approval_reasons)
        cost_profile = _require_mapping(details["cost_profile"], "approval.required.cost_profile")
        allowed_cost_fields = {
            "estimated_seconds", "peak_memory_mb", "external_cost_minor_units", "currency", "estimate_basis",
        }
        _check_fields(cost_profile, label="approval.required.cost_profile", required=set(), allowed=allowed_cost_fields)
        for field in ("peak_memory_mb", "external_cost_minor_units"):
            if field in cost_profile and (
                not isinstance(cost_profile[field], int) or isinstance(cost_profile[field], bool) or cost_profile[field] < 0
            ):
                raise InvalidRecordError(f"approval.required.cost_profile.{field} doit être entier positif ou nul.")
        if "estimated_seconds" in cost_profile and (
            not isinstance(cost_profile["estimated_seconds"], (int, float))
            or isinstance(cost_profile["estimated_seconds"], bool)
            or cost_profile["estimated_seconds"] < 0
        ):
            raise InvalidRecordError("approval.required.cost_profile.estimated_seconds est invalide.")
        if "currency" in cost_profile and (
            not isinstance(cost_profile["currency"], str) or not re.fullmatch(r"[A-Z]{3}", cost_profile["currency"])
        ):
            raise InvalidRecordError("approval.required.cost_profile.currency doit être ISO à trois lettres.")
        if cost_profile.get("external_cost_minor_units", 0) > 0 and not cost_profile.get("currency"):
            raise InvalidRecordError("Un coût externe positif exige une devise explicite pour l'approbation.")
        context = {
            "plan_sha256": plan_hash.lower(),
            "sequence": sequence,
            "contract_id": contract_id,
            "contract_version": contract_version,
            "capabilities": capabilities,
            "cost_profile": cost_profile,
            "approval_reasons": approval_reasons,
        }
        digest = sha256_json(context)
        if "approval_digest" in details and details["approval_digest"] != digest:
            raise ArtifactIntegrityError("Le digest d'approbation fourni ne correspond pas au contexte.")
        approval_id = _check_id(details.get("approval_id", digest), "approval_id")
        return {**context, "approval_id": approval_id, "approval_digest": digest}

    @staticmethod
    def _normalize_approval_decision(details: Mapping[str, Any]) -> dict[str, Any]:
        allowed = {"approval_digest", "approval_id", "actor", "reason"}
        _check_fields(details, label="approval decision", required={"approval_digest"}, allowed=allowed)
        digest = details["approval_digest"]
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise InvalidRecordError("approval_digest doit être un SHA-256.")
        normalized: dict[str, Any] = {"approval_digest": digest.lower()}
        if "approval_id" in details:
            normalized["approval_id"] = _check_id(details["approval_id"], "approval_id")
        if "actor" in details:
            normalized["actor"] = _check_id(details["actor"], "approval.actor", max_length=200)
        if "reason" in details:
            if not isinstance(details["reason"], str) or len(details["reason"]) > 2000:
                raise InvalidRecordError("approval.reason doit être une chaîne de 0 à 2000 caractères.")
            normalized["reason"] = details["reason"]
        return normalized

    def list_run_events(self, run_id: str) -> list[dict[str, Any]]:
        """Return the append-only run event sequence, including legacy events."""
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            exists = connection.execute(
                "SELECT 1 FROM transform_runs WHERE project_id=? AND run_id=?", (project_id, run_id)
            ).fetchone()
            if exists is None:
                raise UnknownRunError(run_id)
            rows = connection.execute(
                "SELECT sequence, status, event_json, created_at FROM run_events "
                "WHERE project_id=? AND run_id=? ORDER BY sequence",
                (project_id, run_id),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            event = json.loads(row["event_json"])
            if "event_type" not in event:
                event = {"event_id": None, "event_type": "legacy", "details": event}
            result.append(
                {
                    **event,
                    "sequence": row["sequence"],
                    "status": row["status"],
                    "created_at": row["created_at"],
                }
            )
        return result

    def _assert_approval_for_publication(self, run_id: str) -> None:
        events = self.list_run_events(run_id)
        requests = [event for event in events if event["event_type"] == "approval.required"]
        if not requests:
            return
        request = requests[-1]
        details = request["details"]
        digest = details["approval_digest"]
        decisions = [
            event
            for event in events
            if event["event_type"] in {"approved", "denied"}
            and event["details"].get("approval_digest") == digest
            and event["sequence"] > request["sequence"]
        ]
        if not decisions or decisions[-1]["event_type"] != "approved":
            raise InvalidRunTransitionError(
                "L'artefact ne peut être publié sans approbation explicite du digest requis."
            )

    def publish_run_output(
        self,
        run_id: str,
        staged_path: str | Path,
        artifact: Mapping[str, Any],
        *,
        max_bytes: int | None = None,
    ) -> dict[str, Any]:
        """Publish a staged output atomically without replacing any existing path.

        The store derives the destination, URI, size, hash, lock, and provenance.
        The staged file is copied in 1 MiB blocks into a same-directory temporary
        file, then published with an atomic no-clobber hard link. Repeated calls
        with the same artifact ID and bytes are idempotent; different bytes or
        metadata conflict. This bounds copy memory, not transform CPU/RSS.
        """
        if max_bytes is not None and (
            not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or max_bytes <= 0
        ):
            raise InvalidRecordError("max_bytes doit être un entier strictement positif.")
        raw_artifact = _require_mapping(artifact, "output Artifact")
        artifact_id = _check_id(raw_artifact.get("artifact_id"), "Artifact.artifact_id")
        allowed_fields = _ARTIFACT_FIELDS
        required_fields = {"artifact_id", "kind", "media_type", "format", "owner"}
        _check_fields(raw_artifact, label="output Artifact", required=required_fields, allowed=allowed_fields)
        owner = raw_artifact["owner"]
        if not isinstance(owner, str):
            raise InvalidRecordError("output Artifact.owner doit être une chaîne.")
        if "schema_version" in raw_artifact and raw_artifact["schema_version"] != _JSON_SCHEMA_VERSION:
            raise InvalidRecordError("Version de schéma output Artifact non prise en charge.")
        if "uri" in raw_artifact:
            raise InvalidRecordError("L'URI d'une sortie runtime est générée exclusivement par le store.")
        if owner == "human":
            raise ProtectedArtifactError("Une sortie runtime ne peut pas publier sous owner=human.")
        if owner not in {"framework", "plugin"}:
            raise InvalidRecordError("Une sortie runtime doit appartenir à framework ou plugin.")
        if "locked" in raw_artifact and raw_artifact["locked"] is not True:
            raise ProtectedArtifactError("Une sortie runtime doit rester verrouillée contre le remplacement.")
        if "overwrite_policy" in raw_artifact and raw_artifact["overwrite_policy"] != "never":
            raise ProtectedArtifactError("Une sortie runtime doit déclarer overwrite_policy=never.")
        if "created_at" in raw_artifact:
            _validate_datetime(raw_artifact["created_at"], "Artifact.created_at")
        for field, limit in (("kind", 160), ("media_type", 200), ("format", 80)):
            _check_id(raw_artifact[field], f"Artifact.{field}", max_length=limit)
        if "metadata" in raw_artifact and not isinstance(raw_artifact["metadata"], Mapping):
            raise InvalidRecordError("output Artifact.metadata doit être un objet.")
        if "extensions" in raw_artifact:
            _validate_extensions(_require_mapping(raw_artifact["extensions"], "Artifact.extensions"), "Artifact.extensions")
        if "sha256" in raw_artifact and (
            not isinstance(raw_artifact["sha256"], str) or not _SHA256_RE.fullmatch(raw_artifact["sha256"])
        ):
            raise InvalidRecordError("output Artifact.sha256 doit être un SHA-256.")
        if "size_bytes" in raw_artifact and (
            not isinstance(raw_artifact["size_bytes"], int)
            or isinstance(raw_artifact["size_bytes"], bool)
            or raw_artifact["size_bytes"] < 0
        ):
            raise InvalidRecordError("output Artifact.size_bytes doit être positif ou nul.")
        if "provenance" in raw_artifact:
            supplied_provenance = _require_mapping(raw_artifact["provenance"], "Artifact.provenance")
            if supplied_provenance.get("source_artifact_ids", []) not in ([],):
                raise InvalidRecordError("Le store dérive les source_artifact_ids depuis le TransformRun.")
            if supplied_provenance.get("transform_run_id") not in (None, run_id):
                raise InvalidRecordError("Artifact.provenance.transform_run_id doit être celui du run courant.")

        run = self.get_run(run_id)
        if run is None:
            raise UnknownRunError(run_id)
        if run["status"] not in {"running", "succeeded"}:
            raise InvalidRunTransitionError("Les sorties ne se publient que pendant ou après un run running.")
        self._assert_approval_for_publication(run_id)
        source_ids = list(run["input_artifact_ids"])
        expected_provenance = {
            "origin": "derived" if source_ids else "generated",
            "source_artifact_ids": source_ids,
            "transform_run_id": run_id,
            "content_hash_algorithm": "sha256",
        }
        # A run's recorded source bytes must still agree before a derivative is published.
        recorded_input_hashes = run.get("input_sha256")
        for index, source_id in enumerate(source_ids):
            current_hash = self.verify_artifact(source_id)
            if recorded_input_hashes is not None:
                expected_hash = recorded_input_hashes[index]
                if current_hash is None or current_hash.lower() != expected_hash.lower():
                    raise ArtifactChangedError(f"L'entrée {source_id!r} a changé depuis la préparation du run.")

        output_directory = self.project_dir / ".owow" / "outputs" / hashlib.sha256(artifact_id.encode("utf-8")).hexdigest()
        try:
            output_directory.resolve().relative_to(self.project_dir)
        except ValueError as exc:
            raise InvalidRecordError("Le répertoire de sortie runtime doit rester dans le projet.") from exc
        output_directory.mkdir(parents=True, exist_ok=True)
        resolved_directory = output_directory.resolve()
        try:
            resolved_directory.relative_to(self.project_dir)
        except ValueError as exc:
            raise InvalidRecordError("Le répertoire de sortie runtime doit rester dans le projet.") from exc
        destination = resolved_directory / "payload"
        actual_uri = destination.relative_to(self.project_dir).as_posix()
        destination_key = str(destination)
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            conflict = connection.execute(
                "SELECT artifact_id FROM artifacts WHERE project_id=? AND uri_key=?",
                (project_id, destination_key),
            ).fetchone()
        if conflict is not None and conflict["artifact_id"] != artifact_id:
            raise ArtifactConflictError("L'URI générée est déjà attribuée à un autre artefact.")
        existing_output = self.get_artifact(artifact_id)
        if existing_output is not None:
            if (
                existing_output.get("uri") != actual_uri
                or existing_output.get("owner") != owner
                or existing_output.get("kind") != raw_artifact["kind"]
                or existing_output.get("media_type") != raw_artifact["media_type"]
                or existing_output.get("format") != raw_artifact["format"]
                or existing_output.get("locked") is not True
                or existing_output.get("overwrite_policy") != "never"
                or existing_output.get("metadata", {}) != _json_copy(raw_artifact.get("metadata", {}))
                or existing_output.get("extensions", {}) != _json_copy(raw_artifact.get("extensions", {}))
                or existing_output.get("provenance") != expected_provenance
            ):
                raise ArtifactConflictError("artifact_id existe déjà avec une identité de sortie différente.")
            if self.artifact_is_stale(artifact_id):
                raise ArtifactChangedError("La sortie préexistante est périmée; aucun remplacement n'est permis.")
            self.verify_artifact(artifact_id)

        staged = Path(staged_path).expanduser()
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        try:
            source_fd = os.open(staged, flags)
        except OSError as exc:
            raise InvalidRecordError("Le staged_path doit désigner un fichier régulier lisible.") from exc
        temporary_path: Path | None = None
        try:
            source_stat_before = os.fstat(source_fd)
            if not stat.S_ISREG(source_stat_before.st_mode):
                raise InvalidRecordError("Le staged_path doit désigner un fichier régulier, pas un lien ni un dossier.")
            temp_fd, temp_name = tempfile.mkstemp(prefix=".owow-publish-", dir=resolved_directory)
            temporary_path = Path(temp_name)
            digest = hashlib.sha256()
            copied_size = 0
            try:
                with os.fdopen(source_fd, "rb") as source_stream, os.fdopen(temp_fd, "wb") as target_stream:
                    source_fd = -1
                    temp_fd = -1
                    while True:
                        block = source_stream.read(1024 * 1024)
                        if not block:
                            break
                        copied_size += len(block)
                        if max_bytes is not None and copied_size > max_bytes:
                            raise InvalidRecordError("La sortie dépasse max_bytes; publication annulée.")
                        target_stream.write(block)
                        digest.update(block)
                    target_stream.flush()
                    os.fsync(target_stream.fileno())
                    source_stat_after = os.fstat(source_stream.fileno())
                    stable_before = (
                        source_stat_before.st_dev,
                        source_stat_before.st_ino,
                        source_stat_before.st_size,
                        source_stat_before.st_mtime_ns,
                    )
                    stable_after = (
                        source_stat_after.st_dev,
                        source_stat_after.st_ino,
                        source_stat_after.st_size,
                        source_stat_after.st_mtime_ns,
                    )
                    if stable_before != stable_after:
                        raise ArtifactChangedError("Le fichier stage a changé pendant sa copie.")
                actual_hash = digest.hexdigest()
                if "sha256" in raw_artifact and raw_artifact["sha256"].lower() != actual_hash:
                    raise ArtifactIntegrityError("Le SHA-256 fourni pour la sortie ne correspond pas au staged file.")
                if "size_bytes" in raw_artifact and raw_artifact["size_bytes"] != copied_size:
                    raise ArtifactIntegrityError("La taille fournie pour la sortie ne correspond pas au staged file.")

                record: dict[str, Any] = {
                    "schema_version": _JSON_SCHEMA_VERSION,
                    "artifact_id": artifact_id,
                    "kind": raw_artifact["kind"],
                    "media_type": raw_artifact["media_type"],
                    "format": raw_artifact["format"],
                    "uri": actual_uri,
                    "size_bytes": copied_size,
                    "sha256": actual_hash,
                    "owner": owner,
                    "locked": True,
                    "overwrite_policy": "never",
                    "created_at": raw_artifact.get("created_at", _utc_now()),
                    "metadata": _json_copy(raw_artifact.get("metadata", {})),
                    "provenance": expected_provenance,
                    "extensions": _json_copy(raw_artifact.get("extensions", {})),
                }
                record, _ = self._normalize_artifact(record)
                os.chmod(temporary_path, 0o444)
                try:
                    os.link(temporary_path, destination)
                except FileExistsError:
                    existing_stat = os.lstat(destination)
                    if not stat.S_ISREG(existing_stat.st_mode):
                        raise ArtifactConflictError("Le chemin de sortie existe déjà et n'est pas un fichier régulier.")
                    existing_hash, existing_size = sha256_file(destination)
                    if existing_hash != actual_hash or existing_size != copied_size:
                        raise ArtifactConflictError("La destination existe avec des octets différents; aucun écrasement effectué.")
                os.unlink(temporary_path)
                temporary_path = None
            finally:
                if temporary_path is not None:
                    try:
                        temporary_path.unlink()
                    except FileNotFoundError:
                        pass
        finally:
            if source_fd >= 0:
                os.close(source_fd)
            if temporary_path is not None:
                try:
                    temporary_path.unlink()
                except FileNotFoundError:
                    pass

        registered = self.register_artifact(record)
        self._attach_published_output(run_id, registered)
        return registered

    def _attach_published_output(self, run_id: str, artifact: Mapping[str, Any]) -> None:
        project_id = self.load_manifest()["project_id"]
        artifact_id = artifact["artifact_id"]
        with self._connection() as connection:
            self._begin(connection)
            run_row = connection.execute(
                "SELECT status, payload_json FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchone()
            if run_row is None:
                raise UnknownRunError(run_id)
            run = json.loads(run_row["payload_json"])
            if artifact.get("provenance", {}).get("transform_run_id") != run_id:
                raise ArtifactIntegrityError("La provenance de la sortie ne correspond pas au run.")
            if artifact.get("provenance", {}).get("source_artifact_ids", []) != run["input_artifact_ids"]:
                raise ArtifactIntegrityError("Les sources de sortie ne correspondent pas aux entrées du run.")
            output_ids = list(run["output_artifact_ids"])
            if artifact_id not in output_ids:
                if run_row["status"] != "running":
                    raise InvalidRunTransitionError("Un run terminé ne peut pas recevoir une nouvelle sortie.")
                output_ids.append(artifact_id)
                run["output_artifact_ids"] = output_ids
                run = self._normalize_run(run)
                connection.execute(
                    "UPDATE transform_runs SET payload_json=? WHERE project_id=? AND run_id=?",
                    (canonical_json_bytes(run).decode("utf-8"), project_id, run_id),
                )
                connection.execute(
                    "INSERT INTO run_artifacts(project_id,run_id,role,artifact_id,position,sha256) VALUES(?,?,?,?,?,?)",
                    (project_id, run_id, "output", artifact_id, len(output_ids) - 1, artifact.get("sha256")),
                )
            already_evented = False
            existing_events = connection.execute(
                "SELECT event_json FROM run_events WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchall()
            output_event_id = "output-" + sha256_json({"run_id": run_id, "artifact_id": artifact_id})[:40]
            for event_row in existing_events:
                event = json.loads(event_row[0])
                if event.get("event_id") == output_event_id:
                    already_evented = True
                    break
            if not already_evented:
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence), -1) + 1 FROM run_events WHERE project_id=? AND run_id=?",
                    (project_id, run_id),
                ).fetchone()[0]
                event = {
                    "event_id": output_event_id,
                    "event_type": "output.published",
                    "details": {"artifact_id": artifact_id, "sha256": artifact.get("sha256")},
                }
                connection.execute(
                    "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) VALUES(?,?,?,?,?,?)",
                    (
                        project_id,
                        run_id,
                        sequence,
                        run_row["status"],
                        canonical_json_bytes(event).decode("utf-8"),
                        _utc_now(),
                    ),
                )
            connection.commit()

    def _normalize_runtime_state(self, run_id: str, runtime_state: Mapping[str, Any]) -> dict[str, Any]:
        value = _require_mapping(runtime_state, "OWOW runtime state")
        _check_fields(
            value,
            label="OWOW runtime state",
            required=_RUNTIME_STATE_FIELDS,
            allowed=_RUNTIME_STATE_FIELDS,
        )
        plan_hash = value["plan_sha256"]
        if not isinstance(plan_hash, str) or not _SHA256_RE.fullmatch(plan_hash):
            raise InvalidRecordError("runtime_state.plan_sha256 doit être un SHA-256.")
        next_index = value["next_step_index"]
        if not isinstance(next_index, int) or isinstance(next_index, bool) or next_index < 0:
            raise InvalidRecordError("runtime_state.next_step_index doit être entier positif ou nul.")

        def normalize_artifacts(field: str) -> list[dict[str, str]]:
            entries = value[field]
            if not isinstance(entries, list):
                raise InvalidRecordError(f"runtime_state.{field} doit être une liste.")
            normalized: list[dict[str, str]] = []
            seen: set[str] = set()
            for index, entry in enumerate(entries):
                if not isinstance(entry, Mapping):
                    raise InvalidRecordError(f"runtime_state.{field}[{index}] doit être un objet.")
                item = _require_mapping(entry, f"runtime_state.{field}[{index}]")
                _check_fields(
                    item,
                    label=f"runtime_state.{field}[{index}]",
                    required={"artifact_id", "sha256"},
                    allowed={"artifact_id", "sha256"},
                )
                artifact_id = _check_id(item["artifact_id"], f"runtime_state.{field}[{index}].artifact_id")
                content_hash = item["sha256"]
                if not isinstance(content_hash, str) or not _SHA256_RE.fullmatch(content_hash):
                    raise InvalidRecordError(f"runtime_state.{field}[{index}].sha256 doit être un SHA-256.")
                if artifact_id in seen:
                    raise InvalidRecordError(f"runtime_state.{field} contient un artifact_id en double.")
                seen.add(artifact_id)
                normalized.append({"artifact_id": artifact_id, "sha256": content_hash.lower()})
            return normalized

        source_artifacts = normalize_artifacts("source_artifacts")
        outputs = normalize_artifacts("outputs")
        output_ids = {item["artifact_id"] for item in outputs}
        source_ids = {item["artifact_id"] for item in source_artifacts}
        if output_ids.intersection(source_ids):
            raise InvalidRecordError("Une sortie runtime ne peut pas réutiliser l'identifiant d'une source.")

        parameters = value["step_parameters_sha256"]
        if not isinstance(parameters, list):
            raise InvalidRecordError("runtime_state.step_parameters_sha256 doit être une liste.")
        normalized_parameters: list[dict[str, Any]] = []
        seen_sequences: set[int] = set()
        for index, item in enumerate(parameters):
            if not isinstance(item, Mapping):
                raise InvalidRecordError("step_parameters_sha256[] doit être un objet.")
            item = _require_mapping(item, f"step_parameters_sha256[{index}]")
            _check_fields(
                item,
                label="step_parameters_sha256[]",
                required={"sequence", "sha256"},
                allowed={"sequence", "sha256"},
            )
            sequence = item["sequence"]
            if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0 or sequence in seen_sequences:
                raise InvalidRecordError("step_parameters_sha256.sequence doit être unique, entier et positif ou nul.")
            content_hash = item["sha256"]
            if not isinstance(content_hash, str) or not _SHA256_RE.fullmatch(content_hash):
                raise InvalidRecordError("step_parameters_sha256.sha256 doit être un SHA-256.")
            seen_sequences.add(sequence)
            normalized_parameters.append({"sequence": sequence, "sha256": content_hash.lower()})
        normalized_parameters.sort(key=lambda item: item["sequence"])

        contracts = value["contracts"]
        if not isinstance(contracts, list) or not contracts:
            raise InvalidRecordError("runtime_state.contracts doit contenir les contrats orientés du plan.")
        normalized_contracts: list[dict[str, str]] = []
        seen_contracts: set[tuple[str, str]] = set()
        for index, item in enumerate(contracts):
            if not isinstance(item, Mapping):
                raise InvalidRecordError("runtime_state.contracts[] doit être un objet.")
            item = _require_mapping(item, f"runtime_state.contracts[{index}]")
            fields = {"contract_id", "version", "plugin_id", "plugin_version"}
            _check_fields(item, label="runtime_state.contracts[]", required=fields, allowed=fields)
            normalized = {
                "contract_id": _check_id(item["contract_id"], "runtime_state.contract_id"),
                "version": _check_id(item["version"], "runtime_state.contract_version", max_length=80),
                "plugin_id": _check_id(item["plugin_id"], "runtime_state.plugin_id", max_length=160),
                "plugin_version": _check_id(item["plugin_version"], "runtime_state.plugin_version", max_length=80),
            }
            key = (normalized["contract_id"], normalized["version"])
            if key in seen_contracts:
                raise InvalidRecordError("runtime_state.contracts contient un contrat/version en double.")
            seen_contracts.add(key)
            normalized_contracts.append(normalized)

        adapters = value["adapters"]
        if not isinstance(adapters, list):
            raise InvalidRecordError("runtime_state.adapters doit être une liste.")
        normalized_adapters: list[dict[str, str]] = []
        seen_adapters: set[tuple[str, str]] = set()
        for index, item in enumerate(adapters):
            if not isinstance(item, Mapping):
                raise InvalidRecordError("runtime_state.adapters[] doit être un objet.")
            item = _require_mapping(item, f"runtime_state.adapters[{index}]")
            _check_fields(
                item,
                label="runtime_state.adapters[]",
                required={"adapter_id", "version"},
                allowed={"adapter_id", "version"},
            )
            normalized = {
                "adapter_id": _check_id(item["adapter_id"], "runtime_state.adapter_id", max_length=160),
                "version": _check_id(item["version"], "runtime_state.adapter_version", max_length=80),
            }
            key = (normalized["adapter_id"], normalized["version"])
            if key in seen_adapters:
                raise InvalidRecordError("runtime_state.adapters contient un adaptateur/version en double.")
            seen_adapters.add(key)
            normalized_adapters.append(normalized)

        mapping = value["planned_to_artifact_ids"]
        if not isinstance(mapping, Mapping):
            raise InvalidRecordError("runtime_state.planned_to_artifact_ids doit être un objet.")
        planned_mapping: dict[str, str] = {}
        mapped_artifacts: set[str] = set()
        for planned_id, artifact_id in mapping.items():
            planned_id = _check_id(planned_id, "planned_to_artifact_ids key")
            if not planned_id.startswith("planned:"):
                raise InvalidRecordError("planned_to_artifact_ids doit référencer les IDs PlanStep planned: originaux.")
            artifact_id = _check_id(artifact_id, "planned_to_artifact_ids value")
            if artifact_id not in output_ids:
                raise InvalidRecordError("planned_to_artifact_ids référence un artefact absent de runtime_state.outputs.")
            if artifact_id in mapped_artifacts:
                raise InvalidRecordError("planned_to_artifact_ids ne peut pas mapper deux sorties vers le même artefact.")
            mapped_artifacts.add(artifact_id)
            planned_mapping[planned_id] = artifact_id

        run = self.get_run(run_id)
        if run is None:
            raise UnknownRunError(run_id)
        current_contract = {
            run["contract_id"], run["contract_version"], run.get("plugin_id"), run.get("plugin_version")
        }
        if not any(
            {
                item["contract_id"], item["version"], item["plugin_id"], item["plugin_version"]
            } == current_contract
            for item in normalized_contracts
        ):
            raise InvalidRecordError("runtime_state.contracts doit inclure le contrat/plugin du run lié au checkpoint.")
        run_outputs = set(run["output_artifact_ids"])
        if not run_outputs.issubset(output_ids):
            raise InvalidRecordError("runtime_state.outputs omet des sorties déjà attachées au TransformRun.")
        known_plan_artifacts = source_ids | output_ids
        if not set(run["input_artifact_ids"]).issubset(known_plan_artifacts):
            raise InvalidRecordError("runtime_state doit référencer les entrées du run parmi sources et sorties du plan.")

        for field, references in (("source_artifacts", source_artifacts), ("outputs", outputs)):
            for reference in references:
                artifact = self.get_artifact(reference["artifact_id"])
                if artifact is None:
                    raise UnknownArtifactError(reference["artifact_id"])
                if self.artifact_is_stale(reference["artifact_id"]):
                    raise ArtifactChangedError(f"L'artefact {reference['artifact_id']!r} du checkpoint est périmé.")
                local_path = self._local_path(artifact["uri"])
                if local_path is None and artifact.get("metadata", {}).get("content_addressed") is not True:
                    raise ArtifactIntegrityError("Le checkpoint ne peut pas reprendre une source distante non adressée par contenu.")
                current_hash = self.verify_artifact(reference["artifact_id"])
                if current_hash is None or current_hash.lower() != reference["sha256"]:
                    raise ArtifactIntegrityError(
                        f"Le hash de runtime_state.{field} ne correspond plus à l'artefact enregistré."
                    )

        return {
            "plan_sha256": plan_hash.lower(),
            "next_step_index": next_index,
            "source_artifacts": source_artifacts,
            "outputs": outputs,
            "step_parameters_sha256": normalized_parameters,
            "contracts": normalized_contracts,
            "adapters": normalized_adapters,
            "planned_to_artifact_ids": planned_mapping,
        }

    def record_runtime_checkpoint(
        self,
        run_id: str,
        state_path: str | Path,
        *,
        runtime_state: Mapping[str, Any],
        checkpoint_id: str | None = None,
    ) -> dict[str, Any]:
        """Record a plan-resume checkpoint using the existing Checkpoint record."""
        run = self.get_run(run_id)
        if run is None:
            raise UnknownRunError(run_id)
        if run["status"] != "succeeded":
            raise InvalidRunTransitionError("Un checkpoint de reprise de plan se prend après un run succeeded.")
        normalized_state = self._normalize_runtime_state(run_id, runtime_state)
        state_file = Path(state_path).expanduser()
        if not state_file.is_absolute():
            state_file = self.project_dir / state_file
        try:
            resolved_state = state_file.resolve(strict=True)
            relative_state = resolved_state.relative_to(self.project_dir).as_posix()
        except (OSError, ValueError) as exc:
            raise InvalidRecordError("Le fichier checkpoint doit exister dans le dossier du projet.") from exc
        if not resolved_state.is_file():
            raise InvalidRecordError("Le state_path du checkpoint doit être un fichier régulier.")
        state_hash, state_size = sha256_file(resolved_state)
        runtime_hash = sha256_json(normalized_state)
        if checkpoint_id is None:
            checkpoint_id = "runtime-" + sha256_json(
                {"run_id": run_id, "state_sha256": state_hash, "runtime_state_sha256": runtime_hash}
            )[:48]
        else:
            checkpoint_id = _check_id(checkpoint_id, "checkpoint_id")
        runtime_extension = {"owow.runtime": normalized_state}
        checkpoint = {
            "checkpoint_id": checkpoint_id,
            "project_id": run["project_id"],
            "run_id": run_id,
            "contract_id": run["contract_id"],
            "contract_version": run["contract_version"],
            "checkpoint_format": "owow.runtime.plan-state",
            "checkpoint_version": "1.0.0",
            "state_uri": relative_state,
            "state_sha256": state_hash,
            "metadata": {
                "plan_sha256": normalized_state["plan_sha256"],
                "next_step_index": normalized_state["next_step_index"],
                "runtime_state_sha256": runtime_hash,
                "state_size_bytes": state_size,
            },
            "extensions": runtime_extension,
        }
        saved = self.record_checkpoint(checkpoint)
        self._link_runtime_checkpoint(run_id, checkpoint_id)
        return saved

    def _link_runtime_checkpoint(self, run_id: str, checkpoint_id: str) -> None:
        project_id = self.load_manifest()["project_id"]
        with self._connection() as connection:
            self._begin(connection)
            row = connection.execute(
                "SELECT status, payload_json FROM transform_runs WHERE project_id=? AND run_id=?",
                (project_id, run_id),
            ).fetchone()
            if row is None:
                raise UnknownRunError(run_id)
            if row["status"] != "succeeded":
                raise InvalidRunTransitionError("Le run doit être succeeded pour référencer son checkpoint runtime.")
            run = json.loads(row["payload_json"])
            if run.get("checkpoint_id") != checkpoint_id:
                run["checkpoint_id"] = checkpoint_id
                run = self._normalize_run(run)
                connection.execute(
                    "UPDATE transform_runs SET payload_json=? WHERE project_id=? AND run_id=?",
                    (canonical_json_bytes(run).decode("utf-8"), project_id, run_id),
                )
            event_id = "checkpoint-" + sha256_json({"run_id": run_id, "checkpoint_id": checkpoint_id})[:40]
            existing = connection.execute(
                "SELECT 1 FROM run_events WHERE project_id=? AND run_id=? AND event_json LIKE ?",
                (project_id, run_id, f'%"event_id":"{event_id}"%'),
            ).fetchone()
            if existing is None:
                sequence = connection.execute(
                    "SELECT COALESCE(MAX(sequence), -1) + 1 FROM run_events WHERE project_id=? AND run_id=?",
                    (project_id, run_id),
                ).fetchone()[0]
                event = {
                    "event_id": event_id,
                    "event_type": "checkpoint.recorded",
                    "details": {"checkpoint_id": checkpoint_id},
                }
                connection.execute(
                    "INSERT INTO run_events(project_id,run_id,sequence,status,event_json,created_at) VALUES(?,?,?,?,?,?)",
                    (
                        project_id,
                        run_id,
                        sequence,
                        row["status"],
                        canonical_json_bytes(event).decode("utf-8"),
                        _utc_now(),
                    ),
                )
            connection.commit()

    def verify_runtime_checkpoint(
        self,
        checkpoint_id: str,
        *,
        expected_runtime_state: Mapping[str, Any],
    ) -> dict[str, Any]:
        """Verify state bytes, artifact references, and the complete resume key."""
        checkpoint = self.verify_checkpoint(checkpoint_id)
        if (
            checkpoint.get("checkpoint_format") != "owow.runtime.plan-state"
            or checkpoint.get("checkpoint_version") != "1.0.0"
        ):
            raise InvalidRecordError("Le checkpoint ne contient pas le format runtime plan-state pris en charge.")
        extensions = checkpoint.get("extensions", {})
        stored_state = extensions.get("owow.runtime") if isinstance(extensions, Mapping) else None
        if not isinstance(stored_state, Mapping):
            raise InvalidRecordError("Le checkpoint ne contient pas extensions.owow.runtime.")
        stored_normalized = self._normalize_runtime_state(checkpoint["run_id"], stored_state)
        expected_normalized = self._normalize_runtime_state(checkpoint["run_id"], expected_runtime_state)
        stored_runtime_hash = sha256_json(stored_normalized)
        checkpoint_metadata = checkpoint.get("metadata", {})
        if (
            not isinstance(checkpoint_metadata, Mapping)
            or checkpoint_metadata.get("runtime_state_sha256") != stored_runtime_hash
            or checkpoint_metadata.get("plan_sha256") != stored_normalized["plan_sha256"]
            or checkpoint_metadata.get("next_step_index") != stored_normalized["next_step_index"]
        ):
            raise ArtifactIntegrityError("Les métadonnées de checkpoint ne correspondent pas au runtime_state conservé.")
        if stored_runtime_hash != sha256_json(expected_normalized):
            raise ArtifactIntegrityError(
                "Plan, étape suivante, sources/sorties, paramètres ou versions diffèrent du checkpoint enregistré."
            )
        run = self.get_run(checkpoint["run_id"])
        if run is None or run.get("checkpoint_id") != checkpoint_id:
            raise ArtifactIntegrityError("Le TransformRun ne référence plus ce checkpoint de reprise.")
        return checkpoint
