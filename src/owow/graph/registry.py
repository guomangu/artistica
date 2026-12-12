"""Plugin and transform contract catalogs with explicit, lazy loading."""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Mapping

from .types import PluginDescriptor, TransformContract


class RegistryError(ValueError):
    """Raised when a plugin or transform descriptor is inconsistent."""


PluginLoader = Callable[[], Any]


class PluginRegistry:
    """Stores plugin metadata without importing plugin implementations.

    Registering or planning with a plugin never calls its loader.  Loading is
    an explicit operation, which lets callers inspect capabilities and resource
    requirements without importing optional dependencies.
    """

    def __init__(self) -> None:
        self._plugins: dict[tuple[str, str], PluginDescriptor] = {}
        self._loaders: dict[tuple[str, str], PluginLoader] = {}

    def register(
        self,
        descriptor: PluginDescriptor | Mapping[str, Any],
        *,
        loader: PluginLoader | None = None,
    ) -> PluginDescriptor:
        plugin = descriptor if isinstance(descriptor, PluginDescriptor) else PluginDescriptor.from_dict(descriptor)
        key = (plugin.plugin_id, plugin.version)
        if key in self._plugins:
            raise RegistryError(f"Le plugin {plugin.plugin_id}@{plugin.version} est déjà enregistré.")
        self._plugins[key] = plugin
        if loader is not None:
            self._loaders[key] = loader
        return plugin

    def get(self, plugin_id: str, version: str | None = None) -> PluginDescriptor | None:
        if version is not None:
            return self._plugins.get((plugin_id, version))
        matches = [plugin for (name, _), plugin in self._plugins.items() if name == plugin_id]
        if not matches:
            return None
        return sorted(matches, key=lambda item: item.version)[-1]

    def all(self) -> tuple[PluginDescriptor, ...]:
        return tuple(self._plugins[key] for key in sorted(self._plugins))

    def available_capabilities(self) -> frozenset[str]:
        return frozenset(
            capability
            for plugin in self._plugins.values()
            if plugin.enabled
            for capability in plugin.capabilities
        )

    def load_explicitly(self, plugin_id: str, version: str | None = None) -> Any:
        """Load exactly one plugin after an explicit caller request.

        A registered callback is preferred.  Otherwise the descriptor must
        provide ``module:attribute`` as its entrypoint.  No module is imported
        by ``get``, ``all``, registry discovery, or the planner.
        """

        plugin = self.get(plugin_id, version)
        if plugin is None:
            raise RegistryError(f"Plugin inconnu : {plugin_id}.")
        if not plugin.enabled:
            raise RegistryError(f"Le plugin {plugin.plugin_id}@{plugin.version} est désactivé.")
        key = (plugin.plugin_id, plugin.version)
        loader = self._loaders.get(key)
        if loader is not None:
            return loader()
        if not plugin.entrypoint or ":" not in plugin.entrypoint:
            raise RegistryError(
                f"Aucun loader explicite ni entrypoint module:attribut pour {plugin.plugin_id}."
            )
        module_name, attribute_name = plugin.entrypoint.split(":", 1)
        if not module_name or not attribute_name:
            raise RegistryError(f"Entrypoint invalide pour {plugin.plugin_id}.")
        module = importlib.import_module(module_name)
        try:
            return getattr(module, attribute_name)
        except AttributeError as exc:
            raise RegistryError(f"Attribut absent de l'entrypoint {plugin.entrypoint}.") from exc


