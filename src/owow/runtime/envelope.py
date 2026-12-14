"""Bounded snapshots for untrusted in-process runtime request data."""

from __future__ import annotations

import math
import re
from typing import Any

from ..storage.hashing import canonical_json_bytes

MAX_ENVELOPE_NODES = 100_000
MAX_ENVELOPE_DEPTH = 32
MAX_ENVELOPE_TEXT_BYTES = 8 * 1024 * 1024
MAX_ENVELOPE_CANONICAL_BYTES = 8 * 1024 * 1024
# One map node plus a key and bool node per entry stays under the global node cap.
MAX_APPROVAL_DECISIONS = (MAX_ENVELOPE_NODES - 2) // 2
_APPROVAL_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")


class EnvelopeValidationError(ValueError):
    """Request data is unsupported or exceeds its local processing budget."""


def is_approval_digest(value: Any) -> bool:
    return (
        type(value) is str
        and len(value) == 64
        and _APPROVAL_DIGEST_RE.fullmatch(value) is not None
    )


class EnvelopeBudget:
    def __init__(self) -> None:
        self.nodes = 0
        self.text_bytes = 0
        self.canonical_bytes = 0

    def consume_node(self, depth: int) -> None:
        if depth > MAX_ENVELOPE_DEPTH:
            raise EnvelopeValidationError("request nesting limit exceeded")
        self.nodes += 1
        if self.nodes > MAX_ENVELOPE_NODES:
            raise EnvelopeValidationError("request node limit exceeded")

    def consume_text(self, value: str) -> None:
        remaining = MAX_ENVELOPE_TEXT_BYTES - self.text_bytes
        if len(value) > remaining:
            raise EnvelopeValidationError("request text limit exceeded")
        size = 0
        for character in value:
            codepoint = ord(character)
            if 0xD800 <= codepoint <= 0xDFFF:
                raise EnvelopeValidationError("request contains invalid Unicode text")
            size += (
                1
                if codepoint <= 0x7F
                else 2
                if codepoint <= 0x7FF
                else 3
                if codepoint <= 0xFFFF
                else 4
            )
            if size > remaining:
                raise EnvelopeValidationError("request text limit exceeded")
        self.text_bytes += size

    def integer_text(self, value: int) -> str:
        remaining = MAX_ENVELOPE_TEXT_BYTES - self.text_bytes
        bits = value.bit_length()
        # Check a conservative decimal-length upper bound before str(int).
        digits_upper = max(1, (bits * 30_103 + 99_999) // 100_000)
        if value < 0:
            digits_upper += 1
        if digits_upper > remaining + 1:
            raise EnvelopeValidationError("request numeric text limit exceeded")
        try:
            rendered = str(value)
        except (ValueError, OverflowError) as exc:
            raise EnvelopeValidationError("request integer is not serializable") from exc
        self.consume_text(rendered)
        return rendered

    def consume_canonical(self, size: int) -> None:
        self.canonical_bytes += size
        if self.canonical_bytes > MAX_ENVELOPE_CANONICAL_BYTES:
            raise EnvelopeValidationError("request canonical size limit exceeded")


def snapshot_json_value(
    value: Any,
    budget: EnvelopeBudget,
    *,
    depth: int = 0,
    active: set[int] | None = None,
) -> Any:
    """Copy strict JSON data; tuples become lists without changing JSON bytes."""

    if active is None:
        active = set()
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
        if not math.isfinite(value):
            raise EnvelopeValidationError("request contains a non-finite number")
        budget.consume_text(repr(value))
        return value

    if type(value) is dict or type(value) in (list, tuple):
        identity = id(value)
        if identity in active:
            raise EnvelopeValidationError("cyclic request data")
        active.add(identity)
        try:
            if type(value) is dict:
                result: dict[str, Any] = {}
                for key, item in value.items():
                    budget.consume_node(depth)
                    if type(key) is not str:
                        raise EnvelopeValidationError("request object keys must be strings")
                    budget.consume_text(key)
                    result[key] = snapshot_json_value(
                        item, budget, depth=depth + 1, active=active
                    )
                return result
            return [
                snapshot_json_value(item, budget, depth=depth + 1, active=active)
                for item in value
            ]
        finally:
            active.remove(identity)

    raise EnvelopeValidationError("request contains a non-JSON value")


def canonical_json_bytes_bounded(
    value: Any, *, budget: EnvelopeBudget | None = None
) -> bytes:
    try:
        payload = canonical_json_bytes(value)
    except (TypeError, ValueError, RecursionError, UnicodeError) as exc:
        raise EnvelopeValidationError("request is not canonical JSON") from exc
    if budget is not None:
        budget.consume_canonical(len(payload))
    elif len(payload) > MAX_ENVELOPE_CANONICAL_BYTES:
        raise EnvelopeValidationError("request canonical size limit exceeded")
    return payload
