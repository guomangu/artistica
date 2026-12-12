"""Pure formatting for structured OWOW execution reports.

The formatter consumes report data already supplied by its caller. It never
imports the runtime or storage layer, loads a plugin, requests approval, or
starts or resumes an operation.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


_STATUS_LABELS = {
    "planned": "planifié",
    "running": "en cours",
    "succeeded": "terminé",
    "failed": "échoué",
    "cancelled": "annulé",
    "blocked": "bloqué",
    "stale": "obsolète",
    "skipped_cache": "ignoré (cache) : résultat réutilisé",
    "awaiting_approval": "en attente d'approbation humaine",
    "not_started": "pas encore démarré",
}
_APPROVAL_LABELS = {
    "not_required": "aucun gate requis par le contrat",
    "required": "approbation humaine requise",
    "approved": "accord humain enregistré",
    "denied": "accord refusé",
    "stale": "accord périmé; nouveau plan à confirmer",
    "invalid": "accord non valide pour ce plan",
}
_APPROVAL_REASON_LABELS = {
    "human_approval_required": "gate demandé par le contrat",
    "external_cost": "coût externe positif",
    "network_access": "accès réseau demandé",
    "gpu_access": "GPU requis",
    "side_effects": "effets de bord déclarés",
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


def _text(value: object, default: str = "inconnu") -> str:
    if value is None:
        return default
    return str(getattr(value, "value", value))


def _describe(value: object) -> str:
    if isinstance(value, Mapping):
        return "; ".join(f"{key}={_describe(item)}" for key, item in value.items())
    if isinstance(value, (list, tuple, set, frozenset)):
        return ", ".join(_describe(item) for item in value)
    return _text(value)


def _status(value: object) -> str:
    raw = _text(value, "statut inconnu")
    return _STATUS_LABELS.get(raw, raw)


def _artifact_index(artifacts: object) -> dict[str, object]:
    if artifacts is None:
        return {}
    if isinstance(artifacts, Mapping):
        artifact_id = _first(artifacts, "artifact_id", "id")
        if artifact_id is not None:
            return {_text(artifact_id): artifacts}
        return {_text(key): value for key, value in artifacts.items()}
    return {
        _text(artifact_id): artifact
        for artifact in _items(artifacts)
        if (artifact_id := _first(artifact, "artifact_id", "id")) is not None
    }


def _artifact_text(artifact_or_id: object, index: Mapping[str, object]) -> list[str]:
    if isinstance(artifact_or_id, str):
        artifact = index.get(artifact_or_id)
        if artifact is None:
            return [f"- {artifact_or_id}"]
    else:
        artifact = _get(artifact_or_id, "artifact", artifact_or_id)

    artifact_id = _text(_first(artifact, "artifact_id", "id", default=artifact_or_id))
    details: list[str] = []
    for label, keys in (
        ("type", ("kind",)),
        ("format", ("format",)),
        ("propriétaire", ("owner",)),
        ("URI", ("uri",)),
        ("SHA-256", ("sha256",)),
    ):
        value = _first(artifact, *keys)
        if value is not None:
            details.append(f"{label}={_text(value)}")
    locked = _get(artifact, "locked")
    owner = _get(artifact, "owner")
    if locked is not None:
        details.append("verrouillé" if locked else "non verrouillé")
    provenance = _get(artifact, "provenance", {})
    origin = _get(provenance, "origin")
    sources = _items(_first(provenance, "source_artifact_ids", "sources", default=[]))
    transform_run_id = _get(provenance, "transform_run_id")
    provenance_parts: list[str] = []
    if origin:
        provenance_parts.append(f"origine={_text(origin)}")
    if sources:
        provenance_parts.append("sources=" + ", ".join(_text(source) for source in sources))
    if transform_run_id:
        provenance_parts.append(f"run={_text(transform_run_id)}")
    if provenance_parts:
        details.append("provenance: " + "; ".join(provenance_parts))
    if owner == "human" and locked is True:
        details.append("entrée humaine immuable (lecture seule)")
    if owner == "human" and locked is False:
        details.append("attention : entrée humaine déclarée non verrouillée")
    suffix = f" ({'; '.join(details)})" if details else ""
    return [f"- {artifact_id}{suffix}"]


def _artifact_lines(values: object, index: Mapping[str, object], *, empty: str) -> list[str]:
    items = _items(values)
    if not items:
        return [empty]
    lines: list[str] = []
    for item in items:
        lines.extend(_artifact_text(item, index))
    return lines


def _format_reason(reason: object) -> str:
    if isinstance(reason, str):
        return reason
    code = _first(reason, "code", "id")
    message = _first(reason, "message", "summary", "reason")
    text = _text(message, "")
    if code:
        text = f"{_text(code)} : {text}" if text else _text(code)
    missing = _first(reason, "missing", "missing_capabilities", "requirements")
    if _items(missing):
        text += (" — manquant : " if text else "manquant : ") + _describe(missing)
    partial_output_notice = _partial_output_notice(reason)
    details = _get(reason, "details", {})
    if isinstance(details, Mapping) and details:
        display_details = details
        if partial_output_notice:
            display_details = {
                key: value
                for key, value in details.items()
                if key
                not in {
                    "partial_output_artifact_ids",
                    "outputs_final",
                    "retryable",
                    "run_id",
                }
            }
        if display_details:
            text += (" — détails : " if text else "détails : ") + _describe(display_details)
    if partial_output_notice:
        text += (" — " if text else "") + partial_output_notice
    return text or _describe(reason)


def _partial_output_notice(value: object) -> str:
    """Describe outputs present in the report but not marked final."""

    details = _get(value, "details", {})
    details = details if isinstance(details, Mapping) else {}
    code = _text(_first(value, "code", "id"), "")
    outputs_final = _first(value, "outputs_final", default=_get(details, "outputs_final"))
    artifact_ids = _first(
        value,
        "partial_output_artifact_ids",
        default=_get(details, "partial_output_artifact_ids"),
    )
    if outputs_final is not False and not _items(artifact_ids):
        return ""

    retryable = _first(value, "retryable", default=_get(details, "retryable"))
    run_id = _first(value, "run_id", default=_get(details, "run_id"))
    if code == "nondeterministic_replay_blocked":
        notice = "sorties partielles non finales, rejeu automatique interdit (opération non déterministe)"
    elif retryable is True:
        notice = "sorties partielles non finales, run récupérable"
    elif retryable is False:
        notice = "sorties partielles non finales, aucun rejeu automatique"
    else:
        notice = "sorties partielles non finales"
    if run_id is not None:
        notice += f" (run={_text(run_id)})"
    ids = _items(artifact_ids)
    if ids:
        notice += "; artefacts partiels : " + ", ".join(_text(item) for item in ids)
    return notice


def _format_failure(failure: object) -> str:
    if not failure:
        return ""
    code = _first(failure, "code", "type")
    message = _first(failure, "message", "reason")
    line = "Échec"
    if code:
        line += f" ({_text(code)})"
    if message:
        line += f" : {_text(message)}"
    retryable = _get(failure, "retryable")
    if retryable is not None:
        line += "; reprise " + ("possible selon le contrat" if retryable else "non déclarée")
    return line


def _format_resource_estimates(
    step: object,
    approval_request: object = None,
    planned_step: object = None,
) -> list[str]:
    resource_estimates = _get(step, "resource_estimates", {})
    contract = _get(planned_step, "contract", _get(step, "contract", {}))
    requirements = next(
        (
            value
            for value in (
                _get(step, "requirements"),
                _get(planned_step, "requirements"),
                _get(contract, "requirements"),
            )
            if value is not None
        ),
        {},
    )
    cost_sources = [
        resource_estimates,
        _first(step, "cost_profile", "resource_estimate", "resource_profile"),
        _get(approval_request, "cost_profile"),
        _first(planned_step, "cost_profile", "resource_estimate", "resource_profile"),
        _get(contract, "cost_profile"),
    ]

    def cost_value(*keys: str) -> Any:
        for source in cost_sources:
            value = _first(source, *keys)
            if value is not None:
                return value
        return None

    values: list[str] = []
    peak_memory = cost_value("estimated_peak_memory_mb", "peak_memory_mb")
    minimum_memory = _first(
        resource_estimates,
        "declared_minimum_memory_mb",
        default=_get(requirements, "minimum_memory_mb"),
    )
    if peak_memory is not None:
        values.append(f"pic mémoire estimé {peak_memory} Mo")
    if minimum_memory is not None:
        values.append(f"mémoire minimale déclarée {minimum_memory} Mo")
    cpu_estimate = cost_value("estimated_cpu_threads", "cpu_threads_estimate")
    if cpu_estimate is not None:
        values.append(f"CPU estimé {cpu_estimate} threads")
    elif _get(resource_estimates, "cpu_estimate_status") == "not_declared":
        values.append("estimation CPU non déclarée")
    for label, key in (
        ("enforcement mémoire", "memory_enforcement"),
        ("enforcement CPU", "cpu_enforcement"),
    ):
        state = _get(resource_estimates, key)
        if state is not None:
            values.append(f"{label}={_text(state)}")
    elapsed = cost_value("declared_estimated_seconds", "estimated_seconds")
    external = cost_value("external_cost_minor_units")
    currency = cost_value("currency")
    if elapsed is not None:
        values.append(f"durée estimée {elapsed} s")
    declared_timeout = _get(resource_estimates, "declared_timeout_seconds")
    timeout_enforcement = _get(resource_estimates, "timeout_enforcement")
    if declared_timeout is not None:
        timeout_text = f"timeout déclaré {declared_timeout} s"
        if timeout_enforcement is not None:
            timeout_text += f" (enforcement={_text(timeout_enforcement)})"
        values.append(timeout_text)
    elif timeout_enforcement is not None:
        values.append(f"enforcement timeout={_text(timeout_enforcement)}")
    if external is not None:
        values.append(f"coût externe estimé {external} unités mineures {currency or '(devise non fournie)'}")
    elif any(source is not None for source in cost_sources):
        values.append("coût externe non estimé")
    return ["   Ressources (estimations déclarées) : " + "; ".join(values)] if values else []


def _format_warning(warning: object, *, step_status: str) -> str:
    code = _text(_get(warning, "code"), "warning")
    message = _first(warning, "message", "summary", "reason")
    details = _get(warning, "details", {})
    detail_text = "; détails : " + _describe(details) if isinstance(details, Mapping) and details else ""
    if code == "checkpoint_unavailable":
        if step_status == "succeeded":
            text = "étape réussie et sorties publiées, mais aucun checkpoint de reprise n'est disponible"
        else:
            text = "checkpoint de reprise indisponible"
        if message:
            text += f" — {_text(message)}"
        return f"Avertissement {code} : {text}{detail_text}."
    text = _text(message, "")
    if text:
        text = f"{code} : {text}"
    else:
        text = code
    return f"Avertissement : {text}{detail_text}."


def _approval_details(
    step: object,
    request: object = None,
    *,
    plan_sha256: object = None,
) -> list[str]:
    approval = _first(step, "approval_request", "approval", "human_gate", default=request or {})
    state = _first(step, "approval_state", "approval_status", default=_get(approval, "state"))
    required = _first(step, "approval_required", default=_get(approval, "required"))
    decision = _first(step, "approval_decision", "decision", default=_get(approval, "decision"))
    if state is None and isinstance(decision, bool):
        state = "approved" if decision else "denied"
    elif state is None and isinstance(decision, str) and decision.casefold() in {"approved", "denied", "stale", "invalid"}:
        state = decision.casefold()
    if state is None and _first(approval, "approval_id", "digest", "approval_digest") is not None:
        state = "required"
    if required is True and state is None:
        state = "required"
    if state is None and required is False:
        state = "not_required"
    if state is None:
        return []

    label = _APPROVAL_LABELS.get(_text(state), _text(state))
    lines = [f"   Gate humain : {label}."]
    if decision is not None:
        lines.append(f"   Décision : {_text(decision)}.")
    approval_reasons = _first(approval, "approval_reasons", default=_get(step, "approval_reasons", []))
    if _items(approval_reasons):
        reasons = []
        for reason in _items(approval_reasons):
            code = _text(reason)
            label = _APPROVAL_REASON_LABELS.get(code)
            reasons.append(f"{code} ({label})" if label else code)
        lines.append("   Motifs du gate : " + "; ".join(reasons))
    approval_id = _first(approval, "approval_id", "request_id")
    if approval_id is not None:
        lines.append(f"   Identifiant de demande : {_text(approval_id)}")
    for label, keys in (
        ("empreinte du plan", ("plan_sha256", "plan_digest")),
        ("empreinte de la demande", ("approval_digest", "approval_sha256", "request_sha256", "digest")),
        ("contrat", ("contract_id",)),
        ("version du contrat", ("contract_version",)),
        ("séquence", ("sequence", "step_sequence")),
    ):
        value = _first(approval, *keys, default=_first(step, *keys))
        if value is None and label == "empreinte du plan":
            value = plan_sha256
        if value is not None:
            lines.append(f"   {label.capitalize()} : {_text(value)}")

    approval_plan = _first(approval, "plan_sha256", "plan_digest")
    if plan_sha256 is not None and approval_plan is not None and _text(plan_sha256) != _text(approval_plan):
        lines.append("   Cette demande vise une autre empreinte de plan; elle ne valide pas le rapport courant.")

    cost = _first(approval, "cost_profile", "cost", default=_get(step, "cost_profile", {}))
    amount = _first(approval, "external_cost_minor_units", default=_get(cost, "external_cost_minor_units"))
    currency = _first(approval, "currency", default=_get(cost, "currency"))
    if amount is not None:
        lines.append(f"   Coût externe déclaré : {amount} unités mineures {currency or '(devise non fournie)'}.")
    elif cost is not None or _get(approval, "cost_known") is False:
        lines.append("   Coût externe déclaré : non estimé.")
    estimated_seconds = _get(cost, "estimated_seconds")
    peak_memory = _get(cost, "peak_memory_mb")
    if estimated_seconds is not None:
        lines.append(f"   Durée estimée : {estimated_seconds} s.")
    if peak_memory is not None:
        lines.append(f"   Pic mémoire estimé : {peak_memory} Mo.")
    capabilities = _first(approval, "capabilities", "required_capabilities", default=_get(step, "capabilities", []))
    if _items(capabilities):
        lines.append("   Capacités concernées : " + _describe(capabilities))
    valid = _first(approval, "valid", "digest_valid")
    if valid is False:
        lines.append("   Cette approbation ne correspond plus au plan courant; aucune reprise de consentement implicite.")
    if _text(state) == "required":
        lines.append("   Aucun handler ne doit être appelé avant cette décision explicite.")
    if _text(state) == "denied":
        lines.append("   L'étape reste bloquée; aucun handler ne doit être appelé.")
    return lines


def _approval_request_for_step(step: object, requests: list[object]) -> object | None:
    sequence = _first(step, "sequence", "step_sequence")
    contract_id = _get(step, "contract_id")
    for request in requests:
        request_sequence = _first(request, "sequence", "step_sequence")
        request_contract = _get(request, "contract_id")
        if sequence is not None and request_sequence is not None and _text(sequence) != _text(request_sequence):
            continue
        if contract_id is not None and request_contract is not None and _text(contract_id) != _text(request_contract):
            continue
        if sequence is None and contract_id is None:
            continue
        return request
    return None


def _format_step(
    step: object,
    index: int,
    artifacts: Mapping[str, object],
    approval_requests: list[object],
    plan_sha256: object,
    planned_step: object = None,
) -> list[str]:
    sequence = _first(step, "sequence", "step_sequence", default=index)
    contract_id = _text(_first(step, "contract_id", "operation_id", "id"), "opération inconnue")
    contract_version = _first(step, "contract_version", "version")
    title = f"{sequence}. {contract_id}"
    if contract_version is not None:
        title += f" v{_text(contract_version)}"
    status = _status(_get(step, "status"))
    lines = [f"{title} — {status}"]
    run_id = _get(step, "run_id")
    if run_id:
        lines.append(f"   Run : {_text(run_id)}")
    approval_request = _approval_request_for_step(step, approval_requests)
    lines.extend(
        _approval_details(
            step,
            approval_request,
            plan_sha256=plan_sha256,
        )
    )
    lines.extend(_format_resource_estimates(step, approval_request, planned_step))
    if planned_step is not None:
        lines.extend(_planned_output_cardinality_lines(planned_step))

    input_ids = _first(step, "input_artifact_ids", "inputs")
    if input_ids is not None:
        lines.append("   Entrées :")
        lines.extend(_artifact_lines(input_ids, artifacts, empty="   aucune entrée"))
    output_ids = _first(step, "outputs", "output_artifacts", default=[])
    if not _items(output_ids):
        output_ids = _get(step, "output_artifact_ids")
    if output_ids is not None:
        lines.append("   Artefacts produits :")
        lines.extend(_artifact_lines(output_ids, artifacts, empty="   aucun artefact produit"))

    checkpoint = _first(step, "checkpoint", "checkpoint_id")
    if checkpoint is not None:
        checkpoint_id = _text(_first(checkpoint, "checkpoint_id", "id", default=checkpoint))
        checkpoint_state = _first(checkpoint, "state", "status", default="enregistré")
        lines.append(f"   Checkpoint : {checkpoint_id} ({_text(checkpoint_state)})")
        checkpoint_format = _first(checkpoint, "checkpoint_format", "format")
        checkpoint_version = _get(checkpoint, "checkpoint_version")
        if checkpoint_format or checkpoint_version:
            lines.append(
                "   Format checkpoint : "
                + "/".join(_text(value) for value in (checkpoint_format, checkpoint_version) if value)
            )
        checkpoint_hash = _first(checkpoint, "state_sha256", "sha256")
        if checkpoint_hash:
            lines.append(f"   SHA-256 checkpoint : {_text(checkpoint_hash)}")

    for blocker in _items(_get(step, "blockers", [])):
        lines.append("   Blocage : " + _format_reason(blocker))
    step_partial_notice = _partial_output_notice(step)
    has_partial_blocker = any(
        _partial_output_notice(blocker)
        for blocker in _items(_get(step, "blockers", []))
    )
    if step_partial_notice and not has_partial_blocker:
        lines.append("   " + step_partial_notice.capitalize() + ".")
    failure = _format_failure(_get(step, "failure"))
    if failure:
        lines.append("   " + failure)
    for warning in _items(_get(step, "warnings", [])):
        lines.append("   " + _format_warning(warning, step_status=_text(_get(step, "status"))))
    return lines


def _format_limits(limits: object) -> list[str]:
    if not limits:
        return []
    lines = ["Limites d'exécution déclarées :"]
    for label, keys in (
        ("Entrée", ("max_input_bytes_per_artifact", "max_input_bytes")),
        ("Entrée totale", ("max_total_input_bytes_per_step", "max_input_bytes_total")),
        ("Sortie par artefact", ("max_output_bytes_per_artifact", "max_output_bytes")),
        ("Sortie totale par étape", ("max_total_output_bytes_per_step",)),
        ("Sortie totale par plan", ("max_total_output_bytes_per_plan", "max_output_bytes_total")),
        ("Chunk de sortie", ("max_output_chunk_bytes",)),
    ):
        value = _first(limits, *keys)
        if value is not None:
            lines.append(f"- {label} : plafond appliqué de {_text(value)} octets.")

    for label, key in (
        ("Flux de sortie par étape", "max_output_streams_per_step"),
        ("Chunks de sortie par étape", "max_output_chunks_per_step"),
    ):
        value = _get(limits, key)
        if value is not None:
            lines.append(f"- {label} : maximum appliqué de {_text(value)}.")

    for label, value_keys, state_keys in (
        ("Mémoire", ("estimated_peak_memory_mb", "peak_memory_mb", "max_memory_mb"), ("rss_enforcement", "memory_enforcement")),
        ("CPU", ("estimated_cpu_threads", "max_cpu_threads", "cpu_threads"), ("cpu_enforcement",)),
    ):
        value = _first(limits, *value_keys)
        state = _first(limits, *state_keys)
        if value is not None or state is not None:
            qualifier = "estimation/déclaration"
            state_name = _text(state, "").casefold()
            if state_name in {"not_guaranteed", "estimate_only"}:
                qualifier += "; confinement non garanti pour un plugin in-process"
            elif state is not None:
                qualifier += f"; état déclaré={_text(state)}"
            unit = " Mo" if label == "Mémoire" else " threads"
            value_text = f" {_text(value)}{unit}" if value is not None else ""
            lines.append(f"- {label}{value_text} ({qualifier}).")

    chunk_size = _get(limits, "chunk_size_bytes")
    if chunk_size is not None:
        lines.append(f"- Taille maximale d'un chunk : {_text(chunk_size)} octets.")
    timeout = _first(limits, "timeout_seconds", "max_runtime_seconds")
    timeout_state = _first(limits, "timeout_state", "timeout_enforcement")
    require_hard_timeout = _get(limits, "require_hard_timeout") is True
    if timeout is not None or timeout_state is not None or require_hard_timeout:
        state_name = _text(timeout_state, "").casefold()
        if state_name == "not_guaranteed":
            status = "borne stricte non garantie; un plugin in-process peut dépasser ce délai"
        elif state_name == "required_but_unavailable":
            status = "borne dure exigée mais indisponible; l'exécution est bloquée"
        elif timeout_state is not None:
            status = f"état de garantie={_text(timeout_state)}"
        elif require_hard_timeout:
            status = "borne dure exigée; disponibilité non déclarée"
        else:
            status = "garantie d'interruption non déclarée"
        duration = f"{_text(timeout)} s" if timeout is not None else "délai non précisé"
        lines.append(f"- Timeout : {duration} ({status}).")
    return lines[1:] if len(lines) == 1 else lines


def _planned_output_lines(mapping: object) -> list[str]:
    if not isinstance(mapping, Mapping) or not mapping:
        return []
    lines = ["Correspondance des sorties planifiées :"]
    for planned_id, persisted in mapping.items():
        persisted_id = _first(persisted, "artifact_id", "id", default=persisted)
        lines.append(f"- {_text(planned_id)} → {_text(persisted_id)}")
    return lines


def _planned_output_cardinality_lines(step: object) -> list[str]:
    outputs = _items(
        _first(step, "outputs", "planned_outputs", "output_artifacts", default=[])
    )
    counts: dict[str, int] = {}
    for output in outputs:
        port_id = _get(output, "port_id")
        if port_id is None:
            continue
        key = _text(port_id)
        counts[key] = counts.get(key, 0) + 1
    if not counts:
        return []
    summary = "; ".join(f"{port_id}: {count}" for port_id, count in counts.items())
    return [f"   Flux prévus par port : {summary}"]


def format_execution(report: object, *, artifacts: object = None, plan: object = None) -> str:
    """Format an execution result and supplied artifact records without I/O.

    ``artifacts`` may be preloaded metadata keyed by artifact ID or an iterable
    of Artifact-shaped objects. ``plan`` may provide declarative per-step
    resource estimates. The formatter never queries ProjectStore or runtime.
    """

    status = _status(_get(report, "status"))
    lines = ["Rapport d'exécution OWOW", f"État : {status}."]
    plan_sha256 = _first(report, "plan_sha256", "plan_digest")
    if plan_sha256:
        lines.append(f"Empreinte du plan : {_text(plan_sha256)}")

    steps = _items(_get(report, "steps", []))
    approval_requests = _items(_get(report, "approval_requests", []))
    planned_steps = _items(_get(plan, "steps", []))
    planned_by_sequence = {
        _text(sequence): planned_step
        for index, planned_step in enumerate(planned_steps, start=1)
        if (sequence := _first(planned_step, "sequence", default=index)) is not None
    }
    completed = _get(report, "completed_steps")
    if isinstance(completed, bool):
        completed_count: int | None = int(completed)
    elif isinstance(completed, int):
        completed_count = completed
    elif completed is not None:
        completed_count = len(_items(completed))
    else:
        completed_count = None
    total_steps = _first(report, "total_steps", "planned_step_count", default=len(steps) if steps else None)
    if completed_count is not None or total_steps is not None:
        left = str(completed_count) if completed_count is not None else "inconnu"
        right = str(total_steps) if total_steps is not None else "inconnu"
        lines.append(f"Progression : {left}/{right} étapes terminées.")

    blocked_step = _get(report, "blocked_step")
    if blocked_step is not None:
        lines.append(f"Étape bloquée : {_text(blocked_step)}")
    resumable = _get(report, "resumable")
    if resumable is True:
        lines.append("Reprise : disponible; les hashes et versions du checkpoint ont été validés par le runtime.")
    elif resumable is False:
        lines.append("Reprise : non disponible pour ce rapport.")
    resume_from = _first(report, "resume_from", "checkpoint_id")
    if resume_from is not None:
        lines.append(f"Reprise depuis : {_text(_first(resume_from, 'checkpoint_id', 'id', default=resume_from))}")

    all_outputs = _get(report, "outputs")
    artifact_records = _artifact_index(artifacts)
    for artifact in _items(all_outputs):
        artifact_id = _first(artifact, "artifact_id", "id")
        if artifact_id is not None:
            artifact_records.setdefault(_text(artifact_id), artifact)
    if all_outputs is not None:
        lines.append("Artefacts de sortie :")
        lines.extend(_artifact_lines(all_outputs, artifact_records, empty="aucun artefact"))
    lines.extend(_planned_output_lines(_get(report, "planned_to_artifact_ids")))
    lines.extend(_format_limits(_get(report, "limits")))

    if steps:
        lines.extend(("", "Étapes :"))
        for index, step in enumerate(steps, start=1):
            if index > 1:
                lines.append("")
            sequence = _first(step, "sequence", "step_sequence", default=index)
            planned_step = planned_by_sequence.get(_text(sequence))
            lines.extend(
                _format_step(
                    step,
                    index,
                    artifact_records,
                    approval_requests,
                    plan_sha256,
                    planned_step,
                )
            )

    unmatched_requests = [
        request
        for request in approval_requests
        if not any(_approval_request_for_step(step, [request]) is request for step in steps)
    ]
    if unmatched_requests:
        lines.extend(("", "Demandes d'approbation :"))
        for request in unmatched_requests:
            lines.extend(_approval_details(request, request, plan_sha256=plan_sha256))

    for blocker in _items(_get(report, "blockers", [])):
        lines.append("Blocage : " + _format_reason(blocker))
    failure = _format_failure(_get(report, "failure"))
    if failure:
        lines.append(failure)
    cache = _get(report, "cache")
    if cache is not None:
        lines.append("Cache : " + _describe(cache))
    return "\n".join(lines)


__all__ = ["format_execution"]
