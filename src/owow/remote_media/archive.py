"""Import verified remote-media stage files into the local host archive.

This module deliberately does not run provider preflight, inspect a quote, or
contact a remote service. All path traversal is descriptor-relative and uses
``O_NOFOLLOW`` so a path component cannot redirect a copy through a symlink.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Mapping

_PLAN_SCHEMA = "remote-media-job-plan.schema.json"
_INVENTORY_SCHEMA = "remote-media-stage-import.schema.json"
_INVENTORY_VERSION = "1.0.0"
_MANIFEST_VERSION = "1.0.0"
_MAX_PLAN_BYTES = 8 * 1024 * 1024
_MAX_INVENTORY_BYTES = 1 * 1024 * 1024
_MAX_MANIFEST_BYTES = 8 * 1024 * 1024
_MAX_ENTRIES = 10_000
_MAX_PATH_CHARS = 4096
_CHUNK_BYTES = 1024 * 1024
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_ARCHIVE_DIRECTORY_RE = re.compile(
    r"^workspace/media/(?P<sequence>[0-9]{2})_[A-Za-z0-9][A-Za-z0-9_-]*$"
)
_CHECKPOINT_TARGET_PREFIX = "checkpoint-"
_MANIFEST_LOCK_NAME = ".owow-archive.lock"
_MANIFEST_FIELDS = frozenset(
    {
        "plan_id", "schema_version", "artifact_ids", "stage_id", "relative_paths", "sizes",
        "sha256", "media_types", "formats", "parameters", "prompts", "component_versions",
        "licenses", "logs", "checkpoints", "created_at", "offer_id", "quote_id", "quoted_at",
        "valid_until", "revalidated_at", "copy_verification",
    }
)


class _ArchiveFailure(Exception):
    """Private fail-closed signal whose details are never exposed to operators."""


@dataclass(frozen=True, slots=True)
class _FileSnapshot:
    device: int
    inode: int
    mode: int
    size: int
    mtime_ns: int
    ctime_ns: int


@dataclass(frozen=True, slots=True)
class _DirectorySnapshot:
    source_parts: tuple[str, ...]
    snapshot: _FileSnapshot
    entries: tuple[str, ...]


@dataclass(slots=True)
class _ArchiveFile:
    source_parts: tuple[str, ...]
    source_path: str
    target_parts: tuple[str, ...]
    target_path: str
    snapshot: _FileSnapshot
    artifact_ids: set[str] = field(default_factory=set)
    checkpoint_ids: set[str] = field(default_factory=set)
    expected_size: int | None = None
    expected_sha256: str | None = None
    size_bytes: int = 0
    sha256: str = ""
    target_parent_chain: tuple[tuple[int, int], ...] = ()
    target_snapshot: _FileSnapshot | None = None
    source_parent_chain: tuple[tuple[int, int], ...] = ()


def _require(condition: bool) -> None:
    if not condition:
        raise _ArchiveFailure


def _snapshot(info: os.stat_result) -> _FileSnapshot:
    return _FileSnapshot(
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        getattr(info, "st_mtime_ns", int(info.st_mtime * 1_000_000_000)),
        getattr(info, "st_ctime_ns", int(info.st_ctime * 1_000_000_000)),
    )


def _same_snapshot(left: os.stat_result, right: os.stat_result) -> bool:
    return _snapshot(left) == _snapshot(right)


def _dir_flags() -> int:
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise _ArchiveFailure
    if os.open not in os.supports_dir_fd or os.stat not in os.supports_dir_fd:
        raise _ArchiveFailure
    return os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


def _file_flags() -> int:
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise _ArchiveFailure
    return (
        os.O_RDONLY
        | os.O_NOFOLLOW
        | getattr(os, "O_NONBLOCK", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )


def _safe_relative_parts(value: Any) -> tuple[str, ...]:
    _require(type(value) is str and 0 < len(value) <= _MAX_PATH_CHARS)
    _require("\\" not in value and "\x00" not in value and ":" not in value)
    _require(not value.startswith("/") and not any(ord(ch) < 0x20 for ch in value))
    parts = tuple(value.split("/"))
    _require(
        all(part not in {"", ".", ".."} and _safe_component(part) for part in parts)
    )
    return parts


def _safe_component(value: str) -> bool:
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeError:
        return False
    return bool(
        value
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and ":" not in value
        and "\x00" not in value
        and not any(ord(ch) < 0x20 for ch in value)
        and len(encoded) <= 255
    )


def _open_absolute_directory(value: str | os.PathLike[str]) -> tuple[int, str]:
    raw = os.path.expanduser(os.fspath(value))
    _require(bool(raw) and "\x00" not in raw and "\\" not in raw)
    is_absolute = os.path.isabs(raw)
    fd = -1
    try:
        if is_absolute:
            fd = os.open(os.sep, _dir_flags())
            stack: list[str] = []
        else:
            cwd = os.getcwd()
            fd = os.open(os.sep, _dir_flags())
            stack = []
            for component in cwd.split(os.sep):
                if not component:
                    continue
                _require(_safe_component(component))
                next_fd = os.open(component, _dir_flags(), dir_fd=fd)
                os.close(fd)
                fd = next_fd
                stack.append(component)
        components = raw.split(os.sep)
        if is_absolute and components:
            components = components[1:]
        for component in components:
            if component in {"", "."}:
                continue
            if component == "..":
                next_fd = os.open("..", _dir_flags(), dir_fd=fd)
                os.close(fd)
                fd = next_fd
                if stack:
                    stack.pop()
                continue
            _require(_safe_component(component))
            next_fd = os.open(component, _dir_flags(), dir_fd=fd)
            try:
                _require(stat.S_ISDIR(os.fstat(next_fd).st_mode))
            except Exception:
                os.close(next_fd)
                raise
            os.close(fd)
            fd = next_fd
            stack.append(component)
        return fd, os.path.join(os.sep, *stack)
    except Exception:
        if fd >= 0:
            os.close(fd)
        raise


def _open_directory_at(
    root_fd: int,
    parts: tuple[str, ...],
    *,
    create: bool = False,
    missing_ok: bool = False,
) -> int | None:
    opened = _open_directory_chain(root_fd, parts, create=create, missing_ok=missing_ok)
    return None if opened is None else opened[0]


def _open_directory_chain(
    root_fd: int,
    parts: tuple[str, ...],
    *,
    create: bool = False,
    missing_ok: bool = False,
) -> tuple[int, tuple[tuple[int, int], ...]] | None:
    fd = os.dup(root_fd)
    identities: list[tuple[int, int]] = []
    try:
        for component in parts:
            _require(_safe_component(component))
            if create:
                try:
                    os.mkdir(component, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            try:
                next_fd = os.open(component, _dir_flags(), dir_fd=fd)
            except FileNotFoundError:
                if missing_ok:
                    os.close(fd)
                    return None
                raise
            try:
                info = os.fstat(next_fd)
                _require(stat.S_ISDIR(info.st_mode))
            except Exception:
                os.close(next_fd)
                raise
            identities.append((info.st_dev, info.st_ino))
            os.close(fd)
            fd = next_fd
        return fd, tuple(identities)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def _path_chain_matches(
    root_path: str,
    root_identity: tuple[int, int],
    relative_parts: tuple[str, ...],
    expected_chain: tuple[tuple[int, int], ...],
) -> bool:
    root_fd = -1
    target_fd = -1
    try:
        root_fd, canonical = _open_absolute_directory(root_path)
        root_stat = os.fstat(root_fd)
        if canonical != root_path or (root_stat.st_dev, root_stat.st_ino) != root_identity:
            return False
        opened = _open_directory_chain(root_fd, relative_parts)
        if opened is None:
            return False
        target_fd, current_chain = opened
        return current_chain == expected_chain
    except Exception:
        return False
    finally:
        if target_fd >= 0:
            os.close(target_fd)
        if root_fd >= 0:
            os.close(root_fd)


def _path_still_same(path: str, expected_identity: tuple[int, int]) -> bool:
    fd = -1
    try:
        fd, canonical = _open_absolute_directory(path)
        info = os.fstat(fd)
        return canonical == path and (info.st_dev, info.st_ino) == expected_identity
    except Exception:
        return False
    finally:
        if fd >= 0:
            os.close(fd)


def _validate_project_location(
    project_dir: str | os.PathLike[str],
    workspace_fd: int,
    workspace_name: str,
    workspace_identity: tuple[int, int],
) -> None:
    project_fd, project_name = _open_absolute_directory(project_dir)
    try:
        project_info = os.fstat(project_fd)
        project_id = (project_info.st_dev, project_info.st_ino)
        project_basename = os.path.basename(project_name)
        _require(_safe_component(project_basename))
        expected_name = os.path.join(workspace_name, "workspace", project_basename)
        _require(
            project_name == expected_name
            and not _paths_overlap(
                project_name, os.path.join(workspace_name, "workspace", "media")
            )
        )
        opened = _open_directory_chain(workspace_fd, ("workspace", project_basename))
        _require(opened is not None)
        expected_fd, expected_chain = opened
        try:
            expected_info = os.fstat(expected_fd)
            _require(
                (expected_info.st_dev, expected_info.st_ino) == project_id
                and _path_chain_matches(
                    workspace_name,
                    workspace_identity,
                    ("workspace", project_basename),
                    expected_chain,
                )
            )
        finally:
            os.close(expected_fd)
    finally:
        os.close(project_fd)


def _lstat_at(parent_fd: int, name: str) -> os.stat_result | None:
    try:
        return os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _open_regular_at(parent_fd: int, name: str) -> tuple[int, _FileSnapshot]:
    _require(_safe_component(name))
    before = _lstat_at(parent_fd, name)
    _require(before is not None and stat.S_ISREG(before.st_mode))
    fd = os.open(name, _file_flags(), dir_fd=parent_fd)
    try:
        opened = os.fstat(fd)
        _require(stat.S_ISREG(opened.st_mode) and _same_snapshot(before, opened))
        return fd, _snapshot(opened)
    except Exception:
        os.close(fd)
        raise


def _open_path_file(root_fd: int, parts: tuple[str, ...]) -> tuple[int, _FileSnapshot]:
    _require(bool(parts))
    parent_fd = _open_directory_at(root_fd, parts[:-1])
    assert parent_fd is not None
    try:
        return _open_regular_at(parent_fd, parts[-1])
    finally:
        os.close(parent_fd)


def _read_fd_bounded(fd: int, maximum: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = os.read(fd, min(_CHUNK_BYTES, maximum + 1 - total))
        if not chunk:
            break
        total += len(chunk)
        _require(total <= maximum)
        chunks.append(chunk)
    return b"".join(chunks)


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        _require(key not in result)
        result[key] = value
    return result


def _reject_json_constant(_: str) -> Any:
    raise _ArchiveFailure


def _read_json_path(
    value: str | os.PathLike[str], maximum: int
) -> tuple[Any, bytes, _FileSnapshot, str]:
    requested = Path(os.path.expanduser(os.fspath(value)))
    _require(bool(requested.name) and _safe_component(requested.name))
    parent_fd, parent_path = _open_absolute_directory(requested.parent)
    try:
        fd, opened_snapshot = _open_regular_at(parent_fd, requested.name)
    finally:
        os.close(parent_fd)
    try:
        raw = _read_fd_bounded(fd, maximum)
        after = os.fstat(fd)
        _require(_snapshot(after) == opened_snapshot and len(raw) == opened_snapshot.size)
    finally:
        os.close(fd)
    try:
        value_json = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
            parse_float=Decimal,
        )
    except Exception:
        raise _ArchiveFailure from None
    canonical_path = os.path.join(parent_path, requested.name)
    return value_json, raw, opened_snapshot, canonical_path


def _validate_plan_schema(plan: Any) -> None:
    try:
        from .schema_validation import validate_local_schema_instance

        _require(validate_local_schema_instance(_PLAN_SCHEMA, plan))
    except Exception:
        raise _ArchiveFailure from None


def _validate_inventory_schema(inventory: Any) -> None:
    try:
        from .schema_validation import validate_local_schema_instance

        _require(validate_local_schema_instance(_INVENTORY_SCHEMA, inventory))
    except Exception:
        raise _ArchiveFailure from None


def _validate_manifest_schema(manifest: Any) -> None:
    try:
        from .schema_validation import validate_local_schema_instance

        _require(validate_local_schema_instance("remote-media-archive-manifest.schema.json", manifest))
    except Exception:
        raise _ArchiveFailure from None


def _id_string(value: Any) -> bool:
    return (
        type(value) is str
        and 0 < len(value) <= 128
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", value) is not None
    )


def _nonnegative_json_integer(value: Any) -> bool:
    if type(value) is int:
        return value >= 0
    if isinstance(value, Decimal) and value.is_finite():
        try:
            return value >= 0 and value == value.to_integral_value()
        except (ArithmeticError, ValueError):
            return False
    return False


def _stat_path_at(root_fd: int, parts: tuple[str, ...]) -> tuple[os.stat_result, int | None]:
    """Return a no-follow stat and a held fd for a regular file or directory."""
    _require(bool(parts))
    parent_fd = _open_directory_at(root_fd, parts[:-1])
    assert parent_fd is not None
    try:
        before = _lstat_at(parent_fd, parts[-1])
        _require(before is not None)
        if stat.S_ISREG(before.st_mode):
            fd = os.open(parts[-1], _file_flags(), dir_fd=parent_fd)
            opened = os.fstat(fd)
            if not stat.S_ISREG(opened.st_mode) or not _same_snapshot(before, opened):
                os.close(fd)
                raise _ArchiveFailure
            return opened, fd
        if stat.S_ISDIR(before.st_mode):
            fd = os.open(parts[-1], _dir_flags(), dir_fd=parent_fd)
            opened = os.fstat(fd)
            if not stat.S_ISDIR(opened.st_mode) or not _same_snapshot(before, opened):
                os.close(fd)
                raise _ArchiveFailure
            return opened, fd
        raise _ArchiveFailure
    finally:
        os.close(parent_fd)


def _source_file_snapshot(root_fd: int, source_parts: tuple[str, ...]) -> _FileSnapshot:
    info, fd = _stat_path_at(root_fd, source_parts)
    _require(fd is not None and stat.S_ISREG(info.st_mode))
    os.close(fd)
    return _snapshot(info)


def _capture_source_parent_chain(root_fd: int, planned: _ArchiveFile) -> None:
    opened = _open_directory_chain(root_fd, planned.source_parts[:-1])
    _require(opened is not None)
    parent_fd, chain = opened
    try:
        leaf = _lstat_at(parent_fd, planned.source_parts[-1])
        _require(leaf is not None and stat.S_ISREG(leaf.st_mode))
        _require(_snapshot(leaf) == planned.snapshot)
        planned.source_parent_chain = chain
    finally:
        os.close(parent_fd)


def _source_path_matches(
    root_fd: int,
    root_name: str,
    root_identity: tuple[int, int],
    planned: _ArchiveFile,
) -> bool:
    parent_fd = -1
    try:
        if not _path_still_same(root_name, root_identity):
            return False
        opened = _open_directory_chain(root_fd, planned.source_parts[:-1])
        if opened is None:
            return False
        parent_fd, chain = opened
        if chain != planned.source_parent_chain:
            return False
        leaf = _lstat_at(parent_fd, planned.source_parts[-1])
        if leaf is None or not stat.S_ISREG(leaf.st_mode) or _snapshot(leaf) != planned.snapshot:
            return False
        return _path_chain_matches(
            root_name, root_identity, planned.source_parts[:-1], planned.source_parent_chain
        )
    except Exception:
        return False
    finally:
        if parent_fd >= 0:
            os.close(parent_fd)


def _walk_checkpoint_directory(
    source_root_fd: int,
    source_parts: tuple[str, ...],
    target_parts: tuple[str, ...],
    checkpoint_id: str,
    output: list[_ArchiveFile],
    counter: list[int],
    directories: list[_DirectorySnapshot],
    expected_snapshot: _FileSnapshot,
) -> None:
    info, fd = _stat_path_at(source_root_fd, source_parts)
    _require(fd is not None and stat.S_ISDIR(info.st_mode) and _snapshot(info) == expected_snapshot)
    before = _snapshot(info)
    try:
        names = sorted(os.listdir(fd))
        _require(bool(names))
        directories.append(_DirectorySnapshot(source_parts, before, tuple(names)))
        for name in names:
            counter[0] += 1
            _require(counter[0] <= _MAX_ENTRIES and _safe_component(name))
            child_parts = source_parts + (name,)
            child_stat = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISDIR(child_stat.st_mode):
                child_fd = os.open(name, _dir_flags(), dir_fd=fd)
                try:
                    opened = os.fstat(child_fd)
                    _require(stat.S_ISDIR(opened.st_mode) and _same_snapshot(child_stat, opened))
                finally:
                    os.close(child_fd)
                _walk_checkpoint_directory(
                    source_root_fd,
                    child_parts,
                    target_parts + (name,),
                    checkpoint_id,
                    output,
                    counter,
                    directories,
                    _snapshot(opened),
                )
            elif stat.S_ISREG(child_stat.st_mode):
                _require(len(output) < _MAX_ENTRIES)
                source_path = "/".join(child_parts)
                target_child = target_parts + (name,)
                output.append(
                    _ArchiveFile(
                        child_parts,
                        source_path,
                        target_child,
                        "/".join(target_child),
                        _snapshot(child_stat),
                        checkpoint_ids={checkpoint_id},
                    )
                )
            else:
                raise _ArchiveFailure
        after = os.fstat(fd)
        _require(_snapshot(after) == before and sorted(os.listdir(fd)) == names)
    finally:
        os.close(fd)


def _verify_checkpoint_directories(
    source_root_fd: int,
    source_root_name: str,
    source_root_identity: tuple[int, int],
    directories: list[_DirectorySnapshot],
) -> None:
    _require(_path_still_same(source_root_name, source_root_identity))
    for expected in directories:
        info, fd = _stat_path_at(source_root_fd, expected.source_parts)
        _require(fd is not None and stat.S_ISDIR(info.st_mode))
        try:
            _require(_snapshot(info) == expected.snapshot)
            _require(tuple(sorted(os.listdir(fd))) == expected.entries)
            _require(_snapshot(os.fstat(fd)) == expected.snapshot)
        finally:
            os.close(fd)
    _require(_path_still_same(source_root_name, source_root_identity))


def _checkpoint_file_name(checkpoint_id: str) -> str:
    digest = hashlib.sha256(checkpoint_id.encode("utf-8")).hexdigest()
    return f"{_CHECKPOINT_TARGET_PREFIX}{digest}.bin"


def _add_planned_file(files_by_target: dict[str, _ArchiveFile], candidate: _ArchiveFile) -> None:
    existing = files_by_target.get(candidate.target_path)
    if existing is None:
        files_by_target[candidate.target_path] = candidate
        return
    allowed = (
        existing.source_path == candidate.source_path
        and len(existing.artifact_ids) + len(candidate.artifact_ids) > 0
        and len(existing.checkpoint_ids) + len(candidate.checkpoint_ids) > 0
        and not existing.artifact_ids.intersection(candidate.artifact_ids)
        and not existing.checkpoint_ids.intersection(candidate.checkpoint_ids)
        and not (existing.artifact_ids and candidate.artifact_ids)
        and not (existing.checkpoint_ids and candidate.checkpoint_ids)
    )
    _require(allowed)
    existing.artifact_ids.update(candidate.artifact_ids)
    existing.checkpoint_ids.update(candidate.checkpoint_ids)


def _source_absolute(root_name: str, source_parts: tuple[str, ...]) -> str:
    return os.path.normcase(os.path.join(root_name, *source_parts))


def _target_absolute(workspace_name: str, target_parts: tuple[str, ...]) -> str:
    return os.path.normcase(os.path.join(workspace_name, *target_parts))


def _path_parts(path: str) -> tuple[str, ...]:
    return Path(os.path.normpath(path)).parts


def _paths_overlap(left: str, right: str) -> bool:
    left_parts = _path_parts(left)
    right_parts = _path_parts(right)
    return (
        left_parts == right_parts[: len(left_parts)]
        or right_parts == left_parts[: len(right_parts)]
    )


def _hash_source(
    root_fd: int,
    root_name: str,
    root_identity: tuple[int, int],
    planned: _ArchiveFile,
) -> None:
    _require(_source_path_matches(root_fd, root_name, root_identity, planned))
    fd, snapshot = _open_path_file(root_fd, planned.source_parts)
    try:
        _require(snapshot == planned.snapshot)
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, _CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            digest.update(chunk)
            _require(total <= planned.snapshot.size)
        after = os.fstat(fd)
        _require(
            _snapshot(after) == snapshot
            and total == snapshot.size
            and _source_path_matches(root_fd, root_name, root_identity, planned)
        )
        planned.size_bytes = total
        planned.sha256 = digest.hexdigest()
    finally:
        os.close(fd)


def _hash_existing_target(
    parent_fd: int, name: str, *, max_size: int | None = None
) -> tuple[int, str, _FileSnapshot]:
    fd, snapshot = _open_regular_at(parent_fd, name)
    try:
        if max_size is not None:
            _require(snapshot.size <= max_size)
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, _CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            digest.update(chunk)
            _require(total <= snapshot.size)
        _require(total == snapshot.size and _snapshot(os.fstat(fd)) == snapshot)
        return total, digest.hexdigest(), snapshot
    finally:
        os.close(fd)


def _verify_existing_files(
    workspace_fd: int,
    files: list[_ArchiveFile],
    forbidden_identities: set[tuple[int, int]],
    workspace_name: str,
    workspace_identity: tuple[int, int],
) -> None:
    for planned in files:
        opened_parent = _open_directory_chain(
            workspace_fd, planned.target_parts[:-1], missing_ok=True
        )
        if opened_parent is None:
            continue
        parent_fd, parent_chain = opened_parent
        planned.target_parent_chain = parent_chain
        try:
            _require(
                _path_chain_matches(
                    workspace_name,
                    workspace_identity,
                    planned.target_parts[:-1],
                    parent_chain,
                )
            )
            existing = _lstat_at(parent_fd, planned.target_parts[-1])
            if existing is None:
                continue
            _require(stat.S_ISREG(existing.st_mode))
            total, digest, snapshot = _hash_existing_target(
                parent_fd, planned.target_parts[-1], max_size=planned.size_bytes
            )
            _require((snapshot.device, snapshot.inode) not in forbidden_identities)
            _require(total == planned.size_bytes and digest == planned.sha256)
            planned.target_snapshot = snapshot
            _require(
                _path_chain_matches(
                    workspace_name,
                    workspace_identity,
                    planned.target_parts[:-1],
                    parent_chain,
                )
            )
        finally:
            os.close(parent_fd)


def _write_all(fd: int, chunk: bytes) -> None:
    view = memoryview(chunk)
    while view:
        written = os.write(fd, view)
        _require(written > 0)
        view = view[written:]


def _unlink_if_owned(parent_fd: int, name: str, identity: tuple[int, int] | None) -> None:
    if identity is None:
        return
    try:
        current = _lstat_at(parent_fd, name)
        if current is not None and (current.st_dev, current.st_ino) == identity:
            os.unlink(name, dir_fd=parent_fd)
    except OSError:
        return


def _copy_file_no_clobber(
    source_root_fd: int,
    source_root_name: str,
    source_root_identity: tuple[int, int],
    workspace_fd: int,
    workspace_name: str,
    workspace_identity: tuple[int, int],
    planned: _ArchiveFile,
    forbidden_identities: set[tuple[int, int]],
    copied_bytes: list[int],
    max_total_bytes: int,
) -> None:
    _require(_source_path_matches(source_root_fd, source_root_name, source_root_identity, planned))
    src_fd, src_snapshot = _open_path_file(source_root_fd, planned.source_parts)
    parent_fd: int | None = None
    temp_name: str | None = None
    temp_identity: tuple[int, int] | None = None
    temp_fd: int | None = None
    target_published = False
    try:
        _require(src_snapshot == planned.snapshot)
        opened_parent = _open_directory_chain(
            workspace_fd, planned.target_parts[:-1], create=True
        )
        assert opened_parent is not None
        parent_fd, parent_chain = opened_parent
        planned.target_parent_chain = parent_chain
        _require(
            _path_chain_matches(
                workspace_name, workspace_identity, planned.target_parts[:-1], parent_chain
            )
        )
        existing = _lstat_at(parent_fd, planned.target_parts[-1])
        if existing is not None:
            _require(stat.S_ISREG(existing.st_mode))
            size, digest, target_snapshot = _hash_existing_target(
                parent_fd, planned.target_parts[-1], max_size=planned.size_bytes
            )
            _require((target_snapshot.device, target_snapshot.inode) not in forbidden_identities)
            _require(size == planned.size_bytes and digest == planned.sha256)
            planned.target_snapshot = target_snapshot
            _require(
                _path_chain_matches(
                    workspace_name,
                    workspace_identity,
                    planned.target_parts[:-1],
                    parent_chain,
                )
                and _source_path_matches(
                    source_root_fd, source_root_name, source_root_identity, planned
                )
            )
            return

        for _ in range(8):
            candidate = f".owow-stage-{secrets.token_hex(16)}.tmp"
            try:
                temp_fd = os.open(
                    candidate,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                    0o600,
                    dir_fd=parent_fd,
                )
                temp_name = candidate
                break
            except FileExistsError:
                continue
        _require(temp_fd is not None and temp_name is not None)
        opened_temp = os.fstat(temp_fd)
        _require(stat.S_ISREG(opened_temp.st_mode))
        temp_identity = (opened_temp.st_dev, opened_temp.st_ino)
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(src_fd, _CHUNK_BYTES)
            if not chunk:
                break
            total += len(chunk)
            copied_bytes[0] += len(chunk)
            _require(total <= planned.size_bytes and copied_bytes[0] <= max_total_bytes)
            digest.update(chunk)
            _write_all(temp_fd, chunk)
        _require(
            total == planned.size_bytes
            and digest.hexdigest() == planned.sha256
            and _snapshot(os.fstat(src_fd)) == src_snapshot
            and _source_path_matches(source_root_fd, source_root_name, source_root_identity, planned)
        )
        _require(
            _path_chain_matches(
                workspace_name, workspace_identity, planned.target_parts[:-1], parent_chain
            )
        )
        os.fsync(temp_fd)
        os.close(temp_fd)
        temp_fd = None
        try:
            os.link(
                temp_name,
                planned.target_parts[-1],
                src_dir_fd=parent_fd,
                dst_dir_fd=parent_fd,
                follow_symlinks=False,
            )
            target_published = True
        except FileExistsError:
            size, existing_digest, target_snapshot = _hash_existing_target(
                parent_fd, planned.target_parts[-1], max_size=planned.size_bytes
            )
            _require(
                (target_snapshot.device, target_snapshot.inode) not in forbidden_identities
                and size == planned.size_bytes
                and existing_digest == planned.sha256
                and _source_path_matches(
                    source_root_fd, source_root_name, source_root_identity, planned
                )
            )
            planned.target_snapshot = target_snapshot
            _require(
                _path_chain_matches(
                    workspace_name,
                    workspace_identity,
                    planned.target_parts[:-1],
                    parent_chain,
                )
            )
            return
        published = _lstat_at(parent_fd, planned.target_parts[-1])
        _require(
            published is not None
            and stat.S_ISREG(published.st_mode)
            and (published.st_dev, published.st_ino) == temp_identity
            and _path_chain_matches(
                workspace_name, workspace_identity, planned.target_parts[:-1], parent_chain
            )
            and _source_path_matches(
                source_root_fd, source_root_name, source_root_identity, planned
            )
        )
        planned.target_snapshot = _snapshot(published)
        os.fsync(parent_fd)
    finally:
        if temp_fd is not None:
            os.close(temp_fd)
        if parent_fd is not None and temp_name is not None:
            _unlink_if_owned(parent_fd, temp_name, temp_identity)
            if target_published and not _path_chain_matches(
                workspace_name,
                workspace_identity,
                planned.target_parts[:-1],
                planned.target_parent_chain,
            ):
                _unlink_if_owned(parent_fd, planned.target_parts[-1], temp_identity)
            try:
                os.fsync(parent_fd)
            except OSError:
                pass
            os.close(parent_fd)
        os.close(src_fd)


def _verify_archived_files(
    workspace_fd: int,
    workspace_name: str,
    workspace_identity: tuple[int, int],
    files: list[_ArchiveFile],
) -> None:
    for planned in files:
        _require(planned.target_snapshot is not None)
        _require(
            _path_chain_matches(
                workspace_name,
                workspace_identity,
                planned.target_parts[:-1],
                planned.target_parent_chain,
            )
        )
        opened_parent = _open_directory_chain(
            workspace_fd, planned.target_parts[:-1], missing_ok=True
        )
        _require(opened_parent is not None)
        parent_fd, parent_chain = opened_parent
        try:
            _require(parent_chain == planned.target_parent_chain)
            size, digest, snapshot = _hash_existing_target(
                parent_fd, planned.target_parts[-1], max_size=planned.size_bytes
            )
            _require(
                snapshot == planned.target_snapshot
                and size == planned.size_bytes
                and digest == planned.sha256
                and _path_chain_matches(
                    workspace_name,
                    workspace_identity,
                    planned.target_parts[:-1],
                    planned.target_parent_chain,
                )
            )
        finally:
            os.close(parent_fd)


def _manifest_file_record(planned: _ArchiveFile) -> dict[str, Any]:
    return {
        "target_path": planned.target_path,
        "artifact_ids": sorted(planned.artifact_ids),
        "checkpoint_ids": sorted(planned.checkpoint_ids),
        "size_bytes": planned.size_bytes,
        "sha256": planned.sha256,
        "copy_verified": True,
    }


def _stage_record(
    plan: Mapping[str, Any],
    stage: Mapping[str, Any],
    plan_snapshot_sha256: str,
    files: list[_ArchiveFile],
    inventory: Mapping[str, Any],
) -> dict[str, Any]:
    file_records = [
        _manifest_file_record(item) for item in sorted(files, key=lambda row: row.target_path)
    ]
    files_by_artifact = {
        artifact_id: planned
        for planned in files
        for artifact_id in planned.artifact_ids
    }
    artifacts_by_id = {item["artifact_id"]: item for item in plan["artifacts"]}
    artifact_ids = list(stage["output_artifact_ids"])
    artifacts = []
    for artifact_id in artifact_ids:
        artifact = artifacts_by_id[artifact_id]
        planned = files_by_artifact[artifact_id]
        artifacts.append(
            {
                "artifact_id": artifact_id,
                "relative_path": planned.target_path,
                "size_bytes": planned.size_bytes,
                "sha256": planned.sha256,
                "media_type": artifact["media_type"],
                "format": artifact["format"],
            }
        )
    checkpoint_sources = {
        entry["checkpoint_id"]: entry["source_path"] for entry in inventory["checkpoints"]
    }
    checkpoints = [
        {
            "checkpoint_id": item["checkpoint_id"],
            "local_path": item["local_path"],
            "reason": item["reason"],
            "source_path": checkpoint_sources[item["checkpoint_id"]],
        }
        for item in stage["checkpoints"]
    ]
    components_by_id = {item["component_id"]: item for item in plan["components"]}
    components = [components_by_id[component_id] for component_id in stage["component_ids"]]
    quote = plan.get("provider_offer")
    if not isinstance(quote, Mapping):
        quote = {}
    logs = [
        {
            "artifact_id": item["artifact_id"],
            "relative_path": item["relative_path"],
            "size_bytes": item["size_bytes"],
            "sha256": item["sha256"],
        }
        for item in artifacts
        if artifacts_by_id[item["artifact_id"]].get("kind") in {"log", "log_file"}
    ]
    copied_paths = [item["target_path"] for item in file_records]
    copied_sizes = [item["size_bytes"] for item in file_records]
    copied_hashes = [item["sha256"] for item in file_records]
    return {
        "plan_id": plan["plan_id"],
        "schema_version": plan["schema_version"],
        "stage_id": stage["stage_id"],
        "archive_directory": stage["archive_directory"],
        "plan_snapshot_sha256": plan_snapshot_sha256,
        "stage_fingerprint_sha256": _stage_fingerprint(plan, stage),
        "artifact_ids": artifact_ids,
        "artifacts": artifacts,
        "relative_paths": copied_paths,
        "sizes": copied_sizes,
        "sha256": copied_hashes,
        "media_types": [artifacts_by_id[item]["media_type"] for item in artifact_ids],
        "formats": [artifacts_by_id[item]["format"] for item in artifact_ids],
        "parameters": stage["parameters"],
        "prompts": stage["prompts"],
        "component_versions": [
            {"component_id": item["component_id"], "version": item.get("version")}
            for item in components
        ],
        "licenses": [
            {"component_id": item["component_id"], "license": item.get("license")}
            for item in components
        ],
        "logs": logs,
        "checkpoints": checkpoints,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "offer_id": quote.get("offer_id"),
        "quote_id": quote.get("quote_id"),
        "quoted_at": quote.get("quoted_at"),
        "valid_until": quote.get("valid_until"),
        "revalidated_at": quote.get("revalidated_at"),
        "copy_verification": file_records,
        "files": file_records,
    }


def _manifest_json_bytes(value: Mapping[str, Any]) -> bytes:
    def encode(item: Any) -> str:
        if item is None:
            return "null"
        if type(item) is bool:
            return "true" if item else "false"
        if type(item) is int:
            return str(item)
        if isinstance(item, Decimal):
            _require(item.is_finite())
            return str(item)
        if type(item) is str:
            return json.dumps(item, ensure_ascii=False, allow_nan=False)
        if type(item) in {list, tuple}:
            return "[" + ",".join(encode(child) for child in item) + "]"
        if isinstance(item, Mapping):
            _require(all(type(key) is str for key in item))
            return "{" + ",".join(
                json.dumps(key, ensure_ascii=False) + ":" + encode(item[key])
                for key in sorted(item)
            ) + "}"
        raise _ArchiveFailure

    return (encode(value) + "\n").encode("utf-8")


def _projection_node(value: Any) -> Any:
    """Return a typed canonical tree that supports exact Decimal values."""
    if value is None:
        return ["null"]
    if type(value) is bool:
        return ["boolean", value]
    if type(value) is int:
        return ["integer", str(value)]
    if isinstance(value, Decimal):
        _require(value.is_finite())
        decimal_tuple = value.as_tuple()
        return ["decimal", decimal_tuple.sign, "".join(str(item) for item in decimal_tuple.digits), decimal_tuple.exponent]
    if type(value) is str:
        return ["string", value]
    if type(value) is list:
        return ["array", [_projection_node(item) for item in value]]
    if isinstance(value, Mapping):
        _require(all(type(key) is str for key in value))
        return ["object", [[key, _projection_node(value[key])] for key in sorted(value)]]
    raise _ArchiveFailure


def _stage_fingerprint(plan: Mapping[str, Any], stage: Mapping[str, Any]) -> str:
    artifacts_by_id = {item["artifact_id"]: item for item in plan["artifacts"]}
    components_by_id = {item["component_id"]: item for item in plan["components"]}
    _require(
        len(artifacts_by_id) == len(plan["artifacts"])
        and len(components_by_id) == len(plan["components"])
    )
    input_ids = stage["input_artifact_ids"]
    output_ids = stage["output_artifact_ids"]
    referenced_ids = list(dict.fromkeys([*input_ids, *output_ids]))
    _require(all(item in artifacts_by_id for item in referenced_ids))
    projected_artifacts: list[dict[str, Any]] = []
    for artifact_id in referenced_ids:
        artifact_projection = dict(artifacts_by_id[artifact_id])
        if artifact_id in output_ids:
            # Output integrity is recorded from the bytes that were copied;
            # later filling plan hash/size metadata must remain compatible.
            artifact_projection.pop("sha256", None)
            artifact_projection.pop("size_bytes", None)
        projected_artifacts.append(artifact_projection)
    component_ids = stage["component_ids"]
    _require(all(item in components_by_id for item in component_ids))
    projection = {
        "plan_id": plan["plan_id"],
        "schema_version": plan["schema_version"],
        "archive": {
            "local_root_path": plan["archive"]["local_root_path"],
            "stage_directory_pattern": plan["archive"]["stage_directory_pattern"],
            "manifest_file": plan["archive"]["manifest_file"],
        },
        "stage": dict(stage),
        "artifacts": projected_artifacts,
        "components": [dict(components_by_id[item]) for item in component_ids],
    }
    canonical = json.dumps(
        _projection_node(projection),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _read_file_at(parent_fd: int, name: str, maximum: int) -> tuple[bytes, _FileSnapshot] | None:
    before = _lstat_at(parent_fd, name)
    if before is None:
        return None
    _require(stat.S_ISREG(before.st_mode))
    fd, snapshot = _open_regular_at(parent_fd, name)
    try:
        raw = _read_fd_bounded(fd, maximum)
        _require(len(raw) == snapshot.size and _snapshot(os.fstat(fd)) == snapshot)
        return raw, snapshot
    finally:
        os.close(fd)


def _acquire_manifest_lock(
    workspace_fd: int,
    workspace_name: str,
    workspace_identity: tuple[int, int],
    forbidden_identities: set[tuple[int, int]],
) -> tuple[int, int, tuple[tuple[int, int], ...], Any]:
    _require(
        hasattr(os, "O_NOFOLLOW")
        and hasattr(os, "geteuid")
        and os.open in os.supports_dir_fd
        and os.stat in os.supports_dir_fd
        and os.mkdir in os.supports_dir_fd
        and os.unlink in os.supports_dir_fd
        and os.link in os.supports_dir_fd
        and os.listdir in os.supports_fd
    )
    try:
        import fcntl
    except Exception:
        raise _ArchiveFailure from None
    opened = _open_directory_chain(workspace_fd, ("workspace", "media"), create=True)
    assert opened is not None
    media_fd, media_chain = opened
    lock_fd = -1
    locked = False
    try:
        _require(
            _path_chain_matches(workspace_name, workspace_identity, ("workspace", "media"), media_chain)
        )
        prior_lock_path = _lstat_at(media_fd, _MANIFEST_LOCK_NAME)
        _require(prior_lock_path is None or stat.S_ISREG(prior_lock_path.st_mode))
        lock_fd = os.open(
            _MANIFEST_LOCK_NAME,
            os.O_RDWR
            | os.O_CREAT
            | os.O_NOFOLLOW
            | getattr(os, "O_NONBLOCK", 0)
            | getattr(os, "O_CLOEXEC", 0),
            0o600,
            dir_fd=media_fd,
        )
        lock_info = os.fstat(lock_fd)
        lock_path_info = _lstat_at(media_fd, _MANIFEST_LOCK_NAME)
        _require(
            stat.S_ISREG(lock_info.st_mode)
            and lock_info.st_uid == os.geteuid()
            and (stat.S_IMODE(lock_info.st_mode) & 0o077) == 0
            and lock_path_info is not None
            and (
                prior_lock_path is None
                or (lock_info.st_dev, lock_info.st_ino)
                == (prior_lock_path.st_dev, prior_lock_path.st_ino)
            )
            and _same_snapshot(lock_info, lock_path_info)
            and (lock_info.st_dev, lock_info.st_ino) not in forbidden_identities
        )
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        locked = True
        _require(
            _path_chain_matches(workspace_name, workspace_identity, ("workspace", "media"), media_chain)
        )
        current_lock = _lstat_at(media_fd, _MANIFEST_LOCK_NAME)
        _require(
            current_lock is not None
            and _same_snapshot(os.fstat(lock_fd), current_lock)
            and (current_lock.st_dev, current_lock.st_ino) not in forbidden_identities
        )
        return media_fd, lock_fd, media_chain, fcntl
    except Exception:
        if locked:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            except OSError:
                pass
        if lock_fd >= 0:
            os.close(lock_fd)
        os.close(media_fd)
        raise


def _release_manifest_lock(media_fd: int, lock_fd: int, fcntl: Any) -> None:
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        for descriptor in (lock_fd, media_fd):
            try:
                os.close(descriptor)
            except OSError:
                pass


def _parse_manifest(raw: bytes) -> Any:
    try:
        return json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
            parse_float=Decimal,
        )
    except Exception:
        raise _ArchiveFailure from None


def _path_under(path: tuple[str, ...], parent: tuple[str, ...]) -> bool:
    return len(path) > len(parent) and path[: len(parent)] == parent


def _is_optional_string(value: Any) -> bool:
    return value is None or type(value) is str


def _is_utc_timestamp(value: Any) -> bool:
    if type(value) is not str or not value.endswith("Z"):
        return False
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00")
        offset = parsed.utcoffset()
        return parsed.tzinfo is not None and offset is not None and offset.total_seconds() == 0
    except (ValueError, OverflowError):
        return False


def _validate_manifest_and_files(
    value: Any,
    *,
    plan: Mapping[str, Any],
    manifest_file: str,
    workspace_fd: int,
    workspace_name: str,
    workspace_identity: tuple[int, int],
    forbidden_file_identities: set[tuple[int, int]] | None = None,
) -> dict[str, dict[str, Any]]:
    forbidden_files = forbidden_file_identities or set()
    _require(
        isinstance(value, Mapping)
        and set(value) == {
            "schema_version", "plan_id", "plan_schema_version", "manifest_file", "stages"
        }
        and value.get("schema_version") == _MANIFEST_VERSION
        and value.get("plan_id") == plan.get("plan_id")
        and value.get("plan_schema_version") == plan.get("schema_version")
        and value.get("manifest_file") == manifest_file
        and type(value.get("stages")) is list
        and len(value["stages"]) <= len(plan["stages"])
    )
    stages_by_id = {stage["stage_id"]: stage for stage in plan["stages"]}
    _require(len(stages_by_id) == len(plan["stages"]))
    recorded: dict[str, dict[str, Any]] = {}
    recorded_targets: set[str] = set()
    seen_artifacts: set[str] = set()
    seen_checkpoints: dict[str, str] = {}
    total_entries = 0
    for stage_record in value["stages"]:
        _require(
            isinstance(stage_record, Mapping)
            and set(stage_record) == {
                "plan_id", "schema_version", "stage_id", "archive_directory",
                "plan_snapshot_sha256", "stage_fingerprint_sha256", "artifact_ids", "artifacts",
                "relative_paths", "sizes", "sha256", "media_types", "formats", "parameters",
                "prompts", "component_versions", "licenses", "logs", "checkpoints", "created_at",
                "offer_id", "quote_id", "quoted_at", "valid_until", "revalidated_at",
                "copy_verification", "files",
            }
            and stage_record.get("plan_id") == plan.get("plan_id")
            and stage_record.get("schema_version") == plan.get("schema_version")
            and _id_string(stage_record.get("stage_id"))
            and stage_record["stage_id"] in stages_by_id
            and stage_record["stage_id"] not in recorded
            and type(stage_record.get("plan_snapshot_sha256")) is str
            and _SHA256_RE.fullmatch(stage_record["plan_snapshot_sha256"]) is not None
            and type(stage_record.get("stage_fingerprint_sha256")) is str
            and stage_record["stage_fingerprint_sha256"] == _stage_fingerprint(
                plan, stages_by_id[stage_record["stage_id"]]
            )
        )
        plan_stage = stages_by_id[stage_record["stage_id"]]
        _require(
            stage_record["archive_directory"] == plan_stage["archive_directory"]
            and type(stage_record["files"]) is list
            and bool(stage_record["files"])
            and len(stage_record["files"]) <= _MAX_ENTRIES
            and type(stage_record["artifact_ids"]) is list
            and stage_record["artifact_ids"] == plan_stage["output_artifact_ids"]
            and type(stage_record["artifacts"]) is list
            and type(stage_record["relative_paths"]) is list
            and type(stage_record["sizes"]) is list
            and type(stage_record["sha256"]) is list
            and type(stage_record["media_types"]) is list
            and type(stage_record["formats"]) is list
            and isinstance(stage_record["parameters"], Mapping)
            and stage_record["parameters"] == plan_stage["parameters"]
            and type(stage_record["prompts"]) is list
            and stage_record["prompts"] == plan_stage["prompts"]
            and type(stage_record["component_versions"]) is list
            and type(stage_record["licenses"]) is list
            and type(stage_record["logs"]) is list
            and type(stage_record["checkpoints"]) is list
            and len(stage_record["checkpoints"]) == len(plan_stage["checkpoints"])
            and _is_utc_timestamp(stage_record["created_at"])
            and all(_is_optional_string(stage_record[key]) for key in ("offer_id", "quote_id"))
            and all(
                _is_optional_string(stage_record[key])
                for key in ("quoted_at", "valid_until", "revalidated_at")
            )
            and type(stage_record["copy_verification"]) is list
            and stage_record["copy_verification"] == stage_record["files"]
        )
        artifacts_by_id = {item["artifact_id"]: item for item in plan["artifacts"]}
        components_by_id = {item["component_id"]: item for item in plan["components"]}
        checkpoints_by_id = {item["checkpoint_id"]: item for item in plan_stage["checkpoints"]}
        stage_artifacts = set(plan_stage["output_artifact_ids"])
        stage_checkpoints = set(checkpoints_by_id)
        artifact_coverage: set[str] = set()
        checkpoint_coverage: set[str] = set()
        stage_targets: set[str] = set()
        for file_record in stage_record["files"]:
            total_entries += 1
            _require(total_entries <= _MAX_ENTRIES)
            _require(
                isinstance(file_record, Mapping)
                and set(file_record) == {
                    "target_path", "artifact_ids", "checkpoint_ids", "size_bytes", "sha256", "copy_verified"
                }
                and type(file_record.get("target_path")) is str
                and type(file_record.get("artifact_ids")) is list
                and type(file_record.get("checkpoint_ids")) is list
                and type(file_record.get("size_bytes")) is int
                and file_record["size_bytes"] >= 0
                and type(file_record.get("sha256")) is str
                and _SHA256_RE.fullmatch(file_record["sha256"]) is not None
                and file_record.get("copy_verified") is True
                and bool(file_record["artifact_ids"] or file_record["checkpoint_ids"])
            )
            target_parts = _safe_relative_parts(file_record["target_path"])
            archive_parts = _safe_relative_parts(stage_record["archive_directory"])
            _require(_path_under(target_parts, archive_parts))
            _require(file_record["target_path"] not in recorded_targets and file_record["target_path"] not in stage_targets)
            stage_targets.add(file_record["target_path"])
            artifact_ids = file_record["artifact_ids"]
            checkpoint_ids = file_record["checkpoint_ids"]
            _require(
                all(_id_string(item) and item in stage_artifacts for item in artifact_ids)
                and len(set(artifact_ids)) == len(artifact_ids)
                and all(_id_string(item) and item in stage_checkpoints for item in checkpoint_ids)
                and len(set(checkpoint_ids)) == len(checkpoint_ids)
            )
            for artifact_id in artifact_ids:
                artifact = artifacts_by_id[artifact_id]
                _require(
                    type(artifact["local_path"]) is str
                    and artifact["local_path"] == file_record["target_path"]
                    and artifact_id not in seen_artifacts
                    and (
                        artifact.get("size_bytes") is None
                        or artifact.get("size_bytes") == file_record["size_bytes"]
                    )
                    and (
                        artifact.get("sha256") is None
                        or artifact.get("sha256") == file_record["sha256"]
                    )
                )
                artifact_coverage.add(artifact_id)
                seen_artifacts.add(artifact_id)
            for checkpoint_id in checkpoint_ids:
                checkpoint = checkpoints_by_id[checkpoint_id]
                checkpoint_parts = _safe_relative_parts(checkpoint["local_path"])
                _require(_path_under(target_parts, checkpoint_parts))
                previous_stage = seen_checkpoints.get(checkpoint_id)
                _require(previous_stage is None or previous_stage == stage_record["stage_id"])
                checkpoint_coverage.add(checkpoint_id)
                seen_checkpoints[checkpoint_id] = stage_record["stage_id"]
            opened_parent = _open_directory_chain(
                workspace_fd, target_parts[:-1], missing_ok=True
            )
            _require(opened_parent is not None)
            parent_fd, parent_chain = opened_parent
            try:
                _require(
                    _path_chain_matches(
                        workspace_name,
                        workspace_identity,
                        target_parts[:-1],
                        parent_chain,
                    )
                )
                actual_size, actual_hash, actual_snapshot = _hash_existing_target(
                    parent_fd, target_parts[-1], max_size=file_record["size_bytes"]
                )
                _require((actual_snapshot.device, actual_snapshot.inode) not in forbidden_files)
                _require(
                    _path_chain_matches(
                        workspace_name,
                        workspace_identity,
                        target_parts[:-1],
                        parent_chain,
                    )
                )
            finally:
                os.close(parent_fd)
            _require(actual_size == file_record["size_bytes"] and actual_hash == file_record["sha256"])
            recorded_targets.add(file_record["target_path"])
        _require(artifact_coverage == stage_artifacts and checkpoint_coverage == stage_checkpoints)
        file_records = stage_record["files"]
        relative_paths = [record["target_path"] for record in file_records]
        _require(relative_paths == sorted(relative_paths))
        _require(
            stage_record["relative_paths"] == relative_paths
            and stage_record["sizes"] == [record["size_bytes"] for record in file_records]
            and stage_record["sha256"] == [record["sha256"] for record in file_records]
        )
        file_by_artifact = {
            artifact_id: record
            for record in file_records
            for artifact_id in record["artifact_ids"]
        }
        expected_artifacts = [
            {
                "artifact_id": artifact_id,
                "relative_path": file_by_artifact[artifact_id]["target_path"],
                "size_bytes": file_by_artifact[artifact_id]["size_bytes"],
                "sha256": file_by_artifact[artifact_id]["sha256"],
                "media_type": artifacts_by_id[artifact_id]["media_type"],
                "format": artifacts_by_id[artifact_id]["format"],
            }
            for artifact_id in plan_stage["output_artifact_ids"]
        ]
        _require(
            stage_record["artifacts"] == expected_artifacts
            and stage_record["media_types"]
            == [artifacts_by_id[item]["media_type"] for item in plan_stage["output_artifact_ids"]]
            and stage_record["formats"]
            == [artifacts_by_id[item]["format"] for item in plan_stage["output_artifact_ids"]]
        )
        expected_components = [components_by_id[item] for item in plan_stage["component_ids"]]
        _require(
            stage_record["component_versions"]
            == [
                {"component_id": item["component_id"], "version": item.get("version")}
                for item in expected_components
            ]
            and stage_record["licenses"]
            == [
                {"component_id": item["component_id"], "license": item.get("license")}
                for item in expected_components
            ]
            and stage_record["logs"]
            == [
                {
                    "artifact_id": item["artifact_id"],
                    "relative_path": item["relative_path"],
                    "size_bytes": item["size_bytes"],
                    "sha256": item["sha256"],
                }
                for item in expected_artifacts
                if artifacts_by_id[item["artifact_id"]].get("kind") in {"log", "log_file"}
            ]
        )
        for checkpoint_record, checkpoint in zip(
            stage_record["checkpoints"], plan_stage["checkpoints"]
        ):
            _require(
                isinstance(checkpoint_record, Mapping)
                and set(checkpoint_record) == {
                    "checkpoint_id", "local_path", "reason", "source_path"
                }
                and checkpoint_record["checkpoint_id"] == checkpoint["checkpoint_id"]
                and checkpoint_record["local_path"] == checkpoint["local_path"]
                and checkpoint_record["reason"] == checkpoint["reason"]
            )
            _safe_relative_parts(checkpoint_record["source_path"])
        recorded[stage_record["stage_id"]] = dict(stage_record)
    return recorded


def _manifest_base(plan: Mapping[str, Any], manifest_file: str) -> dict[str, Any]:
    return {
        "schema_version": _MANIFEST_VERSION,
        "plan_id": plan["plan_id"],
        "plan_schema_version": plan["schema_version"],
        "manifest_file": manifest_file,
        "stages": [],
    }


def _publish_manifest(
    workspace_fd: int,
    workspace_name: str,
    workspace_identity: tuple[int, int],
    forbidden_identities: set[tuple[int, int]],
    manifest_name: str,
    plan: Mapping[str, Any],
    stage_record: dict[str, Any],
    media_fd: int,
    media_chain: tuple[tuple[int, int], ...],
) -> tuple[str, bool | None, str | None]:
    try:
        _require(
            _path_chain_matches(workspace_name, workspace_identity, ("workspace", "media"), media_chain)
        )
        existing = _read_file_at(media_fd, manifest_name, _MAX_MANIFEST_BYTES)
        if existing is None:
            manifest = _manifest_base(plan, manifest_name)
            existing_inode: tuple[int, int] | None = None
            existing_raw = None
        else:
            existing_raw, existing_snapshot = existing
            existing_inode = (existing_snapshot.device, existing_snapshot.inode)
            _require(existing_inode not in forbidden_identities)
            existing_value = _parse_manifest(existing_raw)
            _validate_manifest_schema(existing_value)
            existing_records = _validate_manifest_and_files(
                existing_value,
                plan=plan,
                manifest_file=manifest_name,
                workspace_fd=workspace_fd,
                workspace_name=workspace_name,
                workspace_identity=workspace_identity,
                forbidden_file_identities=forbidden_identities,
            )
            manifest = dict(existing_value)
            manifest["stages"] = [dict(record) for record in existing_value["stages"]]
            current_stage = existing_records.get(stage_record["stage_id"])
            if current_stage is not None:
                _require(
                    current_stage["stage_fingerprint_sha256"] == stage_record["stage_fingerprint_sha256"]
                    and current_stage["archive_directory"] == stage_record["archive_directory"]
                    and current_stage["files"] == stage_record["files"]
                )
                return "archived", False, hashlib.sha256(existing_raw).hexdigest()
        stage_ids = {row["stage_id"] for row in manifest["stages"]}
        _require(stage_record["stage_id"] not in stage_ids)
        manifest["stages"].append(stage_record)
        plan_order = {row["stage_id"]: index for index, row in enumerate(plan["stages"])}
        manifest["stages"].sort(key=lambda row: plan_order[row["stage_id"]])
        _validate_manifest_schema(manifest)
        _validate_manifest_and_files(
            manifest,
            plan=plan,
            manifest_file=manifest_name,
            workspace_fd=workspace_fd,
            workspace_name=workspace_name,
            workspace_identity=workspace_identity,
            forbidden_file_identities=forbidden_identities,
        )
        payload = _manifest_json_bytes(manifest)
        payload_sha256 = hashlib.sha256(payload).hexdigest()
        _require(len(payload) <= _MAX_MANIFEST_BYTES)
        temp_name = f".owow-manifest-{secrets.token_hex(16)}.tmp"
        temp_fd: int | None = None
        temp_identity: tuple[int, int] | None = None
        try:
            temp_fd = os.open(
                temp_name,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                0o600,
                dir_fd=media_fd,
            )
            temp_stat = os.fstat(temp_fd)
            _require(stat.S_ISREG(temp_stat.st_mode))
            temp_identity = (temp_stat.st_dev, temp_stat.st_ino)
            _write_all(temp_fd, payload)
            os.fsync(temp_fd)
            os.close(temp_fd)
            temp_fd = None
            _require(
                _path_chain_matches(workspace_name, workspace_identity, ("workspace", "media"), media_chain)
            )
            if existing_raw is None:
                try:
                    os.link(temp_name, manifest_name, src_dir_fd=media_fd, dst_dir_fd=media_fd, follow_symlinks=False)
                except FileExistsError:
                    concurrent = _read_file_at(media_fd, manifest_name, _MAX_MANIFEST_BYTES)
                    _require(concurrent is not None)
                    concurrent_raw, concurrent_snapshot = concurrent
                    _require((concurrent_snapshot.device, concurrent_snapshot.inode) not in forbidden_identities)
                    concurrent_value = _parse_manifest(concurrent_raw)
                    _validate_manifest_schema(concurrent_value)
                    concurrent_records = _validate_manifest_and_files(
                        concurrent_value,
                        plan=plan,
                        manifest_file=manifest_name,
                        workspace_fd=workspace_fd,
                        workspace_name=workspace_name,
                        workspace_identity=workspace_identity,
                        forbidden_file_identities=forbidden_identities,
                    )
                    current_stage = concurrent_records.get(stage_record["stage_id"])
                    if current_stage is not None:
                        _require(
                            current_stage["stage_fingerprint_sha256"] == stage_record["stage_fingerprint_sha256"]
                            and current_stage["archive_directory"] == stage_record["archive_directory"]
                            and current_stage["files"] == stage_record["files"]
                        )
                        return "archived", False, hashlib.sha256(concurrent_raw).hexdigest()
                    raise _ArchiveFailure
                except OSError:
                    try:
                        readback = _read_file_at(media_fd, manifest_name, _MAX_MANIFEST_BYTES)
                    except Exception:
                        return "indeterminate", None, None
                    if (
                        readback is not None
                        and readback[0] == payload
                        and (readback[1].device, readback[1].inode) == temp_identity
                    ):
                        if not _path_chain_matches(
                            workspace_name,
                            workspace_identity,
                            ("workspace", "media"),
                            media_chain,
                        ):
                            return "indeterminate", None, None
                        return "archived", True, payload_sha256
                    if readback is None:
                        raise _ArchiveFailure
                    return "indeterminate", None, None
            else:
                current = _read_file_at(media_fd, manifest_name, _MAX_MANIFEST_BYTES)
                _require(
                    current is not None
                    and (current[1].device, current[1].inode) == existing_inode
                    and current[0] == existing_raw
                )
                _require(
                    _path_chain_matches(workspace_name, workspace_identity, ("workspace", "media"), media_chain)
                )
                try:
                    os.replace(temp_name, manifest_name, src_dir_fd=media_fd, dst_dir_fd=media_fd)
                except OSError:
                    try:
                        readback = _read_file_at(media_fd, manifest_name, _MAX_MANIFEST_BYTES)
                    except Exception:
                        return "indeterminate", None, None
                    if (
                        readback is not None
                        and readback[0] == payload
                        and (readback[1].device, readback[1].inode) == temp_identity
                    ):
                        if not _path_chain_matches(
                            workspace_name,
                            workspace_identity,
                            ("workspace", "media"),
                            media_chain,
                        ):
                            return "indeterminate", None, None
                        temp_name = ""
                        return "archived", True, payload_sha256
                    if (
                        readback is not None
                        and readback[0] == existing_raw
                        and (readback[1].device, readback[1].inode) == existing_inode
                    ):
                        raise _ArchiveFailure
                    return "indeterminate", None, None
                temp_name = ""
            try:
                os.fsync(media_fd)
            except OSError:
                # The manifest link/rename is already atomic and its contents
                # were synced before publication; a directory fsync failure
                # must not turn a published success record into a blocked CLI
                # result.
                pass
            return "archived", True, payload_sha256
        finally:
            if temp_fd is not None:
                os.close(temp_fd)
            if temp_name:
                _unlink_if_owned(media_fd, temp_name, temp_identity)
    finally:
        pass


def _build_files(
    plan: Mapping[str, Any],
    stage: Mapping[str, Any],
    inventory: Mapping[str, Any],
    source_root_fd: int,
) -> tuple[list[_ArchiveFile], list[_DirectorySnapshot]]:
    artifact_sources = inventory["artifacts"]
    checkpoint_sources = inventory["checkpoints"]
    expected_artifact_ids = list(stage["output_artifact_ids"])
    expected_checkpoints = list(stage["checkpoints"])
    artifact_by_id = {artifact["artifact_id"]: artifact for artifact in plan["artifacts"]}
    _require(len(artifact_by_id) == len(plan["artifacts"]))
    artifact_inventory: dict[str, str] = {}
    for entry in artifact_sources:
        artifact_id = entry["artifact_id"]
        _require(artifact_id not in artifact_inventory)
        artifact_inventory[artifact_id] = entry["source_path"]
    checkpoint_inventory: dict[str, str] = {}
    for entry in checkpoint_sources:
        checkpoint_id = entry["checkpoint_id"]
        _require(checkpoint_id not in checkpoint_inventory)
        checkpoint_inventory[checkpoint_id] = entry["source_path"]
    _require(set(artifact_inventory) == set(expected_artifact_ids))
    plan_checkpoints: dict[str, Mapping[str, Any]] = {}
    for checkpoint in expected_checkpoints:
        checkpoint_id = checkpoint["checkpoint_id"]
        _require(checkpoint_id not in plan_checkpoints)
        plan_checkpoints[checkpoint_id] = checkpoint
    _require(set(checkpoint_inventory) == set(plan_checkpoints))

    archive_directory = stage["archive_directory"]
    archive_parts = _safe_relative_parts(archive_directory)
    _require(_ARCHIVE_DIRECTORY_RE.fullmatch(archive_directory) is not None)
    files_by_target: dict[str, _ArchiveFile] = {}
    checkpoint_directories: list[_DirectorySnapshot] = []
    entry_counter = [0]
    for artifact_id, source_path in artifact_inventory.items():
        artifact = artifact_by_id.get(artifact_id)
        _require(
            isinstance(artifact, Mapping)
            and artifact.get("produced_by_stage") == stage["stage_id"]
            and type(artifact.get("local_path")) is str
        )
        source_parts = _safe_relative_parts(source_path)
        target_parts = _safe_relative_parts(artifact["local_path"])
        _require(_path_under(target_parts, archive_parts))
        snapshot = _source_file_snapshot(source_root_fd, source_parts)
        candidate = _ArchiveFile(
            source_parts,
            source_path,
            target_parts,
            artifact["local_path"],
            snapshot,
            artifact_ids={artifact_id},
            expected_size=artifact.get("size_bytes"),
            expected_sha256=artifact.get("sha256"),
        )
        _add_planned_file(files_by_target, candidate)
        entry_counter[0] += 1
        _require(entry_counter[0] <= _MAX_ENTRIES)

    for checkpoint_id, source_path in checkpoint_inventory.items():
        checkpoint = plan_checkpoints[checkpoint_id]
        source_parts = _safe_relative_parts(source_path)
        target_directory = _safe_relative_parts(checkpoint["local_path"])
        _require(_path_under(target_directory, archive_parts) or target_directory == archive_parts)
        source_stat, source_fd = _stat_path_at(source_root_fd, source_parts)
        if stat.S_ISREG(source_stat.st_mode):
            assert source_fd is not None
            os.close(source_fd)
            target_parts = target_directory + (_checkpoint_file_name(checkpoint_id),)
            candidate = _ArchiveFile(
                source_parts,
                source_path,
                target_parts,
                "/".join(target_parts),
                _snapshot(source_stat),
                checkpoint_ids={checkpoint_id},
            )
            _add_planned_file(files_by_target, candidate)
            entry_counter[0] += 1
            _require(entry_counter[0] <= _MAX_ENTRIES)
        else:
            _require(stat.S_ISDIR(source_stat.st_mode))
            assert source_fd is not None
            os.close(source_fd)
            before_count = len(files_by_target)
            tree_files: list[_ArchiveFile] = []
            _walk_checkpoint_directory(
                source_root_fd,
                source_parts,
                target_directory,
                checkpoint_id,
                tree_files,
                entry_counter,
                checkpoint_directories,
                _snapshot(source_stat),
            )
            _require(bool(tree_files))
            for candidate in tree_files:
                _add_planned_file(files_by_target, candidate)
            _require(len(files_by_target) >= before_count)

    targets = set(files_by_target)
    for target in targets:
        parts = target.split("/")
        _require(all("/".join(parts[:index]) not in targets for index in range(1, len(parts))))
    return list(files_by_target.values()), checkpoint_directories


def _validate_plan_selection(plan: Any, plan_id: str, stage_id: str) -> Mapping[str, Any]:
    _require(isinstance(plan, Mapping) and plan.get("plan_id") == plan_id)
    _require(
        type(plan.get("stages")) is list
        and type(plan.get("artifacts")) is list
        and type(plan.get("components")) is list
    )
    stages = plan["stages"]
    _require(0 < len(stages) <= _MAX_ENTRIES)
    stages_by_id: dict[str, Mapping[str, Any]] = {}
    archive_paths: set[str] = set()
    checkpoint_ids: set[str] = set()
    checkpoint_paths: set[str] = set()
    output_owner: dict[str, str] = {}
    for index, item in enumerate(stages, start=1):
        _require(isinstance(item, Mapping) and _id_string(item.get("stage_id")))
        current_stage_id = item["stage_id"]
        archive_directory = item.get("archive_directory")
        archive_match = _ARCHIVE_DIRECTORY_RE.fullmatch(archive_directory) if type(archive_directory) is str else None
        _require(
            current_stage_id not in stages_by_id
            and archive_match is not None
            and int(archive_match.group("sequence")) == index
            and archive_directory not in archive_paths
        )
        stages_by_id[current_stage_id] = item
        archive_paths.add(archive_directory)
        outputs = item.get("output_artifact_ids")
        inputs = item.get("input_artifact_ids")
        dependencies = item.get("depends_on")
        components = item.get("component_ids")
        checkpoints = item.get("checkpoints")
        _require(
            type(outputs) is list
            and type(inputs) is list
            and type(dependencies) is list
            and type(components) is list
            and type(checkpoints) is list
            and len(set(outputs)) == len(outputs)
            and len(checkpoints) <= _MAX_ENTRIES
        )
        for artifact_id in outputs:
            _require(_id_string(artifact_id) and artifact_id not in output_owner)
            output_owner[artifact_id] = current_stage_id
        for checkpoint in checkpoints:
            _require(isinstance(checkpoint, Mapping) and _id_string(checkpoint.get("checkpoint_id")))
            checkpoint_id = checkpoint["checkpoint_id"]
            checkpoint_path = checkpoint.get("local_path")
            checkpoint_parts = _safe_relative_parts(checkpoint_path)
            archive_parts = _safe_relative_parts(archive_directory)
            _require(
                checkpoint_id not in checkpoint_ids
                and (checkpoint_parts == archive_parts or _path_under(checkpoint_parts, archive_parts))
                and checkpoint_path not in checkpoint_paths
            )
            checkpoint_ids.add(checkpoint_id)
            checkpoint_paths.add(checkpoint_path)
    _require(stage_id in stages_by_id)
    indegree = {current_stage_id: 0 for current_stage_id in stages_by_id}
    dependents: dict[str, list[str]] = {current_stage_id: [] for current_stage_id in stages_by_id}
    for item in stages:
        _require(
            all(
                _id_string(dependency)
                and dependency in stages_by_id
                and dependency != item["stage_id"]
                for dependency in item["depends_on"]
            )
        )
        indegree[item["stage_id"]] = len(item["depends_on"])
        for dependency in item["depends_on"]:
            dependents[dependency].append(item["stage_id"])
    ready = deque(current_stage_id for current_stage_id, count in indegree.items() if count == 0)
    visited = 0
    while ready:
        current_stage_id = ready.popleft()
        visited += 1
        for dependent in dependents[current_stage_id]:
            indegree[dependent] -= 1
            if indegree[dependent] == 0:
                ready.append(dependent)
    _require(visited == len(stages_by_id))
    stage = stages_by_id[stage_id]
    archive = plan.get("archive")
    _require(
        isinstance(archive, Mapping)
        and archive.get("local_root_path") == "workspace/media"
        and archive.get("stage_directory_pattern") == "workspace/media/NN_<stage>"
        and type(archive.get("manifest_file")) is str
        and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", archive["manifest_file"]) is not None
        and type(archive.get("manifest_fields")) is list
        and _MANIFEST_FIELDS.issubset(set(archive["manifest_fields"]))
    )
    artifact_ids = [artifact.get("artifact_id") for artifact in plan["artifacts"] if isinstance(artifact, Mapping)]
    _require(
        len(artifact_ids) == len(plan["artifacts"])
        and all(_id_string(artifact_id) for artifact_id in artifact_ids)
        and len(set(artifact_ids)) == len(artifact_ids)
    )
    artifacts_by_id = {artifact["artifact_id"]: artifact for artifact in plan["artifacts"]}
    component_ids = [component.get("component_id") for component in plan["components"] if isinstance(component, Mapping)]
    _require(
        len(component_ids) == len(plan["components"])
        and all(_id_string(component_id) for component_id in component_ids)
        and len(set(component_ids)) == len(component_ids)
    )
    components_by_id = set(component_ids)
    output_paths: set[str] = set()
    for item in stages:
        for artifact_id in item["input_artifact_ids"]:
            _require(_id_string(artifact_id) and artifact_id in artifacts_by_id)
        for component_id in item["component_ids"]:
            _require(_id_string(component_id) and component_id in components_by_id)
        for artifact_id in item["output_artifact_ids"]:
            artifact = artifacts_by_id.get(artifact_id)
            _require(isinstance(artifact, Mapping) and artifact.get("produced_by_stage") == item["stage_id"])
            local_path = artifact.get("local_path")
            _require(type(local_path) is str)
            local_parts = _safe_relative_parts(local_path)
            archive_parts = _safe_relative_parts(item["archive_directory"])
            _require(_path_under(local_parts, archive_parts) and local_path not in output_paths)
            _require(
                all(
                    not _path_under(local_parts, _safe_relative_parts(existing))
                    and not _path_under(_safe_relative_parts(existing), local_parts)
                    for existing in output_paths
                )
            )
            output_paths.add(local_path)
    for artifact in plan["artifacts"]:
        producer = artifact.get("produced_by_stage")
        artifact_id = artifact["artifact_id"]
        if producer is not None:
            _require(
                producer in stages_by_id
                and output_owner.get(artifact_id) == producer
            )
        _require(
            artifact_id not in output_owner or artifact.get("produced_by_stage") == output_owner[artifact_id]
        )
        local_path = artifact.get("local_path")
        if local_path is not None:
            artifact_parts = _safe_relative_parts(local_path)
            _require(all(local_path != cp_path for cp_path in checkpoint_paths))
            if artifact_id in output_owner:
                _require(_path_under(artifact_parts, _safe_relative_parts(stages_by_id[output_owner[artifact_id]]["archive_directory"])))
    return stage


def archive_remote_stage(
    *,
    plan_path: str | os.PathLike[str],
    stage_id: str,
    source_dir: str | os.PathLike[str],
    inventory_path: str | os.PathLike[str],
    workspace_root: str | os.PathLike[str],
    project_dir: str | os.PathLike[str],
    max_total_bytes: int,
) -> dict[str, Any]:
    """Copy one plan-declared stage into `workspace/media` without clobbering."""
    try:
        _require(_id_string(stage_id) and type(max_total_bytes) is int and max_total_bytes > 0)
        plan, raw_plan, plan_snapshot, plan_file_path = _read_json_path(plan_path, _MAX_PLAN_BYTES)
        inventory, raw_inventory, inventory_snapshot, inventory_file_path = _read_json_path(
            inventory_path, _MAX_INVENTORY_BYTES
        )
        input_identities = {
            (plan_snapshot.device, plan_snapshot.inode),
            (inventory_snapshot.device, inventory_snapshot.inode),
        }
        _require(len(input_identities) == 2)
        _validate_plan_schema(plan)
        _validate_inventory_schema(inventory)
        _require(inventory.get("stage_id") == stage_id and inventory.get("plan_id") == plan.get("plan_id"))
        stage = _validate_plan_selection(plan, inventory["plan_id"], stage_id)
        source_root_fd, source_root_name = _open_absolute_directory(source_dir)
        try:
            workspace_fd, workspace_name = _open_absolute_directory(workspace_root)
        except Exception:
            os.close(source_root_fd)
            raise
        source_root_info = os.fstat(source_root_fd)
        workspace_root_info = os.fstat(workspace_fd)
        source_root_identity = (source_root_info.st_dev, source_root_info.st_ino)
        workspace_identity = (workspace_root_info.st_dev, workspace_root_info.st_ino)
        media_lock_fd = -1
        lock_fd = -1
        lock_module = None
        try:
            _validate_project_location(
                project_dir, workspace_fd, workspace_name, workspace_identity
            )
            media_path = os.path.join(workspace_name, "workspace", "media")
            _require(not _paths_overlap(source_root_name, media_path))
            manifest_name = plan["archive"]["manifest_file"]
            global_manifest_path = os.path.join("workspace", "media", manifest_name)
            global_manifest_absolute = _target_absolute(workspace_name, ("workspace", "media", manifest_name))
            lock_path_absolute = _target_absolute(
                workspace_name, ("workspace", "media", _MANIFEST_LOCK_NAME)
            )
            _require(
                not _paths_overlap(global_manifest_absolute, plan_file_path)
                and not _paths_overlap(global_manifest_absolute, inventory_file_path)
                and not _paths_overlap(lock_path_absolute, plan_file_path)
                and not _paths_overlap(lock_path_absolute, inventory_file_path)
            )
            _require(_path_still_same(source_root_name, source_root_identity))
            _require(_path_still_same(workspace_name, workspace_identity))

            files, checkpoint_directories = _build_files(plan, stage, inventory, source_root_fd)
            _require(len(files) <= _MAX_ENTRIES and bool(files))
            for planned in files:
                target_absolute = _target_absolute(workspace_name, planned.target_parts)
                _require(
                    not _paths_overlap(target_absolute, plan_file_path)
                    and not _paths_overlap(target_absolute, inventory_file_path)
                )
            _require(global_manifest_path not in {item.target_path for item in files})
            total_bytes = sum(item.snapshot.size for item in files)
            _require(total_bytes <= max_total_bytes)

            source_hash_cache: dict[str, tuple[int, str]] = {}
            source_identities: set[tuple[int, int]] = set(input_identities)
            for planned in files:
                _capture_source_parent_chain(source_root_fd, planned)
                cached = source_hash_cache.get(planned.source_path)
                if cached is None:
                    _hash_source(
                        source_root_fd,
                        source_root_name,
                        source_root_identity,
                        planned,
                    )
                    source_hash_cache[planned.source_path] = (planned.size_bytes, planned.sha256)
                else:
                    _require(
                        planned.snapshot.size == cached[0]
                        and _source_path_matches(
                            source_root_fd,
                            source_root_name,
                            source_root_identity,
                            planned,
                        )
                    )
                    planned.size_bytes, planned.sha256 = cached
                source_identities.add((planned.snapshot.device, planned.snapshot.inode))
                if planned.expected_size is not None:
                    _require(
                        _nonnegative_json_integer(planned.expected_size)
                        and planned.size_bytes == planned.expected_size
                    )
                if planned.expected_sha256 is not None:
                    _require(type(planned.expected_sha256) is str and planned.sha256 == planned.expected_sha256)
                source_absolute = _source_absolute(source_root_name, planned.source_parts)
                target_absolute = _target_absolute(workspace_name, planned.target_parts)
                _require(not _paths_overlap(source_absolute, target_absolute))
            for planned in files:
                _require(
                    _source_path_matches(
                        source_root_fd, source_root_name, source_root_identity, planned
                    )
                )

            _require(_path_still_same(source_root_name, source_root_identity))
            _verify_checkpoint_directories(
                source_root_fd,
                source_root_name,
                source_root_identity,
                checkpoint_directories,
            )
            _verify_existing_files(
                workspace_fd,
                files,
                source_identities,
                workspace_name,
                workspace_identity,
            )
            media_lock_fd, lock_fd, media_chain, lock_module = _acquire_manifest_lock(
                workspace_fd,
                workspace_name,
                workspace_identity,
                source_identities,
            )
            media_info = os.fstat(media_lock_fd)
            workspace_dir_opened = _open_directory_chain(workspace_fd, ("workspace",))
            assert workspace_dir_opened is not None
            workspace_dir_fd, _ = workspace_dir_opened
            try:
                workspace_dir_info = os.fstat(workspace_dir_fd)
            finally:
                os.close(workspace_dir_fd)
            _require(
                (media_info.st_dev, media_info.st_ino) != source_root_identity
                and (workspace_dir_info.st_dev, workspace_dir_info.st_ino) != source_root_identity
            )
            existing = _read_file_at(media_lock_fd, manifest_name, _MAX_MANIFEST_BYTES)
            if existing is not None:
                _require((existing[1].device, existing[1].inode) not in source_identities)
                existing_value = _parse_manifest(existing[0])
                _validate_manifest_schema(existing_value)
                existing_records = _validate_manifest_and_files(
                    existing_value,
                    plan=plan,
                    manifest_file=manifest_name,
                    workspace_fd=workspace_fd,
                    workspace_name=workspace_name,
                    workspace_identity=workspace_identity,
                    forbidden_file_identities=source_identities,
                )
                current_stage = existing_records.get(stage_id)
                if current_stage is not None:
                    _require(
                        current_stage["stage_fingerprint_sha256"] == _stage_fingerprint(plan, stage)
                        and current_stage["archive_directory"] == stage["archive_directory"]
                    )
            copied_bytes = [0]
            for planned in sorted(files, key=lambda row: row.target_path):
                _require(_path_still_same(source_root_name, source_root_identity))
                _copy_file_no_clobber(
                    source_root_fd,
                    source_root_name,
                    source_root_identity,
                    workspace_fd,
                    workspace_name,
                    workspace_identity,
                    planned,
                    source_identities,
                    copied_bytes,
                    max_total_bytes,
                )
            _verify_checkpoint_directories(
                source_root_fd,
                source_root_name,
                source_root_identity,
                checkpoint_directories,
            )
            _require(_path_still_same(source_root_name, source_root_identity))
            _verify_archived_files(workspace_fd, workspace_name, workspace_identity, files)
            for planned in files:
                _require(
                    _source_path_matches(
                        source_root_fd, source_root_name, source_root_identity, planned
                    )
                )

            current_plan, current_plan_raw, current_plan_snapshot, current_plan_path = _read_json_path(
                plan_path, _MAX_PLAN_BYTES
            )
            current_inventory, current_inventory_raw, current_inventory_snapshot, current_inventory_path = _read_json_path(
                inventory_path, _MAX_INVENTORY_BYTES
            )
            _require(
                current_plan_raw == raw_plan
                and current_inventory_raw == raw_inventory
                and (current_plan_snapshot.device, current_plan_snapshot.inode)
                == (plan_snapshot.device, plan_snapshot.inode)
                and (current_inventory_snapshot.device, current_inventory_snapshot.inode)
                == (inventory_snapshot.device, inventory_snapshot.inode)
                and current_plan_path == plan_file_path
                and current_inventory_path == inventory_file_path
                and current_plan == plan
                and current_inventory == inventory
            )
            _verify_checkpoint_directories(
                source_root_fd,
                source_root_name,
                source_root_identity,
                checkpoint_directories,
            )
            _verify_archived_files(workspace_fd, workspace_name, workspace_identity, files)
            for planned in files:
                _require(
                    _source_path_matches(
                        source_root_fd, source_root_name, source_root_identity, planned
                    )
                )
            plan_hash = hashlib.sha256(raw_plan).hexdigest()
            current_stage = _stage_record(plan, stage, plan_hash, files, inventory)
            publication_status, manifest_created, manifest_hash = _publish_manifest(
                workspace_fd,
                workspace_name,
                workspace_identity,
                source_identities,
                manifest_name,
                plan,
                current_stage,
                media_lock_fd,
                media_chain,
            )
            return {
                "status": publication_status,
                "plan_id": plan["plan_id"],
                "stage_id": stage_id,
                "manifest_file": manifest_name,
                "manifest_sha256": manifest_hash,
                "output_count": len(files),
                "output_bytes": total_bytes,
                "output_written": manifest_created,
            }
        finally:
            if media_lock_fd >= 0 and lock_fd >= 0 and lock_module is not None:
                _release_manifest_lock(media_lock_fd, lock_fd, lock_module)
            for descriptor in (source_root_fd, workspace_fd):
                try:
                    os.close(descriptor)
                except OSError:
                    pass
    except Exception:
        raise RuntimeError("L'import local du stage est bloqué; les fichiers déjà vérifiés sont conservés.") from None
