"""Explicit, bounded execution of a previously planned content graph.

Nothing in this module runs at import time. ``RuntimeEngine.execute`` is the
only entry point that opens artifacts or invokes an already registered handler;
it never loads a plugin. Outputs are staged as new files and published through
``ProjectStore`` after every output stream for a step has completed.
"""

from __future__ import annotations

import hashlib
import os
import platform
import sysconfig
import tempfile
import uuid
from contextlib import ExitStack
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ..adapters.base import (
    AdapterUnavailableError,
    AdapterHandler,
    AdapterManifest,
    AdapterOperation,
    AdapterOutputBatch,
    AdapterRegistry,
    ArtifactReader,
    ExecutionContext,
    source_tree_sha256,
)
from ..graph.registry import TransformRegistry
from ..graph.types import (
    ArtifactTarget,
    CostProfile,
    ExecutionProfile,
    PlanBlocker,
    PlanResult,
    PlanStep,
    PlannedArtifact,
    PluginRequirement,
    PortMatch,
    Requirements,
    ResourcePolicy,
    Reversibility,
)
from ..storage.hashing import canonical_json_bytes, sha256_json
from ..storage.store import ProjectStore
from .envelope import (
    EnvelopeBudget as _PlanNormalizationBudget,
    EnvelopeValidationError as _PlanNormalizationFailure,
    canonical_json_bytes_bounded,
)
from .models import (
    ApprovalRequest,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStepResult,
    RuntimeLimits,
    _snapshot_execution_request,
)

_EMPTY_PARAMETERS_SHA256 = "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a"


