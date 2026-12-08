# ruff: noqa: E501
"""STAGE-E6 on a real analytics database: 问数 queries over caller-scoped process data joined with a
stored dataset give exactly what direct SQL with the same process scope gives."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from test_analytics_postgres import (  # noqa: F401  (fixture)
    ADMIN,
    APPLICANT,
    BUSINESS,
    F_NAME,
    F_NOTE,
    OTHER,
    TENANT,
    V1,
    databases,
    migrated,
    seed_source,
    with_params,
)

from agent_platform_api.analytics.execution import ProcessAnalytics
from agent_platform_api.analytics.projection import Projection
from agent_platform_api.analytics.roles import apply_roles
from agent_platform_api.analytics.scope import ProcessScope, VersionScope
from agent_platform_api.analytics.views import AnalyticsViews, view_name
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.dataqa.domain import DataQaModel
from agent_platform_api.dataqa.engine import DatasetFacts, QaError, QueryRequest
from agent_platform_api.dataqa.process_exec import process_facts
from agent_platform_api.dataqa.service import DataQaApplication
from agent_platform_api.dataqa.viewsets import create_dataset_views
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.storage import TableInfo

pytestmark = [pytest.mark.integration, pytest.mark.skipif(ADMIN is None, reason="test DB required")]

STRANGER = uuid.uuid4()
PEOPLE, ORDERS = uuid.uuid4(), uuid.uuid4()


class Resolver:
    def __init__(self, scope: ProcessScope) -> None:
        self.scope = scope

    def resolve(self, subject: Subject, business_id: uuid.UUID) -> ProcessScope:
        assert business_id == BUSINESS
        return self.scope


def scope(
    subject: uuid.UUID,
    instances: str = "participant",
    fields: str = "own_nodes",
    *,
    admin: bool = False,
) -> ProcessScope:
    if admin:
        instances, fields = "all", "all_nodes"
    return ProcessScope(BUSINESS, TENANT, subject, admin, (VersionScope(V1, instances, fields),))  # type: ignore[arg-type]


def model(*, fields: list[tuple[str, str, str]] | None = None, orders: bool = False) -> DataQaModel:
    pinned = fields or [(F_NAME, "f_applicant_name", "text"), (F_NOTE, "f_note", "text")]
    data: dict[str, Any] = {
        "datasets": [{"alias": "pe", "dataset_id": str(PEOPLE), "revision": 1}],
        "processes": [
            {
                "alias": "pr",
                "business_id": str(BUSINESS),
                "grain": "instance",
                "version_ids": [str(V1)],
                "fingerprint": "a" * 64,
                "fields": [
                    {"field_id": i, "column": c, "label": c, "type": t} for i, c, t in pinned
                ],
            }
        ],
        "relations": [{"from_alias": "pr", "from_fields": ["f_applicant_name"], "to_alias": "pe"}],
        "metrics": [
            {"name": "cnt", "label": "件数", "kind": "count", "dataset": "pr"},
        ],
    }
    if orders:
        data["datasets"].append({"alias": "wo", "dataset_id": str(ORDERS), "revision": 1})
        data["relations"].append({"from_alias": "wo", "from_fields": ["inst"], "to_alias": "pr"})
        data["metrics"].append(
            {"name": "orders", "label": "工单数", "kind": "count", "dataset": "wo"}
        )
    return DataQaModel.model_validate(data)


def stored(alias: str, schema: str, fields: list[tuple[str, str]], key: str) -> DatasetFacts:
    definition = DatasetDefinition.model_validate(
        {
            "fields": [{"source_name": n, "label": n, "type": t} for n, t in fields],
            "primary_key": [key],
        }
    )
    columns = {n: {"column": n, "type": t, "active": True} for n, t in fields}
    return DatasetFacts(alias, definition, TableInfo(schema, "t", 1, columns))


@pytest.fixture
def world(databases: tuple[str, str]) -> Iterator[dict[str, Any]]:  # noqa: F811
    src, dst = databases
    ids = seed_source(src)
    migrated(dst)
    suffix = uuid.uuid4().hex[:8]
    writer, reader = f"qa_writer_{suffix}", f"qa_reader_{suffix}"
    database = str(conninfo_to_dict(dst)["dbname"])
    assert ADMIN is not None
    apply_roles(
        ADMIN,
        dst,
        database,
        writer_password="w-" + suffix,
        reader_password="r-" + suffix,
        writer=writer,
        reader=reader,
    )
    writer_dsn = with_params(dst, user=writer, password="w-" + suffix)
    reader_dsn = with_params(dst, user=reader, password="r-" + suffix)
    try:
        Projection(src, writer_dsn).run_until_idle()
        AnalyticsViews(src, writer_dsn).refresh()
        with psycopg.connect(dst) as c:  # the definer function owns ext_ schemas in production
            c.execute(
                "CREATE SCHEMA ext_people; CREATE TABLE ext_people.t (name text PRIMARY KEY, region text,"
                " _deleted_at timestamptz, _synced_at timestamptz NOT NULL DEFAULT now());"
                "INSERT INTO ext_people.t (name, region) VALUES ('张三', '华东'), ('李四', '华北');"
                "INSERT INTO ext_people.t (name, region, _deleted_at) VALUES ('王五', '华南', now());"
                "CREATE SCHEMA ext_orders; CREATE TABLE ext_orders.t (no text PRIMARY KEY, inst text,"
                " _deleted_at timestamptz, _synced_at timestamptz NOT NULL DEFAULT now());"
            )
            c.execute(
                "INSERT INTO ext_orders.t (no, inst) VALUES ('W1', %s), ('W2', %s), ('W3', %s)",
                (str(ids["instance"]), str(ids["instance"]), str(ids["other"])),
            )
            for schema in ("ext_people", "ext_orders"):
                c.execute(
                    sql.SQL(
                        "GRANT USAGE ON SCHEMA {0} TO {1}; GRANT SELECT ON ALL TABLES IN SCHEMA {0} TO {1}"
                    ).format(sql.Identifier(schema), sql.Identifier(writer))
                )
        facts = {
            "pe": stored("pe", "ext_people", [("name", "text"), ("region", "text")], "name"),
            "wo": stored("wo", "ext_orders", [("no", "text"), ("inst", "text")], "no"),
        }
        with psycopg.connect(writer_dsn, autocommit=True) as c:
            create_dataset_views(c, SCHEMA, reader, facts)
        yield {"dst": reader_dsn, "writer": writer_dsn, "ids": ids, "facts": facts}
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
            )
            for role in (reader, writer):
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


SCHEMA = "qa_e6_test"


def run(
    world: dict[str, Any],
    who: ProcessScope,
    request: QueryRequest,
    content: DataQaModel | None = None,
    row_values: Any = None,
) -> tuple[list[str], list[tuple[Any, ...]]]:
    content = content or model()
    app = DataQaApplication.__new__(DataQaApplication)
    app.process = ProcessAnalytics(world["dst"], Resolver(who))  # type: ignore[arg-type]
    app.reader_dsn = world["dst"]
    aliases = {p.alias for p in content.processes}
    facts = {
        **{d.alias: world["facts"][d.alias] for d in content.datasets},
        **{p.alias: process_facts(p) for p in content.processes},
    }
    touched = {"pr", "pe"} | ({"wo"} if any(d.alias == "wo" for d in content.datasets) else set())
    subject = Subject(who.subject_id, SubjectKind.HUMAN)
    process_sql, as_of = app._process_sql(content, aliases, subject)
    assert as_of is not None
    outcome = app._run_process(
        content, SCHEMA, facts, touched, process_sql, request, row_values or {}, {}, None
    )
    return outcome.columns, outcome.rows


def direct(dst: str, query: str, *args: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(dst) as c:
        return [tuple(r) for r in c.execute(query, args).fetchall()]


P = view_name(BUSINESS)
BY_REGION = QueryRequest(("cnt",), ("pe.region",), (), None, None, 100)
BY_NAME = QueryRequest(("cnt",), ("pr.f_applicant_name",), (), None, None, 100)
BY_NOTE = QueryRequest(("cnt",), ("pr.f_note",), (), None, None, 100)


def counts(rows: list[tuple[Any, ...]]) -> dict[Any, int]:
    return {r[0]: int(r[1]) for r in rows}


def test_administrator_sees_every_instance_grouped_by_the_dataset(world: dict[str, Any]) -> None:
    _, rows = run(world, scope(STRANGER, admin=True), BY_NAME)
    expected = direct(
        world["dst"],
        sql.SQL("SELECT f_applicant_name, count(*) FROM analytics_views.{} GROUP BY 1")
        .format(sql.Identifier(P))
        .as_string(),
    )
    assert counts(rows) == {k: int(v) for k, v in expected}


def test_participants_see_only_their_instances(world: dict[str, Any]) -> None:
    _, mine = run(world, scope(APPLICANT), BY_REGION)
    assert counts(mine) == {"华东": 1}  # the applicant's instance, joined to the dataset
    _, theirs = run(world, scope(OTHER), BY_NAME)
    assert counts(theirs) == {None: 1}  # OTHER's own instance only (it has no name)
    _, nobody = run(world, scope(STRANGER), BY_NAME)
    assert counts(nobody) == {}


def test_fields_of_nodes_the_caller_did_not_handle_read_as_null(world: dict[str, Any]) -> None:
    _, admin = run(world, scope(STRANGER, admin=True), BY_NOTE)
    assert "ok" in counts(admin)
    _, applicant = run(world, scope(APPLICANT), BY_NOTE)
    assert counts(applicant) == {
        None: 1
    }  # the review note belongs to a node the applicant did not handle


def test_data_access_rules_widen_instances_and_fields(world: dict[str, Any]) -> None:
    _, wide = run(world, scope(STRANGER, "all", "all_nodes"), BY_NOTE)
    _, admin = run(world, scope(STRANGER, admin=True), BY_NOTE)
    assert counts(wide) == counts(admin)
    _, instances_only = run(world, scope(STRANGER, "all", "own_nodes"), BY_NOTE)
    assert counts(instances_only) == {None: 2}


def test_row_rules_on_process_columns_intersect_with_the_scope(world: dict[str, Any]) -> None:
    rule = {"pr": {"f_applicant_name": ["张三"]}}
    _, admin = run(world, scope(STRANGER, admin=True), BY_NAME, row_values=rule)
    assert counts(admin) == {"张三": 1}
    _, other = run(world, scope(OTHER), BY_NAME, row_values=rule)
    assert counts(other) == {}


def test_a_dataset_can_reference_process_instances_by_id(world: dict[str, Any]) -> None:
    content = model(orders=True)
    request = QueryRequest(("orders",), ("pr.f_applicant_name",), (), None, None, 100)
    _, admin = run(world, scope(STRANGER, admin=True), request, content)
    assert counts(admin) == {"张三": 2, None: 1}
    # the applicant's scope hides the other instance: its order joins no process row
    _, applicant = run(world, scope(APPLICANT), request, content)
    assert counts(applicant) == {"张三": 2, None: 1}


def test_a_changed_process_structure_is_refused(world: dict[str, Any]) -> None:
    changed = model(fields=[(F_NAME, "f_applicant_name", "decimal")])
    with pytest.raises(QaError) as caught:
        run(world, scope(STRANGER, admin=True), BY_NAME, changed)
    assert caught.value.code == "process_structure_changed"


def node_model() -> DataQaModel:
    return DataQaModel.model_validate(
        {
            "processes": [
                {
                    "alias": "n",
                    "business_id": str(BUSINESS),
                    "grain": "node",
                    "version_ids": [str(V1)],
                    "fingerprint": "a" * 64,
                    "fields": [],
                }
            ],
            "metrics": [{"name": "tasks", "label": "待办数", "kind": "count", "dataset": "n"}],
        }
    )


def run_nodes(world: dict[str, Any], who: ProcessScope) -> dict[Any, int]:
    content = node_model()
    app = DataQaApplication.__new__(DataQaApplication)
    app.process = ProcessAnalytics(world["dst"], Resolver(who))  # type: ignore[arg-type]
    app.reader_dsn = world["dst"]
    facts = {p.alias: process_facts(p) for p in content.processes}
    process_sql, _ = app._process_sql(content, {"n"}, Subject(who.subject_id, SubjectKind.HUMAN))
    request = QueryRequest(("tasks",), ("n.node_name",), (), None, None, 100)
    outcome = app._run_process(content, SCHEMA, facts, {"n"}, process_sql, request, {}, {}, None)
    return counts(outcome.rows)


def test_node_grain_counts_only_the_tasks_the_caller_may_see(world: dict[str, Any]) -> None:
    nf = sql.Identifier("nf_" + BUSINESS.hex)
    every = direct(
        world["dst"],
        sql.SQL("SELECT node_name, count(*) FROM analytics_views.{} GROUP BY 1")
        .format(nf)
        .as_string(),
    )
    assert run_nodes(world, scope(STRANGER, admin=True)) == {k: int(v) for k, v in every}
    assert run_nodes(world, scope(STRANGER, "all", "all_nodes")) == {k: int(v) for k, v in every}
    own = direct(
        world["dst"],
        sql.SQL(
            "SELECT node_name, count(*) FROM analytics_views.{} WHERE handler_id = %s GROUP BY 1"
        )
        .format(nf)
        .as_string(),
        APPLICANT,
    )
    assert own and run_nodes(world, scope(APPLICANT)) == {k: int(v) for k, v in own}
    assert run_nodes(world, scope(STRANGER)) == {}


def explore(world: dict[str, Any], who: ProcessScope, request: Any) -> list[tuple[Any, ...]]:
    from agent_platform_api.dataqa.engine import QaExecutor
    from agent_platform_api.dataqa.explore import Plan
    from agent_platform_api.dataqa.process_run import as_datasets

    content = model()
    app = DataQaApplication.__new__(DataQaApplication)
    app.process = ProcessAnalytics(world["dst"], Resolver(who))  # type: ignore[arg-type]
    app.reader_dsn = world["dst"]
    facts = {"pe": world["facts"]["pe"], **{p.alias: process_facts(p) for p in content.processes}}
    plan = Plan(as_datasets(content), {a: f.definition for a, f in facts.items()}, request)
    process_sql, _ = app._process_sql(content, {"pr"}, Subject(who.subject_id, SubjectKind.HUMAN))
    executable, kinds, sources = app._process_plan(
        content, SCHEMA, facts, plan.touched(), process_sql
    )
    outcome = plan.run(
        QaExecutor(world["dst"], SCHEMA, sources=sources),
        executable,
        kinds,
        {},
        False,
        null_groups=True,
    )
    return outcome.rows


def test_explore_over_process_data_applies_the_same_scope(world: dict[str, Any]) -> None:
    from agent_platform_api.dataqa.explore import ExploreInput

    aggregate = ExploreInput(
        kind="aggregate", dataset="pr", aggregation="count", group_by=["pe.region"]
    )
    assert counts(explore(world, scope(APPLICANT), aggregate)) == {"华东": 1}
    assert counts(explore(world, scope(STRANGER), aggregate)) == {}
    detail = ExploreInput(
        kind="detail", dataset="pr", fields=["pr.f_applicant_name", "pr.f_note", "pe.region"]
    )
    applicant_rows = explore(world, scope(APPLICANT), detail)
    assert [tuple(r[:3]) for r in applicant_rows] == [
        ("张三", None, "华东")
    ]  # the review note stays hidden
    admin_rows = explore(world, scope(STRANGER, admin=True), detail)
    assert len(admin_rows) == 2 and ("张三", "ok", "华东") in [tuple(r[:3]) for r in admin_rows]


def test_live_dataset_mixed_with_process_data_uses_the_temp_path_and_the_same_scope(
    world: dict[str, Any],
) -> None:
    from agent_platform_api.dataqa.live import LiveDataset, LiveReport, LiveRunner
    from agent_platform_api.dataqa.live_guard import SourceGuard
    from agent_platform_api.dataqa.process_run import as_datasets

    class Reader:  # the live source: same rows as the stored people table, read on demand
        def read_filtered(self, schema: str, relation: str, columns: list[str], *rest: Any) -> Any:
            rows = {"name": ["张三", "李四"], "region": ["华东", "华北"]}
            return [tuple(rows[c][i] for c in columns) for i in range(2)]

    content = model()
    people = world["facts"]["pe"]
    dataset = SimpleNamespace(source_id=uuid.uuid4(), binding_id=uuid.uuid4(),
                              kind="postgresql_relation", locator={"schema": "s", "relation": "r"})  # fmt: skip
    live = {"pe": LiveDataset("pe", dataset, people.definition, Reader())}  # type: ignore[arg-type]
    facts = {p.alias: process_facts(p) for p in content.processes}
    definitions = {"pe": people.definition, "pr": facts["pr"].definition}

    def mixed(who: ProcessScope) -> dict[Any, int]:
        app = DataQaApplication.__new__(DataQaApplication)
        app.process = ProcessAnalytics(world["dst"], Resolver(who))  # type: ignore[arg-type]
        process_sql, _ = app._process_sql(
            content, {"pr"}, Subject(who.subject_id, SubjectKind.HUMAN)
        )
        report = LiveReport(path="temp")
        outcome = LiveRunner(world["writer"], SourceGuard()).run_temp(
            as_datasets(content), QueryRequest(("cnt",), ("pe.region",), (), None, None, 100),
            live, facts, definitions, {"pr", "pe"}, {}, {}, None, report, process_sql=process_sql,
        )  # fmt: skip
        assert report.fetched_rows == {"pe": 2}
        return counts(outcome.rows)

    # the stored-dataset process path is the reference (itself checked against direct SQL)
    stored_admin = counts(run(world, scope(STRANGER, admin=True), BY_REGION)[1])
    assert stored_admin and mixed(scope(STRANGER, admin=True)) == stored_admin
    assert mixed(scope(APPLICANT)) == counts(run(world, scope(APPLICANT), BY_REGION)[1])
    assert mixed(scope(APPLICANT)) == {"华东": 1}
    assert mixed(scope(STRANGER)) == {}


# -- the accuracy test (worker evaluation) over process data -------------------------------------------
def worker_world(
    world: dict[str, Any],
    content: DataQaModel,
    who: ProcessScope,
    port: Any,
    *,
    process: bool = True,
    live: dict[str, Any] | None = None,
    kinds: dict[str, dict[str, str]] | None = None,
) -> tuple[Any, dict[str, Any]]:
    from agent_platform_api.dataqa.live import LiveRunner
    from agent_platform_api.dataqa.live_guard import SourceGuard
    from agent_platform_api.dataqa.worker import DataQaWorker

    outcome: dict[str, Any] = {}

    class Runs:
        def finish_evaluation(self, run_id: Any, **values: Any) -> None:
            outcome.update(values, state="completed")

        def fail_evaluation(self, run_id: Any, code: str) -> None:
            outcome.update(state="failed", code=code)

    people = world["facts"]["pe"]
    dimension = DatasetDefinition.model_validate(
        {
            "fields": [
                {
                    "source_name": f.source_name,
                    "label": f.label,
                    "type": f.type,
                    "role": "dimension",
                }
                for f in people.definition.fields
            ],
            "primary_key": list(people.definition.primary_key),
        }
    )
    stored_facts = {"pe": DatasetFacts("pe", dimension, people.table)}
    viewsets = SimpleNamespace(
        ensure=lambda _key, _model, **_k: (SCHEMA, kinds or {}), facts=lambda _model: stored_facts
    )
    service = SimpleNamespace(
        version=lambda *_a: SimpleNamespace(blueprint=SimpleNamespace(data_qa=content))
    )
    worker = DataQaWorker(
        Runs(),  # type: ignore[arg-type]
        service,
        None,  # type: ignore[arg-type]
        lambda _id: "x",
        viewsets,  # type: ignore[arg-type]
        world["dst"],
        lambda: port,
        live=LiveRunner(world["writer"], SourceGuard()) if live else None,
        live_datasets=(lambda _model: live) if live else None,
        process=ProcessAnalytics(world["dst"], Resolver(who)) if process else None,  # type: ignore[arg-type]
    )
    run = {
        "id": uuid.uuid4(),
        "business_id": uuid.uuid4(),
        "version_id": uuid.uuid4(),
        "requested_by": who.subject_id,
    }
    worker._evaluate(run)
    return worker, outcome


class ChoosingPort:
    """Answers every question with exactly the selection its example expects."""

    def __init__(self, content: DataQaModel) -> None:
        self.answers = {
            e.question: {
                "metrics": list(e.expected.metrics),
                "group_by": list(e.expected.group_by),
                "filters": [],
                "start": None,
                "end": None,
            }
            for e in content.examples
            if e.expected is not None
        }
        self.tools: list[Any] = []
        self.glossaries: list[Any] = []

    def registry(self) -> tuple[uuid.UUID | None, str | None]:
        return uuid.UUID(int=9), "1"

    def choose(self, question: str, tool: Any, glossary: Any, *_rest: Any) -> Any:
        from agent_platform_api.dataqa.evaluation import Choice

        self.tools.append(tool)
        self.glossaries.append(glossary)
        return Choice(self.answers[question])


def with_examples(content: DataQaModel) -> DataQaModel:
    data = content.model_dump(mode="json")
    data["examples"] = [
        {"question": "各申请人的件数", "negative": False,
         "expected": {"metrics": ["cnt"], "group_by": ["pr.f_applicant_name"]}},
        {"question": "各区域的件数", "negative": False,
         "expected": {"metrics": ["cnt"], "group_by": ["pe.region"]}},
        {"question": "各处理意见的件数", "negative": False,
         "expected": {"metrics": ["cnt"], "group_by": ["pr.f_note"]}},
    ]  # fmt: skip
    return DataQaModel.model_validate(data)


def test_the_accuracy_test_runs_process_models_and_offers_the_process_fields(
    world: dict[str, Any],
) -> None:
    content = with_examples(model())
    port = ChoosingPort(content)
    _, outcome = worker_world(world, content, scope(STRANGER, admin=True), port)
    assert outcome["state"] == "completed", outcome
    assert [c["selection_ok"] for c in outcome["cases"]] == [True, True, True]
    assert all(c["numeric_ok"] is True and "执行失败" not in c["detail"] for c in outcome["cases"])
    assert (
        "pr.f_note" in port.glossaries[0]["dimensions"]
        and "pe.region" in port.glossaries[0]["dimensions"]
    )
    assert any(ref.startswith("pr.started_at__") for ref in port.glossaries[0]["dimensions"])
    assert "pr.f_note" in str(port.tools[0])


def test_the_accuracy_test_runs_under_the_scope_of_the_person_who_started_it(
    world: dict[str, Any],
) -> None:
    content = with_examples(model())
    _, outcome = worker_world(world, content, scope(STRANGER), ChoosingPort(content))
    # a stranger sees no instance: expected and chosen queries both return nothing, so they agree
    assert outcome["state"] == "completed" and outcome["numeric_ok"] is True


def test_the_accuracy_test_without_process_analytics_fails_the_case_with_a_clear_code(
    world: dict[str, Any],
) -> None:
    content = with_examples(model())
    _, outcome = worker_world(
        world, content, scope(STRANGER, admin=True), ChoosingPort(content), process=False
    )
    assert outcome["state"] == "completed" and outcome["numeric_ok"] is False
    assert all(
        "dataqa_unavailable" in c["detail"] and "KeyError" not in c["detail"]
        for c in outcome["cases"]
    )


def test_the_accuracy_test_runs_mixed_live_and_process_models(world: dict[str, Any]) -> None:
    from agent_platform_api.dataqa.live import LiveDataset

    class Reader:
        def read_filtered(self, schema: str, relation: str, columns: list[str], *rest: Any) -> Any:
            rows = {"name": ["张三", "李四"], "region": ["华东", "华北"]}
            return [tuple(rows[c][i] for c in columns) for i in range(2)]

    content = with_examples(model())
    people = world["facts"]["pe"]
    dataset = SimpleNamespace(source_id=uuid.uuid4(), binding_id=uuid.uuid4(),
                              kind="postgresql_relation", locator={"schema": "s", "relation": "r"})  # fmt: skip
    live = {"pe": LiveDataset("pe", dataset, people.definition, Reader())}  # type: ignore[arg-type]
    _, outcome = worker_world(
        world, content, scope(STRANGER, admin=True), ChoosingPort(content), live=live
    )
    assert outcome["state"] == "completed", outcome
    assert [c["selection_ok"] for c in outcome["cases"]] == [True, True, True]
    assert all("执行失败" not in c["detail"] for c in outcome["cases"])
    assert all(c["numeric_ok"] is not False for c in outcome["cases"])


# -- the published explore service over process data: no shared cache, live datasets allowed ---------------
def explore_app(
    world: dict[str, Any],
    content: DataQaModel,
    who: ProcessScope,
    *,
    live: dict[str, Any] | None = None,
    cache: Any = None,
    version_id: uuid.UUID | None = None,
) -> DataQaApplication:
    from datetime import UTC, datetime

    from agent_platform_api.dataqa.live import LiveRunner
    from agent_platform_api.dataqa.live_guard import SourceGuard
    from agent_platform_api.dataqa.result_cache import ResultCache

    version = version_id or uuid.uuid4()
    app = DataQaApplication.__new__(DataQaApplication)
    app.process = ProcessAnalytics(world["dst"], Resolver(who))  # type: ignore[arg-type]
    app.reader_dsn = world["dst"]
    app.publications = SimpleNamespace(active=lambda _b: {"version_id": version})  # type: ignore[assignment]
    app._caller = lambda *_a: (  # type: ignore[method-assign,assignment]
        SimpleNamespace(subject=SimpleNamespace(id=who.subject_id)),
        who.administrator,
    )
    app.modeling = SimpleNamespace(  # type: ignore[assignment]
        service=SimpleNamespace(
            version=lambda *_a: SimpleNamespace(blueprint=SimpleNamespace(data_qa=content)),
            repository=SimpleNamespace(business_tenant=lambda _b: TENANT),
        )
    )
    app.access = SimpleNamespace(current_subject=lambda: Subject(who.subject_id, SubjectKind.HUMAN))  # type: ignore[assignment]
    app._clock = lambda: datetime.now(UTC)
    app.facts = SimpleNamespace(data_as_of=lambda _ids, _live: None)  # type: ignore[assignment]
    app.live_datasets = (lambda _m: live) if live else None
    app.live = LiveRunner(world["writer"], SourceGuard()) if live else None
    app.viewsets = SimpleNamespace(  # type: ignore[assignment]
        ensure=lambda _k, _m, record=True: (SCHEMA, {}),
        facts=lambda _m: {"pe": world["facts"]["pe"]},
    )
    app.cache = cache if cache is not None else ResultCache()
    app._ledger_explore = lambda *_a, **_k: None  # type: ignore[method-assign]
    return app


def explored(app: DataQaApplication, request: Any) -> dict[str, Any]:
    return app.explore(BUSINESS, request, draft=False)


AGGREGATE: dict[str, Any] = {
    "kind": "aggregate",
    "dataset": "pr",
    "aggregation": "count",
    "group_by": ["pe.region"],
}
DETAIL: dict[str, Any] = {
    "kind": "detail",
    "dataset": "pr",
    "fields": ["pr.f_applicant_name", "pr.f_note", "pe.region"],
}


def test_explore_results_over_process_data_are_never_shared_between_callers(
    world: dict[str, Any],
) -> None:
    from agent_platform_api.dataqa.explore import ExploreInput
    from agent_platform_api.dataqa.result_cache import ResultCache

    content = model()
    assert content.cache_seconds > 0
    cache, version = ResultCache(), uuid.uuid4()
    request = ExploreInput(**AGGREGATE)
    admin = explored(
        explore_app(world, content, scope(STRANGER, admin=True), cache=cache, version_id=version),
        request,
    )
    applicant = explored(
        explore_app(world, content, scope(APPLICANT), cache=cache, version_id=version), request
    )
    stranger = explored(
        explore_app(world, content, scope(STRANGER), cache=cache, version_id=version), request
    )
    assert admin["rows"] != applicant["rows"] and stranger["rows"] == []
    assert counts([tuple(r) for r in applicant["rows"]]) == {"华东": 1}
    assert not any(r["caption"].get("cached") for r in (admin, applicant, stranger))
    assert not cache._items  # nothing of a process model is ever written to the shared cache


def live_people(world: dict[str, Any]) -> dict[str, Any]:
    from agent_platform_api.dataqa.live import LiveDataset

    class Reader:
        def read_filtered(self, schema: str, relation: str, columns: list[str], *rest: Any) -> Any:
            rows = {"name": ["张三", "李四"], "region": ["华东", "华北"]}
            return [tuple(rows[c][i] for c in columns) for i in range(2)]

    people = world["facts"]["pe"]
    dataset = SimpleNamespace(source_id=uuid.uuid4(), binding_id=uuid.uuid4(),
                              kind="postgresql_relation", locator={"schema": "s", "relation": "r"})  # fmt: skip
    return {"pe": LiveDataset("pe", dataset, people.definition, Reader())}  # type: ignore[arg-type]


def test_explore_mixes_live_datasets_with_process_data_under_the_same_scope(
    world: dict[str, Any],
) -> None:
    from agent_platform_api.dataqa.explore import ExploreInput

    content, live = model(), live_people(world)
    for body in (AGGREGATE, DETAIL):
        request = ExploreInput(**body)
        for who in (scope(STRANGER, admin=True), scope(APPLICANT), scope(STRANGER)):
            stored = explored(explore_app(world, content, who), request)
            mixed = explored(explore_app(world, content, who, live=live), request)
            assert (
                mixed["caption"]["execution_path"] == "temp"
                and stored["caption"]["execution_path"] == "process"
            )
            assert sorted(map(tuple, mixed["rows"]), key=str) == sorted(
                map(tuple, stored["rows"]), key=str
            ), (
                body["kind"],
                who.subject_id,
            )
    stranger = explored(
        explore_app(world, content, scope(STRANGER), live=live), ExploreInput(**AGGREGATE)
    )
    assert stranger["rows"] == []
    applicant = explored(
        explore_app(world, content, scope(APPLICANT), live=live), ExploreInput(**DETAIL)
    )
    assert [tuple(r[:3]) for r in applicant["rows"]] == [
        ("张三", None, "华东")
    ]  # the review note stays hidden


def test_the_accuracy_test_builds_no_stored_engine_for_metrics_on_process_data(
    world: dict[str, Any],
) -> None:
    """A stored dataset view exists (kinds are not empty) and the metric counts process instances:
    the stored engine must cover stored datasets only, and is not needed at all here."""
    content = with_examples(model())
    assert [m.dataset for m in content.metrics] == ["pr"]
    kinds = {"pe": {"pe_name": "text", "pe_region": "text", "pe_loadedat": "datetime"}}
    _, outcome = worker_world(
        world, content, scope(STRANGER, admin=True), ChoosingPort(content), kinds=kinds
    )
    assert outcome["state"] == "completed", outcome
    assert [c["selection_ok"] for c in outcome["cases"]] == [True, True, True]
    assert all(c["numeric_ok"] is True for c in outcome["cases"])
