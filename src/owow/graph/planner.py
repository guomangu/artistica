"""Pure planner for directed, multi-input/multi-output content transforms.

This module computes plans only.  It never loads a plugin or runs a
transformation; planned outputs are symbolic references until a later system
creates real artifacts.
"""

from __future__ import annotations

import heapq
import hashlib
import itertools
import json
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence

from .registry import TransformRegistry
from .types import (
    Artifact,
    ArtifactPort,
    ArtifactTarget,
    PlanBlocker,
    PlanResult,
    PlanStep,
    PlannedArtifact,
    PortMatch,
    ResourcePolicy,
    TransformContract,
)


@dataclass(frozen=True, slots=True)
class ArtifactRef:
    """The planner's content signature; it never opens or decodes the URI."""

    artifact_id: str
    kind: str
    media_type: str
    format: str
    kind_options: tuple[str, ...] = ()
    media_type_options: tuple[str, ...] = ()
    format_options: tuple[str, ...] = ()
    source_artifact_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _SearchState:
    available: tuple[ArtifactRef, ...]
    steps: tuple[PlanStep, ...]
    applied_operations: frozenset[tuple[str, str, tuple[tuple[str, tuple[str, ...]], ...]]]
    step_capabilities: frozenset[str]
    blockers: tuple[PlanBlocker, ...]
    warnings: tuple[str, ...]
    external_cost: int
    external_cost_currency_valid: bool


