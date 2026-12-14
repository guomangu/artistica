"""Public runtime request/result types; persisted run formats stay in storage."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Mapping

from ..adapters.base import ExecutionContext
from ..graph.types import (
    ROUTE_PRIORITY_METRICS,
    PlanResult,
    ResourcePolicy,
)
from .envelope import (
    EnvelopeBudget,
    EnvelopeValidationError,
    MAX_APPROVAL_DECISIONS,
    canonical_json_bytes_bounded,
    is_approval_digest,
    snapshot_json_value,
)


def _snapshot_parameters_by_step(
    value: Any, budget: EnvelopeBudget, *, capture_digests: bool = False
) -> tuple[dict[int, dict[str, Any]], dict[int, str]]:
    if type(value) is not dict:
        raise EnvelopeValidationError("parameters_by_step must be a built-in dict")
    result: dict[int, dict[str, Any]] = {}
    digests: dict[int, str] = {}
    active = {id(value)}
    budget.consume_node(0)
    try:
        for sequence, parameters in value.items():
            budget.consume_node(1)
            if type(sequence) is not int or sequence < 0:
                raise EnvelopeValidationError("parameter sequence key is invalid")
            budget.integer_text(sequence)
            if type(parameters) is not dict:
                raise EnvelopeValidationError("step parameters must be a built-in dict")
            snapshot = snapshot_json_value(
                parameters, budget, depth=2, active=active
            )
            canonical_payload = canonical_json_bytes_bounded(
                snapshot, budget=budget
            )
            result[sequence] = snapshot
            if capture_digests:
                digests[sequence] = hashlib.sha256(canonical_payload).hexdigest()
    finally:
        active.remove(id(value))
    return result, digests


def _snapshot_approval_mapping(
    value: Any, budget: EnvelopeBudget
) -> dict[str, bool]:
    if type(value) is not dict or len(value) > MAX_APPROVAL_DECISIONS:
        raise EnvelopeValidationError("approval mapping is invalid")
    result: dict[str, bool] = {}
    budget.consume_node(0)
    for digest, decision in value.items():
        budget.consume_node(1)
        if not is_approval_digest(digest):
            raise EnvelopeValidationError("approval digest is invalid")
        budget.consume_text(digest)
        budget.consume_node(2)
        if type(decision) is not bool:
            raise EnvelopeValidationError("approval decision is invalid")
        budget.consume_text("true" if decision else "false")
        result[digest] = decision
    canonical_json_bytes_bounded(result, budget=budget)
    return result


def _snapshot_resource_policy(
    value: ResourcePolicy | Mapping[str, Any] | None,
    budget: EnvelopeBudget,
) -> ResourcePolicy | None:
    if value is None:
        return None
    if type(value) is ResourcePolicy:
        priorities = value.route_priorities
        if (
            type(priorities) is not tuple
            or not 1 <= len(priorities) <= len(ROUTE_PRIORITY_METRICS)
            or any(type(item) is not str for item in priorities)
        ):
            raise EnvelopeValidationError("resource policy object is invalid")
        raw: Any = value.to_dict()
    elif type(value) is dict:
        if (
            "route_priorities" in value
            and type(value["route_priorities"]) is not list
        ):
            raise EnvelopeValidationError("resource policy priorities are invalid")
        raw = value
    else:
        raise EnvelopeValidationError("resource policy must be built-in JSON data")

    snapshot = snapshot_json_value(raw, budget)
    canonical_json_bytes_bounded(snapshot, budget=budget)
    try:
        return ResourcePolicy.from_dict(snapshot)
    except Exception:
        raise EnvelopeValidationError("resource policy is invalid") from None


@dataclass(frozen=True, slots=True)
class RuntimeLimits:
    """Byte limits for streaming I/O; Python in-process RSS/CPU are estimates only."""

    chunk_size_bytes: int = 64 * 1024
    max_input_bytes_per_artifact: int = 512 * 1024 * 1024
    max_total_input_bytes_per_step: int = 1024 * 1024 * 1024
    max_output_bytes_per_artifact: int = 256 * 1024 * 1024
    max_total_output_bytes_per_step: int = 512 * 1024 * 1024
    max_total_output_bytes_per_plan: int = 512 * 1024 * 1024
    max_output_chunk_bytes: int = 16 * 1024 * 1024
    max_output_streams_per_step: int = 256
    max_output_chunks_per_step: int = 65_536
    require_hard_timeout: bool = False

    def __post_init__(self) -> None:
        for name in (
            "chunk_size_bytes",
            "max_input_bytes_per_artifact",
            "max_total_input_bytes_per_step",
            "max_output_bytes_per_artifact",
            "max_total_output_bytes_per_step",
            "max_total_output_bytes_per_plan",
            "max_output_chunk_bytes",
            "max_output_streams_per_step",
            "max_output_chunks_per_step",
        ):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{name} doit être un entier strictement positif.")
        if not isinstance(self.require_hard_timeout, bool):
            raise ValueError("require_hard_timeout doit être booléen.")

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_size_bytes": self.chunk_size_bytes,
            "max_input_bytes_per_artifact": self.max_input_bytes_per_artifact,
            "max_total_input_bytes_per_step": self.max_total_input_bytes_per_step,
            "max_output_bytes_per_artifact": self.max_output_bytes_per_artifact,
            "max_total_output_bytes_per_step": self.max_total_output_bytes_per_step,
            "max_total_output_bytes_per_plan": self.max_total_output_bytes_per_plan,
            "max_output_chunk_bytes": self.max_output_chunk_bytes,
            "max_output_streams_per_step": self.max_output_streams_per_step,
            "max_output_chunks_per_step": self.max_output_chunks_per_step,
            "require_hard_timeout": self.require_hard_timeout,
            "memory_enforcement": "estimate_only",
            "cpu_estimate_status": "not_declared",
            "cpu_enforcement": "not_guaranteed",
            "timeout_enforcement": "required_but_unavailable" if self.require_hard_timeout else "not_guaranteed",
        }


@dataclass(frozen=True, slots=True)
class ExecutionRequest:
    """An explicit request to execute one previously planned graph."""

    plan: PlanResult | Mapping[str, Any]
    parameters_by_step: Mapping[int, Mapping[str, Any]] = field(default_factory=dict)
    approvals: Mapping[str, bool] = field(default_factory=dict)
    resume: bool = False
    resource_policy: ResourcePolicy | Mapping[str, Any] | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.resume, bool):
            raise ValueError("resume doit être booléen.")
        budget = EnvelopeBudget()
        try:
            parameters, _ = _snapshot_parameters_by_step(
                self.parameters_by_step, budget
            )
            approvals = _snapshot_approval_mapping(self.approvals, budget)
            resource_policy = _snapshot_resource_policy(self.resource_policy, budget)
        except Exception:
            raise ValueError(
                "Les données de la requête dépassent les limites autorisées ou sont invalides."
            ) from None
        object.__setattr__(self, "parameters_by_step", parameters)
        object.__setattr__(self, "approvals", approvals)
        object.__setattr__(self, "resource_policy", resource_policy)


def _snapshot_execution_request(
    request: ExecutionRequest,
) -> tuple[ExecutionRequest, dict[int, str]]:
    """Rebuild caller-owned request fields and capture parameter hashes once."""

    if not isinstance(request.resume, bool):
        raise ValueError("resume doit être booléen.")
    budget = EnvelopeBudget()
    try:
        parameters, parameter_sha256_by_step = _snapshot_parameters_by_step(
            request.parameters_by_step, budget, capture_digests=True
        )
        approvals = _snapshot_approval_mapping(request.approvals, budget)
        resource_policy = _snapshot_resource_policy(request.resource_policy, budget)
    except Exception:
        raise ValueError(
            "Les données de la requête dépassent les limites autorisées ou sont invalides."
        ) from None

    # Bypass __init__/__post_init__: the bounded components above are already
    # detached, and invoking the constructor would canonicalize them a second time.
    snapshot = object.__new__(ExecutionRequest)
    object.__setattr__(snapshot, "plan", request.plan)
    object.__setattr__(snapshot, "parameters_by_step", parameters)
    object.__setattr__(snapshot, "approvals", approvals)
    object.__setattr__(snapshot, "resume", request.resume)
    object.__setattr__(snapshot, "resource_policy", resource_policy)
    return snapshot, parameter_sha256_by_step


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    approval_id: str
    approval_digest: str
    plan_sha256: str
    sequence: int
    contract_id: str
    contract_version: str
    capabilities: tuple[str, ...]
    cost_profile: Mapping[str, Any]
    approval_reasons: tuple[str, ...] = ()
    input_sha256: tuple[str, ...] = ()
    parameter_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "approval_id": self.approval_id,
            "approval_digest": self.approval_digest,
            "plan_sha256": self.plan_sha256,
            "sequence": self.sequence,
            "contract_id": self.contract_id,
            "contract_version": self.contract_version,
            "capabilities": list(self.capabilities),
            "cost_profile": dict(self.cost_profile),
            "approval_reasons": list(self.approval_reasons),
            "input_sha256": list(self.input_sha256),
            "parameter_sha256": self.parameter_sha256,
        }


@dataclass(frozen=True, slots=True)
class ExecutionStepResult:
    sequence: int
    contract_id: str
    status: str
    run_id: str | None = None
    approval_state: str = "not_required"
    approval_digest: str | None = None
    output_artifact_ids: tuple[str, ...] = ()
    outputs: tuple[Mapping[str, Any], ...] = ()
    checkpoint_id: str | None = None
    blockers: tuple[Mapping[str, Any], ...] = ()
    failure: Mapping[str, Any] | None = None
    resource_estimates: Mapping[str, Any] = field(default_factory=dict)
    warnings: tuple[Mapping[str, Any], ...] = ()
    outputs_final: bool = True
    partial_output_artifact_ids: tuple[str, ...] = ()
    cache_state: str | None = None
    cache_source_run_id: str | None = None
    cached_from_run_id: str | None = None
    cache_key_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "sequence": self.sequence,
            "contract_id": self.contract_id,
            "status": self.status,
            "approval_state": self.approval_state,
            "output_artifact_ids": list(self.output_artifact_ids),
            "outputs": [dict(item) for item in self.outputs],
            "blockers": [dict(item) for item in self.blockers],
            "resource_estimates": dict(self.resource_estimates),
            "warnings": [dict(item) for item in self.warnings],
            "outputs_final": self.outputs_final,
            "partial_output_artifact_ids": list(self.partial_output_artifact_ids),
        }
        for name in (
            "run_id", "approval_digest", "checkpoint_id", "failure", "cache_state",
            "cache_source_run_id", "cached_from_run_id", "cache_key_sha256",
        ):
            value = getattr(self, name)
            if value is not None:
                result[name] = dict(value) if name == "failure" else value
        return result


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    status: str
    plan_sha256: str
    steps: tuple[ExecutionStepResult, ...] = ()
    completed_steps: int = 0
    blocked_step: int | None = None
    failed_step: int | None = None
    blockers: tuple[Mapping[str, Any], ...] = ()
    outputs: tuple[Mapping[str, Any], ...] = ()
    planned_to_artifact_ids: Mapping[str, str] = field(default_factory=dict)
    approval_requests: tuple[ApprovalRequest, ...] = ()
    resumable: bool = False
    limits: Mapping[str, Any] = field(default_factory=dict)
    paused_at_sequence: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "plan_sha256": self.plan_sha256,
            "steps": [step.to_dict() for step in self.steps],
            "completed_steps": self.completed_steps,
            "blocked_step": self.blocked_step,
            "failed_step": self.failed_step,
            "blockers": [dict(item) for item in self.blockers],
            "outputs": [dict(item) for item in self.outputs],
            "planned_to_artifact_ids": dict(self.planned_to_artifact_ids),
            "approval_requests": [request.to_dict() for request in self.approval_requests],
            "resumable": self.resumable,
            "limits": dict(self.limits),
            "paused_at_sequence": self.paused_at_sequence,
        }
