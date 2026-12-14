"""Inert service layer for local OWOW operator actions.

Importing this module does not open a project, read an artifact, activate a
plugin, or invoke a transform. Each effect is tied to an explicit method call.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import stat
import sys
import unicodedata
from copy import deepcopy
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ..adapters.base import (
    AdapterManifestError,
    AdapterRegistry,
    discover_adapter_manifests,
    load_adapter_manifest,
)
from ..adapters.native_text import register_native_text_adapters
from ..graph.planner import TransformationPlanner
from ..graph.registry import TransformRegistry
from ..graph.types import ArtifactTarget, ResourcePolicy
from ..runtime import ExecutionRequest, RuntimeEngine
from ..runtime.envelope import MAX_APPROVAL_DECISIONS, is_approval_digest
from ..runtime.engine import _preflight_json_plan_input
from ..storage.hashing import canonical_json_bytes, sha256_json
from ..storage.store import ProjectStore

_MAX_PLAN_BYTES = 8 * 1024 * 1024
_MAX_JSON_BYTES = 1 * 1024 * 1024
_MAX_TRANSFER_INVENTORY_DEPTH = 32
_MAX_TRANSFER_INVENTORY_NODES = 100_000
_MAX_TRANSFER_INVENTORY_ARRAY_ITEMS = 4_096
_MAX_TRANSFER_INVENTORY_OBJECT_PROPERTIES = 128
_MAX_TRANSFER_INVENTORY_STRING_BYTES = 16 * 1024
_MAX_TRANSFER_INVENTORY_TEXT_BYTES = 1 * 1024 * 1024
_MAX_TRANSFER_INVENTORY_NUMBER_DIGITS = 64
_MAX_TRANSFER_INVENTORY_EXPONENT = 64
_MAX_TRANSFER_INVENTORY_INTEGER = (1 << 63) - 1
_MAX_TRANSFER_ESTIMATED_SECONDS = 1_000_000_000
_MAX_RECONCILIATION_NODES = 100_000
_MAX_RECONCILIATION_DEPTH = 32
_MAX_RECONCILIATION_TEXT_BYTES = _MAX_PLAN_BYTES
_MAX_RECONCILIATION_DECIMAL_DIGITS = 256
_MAX_RECONCILIATION_DECIMAL_EXPONENT = 1_000
_MAX_RECONCILIATION_ADJUSTED_EXPONENT = 1_000
_CHUNK_BYTES = 64 * 1024
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_ARTIFACT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_REPORT_LABEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,99}(?:/[A-Za-z0-9][A-Za-z0-9._+-]{0,99})?$")
_EXPORT_SUFFIXES = frozenset({
    "aac", "csv", "flac", "glb", "gltf", "jpeg", "jpg", "json", "mp3",
    "mp4", "obj", "png", "stl", "svg", "txt", "wav", "webm",
})
_REMOTE_PREFLIGHT_COST_KEYS = frozenset({
    "compute_instance", "storage", "ingress", "egress", "subtotal", "reserve",
    "external_charges", "estimated_total", "prior_confirmed_spend", "cumulative_estimate", "hard_cap",
    "human_review_max",
})
_REMOTE_CHARGE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")
_REMOTE_CHARGE_CATEGORY_RE = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_REMOTE_CHARGE_COVERAGE = frozenset({"prior_confirmed_spend", "subtotal", "reserve"})
_REMOTE_CHARGE_AMOUNT_RE = re.compile(r"^(?:0|[1-9][0-9]{0,63})(?:\.[0-9]{1,64})?$")
_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_PROJECT_ID_FALLBACK = "owow-project"
_PROJECT_TITLE_FALLBACK = "Nouveau projet OWOW"


class _ReconciliationNumericBoundsError(ValueError):
    """An exact plan number exceeds the costing subsystem's input bounds."""


def _snapshot_approval_iterable(approvals: Iterable[str]) -> dict[str, bool]:
    """Consume explicit approval tokens once, with bounded and generic errors."""

    if isinstance(approvals, (str, bytes, bytearray)):
        raise ValueError("La liste des approbations est invalide ou trop grande.")
    try:
        iterator = iter(approvals)
    except Exception:
        raise ValueError("La liste des approbations est invalide ou trop grande.") from None

    snapshot: dict[str, bool] = {}
    count = 0
    while True:
        try:
            digest = next(iterator)
        except StopIteration:
            break
        except Exception:
            raise ValueError(
                "La liste des approbations est invalide ou trop grande."
            ) from None
        count += 1
        if count > MAX_APPROVAL_DECISIONS or not is_approval_digest(digest):
            raise ValueError("La liste des approbations est invalide ou trop grande.")
        snapshot[digest] = True
    return snapshot


