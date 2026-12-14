"""Bounded, local Draft 2020-12 validation for packaged remote-media schemas.

This module deliberately returns no validator diagnostics. Callers may expose a
generic failure or a fail-closed recommendation, but must not echo schema,
instance, path, or jsonschema messages to an operator.
"""

from __future__ import annotations

import json
from decimal import Decimal
from importlib import resources
from typing import Any, Mapping
from urllib.parse import unquote

_MAX_SCHEMA_BYTES = 1 * 1024 * 1024
_PACKAGED_SCHEMAS = frozenset(
    {
        "remote-media-session-budget-guard.schema.json",
        "remote-media-session-budget-guard-report.schema.json",
        "remote-media-job-plan.schema.json",
        "remote-media-transfer-inventory.schema.json",
        "remote-media-transfer-inventory-v1.1.schema.json",
        "remote-media-stage-import.schema.json",
        "remote-media-archive-manifest.schema.json",
    }
)
_DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
_REFERENCE_KEYS = frozenset({"$ref", "$dynamicRef", "$recursiveRef"})


class SchemaValidationUnavailable(Exception):
    """Generic fail-closed signal for unavailable or invalid local validation."""

    def __init__(self) -> None:
        super().__init__("Local schema validation is unavailable.")


def _reject_json_constant(_: str) -> Any:
    raise ValueError


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError
        value[key] = item
    return value


def _is_json_number(_: Any, instance: Any) -> bool:
    if isinstance(instance, bool):
        return False
    if type(instance) is int:
        return True
    return isinstance(instance, Decimal) and instance.is_finite()


def _is_json_integer(_: Any, instance: Any) -> bool:
    if isinstance(instance, bool):
        return False
    if type(instance) is int:
        return True
    if not isinstance(instance, Decimal) or not instance.is_finite():
        return False
    try:
        return instance == instance.to_integral_value()
    except (ArithmeticError, ValueError):
        return False


def _pointer_target_exists(document: Any, reference: str) -> bool:
    """Resolve an internal JSON Pointer without invoking a URI resolver."""

    if reference == "#":
        return True
    if not reference.startswith("#/"):
        return False
    try:
        fragment = reference[1:]
        # RFC 3986 percent decoding is applied before RFC 6901 token decoding.
        pointer = unquote(fragment, errors="strict")
        current = document
        for raw_token in pointer[1:].split("/"):
            token_parts: list[str] = []
            index = 0
            while index < len(raw_token):
                character = raw_token[index]
                if character != "~":
                    token_parts.append(character)
                    index += 1
                    continue
                if index + 1 >= len(raw_token) or raw_token[index + 1] not in "01":
                    return False
                token_parts.append("/" if raw_token[index + 1] == "1" else "~")
                index += 2
            token = "".join(token_parts)
            if isinstance(current, Mapping):
                if token not in current:
                    return False
                current = current[token]
            elif isinstance(current, list):
                if not token.isdigit() or (len(token) > 1 and token.startswith("0")):
                    return False
                position = int(token)
                if position >= len(current):
                    return False
                current = current[position]
            else:
                return False
        return isinstance(current, Mapping) or type(current) is bool
    except (UnicodeError, ValueError, RecursionError):
        return False


def _schema_references_are_valid(schema: Mapping[str, Any]) -> bool:
    """Require every reference to be an existing fragment in this schema."""

    def walk(value: Any) -> bool:
        if isinstance(value, Mapping):
            for key, item in value.items():
                if key in _REFERENCE_KEYS:
                    if not isinstance(item, str) or not _pointer_target_exists(schema, item):
                        return False
                if not walk(item):
                    return False
        elif isinstance(value, list):
            return all(walk(item) for item in value)
        return True

    return walk(schema)


def _load_schema(schema_filename: str) -> Mapping[str, Any]:
    if not isinstance(schema_filename, str) or schema_filename not in _PACKAGED_SCHEMAS:
        raise SchemaValidationUnavailable()
    try:
        schema_resource = resources.files("owow").joinpath("schemas", schema_filename)
        with schema_resource.open("rb") as source:
            raw_schema = source.read(_MAX_SCHEMA_BYTES + 1)
        if len(raw_schema) > _MAX_SCHEMA_BYTES:
            raise ValueError
        schema = json.loads(
            raw_schema.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
            parse_float=Decimal,
        )
        if (
            not isinstance(schema, Mapping)
            or schema.get("$schema") != _DRAFT_2020_12
            or not _schema_references_are_valid(schema)
        ):
            raise ValueError
        return schema
    except Exception:
        raise SchemaValidationUnavailable() from None


def validate_local_schema_instance(schema_filename: str, instance: Any) -> bool:
    """Validate an instance against one allowlisted packaged schema.

    Returns ``False`` only when the instance does not conform to a valid local
    schema. Missing optional dependencies, unavailable/corrupt schemas,
    unsupported or unresolved references, and validator errors raise the
    generic :class:`SchemaValidationUnavailable` exception. No reference
    resolver is configured; every schema reference must already resolve to a
    fragment in the packaged document.

    Instances must use exact ``Decimal`` values for JSON fractional numbers
    (normally supplied by ``json.loads(parse_float=Decimal)``) and exact
    ``int`` values for integer JSON numbers. Binary floats are never treated
    as JSON numbers or integers by the checker.
    """

    schema = _load_schema(schema_filename)
    try:
        import jsonschema
    except Exception:
        raise SchemaValidationUnavailable() from None

    try:
        base_validator = jsonschema.Draft202012Validator
        type_checker = base_validator.TYPE_CHECKER.redefine("number", _is_json_number)
        type_checker = type_checker.redefine("integer", _is_json_integer)
        validator_type = jsonschema.validators.extend(base_validator, type_checker=type_checker)
        validator_type.check_schema(schema)
        validator = validator_type(schema, format_checker=jsonschema.FormatChecker())
        return next(iter(validator.iter_errors(instance)), None) is None
    except Exception:
        raise SchemaValidationUnavailable() from None
