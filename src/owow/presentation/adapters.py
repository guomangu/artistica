"""Pure, structural summaries of adapter manifests and their declared formats.

This module accepts mappings and objects with public manifest fields. It does
not import adapter implementations, inspect the host for optional packages,
read artifacts, or invoke probes and transforms.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any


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


def _join(values: object, *, empty: str = "aucun") -> str:
    rendered = [_format_label(item) for item in _items(values)]
    return ", ".join(rendered) if rendered else empty


def _format_label(value: object) -> str:
    if isinstance(value, Mapping) or not isinstance(value, (str, bytes)):
        candidate = _first(value, "format", "format_id", "mime_type", "name", "id")
        if candidate is not None:
            return _text(candidate)
    return _text(value)


def _describe(value: object) -> str:
    if isinstance(value, Mapping):
        return "; ".join(f"{key}={_describe(item)}" for key, item in value.items())
    if isinstance(value, (list, tuple, set, frozenset)):
        return ", ".join(_describe(item) for item in value)
    return _text(value)


def _field_formats(value: object) -> list[object]:
    return _items(_first(value, "formats", "native_formats", "supported_formats", default=[]))


def _port_formats(ports: object) -> list[object]:
    formats: list[object] = []
    for port in _items(ports):
        formats.extend(_items(_first(port, "formats", "format_options", default=[])))
    return formats


def _operation_contract(operation: object) -> object:
    return _first(operation, "contract", "transform_contract", default=operation)


def _declared_formats(manifest: object) -> list[object]:
    formats = _field_formats(manifest)
    operations = _items(_first(manifest, "operations", "contracts", "transforms", default=[]))
    for operation in operations:
        contract = _operation_contract(operation)
        formats.extend(_port_formats(_get(contract, "inputs", [])))
        formats.extend(_port_formats(_get(contract, "outputs", [])))
    unique: list[object] = []
    seen: set[str] = set()
    for value in formats:
        rendered = _format_label(value)
        key = rendered.casefold()
        if key not in seen:
            unique.append(value)
            seen.add(key)
    return unique


def _port_summary(ports: object) -> str:
    summaries: list[str] = []
    for port in _items(ports):
        port_id = _text(_first(port, "port_id", "id"), "port")
        kinds = _items(_first(port, "kinds", "kind", default=[]))
        formats = _items(_first(port, "formats", "format_options", default=[]))
        details: list[str] = []
        if kinds:
            details.append("type=" + _join(kinds))
        if formats:
            details.append("format=" + _join(formats))
        suffix = f" ({'; '.join(details)})" if details else " (formats non précisés)"
        summaries.append(port_id + suffix)
    return "; ".join(summaries) if summaries else "aucun port déclaré"


def _requirements(operation: object, contract: object) -> list[str]:
    requirements = _first(operation, "requirements", default=_get(contract, "requirements", {}))
    packages = _items(_first(operation, "dependencies", "packages", default=[]))
    packages.extend(_items(_get(requirements, "packages", [])))
    rendered: list[str] = []
    seen: set[str] = set()
    for package in packages:
        name = _text(
            package if isinstance(package, str) else _first(package, "name", "package", "dependency", "id")
        )
        version = _first(package, "version_constraint", "version", "version_spec")
        optional = _get(package, "optional", False)
        label = name + (f" {version}" if version else "")
        label += " (facultatif)" if optional else " (requis)"
        if label not in seen:
            rendered.append(label)
            seen.add(label)
    return rendered


def _implementation_status(operation: object) -> str:
    available = _get(operation, "implementation_available")
    if available is True:
        return "implémentation déclarée; appel explicite requis"
    if available is False:
        return "implémentation absente; adaptateur/plugin requis"
    return "contrat déclaré; disponibilité de l'implémentation non évaluée"


def _format_operation(operation: object, index: int) -> list[str]:
    contract = _operation_contract(operation)
    contract_id = _text(
        _first(operation, "operation_id", "contract_id", "id", default=_first(contract, "contract_id", "id")),
        f"opération {index}",
    )
    version = _first(operation, "version", default=_get(contract, "version"))
    direction = _text(_first(operation, "direction", default=_get(contract, "direction")), "non déclarée")
    description = _first(operation, "description", default=_get(contract, "description"))
    capabilities = _first(operation, "capabilities", default=_get(contract, "capabilities", []))
    reversibility = _first(operation, "reversibility", default=_get(contract, "reversibility", {}))
    extensions = _get(contract, "extensions", {})
    adapter_metadata = _get(extensions, "owow.adapter", {})
    input_mode = _first(operation, "input_mode", default=_get(adapter_metadata, "input_mode"))
    max_input_bytes = _first(
        operation,
        "max_input_bytes",
        default=_get(adapter_metadata, "max_input_bytes"),
    )
    loss_profile = _first(operation, "loss_profile", default=_get(reversibility, "loss_profile"))
    losses = _first(operation, "losses", default=_get(reversibility, "losses", []))
    inputs = _first(contract, "inputs", default=_get(operation, "inputs", []))
    outputs = _first(contract, "outputs", default=_get(operation, "outputs", []))
    input_formats = _first(operation, "input_formats", "source_formats", default=[])
    output_formats = _first(operation, "output_formats", "target_formats", default=[])
    input_summary = _port_summary(inputs)
    output_summary = _port_summary(outputs)
    if not _items(inputs) and _items(input_formats):
        input_summary = _join(input_formats)
    if not _items(outputs) and _items(output_formats):
        output_summary = _join(output_formats)
    title = f"- {contract_id}"
    if version:
        title += f" v{_text(version)}"
    lines = [
        f"  {title} — {direction}",
    ]
    if description:
        lines.append(f"    Détail : {_text(description)}")
    lines.extend([
        f"    Entrées : {input_summary}",
        f"    Sorties : {output_summary}",
    ])
    if input_mode is not None:
        input_details = f"Mode d'entrée : {_text(input_mode)}"
        if max_input_bytes is not None:
            input_details += f" (plafond {max_input_bytes} octets)"
        elif _text(input_mode) == "bounded-buffer":
            input_details += " (plafond non déclaré)"
        lines.append(f"    {input_details}")
    if _items(capabilities):
        lines.append(f"    Capacités : {_join(capabilities)}")
    if loss_profile is not None:
        loss_text = _text(loss_profile)
        if _items(losses):
            loss_text += f" ({_join(losses)})"
        lines.append(f"    Pertes/réversibilité : {loss_text}")
    dependencies = _requirements(operation, contract)
    if dependencies:
        lines.append("    Dépendances déclarées : " + "; ".join(dependencies))
    lines.append(f"    Disponibilité : {_implementation_status(operation)}")
    return lines


def format_adapter_manifest(manifest: object) -> str:
    """Format one manifest without loading it or inspecting local packages."""

    adapter_id = _text(_first(manifest, "adapter_id", "plugin_id", "id"))
    version = _first(manifest, "version", "plugin_version")
    formats = _declared_formats(manifest)
    capabilities = _first(manifest, "capabilities", default=[])
    operations = _items(_first(manifest, "operations", "contracts", "transforms", default=[]))
    probe_only = _get(manifest, "probe_only", False) is True

    title = adapter_id + (f" v{_text(version)}" if version is not None else "")
    lines = [title]
    if probe_only:
        lines.append("  Mode : sondage structurel uniquement; aucune analyse sémantique ni conversion.")
    lines.append(f"  Formats déclarés : {_join(formats, empty='aucun; formats inconnus restent opaques')}")
    for format_spec in _field_formats(manifest):
        details = _first(format_spec, "limits", "limitations", "description", "probe")
        if details:
            lines.append(f"    {_format_label(format_spec)} : {_describe(details)}")
    if _items(capabilities):
        lines.append(f"  Capacités : {_join(capabilities)}")
    if operations:
        lines.append("  Opérations :")
        for index, operation in enumerate(operations, start=1):
            lines.extend(_format_operation(operation, index))
    elif not probe_only:
        lines.append("  Opérations : aucune transformation déclarée.")
    optional_plugins = _items(_get(manifest, "optional_plugins", []))
    if optional_plugins:
        lines.append("  Plugins facultatifs :")
        for plugin in optional_plugins:
            plugin_name = _text(_first(plugin, "plugin_id", "name", "id"))
            available = _first(plugin, "available", "implementation_available", "loaded")
            if available is False:
                state = "déclaré indisponible/non chargé"
            elif available is True:
                state = "déclaré présent (aucun chargement effectué)"
            else:
                state = "disponibilité non vérifiée"
            plugin_capabilities = _first(plugin, "capabilities", default=[])
            line = f"  - {plugin_name} : {state}"
            if _items(plugin_capabilities):
                line += "; capacités : " + _join(plugin_capabilities)
            requirements = _requirements(plugin, plugin)
            if requirements:
                line += "; dépendances : " + ", ".join(requirements)
            lines.append(line)
    description = _first(manifest, "description", "summary")
    if description:
        lines.append("  Description : " + _text(description))
    return "\n".join(lines)


def _manifest_matches_format(manifest: object, requested_format: str) -> bool:
    requested = requested_format.casefold()
    return any(_format_label(value).casefold() == requested for value in _declared_formats(manifest))


def _operation_matches_format(operation: object, format_name: str) -> bool:
    contract = _operation_contract(operation)
    op_formats = _port_formats(_get(contract, "inputs", [])) + _port_formats(_get(contract, "outputs", []))
    declared = (
        _field_formats(operation)
        + _items(_first(operation, "input_formats", "source_formats", default=[]))
        + _items(_first(operation, "output_formats", "target_formats", default=[]))
    )
    wanted = format_name.casefold()
    return any(_format_label(value).casefold() == wanted for value in [*op_formats, *declared])


def _operation_id(operation: object) -> str:
    contract = _operation_contract(operation)
    return _text(
        _first(operation, "operation_id", "contract_id", "id", default=_first(contract, "contract_id", "id"))
    )


def _operation_direction(operation: object) -> str:
    contract = _operation_contract(operation)
    return _text(_first(operation, "direction", default=_get(contract, "direction")), "").casefold()


def _is_probe_operation(operation: object) -> bool:
    return _operation_direction(operation) in {"probe", "probe_only", "inspect"}


def _operation_plugin_id(operation: object) -> str | None:
    contract = _operation_contract(operation)
    plugin = _first(operation, "plugin", default=_get(contract, "plugin", {}))
    value = _first(operation, "plugin_id", default=_first(plugin, "plugin_id", "id"))
    return _text(value) if value is not None else None


def _optional_plugin_for(operation: object, plugins: list[object]) -> object | None:
    plugin_id = _operation_plugin_id(operation)
    if plugin_id is None:
        return None
    for plugin in plugins:
        candidate = _first(plugin, "plugin_id", "name", "id")
        if candidate is not None and _text(candidate).casefold() == plugin_id.casefold():
            return plugin
    return None


def _operation_is_unavailable(operation: object, plugin: object | None) -> bool:
    if _first(operation, "implementation_available", "available") is False:
        return True
    return plugin is not None and _first(plugin, "available", "implementation_available") is False


def _plugin_matches_format(plugin: object, format_name: str) -> bool:
    wanted = format_name.casefold()
    return any(_format_label(value).casefold() == wanted for value in _field_formats(plugin))


def _unavailable_operation_summary(operation: object, plugin: object | None) -> str:
    contract = _operation_contract(operation)
    plugin_id = _operation_plugin_id(operation)
    plugin_name = (
        _text(_first(plugin, "plugin_id", "name", "id"))
        if plugin is not None
        else plugin_id or "plugin/adaptateur facultatif"
    )
    dependencies = _requirements(operation, contract)
    if plugin is not None:
        dependencies.extend(_requirements(plugin, plugin))
    unique_dependencies = list(dict.fromkeys(dependencies))
    suffix = "; dépendances : " + ", ".join(unique_dependencies) if unique_dependencies else ""
    return f"{_operation_id(operation)} : indisponible; plugin requis : {plugin_name}{suffix}"


def format_format_support(format_name: str, manifests: Iterable[object]) -> str:
    """Explain whether a format has a declared adapter or remains opaque.

    Matching is against declared format identifiers, never file-name suffixes.
    """

    matches = [manifest for manifest in manifests if _manifest_matches_format(manifest, format_name)]
    if not matches:
        return (
            f"{format_name}: opaque — aucun adaptateur ne déclare ce format. "
            "L'extension d'un nom de fichier ne permet pas de déduire sa sémantique."
        )
    lines = [f"{format_name}: format déclaré par {len(matches)} adaptateur(s); aucun n'est chargé par cet aperçu."]
    for manifest in matches:
        adapter_id = _text(_first(manifest, "adapter_id", "plugin_id", "id"))
        probe_only = _get(manifest, "probe_only", False) is True
        operations = _items(_first(manifest, "operations", "contracts", "transforms", default=[]))
        optional_plugins = _items(_get(manifest, "optional_plugins", []))
        matching_operations = [
            operation
            for operation in operations
            if _operation_matches_format(operation, format_name)
            and not (probe_only and _is_probe_operation(operation))
        ]
        optional_operation_records: list[tuple[object, object]] = []
        for plugin in optional_plugins:
            plugin_operations = _items(_get(plugin, "operations", []))
            optional_operation_records.extend(
                (operation, plugin)
                for operation in plugin_operations
                if _operation_matches_format(operation, format_name)
                and not _is_probe_operation(operation)
            )
        if probe_only:
            lines.append(f"  {adapter_id}: sondage de signature/métadonnées structurelles seulement.")
            reported: set[str] = set()
            reported_plugins: set[str] = set()
            for operation in matching_operations:
                plugin = _optional_plugin_for(operation, optional_plugins)
                if _operation_is_unavailable(operation, plugin):
                    summary = _unavailable_operation_summary(operation, plugin)
                    lines.append(f"  {adapter_id} — {summary}.")
                    reported.add(_operation_id(operation))
                    plugin_id = _operation_plugin_id(operation)
                    if plugin_id:
                        reported_plugins.add(plugin_id.casefold())
                else:
                    lines.append(
                        f"  {adapter_id} — opération facultative {_operation_id(operation)} : "
                        f"{_implementation_status(operation)}."
                    )
                    reported.add(_operation_id(operation))
            for operation, plugin in optional_operation_records:
                if _operation_is_unavailable(operation, plugin):
                    operation_id = _operation_id(operation)
                    if operation_id not in reported:
                        lines.append(f"  {adapter_id} — {_unavailable_operation_summary(operation, plugin)}.")
                        reported.add(operation_id)
                        plugin_name = _first(plugin, "plugin_id", "name", "id")
                        if plugin_name is not None:
                            reported_plugins.add(_text(plugin_name).casefold())
                else:
                    operation_id = _operation_id(operation)
                    if operation_id not in reported:
                        lines.append(
                            f"  {adapter_id} — opération facultative {operation_id} : "
                            f"{_implementation_status(operation)}."
                        )
                        reported.add(operation_id)
            for plugin in optional_plugins:
                plugin_matches = _plugin_matches_format(plugin, format_name)
                has_matching_operation = any(owner is plugin for _, owner in optional_operation_records)
                if not plugin_matches and not has_matching_operation:
                    continue
                if _first(plugin, "available", "implementation_available") is False:
                    plugin_name = _text(_first(plugin, "plugin_id", "name", "id"))
                    if plugin_name.casefold() in reported_plugins:
                        continue
                    dependencies = _requirements(plugin, plugin)
                    dependency_note = "; dépendances : " + ", ".join(dependencies) if dependencies else ""
                    lines.append(f"  {adapter_id} — plugin facultatif {plugin_name} indisponible{dependency_note}.")
                    reported_plugins.add(plugin_name.casefold())
            if (
                not matching_operations
                and not optional_operation_records
                and not any(_plugin_matches_format(plugin, format_name) for plugin in optional_plugins)
            ):
                lines.append(f"  {adapter_id}: aucun décodeur/converteur déclaré pour ce format.")
        elif matching_operations or optional_operation_records:
            reported: set[str] = set()
            operation_records = [(operation, None) for operation in matching_operations]
            operation_records.extend(optional_operation_records)
            for operation, declared_plugin in operation_records:
                operation_id = _operation_id(operation)
                if operation_id in reported:
                    continue
                plugin = declared_plugin or _optional_plugin_for(operation, optional_plugins)
                if _operation_is_unavailable(operation, plugin):
                    detail = _unavailable_operation_summary(operation, plugin)
                else:
                    detail = f"{operation_id} : {_implementation_status(operation)}"
                lines.append(f"  {adapter_id} — {detail}.")
                reported.add(operation_id)
        else:
            unavailable_plugins = [
                plugin
                for plugin in optional_plugins
                if _plugin_matches_format(plugin, format_name)
                and _first(plugin, "available", "implementation_available") is False
            ]
            if unavailable_plugins:
                for plugin in unavailable_plugins:
                    plugin_name = _text(_first(plugin, "plugin_id", "name", "id"))
                    dependencies = _requirements(plugin, plugin)
                    dependency_note = "; dépendances : " + ", ".join(dependencies) if dependencies else ""
                    lines.append(
                        f"  {adapter_id} — plugin facultatif {plugin_name} indisponible{dependency_note}."
                    )
            else:
                lines.append(f"  {adapter_id}: format catalogué, aucune opération de transformation ne le cite.")
    return "\n".join(lines)


def format_adapter_inventory(
    manifests: Iterable[object],
    *,
    requested_formats: Iterable[str] = (),
) -> str:
    """Present adapter manifests and optional format lookups as plain text."""

    manifest_list = list(manifests)
    lines = ["Catalogue d'adaptateurs OWOW (inspection déclarative, aucun chargement ni conversion)."]
    if not manifest_list:
        lines.append("Aucun adaptateur déclaré; les formats non reconnus restent opaques.")
    else:
        for index, manifest in enumerate(manifest_list):
            if index:
                lines.append("")
            lines.append(format_adapter_manifest(manifest))
    formats = list(requested_formats)
    if formats:
        lines.extend(("", "État des formats demandés :"))
        lines.extend(format_format_support(format_name, manifest_list) for format_name in formats)
    return "\n".join(lines)


__all__ = ["format_adapter_inventory", "format_adapter_manifest", "format_format_support"]
