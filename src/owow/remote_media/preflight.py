"""Local, read-only preflight for provider-aware media job plans."""

from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, localcontext
from importlib import resources
from typing import Any, Mapping

_MAX_SCHEMA_BYTES = 1 * 1024 * 1024
_ARCHIVE_DIRECTORY_RE = re.compile(r"^workspace/media/([0-9]{2})_([A-Za-z0-9][A-Za-z0-9_-]*)$")
_CHECK_IDS = (
    "json_schema", "identifiers", "references", "deliverables", "stage_checkpoints", "artifact_paths", "local_preparation", "component_downloads", "component_provenance", "dag", "provider", "resources", "transfer_timing", "archive", "timestamps", "costing",
)
_MANIFEST_FIELDS = frozenset({
    "plan_id", "schema_version", "artifact_ids", "stage_id", "relative_paths", "sizes", "sha256",
    "media_types", "formats", "parameters", "prompts", "component_versions", "licenses", "logs",
    "checkpoints", "created_at", "offer_id", "quote_id", "quoted_at", "valid_until", "revalidated_at",
    "copy_verification",
})
_COSTING_BLOCKER_CODES = frozenset({
    "cost_plan_invalid", "rate_missing_or_invalid", "duration_missing_or_invalid",
    "volume_missing_or_invalid", "storage_quantity_invalid", "numeric_overflow",
    "ingress_volume_underreported", "egress_volume_underreported", "phase_exceeds_instance_active",
    "storage_shorter_than_instance_active",
    "storage_gb_hours_mismatch", "compute_cost_mismatch", "storage_cost_mismatch",
    "ingress_cost_mismatch", "egress_cost_mismatch", "subtotal_mismatch", "reserve_invalid",
    "estimated_total_mismatch", "prior_spend_invalid", "hard_cap_missing_or_invalid",
    "hard_cap_exceeded", "review_wait_exceeded", "correction_hours_exceeded",
    "review_total_exceeded", "review_budget_missing_or_invalid",
    "review_compute_budget_exceeded",
    "external_cost_review_required", "external_cost_review_invalid",
    "additional_charge_invalid", "external_charges_cost_mismatch",
    "external_charges_reserve_exceeded",
})
_COST_AMOUNT_KEYS = frozenset({
    "compute_instance", "storage", "ingress", "egress", "subtotal", "reserve", "estimated_total",
    "external_charges", "prior_confirmed_spend",
    "cumulative_estimate", "hard_cap", "human_review_max",
})
_REQUIRED_COST_AMOUNT_KEYS = frozenset({
    "compute_instance", "storage", "ingress", "egress", "external_charges",
    "subtotal", "reserve", "estimated_total",
    "prior_confirmed_spend", "cumulative_estimate", "hard_cap",
})
_DECIMAL_TEXT_RE = re.compile(r"^(?:0|[1-9][0-9]{0,63})(?:\.[0-9]{1,64})?$")
# Keep aligned with costing._MAX_COEFFICIENT_DIGITS and _MAX_ABS_EXPONENT.
_COSTING_MAX_COEFFICIENT_DIGITS = 256
_COSTING_MAX_ABS_EXPONENT = 1_000
PREFLIGHT_BLOCKER_CODES = frozenset({
    "plan_json_unreadable", "preflight_unavailable", "plan_not_object", "max_quote_age_invalid",
    "max_total_usd_invalid", "hard_cap_above_operator_maximum",
    "schema_validator_unavailable", "schema_unavailable", "schema_invalid",
    "schema_external_reference", "schema_validation_failed",
    "duplicate_identifiers", "artifact_reference_invalid", "component_reference_invalid",
    "stage_reference_invalid", "stage_dependency_cycle", "producer_reference_invalid",
    "deliverable_artifact_missing", "deliverable_artifact_not_generated",
    "deliverable_criteria_migration_required", "deliverable_criteria_missing",
    "deliverable_criteria_uncovered", "deliverable_artifact_unmapped",
    "deliverable_criterion_reference_invalid", "deliverable_criterion_id_ambiguous",
    "stage_checkpoint_missing", "checkpoint_path_collision", "artifact_output_path_collision",
    "artifact_dependency_invalid", "provider_reference_invalid", "provider_quote_reference_mismatch",
    "component_download_size_missing", "component_download_volume_underreported",
    "component_provenance_incomplete", "component_source_uri_invalid",
    "transfer_duration_underestimated",
    "model_download_duration_underestimated",
    "transfer_subphase_exceeds_ingress",
    "provider_offer_reference_mismatch", "resource_selection_invalid", "resource_requirement_unmet",
    "storage_allocation_invalid", "provider_quote_not_valid", "quote_timestamp_missing",
    "quote_timestamp_invalid", "quote_timestamp_order_invalid", "quote_timestamp_in_future",
    "quote_expired", "quote_too_old", "archive_invalid", "archive_path_invalid", "plan_status_blocked",
    "local_preparation_incomplete",
    "costing_validator_unavailable", "costing_validation_failed", "cost_plan_invalid",
    "rate_missing_or_invalid", "duration_missing_or_invalid", "volume_missing_or_invalid",
    "storage_quantity_invalid", "storage_gb_hours_mismatch", "ingress_volume_underreported",
    "egress_volume_underreported", "phase_exceeds_instance_active", "storage_shorter_than_instance_active",
    "compute_cost_mismatch", "storage_cost_mismatch", "ingress_cost_mismatch", "egress_cost_mismatch",
    "subtotal_mismatch", "reserve_invalid", "estimated_total_mismatch", "prior_spend_invalid",
    "hard_cap_missing_or_invalid", "hard_cap_exceeded", "review_wait_exceeded",
    "correction_hours_exceeded", "review_total_exceeded", "review_budget_missing_or_invalid",
    "review_compute_budget_exceeded", "numeric_overflow",
    "external_cost_review_required", "external_cost_review_invalid",
    "additional_charge_invalid", "external_charges_cost_mismatch",
    "external_charges_reserve_exceeded",
})


