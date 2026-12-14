"""Pure, deterministic cost and review-budget checks for remote media plans.

This module performs no persistence, provider access, or I/O. Monetary rates and
amounts are USD. ``allocation_gb`` uses decimal gigabytes (1 GB = 10**9 bytes),
and ``ingress_tb``/``egress_tb`` use decimal terabytes (1 TB = 10**12 bytes),
matching provider rate units. ``gb_hours`` is decimal GB multiplied by hours.
Byte volume fields are byte counts; declared TB values are the quantities used
for transfer cost estimation. ``output_bytes`` must include every output,
intermediate, and checkpoint copied back to the local archive; this pure
checker verifies that the declared ingress/egress TB cover those declared byte
totals, while semantic preflight is responsible for making the declarations
match the plan's actual transfer set. If compression or deduplication changes
the wire volume, the plan must declare the actual transferred-byte totals.

``local_preparation`` is excluded from remote time. ``instance_active`` is the
one complete conservative compute interval, covering provider-billed
Running/Active/Connected time rather than GPU kernel time alone; phase
durations, including review/corrections, are each bounded individually by
``instance_active``. Phases can overlap and must not be summed to infer the
session duration. The checker does not infer phase overlap or session runtime;
the operator supplies a conservative ``instance_active`` estimate. Do not
subtract an assumed-free ``Loading`` period: its billing scope is ambiguous.
In-container model/tool/runtime downloads and job-managed container-component
transfers during the active period are distinct from a provider-managed Docker
base-image pull while Loading. The checker cannot assign that pull to a
billable line; keep the plan blocked or cover the unresolved charge
conservatively until provider-specific billing evidence is available. Storage
duration from instance/storage creation to destruction,
including any Stopped interval, must be at least ``instance_active``.
Declared ingress/egress volumes must cover every transfer in the plan,
including retries, resumptions, intermediates, checkpoints, and overhead.
``human_review_max`` is the compute
sub-cap for ``human_review.total_hours``; it is already included in
``compute_instance`` through ``instance_active`` and must not be added again to
subtotal or reserve.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, DecimalException, localcontext
from types import MappingProxyType
from typing import Any, Callable

__all__ = ["CostValidationResult", "validate_cost_plan"]

_DURATION_KEYS = (
    "local_preparation",
    "remote_setup",
    "model_download",
    "ingress_transfer",
    "gpu_active",
    "remote_non_gpu_processing",
    "review",
    "corrections",
    "egress_transfer",
    "finalization",
    "instance_active",
    "storage_create_to_destroy",
)
_RUNNING_PHASE_KEYS = (
    "remote_setup",
    "model_download",
    "ingress_transfer",
    "gpu_active",
    "remote_non_gpu_processing",
    "review",
    "corrections",
    "egress_transfer",
    "finalization",
)
_VOLUME_KEYS = (
    "model_download_bytes",
    "input_bytes",
    "output_bytes",
    "ingress_tb",
    "egress_tb",
)
_STORAGE_KEYS = ("allocation_gb", "duration_hours_create_to_destroy", "gb_hours")
_BASE_LINE_ITEM_KEYS = ("compute_instance", "storage", "ingress", "egress")
_LINE_ITEM_KEYS = (*_BASE_LINE_ITEM_KEYS, "external_charges")
_LINE_ITEM_BLOCKERS = {
    "compute_instance": "compute_cost_mismatch",
    "storage": "storage_cost_mismatch",
    "ingress": "ingress_cost_mismatch",
    "egress": "egress_cost_mismatch",
    "external_charges": "external_charges_cost_mismatch",
}
_AMOUNT_ORDER = (
    "compute_instance",
    "storage",
    "ingress",
    "egress",
    "external_charges",
    "subtotal",
    "reserve",
    "estimated_total",
    "prior_confirmed_spend",
    "cumulative_estimate",
    "hard_cap",
    "human_review_max",
)

# Bound input size/exponent so exact arithmetic has a predictable resource cost.
# 8,192 digits is sufficient for products and sums of the accepted operands,
# including exponent spans up to 1,000 in either direction.
_MAX_COEFFICIENT_DIGITS = 256
_MAX_ABS_EXPONENT = 1_000
_MAX_ARITHMETIC_PRECISION = 8_192

_BLOCKER_ORDER = (
    "cost_plan_invalid",
    "rate_missing_or_invalid",
    "duration_missing_or_invalid",
    "volume_missing_or_invalid",
    "phase_exceeds_instance_active",
    "storage_shorter_than_instance_active",
    "ingress_volume_underreported",
    "egress_volume_underreported",
    "storage_quantity_invalid",
    "numeric_overflow",
    "storage_gb_hours_mismatch",
    "compute_cost_mismatch",
    "storage_cost_mismatch",
    "ingress_cost_mismatch",
    "egress_cost_mismatch",
    "subtotal_mismatch",
    "reserve_invalid",
    "estimated_total_mismatch",
    "prior_spend_invalid",
    "hard_cap_missing_or_invalid",
    "hard_cap_exceeded",
    "review_wait_exceeded",
    "correction_hours_exceeded",
    "review_total_exceeded",
    "review_budget_missing_or_invalid",
    "review_compute_budget_exceeded",
    "external_cost_review_required",
    "external_cost_review_invalid",
    "additional_charge_invalid",
    "external_charges_cost_mismatch",
    "external_charges_reserve_exceeded",
)

_CHARGE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_CHARGE_CATEGORY_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_CHARGE_COVERAGE = frozenset({"prior_confirmed_spend", "subtotal", "reserve"})


@dataclass(frozen=True)
class CostValidationResult:
    """Immutable blocker IDs and safe Decimal amounts recalculated by the checker."""

    blocker_codes: tuple[str, ...]
    amounts_usd: Mapping[str, Decimal]

    def __post_init__(self) -> None:
        object.__setattr__(self, "blocker_codes", tuple(self.blocker_codes))
        object.__setattr__(
            self,
            "amounts_usd",
            MappingProxyType(dict(self.amounts_usd)),
        )


def _decimal(value: Any) -> Decimal | None:
    """Return a bounded finite Decimal, rejecting booleans and non-numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        number = Decimal(str(value))
    except (DecimalException, TypeError, ValueError):
        return None
    if not number.is_finite():
        return None
    parts = number.as_tuple()
    if len(parts.digits) > _MAX_COEFFICIENT_DIGITS:
        return None
    if abs(parts.exponent) > _MAX_ABS_EXPONENT:
        return None
    if number != 0 and abs(number.adjusted()) > _MAX_ABS_EXPONENT:
        return None
    return number