def _project_id_from_basename(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", errors="ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")
    slug = slug[:64].rstrip("-")
    return slug if _PROJECT_ID_RE.fullmatch(slug) else _PROJECT_ID_FALLBACK


def _project_title_from_basename(name: str) -> str:
    normalized = unicodedata.normalize("NFC", name)
    readable = "".join(
        " " if unicodedata.category(character).startswith("C") or character.isspace() else character
        for character in normalized
    )
    title = re.sub(r"\s+", " ", readable).strip()[:240].strip()
    return title or _PROJECT_TITLE_FALLBACK


def _remote_charge_amount_text(value: Any) -> str | None:
    """Return canonical exact decimal text for a preflight charge projection."""
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        return None
    try:
        amount = Decimal(value)
    except Exception:
        return None
    if not amount.is_finite() or amount < 0:
        return None
    parts = amount.as_tuple()
    if len(parts.digits) > 256 or abs(parts.exponent) > 1_000:
        return None
    text = "0" if amount.is_zero() else format(amount, "f")
    if len(text) > 128 or not _REMOTE_CHARGE_AMOUNT_RE.fullmatch(text):
        return None
    return text


def _reject_json_constant(_: str) -> Any:
    raise ValueError("JSON non-finite numeric constants are not permitted.")


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("JSON objects must not contain duplicate keys.")
        result[key] = value
    return result


def _read_json(path: str | Path, *, maximum: int, reject_nonfinite: bool = False) -> Any:
    candidate = Path(path).expanduser()
    try:
        path_stat = os.lstat(candidate)
        if not stat.S_ISREG(path_stat.st_mode):
            raise ValueError("Le document JSON doit être un fichier régulier local.")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(candidate, flags)
        try:
            opened_stat = os.fstat(fd)
            if (
                not stat.S_ISREG(opened_stat.st_mode)
                or (opened_stat.st_dev, opened_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino)
            ):
                raise ValueError("Le document JSON doit être un fichier régulier local.")
            if opened_stat.st_size > maximum:
                raise ValueError("Le document JSON dépasse la taille maximale autorisée.")
            with os.fdopen(fd, "rb", closefd=False) as source:
                data = source.read(maximum + 1)
        finally:
            os.close(fd)
        if len(data) > maximum:
            raise ValueError("Le document JSON dépasse la taille maximale autorisée.")
        parse_options = (
            {
                "parse_constant": _reject_json_constant,
                "object_pairs_hook": _unique_json_object,
                "parse_float": Decimal,
            }
            if reject_nonfinite else {}
        )
        return json.loads(data.decode("utf-8", errors="strict"), **parse_options)
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError("Impossible de lire un document JSON valide.") from exc


def _validate_transfer_inventory_bounds(instance: Any) -> None:
    """Bound a parsed JSON tree before schema validation or semantic checks."""

    pending: list[tuple[Any, int]] = [(instance, 0)]
    node_count = 0
    text_bytes = 0
    maximum_integer = Decimal(_MAX_TRANSFER_INVENTORY_INTEGER)

    def account_text(value: str) -> None:
        nonlocal text_bytes
        encoded_size = len(value.encode("utf-8", errors="strict"))
        if encoded_size > _MAX_TRANSFER_INVENTORY_STRING_BYTES:
            raise ValueError
        text_bytes += encoded_size
        if text_bytes > _MAX_TRANSFER_INVENTORY_TEXT_BYTES:
            raise ValueError

    while pending:
        value, depth = pending.pop()
        node_count += 1
        if node_count > _MAX_TRANSFER_INVENTORY_NODES or depth > _MAX_TRANSFER_INVENTORY_DEPTH:
            raise ValueError
        if type(value) is dict:
            if len(value) > _MAX_TRANSFER_INVENTORY_OBJECT_PROPERTIES:
                raise ValueError
            for key, child in value.items():
                if type(key) is not str:
                    raise ValueError
                account_text(key)
                pending.append((child, depth + 1))
        elif type(value) is list:
            if len(value) > _MAX_TRANSFER_INVENTORY_ARRAY_ITEMS:
                raise ValueError
            pending.extend((child, depth + 1) for child in value)
        elif type(value) is str:
            account_text(value)
        elif type(value) is int:
            if abs(value) > _MAX_TRANSFER_INVENTORY_INTEGER:
                raise ValueError
        elif isinstance(value, Decimal):
            if not value.is_finite():
                raise ValueError
            parts = value.as_tuple()
            if (
                len(parts.digits) > _MAX_TRANSFER_INVENTORY_NUMBER_DIGITS
                or abs(parts.exponent) > _MAX_TRANSFER_INVENTORY_EXPONENT
                or abs(value) > maximum_integer
            ):
                raise ValueError
        elif value is None or type(value) is bool:
            continue
        else:
            raise ValueError


def _validate_reconciliation_plan_bounds(instance: Any) -> None:
    """Bound strict JSON plan data while preserving Decimal precision."""

    pending: list[tuple[Any, int]] = [(instance, 0)]
    node_count = 0
    text_bytes = 0

    def account_text(value: str) -> None:
        nonlocal text_bytes
        size = len(value.encode("utf-8", errors="strict"))
        text_bytes += size
        if text_bytes > _MAX_RECONCILIATION_TEXT_BYTES:
            raise ValueError

    while pending:
        value, depth = pending.pop()
        node_count += 1
        if node_count > _MAX_RECONCILIATION_NODES or depth > _MAX_RECONCILIATION_DEPTH:
            raise ValueError
        if type(value) is dict:
            for key, child in value.items():
                if type(key) is not str:
                    raise ValueError
                account_text(key)
                pending.append((child, depth + 1))
        elif type(value) is list:
            pending.extend((child, depth + 1) for child in value)
        elif type(value) is str:
            account_text(value)
        elif type(value) is int:
            digits_upper = max(1, (abs(value).bit_length() * 30_103 + 99_999) // 100_000)
            if digits_upper > _MAX_RECONCILIATION_DECIMAL_DIGITS + 1:
                raise _ReconciliationNumericBoundsError
            rendered = str(value)
            if len(rendered.lstrip("-")) > _MAX_RECONCILIATION_DECIMAL_DIGITS:
                raise _ReconciliationNumericBoundsError
            account_text(rendered)
        elif isinstance(value, Decimal):
            if not value.is_finite():
                raise _ReconciliationNumericBoundsError
            parts = value.as_tuple()
            if (
                len(parts.digits) > _MAX_RECONCILIATION_DECIMAL_DIGITS
                or abs(parts.exponent) > _MAX_RECONCILIATION_DECIMAL_EXPONENT
                or (not value.is_zero() and abs(value.adjusted()) > _MAX_RECONCILIATION_ADJUSTED_EXPONENT)
            ):
                raise _ReconciliationNumericBoundsError
            account_text(str(value))
        elif value is None or type(value) is bool:
            continue
        else:
            raise ValueError


def _transfer_inventory_validation_report(
    schema_valid: bool | None,
    inventory_valid: bool,
    validation_code: str,
    *,
    schema_version: str | None = None,
    byte_totals_basis: str | None = None,
    byte_totals: Mapping[str, int | None] | None = None,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "status": "validated" if inventory_valid else "blocked",
        "schema_valid": schema_valid,
        "inventory_valid": inventory_valid,
        "validation_code": validation_code,
        "budget_readiness": "not_evaluated",
        "remote_verification": "not_evaluated",
        "launch_authorized": False,
    }
    if schema_version is not None:
        report["schema_version"] = schema_version
    if byte_totals_basis is not None:
        report["byte_totals_basis"] = byte_totals_basis
    if byte_totals is not None:
        report.update(byte_totals)
    return report


_TRANSFER_BYTE_TOTAL_FIELDS = (
    "payload_bytes",
    "wire_bytes_estimated",
    "wire_bytes_observed",
)


def _transfer_inventory_directional_byte_totals(
    instance: Mapping[str, Any],
    schema_version: str,
) -> tuple[dict[str, int | None], str] | str:
    """Return exact declared totals only for the version with qualified fields.

    Schema v1.0's `byte_count` is deliberately not assigned a meaning here.
    Wire values in v1.1 describe all declared attempts, including partial and
    resumed transfers; retry/resumption counters are never added to bytes.
    """

    totals: dict[str, int | None] = {
        f"{direction}_{field}": None
        for direction in ("ingress", "egress")
        for field in _TRANSFER_BYTE_TOTAL_FIELDS
    }
    if schema_version == "1.0.0":
        return totals, "legacy_unqualified_v1_0"
    if schema_version != "1.1.0":
        return "byte_value_invalid"

    items = instance.get("transfer_items")
    if type(items) is not list:
        return "byte_value_invalid"
    maximum = _MAX_TRANSFER_INVENTORY_INTEGER

    for direction in ("ingress", "egress"):
        rows = [item for item in items if type(item) is dict and item.get("direction") == direction]
        if not rows:
            continue
        for field in _TRANSFER_BYTE_TOTAL_FIELDS:
            values: list[int] = []
            known = True
            for row in rows:
                value = row.get(field)
                if value is None:
                    known = False
                    break
                if type(value) is int:
                    integer = value
                elif isinstance(value, Decimal) and value.is_finite():
                    try:
                        if value != value.to_integral_value():
                            return "byte_value_invalid"
                        integer = int(value)
                    except (ArithmeticError, ValueError, OverflowError):
                        return "byte_value_invalid"
                else:
                    return "byte_value_invalid"
                if integer < 0 or integer > maximum:
                    return "byte_value_invalid"
                values.append(integer)
            if known:
                total = sum(values)
                if total > maximum:
                    return "aggregate_bytes_overflow"
                totals[f"{direction}_{field}"] = total

    return totals, "declared_v1_1"


def _ceil_positive_ratio(numerator: int, denominator: int) -> int:
    """Return the ceiling of a non-negative rational without rounding first."""

    return (numerator + denominator - 1) // denominator


def _bounded_inventory_integer(value: Any) -> int | None:
    """Read a schema-validated non-negative integer, preserving JSON decimals."""

    if value is None:
        return None
    if type(value) is int:
        integer = value
    elif isinstance(value, Decimal) and value.is_finite():
        try:
            if value != value.to_integral_value():
                return None
            integer = int(value)
        except (ArithmeticError, ValueError, OverflowError):
            return None
    else:
        return None
    if not 0 <= integer <= _MAX_TRANSFER_INVENTORY_INTEGER:
        return None
    return integer


def _bounded_inventory_decimal(value: Any, *, positive: bool = False) -> Decimal | None:
    """Convert a bounded schema number to an exact Decimal, never a float."""

    if type(value) is int:
        result = Decimal(value)
    elif isinstance(value, Decimal) and value.is_finite():
        result = value
    else:
        return None
    if result < 0 or (positive and result <= 0):
        return None
    return result


def _transfer_time_estimate_report(
    *,
    status: str,
    validation_code: str,
    schema_version: str | None = None,
    transfer_estimates: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build the narrowly scoped public report for local duration estimates."""

    report: dict[str, Any] = {
        "status": status,
        "calculation_scope": "submitted_rows_only",
        "budget_readiness": "not_evaluated",
        "launch_authorized": False,
        "validation_code": validation_code,
    }
    if schema_version is not None:
        report["schema_version"] = schema_version
    if transfer_estimates is not None:
        report["transfer_estimates"] = list(transfer_estimates)
    return report


def _transfer_inventory_invariant_error_code(instance: Mapping[str, Any]) -> str | None:
    items = instance.get("transfer_items")
    if type(items) is not list:
        return None
    seen_transfer_ids: set[str] = set()
    seen_stage_artifact_directions: set[tuple[str, str, str]] = set()
    for item in items:
        if type(item) is not dict:
            return "duplicate_identifier"
        transfer_id = item.get("transfer_id")
        stage_id = item.get("stage_id")
        artifact_id = item.get("artifact_id")
        direction = item.get("direction")
        if not all(type(value) is str for value in (transfer_id, stage_id, artifact_id, direction)):
            return "duplicate_identifier"
        identity = (stage_id, artifact_id, direction)
        if transfer_id in seen_transfer_ids or identity in seen_stage_artifact_directions:
            return "duplicate_identifier"
        seen_transfer_ids.add(transfer_id)
        seen_stage_artifact_directions.add(identity)
        candidate_methods = item.get("candidate_methods")
        chosen_method = item.get("chosen_method")
        if chosen_method is not None and (
            type(chosen_method) is not str
            or type(candidate_methods) is not list
            or chosen_method not in candidate_methods
        ):
            return "chosen_method_not_candidate"
    return None


def _reconciliation_match_status(left: Any, right: Any) -> str:
    """Compare safe identifier values without reflecting either value."""

    if type(left) is not str or not left or type(right) is not str or not right:
        return "not_evaluated"
    return "matched" if left == right else "mismatch"


def _reconciliation_decimal(value: Any, *, integer: bool = False) -> Decimal | None:
    """Return a bounded exact decimal for a JSON numeric declaration."""

    if type(value) is int:
        number = Decimal(value)
    elif isinstance(value, Decimal):
        number = value
    else:
        # Parsed JSON decimals are Decimal; bools and all caller supplied
        # non-JSON numeric objects are deliberately rejected.
        return None
    if not number.is_finite():
        return None
    parts = number.as_tuple()
    if (
        len(parts.digits) > _MAX_RECONCILIATION_DECIMAL_DIGITS
        or abs(parts.exponent) > _MAX_RECONCILIATION_DECIMAL_EXPONENT
        or (
            not number.is_zero()
            and abs(number.adjusted()) > _MAX_RECONCILIATION_ADJUSTED_EXPONENT
        )
        or (integer and number != number.to_integral_value())
    ):
        return None
    return number


def _reconciliation_numeric_match_status(left: Any, right: Any) -> str:
    """Compare bounded JSON numbers exactly without exposing either value."""

    left_number = _reconciliation_decimal(left)
    right_number = _reconciliation_decimal(right)
    if left_number is None or right_number is None:
        return "not_evaluated"
    return "matched" if left_number == right_number else "mismatch"


def _reconciliation_timestamp_instant(value: Any) -> tuple[datetime, str] | None:
    """Parse a bounded RFC3339 value without losing sub-microsecond precision."""

    if type(value) is not str or not value:
        return None
    normalized = value[:-1] + "+00:00" if value.endswith(("Z", "z")) else value
    match = re.fullmatch(
        r"([0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2})"
        r"(?:\.([0-9]+))?([+-][0-9]{2}:[0-9]{2})",
        normalized,
    )
    if match is None:
        return None
    from ..remote_media.preflight import _parse_timestamp

    try:
        whole_second_utc = _parse_timestamp(match.group(1) + match.group(3))
    except (OverflowError, ValueError):
        return None
    if whole_second_utc is None:
        return None
    # Keep arbitrary RFC3339 fractional precision instead of letting
    # datetime.fromisoformat truncate digits beyond Python's microseconds.
    fraction = (match.group(2) or "").rstrip("0")
    return whole_second_utc, fraction


def _reconciliation_timestamp_match_status(left: Any, right: Any) -> str:
    """Compare timestamp instants without reflecting either date string."""

    left_instant = _reconciliation_timestamp_instant(left)
    right_instant = _reconciliation_timestamp_instant(right)
    if left_instant is None or right_instant is None:
        return "not_evaluated"
    return "matched" if left_instant == right_instant else "mismatch"


def _reconciliation_decimal_ratio(value: Decimal) -> tuple[int, int]:
    """Convert a bounded Decimal exactly to a numerator/denominator pair."""

    sign, digits, exponent = value.as_tuple()
    coefficient = int("".join(str(digit) for digit in digits)) if digits else 0
    if exponent >= 0:
        numerator = coefficient * (10 ** exponent)
        denominator = 1
    else:
        numerator = coefficient
        denominator = 10 ** (-exponent)
    return (-numerator if sign else numerator), denominator


def _reconciliation_volume_status(
    *,
    inventory_wire_bytes: int | None,
    plan_volume_tb: Any,
    model_download_bytes: Any = None,
    include_model_download_bytes: bool = False,
) -> str:
    """Compare submitted declared wire bytes with a decimal-TB plan envelope."""

    if inventory_wire_bytes is None:
        return "not_evaluated"
    if type(inventory_wire_bytes) is not int or inventory_wire_bytes < 0:
        return "numeric_out_of_bounds"
    if plan_volume_tb is None:
        return "not_evaluated"
    volume_tb = _reconciliation_decimal(plan_volume_tb)
    if volume_tb is None or volume_tb < 0:
        return "numeric_out_of_bounds"
    model_bytes = 0
    if include_model_download_bytes:
        if model_download_bytes is None:
            return "not_evaluated"
        model_bytes_value = _reconciliation_decimal(model_download_bytes, integer=True)
        if model_bytes_value is None or model_bytes_value < 0:
            return "numeric_out_of_bounds"
        model_bytes = int(model_bytes_value)

    total_bytes = inventory_wire_bytes + model_bytes
    numerator, denominator = _reconciliation_decimal_ratio(volume_tb)
    return (
        "covered"
        if total_bytes * denominator <= numerator * 1_000_000_000_000
        else "not_covered"
    )


def _reconciliation_wire_bytes_delta(
    observed_total: int | None,
    estimated_total: int | None,
) -> tuple[int | None, str]:
    """Compare complete directional wire totals with exact signed arithmetic."""

    maximum = _MAX_TRANSFER_INVENTORY_INTEGER
    if (
        type(observed_total) is not int
        or type(estimated_total) is not int
        or not 0 <= observed_total <= maximum
        or not 0 <= estimated_total <= maximum
    ):
        return None, "not_evaluated"

    delta = observed_total - estimated_total
    if not -maximum <= delta <= maximum:
        return None, "not_evaluated"
    if delta > 0:
        return delta, "observed_above_estimate"
    if delta < 0:
        return delta, "observed_below_estimate"
    return delta, "matched"


def _remote_transfer_reconciliation_report(
    *,
    status: str,
    inventory_schema_valid: bool | None,
    plan_schema_valid: bool | None,
    validation_code: str | None = None,
    plan_id_status: str = "not_evaluated",
    provider_offer_quote_status: str = "not_evaluated",
    cost_plan_provider_quote_status: str = "not_evaluated",
    provider_id_binding_status: str | None = None,
    offer_id_binding_status: str | None = None,
    selected_host_ingress_speed_binding_status: str | None = None,
    selected_host_egress_speed_binding_status: str | None = None,
    quote_quoted_at_binding_status: str | None = None,
    quote_revalidated_at_binding_status: str | None = None,
    quote_valid_until_binding_status: str | None = None,
    plan_hard_cap_vs_inventory_cap_status: str | None = None,
    storage_rate_binding_status: str | None = None,
    storage_allocation_binding_status: str | None = None,
    storage_gb_hours_binding_status: str | None = None,
    storage_estimated_cost_binding_status: str | None = None,
    ingress_volume_status: str = "not_evaluated",
    egress_volume_status: str = "not_evaluated",
    ingress_wire_bytes_delta: int | None = None,
    ingress_wire_bytes_delta_status: str = "not_evaluated",
    egress_wire_bytes_delta: int | None = None,
    egress_wire_bytes_delta_status: str = "not_evaluated",
    transfer_item_quote_bindings: Sequence[Mapping[str, Any]] | None = None,
    provider_offer_ingress_rate_binding_status: str | None = None,
    provider_offer_egress_rate_binding_status: str | None = None,
    provider_offer_compute_rate_binding_status: str | None = None,
    transfer_item_rate_bindings: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "status": status,
        "inventory_schema_valid": inventory_schema_valid,
        "plan_schema_valid": plan_schema_valid,
        "plan_id_status": plan_id_status,
        "provider_offer_quote_status": provider_offer_quote_status,
        "cost_plan_provider_quote_status": cost_plan_provider_quote_status,
        "ingress_volume_status": ingress_volume_status,
        "egress_volume_status": egress_volume_status,
        "ingress_wire_bytes_delta": ingress_wire_bytes_delta,
        "ingress_wire_bytes_delta_status": ingress_wire_bytes_delta_status,
        "egress_wire_bytes_delta": egress_wire_bytes_delta,
        "egress_wire_bytes_delta_status": egress_wire_bytes_delta_status,
        "reconciliation_scope": "submitted_rows_only",
        "budget_readiness": "not_evaluated",
        "launch_authorized": False,
    }
    # These bindings were introduced for inventory v1.1. Omit them entirely
    # for v1.0 so its historical report shape remains unchanged.
    if provider_id_binding_status is not None:
        report["provider_id_binding_status"] = provider_id_binding_status
    if offer_id_binding_status is not None:
        report["offer_id_binding_status"] = offer_id_binding_status
    if selected_host_ingress_speed_binding_status is not None:
        report["selected_host_ingress_speed_binding_status"] = (
            selected_host_ingress_speed_binding_status
        )
    if selected_host_egress_speed_binding_status is not None:
        report["selected_host_egress_speed_binding_status"] = (
            selected_host_egress_speed_binding_status
        )
    if quote_quoted_at_binding_status is not None:
        report["quote_quoted_at_binding_status"] = quote_quoted_at_binding_status
    if quote_revalidated_at_binding_status is not None:
        report["quote_revalidated_at_binding_status"] = (
            quote_revalidated_at_binding_status
        )
    if quote_valid_until_binding_status is not None:
        report["quote_valid_until_binding_status"] = quote_valid_until_binding_status
    if plan_hard_cap_vs_inventory_cap_status is not None:
        report["plan_hard_cap_vs_inventory_cap_status"] = (
            plan_hard_cap_vs_inventory_cap_status
        )
    if storage_rate_binding_status is not None:
        report["storage_rate_binding_status"] = storage_rate_binding_status
    if storage_allocation_binding_status is not None:
        report["storage_allocation_binding_status"] = (
            storage_allocation_binding_status
        )
    if storage_gb_hours_binding_status is not None:
        report["storage_gb_hours_binding_status"] = storage_gb_hours_binding_status
    if storage_estimated_cost_binding_status is not None:
        report["storage_estimated_cost_binding_status"] = (
            storage_estimated_cost_binding_status
        )
    if validation_code is not None:
        report["validation_code"] = validation_code
    if transfer_item_quote_bindings is not None:
        report["transfer_item_quote_bindings"] = list(transfer_item_quote_bindings)
    if provider_offer_ingress_rate_binding_status is not None:
        report["provider_offer_ingress_rate_binding_status"] = (
            provider_offer_ingress_rate_binding_status
        )
    if provider_offer_egress_rate_binding_status is not None:
        report["provider_offer_egress_rate_binding_status"] = (
            provider_offer_egress_rate_binding_status
        )
    if provider_offer_compute_rate_binding_status is not None:
        report["provider_offer_compute_rate_binding_status"] = (
            provider_offer_compute_rate_binding_status
        )
    if transfer_item_rate_bindings is not None:
        report["transfer_item_rate_bindings"] = list(transfer_item_rate_bindings)
    return report


def _write_json_no_clobber(path: str | Path, value: Any) -> None:
    target = Path(path).expanduser()
    payload = canonical_json_bytes(value) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
    except Exception:
        target.unlink(missing_ok=True)
        raise
    finally:
        os.close(fd)


def _bounded_decimal_json_token(value: Decimal) -> str:
    if not value.is_finite():
        raise ValueError("Le snapshot contient un nombre JSON invalide.")
    _, digits, exponent = value.as_tuple()
    if len(digits) > 96 or not -96 <= exponent <= 96:
        raise ValueError("Le snapshot dépasse les bornes numériques autorisées.")
    if not value.is_zero() and not -64 <= value.adjusted() <= 64:
        raise ValueError("Le snapshot dépasse les bornes numériques autorisées.")
    token = "0" if value.is_zero() else format(value, "f")
    if len(token) > 512:
        raise ValueError("Le snapshot dépasse les bornes numériques autorisées.")
    return token


def _bounded_snapshot_json_bytes(value: Any) -> bytes:
    """Serialize strict JSON with exact Decimal number tokens and hard bounds."""

    item_count = 0

    def encode(item: Any, depth: int) -> str:
        nonlocal item_count
        item_count += 1
        if item_count > 100_000 or depth > 32:
            raise ValueError("Le snapshot dépasse les bornes de sérialisation autorisées.")
        if item is None:
            return "null"
        if item is True:
            return "true"
        if item is False:
            return "false"
        if type(item) is int:
            if item.bit_length() > 320:
                raise ValueError("Le snapshot dépasse les bornes numériques autorisées.")
            return str(item)
        if isinstance(item, Decimal):
            return _bounded_decimal_json_token(item)
        if isinstance(item, str):
            return json.dumps(item, ensure_ascii=True, separators=(",", ":"))
        if isinstance(item, Mapping):
            if any(not isinstance(key, str) for key in item):
                raise ValueError("Le snapshot contient une clé JSON invalide.")
            pairs = (
                f"{json.dumps(key, ensure_ascii=True)}:{encode(item[key], depth + 1)}"
                for key in sorted(item)
            )
            return "{" + ",".join(pairs) + "}"
        if isinstance(item, (list, tuple)):
            return "[" + ",".join(encode(child, depth + 1) for child in item) + "]"
        # In particular, binary floats and unknown objects are not accepted.
        raise ValueError("Le snapshot contient une valeur JSON non prise en charge.")

    try:
        payload = (encode(value, 0) + "\n").encode("utf-8", errors="strict")
    except (RecursionError, UnicodeError, ArithmeticError) as exc:
        raise ValueError("Le snapshot ne peut pas être sérialisé de façon sûre.") from exc
    if len(payload) > _MAX_JSON_BYTES:
        raise ValueError("Le snapshot dépasse la taille maximale autorisée.")
    return payload


def _transfer_inventory_json_bytes(value: Any) -> bytes:
    """Serialize an updated transfer inventory without reordering its fields."""

    item_count = 0

    def encode(item: Any, depth: int) -> str:
        nonlocal item_count
        item_count += 1
        if item_count > _MAX_TRANSFER_INVENTORY_NODES or depth > _MAX_TRANSFER_INVENTORY_DEPTH:
            raise ValueError("L’inventaire dépasse les bornes de sérialisation autorisées.")
        if item is None:
            return "null"
        if item is True:
            return "true"
        if item is False:
            return "false"
        if type(item) is int:
            if abs(item) > _MAX_TRANSFER_INVENTORY_INTEGER:
                raise ValueError("L’inventaire dépasse les bornes numériques autorisées.")
            return str(item)
        if isinstance(item, Decimal):
            return _bounded_decimal_json_token(item)
        if isinstance(item, str):
            return json.dumps(item, ensure_ascii=True, separators=(",", ":"))
        if type(item) is dict:
            if len(item) > _MAX_TRANSFER_INVENTORY_OBJECT_PROPERTIES or any(
                type(key) is not str for key in item
            ):
                raise ValueError("L’inventaire contient un objet JSON invalide.")
            pairs = (
                f"{json.dumps(key, ensure_ascii=True)}:{encode(child, depth + 1)}"
                for key, child in item.items()
            )
            return "{" + ",".join(pairs) + "}"
        if type(item) is list:
            if len(item) > _MAX_TRANSFER_INVENTORY_ARRAY_ITEMS:
                raise ValueError("L’inventaire contient une collection trop grande.")
            return "[" + ",".join(encode(child, depth + 1) for child in item) + "]"
        raise ValueError("L’inventaire contient une valeur JSON non prise en charge.")

    try:
        payload = (encode(value, 0) + "\n").encode("utf-8", errors="strict")
    except (RecursionError, UnicodeError, ArithmeticError) as exc:
        raise ValueError("L’inventaire ne peut pas être sérialisé de façon sûre.") from exc
    if len(payload) > _MAX_JSON_BYTES:
        raise ValueError("L’inventaire dépasse la taille maximale autorisée.")
    return payload


def _write_snapshot_no_clobber(path: str | Path, payload: bytes) -> None:
    """Atomically publish a complete local JSON file without replacing a name.

    A same-directory temporary is fully written and synced before an atomic
    hard-link publishes the final name. Before publication, cleanup checks the
    temporary inode immediately before unlinking it; this is best-effort and
    does not eliminate a concurrent same-UID rename race. Failures after
    publication preserve the complete destination; an orphan temporary may
    remain if cleanup was interrupted or could not be synced.
    """

    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or not hasattr(os, "link"):
        raise RuntimeError("La création sécurisée du snapshot est indisponible.")
    if (
        os.open not in os.supports_dir_fd
        or os.stat not in os.supports_dir_fd
        or os.unlink not in os.supports_dir_fd
        or os.link not in os.supports_dir_fd
        or os.link not in os.supports_follow_symlinks
    ):
        raise RuntimeError("La création sécurisée du snapshot est indisponible.")
    try:
        candidate = Path(path).expanduser()
        raw_path = os.fspath(candidate)
        if not raw_path or "\x00" in raw_path or "\\" in raw_path or "//" in raw_path:
            raise ValueError("Le chemin du snapshot est invalide.")
        absolute = candidate.is_absolute()
        parts = candidate.parts[1:] if absolute else candidate.parts
        if not parts or any(part in {"", ".", ".."} for part in parts):
            raise ValueError("Le chemin du snapshot est invalide.")
        parent_parts, filename = parts[:-1], parts[-1]
        if filename in {"", ".", ".."}:
            raise ValueError("Le chemin du snapshot est invalide.")
    except (OSError, RuntimeError, TypeError) as exc:
        raise ValueError("Le chemin du snapshot est invalide.") from exc

    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | _CLOEXEC
    parent_fd = -1
    temporary_fd = -1
    temporary_name: str | None = None
    temporary_identity: tuple[int, int] | None = None
    temporary_created = False
    published = False

    def same_inode(name: str, expected: tuple[int, int]) -> bool:
        try:
            current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
            return stat.S_ISREG(current.st_mode) and (current.st_dev, current.st_ino) == expected
        except OSError:
            return False

    def remove_owned_temporary() -> None:
        if (
            parent_fd < 0
            or temporary_name is None
            or temporary_identity is None
            or not same_inode(temporary_name, temporary_identity)
        ):
            return
        os.unlink(temporary_name, dir_fd=parent_fd)
        try:
            os.fsync(parent_fd)
        except OSError:
            pass

    try:
        parent_fd = os.open(candidate.anchor if absolute else ".", directory_flags)
        for component in parent_parts:
            next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
            if not stat.S_ISDIR(os.fstat(next_fd).st_mode):
                os.close(next_fd)
                raise ValueError("Le chemin du snapshot contient un parent invalide.")
            os.close(parent_fd)
            parent_fd = next_fd
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | _CLOEXEC
        for _ in range(8):
            candidate_name = f".owow-snapshot-{secrets.token_hex(16)}.tmp"
            try:
                temporary_fd = os.open(candidate_name, flags, 0o600, dir_fd=parent_fd)
            except FileExistsError:
                continue
            temporary_name = candidate_name
            temporary_created = True
            break
        if temporary_fd < 0 or temporary_name is None:
            raise RuntimeError("Impossible de réserver un temporaire local sûr.")

        opened_stat = os.fstat(temporary_fd)
        temporary_identity = (opened_stat.st_dev, opened_stat.st_ino)
        if not stat.S_ISREG(opened_stat.st_mode):
            raise ValueError("Le temporaire du snapshot n’est pas régulier.")
        view = memoryview(payload)
        offset = 0
        while offset < len(view):
            written = os.write(temporary_fd, view[offset:])
            if written <= 0:
                raise OSError("Écriture locale incomplète.")
            offset += written
        os.fsync(temporary_fd)

        if temporary_identity is None or not same_inode(temporary_name, temporary_identity):
            raise RuntimeError("Le temporaire du snapshot a changé pendant sa préparation.")
        try:
            os.link(
                temporary_name,
                filename,
                src_dir_fd=parent_fd,
                dst_dir_fd=parent_fd,
                follow_symlinks=False,
            )
            published = True
        except OSError:
            # Account for an unusual error reported after the filesystem has
            # already installed the link; never clean up its complete target.
            if temporary_identity is not None and same_inode(filename, temporary_identity):
                published = True
            raise

        final_stat = os.stat(filename, dir_fd=parent_fd, follow_symlinks=False)
        temporary_stat = os.stat(temporary_name, dir_fd=parent_fd, follow_symlinks=False)
        if (
            temporary_identity is None
            or not stat.S_ISREG(final_stat.st_mode)
            or not stat.S_ISREG(temporary_stat.st_mode)
            or (final_stat.st_dev, final_stat.st_ino) != temporary_identity
            or (temporary_stat.st_dev, temporary_stat.st_ino) != temporary_identity
        ):
            raise RuntimeError("La publication du snapshot n’a pas conservé son identité.")

        # Persist the final directory entry before removing the temporary name.
        os.fsync(parent_fd)
        remove_owned_temporary()
        temporary_created = False
        os.fsync(parent_fd)
    except Exception as exc:
        # After publication, keep the complete target and any remaining temp:
        # a failed directory sync means a crash may still need either entry.
        if temporary_created and not published:
            try:
                remove_owned_temporary()
            except OSError:
                pass
        if isinstance(exc, (ValueError, RuntimeError)):
            raise
        if isinstance(exc, FileExistsError):
            raise
        raise ValueError("Impossible de créer le snapshot local sans écrasement.") from None
    finally:
        try:
            if temporary_fd >= 0:
                os.close(temporary_fd)
        finally:
            if parent_fd >= 0:
                os.close(parent_fd)


def _create_export_directory(output_dir: str | Path) -> tuple[int, int, str, tuple[int, int]]:
    """Create a new export directory without following existing symlinks.

    Existing parent directories are opened one component at a time with
    ``O_NOFOLLOW``. Missing parents are created with owner-only permissions.
    The final component is created with ``mkdirat`` semantics, so a preexisting
    file, directory, or symlink is never replaced.
    """

    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or os.open not in os.supports_dir_fd:
        raise ValueError("La création sécurisée du dossier d’export n’est pas prise en charge sur ce système.")
    try:
        raw_path = os.fspath(output_dir)
        if not isinstance(raw_path, str) or not raw_path or "\x00" in raw_path or "\\" in raw_path:
            raise ValueError("Chemin de dossier d’export invalide.")
        requested = Path(raw_path).expanduser()
        absolute = requested.is_absolute()
        components = requested.parts[1:] if absolute else requested.parts
        if not components or components[-1] in {"", ".", ".."}:
            raise ValueError("Le chemin du dossier d’export est invalide.")
    except (OSError, RuntimeError, TypeError) as exc:
        raise ValueError("Le chemin du dossier d’export est invalide.") from exc

    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | _CLOEXEC
    current_fd = -1
    target_fd = -1
    target_created = False
    target_identity: tuple[int, int] | None = None
    target_name = components[-1]
    try:
        current_fd = os.open(requested.anchor if absolute else ".", directory_flags)
        for component in components[:-1]:
            if component == ".":
                continue
            if component == "..":
                next_fd = os.open("..", directory_flags, dir_fd=current_fd)
                os.close(current_fd)
                current_fd = next_fd
                continue
            if component == "":
                raise ValueError("Le chemin du dossier d’export contient un composant ambigu.")
            try:
                next_fd = os.open(component, directory_flags, dir_fd=current_fd)
            except FileNotFoundError:
                try:
                    os.mkdir(component, 0o700, dir_fd=current_fd)
                except FileExistsError:
                    pass
                next_fd = os.open(component, directory_flags, dir_fd=current_fd)
            if not stat.S_ISDIR(os.fstat(next_fd).st_mode):
                os.close(next_fd)
                raise ValueError("Un parent du dossier d’export n’est pas un dossier régulier.")
            os.close(current_fd)
            current_fd = next_fd

        os.mkdir(target_name, 0o700, dir_fd=current_fd)
        target_created = True
        created_stat = os.stat(target_name, dir_fd=current_fd, follow_symlinks=False)
        if not stat.S_ISDIR(created_stat.st_mode):
            raise ValueError("Le dossier d’export créé n’est pas un dossier régulier.")
        target_identity = (created_stat.st_dev, created_stat.st_ino)
        target_fd = os.open(target_name, directory_flags, dir_fd=current_fd)
        opened_stat = os.fstat(target_fd)
        if not stat.S_ISDIR(opened_stat.st_mode) or (opened_stat.st_dev, opened_stat.st_ino) != target_identity:
            raise ValueError("Le dossier d’export a changé pendant sa création.")
        return current_fd, target_fd, target_name, target_identity
    except Exception as exc:
        if target_created:
            try:
                current = os.stat(target_name, dir_fd=current_fd, follow_symlinks=False)
                if (
                    stat.S_ISDIR(current.st_mode)
                    and target_identity is not None
                    and (current.st_dev, current.st_ino) == target_identity
                ):
                    os.rmdir(target_name, dir_fd=current_fd)
            except OSError:
                pass
        if target_fd >= 0:
            os.close(target_fd)
        if current_fd >= 0:
            os.close(current_fd)
        if isinstance(exc, ValueError):
            raise
        raise ValueError("Le dossier d’export est déjà présent ou inaccessible par un chemin sûr.") from exc


class OperatorService:
    """Explicit local control plane over the project store and graph runtime."""

    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).expanduser().resolve()
        self.store = ProjectStore(self.project_dir)

    def _manifest_paths(self, extra: Iterable[str | Path] = ()) -> tuple[Path, ...]:
        candidates: list[Path] = []
        for directory in (self.project_dir / "adapters", self.project_dir / ".owow" / "adapters"):
            if directory.is_dir():
                candidates.append(directory)
        candidates.extend(Path(item).expanduser() for item in extra)
        return tuple(candidates)

    @contextmanager
    def _explicit_plugin_import_root(self, manifest_path: str | Path):
        """Expose a local package root only during an explicit inspect/activation command."""

        root = str(Path(manifest_path).expanduser().resolve().parent)
        already_present = root in sys.path
        if not already_present:
            sys.path.insert(0, root)
        try:
            yield
        finally:
            if not already_present:
                try:
                    sys.path.remove(root)
                except ValueError:
                    pass

    def _registry(
        self,
        extra_manifests: Iterable[str | Path] = (),
    ) -> tuple[TransformRegistry, AdapterRegistry]:
        transforms = TransformRegistry()
        adapters = AdapterRegistry(transforms)
        register_native_text_adapters(adapters)
        paths = self._manifest_paths(extra_manifests)
        if paths:
            for manifest in discover_adapter_manifests(paths):
                if adapters.get(manifest.adapter_id, manifest.version) is not None:
                    raise AdapterManifestError(
                        f"Le manifeste {manifest.adapter_id}@{manifest.version} est déclaré plusieurs fois."
                    )
                adapters.register_manifest(manifest)
        return transforms, adapters

    def initialize_project(
        self,
        *,
        project_id: str | None = None,
        title: str | None = None,
    ) -> dict[str, Any]:
        """Create a fresh local project without touching pre-existing state."""

        resolved_project_id = _project_id_from_basename(self.project_dir.name) if project_id is None else project_id
        if not isinstance(resolved_project_id, str) or not _PROJECT_ID_RE.fullmatch(resolved_project_id):
            raise ValueError("Identifiant de projet invalide.")
        if title is None:
            resolved_title = _project_title_from_basename(self.project_dir.name)
        elif isinstance(title, str):
            resolved_title = unicodedata.normalize("NFC", title.strip())
            if (
                not resolved_title
                or len(resolved_title) > 240
                or any(unicodedata.category(character).startswith("C") for character in resolved_title)
            ):
                raise ValueError("Titre de projet invalide.")
        else:
            raise ValueError("Titre de projet invalide.")

        manifest = {
            "schema_version": "1.0.0",
            "project_id": resolved_project_id,
            "title": resolved_title,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "artifact_ids": [],
            "desired_outputs": [],
            "human_input_policy": {
                "default_locked": True,
                "overwrite_mode": "never",
                "unlock_requires_explicit_action": True,
            },
            "resource_policy": {
                "allow_network": False,
                "allow_gpu": False,
                "max_external_cost_minor_units": 0,
            },
        }
        self.store.initialize_new(manifest)
        return {
            "status": "initialized",
            "project_id": resolved_project_id,
            "manifest_name": "project-manifest.json",
        }

    def discover(self) -> dict[str, Any]:
        """Report registry inventory without loading plugins or opening content."""

        transforms, adapters = self._registry()
        artifacts = self.store.list_artifacts(include_stale=True)
        formats = sorted({format_id for manifest in adapters.all() for format_id in manifest.formats})
        return {
            "status": "ready",
            "project_id": self.store.load_manifest()["project_id"],
            "artifacts": [
                {
                    "artifact_id": item.get("artifact_id"),
                    "kind": item.get("kind"),
                    "media_type": item.get("media_type"),
                    "format": item.get("format"),
                    "size_bytes": item.get("size_bytes"),
                    "sha256": item.get("sha256"),
                    "owner": item.get("owner"),
                    "locked": item.get("locked"),
                    "stale": self.store.artifact_is_stale(str(item["artifact_id"])),
                    "provenance": {
                        key: value
                        for key, value in item.get("provenance", {}).items()
                        if key in {"origin", "source_artifact_ids", "transform_run_id", "content_hash_algorithm"}
                    },
                }
                for item in artifacts
            ],
            "plugins": [manifest.to_dict() for manifest in adapters.all()],
            "formats": [adapters.inspect_format(format_id).to_dict() for format_id in formats],
            "registered_contracts": [
                contract.to_dict() for contract in transforms.all()
            ],
        }

    def add_artifact(
        self,
        relative_path: str,
        *,
        artifact_id: str,
        kind: str = "opaque_file",
        media_type: str = "application/octet-stream",
        format: str = "binary",
    ) -> dict[str, Any]:
        """Register an existing in-project file as a protected human artifact.

        Path validation, stable bounded hashing, and persistence are delegated
        to the storage API. The operator report intentionally omits the local
        URI and arbitrary metadata.
        """

        if not isinstance(artifact_id, str) or not _ARTIFACT_ID_RE.fullmatch(artifact_id):
            raise ValueError("Identifiant d'artefact invalide.")
        for field, value, maximum in (
            ("kind", kind, 160),
            ("media_type", media_type, 200),
            ("format", format, 80),
        ):
            if (
                not isinstance(value, str)
                or not value
                or len(value) > maximum
                or not _REPORT_LABEL_RE.fullmatch(value)
            ):
                raise ValueError(f"Métadonnée d'artefact invalide : {field}.")

        artifact = self.store.register_human_file(
            relative_path,
            artifact_id=artifact_id,
            kind=kind,
            media_type=media_type,
            format=format,
        )
        provenance = artifact.get("provenance", {})
        safe_provenance = {
            key: provenance[key]
            for key in ("origin", "content_hash_algorithm")
            if key in provenance
        }
        return {
            "status": "registered",
            "artifact_id": artifact["artifact_id"],
            "kind": artifact["kind"],
            "media_type": artifact["media_type"],
            "format": artifact["format"],
            "size_bytes": artifact["size_bytes"],
            "sha256": artifact["sha256"],
            "owner": artifact["owner"],
            "locked": artifact["locked"],
            "overwrite_policy": artifact["overwrite_policy"],
            "provenance": safe_provenance,
        }

    def import_artifact(
        self,
        source_path: str | Path,
        copy_to: str,
        *,
        artifact_id: str,
        kind: str = "opaque_file",
        media_type: str = "application/octet-stream",
        format: str = "binary",
    ) -> dict[str, Any]:
        """Copy an external local file into this project as protected input.

        The storage layer validates both paths, copies the source into a new
        project-local file, verifies its stability, and registers the immutable
        human artifact. The operator report deliberately omits both source and
        destination paths, including the private source URI in provenance.
        """

        if not isinstance(artifact_id, str) or not _ARTIFACT_ID_RE.fullmatch(artifact_id):
            raise ValueError("Identifiant d'artefact invalide.")
        for field, value, maximum in (
            ("kind", kind, 160),
            ("media_type", media_type, 200),
            ("format", format, 80),
        ):
            if (
                not isinstance(value, str)
                or not value
                or len(value) > maximum
                or not _REPORT_LABEL_RE.fullmatch(value)
            ):
                raise ValueError(f"Métadonnée d'artefact invalide : {field}.")

        artifact = self.store.import_human_file(
            source_path,
            copy_to,
            artifact_id=artifact_id,
            kind=kind,
            media_type=media_type,
            format=format,
        )
        provenance = artifact.get("provenance", {})
        safe_provenance = {
            key: provenance[key]
            for key in ("origin", "content_hash_algorithm")
            if key in provenance
        }
        return {
            "status": "imported",
            "artifact_id": artifact["artifact_id"],
            "kind": artifact["kind"],
            "media_type": artifact["media_type"],
            "format": artifact["format"],
            "size_bytes": artifact["size_bytes"],
            "sha256": artifact["sha256"],
            "owner": artifact["owner"],
            "locked": artifact["locked"],
            "overwrite_policy": artifact["overwrite_policy"],
            "provenance": safe_provenance,
        }

    def inspect_plugin(self, manifest_path: str | Path) -> dict[str, Any]:
        manifest = load_adapter_manifest(manifest_path)
        _, adapters = self._registry((manifest_path,))
        with self._explicit_plugin_import_root(manifest_path):
            fingerprint = adapters.activation_fingerprint(manifest.adapter_id, manifest.version)
        return {"status": "consent_required", "plugin": manifest.to_dict(), "fingerprint": fingerprint}

    def activate_plugin(self, manifest_path: str | Path, consent_digest: str) -> dict[str, Any]:
        manifest = load_adapter_manifest(manifest_path)
        _, adapters = self._registry((manifest_path,))
        with self._explicit_plugin_import_root(manifest_path):
            activation = adapters.activate_plugin_explicitly(
                manifest.adapter_id,
                manifest.version,
                consent_digest=consent_digest,
            )
        return {
            "status": "activated_for_this_process",
            "activation": activation,
            "lifecycle": "process_local; bindings end when this command exits",
        }

    def plan(
        self,
        source_ids: Sequence[str],
        target_value: Mapping[str, Any],
        *,
        resource_policy: Mapping[str, Any] | None = None,
        output_path: str | Path | None = None,
    ) -> dict[str, Any]:
        transforms, _ = self._registry()
        sources = []
        for artifact_id in source_ids:
            artifact = self.store.get_artifact(artifact_id)
            if artifact is None:
                raise ValueError(f"Artefact source inconnu : {artifact_id}.")
            sources.append(artifact)
        manifest = self.store.load_manifest()
        policy = (
            ResourcePolicy.from_dict(resource_policy)
            if resource_policy is not None
            else ResourcePolicy.from_manifest(manifest)
        )
        result = TransformationPlanner(transforms).plan(
            sources,
            ArtifactTarget.from_dict(target_value),
            resource_policy=policy,
        )
        plan = result.to_dict()
        report = {"status": result.status, "plan": plan, "plan_sha256": sha256_json(plan)}
        if output_path is not None:
            _write_json_no_clobber(output_path, plan)
            report["plan_written"] = True
        return report

    def preflight_remote_plan(
        self,
        plan_path: str | Path,
        max_quote_age_seconds: int,
        max_total_usd: Decimal | None = None,
    ) -> dict[str, Any]:
        """Check a local remote-media plan without changing it or contacting a provider."""

        def blocked(code: str) -> dict[str, Any]:
            return {
                "status": "blocked",
                "checks_passed": [],
                "blocker_codes": [code],
                "recalculated_costs_usd": {},
                "launch_performed": False,
                "provider_quote_fetched": False,
            }

        try:
            plan = _read_json(plan_path, maximum=_MAX_PLAN_BYTES, reject_nonfinite=True)
        except Exception:
            return blocked("plan_json_unreadable")
        try:
            from ..remote_media.preflight import preflight_plan

            return preflight_plan(plan, max_quote_age_seconds, max_total_usd)
        except Exception:
            return blocked("preflight_unavailable")

    @staticmethod
    def archive_remote_stage(
        plan_path: str | Path,
        stage_id: str,
        source_dir: str | Path,
        inventory_path: str | Path,
        workspace_root: str | Path,
        project_dir: str | Path,
        max_total_bytes: int,
    ) -> dict[str, Any]:
        """Import one verified stage locally without opening the project store."""
        from ..remote_media.archive import archive_remote_stage

        return archive_remote_stage(
            plan_path=plan_path,
            stage_id=stage_id,
            source_dir=source_dir,
            inventory_path=inventory_path,
            workspace_root=workspace_root,
            project_dir=project_dir,
            max_total_bytes=max_total_bytes,
        )

    @staticmethod
    def validate_remote_transfer_inventory(inventory_path: str | Path) -> dict[str, Any]:
        """Validate only the local JSON structure of a transfer inventory.

        Paths declared inside the inventory are data and are never opened,
        resolved, measured, or hashed by this command. Budget readiness and
        remote verification remain explicitly unevaluated.
        """

        try:
            inventory = _read_json(
                inventory_path,
                maximum=_MAX_JSON_BYTES,
                reject_nonfinite=True,
            )
        except Exception:
            return _transfer_inventory_validation_report(None, False, "input_invalid")

        try:
            _validate_transfer_inventory_bounds(inventory)
        except Exception:
            return _transfer_inventory_validation_report(None, False, "limits_exceeded")

        declared_schema_version = (
            inventory.get("schema_version")
            if type(inventory) is dict and type(inventory.get("schema_version")) is str
            else None
        )
        schema_by_version = {
            "1.0.0": "remote-media-transfer-inventory.schema.json",
            "1.1.0": "remote-media-transfer-inventory-v1.1.schema.json",
        }
        schema_name = schema_by_version.get(declared_schema_version)
        if schema_name is None:
            return _transfer_inventory_validation_report(
                False, False, "schema_invalid"
            )
        schema_version = declared_schema_version

        try:
            from ..remote_media.schema_validation import validate_local_schema_instance

            schema_valid = validate_local_schema_instance(
                schema_name,
                inventory,
            )
        except Exception:
            return _transfer_inventory_validation_report(
                None, False, "schema_validator_unavailable", schema_version=schema_version
            )

        if schema_valid is not True:
            return _transfer_inventory_validation_report(
                False, False, "schema_invalid", schema_version=schema_version
            )
        if not isinstance(inventory, Mapping):
            return _transfer_inventory_validation_report(
                False, False, "schema_invalid", schema_version=schema_version
            )
        invariant_error = _transfer_inventory_invariant_error_code(inventory)
        if invariant_error is not None:
            return _transfer_inventory_validation_report(
                True, False, invariant_error, schema_version=schema_version
            )
        byte_totals_result = _transfer_inventory_directional_byte_totals(inventory, schema_version)
        if isinstance(byte_totals_result, str):
            return _transfer_inventory_validation_report(
                True, False, byte_totals_result, schema_version=schema_version
            )
        byte_totals, byte_totals_basis = byte_totals_result
        return _transfer_inventory_validation_report(
            True,
            True,
            "schema_valid",
            schema_version=schema_version,
            byte_totals_basis=byte_totals_basis,
            byte_totals=byte_totals,
        )

    @staticmethod
    def estimate_remote_transfer_times(
        inventory_path: str | Path,
        *,
        output_inventory_path: str | Path | None = None,
    ) -> dict[str, Any]:
        """Estimate conservative transfer durations from a local inventory.

        Only the existing local inventory schemas are accepted. Version 1.0
        remains recognizable, but its unqualified ``byte_count`` is never
        interpreted. Version 1.1 calculations use only the operator-declared
        wire-byte estimate, declared directional speed, and margin. This is a
        calculation report, not a readiness or launch decision. A v1.1 row is
        estimated only when its quote ID and directional speed match the
        selected-offer snapshot; this checks internal consistency, not
        freshness or live provider values. An optional v1.1 output inventory
        is a full local copy with only the two derived estimate fields changed.
        """

        try:
            inventory = _read_json(
                inventory_path,
                maximum=_MAX_JSON_BYTES,
                reject_nonfinite=True,
            )
        except Exception:
            return _transfer_time_estimate_report(
                status="blocked", validation_code="input_invalid"
            )

        try:
            _validate_transfer_inventory_bounds(inventory)
        except Exception:
            return _transfer_time_estimate_report(
                status="blocked", validation_code="limits_exceeded"
            )

        schema_version = (
            inventory.get("schema_version")
            if type(inventory) is dict and type(inventory.get("schema_version")) is str
            else None
        )
        schema_name = {
            "1.0.0": "remote-media-transfer-inventory.schema.json",
            "1.1.0": "remote-media-transfer-inventory-v1.1.schema.json",
        }.get(schema_version)
        if schema_name is None:
            return _transfer_time_estimate_report(
                status="blocked", validation_code="schema_invalid"
            )

        try:
            from ..remote_media.schema_validation import validate_local_schema_instance

            schema_valid = validate_local_schema_instance(schema_name, inventory)
        except Exception:
            return _transfer_time_estimate_report(
                status="blocked",
                schema_version=schema_version,
                validation_code="schema_validator_unavailable",
            )
        if schema_valid is not True or not isinstance(inventory, Mapping):
            return _transfer_time_estimate_report(
                status="blocked",
                schema_version=schema_version,
                validation_code="schema_invalid",
            )

        invariant_error = _transfer_inventory_invariant_error_code(inventory)
        if invariant_error is not None:
            return _transfer_time_estimate_report(
                status="blocked",
                schema_version=schema_version,
                validation_code=invariant_error,
            )

        if output_inventory_path is not None and schema_version != "1.1.0":
            raise ValueError("La sortie d’inventaire exige un inventaire v1.1 valide.")

        output_inventory = deepcopy(inventory) if output_inventory_path is not None else None

        transfer_items = inventory.get("transfer_items")
        if type(transfer_items) is not list:
            return _transfer_time_estimate_report(
                status="blocked",
                schema_version=schema_version,
                validation_code="schema_invalid",
            )

        estimates: list[dict[str, Any]] = []
        maximum_duration = _MAX_TRANSFER_ESTIMATED_SECONDS
        offer_snapshot = inventory.get("selected_offer_snapshot")
        offer_snapshot_quote_id = (
            offer_snapshot.get("quote_id")
            if isinstance(offer_snapshot, Mapping)
            else None
        )
        offer_snapshot_speeds = (
            offer_snapshot.get("declared_speed_mbps")
            if isinstance(offer_snapshot, Mapping)
            else None
        )
        for item_index, item in enumerate(transfer_items, start=1):
            # Closed schema validation above ensures this exact local shape.
            direction = item["direction"]
            ideal_seconds: int | None = None
            margined_seconds: int | None = None
            ideal_status = "not_evaluated"
            margined_status = "not_evaluated"

            if schema_version == "1.1.0":
                offer_quote_binding_status = _reconciliation_match_status(
                    item.get("offer_quote_id"),
                    offer_snapshot_quote_id,
                )
                wire_bytes = _bounded_inventory_integer(item.get("wire_bytes_estimated"))
                speed = _bounded_inventory_decimal(
                    item.get("declared_direction_speed_mbps"), positive=True
                )
                snapshot_speed = (
                    _bounded_inventory_decimal(
                        offer_snapshot_speeds.get(direction), positive=True
                    )
                    if isinstance(offer_snapshot_speeds, Mapping)
                    else None
                )
                direction_speed_binding_status = "not_evaluated"
                if speed is not None and snapshot_speed is not None:
                    direction_speed_binding_status = (
                        "matched" if speed == snapshot_speed else "mismatch"
                    )
                estimate = item.get("estimate")
                margin = (
                    _bounded_inventory_decimal(estimate.get("margin_percent"))
                    if isinstance(estimate, Mapping)
                    else None
                )

                bindings_match = (
                    offer_quote_binding_status == "matched"
                    and direction_speed_binding_status == "matched"
                )
                if bindings_match and wire_bytes is not None and speed is not None:
                    speed_numerator, speed_denominator = speed.as_integer_ratio()
                    ideal_numerator = wire_bytes * 8 * speed_denominator
                    ideal_denominator = speed_numerator * 1_000_000
                    ideal_result = _ceil_positive_ratio(ideal_numerator, ideal_denominator)
                    if ideal_result > maximum_duration:
                        return _transfer_time_estimate_report(
                            status="blocked",
                            schema_version=schema_version,
                            validation_code="duration_out_of_bounds",
                        )
                    ideal_seconds = ideal_result
                    ideal_status = "estimated"

                    if margin is not None:
                        margin_numerator, margin_denominator = margin.as_integer_ratio()
                        margined_numerator = ideal_numerator * (
                            100 * margin_denominator + margin_numerator
                        )
                        margined_denominator = (
                            ideal_denominator * 100 * margin_denominator
                        )
                        margined_result = _ceil_positive_ratio(
                            margined_numerator, margined_denominator
                        )
                        if margined_result > maximum_duration:
                            return _transfer_time_estimate_report(
                                status="blocked",
                                schema_version=schema_version,
                                validation_code="duration_out_of_bounds",
                            )
                        margined_seconds = margined_result
                        margined_status = "estimated"

            estimates.append(
                {
                    "item_index": item_index,
                    "direction": direction,
                    "ideal_seconds_ceiling": ideal_seconds,
                    "ideal_seconds_status": ideal_status,
                    "estimated_seconds_with_margin_ceiling": margined_seconds,
                    "estimated_seconds_with_margin_status": margined_status,
                    **(
                        {
                            "offer_quote_binding_status": offer_quote_binding_status,
                            "direction_speed_binding_status": direction_speed_binding_status,
                        }
                        if schema_version == "1.1.0"
                        else {}
                    ),
                }
            )
            if output_inventory is not None:
                output_estimate = output_inventory["transfer_items"][item_index - 1]["estimate"]
                # Always overwrite both fields. Missing or null inputs above
                # and unverified offer bindings deliberately clear any stale
                # estimate already in the file.
                output_estimate["ideal_seconds"] = ideal_seconds
                output_estimate["estimated_seconds_with_margin"] = margined_seconds

        report = _transfer_time_estimate_report(
            status="validated",
            schema_version=schema_version,
            validation_code="calculation_report",
            transfer_estimates=estimates,
        )
        if output_inventory is not None:
            try:
                from ..remote_media.schema_validation import validate_local_schema_instance

                output_is_valid = validate_local_schema_instance(
                    "remote-media-transfer-inventory-v1.1.schema.json", output_inventory
                )
            except Exception:
                raise RuntimeError("La validation locale de l’inventaire de sortie est indisponible.") from None
            if output_is_valid is not True:
                raise RuntimeError("L’inventaire calculé ne respecte pas son schéma local.")
            payload = _transfer_inventory_json_bytes(output_inventory)
            _write_snapshot_no_clobber(output_inventory_path, payload)
        return report

    @staticmethod
    def reconcile_remote_transfer_inventory(
        inventory_path: str | Path,
        plan_path: str | Path,
    ) -> dict[str, Any]:
        """Compare submitted inventory declarations with one local job plan.

        Only the two explicitly supplied JSON documents are read. Paths inside
        the inventory remain inert strings and are never opened or inspected.
        The result is not a completeness, billing, provider, or launch check.
        """

        try:
            inventory = _read_json(
                inventory_path,
                maximum=_MAX_JSON_BYTES,
                reject_nonfinite=True,
            )
            plan = _read_json(
                plan_path,
                maximum=_MAX_PLAN_BYTES,
                reject_nonfinite=True,
            )
        except Exception:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=None,
                plan_schema_valid=None,
                validation_code="input_invalid",
            )

        try:
            _validate_transfer_inventory_bounds(inventory)
            _validate_reconciliation_plan_bounds(plan)
        except _ReconciliationNumericBoundsError:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=None,
                plan_schema_valid=None,
                validation_code="numeric_out_of_bounds",
            )
        except Exception:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=None,
                plan_schema_valid=None,
                validation_code="limits_exceeded",
            )

        inventory_version = (
            inventory.get("schema_version")
            if type(inventory) is dict and type(inventory.get("schema_version")) is str
            else None
        )
        inventory_schema_name = {
            "1.0.0": "remote-media-transfer-inventory.schema.json",
            "1.1.0": "remote-media-transfer-inventory-v1.1.schema.json",
        }.get(inventory_version)
        if inventory_schema_name is None:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=False,
                plan_schema_valid=None,
                validation_code="schema_invalid",
            )

        try:
            from ..remote_media.schema_validation import validate_local_schema_instance

            inventory_schema_valid = validate_local_schema_instance(
                inventory_schema_name,
                inventory,
            )
            plan_schema_valid = validate_local_schema_instance(
                "remote-media-job-plan.schema.json",
                plan,
            )
        except Exception:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=None,
                plan_schema_valid=None,
                validation_code="schema_validator_unavailable",
            )

        if inventory_schema_valid is not True or plan_schema_valid is not True:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=inventory_schema_valid is True,
                plan_schema_valid=plan_schema_valid is True,
                validation_code="schema_invalid",
            )
        if not isinstance(inventory, Mapping):
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=False,
                plan_schema_valid=True,
                validation_code="schema_invalid",
            )

        invariant_error = _transfer_inventory_invariant_error_code(inventory)
        if invariant_error is not None:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=True,
                plan_schema_valid=True,
                validation_code=invariant_error,
            )

        inventory_snapshot = inventory.get("selected_offer_snapshot")
        provider_offer = plan.get("provider_offer")
        cost_plan = plan.get("cost_plan")
        volumes = cost_plan.get("volumes") if isinstance(cost_plan, Mapping) else None
        inventory_quote_id = (
            inventory_snapshot.get("quote_id")
            if isinstance(inventory_snapshot, Mapping)
            else None
        )
        provider_offer_quote_id = (
            provider_offer.get("quote_id") if isinstance(provider_offer, Mapping) else None
        )
        cost_plan_quote_id = cost_plan.get("provider_quote_id") if isinstance(cost_plan, Mapping) else None
        inventory_provider_id = (
            inventory_snapshot.get("provider_id")
            if isinstance(inventory_snapshot, Mapping)
            else None
        )
        inventory_offer_id = (
            inventory_snapshot.get("offer_id")
            if isinstance(inventory_snapshot, Mapping)
            else None
        )
        provider_offer_provider_id = (
            provider_offer.get("provider_id") if isinstance(provider_offer, Mapping) else None
        )
        provider_offer_offer_id = (
            provider_offer.get("offer_id") if isinstance(provider_offer, Mapping) else None
        )
        declared_speeds = (
            inventory_snapshot.get("declared_speed_mbps")
            if isinstance(inventory_snapshot, Mapping)
            else None
        )
        resources = plan.get("resources")
        selected_host = (
            resources.get("selected_host")
            if isinstance(resources, Mapping)
            else None
        )

        plan_id_status = _reconciliation_match_status(inventory.get("plan_id"), plan.get("plan_id"))
        provider_offer_quote_status = _reconciliation_match_status(
            inventory_quote_id,
            provider_offer_quote_id,
        )
        cost_plan_provider_quote_status = _reconciliation_match_status(
            inventory_quote_id,
            cost_plan_quote_id,
        )
        provider_id_binding_status: str | None = None
        offer_id_binding_status: str | None = None
        selected_host_ingress_speed_binding_status: str | None = None
        selected_host_egress_speed_binding_status: str | None = None
        quote_quoted_at_binding_status: str | None = None
        quote_revalidated_at_binding_status: str | None = None
        quote_valid_until_binding_status: str | None = None
        plan_hard_cap_vs_inventory_cap_status: str | None = None
        storage_rate_binding_status: str | None = None
        storage_allocation_binding_status: str | None = None
        storage_gb_hours_binding_status: str | None = None
        storage_estimated_cost_binding_status: str | None = None

        transfer_item_quote_bindings: list[dict[str, Any]] | None = None
        direction_quote_bindings: dict[str, list[str]] = {
            "ingress": [],
            "egress": [],
        }
        if inventory_version == "1.1.0":
            provider_id_binding_status = _reconciliation_match_status(
                inventory_provider_id,
                provider_offer_provider_id,
            )
            offer_id_binding_status = _reconciliation_match_status(
                inventory_offer_id,
                provider_offer_offer_id,
            )
            selected_host_ingress_speed_binding_status = (
                _reconciliation_numeric_match_status(
                    declared_speeds.get("ingress")
                    if isinstance(declared_speeds, Mapping)
                    else None,
                    selected_host.get("ingress_mbps")
                    if isinstance(selected_host, Mapping)
                    else None,
                )
            )
            selected_host_egress_speed_binding_status = (
                _reconciliation_numeric_match_status(
                    declared_speeds.get("egress")
                    if isinstance(declared_speeds, Mapping)
                    else None,
                    selected_host.get("egress_mbps")
                    if isinstance(selected_host, Mapping)
                    else None,
                )
            )
            quote_quoted_at_binding_status = _reconciliation_timestamp_match_status(
                inventory_snapshot.get("quoted_at_utc")
                if isinstance(inventory_snapshot, Mapping)
                else None,
                provider_offer.get("quoted_at")
                if isinstance(provider_offer, Mapping)
                else None,
            )
            quote_revalidated_at_binding_status = _reconciliation_timestamp_match_status(
                inventory_snapshot.get("revalidated_at_utc")
                if isinstance(inventory_snapshot, Mapping)
                else None,
                provider_offer.get("revalidated_at")
                if isinstance(provider_offer, Mapping)
                else None,
            )
            quote_valid_until_binding_status = _reconciliation_timestamp_match_status(
                inventory_snapshot.get("valid_until_utc")
                if isinstance(inventory_snapshot, Mapping)
                else None,
                provider_offer.get("valid_until")
                if isinstance(provider_offer, Mapping)
                else None,
            )
            inventory_hard_cap = _reconciliation_decimal(
                inventory.get("cumulative_hard_cap_usd")
            )
            plan_hard_cap = _reconciliation_decimal(
                cost_plan.get("hard_cap_usd")
                if isinstance(cost_plan, Mapping)
                else None
            )
            if inventory_hard_cap is None or plan_hard_cap is None:
                plan_hard_cap_vs_inventory_cap_status = "not_evaluated"
            elif plan_hard_cap <= inventory_hard_cap:
                plan_hard_cap_vs_inventory_cap_status = "within_cap"
            else:
                plan_hard_cap_vs_inventory_cap_status = "exceeds_cap"

            inventory_rates = (
                inventory_snapshot.get("rates_usd")
                if isinstance(inventory_snapshot, Mapping)
                else None
            )
            provider_rates = (
                provider_offer.get("rates")
                if isinstance(provider_offer, Mapping)
                else None
            )
            storage_window = inventory.get("storage_window")
            plan_storage = (
                cost_plan.get("storage") if isinstance(cost_plan, Mapping) else None
            )
            plan_line_items = (
                cost_plan.get("line_items_usd")
                if isinstance(cost_plan, Mapping)
                else None
            )
            storage_rate_binding_status = _reconciliation_numeric_match_status(
                inventory_rates.get("storage_usd_per_gb_hour")
                if isinstance(inventory_rates, Mapping)
                else None,
                provider_rates.get("storage_usd_per_gb_hour")
                if isinstance(provider_rates, Mapping)
                else None,
            )
            storage_allocation_binding_status = _reconciliation_numeric_match_status(
                storage_window.get("allocation_gb")
                if isinstance(storage_window, Mapping)
                else None,
                plan_storage.get("allocation_gb")
                if isinstance(plan_storage, Mapping)
                else None,
            )
            storage_gb_hours_binding_status = _reconciliation_numeric_match_status(
                storage_window.get("estimated_gb_hours")
                if isinstance(storage_window, Mapping)
                else None,
                plan_storage.get("gb_hours")
                if isinstance(plan_storage, Mapping)
                else None,
            )
            storage_estimated_cost_binding_status = (
                _reconciliation_numeric_match_status(
                    storage_window.get("estimated_storage_usd")
                    if isinstance(storage_window, Mapping)
                    else None,
                    plan_line_items.get("storage")
                    if isinstance(plan_line_items, Mapping)
                    else None,
                )
            )
            items = inventory.get("transfer_items")
            if type(items) is not list:
                return _remote_transfer_reconciliation_report(
                    status="blocked",
                    inventory_schema_valid=True,
                    plan_schema_valid=True,
                    validation_code="schema_invalid",
                    plan_id_status=plan_id_status,
                    provider_offer_quote_status=provider_offer_quote_status,
                    cost_plan_provider_quote_status=cost_plan_provider_quote_status,
                    provider_id_binding_status=provider_id_binding_status,
                    offer_id_binding_status=offer_id_binding_status,
                    selected_host_ingress_speed_binding_status=(
                        selected_host_ingress_speed_binding_status
                    ),
                    selected_host_egress_speed_binding_status=(
                        selected_host_egress_speed_binding_status
                    ),
                    quote_quoted_at_binding_status=quote_quoted_at_binding_status,
                    quote_revalidated_at_binding_status=(
                        quote_revalidated_at_binding_status
                    ),
                    quote_valid_until_binding_status=quote_valid_until_binding_status,
                    plan_hard_cap_vs_inventory_cap_status=(
                        plan_hard_cap_vs_inventory_cap_status
                    ),
                    storage_rate_binding_status=storage_rate_binding_status,
                    storage_allocation_binding_status=storage_allocation_binding_status,
                    storage_gb_hours_binding_status=storage_gb_hours_binding_status,
                    storage_estimated_cost_binding_status=(
                        storage_estimated_cost_binding_status
                    ),
                )
            transfer_item_quote_bindings = []
            for item_index, item in enumerate(items, start=1):
                direction = item["direction"]
                quote_binding_status = _reconciliation_match_status(
                    item.get("offer_quote_id"),
                    inventory_quote_id,
                )
                direction_quote_bindings[direction].append(quote_binding_status)
                transfer_item_quote_bindings.append(
                    {
                        "item_index": item_index,
                        "direction": direction,
                        "offer_quote_binding_status": quote_binding_status,
                    }
                )

        provider_offer_ingress_rate_binding_status: str | None = None
        provider_offer_egress_rate_binding_status: str | None = None
        provider_offer_compute_rate_binding_status: str | None = None
        transfer_item_rate_bindings: list[dict[str, Any]] | None = None
        if inventory_version == "1.1.0":
            inventory_rates = (
                inventory_snapshot.get("rates_usd")
                if isinstance(inventory_snapshot, Mapping)
                else None
            )
            provider_rates = (
                provider_offer.get("rates")
                if isinstance(provider_offer, Mapping)
                else None
            )
            if not isinstance(inventory_rates, Mapping):
                inventory_rates = {}
            if not isinstance(provider_rates, Mapping):
                provider_rates = {}
            provider_offer_ingress_rate_binding_status = (
                _reconciliation_numeric_match_status(
                    inventory_rates.get("ingress_usd_per_tb"),
                    provider_rates.get("ingress_usd_per_tb"),
                )
            )
            provider_offer_egress_rate_binding_status = (
                _reconciliation_numeric_match_status(
                    inventory_rates.get("egress_usd_per_tb"),
                    provider_rates.get("egress_usd_per_tb"),
                )
            )
            provider_offer_compute_rate_binding_status = (
                _reconciliation_numeric_match_status(
                    inventory_rates.get("compute_instance_usd_per_hour"),
                    provider_rates.get("compute_instance_usd_per_hour"),
                )
            )
            transfer_item_rate_bindings = []
            for item_index, item in enumerate(inventory["transfer_items"], start=1):
                direction = item["direction"]
                snapshot_rate = inventory_rates.get(f"{direction}_usd_per_tb")
                transfer_item_rate_bindings.append(
                    {
                        "item_index": item_index,
                        "direction": direction,
                        "applicable_rate_binding_status": (
                            _reconciliation_numeric_match_status(
                                item.get("applicable_rate_usd_per_tb"),
                                snapshot_rate,
                            )
                        ),
                    }
                )

        ingress_volume_status = "not_evaluated"
        egress_volume_status = "not_evaluated"
        ingress_wire_bytes_delta: int | None = None
        ingress_wire_bytes_delta_status = "not_evaluated"
        egress_wire_bytes_delta: int | None = None
        egress_wire_bytes_delta_status = "not_evaluated"
        bindings_match = all(
            value == "matched"
            for value in (
                plan_id_status,
                provider_offer_quote_status,
                cost_plan_provider_quote_status,
                provider_id_binding_status,
                offer_id_binding_status,
            )
        )
        if inventory_version == "1.1.0" and bindings_match:
            plan_volumes = volumes if isinstance(volumes, Mapping) else {}
            for direction in ("ingress", "egress"):
                submitted_bindings = direction_quote_bindings[direction]
                if not submitted_bindings or any(
                    binding != "matched" for binding in submitted_bindings
                ):
                    continue
                direction_inventory = dict(inventory)
                direction_inventory["transfer_items"] = [
                    item
                    for item in inventory["transfer_items"]
                    if item["direction"] == direction
                ]
                byte_totals_result = _transfer_inventory_directional_byte_totals(
                    direction_inventory,
                    "1.1.0",
                )
                if isinstance(byte_totals_result, str):
                    return _remote_transfer_reconciliation_report(
                        status="blocked",
                        inventory_schema_valid=True,
                        plan_schema_valid=True,
                        validation_code=byte_totals_result,
                        plan_id_status=plan_id_status,
                        provider_offer_quote_status=provider_offer_quote_status,
                        cost_plan_provider_quote_status=cost_plan_provider_quote_status,
                        provider_id_binding_status=provider_id_binding_status,
                        offer_id_binding_status=offer_id_binding_status,
                        selected_host_ingress_speed_binding_status=(
                            selected_host_ingress_speed_binding_status
                        ),
                        selected_host_egress_speed_binding_status=(
                            selected_host_egress_speed_binding_status
                        ),
                        quote_quoted_at_binding_status=quote_quoted_at_binding_status,
                        quote_revalidated_at_binding_status=(
                            quote_revalidated_at_binding_status
                        ),
                        quote_valid_until_binding_status=quote_valid_until_binding_status,
                        plan_hard_cap_vs_inventory_cap_status=(
                            plan_hard_cap_vs_inventory_cap_status
                        ),
                        storage_rate_binding_status=storage_rate_binding_status,
                        storage_allocation_binding_status=storage_allocation_binding_status,
                        storage_gb_hours_binding_status=storage_gb_hours_binding_status,
                        storage_estimated_cost_binding_status=(
                            storage_estimated_cost_binding_status
                        ),
                        ingress_volume_status=ingress_volume_status,
                        egress_volume_status=egress_volume_status,
                        ingress_wire_bytes_delta=ingress_wire_bytes_delta,
                        ingress_wire_bytes_delta_status=ingress_wire_bytes_delta_status,
                        egress_wire_bytes_delta=egress_wire_bytes_delta,
                        egress_wire_bytes_delta_status=egress_wire_bytes_delta_status,
                        transfer_item_quote_bindings=transfer_item_quote_bindings,
                        provider_offer_ingress_rate_binding_status=(
                            provider_offer_ingress_rate_binding_status
                        ),
                        provider_offer_egress_rate_binding_status=(
                            provider_offer_egress_rate_binding_status
                        ),
                        provider_offer_compute_rate_binding_status=(
                            provider_offer_compute_rate_binding_status
                        ),
                        transfer_item_rate_bindings=transfer_item_rate_bindings,
                    )
                byte_totals, _ = byte_totals_result
                if direction == "ingress":
                    ingress_wire_bytes_delta, ingress_wire_bytes_delta_status = _reconciliation_wire_bytes_delta(
                        byte_totals.get("ingress_wire_bytes_observed"),
                        byte_totals.get("ingress_wire_bytes_estimated"),
                    )
                    ingress_volume_status = _reconciliation_volume_status(
                        inventory_wire_bytes=byte_totals.get("ingress_wire_bytes_estimated"),
                        plan_volume_tb=plan_volumes.get("ingress_tb"),
                        model_download_bytes=plan_volumes.get("model_download_bytes"),
                        include_model_download_bytes=True,
                    )
                else:
                    egress_wire_bytes_delta, egress_wire_bytes_delta_status = _reconciliation_wire_bytes_delta(
                        byte_totals.get("egress_wire_bytes_observed"),
                        byte_totals.get("egress_wire_bytes_estimated"),
                    )
                    egress_volume_status = _reconciliation_volume_status(
                        inventory_wire_bytes=byte_totals.get("egress_wire_bytes_estimated"),
                        plan_volume_tb=plan_volumes.get("egress_tb"),
                    )

        if "numeric_out_of_bounds" in {ingress_volume_status, egress_volume_status}:
            return _remote_transfer_reconciliation_report(
                status="blocked",
                inventory_schema_valid=True,
                plan_schema_valid=True,
                validation_code="numeric_out_of_bounds",
                plan_id_status=plan_id_status,
                provider_offer_quote_status=provider_offer_quote_status,
                cost_plan_provider_quote_status=cost_plan_provider_quote_status,
                provider_id_binding_status=provider_id_binding_status,
                offer_id_binding_status=offer_id_binding_status,
                selected_host_ingress_speed_binding_status=(
                    selected_host_ingress_speed_binding_status
                ),
                selected_host_egress_speed_binding_status=(
                    selected_host_egress_speed_binding_status
                ),
                quote_quoted_at_binding_status=quote_quoted_at_binding_status,
                quote_revalidated_at_binding_status=quote_revalidated_at_binding_status,
                quote_valid_until_binding_status=quote_valid_until_binding_status,
                plan_hard_cap_vs_inventory_cap_status=(
                    plan_hard_cap_vs_inventory_cap_status
                ),
                storage_rate_binding_status=storage_rate_binding_status,
                storage_allocation_binding_status=storage_allocation_binding_status,
                storage_gb_hours_binding_status=storage_gb_hours_binding_status,
                storage_estimated_cost_binding_status=(
                    storage_estimated_cost_binding_status
                ),
                ingress_volume_status=(
                    ingress_volume_status
                    if ingress_volume_status != "numeric_out_of_bounds"
                    else "not_evaluated"
                ),
                egress_volume_status=(
                    egress_volume_status
                    if egress_volume_status != "numeric_out_of_bounds"
                    else "not_evaluated"
                ),
                ingress_wire_bytes_delta=ingress_wire_bytes_delta,
                ingress_wire_bytes_delta_status=ingress_wire_bytes_delta_status,
                egress_wire_bytes_delta=egress_wire_bytes_delta,
                egress_wire_bytes_delta_status=egress_wire_bytes_delta_status,
                transfer_item_quote_bindings=transfer_item_quote_bindings,
                provider_offer_ingress_rate_binding_status=(
                    provider_offer_ingress_rate_binding_status
                ),
                provider_offer_egress_rate_binding_status=(
                    provider_offer_egress_rate_binding_status
                ),
                provider_offer_compute_rate_binding_status=(
                    provider_offer_compute_rate_binding_status
                ),
                transfer_item_rate_bindings=transfer_item_rate_bindings,
            )

        return _remote_transfer_reconciliation_report(
            status="validated",
            inventory_schema_valid=True,
            plan_schema_valid=True,
            plan_id_status=plan_id_status,
            provider_offer_quote_status=provider_offer_quote_status,
            cost_plan_provider_quote_status=cost_plan_provider_quote_status,
            provider_id_binding_status=provider_id_binding_status,
            offer_id_binding_status=offer_id_binding_status,
            selected_host_ingress_speed_binding_status=(
                selected_host_ingress_speed_binding_status
            ),
            selected_host_egress_speed_binding_status=(
                selected_host_egress_speed_binding_status
            ),
            quote_quoted_at_binding_status=quote_quoted_at_binding_status,
            quote_revalidated_at_binding_status=quote_revalidated_at_binding_status,
            quote_valid_until_binding_status=quote_valid_until_binding_status,
            plan_hard_cap_vs_inventory_cap_status=(
                plan_hard_cap_vs_inventory_cap_status
            ),
            storage_rate_binding_status=storage_rate_binding_status,
            storage_allocation_binding_status=storage_allocation_binding_status,
            storage_gb_hours_binding_status=storage_gb_hours_binding_status,
            storage_estimated_cost_binding_status=(
                storage_estimated_cost_binding_status
            ),
            ingress_volume_status=ingress_volume_status,
            egress_volume_status=egress_volume_status,
            ingress_wire_bytes_delta=ingress_wire_bytes_delta,
            ingress_wire_bytes_delta_status=ingress_wire_bytes_delta_status,
            egress_wire_bytes_delta=egress_wire_bytes_delta,
            egress_wire_bytes_delta_status=egress_wire_bytes_delta_status,
            transfer_item_quote_bindings=transfer_item_quote_bindings,
            provider_offer_ingress_rate_binding_status=(
                provider_offer_ingress_rate_binding_status
            ),
            provider_offer_egress_rate_binding_status=(
                provider_offer_egress_rate_binding_status
            ),
            provider_offer_compute_rate_binding_status=(
                provider_offer_compute_rate_binding_status
            ),
            transfer_item_rate_bindings=transfer_item_rate_bindings,
        )

    @staticmethod
    def create_remote_budget_guard_snapshot(
        plan_path: str | Path,
        observation_path: str | Path,
        policy_path: str | Path,
        output_path: str | Path,
        max_total_usd: Decimal | None = None,
    ) -> dict[str, Any]:
        """Compose and archive one local J54 snapshot without provider effects."""

        plan = _read_json(plan_path, maximum=_MAX_PLAN_BYTES, reject_nonfinite=True)
        observation = _read_json(observation_path, maximum=_MAX_JSON_BYTES, reject_nonfinite=True)
        policy = _read_json(policy_path, maximum=_MAX_JSON_BYTES, reject_nonfinite=True)
        if not isinstance(plan, Mapping) or not isinstance(observation, Mapping) or not isinstance(policy, Mapping):
            raise ValueError("Les entrées locales du snapshot sont invalides.")

        max_quote_age_seconds = policy.get("max_quote_age_seconds")
        try:
            from ..remote_media.preflight import PREFLIGHT_BLOCKER_CODES, preflight_plan

            preflight_report = preflight_plan(plan, max_quote_age_seconds, max_total_usd)
        except Exception:
            raise RuntimeError("Le prévol local est indisponible.") from None

        if (
            not isinstance(preflight_report, Mapping)
            or not isinstance(preflight_report.get("checks_passed"), (list, tuple))
            or "json_schema" not in preflight_report["checks_passed"]
            or preflight_report.get("status") not in {"ready_for_operator_review", "blocked"}
            or preflight_report.get("launch_performed") is not False
            or preflight_report.get("provider_quote_fetched") is not False
        ):
            # Missing json_schema means malformed input or unavailable/invalid
            # local validation infrastructure, never an archivable decision.
            raise RuntimeError("Le prévol local ne permet pas de créer un snapshot.")

        raw_blocker_codes = preflight_report.get("blocker_codes")
        if (
            not isinstance(raw_blocker_codes, (list, tuple))
            or any(not isinstance(code, str) or code not in PREFLIGHT_BLOCKER_CODES for code in raw_blocker_codes)
        ):
            raise RuntimeError("Le rapport local de prévol est invalide.")

        recalculated_costs = preflight_report.get("recalculated_costs_usd")
        if not isinstance(recalculated_costs, Mapping):
            raise RuntimeError("Le rapport local de prévol est invalide.")
        projected_costs: dict[str, str] = {}
        for key, amount in recalculated_costs.items():
            if (
                not isinstance(key, str)
                or key not in _REMOTE_PREFLIGHT_COST_KEYS
                or not isinstance(amount, str)
                or len(amount) > 128
                or not re.fullmatch(r"(?:0|[1-9][0-9]{0,63})(?:\.[0-9]{1,64})?", amount)
            ):
                raise RuntimeError("Le rapport local de prévol est invalide.")
            projected_costs[key] = amount

        try:
            offer = plan["provider_offer"]
            resources = plan["resources"]
            selected_host = resources["selected_host"]
            cost_plan = plan["cost_plan"]
            storage = cost_plan["storage"]
            external_review = cost_plan.get("external_cost_review")
            if external_review is not None:
                if (
                    not isinstance(external_review, Mapping)
                    or set(external_review) != {"reviewed", "unbounded_costs_remain"}
                    or any(
                        value is not None and type(value) is not bool
                        for value in external_review.values()
                    )
                ):
                    raise ValueError("Invalid external charge review projection.")
                projected_review = {
                    "reviewed": external_review["reviewed"],
                    "unbounded_costs_remain": external_review["unbounded_costs_remain"],
                }
            else:
                projected_review = None

            raw_charges = cost_plan.get("additional_charges", [])
            if not isinstance(raw_charges, list):
                raise ValueError("Invalid external charge projection.")
            projected_charges: list[dict[str, Any]] = []
            for row in raw_charges:
                if not isinstance(row, Mapping) or set(row) != {"charge_id", "category", "amount_usd", "coverage"}:
                    raise ValueError("Invalid external charge projection.")
                charge_id = row.get("charge_id")
                category = row.get("category")
                coverage = row.get("coverage")
                amount = row.get("amount_usd")
                amount_text = None if amount is None else _remote_charge_amount_text(amount)
                if (
                    not isinstance(charge_id, str) or not _REMOTE_CHARGE_ID_RE.fullmatch(charge_id)
                    or not isinstance(category, str) or not _REMOTE_CHARGE_CATEGORY_RE.fullmatch(category)
                    or coverage not in _REMOTE_CHARGE_COVERAGE
                    or (amount is not None and amount_text is None)
                ):
                    raise ValueError("Invalid external charge projection.")
                projected_charges.append({
                    "charge_id": charge_id,
                    "category": category,
                    "amount_usd": amount_text,
                    "coverage": coverage,
                })

            quote_snapshot = {
                "provider_id": offer["provider_id"],
                "offer_id": offer["offer_id"],
                "quote_id": offer["quote_id"],
                "quote_status": offer["quote_status"],
                "currency": offer["currency"],
                "quoted_at": offer["quoted_at"],
                "revalidated_at": offer["revalidated_at"],
                "valid_until": offer["valid_until"],
                "rates": {
                    key: offer["rates"][key]
                    for key in (
                        "compute_instance_usd_per_hour", "storage_usd_per_gb_hour",
                        "ingress_usd_per_tb", "egress_usd_per_tb",
                    )
                },
                "resources": {
                    "storage_allocation_gb": storage["allocation_gb"],
                    "ingress_mbps": selected_host["ingress_mbps"],
                    "egress_mbps": selected_host["egress_mbps"],
                },
            }
            snapshot = {
                "schema_version": "1.1.0",
                "preflight_report": {
                    "status": preflight_report["status"],
                    "launch_performed": False,
                    "provider_quote_fetched": False,
                    "recalculated_costs_usd": projected_costs,
                    "external_cost_review": projected_review,
                    "additional_charges": projected_charges,
                },
                "preflight_binding": {
                    "plan_id": plan["plan_id"],
                    "quote_id": offer["quote_id"],
                },
                "quote_snapshot": quote_snapshot,
                "observation": observation,
                "policy": policy,
            }
        except Exception:
            raise ValueError("Les champs locaux requis pour le snapshot sont invalides.") from None

        from ..remote_media.schema_validation import (
            SchemaValidationUnavailable,
            validate_local_schema_instance,
        )

        try:
            valid_snapshot = validate_local_schema_instance(
                "remote-media-session-budget-guard.schema.json", snapshot
            )
        except SchemaValidationUnavailable:
            raise RuntimeError("La validation locale du snapshot est indisponible.") from None
        except Exception:
            raise RuntimeError("La validation locale du snapshot est indisponible.") from None
        if not valid_snapshot:
            raise ValueError("Les entrées ne permettent pas de créer un snapshot valide.")

        payload = _bounded_snapshot_json_bytes(snapshot)
        _write_snapshot_no_clobber(output_path, payload)
        result = {
            "status": "created",
            "preflight_status": preflight_report["status"],
            "schema_version": "1.1.0",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "output_written": True,
        }
        if max_total_usd is not None:
            result["blocker_codes"] = list(raw_blocker_codes)
        return result

    @staticmethod
    def evaluate_remote_budget_guard(snapshot_path: str | Path) -> dict[str, Any]:
        """Evaluate one bounded local snapshot without project or provider effects."""
        snapshot = _read_json(snapshot_path, maximum=_MAX_JSON_BYTES, reject_nonfinite=True)
        from ..remote_media.schema_validation import validate_local_schema_instance
        from ..remote_media.guard import evaluate_session_budget_guard

        snapshot_is_valid = validate_local_schema_instance(
            "remote-media-session-budget-guard.schema.json", snapshot
        )
        # A readable JSON document that fails the input schema remains a
        # blocked guard decision (exit 1), not a parse/read error (exit 2).
        # Calling the pure guard with an invalid sentinel yields its generic,
        # allowlisted `snapshot_invalid` report without echoing input data.
        result = evaluate_session_budget_guard(snapshot if snapshot_is_valid else None)
        return {"schema_version": "1.1.0", **result}

    @staticmethod
    def validate_remote_budget_guard_report(report: Mapping[str, Any]) -> None:
        """Fail closed unless the sanitized J55 report matches its packaged schema."""
        from ..remote_media.schema_validation import validate_local_schema_instance

        if not validate_local_schema_instance(
            "remote-media-session-budget-guard-report.schema.json", report
        ):
            raise RuntimeError("Le rapport local est invalide.")

    @staticmethod
    def write_local_report_no_clobber(report_path: str | Path, report: Mapping[str, Any]) -> None:
        """Write a sanitized local report to a new file without replacing existing content."""
        _write_json_no_clobber(report_path, report)

    def execute(
        self,
        plan_path: str | Path,
        *,
        approvals: Iterable[str] = (),
        plugin_activation: tuple[str | Path, str] | None = None,
        plugin_activations: Sequence[tuple[str | Path, str]] = (),
        resume: bool = False,
    ) -> dict[str, Any]:
        plan = _read_json(plan_path, maximum=_MAX_PLAN_BYTES)
        if not isinstance(plan, Mapping):
            raise ValueError("Le plan JSON doit être un objet.")
        try:
            # Reject over-budget plans before registry discovery can import or
            # activate an explicitly requested plugin. RuntimeEngine repeats
            # this validation for callers that bypass OperatorService.
            _preflight_json_plan_input(plan)
        except Exception as exc:
            raise ValueError(
                "Le plan JSON est invalide ou dépasse les limites autorisées."
            ) from exc
        approval_snapshot = _snapshot_approval_iterable(approvals)
        policy = ResourcePolicy.from_manifest(self.store.load_manifest())
        request = ExecutionRequest(
            plan=plan,
            approvals=approval_snapshot,
            resume=resume,
            resource_policy=policy,
        )
        activations = tuple(plugin_activations) + ((plugin_activation,) if plugin_activation else ())
        manifests = tuple(item[0] for item in activations)
        transforms, adapters = self._registry(manifests)
        activate_for_run = bool(activations) and plan.get("status") == "ready"
        if activate_for_run:
            with ExitStack() as stack:
                for manifest_path, consent_digest in activations:
                    stack.enter_context(self._explicit_plugin_import_root(manifest_path))
                    manifest = load_adapter_manifest(manifest_path)
                    adapters.activate_plugin_explicitly(
                        manifest.adapter_id,
                        manifest.version,
                        consent_digest=consent_digest,
                    )
                engine = RuntimeEngine(self.store, transforms, adapters)
                result = engine.execute(request)
        else:
            engine = RuntimeEngine(self.store, transforms, adapters)
            result = engine.execute(request)
        return result.to_dict()

    def request_pause(self, plan_sha256: str) -> dict[str, Any]:
        if not _SHA256_RE.fullmatch(plan_sha256):
            raise ValueError("Le plan_sha256 doit être un SHA-256 hexadécimal.")
        request = getattr(self.store, "request_plan_pause", None)
        if not callable(request):
            raise RuntimeError("Le store ne prend pas en charge les pauses coopératives.")
        saved = request(plan_sha256)
        return {"status": "pause_requested", "plan_sha256": plan_sha256, "requested": saved}

    def approve(self, digest: str, decision: bool) -> dict[str, Any]:
        if not _SHA256_RE.fullmatch(digest):
            raise ValueError("Le digest d'approbation doit être un SHA-256 hexadécimal.")
        matches: list[tuple[str, str]] = []
        for run in self.store.list_runs():
            if not isinstance(run, Mapping) or run.get("status") != "planned":
                continue
            run_id = run.get("run_id")
            if not isinstance(run_id, str) or not run_id:
                continue
            events = self.store.list_run_events(run_id)
            required = [
                event for event in events
                if isinstance(event, Mapping)
                and event.get("event_type", event.get("type")) == "approval.required"
                and isinstance(event.get("details"), Mapping)
                and event["details"].get("approval_digest") == digest
            ]
            decisions = [
                event for event in events
                if isinstance(event, Mapping)
                and event.get("event_type", event.get("type")) in {
                    "approved", "denied", "approval.approved", "approval.denied",
                }
                and isinstance(event.get("details"), Mapping)
                and event["details"].get("approval_digest") == digest
            ]
            if len(required) == 1 and not decisions:
                approval_id = required[0]["details"].get("approval_id")
                if isinstance(approval_id, str) and approval_id:
                    matches.append((run_id, approval_id))
        if len(matches) != 1:
            raise ValueError("Le digest doit désigner exactement une approbation en attente.")
        run_id, approval_id = matches[0]
        current_run = self.store.get_run(run_id)
        if not isinstance(current_run, Mapping) or current_run.get("status") != "planned":
            raise ValueError("Le run n'est plus en attente d'approbation.")
        event_type = "approved" if decision else "denied"
        self.store.append_run_event(
            run_id,
            event_type,
            {"approval_id": approval_id, "approval_digest": digest},
            event_id=f"{approval_id}:{event_type}",
        )
        return {
            "status": "approved" if decision else "denied",
            "decision": "approve" if decision else "deny",
            "approval_digest": digest,
            "run_id": run_id,
        }

    def export_artifact(self, artifact_id: str, output_path: str | Path) -> dict[str, Any]:
        artifact = self.store.get_artifact(artifact_id)
        if artifact is None or self.store.artifact_is_stale(artifact_id):
            raise ValueError("L'artefact demandé est absent ou périmé.")
        verified_sha256 = self.store.verify_artifact(artifact_id)
        if not isinstance(verified_sha256, str) or not _SHA256_RE.fullmatch(verified_sha256):
            raise ValueError("Le contenu de l'artefact ne possède pas de hash local vérifiable.")
        target = Path(output_path).expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(target, flags, 0o600)
        digest = hashlib.sha256()
        size = 0
        try:
            with os.fdopen(fd, "wb", closefd=False) as output:
                with self.store.open_artifact_reader(artifact_id, max_read_bytes=_CHUNK_BYTES) as source:
                    while block := source.read(_CHUNK_BYTES):
                        size += len(block)
                        digest.update(block)
                        output.write(block)
                output.flush()
                os.fsync(output.fileno())
            if digest.hexdigest() != verified_sha256 or size != artifact.get("size_bytes"):
                raise ValueError("Le hash exporté ne correspond pas au hash vérifié du registre.")
        except Exception:
            target.unlink(missing_ok=True)
            raise
        finally:
            os.close(fd)
        return {
            "status": "exported",
            "artifact_id": artifact_id,
            "output_written": True,
            "size_bytes": size,
            "sha256": verified_sha256,
        }

    def export_run(self, run_id: str, output_dir: str | Path) -> dict[str, Any]:
        """Export every verified output of one successful transform run.

        The destination directory is created exclusively after all run records
        and artifacts pass preflight. Files are created relative to an open
        directory descriptor with no-clobber flags; on failure, only names
        created by this call are unlinked. Parent directories created while
        resolving the destination may remain empty after a failure.
        """

        if not isinstance(run_id, str) or not _ARTIFACT_ID_RE.fullmatch(run_id):
            raise ValueError("Identifiant de run invalide.")
        run = self.store.get_run(run_id)
        if not isinstance(run, Mapping) or run.get("run_id") != run_id:
            raise ValueError("Le run demandé est absent.")
        run_status = run.get("status")
        if not isinstance(run_status, str) or run_status not in {"succeeded", "skipped_cache"}:
            raise ValueError("Seuls les runs réussis ou réutilisés du cache peuvent être exportés.")
        raw_output_ids = run.get("output_artifact_ids")
        if (
            not isinstance(raw_output_ids, (list, tuple))
            or not raw_output_ids
            or any(not isinstance(item, str) or not _ARTIFACT_ID_RE.fullmatch(item) for item in raw_output_ids)
            or len(set(raw_output_ids)) != len(raw_output_ids)
        ):
            raise ValueError("Le run ne référence pas une liste de sorties exportable.")
        contract_id = run.get("contract_id")
        contract_version = run.get("contract_version")
        if (
            not isinstance(contract_id, str)
            or not contract_id
            or not isinstance(contract_version, str)
            or not contract_version
        ):
            raise ValueError("Le run ne contient pas une identité de contrat exportable.")

        expected_transform_run_id = run_id
        cache_source_run_id: str | None = None
        if run_status == "skipped_cache":
            source_run_id = run.get("cached_from_run_id")
            source_run = self.store.get_run(source_run_id) if isinstance(source_run_id, str) else None
            if (
                not isinstance(source_run, Mapping)
                or source_run.get("status") != "succeeded"
                or source_run.get("output_artifact_ids") != list(raw_output_ids)
            ):
                raise ValueError("La source du résultat en cache n’est plus vérifiable.")
            expected_transform_run_id = source_run_id
            cache_source_run_id = source_run_id

        prepared_outputs: list[dict[str, Any]] = []
        for index, artifact_id in enumerate(raw_output_ids, start=1):
            artifact = self.store.get_artifact(artifact_id)
            if artifact is None or self.store.artifact_is_stale(artifact_id):
                raise ValueError("Une sortie du run est absente ou périmée.")
            provenance = artifact.get("provenance", {})
            if (
                not isinstance(provenance, Mapping)
                or provenance.get("transform_run_id") != expected_transform_run_id
            ):
                raise ValueError("La provenance d’une sortie ne correspond pas au run.")
            uri = artifact.get("uri")
            if not isinstance(uri, str) or self.store._local_path(uri) is None:
                raise ValueError("L’export groupé ne prend en charge que les sorties locales vérifiables.")
            verified_sha256 = self.store.verify_artifact(artifact_id)
            size_bytes = artifact.get("size_bytes")
            media_type = artifact.get("media_type")
            format_value = artifact.get("format")
            if (
                not isinstance(verified_sha256, str)
                or not _SHA256_RE.fullmatch(verified_sha256)
                or artifact.get("sha256") != verified_sha256
                or type(size_bytes) is not int
                or size_bytes < 0
                or not isinstance(media_type, str)
                or not media_type
                or not isinstance(format_value, str)
                or not format_value
            ):
                raise ValueError("Une sortie du run ne possède pas de métadonnées vérifiables.")
            suffix = format_value.rsplit("/", 1)[-1].lower()
            if suffix not in _EXPORT_SUFFIXES:
                media_suffix = media_type.rsplit("/", 1)[-1].split("+", 1)[0].lower()
                suffix = media_suffix if media_suffix in _EXPORT_SUFFIXES else "bin"
            prepared_outputs.append(
                {
                    "artifact_id": artifact_id,
                    "relative_path": f"{index:04d}.{suffix}",
                    "size_bytes": size_bytes,
                    "sha256": verified_sha256,
                    "media_type": media_type,
                    "format": format_value,
                }
            )

        manifest = {
            "schema_version": "1.0.0",
            "run_id": run_id,
            "contract_id": contract_id,
            "contract_version": contract_version,
            "status": run_status,
            "outputs": prepared_outputs,
        }
        manifest_bytes = canonical_json_bytes(manifest) + b"\n"
        if len(manifest_bytes) > _MAX_JSON_BYTES:
            raise ValueError("Le manifeste d’export dépasse la taille maximale autorisée.")

        current_run = self.store.get_run(run_id)
        if (
            not isinstance(current_run, Mapping)
            or current_run.get("status") != run_status
            or current_run.get("output_artifact_ids") != list(raw_output_ids)
            or current_run.get("contract_id") != contract_id
            or current_run.get("contract_version") != contract_version
            or (run_status == "skipped_cache" and current_run.get("cached_from_run_id") != cache_source_run_id)
        ):
            raise ValueError("Le run a changé pendant le précontrôle de l’export.")

        parent_fd, target_fd, target_name, target_identity = _create_export_directory(output_dir)
        created_entries: list[tuple[str, int, int]] = []
        succeeded = False
        try:
            for entry in prepared_outputs:
                artifact_id = entry["artifact_id"]
                if self.store.artifact_is_stale(artifact_id):
                    raise ValueError("Une sortie du run est devenue périmée pendant l’export.")
                current_hash = self.store.verify_artifact(artifact_id)
                if current_hash != entry["sha256"]:
                    raise ValueError("Une sortie du run a changé pendant l’export.")
                name = entry["relative_path"]
                fd = os.open(
                    name,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | _CLOEXEC,
                    0o600,
                    dir_fd=target_fd,
                )
                created_stat = os.fstat(fd)
                created_entries.append((name, created_stat.st_dev, created_stat.st_ino))
                digest = hashlib.sha256()
                size = 0
                try:
                    with os.fdopen(fd, "wb", closefd=False) as output:
                        with self.store.open_artifact_reader(artifact_id, max_read_bytes=_CHUNK_BYTES) as source:
                            while block := source.read(_CHUNK_BYTES):
                                size += len(block)
                                digest.update(block)
                                output.write(block)
                        output.flush()
                        os.fsync(output.fileno())
                    if digest.hexdigest() != entry["sha256"] or size != entry["size_bytes"]:
                        raise ValueError("Le contenu exporté ne correspond pas au hash et à la taille vérifiés.")
                    if (
                        self.store.artifact_is_stale(artifact_id)
                        or self.store.verify_artifact(artifact_id) != entry["sha256"]
                    ):
                        raise ValueError("Une sortie du run a changé pendant l’export.")
                finally:
                    os.close(fd)

            current_run = self.store.get_run(run_id)
            if (
                not isinstance(current_run, Mapping)
                or current_run.get("status") != run_status
                or current_run.get("output_artifact_ids") != list(raw_output_ids)
                or current_run.get("contract_id") != contract_id
                or current_run.get("contract_version") != contract_version
                or (run_status == "skipped_cache" and current_run.get("cached_from_run_id") != cache_source_run_id)
            ):
                raise ValueError("Le run a changé pendant l’export.")

            manifest_fd = os.open(
                "manifest.json",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | _CLOEXEC,
                0o600,
                dir_fd=target_fd,
            )
            manifest_stat = os.fstat(manifest_fd)
            created_entries.append(("manifest.json", manifest_stat.st_dev, manifest_stat.st_ino))
            try:
                with os.fdopen(manifest_fd, "wb", closefd=False) as output:
                    output.write(manifest_bytes)
                    output.flush()
                    os.fsync(output.fileno())
            finally:
                os.close(manifest_fd)
            os.fsync(target_fd)
            destination_stat = os.stat(target_name, dir_fd=parent_fd, follow_symlinks=False)
            if (
                not stat.S_ISDIR(destination_stat.st_mode)
                or (destination_stat.st_dev, destination_stat.st_ino) != target_identity
            ):
                raise ValueError("Le dossier d’export a changé pendant l’écriture.")
            succeeded = True
        finally:
            if not succeeded:
                for name, created_device, created_inode in reversed(created_entries):
                    try:
                        current_entry = os.stat(name, dir_fd=target_fd, follow_symlinks=False)
                        if (
                            stat.S_ISREG(current_entry.st_mode)
                            and (current_entry.st_dev, current_entry.st_ino) == (created_device, created_inode)
                        ):
                            os.unlink(name, dir_fd=target_fd)
                    except OSError:
                        pass
                try:
                    current = os.stat(target_name, dir_fd=parent_fd, follow_symlinks=False)
                    if (current.st_dev, current.st_ino) == target_identity and stat.S_ISDIR(current.st_mode):
                        os.rmdir(target_name, dir_fd=parent_fd)
                except OSError:
                    pass
            os.close(target_fd)
            os.close(parent_fd)

        return {
            "status": "exported",
            "run_id": run_id,
            "contract_id": contract_id,
            "contract_version": contract_version,
            "output_count": len(prepared_outputs),
            "outputs": prepared_outputs,
            "manifest_file": "manifest.json",
        }

    def scaffold_plugin(self, directory: str | Path, adapter_id: str, version: str) -> dict[str, Any]:
        """Write a non-loadable starter package without importing it."""

        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}", adapter_id):
            raise ValueError("Identifiant plugin invalide.")
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.-]+)?", version):
            raise ValueError("Version plugin invalide.")
        root = Path(directory).expanduser()
        root.mkdir(parents=True, exist_ok=True)
        package_name = "owow_plugin_" + re.sub(r"[^a-zA-Z0-9_]", "_", adapter_id)
        package_dir = root / package_name
        package_dir.mkdir(parents=True, exist_ok=False)
        (package_dir / "__init__.py").write_text("\"\"\"Plugin starter; complete the manifest before activation.\"\"\"\n", encoding="utf-8")
        handler_source = (
            "\"\"\"Explicit plugin handler starter. Discovery never imports this file.\"\"\"\n\n"
            "def handlers():\n"
            "    # Return {operation_id: callable}; input/output shapes are in the manifest.\n"
            "    return {}\n"
        )
        (package_dir / "plugin.py").write_text(handler_source, encoding="utf-8")
        contract_id = adapter_id + ".replace-me"
        placeholder_contract = {
            "schema_version": "1.0.0",
            "contract_id": contract_id,
            "version": version,
            "plugin": {
                "plugin_id": adapter_id,
                "version": version,
                "entrypoint": f"{package_name}.plugin:handlers",
            },
            "direction": "convert",
            "inputs": [{"port_id": "input", "kinds": ["replace-me"], "formats": ["replace-me"]}],
            "outputs": [{"port_id": "output", "kinds": ["replace-me"], "formats": ["replace-me"]}],
            "capabilities": ["replace-me"],
            "reversibility": {"reversible": False, "loss_profile": "unknown"},
            "execution": {
                "deterministic": False,
                "output_policy": "new_artifact",
                "side_effects": False,
                "cacheable": False,
            },
            "cost_profile": {"external_cost_minor_units": 0},
        }
        manifest = {
            "schema_version": "1.0.0",
            "adapter_id": adapter_id,
            "version": version,
            "entrypoint": f"{package_name}.plugin:handlers",
            "formats": ["replace-me"],
            "capabilities": ["replace-me"],
            "operations": [
                {
                    "operation_id": "replace-me",
                    "contract": placeholder_contract,
                    "implementation_available": False,
                    "description": "Replace the placeholder with a real, reviewed transform contract.",
                }
            ],
            "description": "Starter only. Placeholder operation is unavailable until replaced with a real contract.",
        }
        manifest_path = root / f"{package_name}.owow-adapter.json"
        _write_json_no_clobber(manifest_path, manifest)
        return {
            "status": "scaffolded_placeholder",
            "adapter_id": adapter_id,
            "version": version,
            "manifest_name": manifest_path.name,
            "note": "Discovery can display the placeholder as unavailable; it cannot execute or satisfy a transform.",
        }
