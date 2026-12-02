# ruff: noqa: E501
"""Handling time limits in analytics: projection, views, metrics, availability and scoping."""

from __future__ import annotations

import json
import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg import sql
from test_analytics_postgres import (
    ADMIN,
    BUSINESS,
    CLAIMER,
    V1,
    migrated,
    seed_source,
    with_params,
)
from test_process_analytics import (
    ADMINISTRATOR,
    USERS,
    resolver,
    rule,
    run,
)

from agent_platform_api.analytics.execution import AnalyticsError, ProcessAnalytics
from agent_platform_api.analytics.projection import Projection
from agent_platform_api.analytics.roles import apply_roles
from agent_platform_api.analytics.tools import analytics_tools
from agent_platform_api.analytics.views import AnalyticsViews, node_fact_view, view_name

PRE_CHANGE_METRICS = [
    "instance_count",
    "completed_count",
    "completion_rate",
    "avg_duration_hours",
    "median_duration_hours",
    "node_avg_duration_hours",
    "node_median_duration_hours",
    "node_backlog_count",
    "return_count",
    "transfer_count",
]
LIMIT_METRICS = ["overdue_count", "overdue_rate", "overdue_open_count", "process_overdue_count"]
NEVER = {"amount": 9999, "unit": "week"}
SOON = {"amount": 1, "unit": "minute"}
LATE = {"amount": 20, "unit": "minute"}  # the seeded submit handling took 30 minutes


def add_limits(
    src: str,
    submit: dict[str, Any] | None,
    review: dict[str, Any] | None,
    process: dict[str, Any] | None,
) -> None:
    with psycopg.connect(src) as c:
        row = c.execute(
            "SELECT snapshot FROM platform_business.versions WHERE id=%s", (V1,)
        ).fetchone()
        assert row is not None
        snapshot = row[0]
        runtime = snapshot["blueprint"]["runtime_definition"]
        for task in runtime["human_tasks"]:
            limit = {"submit": submit, "review": review}[task["node_id"]]
            if limit:
                task["time_limit"] = limit
        if process:
            runtime["process_time_limit"] = process
        c.execute(
            "UPDATE platform_business.versions SET snapshot=%s WHERE id=%s",
            (json.dumps(snapshot), V1),
        )


def build(limits: tuple[Any, Any, Any]) -> Iterator[SimpleNamespace]:
    assert ADMIN is not None
    names = [f"tl_{kind}_{uuid.uuid4().hex[:10]}" for kind in ("src", "dst")]
    suffix = uuid.uuid4().hex[:8]
    writer, reader = f"tl_writer_{suffix}", f"tl_reader_{suffix}"
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        for name in names:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        src, dst = with_params(ADMIN, dbname=names[0]), with_params(ADMIN, dbname=names[1])
        seed_source(src)
        if any(limits):
            add_limits(src, *limits)
        migrated(dst)
        apply_roles(
            ADMIN,
            dst,
            names[1],
            writer_password="w" + suffix,
            reader_password="r" + suffix,
            writer=writer,
            reader=reader,
        )
        writer_dsn = with_params(dst, user=writer, password="w" + suffix)
        reader_dsn = with_params(dst, user=reader, password="r" + suffix)
        Projection(src, writer_dsn).run_until_idle()
        AnalyticsViews(src, writer_dsn).refresh()
        yield SimpleNamespace(src=src, dst=dst, reader=reader_dsn, writer=writer_dsn)
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            for name in names:
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
                )
            for role in (writer, reader):
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


@pytest.fixture
def limited() -> Iterator[SimpleNamespace]:
    yield from build((LATE, NEVER, SOON))


@pytest.fixture
def unlimited() -> Iterator[SimpleNamespace]:
    yield from build((None, None, None))


@pytest.fixture
def open_overdue() -> Iterator[SimpleNamespace]:
    yield from build((NEVER, SOON, NEVER))


