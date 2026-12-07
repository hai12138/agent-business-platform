# ruff: noqa: E501
"""Process analytics: permission scope, SQL rewrite and end-to-end numbers (scratch databases)."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
import sqlglot
from metricflow.engine.metricflow_engine import MetricFlowQueryRequest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from sqlglot import exp
from test_analytics_postgres import (
    ADMIN,
    APPLICANT,
    BUSINESS,
    CLAIMER,
    DELEGATE,
    F_AMOUNT,
    F_NAME,
    F_NOTE,
    OTHER,
    TENANT,
    V1,
    databases,  # noqa: F401 - fixture
    migrated,
    seed_source,
    with_params,
)

from agent_platform_api.analytics.execution import (
    AnalyticsError,
    BusinessCatalog,
    ProcessAnalytics,
    ProcessQuery,
    literal,
    rewrite_sql,
    visible_fields,
)
from agent_platform_api.analytics.projection import Projection
from agent_platform_api.analytics.results import ResultStore
from agent_platform_api.analytics.roles import apply_roles
from agent_platform_api.analytics.scope import ProcessScope, ProcessScopeResolver, VersionScope
from agent_platform_api.analytics.semantic import FieldDef, build_engine
from agent_platform_api.analytics.tools import AnalyticsTools, analytics_tools
from agent_platform_api.analytics.views import AnalyticsViews
from agent_platform_api.authorization.domain import PrincipalFacts, Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

MANAGES_TENANCY = True
USERS = {u: Subject(u, SubjectKind.HUMAN) for u in (APPLICANT, CLAIMER, DELEGATE, OTHER)}
ADMINISTRATOR = Subject(uuid.uuid4(), SubjectKind.HUMAN)
STRANGER = Subject(uuid.uuid4(), SubjectKind.HUMAN)
FIELDS = (
    FieldDef("f_applicant_name", F_NAME, "text", "姓名"),
    FieldDef("f_amount", F_AMOUNT, "decimal", "金额"),
    FieldDef("f_note", F_NOTE, "text", "备注"),
)
CATALOG = BusinessCatalog(
    BUSINESS,
    (V1,),
    FIELDS,
    {"submit": (F_NAME, F_AMOUNT), "review": (F_NOTE,)},
    {"submit": "提交", "review": "审核"},
)


class FakeAccess:
    def __init__(self, rows: tuple[dict[str, Any], ...] = ()) -> None:
        self.rows = rows
        self.repository = SimpleNamespace(subject_policies=lambda _b: self.rows)

    def tenant_principal(self, subject: Subject) -> tuple[PrincipalFacts, bool]:
        tenants = () if subject == STRANGER else (TENANT,)
        return PrincipalFacts(subject, enabled=True, tenant_ids=tenants), subject == ADMINISTRATOR


def resolver(rows: tuple[dict[str, Any], ...] = ()) -> ProcessScopeResolver:
    return ProcessScopeResolver(FakeAccess(rows), lambda _b: (V1,), lambda _b: TENANT)  # type: ignore[arg-type]


def rule(
    user: uuid.UUID, scope: str, fields: str | None, version: uuid.UUID | None = V1
) -> dict[str, Any]:
    return {
        "subject": {"kind": "person", "user_ids": [str(user)]},
        "action": "read",
        "resource_type": "business_resource",
        "effect": "allow",
        "data_scope": scope,
        "field_scope": fields,
        "resource_ids": [],
        "environment": "TEST",
        "business_version_id": version,
    }


# -- permission scope -------------------------------------------------------------------------
def test_scope_administrator_default_rules_and_tenant_check() -> None:
    admin = resolver().resolve(ADMINISTRATOR, BUSINESS)
    assert admin.administrator and admin.sees_all_fields
    assert [(v.instances, v.fields) for v in admin.versions] == [("all", "all_nodes")]
    member = resolver().resolve(USERS[CLAIMER], BUSINESS)
    assert [(v.instances, v.fields) for v in member.versions] == [("participant", "own_nodes")]
    assert not member.sees_all_fields
    with pytest.raises(AccessDeniedError):
        resolver().resolve(STRANGER, BUSINESS)  # not in the business tenant
    with pytest.raises(AccessDeniedError):
        ProcessScopeResolver(FakeAccess(), lambda _b: (V1,), lambda _b: None).resolve(  # type: ignore[arg-type]
            ADMINISTRATOR, BUSINESS
        )


def test_scope_configured_rules_widest_wins_and_are_version_pinned() -> None:
    rows = (
        rule(CLAIMER, "all", "own_nodes"),
        rule(DELEGATE, "instance_participant", "all_nodes"),
        rule(OTHER, "all", "all_nodes", uuid.uuid4()),  # pinned to another version
    )

    def scope(who: uuid.UUID) -> list[tuple[str, str]]:
        return [
            (v.instances, v.fields) for v in resolver(rows).resolve(USERS[who], BUSINESS).versions
        ]

    assert scope(CLAIMER) == [("all", "own_nodes")]
    assert scope(DELEGATE) == [("participant", "all_nodes")]
    assert scope(OTHER) == [("participant", "own_nodes")]
    wide = rows + (rule(CLAIMER, "instance_participant", "all_nodes", None),)
    assert [
        (v.instances, v.fields) for v in resolver(wide).resolve(USERS[CLAIMER], BUSINESS).versions
    ] == [("all", "all_nodes")]


def test_visible_fields_follow_handled_nodes_and_applicant_start_fields() -> None:
    own = ProcessScope(
        BUSINESS, TENANT, CLAIMER, False, (VersionScope(V1, "participant", "own_nodes"),)
    )
    assert visible_fields(own, CATALOG, frozenset({"review"}), False) == {F_NOTE}
    assert visible_fields(own, CATALOG, frozenset({"submit"}), False) == {F_NAME, F_AMOUNT}
    assert visible_fields(own, CATALOG, frozenset(), False) == frozenset()
    wide = ProcessScope(BUSINESS, TENANT, CLAIMER, False, (VersionScope(V1, "all", "all_nodes"),))
    assert visible_fields(wide, CATALOG, frozenset(), False) == {F_NAME, F_AMOUNT, F_NOTE}


# -- SQL rewrite ------------------------------------------------------------------------------
def compiled(metric: str = "instance_count", groups: list[str] | None = None) -> str:
    engine = build_engine(BUSINESS, list(FIELDS))
    request = MetricFlowQueryRequest.create(metric_names=[metric], group_by_names=groups or [])
    return str(engine.explain(request).sql_statement.sql)


def member_scope() -> ProcessScope:
    return ProcessScope(
        BUSINESS, TENANT, CLAIMER, False, (VersionScope(V1, "participant", "own_nodes"),)
    )


def test_rewrite_replaces_every_base_view_with_a_scoped_subquery() -> None:
    out = rewrite_sql(compiled(), member_scope(), CATALOG, frozenset())
    tree = sqlglot.parse_one(out, read="postgres")
    tables = {t.name for t in tree.find_all(exp.Table)}
    assert (
        f"p_{BUSINESS.hex}" in tables and f"pa_{BUSINESS.hex}" in tables
    )  # base reference now sits inside the scoped subquery
    assert str(CLAIMER) in out and str(V1) in out
    node = rewrite_sql(
        compiled("node_backlog_count", ["node_task__node_name"]),
        member_scope(),
        CATALOG,
        frozenset(),
    )
    assert f"handler_id = '{CLAIMER}'" in node
    admin = ProcessScope(
        BUSINESS, TENANT, ADMINISTRATOR.id, True, (VersionScope(V1, "all", "all_nodes"),)
    )
    assert "pa_" not in rewrite_sql(compiled(), admin, CATALOG, frozenset())


def test_rewrite_refuses_other_tables_multiple_statements_and_non_selects() -> None:
    scope = member_scope()
    for bad in (
        "SELECT 1 FROM analytics_views.p_" + uuid.uuid4().hex,
        "SELECT * FROM analytics.process_instance",
        "SELECT * FROM public.accounts",
        "SELECT 1; SELECT 2",
        "DELETE FROM analytics_views.p_" + BUSINESS.hex,
        f"SELECT pg_sleep(10) FROM analytics_views.p_{BUSINESS.hex}",
        "SELECT (",
    ):
        with pytest.raises(AnalyticsError):
            rewrite_sql(bad, scope, CATALOG, frozenset())


def test_filter_values_are_typed_and_cannot_break_out() -> None:
    assert literal("a'b", "text") == "'a''b'"
    assert literal(5, "integer") == "5" and literal("2026-01-02", "date") == "'2026-01-02'"
    assert literal(True, "boolean") == "true"
    for bad, kind in (
        ("x'; DROP TABLE t; --\x00", "text"),
        ("{{ Dimension('x') }}", "text"),
        ("1; 2", "integer"),
        ("nan", "decimal"),
        ("tomorrow", "date"),
        ("yes", "boolean"),
        ("a\\b", "text"),
    ):
        with pytest.raises(AnalyticsError):
            literal(bad, kind)


# -- end to end on scratch databases -----------------------------------------------------------
@pytest.fixture
def stack(databases: tuple[str, str]) -> Iterator[Any]:  # noqa: F811
    src, dst = databases
    ids = seed_source(src)
    migrated(dst)
    suffix = uuid.uuid4().hex[:8]
    writer, reader = f"pa_writer_{suffix}", f"pa_reader_{suffix}"
    database = str(conninfo_to_dict(dst)["dbname"])
    assert ADMIN is not None
    apply_roles(
        ADMIN,
        dst,
        database,
        writer_password="w" + suffix,
        reader_password="r" + suffix,
        writer=writer,
        reader=reader,
    )
    writer_dsn = with_params(dst, user=writer, password="w" + suffix)
    reader_dsn = with_params(dst, user=reader, password="r" + suffix)
    Projection(src, writer_dsn).run_until_idle()
    AnalyticsViews(src, writer_dsn).refresh()
    try:
        yield SimpleNamespace(src=src, dst=dst, reader=reader_dsn, writer=writer_dsn, ids=ids)
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
            )
            for role in (writer, reader):
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def service(stack: Any, rows: tuple[dict[str, Any], ...] = (), cap: int = 1000) -> ProcessAnalytics:
    return ProcessAnalytics(stack.reader, resolver(rows), row_cap=cap)


def run(svc: ProcessAnalytics, who: Subject, **query: Any) -> dict[Any, Any] | list[list[Any]]:
    result = svc.query(who, BUSINESS, ProcessQuery.model_validate(query))
    return result.rows


def test_numbers_match_hand_written_baseline_for_admin_participant_and_own_nodes(
    stack: Any,
) -> None:
    svc = service(stack)
    baseline = psycopg.connect(stack.src)
    # instance 1 (applicant) is running; instance 2 (OTHER) is running, both started at T0
    assert run(svc, ADMINISTRATOR, metrics=["instance_count"]) == [[2]]
    assert run(svc, ADMINISTRATOR, metrics=["completed_count"]) == [[0]]
    assert run(svc, ADMINISTRATOR, metrics=["node_backlog_count"]) == [
        [2]
    ]  # two assigned review tasks
    assert run(svc, ADMINISTRATOR, metrics=["return_count"]) == [[1]]
    assert run(svc, ADMINISTRATOR, metrics=["transfer_count"]) == [[2]]
    expected = baseline.execute("SELECT count(*) FROM platform_runtime.instances").fetchone()
    assert expected is not None and run(svc, ADMINISTRATOR, metrics=["instance_count"]) == [
        [expected[0]]
    ]
    # CLAIMER takes part in instance 1 only
    assert run(svc, USERS[CLAIMER], metrics=["instance_count"]) == [[1]]
    assert run(svc, USERS[DELEGATE], metrics=["instance_count"]) == [[1]]
    assert run(svc, USERS[APPLICANT], metrics=["instance_count"]) == [[1]]
    # a person with no part sees no rows at all
    assert run(svc, USERS[OTHER], metrics=["instance_count"]) == [
        [1]
    ]  # OTHER applied for instance 2
    # own_nodes: node facts only where the caller is the handler
    assert run(svc, USERS[CLAIMER], metrics=["node_backlog_count"]) == [[1]]
    assert run(svc, USERS[APPLICANT], metrics=["node_backlog_count"]) == [[0]]
    # a configured "all instances" rule widens the instances but keeps own-node facts
    widened = service(stack, (rule(CLAIMER, "all", "own_nodes"),))
    assert run(widened, USERS[CLAIMER], metrics=["instance_count"]) == [[2]]
    assert run(widened, USERS[CLAIMER], metrics=["node_backlog_count"]) == [[1]]
    full = service(stack, (rule(CLAIMER, "all", "all_nodes"),))
    assert run(full, USERS[CLAIMER], metrics=["node_backlog_count"]) == [[2]]
    baseline.close()


def test_field_visibility_group_by_and_masking(stack: Any) -> None:
    svc = service(stack)
    with pytest.raises(AnalyticsError) as denied:
        run(svc, USERS[CLAIMER], metrics=["instance_count"], group_by=[f"field:{F_NAME}"])
    assert denied.value.code == "field_not_visible" and denied.value.status == 403
    with pytest.raises(AnalyticsError):
        run(
            svc,
            USERS[CLAIMER],
            metrics=["instance_count"],
            filters=[{"field": f"field:{F_AMOUNT}", "op": "gt", "value": 1}],
        )
    # the claimer handled the review node: its field is usable, values only where handled
    rows = run(svc, USERS[CLAIMER], metrics=["instance_count"], group_by=[f"field:{F_NOTE}"])
    assert rows == [["ok", 1]]
    # an administrator may use any field
    assert run(svc, ADMINISTRATOR, metrics=["instance_count"], group_by=[f"field:{F_NAME}"])
    with pytest.raises(AnalyticsError):
        run(svc, ADMINISTRATOR, metrics=["instance_count"], group_by=["field:" + str(uuid.uuid4())])


def test_grouping_filters_time_and_caption(stack: Any) -> None:
    svc = service(stack)
    result = svc.query(
        ADMINISTRATOR,
        BUSINESS,
        ProcessQuery.model_validate(
            {
                "metrics": ["instance_count"],
                "group_by": ["department", "time"],
                "grain": "month",
                "time_range": {"start": "2026-11-01", "end": "2026-11-30"},
                "filters": [{"field": "status", "op": "eq", "value": "处理中"}],
            }
        ),
    )
    keys = [c["key"] for c in result.columns]
    assert "instance_count" in keys and any("applicant_unit_name" in k for k in keys)
    assert result.caption["metrics"] == ["流程数量"] and result.caption["data_as_of"]
    assert sum(row[keys.index("instance_count")] for row in result.rows) == 2
    none = svc.query(
        ADMINISTRATOR,
        BUSINESS,
        ProcessQuery.model_validate(
            {
                "metrics": ["instance_count"],
                "filters": [{"field": "status", "op": "eq", "value": "已完成"}],
            }
        ),
    )
    assert none.rows == [[None]]
    node = svc.query(
        ADMINISTRATOR,
        BUSINESS,
        ProcessQuery.model_validate({"metrics": ["node_avg_duration_hours"], "group_by": ["node"]}),
    )
    by_node = {r[0]: r[1] for r in node.rows}
    assert by_node.get("提交") == pytest.approx(0.5)  # 1800 seconds


def test_errors_row_cap_other_tenant_and_node_metric_rules(stack: Any) -> None:
    svc = service(stack, cap=1)
    with pytest.raises(AnalyticsError) as big:
        run(svc, ADMINISTRATOR, metrics=["instance_count"], group_by=["applicant"])
    assert big.value.code == "result_too_large"
    with pytest.raises(AnalyticsError):
        run(service(stack), ADMINISTRATOR, metrics=["no_such_metric"])
    with pytest.raises(AnalyticsError):
        run(service(stack), ADMINISTRATOR, metrics=["instance_count", "node_backlog_count"])
    with pytest.raises(AnalyticsError):
        run(service(stack), ADMINISTRATOR, metrics=["instance_count"], group_by=["node"])
    with pytest.raises(AccessDeniedError):
        run(service(stack), STRANGER, metrics=["instance_count"])
    catalog = service(stack).catalog(USERS[CLAIMER], BUSINESS)
    assert (
        catalog["ready"]
        and {f["id"] for f in catalog["fields"]} == {F_NOTE}
        and catalog["data_as_of"]
    )
    assert {m["name"] for m in catalog["metrics"]} >= {
        "instance_count",
        "completion_rate",
        "node_backlog_count",
    }
    assert "overdue_count" not in {
        m["name"] for m in catalog["metrics"]
    }  # no overdue data is recorded


def test_agent_tools_run_as_the_user_and_keep_values_out_of_the_ledger(stack: Any) -> None:
    store = ResultStore()
    blocked_ids: set[str] = set()
    tools = AnalyticsTools(
        service(stack), store, lambda _b, fields, _p: frozenset(blocked_ids & set(fields))
    )
    declared = analytics_tools(((str(BUSINESS), "测试业务"),))
    assert [t["name"] for t in declared] == ["query_process_metrics", "show_chart"]
    assert declared[0]["parameters"]["properties"]["business"]["enum"] == [str(BUSINESS)]
    model, ledger = tools.run(
        "query_process_metrics",
        {"business": str(BUSINESS), "metrics": ["instance_count"], "group_by": ["applicant"]},
        USERS[CLAIMER],
        frozenset({BUSINESS}),
        0,
    )
    assert (
        model["行数"] == 1
        and model["数据"]
        and "data" not in ledger
        and "rows" in ledger
        and "caption" in ledger
    )
    # the model reads Chinese keys only (no internal English field names to echo back)
    assert not any(key.isascii() for key in model) and "数据截至" in model["口径"]
    spec_model, spec = tools.run(
        "show_chart",
        {
            "result_id": model["结果编号"],
            "type": "bar",
            "x": "instance__applicant_id",
            "y": ["instance_count"],
        },
        USERS[CLAIMER],
        frozenset({BUSINESS}),
        1,
    )
    assert spec["type"] == "bar" and spec["result_id"] == model["结果编号"]
    assert list(spec_model) == ["图表"]
    from agent_platform_api.agent.errors import AgentError

    with pytest.raises(AgentError):  # another caller cannot chart someone else's result
        tools.run(
            "show_chart",
            {
                "result_id": model["结果编号"],
                "type": "bar",
                "x": "instance__applicant_id",
                "y": ["instance_count"],
            },
            USERS[OTHER],
            frozenset({BUSINESS}),
            0,
        )
    with pytest.raises(AgentError):  # business not assembled
        tools.run(
            "query_process_metrics",
            {"business": str(BUSINESS), "metrics": ["instance_count"]},
            USERS[CLAIMER],
            frozenset(),
            0,
        )
    with pytest.raises(AgentError):  # field not visible surfaces as a tool error
        tools.run(
            "query_process_metrics",
            {
                "business": str(BUSINESS),
                "metrics": ["instance_count"],
                "group_by": [f"field:{F_NAME}"],
            },
            USERS[CLAIMER],
            frozenset({BUSINESS}),
            0,
        )
    # an egress policy that blocks one field masks it for the model only
    blocked_ids.add(F_NOTE)
    masked, _ledger = tools.run(
        "query_process_metrics",
        {"business": str(BUSINESS), "metrics": ["instance_count"], "group_by": [f"field:{F_NOTE}"]},
        USERS[CLAIMER],
        frozenset({BUSINESS}),
        0,
    )
    assert masked["数据"] == [["已屏蔽", 1]] and masked["已屏蔽列"] == ["备注"]
    shown = store.get(uuid.UUID(masked["结果编号"]), CLAIMER)
    assert shown is not None and shown.result.rows == [
        ["ok", 1]
    ]  # the user's table keeps the value
    blocked_ids.clear()
    open_data, _ = tools.run(
        "query_process_metrics",
        {"business": str(BUSINESS), "metrics": ["instance_count"], "group_by": [f"field:{F_NOTE}"]},
        USERS[CLAIMER],
        frozenset({BUSINESS}),
        0,
    )
    assert open_data["数据"] == [["ok", 1]] and "已屏蔽列" not in open_data
    unconfigured = AnalyticsTools(service(stack), ResultStore(), None)
    with pytest.raises(AgentError):  # field values never reach the model without an egress decision
        unconfigured.run(
            "query_process_metrics",
            {
                "business": str(BUSINESS),
                "metrics": ["instance_count"],
                "group_by": [f"field:{F_NOTE}"],
            },
            USERS[CLAIMER],
            frozenset({BUSINESS}),
            0,
        )
    with pytest.raises(AgentError):
        tools.run(
            "query_process_metrics",
            {"business": str(BUSINESS), "metrics": ["instance_count"]},
            USERS[CLAIMER],
            frozenset({BUSINESS}),
            6,
        )  # per-turn cap
    assert (
        store.get(uuid.UUID(model["结果编号"]), CLAIMER) is not None
        and store.get(uuid.UUID(model["结果编号"]), OTHER) is None
    )


def test_database_result_store_is_shared_owner_bound_and_expiring(stack: Any) -> None:
    from agent_platform_api.analytics.results import DatabaseResultStore

    result = service(stack).query(
        ADMINISTRATOR, BUSINESS, ProcessQuery.model_validate({"metrics": ["instance_count"]})
    )
    store = DatabaseResultStore(stack.writer, stack.reader)
    other = DatabaseResultStore(stack.writer, stack.reader)  # a second process sees the same rows
    stored = store.put(ADMINISTRATOR.id, BUSINESS, result)
    shown = other.get(stored.result_id, ADMINISTRATOR.id)
    assert (
        shown is not None
        and shown.result.rows == result.rows
        and shown.result.caption == result.caption
    )
    assert other.get(stored.result_id, CLAIMER) is None
    assert (
        DatabaseResultStore(stack.writer, stack.reader, ttl_seconds=-1).get(
            stored.result_id, ADMINISTRATOR.id
        )
        is None
    )