class TransformationPlanner:
    """Build a resource-aware plan over registered contract hyperedges."""

    def __init__(
        self,
        registry: TransformRegistry,
        *,
        max_states: int = 10000,
        max_steps: int = 64,
    ) -> None:
        self.registry = registry
        self.max_states = max(1, max_states)
        self.max_steps = max(1, max_steps)

    def plan(
        self,
        source_artifacts: Iterable[Artifact | Mapping[str, Any]],
        target: ArtifactTarget | Mapping[str, Any],
        *,
        resource_policy: ResourcePolicy | Mapping[str, Any] | None = None,
        required_capabilities: Iterable[str] = (),
        available_capabilities: Iterable[str] = (),
        available_packages: Iterable[str] = (),
        excluded_plugins: Iterable[str] = (),
    ) -> PlanResult:
        """Return the best declared path under a lexicographic priority order.

        Required ports must all be satisfiable before their hyperedge can be
        added. Optional ports are matched when present but do not prevent
        planning. Every operation is oriented as declared in its contract.
        ``resource_policy.route_priorities`` selects the metric order; its
        default preserves the historical blockers/cost/duration ordering.
        """

        artifacts = tuple(self._to_ref(item) for item in source_artifacts)
        desired = target if isinstance(target, ArtifactTarget) else ArtifactTarget.from_dict(target)
        policy = (
            resource_policy
            if isinstance(resource_policy, ResourcePolicy)
            else ResourcePolicy.from_dict(resource_policy)
        )
        required_caps = frozenset(required_capabilities) | frozenset(desired.required_capabilities)
        # Host/runtime capabilities are supplied explicitly. Plugin-declared
        # capabilities describe the operations a plugin provides and must not
        # silently satisfy a dependency requirement for the host.
        available_caps = frozenset(available_capabilities)
        packages = frozenset(available_packages)
        excluded = frozenset(excluded_plugins)
        relevant_contracts = self._relevant_contracts(desired)

        initial = _SearchState(
            available=artifacts,
            steps=(),
            applied_operations=frozenset(),
            step_capabilities=frozenset(),
            blockers=(),
            warnings=(),
            external_cost=0,
            external_cost_currency_valid=True,
        )
        sequence = itertools.count()
        queue: list[tuple[tuple[Any, ...], int, _SearchState]] = []
        heapq.heappush(
            queue,
            (self._route_priority_key(initial, policy.route_priorities), next(sequence), initial),
        )
        seen: set[tuple[Any, ...]] = set()
        diagnostics: list[PlanBlocker] = []
        visited = 0

        while queue and visited < self.max_states:
            _, _, state = heapq.heappop(queue)
            visited += 1
            signature = self._state_key(state)
            if signature in seen:
                continue
            seen.add(signature)

            if self._target_matches(state.available, desired):
                missing = sorted(required_caps - state.step_capabilities)
                blockers = list(state.blockers)
                if missing:
                    blockers.append(
                        PlanBlocker(
                            code="target_capability_missing",
                            message="Le plan n'expose pas toutes les capacités demandées.",
                            details={"missing_capabilities": missing},
                        )
                    )
                result = self._result(
                    state,
                    desired,
                    artifacts,
                    blockers,
                    selection_priorities=policy.route_priorities,
                )
                if result.status == "ready":
                    return result
                diagnostics.extend(blockers)
                # Keep searching: another path can satisfy the capabilities or
                # avoid a blocked operation.
                if not state.steps:
                    break

            if len(state.steps) >= self.max_steps:
                diagnostics.append(
                    PlanBlocker(
                        code="max_steps_reached",
                        message=f"Le plan a atteint sa limite de {self.max_steps} opérations.",
                        details={"max_steps": self.max_steps},
                    )
                )
                continue

            for contract in self.registry.all():
                matched = self._match_inputs(contract.inputs, state.available)
                if matched is None:
                    if (contract.contract_id, contract.version) in relevant_contracts:
                        diagnostics.append(self._missing_input_blocker(contract, state.available))
                    continue
                application_key = self._application_key(contract, matched)
                if application_key in state.applied_operations:
                    continue

                step_blockers, step_warnings = self._check_contract(
                    contract,
                    policy=policy,
                    available_capabilities=available_caps,
                    available_packages=packages,
                    excluded_plugins=excluded,
                )
                next_external_cost = state.external_cost + (contract.cost_profile.external_cost_minor_units or 0)
                cost_currency_valid = state.external_cost_currency_valid and self._cost_is_comparable(contract, policy)
                if cost_currency_valid and next_external_cost > policy.max_external_cost_minor_units:
                    step_blockers.append(
                        self._blocker(
                            "path_external_cost_limit_exceeded",
                            "Le coût externe cumulé du chemin dépasse le plafond du projet.",
                            contract,
                            {
                                "estimated_total_minor_units": next_external_cost,
                                "budget_minor_units": policy.max_external_cost_minor_units,
                                "currency": policy.currency,
                            },
                        )
                    )
                diagnostics.extend(step_blockers)
                outputs = self._planned_outputs(contract, len(state.steps) + 1, matched, desired)
                step = PlanStep(
                    sequence=len(state.steps) + 1,
                    contract_id=contract.contract_id,
                    contract_version=contract.version,
                    plugin_id=contract.plugin_id,
                    plugin_version=contract.plugin_version,
                    direction=contract.direction,
                    input_matches=tuple(PortMatch(port_id, artifact_ids) for port_id, artifact_ids in matched),
                    outputs=outputs,
                    capabilities=contract.capabilities,
                    requirements=contract.requirements,
                    cost_profile=contract.cost_profile,
                    reversibility=contract.reversibility,
                    execution=contract.execution,
                    blockers=tuple(step_blockers),
                    warnings=tuple(step_warnings),
                )
                next_state = _SearchState(
                    available=state.available + tuple(self._as_ref(item) for item in outputs),
                    steps=state.steps + (step,),
                    applied_operations=state.applied_operations | {application_key},
                    step_capabilities=state.step_capabilities | frozenset(contract.capabilities),
                    blockers=state.blockers + tuple(step_blockers),
                    warnings=state.warnings + tuple(step_warnings),
                    external_cost=next_external_cost,
                    external_cost_currency_valid=cost_currency_valid,
                )
                heapq.heappush(
                    queue,
                    (
                        self._route_priority_key(next_state, policy.route_priorities),
                        next(sequence),
                        next_state,
                    ),
                )

        if visited >= self.max_states:
            diagnostics.append(
                PlanBlocker(
                    code="search_limit_reached",
                    message=f"La recherche a atteint sa limite de {self.max_states} états.",
                )
            )
        if not diagnostics:
            diagnostics.append(self._no_path_blocker(desired))
        else:
            diagnostics = self._dedupe_blockers(diagnostics)
            if all(item.code not in {"no_path", "search_limit_reached"} for item in diagnostics):
                diagnostics.append(self._no_path_blocker(desired))

        # If at least one structurally promising path reached a target but was
        # blocked, preserve that path for the operator. Search and fallback use
        # the same caller-selected lexicographic comparison.
        blocked_candidates = self._find_blocked_candidate(
            artifacts,
            desired,
            policy,
            required_caps,
            available_caps,
            packages,
            excluded,
        )
        if blocked_candidates is not None:
            return self._result(
                blocked_candidates,
                desired,
                artifacts,
                blocked_candidates.blockers,
                status="blocked",
                selection_priorities=policy.route_priorities,
            )
        return PlanResult(
            status="blocked",
            target=desired,
            steps=(),
            blockers=tuple(diagnostics),
            warnings=(),
            source_artifact_ids=tuple(item.artifact_id for item in artifacts),
            selection_priorities=policy.route_priorities,
        )

    @staticmethod
    def _to_ref(value: Artifact | Mapping[str, Any]) -> ArtifactRef:
        if isinstance(value, Artifact):
            return ArtifactRef(
                artifact_id=value.artifact_id,
                kind=value.kind,
                media_type=value.media_type,
                format=value.format,
                kind_options=(value.kind,),
                media_type_options=(value.media_type,),
                format_options=(value.format,),
                source_artifact_ids=value.provenance.source_artifact_ids,
            )
        provenance = value.get("provenance", {})
        if not isinstance(provenance, Mapping):
            provenance = {}
        return ArtifactRef(
            artifact_id=str(value["artifact_id"]),
            kind=str(value.get("kind", "unknown")),
            media_type=str(value.get("media_type", "application/octet-stream")),
            format=str(value.get("format", "unknown")),
            kind_options=(str(value.get("kind", "unknown")),),
            media_type_options=(str(value.get("media_type", "application/octet-stream")),),
            format_options=(str(value.get("format", "unknown")),),
            source_artifact_ids=tuple(provenance.get("source_artifact_ids", ())),
        )

    @staticmethod
    def _as_ref(value: PlannedArtifact) -> ArtifactRef:
        return ArtifactRef(
            artifact_id=value.artifact_id,
            kind=value.kind or "unknown",
            media_type=value.media_type or "application/octet-stream",
            format=value.format or "unknown",
            kind_options=value.kind_options,
            media_type_options=value.media_type_options,
            format_options=value.format_options,
            source_artifact_ids=(),
        )

    @staticmethod
    def _artifact_matches(artifact: ArtifactRef, port: ArtifactPort) -> bool:
        kinds = artifact.kind_options or (artifact.kind,)
        media_types = artifact.media_type_options or (artifact.media_type,)
        formats = artifact.format_options or (artifact.format,)
        if not set(kinds).intersection(port.kinds):
            return False
        if port.media_types and not set(media_types).intersection(port.media_types):
            return False
        if port.formats and not set(formats).intersection(port.formats):
            return False
        return True

    def _relevant_contracts(self, target: ArtifactTarget) -> frozenset[tuple[str, str]]:
        """Approximate backward reachability by declared artifact kinds."""
        needed_kinds = {target.kind}
        relevant: set[tuple[str, str]] = set()
        changed = True
        contracts = self.registry.all()
        while changed:
            changed = False
            for contract in contracts:
                key = (contract.contract_id, contract.version)
                if key in relevant:
                    continue
                outputs_target = any(
                    target.kind in port.kinds
                    and (target.media_type is None or not port.media_types or target.media_type in port.media_types)
                    and (target.format is None or not port.formats or target.format in port.formats)
                    for port in contract.outputs
                )
                outputs_intermediate = any(
                    bool(needed_kinds.intersection(port.kinds)) for port in contract.outputs
                )
                if not outputs_target and not outputs_intermediate:
                    continue
                relevant.add(key)
                changed = True
                for port in contract.inputs:
                    if not port.optional:
                        needed_kinds.update(port.kinds)
        return frozenset(relevant)

    @staticmethod
    def _missing_input_blocker(
        contract: TransformContract,
        artifacts: Sequence[ArtifactRef],
    ) -> PlanBlocker:
        missing: list[dict[str, Any]] = []
        for port in contract.inputs:
            matched = [item for item in artifacts if TransformationPlanner._artifact_matches(item, port)]
            if not port.optional and len(matched) < port.min_artifacts:
                missing.append(
                    {
                        "port_id": port.port_id,
                        "required_count": port.min_artifacts,
                        "available_count": len(matched),
                        "kinds": list(port.kinds),
                        "media_types": list(port.media_types),
                        "formats": list(port.formats),
                    }
                )
        if missing:
            code = "required_input_unavailable"
            message = "Des artefacts requis pour ce contrat ne sont pas disponibles."
        else:
            code = "input_port_conflict"
            message = "Les artefacts disponibles ne peuvent pas satisfaire tous les ports sans réutilisation."
            missing = [
                {
                    "port_id": port.port_id,
                    "kinds": list(port.kinds),
                    "media_types": list(port.media_types),
                    "formats": list(port.formats),
                }
                for port in contract.inputs
            ]
        return PlanBlocker(
            code=code,
            message=message,
            contract_id=contract.contract_id,
            plugin_id=contract.plugin_id,
            details={"missing_ports": missing},
        )

    @staticmethod
    def _application_key(
        contract: TransformContract,
        matches: tuple[tuple[str, tuple[str, ...]], ...],
    ) -> tuple[str, str, tuple[tuple[str, tuple[str, ...]], ...]]:
        return contract.contract_id, contract.version, matches

    def _match_inputs(
        self,
        ports: Sequence[ArtifactPort],
        artifacts: Sequence[ArtifactRef],
    ) -> tuple[tuple[str, tuple[str, ...]], ...] | None:
        """Assign artifacts deterministically to every required hyperedge port.

        A port takes as many matching artifacts as its maximum allows (all
        matches if that maximum is open). If ports compete for the same items,
        backtracking tries smaller valid cardinalities down to each minimum.
        Artifacts are ordered by ID and more constrained ports are assigned
        first; an optional port may be left empty. Each artifact can satisfy
        only one port in a single invocation.
        """

        candidates_by_index = {
            index: tuple(
                item.artifact_id
                for item in sorted(artifacts, key=lambda value: value.artifact_id)
                if self._artifact_matches(item, port)
            )
            for index, port in enumerate(ports)
        }
        for index, port in enumerate(ports):
            if not port.optional and len(candidates_by_index[index]) < port.min_artifacts:
                return None

        order = sorted(
            range(len(ports)),
            key=lambda index: (ports[index].optional, len(candidates_by_index[index]), index),
        )
        assignment: dict[int, tuple[str, ...]] = {}
        explored = 0
        assignment_limit = 2048

        def assign(position: int, used: frozenset[str]) -> bool:
            nonlocal explored
            if position == len(order):
                return True
            index = order[position]
            port = ports[index]
            available = tuple(
                artifact_id
                for artifact_id in candidates_by_index[index]
                if artifact_id not in used
            )
            if port.optional and len(available) < port.min_artifacts:
                counts: tuple[int, ...] = (0,)
            else:
                maximum = len(available)
                if port.max_artifacts is not None:
                    maximum = min(maximum, port.max_artifacts)
                if maximum < port.min_artifacts:
                    return False
                counts = tuple(range(maximum, port.min_artifacts - 1, -1))
                if port.optional:
                    counts += (0,)

            for count in counts:
                for selection in itertools.combinations(available, count):
                    explored += 1
                    if explored > assignment_limit:
                        return False
                    assignment[index] = tuple(selection)
                    if assign(position + 1, used | frozenset(selection)):
                        return True
            assignment.pop(index, None)
            return False

        if not assign(0, frozenset()):
            return None
        return tuple((port.port_id, assignment.get(index, ())) for index, port in enumerate(ports))

    @staticmethod
    def _target_matches(artifacts: Sequence[ArtifactRef], target: ArtifactTarget) -> bool:
        return any(
            target.kind in (item.kind_options or (item.kind,))
            and (
                target.media_type is None
                or target.media_type in (item.media_type_options or (item.media_type,))
            )
            and (target.format is None or target.format in (item.format_options or (item.format,)))
            for item in artifacts
        )

    @staticmethod
    def _planned_outputs(
        contract: TransformContract,
        sequence: int,
        matched: tuple[tuple[str, tuple[str, ...]], ...],
        target: ArtifactTarget,
    ) -> tuple[PlannedArtifact, ...]:
        outputs: list[PlannedArtifact] = []
        input_identity = tuple((port_id, ids) for port_id, ids in matched)
        for port in contract.outputs:
            # Port arrays describe valid alternatives. Keep every option in
            # the plan so a requested target or a later edge can choose one.
            kind = target.kind if target.kind in port.kinds else port.kinds[0]
            media_type = (
                target.media_type
                if target.media_type in port.media_types
                else (port.media_types[0] if port.media_types else None)
            )
            output_format = (
                target.format
                if target.format in port.formats
                else (port.formats[0] if port.formats else None)
            )
            # The planner promises only the minimum declared output count;
            # additional outputs up to max_artifacts remain a plugin choice.
            output_count = port.min_artifacts
            for item_index in range(1, output_count + 1):
                identity = json.dumps(
                    [contract.contract_id, contract.version, sequence, input_identity, port.port_id, item_index],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode("utf-8")
                artifact_id = "planned:" + hashlib.sha256(identity).hexdigest()[:32]
                outputs.append(
                    PlannedArtifact(
                        artifact_id=artifact_id,
                        kind=kind,
                        kind_options=port.kinds,
                        media_type=media_type,
                        format=output_format,
                        media_type_options=port.media_types,
                        format_options=port.formats,
                        port_id=port.port_id,
                        source_contract_id=contract.contract_id,
                    )
                )
        return tuple(outputs)

    def _check_contract(
        self,
        contract: TransformContract,
        *,
        policy: ResourcePolicy,
        available_capabilities: frozenset[str],
        available_packages: frozenset[str],
        excluded_plugins: frozenset[str],
    ) -> tuple[list[PlanBlocker], list[str]]:
        blockers: list[PlanBlocker] = []
        warnings: list[str] = []
        plugin = self.registry.plugins.get(contract.plugin_id, contract.plugin_version)
        if contract.plugin_id in excluded_plugins:
            blockers.append(self._blocker("plugin_excluded", "Le plugin est exclu par la politique du projet.", contract))
        elif plugin is None:
            blockers.append(self._blocker("plugin_unavailable", "Le plugin déclaré n'est pas enregistré.", contract))
        elif not plugin.enabled:
            blockers.append(self._blocker("plugin_disabled", "Le plugin est désactivé.", contract))

        missing_caps = sorted(set(contract.requirements.capabilities) - set(available_capabilities))
        if missing_caps:
            blockers.append(
                self._blocker(
                    "capability_unavailable",
                    "Des capacités d'exécution requises ne sont pas disponibles.",
                    contract,
                    {"missing_capabilities": missing_caps},
                )
            )

        missing_packages = sorted(
            requirement.name
            for requirement in contract.requirements.packages
            if not requirement.optional and requirement.name not in available_packages
        )
        if missing_packages:
            blockers.append(
                self._blocker(
                    "dependency_unavailable",
                    "Des dépendances obligatoires du plugin ne sont pas installées.",
                    contract,
                    {"missing_packages": missing_packages},
                )
            )
        optional_missing = sorted(
            requirement.name
            for requirement in contract.requirements.packages
            if requirement.optional and requirement.name not in available_packages
        )
        if optional_missing:
            warnings.append("Dépendances optionnelles absentes : " + ", ".join(optional_missing))

        if contract.requirements.network in {"optional", "required"} and not policy.allow_network:
            blockers.append(
                self._blocker(
                    "network_not_allowed",
                    "Le contrat demande un accès réseau interdit par la politique du projet.",
                    contract,
                )
            )
        if contract.requirements.gpu in {"optional", "required"} and not policy.allow_gpu:
            blockers.append(
                self._blocker(
                    "gpu_not_allowed",
                    "Le contrat déclare un accès GPU interdit par la politique du projet.",
                    contract,
                )
            )
        if contract.requirements.gpu == "required" and not any(
            capability == "gpu" or capability.startswith("gpu.")
            for capability in available_capabilities
        ):
            blockers.append(
                self._blocker(
                    "gpu_unavailable",
                    "Le contrat exige un GPU qui n'est pas déclaré disponible.",
                    contract,
                )
            )

        memory = max(
            contract.requirements.minimum_memory_mb or 0,
            contract.cost_profile.peak_memory_mb or 0,
        )
        if memory > policy.max_memory_mb:
            blockers.append(
                self._blocker(
                    "memory_limit_exceeded",
                    f"Le contrat requiert jusqu'à {memory} MB, au-dessus de la limite {policy.max_memory_mb} MB.",
                    contract,
                    {"required_memory_mb": memory, "max_memory_mb": policy.max_memory_mb},
                )
            )

        external = contract.cost_profile.external_cost_minor_units
        if external is None:
            blockers.append(
                self._blocker(
                    "external_cost_unknown",
                    "Le coût externe n'est pas estimé; une estimation absente n'est pas considérée comme gratuite.",
                    contract,
                    {
                        "status": "unknown",
                        "estimated_minor_units": None,
                        "budget_minor_units": policy.max_external_cost_minor_units,
                        "budget_currency": policy.currency,
                    },
                )
            )
        elif external > 0 and not contract.cost_profile.currency:
            blockers.append(
                self._blocker(
                    "external_cost_currency_missing",
                    "La devise du coût externe est absente; le budget est bloqué par prudence.",
                    contract,
                    {
                        "status": "unknown/currency_missing",
                        "estimated_minor_units": external,
                        "budget_minor_units": policy.max_external_cost_minor_units,
                        "budget_currency": policy.currency,
                    },
                )
            )
        elif external > 0 and not policy.currency:
            blockers.append(
                self._blocker(
                    "budget_currency_missing",
                    "La devise du plafond est absente; le coût externe ne peut pas être comparé au budget.",
                    contract,
                    {
                        "status": "unknown/currency_missing",
                        "estimated_minor_units": external,
                        "estimate_currency": contract.cost_profile.currency,
                        "budget_minor_units": policy.max_external_cost_minor_units,
                    },
                )
            )
        elif external > 0 and contract.cost_profile.currency != policy.currency:
            blockers.append(
                self._blocker(
                    "currency_mismatch",
                    "La devise de l'estimation ne correspond pas au plafond du projet.",
                    contract,
                    {
                        "status": "unknown/currency_mismatch",
                        "estimate_currency": contract.cost_profile.currency,
                        "policy_currency": policy.currency,
                    },
                )
            )

        if not contract.execution.deterministic:
            warnings.append("Opération non déterministe : le même plan peut produire des octets différents.")
        if contract.reversibility.loss_profile != "none":
            warnings.append(
                "Pertes déclarées : "
                + (", ".join(contract.reversibility.losses) or contract.reversibility.loss_profile)
            )
        return blockers, warnings

    @staticmethod
    def _cost_is_comparable(contract: TransformContract, policy: ResourcePolicy) -> bool:
        """Whether this step's minor-unit amount can be added to the budget.

        Zero has no currency conversion ambiguity. A positive estimate is
        comparable only when both sides declare the same currency. Unknown or
        mismatched amounts are already reported by ``_check_contract`` and
        permanently disable cumulative comparisons for this path.
        """
        amount = contract.cost_profile.external_cost_minor_units
        if amount is None:
            return False
        if amount == 0:
            return True
        return bool(
            contract.cost_profile.currency
            and policy.currency
            and contract.cost_profile.currency == policy.currency
        )

    @staticmethod
    def _blocker(
        code: str,
        message: str,
        contract: TransformContract,
        details: Mapping[str, Any] | None = None,
    ) -> PlanBlocker:
        return PlanBlocker(
            code=code,
            message=message,
            contract_id=contract.contract_id,
            plugin_id=contract.plugin_id,
            details=details or {},
        )

    @staticmethod
    def _state_key(state: _SearchState) -> tuple[Any, ...]:
        signatures = tuple(
            sorted(
                (
                    item.artifact_id,
                    item.kind,
                    item.kind_options,
                    item.media_type,
                    item.media_type_options,
                    item.format,
                    item.format_options,
                )
                for item in state.available
            )
        )
        return signatures, state.applied_operations, tuple(item.code for item in state.blockers)

    @staticmethod
    def _result(
        state: _SearchState,
        target: ArtifactTarget,
        sources: Sequence[ArtifactRef],
        blockers: Sequence[PlanBlocker],
        *,
        status: str | None = None,
        selection_priorities: tuple[str, ...],
    ) -> PlanResult:
        unique = TransformationPlanner._dedupe_blockers(blockers)
        return PlanResult(
            status=status or ("ready" if not unique else "blocked"),
            target=target,
            steps=state.steps,
            blockers=tuple(unique),
            warnings=state.warnings,
            source_artifact_ids=tuple(item.artifact_id for item in sources),
            selection_priorities=selection_priorities,
        )

    @staticmethod
    def _route_priority_key(
        state: _SearchState,
        priorities: Sequence[str],
    ) -> tuple[Any, ...]:
        """Build caller-ordered metrics and a stable, registration-free tie-break."""
        primary: list[Any] = []
        for metric in priorities:
            if metric == "blockers":
                primary.append(len(state.blockers))
            elif metric == "preservation":
                loss_ranks = {"none": 0, "known_loss": 1, "lossy": 2, "unknown": 3}
                ranks = [loss_ranks.get(step.reversibility.loss_profile, 3) for step in state.steps]
                primary.append(
                    (
                        sum(not step.reversibility.reversible for step in state.steps),
                        max(ranks, default=0),
                        sum(ranks),
                        sum(len(step.reversibility.losses) for step in state.steps),
                    )
                )
            elif metric == "external_cost":
                # Unknown/incomparable costs sort after declared comparable
                # amounts; incomparable amounts are not summed or interpreted
                # as free and fall through to the stable structural tie-break.
                primary.append(
                    (0, state.external_cost)
                    if state.external_cost_currency_valid
                    else (1, 0)
                )
            elif metric == "duration":
                known_durations = [
                    step.cost_profile.estimated_seconds
                    for step in state.steps
                    if step.cost_profile.estimated_seconds is not None
                ]
                unknown_count = len(state.steps) - len(known_durations)
                # Unknown estimates are never treated as zero. Prefer routes
                # with fewer unknown stages, then compare only the known sum.
                primary.append((unknown_count, sum(known_durations)))
            elif metric == "peak_memory":
                known_peaks = [
                    (
                        max(
                            step.requirements.minimum_memory_mb
                            if step.requirements.minimum_memory_mb is not None
                            else 0,
                            step.cost_profile.peak_memory_mb,
                        )
                    )
                    for step in state.steps
                    if step.cost_profile.peak_memory_mb is not None
                ]
                unknown_count = len(state.steps) - len(known_peaks)
                # A minimum requirement does not make an absent peak estimate
                # complete. It only contributes to a known peak estimate.
                primary.append((unknown_count, max(known_peaks, default=0)))
            elif metric == "steps":
                primary.append(len(state.steps))

        route_signature = tuple(
            (
                step.contract_id,
                step.contract_version,
                step.plugin_id,
                step.plugin_version,
                tuple(
                    sorted(
                        (match.port_id, tuple(sorted(match.artifact_ids)))
                        for match in step.input_matches
                    )
                ),
            )
            for step in state.steps
        )
        available_signature = tuple(
            sorted(
                (
                    item.artifact_id,
                    item.kind,
                    item.kind_options,
                    item.media_type,
                    item.media_type_options,
                    item.format,
                    item.format_options,
                )
                for item in state.available
            )
        )
        blocker_signature = tuple(
            sorted(
                (item.code, item.contract_id or "", item.plugin_id or "", item.message)
                for item in state.blockers
            )
        )
        return tuple(primary) + ((route_signature, available_signature, blocker_signature),)

    @staticmethod
    def _dedupe_blockers(values: Sequence[PlanBlocker]) -> list[PlanBlocker]:
        result: list[PlanBlocker] = []
        seen: set[tuple[Any, ...]] = set()
        for item in values:
            key = (
                item.code,
                item.contract_id,
                item.plugin_id,
                item.message,
                TransformationPlanner._freeze(item.details),
            )
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    @staticmethod
    def _freeze(value: Any) -> Any:
        if isinstance(value, Mapping):
            return tuple(sorted((str(key), TransformationPlanner._freeze(item)) for key, item in value.items()))
        if isinstance(value, (list, tuple, set, frozenset)):
            return tuple(TransformationPlanner._freeze(item) for item in value)
        return value

    @staticmethod
    def _no_path_blocker(target: ArtifactTarget) -> PlanBlocker:
        description = target.kind
        if target.media_type:
            description += f" ({target.media_type})"
        if target.format:
            description += f"/{target.format}"
        return PlanBlocker(
            code="no_path",
            message=f"Aucun chemin déclaré ne produit la cible {description} depuis les artefacts disponibles.",
            details={
                "target": target.to_dict(),
                "hint": "Vérifiez les formats, plugins, capacités et entrées requises des contrats.",
            },
        )

    def _find_blocked_candidate(
        self,
        sources: tuple[ArtifactRef, ...],
        target: ArtifactTarget,
        policy: ResourcePolicy,
        required_caps: frozenset[str],
        available_caps: frozenset[str],
        packages: frozenset[str],
        excluded: frozenset[str],
    ) -> _SearchState | None:
        """Find the best target plan, including operations that are blocked."""
        initial = _SearchState(
            available=sources,
            steps=(),
            applied_operations=frozenset(),
            step_capabilities=frozenset(),
            blockers=(),
            warnings=(),
            external_cost=0,
            external_cost_currency_valid=True,
        )
        sequence = itertools.count()
        queue: list[tuple[tuple[Any, ...], int, _SearchState]] = [
            (self._route_priority_key(initial, policy.route_priorities), next(sequence), initial)
        ]
        seen: set[tuple[Any, ...]] = set()
        candidates: list[_SearchState] = []
        visited = 0
        while queue and visited < self.max_states:
            _, _, state = heapq.heappop(queue)
            visited += 1
            key = self._state_key(state)
            if key in seen:
                continue
            seen.add(key)
            if self._target_matches(state.available, target):
                missing = sorted(required_caps - state.step_capabilities)
                blockers = list(state.blockers)
                if missing:
                    blockers.append(
                        PlanBlocker(
                            code="target_capability_missing",
                            message="Le plan n'expose pas toutes les capacités demandées.",
                            details={"missing_capabilities": missing},
                        )
                    )
                candidate = _SearchState(
                    state.available,
                    state.steps,
                    state.applied_operations,
                    state.step_capabilities,
                    tuple(self._dedupe_blockers(blockers)),
                    state.warnings,
                    state.external_cost,
                    state.external_cost_currency_valid,
                )
                candidates.append(candidate)
            if len(state.steps) >= self.max_steps:
                continue
            for contract in self.registry.all():
                matched = self._match_inputs(contract.inputs, state.available)
                if matched is None:
                    continue
                application_key = self._application_key(contract, matched)
                if application_key in state.applied_operations:
                    continue
                blockers, warnings = self._check_contract(
                    contract,
                    policy=policy,
                    available_capabilities=available_caps,
                    available_packages=packages,
                    excluded_plugins=excluded,
                )
                next_external_cost = state.external_cost + (contract.cost_profile.external_cost_minor_units or 0)
                cost_currency_valid = state.external_cost_currency_valid and self._cost_is_comparable(contract, policy)
                if cost_currency_valid and next_external_cost > policy.max_external_cost_minor_units:
                    blockers.append(
                        self._blocker(
                            "path_external_cost_limit_exceeded",
                            "Le coût externe cumulé du chemin dépasse le plafond du projet.",
                            contract,
                            {
                                "estimated_total_minor_units": next_external_cost,
                                "budget_minor_units": policy.max_external_cost_minor_units,
                                "currency": policy.currency,
                            },
                        )
                    )
                outputs = self._planned_outputs(contract, len(state.steps) + 1, matched, target)
                step = PlanStep(
                    sequence=len(state.steps) + 1,
                    contract_id=contract.contract_id,
                    contract_version=contract.version,
                    plugin_id=contract.plugin_id,
                    plugin_version=contract.plugin_version,
                    direction=contract.direction,
                    input_matches=tuple(PortMatch(port_id, artifact_ids) for port_id, artifact_ids in matched),
                    outputs=outputs,
                    capabilities=contract.capabilities,
                    requirements=contract.requirements,
                    cost_profile=contract.cost_profile,
                    reversibility=contract.reversibility,
                    execution=contract.execution,
                    blockers=tuple(blockers),
                    warnings=tuple(warnings),
                )
                next_state = _SearchState(
                    available=state.available + tuple(self._as_ref(item) for item in outputs),
                    steps=state.steps + (step,),
                    applied_operations=state.applied_operations | {application_key},
                    step_capabilities=state.step_capabilities | frozenset(contract.capabilities),
                    blockers=state.blockers + tuple(blockers),
                    warnings=state.warnings + tuple(warnings),
                    external_cost=next_external_cost,
                    external_cost_currency_valid=cost_currency_valid,
                )
                heapq.heappush(
                    queue,
                    (
                        self._route_priority_key(next_state, policy.route_priorities),
                        next(sequence),
                        next_state,
                    ),
                )
        if not candidates:
            return None
        return min(candidates, key=lambda item: self._route_priority_key(item, policy.route_priorities))


def plan_transformations(
    registry: TransformRegistry,
    source_artifacts: Iterable[Artifact | Mapping[str, Any]],
    target: ArtifactTarget | Mapping[str, Any],
    **options: Any,
) -> PlanResult:
    """Convenience wrapper for callers that prefer a function API."""
    return TransformationPlanner(registry).plan(source_artifacts, target, **options)