def _report(
    blocker_codes: tuple[str, ...] = (),
    checks_passed: tuple[str, ...] = (),
    recalculated_costs_usd: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    stable_codes = tuple(sorted(set(blocker_codes)))
    return {
        "status": "ready_for_operator_review" if not stable_codes else "blocked",
        "checks_passed": list(checks_passed),
        "blocker_codes": list(stable_codes),
        "recalculated_costs_usd": dict(recalculated_costs_usd or {}),
        "launch_performed": False,
        "provider_quote_fetched": False,
    }


def _schema_blocker(plan: Mapping[str, Any]) -> str | None:
    """Validate against the packaged schema without a resolver for external refs."""

    try:
        import jsonschema
    except ImportError:
        return "schema_validator_unavailable"

    try:
        schema_resource = resources.files("owow").joinpath("schemas", "remote-media-job-plan.schema.json")
        with schema_resource.open("rb") as schema_file:
            raw_schema = schema_file.read(_MAX_SCHEMA_BYTES + 1)
    except Exception:
        return "schema_unavailable"
    if len(raw_schema) > _MAX_SCHEMA_BYTES:
        return "schema_invalid"
    try:
        schema = json.loads(raw_schema.decode("utf-8", errors="strict"))
    except (UnicodeError, json.JSONDecodeError):
        return "schema_invalid"
    if not isinstance(schema, Mapping):
        return "schema_invalid"
    try:
        if not _schema_refs_are_internal(schema):
            return "schema_external_reference"
    except Exception:
        return "schema_invalid"

    try:
        base_validator = jsonschema.Draft202012Validator
        type_checker = base_validator.TYPE_CHECKER.redefine("number", _json_number_type)
        type_checker = type_checker.redefine("integer", _json_integer_type)
        validator_type = jsonschema.validators.extend(base_validator, type_checker=type_checker)
        validator_type.check_schema(schema)
        format_checker = jsonschema.FormatChecker()
        validator = validator_type(schema, format_checker=format_checker)
        if next(iter(validator.iter_errors(plan)), None) is not None:
            return "schema_validation_failed"
    except Exception:
        return "schema_invalid"
    return None


def _local_preparation_ready(plan: Mapping[str, Any]) -> bool:
    """Treat ``ready`` as operator attestation; do not inspect files or the host filesystem."""

    return all(task["status"] == "ready" for task in plan["local_preparation"])


def _schema_refs_are_internal(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key in {"$ref", "$dynamicRef", "$recursiveRef"}:
                if not isinstance(item, str) or not item.startswith("#"):
                    return False
            if not _schema_refs_are_internal(item):
                return False
    elif isinstance(value, list):
        return all(_schema_refs_are_internal(item) for item in value)
    return True


def _json_number_type(_: Any, instance: Any) -> bool:
    if isinstance(instance, bool):
        return False
    if isinstance(instance, Decimal):
        return instance.is_finite()
    if isinstance(instance, int):
        return True
    return isinstance(instance, float) and math.isfinite(instance)


def _json_integer_type(_: Any, instance: Any) -> bool:
    if isinstance(instance, bool):
        return False
    if isinstance(instance, int):
        return True
    if isinstance(instance, float):
        return math.isfinite(instance) and instance.is_integer()
    if not isinstance(instance, Decimal) or not instance.is_finite():
        return False
    if instance.is_zero():
        return True
    try:
        return instance == instance.to_integral_value()
    except (ArithmeticError, ValueError):
        return False


def _identifiers_valid(plan: Mapping[str, Any]) -> bool:
    groups: list[list[str]] = []
    groups.append([item["artifact_id"] for item in plan["artifacts"]])
    groups.append([item["component_id"] for item in plan["components"]])
    groups.append([item["stage_id"] for item in plan["stages"]])
    groups.append([item["task_id"] for item in plan["local_preparation"]])
    groups.append([
        checkpoint["checkpoint_id"]
        for stage in plan["stages"]
        for checkpoint in stage["checkpoints"]
    ])
    groups.append([
        prompt["prompt_id"]
        for stage in plan["stages"]
        for prompt in stage["prompts"]
    ])
    if plan["schema_version"] == "1.3.0":
        groups.append([
            criterion["criterion_id"]
            for criterion in plan["deliverable_acceptance_criteria"]
        ])
    return all(len(group) == len(set(group)) for group in groups)


def _references_valid(plan: Mapping[str, Any]) -> tuple[str, ...]:
    artifacts_by_id = {item["artifact_id"]: item for item in plan["artifacts"]}
    artifact_ids = {item["artifact_id"] for item in plan["artifacts"]}
    component_ids = {item["component_id"] for item in plan["components"]}
    stage_by_id = {item["stage_id"]: item for item in plan["stages"]}
    stage_ids = set(stage_by_id)
    blockers: set[str] = set()

    for stage in plan["stages"]:
        if any(item not in artifact_ids for item in stage["input_artifact_ids"] + stage["output_artifact_ids"]):
            blockers.add("artifact_reference_invalid")
        if any(item not in component_ids for item in stage["component_ids"]):
            blockers.add("component_reference_invalid")
        if any(item not in stage_ids for item in stage["depends_on"]):
            blockers.add("stage_reference_invalid")
        execution = stage["execution"]
        if execution["mode"] == "remote" and not _nonblank_string(execution["provider_id"]):
            blockers.add("provider_reference_invalid")
        if execution["mode"] == "local" and execution["provider_id"] is not None:
            blockers.add("provider_reference_invalid")
        for artifact_id in stage["input_artifact_ids"]:
            artifact = artifacts_by_id.get(artifact_id)
            if artifact is None or artifact["produced_by_stage"] is None:
                continue
            pending = list(stage["depends_on"])
            ancestors: set[str] = set()
            while pending:
                ancestor_id = pending.pop()
                if ancestor_id in ancestors:
                    continue
                ancestors.add(ancestor_id)
                ancestor = stage_by_id.get(ancestor_id)
                if ancestor is not None:
                    pending.extend(ancestor["depends_on"])
            if artifact["produced_by_stage"] not in ancestors:
                blockers.add("artifact_dependency_invalid")
    for task in plan["local_preparation"]:
        if any(item not in artifact_ids for item in task["output_artifact_ids"]):
            blockers.add("artifact_reference_invalid")

    for artifact in plan["artifacts"]:
        producer = artifact["produced_by_stage"]
        if producer is None:
            continue
        stage = stage_by_id.get(producer)
        if stage is None or artifact["artifact_id"] not in stage["output_artifact_ids"]:
            blockers.add("producer_reference_invalid")
    for stage in plan["stages"]:
        for artifact_id in stage["output_artifact_ids"]:
            artifact = artifacts_by_id.get(artifact_id)
            if artifact is None or artifact["produced_by_stage"] != stage["stage_id"]:
                blockers.add("producer_reference_invalid")
    return tuple(sorted(blockers))


def _stage_checkpoints_valid(plan: Mapping[str, Any]) -> bool:
    """Require at least one declared checkpoint per stage.

    Safe local paths for checkpoints that are present remain the responsibility
    of ``_archive_valid``.
    """

    stages = plan["stages"]
    return bool(stages) and all(stage["checkpoints"] for stage in stages)


def _checkpoint_paths_unique(plan: Mapping[str, Any]) -> bool:
    """Reject exact checkpoint aliases with other checkpoints or any artifact.

    Path strings are compared literally. Safe-path and archive containment
    checks remain separate in ``_archive_valid``; directory prefixes are not
    treated as collisions.
    """

    artifact_paths = {
        artifact["local_path"]
        for artifact in plan["artifacts"]
        if artifact["local_path"] is not None
    }
    checkpoints_by_path: dict[str, set[str]] = {}
    for stage in plan["stages"]:
        for checkpoint in stage["checkpoints"]:
            local_path = checkpoint["local_path"]
            if local_path in artifact_paths:
                return False
            checkpoints_by_path.setdefault(local_path, set()).add(
                checkpoint["checkpoint_id"]
            )

    return all(len(checkpoint_ids) < 2 for checkpoint_ids in checkpoints_by_path.values())


def _artifact_output_paths_valid(plan: Mapping[str, Any]) -> bool:
    """Reject exact path aliases when at least one artifact is a stage output.

    Input-only aliases are allowed. Paths are compared as declared strings;
    archive safety and containment remain the responsibility of
    ``_archive_valid``.
    """

    artifacts_by_path: dict[str, list[Mapping[str, Any]]] = {}
    for artifact in plan["artifacts"]:
        local_path = artifact["local_path"]
        if local_path is not None:
            artifacts_by_path.setdefault(local_path, []).append(artifact)

    for artifacts in artifacts_by_path.values():
        artifact_ids = {artifact["artifact_id"] for artifact in artifacts}
        if len(artifact_ids) < 2:
            continue
        if any(artifact["produced_by_stage"] is not None for artifact in artifacts):
            return False
    return True


def _deliverables_blockers(plan: Mapping[str, Any]) -> tuple[tuple[str, ...], bool]:
    """Require at least one uniquely generated deliverable artifact.

    Roles other than the literal ``deliverable`` remain extensible. Archive
    path safety is deliberately checked separately by ``_archive_valid``.
    """

    artifacts = plan["artifacts"]
    deliverables = [artifact for artifact in artifacts if artifact["role"] == "deliverable"]
    blockers: set[str] = set()
    if not deliverables:
        blockers.add("deliverable_artifact_missing")

    artifact_id_counts: dict[str, int] = {}
    for artifact in artifacts:
        artifact_id = artifact["artifact_id"]
        artifact_id_counts[artifact_id] = artifact_id_counts.get(artifact_id, 0) + 1

    stages_by_id: dict[str, list[Mapping[str, Any]]] = {}
    for stage in plan["stages"]:
        stages_by_id.setdefault(stage["stage_id"], []).append(stage)

    generated_deliverable_ids: set[str] = set()
    for artifact in deliverables:
        artifact_id = artifact["artifact_id"]
        producer_id = artifact["produced_by_stage"]
        if (
            artifact_id_counts.get(artifact_id) != 1
            or not _nonblank_string(producer_id)
        ):
            blockers.add("deliverable_artifact_not_generated")
            continue

        producer_matches = stages_by_id.get(producer_id, [])
        if (
            len(producer_matches) != 1
            or artifact_id not in producer_matches[0]["output_artifact_ids"]
        ):
            blockers.add("deliverable_artifact_not_generated")
        else:
            generated_deliverable_ids.add(artifact_id)

    blockers.update(
        _deliverable_criteria_blockers(
            plan, artifacts, deliverables, generated_deliverable_ids
        )
    )

    stable_blockers = tuple(sorted(blockers))
    return stable_blockers, not stable_blockers


def _deliverable_criteria_blockers(
    plan: Mapping[str, Any],
    artifacts: list[Mapping[str, Any]],
    deliverables: list[Mapping[str, Any]],
    generated_deliverable_ids: set[str],
) -> tuple[str, ...]:
    """Require version 1.3 criteria to map both ways to generated deliverables.

    Versions 1.1 and 1.2 remain schema-readable for migration, but cannot pass
    preflight because their free-text criteria have no stable artifact links.
    """

    if plan["schema_version"] != "1.3.0":
        return ("deliverable_criteria_migration_required",)

    criteria = plan["deliverable_acceptance_criteria"]
    blockers: set[str] = set()
    if not criteria:
        blockers.add("deliverable_criteria_missing")

    criterion_counts: dict[str, int] = {}
    for criterion in criteria:
        criterion_id = criterion["criterion_id"]
        criterion_counts[criterion_id] = criterion_counts.get(criterion_id, 0) + 1

    ambiguous_ids = {
        criterion_id
        for criterion_id, count in criterion_counts.items()
        if count > 1
    }
    if ambiguous_ids:
        blockers.add("deliverable_criterion_id_ambiguous")

    covered_by: dict[str, set[str]] = {
        criterion_id: set()
        for criterion_id, count in criterion_counts.items()
        if count == 1
    }
    for artifact in artifacts:
        criterion_ids = artifact.get("satisfies_criterion_ids", [])
        if artifact["role"] != "deliverable":
            if criterion_ids:
                blockers.add("deliverable_criterion_reference_invalid")
            continue

        if not criterion_ids:
            blockers.add("deliverable_artifact_unmapped")
            continue

        artifact_id = artifact["artifact_id"]
        for criterion_id in criterion_ids:
            criterion_count = criterion_counts.get(criterion_id, 0)
            if criterion_count == 0:
                blockers.add("deliverable_criterion_reference_invalid")
            elif criterion_count > 1:
                blockers.add("deliverable_criterion_id_ambiguous")
            elif artifact_id in generated_deliverable_ids:
                covered_by[criterion_id].add(artifact_id)

    for artifact_ids in covered_by.values():
        if not artifact_ids:
            blockers.add("deliverable_criteria_uncovered")

    return tuple(sorted(blockers))


def _bounded_nonnegative_byte_count(value: Any) -> int | None:
    """Normalize an exact, bounded JSON integer without converting floats."""

    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        if value < 0:
            return None
        try:
            if len(str(value)) > _COSTING_MAX_COEFFICIENT_DIGITS:
                return None
        except ValueError:
            return None
        return value
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        return None
    try:
        if value != value.to_integral_value():
            return None
        parts = value.as_tuple()
        if len(parts.digits) > _COSTING_MAX_COEFFICIENT_DIGITS:
            return None
        if abs(parts.exponent) > _COSTING_MAX_ABS_EXPONENT:
            return None
        if value != 0 and abs(value.adjusted()) > _COSTING_MAX_ABS_EXPONENT:
            return None
        return int(value)
    except (ArithmeticError, ValueError, OverflowError):
        return None


def _component_download_blockers(plan: Mapping[str, Any]) -> tuple[tuple[str, ...], bool]:
    """Compare remote-referenced, potentially acquired components to planned download bytes."""

    components_by_id = {component["component_id"]: component for component in plan["components"]}
    remote_component_ids = {
        component_id
        for stage in plan["stages"]
        if stage["execution"]["mode"] == "remote"
        for component_id in stage["component_ids"]
    }
    blockers: set[str] = set()
    unresolved_reference = False
    acquisition_possible = False
    required_download_bytes = 0

    # A set makes a component shared by multiple remote stages count once per
    # session, matching the schema's download_once_per_session=true contract.
    for component_id in sorted(remote_component_ids):
        component = components_by_id.get(component_id)
        if component is None:
            # _references_valid reports this separately; do not claim that the
            # component-download inventory was fully checked.
            unresolved_reference = True
            continue
        if component["cache_status"] == "verified":
            # This is only the operator's attestation; no provider or cache
            # lookup is performed here.
            continue

        acquisition_possible = True
        size_bytes = _bounded_nonnegative_byte_count(component["download_size_bytes"])
        if size_bytes is None:
            blockers.add("component_download_size_missing")
            continue
        required_download_bytes += size_bytes

    if acquisition_possible:
        declared_download_bytes = _bounded_nonnegative_byte_count(
            plan["cost_plan"]["volumes"]["model_download_bytes"]
        )
        if declared_download_bytes is None or declared_download_bytes < required_download_bytes:
            blockers.add("component_download_volume_underreported")

    stable_blockers = tuple(sorted(blockers))
    return stable_blockers, not unresolved_reference and not stable_blockers


def _component_provenance_blockers(plan: Mapping[str, Any]) -> tuple[tuple[str, ...], bool]:
    """Require declarative provenance only for unique remote-referenced components."""

    remote_component_ids = {
        component_id
        for stage in plan["stages"]
        if stage["execution"]["mode"] == "remote"
        for component_id in stage["component_ids"]
    }
    components_by_id: dict[str, list[Mapping[str, Any]]] = {}
    for component in plan["components"]:
        components_by_id.setdefault(component["component_id"], []).append(component)

    blockers: set[str] = set()
    unresolved_reference = False
    uri_checker: Any | None = None
    required_fields = ("name", "version", "license", "source_uri", "sha256")
    for component_id in sorted(remote_component_ids):
        matches = components_by_id.get(component_id, [])
        if len(matches) != 1:
            # Missing/ambiguous references are reported by reference/identifier
            # validation. Do not claim provenance was checked for an unclear ID.
            unresolved_reference = True
            continue
        component = matches[0]
        missing_fields = {
            field
            for field in required_fields
            if not isinstance(component.get(field), str) or not component[field].strip()
        }
        if missing_fields:
            blockers.add("component_provenance_incomplete")
        source_uri = component.get("source_uri")
        if "source_uri" in missing_fields:
            # Blank/absent provenance remains the actionable J68 blocker. It
            # must not be reclassified as a malformed URI.
            continue

        if uri_checker is None:
            try:
                import jsonschema

                candidate_checker = jsonschema.FormatChecker()
                # FormatChecker silently omits formats whose optional
                # validator dependency is unavailable. Fail closed only when
                # a nonblank URI on a remote-referenced component needs it.
                if "uri" not in candidate_checker.checkers:
                    blockers.add("schema_validator_unavailable")
                    continue
                uri_checker = candidate_checker
            except Exception:
                blockers.add("schema_validator_unavailable")
                continue
        try:
            uri_checker.check(source_uri, "uri")
        except Exception as exc:
            try:
                import jsonschema
            except ImportError:
                blockers.add("schema_validator_unavailable")
                continue
            if isinstance(exc, jsonschema.exceptions.FormatError):
                blockers.add("component_source_uri_invalid")
            else:
                # The checker was registered, but an unexpected checker
                # failure cannot be treated as successful validation.
                blockers.add("schema_validator_unavailable")

    stable_blockers = tuple(sorted(blockers))
    return stable_blockers, not unresolved_reference and not stable_blockers


def _dag_is_acyclic(plan: Mapping[str, Any]) -> bool:
    graph = {stage["stage_id"]: tuple(stage["depends_on"]) for stage in plan["stages"]}
    incoming = {stage_id: 0 for stage_id in graph}
    dependents: dict[str, list[str]] = {stage_id: [] for stage_id in graph}
    for stage_id, dependencies in graph.items():
        for dependency in dependencies:
            if dependency in graph:
                incoming[stage_id] += 1
                dependents[dependency].append(stage_id)
    ready = [stage_id for stage_id, count in incoming.items() if count == 0]
    visited = 0
    while ready:
        stage_id = ready.pop()
        visited += 1
        for dependent in dependents[stage_id]:
            incoming[dependent] -= 1
            if incoming[dependent] == 0:
                ready.append(dependent)
    return visited == len(graph)


def _is_safe_relative_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        return False
    if value.startswith("/") or ":" in value or any(ord(character) < 0x20 for character in value):
        return False
    return all(part not in {"", ".", ".."} for part in value.split("/"))


def _archive_valid(plan: Mapping[str, Any]) -> bool:
    archive = plan["archive"]
    if archive["local_root_path"] != "workspace/media":
        return False
    if archive["stage_directory_pattern"] != "workspace/media/NN_<stage>":
        return False
    manifest_file = archive["manifest_file"]
    if not isinstance(manifest_file, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", manifest_file):
        return False
    if not _MANIFEST_FIELDS.issubset(set(archive["manifest_fields"])):
        return False

    stage_paths: dict[str, str] = {}
    used_directories: set[str] = set()
    for index, stage in enumerate(plan["stages"], start=1):
        path = stage["archive_directory"]
        match = _ARCHIVE_DIRECTORY_RE.fullmatch(path)
        if match is None or int(match.group(1)) != index or path in used_directories:
            return False
        used_directories.add(path)
        stage_paths[stage["stage_id"]] = path
        for checkpoint in stage["checkpoints"]:
            checkpoint_path = checkpoint["local_path"]
            if not _is_safe_relative_path(checkpoint_path):
                return False
            if checkpoint_path != path and not checkpoint_path.startswith(path + "/"):
                return False

    for artifact in plan["artifacts"]:
        producer = artifact["produced_by_stage"]
        local_path = artifact["local_path"]
        if local_path is not None and not _is_safe_relative_path(local_path):
            return False
        if producer is None:
            continue
        stage_path = stage_paths.get(producer)
        if stage_path is None or not _is_safe_relative_path(local_path):
            return False
        if not local_path.startswith(stage_path + "/"):
            return False
    return True


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _nonblank_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _timestamp_blockers(plan: Mapping[str, Any], max_quote_age_seconds: int) -> tuple[str, ...]:
    offer = plan["provider_offer"]
    status = offer["quote_status"]
    values = {key: offer[key] for key in ("quoted_at", "valid_until", "revalidated_at")}
    present = {key: value is not None for key, value in values.items()}
    parsed = {key: _parse_timestamp(value) for key, value in values.items() if value is not None}
    blockers: set[str] = set()

    if status == "valid" and not all(present.values()):
        blockers.add("quote_timestamp_missing")
    if any(value is not None and parsed.get(key) is None for key, value in values.items()):
        blockers.add("quote_timestamp_invalid")
    if blockers:
        return tuple(sorted(blockers))
    if not parsed:
        return ()

    now = datetime.now(timezone.utc)
    quoted_at = parsed.get("quoted_at")
    valid_until = parsed.get("valid_until")
    revalidated_at = parsed.get("revalidated_at")
    if any(
        timestamp is not None and timestamp > now
        for timestamp in (quoted_at, revalidated_at)
    ):
        blockers.add("quote_timestamp_in_future")
    if quoted_at is not None and revalidated_at is not None and revalidated_at < quoted_at:
        blockers.add("quote_timestamp_order_invalid")
    if valid_until is not None and quoted_at is not None and valid_until <= quoted_at:
        blockers.add("quote_timestamp_order_invalid")
    if valid_until is not None and revalidated_at is not None and valid_until <= revalidated_at:
        blockers.add("quote_timestamp_order_invalid")
    if valid_until is not None and valid_until <= now:
        blockers.add("quote_expired")
    if status == "valid":
        if revalidated_at is None:
            blockers.add("quote_timestamp_missing")
        elif (now - revalidated_at).total_seconds() > max_quote_age_seconds:
            blockers.add("quote_too_old")
    return tuple(sorted(blockers))


def _provider_blockers(plan: Mapping[str, Any]) -> tuple[str, ...]:
    offer = plan["provider_offer"]
    cost_plan = plan["cost_plan"]
    selected_offer_id = plan["resources"]["selected_host"]["offer_id"]
    blockers: set[str] = set()
    if not _nonblank_string(offer["provider_id"]):
        blockers.add("provider_reference_invalid")
    if cost_plan["provider_quote_id"] != offer["quote_id"]:
        blockers.add("provider_quote_reference_mismatch")
    if selected_offer_id is not None and selected_offer_id != offer["offer_id"]:
        blockers.add("provider_offer_reference_mismatch")
    if (
        not _nonblank_string(offer["quote_id"])
        or not _nonblank_string(cost_plan["provider_quote_id"])
        or not _nonblank_string(offer["offer_id"])
        or not _nonblank_string(selected_offer_id)
    ):
        blockers.add("provider_reference_invalid")
    if any(
        stage["execution"]["mode"] == "remote"
        and stage["execution"]["provider_id"] != offer["provider_id"]
        for stage in plan["stages"]
    ):
        blockers.add("provider_reference_invalid")
    if plan["status"] == "blocked":
        blockers.add("plan_status_blocked")
    if offer["quote_status"] != "valid":
        blockers.add("provider_quote_not_valid")
    return tuple(sorted(blockers))


def _finite_number(
    value: Any,
    *,
    minimum: float,
    maximum: float | None = None,
    exclusive_minimum: bool = False,
) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return False
    try:
        if isinstance(value, Decimal):
            if not value.is_finite():
                return False
        elif isinstance(value, float) and not math.isfinite(value):
            return False
        if (value <= minimum if exclusive_minimum else value < minimum):
            return False
        return maximum is None or value <= maximum
    except (OverflowError, TypeError, ValueError):
        return False


def _resource_blockers(plan: Mapping[str, Any]) -> tuple[str, ...]:
    resources = plan["resources"]
    criteria = resources["selection_criteria"]
    host = resources["selected_host"]
    offer_id = plan["provider_offer"]["offer_id"]
    blockers: set[str] = set()

    minimum_gpu_count = criteria.get("min_gpu_count")
    if not _json_integer_type(None, minimum_gpu_count) or minimum_gpu_count < 1:
        blockers.add("resource_selection_invalid")
    elif not _json_integer_type(None, host["gpu_count"]) or host["gpu_count"] < 1:
        blockers.add("resource_selection_invalid")
    elif host["gpu_count"] < minimum_gpu_count:
        blockers.add("resource_requirement_unmet")

    if (
        not _nonblank_string(host["offer_id"])
        or host["offer_id"] != offer_id
        or not _nonblank_string(host["gpu_model"])
        or not _json_integer_type(None, host["gpu_count"]) or host["gpu_count"] < 1
    ):
        blockers.add("resource_selection_invalid")

    gpu_model_allowlist = criteria.get("gpu_model_allowlist")
    if (
        not isinstance(gpu_model_allowlist, list)
        or any(not _nonblank_string(model) for model in gpu_model_allowlist)
        or len(gpu_model_allowlist) != len(set(gpu_model_allowlist))
    ):
        blockers.add("resource_selection_invalid")
    elif gpu_model_allowlist and host["gpu_model"] not in gpu_model_allowlist:
        blockers.add("resource_requirement_unmet")

    requirements = (
        ("min_gpu_vram_gb", "gpu_vram_gb", 0.0, None),
        ("min_ram_gb", "ram_gb", 0.0, None),
        ("min_disk_gb", "disk_gb", 0.0, None),
        ("min_ingress_mbps", "ingress_mbps", 0.0, None),
        ("min_egress_mbps", "egress_mbps", 0.0, None),
        ("min_reliability_score", "reliability_score", 0.0, 1.0),
    )
    for requirement_key, selected_key, minimum, maximum in requirements:
        required_value = criteria.get(requirement_key)
        selected_value = host.get(selected_key)
        if not _finite_number(required_value, minimum=minimum, maximum=maximum):
            blockers.add("resource_selection_invalid")
            continue
        if not _finite_number(
            selected_value,
            minimum=0.0,
            maximum=1.0 if selected_key == "reliability_score" else None,
            exclusive_minimum=selected_key != "reliability_score",
        ):
            blockers.add("resource_selection_invalid")
            continue
        if selected_value < required_value:
            blockers.add("resource_requirement_unmet")

    allocation_gb = plan["cost_plan"]["storage"]["allocation_gb"]
    minimum_disk_gb = criteria["min_disk_gb"]
    selected_disk_gb = host["disk_gb"]
    if not _finite_number(allocation_gb, minimum=0.0, exclusive_minimum=True):
        blockers.add("storage_allocation_invalid")
    elif (
        _finite_number(minimum_disk_gb, minimum=0.0)
        and _finite_number(selected_disk_gb, minimum=0.0, exclusive_minimum=True)
    ):
        if allocation_gb < minimum_disk_gb:
            blockers.add("resource_requirement_unmet")
        if allocation_gb > selected_disk_gb:
            blockers.add("storage_allocation_invalid")

    return tuple(sorted(blockers))


def _bounded_transfer_decimal(value: Any) -> Decimal | None:
    """Normalize exact, bounded JSON numeric operands without using floats."""

    if type(value) is int:
        try:
            if len(str(abs(value))) > _COSTING_MAX_COEFFICIENT_DIGITS:
                return None
            number = Decimal(value)
        except (DecimalException, ValueError):
            return None
    elif isinstance(value, Decimal):
        number = value
    else:
        return None

    if not number.is_finite():
        return None
    parts = number.as_tuple()
    if len(parts.digits) > _COSTING_MAX_COEFFICIENT_DIGITS:
        return None
    if abs(parts.exponent) > _COSTING_MAX_ABS_EXPONENT:
        return None
    if number != 0 and abs(number.adjusted()) > _COSTING_MAX_ABS_EXPONENT:
        return None
    return number


def _transfer_timing_blockers(plan: Mapping[str, Any]) -> tuple[tuple[str, ...], bool]:
    """Check each transfer duration against its directional plan and host rate.

    The comparison is an exact Decimal cross-multiplication of the hour floor:
    hours * Mbps * 10^6 * 3600 >= TB * 10^12 * 8. This avoids rounded division.
    ``model_download`` is separately checked as an ingress sub-phase, but its
    duration and bytes are not added a second time to aggregate ingress or
    instance-active time.
    """

    # Existing checks report reference issues. Keep evaluating numeric
    # directions so a clear under-floor estimate is not hidden by an unrelated
    # artifact/stage reference problem; references still gate the success ID.
    references_ok = not _references_valid(plan)
    provider_reference_blockers = set(_provider_blockers(plan)) & {
        "provider_reference_invalid",
        "provider_quote_reference_mismatch",
        "provider_offer_reference_mismatch",
    }

    cost_plan = plan["cost_plan"]
    durations = cost_plan["durations_hours"]
    volumes = cost_plan["volumes"]
    selected_host = plan["resources"]["selected_host"]
    blockers: set[str] = set()
    model_download_hours = _bounded_transfer_decimal(durations.get("model_download"))
    ingress_phase_hours = _bounded_transfer_decimal(durations.get("ingress_transfer"))
    model_subphase_known = (
        model_download_hours is not None
        and model_download_hours >= 0
        and ingress_phase_hours is not None
        and ingress_phase_hours >= 0
    )
    if model_subphase_known:
        # Null/malformed values are handled by the existing duration blocker;
        # only compare the sub-phase when both bounded values are available.
        if model_download_hours is not None and ingress_phase_hours is not None:
            if model_download_hours > ingress_phase_hours:
                blockers.add("transfer_subphase_exceeds_ingress")

    provider_offer = plan["provider_offer"]
    selected_offer_id = selected_host.get("offer_id")
    offer_id = provider_offer.get("offer_id")
    offer_reference_ok = (
        _nonblank_string(selected_offer_id)
        and _nonblank_string(offer_id)
        and selected_offer_id == offer_id
    )
    if not offer_reference_ok:
        # A speed from a different/unidentified offer cannot bound this plan.
        # _resource_blockers also reports this existing blocker.
        blockers.add("resource_selection_invalid")
        return tuple(sorted(blockers)), False

    # ``model_download_bytes`` and its duration already have independent
    # costing blockers. Only apply this lower bound when all three operands are
    # present, exact, bounded, and valid; missing/malformed values keep their
    # existing classifications. This uses the selected, referenced host's
    # declared ingress rate, not a live performance guarantee.
    model_download_bytes = _bounded_nonnegative_byte_count(
        volumes.get("model_download_bytes")
    )
    model_ingress_mbps = _bounded_transfer_decimal(selected_host.get("ingress_mbps"))
    if (
        model_download_hours is not None
        and model_download_hours >= 0
        and model_download_bytes is not None
        and model_ingress_mbps is not None
        and model_ingress_mbps > 0
    ):
        try:
            with localcontext() as context:
                context.prec = 8_192
                model_available_bits = (
                    model_download_hours
                    * model_ingress_mbps
                    * Decimal(1_000_000)
                    * Decimal(3_600)
                )
                model_required_bits = Decimal(model_download_bytes) * Decimal(8)
                if not model_available_bits.is_finite() or not model_required_bits.is_finite():
                    blockers.add("numeric_overflow")
                elif model_available_bits < model_required_bits:
                    blockers.add("model_download_duration_underestimated")
        except DecimalException:
            blockers.add("numeric_overflow")

    valid_directions = 0
    under_floor = False
    directions = (
        ("ingress_transfer", "ingress_tb", "ingress_mbps"),
        ("egress_transfer", "egress_tb", "egress_mbps"),
    )

    for phase_key, volume_key, speed_key in directions:
        phase_hours = _bounded_transfer_decimal(durations.get(phase_key))
        volume_tb = _bounded_transfer_decimal(volumes.get(volume_key))
        host_mbps = _bounded_transfer_decimal(selected_host.get(speed_key))

        if phase_hours is None or phase_hours < 0:
            blockers.add("duration_missing_or_invalid")
            continue
        if volume_tb is None or volume_tb < 0:
            blockers.add("volume_missing_or_invalid")
            continue
        if host_mbps is None or host_mbps <= 0:
            blockers.add("resource_selection_invalid")
            continue

        valid_directions += 1
        try:
            with localcontext() as context:
                # Inputs are limited to 256 coefficient digits. 8,192 digits
                # also matches the exact arithmetic bound used by costing.py.
                context.prec = 8_192
                available_bits = phase_hours * host_mbps * Decimal(1_000_000) * Decimal(3_600)
                required_bits = volume_tb * Decimal(1_000_000_000_000) * Decimal(8)
                if not available_bits.is_finite() or not required_bits.is_finite():
                    blockers.add("numeric_overflow")
                    valid_directions -= 1
                elif available_bits < required_bits:
                    blockers.add("transfer_duration_underestimated")
                    under_floor = True
        except DecimalException:
            blockers.add("numeric_overflow")
            valid_directions -= 1

    passed = (
        valid_directions == len(directions)
        and not under_floor
        and not blockers
        and references_ok
        and not provider_reference_blockers
    )
    return tuple(sorted(blockers)), passed


def _cost_amount_text(value: Any) -> str | None:
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        return None
    if value.is_zero():
        return "0"
    _, digits, exponent = value.as_tuple()
    if len(digits) > 64 or exponent < -64 or exponent > 64:
        return None
    text = format(value, "f")
    return text if len(text) <= 128 and _DECIMAL_TEXT_RE.fullmatch(text) else None


def _cost_gate_is_valid(plan: Mapping[str, Any]) -> bool:
    gate = plan["cost_plan"]["launch_gate"]
    return gate["launch_allowed"] is True and not gate["blockers"]


def _bounded_positive_override(value: Any) -> bool:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        return False
    _, digits, exponent = value.as_tuple()
    if len(digits) > 96 or not -96 <= exponent <= 96:
        return False
    return -64 <= value.adjusted() <= 64


def _declared_hard_cap_decimal(plan: Mapping[str, Any]) -> Decimal | None:
    try:
        value = plan["cost_plan"]["hard_cap_usd"]
    except (KeyError, TypeError):
        return None
    if type(value) is int:
        # 10**256 has 851 bits. This conservative prefilter bounds the
        # Decimal conversion; the exact coefficient-digit check below still
        # rejects the small portion of this bit-length range with 257 digits.
        if value <= 0 or value.bit_length() > 851:
            return None
        number = Decimal(value)
    elif isinstance(value, Decimal):
        number = value
    else:
        # JSON plans are parsed with Decimal; reject floats rather than
        # comparing a binary approximation to the exact CLI amount.
        return None
    if not number.is_finite() or number <= 0:
        return None
    parts = number.as_tuple()
    if (
        len(parts.digits) > _COSTING_MAX_COEFFICIENT_DIGITS
        or abs(parts.exponent) > _COSTING_MAX_ABS_EXPONENT
        or (number != 0 and abs(number.adjusted()) > _COSTING_MAX_ABS_EXPONENT)
    ):
        return None
    return number


def preflight_plan(
    plan: Any,
    max_quote_age_seconds: int,
    max_total_usd: Decimal | None = None,
) -> dict[str, Any]:
    """Validate shape and local semantics, returning no plan content or raw errors."""

    if not isinstance(plan, Mapping):
        return _report(("plan_not_object",))

    schema_problem = _schema_blocker(plan)
    if schema_problem is not None:
        return _report((schema_problem,))

    operator_budget_blockers: list[str] = []
    if max_total_usd is not None:
        if not _bounded_positive_override(max_total_usd):
            operator_budget_blockers.append("max_total_usd_invalid")
        else:
            declared_hard_cap = _declared_hard_cap_decimal(plan)
            if declared_hard_cap is not None and declared_hard_cap > max_total_usd:
                operator_budget_blockers.append("hard_cap_above_operator_maximum")

    # Validate the local plan shape before reporting an invalid age policy.
    # This lets callers archive a blocked, schema-valid snapshot without
    # treating malformed input as an ordinary freshness decision.
    if type(max_quote_age_seconds) is not int or max_quote_age_seconds <= 0:
        return _report((*operator_budget_blockers, "max_quote_age_invalid"), ("json_schema",))

    checks_passed = ["json_schema"]
    blockers: list[str] = list(operator_budget_blockers)

    if _identifiers_valid(plan):
        checks_passed.append("identifiers")
    else:
        blockers.append("duplicate_identifiers")

    reference_blockers = _references_valid(plan)
    if reference_blockers:
        blockers.extend(reference_blockers)
    else:
        checks_passed.append("references")

    deliverable_blockers, deliverables_valid = _deliverables_blockers(plan)
    if deliverable_blockers:
        blockers.extend(deliverable_blockers)
    elif deliverables_valid:
        checks_passed.append("deliverables")

    stage_checkpoints_present = _stage_checkpoints_valid(plan)
    checkpoint_paths_unique = _checkpoint_paths_unique(plan)
    if not stage_checkpoints_present:
        blockers.append("stage_checkpoint_missing")
    if not checkpoint_paths_unique:
        blockers.append("checkpoint_path_collision")
    if stage_checkpoints_present and checkpoint_paths_unique:
        checks_passed.append("stage_checkpoints")

    if _artifact_output_paths_valid(plan):
        checks_passed.append("artifact_paths")
    else:
        blockers.append("artifact_output_path_collision")

    component_download_blockers, component_downloads_valid = _component_download_blockers(plan)
    if component_download_blockers:
        blockers.extend(component_download_blockers)
    elif component_downloads_valid:
        checks_passed.append("component_downloads")

    component_provenance_blockers, component_provenance_valid = _component_provenance_blockers(plan)
    if component_provenance_blockers:
        blockers.extend(component_provenance_blockers)
    elif component_provenance_valid:
        checks_passed.append("component_provenance")

    if _local_preparation_ready(plan):
        checks_passed.append("local_preparation")
    else:
        blockers.append("local_preparation_incomplete")

    if _dag_is_acyclic(plan):
        checks_passed.append("dag")
    else:
        blockers.append("stage_dependency_cycle")

    provider_blockers = _provider_blockers(plan)
    if provider_blockers:
        blockers.extend(provider_blockers)
    else:
        checks_passed.append("provider")

    resource_blockers = _resource_blockers(plan)
    if resource_blockers:
        blockers.extend(resource_blockers)
    else:
        checks_passed.append("resources")

    transfer_timing_blockers, transfer_timing_valid = _transfer_timing_blockers(plan)
    blockers.extend(transfer_timing_blockers)
    if transfer_timing_valid:
        checks_passed.append("transfer_timing")

    archive_ok = _archive_valid(plan)
    if archive_ok:
        checks_passed.append("archive")
    else:
        blockers.append("archive_invalid")

    timestamp_blockers = _timestamp_blockers(plan, max_quote_age_seconds)
    if timestamp_blockers:
        blockers.extend(timestamp_blockers)
    elif plan["provider_offer"]["quote_status"] == "valid":
        checks_passed.append("timestamps")

    recalculated_costs: dict[str, str] = {}
    try:
        from .costing import CostValidationResult, validate_cost_plan
    except Exception:
        blockers.append("costing_validator_unavailable")
    else:
        try:
            cost_result = validate_cost_plan(plan)
        except Exception:
            blockers.append("costing_validation_failed")
        else:
            if (
                not isinstance(cost_result, CostValidationResult)
                or not isinstance(cost_result.blocker_codes, tuple)
                or any(
                    not isinstance(code, str) or code not in _COSTING_BLOCKER_CODES
                    for code in cost_result.blocker_codes
                )
                or not isinstance(cost_result.amounts_usd, Mapping)
            ):
                blockers.append("costing_validation_failed")
            else:
                blockers.extend(cost_result.blocker_codes)
                bad_amounts = False
                for key, value in cost_result.amounts_usd.items():
                    if key not in _COST_AMOUNT_KEYS:
                        bad_amounts = True
                        continue
                    amount_text = _cost_amount_text(value)
                    if amount_text is None:
                        bad_amounts = True
                    else:
                        recalculated_costs[key] = amount_text
                if not cost_result.blocker_codes and not _REQUIRED_COST_AMOUNT_KEYS.issubset(recalculated_costs):
                    bad_amounts = True
                if bad_amounts:
                    blockers.append("costing_validation_failed")
                gate_valid = _cost_gate_is_valid(plan)
                if not gate_valid:
                    blockers.append("cost_plan_invalid")
                if not cost_result.blocker_codes and not bad_amounts and gate_valid:
                    checks_passed.append("costing")

    return _report(
        tuple(blockers),
        tuple(check for check in _CHECK_IDS if check in checks_passed),
        recalculated_costs,
    )