def service(stack: SimpleNamespace, rows: tuple[dict[str, Any], ...] = ()) -> ProcessAnalytics:
    return ProcessAnalytics(stack.reader, resolver(rows), row_cap=1000)


def scalar(dsn: str, query: str, *args: object) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as c:
        return c.execute(query, args).fetchall()


def test_projection_fills_limit_seconds_from_the_instances_own_version(
    limited: SimpleNamespace,
) -> None:
    nodes = dict(
        scalar(
            limited.dst,
            "SELECT node_id, max(time_limit_seconds) FROM analytics.node_fact GROUP BY node_id",
        )
    )
    assert nodes == {"submit": 1200, "review": 9999 * 604800}
    assert scalar(
        limited.dst, "SELECT DISTINCT time_limit_seconds FROM analytics.process_instance"
    ) == [(60,)]
    assert scalar(
        limited.dst, "SELECT count(*) FROM analytics.node_fact WHERE overdue IS NOT NULL"
    ) == [(0,)]


def test_no_limit_business_keeps_null_limits_and_unchanged_views(
    unlimited: SimpleNamespace,
) -> None:
    assert scalar(
        unlimited.dst,
        "SELECT count(*) FROM analytics.node_fact WHERE time_limit_seconds IS NOT NULL",
    ) == [(0,)]
    columns = {
        r[0]
        for r in scalar(
            unlimited.dst,
            "SELECT column_name FROM information_schema.columns WHERE table_schema='analytics_views' AND table_name IN (%s, %s)",
            node_fact_view(BUSINESS),
            view_name(BUSINESS),
        )
    }
    assert (
        "time_limit_seconds" not in columns and "overdue" in columns
    )  # overdue stays the stored NULL
    assert (
        service(unlimited).catalog(ADMINISTRATOR, BUSINESS)["metrics"]
        and [m["name"] for m in service(unlimited).catalog(ADMINISTRATOR, BUSINESS)["metrics"]]
        == PRE_CHANGE_METRICS
    )


def test_views_compute_overdue_when_queried(
    limited: SimpleNamespace, open_overdue: SimpleNamespace
) -> None:
    rows = scalar(
        limited.dst,
        f"SELECT node_id, state, overdue FROM analytics_views.{node_fact_view(BUSINESS)} ORDER BY node_id, task_id",
    )
    assert {(n, s, o) for n, s, o in rows} == {
        ("submit", "completed", True),
        ("review", "assigned", False),
    }
    assert scalar(limited.dst, f"SELECT overdue FROM analytics_views.{view_name(BUSINESS)}") == [
        (True,),
        (True,),
    ]
    rows = scalar(
        open_overdue.dst, f"SELECT node_id, overdue FROM analytics_views.{node_fact_view(BUSINESS)}"
    )
    assert {(n, o) for n, o in rows} == {("submit", False), ("review", True)}
    assert scalar(
        open_overdue.dst, f"SELECT overdue FROM analytics_views.{view_name(BUSINESS)}"
    ) == [(False,), (False,)]


def test_metrics_are_offered_and_counted_only_for_a_business_with_limits(
    limited: SimpleNamespace, unlimited: SimpleNamespace
) -> None:
    names = [m["name"] for m in service(limited).catalog(ADMINISTRATOR, BUSINESS)["metrics"]]
    assert names == PRE_CHANGE_METRICS + LIMIT_METRICS
    assert run(service(limited), ADMINISTRATOR, metrics=["overdue_count"]) == [[1]]
    assert run(service(limited), ADMINISTRATOR, metrics=["overdue_open_count"]) == [[0]]
    assert run(service(limited), ADMINISTRATOR, metrics=["overdue_rate"]) == [
        [pytest.approx(1 / 3)]
    ]
    assert run(service(limited), ADMINISTRATOR, metrics=["process_overdue_count"]) == [[2]]
    by_node = run(service(limited), ADMINISTRATOR, metrics=["overdue_count"], group_by=["node"])
    assert {tuple(r) for r in by_node} >= {("提交", 1)} or {tuple(r) for r in by_node} >= {
        ("提交", 1.0)
    }
    with pytest.raises(AnalyticsError):
        run(service(unlimited), ADMINISTRATOR, metrics=["overdue_count"])
    with pytest.raises(AnalyticsError):
        run(service(unlimited), ADMINISTRATOR, metrics=["process_overdue_count"])