class TransformRegistry:
    """Catalogs versioned transform contracts separately from plugin code."""

    def __init__(self, plugins: PluginRegistry | None = None) -> None:
        self.plugins = plugins or PluginRegistry()
        self._contracts: dict[tuple[str, str], TransformContract] = {}

    def register(
        self,
        contract: TransformContract | Mapping[str, Any],
        *,
        require_plugin_descriptor: bool = False,
    ) -> TransformContract:
        item = contract if isinstance(contract, TransformContract) else TransformContract.from_dict(contract)
        self._validate_contract(item)
        key = (item.contract_id, item.version)
        if key in self._contracts:
            raise RegistryError(f"Le contrat {item.contract_id}@{item.version} est déjà enregistré.")
        plugin = self.plugins.get(item.plugin_id, item.plugin_version)
        if require_plugin_descriptor and plugin is None:
            raise RegistryError(f"Le plugin {item.plugin_id}@{item.plugin_version} n'est pas déclaré.")
        if plugin is not None:
            undeclared = set(item.capabilities) - set(plugin.capabilities)
            if undeclared:
                raise RegistryError(
                    f"Le contrat {item.contract_id} expose des capacités absentes du plugin : "
                    + ", ".join(sorted(undeclared))
                )
        self._contracts[key] = item
        return item

    @staticmethod
    def _validate_contract(contract: TransformContract) -> None:
        if contract.schema_version != "1.0.0":
            raise RegistryError(f"Version de schéma non prise en charge : {contract.schema_version}.")
        if not contract.contract_id or not contract.plugin_id or not contract.plugin_version:
            raise RegistryError("Un contrat doit déclarer son identifiant et son plugin versionné.")
        if contract.direction not in {"analyze", "synthesize", "convert", "package"}:
            raise RegistryError(f"Direction inconnue dans {contract.contract_id}: {contract.direction}.")
        if not contract.inputs or not contract.outputs:
            raise RegistryError(f"Le contrat {contract.contract_id} doit déclarer inputs et outputs.")
        if not contract.capabilities:
            raise RegistryError(f"Le contrat {contract.contract_id} doit déclarer au moins une capacité.")
        for port in (*contract.inputs, *contract.outputs):
            if not port.port_id or not port.kinds:
                raise RegistryError(f"Port incomplet dans le contrat {contract.contract_id}.")
            if port.min_artifacts < 1:
                raise RegistryError(f"min_artifacts doit être positif dans {contract.contract_id}.")
            if port.max_artifacts is not None and port.max_artifacts < port.min_artifacts:
                raise RegistryError(f"Cardinalité incohérente dans {contract.contract_id}/{port.port_id}.")
        if contract.reversibility.reversible and not contract.reversibility.inverse_contract_id:
            raise RegistryError(
                f"Le contrat {contract.contract_id} revendique un inverse sans inverse_contract_id."
            )
        if contract.reversibility.reversible and contract.reversibility.loss_profile != "none":
            raise RegistryError(
                f"Le contrat {contract.contract_id} ne peut pas être exact avec des pertes déclarées."
            )
        if contract.reversibility.loss_profile in {"known_loss", "lossy"} and not contract.reversibility.losses:
            raise RegistryError(
                f"Le contrat {contract.contract_id} doit nommer ses pertes déclarées."
            )
        if contract.reversibility.loss_profile == "none" and contract.reversibility.losses:
            raise RegistryError(
                f"Le contrat {contract.contract_id} ne peut pas déclarer des pertes avec loss_profile=none."
            )
        if contract.requirements.network not in {"not_required", "optional", "required"}:
            raise RegistryError(f"Valeur network inconnue dans {contract.contract_id}.")
        if contract.requirements.gpu not in {"not_required", "optional", "required"}:
            raise RegistryError(f"Valeur gpu inconnue dans {contract.contract_id}.")
        if contract.execution.output_policy not in {"new_artifact", "new_version"}:
            raise RegistryError(f"Politique de sortie invalide dans {contract.contract_id}.")

    def get(self, contract_id: str, version: str | None = None) -> TransformContract | None:
        if version is not None:
            return self._contracts.get((contract_id, version))
        matches = [contract for (name, _), contract in self._contracts.items() if name == contract_id]
        if not matches:
            return None
        return sorted(matches, key=lambda item: item.version)[-1]

    def all(self) -> tuple[TransformContract, ...]:
        return tuple(self._contracts[key] for key in sorted(self._contracts))

    def for_plugin(self, plugin_id: str, version: str | None = None) -> tuple[TransformContract, ...]:
        return tuple(
            contract
            for contract in self.all()
            if contract.plugin_id == plugin_id
            and (version is None or contract.plugin_version == version)
        )

    def inverse_for(self, contract: TransformContract) -> TransformContract | None:
        """Return only the contract explicitly named as the inverse."""
        inverse_id = contract.reversibility.inverse_contract_id
        if not contract.reversibility.reversible or inverse_id is None:
            return None
        return self.get(inverse_id)
