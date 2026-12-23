# ruff: noqa: E501
"""问数: metric time defaults to the dataset time field, time series order, zero counts, top-N, refusals."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from test_dataqa_engine import DEFS, MODEL, definition, truth  # noqa: F401
from test_dataqa_engine import lab as _lab

from agent_platform_api.dataqa.engine import (
    OrderItem,
    QaError,
    QueryRequest,
    effective_time_column,
    metric_time_field,
    require_time_fields,
)
from agent_platform_api.dataqa.service import DataQaApplication, QueryInput


@pytest.fixture
def lab(monkeypatch: pytest.MonkeyPatch) -> Any:
    timed = definition(
        [
            ("reading_id", "integer", "none"),
            ("equipment_id", "text", "none"),
            ("read_at", "datetime", "none"),
            ("temperature", "decimal", "measure"),
        ],
        ["reading_id"],
    )
    timed = type(timed).model_validate(
        {**timed.model_dump(mode="json"), "time_field": "read_at", "grain": "day"}
    )
    monkeypatch.setitem(DEFS, "readings", timed)
    yield from _lab.__wrapped__()


def at(day: int) -> datetime:
    return datetime(2026, 11, day, tzinfo=UTC)


def test_a_metric_without_a_time_field_is_cut_by_the_dataset_time_field(
    lab: SimpleNamespace,
) -> None:
    window = lab.executor.query(
        lab.engine, MODEL, lab.kinds, QueryRequest(("readings_count",), (), (), at(10), at(12))
    )
    expected = truth(
        lab,
        "SELECT count(*) FROM {readings} WHERE c_read_at >= '2026-11-10' AND c_read_at < '2026-11-13'",
    )
    assert window.rows[0][0] == expected[0][0] and expected[0][0] > 0
    everything = lab.executor.query(lab.engine, MODEL, lab.kinds, QueryRequest(("readings_count",)))
    assert everything.rows[0][0] == 360 and window.rows[0][0] < 360


def test_time_series_are_in_time_order_and_other_groups_keep_their_order(
    lab: SimpleNamespace,
) -> None:
    daily = lab.executor.query(
        lab.engine, MODEL, lab.kinds, QueryRequest(("readings_count",), ("readings.read_at__day",))
    )
    days = [row[0] for row in daily.rows]
    assert days == sorted(days) and len(days) > 5
    by_name = lab.executor.query(
        lab.engine, MODEL, lab.kinds, QueryRequest(("equipment_count",), ("equipment.category",))
    )
    assert [r[0] for r in by_name.rows] == sorted(r[0] for r in by_name.rows)


def test_an_empty_range_counts_zero_but_an_average_stays_empty(lab: SimpleNamespace) -> None:
    empty = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(
            ("readings_count", "avg_temp"),
            (),
            (),
            datetime(2020, 1, 1, tzinfo=UTC),
            datetime(2020, 1, 2, tzinfo=UTC),
        ),
    )
    assert empty.rows == [(0, None)]


def test_top_n_orders_and_limits_on_one_dataset_and_across_datasets(lab: SimpleNamespace) -> None:
    top = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(
            ("equipment_count",),
            ("equipment.category",),
            order_by=(OrderItem("equipment_count", True),),
            top_n=2,
        ),
    )
    full = lab.executor.query(
        lab.engine, MODEL, lab.kinds, QueryRequest(("equipment_count",), ("equipment.category",))
    )
    ranked = sorted(full.rows, key=lambda row: (-row[1], row[0]))
    assert len(top.rows) == 2 and [r[1] for r in top.rows] == [r[1] for r in ranked[:2]]
    two = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(
            ("equipment_count", "avg_temp"),
            ("departments.department",),
            order_by=(OrderItem("avg_temp", True),),
            top_n=2,
        ),
    )
    assert len(two.rows) == 2 and two.rows[0][2] >= two.rows[1][2]
    asc = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(
            ("equipment_count",),
            ("equipment.category",),
            order_by=(OrderItem("equipment.category", False),),
        ),
    )
    assert [r[0] for r in asc.rows] == sorted(r[0] for r in asc.rows)


def test_a_time_question_without_any_time_field_is_refused_never_cut_by_load_time() -> None:
    no_time = {a: DEFS[a] for a in DEFS if a != "readings"}
    definitions = {
        **no_time,
        "readings": definition(
            [
                ("reading_id", "integer", "none"),
                ("read_at", "datetime", "none"),
                ("temperature", "decimal", "measure"),
            ],
            ["reading_id"],
        ),
    }
    for request in (
        QueryRequest(("avg_temp",), (), (), at(1), at(2)),
        QueryRequest(("avg_temp",), ("readings.read_at__month",)),
    ):
        with pytest.raises(QaError) as error:
            require_time_fields(MODEL, request, definitions)
        assert error.value.code == "time_field_missing"
    require_time_fields(
        MODEL, QueryRequest(("avg_temp",), ("equipment.category",)), definitions
    )  # not a time question
    own = MODEL.model_copy(
        update={
            "metrics": tuple(
                m.model_copy(update={"time_field": "readings.read_at"})
                if m.name == "avg_temp"
                else m
                for m in MODEL.metrics
            )
        }
    )
    require_time_fields(own, QueryRequest(("avg_temp",), (), (), at(1), at(2)), definitions)
    assert metric_time_field(own, "avg_temp", definitions) == "readings.read_at"
    timed = type(definitions["readings"]).model_validate(
        {**definitions["readings"].model_dump(mode="json"), "time_field": "read_at"}
    )
    assert (
        metric_time_field(MODEL, "avg_temp", {**definitions, "readings": timed})
        == "readings.read_at"
    )
    assert metric_time_field(MODEL, "cold_share", definitions) is None
    assert effective_time_column("readings", {}) == "readings_loadedat"


def facts_with(classification: str) -> dict[str, Any]:
    fields = [
        {
            "source_name": "id_card",
            "label": "身份证",
            "type": "text",
            "classification": classification,
        },
        {"source_name": "region", "label": "区域", "type": "text"},
    ]
    from agent_platform_api.datasets.domain import DatasetDefinition

    return {
        "customers": SimpleNamespace(
            definition=DatasetDefinition.model_validate({"fields": fields})
        )
    }


def test_a_sensitive_or_restricted_field_cannot_filter_and_ordering_must_name_an_asked_column() -> (
    None
):
    request = QueryRequest(("readings_count",))
    for level in ("Sensitive", "Restricted"):
        selection = QueryInput.model_validate(
            {
                "metrics": ["readings_count"],
                "filters": [{"field": "customers.id_card", "op": "eq", "value": "1"}],
            }
        )
        with pytest.raises(QaError) as error:
            DataQaApplication._check_request(MODEL, facts_with(level), selection, request)  # noqa: SLF001
        assert error.value.code == "filter_field_restricted"
        # the agent's query as the same person may filter on it (CR-MODEL-FIELD-UNMASK)
        DataQaApplication._check_request(  # noqa: SLF001
            MODEL, facts_with(level), selection, request, for_model=True
        )
    allowed = QueryInput.model_validate(
        {
            "metrics": ["readings_count"],
            "filters": [{"field": "customers.region", "op": "eq", "value": "华东"}],
        }
    )
    DataQaApplication._check_request(MODEL, facts_with("Restricted"), allowed, request)  # noqa: SLF001
    bad = QueryInput.model_validate(
        {"metrics": ["readings_count"], "order_by": [{"key": "avg_temp"}]}
    )
    with pytest.raises(QaError):
        DataQaApplication._check_request(MODEL, {}, bad, request)  # noqa: SLF001
    assert (
        QueryInput.model_validate(
            {
                "metrics": ["readings_count"],
                "top_n": 5,
                "order_by": [{"key": "readings_count", "direction": "desc"}],
            }
        ).top_n
        == 5
    )
    with pytest.raises(ValueError):
        QueryInput.model_validate({"metrics": ["a"], "top_n": 101})


def test_the_tool_schema_offers_ordering_and_top_n_and_rejects_unasked_order_keys() -> None:
    from agent_platform_api.dataqa.evaluation import tool_schema, validate_choice

    properties = tool_schema(MODEL, ["equipment.category"])["parameters"]["properties"]
    assert {"order_by", "top_n"} <= set(properties)
    assert (
        validate_choice(
            {
                "metrics": ["equipment_count"],
                "group_by": ["equipment.category"],
                "order_by": [{"key": "equipment_count"}],
                "top_n": 3,
            },
            ["equipment_count"],
            ["equipment.category"],
            [],
        )
        is None
    )
    assert "排序" in (
        validate_choice(
            {"metrics": ["equipment_count"], "order_by": [{"key": "avg_temp"}]},
            ["equipment_count", "avg_temp"],
            [],
            [],
        )
        or ""
    )
    assert "排序" in (
        validate_choice({"metrics": ["equipment_count"], "top_n": 3}, ["equipment_count"], [], [])
        or ""
    )


_ = Decimal
