"""Pure session-budget guard over one operator-supplied JSON snapshot.

This module computes recommendations only. It never fetches a quote, verifies
provider billing, persists state, or performs launch/checkpoint/destroy actions.
The preflight binding in the snapshot is supplied locally by an operator and
is not cryptographic proof that a report belongs to a particular plan.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, DecimalException, ROUND_CEILING, ROUND_FLOOR, localcontext
from typing import Any, Mapping

_SCHEMA_VERSION = "1.1.0"
_COMPONENTS = ("compute_instance", "storage", "ingress", "egress")
_REPORTED_COMPONENTS = (*_COMPONENTS, "external_charges")
_PREFLIGHT_AMOUNT_KEYS = (
    "compute_instance", "storage", "ingress", "egress", "external_charges", "subtotal", "reserve",
    "estimated_total", "prior_confirmed_spend", "cumulative_estimate", "hard_cap",
)
_SOURCE_BASES = frozenset({
    "provider_estimate", "provider_metered", "invoice_reported", "local_estimate",
})
_PROVIDER_STATES = frozenset({
    "unknown", "provisioning", "running", "stopping", "stopped", "destroying", "destroyed", "failed",
})
_PROVIDER_ERROR_CODES = frozenset({
    "none", "unavailable", "authorization_denied", "rate_limited", "timeout", "not_found",
    "invalid_response", "unsupported", "unknown",
})
_AMOUNT_TEXT_RE = re.compile(r"^(?:0|[1-9][0-9]{0,63})(?:\.[0-9]{1,64})?$")
_TIMESTAMP_RE = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})$"
)
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_SNAPSHOT_KEYS = frozenset({
    "schema_version", "preflight_report", "preflight_binding", "quote_snapshot", "observation", "policy",
})
_PREFLIGHT_KEYS = frozenset({
    "status", "launch_performed", "provider_quote_fetched", "recalculated_costs_usd",
    "external_cost_review", "additional_charges",
})
_PREFLIGHT_COST_KEYS = frozenset((*_PREFLIGHT_AMOUNT_KEYS, "human_review_max"))
_BINDING_KEYS = frozenset({"plan_id", "quote_id"})
_QUOTE_KEYS = frozenset({
    "provider_id", "offer_id", "quote_id", "quote_status", "currency", "quoted_at", "revalidated_at",
    "valid_until", "rates", "resources",
})
_RATE_KEYS = frozenset({
    "compute_instance_usd_per_hour", "storage_usd_per_gb_hour", "ingress_usd_per_tb", "egress_usd_per_tb",
})
_RESOURCE_KEYS = frozenset({"storage_allocation_gb", "ingress_mbps", "egress_mbps"})
_OBSERVATION_KEYS = frozenset({
    "observed_at", "provider_state", "source_basis", "compute_seconds", "storage_gb_hours", "ingress_tb",
    "egress_tb", "provider_error_state", "external_charges_reviewed", "external_charge_confirmations",
})
_ERROR_STATE_KEYS = frozenset({"occurred", "code"})
_POLICY_KEYS = frozenset({
    "evaluated_at", "max_quote_age_seconds", "max_observation_age_seconds", "monitor_interval_seconds",
    "destroy_delay_bound_seconds",
})
_MAX_DECIMAL_DIGITS = 96
_MAX_DECIMAL_EXPONENT = 96
_MAX_ADJUSTED_EXPONENT = 64
_MAX_POLICY_SECONDS = 31_536_000
_MAX_MONITOR_INTERVAL_SECONDS = 3_600
_MAX_DESTROY_DELAY_SECONDS = 3_600
_SECONDS_PER_HOUR = Decimal(3_600)
_BITS_PER_BYTE = Decimal(8)
_BITS_PER_MEGABIT = Decimal(1_000_000)
# One Mbps sustained for one second is 1 / 8,000,000 decimal TB.
_MBPS_SECONDS_PER_TB_DIVISOR = _BITS_PER_MEGABIT * _BITS_PER_BYTE


def _spend_basis(source_basis: Any) -> str:
    if source_basis == "local_estimate":
        return "local_estimate"
    if source_basis in _SOURCE_BASES:
        return "provider_reported_estimate"
    return "unavailable"


def _empty_component_amounts() -> dict[str, dict[str, str]]:
    zero_components = {key: "0" for key in _REPORTED_COMPONENTS}
    return {
        group: dict(zero_components)
        for group in ("reported_usage", "planned_totals", "remaining_baseline", "overruns", "risk_window")
    }


def _empty_amounts() -> dict[str, str | None]:
    return {
        "reported_usage_total": None,
        "remaining_baseline_total": None,
        "reserve_consumed": None,
        "reserve_remaining": None,
        "risk_window_total": None,
        "prior_confirmed_spend": None,
        "forecast_cumulative": None,
        "hard_cap": None,
    }


def _result(
    recommendation: str,
    reason_codes: tuple[str, ...],
    *,
    spend_basis: str = "unavailable",
    component_amounts: Mapping[str, Mapping[str, str]] | None = None,
    amounts: Mapping[str, str | None] | None = None,
    window_seconds: int | None = None,
    external_charge_ledger: list[Mapping[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "recommendation": recommendation,
        "reason_codes": list(sorted(set(reason_codes))),
        "spend_basis": spend_basis,
        "prior_spend_basis": "preflight_operator_supplied",
        "preflight_binding_basis": "operator_supplied_local_non_cryptographic",
        "component_amounts_usd": {
            key: dict(value)
            for key, value in (component_amounts or _empty_component_amounts()).items()
        },
        "amounts_usd": dict(amounts or _empty_amounts()),
        "external_charge_ledger": [dict(row) for row in (external_charge_ledger or [])],
        "window_seconds": window_seconds,
        "actual_spend_verified": False,
        "cap_guarantee": "not_guaranteed",
        "provider_quote_fetched": False,
        "launch_performed": False,
        "checkpoint_performed": False,
        "destroy_performed": False,
    }


def _manual(*codes: str, source_basis: Any = None) -> dict[str, Any]:
    return _result(
        "manual_intervention",
        tuple(codes),
        spend_basis=_spend_basis(source_basis),
    )


def _identifier(value: Any) -> bool:
    return isinstance(value, str) and len(value) <= 200 and _ID_RE.fullmatch(value) is not None


def _decimal(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        if value.bit_length() > 320:
            return None
        result = Decimal(value)
    elif isinstance(value, Decimal):
        result = value
    else:
        return None
    return _bounded_decimal(result)


def _report_decimal(value: Any) -> Decimal | None:
    if not isinstance(value, str) or len(value) > 128 or not _AMOUNT_TEXT_RE.fullmatch(value):
        return None
    try:
        return _bounded_decimal(Decimal(value))
    except DecimalException:
        return None


def _bounded_decimal(value: Decimal) -> Decimal | None:
    if not value.is_finite():
        return None
    _, digits, exponent = value.as_tuple()
    if len(digits) > _MAX_DECIMAL_DIGITS or not -_MAX_DECIMAL_EXPONENT <= exponent <= _MAX_DECIMAL_EXPONENT:
        return None
    if value.is_zero():
        return Decimal(0)
    if not -_MAX_ADJUSTED_EXPONENT <= value.adjusted() <= _MAX_ADJUSTED_EXPONENT:
        return None
    return value


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not _TIMESTAMP_RE.fullmatch(value):
        return None
    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _policy(snapshot: Mapping[str, Any]) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    value = snapshot.get("policy")
    if not isinstance(value, Mapping) or set(value) != _POLICY_KEYS:
        return None, ("policy_invalid",)
    evaluated_at = _timestamp(value.get("evaluated_at"))
    max_quote_age = value.get("max_quote_age_seconds")
    max_observation_age = value.get("max_observation_age_seconds")
    monitor_interval = value.get("monitor_interval_seconds")
    destroy_delay_bound = value.get("destroy_delay_bound_seconds")
    valid_seconds = lambda item: type(item) is int and 0 <= item <= _MAX_POLICY_SECONDS
    if (
        evaluated_at is None
        or not valid_seconds(max_quote_age)
        or not valid_seconds(max_observation_age)
        or type(monitor_interval) is not int or not 1 <= monitor_interval <= _MAX_MONITOR_INTERVAL_SECONDS
        or type(destroy_delay_bound) is not int or not 1 <= destroy_delay_bound <= _MAX_DESTROY_DELAY_SECONDS
    ):
        return None, ("policy_invalid",)
    return {
        "evaluated_at": evaluated_at,
        "max_quote_age_seconds": max_quote_age,
        "max_observation_age_seconds": max_observation_age,
        "monitor_interval_seconds": monitor_interval,
        "destroy_delay_bound_seconds": destroy_delay_bound,
    }, ()


def _preflight_amounts(snapshot: Mapping[str, Any]) -> tuple[dict[str, Decimal] | None, tuple[str, ...]]:
    report = snapshot.get("preflight_report")
    if not isinstance(report, Mapping) or set(report) != _PREFLIGHT_KEYS:
        return None, ("preflight_not_ready",)
    if report.get("status") != "ready_for_operator_review":
        return None, ("preflight_not_ready",)
    if report.get("launch_performed") is not False or report.get("provider_quote_fetched") is not False:
        return None, ("preflight_report_inconsistent",)

    raw_amounts = report.get("recalculated_costs_usd")
    if not isinstance(raw_amounts, Mapping) or not set(raw_amounts) <= _PREFLIGHT_COST_KEYS:
        return None, ("preflight_amounts_invalid",)
    parsed: dict[str, Decimal] = {}
    for key in _PREFLIGHT_AMOUNT_KEYS:
        amount = _report_decimal(raw_amounts.get(key))
        if amount is None:
            return None, ("preflight_amounts_invalid",)
        parsed[key] = amount
    if "human_review_max" in raw_amounts and _report_decimal(raw_amounts["human_review_max"]) is None:
        return None, ("preflight_amounts_invalid",)

    if parsed["reserve"] <= 0 or parsed["hard_cap"] <= 0:
        return None, ("preflight_amounts_invalid",)
    try:
        with localcontext() as context:
            context.prec = 384
            context.rounding = ROUND_CEILING
            component_sum = sum((parsed[key] for key in _COMPONENTS), Decimal(0)) + parsed["external_charges"]
            expected_total = parsed["subtotal"] + parsed["reserve"]
            expected_cumulative = parsed["prior_confirmed_spend"] + parsed["estimated_total"]
        if (
            component_sum != parsed["subtotal"]
            or expected_total != parsed["estimated_total"]
            or expected_cumulative != parsed["cumulative_estimate"]
            or parsed["cumulative_estimate"] > parsed["hard_cap"]
        ):
            return None, ("preflight_amounts_inconsistent",)
    except DecimalException:
        return None, ("numeric_overflow",)
    return parsed, ()


_CHARGE_CATEGORIES_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_CHARGE_COVERAGES = frozenset({"prior_confirmed_spend", "subtotal", "reserve"})


def _external_charge_inventory(
    snapshot: Mapping[str, Any], planned: Mapping[str, Decimal]
) -> tuple[list[dict[str, Any]] | None, tuple[str, ...]]:
    report = snapshot.get("preflight_report")
    if not isinstance(report, Mapping):
        return None, ("external_charge_inventory_invalid",)
    review = report.get("external_cost_review")
    raw_rows = report.get("additional_charges")
    if review is None:
        if raw_rows == []:
            return None, ("external_charge_inventory_invalid",)
        return None, ("external_charge_inventory_invalid",)
    if (
        not isinstance(review, Mapping)
        or set(review) != {"reviewed", "unbounded_costs_remain"}
        or type(review.get("reviewed")) is not bool
        or type(review.get("unbounded_costs_remain")) is not bool
        or review["reviewed"] is not True
        or review["unbounded_costs_remain"] is not False
        or not isinstance(raw_rows, list)
    ):
        return None, ("external_charge_inventory_invalid",)

    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    subtotal_total = Decimal(0)
    reserve_total = Decimal(0)
    prior_total = Decimal(0)
    try:
        with localcontext() as context:
            context.prec = 384
            for raw in raw_rows:
                if not isinstance(raw, Mapping) or set(raw) != {"charge_id", "category", "amount_usd", "coverage"}:
                    return None, ("external_charge_inventory_invalid",)
                charge_id = raw.get("charge_id")
                category = raw.get("category")
                coverage = raw.get("coverage")
                amount = _report_decimal(raw.get("amount_usd"))
                if (
                    not _identifier(charge_id)
                    or not isinstance(category, str)
                    or _CHARGE_CATEGORIES_RE.fullmatch(category) is None
                    or coverage not in _CHARGE_COVERAGES
                    or amount is None
                    or charge_id in seen
                ):
                    return None, ("external_charge_inventory_invalid",)
                seen.add(charge_id)
                rows.append({"charge_id": charge_id, "category": category, "coverage": coverage, "planned": amount})
                if coverage == "subtotal":
                    subtotal_total += amount
                elif coverage == "reserve":
                    reserve_total += amount
                else:
                    prior_total += amount
        if (
            subtotal_total != planned["external_charges"]
            or reserve_total > planned["reserve"]
            or prior_total > planned["prior_confirmed_spend"]
        ):
            return None, ("external_charge_inventory_invalid",)
    except DecimalException:
        return None, ("numeric_overflow",)
    return rows, ()


def _binding_and_quote(snapshot: Mapping[str, Any], policy: Mapping[str, Any]) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    binding = snapshot.get("preflight_binding")
    quote = snapshot.get("quote_snapshot")
    if (
        not isinstance(binding, Mapping) or set(binding) != _BINDING_KEYS
        or not isinstance(quote, Mapping) or set(quote) != _QUOTE_KEYS
    ):
        return None, ("quote_snapshot_invalid",)
    if not _identifier(binding.get("plan_id")) or not _identifier(binding.get("quote_id")):
        return None, ("preflight_binding_invalid",)
    if (
        not _identifier(quote.get("provider_id"))
        or not _identifier(quote.get("offer_id"))
        or not _identifier(quote.get("quote_id"))
        or binding["quote_id"] != quote["quote_id"]
    ):
        return None, ("quote_binding_mismatch",)
    if quote.get("quote_status") != "valid" or quote.get("currency") != "USD":
        return None, ("quote_not_valid",)

    timestamps = {key: _timestamp(quote.get(key)) for key in ("quoted_at", "revalidated_at", "valid_until")}
    if any(value is None for value in timestamps.values()):
        return None, ("quote_timestamp_invalid",)
    quoted_at = timestamps["quoted_at"]
    revalidated_at = timestamps["revalidated_at"]
    valid_until = timestamps["valid_until"]
    evaluated_at = policy["evaluated_at"]
    if not (quoted_at <= revalidated_at <= evaluated_at < valid_until):
        return None, ("quote_timestamp_order_invalid",)
    if evaluated_at - revalidated_at > timedelta(seconds=policy["max_quote_age_seconds"]):
        return None, ("quote_stale",)

    rates_raw = quote.get("rates")
    resources_raw = quote.get("resources")
    if (
        not isinstance(rates_raw, Mapping) or set(rates_raw) != _RATE_KEYS
        or not isinstance(resources_raw, Mapping) or set(resources_raw) != _RESOURCE_KEYS
    ):
        return None, ("quote_snapshot_invalid",)
    rate_names = {
        "compute_instance": "compute_instance_usd_per_hour",
        "storage": "storage_usd_per_gb_hour",
        "ingress": "ingress_usd_per_tb",
        "egress": "egress_usd_per_tb",
    }
    rates: dict[str, Decimal] = {}
    for component, key in rate_names.items():
        rate = _decimal(rates_raw.get(key))
        if rate is None or rate < 0:
            return None, ("quote_rates_invalid",)
        rates[component] = rate
    resource_names = ("storage_allocation_gb", "ingress_mbps", "egress_mbps")
    capacities: dict[str, Decimal] = {}
    for key in resource_names:
        capacity = _decimal(resources_raw.get(key))
        if capacity is None or capacity <= 0:
            return None, ("resource_capacity_invalid",)
        capacities[key] = capacity

    return {
        "rates": rates,
        "storage_allocation_gb": capacities["storage_allocation_gb"],
        "ingress_mbps": capacities["ingress_mbps"],
        "egress_mbps": capacities["egress_mbps"],
        "valid_until": valid_until,
    }, ()


def _observation(
    snapshot: Mapping[str, Any],
    policy: Mapping[str, Any],
    charge_rows: list[Mapping[str, Any]],
) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    observation = snapshot.get("observation")
    if not isinstance(observation, Mapping) or set(observation) != _OBSERVATION_KEYS:
        return None, ("observation_invalid",)
    source_basis = observation.get("source_basis")
    if source_basis not in _SOURCE_BASES:
        return None, ("observation_invalid",)
    if source_basis == "local_estimate":
        return None, ("local_observation_not_provider_reported",)
    if observation.get("provider_state") != "running":
        return None, ("provider_not_running",)

    error_state = observation.get("provider_error_state")
    if not isinstance(error_state, Mapping) or set(error_state) != _ERROR_STATE_KEYS:
        return None, ("observation_invalid",)
    occurred = error_state.get("occurred")
    error_code = error_state.get("code")
    if type(occurred) is not bool or error_code not in _PROVIDER_ERROR_CODES or occurred == (error_code == "none"):
        return None, ("observation_invalid",)
    if occurred:
        return None, ("provider_error_present",)

    observed_at = _timestamp(observation.get("observed_at"))
    evaluated_at = policy["evaluated_at"]
    if observed_at is None:
        return None, ("observation_invalid",)
    if observed_at > evaluated_at:
        return None, ("observation_from_future",)
    if evaluated_at - observed_at > timedelta(seconds=policy["max_observation_age_seconds"]):
        return None, ("observation_stale",)

    usage: dict[str, Decimal] = {}
    for key in ("compute_seconds", "storage_gb_hours", "ingress_tb", "egress_tb"):
        counter = _decimal(observation.get(key))
        if counter is None or counter < 0:
            return None, ("usage_counter_invalid",)
        usage[key] = counter

    if observation.get("external_charges_reviewed") is not True:
        return None, ("external_charge_confirmation_invalid",)
    raw_confirmations = observation.get("external_charge_confirmations")
    if not isinstance(raw_confirmations, list):
        return None, ("external_charge_confirmation_invalid",)
    expected_rows = {
        row["charge_id"]: row
        for row in charge_rows
        if row["coverage"] in {"subtotal", "reserve"}
    }
    confirmations: dict[str, Decimal] = {}
    for raw in raw_confirmations:
        if not isinstance(raw, Mapping) or set(raw) != {"charge_id", "confirmed_spend_usd"}:
            return None, ("external_charge_confirmation_invalid",)
        charge_id = raw.get("charge_id")
        amount = _decimal(raw.get("confirmed_spend_usd"))
        if (
            not _identifier(charge_id)
            or charge_id not in expected_rows
            or charge_id in confirmations
            or amount is None
            or amount < 0
        ):
            return None, ("external_charge_confirmation_invalid",)
        if amount > expected_rows[charge_id]["planned"]:
            return None, ("external_charge_confirmation_exceeds_plan",)
        confirmations[charge_id] = amount
    if set(confirmations) != set(expected_rows):
        return None, ("external_charge_confirmation_invalid",)
    return {"source_basis": source_basis, "usage": usage, "external_confirmations": confirmations}, ()


def _format_amount(value: Decimal) -> str | None:
    bounded = _bounded_decimal(value)
    if bounded is None or bounded < 0:
        return None
    text = format(bounded, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if not text or len(text) > 512:
        return None
    return text


def _costs(
    planned: Mapping[str, Decimal],
    quote: Mapping[str, Any],
    observation: Mapping[str, Any],
    policy: Mapping[str, Any],
    charge_rows: list[Mapping[str, Any]],
) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    window_seconds = policy["monitor_interval_seconds"] + policy["destroy_delay_bound_seconds"]
    try:
        with localcontext() as context:
            context.prec = 384
            context.rounding = ROUND_CEILING
            rates = quote["rates"]
            usage = observation["usage"]
            reported = {
                "compute_instance": rates["compute_instance"] * usage["compute_seconds"] / _SECONDS_PER_HOUR,
                "storage": rates["storage"] * usage["storage_gb_hours"],
                "ingress": rates["ingress"] * usage["ingress_tb"],
                "egress": rates["egress"] * usage["egress_tb"],
                "external_charges": sum(
                    observation["external_confirmations"].values(), Decimal(0)
                ),
            }
            subtotal_charge_planned = sum(
                (row["planned"] for row in charge_rows if row["coverage"] == "subtotal"),
                Decimal(0),
            )
            subtotal_charge_paid = sum(
                (
                    observation["external_confirmations"].get(row["charge_id"], Decimal(0))
                    for row in charge_rows if row["coverage"] == "subtotal"
                ),
                Decimal(0),
            )
            reserve_charge_paid = sum(
                (
                    observation["external_confirmations"].get(row["charge_id"], Decimal(0))
                    for row in charge_rows if row["coverage"] == "reserve"
                ),
                Decimal(0),
            )
            reported["external_charges"] = sum(
                observation["external_confirmations"].values(), Decimal(0)
            )
            remaining = {
                key: max(planned[key] - reported[key], Decimal(0)) for key in _COMPONENTS
            }
            remaining["external_charges"] = max(
                subtotal_charge_planned - subtotal_charge_paid, Decimal(0)
            )
            overruns = {
                key: max(reported[key] - planned[key], Decimal(0)) for key in _COMPONENTS
            }
            overruns["external_charges"] = Decimal(0)
            reserve_consumed = sum(overruns.values(), Decimal(0)) + reserve_charge_paid
            original_reserve = planned["reserve"]
            # Round the remaining reserve down so rounding cannot overstate
            # the safety margin available to cover the risk window.
            with localcontext() as reserve_context:
                reserve_context.prec = 384
                reserve_context.rounding = ROUND_FLOOR
                reserve_remaining = max(original_reserve - reserve_consumed, Decimal(0))

            window = Decimal(window_seconds)
            window_costs = {
                "compute_instance": rates["compute_instance"] * window / _SECONDS_PER_HOUR,
                "storage": rates["storage"] * quote["storage_allocation_gb"] * window / _SECONDS_PER_HOUR,
                "ingress": (
                    rates["ingress"] * quote["ingress_mbps"] * window
                    / _MBPS_SECONDS_PER_TB_DIVISOR
                ),
                "egress": (
                    rates["egress"] * quote["egress_mbps"] * window
                    / _MBPS_SECONDS_PER_TB_DIVISOR
                ),
                "external_charges": Decimal(0),
            }
            reported_total = sum(reported.values(), Decimal(0))
            remaining_total = sum(remaining.values(), Decimal(0))
            window_total = sum(window_costs.values(), Decimal(0))
            prior_spend = planned["prior_confirmed_spend"]
            forecast = (
                prior_spend + reported_total + remaining_total + window_total + reserve_remaining
            )
    except DecimalException:
        return None, ("numeric_overflow",)

    amounts = {
        "reported_usage_total": reported_total,
        "remaining_baseline_total": remaining_total,
        "reserve_consumed": reserve_consumed,
        "reserve_remaining": reserve_remaining,
        "risk_window_total": window_total,
        "prior_confirmed_spend": prior_spend,
        "forecast_cumulative": forecast,
        "hard_cap": planned["hard_cap"],
    }
    all_values = [*reported.values(), *remaining.values(), *overruns.values(), *window_costs.values(), *amounts.values()]
    if any(_bounded_decimal(value) is None for value in all_values):
        return None, ("numeric_overflow",)

    component_text: dict[str, dict[str, str]] = {}
    for name, values in (
        ("reported_usage", reported),
        ("planned_totals", {
            **{key: planned[key] for key in _COMPONENTS},
            "external_charges": subtotal_charge_planned,
        }),
        ("remaining_baseline", remaining),
        ("overruns", overruns),
        ("risk_window", window_costs),
    ):
        formatted = {key: _format_amount(value) for key, value in values.items()}
        if any(value is None for value in formatted.values()):
            return None, ("numeric_overflow",)
        component_text[name] = {key: value for key, value in formatted.items() if value is not None}
    amount_text = {key: _format_amount(value) for key, value in amounts.items()}
    if any(value is None for value in amount_text.values()):
        return None, ("numeric_overflow",)
    ledger: list[dict[str, str]] = []
    for row in charge_rows:
        charge_id = row["charge_id"]
        coverage = row["coverage"]
        if coverage == "prior_confirmed_spend":
            confirmed = row["planned"]
            remaining_charge = Decimal(0)
        else:
            confirmed = observation["external_confirmations"][charge_id]
            remaining_charge = row["planned"] - confirmed
        values = tuple(_format_amount(value) for value in (row["planned"], confirmed, remaining_charge))
        if any(value is None for value in values):
            return None, ("numeric_overflow",)
        ledger.append({
            "charge_id": charge_id,
            "category": row["category"],
            "coverage": coverage,
            "planned_usd": values[0],
            "confirmed_spend_usd": values[1],
            "remaining_usd": values[2],
        })
    return {
        "component_amounts_usd": component_text,
        "amounts_usd": {key: value for key, value in amount_text.items() if value is not None},
        "window_seconds": window_seconds,
        "reserve_remaining": reserve_remaining,
        "window_total": window_total,
        "forecast": forecast,
        "hard_cap": planned["hard_cap"],
        "external_charge_ledger": ledger,
    }, ()


def _evaluate(snapshot: Any) -> dict[str, Any]:
    if (
        not isinstance(snapshot, Mapping) or set(snapshot) != _SNAPSHOT_KEYS
        or snapshot.get("schema_version") != _SCHEMA_VERSION
    ):
        return _manual("snapshot_invalid")

    observation_raw = snapshot.get("observation")
    source_basis = observation_raw.get("source_basis") if isinstance(observation_raw, Mapping) else None
    spend_basis = _spend_basis(source_basis)

    policy, errors = _policy(snapshot)
    if errors or policy is None:
        return _manual(*(errors or ("policy_invalid",)), source_basis=source_basis)

    planned, errors = _preflight_amounts(snapshot)
    if errors or planned is None:
        return _manual(*(errors or ("preflight_amounts_invalid",)), source_basis=source_basis)

    charge_rows, errors = _external_charge_inventory(snapshot, planned)
    if errors or charge_rows is None:
        return _manual(*(errors or ("external_charge_inventory_invalid",)), source_basis=source_basis)

    quote, errors = _binding_and_quote(snapshot, policy)
    if errors or quote is None:
        return _manual(*(errors or ("quote_snapshot_invalid",)), source_basis=source_basis)

    window_seconds = policy["monitor_interval_seconds"] + policy["destroy_delay_bound_seconds"]
    if quote["valid_until"] <= policy["evaluated_at"] + timedelta(seconds=window_seconds):
        return _manual("quote_expires_within_risk_window", source_basis=source_basis)

    observation, errors = _observation(snapshot, policy, charge_rows)
    if errors or observation is None:
        return _manual(*(errors or ("observation_invalid",)), source_basis=source_basis)

    calculated, errors = _costs(planned, quote, observation, policy, charge_rows)
    if errors or calculated is None:
        return _manual(*(errors or ("numeric_overflow",)), source_basis=source_basis)

    decisions: list[str] = []
    if calculated["reserve_remaining"] < calculated["window_total"]:
        decisions.append("reserve_below_window_bound")
    if calculated["forecast"] >= calculated["hard_cap"]:
        decisions.append("forecast_at_or_above_hard_cap")
    recommendation = "checkpoint_and_destroy" if decisions else "continue"
    if not decisions:
        decisions.append("within_budget")
    return _result(
        recommendation,
        tuple(decisions),
        spend_basis=spend_basis,
        component_amounts=calculated["component_amounts_usd"],
        amounts=calculated["amounts_usd"],
        window_seconds=calculated["window_seconds"],
        external_charge_ledger=calculated["external_charge_ledger"],
    )


def evaluate_session_budget_guard(snapshot: Any) -> dict[str, Any]:
    """Return a deterministic recommendation from a single local snapshot.

    Supply numeric fields as ``Decimal`` or ``int``; when decoding JSON, use
    ``parse_float=Decimal``. Binary ``float`` values are rejected and fail
    closed. Timestamps must be RFC 3339 values with at most six fractional
    second digits; greater precision is rejected without truncation.

    No input observation is treated as verified spend, and no recommendation
    executes an action. Invalid or unexpected input fails closed without
    returning source strings, provider errors, paths, or plan content.
    """

    try:
        return _evaluate(snapshot)
    except Exception:
        return _manual("snapshot_invalid")
