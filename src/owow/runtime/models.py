"""Public runtime request/result types; persisted run formats stay in storage."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

from ..adapters.base import ExecutionContext
from ..graph.types import PlanResult, ResourcePolicy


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
        if not isinstance(self.parameters_by_step, Mapping):
            raise ValueError("parameters_by_step doit être un mapping sequence→paramètres.")
        for sequence, parameters in self.parameters_by_step.items():
            if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
                raise ValueError("La clé de parameters_by_step doit être une séquence entière non négative.")
            if not isinstance(parameters, Mapping):
                raise ValueError(f"Les paramètres de l'étape {sequence} doivent former un objet.")
        if not isinstance(self.approvals, Mapping):
            raise ValueError("approvals doit être un mapping digest→décision.")
        for digest, decision in self.approvals.items():
            if not isinstance(digest, str) or not digest:
                raise ValueError("Chaque décision doit être indexée par son digest d'approbation.")
            if not isinstance(decision, bool):
                raise ValueError("Chaque décision d'approbation doit être booléenne.")
        if not isinstance(self.resume, bool):
            raise ValueError("resume doit être booléen.")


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