def test_open_overdue_handlings_are_counted_open(open_overdue: SimpleNamespace) -> None:
    svc = service(open_overdue)
    assert run(svc, ADMINISTRATOR, metrics=["overdue_count"]) == [[2]]
    assert run(svc, ADMINISTRATOR, metrics=["overdue_open_count"]) == [[2]]
    assert run(svc, ADMINISTRATOR, metrics=["overdue_rate"]) == [[pytest.approx(2 / 3)]]
    assert run(svc, ADMINISTRATOR, metrics=["process_overdue_count"]) == [[0]]


def test_own_nodes_users_count_only_their_own_node_facts(open_overdue: SimpleNamespace) -> None:
    svc = service(open_overdue)
    # CLAIMER handles one of the two overdue review tasks
    assert run(svc, USERS[CLAIMER], metrics=["overdue_count"]) == [[1]]
    assert run(svc, USERS[CLAIMER], metrics=["overdue_open_count"]) == [[1]]
    full = service(open_overdue, (rule(CLAIMER, "all", "all_nodes"),))
    assert run(full, USERS[CLAIMER], metrics=["overdue_count"]) == [[2]]


def test_tool_schema_of_a_business_without_limits_is_unchanged() -> None:
    schema = analytics_tools(((str(BUSINESS), "测试业务"),))[0]["parameters"]["properties"][
        "metrics"
    ]
    assert schema["items"]["enum"] == PRE_CHANGE_METRICS
    assert schema["description"] == "；".join(
        f"{n}={label}"
        for n, label in zip(
            PRE_CHANGE_METRICS,
            [
                "流程数量",
                "完成数",
                "完成率",
                "平均处理时长（小时）",
                "中位处理时长（小时）",
                "节点平均处理时长（小时）",
                "节点中位处理时长（小时）",
                "节点积压数",
                "退回次数",
                "转交次数",
            ],
            strict=True,
        )
    )
    same = analytics_tools(((str(BUSINESS), "测试业务", (), (), ()),))
    assert same == analytics_tools(((str(BUSINESS), "测试业务", (), ()),))
    assert (
        analytics_tools(((str(BUSINESS), "测试业务", (), ()),))[0]["parameters"]["properties"][
            "metrics"
        ]
        == schema
    )


def test_tool_schema_adds_only_the_defined_limit_metrics() -> None:
    def metrics(limits: tuple[str, ...]) -> list[str]:
        tool = analytics_tools(((str(BUSINESS), "x", (), (), limits),))[0]
        return list(tool["parameters"]["properties"]["metrics"]["items"]["enum"])

    assert metrics(("node",)) == PRE_CHANGE_METRICS + LIMIT_METRICS[:3]
    assert metrics(("process",)) == PRE_CHANGE_METRICS + LIMIT_METRICS[3:]
    assert metrics(("node", "process")) == PRE_CHANGE_METRICS + LIMIT_METRICS


def test_a_cancelled_instance_without_completion_is_not_process_overdue(
    limited: SimpleNamespace,
) -> None:
    svc = service(limited)
    assert run(svc, ADMINISTRATOR, metrics=["process_overdue_count"]) == [[2]]
    with psycopg.connect(limited.writer) as c:
        c.execute(
            "UPDATE analytics.process_instance SET workflow_state = 'cancelled', completed_at = NULL"
            " WHERE instance_id = (SELECT instance_id FROM analytics.process_instance"
            " ORDER BY instance_id LIMIT 1)"
        )
    assert scalar(
        limited.dst,
        f"SELECT overdue FROM analytics_views.{view_name(BUSINESS)} WHERE workflow_state = 'cancelled'",
    ) == [(None,)]
    assert run(svc, ADMINISTRATOR, metrics=["process_overdue_count"]) == [[1]]