class _Blocked(Exception):
    def __init__(self, code: str, message: str, *, details: Mapping[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.details = dict(details or {})


@dataclass(frozen=True, slots=True)
class _Step:
    index: int
    sequence: int
    data: Mapping[str, Any]
    contract: Any
    adapter: AdapterManifest
    operation: AdapterOperation
    handler: AdapterHandler | None
    input_ports: Mapping[str, Any]
    output_ports: Mapping[str, Any]
    environment: Mapping[str, Any] | None = None


def _supports_runtime_parameter_sha256(store: Any) -> bool:
    """Use the digest path only for a base store without method shadowing."""

    if type(store) is not ProjectStore:
        return False
    method_names = (
        "prepare_transform_run",
        "find_cached_run",
        "record_cached_run",
        "_prepare_transform_run_with_parameter_sha256",
        "_find_cached_run_with_parameter_sha256",
        "_record_cached_run_with_parameter_sha256",
        "_cache_details",
        "_prepare_transform_run",
        "_find_cached_run",
        "_record_cached_run",
        "_validate_runtime_parameter_sha256",
    )
    if any(name in vars(store) for name in method_names):
        return False
    return all(
        getattr(getattr(store, name, None), "__func__", None)
        is getattr(ProjectStore, name)
        for name in method_names[:6]
    )


class _SharedReadBudget:
    def __init__(self, limit: int):
        self.remaining = limit


class _SharedChunkBudget:
    def __init__(self, limit: int):
        self.limit = limit
        self.used = 0


class _LimitedReader:
    """Forward-only wrapper that rejects unbounded reads and enforces byte budgets."""

    def __init__(
        self,
        reader: ArtifactReader,
        *,
        artifact_size: int,
        artifact_limit: int,
        chunk_size: int,
        shared_budget: _SharedReadBudget,
    ):
        self._reader = reader
        self._artifact_size = artifact_size
        self._artifact_limit = artifact_limit
        self._chunk_size = chunk_size
        self._shared_budget = shared_budget
        self._read = 0

    def read(self, size: int) -> bytes:
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise _Blocked("unbounded_read", "Le handler a demandé une lecture non bornée.")
        if size == 0:
            return b""
        if self._read == self._artifact_size:
            return b""
        if self._read >= self._artifact_limit or self._shared_budget.remaining <= 0:
            raise _Blocked("input_limit_exceeded", "Le handler a dépassé le budget de lecture.")
        allowed = min(
            size,
            self._chunk_size,
            self._artifact_limit - self._read,
            self._shared_budget.remaining,
            self._artifact_size - self._read,
        )
        if allowed <= 0:
            raise _Blocked("input_limit_exceeded", "Le handler a dépassé le budget de lecture.")
        chunk = self._reader.read(allowed)
        if not isinstance(chunk, bytes) or len(chunk) > allowed:
            raise _Blocked("invalid_reader", "Le stockage a retourné un bloc binaire invalide.")
        self._read += len(chunk)
        self._shared_budget.remaining -= len(chunk)
        return chunk


@dataclass(frozen=True, slots=True)
class _StagedOutput:
    planned_id: str
    actual_id: str
    port_id: str
    path: Path
    sha256: str
    size_bytes: int
    metadata: Mapping[str, Any]


def _get(value: object, key: str, default: Any = None) -> Any:
    if isinstance(value, Mapping):
        return value.get(key, default)
    return getattr(value, key, default)


_PLAN_TO_DICT_TYPES = frozenset(
    {
        ArtifactTarget,
        CostProfile,
        ExecutionProfile,
        PlanBlocker,
        PlanResult,
        PlanStep,
        PlannedArtifact,
        PluginRequirement,
        PortMatch,
        Requirements,
        Reversibility,
    }
)


def _plan_key_text(key: Any, budget: _PlanNormalizationBudget, depth: int) -> str:
    budget.consume_node(depth)
    if type(key) is str:
        rendered = key
    elif type(key) is int:
        rendered = budget.integer_text(key)
        return rendered
    elif type(key) is bool:
        rendered = "True" if key else "False"
    elif key is None:
        rendered = "None"
    elif type(key) is float:
        rendered = str(key)
    else:
        # Arbitrary __str__ methods can allocate or execute unbounded work.
        raise _PlanNormalizationFailure("plan object key is not a JSON scalar")
    budget.consume_text(rendered)
    return rendered


def _preflight_plan_value(
    value: Any,
    budget: _PlanNormalizationBudget,
    *,
    depth: int = 0,
    active: set[int] | None = None,
    allow_plan_dataclass: bool = False,
) -> None:
    """Inspect an object graph before any dataclass ``to_dict`` allocation."""

    if active is None:
        active = set()
    budget.consume_node(depth)

    if type(value) is str:
        budget.consume_text(value)
        return
    if value is None:
        budget.consume_text("null")
        return
    if type(value) is bool:
        budget.consume_text("true" if value else "false")
        return
    if type(value) is int:
        budget.integer_text(value)
        return
    if type(value) is float:
        budget.consume_text(repr(value))
        return

    if (
        isinstance(value, Mapping)
        or isinstance(value, (list, tuple))
        or type(value) in _PLAN_TO_DICT_TYPES
    ):
        identity = id(value)
        if identity in active:
            raise _PlanNormalizationFailure("cyclic plan data")
        active.add(identity)
        try:
            if isinstance(value, Mapping):
                if type(value) is not dict:
                    raise _PlanNormalizationFailure(
                        "PlanResult mappings must use built-in dict containers"
                    )
                for key in value:
                    _plan_key_text(key, budget, depth)
                    # A Mapping is ordinary JSON data. Known PlanResult
                    # dataclasses are accepted only in the dataclass field
                    # graph, never as values hidden inside a free-form object.
                    _preflight_plan_value(
                        value[key], budget, depth=depth + 1, active=active
                    )
                return
            if isinstance(value, (list, tuple)):
                if type(value) not in (list, tuple):
                    raise _PlanNormalizationFailure(
                        "PlanResult sequences must use built-in containers"
                    )
                for item in value:
                    _preflight_plan_value(
                        item,
                        budget,
                        depth=depth + 1,
                        active=active,
                        allow_plan_dataclass=allow_plan_dataclass,
                    )
                return
            if (
                not allow_plan_dataclass
                or not is_dataclass(value)
                or not callable(getattr(type(value), "to_dict", None))
            ):
                raise _PlanNormalizationFailure("unsupported plan object")
            for field in fields(value):
                _plan_key_text(field.name, budget, depth)
                _preflight_plan_value(
                    getattr(value, field.name),
                    budget,
                    depth=depth + 1,
                    active=active,
                    allow_plan_dataclass=True,
                )
            return
        finally:
            active.remove(identity)

    raise _PlanNormalizationFailure("plan contains a non-JSON value")


def _plain(
    value: Any,
    budget: _PlanNormalizationBudget | None = None,
    *,
    depth: int = 0,
    active: set[int] | None = None,
    count_node: bool = True,
) -> Any:
    """Normalize bounded plan data without accepting cycles or arbitrary serializers."""

    if budget is None:
        budget = _PlanNormalizationBudget()
    if active is None:
        active = set()
    if count_node:
        budget.consume_node(depth)

    if type(value) is str:
        budget.consume_text(value)
        return value
    if value is None:
        budget.consume_text("null")
        return None
    if type(value) is bool:
        budget.consume_text("true" if value else "false")
        return value
    if type(value) is int:
        budget.integer_text(value)
        return value
    if type(value) is float:
        budget.consume_text(repr(value))
        return value

    if type(value) is dict:
        identity = id(value)
        if identity in active:
            raise _PlanNormalizationFailure("cyclic plan data")
        active.add(identity)
        try:
            result: dict[str, Any] = {}
            for key in value:
                rendered_key = _plan_key_text(key, budget, depth)
                result[rendered_key] = _plain(
                    value[key], budget, depth=depth + 1, active=active
                )
            return result
        finally:
            active.remove(identity)

    if type(value) in (list, tuple):
        identity = id(value)
        if identity in active:
            raise _PlanNormalizationFailure("cyclic plan data")
        active.add(identity)
        try:
            return [_plain(item, budget, depth=depth + 1, active=active) for item in value]
        finally:
            active.remove(identity)

    raise _PlanNormalizationFailure("plan contains a non-JSON value")


def _normalize_plan_input(value: Any) -> Any:
    """Normalize a JSON Mapping or a bounded, known PlanResult graph."""

    if type(value) is PlanResult:
        # PlanResult.to_dict() creates a complete nested copy. Inspect the
        # dataclass graph first with one shared budget so that copy is bounded.
        _preflight_plan_value(
            value,
            _PlanNormalizationBudget(),
            allow_plan_dataclass=True,
        )
        try:
            serialized = value.to_dict()
        except Exception as exc:
            raise _PlanNormalizationFailure("plan serializer failed") from exc
        # Dataclass serialization is complete at this boundary. Normalize its
        # output as strict JSON, so arbitrary serializers cannot appear below.
        return _plain(serialized)
    return _plain(value)


def _canonical_plan_bytes(plan: Mapping[str, Any]) -> bytes:
    return canonical_json_bytes_bounded(plan)


def _preflight_json_plan_input(plan: Mapping[str, Any]) -> None:
    """Bound a parsed JSON plan before the operator discovers or activates plugins."""

    _preflight_plan_value(plan, _PlanNormalizationBudget())
    _canonical_plan_bytes(plan)


def _items(value: Any) -> tuple[Any, ...]:
    if value is None:
        return ()
    if isinstance(value, (tuple, list)):
        return tuple(value)
    return (value,)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _unique(values: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _failure(code: str, message: str, **details: Any) -> dict[str, Any]:
    return {"code": code, "message": message, "details": details}


class RuntimeEngine:
    """Execute handlers explicitly registered in ``AdapterRegistry`` only.

    The engine enforces file read/write byte budgets and memory estimates from
    contracts. Python in-process handlers cannot be given a hard RSS/CPU limit;
    a declared timeout is reported as not guaranteed unless the caller requires
    a hard timeout, in which case execution fails closed before handler entry.
    Loading a plugin entrypoint is a separate explicit action. Side-effecting
    operations require a declared idempotency key and operation approval;
    interrupted non-deterministic runs are not replayed automatically. No
    entrypoint is loaded here.
    """

    VERSION = "1.1.0"

    def __init__(
        self,
        store: Any,
        transforms: TransformRegistry,
        adapters: AdapterRegistry,
        *,
        limits: RuntimeLimits | None = None,
        available_capabilities: Iterable[str] = (),
        available_packages: Iterable[str] = (),
    ) -> None:
        self.store = store
        self.transforms = transforms
        self.adapters = adapters
        self.limits = limits or RuntimeLimits()
        self.available_capabilities = frozenset(available_capabilities)
        self.available_packages = frozenset(available_packages)

    def execute(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute a ready PlanResult after all static preconditions are checked."""

        try:
            return self._execute(request)
        except _Blocked as exc:
            blocker = self._blocker(exc)
            return ExecutionResult(
                status="blocked",
                plan_sha256="",
                blockers=(blocker,),
                limits=self.limits.to_dict(),
            )
        except Exception as exc:
            failure = _failure(
                "runtime_preflight_failed",
                "Une erreur de précontrôle a interrompu le runtime avant l'exécution.",
                error_type=type(exc).__name__,
            )
            return ExecutionResult(
                status="failed",
                plan_sha256="",
                blockers=(failure,),
                limits=self.limits.to_dict(),
            )

    def _execute(self, request: ExecutionRequest) -> ExecutionResult:
        try:
            # ExecutionRequest normally snapshots these values at construction.
            # Take a final local snapshot in case its mutable containers changed
            # before execution; every hash and handler then sees this same copy.
            request, parameter_hashes_by_sequence = _snapshot_execution_request(
                request
            )
        except Exception as exc:
            raise _Blocked(
                "invalid_request_envelope",
                "Les données de la requête sont invalides ou dépassent les limites autorisées.",
            ) from exc
        try:
            plan = _normalize_plan_input(request.plan)
        except Exception as exc:
            raise _Blocked(
                "invalid_plan",
                "Le plan est invalide ou dépasse les limites de normalisation.",
            ) from exc
        if not isinstance(plan, Mapping):
            raise _Blocked("invalid_plan", "Le plan doit être un objet ou un PlanResult.")
        try:
            plan_bytes = _canonical_plan_bytes(plan)
        except _PlanNormalizationFailure as exc:
            raise _Blocked("invalid_plan", "Le plan ne peut pas être normalisé en JSON.") from exc
        if plan.get("status") != "ready":
            return self._not_started_result(
                plan,
                hashlib.sha256(plan_bytes).hexdigest(),
                (_failure("plan_not_ready", "Le runtime refuse un plan qui n'est pas prêt."),),
            )
        raw_steps = plan.get("steps")
        if not isinstance(raw_steps, (list, tuple)):
            return self._not_started_result(
                plan,
                hashlib.sha256(plan_bytes).hexdigest(),
                (_failure("invalid_steps", "Les étapes du plan doivent former une liste."),),
            )
        # The enclosing plan was already recursively normalized by _plain and
        # validated by canonical_json_bytes above. Reuse its ordered steps
        # instead of walking and copying each JSON-compatible subtree again.
        steps_data = tuple(raw_steps)
        raw_source_ids = plan.get("source_artifact_ids", ())
        if not isinstance(raw_source_ids, (list, tuple)) or any(
            not isinstance(item, str) or not item for item in raw_source_ids
        ):
            raise _Blocked("invalid_source_ids", "Les IDs source du plan doivent être des chaînes non vides.")
        source_ids = tuple(raw_source_ids)
        if len(set(source_ids)) != len(source_ids):
            raise _Blocked("duplicate_sources", "Le plan contient des IDs source dupliqués.")
        policy = (
            self._resource_policy(request)
            if request.resource_policy is not None
            else None
        )
        if not steps_data:
            if request.parameters_by_step or request.approvals:
                raise _Blocked("unexpected_request_options", "Un plan sans transformation n'accepte ni paramètres ni approbations d'étape.")
            source_records = self._source_records(source_ids, enforce_input_limits=False)
            target = plan.get("target")
            if not isinstance(target, Mapping) or not isinstance(target.get("kind"), str):
                raise _Blocked("invalid_noop_target", "Le plan sans transformation doit déclarer une cible concrète.")
            if target.get("required_capabilities"):
                raise _Blocked("no_op_capabilities_unverified", "Les capacités requises ne sont pas prouvées par une source sans transformation.")
            source_artifacts = [self.store.get_artifact(item["artifact_id"]) for item in source_records]
            matching_sources = tuple(
                artifact
                for artifact in source_artifacts
                if artifact is not None
                and artifact.get("kind") == target.get("kind")
                and (target.get("media_type") is None or artifact.get("media_type") == target.get("media_type"))
                and (target.get("format") is None or artifact.get("format") == target.get("format"))
            )
            if not matching_sources:
                raise _Blocked("no_op_target_mismatch", "Aucune source vérifiée ne satisfait la cible du plan sans transformation.")
            plan_sha256 = sha256_json(
                {
                    "runtime_version": self.VERSION,
                    "plan": plan,
                    "source_artifacts": source_records,
                    "step_parameters_sha256": [],
                    "contracts": [],
                    "adapters": [],
                }
            )
            return ExecutionResult(
                status="succeeded",
                plan_sha256=plan_sha256,
                outputs=matching_sources,
                limits=self.limits.to_dict(),
            )
        if policy is None:
            policy = self._resource_policy(request)
        resolved_steps = self._resolve_steps(steps_data, policy)
        parameter_hashes = self._parameter_hashes(
            steps_data, parameter_hashes_by_sequence
        )
        unactivated = [
            step
            for step in resolved_steps
            if step.handler is None
            and (step.adapter.entrypoint or step.operation.contract.plugin.entrypoint)
        ]
        if unactivated:
            step = unactivated[0]
            raise _Blocked(
                "plugin_activation_required",
                f"Le plugin {step.adapter.adapter_id}@{step.adapter.version} doit être explicitement activé avec son digest de consentement.",
                details={"sequence": step.sequence, "adapter_id": step.adapter.adapter_id},
            )
        try:
            self.adapters.validate_active_plugins(
                {(step.adapter.adapter_id, step.adapter.version) for step in resolved_steps}
            )
        except AdapterUnavailableError as exc:
            raise _Blocked(
                "plugin_fingerprint_invalid",
                "Un plugin activé ne correspond plus au fingerprint explicitement consenti.",
            ) from exc
        source_records = self._source_records(source_ids)
        contract_records = [self._contract_record(step) for step in resolved_steps]
        adapter_records = self._adapter_records(resolved_steps)
        contract_fingerprints = [
            {
                "contract_id": step.contract.contract_id,
                "version": step.contract.version,
                "sha256": sha256_json(step.contract.to_dict()),
            }
            for step in resolved_steps
        ]
        adapter_fingerprints = []
        adapter_map = {
            (step.adapter.adapter_id, step.adapter.version): step.adapter
            for step in resolved_steps
        }
        for key in sorted(adapter_map):
            adapter = adapter_map[key]
            adapter_fingerprints.append(
                {
                    "adapter_id": adapter.adapter_id,
                    "version": adapter.version,
                    "sha256": sha256_json(adapter.to_dict()),
                }
            )
        runtime_environments = [
            {"sequence": step.sequence, "environment": step.environment}
            for step in resolved_steps
        ]
        execution_plan_sha256 = sha256_json(
            {
                "runtime_version": self.VERSION,
                "plan": plan,
                "source_artifacts": source_records,
                "step_parameters_sha256": parameter_hashes,
                "contracts": contract_records,
                "adapters": adapter_records,
                "contract_fingerprints": contract_fingerprints,
                "adapter_fingerprints": adapter_fingerprints,
                "runtime_environments": runtime_environments,
            }
        )
        if request.resume:
            consume_pause = getattr(self.store, "consume_plan_pause_request", None)
            if callable(consume_pause):
                # A stale one-shot request from an earlier pause must not stop this resume again.
                consume_pause(execution_plan_sha256)
        approvals = self._approval_requests(
            execution_plan_sha256,
            resolved_steps,
            source_records,
            parameter_hashes_by_sequence,
        )
        required_approvals = tuple(item for item in approvals.values() if item is not None)
        unknown_approvals = set(request.approvals).difference(item.approval_digest for item in required_approvals)
        if unknown_approvals:
            raise _Blocked(
                "approval_digest_mismatch",
                "Une décision référence un autre plan ou un ancien digest d'approbation.",
                details={"unknown_digest_count": len(unknown_approvals)},
            )
        side_effect_steps = [
            step
            for step in resolved_steps
            if step.contract.execution.side_effects and not step.operation.supports_idempotency_key
        ]
        if side_effect_steps:
            side_effect_blockers = {
                step.index: _failure(
                    "side_effects_not_idempotent",
                    "L'opération avec effets de bord ne déclare pas de prise en charge explicite de la clé d'idempotence.",
                    contract_id=step.contract.contract_id,
                )
                for step in side_effect_steps
            }
            first = side_effect_steps[0]
            blocked_steps = tuple(
                ExecutionStepResult(
                    sequence=step.sequence,
                    contract_id=step.contract.contract_id,
                    status="blocked" if step.index in side_effect_blockers else "not_started",
                    blockers=(side_effect_blockers[step.index],) if step.index in side_effect_blockers else (),
                    resource_estimates=self._resource_estimates(step),
                )
                for step in resolved_steps
            )
            return ExecutionResult(
                status="blocked",
                plan_sha256=execution_plan_sha256,
                steps=blocked_steps,
                blocked_step=first.sequence,
                blockers=tuple(side_effect_blockers.values()),
                approval_requests=required_approvals,
                limits=self.limits.to_dict(),
            )
        self._preflight_costs_and_limits(resolved_steps, policy)

        plan_map: dict[str, str] = {}
        outputs: list[dict[str, Any]] = []
        step_results: list[ExecutionStepResult] = []
        completed_steps = 0
        total_output_bytes = 0
        start_index = 0
        resumable = False
        if request.resume:
            checkpoint = self._find_checkpoint(
                plan=plan,
                plan_sha256=execution_plan_sha256,
                steps=resolved_steps,
                source_records=source_records,
                parameter_hashes=parameter_hashes,
                contract_records=contract_records,
                adapter_records=adapter_records,
            )
            if checkpoint is not None:
                runtime_state = checkpoint["runtime_state"]
                start_index = int(runtime_state["next_step_index"])
                plan_map.update(runtime_state["planned_to_artifact_ids"])
                outputs.extend(self._load_checkpoint_outputs(runtime_state["outputs"]))
                total_output_bytes = sum(int(item.get("size_bytes", 0)) for item in outputs)
                step_results.extend(
                    self._restored_steps(
                        resolved_steps[:start_index],
                        source_ids=set(source_ids),
                        plan_map=plan_map,
                        parameter_hashes_by_sequence=parameter_hashes_by_sequence,
                        plan_sha256=execution_plan_sha256,
                        approvals=approvals,
                    )
                )
                completed_steps = start_index
                resumable = True
                checkpoint_record = checkpoint.get("checkpoint")
                if not isinstance(checkpoint_record, Mapping):
                    blocker = _failure("checkpoint_record_missing", "Le checkpoint vérifié ne référence pas son enregistrement.")
                    return ExecutionResult(
                        status="blocked",
                        plan_sha256=execution_plan_sha256,
                        steps=tuple(step_results) + self._not_started_steps(resolved_steps[start_index:]),
                        completed_steps=completed_steps,
                        blocked_step=resolved_steps[start_index].sequence if start_index < len(resolved_steps) else None,
                        blockers=(blocker,),
                        outputs=tuple(outputs),
                        planned_to_artifact_ids=dict(plan_map),
                        approval_requests=required_approvals,
                        resumable=True,
                        limits=self.limits.to_dict(),
                    )
                checkpoint_id = checkpoint_record.get("checkpoint_id")
                checkpoint_run_id = checkpoint_record.get("run_id")
                try:
                    if not isinstance(checkpoint_id, str) or not isinstance(checkpoint_run_id, str):
                        raise ValueError("L'enregistrement de checkpoint n'a pas d'ID de run/checkpoint.")
                    self.store.append_run_event(
                        checkpoint_run_id,
                        "runtime.resumed",
                        {
                            "plan_sha256": execution_plan_sha256,
                            "checkpoint_id": checkpoint_id,
                            "next_step_index": start_index,
                        },
                        event_id=f"{checkpoint_run_id}:runtime.resumed:{uuid.uuid4().hex}",
                    )
                except Exception as exc:
                    blocker = _failure(
                        "resume_event_failed",
                        "Le checkpoint est valide, mais l'événement de reprise n'a pas pu être journalisé; aucun handler n'a été lancé.",
                        error_type=type(exc).__name__,
                        checkpoint_id=checkpoint_id,
                    )
                    return ExecutionResult(
                        status="blocked",
                        plan_sha256=execution_plan_sha256,
                        steps=tuple(step_results) + self._not_started_steps(resolved_steps[start_index:]),
                        completed_steps=completed_steps,
                        blocked_step=resolved_steps[start_index].sequence if start_index < len(resolved_steps) else None,
                        blockers=(blocker,),
                        outputs=tuple(outputs),
                        planned_to_artifact_ids=dict(plan_map),
                        approval_requests=required_approvals,
                        resumable=True,
                        limits=self.limits.to_dict(),
                    )

        for index in range(start_index, len(resolved_steps)):
            step = resolved_steps[index]
            try:
                result, step_outputs, planned_map, step_output_bytes = self._execute_step(
                    step=step,
                    plan=plan,
                    plan_sha256=execution_plan_sha256,
                    request=request,
                    resource_policy=policy,
                    source_ids=set(source_ids),
                    all_steps=resolved_steps,
                    plan_map=plan_map,
                    approval=approvals[index],
                    source_records=source_records,
                    parameter_sha256=parameter_hashes_by_sequence[step.sequence],
                    parameter_hashes=parameter_hashes,
                    contract_records=contract_records,
                    adapter_records=adapter_records,
                    total_output_bytes=total_output_bytes,
                )
            except _Blocked as exc:
                blocker = self._blocker(exc, step.sequence)
                partial_ids = tuple(str(item) for item in exc.details.get("partial_output_artifact_ids", ()))
                run_id = exc.details.get("run_id")
                partial_artifacts = tuple(
                    artifact
                    for artifact_id in partial_ids
                    if (artifact := self.store.get_artifact(artifact_id)) is not None
                )
                if exc.code == "handler_failed":
                    failure = _failure(
                        "handler_failed",
                        str(exc),
                        error_type=exc.details.get("error_type"),
                    )
                    step_results.append(
                        ExecutionStepResult(
                            sequence=step.sequence,
                            contract_id=step.contract.contract_id,
                            status="failed",
                            run_id=run_id if isinstance(run_id, str) else None,
                            failure=failure,
                            resource_estimates=self._resource_estimates(step),
                        )
                    )
                    return ExecutionResult(
                        status="failed",
                        plan_sha256=execution_plan_sha256,
                        steps=tuple(step_results) + self._not_started_steps(resolved_steps[index + 1 :]),
                        completed_steps=completed_steps,
                        failed_step=step.sequence,
                        blockers=(failure,),
                        outputs=tuple(outputs),
                        planned_to_artifact_ids=dict(plan_map),
                        approval_requests=required_approvals,
                        resumable=resumable,
                        limits=self.limits.to_dict(),
                    )
                step_results.append(
                    ExecutionStepResult(
                        sequence=step.sequence,
                        contract_id=step.contract.contract_id,
                        status="blocked",
                        run_id=run_id if isinstance(run_id, str) else None,
                        output_artifact_ids=partial_ids,
                        outputs=partial_artifacts,
                        blockers=(blocker,),
                        resource_estimates=self._resource_estimates(step),
                        outputs_final=bool(exc.details.get("outputs_final", not partial_ids)),
                        partial_output_artifact_ids=partial_ids,
                    )
                )
                return ExecutionResult(
                    status="blocked",
                    plan_sha256=execution_plan_sha256,
                    steps=tuple(step_results) + self._not_started_steps(resolved_steps[index + 1 :]),
                    completed_steps=completed_steps,
                    blocked_step=step.sequence,
                    blockers=(blocker,),
                    outputs=tuple(outputs),
                    planned_to_artifact_ids=dict(plan_map),
                    approval_requests=required_approvals,
                    resumable=resumable,
                    limits=self.limits.to_dict(),
                )
            except Exception as exc:
                failure = _failure("runtime_step_failed", "Une erreur de runtime a interrompu l'étape.", error_type=type(exc).__name__)
                step_results.append(
                    ExecutionStepResult(
                        sequence=step.sequence,
                        contract_id=step.contract.contract_id,
                        status="failed",
                        failure=failure,
                        resource_estimates=self._resource_estimates(step),
                    )
                )
                return ExecutionResult(
                    status="failed",
                    plan_sha256=execution_plan_sha256,
                    steps=tuple(step_results) + self._not_started_steps(resolved_steps[index + 1 :]),
                    completed_steps=completed_steps,
                    failed_step=step.sequence,
                    blockers=(failure,),
                    outputs=tuple(outputs),
                    planned_to_artifact_ids=dict(plan_map),
                    approval_requests=required_approvals,
                    resumable=resumable,
                    limits=self.limits.to_dict(),
                )
            if result.status == "awaiting_approval":
                step_results.append(result)
                return ExecutionResult(
                    status="awaiting_approval",
                    plan_sha256=execution_plan_sha256,
                    steps=tuple(step_results) + self._not_started_steps(resolved_steps[index + 1 :]),
                    completed_steps=completed_steps,
                    blocked_step=step.sequence,
                    outputs=tuple(outputs),
                    planned_to_artifact_ids=dict(plan_map),
                    approval_requests=required_approvals,
                    resumable=resumable,
                    limits=self.limits.to_dict(),
                )
            step_results.append(result)
            outputs.extend(step_outputs)
            plan_map.update(planned_map)
            total_output_bytes += step_output_bytes
            completed_steps += 1
            resumable = bool(result.checkpoint_id) or resumable
            if (
                index + 1 < len(resolved_steps)
                and result.status == "succeeded"
                and result.checkpoint_id is not None
            ):
                consume_pause = getattr(self.store, "consume_plan_pause_request", None)
                try:
                    pause_requested = bool(consume_pause(execution_plan_sha256)) if callable(consume_pause) else False
                except Exception as exc:
                    blocker = _failure(
                        "pause_state_unavailable",
                        "Le runtime ne peut pas vérifier l'état de pause après le checkpoint; l'étape suivante n'a pas démarré.",
                        error_type=type(exc).__name__,
                    )
                    return ExecutionResult(
                        status="blocked",
                        plan_sha256=execution_plan_sha256,
                        steps=tuple(step_results) + self._not_started_steps(resolved_steps[index + 1 :]),
                        completed_steps=completed_steps,
                        blocked_step=resolved_steps[index + 1].sequence,
                        blockers=(blocker,),
                        outputs=tuple(outputs),
                        planned_to_artifact_ids=dict(plan_map),
                        approval_requests=required_approvals,
                        resumable=True,
                        limits=self.limits.to_dict(),
                    )
                if pause_requested:
                    return ExecutionResult(
                        status="paused",
                        plan_sha256=execution_plan_sha256,
                        steps=tuple(step_results) + self._not_started_steps(resolved_steps[index + 1 :]),
                        completed_steps=completed_steps,
                        outputs=tuple(outputs),
                        planned_to_artifact_ids=dict(plan_map),
                        approval_requests=required_approvals,
                        resumable=True,
                        limits=self.limits.to_dict(),
                        paused_at_sequence=step.sequence,
                    )

        return ExecutionResult(
            status="succeeded",
            plan_sha256=execution_plan_sha256,
            steps=tuple(step_results),
            completed_steps=completed_steps,
            outputs=tuple(outputs),
            planned_to_artifact_ids=dict(plan_map),
            approval_requests=required_approvals,
            resumable=resumable,
            limits=self.limits.to_dict(),
        )

    def _resource_policy(self, request: ExecutionRequest) -> ResourcePolicy:
        if type(request.resource_policy) is ResourcePolicy:
            return request.resource_policy
        if request.resource_policy is not None:
            raise _Blocked(
                "invalid_resource_policy",
                "La politique de ressources de la requête est invalide.",
            )
        manifest = self.store.load_manifest()
        return ResourcePolicy.from_manifest(manifest)

    def _runtime_environment(self, step: _Step) -> dict[str, Any] | None:
        """Return a stable cache basis, or disable cache when native code is opaque."""

        manifest_sha256 = sha256_json(step.adapter.to_dict())
        try:
            runtime_code_sha256 = source_tree_sha256("owow")
        except AdapterUnavailableError:
            return None
        # The complete local package tree covers adapters plus their runtime and
        # storage helpers; using that same bounded digest avoids omitting a helper.
        adapter_tree_sha256 = runtime_code_sha256
        entrypoint = step.adapter.entrypoint or step.operation.contract.plugin.entrypoint
        if entrypoint:
            try:
                fingerprint = self.adapters.activation_fingerprint(
                    step.adapter.adapter_id, step.adapter.version
                )
            except AdapterUnavailableError as exc:
                raise _Blocked(
                    "plugin_fingerprint_unavailable",
                    "Le fingerprint complet du plugin est indisponible; l'exécution et le cache sont bloqués.",
                ) from exc
            code_sha256 = fingerprint.get("package_source_sha256")
            plugin_sha256 = fingerprint.get("fingerprint_sha256")
            dependency_versions = fingerprint.get("dependency_versions")
            handler_sha256 = sha256_json(
                {
                    "adapter_source_tree_sha256": adapter_tree_sha256,
                    "plugin_package_source_sha256": code_sha256,
                }
            )
        else:
            code_sha256 = adapter_tree_sha256
            dependency_versions = {}
            plugin_sha256 = sha256_json(
                {
                    "adapter_id": step.adapter.adapter_id,
                    "adapter_version": step.adapter.version,
                    "manifest_sha256": manifest_sha256,
                    "handler_source_sha256": code_sha256,
                }
            )
            handler_sha256 = adapter_tree_sha256
        if (
            not isinstance(code_sha256, str)
            or len(code_sha256) != 64
            or not isinstance(handler_sha256, str)
            or len(handler_sha256) != 64
            or not isinstance(runtime_code_sha256, str)
            or len(runtime_code_sha256) != 64
            or not isinstance(plugin_sha256, str)
            or len(plugin_sha256) != 64
            or not isinstance(dependency_versions, Mapping)
        ):
            if entrypoint:
                raise _Blocked("runtime_environment_incomplete", "La base de cache du plugin ne contient pas tous les fingerprints requis.")
            return None
        dependency_fingerprint = sha256_json(dict(sorted(dependency_versions.items())))
        python_abi = sysconfig.get_config_var("SOABI")
        python_implementation = platform.python_implementation()
        python_version = platform.python_version()
        platform_tag = sysconfig.get_platform()
        if not all(isinstance(item, str) and item for item in (python_abi, python_implementation, python_version, platform_tag)):
            return None
        return {
            "runtime_version": self.VERSION,
            "runtime_code_sha256": runtime_code_sha256,
            "python_implementation": python_implementation,
            "python_version": python_version,
            "python_abi": python_abi,
            "platform_tag": platform_tag,
            "adapter_id": step.adapter.adapter_id,
            "adapter_version": step.adapter.version,
            "adapter_definition_sha256": manifest_sha256,
            "adapter_handler_sha256": handler_sha256,
            "plugin_id": step.contract.plugin_id,
            "plugin_version": step.contract.plugin_version,
            "plugin_code_sha256": plugin_sha256,
            "dependency_fingerprint_sha256": dependency_fingerprint,
        }

    @staticmethod
    def _cache_environment_ready(environment: Mapping[str, Any] | None) -> bool:
        if not isinstance(environment, Mapping):
            return False
        required = (
            "runtime_version", "runtime_code_sha256", "python_implementation", "python_version", "python_abi", "platform_tag",
            "adapter_id", "adapter_version", "adapter_definition_sha256", "adapter_handler_sha256",
            "plugin_id", "plugin_version", "plugin_code_sha256", "dependency_fingerprint_sha256",
        )
        if any(not isinstance(environment.get(key), str) or not environment[key] for key in required):
            return False
        digest_fields = (
            "runtime_code_sha256", "adapter_definition_sha256", "adapter_handler_sha256", "plugin_code_sha256",
            "dependency_fingerprint_sha256",
        )
        return all(
            len(environment[key]) == 64
            and all(char in "0123456789abcdef" for char in environment[key])
            for key in digest_fields
        )

    def _resolve_steps(self, steps: Sequence[Mapping[str, Any]], policy: ResourcePolicy) -> tuple[_Step, ...]:
        resolved: list[_Step] = []
        seen_sequences: set[int] = set()
        total_cost = 0
        cost_currency: str | None = None
        for index, data in enumerate(steps):
            if not isinstance(data, Mapping):
                raise _Blocked("invalid_step", f"L'étape {index} n'est pas un objet.")
            sequence = data.get("sequence", index)
            if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
                raise _Blocked("invalid_sequence", "Une étape a un numéro de séquence invalide.")
            if sequence in seen_sequences:
                raise _Blocked("duplicate_sequence", "Le plan contient des séquences d'étape dupliquées.")
            seen_sequences.add(sequence)
            contract_id = data.get("contract_id")
            contract_version = data.get("contract_version")
            plugin_id = data.get("plugin_id")
            plugin_version = data.get("plugin_version")
            if not all(isinstance(item, str) and item for item in (contract_id, contract_version, plugin_id, plugin_version)):
                raise _Blocked("missing_contract_reference", f"L'étape {sequence} ne référence pas un contrat/plugin versionné.")
            contract = self.transforms.get(contract_id, contract_version)
            if contract is None:
                raise _Blocked("contract_unavailable", f"Le contrat {contract_id}@{contract_version} n'est pas enregistré.")
            if contract.plugin_id != plugin_id or contract.plugin_version != plugin_version:
                raise _Blocked("plugin_version_mismatch", f"Le plugin de {contract_id} ne correspond pas au plan.")
            plugin = self.transforms.plugins.get(plugin_id, plugin_version)
            if plugin is None or not plugin.enabled:
                raise _Blocked("plugin_unavailable", f"Le plugin {plugin_id}@{plugin_version} est indisponible.")
            adapter = self.adapters.get(plugin_id, plugin_version)
            if adapter is None:
                raise _Blocked("adapter_unavailable", f"Aucun manifeste d'adaptateur n'est enregistré pour {plugin_id}@{plugin_version}.")
            operation = next(
                (
                    item
                    for item in adapter.operations
                    if item.contract.contract_id == contract_id
                    and item.contract.version == contract_version
                ),
                None,
            )
            if operation is None or not operation.implementation_available:
                raise _Blocked("implementation_unavailable", f"L'opération {contract_id} n'a pas d'implémentation disponible.")
            handler = self.adapters.native_handler(plugin_id, plugin_version, operation.operation_id)
            if data.get("direction") != contract.direction:
                raise _Blocked("direction_mismatch", f"La direction planifiée de {contract_id} ne correspond plus au contrat.")
            input_ports = {port.port_id: port for port in contract.inputs}
            output_ports = {port.port_id: port for port in contract.outputs}
            self._validate_output_declarations(data, output_ports, adapter)
            self._validate_requirements(contract, policy, sequence)
            if self.limits.require_hard_timeout:
                raise _Blocked(
                    "hard_timeout_unavailable",
                    "Ce runtime in-process ne peut garantir aucun timeout dur.",
                    details={"timeout_seconds": contract.execution.timeout_seconds},
                )
            profile = contract.cost_profile
            cost = profile.external_cost_minor_units
            if cost is None:
                raise _Blocked("external_cost_unknown", f"Le coût externe de {contract_id} n'est pas estimé.")
            if not isinstance(cost, int) or isinstance(cost, bool) or cost < 0:
                raise _Blocked("invalid_external_cost", f"Le coût externe de {contract_id} est invalide.")
            if cost:
                currency = profile.currency
                if not currency or not policy.currency:
                    raise _Blocked("external_cost_currency_unknown", f"Le coût de {contract_id} n'est pas comparable au budget.")
                if currency != policy.currency:
                    raise _Blocked(
                        "external_cost_currency_mismatch",
                        f"Le coût de {contract_id} est en {currency}, le budget en {policy.currency}.",
                    )
                if cost_currency is None:
                    cost_currency = currency
                elif cost_currency != currency:
                    raise _Blocked("external_cost_currency_mismatch", "Le plan mélange plusieurs devises.")
            total_cost += cost
            if total_cost > policy.max_external_cost_minor_units:
                raise _Blocked(
                    "external_cost_budget_exceeded",
                    "Le coût cumulé du plan dépasse le budget externe.",
                    details={"estimated_total_minor_units": total_cost, "budget_minor_units": policy.max_external_cost_minor_units, "currency": policy.currency},
                )
            resolved.append(
                _Step(
                    index,
                    sequence,
                    data,
                    contract,
                    adapter,
                    operation,
                    handler,
                    input_ports,
                    output_ports,
                    self._runtime_environment(
                        _Step(index, sequence, data, contract, adapter, operation, handler, input_ports, output_ports)
                    ),
                )
            )
        return tuple(resolved)

    def _validate_requirements(self, contract: Any, policy: ResourcePolicy, sequence: int) -> None:
        requirements = contract.requirements
        if requirements.network not in {"not_required", "optional", "required"}:
            raise _Blocked("invalid_network_requirement", f"La déclaration réseau de l'étape {sequence} est invalide.")
        if requirements.gpu not in {"not_required", "optional", "required"}:
            raise _Blocked("invalid_gpu_requirement", f"La déclaration GPU de l'étape {sequence} est invalide.")
        if requirements.network in {"required", "optional"} and not policy.allow_network:
            raise _Blocked("network_not_allowed", f"L'étape {sequence} exige le réseau, interdit par la politique.")
        if requirements.gpu in {"optional", "required"} and not policy.allow_gpu:
            raise _Blocked("gpu_not_allowed", f"L'étape {sequence} déclare un accès GPU interdit par la politique.")
        if requirements.gpu == "required" and not any(
            capability == "gpu" or capability.startswith("gpu.")
            for capability in self.available_capabilities
        ):
            raise _Blocked("gpu_unavailable", f"L'étape {sequence} exige un GPU qui n'est pas déclaré disponible.")
        missing_caps = set(requirements.capabilities).difference(self.available_capabilities)
        if missing_caps:
            raise _Blocked("capability_missing", f"L'étape {sequence} requiert des capacités indisponibles.", details={"missing_capabilities": sorted(missing_caps)})
        package_requirements = list(requirements.packages)
        package_requirements.extend(
            requirement
            for requirement in getattr(contract, "packages", ())
            if requirement not in package_requirements
        )
        manifest = self.adapters.get(contract.plugin_id, contract.plugin_version)
        operation = next(
            item for item in manifest.operations
            if item.contract.contract_id == contract.contract_id and item.contract.version == contract.version
        )
        package_requirements.extend(
            item for item in operation.dependencies if item not in package_requirements
        )
        missing_packages = sorted(
            {item.name for item in package_requirements if not item.optional and item.name not in self.available_packages}
        )
        if missing_packages:
            raise _Blocked("dependency_missing", f"L'étape {sequence} requiert des dépendances absentes.", details={"missing_packages": missing_packages})
        memory_estimates = [
            value
            for value in (requirements.minimum_memory_mb, contract.cost_profile.peak_memory_mb)
            if value is not None
        ]
        peak_estimate = max(memory_estimates) if memory_estimates else None
        if peak_estimate is not None and peak_estimate > policy.max_memory_mb:
            raise _Blocked(
                "memory_estimate_exceeded",
                f"L'estimation mémoire de l'étape {sequence} dépasse la limite déclarée.",
                details={"estimated_peak_memory_mb": peak_estimate, "max_memory_mb": policy.max_memory_mb},
            )

    def _validate_output_declarations(
        self, step: Mapping[str, Any], ports: Mapping[str, Any], adapter: AdapterManifest
    ) -> None:
        outputs = _items(step.get("outputs"))
        by_port: dict[str, list[Any]] = {}
        planned_ids: set[str] = set()
        for output in outputs:
            port_id = _get(output, "port_id")
            if not isinstance(port_id, str) or port_id not in ports:
                raise _Blocked("unknown_output_port", "Le plan référence un port de sortie inconnu.")
            by_port.setdefault(port_id, []).append(output)
            artifact_id = _get(output, "artifact_id")
            if not isinstance(artifact_id, str) or not artifact_id or artifact_id in planned_ids:
                raise _Blocked("duplicate_planned_output", "Chaque sortie planifiée doit avoir un ID unique.")
            planned_ids.add(artifact_id)
            format_id = _get(output, "format")
            media_type = _get(output, "media_type")
            kind = _get(output, "kind")
            if not all(isinstance(value, str) and value for value in (format_id, media_type, kind)):
                raise _Blocked("opaque_output", f"La sortie du port {port_id} n'a pas de type/media/format concret.")
            if self.adapters.inspect_format(format_id).opaque:
                raise _Blocked("opaque_output_format", f"Aucun adaptateur actif ne déclare le format {format_id}.")
            port = ports[port_id]
            if kind not in port.kinds or (port.formats and format_id not in port.formats) or (port.media_types and media_type not in port.media_types):
                raise _Blocked("output_contract_mismatch", f"La sortie du plan ne respecte pas le contrat pour {port_id}.")
        stream_count = 0
        for port_id, port in ports.items():
            count = len(by_port.get(port_id, ()))
            if count != port.min_artifacts:
                raise _Blocked(
                    "output_stream_count_mismatch",
                    f"Le port {port_id} exige exactement {port.min_artifacts} sortie(s) planifiée(s).",
                    details={"planned_streams": count, "required_streams": port.min_artifacts},
                )
            if port.max_artifacts is not None and count > port.max_artifacts:
                raise _Blocked("output_stream_count_mismatch", f"Le port {port_id} dépasse sa cardinalité maximale.")
            stream_count += count
        if stream_count > self.limits.max_output_streams_per_step:
            raise _Blocked(
                "output_stream_limit_exceeded",
                "Le nombre de flux de sortie dépasse le plafond par étape.",
                details={"planned_streams": stream_count, "limit": self.limits.max_output_streams_per_step},
            )

    def _source_records(
        self,
        source_ids: Sequence[str],
        *,
        enforce_input_limits: bool = True,
    ) -> list[dict[str, str]]:
        records: list[dict[str, str]] = []
        for artifact_id in source_ids:
            artifact = self.store.get_artifact(artifact_id)
            if artifact is None:
                raise _Blocked("source_artifact_missing", f"L'artefact source {artifact_id} n'est pas enregistré.")
            size = artifact.get("size_bytes")
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                raise _Blocked("source_size_unknown", f"La taille de {artifact_id} doit être vérifiable avant exécution.")
            if enforce_input_limits and size > self.limits.max_input_bytes_per_artifact:
                raise _Blocked("input_limit_exceeded", f"L'artefact source {artifact_id} dépasse la limite d'entrée.", details={"size_bytes": size, "limit_bytes": self.limits.max_input_bytes_per_artifact})
            try:
                digest = self.store.verify_artifact(artifact_id)
            except Exception as exc:
                raise _Blocked("source_integrity_failed", f"L'artefact source {artifact_id} n'a pas passé la vérification d'intégrité.") from exc
            if not isinstance(digest, str) or len(digest) != 64:
                raise _Blocked("source_hash_unknown", f"L'artefact source {artifact_id} n'a pas de hash vérifiable.")
            try:
                # The storage reader rejects remote/opaque URIs and verifies again on close.
                with self.store.open_artifact_reader(
                    artifact_id,
                    max_read_bytes=min(max(1, size), self.limits.max_input_bytes_per_artifact),
                ):
                    pass
            except Exception as exc:
                raise _Blocked("source_not_local", f"L'artefact source {artifact_id} n'est pas un fichier local lisible.") from exc
            records.append({"artifact_id": artifact_id, "sha256": digest})
        return records

    def _parameter_hashes(
        self,
        steps: Sequence[Mapping[str, Any]],
        parameter_hashes_by_sequence: dict[int, str],
    ) -> list[dict[str, Any]]:
        known_sequences = {int(step.get("sequence", index)) for index, step in enumerate(steps)}
        extra = set(parameter_hashes_by_sequence).difference(known_sequences)
        if extra:
            raise _Blocked(
                "unknown_step_parameters",
                "Des paramètres référencent une étape absente.",
                details={"count": len(extra)},
            )
        records = []
        for index, step in enumerate(steps):
            sequence = int(step.get("sequence", index))
            digest = parameter_hashes_by_sequence.setdefault(
                sequence, _EMPTY_PARAMETERS_SHA256
            )
            if not isinstance(digest, str) or len(digest) != 64:
                raise _Blocked(
                    "invalid_parameters",
                    "Les paramètres d'une étape ne sont pas JSON normalisables.",
                )
            records.append({"sequence": sequence, "sha256": digest})
        return records

    @staticmethod
    def _contract_record(step: _Step) -> dict[str, str]:
        return {
            "contract_id": step.contract.contract_id,
            "version": step.contract.version,
            "plugin_id": step.contract.plugin_id,
            "plugin_version": step.contract.plugin_version,
        }

    @staticmethod
    def _adapter_records(steps: Sequence[_Step]) -> list[dict[str, str]]:
        seen: dict[tuple[str, str], None] = {}
        for step in steps:
            seen[(step.adapter.adapter_id, step.adapter.version)] = None
        return [{"adapter_id": key[0], "version": key[1]} for key in sorted(seen)]

    def _approval_requests(
        self,
        plan_sha256: str,
        steps: Sequence[_Step],
        source_records: Sequence[Mapping[str, Any]],
        parameter_hashes_by_sequence: Mapping[int, str],
    ) -> dict[int, ApprovalRequest | None]:
        requests: dict[int, ApprovalRequest | None] = {}
        for step in steps:
            gate = step.contract.extensions.get("owow.execution", {})
            if not isinstance(gate, Mapping):
                raise _Blocked("invalid_execution_extension", "owow.execution doit être un objet.")
            explicit_gate = gate.get("requires_human_approval", False)
            if not isinstance(explicit_gate, bool):
                raise _Blocked("invalid_approval_gate", "requires_human_approval doit être booléen.")
            cost = step.contract.cost_profile.external_cost_minor_units
            reasons: list[str] = []
            if explicit_gate:
                reasons.append("human_approval_required")
            if isinstance(cost, int) and not isinstance(cost, bool) and cost > 0:
                reasons.append("external_cost")
            if step.contract.requirements.network in {"optional", "required"}:
                reasons.append("network_access")
            if step.contract.requirements.gpu in {"optional", "required"}:
                reasons.append("gpu_access")
            if step.contract.execution.side_effects:
                reasons.append("side_effects")
            approval_reasons = tuple(sorted(set(reasons)))
            if not approval_reasons:
                requests[step.index] = None
                continue
            approval_id = "approval-" + sha256_json({"plan_sha256": plan_sha256, "sequence": step.sequence})[:32]
            context: dict[str, Any] = {
                "plan_sha256": plan_sha256,
                "sequence": step.sequence,
                "contract_id": step.contract.contract_id,
                "contract_version": step.contract.version,
                "capabilities": sorted(set(step.contract.capabilities)),
                "cost_profile": step.contract.cost_profile.to_dict(),
                "approval_reasons": list(approval_reasons),
            }
            approval_digest = sha256_json(context)
            input_hashes = tuple(sorted(item["sha256"] for item in source_records))
            requests[step.index] = ApprovalRequest(
                approval_id=approval_id,
                approval_digest=approval_digest,
                plan_sha256=plan_sha256,
                sequence=step.sequence,
                contract_id=step.contract.contract_id,
                contract_version=step.contract.version,
                capabilities=tuple(context["capabilities"]),
                cost_profile=context["cost_profile"],
                approval_reasons=approval_reasons,
                input_sha256=input_hashes,
                parameter_sha256=parameter_hashes_by_sequence[step.sequence],
            )
        return requests

    def _preflight_costs_and_limits(self, steps: Sequence[_Step], policy: ResourcePolicy) -> None:
        total_external = 0
        currency: str | None = None
        for step in steps:
            contract_limits = step.contract.extensions.get("owow.adapter", {})
            if not isinstance(contract_limits, Mapping):
                raise _Blocked("invalid_adapter_limits", f"Les limites de {step.contract.contract_id} sont invalides.")
            mode = contract_limits.get("input_mode", "stream")
            maximum = contract_limits.get("max_input_bytes")
            if mode == "bounded-buffer":
                if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
                    raise _Blocked("bounded_input_limit_missing", f"{step.contract.contract_id} n'a pas de plafond d'entrée.")
                if maximum > self.limits.max_total_input_bytes_per_step:
                    # The runtime still applies its stricter limit, but the operation's declaration must be usable.
                    maximum = self.limits.max_total_input_bytes_per_step
            elif mode != "stream":
                raise _Blocked("unknown_input_mode", f"Mode d'entrée inconnu pour {step.contract.contract_id}.")
            if step.contract.execution.output_policy not in {"new_artifact", "new_version"}:
                raise _Blocked("unsafe_output_policy", f"{step.contract.contract_id} n'autorise pas de nouvelle sortie.")
            cost = step.contract.cost_profile.external_cost_minor_units
            if cost is None:
                raise _Blocked("external_cost_unknown", f"Le coût externe de {step.contract.contract_id} n'est pas estimé.")
            if cost > 0:
                estimate_currency = step.contract.cost_profile.currency
                if not estimate_currency or not policy.currency:
                    raise _Blocked("external_cost_currency_unknown", f"Le coût de {step.contract.contract_id} est incomparable.")
                if estimate_currency != policy.currency or (currency and currency != estimate_currency):
                    raise _Blocked("external_cost_currency_mismatch", "Le coût du plan et son budget ne sont pas dans la même devise.")
                currency = estimate_currency
            total_external += cost
            if total_external > policy.max_external_cost_minor_units:
                raise _Blocked(
                    "external_cost_budget_exceeded",
                    "Le coût cumulé du plan dépasse le budget externe.",
                    details={"estimated_total_minor_units": total_external, "budget_minor_units": policy.max_external_cost_minor_units, "currency": policy.currency},
                )

    def _step_inputs(
        self,
        step: _Step,
        *,
        source_ids: set[str],
        all_steps: Sequence[_Step],
        plan_map: Mapping[str, str],
    ) -> tuple[dict[str, tuple[str, ...]], list[dict[str, Any]], int]:
        matches = _items(step.data.get("input_matches"))
        by_port: dict[str, tuple[str, ...]] = {}
        for match in matches:
            port_id = _get(match, "port_id")
            artifact_ids = _get(match, "artifact_ids", ())
            if not isinstance(port_id, str) or port_id not in step.input_ports:
                raise _Blocked("unknown_input_port", "Le plan référence un port d'entrée inconnu.")
            if port_id in by_port or not isinstance(artifact_ids, (list, tuple)) or any(
                not isinstance(item, str) or not item for item in artifact_ids
            ):
                raise _Blocked("invalid_input_match", "Les correspondances d'entrée sont invalides.")
            by_port[port_id] = tuple(artifact_ids)
        planned_ids = {
            str(_get(output, "artifact_id"))
            for candidate in all_steps
            for output in _items(candidate.data.get("outputs"))
        }
        actual_by_port: dict[str, tuple[str, ...]] = {}
        records: list[dict[str, Any]] = []
        total_size = 0
        for port_id, port in step.input_ports.items():
            planned_refs = by_port.get(port_id, ())
            if len(planned_refs) < port.min_artifacts or (
                port.max_artifacts is not None and len(planned_refs) > port.max_artifacts
            ):
                if port.optional and not planned_refs:
                    continue
                raise _Blocked("input_cardinality_invalid", f"Le port {port_id} ne respecte pas sa cardinalité.")
            actual_ids: list[str] = []
            for planned_ref in planned_refs:
                if planned_ref in planned_ids:
                    if planned_ref not in plan_map:
                        raise _Blocked("planned_input_unresolved", f"La sortie planifiée {planned_ref} n'a pas encore d'artefact réel.")
                    artifact_id = plan_map[planned_ref]
                elif planned_ref in source_ids:
                    artifact_id = planned_ref
                else:
                    raise _Blocked("unregistered_plan_input", f"L'entrée {planned_ref} n'est ni une source ni une sortie du plan.")
                artifact = self.store.get_artifact(artifact_id)
                if artifact is None or self.store.artifact_is_stale(artifact_id):
                    raise _Blocked("input_artifact_unavailable", f"L'artefact {artifact_id} est absent ou périmé.")
                kind = artifact.get("kind")
                media_type = artifact.get("media_type")
                format_id = artifact.get("format")
                if not isinstance(kind, str) or kind not in port.kinds:
                    raise _Blocked("input_kind_mismatch", f"L'artefact {artifact_id} ne correspond pas au port {port_id}.")
                if port.media_types and media_type not in port.media_types:
                    raise _Blocked("input_media_type_mismatch", f"Le media_type de {artifact_id} ne correspond pas au port {port_id}.")
                if port.formats and format_id not in port.formats:
                    raise _Blocked("input_format_mismatch", f"Le format de {artifact_id} ne correspond pas au port {port_id}.")
                if not isinstance(format_id, str) or self.adapters.inspect_format(format_id).opaque:
                    raise _Blocked("opaque_input_format", f"Le format {format_id!r} de {artifact_id} reste opaque.")
                size = artifact.get("size_bytes")
                if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                    raise _Blocked("input_size_unknown", f"La taille de l'artefact {artifact_id} n'est pas connue.")
                if size > self.limits.max_input_bytes_per_artifact:
                    raise _Blocked("input_limit_exceeded", f"L'artefact {artifact_id} dépasse la limite d'entrée.", details={"size_bytes": size, "limit_bytes": self.limits.max_input_bytes_per_artifact})
                digest = self.store.verify_artifact(artifact_id)
                if not isinstance(digest, str):
                    raise _Blocked("input_hash_unknown", f"Le hash de {artifact_id} est inconnu.")
                total_size += size
                if total_size > self.limits.max_total_input_bytes_per_step:
                    raise _Blocked("step_input_budget_exceeded", "Les entrées de l'étape dépassent le budget total.")
                actual_ids.append(artifact_id)
                records.append({"artifact_id": artifact_id, "sha256": digest, "size_bytes": size})
            if actual_ids:
                actual_by_port[port_id] = tuple(actual_ids)
        contract_limits = step.contract.extensions.get("owow.adapter", {})
        if contract_limits.get("input_mode") == "bounded-buffer":
            maximum = contract_limits.get("max_input_bytes")
            if not isinstance(maximum, int) or isinstance(maximum, bool) or maximum < 1:
                raise _Blocked("bounded_input_limit_missing", f"{step.contract.contract_id} n'a pas de plafond d'entrée.")
            if total_size > maximum:
                raise _Blocked(
                    "input_limit_exceeded",
                    "Le total des entrées dépasse le plafond bounded-buffer déclaré avant le handler.",
                    details={"total_input_bytes": total_size, "max_input_bytes": maximum},
                )
        return actual_by_port, records, total_size

    def _execute_step(
        self,
        *,
        step: _Step,
        plan: Mapping[str, Any],
        plan_sha256: str,
        request: ExecutionRequest,
        resource_policy: ResourcePolicy,
        source_ids: set[str],
        all_steps: Sequence[_Step],
        plan_map: Mapping[str, str],
        approval: ApprovalRequest | None,
        source_records: Sequence[Mapping[str, Any]],
        parameter_sha256: str,
        parameter_hashes: Sequence[Mapping[str, Any]],
        contract_records: Sequence[Mapping[str, Any]],
        adapter_records: Sequence[Mapping[str, Any]],
        total_output_bytes: int,
    ) -> tuple[ExecutionStepResult, list[dict[str, Any]], dict[str, str], int]:
        input_mapping, input_records, total_input_bytes = self._step_inputs(
            step, source_ids=source_ids, all_steps=all_steps, plan_map=plan_map
        )
        input_ids = _unique(
            artifact_id for port_ids in input_mapping.values() for artifact_id in port_ids
        )
        input_records_by_id = {str(item["artifact_id"]): item for item in input_records}
        input_hashes = tuple(str(input_records_by_id[artifact_id]["sha256"]) for artifact_id in input_ids)
        parameters = request.parameters_by_step.get(step.sequence, {})
        use_parameter_digest_store = _supports_runtime_parameter_sha256(self.store)
        run_id = "owow-run-" + sha256_json(
            {
                "plan_sha256": plan_sha256,
                "sequence": step.sequence,
                "contract_id": step.contract.contract_id,
                "contract_version": step.contract.version,
                "plugin_id": step.contract.plugin_id,
                "plugin_version": step.contract.plugin_version,
                "input_artifact_ids": list(input_ids),
                "input_sha256": list(input_hashes),
                "parameter_sha256": parameter_sha256,
            }
        )[:48]
        environment = step.environment
        if self._runtime_environment(step) != environment:
            raise _Blocked(
                "runtime_environment_changed",
                "Le fingerprint du runtime ou adaptateur a changé depuis le calcul du digest de plan.",
            )
        expected_outputs = self._actual_output_ids(step, run_id)
        output_budget = min(
            self.limits.max_total_output_bytes_per_plan - total_output_bytes,
            self.limits.max_total_output_bytes_per_step,
            self.limits.max_output_bytes_per_artifact * len(expected_outputs),
        )
        if expected_outputs and output_budget <= 0:
            raise _Blocked("output_budget_exceeded", "Le plan a épuisé son budget de sortie avant l'étape.")
        if use_parameter_digest_store:
            prepared_run = self.store._prepare_transform_run_with_parameter_sha256(
                step.contract.to_dict(),
                list(input_ids),
                parameters,
                parameter_sha256=parameter_sha256,
                environment=environment,
                run_id=run_id,
            )
        else:
            prepared_run = self.store.prepare_transform_run(
                step.contract.to_dict(),
                list(input_ids),
                parameters,
                environment=environment,
                run_id=run_id,
            )
        run = self.store.get_run(run_id)
        if run is None:
            run = prepared_run
            if not self._cache_environment_ready(environment):
                cache_record = run.get("cache")
                if isinstance(cache_record, dict):
                    cache_record["eligible"] = False
                    cache_record["state"] = "not_eligible"
                    cache_record.pop("key_sha256", None)
                    cache_record.pop("basis", None)
            run["extensions"] = {
                "owow.runtime": {
                    "plan_sha256": plan_sha256,
                    "sequence": step.sequence,
                    "planned_to_artifact_ids": dict(plan_map),
                    "approval_digest": approval.approval_digest if approval else None,
                    "environment": environment,
                }
            }
            run = self.store.record_run(run)
        elif run.get("status") == "skipped_cache":
            self._verify_cached_record_identity(
                run,
                step=step,
                input_ids=input_ids,
                input_hashes=input_hashes,
                parameter_hash=parameter_sha256,
                prepared_run=prepared_run,
                run_id=run_id,
                plan_sha256=plan_sha256,
            )
        else:
            self._verify_existing_run(
                run, step, input_ids, input_hashes, parameter_sha256, plan_sha256, environment
            )

        if run["status"] == "blocked":
            failure = run.get("failure", {"code": "step_blocked", "message": "Le run a déjà été bloqué."})
            code = str(failure.get("code", "step_blocked"))
            details: dict[str, Any] = {}
            if code in {"nondeterministic_replay_blocked", "output_id_conflict"}:
                persisted_details = failure.get("details", {})
                details = dict(persisted_details) if isinstance(persisted_details, Mapping) else {}
                details.update(
                    {
                        "run_id": run_id,
                        "partial_output_artifact_ids": list(details.get("partial_output_artifact_ids", ())),
                        "outputs_final": False,
                        "retryable": False,
                    }
                )
            raise _Blocked(code, str(failure.get("message", "Le run a déjà été bloqué.")), details=details)
        if run["status"] == "failed":
            failure = run.get("failure", {"code": "step_failed", "message": "Le run a déjà échoué."})
            code = str(failure.get("code", "step_failed"))
            details = {"run_id": run_id}
            if code == "handler_failed":
                details["error_type"] = failure.get("error_type")
            raise _Blocked(code, str(failure.get("message", "Le run a déjà échoué.")), details=details)

        if approval is not None:
            approval_event = {
                "approval_id": approval.approval_id,
                "plan_sha256": approval.plan_sha256,
                "sequence": approval.sequence,
                "contract_id": approval.contract_id,
                "contract_version": approval.contract_version,
                "capabilities": list(approval.capabilities),
                "cost_profile": dict(approval.cost_profile),
                "approval_reasons": list(approval.approval_reasons),
                "approval_digest": approval.approval_digest,
            }
            self.store.append_run_event(
                run_id,
                "approval.required",
                approval_event,
                event_id=f"{approval.approval_id}:required",
            )
            decision = request.approvals.get(approval.approval_digest)
            previous = self._approval_event(run_id, approval.approval_digest)
            if previous == "denied":
                if run["status"] == "planned":
                    failure = {"code": "approval_refused", "message": "L'approbation explicite a déjà été refusée."}
                    self.store.transition_run(run_id, "blocked", updates={"failure": failure, "finished_at": _utc_now()})
                raise _Blocked("approval_refused", "Cette approbation a déjà été refusée.")
            if decision is None and previous != "approved":
                return (
                    ExecutionStepResult(
                        sequence=step.sequence,
                        contract_id=step.contract.contract_id,
                        status="awaiting_approval",
                        run_id=run_id,
                        approval_state="required",
                        approval_digest=approval.approval_digest,
                        resource_estimates=self._resource_estimates(step),
                    ),
                    [],
                    {},
                    0,
                )
            approved = previous == "approved" or decision is True
            event = "approved" if approved else "denied"
            self.store.append_run_event(
                run_id,
                event,
                {"approval_id": approval.approval_id, "approval_digest": approval.approval_digest},
                event_id=f"{approval.approval_id}:{event}",
            )
            if not approved:
                failure = {"code": "approval_refused", "message": "L'approbation explicite a été refusée."}
                self.store.transition_run(run_id, "blocked", updates={"failure": failure, "finished_at": _utc_now()})
                raise _Blocked("approval_refused", failure["message"])
            approval_state = "approved"
        else:
            approval_state = "not_required"

        prepared_cache = run.get("cache", {}) if isinstance(run.get("cache", {}), Mapping) else {}
        cache_key = prepared_cache.get("key_sha256")
        if run.get("status") == "skipped_cache":
            source_run_id = run.get("cached_from_run_id")
            source_run = self.store.get_run(str(source_run_id)) if isinstance(source_run_id, str) else None
            artifacts = self._verify_cached_source(
                source_run,
                step=step,
                input_ids=input_ids,
                input_hashes=input_hashes,
                parameter_hash=parameter_sha256,
                environment=environment,
                cache_key=cache_key,
                require_hit_state=False,
            )
            if (
                not isinstance(source_run_id, str)
                or source_run_id == run_id
                or run.get("output_artifact_ids") != [str(item["artifact_id"]) for item in artifacts]
                or run.get("cache", {}).get("state") != "hit"
            ):
                raise _Blocked("cached_run_identity_mismatch", "Le run skipped_cache ne correspond plus à sa source vérifiée.")
            self._validate_output_budgets(artifacts, total_output_bytes)
            mapping = self._mapping_for_outputs(artifacts, expected_outputs)
            return self._cached_step_result(
                step=step,
                run_id=run_id,
                source_run_id=source_run_id,
                artifacts=artifacts,
                mapping=mapping,
                approval=approval,
                approval_state=approval_state,
                cache_key=cache_key,
            )

        if (
            run.get("status") == "planned"
            and (approval is None or approval_state == "approved")
            and self._cache_environment_ready(environment)
            and not step.contract.execution.side_effects
            and step.contract.execution.deterministic
            and step.contract.execution.cacheable
            and isinstance(cache_key, str)
        ):
            try:
                if use_parameter_digest_store:
                    cached_run = self.store._find_cached_run_with_parameter_sha256(
                        step.contract.to_dict(),
                        list(input_ids),
                        parameters,
                        parameter_sha256=parameter_sha256,
                        environment=environment,
                    )
                else:
                    cached_run = self.store.find_cached_run(
                        step.contract.to_dict(),
                        list(input_ids),
                        parameters,
                        environment=environment,
                    )
            except Exception as exc:
                raise _Blocked("cache_lookup_failed", "Le cache n'a pas pu être vérifié; l'étape est bloquée.") from exc
            if isinstance(cached_run, Mapping):
                cached_from_run_id = cached_run.get("run_id")
                candidate_errors = {
                    "cache_source_missing",
                    "cache_source_invalid",
                    "cache_basis_mismatch",
                    "cache_output_mapping_mismatch",
                    "cache_verification_missing",
                    "cache_output_missing",
                    "cache_output_provenance_mismatch",
                    "cache_output_hash_invalid",
                    "cache_output_hash_mismatch",
                    "cache_verified_output_mismatch",
                }
                try:
                    cached_artifacts = self._verify_cached_source(
                        cached_run,
                        step=step,
                        input_ids=input_ids,
                        input_hashes=input_hashes,
                        parameter_hash=parameter_sha256,
                        environment=environment,
                        cache_key=cache_key,
                        require_hit_state=True,
                    )
                except _Blocked as exc:
                    if exc.code not in candidate_errors:
                        raise
                    # A stale or inconsistent inter-run candidate is a safe
                    # miss. Current inputs, policy, run and storage integrity
                    # failures are outside this catch and remain fail-closed.
                    cached_artifacts = []
                    cached_from_run_id = None
                if isinstance(cached_from_run_id, str) and cached_from_run_id == run_id:
                    # A run cannot be its own cache source. Treat this as a
                    # malformed candidate and execute the planned operation.
                    cached_from_run_id = None
                if isinstance(cached_from_run_id, str):
                    if use_parameter_digest_store:
                        cache_record = self.store._record_cached_run_with_parameter_sha256(
                            step.contract.to_dict(),
                            list(input_ids),
                            parameters,
                            parameter_sha256=parameter_sha256,
                            environment=environment,
                            cached_from_run_id=cached_from_run_id,
                            run_id=run_id,
                        )
                    else:
                        cache_record = self.store.record_cached_run(
                            step.contract.to_dict(),
                            list(input_ids),
                            parameters,
                            environment=environment,
                            cached_from_run_id=cached_from_run_id,
                            run_id=run_id,
                        )
                    if isinstance(cache_record, Mapping):
                        if (
                            cache_record.get("status") != "skipped_cache"
                            or cache_record.get("cached_from_run_id") != cached_from_run_id
                            or cache_record.get("cache", {}).get("state") != "hit"
                            or cache_record.get("cache", {}).get("key_sha256") != cache_key
                            or cache_record.get("output_artifact_ids")
                            != [str(item["artifact_id"]) for item in cached_artifacts]
                        ):
                            raise _Blocked("cache_record_mismatch", "Le store n'a pas confirmé un hit de cache exact.")
                        source_after_record = self.store.get_run(cached_from_run_id)
                        verified_after_record = self._verify_cached_source(
                            source_after_record,
                            step=step,
                            input_ids=input_ids,
                            input_hashes=input_hashes,
                            parameter_hash=parameter_sha256,
                            environment=environment,
                            cache_key=cache_key,
                            require_hit_state=False,
                        )
                        verified_ids = [str(item["artifact_id"]) for item in verified_after_record]
                        if verified_ids != cache_record.get("output_artifact_ids"):
                            raise _Blocked(
                                "cache_record_outputs_changed",
                                "Les artefacts vérifiés après l'enregistrement du cache ont changé.",
                            )
                        self._validate_output_budgets(verified_after_record, total_output_bytes)
                        mapping = self._mapping_for_outputs(verified_after_record, expected_outputs)
                        return self._cached_step_result(
                            step=step,
                            run_id=run_id,
                            source_run_id=cached_from_run_id,
                            artifacts=verified_after_record,
                            mapping=mapping,
                            approval=approval,
                            approval_state=approval_state,
                            cache_key=cache_key,
                        )
                    refreshed = self.store.get_run(run_id)
                    if isinstance(refreshed, Mapping) and refreshed.get("status") == "skipped_cache":
                        source_id = refreshed.get("cached_from_run_id")
                        source = self.store.get_run(str(source_id)) if isinstance(source_id, str) else None
                        artifacts = self._verify_cached_source(
                            source,
                            step=step,
                            input_ids=input_ids,
                            input_hashes=input_hashes,
                            parameter_hash=parameter_sha256,
                            environment=environment,
                            cache_key=cache_key,
                            require_hit_state=False,
                        )
                        self._validate_output_budgets(artifacts, total_output_bytes)
                        mapping = self._mapping_for_outputs(artifacts, expected_outputs)
                        return self._cached_step_result(
                            step=step,
                            run_id=run_id,
                            source_run_id=str(source_id),
                            artifacts=artifacts,
                            mapping=mapping,
                            approval=approval,
                            approval_state=approval_state,
                            cache_key=cache_key,
                        )
                    if isinstance(refreshed, Mapping) and refreshed.get("status") != "planned":
                        raise _Blocked(
                            "cache_finalize_race",
                            "Le run a changé pendant la vérification du cache; aucun handler n'a été appelé.",
                        )

        if step.handler is None and run.get("status") != "succeeded":
            failure = {
                "code": "handler_not_registered",
                "message": "Aucun handler déjà activé et enregistré pour cette opération.",
                "retryable": False,
            }
            if run.get("status") == "planned":
                try:
                    self.store.append_run_event(
                        run_id,
                        "step.blocked",
                        {"sequence": step.sequence, "failure": failure},
                        event_id=f"{run_id}:step.blocked",
                    )
                except Exception:
                    pass
                self.store.transition_run(
                    run_id,
                    "blocked",
                    updates={"failure": failure, "finished_at": _utc_now()},
                )
            raise _Blocked(
                "handler_not_registered",
                failure["message"],
                details={"run_id": run_id, "retryable": False},
            )

        if run["status"] == "succeeded":
            artifacts = self._verify_output_artifacts(run.get("output_artifact_ids", ()), expected_outputs)
            self._validate_output_budgets(artifacts, total_output_bytes)
            try:
                self._ensure_output_events(run_id, artifacts)
                output_event_warning = None
            except Exception as exc:
                output_event_warning = _failure(
                    "output_event_unavailable",
                    "Le run est réussi, mais un événement output.published n'a pas pu être vérifié/réparé.",
                    error_type=type(exc).__name__,
                )
            mapping = self._mapping_for_outputs(artifacts, expected_outputs)
            checkpoint, checkpoint_warning = self._write_checkpoint_best_effort(
                run_id=run_id,
                plan_sha256=plan_sha256,
                next_step_index=step.index + 1,
                source_records=source_records,
                plan_map={**plan_map, **mapping},
                parameter_hashes=parameter_hashes,
                contract_records=contract_records,
                adapter_records=adapter_records,
            )
            return (
                ExecutionStepResult(
                    sequence=step.sequence,
                    contract_id=step.contract.contract_id,
                    status="succeeded",
                    run_id=run_id,
                    approval_state=approval_state,
                    approval_digest=approval.approval_digest if approval else None,
                    output_artifact_ids=tuple(item["artifact_id"] for item in artifacts),
                    outputs=tuple(artifacts),
                    checkpoint_id=checkpoint.get("checkpoint_id") if checkpoint else None,
                    resource_estimates=self._resource_estimates(step),
                    warnings=tuple(
                        warning for warning in (output_event_warning, checkpoint_warning) if warning is not None
                    ),
                ),
                artifacts,
                mapping,
                sum(int(item.get("size_bytes", 0)) for item in artifacts),
            )

        if self._all_expected_outputs_exist(expected_outputs):
            artifacts = self._verify_output_artifacts(
                [item["artifact_id"] for item in expected_outputs], expected_outputs
            )
            self._validate_output_budgets(artifacts, total_output_bytes)
            mapping = self._mapping_for_outputs(artifacts, expected_outputs)
            if run["status"] == "planned":
                run = self.store.transition_run(run_id, "running", updates={"started_at": _utc_now()})
            try:
                self._ensure_output_events(run_id, artifacts)
            except Exception as exc:
                raise _Blocked(
                    "output_publish_failed",
                    "Les artefacts existent, mais leur journal output.published n'a pas pu être réparé.",
                    details={
                        "run_id": run_id,
                        "partial_output_artifact_ids": [str(item["artifact_id"]) for item in artifacts],
                        "published_artifact_ids": [str(item["artifact_id"]) for item in artifacts],
                        "outputs_final": False,
                        "retryable": True,
                        "error_type": type(exc).__name__,
                    },
                ) from exc
            self.store.transition_run(
                run_id,
                "succeeded",
                updates={"output_artifact_ids": [item["artifact_id"] for item in artifacts], "finished_at": _utc_now()},
            )
            checkpoint, checkpoint_warning = self._write_checkpoint_best_effort(
                run_id=run_id,
                plan_sha256=plan_sha256,
                next_step_index=step.index + 1,
                source_records=source_records,
                plan_map={**plan_map, **mapping},
                parameter_hashes=parameter_hashes,
                contract_records=contract_records,
                adapter_records=adapter_records,
            )
            return (
                ExecutionStepResult(
                    sequence=step.sequence,
                    contract_id=step.contract.contract_id,
                    status="succeeded",
                    run_id=run_id,
                    approval_state=approval_state,
                    approval_digest=approval.approval_digest if approval else None,
                    output_artifact_ids=tuple(item["artifact_id"] for item in artifacts),
                    outputs=tuple(artifacts),
                    checkpoint_id=checkpoint.get("checkpoint_id") if checkpoint else None,
                    resource_estimates=self._resource_estimates(step),
                    warnings=(checkpoint_warning,) if checkpoint_warning else (),
                ),
                artifacts,
                mapping,
                sum(int(item.get("size_bytes", 0)) for item in artifacts),
            )

        if run["status"] == "running" and not step.contract.execution.deterministic:
            partial_ids: list[str] = []
            expected_by_id = {str(item["actual_id"]): item for item in expected_outputs}
            for candidate_id in run.get("output_artifact_ids", ()):
                candidate_id = str(candidate_id)
                spec = expected_by_id.get(candidate_id)
                if spec is None:
                    continue
                try:
                    self._verify_output_artifacts([candidate_id], [spec])
                except Exception:
                    continue
                partial_ids.append(candidate_id)
            for spec in expected_outputs:
                artifact_id = str(spec["actual_id"])
                if artifact_id in partial_ids or self.store.get_artifact(artifact_id) is None:
                    continue
                try:
                    self._verify_output_artifacts([artifact_id], [spec])
                except Exception:
                    continue
                partial_ids.append(artifact_id)
            partial_ids = _unique(partial_ids)
            failure = {
                "code": "nondeterministic_replay_blocked",
                "message": "Le run non déterministe interrompu exige une reprise attestée.",
                "retryable": False,
                "details": {
                    "partial_output_artifact_ids": partial_ids,
                    "outputs_final": False,
                    "retryable": False,
                },
            }
            try:
                self.store.append_run_event(
                    run_id,
                    "step.blocked",
                    {"sequence": step.sequence, "failure": failure, "partial_output_artifact_ids": partial_ids},
                    event_id=f"{run_id}:step.blocked",
                )
            except Exception:
                pass
            self.store.transition_run(
                run_id,
                "blocked",
                updates={"failure": failure, "finished_at": _utc_now()},
            )
            raise _Blocked(
                "nondeterministic_replay_blocked",
                "Un run non déterministe interrompu ne peut pas être rejoué sans attestation ou nouvel identifiant explicite.",
                details={
                    "run_id": run_id,
                    "partial_output_artifact_ids": partial_ids,
                    "outputs_final": False,
                    "retryable": False,
                },
            )

        if run["status"] == "planned":
            run = self.store.transition_run(run_id, "running", updates={"started_at": _utc_now()})
        staged: list[_StagedOutput] = []
        chunk_budget = _SharedChunkBudget(self.limits.max_output_chunks_per_step)
        try:
            try:
                self.store.append_run_event(run_id, "step.started", {"sequence": step.sequence, "contract_id": step.contract.contract_id}, event_id=f"{run_id}:step.started")
            except Exception as exc:
                raise _Blocked(
                    "step_start_event_failed",
                    "L'événement de démarrage n'a pas pu être journalisé; le handler n'a pas été appelé.",
                    details={"run_id": run_id, "error_type": type(exc).__name__},
                ) from exc
            with ExitStack() as stack:
                try:
                    handler_inputs, _ = self._open_inputs(
                        stack,
                        step,
                        input_mapping,
                        input_records,
                        total_input_bytes,
                    )
                except _Blocked:
                    raise
                except Exception as exc:
                    raise _Blocked(
                        "input_open_failed",
                        "Les artefacts d'entrée n'ont pas pu être ouverts ou vérifiés; le handler n'a pas été appelé.",
                        details={"run_id": run_id, "error_type": type(exc).__name__},
                    ) from exc
                try:
                    context = ExecutionContext(
                        run_id=run_id,
                        idempotency_key="owow-idem-" + sha256_json(
                            {
                                "run_id": run_id,
                                "sequence": step.sequence,
                                "contract_id": step.contract.contract_id,
                                "contract_version": step.contract.version,
                            }
                        ),
                        plan_sha256=plan_sha256,
                        sequence=step.sequence,
                        contract_id=step.contract.contract_id,
                        contract_version=step.contract.version,
                    )
                    result = step.handler(handler_inputs, parameters, context)
                    if not isinstance(result, Mapping):
                        raise _Blocked("invalid_handler_result", "Le handler doit retourner un mapping port→chunks.")
                    expected_ports = {str(item["port_id"]) for item in expected_outputs}
                    if set(result) != expected_ports:
                        raise _Blocked("output_ports_mismatch", "Le handler a retourné des ports différents du contrat.")
                    expected_by_port: dict[str, list[Mapping[str, Any]]] = {}
                    for expected in expected_outputs:
                        expected_by_port.setdefault(str(expected["port_id"]), []).append(expected)
                    for port_id, port_outputs in expected_by_port.items():
                        returned = result[port_id]
                        if isinstance(returned, AdapterOutputBatch):
                            streams = returned.streams
                        elif len(port_outputs) == 1:
                            streams = (returned,)
                        else:
                            raise _Blocked(
                                "output_stream_count_mismatch",
                                f"Le port {port_id} exige AdapterOutputBatch avec {len(port_outputs)} flux.",
                                details={"planned_streams": len(port_outputs), "returned_streams": 1},
                            )
                        if len(streams) != len(port_outputs):
                            raise _Blocked(
                                "output_stream_count_mismatch",
                                f"Le handler a retourné un nombre incorrect de flux pour {port_id}.",
                                details={"planned_streams": len(port_outputs), "returned_streams": len(streams)},
                            )
                        for expected, chunks in zip(port_outputs, streams):
                            staged.append(self._stage_output(run_id, expected, chunks, output_budget, chunk_budget))
                            output_budget -= staged[-1].size_bytes
                            if output_budget < 0:
                                raise _Blocked("output_budget_exceeded", "La sortie de l'étape dépasse son budget total.")
                except _Blocked:
                    raise
                except Exception as exc:
                    self._cleanup_staged(staged)
                    failure = {
                        "code": "handler_failed",
                        "message": "Le handler a échoué avant publication.",
                        "retryable": False,
                        "error_type": type(exc).__name__,
                    }
                    try:
                        self.store.append_run_event(
                            run_id,
                            "step.failed",
                            {"sequence": step.sequence, "error_type": type(exc).__name__},
                            event_id=f"{run_id}:step.failed",
                        )
                    except Exception as event_exc:
                        failure["event_error_type"] = type(event_exc).__name__
                    try:
                        self.store.transition_run(run_id, "failed", updates={"failure": failure, "finished_at": _utc_now()})
                    except Exception as transition_exc:
                        failure["transition_error_type"] = type(transition_exc).__name__
                    raise _Blocked(
                        "handler_failed",
                        failure["message"],
                        details={**failure, "run_id": run_id},
                    ) from exc
        except _Blocked as exc:
            self._cleanup_staged(staged)
            if exc.code == "handler_failed":
                raise
            failure = {"code": exc.code, "message": str(exc), "details": exc.details}
            try:
                self.store.append_run_event(
                    run_id,
                    "step.blocked",
                    {"sequence": step.sequence, "failure": failure},
                    event_id=f"{run_id}:step.blocked",
                )
            except Exception as event_exc:
                failure["event_error_type"] = type(event_exc).__name__
            current_run = self.store.get_run(run_id) or {}
            if current_run.get("status") == "running":
                self.store.transition_run(
                    run_id,
                    "blocked",
                    updates={"failure": failure, "finished_at": _utc_now()},
                )
            raise
        except Exception as exc:
            self._cleanup_staged(staged)
            failure = {
                "code": "input_verification_failed",
                "message": "La vérification finale d'une entrée a échoué; le handler ne sera pas rejoué automatiquement.",
                "error_type": type(exc).__name__,
            }
            try:
                self.store.append_run_event(
                    run_id,
                    "step.blocked",
                    {"sequence": step.sequence, "failure": failure},
                    event_id=f"{run_id}:step.blocked",
                )
            except Exception:
                pass
            current_run = self.store.get_run(run_id) or {}
            if current_run.get("status") == "running":
                self.store.transition_run(run_id, "blocked", updates={"failure": failure, "finished_at": _utc_now()})
            raise _Blocked(
                "input_verification_failed",
                failure["message"],
                details={"error_type": type(exc).__name__, "run_id": run_id},
            ) from exc

        published: list[dict[str, Any]] = []
        publication_warning: Mapping[str, Any] | None = None
        try:
            for staged_output in staged:
                existing = self.store.get_artifact(staged_output.actual_id)
                if existing is not None:
                    try:
                        current_hash = self.store.verify_artifact(staged_output.actual_id)
                    except Exception as exc:
                        raise _Blocked(
                            "output_id_conflict",
                            "Une sortie existe sous l'ID déterministe attendu, mais son contenu n'est pas vérifiable.",
                            details={"artifact_id": staged_output.actual_id},
                        ) from exc
                    if current_hash != staged_output.sha256 or existing.get("size_bytes") != staged_output.size_bytes:
                        raise _Blocked("output_id_conflict", "Une sortie existe sous le même ID avec un contenu différent.")
                    artifact = self.store.publish_run_output(
                        run_id,
                        staged_output.path,
                        staged_output.metadata,
                        max_bytes=min(
                            self.limits.max_output_bytes_per_artifact,
                            max(
                                1,
                                self.limits.max_total_output_bytes_per_plan
                                - total_output_bytes
                                - sum(item["size_bytes"] for item in published),
                            ),
                        ),
                    )
                else:
                    artifact = self.store.publish_run_output(
                        run_id,
                        staged_output.path,
                        staged_output.metadata,
                        max_bytes=min(
                            self.limits.max_output_bytes_per_artifact,
                            max(
                                1,
                                self.limits.max_total_output_bytes_per_plan
                                - total_output_bytes
                                - sum(item["size_bytes"] for item in published),
                            ),
                        ),
                    )
                published.append(artifact)
            output_ids = [str(item["artifact_id"]) for item in published]
            self._ensure_output_events(run_id, published)
            if run["status"] == "running":
                self.store.transition_run(
                    run_id,
                    "succeeded",
                    updates={"output_artifact_ids": output_ids, "finished_at": _utc_now()},
                )
            self.store.append_run_event(
                run_id,
                "step.succeeded",
                {"sequence": step.sequence, "output_artifact_ids": output_ids},
                event_id=f"{run_id}:step.succeeded",
            )
        except Exception as exc:
            self._cleanup_staged(staged)
            current_run = self.store.get_run(run_id) or {}
            expected_ids = [str(item["actual_id"]) for item in expected_outputs]
            if current_run.get("status") == "succeeded" and current_run.get("output_artifact_ids") == expected_ids:
                # The durable run is final; a later event write failed. Preserve the
                # successful output and report the missing event separately.
                published = self._verify_output_artifacts(expected_ids, expected_outputs)
                publication_warning = _failure(
                    "completion_event_unavailable",
                    "Les sorties et le run sont réussis, mais l'événement de fin n'a pas pu être écrit.",
                    error_type=type(exc).__name__,
                )
            else:
                output_id_conflict = isinstance(exc, _Blocked) and exc.code == "output_id_conflict"
                attached_ids: list[str] = []
                verified_partials: list[dict[str, Any]] = []
                staged_by_id = {item.actual_id: item for item in staged}
                for spec in expected_outputs:
                    artifact_id = str(spec["actual_id"])
                    artifact = self.store.get_artifact(artifact_id)
                    if artifact is None:
                        continue
                    try:
                        verified = self._verify_output_artifacts([artifact_id], [spec])[0]
                        digest = self.store.verify_artifact(artifact_id)
                    except Exception:
                        continue
                    staged_output = staged_by_id.get(artifact_id)
                    if staged_output is not None and (
                        digest != staged_output.sha256
                        or verified.get("size_bytes") != staged_output.size_bytes
                    ):
                        continue
                    attached_ids.append(artifact_id)
                    verified_partials.append(verified)
                retryable = not output_id_conflict
                if output_id_conflict:
                    failure = {
                        "code": "output_id_conflict",
                        "message": str(exc),
                        "retryable": False,
                        "details": {"partial_output_artifact_ids": attached_ids},
                    }
                    try:
                        self.store.append_run_event(
                            run_id,
                            "step.blocked",
                            {"sequence": step.sequence, "failure": failure},
                            event_id=f"{run_id}:step.blocked",
                        )
                    except Exception:
                        pass
                    current_run = self.store.get_run(run_id) or {}
                    if current_run.get("status") == "running":
                        self.store.transition_run(
                            run_id,
                            "blocked",
                            updates={"failure": failure, "finished_at": _utc_now()},
                        )
                else:
                    try:
                        self.store.append_run_event(
                            run_id,
                            "runtime.publish_failed",
                            {"sequence": step.sequence, "error_type": type(exc).__name__},
                            event_id=f"{run_id}:publish-failed:{len(published)}",
                        )
                    except Exception:
                        pass
                try:
                    self._ensure_output_events(run_id, verified_partials)
                except Exception:
                    pass
                raise _Blocked(
                    "output_id_conflict" if output_id_conflict else "output_publish_failed",
                    str(exc) if output_id_conflict else "La publication des sorties est incomplète; le run reste récupérable par reprise idempotente.",
                    details={
                        "run_id": run_id,
                        "partial_output_artifact_ids": list(attached_ids),
                        "published_artifact_ids": list(attached_ids),
                        "outputs_final": False,
                        "retryable": retryable,
                    },
                ) from exc
        finally:
            self._cleanup_staged(staged)

        mapping = self._mapping_for_outputs(published, expected_outputs)
        checkpoint, checkpoint_warning = self._write_checkpoint_best_effort(
            run_id=run_id,
            plan_sha256=plan_sha256,
            next_step_index=step.index + 1,
            source_records=source_records,
            plan_map={**plan_map, **mapping},
            parameter_hashes=parameter_hashes,
            contract_records=contract_records,
            adapter_records=adapter_records,
        )
        return (
            ExecutionStepResult(
                sequence=step.sequence,
                contract_id=step.contract.contract_id,
                status="succeeded",
                run_id=run_id,
                approval_state=approval_state,
                approval_digest=approval.approval_digest if approval else None,
                output_artifact_ids=tuple(item["artifact_id"] for item in published),
                outputs=tuple(published),
                checkpoint_id=checkpoint.get("checkpoint_id") if checkpoint else None,
                resource_estimates=self._resource_estimates(step),
                warnings=tuple(
                    warning
                    for warning in (publication_warning, checkpoint_warning)
                    if warning is not None
                ),
            ),
            published,
            mapping,
            sum(int(item.get("size_bytes", 0)) for item in published),
        )

    def _open_inputs(
        self,
        stack: ExitStack,
        step: _Step,
        port_ids: Mapping[str, Sequence[str]],
        input_records: Sequence[Mapping[str, Any]],
        total_size: int,
    ) -> tuple[dict[str, tuple[ArtifactReader, ...]], _SharedReadBudget]:
        budget = _SharedReadBudget(min(total_size, self.limits.max_total_input_bytes_per_step))
        records_by_id = {str(item["artifact_id"]): item for item in input_records}
        readers: dict[str, tuple[ArtifactReader, ...]] = {}
        contract_limits = step.contract.extensions.get("owow.adapter", {})
        total_cap = self.limits.max_total_input_bytes_per_step
        if contract_limits.get("input_mode") == "bounded-buffer":
            total_cap = min(total_cap, int(contract_limits["max_input_bytes"]))
            budget.remaining = min(budget.remaining, total_cap)
        for port_id, artifact_ids in port_ids.items():
            port_readers: list[ArtifactReader] = []
            for artifact_id in artifact_ids:
                record = records_by_id[artifact_id]
                size = int(record["size_bytes"])
                if size > total_cap:
                    raise _Blocked("step_input_budget_exceeded", f"L'artefact {artifact_id} dépasse le plafond du contrat.")
                reader = stack.enter_context(
                    self.store.open_artifact_reader(
                        artifact_id,
                        max_read_bytes=min(max(1, size), self.limits.max_input_bytes_per_artifact, total_cap),
                    )
                )
                port_readers.append(
                    _LimitedReader(
                        reader,
                        artifact_size=size,
                        artifact_limit=min(size, self.limits.max_input_bytes_per_artifact, total_cap),
                        chunk_size=self.limits.chunk_size_bytes,
                        shared_budget=budget,
                    )
                )
            readers[port_id] = tuple(port_readers)
        return readers, budget

    def _stage_output(
        self,
        run_id: str,
        expected: Mapping[str, Any],
        chunks: Any,
        remaining_budget: int,
        chunk_budget: _SharedChunkBudget,
    ) -> _StagedOutput:
        if isinstance(chunks, (bytes, bytearray, str)):
            raise _Blocked("invalid_output_stream", "Le handler doit retourner un itérateur de chunks bytes, pas un buffer complet.")
        try:
            iterator = iter(chunks)
        except TypeError as exc:
            raise _Blocked("invalid_output_stream", "La sortie du handler n'est pas itérable.") from exc
        directory = Path(self.store.state_dir) / "runtime-staging"
        directory.mkdir(parents=True, exist_ok=True)
        try:
            if not directory.resolve().is_relative_to(Path(self.store.project_dir).resolve()):
                raise _Blocked("unsafe_staging_path", "Le dossier de staging sort du projet.")
        except AttributeError:  # Python versions without Path.is_relative_to
            if Path(self.store.project_dir).resolve() not in directory.resolve().parents:
                raise _Blocked("unsafe_staging_path", "Le dossier de staging sort du projet.")
        fd, raw_path = tempfile.mkstemp(prefix="owow-runtime-", suffix=".part", dir=directory)
        path = Path(raw_path)
        digest = hashlib.sha256()
        size = 0
        try:
            with os.fdopen(fd, "wb") as target:
                for chunk in iterator:
                    chunk_budget.used += 1
                    if chunk_budget.used > chunk_budget.limit:
                        raise _Blocked(
                            "output_chunk_count_exceeded",
                            "Le nombre de chunks de sortie dépasse le plafond par étape.",
                            details={"chunk_limit": chunk_budget.limit},
                        )
                    if not isinstance(chunk, bytes):
                        raise _Blocked("invalid_output_chunk", "Chaque bloc de sortie doit être bytes.")
                    if len(chunk) > self.limits.max_output_chunk_bytes:
                        raise _Blocked("output_chunk_too_large", "Un chunk de sortie dépasse le plafond de chunk.")
                    size += len(chunk)
                    if size > self.limits.max_output_bytes_per_artifact or size > remaining_budget:
                        raise _Blocked("output_limit_exceeded", "La sortie dépasse le budget bytes déclaré.", details={"size_bytes": size, "per_artifact_limit": self.limits.max_output_bytes_per_artifact, "remaining_plan_budget": remaining_budget})
                    digest.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        actual_id = self._actual_id(run_id, str(expected["port_id"]), int(expected["output_index"]))
        source_fields = {
            "artifact_id": actual_id,
            "kind": expected["kind"],
            "media_type": expected["media_type"],
            "format": expected["format"],
            "owner": "framework" if expected["adapter_id"] == "owow.native.text" else "plugin",
            "metadata": {
                "contract_id": expected["contract_id"],
                "port_id": expected["port_id"],
                "adapter_id": expected["adapter_id"],
                "adapter_version": expected["adapter_version"],
            },
        }
        return _StagedOutput(
            planned_id=str(expected["planned_id"]),
            actual_id=actual_id,
            port_id=str(expected["port_id"]),
            path=path,
            sha256=digest.hexdigest(),
            size_bytes=size,
            metadata=source_fields,
        )

    def _expected_outputs(self, step: _Step, run_id: str) -> list[dict[str, Any]]:
        by_port: dict[str, list[Any]] = {}
        for output in _items(step.data.get("outputs")):
            by_port.setdefault(str(_get(output, "port_id")), []).append(output)
        expected: list[dict[str, Any]] = []
        index = 0
        for port in step.contract.outputs:
            outputs = by_port.get(port.port_id, [])
            if len(outputs) != port.min_artifacts:
                raise _Blocked("output_stream_count_mismatch", f"Le runtime attend exactement {port.min_artifacts} sortie(s) pour le port {port.port_id}.")
            for item in outputs:
                expected.append(
                    {
                        "planned_id": str(_get(item, "artifact_id")),
                        "actual_id": self._actual_id(run_id, port.port_id, index),
                        "port_id": port.port_id,
                        "output_index": index,
                        "kind": str(_get(item, "kind")),
                        "media_type": str(_get(item, "media_type")),
                        "format": str(_get(item, "format")),
                        "contract_id": step.contract.contract_id,
                        "adapter_id": step.adapter.adapter_id,
                        "adapter_version": step.adapter.version,
                        "run_id": run_id,
                    }
                )
                index += 1
        return expected

    def _actual_output_ids(self, step: _Step, run_id: str) -> list[dict[str, Any]]:
        return self._expected_outputs(step, run_id)

    @staticmethod
    def _actual_id(run_id: str, port_id: str, output_index: int) -> str:
        return "owow-artifact-" + sha256_json({"run_id": run_id, "port_id": port_id, "output_index": output_index})[:48]

    def _verify_existing_run(
        self,
        run: Mapping[str, Any],
        step: _Step,
        input_ids: Sequence[str],
        input_hashes: Sequence[str],
        parameter_hash: str,
        plan_sha256: str,
        environment: Mapping[str, Any],
    ) -> None:
        runtime = run.get("extensions", {}).get("owow.runtime", {})
        if (
            run.get("contract_id") != step.contract.contract_id
            or run.get("contract_version") != step.contract.version
            or run.get("plugin_id") != step.contract.plugin_id
            or run.get("plugin_version") != step.contract.plugin_version
            or run.get("input_artifact_ids") != list(input_ids)
            or run.get("input_sha256") != list(input_hashes)
            or run.get("parameter_sha256") != parameter_hash
            or runtime.get("plan_sha256") != plan_sha256
            or runtime.get("sequence") != step.sequence
            or runtime.get("environment") != dict(environment)
        ):
            raise _Blocked("run_identity_conflict", "Le run existant ne correspond pas au plan, versions, hashes ou paramètres actuels.")

    def _verify_cached_record_identity(
        self,
        run: Mapping[str, Any],
        *,
        step: _Step,
        input_ids: Sequence[str],
        input_hashes: Sequence[str],
        parameter_hash: str,
        prepared_run: Mapping[str, Any],
        run_id: str,
        plan_sha256: str,
    ) -> None:
        cache = run.get("cache", {})
        expected_cache = prepared_run.get("cache", {})
        extensions = run.get("extensions", {})
        runtime = extensions.get("owow.runtime", {}) if isinstance(extensions, Mapping) else {}
        if (
            run.get("run_id") != run_id
            or run.get("contract_id") != step.contract.contract_id
            or run.get("contract_version") != step.contract.version
            or run.get("plugin_id") != step.contract.plugin_id
            or run.get("plugin_version") != step.contract.plugin_version
            or run.get("input_artifact_ids") != list(input_ids)
            or run.get("input_sha256") != list(input_hashes)
            or run.get("parameter_sha256") != parameter_hash
            or runtime.get("plan_sha256") != plan_sha256
            or runtime.get("sequence") != step.sequence
            or runtime.get("environment") != step.environment
            or not isinstance(cache, Mapping)
            or not isinstance(expected_cache, Mapping)
            or cache.get("eligible") is not True
            or cache.get("state") != "hit"
            or cache.get("key_sha256") != expected_cache.get("key_sha256")
            or not isinstance(run.get("cached_from_run_id"), str)
            or not run.get("cached_from_run_id")
            or run.get("cached_from_run_id") == run_id
        ):
            raise _Blocked("cached_run_identity_mismatch", "Le run skipped_cache ne correspond pas à l'identité et au cache actuels.")

    def _approval_event(self, run_id: str, digest: str) -> str | None:
        for event in self.store.list_run_events(run_id):
            kind = event.get("event_type", event.get("type"))
            details = event.get("details", event.get("event", {}))
            if not isinstance(details, Mapping) or details.get("approval_digest") != digest:
                continue
            if kind in {"approved", "approval.approved"}:
                return "approved"
            if kind in {"denied", "approval.denied"}:
                return "denied"
        return None

    def _all_expected_outputs_exist(self, expected: Sequence[Mapping[str, Any]]) -> bool:
        return bool(expected) and all(self.store.get_artifact(item["actual_id"]) is not None for item in expected)

    def _verify_output_artifacts(
        self,
        artifact_ids: Sequence[str],
        expected: Sequence[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        if list(artifact_ids) != [str(item["actual_id"]) for item in expected]:
            raise _Blocked("run_output_mismatch", "Les artefacts persistés ne correspondent pas aux sorties planifiées.")
        result: list[dict[str, Any]] = []
        for artifact_id, spec in zip(artifact_ids, expected):
            artifact = self.store.get_artifact(artifact_id)
            if artifact is None or self.store.artifact_is_stale(artifact_id):
                raise _Blocked("output_artifact_missing", f"La sortie {artifact_id} est absente ou périmée.")
            if any(artifact.get(key) != spec[key] for key in ("kind", "media_type", "format")):
                raise _Blocked("output_artifact_mismatch", f"La sortie {artifact_id} ne correspond plus au contrat.")
            expected_owner = "framework" if spec["adapter_id"] == "owow.native.text" else "plugin"
            provenance = artifact.get("provenance", {})
            metadata = artifact.get("metadata", {})
            if (
                artifact.get("owner") != expected_owner
                or artifact.get("locked") is not True
                or artifact.get("overwrite_policy") != "never"
                or not isinstance(provenance, Mapping)
                or provenance.get("transform_run_id") != spec["run_id"]
                or not isinstance(metadata, Mapping)
                or metadata.get("contract_id") != spec["contract_id"]
                or metadata.get("port_id") != spec["port_id"]
                or metadata.get("adapter_id") != spec["adapter_id"]
                or metadata.get("adapter_version") != spec["adapter_version"]
            ):
                raise _Blocked("output_provenance_mismatch", f"La provenance de la sortie {artifact_id} ne correspond pas au run.")
            run = self.store.get_run(str(spec["run_id"]))
            if (
                not isinstance(run, Mapping)
                or provenance.get("source_artifact_ids") != run.get("input_artifact_ids")
            ):
                raise _Blocked("output_provenance_mismatch", f"Les sources de la sortie {artifact_id} ne correspondent pas au run.")
            self.store.verify_artifact(artifact_id)
            result.append(artifact)
        return result

    def _verify_cached_source(
        self,
        cached_run: Mapping[str, Any] | None,
        *,
        step: _Step,
        input_ids: Sequence[str],
        input_hashes: Sequence[str],
        parameter_hash: str,
        environment: Mapping[str, Any],
        cache_key: str | None,
        require_hit_state: bool,
    ) -> list[dict[str, Any]]:
        """Recheck a cache source against this exact operation and output ports."""

        if not isinstance(cached_run, Mapping):
            raise _Blocked("cache_source_missing", "Le run source du cache est absent.")
        if not self._cache_environment_ready(environment):
            raise _Blocked("cache_environment_unavailable", "Le fingerprint de l'environnement du cache n'est plus disponible.")
        source_id = cached_run.get("run_id")
        cache = cached_run.get("cache")
        extensions = cached_run.get("extensions", {})
        runtime = extensions.get("owow.runtime", {}) if isinstance(extensions, Mapping) else {}
        if not isinstance(source_id, str) or not source_id or not isinstance(cache, Mapping):
            raise _Blocked("cache_source_invalid", "Le run source du cache est incomplet.")
        expected_cache_basis = [
            "contract_version",
            "contract_definition",
            "input_hashes",
            "parameters",
            "plugin_version",
            "plugin_definition",
            "environment",
        ]
        if (
            cached_run.get("status") != "succeeded"
            or cached_run.get("contract_id") != step.contract.contract_id
            or cached_run.get("contract_version") != step.contract.version
            or cached_run.get("plugin_id") != step.contract.plugin_id
            or cached_run.get("plugin_version") != step.contract.plugin_version
            or cached_run.get("input_artifact_ids") != list(input_ids)
            or cached_run.get("input_sha256") != list(input_hashes)
            or cached_run.get("parameter_sha256") != parameter_hash
            or runtime.get("environment") != dict(environment)
            or cache.get("eligible") is not True
            or cache.get("key_version") != 2
            or cache.get("environment") != dict(environment)
            or cache.get("basis") != expected_cache_basis
            or not isinstance(cache_key, str)
            or cache.get("key_sha256") != cache_key
            or (require_hit_state and cache.get("state") != "hit")
            or (not step.contract.execution.deterministic)
            or (not step.contract.execution.cacheable)
            or step.contract.execution.side_effects
        ):
            raise _Blocked("cache_basis_mismatch", "La source ne correspond pas au contrat, aux hashes, paramètres ou environnement actuels.")

        expected = self._expected_outputs(step, source_id)
        output_ids = cached_run.get("output_artifact_ids")
        expected_ids = [str(item["actual_id"]) for item in expected]
        if not isinstance(output_ids, list) or output_ids != expected_ids:
            raise _Blocked("cache_output_mapping_mismatch", "Les sorties en cache ne suivent pas la cardinalité et l'ordre des ports prévus.")
        verified: list[Any] = []
        if require_hit_state:
            verified_value = cached_run.get("verified_outputs")
            if not isinstance(verified_value, list) or [
                item.get("artifact_id") if isinstance(item, Mapping) else None for item in verified_value
            ] != output_ids:
                raise _Blocked("cache_verification_missing", "Le store n'a pas retourné les sorties vérifiées dans l'ordre exact.")
            verified = verified_value

        artifacts: list[dict[str, Any]] = []
        expected_owner = "framework" if step.adapter.adapter_id == "owow.native.text" else "plugin"
        for output_index, (artifact_id, spec) in enumerate(zip(output_ids, expected)):
            artifact = self.store.get_artifact(str(artifact_id))
            if artifact is None or self.store.artifact_is_stale(str(artifact_id)):
                raise _Blocked("cache_output_missing", f"La sortie en cache {artifact_id} est absente ou périmée.")
            provenance = artifact.get("provenance", {})
            metadata = artifact.get("metadata", {})
            if (
                any(artifact.get(key) != spec[key] for key in ("kind", "media_type", "format"))
                or artifact.get("owner") != expected_owner
                or artifact.get("locked") is not True
                or artifact.get("overwrite_policy") != "never"
                or not isinstance(provenance, Mapping)
                or provenance.get("transform_run_id") != source_id
                or provenance.get("source_artifact_ids") != list(input_ids)
                or not isinstance(metadata, Mapping)
                or metadata.get("contract_id") != step.contract.contract_id
                or metadata.get("port_id") != spec["port_id"]
                or metadata.get("adapter_id") != step.adapter.adapter_id
                or metadata.get("adapter_version") != step.adapter.version
            ):
                raise _Blocked("cache_output_provenance_mismatch", f"La sortie {artifact_id} ne correspond pas à sa source en cache.")
            try:
                actual_hash = self.store.verify_artifact(str(artifact_id))
            except Exception as exc:
                raise _Blocked("cache_output_hash_invalid", f"Le hash de {artifact_id} n'est pas vérifiable.") from exc
            if (
                not isinstance(actual_hash, str)
                or len(actual_hash) != 64
                or artifact.get("sha256") != actual_hash
                or not isinstance(artifact.get("size_bytes"), int)
                or isinstance(artifact.get("size_bytes"), bool)
                or artifact["size_bytes"] < 0
            ):
                raise _Blocked("cache_output_hash_mismatch", f"Le hash ou la taille de {artifact_id} ne correspond plus au registre.")
            if require_hit_state:
                verified_record = verified[output_index]
                if (
                    not isinstance(verified_record, Mapping)
                    or verified_record.get("sha256") != actual_hash
                    or verified_record.get("size_bytes") != artifact.get("size_bytes")
                ):
                    raise _Blocked("cache_verified_output_mismatch", f"Le résumé vérifié de {artifact_id} ne correspond plus à l'artefact.")
            artifacts.append(artifact)
        return artifacts

    def _cached_step_result(
        self,
        *,
        step: _Step,
        run_id: str,
        source_run_id: str,
        artifacts: Sequence[Mapping[str, Any]],
        mapping: Mapping[str, str],
        approval: ApprovalRequest | None,
        approval_state: str,
        cache_key: str | None,
    ) -> tuple[ExecutionStepResult, list[dict[str, Any]], dict[str, str], int]:
        normalized = [dict(item) for item in artifacts]
        ids = tuple(str(item["artifact_id"]) for item in normalized)
        byte_count = sum(int(item["size_bytes"]) for item in normalized)
        return (
            ExecutionStepResult(
                sequence=step.sequence,
                contract_id=step.contract.contract_id,
                status="skipped_cache",
                run_id=run_id,
                approval_state=approval_state,
                approval_digest=approval.approval_digest if approval else None,
                output_artifact_ids=ids,
                outputs=tuple(normalized),
                resource_estimates=self._resource_estimates(step),
                outputs_final=True,
                cache_state="hit",
                cache_source_run_id=source_run_id,
                cached_from_run_id=source_run_id,
                cache_key_sha256=cache_key,
            ),
            normalized,
            dict(mapping),
            byte_count,
        )

    def _ensure_output_events(self, run_id: str, artifacts: Sequence[Mapping[str, Any]]) -> None:
        """Repair the idempotent output.published journal event for persisted outputs."""
        for artifact in artifacts:
            artifact_id = artifact.get("artifact_id")
            if not isinstance(artifact_id, str) or not artifact_id:
                raise _Blocked("output_artifact_id_missing", "Une sortie persistée n'a pas d'identifiant valide.")
            digest = self.store.verify_artifact(artifact_id)
            if not isinstance(digest, str) or len(digest) != 64:
                raise _Blocked("output_artifact_hash_missing", f"Le hash de {artifact_id} n'est pas vérifiable.")
            event_id = "output-" + sha256_json({"run_id": run_id, "artifact_id": artifact_id})[:40]
            self.store.append_run_event(
                run_id,
                "output.published",
                {"artifact_id": artifact_id, "sha256": digest},
                event_id=event_id,
            )

    def _validate_output_budgets(
        self,
        artifacts: Sequence[Mapping[str, Any]],
        total_output_bytes: int,
    ) -> int:
        sizes: list[int] = []
        for artifact in artifacts:
            size = artifact.get("size_bytes")
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                raise _Blocked("output_size_unknown", "Une sortie persistée n'a pas de taille vérifiable.")
            if size > self.limits.max_output_bytes_per_artifact:
                raise _Blocked("output_limit_exceeded", "Une sortie persistée dépasse la limite par artefact.")
            sizes.append(size)
        step_size = sum(sizes)
        if step_size > self.limits.max_total_output_bytes_per_step:
            raise _Blocked("output_limit_exceeded", "Les sorties persistées dépassent le budget bytes par étape.")
        if total_output_bytes + step_size > self.limits.max_total_output_bytes_per_plan:
            raise _Blocked("output_budget_exceeded", "Les sorties persistées dépassent le budget bytes du plan.")
        return step_size

    @staticmethod
    def _mapping_for_outputs(
        artifacts: Sequence[Mapping[str, Any]],
        expected: Sequence[Mapping[str, Any]],
    ) -> dict[str, str]:
        if len(expected) != len(artifacts):
            raise _Blocked("output_mapping_mismatch", "Le nombre de sorties réelles ne correspond pas au plan.")
        return {
            str(spec["planned_id"]): str(actual["artifact_id"])
            for spec, actual in zip(expected, artifacts)
        }

    def _all_output_records(self, plan_map: Mapping[str, str]) -> list[dict[str, str]]:
        records: list[dict[str, str]] = []
        for artifact_id in sorted(set(plan_map.values())):
            artifact = self.store.get_artifact(artifact_id)
            if artifact is None or self.store.artifact_is_stale(artifact_id):
                raise _Blocked("checkpoint_output_missing", f"La sortie {artifact_id} est absente ou périmée.")
            try:
                digest = self.store.verify_artifact(artifact_id)
            except Exception as exc:
                raise _Blocked("checkpoint_output_changed", f"La sortie {artifact_id} a échoué à la vérification.") from exc
            if not isinstance(digest, str) or len(digest) != 64:
                raise _Blocked("checkpoint_output_hash_missing", f"Le hash de {artifact_id} n'est pas vérifiable.")
            records.append({"artifact_id": artifact_id, "sha256": digest})
        return records

    def _write_checkpoint(
        self,
        *,
        run_id: str,
        plan_sha256: str,
        next_step_index: int,
        source_records: Sequence[Mapping[str, Any]],
        outputs: Sequence[Mapping[str, str]],
        plan_map: Mapping[str, str],
        parameter_hashes: Sequence[Mapping[str, Any]],
        contract_records: Sequence[Mapping[str, Any]],
        adapter_records: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any]:
        runtime_state = {
            "plan_sha256": plan_sha256,
            "next_step_index": next_step_index,
            "source_artifacts": [dict(item) for item in source_records],
            "outputs": [dict(item) for item in outputs],
            "step_parameters_sha256": [dict(item) for item in parameter_hashes],
            "contracts": [dict(item) for item in contract_records],
            "adapters": [dict(item) for item in adapter_records],
            "planned_to_artifact_ids": dict(plan_map),
        }
        state_bytes = canonical_json_bytes(runtime_state)
        state_dir = Path(self.store.state_dir) / "runtime-state"
        state_dir.mkdir(parents=True, exist_ok=True)
        state_path = state_dir / f"{run_id}-{next_step_index}.json"
        if state_path.exists():
            if state_path.read_bytes() != state_bytes:
                raise _Blocked("checkpoint_state_conflict", "Un fichier d'état de reprise existe avec un contenu différent.")
        else:
            fd, temp_name = tempfile.mkstemp(prefix="owow-state-", suffix=".part", dir=state_dir)
            temp_path = Path(temp_name)
            try:
                with os.fdopen(fd, "wb") as target:
                    target.write(state_bytes)
                    target.flush()
                    os.fsync(target.fileno())
                try:
                    os.link(temp_path, state_path)
                except FileExistsError:
                    if state_path.read_bytes() != state_bytes:
                        raise _Blocked("checkpoint_state_conflict", "L'état de reprise concurrent ne correspond pas.")
                temp_path.unlink(missing_ok=True)
            except Exception:
                temp_path.unlink(missing_ok=True)
                raise
        checkpoint_id = "owow-checkpoint-" + sha256_json({"run_id": run_id, "plan_sha256": plan_sha256, "next_step_index": next_step_index})[:40]
        return self.store.record_runtime_checkpoint(
            run_id,
            state_path,
            runtime_state=runtime_state,
            checkpoint_id=checkpoint_id,
        )

    def _write_checkpoint_best_effort(
        self,
        *,
        run_id: str,
        plan_sha256: str,
        next_step_index: int,
        source_records: Sequence[Mapping[str, Any]],
        plan_map: Mapping[str, str],
        parameter_hashes: Sequence[Mapping[str, Any]],
        contract_records: Sequence[Mapping[str, Any]],
        adapter_records: Sequence[Mapping[str, Any]],
    ) -> tuple[Mapping[str, Any] | None, Mapping[str, Any] | None]:
        """Checkpoint failure must not undo already published successful work."""

        try:
            outputs = self._all_output_records(plan_map)
            checkpoint = self._write_checkpoint(
                run_id=run_id,
                plan_sha256=plan_sha256,
                next_step_index=next_step_index,
                source_records=source_records,
                outputs=outputs,
                plan_map=plan_map,
                parameter_hashes=parameter_hashes,
                contract_records=contract_records,
                adapter_records=adapter_records,
            )
            return checkpoint, None
        except Exception as exc:
            details = {
                "sequence": next_step_index,
                "error_type": type(exc).__name__,
                "resume_available": False,
            }
            try:
                self.store.append_run_event(
                    run_id,
                    "runtime.checkpoint_failed",
                    details,
                    event_id=f"{run_id}:checkpoint-failed:{next_step_index}",
                )
            except Exception:
                pass
            warning = _failure(
                "checkpoint_unavailable",
                "L'étape a réussi et ses sorties sont publiées, mais la reprise est indisponible à ce checkpoint.",
                error_type=type(exc).__name__,
            )
            return None, warning

    def _find_checkpoint(
        self,
        *,
        plan: Mapping[str, Any],
        plan_sha256: str,
        steps: Sequence[_Step],
        source_records: Sequence[Mapping[str, Any]],
        parameter_hashes: Sequence[Mapping[str, Any]],
        contract_records: Sequence[Mapping[str, Any]],
        adapter_records: Sequence[Mapping[str, Any]],
    ) -> Mapping[str, Any] | None:
        manifest = self.store.load_manifest()
        candidates: list[tuple[int, str, Mapping[str, Any], Mapping[str, Any]]] = []
        for checkpoint_id in manifest.get("checkpoint_ids", []):
            checkpoint = self.store.get_checkpoint(checkpoint_id)
            if not checkpoint:
                continue
            state = checkpoint.get("extensions", {}).get("owow.runtime", {})
            if not isinstance(state, Mapping) or state.get("plan_sha256") != plan_sha256:
                continue
            expected_static = {
                "source_artifacts": [dict(item) for item in source_records],
                "step_parameters_sha256": [dict(item) for item in parameter_hashes],
                "contracts": [dict(item) for item in contract_records],
                "adapters": [dict(item) for item in adapter_records],
            }
            if any(state.get(key) != value for key, value in expected_static.items()):
                continue
            next_index = state.get("next_step_index")
            if not isinstance(next_index, int) or isinstance(next_index, bool) or next_index < 1 or next_index > len(steps):
                raise _Blocked("invalid_checkpoint", "Le checkpoint contient un index de reprise invalide.")
            expected_planned = {
                str(_get(output, "artifact_id"))
                for step in steps[:next_index]
                for output in _items(step.data.get("outputs"))
            }
            plan_map = state.get("planned_to_artifact_ids")
            if not isinstance(plan_map, Mapping) or set(plan_map) != expected_planned:
                raise _Blocked("checkpoint_plan_mapping_mismatch", "La correspondance des sorties du checkpoint ne correspond pas au plan.")
            try:
                verified = self.store.verify_runtime_checkpoint(
                    checkpoint_id,
                    expected_runtime_state=state,
                )
            except Exception as exc:
                raise _Blocked("checkpoint_integrity_failed", f"Le checkpoint {checkpoint_id} a échoué à la vérification.") from exc
            candidates.append((next_index, str(checkpoint.get("created_at", "")), verified, state))
        if not candidates:
            return None
        _, _, checkpoint, state = max(candidates, key=lambda item: (item[0], item[1]))
        return {"checkpoint": checkpoint, "runtime_state": state}

    def _load_checkpoint_outputs(self, records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        outputs: list[dict[str, Any]] = []
        for record in records:
            artifact_id = record.get("artifact_id")
            artifact = self.store.get_artifact(str(artifact_id))
            if artifact is None or self.store.verify_artifact(str(artifact_id)) != record.get("sha256"):
                raise _Blocked("checkpoint_output_changed", f"La sortie {artifact_id} du checkpoint a changé.")
            outputs.append(artifact)
        return outputs

    def _restored_steps(
        self,
        steps: Sequence[_Step],
        *,
        source_ids: set[str],
        plan_map: Mapping[str, str],
        parameter_hashes_by_sequence: Mapping[int, str],
        plan_sha256: str,
        approvals: Mapping[int, ApprovalRequest | None],
    ) -> list[ExecutionStepResult]:
        restored: list[ExecutionStepResult] = []
        restored_output_bytes = 0
        for step in steps:
            input_mapping, input_records, _ = self._step_inputs(
                step, source_ids=source_ids | {
                    str(_get(output, "artifact_id"))
                    for candidate in steps
                    for output in _items(candidate.data.get("outputs"))
                },
                all_steps=steps,
                plan_map=plan_map,
            )
            input_ids = _unique(item for values in input_mapping.values() for item in values)
            input_record_by_id = {str(item["artifact_id"]): item for item in input_records}
            hashes = tuple(str(input_record_by_id[artifact_id]["sha256"]) for artifact_id in input_ids)
            parameter_sha256 = parameter_hashes_by_sequence[step.sequence]
            run_id = "owow-run-" + sha256_json(
                {
                    "plan_sha256": plan_sha256,
                    "sequence": step.sequence,
                    "contract_id": step.contract.contract_id,
                    "contract_version": step.contract.version,
                    "plugin_id": step.contract.plugin_id,
                    "plugin_version": step.contract.plugin_version,
                    "input_artifact_ids": list(input_ids),
                    "input_sha256": list(hashes),
                    "parameter_sha256": parameter_sha256,
                }
            )[:48]
            run = self.store.get_run(run_id)
            if run is None:
                raise _Blocked("checkpoint_run_missing", f"Le run achevé de l'étape {step.sequence} est absent.")
            environment = self._runtime_environment(step)
            if run.get("status") == "skipped_cache":
                source_run_id = run.get("cached_from_run_id")
                source_run = self.store.get_run(str(source_run_id)) if isinstance(source_run_id, str) else None
                artifacts = self._verify_cached_source(
                    source_run,
                    step=step,
                    input_ids=input_ids,
                    input_hashes=hashes,
                    parameter_hash=parameter_sha256,
                    environment=environment,
                    cache_key=run.get("cache", {}).get("key_sha256"),
                    require_hit_state=False,
                )
                if (
                    run.get("cache", {}).get("state") != "hit"
                    or run.get("output_artifact_ids") != [str(item["artifact_id"]) for item in artifacts]
                    or not isinstance(source_run_id, str)
                    or source_run_id == run_id
                ):
                    raise _Blocked("checkpoint_cache_identity_mismatch", "Le cache restauré ne correspond plus à la source validée.")
            elif run.get("status") == "succeeded":
                artifacts = self._verify_output_artifacts(
                    run.get("output_artifact_ids", ()), self._actual_output_ids(step, run_id)
                )
            else:
                raise _Blocked("checkpoint_run_missing", f"Le run achevé de l'étape {step.sequence} est absent.")
            restored_output_bytes += self._validate_output_budgets(artifacts, restored_output_bytes)
            approval = approvals.get(step.index)
            approval_state = "not_required"
            approval_digest = None
            if approval is not None:
                approval_state = self._approval_event(run_id, approval.approval_digest) or "required"
                if approval_state != "approved":
                    raise _Blocked(
                        "checkpoint_approval_missing",
                        "Le checkpoint référence une étape dont le digest d'approbation n'est pas approuvé.",
                    )
                approval_digest = approval.approval_digest
            cached_from = run.get("cached_from_run_id") if run.get("status") == "skipped_cache" else None
            restored.append(
                ExecutionStepResult(
                    sequence=step.sequence,
                    contract_id=step.contract.contract_id,
                    status="skipped_cache" if cached_from else "succeeded",
                    run_id=run_id,
                    approval_state=approval_state,
                    approval_digest=approval_digest,
                    output_artifact_ids=tuple(item["artifact_id"] for item in artifacts),
                    outputs=tuple(artifacts),
                    checkpoint_id=(self.store.latest_checkpoint(run_id) or {}).get("checkpoint_id"),
                    resource_estimates=self._resource_estimates(step),
                    cache_state="hit" if cached_from else None,
                    cache_source_run_id=str(cached_from) if cached_from else None,
                    cached_from_run_id=str(cached_from) if cached_from else None,
                    cache_key_sha256=run.get("cache", {}).get("key_sha256") if cached_from else None,
                )
            )
        return restored

    @staticmethod
    def _resource_estimates(step: _Step) -> dict[str, Any]:
        requirements = step.contract.requirements
        profile = step.contract.cost_profile
        memory_estimates = [
            value
            for value in (requirements.minimum_memory_mb, profile.peak_memory_mb)
            if value is not None
        ]
        return {
            "estimated_peak_memory_mb": max(memory_estimates) if memory_estimates else None,
            "declared_minimum_memory_mb": requirements.minimum_memory_mb,
            "declared_estimated_seconds": profile.estimated_seconds,
            "declared_timeout_seconds": step.contract.execution.timeout_seconds,
            "memory_enforcement": "estimate_only",
            "cpu_estimate_status": "not_declared",
            "cpu_enforcement": "not_guaranteed",
            "timeout_enforcement": "not_guaranteed",
        }

    @staticmethod
    def _not_started_steps(steps: Sequence[_Step]) -> tuple[ExecutionStepResult, ...]:
        return tuple(
            ExecutionStepResult(
                sequence=step.sequence,
                contract_id=step.contract.contract_id,
                status="not_started",
                resource_estimates=RuntimeEngine._resource_estimates(step),
            )
            for step in steps
        )

    def _not_started_result(
        self,
        plan: Mapping[str, Any],
        plan_sha256: str,
        blockers: Sequence[Mapping[str, Any]],
    ) -> ExecutionResult:
        steps = []
        for index, step in enumerate(_items(plan.get("steps"))):
            steps.append(
                ExecutionStepResult(
                    sequence=int(_get(step, "sequence", index)),
                    contract_id=str(_get(step, "contract_id", "unknown")),
                    status="not_started",
                    blockers=tuple(dict(item) for item in blockers),
                )
            )
        return ExecutionResult(
            status="blocked",
            plan_sha256=plan_sha256,
            steps=tuple(steps),
            blocked_step=steps[0].sequence if steps else None,
            blockers=tuple(dict(item) for item in blockers),
            limits=self.limits.to_dict(),
        )

    @staticmethod
    def _blocker(exc: _Blocked, sequence: int | None = None) -> dict[str, Any]:
        blocker = _failure(exc.code, str(exc), **exc.details)
        if sequence is not None:
            blocker["sequence"] = sequence
        return blocker

    @staticmethod
    def _cleanup_staged(staged: Sequence[_StagedOutput]) -> None:
        for output in staged:
            try:
                output.path.unlink(missing_ok=True)
            except OSError:
                pass
