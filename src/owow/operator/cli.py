"""Stdlib command-line interface; parsing/importing it performs no project work."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..remote_media.preflight import PREFLIGHT_BLOCKER_CODES as _PREFLIGHT_BLOCKER_CODES
from .service import OperatorService

_SAFE_REPORT_KEYS = frozenset(
    {
        "status", "project_id", "adapter_id", "version", "plugin_id", "plugin_version",
        "contract_id", "contract_version", "operation_id", "direction", "sequence",
        "steps", "plan", "plan_sha256", "plan_written", "source_artifact_ids",
        "selection_priorities",
        "artifact_id", "artifact_ids", "kind", "kind_options", "media_type",
        "media_type_options", "format", "format_options", "port_id", "role",
        "source_contract_id", "required_capabilities", "capabilities", "formats",
        "opaque", "operations", "implementation_available", "loaded", "dependencies",
        "optional",
        "target", "input_matches", "outputs", "output_artifact_ids", "output_index",
        "blockers", "code", "details", "missing_capabilities",
        "missing_packages", "retryable", "outputs_final", "partial_output_artifact_ids",
        "estimated_total_minor_units", "budget_minor_units", "currency",
        "max_external_cost_minor_units", "estimated_seconds", "peak_memory_mb",
        "external_cost_minor_units", "estimated_peak_memory_mb",
        "declared_minimum_memory_mb", "declared_estimated_seconds", "declared_timeout_seconds",
        "memory_enforcement", "cpu_estimate_status", "cpu_enforcement", "timeout_enforcement",
        "requirements", "network", "gpu", "packages", "minimum_memory_mb",
        "cost_profile", "reversibility", "reversible", "inverse_contract_id",
        "loss_profile", "execution", "deterministic", "output_policy",
        "side_effects", "cacheable", "cache", "eligible", "state", "key_sha256",
        "basis", "cache_state", "cache_key_sha256", "cache_source_run_id",
        "cached_from_run_id", "run_id", "transform_run_id", "source_artifact_ids",
        "origin", "content_hash_algorithm", "provenance", "sha256", "size_bytes",
        "owner", "locked", "overwrite_policy", "stale", "artifacts", "plugins",
        "registered_contracts", "dependency_versions", "fingerprint", "fingerprint_sha256",
        "consent_digest", "manifest_sha256", "entrypoint_sha256", "package_source_sha256",
        "package_file_count", "package_source_bytes", "activated_operations", "activation",
        "approval_id", "approval_digest", "approval_reasons", "approval_state",
        "approval_requests", "decision", "completed_steps", "blocked_step", "failed_step",
        "blockers", "outputs_final", "partial_output_artifact_ids", "checkpoint_id",
        "resumable", "limits", "paused_at_sequence", "planned_to_artifact_ids", "resource_estimates",
        "resource_usage", "loss_report", "failure", "output_written",
        "manifest_name", "scaffold_created", "output_written", "plan_sha256", "requested",
        "manifest_file", "output_count", "relative_path", "schema_version",
        "checks_passed", "blocker_codes", "launch_performed", "provider_quote_fetched",
        "recalculated_costs_usd",
        "external_charge_ledger", "charge_id", "category", "coverage",
        "planned_usd", "confirmed_spend_usd", "remaining_usd",
        "plan_id", "stage_id",
        "schema_valid", "inventory_valid", "validation_code", "budget_readiness", "remote_verification",
        "launch_authorized", "schema_version", "byte_totals_basis",
        "ingress_payload_bytes", "ingress_wire_bytes_estimated", "ingress_wire_bytes_observed",
        "egress_payload_bytes", "egress_wire_bytes_estimated", "egress_wire_bytes_observed",
        "calculation_scope", "transfer_estimates", "item_index", "ideal_seconds_ceiling",
        "ideal_seconds_status", "estimated_seconds_with_margin_ceiling",
        "estimated_seconds_with_margin_status", "offer_quote_binding_status",
        "direction_speed_binding_status",
        "inventory_schema_valid", "plan_schema_valid", "plan_id_status",
        "provider_offer_quote_status", "cost_plan_provider_quote_status",
        "provider_id_binding_status", "offer_id_binding_status",
        "selected_host_ingress_speed_binding_status",
        "selected_host_egress_speed_binding_status",
        "quote_quoted_at_binding_status", "quote_revalidated_at_binding_status",
        "quote_valid_until_binding_status",
        "plan_hard_cap_vs_inventory_cap_status",
        "storage_rate_binding_status", "storage_allocation_binding_status",
        "storage_gb_hours_binding_status", "storage_estimated_cost_binding_status",
        "transfer_item_quote_bindings",
        "provider_offer_ingress_rate_binding_status",
        "provider_offer_egress_rate_binding_status", "transfer_item_rate_bindings",
        "provider_offer_compute_rate_binding_status",
        "applicable_rate_binding_status",
        "ingress_volume_status", "egress_volume_status", "reconciliation_scope",
        "ingress_wire_bytes_delta", "ingress_wire_bytes_delta_status",
        "egress_wire_bytes_delta", "egress_wire_bytes_delta_status",
        "recommendation", "reason_codes", "spend_basis", "prior_spend_basis",
        "preflight_binding_basis", "component_amounts_usd", "amounts_usd", "window_seconds",
        "preflight_status",
        "actual_spend_verified", "cap_guarantee", "checkpoint_performed", "destroy_performed",
        "reported_usage", "planned_totals", "remaining_baseline", "overruns", "risk_window",
        "reported_usage_total", "remaining_baseline_total", "reserve_consumed", "reserve_remaining",
        "risk_window_total", "prior_confirmed_spend", "forecast_cumulative", "hard_cap",
        "cache_source_run_id", "cached_from_run_id", "cache_key_sha256", "cache_state",
        "plugin_code_sha256", "adapter_definition_sha256", "adapter_handler_sha256",
        "dependency_fingerprint_sha256", "runtime_version", "plugin_fingerprint_sha256",
        "artifact_sha256", "input_sha256", "parameter_sha256", "input_bytes", "output_bytes",
        "max_input_bytes", "total_input_bytes", "partial_output_artifact_ids", "error_type",
    }
)
_ID_KEYS = frozenset(
    {
        "project_id", "plan_id", "stage_id", "adapter_id", "plugin_id", "contract_id", "operation_id", "artifact_id",
        "source_contract_id", "port_id", "run_id", "transform_run_id", "checkpoint_id", "approval_id",
        "cached_from_run_id", "cache_source_run_id",
    }
)
_DIGEST_KEYS = frozenset(
    {
        "plan_sha256", "sha256", "cache_key_sha256", "key_sha256", "consent_digest",
        "approval_digest", "fingerprint_sha256", "manifest_sha256", "entrypoint_sha256",
        "package_source_sha256", "plugin_code_sha256", "adapter_definition_sha256",
        "adapter_handler_sha256", "dependency_fingerprint_sha256", "artifact_sha256",
        "input_sha256", "parameter_sha256",
    }
)
_ENUM_KEYS = frozenset(
    {
        "status", "direction", "state", "cache_state", "approval_state", "approval_reasons",
        "origin", "owner", "overwrite_policy", "loss_profile", "network", "gpu", "currency",
        "memory_enforcement", "cpu_estimate_status", "cpu_enforcement", "timeout_enforcement",
        "output_policy", "decision", "code", "version", "contract_version", "plugin_version",
        "runtime_version", "basis", "schema_version",
        "recommendation", "spend_basis", "prior_spend_basis", "preflight_binding_basis", "cap_guarantee",
        "preflight_status", "byte_totals_basis",
    }
)
_OPERATOR_REPORT_STATUSES = frozenset(
    {
        "initialized", "ready", "registered", "imported", "consent_required",
        "activated_for_this_process", "blocked", "ready_for_operator_review",
        "archived", "indeterminate", "created", "pause_requested", "approved",
        "denied", "exported", "scaffolded_placeholder", "planned", "running",
        "succeeded", "failed", "cancelled", "stale", "skipped_cache", "validated",
        "awaiting_approval", "paused", "not_started",
    }
)
_PLAN_DIAGNOSTIC_STATUSES = frozenset(
    {"unknown", "unknown/currency_missing", "unknown/currency_mismatch"}
)
_SAFE_REPORT_STATUSES = _OPERATOR_REPORT_STATUSES | _PLAN_DIAGNOSTIC_STATUSES
_SUCCESSFUL_EXECUTION_STATUSES = frozenset({"succeeded", "skipped_cache"})
_ACTION_REQUIRED_EXECUTION_STATUSES = frozenset(
    {"blocked", "awaiting_approval", "paused", "not_started"}
)
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,199}$")
_FORMAT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}(?:/[A-Za-z0-9][A-Za-z0-9._+-]{0,99})?$")
_PACKAGE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,159}$")
_SHA_RE = re.compile(r"^[a-f0-9]{64}$")
_PREFLIGHT_CODE_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_DECIMAL_TEXT_RE = re.compile(r"^(?:0|[1-9][0-9]{0,63})(?:\.[0-9]{1,64})?$")
_MAX_TRANSFER_ESTIMATED_SECONDS = 1_000_000_000
_GUARD_AMOUNT_TEXT_RE = re.compile(r"^(?:0|[1-9][0-9]{0,64})(?:\.[0-9]{1,96})?$")
_USD_AMOUNT_RE = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?$")
_PREFLIGHT_COST_AMOUNT_KEYS = frozenset({
    "compute_instance", "storage", "ingress", "egress", "subtotal", "reserve", "estimated_total",
    "external_charges", "prior_confirmed_spend", "cumulative_estimate", "hard_cap", "human_review_max",
})
_GUARD_COMPONENT_GROUPS = frozenset({
    "reported_usage", "planned_totals", "remaining_baseline", "overruns", "risk_window",
})
_GUARD_COMPONENT_KEYS = frozenset({"compute_instance", "storage", "ingress", "egress", "external_charges"})
_GUARD_AMOUNT_KEYS = frozenset({
    "reported_usage_total", "remaining_baseline_total", "reserve_consumed", "reserve_remaining",
    "risk_window_total", "prior_confirmed_spend", "forecast_cumulative", "hard_cap",
})
_GUARD_REASON_CODES = frozenset({
    "snapshot_invalid", "policy_invalid", "preflight_not_ready", "preflight_report_inconsistent",
    "preflight_amounts_invalid", "preflight_amounts_inconsistent", "numeric_overflow",
    "quote_snapshot_invalid", "preflight_binding_invalid", "quote_binding_mismatch", "quote_not_valid",
    "quote_timestamp_invalid", "quote_timestamp_order_invalid", "quote_stale", "quote_rates_invalid",
    "resource_capacity_invalid", "observation_invalid", "local_observation_not_provider_reported",
    "provider_not_running", "provider_error_present", "observation_from_future", "observation_stale",
    "usage_counter_invalid", "quote_expires_within_risk_window", "reserve_below_window_bound",
    "forecast_at_or_above_hard_cap", "within_budget",
    "external_charge_inventory_invalid", "external_charge_confirmation_invalid",
    "external_charge_confirmation_exceeds_plan",
})
_PREFLIGHT_CHECK_IDS = frozenset({
    "json_schema", "identifiers", "references", "deliverables", "stage_checkpoints", "artifact_paths", "local_preparation", "component_downloads", "component_provenance", "dag", "provider", "resources", "transfer_timing", "archive", "timestamps", "costing",
})
_PREFLIGHT_ERROR_BLOCKER_CODES = frozenset({
    "plan_json_unreadable", "preflight_unavailable", "plan_not_object",
    "max_quote_age_invalid", "max_total_usd_invalid",
    "schema_validator_unavailable", "schema_unavailable", "schema_invalid",
    "schema_external_reference", "schema_validation_failed",
    "costing_validator_unavailable", "costing_validation_failed", "numeric_overflow",
})
_PREFLIGHT_ACTIONABLE_BLOCKER_CODES = frozenset({
    "hard_cap_above_operator_maximum", "duplicate_identifiers", "artifact_reference_invalid",
    "deliverable_artifact_missing", "deliverable_artifact_not_generated",
    "deliverable_criteria_migration_required", "deliverable_criteria_missing",
    "deliverable_criteria_uncovered", "deliverable_artifact_unmapped",
    "deliverable_criterion_reference_invalid", "deliverable_criterion_id_ambiguous",
    "stage_checkpoint_missing", "checkpoint_path_collision", "artifact_output_path_collision",
    "component_reference_invalid", "stage_reference_invalid", "stage_dependency_cycle",
    "producer_reference_invalid", "artifact_dependency_invalid", "provider_reference_invalid",
    "local_preparation_incomplete",
    "component_download_size_missing", "component_download_volume_underreported",
    "component_provenance_incomplete", "component_source_uri_invalid",
    "transfer_duration_underestimated",
    "model_download_duration_underestimated",
    "transfer_subphase_exceeds_ingress",
    "provider_quote_reference_mismatch", "provider_offer_reference_mismatch",
    "resource_selection_invalid", "resource_requirement_unmet", "storage_allocation_invalid",
    "provider_quote_not_valid", "quote_timestamp_missing", "quote_timestamp_invalid",
    "quote_timestamp_order_invalid", "quote_timestamp_in_future", "quote_expired", "quote_too_old",
    "archive_invalid", "archive_path_invalid", "plan_status_blocked", "cost_plan_invalid",
    "rate_missing_or_invalid", "duration_missing_or_invalid", "volume_missing_or_invalid",
    "storage_quantity_invalid", "storage_gb_hours_mismatch", "ingress_volume_underreported",
    "egress_volume_underreported", "phase_exceeds_instance_active",
    "storage_shorter_than_instance_active", "compute_cost_mismatch", "storage_cost_mismatch",
    "ingress_cost_mismatch", "egress_cost_mismatch", "subtotal_mismatch", "reserve_invalid",
    "estimated_total_mismatch", "prior_spend_invalid", "hard_cap_missing_or_invalid",
    "hard_cap_exceeded", "review_wait_exceeded", "correction_hours_exceeded",
    "review_total_exceeded", "review_budget_missing_or_invalid", "review_compute_budget_exceeded",
    "external_cost_review_required", "external_cost_review_invalid", "additional_charge_invalid",
    "external_charges_cost_mismatch", "external_charges_reserve_exceeded",
})


class _SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        del message
        raise ValueError("La ligne de commande est invalide.")


def _safe_report_value(value: Any, key: str | None = None) -> Any:
    """Project reports onto metadata-only allowlists before writing stdout."""

    if isinstance(value, Mapping):
        if key == "component_amounts_usd":
            return {
                str(group): {
                    str(component): amount
                    for component, amount in values.items()
                    if isinstance(component, str)
                    and component in _GUARD_COMPONENT_KEYS
                    and isinstance(amount, str)
                    and len(amount) <= 512
                    and _GUARD_AMOUNT_TEXT_RE.fullmatch(amount)
                }
                for group, values in value.items()
                if isinstance(group, str) and group in _GUARD_COMPONENT_GROUPS and isinstance(values, Mapping)
            }
        if key == "amounts_usd":
            return {
                str(amount_key): (
                    amount
                    if isinstance(amount, str)
                    and len(amount) <= 512
                    and _GUARD_AMOUNT_TEXT_RE.fullmatch(amount)
                    else None
                )
                for amount_key, amount in value.items()
                if isinstance(amount_key, str)
                and amount_key in _GUARD_AMOUNT_KEYS
                and (amount is None or isinstance(amount, str))
            }
        if key == "recalculated_costs_usd":
            return {
                str(amount_key): amount
                for amount_key, amount in value.items()
                if isinstance(amount_key, str)
                and amount_key in _PREFLIGHT_COST_AMOUNT_KEYS
                and isinstance(amount, str)
                and len(amount) <= 128
                and _DECIMAL_TEXT_RE.fullmatch(amount)
            }
        if key == "external_charge_ledger":
            if not isinstance(value, list):
                return []
            safe_rows: list[dict[str, str]] = []
            for row in value:
                if not isinstance(row, Mapping) or set(row) != {
                    "charge_id", "category", "coverage", "planned_usd",
                    "confirmed_spend_usd", "remaining_usd",
                }:
                    continue
                charge_id = row.get("charge_id")
                category = row.get("category")
                coverage = row.get("coverage")
                amounts = [row.get(name) for name in (
                    "planned_usd", "confirmed_spend_usd", "remaining_usd"
                )]
                if (
                    not isinstance(charge_id, str) or not _ID_RE.fullmatch(charge_id)
                    or not isinstance(category, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", category)
                    or coverage not in {"prior_confirmed_spend", "subtotal", "reserve"}
                    or any(
                        not isinstance(amount, str)
                        or len(amount) > 512
                        or not _GUARD_AMOUNT_TEXT_RE.fullmatch(amount)
                        for amount in amounts
                    )
                ):
                    continue
                safe_rows.append({
                    "charge_id": charge_id,
                    "category": category,
                    "coverage": coverage,
                    "planned_usd": amounts[0],
                    "confirmed_spend_usd": amounts[1],
                    "remaining_usd": amounts[2],
                })
            return safe_rows
        if key == "planned_to_artifact_ids":
            return {
                str(plan_id): artifact_id
                for plan_id, artifact_id in value.items()
                if isinstance(plan_id, str)
                and re.fullmatch(r"planned:[A-Za-z0-9._:-]{1,200}", plan_id)
                and _safe_string("artifact_id", artifact_id) is not None
            }
        return {
            str(child_key): _safe_report_value(item, str(child_key))
            for child_key, item in value.items()
            if isinstance(child_key, str) and child_key in _SAFE_REPORT_KEYS
        }
    if isinstance(value, (list, tuple)):
        if key == "transfer_item_quote_bindings":
            allowed_fields = {
                "item_index", "direction", "offer_quote_binding_status",
            }
            safe_bindings: list[dict[str, Any]] = []
            for binding in value:
                if not isinstance(binding, Mapping) or set(binding) != allowed_fields:
                    continue
                item_index = binding.get("item_index")
                direction = binding.get("direction")
                binding_status = binding.get("offer_quote_binding_status")
                if (
                    type(item_index) is not int or not 1 <= item_index <= 4_096
                    or type(direction) is not str or direction not in {"ingress", "egress"}
                    or type(binding_status) is not str
                    or binding_status not in {"matched", "mismatch", "not_evaluated"}
                ):
                    continue
                safe_bindings.append(
                    {
                        "item_index": item_index,
                        "direction": direction,
                        "offer_quote_binding_status": binding_status,
                    }
                )
            return safe_bindings
        if key == "transfer_item_rate_bindings":
            allowed_fields = {
                "item_index", "direction", "applicable_rate_binding_status",
            }
            safe_bindings: list[dict[str, Any]] = []
            for binding in value:
                if not isinstance(binding, Mapping) or set(binding) != allowed_fields:
                    continue
                item_index = binding.get("item_index")
                direction = binding.get("direction")
                binding_status = binding.get("applicable_rate_binding_status")
                if (
                    type(item_index) is not int or not 1 <= item_index <= 4_096
                    or type(direction) is not str or direction not in {"ingress", "egress"}
                    or type(binding_status) is not str
                    or binding_status not in {"matched", "mismatch", "not_evaluated"}
                ):
                    continue
                safe_bindings.append(
                    {
                        "item_index": item_index,
                        "direction": direction,
                        "applicable_rate_binding_status": binding_status,
                    }
                )
            return safe_bindings
        if key == "transfer_estimates":
            base_fields = {
                "item_index", "direction", "ideal_seconds_ceiling", "ideal_seconds_status",
                "estimated_seconds_with_margin_ceiling", "estimated_seconds_with_margin_status",
            }
            binding_fields = {
                "offer_quote_binding_status", "direction_speed_binding_status",
            }
            allowed_field_sets = (base_fields, base_fields | binding_fields)
            safe_rows: list[dict[str, Any]] = []
            for row in value:
                if not isinstance(row, Mapping) or set(row) not in allowed_field_sets:
                    continue
                has_bindings = set(row) == (base_fields | binding_fields)
                item_index = row.get("item_index")
                direction = row.get("direction")
                ideal = row.get("ideal_seconds_ceiling")
                ideal_status = row.get("ideal_seconds_status")
                margined = row.get("estimated_seconds_with_margin_ceiling")
                margined_status = row.get("estimated_seconds_with_margin_status")
                offer_quote_binding_status = row.get("offer_quote_binding_status")
                direction_speed_binding_status = row.get("direction_speed_binding_status")
                if (
                    type(item_index) is not int or not 1 <= item_index <= 4_096
                    or not isinstance(direction, str) or direction not in {"ingress", "egress"}
                    or not isinstance(ideal_status, str)
                    or ideal_status not in {"estimated", "not_evaluated"}
                    or not isinstance(margined_status, str)
                    or margined_status not in {"estimated", "not_evaluated"}
                    or (
                        ideal_status == "estimated"
                        and (type(ideal) is not int or not 0 <= ideal <= _MAX_TRANSFER_ESTIMATED_SECONDS)
                    )
                    or (ideal_status == "not_evaluated" and ideal is not None)
                    or (
                        margined_status == "estimated"
                        and (
                            type(margined) is not int
                            or not 0 <= margined <= _MAX_TRANSFER_ESTIMATED_SECONDS
                        )
                    )
                    or (margined_status == "not_evaluated" and margined is not None)
                    or (
                        has_bindings
                        and (
                            type(offer_quote_binding_status) is not str
                            or offer_quote_binding_status not in {
                                "matched", "mismatch", "not_evaluated",
                            }
                            or type(direction_speed_binding_status) is not str
                            or direction_speed_binding_status not in {
                                "matched", "mismatch", "not_evaluated",
                            }
                        )
                    )
                ):
                    continue
                safe_row = {
                    "item_index": item_index,
                    "direction": direction,
                    "ideal_seconds_ceiling": ideal,
                    "ideal_seconds_status": ideal_status,
                    "estimated_seconds_with_margin_ceiling": margined,
                    "estimated_seconds_with_margin_status": margined_status,
                }
                if has_bindings:
                    safe_row.update(
                        {
                            "offer_quote_binding_status": offer_quote_binding_status,
                            "direction_speed_binding_status": direction_speed_binding_status,
                        }
                    )
                safe_rows.append(safe_row)
            return safe_rows
        result = []
        for item in value:
            safe_item = _safe_report_value(item, key)
            if safe_item is not None:
                result.append(safe_item)
        return result
    if isinstance(value, str):
        return _safe_string(key, value)
    if key in {
        "ingress_payload_bytes", "ingress_wire_bytes_estimated", "ingress_wire_bytes_observed",
        "egress_payload_bytes", "egress_wire_bytes_estimated", "egress_wire_bytes_observed",
    }:
        return value if type(value) is int and 0 <= value <= (1 << 63) - 1 else None
    if key == "item_index":
        return value if type(value) is int and 1 <= value <= 4_096 else None
    if key in {"ideal_seconds_ceiling", "estimated_seconds_with_margin_ceiling"}:
        return value if value is None or (
            type(value) is int and 0 <= value <= _MAX_TRANSFER_ESTIMATED_SECONDS
        ) else None
    if key in {"ingress_wire_bytes_delta", "egress_wire_bytes_delta"}:
        return value if value is None or (type(value) is int and -((1 << 63) - 1) <= value <= (1 << 63) - 1) else None
    if key == "window_seconds":
        return value if type(value) is int and 0 <= value <= 7200 else None
    if key in {
        "actual_spend_verified", "provider_quote_fetched", "launch_performed",
        "checkpoint_performed", "destroy_performed", "launch_authorized",
    }:
        return False if value is False else None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return None


def _safe_string(key: str | None, value: Any) -> str | None:
    if not isinstance(value, str) or key is None:
        return None
    if key == "status":
        return value if value in _SAFE_REPORT_STATUSES else None
    if key == "selection_priorities":
        return value if value in {
            "blockers", "preservation", "external_cost", "duration", "peak_memory", "steps",
        } else None
    if key in _DIGEST_KEYS:
        return value if _SHA_RE.fullmatch(value) else None
    if key == "checks_passed":
        return value if value in _PREFLIGHT_CHECK_IDS and _PREFLIGHT_CODE_RE.fullmatch(value) else None
    if key == "blocker_codes":
        return value if value in _PREFLIGHT_BLOCKER_CODES and _PREFLIGHT_CODE_RE.fullmatch(value) else None
    if key == "recommendation":
        return value if value in {"continue", "checkpoint_and_destroy", "manual_intervention"} else None
    if key == "preflight_status":
        return value if value in {"ready_for_operator_review", "blocked"} else None
    if key == "byte_totals_basis":
        return value if value in {"declared_v1_1", "legacy_unqualified_v1_0"} else None
    if key in {"ideal_seconds_status", "estimated_seconds_with_margin_status"}:
        return value if value in {"estimated", "not_evaluated"} else None
    if key in {"offer_quote_binding_status", "direction_speed_binding_status"}:
        return value if value in {"matched", "mismatch", "not_evaluated"} else None
    if key in {
        "provider_offer_ingress_rate_binding_status",
        "provider_offer_egress_rate_binding_status",
        "provider_offer_compute_rate_binding_status",
        "applicable_rate_binding_status",
    }:
        return value if value in {"matched", "mismatch", "not_evaluated"} else None
    if key in {
        "plan_id_status", "provider_offer_quote_status", "cost_plan_provider_quote_status",
        "provider_id_binding_status", "offer_id_binding_status",
        "selected_host_ingress_speed_binding_status",
        "selected_host_egress_speed_binding_status",
        "quote_quoted_at_binding_status", "quote_revalidated_at_binding_status",
        "quote_valid_until_binding_status",
    }:
        return value if value in {"matched", "mismatch", "not_evaluated"} else None
    if key == "plan_hard_cap_vs_inventory_cap_status":
        return value if value in {"within_cap", "exceeds_cap", "not_evaluated"} else None
    if key in {
        "storage_rate_binding_status", "storage_allocation_binding_status",
        "storage_gb_hours_binding_status", "storage_estimated_cost_binding_status",
    }:
        return value if value in {"matched", "mismatch", "not_evaluated"} else None
    if key in {"ingress_volume_status", "egress_volume_status"}:
        return value if value in {"covered", "not_covered", "not_evaluated"} else None
    if key in {"ingress_wire_bytes_delta_status", "egress_wire_bytes_delta_status"}:
        return value if value in {
            "observed_above_estimate", "matched", "observed_below_estimate", "not_evaluated",
        } else None
    if key == "reconciliation_scope":
        return value if value == "submitted_rows_only" else None
    if key == "calculation_scope":
        return value if value == "submitted_rows_only" else None
    if key in {"budget_readiness", "remote_verification"}:
        return value if value == "not_evaluated" else None
    if key == "validation_code":
        return value if value in {
            "schema_valid", "schema_invalid", "schema_validator_unavailable",
            "input_invalid", "limits_exceeded", "duplicate_identifier",
            "chosen_method_not_candidate", "byte_value_invalid", "aggregate_bytes_overflow",
            "numeric_out_of_bounds", "calculation_report", "duration_out_of_bounds",
        } else None
    if key == "reason_codes":
        return value if value in _GUARD_REASON_CODES and _PREFLIGHT_CODE_RE.fullmatch(value) else None
    if key in _ID_KEYS or key in {
        "artifact_ids", "source_artifact_ids", "sequence", "output_index",
    }:
        return value if _ID_RE.fullmatch(value) else None
    if key in {"format", "media_type", "kind"}:
        return value if _FORMAT_RE.fullmatch(value) else None
    if key in _ENUM_KEYS or key in {
        "version", "contract_version", "plugin_version", "runtime_version", "adapter_version",
        "dependency_fingerprint_sha256",
    }:
        return value if _LABEL_RE.fullmatch(value) else None
    if key in {
        "capabilities", "required_capabilities", "missing_capabilities", "missing_packages",
        "formats", "activated_operations", "approval_reasons", "content_hash_algorithm", "error_type",
    }:
        pattern = _PACKAGE_RE if key == "missing_packages" else _LABEL_RE
        return value if pattern.fullmatch(value) else None
    if key == "manifest_name":
        return value if _PACKAGE_RE.fullmatch(value) else None
    if key in {"manifest_file", "relative_path"}:
        # Export reports name files in one flat, portable directory. Do not
        # echo absolute paths or path components supplied by an operator.
        return value if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,255}", value) else None
    if key in {"format_options", "kind_options", "media_type_options"}:
        return value if _FORMAT_RE.fullmatch(value) else None
    return None


def _safe_error(exc: Exception) -> dict[str, str]:
    messages = {
        "FileExistsError": "Le fichier de destination existe déjà; aucun fichier n'a été remplacé.",
        "ProjectAlreadyInitializedError": "Le projet contient déjà un registre ou un manifeste; aucun fichier n'a été modifié.",
        "ProjectNotInitializedError": "Le projet OWOW n'est pas initialisé; aucun contenu n'a été modifié.",
        "InvalidRecordError": "Le chemin relatif ou les métadonnées sont invalides; aucun contenu n'a été modifié.",
        "ArtifactConflictError": "L'identifiant ou le fichier est déjà associé à un autre artefact; aucun contenu n'a été modifié.",
        "ArtifactIntegrityError": "Le fichier a changé pendant son enregistrement; aucun contenu n'a été modifié.",
        "ArtifactChangedError": "Le fichier a changé pendant son enregistrement; aucun contenu n'a été modifié.",
        "ProtectedArtifactError": "L'identifiant ou le fichier est protégé; aucun contenu n'a été modifié.",
        "FileNotFoundError": "Un fichier ou enregistrement local requis est absent.",
        "PermissionError": "L'accès local requis a été refusé.",
        "ValueError": "Les arguments, manifestes ou enregistrements locaux sont invalides.",
        "RuntimeError": "L'opération est indisponible dans l'état courant.",
    }
    return {
        "status": "error",
        "code": type(exc).__name__ if type(exc).__name__ in messages else "OperatorError",
        "message": messages.get(type(exc).__name__, "La commande a échoué; aucun contenu brut n'est affiché."),
    }


def _preflight_exit_code(report: Any, safe_report: Any) -> int:
    """Classify only the complete allowlisted J53 report; malformed is an error."""

    required_keys = {
        "status", "checks_passed", "blocker_codes", "recalculated_costs_usd",
        "launch_performed", "provider_quote_fetched",
    }
    if not isinstance(report, Mapping) or not isinstance(safe_report, Mapping):
        return 2
    if set(report) != required_keys or set(safe_report) != required_keys:
        return 2

    # A sanitizer omission means the original report contained an unknown or
    # malformed value. Do not let a dropped blocker turn into a green status.
    for key in required_keys:
        try:
            if report[key] != safe_report[key]:
                return 2
        except Exception:
            return 2

    if report["launch_performed"] is not False or report["provider_quote_fetched"] is not False:
        return 2
    checks = report["checks_passed"]
    blockers = report["blocker_codes"]
    costs = report["recalculated_costs_usd"]
    if (
        not isinstance(checks, list)
        or any(not isinstance(item, str) or item not in _PREFLIGHT_CHECK_IDS for item in checks)
        or len(checks) != len(set(checks))
        or not isinstance(blockers, list)
        or any(not isinstance(item, str) or item not in _PREFLIGHT_BLOCKER_CODES for item in blockers)
        or blockers != sorted(set(blockers))
        or not isinstance(costs, Mapping)
    ):
        return 2

    status = report["status"]
    if status == "ready_for_operator_review":
        if blockers or set(checks) != _PREFLIGHT_CHECK_IDS:
            return 2
        return 0
    if status != "blocked" or not blockers:
        return 2
    if any(code in _PREFLIGHT_ERROR_BLOCKER_CODES for code in blockers):
        return 2
    if any(code not in _PREFLIGHT_ACTIONABLE_BLOCKER_CODES for code in blockers):
        return 2
    if "json_schema" not in checks:
        return 2
    return 1


def _execution_exit_code(safe_report: Any) -> int:
    """Keep a non-successful run/resume report visible to shell callers."""
    if not isinstance(safe_report, Mapping):
        return 2
    status = safe_report.get("status")
    if not isinstance(status, str):
        return 2
    if status in _SUCCESSFUL_EXECUTION_STATUSES:
        return 0
    if status in _ACTION_REQUIRED_EXECUTION_STATUSES:
        return 1
    # Runtime failures and unknown statuses must never look successful.
    return 2


def _output_command_label(args: argparse.Namespace) -> str:
    """Return only parser-controlled command names for the text heading."""
    parts = [args.command]
    for attribute in ("artifact_command", "plugin_command", "remote_plan_command"):
        subcommand = getattr(args, attribute, None)
        if subcommand is not None:
            parts.append(subcommand)
    return " ".join(parts)


def _json_object(raw: str, label: str) -> dict[str, Any]:
    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        value: dict[str, Any] = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("duplicate JSON object key")
            value[key] = item
        return value

    def reject_constant(_value: str) -> None:
        raise ValueError("non-standard JSON constant")

    try:
        value = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"{label} doit être un objet JSON valide.") from exc
    if type(value) is not dict:
        raise argparse.ArgumentTypeError(f"{label} doit être un objet JSON.")
    return value


def _parser() -> argparse.ArgumentParser:
    parser = _SafeArgumentParser(prog="owow", description="Contrôle local explicite des projets OWOW.")
    parser.add_argument("--project", required=True, type=Path, help="Dossier local à initialiser ou projet OWOW existant.")
    parser.add_argument(
        "--output-format",
        choices=("json", "text"),
        default="json",
        help="Format du rapport stdout (json par défaut; text pour une lecture humaine).",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Initialiser un nouveau registre local sans écraser d'état existant.")
    init.add_argument("--project-id", help="Identifiant sûr du projet (par défaut, dérivé du dossier).")
    init.add_argument("--title", help="Titre local du projet (par défaut, dérivé du dossier).")
    commands.add_parser("discover", help="Lister artefacts et capacités déclarées sans charger de plugin.")

    artifact = commands.add_parser("artifact", help="Gérer les artefacts enregistrés localement.")
    artifact_commands = artifact.add_subparsers(dest="artifact_command", required=True)
    artifact_add = artifact_commands.add_parser(
        "add", help="Enregistrer un fichier existant du projet sans le modifier."
    )
    artifact_add.add_argument("--path", required=True, help="Chemin relatif d'un fichier déjà présent dans le projet.")
    artifact_add.add_argument("--artifact-id", required=True, help="Identifiant stable de l'artefact.")
    artifact_add.add_argument("--kind", default="opaque_file")
    artifact_add.add_argument("--media-type", default="application/octet-stream")
    artifact_add.add_argument("--format", default="binary")
    artifact_import = artifact_commands.add_parser(
        "import", help="Copier un fichier local externe dans le projet et l'enregistrer comme artefact humain."
    )
    artifact_import.add_argument(
        "--source", required=True, type=Path,
        help="Fichier local à copier; les chemins relatifs partent du cwd.",
    )
    artifact_import.add_argument("--copy-to", required=True, help="Nouveau chemin relatif dans le projet.")
    artifact_import.add_argument("--artifact-id", required=True, help="Identifiant stable de l'artefact.")
    artifact_import.add_argument("--kind", default="opaque_file")
    artifact_import.add_argument("--media-type", default="application/octet-stream")
    artifact_import.add_argument("--format", default="binary")

    preview = commands.add_parser("preview", help="Prévisualiser un plan sans exécution.")
    _add_plan_arguments(preview)
    plan = commands.add_parser("plan", help="Créer un plan JSON sans exécution.")
    _add_plan_arguments(plan)
    plan.add_argument("--output", required=True, type=Path, help="Nouveau fichier JSON; un fichier existant est refusé.")

    plugin = commands.add_parser("plugin", help="Inspecter ou activer explicitement un plugin.")
    plugin_commands = plugin.add_subparsers(dest="plugin_command", required=True)
    inspect = plugin_commands.add_parser("inspect", help="Calculer le fingerprint sans importer l'entrypoint.")
    inspect.add_argument("--manifest", required=True, type=Path)
    activate = plugin_commands.add_parser("activate", help="Activer un plugin après consentement digest-bound.")
    activate.add_argument("--manifest", required=True, type=Path)
    activate.add_argument("--consent-digest", required=True)
    scaffold = plugin_commands.add_parser("scaffold", help="Écrire un squelette incomplet sans le charger.")
    scaffold.add_argument("directory", type=Path)
    scaffold.add_argument("--id", required=True, dest="adapter_id")
    scaffold.add_argument("--version", default="0.1.0")

    consent = commands.add_parser("consent", help="Approuver ou refuser un digest en attente.")
    consent.add_argument("--digest", required=True)
    consent.add_argument("--decision", required=True, choices=("approve", "deny"))

    run = commands.add_parser("run", help="Exécuter un plan prêt après les contrôles requis.")
    _add_run_arguments(run)
    resume = commands.add_parser("resume", help="Reprendre un plan depuis un checkpoint valide.")
    _add_run_arguments(resume)
    pause = commands.add_parser("pause", help="Demander une pause à la prochaine frontière checkpointée.")
    pause.add_argument("--plan-sha256", required=True)

    export = commands.add_parser("export", help="Exporter localement un artefact vérifié sans écrasement.")
    export.add_argument("--artifact-id", required=True)
    export.add_argument("--output", required=True, type=Path)

    export_run = commands.add_parser(
        "export-run", help="Exporter les sorties d'une étape dans un nouveau dossier local."
    )
    export_run.add_argument("--run-id", required=True, help="Identifiant du run affiché par la commande run.")
    export_run.add_argument(
        "--output-dir", required=True, type=Path,
        help="Nouveau dossier de destination pour toutes les sorties de cette étape.",
    )

    remote_plan = commands.add_parser("remote-plan", help="Prévol local d’un plan média distant sans l’exécuter.")
    remote_plan_commands = remote_plan.add_subparsers(dest="remote_plan_command", required=True)
    remote_preflight = remote_plan_commands.add_parser(
        "preflight", help="Valider localement un plan et son devis sans appel réseau ni lancement.",
    )
    remote_preflight.add_argument("--plan", required=True, type=Path, help="Fichier JSON local du plan.")
    remote_preflight.add_argument(
        "--max-quote-age-seconds", required=True, type=_positive_integer,
        help="Âge maximal positif du devis en secondes.",
    )
    remote_preflight.add_argument(
        "--max-total-usd", type=_positive_usd_amount,
        help="Plafond USD maximal accepté pour hard_cap_usd dans le plan.",
    )
    remote_budget_guard = remote_plan_commands.add_parser(
        "budget-guard",
        help="Évaluer un snapshot local de budget; aucune action ni vérification provider n'est effectuée.",
    )
    remote_budget_guard.add_argument("--snapshot", required=True, type=Path, help="Snapshot JSON local borné.")
    remote_budget_guard.add_argument(
        "--report", type=Path,
        help="Écrire le même rapport JSON dans un nouveau fichier local; une destination existante est refusée.",
    )
    remote_guard_snapshot = remote_plan_commands.add_parser(
        "guard-snapshot",
        help="Composer un snapshot local de garde depuis un plan, une observation et une politique JSON.",
    )
    remote_guard_snapshot.add_argument("--plan", required=True, type=Path, help="Plan JSON local borné.")
    remote_guard_snapshot.add_argument(
        "--observation", required=True, type=Path, help="Observation JSON locale bornée.",
    )
    remote_guard_snapshot.add_argument("--policy", required=True, type=Path, help="Politique JSON locale bornée.")
    remote_guard_snapshot.add_argument(
        "--output", required=True, type=Path, help="Nouveau snapshot JSON local; un fichier existant est refusé.",
    )
    remote_guard_snapshot.add_argument(
        "--max-total-usd", type=_positive_usd_amount,
        help="Plafond USD maximal accepté pour hard_cap_usd dans le plan.",
    )
    remote_archive_stage = remote_plan_commands.add_parser(
        "archive-stage",
        help="Importer localement les sorties d'un stage distant selon son plan, sans accès fournisseur.",
    )
    remote_archive_stage.add_argument("--plan", required=True, type=Path, help="Plan JSON local du stage.")
    remote_archive_stage.add_argument("--stage-id", required=True, help="Identifiant du stage déclaré dans le plan.")
    remote_archive_stage.add_argument(
        "--source-dir", required=True, type=Path,
        help="Racine locale des fichiers retournés; les source_path de l'inventaire sont relatifs à ce dossier.",
    )
    remote_archive_stage.add_argument(
        "--inventory", required=True, type=Path, help="Inventaire JSON local strict des artefacts et checkpoints.",
    )
    remote_archive_stage.add_argument(
        "--workspace-root", required=True, type=Path,
        help="Dossier portable contenant workspace/media; la cible vient exclusivement du plan.",
    )
    remote_archive_stage.add_argument(
        "--max-total-bytes", required=True, type=_positive_integer,
        help="Limite positive explicite du total des octets copiés.",
    )
    remote_transfer_inventory = remote_plan_commands.add_parser(
        "validate-transfer-inventory",
        help="Valider la structure locale d’un inventaire, sans ouvrir les chemins déclarés ni vérifier budget ou remote.",
    )
    remote_transfer_inventory.add_argument(
        "--inventory", required=True, type=Path,
        help="Fichier JSON local d’inventaire; validation structurelle seulement.",
    )
    remote_estimate_transfer_times = remote_plan_commands.add_parser(
        "estimate-transfer-times",
        help="Estimer localement les durées déclarées de transfert; aucun accès réseau ni readiness.",
    )
    remote_estimate_transfer_times.add_argument(
        "--inventory", required=True, type=Path,
        help="Fichier JSON local borné d’inventaire de transferts.",
    )
    transfer_estimate_outputs = remote_estimate_transfer_times.add_mutually_exclusive_group()
    transfer_estimate_outputs.add_argument(
        "--report", type=Path,
        help="Écrire le rapport allowlisté dans un nouveau fichier local; une destination existante est refusée.",
    )
    transfer_estimate_outputs.add_argument(
        "--output-inventory", type=Path,
        help="Créer une copie v1.1 de l’inventaire avec les durées calculées; une destination existante est refusée.",
    )
    remote_reconcile_transfer_inventory = remote_plan_commands.add_parser(
        "reconcile-transfer-inventory",
        help="Rapprocher localement les déclarations d’un inventaire et d’un plan, sans ouvrir de chemin d’artefact.",
    )
    remote_reconcile_transfer_inventory.add_argument(
        "--inventory", required=True, type=Path,
        help="Fichier JSON local d’inventaire borné.",
    )
    remote_reconcile_transfer_inventory.add_argument(
        "--plan", required=True, type=Path,
        help="Fichier JSON local de plan borné.",
    )
    return parser


def _positive_integer(raw: str) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("La valeur doit être un entier positif.") from exc
    if value <= 0 or str(value) != raw:
        raise argparse.ArgumentTypeError("La valeur doit être un entier positif.")
    return value


def _positive_usd_amount(raw: str) -> Decimal:
    if not isinstance(raw, str) or len(raw) > 128 or _USD_AMOUNT_RE.fullmatch(raw) is None:
        raise argparse.ArgumentTypeError("Le montant USD doit être un décimal positif borné.")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("Le montant USD doit être un décimal positif borné.") from exc
    if not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError("Le montant USD doit être un décimal positif borné.")
    _, digits, exponent = value.as_tuple()
    if (
        len(digits) > 96
        or not -96 <= exponent <= 96
        or not -64 <= value.adjusted() <= 64
    ):
        raise argparse.ArgumentTypeError("Le montant USD dépasse les bornes autorisées.")
    return value


def _add_plan_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--sources", nargs="+", required=True, metavar="ARTIFACT_ID")
    parser.add_argument("--target-json", required=True, type=lambda raw: _json_object(raw, "target-json"))
    parser.add_argument("--policy-json", type=lambda raw: _json_object(raw, "policy-json"))


def _add_run_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--approval-digest", action="append", default=[])
    parser.add_argument("--activate-manifest", action="append", type=Path, default=[])
    parser.add_argument("--plugin-consent-digest", action="append", default=[])


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    if args.command == "remote-plan" and args.remote_plan_command == "validate-transfer-inventory":
        return OperatorService.validate_remote_transfer_inventory(args.inventory)
    if args.command == "remote-plan" and args.remote_plan_command == "estimate-transfer-times":
        return OperatorService.estimate_remote_transfer_times(
            args.inventory,
            output_inventory_path=args.output_inventory,
        )
    if args.command == "remote-plan" and args.remote_plan_command == "reconcile-transfer-inventory":
        return OperatorService.reconcile_remote_transfer_inventory(args.inventory, args.plan)
    if args.command == "remote-plan" and args.remote_plan_command == "budget-guard":
        return OperatorService.evaluate_remote_budget_guard(args.snapshot)
    if args.command == "remote-plan" and args.remote_plan_command == "guard-snapshot":
        return OperatorService.create_remote_budget_guard_snapshot(
            args.plan, args.observation, args.policy, args.output, args.max_total_usd
        )
    if args.command == "remote-plan" and args.remote_plan_command == "archive-stage":
        return OperatorService.archive_remote_stage(
            args.plan,
            args.stage_id,
            args.source_dir,
            args.inventory,
            args.workspace_root,
            args.project,
            args.max_total_bytes,
        )
    if args.command == "remote-plan" and args.remote_plan_command == "preflight":
        try:
            return OperatorService(args.project).preflight_remote_plan(
                args.plan, args.max_quote_age_seconds, args.max_total_usd
            )
        except Exception:
            return {
                "status": "blocked",
                "checks_passed": [],
                "blocker_codes": ["preflight_unavailable"],
                "recalculated_costs_usd": {},
                "launch_performed": False,
                "provider_quote_fetched": False,
            }
    service = OperatorService(args.project)
    if args.command == "init":
        return service.initialize_project(project_id=args.project_id, title=args.title)
    if args.command == "discover":
        return service.discover()
    if args.command == "artifact":
        if args.artifact_command == "add":
            return service.add_artifact(
                args.path,
                artifact_id=args.artifact_id,
                kind=args.kind,
                media_type=args.media_type,
                format=args.format,
            )
        if args.artifact_command == "import":
            return service.import_artifact(
                args.source,
                args.copy_to,
                artifact_id=args.artifact_id,
                kind=args.kind,
                media_type=args.media_type,
                format=args.format,
            )
    if args.command in {"preview", "plan"}:
        return service.plan(
            args.sources,
            args.target_json,
            resource_policy=args.policy_json,
            output_path=args.output if args.command == "plan" else None,
        )
    if args.command == "plugin":
        if args.plugin_command == "inspect":
            return service.inspect_plugin(args.manifest)
        if args.plugin_command == "activate":
            return service.activate_plugin(args.manifest, args.consent_digest)
        return service.scaffold_plugin(args.directory, args.adapter_id, args.version)
    if args.command == "consent":
        return service.approve(args.digest, args.decision == "approve")
    if args.command in {"run", "resume"}:
        if len(args.activate_manifest) != len(args.plugin_consent_digest):
            raise ValueError("--activate-manifest et --plugin-consent-digest doivent être fournis ensemble.")
        activations = tuple(zip(args.activate_manifest, args.plugin_consent_digest))
        return service.execute(
            args.plan,
            approvals=args.approval_digest,
            plugin_activations=activations,
            resume=args.command == "resume",
        )
    if args.command == "pause":
        return service.request_pause(args.plan_sha256)
    if args.command == "export":
        return service.export_artifact(args.artifact_id, args.output)
    if args.command == "export-run":
        return service.export_run(args.run_id, args.output_dir)
    raise ValueError("Commande non prise en charge.")


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        report = _dispatch(args)
        safe_report = _safe_report_value(report)
        is_remote_preflight = args.command == "remote-plan" and args.remote_plan_command == "preflight"
        is_budget_guard = args.command == "remote-plan" and args.remote_plan_command == "budget-guard"
        is_archive_stage = args.command == "remote-plan" and args.remote_plan_command == "archive-stage"
        is_transfer_inventory = (
            args.command == "remote-plan"
            and args.remote_plan_command == "validate-transfer-inventory"
        )
        is_transfer_reconciliation = (
            args.command == "remote-plan"
            and args.remote_plan_command == "reconcile-transfer-inventory"
        )
        is_transfer_time_estimation = (
            args.command == "remote-plan"
            and args.remote_plan_command == "estimate-transfer-times"
        )
        if (
            is_transfer_inventory
            and isinstance(report, Mapping)
            and isinstance(safe_report, dict)
            and (
                type(report.get("schema_version")) is not str
                or report.get("schema_version") not in {"1.0.0", "1.1.0"}
            )
        ):
            safe_report.pop("schema_version", None)
        if is_budget_guard:
            # Validate the final allowlisted object before either publishing it
            # on stdout or creating the optional no-clobber report file.
            OperatorService.validate_remote_budget_guard_report(safe_report)
        if is_budget_guard and args.report is not None:
            # Keep the optional file artifact independent from stdout format.
            OperatorService.write_local_report_no_clobber(args.report, safe_report)
        if is_transfer_time_estimation and args.report is not None:
            OperatorService.write_local_report_no_clobber(args.report, safe_report)
        if is_transfer_reconciliation and args.output_format == "text":
            def rendered_boolean(key: str) -> str:
                value = safe_report.get(key)
                return "true" if value is True else "false" if value is False else "not_evaluated"

            def rendered_delta_value(key: str) -> str:
                value = safe_report.get(key)
                if value is None:
                    return "null"
                return str(value) if type(value) is int and -((1 << 63) - 1) <= value <= (1 << 63) - 1 else "unknown"

            def rendered_delta_status(key: str) -> str:
                value = safe_report.get(key)
                return value if value in {
                    "observed_above_estimate", "matched", "observed_below_estimate", "not_evaluated",
                } else "not_evaluated"

            lines = [
                "OWOW — rapprochement local de l’inventaire des transferts",
                f"status : {safe_report.get('status')}",
                f"inventory_schema_valid : {rendered_boolean('inventory_schema_valid')}",
                f"plan_schema_valid : {rendered_boolean('plan_schema_valid')}",
                f"plan_id_status : {safe_report.get('plan_id_status', 'not_evaluated')}",
                f"provider_offer_quote_status : {safe_report.get('provider_offer_quote_status', 'not_evaluated')}",
                f"cost_plan_provider_quote_status : {safe_report.get('cost_plan_provider_quote_status', 'not_evaluated')}",
                f"ingress_volume_status : {safe_report.get('ingress_volume_status', 'not_evaluated')}",
                f"egress_volume_status : {safe_report.get('egress_volume_status', 'not_evaluated')}",
                f"ingress_wire_bytes_delta : {rendered_delta_value('ingress_wire_bytes_delta')}",
                f"ingress_wire_bytes_delta_status : {rendered_delta_status('ingress_wire_bytes_delta_status')}",
                f"egress_wire_bytes_delta : {rendered_delta_value('egress_wire_bytes_delta')}",
                f"egress_wire_bytes_delta_status : {rendered_delta_status('egress_wire_bytes_delta_status')}",
                f"reconciliation_scope : {safe_report.get('reconciliation_scope', 'submitted_rows_only')}",
                f"budget_readiness : {safe_report.get('budget_readiness', 'not_evaluated')}",
                f"launch_authorized : {'false' if safe_report.get('launch_authorized') is False else 'not_evaluated'}",
            ]
            if "provider_id_binding_status" in safe_report:
                lines.extend(
                    [
                        "provider_id_binding_status : "
                        f"{safe_report['provider_id_binding_status']}",
                        "offer_id_binding_status : "
                        f"{safe_report['offer_id_binding_status']}",
                    ]
                )
            if "selected_host_ingress_speed_binding_status" in safe_report:
                lines.extend(
                    [
                        "selected_host_ingress_speed_binding_status : "
                        f"{safe_report['selected_host_ingress_speed_binding_status']}",
                        "selected_host_egress_speed_binding_status : "
                        f"{safe_report['selected_host_egress_speed_binding_status']}",
                    ]
                )
            if "quote_quoted_at_binding_status" in safe_report:
                lines.extend(
                    [
                        "quote_quoted_at_binding_status : "
                        f"{safe_report['quote_quoted_at_binding_status']}",
                        "quote_revalidated_at_binding_status : "
                        f"{safe_report['quote_revalidated_at_binding_status']}",
                        "quote_valid_until_binding_status : "
                        f"{safe_report['quote_valid_until_binding_status']}",
                    ]
                )
            if "plan_hard_cap_vs_inventory_cap_status" in safe_report:
                lines.append(
                    "plan_hard_cap_vs_inventory_cap_status : "
                    f"{safe_report['plan_hard_cap_vs_inventory_cap_status']}"
                )
            for key in (
                "storage_rate_binding_status",
                "storage_allocation_binding_status",
                "storage_gb_hours_binding_status",
                "storage_estimated_cost_binding_status",
            ):
                if key in safe_report:
                    lines.append(f"{key} : {safe_report[key]}")
            for binding in safe_report.get("transfer_item_quote_bindings", []):
                lines.extend(
                    [
                        "transfer_item_quote_binding :",
                        f"item_index : {binding['item_index']}",
                        f"direction : {binding['direction']}",
                        f"offer_quote_binding_status : {binding['offer_quote_binding_status']}",
                    ]
                )
            if "provider_offer_ingress_rate_binding_status" in safe_report:
                lines.extend(
                    [
                        "provider_offer_ingress_rate_binding_status : "
                        f"{safe_report['provider_offer_ingress_rate_binding_status']}",
                        "provider_offer_egress_rate_binding_status : "
                        f"{safe_report['provider_offer_egress_rate_binding_status']}",
                        "provider_offer_compute_rate_binding_status : "
                        f"{safe_report['provider_offer_compute_rate_binding_status']}",
                    ]
                )
                for binding in safe_report.get("transfer_item_rate_bindings", []):
                    lines.extend(
                        [
                            "transfer_item_rate_binding :",
                            f"item_index : {binding['item_index']}",
                            f"direction : {binding['direction']}",
                            "applicable_rate_binding_status : "
                            f"{binding['applicable_rate_binding_status']}",
                        ]
                    )
            validation_code = safe_report.get("validation_code")
            if isinstance(validation_code, str):
                lines.append(f"validation_code : {validation_code}")
            stdout_report = "\n".join(lines) + "\n"
        elif is_transfer_inventory and args.output_format == "text":
            schema_valid = safe_report.get("schema_valid")
            inventory_valid = safe_report.get("inventory_valid") is True
            validation_code = safe_report.get("validation_code")
            schema_status = (
                "true" if schema_valid is True
                else "false" if schema_valid is False
                else "not_evaluated"
            )
            lines = [
                "OWOW — validation locale de l’inventaire des transferts",
                f"schema_valid : {schema_status}",
                f"inventory_valid : {'true' if inventory_valid else 'false'}",
                "budget_readiness : not_evaluated",
                "remote_verification : not_evaluated",
                "launch_authorized : false",
            ]
            schema_version = safe_report.get("schema_version")
            if isinstance(schema_version, str):
                lines.insert(1, f"schema_version : {schema_version}")
            byte_totals_basis = safe_report.get("byte_totals_basis")
            if isinstance(byte_totals_basis, str):
                lines.append(f"byte_totals_basis : {byte_totals_basis}")
                for field in (
                    "ingress_payload_bytes", "ingress_wire_bytes_estimated", "ingress_wire_bytes_observed",
                    "egress_payload_bytes", "egress_wire_bytes_estimated", "egress_wire_bytes_observed",
                ):
                    amount = safe_report.get(field)
                    rendered = str(amount) if type(amount) is int else "unknown"
                    lines.append(f"{field} : {rendered}")
                lines.append("Totals are declared planning values, not measured traffic or an invoice.")
            if isinstance(validation_code, str):
                lines.append(f"validation_code : {validation_code}")
            stdout_report = "\n".join(lines) + "\n"
        elif is_transfer_time_estimation and args.output_format == "text":
            lines = [
                "OWOW — estimation locale des durées de transfert",
                f"status : {safe_report.get('status')}",
                f"calculation_scope : {safe_report.get('calculation_scope', 'not_evaluated')}",
                f"budget_readiness : {safe_report.get('budget_readiness', 'not_evaluated')}",
                "launch_authorized : false",
            ]
            schema_version = safe_report.get("schema_version")
            if isinstance(schema_version, str):
                lines.insert(1, f"schema_version : {schema_version}")

            def rendered_transfer_seconds(value: Any) -> str:
                if value is None:
                    return "null"
                if type(value) is int and 0 <= value <= _MAX_TRANSFER_ESTIMATED_SECONDS:
                    return str(value)
                return "unknown"

            for row in safe_report.get("transfer_estimates", []):
                lines.extend(
                    [
                        f"item_index : {row['item_index']}",
                        f"direction : {row['direction']}",
                        "ideal_seconds_ceiling : "
                        + rendered_transfer_seconds(row["ideal_seconds_ceiling"]),
                        f"ideal_seconds_status : {row['ideal_seconds_status']}",
                        "estimated_seconds_with_margin_ceiling : "
                        + rendered_transfer_seconds(row["estimated_seconds_with_margin_ceiling"]),
                        f"estimated_seconds_with_margin_status : {row['estimated_seconds_with_margin_status']}",
                    ]
                )
                if "offer_quote_binding_status" in row:
                    lines.extend(
                        [
                            f"offer_quote_binding_status : {row['offer_quote_binding_status']}",
                            f"direction_speed_binding_status : {row['direction_speed_binding_status']}",
                        ]
                    )
            validation_code = safe_report.get("validation_code")
            if isinstance(validation_code, str):
                lines.append(f"validation_code : {validation_code}")
            lines.append(
                "Durées calculées à partir des valeurs déclarées; aucune latence, concurrence ou charge fournisseur n’est modélisée."
            )
            if schema_version == "1.1.0":
                lines.append(
                    "Les bindings attestent uniquement la cohérence interne avec le snapshot local; ce contrôle ne vérifie ni sa fraîcheur, ni l’offre live, ni le débit réel, ni le prix, ni la readiness."
                )
            stdout_report = "\n".join(lines) + "\n"
        elif args.output_format == "text":
            # Import only on explicit request. The formatter receives the
            # already-filtered report, never the service's raw result.
            from ..presentation.operator import format_operator_report

            stdout_report = format_operator_report(
                safe_report,
                command=_output_command_label(args),
            )
            if not isinstance(stdout_report, str):
                raise TypeError("Le formateur texte n'a pas produit de texte.")
            stdout_report += "\n"
        else:
            stdout_report = json.dumps(
                safe_report,
                ensure_ascii=False,
                allow_nan=False,
                sort_keys=True,
                separators=(",", ":"),
            ) + "\n"
        sys.stdout.write(stdout_report)
        if is_budget_guard:
            recommendation = safe_report.get("recommendation") if isinstance(safe_report, Mapping) else None
            if recommendation == "continue":
                return 0
            if recommendation in {"checkpoint_and_destroy", "manual_intervention"}:
                return 1
            return 2
        if is_remote_preflight:
            try:
                return _preflight_exit_code(report, safe_report)
            except Exception:
                return 2
        if is_archive_stage:
            return 0 if safe_report.get("status") == "archived" else 2
        if is_transfer_inventory:
            return 0 if safe_report.get("inventory_valid") is True else 2
        if is_transfer_reconciliation:
            return 0 if safe_report.get("status") == "validated" else 2
        if is_transfer_time_estimation:
            return 0 if safe_report.get("status") == "validated" else 2
        if args.command in {"run", "resume"}:
            return _execution_exit_code(safe_report)
        return 0
    except Exception as exc:
        error = _safe_error(exc)
        sys.stderr.write(json.dumps(error, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n")
        return 2