def _get_number(
    source: Any,
    key: str,
    blocker: str,
    add_blocker: Callable[[str], None],
    *,
    integer: bool = False,
) -> Decimal | None:
    if not isinstance(source, Mapping):
        add_blocker(blocker)
        return None
    number = _decimal(source.get(key))
    if number is None or number < 0 or (integer and number != number.to_integral_value()):
        add_blocker(blocker)
        return None
    return number


def _same(actual: Decimal | None, expected: Decimal | None) -> bool:
    return actual is not None and expected is not None and actual == expected


def _bounded_result(value: Decimal) -> bool:
    if not value.is_finite():
        return False
    parts = value.as_tuple()
    return (
        len(parts.digits) <= _MAX_ARITHMETIC_PRECISION
        and abs(parts.exponent) <= 2 * _MAX_ABS_EXPONENT
        and (value == 0 or abs(value.adjusted()) <= 2 * _MAX_ABS_EXPONENT)
    )


def validate_cost_plan(plan: Mapping[str, Any]) -> CostValidationResult:
    """Return stable blocker IDs and recalculated safe USD amounts.

    ``plan`` is the complete plan object, containing ``provider_offer.rates``,
    ``cost_plan``, and ``human_review``. Missing, null, boolean, non-finite,
    excessively large, negative, or otherwise invalid numbers become blocker
    IDs; raw values and exception text are never returned.

    The checker recomputes compute, storage, ingress, egress, itemized fixed
    charges, subtotal, and
    estimated total with exact Decimal arithmetic from each value's string
    representation. It also checks that decimal-TB ingress/egress allowances
    cover the declared byte totals (1 TB = 10**12 bytes). The caller must
    ensure ``output_bytes`` includes all artifacts and checkpoints copied back
    to the local archive; if compression or deduplication is used, declare the
    actual transferred bytes. It requires a positive reserve, but validates
    only positivity and arithmetic, not whether the buffer is sufficient for
    real-world risk; no universal percentage is implied. It also verifies the
    cumulative hard-cap inequality and review/correction bounds.
    ``human_review_max`` is compute rate multiplied by
    ``human_review.total_hours``; it is checked against the review sub-budget,
    but already included in ``compute_instance`` and is never added again to
    subtotal or reserve. Local preparation is outside the remote session. Each
    Running phase is checked individually against ``instance_active``; phase
    durations are not summed because work may overlap. Storage duration from
    creation to destruction, in both declared fields, must cover the full
    ``instance_active`` period.
    """
    blockers: set[str] = set()

    def add_blocker(blocker: str) -> None:
        blockers.add(blocker)

    if not isinstance(plan, Mapping):
        return CostValidationResult(("cost_plan_invalid",), {})

    cost_plan = plan.get("cost_plan")
    if not isinstance(cost_plan, Mapping):
        return CostValidationResult(("cost_plan_invalid",), {})

    amounts: dict[str, Decimal] = {}

    def record_amount(key: str, amount: Decimal | None) -> bool:
        if amount is None:
            return False
        if not _bounded_result(amount):
            add_blocker("numeric_overflow")
            return False
        amounts[key] = amount
        return True

    plan_version = plan.get("schema_version")
    is_external_cost_review_version = plan_version in {"1.2.0", "1.3.0"}
    subtotal_external_charges = Decimal(0)
    reserve_external_charges = Decimal(0)
    prior_external_charges = Decimal(0)
    subtotal_charge_values: list[Decimal] = []
    reserve_charge_values: list[Decimal] = []
    prior_charge_values: list[Decimal] = []
    if is_external_cost_review_version:
        review = cost_plan.get("external_cost_review")
        if not isinstance(review, Mapping) or set(review) != {"reviewed", "unbounded_costs_remain"}:
            add_blocker("external_cost_review_invalid")
        elif type(review.get("reviewed")) is not bool or type(review.get("unbounded_costs_remain")) is not bool:
            add_blocker("external_cost_review_invalid")
        elif review["reviewed"] is not True or review["unbounded_costs_remain"] is not False:
            add_blocker("external_cost_review_required")

        raw_charges = cost_plan.get("additional_charges")
        if not isinstance(raw_charges, list):
            add_blocker("additional_charge_invalid")
        else:
            seen_charge_ids: set[str] = set()
            for row in raw_charges:
                if not isinstance(row, Mapping) or set(row) != {"charge_id", "category", "amount_usd", "coverage"}:
                    add_blocker("additional_charge_invalid")
                    continue
                charge_id = row.get("charge_id")
                category = row.get("category")
                coverage = row.get("coverage")
                amount = _get_number(row, "amount_usd", "additional_charge_invalid", add_blocker)
                if (
                    not isinstance(charge_id, str) or not _CHARGE_ID_RE.fullmatch(charge_id)
                    or not isinstance(category, str) or not _CHARGE_CATEGORY_RE.fullmatch(category)
                    or coverage not in _CHARGE_COVERAGE
                    or amount is None
                    or charge_id in seen_charge_ids
                ):
                    add_blocker("additional_charge_invalid")
                    continue
                seen_charge_ids.add(charge_id)
                if coverage == "subtotal":
                    subtotal_charge_values.append(amount)
                elif coverage == "reserve":
                    reserve_charge_values.append(amount)
                else:
                    prior_charge_values.append(amount)
            try:
                with localcontext() as charge_context:
                    charge_context.prec = _MAX_ARITHMETIC_PRECISION
                    subtotal_external_charges = sum(subtotal_charge_values, Decimal(0))
                    reserve_external_charges = sum(reserve_charge_values, Decimal(0))
                    prior_external_charges = sum(prior_charge_values, Decimal(0))
            except DecimalException:
                add_blocker("numeric_overflow")
    else:
        # Legacy 1.1 plans remain readable, but cannot establish a reviewed
        # inventory of external fixed costs and therefore cannot be ready.
        add_blocker("external_cost_review_required")

    provider_offer = plan.get("provider_offer")
    rates_source = provider_offer.get("rates") if isinstance(provider_offer, Mapping) else None
    rates = {
        "compute_instance_usd_per_hour": _get_number(
            rates_source, "compute_instance_usd_per_hour", "rate_missing_or_invalid", add_blocker
        ),
        "storage_usd_per_gb_hour": _get_number(
            rates_source, "storage_usd_per_gb_hour", "rate_missing_or_invalid", add_blocker
        ),
        "ingress_usd_per_tb": _get_number(
            rates_source, "ingress_usd_per_tb", "rate_missing_or_invalid", add_blocker
        ),
        "egress_usd_per_tb": _get_number(
            rates_source, "egress_usd_per_tb", "rate_missing_or_invalid", add_blocker
        ),
    }

    durations_source = cost_plan.get("durations_hours")
    durations = {
        key: _get_number(
            durations_source, key, "duration_missing_or_invalid", add_blocker
        )
        for key in _DURATION_KEYS
    }
    volumes_source = cost_plan.get("volumes")
    volumes = {
        key: _get_number(
            volumes_source,
            key,
            "volume_missing_or_invalid",
            add_blocker,
            integer=key.endswith("_bytes"),
        )
        for key in _VOLUME_KEYS
    }
    storage_source = cost_plan.get("storage")
    storage = {
        key: _get_number(
            storage_source, key, "storage_quantity_invalid", add_blocker
        )
        for key in _STORAGE_KEYS
    }

    if (
        storage["allocation_gb"] is not None
        and storage["duration_hours_create_to_destroy"] is not None
        and storage["gb_hours"] is not None
    ):
        with localcontext() as context:
            context.prec = _MAX_ARITHMETIC_PRECISION
            try:
                expected_gb_hours = (
                    storage["allocation_gb"]
                    * storage["duration_hours_create_to_destroy"]
                )
                if not _same(storage["gb_hours"], expected_gb_hours):
                    add_blocker("storage_gb_hours_mismatch")
            except DecimalException:
                add_blocker("numeric_overflow")
    if (
        storage["duration_hours_create_to_destroy"] is not None
        and durations["storage_create_to_destroy"] is not None
        and storage["duration_hours_create_to_destroy"]
        != durations["storage_create_to_destroy"]
    ):
        add_blocker("storage_quantity_invalid")

    line_items_source = cost_plan.get("line_items_usd")
    line_items = {
        key: _get_number(
            line_items_source, key, _LINE_ITEM_BLOCKERS[key], add_blocker
        )
        for key in _BASE_LINE_ITEM_KEYS
    }
    declared_external_charges = _get_number(
        line_items_source,
        "external_charges",
        "external_charges_cost_mismatch",
        add_blocker,
    ) if is_external_cost_review_version else Decimal(0)
    line_items["external_charges"] = declared_external_charges
    subtotal = _get_number(
        cost_plan, "subtotal_usd", "subtotal_mismatch", add_blocker
    )
    reserve = _get_number(
        cost_plan, "reserve_usd", "reserve_invalid", add_blocker
    )
    if reserve is not None and reserve <= 0:
        add_blocker("reserve_invalid")
    estimated_total = _get_number(
        cost_plan,
        "estimated_total_usd",
        "estimated_total_mismatch",
        add_blocker,
    )
    prior_spend = _get_number(
        cost_plan,
        "prior_confirmed_spend_usd",
        "prior_spend_invalid",
        add_blocker,
    )
    hard_cap = _decimal(cost_plan.get("hard_cap_usd"))
    if hard_cap is None or hard_cap <= 0:
        add_blocker("hard_cap_missing_or_invalid")
        hard_cap = None

    human_review = plan.get("human_review")
    review_wait = _get_number(
        human_review, "max_wait_hours", "duration_missing_or_invalid", add_blocker
    )
    review_total_limit = _get_number(
        human_review, "total_hours", "duration_missing_or_invalid", add_blocker
    )
    correction_limit = _get_number(
        human_review,
        "correction_hours",
        "duration_missing_or_invalid",
        add_blocker,
    )
    review_budget = _get_number(
        human_review,
        "budget_usd",
        "review_budget_missing_or_invalid",
        add_blocker,
    )
    review_duration = durations["review"]
    correction_duration = durations["corrections"]

    record_amount("reserve", reserve)
    record_amount("prior_confirmed_spend", prior_spend)
    record_amount("hard_cap", hard_cap)
    if is_external_cost_review_version:
        if not record_amount("external_charges", subtotal_external_charges):
            add_blocker("numeric_overflow")
    if not _bounded_result(reserve_external_charges):
        add_blocker("numeric_overflow")
    if prior_spend is not None and prior_spend < prior_external_charges:
        add_blocker("prior_spend_invalid")
    if reserve is not None and reserve_external_charges > reserve:
        add_blocker("external_charges_reserve_exceeded")
    if is_external_cost_review_version and not _same(
        declared_external_charges, subtotal_external_charges
    ):
        add_blocker("external_charges_cost_mismatch")

    try:
        with localcontext() as context:
            context.prec = _MAX_ARITHMETIC_PRECISION

            instance_active = durations["instance_active"]
            if instance_active is not None:
                for phase_key in _RUNNING_PHASE_KEYS:
                    phase_duration = durations[phase_key]
                    if phase_duration is not None and phase_duration > instance_active:
                        add_blocker("phase_exceeds_instance_active")

                storage_duration = durations["storage_create_to_destroy"]
                if storage_duration is not None and storage_duration < instance_active:
                    add_blocker("storage_shorter_than_instance_active")
                storage_quantity_duration = storage[
                    "duration_hours_create_to_destroy"
                ]
                if (
                    storage_quantity_duration is not None
                    and storage_quantity_duration < instance_active
                ):
                    add_blocker("storage_shorter_than_instance_active")

            input_bytes = volumes["input_bytes"]
            model_download_bytes = volumes["model_download_bytes"]
            ingress_tb = volumes["ingress_tb"]
            if (
                input_bytes is not None
                and model_download_bytes is not None
                and ingress_tb is not None
            ):
                required_ingress_bytes = input_bytes + model_download_bytes
                budgeted_ingress_bytes = ingress_tb * Decimal(10**12)
                if budgeted_ingress_bytes < required_ingress_bytes:
                    add_blocker("ingress_volume_underreported")

            output_bytes = volumes["output_bytes"]
            egress_tb = volumes["egress_tb"]
            if output_bytes is not None and egress_tb is not None:
                budgeted_egress_bytes = egress_tb * Decimal(10**12)
                if budgeted_egress_bytes < output_bytes:
                    add_blocker("egress_volume_underreported")

            computed_costs: dict[str, Decimal | None] = {
                key: None for key in _LINE_ITEM_KEYS
            }

            if (
                rates["compute_instance_usd_per_hour"] is not None
                and durations["instance_active"] is not None
            ):
                computed_costs["compute_instance"] = (
                    rates["compute_instance_usd_per_hour"]
                    * durations["instance_active"]
                )
            if computed_costs["compute_instance"] is not None and not _same(
                line_items["compute_instance"], computed_costs["compute_instance"]
            ):
                add_blocker("compute_cost_mismatch")
            record_amount("compute_instance", computed_costs["compute_instance"])

            if (
                rates["storage_usd_per_gb_hour"] is not None
                and storage["gb_hours"] is not None
            ):
                computed_costs["storage"] = (
                    rates["storage_usd_per_gb_hour"] * storage["gb_hours"]
                )
            if computed_costs["storage"] is not None and not _same(
                line_items["storage"], computed_costs["storage"]
            ):
                add_blocker("storage_cost_mismatch")
            record_amount("storage", computed_costs["storage"])

            if rates["ingress_usd_per_tb"] is not None and volumes["ingress_tb"] is not None:
                computed_costs["ingress"] = (
                    rates["ingress_usd_per_tb"] * volumes["ingress_tb"]
                )
            if computed_costs["ingress"] is not None and not _same(
                line_items["ingress"], computed_costs["ingress"]
            ):
                add_blocker("ingress_cost_mismatch")
            record_amount("ingress", computed_costs["ingress"])

            if rates["egress_usd_per_tb"] is not None and volumes["egress_tb"] is not None:
                computed_costs["egress"] = (
                    rates["egress_usd_per_tb"] * volumes["egress_tb"]
                )
            if computed_costs["egress"] is not None and not _same(
                line_items["egress"], computed_costs["egress"]
            ):
                add_blocker("egress_cost_mismatch")
            record_amount("egress", computed_costs["egress"])

            computed_costs["external_charges"] = subtotal_external_charges
            if not _same(line_items["external_charges"], computed_costs["external_charges"]):
                add_blocker("external_charges_cost_mismatch")

            computed_subtotal = None
            if all(computed_costs[key] is not None for key in _LINE_ITEM_KEYS):
                computed_subtotal = sum((computed_costs[key] for key in _LINE_ITEM_KEYS), Decimal(0))
                if not record_amount("subtotal", computed_subtotal):
                    computed_subtotal = None
                elif not _same(subtotal, computed_subtotal):
                    add_blocker("subtotal_mismatch")

            computed_total = None
            if computed_subtotal is not None and reserve is not None:
                computed_total = computed_subtotal + reserve
                if not record_amount("estimated_total", computed_total):
                    computed_total = None
                elif not _same(estimated_total, computed_total):
                    add_blocker("estimated_total_mismatch")

            if computed_total is not None and prior_spend is not None:
                cumulative_estimate = prior_spend + computed_total
                if record_amount("cumulative_estimate", cumulative_estimate):
                    if hard_cap is not None and cumulative_estimate > hard_cap:
                        add_blocker("hard_cap_exceeded")

            review_compute = None
            if (
                rates["compute_instance_usd_per_hour"] is not None
                and review_total_limit is not None
            ):
                review_compute = (
                    rates["compute_instance_usd_per_hour"] * review_total_limit
                )
            if record_amount("human_review_max", review_compute):
                if review_budget is not None and review_compute > review_budget:
                    add_blocker("review_compute_budget_exceeded")

            if review_duration is not None and review_wait is not None:
                if review_duration > review_wait:
                    add_blocker("review_wait_exceeded")
            if correction_duration is not None and correction_limit is not None:
                if correction_duration > correction_limit:
                    add_blocker("correction_hours_exceeded")
            if (
                review_duration is not None
                and correction_duration is not None
                and review_total_limit is not None
                and review_duration + correction_duration > review_total_limit
            ):
                add_blocker("review_total_exceeded")
    except DecimalException:
        add_blocker("numeric_overflow")

    ordered_amounts = {
        key: amounts[key] for key in _AMOUNT_ORDER if key in amounts
    }
    blocker_codes = tuple(code for code in _BLOCKER_ORDER if code in blockers)
    return CostValidationResult(blocker_codes, ordered_amounts)
