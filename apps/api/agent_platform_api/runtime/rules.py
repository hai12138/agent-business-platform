"""Typed three-valued predicates. No expression interpreter or provider language."""

from collections.abc import Mapping

from agent_platform_api.business.domain import Condition, Rule

from .domain import FieldValue


def evaluate_rule(rule: Rule, fields: Mapping[str, FieldValue]) -> bool | None:
    results = tuple(_condition(condition, fields) for condition in rule.conditions)
    if rule.match == "all":
        return False if False in results else (None if None in results else True)
    return True if True in results else (None if None in results else False)


def _condition(condition: Condition, fields: Mapping[str, FieldValue]) -> bool | None:
    actual = fields.get(str(condition.field_id))
    expected, operator = condition.value, condition.operator
    if operator == "present":
        return actual is not None and (not isinstance(actual, str) or bool(actual.strip()))
    if actual is None:
        return None
    if operator == "in":
        return (
            actual in expected if isinstance(actual, str) and isinstance(expected, tuple) else None
        )
    numeric = type(actual) in (int, float) and type(expected) in (int, float)
    if not numeric and type(actual) is not type(expected):
        return None
    if operator == "eq":
        return actual == expected
    if operator == "ne":
        return actual != expected
    if not numeric or not isinstance(actual, int | float) or not isinstance(expected, int | float):
        return None
    if operator == "gt":
        return actual > expected
    if operator == "gte":
        return actual >= expected
    if operator == "lt":
        return actual < expected
    if operator == "lte":
        return actual <= expected
    return None