def baseline(dsn: str, query: str) -> Any:
    return scalar(dsn, query)[0][0]


def test_a_ratio_metric_can_be_queried_with_simple_metrics_and_other_ratios(
    open_overdue: SimpleNamespace,
) -> None:
    svc = service(open_overdue)
    node = f"analytics_views.{node_fact_view(BUSINESS)}"
    process = f"analytics_views.{view_name(BUSINESS)}"
    overdue = baseline(open_overdue.dst, f"SELECT count(*) FROM {node} WHERE overdue")
    limited_count = baseline(
        open_overdue.dst, f"SELECT count(*) FROM {node} WHERE overdue IS NOT NULL"
    )
    open_overdue_count = baseline(
        open_overdue.dst,
        f"SELECT count(*) FROM {node} WHERE overdue AND state NOT IN ('completed','cancelled')",
    )
    instances = baseline(open_overdue.dst, f"SELECT count(*) FROM {process}")
    completed = baseline(
        open_overdue.dst, f"SELECT count(*) FROM {process} WHERE workflow_state = 'completed'"
    )
    rate = overdue / limited_count
    assert run(svc, ADMINISTRATOR, metrics=["overdue_count", "overdue_rate"]) == [
        [overdue, pytest.approx(rate)]
    ]
    assert run(svc, ADMINISTRATOR, metrics=["overdue_open_count", "overdue_rate"]) == [
        [open_overdue_count, pytest.approx(rate)]
    ]
    assert run(
        svc, ADMINISTRATOR, metrics=["overdue_rate", "overdue_open_count", "overdue_count"]
    ) == [[pytest.approx(rate), open_overdue_count, overdue]]
    assert run(svc, ADMINISTRATOR, metrics=["instance_count", "completion_rate"]) == [
        [instances, pytest.approx(completed / instances)]
    ]
    assert run(svc, ADMINISTRATOR, metrics=["completed_count", "completion_rate"]) == [
        [completed, pytest.approx(completed / instances)]
    ]
    assert run(
        svc, ADMINISTRATOR, metrics=["completion_rate", "completed_count", "instance_count"]
    ) == [[pytest.approx(completed / instances), completed, instances]]


def test_a_ratio_metric_with_a_process_metric_and_grouping(limited: SimpleNamespace) -> None:
    svc = service(limited)
    node = f"analytics_views.{node_fact_view(BUSINESS)}"
    with pytest.raises(
        AnalyticsError, match="metrics_cannot_be_mixed"
    ):  # node and process metrics, by design
        run(svc, ADMINISTRATOR, metrics=["overdue_rate", "process_overdue_count"])
    by_node = run(svc, ADMINISTRATOR, metrics=["overdue_count", "overdue_rate"], group_by=["node"])
    expected = {
        r[0]: (r[1], r[2] / r[1])
        for r in scalar(
            limited.dst,
            f"SELECT node_name, count(*) FILTER (WHERE overdue IS NOT NULL), count(*) FILTER (WHERE overdue) FROM {node} GROUP BY node_name",
        )
    }
    got = {r[0]: (r[1], r[2]) for r in by_node}
    assert set(got) == set(expected)
    for name, (limited_count, rate) in expected.items():
        assert got[name][1] == pytest.approx(rate) and got[name][0] == round(rate * limited_count)
    by_time = run(
        svc,
        ADMINISTRATOR,
        metrics=["instance_count", "completion_rate"],
        group_by=["time"],
        grain="month",
    )
    assert [row[1:] for row in by_time] == [[2, 0.0]]
