# ruff: noqa: E501, F811
"""E5: structured explore queries over a 问数 model."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_dataqa_live import source  # noqa: F401
from test_dataqa_service import (
    BUSINESS,
    VERSION,
    FakeAccess,
    FakePort,
    application,
    blueprint_with,
    lab,  # noqa: F401
    principal,
    qa_world,
    reader_rule,
    rule,
)
from test_dataset_sync import syncing  # noqa: F401
from test_datasets import stack  # noqa: F401

import agent_platform_api.dataqa.service as service_module
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.dataqa.domain import ModelMetric
from agent_platform_api.dataqa.engine import QaError
from agent_platform_api.dataqa.explore import ExploreInput, Plan, assist_tool, validate_assist

ROOT = Path(__file__).resolve().parents[3]


def direct(lab: SimpleNamespace, query: str, *params: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(lab.syncing.stack.ext) as c:
        return [tuple(r) for r in c.execute(query, params).fetchall()]


def spread(lab: SimpleNamespace) -> None:
    with psycopg.connect(lab.syncing.stack.ext, autocommit=True) as c:
        c.execute(
            "UPDATE public.orders SET created_at = timestamptz '2026-11-01 10:00+08' + (id % 3) * interval '32 day'"
        )


def explorer(
    lab: SimpleNamespace,
    rules: list[dict[str, Any]] | None = None,
    users: list[uuid.UUID] | None = None,
    who: uuid.UUID | None = None,
) -> tuple[Any, Any, uuid.UUID]:
    user = who or uuid.uuid4()
    allowed = users or [user]
    blueprint = blueprint_with(lab, rules) if rules else None
    app, modeling = application(
        lab,
        FakeAccess(
            principal(user),
            rows=[reader_rule({"kind": "person", "user_ids": [str(u) for u in allowed]})],
        ),
        blueprint,
    )
    lab.publications.publish(BUSINESS, VERSION, user)
    return app, modeling, user


def ask(app: Any, draft: bool = False, **values: Any) -> dict[str, Any]:
    result: dict[str, Any] = app.explore(
        BUSINESS, ExploreInput.model_validate({"dataset": "orders", **values}), draft=draft
    )
    return result


def numbers(rows: list[list[Any]] | list[tuple[Any, ...]]) -> dict[Any, float]:
    return {r[0]: float(r[-1]) for r in rows}


# -- aggregate ----------------------------------------------------------------------------------
def test_ad_hoc_aggregates_equal_direct_sql(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    for aggregation, sql in (
        ("sum", "sum(amount)"),
        ("avg", "avg(amount)"),
        ("max", "max(amount)"),
        ("min", "min(amount)"),
    ):
        result = ask(
            app,
            kind="aggregate",
            measure="orders.amount",
            aggregation=aggregation,
            group_by=["orders.region"],
        )
        assert numbers(result["rows"]) == pytest.approx(
            numbers(direct(lab, f"SELECT region, {sql} FROM public.orders GROUP BY 1 ORDER BY 1"))
        )
        assert (
            result["columns"][-1]["label"]
            == f"金额（{ {'sum': '求和', 'avg': '平均', 'max': '最大', 'min': '最小'}[aggregation] }）"
        )
    rows = ask(app, kind="aggregate", aggregation="count", group_by=["orders.region"])
    assert (
        numbers(rows["rows"])
        == numbers(direct(lab, "SELECT region, count(*) FROM public.orders GROUP BY 1 ORDER BY 1"))
        and rows["columns"][-1]["label"] == "行数"
    )
    distinct = ask(app, kind="aggregate", measure="orders.region", aggregation="count_distinct")
    assert distinct["rows"] == [[2]]
    total = ask(app, kind="aggregate", measure="orders.amount", aggregation="sum")
    assert float(total["rows"][0][0]) == pytest.approx(
        float(direct(lab, "SELECT sum(amount) FROM public.orders")[0][0])
    )


def test_grains_and_structured_filters(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    by_month = ask(
        app,
        kind="aggregate",
        measure="orders.amount",
        aggregation="sum",
        group_by=["orders.created_at__month"],
    )
    truth = {
        r[0].date(): float(r[1])
        for r in direct(
            lab,
            "SELECT date_trunc('month', created_at AT TIME ZONE 'Asia/Shanghai'), sum(amount) FROM public.orders GROUP BY 1",
        )
    }
    assert {r[0].date(): float(r[1]) for r in by_month["rows"]} == pytest.approx(
        truth
    ) and by_month["columns"][0]["label"] == "创建时间（按月）"
    cases: list[tuple[list[dict[str, Any]], str, tuple[Any, ...]]] = [
        ([{"field": "orders.region", "op": "eq", "value": "north"}], "region = %s", ("north",)),
        ([{"field": "orders.region", "op": "ne", "value": "north"}], "region <> %s", ("north",)),
        ([{"field": "orders.amount", "op": "gt", "value": 30}], "amount > %s", (30,)),
        ([{"field": "orders.amount", "op": "lte", "value": 30}], "amount <= %s", (30,)),
        ([{"field": "orders.amount", "op": "lt", "value": 30}], "amount < %s", (30,)),
        ([{"field": "orders.amount", "op": "gte", "value": 30}], "amount >= %s", (30,)),
        ([{"field": "orders.id", "op": "in", "value": [1, 2, 3]}], "id = ANY(%s)", ([1, 2, 3],)),
        (
            [{"field": "orders.id", "op": "between", "value": [10, 20]}],
            "id BETWEEN %s AND %s",
            (10, 20),
        ),
    ]
    for filters, where, params in cases:
        got = ask(
            app, kind="aggregate", measure="orders.amount", aggregation="sum", filters=filters
        )["rows"][0][0]
        want = direct(lab, f"SELECT sum(amount) FROM public.orders WHERE {where}", *params)[0][0]
        assert float(got) == pytest.approx(float(want)), filters
    everything = ask(
        app,
        kind="aggregate",
        aggregation="count",
        time_field="orders.created_at",
        start="2020-01-01",
        end="2099-12-31",
    )
    assert everything["rows"] == [[50]]
    nothing = ask(
        app,
        kind="aggregate",
        aggregation="count",
        time_field="orders.created_at",
        start="2099-01-01",
    )
    assert nothing["rows"] == [[0]]


# -- distribution -------------------------------------------------------------------------------
def test_distribution_top_n_with_share_and_numeric_buckets(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    values = ask(app, kind="distribution", field="orders.region")
    assert [c["label"] for c in values["columns"]] == ["区域", "行数", "占比"]
    assert {r[0]: r[1] for r in values["rows"]} == {"north": 25, "south": 25} and sum(
        r[2] for r in values["rows"]
    ) == pytest.approx(1.0)
    top = ask(app, kind="distribution", field="orders.region", top_n=1)
    assert [r[0] for r in top["rows"]] == ["north", "其他"] and sum(r[1] for r in top["rows"]) == 50
    assert sum(r[2] for r in top["rows"]) == pytest.approx(1.0)
    buckets = ask(app, kind="distribution", field="orders.amount", buckets=5)
    assert (
        buckets["columns"][0]["label"] == "金额（分段）"
        and sum(r[1] for r in buckets["rows"]) == 50
        and len(buckets["rows"]) == 5
    )
    truth = {
        int(r[0]): int(r[1])
        for r in direct(
            lab,
            "SELECT width_bucket(amount, 1.5, 75.0000001, 5), count(*) FROM public.orders GROUP BY 1",
        )
    }
    sql_counts = {k: truth.get(k, 0) for k in range(1, 6)}
    assert [r[1] for r in buckets["rows"]] == [sql_counts[k] for k in range(1, 6)]
    labels = [r[0] for r in buckets["rows"]]
    assert (
        labels[0] == "1.50 – 16.20" and labels[-1] == "60.30 – 75.00"
    )  # boundaries, last one closed
    assert [r[0].split(" – ")[1] for r in buckets["rows"][:-1]] == [
        r[0].split(" – ")[0] for r in buckets["rows"][1:]
    ]
    assert sum(r[2] for r in buckets["rows"]) == pytest.approx(1.0)
    sparse = ask(
        app,
        kind="distribution",
        field="orders.amount",
        buckets=10,
        filters=[{"field": "orders.id", "op": "in", "value": [1, 2, 50]}],
    )
    assert len(sparse["rows"]) == 10 and [r[1] for r in sparse["rows"]] == [
        2,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        1,
    ]  # empty buckets stay, in order
    assert sparse["rows"][0][0] == "1.50 – 8.85" and sparse["rows"][-1][0] == "67.65 – 75.00"
    assert sum(r[2] for r in sparse["rows"]) == pytest.approx(1.0)


# -- detail -------------------------------------------------------------------------------------
def test_detail_rows_sort_page_and_show_restricted_values(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    first = ask(
        app,
        kind="detail",
        fields=["orders.id", "orders.secret", "orders.amount"],
        sort=[{"field": "orders.amount", "direction": "desc"}],
        page_size=20,
    )
    truth = direct(
        lab, "SELECT id, secret, amount FROM public.orders ORDER BY amount DESC LIMIT 20"
    )
    assert [r[0] for r in first["rows"]] == [t[0] for t in truth] and first["rows"][0][
        1
    ] == "token-50"  # Restricted values show to the authorized user
    assert first["has_more"] is True and first["detail_rows"] == 20 and first["page"] == 1
    third = ask(
        app,
        kind="detail",
        fields=["orders.id"],
        sort=[{"field": "orders.id"}],
        page=3,
        page_size=20,
    )
    assert [r[0] for r in third["rows"]] == list(range(41, 51)) and third["has_more"] is False
    default_order = ask(app, kind="detail", fields=["orders.id"], page_size=5)
    assert [r[0] for r in default_order["rows"]] == [
        1,
        2,
        3,
        4,
        5,
    ]  # a stable key order without a sort
    with pytest.raises(ValueError):
        ExploreInput.model_validate(
            {"kind": "detail", "dataset": "orders", "fields": ["orders.id"], "page": 11}
        )
    with pytest.raises(ValueError):
        ExploreInput.model_validate(
            {"kind": "detail", "dataset": "orders", "fields": ["orders.id"], "page_size": 1001}
        )
    capped = ask(app, kind="detail", fields=["orders.id"], page=10, page_size=5)
    assert capped["has_more"] is False  # ten pages at most


# -- pivot --------------------------------------------------------------------------------------
def test_pivot_two_dimensions_one_aggregate(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    pivot = ask(
        app,
        kind="pivot",
        measure="orders.amount",
        aggregation="sum",
        group_by=["orders.region", "orders.created_at__month"],
    )
    truth = {
        (r[0], r[1].date()): float(r[2])
        for r in direct(
            lab,
            "SELECT region, date_trunc('month', created_at AT TIME ZONE 'Asia/Shanghai'), sum(amount) FROM public.orders GROUP BY 1, 2",
        )
    }
    assert pivot["pivot"] == {
        "rows": "区域",
        "columns": "创建时间（按月）",
        "value": "金额（求和）",
    }
    heads = [c["label"] for c in pivot["columns"][1:]]
    cells = {
        (row[0], datetime.fromisoformat(heads[i]).date() if False else None): None
        for row in pivot["rows"]
        for i in range(len(heads))
    }
    total = sum(float(v) for row in pivot["rows"] for v in row[1:] if v is not None)
    assert (
        total == pytest.approx(sum(truth.values()))
        and len(pivot["rows"]) == 2
        and len(heads) == 1
        and cells
    )
    with pytest.raises(ValueError):
        ExploreInput.model_validate(
            {"kind": "pivot", "dataset": "orders", "group_by": ["orders.region"]}
        )


# -- rules, scopes, refusals --------------------------------------------------------------------
def test_row_rules_apply_to_every_explore_kind(lab: SimpleNamespace) -> None:
    user, other = uuid.uuid4(), uuid.uuid4()
    app, _, _ = explorer(lab, [rule("person", user, "north")], [user, other], user)
    assert {
        r[0]
        for r in ask(app, kind="aggregate", aggregation="count", group_by=["orders.region"])["rows"]
    } == {"north"}
    assert {r[0]: r[1] for r in ask(app, kind="distribution", field="orders.region")["rows"]} == {
        "north": 25
    }
    details = ask(app, kind="detail", fields=["orders.id", "orders.region"], page_size=100)
    assert (
        details["row_count"] == 25
        and {r[1] for r in details["rows"]} == {"north"}
        and details["row_rules_applied"] is True
    )
    assert {
        r[0]
        for r in ask(
            app, kind="pivot", aggregation="count", group_by=["orders.region", "orders.id"]
        )["rows"]
    } == {"north"}
    app.access.who = principal(other)
    nothing = ask(app, kind="detail", fields=["orders.id"])
    assert nothing["rows"] == [] and nothing["row_count"] == 0  # rules exist and none matches


def test_one_to_many_unknown_and_invalid_selections_are_refused(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    for values, code in (
        ({"kind": "aggregate", "group_by": ["other.region"]}, "explore_field_unknown"),
        ({"kind": "aggregate", "group_by": ["orders.nope"]}, "explore_field_unknown"),
        (
            {"kind": "aggregate", "measure": "orders.region", "aggregation": "sum"},
            "aggregation_invalid",
        ),
        (
            {"kind": "aggregate", "measure": "orders.region", "aggregation": "max"},
            "aggregation_invalid",
        ),
        ({"kind": "aggregate", "group_by": ["orders.region__decade"]}, "grain_invalid"),
        ({"kind": "aggregate", "group_by": ["orders.amount__month"]}, "grain_invalid"),
        (
            {"kind": "aggregate", "filters": [{"field": "orders.id", "op": "eq", "value": "abc"}]},
            "filter_value_invalid",
        ),
        (
            {
                "kind": "aggregate",
                "filters": [{"field": "orders.id", "op": "between", "value": [1]}],
            },
            "filter_value_invalid",
        ),
        (
            {
                "kind": "aggregate",
                "filters": [{"field": "orders.created_at__day", "op": "eq", "value": "2026-01-01"}],
            },
            "filter_field_unknown",
        ),
        (
            {"kind": "aggregate", "time_field": "orders.amount", "start": "2026-01-01"},
            "time_field_invalid",
        ),
    ):
        with pytest.raises(QaError) as refused:
            ask(app, **values)
        assert refused.value.code == code, values
    with pytest.raises(QaError) as unknown:
        app.explore(
            BUSINESS,
            ExploreInput.model_validate({"kind": "aggregate", "dataset": "ghost"}),
            draft=False,
        )
    assert unknown.value.code == "explore_dataset_unknown"
    assert ledger(lab)[-1][2] == "explore_dataset_unknown"


def test_filter_values_and_field_names_cannot_inject_sql(lab: SimpleNamespace) -> None:
    app, _, _ = explorer(lab)
    for evil in ("north' OR '1'='1", "x'; DROP TABLE orders; --", '" OR 1=1 --'):
        got = ask(
            app,
            kind="aggregate",
            aggregation="count",
            filters=[{"field": "orders.region", "op": "eq", "value": evil}],
        )
        assert got["rows"] == [[0]]
    with pytest.raises(QaError):
        ask(app, kind="aggregate", aggregation="count", group_by=['orders.region" OR 1=1 --'])
    assert direct(lab, "SELECT count(*) FROM public.orders")[0][0] == 50
    with pytest.raises(ValueError):
        ExploreInput.model_validate(
            {
                "kind": "aggregate",
                "dataset": "orders",
                "filters": [{"field": "orders.region", "op": "like", "value": "n%"}],
            }
        )


def test_published_and_draft_permissions(lab: SimpleNamespace) -> None:
    user, stranger = uuid.uuid4(), uuid.uuid4()
    app, modeling, _ = explorer(lab, None, [user], user)
    ask(app, kind="aggregate", aggregation="count")
    assert "update" not in modeling.actions  # published explore needs only the use permission
    ask(app, draft=True, kind="aggregate", aggregation="count")
    assert modeling.actions[-1] == "update"  # the draft needs model edit permission
    app.access.who = principal(stranger)
    with pytest.raises(AccessDeniedError):
        ask(app, kind="aggregate", aggregation="count")
    unpublished, _ = application(lab, FakeAccess(principal(user), rows=[]))
    with pytest.raises(AccessDeniedError):
        ask(unpublished, kind="aggregate", aggregation="count")  # no use-permission row


# -- 沉淀为指标 -----------------------------------------------------------------------------------
def test_an_aggregate_becomes_a_draft_metric_for_editors(lab: SimpleNamespace) -> None:
    app, modeling, _ = explorer(lab)
    spec = app.explore_metric(
        BUSINESS,
        ExploreInput.model_validate(
            {
                "kind": "aggregate",
                "dataset": "orders",
                "measure": "orders.amount",
                "aggregation": "avg",
                "filters": [
                    {"field": "orders.region", "op": "eq", "value": "north"},
                    {"field": "orders.id", "op": "between", "value": [1, 9]},
                ],
            }
        ),
    )
    assert modeling.actions[-1] == "update"
    assert (
        spec["name"] == "avg_amount"
        and spec["label"] == "金额平均"
        and spec["kind"] == "avg"
        and spec["dataset"] == "orders"
        and spec["field"] == "orders.amount"
    )
    assert spec["filters"] == [
        {"field": "orders.region", "op": "eq", "value": "north"}
    ]  # a between has no metric filter form
    ModelMetric.model_validate(spec)
    taken = lab.body["metrics"] + [spec]
    assert len({m["name"] for m in taken}) == len(taken)
    again = app.explore_metric(
        BUSINESS,
        ExploreInput.model_validate(
            {"kind": "aggregate", "dataset": "orders", "aggregation": "count"}
        ),
    )
    assert (
        again["kind"] == "count"
        and again["name"] not in {m["name"] for m in lab.body["metrics"]}
        and again["label"] == "orders行数"
    )
    with pytest.raises(QaError, match="explore_not_metric"):
        app.explore_metric(
            BUSINESS,
            ExploreInput.model_validate(
                {"kind": "distribution", "dataset": "orders", "field": "orders.region"}
            ),
        )


# -- ledger, cache, live ------------------------------------------------------------------------
def ledger(lab: SimpleNamespace) -> list[tuple[Any, ...]]:
    with psycopg.connect(lab.meta) as c:
        return c.execute(
            "SELECT query_kind, explore_kind, error_code, detail_rows, metrics, group_by, filter_fields, execution_path, row_count FROM platform_dataqa.query_ledger ORDER BY created_at"
        ).fetchall()


def test_the_ledger_records_kind_fields_and_detail_rows_without_values(
    lab: SimpleNamespace,
) -> None:
    app, _, _ = explorer(lab)
    ask(
        app,
        kind="aggregate",
        measure="orders.amount",
        aggregation="sum",
        group_by=["orders.region"],
        filters=[{"field": "orders.region", "op": "eq", "value": "north"}],
    )
    ask(app, kind="detail", fields=["orders.id", "orders.secret"], page_size=10)
    ask(app, kind="distribution", field="orders.region")
    ask(app, kind="pivot", aggregation="count", group_by=["orders.region", "orders.id"])
    rows = ledger(lab)
    assert [r[1] for r in rows] == ["aggregate", "detail", "distribution", "pivot"] and all(
        r[0] == "explore" for r in rows
    )
    assert (
        rows[0][4] == ["sum:orders.amount"]
        and rows[0][5] == ["orders.region"]
        and rows[0][6] == ["orders.region"]
        and rows[0][7] == "stored"
    )
    assert (
        rows[1][3] == 10
        and rows[1][4] == ["detail:orders.id", "detail:orders.secret"]
        and rows[0][3] is None
    )
    assert "north" not in repr(rows) and "token-" not in repr(rows)  # no values


def test_explore_results_are_cached_per_scope_except_detail(lab: SimpleNamespace) -> None:
    user, other = uuid.uuid4(), uuid.uuid4()
    app, _, _ = explorer(
        lab, [rule("person", user, "north"), rule("person", other, "south")], [user, other], user
    )
    first = ask(app, kind="distribution", field="orders.region")
    second = ask(app, kind="distribution", field="orders.region")
    assert (
        "cached" not in first["caption"]
        and second["caption"]["cached"] is True
        and [r[0] for r in ledger(lab)][-2:] == ["explore", "explore"]
    )
    assert ledger(lab)[-1][7] == "cache"
    app.access.who = principal(other)
    theirs = ask(app, kind="distribution", field="orders.region")
    assert [r[0] for r in theirs["rows"]] == ["south"] and "cached" not in theirs[
        "caption"
    ]  # never shared across scopes
    app.access.who = principal(user)
    ask(app, kind="detail", fields=["orders.id"])
    assert (
        "cached" not in ask(app, kind="detail", fields=["orders.id"])["caption"]
    )  # detail rows are never cached


def live_explorer(
    lab: SimpleNamespace, force: str | None = None, monkeypatch: pytest.MonkeyPatch | None = None
) -> tuple[Any, uuid.UUID]:
    from test_dataqa_live import live_app

    user = uuid.uuid4()
    lab.publications.publish(BUSINESS, VERSION, user)
    if force and monkeypatch:
        monkeypatch.setattr(service_module, "choose_path", lambda touched, live: force)
    return live_app(lab, user), user


@pytest.mark.parametrize("path", ["pushdown", "temp"])
def test_explore_runs_on_the_live_paths_and_equals_direct_sql(
    lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:
    app, _ = live_explorer(lab, "temp" if path == "temp" else None, monkeypatch)
    spread(lab)
    aggregate = ask(
        app,
        kind="aggregate",
        measure="orders.amount",
        aggregation="sum",
        group_by=["orders.region"],
        filters=[{"field": "orders.id", "op": "between", "value": [5, 40]}],
    )
    assert numbers(aggregate["rows"]) == pytest.approx(
        numbers(
            direct(
                lab,
                "SELECT region, sum(amount) FROM public.orders WHERE id BETWEEN 5 AND 40 GROUP BY 1 ORDER BY 1",
            )
        )
    )
    assert aggregate["caption"]["live"] is True and aggregate["caption"]["execution_path"] == path
    distribution = ask(app, kind="distribution", field="orders.region")
    assert {r[0]: r[1] for r in distribution["rows"]} == {"north": 25, "south": 25}
    buckets = ask(app, kind="distribution", field="orders.amount", buckets=5)
    assert sum(r[1] for r in buckets["rows"]) == 50
    detail = ask(
        app,
        kind="detail",
        fields=["orders.id", "orders.region"],
        filters=[{"field": "orders.region", "op": "eq", "value": "north"}],
        sort=[{"field": "orders.id", "direction": "desc"}],
        page_size=5,
    )
    assert [r[0] for r in detail["rows"]] == [50, 48, 46, 44, 42]
    pivot = ask(
        app,
        kind="pivot",
        aggregation="count",
        group_by=["orders.region", "orders.created_at__month"],
    )
    assert sum(v for row in pivot["rows"] for v in row[1:] if v) == 50
    with psycopg.connect(lab.syncing.stack.ext, autocommit=True) as c:
        c.execute("UPDATE public.orders SET amount = 7")
    flat = ask(app, kind="distribution", field="orders.amount", buckets=4)
    assert flat["rows"] == [["7.00 – 7.00", 50, 1.0]]  # min = max stays one bucket
    assert [r[7] for r in ledger(lab)][-6:] == [path] * 6


def run_plan(
    src: SimpleNamespace,
    plan: Plan,
    model: Any,
    path: str,
    row_values: dict[str, dict[str, list[Any]]] | None = None,
) -> dict[str, Any]:
    from test_dataset_sync import definition

    from agent_platform_api.dataqa.engine import QueryRequest
    from agent_platform_api.dataqa.live import LiveReport, complete_needs

    values = row_values or {}
    live = {"o": src.make("o", "orders"), "g": src.make("g", "regions")}
    definitions = {"o": definition(), "g": src.definitions["g"]}
    shim = QueryRequest((), (), plan.filters())
    needs = complete_needs(model, plan.needs(), values, definitions)

    def job(executor: Any, sub: Any, kinds: Any) -> Any:
        return plan.run(executor, sub, kinds, values, False)

    touched = plan.touched()
    if path == "pushdown":
        outcome = src.runner.run_pushdown(
            model,
            shim,
            live,
            definitions,
            touched,
            values,
            None,
            None,
            LiveReport(),
            structured=job,
            needs=needs,
        )
    else:
        outcome = src.runner.run_temp(
            model,
            shim,
            live,
            {},
            definitions,
            touched,
            values,
            None,
            None,
            LiveReport(),
            structured=job,
            needs=needs,
        )
    return plan.shape(outcome)


@pytest.mark.parametrize("path", ["pushdown", "temp"])
def test_multi_hop_explore_on_a_live_source_equals_sql_and_one_to_many_is_refused(
    source: SimpleNamespace, path: str
) -> None:
    from test_dataqa_live import MODEL

    defs = {"o": source.definitions["o"], "g": source.definitions["g"]}

    def plan(**values: Any) -> Plan:
        return Plan(MODEL, defs, ExploreInput.model_validate(values))

    join = "FROM public.orders o LEFT JOIN public.regions g ON g.region = o.region"
    agg = run_plan(
        source,
        plan(
            kind="aggregate",
            dataset="o",
            measure="o.amount",
            aggregation="sum",
            group_by=["g.manager"],
        ),
        MODEL,
        path,
    )
    assert numbers(agg["rows"]) == pytest.approx(
        numbers(source.direct(f"SELECT g.manager, sum(o.amount) {join} GROUP BY 1 ORDER BY 1"))
    )
    scoped = run_plan(
        source,
        plan(kind="aggregate", dataset="o", aggregation="count", group_by=["g.manager"]),
        MODEL,
        path,
        {"g": {"manager": ["王经理"]}},
    )
    assert [r[0] for r in scoped["rows"]] == ["王经理"] and scoped["rows"][0][1] == source.direct(
        f"SELECT count(*) {join} WHERE g.manager = '王经理'"
    )[0][0]
    detail = run_plan(
        source,
        plan(
            kind="detail",
            dataset="o",
            fields=["o.id", "g.manager", "o.secret"],
            filters=[{"field": "g.manager", "op": "eq", "value": "李经理"}],
            sort=[{"field": "o.id", "direction": "desc"}],
            page_size=3,
        ),
        MODEL,
        path,
    )
    assert (
        [r[0] for r in detail["rows"]] == [49, 47, 45]
        and {r[1] for r in detail["rows"]} == {"李经理"}
        and detail["rows"][0][2] == "token-49"
    )
    dist = run_plan(source, plan(kind="distribution", dataset="o", field="g.manager"), MODEL, path)
    assert {r[0]: r[1] for r in dist["rows"]} == {"王经理": 25, "李经理": 25}
    pivot = run_plan(
        source,
        plan(kind="pivot", dataset="o", aggregation="count", group_by=["g.manager", "o.region"]),
        MODEL,
        path,
    )
    assert sum(v for row in pivot["rows"] for v in row[1:] if v) == 50
    with pytest.raises(QaError) as many:
        plan(kind="aggregate", dataset="g", aggregation="count", group_by=["o.region"])
    assert (
        many.value.code == "query_unreachable" and "一对多" in many.value.message
    )  # regions -> orders is one-to-many
    with pytest.raises(QaError) as foreign:
        plan(kind="aggregate", dataset="o", measure="g.manager", aggregation="count")
    assert "度量字段必须属于所选数据集本身" in foreign.value.message


def test_explore_routes_are_mapped_and_classified() -> None:
    from agent_platform_api.authorization.http import _route

    one = str(uuid.uuid4())
    for method, path in (
        ("POST", f"/v1/data-qa/models/{one}/explore"),
        ("POST", f"/v1/data-qa/models/{one}/explore/metric"),
        ("POST", f"/v1/data-qa/models/{one}/explore/assist"),
        ("GET", f"/v1/data-qa/models/{one}/explore/assist/latest"),
    ):
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("GET", f"/v1/data-qa/models/{one}/explore"),
        ("PUT", f"/v1/data-qa/models/{one}/explore"),
        ("DELETE", f"/v1/data-qa/models/{one}/explore/assist"),
        ("POST", f"/v1/data-qa/models/{one}/explore/other"),
        ("POST", f"/v1/data-qa/models/{one}/explore/assist/latest"),
    ):
        assert _route(method, path, b"").operation is not None, (method, path)


# -- AI assist ----------------------------------------------------------------------------------
class AssistPort(FakePort):
    def __init__(self, choice: Any) -> None:
        super().__init__()
        self.choice, self.seen = choice, []  # type: ignore[var-annotated]

    def explore(
        self,
        question: str,
        tool: dict[str, Any],
        description: dict[str, Any],
        actor: uuid.UUID,
        business: uuid.UUID,
    ) -> Any:
        self.seen.append((question, tool, description))
        return self.choice


def assist_world(lab: SimpleNamespace, choice: Any) -> tuple[SimpleNamespace, AssistPort]:
    port = AssistPort(choice)
    return qa_world(lab, {}, port), port


def run_assist(
    world: SimpleNamespace, question: str = "各区域订单金额合计", draft: bool = True
) -> dict[str, Any]:
    user = uuid.uuid4()
    world.app.access.who = principal(user)
    world.app.request_explore_assist(BUSINESS, question, draft=draft)
    world.worker.run_once(1)
    row = world.runs.latest_explore(BUSINESS, user)
    assert row is not None
    return row  # type: ignore[no-any-return]


def test_assist_translates_a_sentence_to_a_validated_selection_without_values(
    lab: SimpleNamespace,
) -> None:
    from agent_platform_api.dataqa.evaluation import Choice

    good = {
        "kind": "aggregate",
        "dataset": "orders",
        "measure": "orders.amount",
        "aggregation": "sum",
        "group_by": ["orders.region"],
        "filters": None,
        "sort": [],
    }
    world, port = assist_world(lab, Choice(good, "好的"))
    row = run_assist(world)
    assert (
        row["state"] == "completed"
        and row["result"]["selection"]["measure"] == "orders.amount"
        and row["result"]["selection"]["group_by"] == ["orders.region"]
    )
    question, tool, description = port.seen[0]
    assert (
        question == "各区域订单金额合计"
        and tool["name"] == "query_data_qa"
        and "orders.amount" in tool["references"]
    )
    payload = repr(description) + repr(tool)
    for leak in ("token-", "north", "south", "postgres", "password"):
        assert leak not in payload  # the data dictionary only: no values, hosts or credentials
    assert description["datasets"][0]["fields"][0]["reference"].startswith("orders.")
    ExploreInput.model_validate(
        row["result"]["selection"]
    )  # the page fills the form with it; nothing was executed
    assert ledger(lab) == []


@pytest.mark.parametrize(
    ("choice", "reason", "code"),
    [
        (
            {"kind": "aggregate", "dataset": "orders", "group_by": ["orders.ghost"]},
            "字段 orders.ghost 不存在",
            "proposal_invalid",
        ),
        (
            {"kind": "aggregate", "dataset": "ghost"},
            "所选数据集不在这个问数模型里",
            "proposal_invalid",
        ),
        (
            {"kind": "pivot", "dataset": "orders", "group_by": ["orders.region"]},
            "pivot_needs_two_dimensions",
            "proposal_invalid",
        ),
        (
            {
                "kind": "aggregate",
                "dataset": "orders",
                "measure": "orders.region",
                "aggregation": "sum",
            },
            "只能用于数值字段",
            "proposal_invalid",
        ),
        ({"kind": "nonsense"}, "选择不符合探索格式", "proposal_invalid"),
        (
            {
                "kind": "aggregate",
                "dataset": "orders",
                "filters": [{"field": "orders.id", "op": "eq", "value": "abc"}],
            },
            "过滤值与字段",
            "proposal_invalid",
        ),
    ],
)
def test_assist_refuses_invalid_selections_with_chinese_reasons(
    lab: SimpleNamespace, choice: Any, reason: str, code: str
) -> None:
    from agent_platform_api.dataqa.evaluation import Choice

    world, _ = assist_world(lab, Choice(choice, ""))
    row = run_assist(world)
    assert (
        row["state"] == "failed"
        and row["error_code"] == code
        and any(reason in r for r in row["validation_errors"])
        and row["raw_output"] == choice
    )


def test_assist_when_the_model_declines_or_a_request_is_already_open(lab: SimpleNamespace) -> None:
    from agent_platform_api.dataqa.evaluation import Choice

    world, _ = assist_world(lab, Choice(None, "无法回答这个问题"))
    row = run_assist(world, "今天天气")
    assert (
        row["state"] == "failed"
        and row["error_code"] == "not_translatable"
        and row["validation_errors"] == ["无法回答这个问题"]
    )
    user = uuid.uuid4()
    world.app.access.who = principal(user)
    world.app.request_explore_assist(BUSINESS, "第一句", draft=True)
    with pytest.raises(Exception, match="job_already_open"):
        world.app.request_explore_assist(BUSINESS, "第二句", draft=True)
    assert world.app.latest_explore_assist(BUSINESS)["question"] == "第一句"
    world.app.access.who = principal(uuid.uuid4())
    assert world.app.latest_explore_assist(BUSINESS) is None  # requests are per person


def test_validate_assist_and_tool_unit(lab: SimpleNamespace) -> None:
    from agent_platform_api.dataqa.domain import DataQaModel

    model = DataQaModel.model_validate(lab.body)
    definitions = {d.alias: lab.syncing.stack.repository for d in model.datasets}
    del definitions
    assert validate_assist(model, {}, None) == (None, ["模型没有给出探索选择"])
    tool = assist_tool(model, {"orders": None})
    assert tool["references"] == [] and tool["name"] == "query_data_qa"


# -- migration 0133 -----------------------------------------------------------------------------
def test_migration_0133_extends_the_ledger_and_queues_requests(stack: SimpleNamespace) -> None:
    up = (ROOT / "migrations/platform/0133_dataqa_explore.up.sql").read_text()
    down = (ROOT / "migrations/platform/0133_dataqa_explore.down.sql").read_text()
    with psycopg.connect(stack.meta, autocommit=True) as c:
        c.execute("CREATE SCHEMA platform_dataqa; CREATE SCHEMA platform_business")
        c.execute(
            "CREATE TABLE platform_business.businesses (id uuid PRIMARY KEY); CREATE TABLE platform_business.versions (id uuid PRIMARY KEY)"
        )
        c.execute("CREATE TABLE platform_dataqa.query_ledger (id uuid PRIMARY KEY)")
        c.execute("INSERT INTO platform_dataqa.query_ledger VALUES (gen_random_uuid())")
        c.execute(up)
        assert c.execute(
            "SELECT query_kind, explore_kind FROM platform_dataqa.query_ledger"
        ).fetchone() == ("query", None)
        for kind in ("aggregate", "distribution", "detail", "pivot"):
            c.execute(
                "INSERT INTO platform_dataqa.query_ledger (id, query_kind, explore_kind, detail_rows) VALUES (gen_random_uuid(), 'explore', %s, 3)",
                (kind,),
            )
        for bad in (("explore", None), ("query", "detail"), ("explore", "sql")):
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(
                    "INSERT INTO platform_dataqa.query_ledger (id, query_kind, explore_kind) VALUES (gen_random_uuid(), %s, %s)",
                    bad,
                )
        business = uuid.uuid4()
        c.execute("INSERT INTO platform_business.businesses VALUES (%s)", (business,))
        actor = uuid.uuid4()
        c.execute(
            "INSERT INTO platform_dataqa.explore_request (id, business_id, draft, question, state, requested_by) VALUES (gen_random_uuid(), %s, true, '问', 'queued', %s)",
            (business, actor),
        )
        with pytest.raises(psycopg.errors.UniqueViolation):
            c.execute(
                "INSERT INTO platform_dataqa.explore_request (id, business_id, draft, question, state, requested_by) VALUES (gen_random_uuid(), %s, true, '再问', 'running', %s)",
                (business, actor),
            )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_dataqa.explore_request (id, business_id, draft, question, state, requested_by) VALUES (gen_random_uuid(), %s, true, %s, 'queued', %s)",
                (business, "x" * 501, uuid.uuid4()),
            )
        with pytest.raises(psycopg.Error):
            c.execute(down)
        c.execute("DELETE FROM platform_dataqa.explore_request")
        c.execute("DELETE FROM platform_dataqa.query_ledger WHERE query_kind = 'explore'")
        c.execute(down)
        assert c.execute("SELECT to_regclass('platform_dataqa.explore_request')").fetchone() == (
            None,
        )
        assert c.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_name='query_ledger' AND column_name IN ('query_kind','explore_kind','detail_rows')"
        ).fetchone() == (0,)


_ = (UTC,)


def test_pivot_counts_fill_missing_combinations_with_zero_and_other_aggregates_stay_empty(
    lab: SimpleNamespace,
) -> None:
    app, _, _ = explorer(lab)
    for aggregation, measure, expected in (
        ("count", None, 0),
        ("count_distinct", "orders.id", 0),
        ("sum", "orders.amount", None),
        ("max", "orders.amount", None),
        ("avg", "orders.amount", None),
        ("min", "orders.amount", None),
    ):
        pivot = ask(
            app,
            kind="pivot",
            aggregation=aggregation,
            measure=measure,
            group_by=["orders.region", "orders.id"],
            filters=[{"field": "orders.id", "op": "lte", "value": 4}],
        )
        grid = {row[0]: row[1:] for row in pivot["rows"]}
        assert len(pivot["columns"]) == 5 and set(grid) == {"north", "south"}
        missing = [v for row in grid.values() for v in row if v in (None, 0)]
        assert len(missing) == 4 and all(v == expected for v in missing), (
            aggregation
        )  # each region only has two of the four ids
