from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from test_node_notification_blueprint import base_dump

from agent_platform_api.business.domain import Blueprint, TimeLimit
from agent_platform_api.business.version import snapshot_hash


def test_a_stored_blueprint_without_limits_keeps_its_bytes_and_hash() -> None:
    dump = base_dump()
    assert all("time_limit" not in task for task in dump["runtime_definition"]["human_tasks"])
    assert "process_time_limit" not in dump["runtime_definition"]
    restored = Blueprint.model_validate(dump).model_dump(mode="json")
    assert restored == dump and snapshot_hash(restored) == snapshot_hash(dump)


def test_limits_validate_round_trip_and_change_the_hash() -> None:
    dump = base_dump()
    dump["runtime_definition"]["human_tasks"][0]["time_limit"] = {"amount": 2, "unit": "day"}
    dump["runtime_definition"]["process_time_limit"] = {"amount": 1, "unit": "week"}
    restored = Blueprint.model_validate(dump)
    assert restored.model_dump(mode="json") == dump
    assert snapshot_hash(restored.model_dump(mode="json")) != snapshot_hash(base_dump())
    runtime = restored.runtime_definition
    assert runtime is not None and runtime.human_tasks[0].time_limit is not None
    assert runtime.human_tasks[0].time_limit.seconds == 2 * 86400
    assert runtime.process_time_limit is not None and runtime.process_time_limit.seconds == 604800


@pytest.mark.parametrize(
    ("amount", "unit", "seconds"),
    [(1, "minute", 60), (3, "hour", 10800), (9999, "day", 9999 * 86400), (4, "week", 2419200)],
)
def test_units_convert_to_natural_seconds(amount: int, unit: str, seconds: int) -> None:
    assert TimeLimit(amount=amount, unit=unit).seconds == seconds  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "value",
    [
        {"amount": 0, "unit": "hour"},
        {"amount": 10000, "unit": "hour"},
        {"amount": -1, "unit": "hour"},
        {"amount": 1.5, "unit": "hour"},
        {"amount": "2", "unit": "hour"},
        {"amount": True, "unit": "hour"},
        {"amount": 2, "unit": "workday"},
        {"amount": 2, "unit": "month"},
        {"amount": 2},
        {"unit": "hour"},
        {"amount": 2, "unit": "hour", "extra": 1},
        "2 hours",
    ],
)
def test_invalid_limits_are_rejected_on_tasks_and_process(value: Any) -> None:
    dump = base_dump()
    dump["runtime_definition"]["human_tasks"][0]["time_limit"] = value
    with pytest.raises(ValidationError):
        Blueprint.model_validate(dump)
    dump = base_dump()
    dump["runtime_definition"]["process_time_limit"] = value
    with pytest.raises(ValidationError):
        Blueprint.model_validate(dump)


def test_a_null_limit_is_omitted_when_serialised() -> None:
    dump = base_dump()
    dump["runtime_definition"]["human_tasks"][0]["time_limit"] = None
    assert (
        "time_limit"
        not in Blueprint.model_validate(dump).model_dump(mode="json")["runtime_definition"][
            "human_tasks"
        ][0]
    )
