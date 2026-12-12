"""Readable, side-effect-free formatting for graph plans.

This module intentionally uses structural typing instead of importing the graph
or storage packages. It can format the public ``PlanResult``/``PlanStep``
objects or schema-shaped mappings without loading a plugin or touching files.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any, Protocol


class PlanLike(Protocol):
    """Minimum public shape consumed from a planner result."""

    status: object
    target: object
    steps: Sequence[object]
    blockers: Sequence[object]
    warnings: Sequence[object]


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
    enum_value = getattr(value, "value", value)
    return str(enum_value)


def _join(values: object, separator: str = ", ") -> str:
    rendered = [_text(value) for value in _items(values)]
    return separator.join(rendered) if rendered else "aucun"


def _target_label(target: object) -> str:
    if isinstance(target, str):
        return target
    parts = [
        _first(target, "kind", "artifact_kind"),
        _first(target, "media_type"),
        _first(target, "format"),
        _first(target, "role"),
    ]
    labels = [_text(part, "") for part in parts if part not in (None, "")]
    return " · ".join(labels) if labels else _text(_first(target, "artifact_id", "id"))


def _artifact_label(artifact: object) -> str:
    if isinstance(artifact, str):
        return artifact
    artifact_id = _first(artifact, "artifact_id", "id", "port_id")
    kind = _first(artifact, "kind", "artifact_kind")
    media_format = _first(artifact, "format")
    details = [
        _text(value, "")
        for value in (kind, media_format)
        if value not in (None, "")
    ]
    suffix = f" ({' · '.join(details)})" if details else ""
    return f"{_text(artifact_id)}{suffix}"


def _port_label(port: object) -> str:
    if isinstance(port, str):
        return port
    artifact_id = _first(port, "artifact_id", "id")
    port_id = _first(port, "port_id")
    label = _text(artifact_id if artifact_id is not None else port_id)
    kinds = _items(_first(port, "kind_options", "kinds", "kind", "artifact_kind"))
    media_types = _items(_first(port, "media_type_options", "media_types", "media_type"))
    formats = _items(_first(port, "format_options", "formats", "format"))
    details = []
    if kinds:
        details.append("kind: " + _join(kinds))
    if media_types:
        details.append("média: " + _join(media_types))
    if formats:
        details.append("format: " + _join(formats))
    suffix = f" ({'; '.join(details)})" if details else ""
    port_suffix = f" [port {port_id}]" if port_id and port_id != label else ""
    return f"{label}{suffix}{port_suffix}"


def _step_contract(step: object) -> object:
    return _first(step, "contract", "transform_contract", default={})


def _step_requirements(step: object, contract: object) -> object:
    return _first(step, "requirements", default=_get(contract, "requirements", {}))


def _step_cost(step: object, contract: object) -> object:
    return _first(
        step,
        "cost_profile",
        "cost",
        default=_get(contract, "cost_profile", {}),
    )


def _format_resources(step: object, contract: object) -> str:
    requirements = _step_requirements(step, contract)
    cost = _step_cost(step, contract)
    memory_peak = _first(step, "peak_memory_mb", default=_get(cost, "peak_memory_mb"))
    memory_minimum = _get(requirements, "minimum_memory_mb")
    network = _text(_get(requirements, "network", "not_required"))
    gpu = _text(_get(requirements, "gpu", "not_required"))
    external_cost = _first(cost, "external_cost_minor_units")
    currency = _first(cost, "currency")
    if external_cost is None:
        cost_label = "non estimé"
    else:
        unit = f" unité mineure {currency}" if currency else " unités mineures (devise non fournie)"
        cost_label = f"{external_cost}{unit}"

    seconds = _first(cost, "estimated_seconds")
    time_label = f"{seconds} s estimées" if seconds is not None else "durée non estimée"
    memory_parts = []
    if memory_peak is not None:
        memory_parts.append(f"pic estimé {memory_peak} Mo")
    if memory_minimum is not None:
        memory_parts.append(f"minimum requis {memory_minimum} Mo")
    memory_label = ", ".join(memory_parts) if memory_parts else "non estimée"
    return (
        f"RAM {memory_label}; réseau {network}; GPU {gpu}; "
        f"coût externe {cost_label}; {time_label}"
    )


def _format_losses(step: object, contract: object) -> str:
    reversibility = _first(step, "reversibility", default=None)
    if reversibility is None:
        reversibility = _first(contract, "reversibility", default={})
    if not _get(reversibility, "loss_profile"):
        reversibility = {
            "reversible": _first(step, "reversible", default=_get(reversibility, "reversible")),
            "inverse_contract_id": _first(
                step,
                "inverse_contract_id",
                default=_get(reversibility, "inverse_contract_id"),
            ),
            "loss_profile": _first(
                step,
                "loss_profile",
                default=_get(reversibility, "loss_profile", default=_get(contract, "loss_profile")),
            ),
            "losses": _first(step, "losses", default=_get(reversibility, "losses", [])),
        }
    reversible = _get(reversibility, "reversible")
    inverse_id = _get(reversibility, "inverse_contract_id")
    profile = _get(reversibility, "loss_profile")
    losses = _items(_get(reversibility, "losses"))
    if reversible is True and inverse_id:
        inverse_label = f"inverse déclaré : {_text(inverse_id)}"
    elif reversible is False:
        inverse_label = "aucun inverse exact déclaré"
    else:
        inverse_label = "réversibilité non documentée"
    loss_label = _text(profile, "profil inconnu")
    if losses:
        loss_label += f" ({_join(losses)})"
    return f"Réversibilité : {inverse_label}; pertes : {loss_label}"


def _format_step(step: object, index: int) -> list[str]:
    contract = _step_contract(step)
    plugin = _first(step, "plugin", default=_get(contract, "plugin", {}))
    contract_id = _first(
        step,
        "contract_id",
        default=_first(contract, "contract_id", "id"),
    )
    contract_version = _first(
        step,
        "contract_version",
        default=_get(contract, "version"),
    )
    plugin_id = _first(
        step,
        "plugin_id",
        default=_first(plugin, "plugin_id", "id"),
    )
    plugin_version = _first(step, "plugin_version", default=_get(plugin, "version"))
    direction = _first(step, "direction", default=_get(contract, "direction"))
    title = _first(step, "label", "name", default=contract_id)
    version = f" v{_text(contract_version)}" if contract_version is not None else ""
    plugin_label = _text(plugin_id, "plugin inconnu")
    if plugin_version is not None:
        plugin_label += f" v{_text(plugin_version)}"

    inputs = _first(
        step,
        "input_matches",
        "matched_inputs",
        "input_artifacts",
        "input_artifact_ids",
        default=[],
    )
    outputs = _items(
        _first(step, "planned_outputs", "output_artifacts", "output_ports", "outputs", default=[])
    )
    required_capabilities = _first(
        step,
        "required_capabilities",
        default=_get(_step_requirements(step, contract), "capabilities", []),
    )
    provided_capabilities = _first(
        step,
        "provided_capabilities",
        "capabilities",
        default=_get(contract, "capabilities", []),
    )

    lines = [
        f"{index}. {_text(direction, 'opération')} — {_text(title)}{version}",
        f"   Plugin : {plugin_label}",
        f"   Entrées : {_format_inputs(inputs)}",
        f"   Sorties prévues : {_join([_port_label(item) for item in outputs])}",
    ]
    if _items(required_capabilities):
        lines.append(f"   Capacités requises : {_join(required_capabilities)}")
    if _items(provided_capabilities):
        lines.append(f"   Capacités annoncées : {_join(provided_capabilities)}")
    lines.append(f"   Ressources : {_format_resources(step, contract)}")
    lines.append(f"   {_format_losses(step, contract)}")
    step_blockers = _items(_get(step, "blockers", []))
    if step_blockers:
        lines.append("   Blocages de l'étape :")
        lines.extend(f"   - {_describe_reason(item)}" for item in step_blockers)
    step_warnings = _items(_get(step, "warnings", []))
    if step_warnings:
        lines.append("   Points à vérifier :")
        lines.extend(f"   - {_describe_reason(item)}" for item in step_warnings)
    return lines


def _format_inputs(inputs: object) -> str:
    if isinstance(inputs, Mapping):
        ports = []
        for port_id, artifacts in inputs.items():
            labels = _join([_artifact_label(item) for item in _items(artifacts)])
            ports.append(f"{port_id}: {labels}")
        return "; ".join(ports) if ports else "aucun"
    items = _items(inputs)
    if not items:
        return "aucun"
    labels = []
    for item in items:
        port_id = _get(item, "port_id")
        artifacts = _first(item, "artifact_ids", "artifacts", "matched_artifacts")
        if port_id is not None and artifacts is not None:
            labels.append(f"{_text(port_id)}: {_join([_artifact_label(a) for a in _items(artifacts)])}")
        else:
            labels.append(_artifact_label(item))
    return "; ".join(labels)


def _describe_reason(reason: object) -> str:
    if isinstance(reason, str):
        return reason
    code = _first(reason, "code", "kind", "category")
    message = _first(reason, "message", "reason", "description")
    missing = _first(reason, "missing", "missing_capabilities", "requirements")
    text = _text(message, "")
    if missing:
        missing_text = _join(missing)
        text = f"{text} — manquant : {missing_text}" if text else f"manquant : {missing_text}"
    details = _get(reason, "details", {})
    if isinstance(details, Mapping) and details:
        detail_text = "; ".join(
            f"{key}={_join(value) if isinstance(value, (str, Sequence)) else _text(value)}"
            for key, value in details.items()
        )
        text = f"{text} — détails : {detail_text}" if text else f"détails : {detail_text}"
    if code and text:
        return f"{_text(code)} : {text}"
    if code:
        return _text(code)
    return text or _text(reason)


def format_blockers(blockers: Sequence[object]) -> str:
    """Format planner blockers without changing their state."""
    items = _items(blockers)
    if not items:
        return "Aucun blocage déclaré."
    return "\n".join(f"- {_describe_reason(item)}" for item in items)


def format_plan(plan: PlanLike) -> str:
    """Return a French summary of a plan; never load or invoke a transformer."""
    status = _text(_get(plan, "status", "unknown")).strip().lower()
    status_labels = {
        "ready": "prêt à examiner",
        "planned": "prêt à examiner",
        "blocked": "bloqué",
        "unreachable": "cible inaccessible",
        "already_satisfied": "cible déjà satisfaite",
        "complete": "cible déjà satisfaite",
    }
    target = _get(plan, "target")
    steps = _items(_get(plan, "steps", []))
    blockers = _items(_get(plan, "blockers", []))
    warnings = _items(_get(plan, "warnings", []))

    lines = [
        "Plan de transformations OWOW",
        f"Statut : {status_labels.get(status, status or 'inconnu')}",
        f"Cible : {_target_label(target)}",
        "Ce résumé décrit une planification; aucune transformation n'est exécutée.",
    ]

    if steps:
        lines.append("Étapes proposées :")
        for index, step in enumerate(steps, start=1):
            lines.extend(_format_step(step, index))
    else:
        lines.append("Étapes proposées : aucune.")

    if blockers:
        lines.extend(("Blocages :", format_blockers(blockers)))
    if warnings:
        lines.append("Points à vérifier :")
        lines.extend(f"- {_describe_reason(item)}" for item in warnings)
    return "\n".join(lines)
