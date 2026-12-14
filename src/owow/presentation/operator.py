"""Pure, secret-safe formatting for structured OWOW operator reports.

This module accepts metadata already obtained by its caller. It has no
dependency on the CLI, runtime, storage, filesystem, or plugin loader.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sized
from itertools import islice
from typing import Any


_STATUS_LABELS = {
    "ready": "prêt",
    "succeeded": "terminé",
    "blocked": "bloqué",
    "failed": "échoué",
    "running": "en cours",
    "paused": "en pause",
    "awaiting_approval": "en attente d'approbation",
    "skipped_cache": "ignoré : résultat du cache réutilisé",
    "stale": "obsolète",
    "not_started": "pas démarré",
}
_HIDDEN_KEY_PARTS = (
    "secret",
    "password",
    "credential",
    "token",
    "api_key",
    "private_key",
    "parameter",
    "payload",
    "content",
    "raw_data",
)
_SAFE_METADATA_KEYS = {
    "adapter_id",
    "adapter_version",
    "approval_digest",
    "artifact_id",
    "available",
    "cached_from_run_id",
    "cache_key_sha256",
    "capabilities",
    "code_fingerprint",
    "consent_digest",
    "contract_id",
    "contract_version",
    "currency",
    "dependency_versions",
    "declared_estimated_seconds",
    "declared_minimum_memory_mb",
    "declared_timeout_seconds",
    "direction",
    "estimated_peak_memory_mb",
    "estimated_seconds",
    "external_cost_minor_units",
    "fingerprint_sha256",
    "format",
    "formats",
    "gpu_enforcement",
    "id",
    "implementation_available",
    "inverse_contract_id",
    "kind",
    "loss_profile",
    "losses",
    "max_input_bytes_per_artifact",
    "max_output_bytes_per_artifact",
    "max_output_chunk_bytes",
    "max_output_chunks_per_step",
    "max_output_streams_per_step",
    "max_total_input_bytes_per_step",
    "max_total_output_bytes_per_plan",
    "max_total_output_bytes_per_step",
    "media_type",
    "memory_enforcement",
    "minimum_memory_mb",
    "optional",
    "origin",
    "output_artifact_ids",
    "partial_output_artifact_ids",
    "owner",
    "peak_memory_mb",
    "plugin_fingerprint",
    "plugin_id",
    "plugin_version",
    "plan_sha256",
    "package_file_count",
    "package_source_bytes",
    "package_source_sha256",
    "reversible",
    "outputs_final",
    "retryable",
    "manifest_sha256",
    "entrypoint_sha256",
    "sha256",
    "source_artifact_ids",
    "source_run_id",
    "sources",
    "state",
    "state_sha256",
    "status",
    "transform_run_id",
    "type",
    "version",
    "cpu_enforcement",
    "cpu_estimate_status",
    "timeout_enforcement",
    "paused_at_sequence",
    "run_id",
    "size_bytes",
}
_LIMIT_LABELS = {
    "max_input_bytes_per_artifact": "entrée par artefact (octets)",
    "max_total_input_bytes_per_step": "entrée totale par étape (octets)",
    "max_output_bytes_per_artifact": "sortie par artefact (octets)",
    "max_total_output_bytes_per_step": "sortie totale par étape (octets)",
    "max_total_output_bytes_per_plan": "sortie totale par plan (octets)",
    "max_output_chunk_bytes": "chunk de sortie (octets)",
    "max_output_streams_per_step": "flux de sortie par étape",
    "max_output_chunks_per_step": "chunks de sortie par étape",
    "chunk_size_bytes": "chunk de lecture (octets)",
    "max_input_bytes_per_step": "entrée par étape (octets)",
}


def _get(value: object, key: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(key, default)
    return getattr(value, key, default)


def _first(value: object, *keys: str, default: Any = None) -> Any:
    for key in keys:
        candidate = _get(value, key)
        if candidate is not None and candidate != "":
            return candidate
    return default


def _items(value: object) -> list[object]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, Iterable) and not isinstance(value, Mapping):
        return list(value)
    return [value]


def _bounded_items(value: object, *, limit: int = 20) -> tuple[list[object], bool]:
    """Return a bounded preview and whether an additional item exists."""

    if value is None:
        return [], False
    if isinstance(value, str):
        return [value], False
    if isinstance(value, Iterable) and not isinstance(value, Mapping):
        items = list(islice(iter(value), limit + 1))
        return items[:limit], len(items) > limit
    return [value], False


def _bounded_item_count(value: object, *, limit: int = 20) -> str:
    """Count Sized values exactly and cap consumption of other iterables."""

    if value is None:
        return "0"
    if isinstance(value, str):
        return "1"
    if isinstance(value, Mapping) or not isinstance(value, Iterable):
        return "1"
    if isinstance(value, Sized):
        return str(len(value))
    items, truncated = _bounded_items(value, limit=limit)
    count = len(items)
    return f"{count}+" if truncated else str(count)


def _text(value: object, default: str = "inconnu") -> str:
    if value is None:
        return default
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "[contenu binaire non affiché]"
    return str(getattr(value, "value", value))


def _is_hidden_key(key: object) -> bool:
    normalized = str(key).casefold().replace("-", "_")
    return any(part in normalized for part in _HIDDEN_KEY_PARTS)


def _safe_detail(value: object, *, depth: int = 0) -> str:
    """Render an allowlist of metadata keys, never arbitrary report text."""

    if depth >= 4:
        return "…"
    if isinstance(value, Mapping):
        parts = []
        for index, (key, item) in enumerate(value.items()):
            if index >= 20:
                parts.append("…")
                break
            key_text = str(key)
            if _is_hidden_key(key_text) or key_text not in _SAFE_METADATA_KEYS:
                continue
            if key_text == "losses":
                parts.append(f"losses_count={_bounded_item_count(item)}")
                continue
            rendered = (
                _format_format_ids(item)
                if key_text in {"format", "formats", "media_type"}
                else _safe_detail(item, depth=depth + 1)
            )
            parts.append(f"{key_text}={rendered}")
        return "; ".join(parts) if parts else "(aucune métadonnée affichable)"
    if isinstance(value, (list, tuple, set, frozenset)):
        values, truncated = _bounded_items(value)
        rendered = [_safe_detail(item, depth=depth + 1) for item in values]
        if truncated:
            rendered.append("…")
        return ", ".join(rendered)
    if isinstance(value, str):
        return _safe_token(value)
    if isinstance(value, (bool, int, float)):
        return _text(value)
    return "(valeur omise)"


def _safe_token(value: object) -> str:
    text = _text(value)
    if (
        not text
        or len(text) > 256
        or any(character.isspace() for character in text)
        or any(ord(character) < 32 for character in text)
            or "/" in text
            or "\\" in text
        or text.startswith(("/", "\\"))
        or text.casefold().startswith(("file:", "http:", "https:"))
        or "://" in text
    ):
        return "[omis]"
    return text


def _safe_format_id(value: object) -> str:
    text = _text(value)
    if len(text) > 200 or any(character.isspace() for character in text) or "://" in text:
        return "[omis]"
    parts = text.split("/")
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.+_-"
    if len(parts) > 2 or any(not part or part in {".", ".."} for part in parts):
        return "[omis]"
    if any(any(character not in allowed for character in part) for part in parts):
        return "[omis]"
    return text


def _format_format_ids(value: object) -> str:
    values, truncated = _bounded_items(value)
    formats = [_safe_format_id(item) for item in values]
    visible = [item for item in formats if item != "[omis]"]
    if truncated:
        visible.append("…")
    if visible:
        return ", ".join(visible)
    return "(formats omis), …" if truncated else "(formats omis)"


def _safe_package_name(value: object) -> str:
    text = _text(value)
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
    if not text or len(text) > 160 or any(character not in allowed for character in text):
        return "[omis]"
    return text


def _safe_digest(value: object) -> str:
    text = _text(value)
    if len(text) == 64 and all(character in "0123456789abcdefABCDEF" for character in text):
        return text.lower()
    return "[empreinte omise]"


def _safe_entrypoint(value: object) -> str:
    text = _text(value)
    module, separator, attribute = text.partition(":")
    identifiers = module.split(".") + attribute.split(".")
    if (
        not separator
        or not module
        or not attribute
        or any(not part.isidentifier() for part in identifiers)
    ):
        return "[entrypoint omis]"
    return text


def _status(value: object) -> str:
    raw = _safe_token(value)
    return _STATUS_LABELS.get(raw, raw)


def _format_operation(operation: object) -> list[str]:
    operation_id = _first(operation, "operation_id", "contract_id", "id", default="opération")
    direction = _first(operation, "direction", default=_get(_get(operation, "contract"), "direction"))
    available = _first(operation, "implementation_available", "available")
    line = f"- {_safe_token(operation_id)}"
    if direction is not None:
        line += f" ({_safe_token(direction)})"
    if available is not None:
        line += "; " + ("implémentation déclarée disponible" if available else "implémentation indisponible")
    lines = [line]
    formats = _get(operation, "formats")
    if formats:
        lines.append("  formats : " + _format_format_ids(formats))
    capabilities = _get(operation, "capabilities")
    if capabilities:
        lines.append("  capacités : " + _safe_detail(capabilities))
    dependencies = _first(operation, "dependencies", "requirements")
    if dependencies:
        lines.append("  dépendances : " + _format_dependencies(dependencies))
    contract = _get(operation, "contract", operation)
    cost = _first(operation, "cost_profile", default=_get(contract, "cost_profile"))
    if cost:
        lines.append(f"  coût déclaré : {_safe_detail(cost)}")
    reversibility = _first(operation, "reversibility", default=_get(contract, "reversibility"))
    if reversibility:
        lines.append(f"  réversibilité/pertes : {_safe_detail(reversibility)}")
    return lines


def _format_plugin(plugin: object) -> list[str]:
    identity = _first(plugin, "adapter_id", "plugin_id", "id", default="plugin inconnu")
    version = _get(plugin, "version")
    line = f"- {_safe_token(identity)}"
    if version is not None:
        line += f" v{_safe_token(version)}"
    lines = [line]
    for label, keys in (
        ("entrypoint", ("entrypoint",)),
        ("fingerprint", ("fingerprint_sha256", "code_fingerprint", "package_fingerprint", "fingerprint")),
        ("formats", ("formats",)),
        ("capacités", ("capabilities",)),
        ("digest de consentement", ("consent_digest",)),
    ):
        value = _first(plugin, *keys)
        if value is not None:
            if label == "entrypoint":
                lines.append(f"  {label} : {_safe_entrypoint(value)}")
            elif label == "fingerprint":
                lines.append(f"  {label} : {_safe_digest(value)}")
            elif label == "digest de consentement":
                lines.append(f"  {label} : {_safe_digest(value)}")
            elif label == "formats":
                lines.append(f"  {label} : {_format_format_ids(value)}")
            else:
                lines.append(f"  {label} : {_safe_detail(value)}")
    manifest_sha = _get(plugin, "manifest_sha256")
    entrypoint_sha = _get(plugin, "entrypoint_sha256")
    package_sha = _get(plugin, "package_source_sha256")
    package_file_count = _get(plugin, "package_file_count")
    package_source_bytes = _get(plugin, "package_source_bytes")
    if manifest_sha is not None:
        lines.append(f"  manifeste SHA-256 : {_safe_digest(manifest_sha)}")
    if entrypoint_sha is not None:
        lines.append(f"  entrypoint SHA-256 : {_safe_digest(entrypoint_sha)}")
    if package_sha is not None:
        source_line = f"  package SHA-256 : {_safe_digest(package_sha)}"
        if package_file_count is not None:
            source_line += f"; fichiers={_safe_token(package_file_count)}"
        if package_source_bytes is not None:
            source_line += f"; octets={_safe_token(package_source_bytes)}"
        lines.append(source_line)
    dependency_versions = _get(plugin, "dependency_versions")
    if dependency_versions:
        lines.append("  versions des dépendances : " + _format_dependencies(dependency_versions))
    dependencies = _first(plugin, "dependencies", "requirements")
    if dependencies:
        lines.append("  dépendances déclarées : " + _format_dependencies(dependencies))
    active = _first(plugin, "active", "activated", "enabled")
    if active is not None:
        lines.append("  activation : " + ("active" if active else "inactive"))
    operations = _items(_first(plugin, "operations", "adapter_operations", default=[]))
    activated_operations = _items(_get(plugin, "activated_operations"))
    if activated_operations:
        lines.append("  opérations activées : " + _safe_detail(activated_operations))
    if operations:
        lines.append("  opérations :")
        for operation in operations:
            lines.extend("  " + item for item in _format_operation(operation))
    return lines


def _format_fingerprint(fingerprint: object) -> list[str]:
    lines = []
    for label, keys in (
        ("fingerprint SHA-256", ("fingerprint_sha256",)),
        ("manifeste SHA-256", ("manifest_sha256",)),
        ("entrypoint SHA-256", ("entrypoint_sha256",)),
        ("package SHA-256", ("package_source_sha256",)),
        ("digest de consentement", ("consent_digest",)),
    ):
        value = _first(fingerprint, *keys)
        if value is not None:
            lines.append(f"- {label} : {_safe_digest(value)}")
    file_count = _get(fingerprint, "package_file_count")
    source_bytes = _get(fingerprint, "package_source_bytes")
    if file_count is not None or source_bytes is not None:
        details = []
        if file_count is not None:
            details.append(f"fichiers={_safe_token(file_count)}")
        if source_bytes is not None:
            details.append(f"octets={_safe_token(source_bytes)}")
        lines.append("- package : " + "; ".join(details))
    dependency_versions = _get(fingerprint, "dependency_versions")
    if dependency_versions:
        lines.append("- versions des dépendances : " + _format_dependencies(dependency_versions))
    return lines


def _format_planned_ids(mapping: object) -> list[str]:
    if not isinstance(mapping, Mapping) or not mapping:
        return []
    lines = ["Correspondance des sorties prévues :"]
    for planned_id, artifact_id in mapping.items():
        persisted = _first(artifact_id, "artifact_id", "id", default=artifact_id)
        lines.append(f"- {_safe_token(planned_id)} → {_safe_token(persisted)}")
    return lines


def _format_dependencies(dependencies: object) -> str:
    if isinstance(dependencies, Mapping):
        pairs = []
        for name, version in dependencies.items():
            safe_name = _safe_package_name(name)
            safe_version = _safe_token(version)
            if safe_name != "[omis]" and safe_version != "[omis]":
                pairs.append(f"{safe_name}@{safe_version}")
        return ", ".join(pairs) if pairs else "(versions omises)"
    values = []
    for dependency in _items(dependencies):
        name = _first(dependency, "name", "package")
        version = _first(dependency, "version", "resolved_version")
        if name is None:
            continue
        pair = _safe_package_name(name)
        if version is not None:
            pair += "@" + _safe_token(version)
        optional = _get(dependency, "optional")
        if optional is True:
            pair += " (facultative)"
        values.append(pair)
    return ", ".join(values) if values else "(dépendances omises)"


def _format_artifact(artifact: object) -> str:
    artifact_id = _first(artifact, "artifact_id", "id", default=artifact)
    parts = [f"{_safe_token(artifact_id)}"]
    for label, keys in (
        ("type", ("kind",)),
        ("format", ("format",)),
        ("media_type", ("media_type",)),
        ("owner", ("owner",)),
        ("SHA-256", ("sha256",)),
    ):
        value = _first(artifact, *keys)
        if value is not None:
            rendered = _safe_digest(value) if label == "SHA-256" else _safe_token(value)
            if label in {"format", "media_type"}:
                rendered = _safe_format_id(value)
            parts.append(f"{label}={rendered}")
    provenance = _get(artifact, "provenance")
    if provenance:
        source_ids = _first(provenance, "source_artifact_ids", "sources")
        run_id = _first(provenance, "source_run_id", "transform_run_id")
        origin = _get(provenance, "origin")
        if source_ids:
            parts.append("sources=" + _safe_detail(source_ids))
        if run_id:
            parts.append(f"source_run_id={_safe_token(run_id)}")
        if origin:
            parts.append(f"origin={_safe_token(origin)}")
    return "- " + "; ".join(parts)


def _artifact_entries(value: object) -> list[object]:
    if isinstance(value, Mapping):
        if _first(value, "artifact_id", "id") is not None:
            return [value]
        return [artifact for item in value.values() for artifact in _artifact_entries(item)]
    if isinstance(value, (list, tuple, set, frozenset)):
        return [artifact for item in value for artifact in _artifact_entries(item)]
    if _first(value, "artifact_id", "id") is not None:
        return [value]
    return []


def _format_blocker(blocker: object) -> list[str]:
    code = _safe_token(_first(blocker, "code", "type", "id", default="motif omis"))
    lines = [f"- {code}"]
    details = _get(blocker, "details", {})
    details = details if isinstance(details, Mapping) else {}
    outputs_final = _first(blocker, "outputs_final", default=_get(details, "outputs_final"))
    partial_ids = _items(
        _first(blocker, "partial_output_artifact_ids", default=_get(details, "partial_output_artifact_ids"))
    )
    if outputs_final is False or partial_ids:
        retryable = _first(blocker, "retryable", default=_get(details, "retryable"))
        if retryable is False or code == "nondeterministic_replay_blocked":
            lines.append("  sorties non finales; aucun rejeu automatique")
        elif retryable is True:
            lines.append("  sorties non finales; run récupérable")
        else:
            lines.append("  sorties non finales")
        run_id = _first(blocker, "run_id", default=_get(details, "run_id"))
        if run_id is not None:
            lines.append(f"  run_id={_safe_token(run_id)}")
        if partial_ids:
            lines.append("  artefacts partiels : " + ", ".join(_safe_token(item) for item in partial_ids))
    return lines


def _format_step_result(step: object, index: int) -> list[str]:
    sequence = _first(step, "sequence", "step_sequence", default=index)
    contract_id = _first(step, "contract_id", "operation_id", default="opération")
    status = _first(step, "status", "state")
    title = f"- {_safe_token(sequence)}. {_safe_token(contract_id)}"
    if status is not None:
        title += f" — {_status(status)}"
    lines = [title]
    if _text(status) == "skipped_cache":
        lines.append("  résultat de cache vérifié; aucun handler exécuté")
    run_id = _get(step, "run_id")
    if run_id is not None:
        lines.append(f"  run_id={_safe_token(run_id)}")
    approval_digest = _first(step, "approval_digest", "approval_sha256")
    approval_state = _get(step, "approval_state")
    reasons = _first(step, "approval_reasons", "reasons")
    if approval_digest is not None:
        lines.append(f"  approval_digest={_safe_digest(approval_digest)}")
    if approval_state is not None:
        lines.append(f"  approval_state={_safe_token(approval_state)}")
    if reasons:
        lines.append(f"  approval_reasons={_safe_detail(reasons)}")
    blockers = _items(_get(step, "blockers", []))
    outputs_final = _get(step, "outputs_final")
    partial_ids = _items(_get(step, "partial_output_artifact_ids"))
    retryable = _get(step, "retryable")
    run_id = _get(step, "run_id")
    for blocker in blockers:
        details = _get(blocker, "details", {})
        details = details if isinstance(details, Mapping) else {}
        if outputs_final is None:
            outputs_final = _first(blocker, "outputs_final", default=_get(details, "outputs_final"))
        if not partial_ids:
            partial_ids = _items(
                _first(blocker, "partial_output_artifact_ids", default=_get(details, "partial_output_artifact_ids"))
            )
        if retryable is None:
            retryable = _first(blocker, "retryable", default=_get(details, "retryable"))
        if run_id is None:
            run_id = _first(blocker, "run_id", default=_get(details, "run_id"))
    has_blocker_notice = any(
        _first(blocker, "outputs_final", default=_get(_get(blocker, "details", {}), "outputs_final")) is False
        or _items(_first(
            blocker,
            "partial_output_artifact_ids",
            default=_get(_get(blocker, "details", {}), "partial_output_artifact_ids"),
        ))
        for blocker in blockers
    )
    if (outputs_final is False or partial_ids) and not has_blocker_notice:
        label = "sorties non finales"
        if retryable is False:
            label += "; aucun rejeu automatique"
        elif retryable is True:
            label += "; run récupérable"
        lines.append("  " + label)
        if partial_ids:
            lines.append("  artefacts partiels : " + ", ".join(_safe_token(item) for item in partial_ids))
    outputs = _first(step, "outputs", "output_artifacts")
    if outputs:
        output_entries = _artifact_entries(outputs)
        if output_entries:
            lines.append("  artefacts de sortie :")
            lines.extend("  " + _format_artifact(item) for item in output_entries)
    output_ids = _get(step, "output_artifact_ids")
    if output_ids:
        lines.append("  IDs de sortie : " + ", ".join(_safe_token(item) for item in _items(output_ids)))
    checkpoint = _first(step, "checkpoint_id", "checkpoint")
    if checkpoint is not None:
        checkpoint_id = _first(checkpoint, "checkpoint_id", "id", default=checkpoint)
        lines.append(f"  checkpoint={_safe_token(checkpoint_id)}")
    cache = _get(step, "cache")
    cache_state = _first(step, "cache_state", default=_first(cache, "status", "state", "result", default=cache))
    if cache_state is not None:
        lines.append(f"  cache={_safe_detail(cache_state)}")
        if _text(cache_state) == "skipped_cache" and _text(status) != "skipped_cache":
            lines.append("  résultat de cache réutilisé; aucun handler exécuté")
        cached_from = _first(
            step,
            "cached_from_run_id",
            "cache_source_run_id",
            default=_first(cache, "cached_from_run_id", "cache_source_run_id"),
        )
        if cached_from is not None:
            lines.append(f"  cached_from_run_id={_safe_token(cached_from)}")
    cache_key = _first(step, "cache_key_sha256", default=_get(cache, "cache_key_sha256"))
    if cache_key is not None:
        lines.append(f"  cache_key_sha256={_safe_digest(cache_key)}")
    if blockers:
        lines.append("  blocages :")
        for blocker in blockers:
            lines.extend(_format_blocker(blocker))
    warnings = _items(_get(step, "warnings", []))
    if warnings:
        lines.append(
            "  warnings="
            + ", ".join(_safe_token(_first(item, "code", "type", default="motif omis")) for item in warnings)
        )
    failure = _get(step, "failure")
    if failure:
        lines.append(
            "  échec code/type="
            + _safe_token(_first(failure, "code", "type", default="motif omis"))
        )
    resources = _get(step, "resource_estimates")
    if resources:
        lines.append(f"  ressources déclarées : {_safe_detail(resources)}")
    return lines


def _append_entries(
    lines: list[str],
    title: str,
    values: object,
    formatter: Any,
    *,
    identity_keys: tuple[str, ...] = (),
) -> None:
    entries = _entries(values, identity_keys)
    if not entries:
        return
    lines.append(f"{title} :")
    for entry in entries:
        lines.extend(formatter(entry))


def _entries(values: object, identity_keys: tuple[str, ...]) -> list[object]:
    if isinstance(values, Mapping):
        if identity_keys and any(key in values for key in identity_keys):
            return [values]
        return list(values.values())
    return _items(values)


def format_operator_report(report: object, *, command: str | None = None) -> str:
    """Format operator metadata without I/O, plugin loading, or raw data.

    The formatter accepts mapping- or attribute-shaped report objects. It
    deliberately omits parameters and content/payload fields, even when they
    are present in the input report.
    """

    raw_command = command or _text(_first(report, "command", "action", default="opérateur"))
    command_name = " ".join(_safe_token(part) for part in str(raw_command).split()[:3])
    lines = [f"Rapport opérateur OWOW — {command_name}"]
    status = _first(report, "status", "state")
    if status is not None:
        lines.append(f"État : {_status(status)}.")
        if _text(status) == "skipped_cache":
            lines.append("Le handler n'a pas été exécuté; un résultat de cache a été réutilisé.")
        if _text(status) == "error":
            code = _first(report, "code", "error_code", default="erreur inconnue")
            lines.append(f"Code d'erreur : {_safe_token(code)}")
    for label, keys in (
        ("Projet", ("project_id",)),
        ("Empreinte du plan", ("plan_sha256", "plan_digest")),
        ("Empreinte du plugin", ("plugin_fingerprint", "fingerprint_sha256", "code_fingerprint", "package_fingerprint")),
        ("Digest d'approbation", ("approval_digest",)),
        ("Décision", ("decision",)),
        ("Run", ("run_id",)),
        ("Artefact", ("artifact_id",)),
        ("État de pause", ("pause_state", "pause_status")),
        ("Reprise disponible", ("resumable",)),
        ("Run source", ("source_run_id",)),
        ("Demande de pause", ("requested",)),
        ("Plan de pause SHA-256", ("pause_plan_sha256",)),
        ("Pause demandée à l'étape", ("paused_at_sequence",)),
        ("Taille exportée (octets)", ("size_bytes",)),
        ("Export SHA-256", ("sha256",)),
    ):
        value = _first(report, *keys)
        if value is not None:
            rendered = (
                _safe_digest(value)
                if "Empreinte" in label or "Digest" in label or "SHA-256" in label
                else _safe_token(value)
            )
            lines.append(f"{label} : {rendered}")

    completed = _get(report, "completed_steps")
    total_steps = _first(report, "total_steps", "planned_step_count")
    if total_steps is None:
        total_steps = len(_items(_get(report, "steps", []))) or None
    if completed is not None:
        progress = _safe_token(completed)
        if total_steps is not None:
            progress += "/" + _safe_token(total_steps)
        lines.append(f"Progression : {progress} étape(s) terminée(s).")
    cached_from = _first(report, "cached_from_run_id", "cache_source_run_id")
    if cached_from is not None:
        lines.append(f"cached_from_run_id={_safe_token(cached_from)}")
    cache_key = _get(report, "cache_key_sha256")
    if cache_key is not None:
        lines.append(f"cache_key_sha256={_safe_digest(cache_key)}")

    plugins = _first(report, "plugins", "manifests")
    plugin = _first(report, "plugin", "manifest")
    if plugin is not None:
        _append_entries(lines, "Plugin", [plugin], _format_plugin)
    elif plugins is not None:
        _append_entries(lines, "Plugins", plugins, _format_plugin, identity_keys=("adapter_id", "plugin_id", "id"))

    operations = _get(report, "operations")
    _append_entries(
        lines,
        "Opérations",
        operations,
        _format_operation,
        identity_keys=("operation_id", "contract_id", "id"),
    )
    activation = _get(report, "activation")
    if activation is not None:
        _append_entries(lines, "Activation", [activation], _format_plugin)
    fingerprint = _get(report, "fingerprint")
    if fingerprint is not None:
        lines.append("Fingerprint inspecté :")
        lines.extend(_format_fingerprint(fingerprint))
    formats = _items(_get(report, "formats"))
    if formats:
        lines.append("Formats : " + _format_format_ids(formats))
    project = _get(report, "project")
    project_name = _first(project, "project_id", "id")
    if project_name is not None and _first(report, "project_id") is None:
        lines.append("Projet : " + _safe_token(project_name))

    plan = _first(
        report,
        "plan",
        "plan_result",
        default=report if command_name in {"preview", "plan"} else None,
    )
    if plan is not None:
        plan_status = _get(plan, "status")
        steps = _items(_get(plan, "steps", []))
        plan_digest = _first(plan, "plan_sha256", "plan_digest")
        lines.append("Plan : " + _status(plan_status) if plan_status is not None else "Plan : présent")
        if plan_digest is not None:
            lines.append(f"  Empreinte : {_safe_digest(plan_digest)}")
        for index, step in enumerate(steps, start=1):
            sequence = _first(step, "sequence", default=index)
            contract_id = _first(step, "contract_id", "operation_id", default="opération")
            direction = _get(step, "direction")
            output_count = len(_items(_first(step, "outputs", "planned_outputs", default=[])))
            suffix = f" ({_safe_token(direction)})" if direction is not None else ""
            lines.append(f"  {_safe_token(sequence)}. {_safe_token(contract_id)}{suffix}; sorties planifiées={output_count}")
            capabilities = _get(step, "capabilities")
            if capabilities:
                lines.append(f"    capacités={_safe_detail(capabilities)}")
            cost = _get(step, "cost_profile")
            if cost:
                lines.append(f"    coût déclaré={_safe_detail(cost)}")
            reversibility = _get(step, "reversibility")
            if reversibility:
                lines.append(f"    pertes/réversibilité={_safe_detail(reversibility)}")
            step_blockers = _items(_get(step, "blockers", []))
            if step_blockers:
                codes = ", ".join(
                    _safe_token(_first(blocker, "code", "type", default="motif omis"))
                    for blocker in step_blockers
                )
                lines.append(f"    blocages={codes}")
            step_warnings = _items(_get(step, "warnings", []))
            if step_warnings:
                lines.append(f"    avertissements déclarés={len(step_warnings)} (détails omis)")

        plan_blockers = _items(_get(plan, "blockers", []))
        if plan_blockers:
            codes = ", ".join(
                _safe_token(_first(blocker, "code", "type", default="motif omis"))
                for blocker in plan_blockers
            )
            lines.append(f"  blocages={codes}")
        plan_warnings = _items(_get(plan, "warnings", []))
        if plan_warnings:
            lines.append(f"  avertissements déclarés={len(plan_warnings)} (détails omis)")

    step_results = _items(_get(report, "steps", []))
    if step_results:
        lines.append("Étapes d'exécution :")
        for index, step in enumerate(step_results, start=1):
            lines.extend(_format_step_result(step, index))

    approval_requests = _items(_get(report, "approval_requests", []))
    if approval_requests:
        lines.append("Demandes d'approbation :")
        for request in approval_requests:
            digest = _first(request, "approval_digest", "digest", default="digest inconnu")
            reasons = _first(request, "approval_reasons", "reasons", default=[])
            lines.append(f"- {_safe_digest(digest)}; raisons : {_safe_detail(reasons)}")
    artifacts = _first(report, "artifacts", "outputs")
    artifact_items = _artifact_entries(artifacts)
    if artifact_items:
        lines.append("Artefacts :")
        lines.extend(_format_artifact(item) for item in artifact_items)
    lines.extend(_format_planned_ids(_get(report, "planned_to_artifact_ids")))

    cache = _get(report, "cache")
    if cache is not None:
        cache_state = _first(cache, "status", "state", "result", default=cache)
        lines.append(f"Cache : {_safe_detail(cache_state)}")
        cached_from = _first(cache, "cached_from_run_id", default=_get(report, "cached_from_run_id"))
        if cached_from is not None and _first(report, "cached_from_run_id", "cache_source_run_id") is None:
            lines.append(f"cached_from_run_id={_safe_token(cached_from)}")
        if _text(cache_state) == "skipped_cache":
            lines.append("Résultat réutilisé; aucun handler n'a été exécuté pour cette étape.")

    checkpoint = _first(report, "checkpoint", "checkpoint_id")
    if checkpoint is not None:
        checkpoint_id = _first(checkpoint, "checkpoint_id", "id", default=checkpoint)
        checkpoint_sha = _first(checkpoint, "state_sha256", "sha256")
        lines.append(f"Checkpoint : {_safe_token(checkpoint_id)}")
        if checkpoint_sha is not None:
            lines.append(f"  SHA-256 : {_safe_digest(checkpoint_sha)}")
    limits = _get(report, "limits")
    if isinstance(limits, Mapping):
        shown_limits = [
            f"{_LIMIT_LABELS.get(key, key)}={_safe_detail(value)}"
            for key, value in limits.items()
            if key in _LIMIT_LABELS and value is not None
        ]
        if shown_limits:
            lines.append("Limites : " + "; ".join(shown_limits))

    blockers = _items(_get(report, "blockers", []))
    if blockers:
        lines.append("Blocages :")
        for blocker in blockers:
            lines.extend(_format_blocker(blocker))
    warnings = _items(_get(report, "warnings", []))
    if warnings:
        lines.append("Avertissements :")
        lines.extend(f"- code/type={_safe_token(_first(warning, 'code', 'type', 'id', default='motif omis'))}" for warning in warnings)
    failure = _get(report, "failure")
    if failure:
        lines.append("Échec : code/type=" + _safe_token(_first(failure, "code", "type", default="motif omis")))
    return "\n".join(lines)


__all__ = ["format_operator_report"]
