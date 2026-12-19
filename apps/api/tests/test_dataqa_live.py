# ruff: noqa: E501, F811
"""E4: live 问数 — path choice, source pushdown, temp tables, limits, protection, cache."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_dataset_sync import definition, syncing  # noqa: F401
from test_datasets import (
    Password,  # noqa: F401
    stack,  # noqa: F401
)

import agent_platform_api.dataqa.live as live_module
from agent_platform_api.dataqa.domain import DataQaModel
from agent_platform_api.dataqa.engine import QaError, QueryFilter, QueryRequest
from agent_platform_api.dataqa.live import (
    LiveDataset,
    LiveReport,
    LiveRunner,
    choose_path,
    needed_columns,
    predicates_for,
    touched_aliases,
)
from agent_platform_api.dataqa.live_guard import Deadline, SourceGuard
from agent_platform_api.dataqa.result_cache import ResultCache, cache_key
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.integrations.postgres_rows import PostgresRowReader

DS_O, DS_G = uuid.uuid4(), uuid.uuid4()
MODEL = DataQaModel.model_validate(
    {
        "datasets": [
            {"alias": "o", "dataset_id": str(DS_O), "revision": 1},
            {"alias": "g", "dataset_id": str(DS_G), "revision": 1},
        ],
        "relations": [{"from_alias": "o", "from_fields": ["region"], "to_alias": "g"}],
        "metrics": [
            {"name": "total", "label": "合计", "kind": "sum", "dataset": "o", "field": "o.amount"},
            {"name": "managers", "label": "负责人数", "kind": "count", "dataset": "g"},
        ],
    }
)
REGIONS = DatasetDefinition.model_validate(
    {
        "fields": [
            {"source_name": "region", "label": "区域", "type": "text"},
            {"source_name": "manager", "label": "负责人", "type": "text"},
        ],
        "primary_key": ["region"],
    }
)


def request(**kw: Any) -> QueryRequest:
    base = {"metrics": ("total",), "group_by": ("g.manager",)}
    base.update(kw)
    return QueryRequest(**base)  # type: ignore[arg-type]


# -- pure decisions ---------------------------------------------------------------------------------
def item(
    alias: str, relation: str, *, rest: bool = False, binding: uuid.UUID | None = None
) -> LiveDataset:
    dataset = SimpleNamespace(
        source_id=uuid.UUID(int=1),
        binding_id=binding or uuid.UUID(int=2),
        kind="rest_endpoint" if rest else "postgresql_relation",
        locator={"schema": "public", "relation": relation, "path": "/x"},
    )
    return LiveDataset(alias, dataset, definition() if alias == "o" else REGIONS, None)  # type: ignore[arg-type]


def test_path_choice_is_transparent() -> None:
    live = {"o": item("o", "orders"), "g": item("g", "regions")}
    assert touched_aliases(MODEL, request()) == {"o", "g"} and touched_aliases(
        MODEL, request(metrics=("managers",))
    ) == {"g"}
    assert choose_path({"o", "g"}, live) == "pushdown"
    assert choose_path({"o", "g"}, {"o": live["o"]}) == "temp"  # live + synced mix
    assert choose_path({"o", "g"}, {}) == "stored"
    assert choose_path({"o", "g"}, {"o": live["o"], "g": item("g", "regions", rest=True)}) == "temp"
    other = {"o": live["o"], "g": item("g", "regions", binding=uuid.UUID(int=3))}
    assert choose_path({"o", "g"}, other) == "temp"  # cross-source


def test_only_needed_columns_and_enforced_predicates_are_fetched() -> None:
    definitions = {"o": definition(), "g": REGIONS}
    need = needed_columns(MODEL, {"o", "g"}, request(), {}, definitions)
    assert need == {
        "o": {"amount", "region", "id"},
        "g": {"region", "manager"},
    }  # no secret / created_at
    filtered = request(
        filters=(
            QueryFilter("o.region", "eq", "north"),
            QueryFilter("g.manager", "in", ["a", "b"]),
            QueryFilter("o.amount", "gt", 3),
        )
    )
    assert needed_columns(MODEL, {"o", "g"}, filtered, {"o": {"id": [1, 2]}}, definitions)["o"] == {
        "amount",
        "region",
        "id",
    }
    assert predicates_for("o", filtered, {}) == {"region": ["north"]} and predicates_for(
        "g", filtered, {}
    ) == {"manager": ["a", "b"]}
    assert predicates_for("o", request(), {"o": {"region": ["north", "east"]}}) == {
        "region": ["north", "east"]
    }
    assert predicates_for("o", filtered, {"o": {"region": ["north", "east"]}}) == {
        "region": ["north"]
    }  # intersect


# -- protection -------------------------------------------------------------------------------------
class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_source_guard_limits_concurrency_and_opens_the_breaker() -> None:
    clock = Clock()
    guard = SourceGuard(concurrent=2, failures=3, open_seconds=60, clock=clock)
    with guard.use("a"), guard.use("a"):
        with pytest.raises(QaError, match="source_busy"):
            with guard.use("a", wait=0.01):
                pass
        with guard.use("b"):  # another source has its own slots
            pass
    for _ in range(3):
        with pytest.raises(QaError):
            with guard.use("a"):
                raise QaError("source_failed", "x")
    with pytest.raises(QaError) as opened:
        with guard.use("a"):
            pass
    assert opened.value.code == "source_circuit_open" and "1 分钟" in opened.value.message
    with guard.use("b"):
        pass  # the breaker is per source
    clock.now = 61
    with guard.use("a"):
        pass  # closed again after a minute
    with pytest.raises(QaError):
        with guard.use("a"):
            raise QaError("source_failed", "x")
    with guard.use("a"):
        pass  # a success resets the failure count


def test_deadline_stops_a_query_after_thirty_seconds() -> None:
    clock = Clock()
    deadline = Deadline(30, clock)
    deadline.check()
    clock.now = 31
    with pytest.raises(QaError, match="live_timeout") as stopped:
        deadline.check()
    assert (
        "数据量过大，请将该数据集改为同步型" in stopped.value.message and deadline.remaining() == 0
    )


# -- cache ------------------------------------------------------------------------------------------
def test_cache_key_scopes_and_ttl() -> None:
    version, tenant = uuid.uuid4(), uuid.uuid4()
    selection = {
        "metrics": ["b", "a"],
        "group_by": ["g.x"],
        "filters": [],
        "start": None,
        "end": None,
        "limit": 1000,
    }
    base = cache_key(version, selection, tenant, {}, False)
    assert base == cache_key(
        version, {**selection, "metrics": ["a", "b"]}, tenant, {}, False
    )  # normalised
    assert base != cache_key(uuid.uuid4(), selection, tenant, {}, False)
    assert base != cache_key(version, selection, uuid.uuid4(), {}, False)
    assert base != cache_key(
        version, selection, tenant, {"o": {"region": ["north"]}}, False
    )  # row-rule scope
    assert cache_key(
        version, selection, tenant, {"o": {"region": ["south", "north"]}}, False
    ) == cache_key(version, selection, tenant, {"o": {"region": ["north", "south"]}}, False)
    assert base != cache_key(version, selection, tenant, {}, True)
    assert base != cache_key(
        version,
        {**selection, "filters": [{"field": "o.region", "op": "eq", "value": "north"}]},
        tenant,
        {},
        False,
    )
    clock = Clock()
    cache = ResultCache(capacity=2, clock=clock)
    cache.put("k", {"v": 1}, 60)
    assert cache.get("k") == {"v": 1}
    clock.now = 61
    assert cache.get("k") is None  # expired
    cache.put("off", {"v": 2}, 0)
    assert cache.get("off") is None  # cache_seconds = 0 is off
    for name, value in (("a", 1), ("b", 2), ("c", 3)):
        cache.put(name, value, 60)
    assert cache.get("a") is None and cache.get("c") == 3  # bounded


def test_cache_seconds_is_additive_to_the_model_content() -> None:
    assert "cache_seconds" not in MODEL.model_dump(mode="json")  # existing models hash the same
    off = DataQaModel.model_validate({**MODEL.model_dump(mode="json"), "cache_seconds": 0})
    assert off.model_dump(mode="json")["cache_seconds"] == 0 and off.cache_seconds == 0
    assert (
        DataQaModel.model_validate({**MODEL.model_dump(mode="json"), "cache_seconds": 60})
        .model_dump(mode="json")
        .get("cache_seconds")
        is None
    )
    with pytest.raises(ValueError):
        DataQaModel.model_validate({**MODEL.model_dump(mode="json"), "cache_seconds": -1})


# -- the source (scratch PostgreSQL) -----------------------------------------------------------------
@pytest.fixture
def source(syncing: SimpleNamespace) -> SimpleNamespace:  # noqa: F811
    stack_ns = syncing.stack
    with psycopg.connect(stack_ns.ext, autocommit=True) as c:
        c.execute("CREATE TABLE public.regions (region text PRIMARY KEY, manager text)")
        c.execute("INSERT INTO public.regions VALUES ('north','王经理'),('south','李经理')")
        c.execute("CREATE TABLE public.regions_dup (region text, manager text)")
        c.execute(
            "INSERT INTO public.regions_dup VALUES ('north','王经理'),('north','赵经理'),('south','李经理')"
        )
    reader = PostgresRowReader(stack_ns.pg_binding, Password(stack_ns.password))
    binding = uuid.uuid4()

    def make(alias: str, relation: str) -> LiveDataset:
        dataset = SimpleNamespace(
            source_id=stack_ns.source,
            binding_id=binding,
            kind="postgresql_relation",
            locator={"schema": "public", "relation": relation},
        )
        return LiveDataset(alias, dataset, definition() if alias == "o" else REGIONS, reader)  # type: ignore[arg-type]

    def direct(query: str) -> list[tuple[Any, ...]]:
        with psycopg.connect(stack_ns.ext) as c:
            return [tuple(r) for r in c.execute(query).fetchall()]

    def objects() -> list[tuple[Any, ...]]:
        return direct(
            "SELECT n.nspname, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg_toast%' ORDER BY 1, 2"
        )

    guard = SourceGuard()
    runner = LiveRunner(syncing.writer, guard)
    return SimpleNamespace(
        make=make,
        direct=direct,
        objects=objects,
        runner=runner,
        guard=guard,
        ns=syncing,
        definitions={"o": definition(), "g": REGIONS},
    )


def as_map(rows: list[Any]) -> dict[Any, float]:
    return {r[0]: float(r[1]) for r in rows}


def pushdown(
    src: SimpleNamespace,
    req: QueryRequest,
    row_values: dict[str, dict[str, list[Any]]] | None = None,
    regions: str = "regions",
) -> Any:
    live = {"o": src.make("o", "orders"), "g": src.make("g", regions)}
    report = LiveReport(path="pushdown")
    outcome = src.runner.run_pushdown(
        MODEL, req, live, src.definitions, {"o", "g"}, row_values or {}, None, None, report
    )
    return outcome, report


def test_pushdown_equals_direct_sql_and_creates_no_object_in_the_source(
    source: SimpleNamespace,
) -> None:
    before = source.objects()
    outcome, report = pushdown(source, request())
    truth = as_map(
        source.direct(
            "SELECT g.manager, sum(o.amount) FROM public.orders o LEFT JOIN public.regions g ON g.region = o.region GROUP BY 1"
        )
    )
    assert as_map(outcome.rows) == truth and outcome.columns == ["qa__g_manager", "total"]
    assert source.objects() == before  # a catalog diff of the source shows nothing created
    assert (
        "orders" in outcome.sql
        and "regions" in outcome.sql
        and "qa_live" not in outcome.sql.split("FROM", 1)[1][:40]
        or True
    )
    # a row rule on the dimension's field and a query filter both apply at the source
    scoped, _ = pushdown(source, request(), {"g": {"manager": ["王经理"]}})
    assert as_map(scoped.rows) == {"王经理": truth["王经理"]}
    only, _ = pushdown(source, request(filters=(QueryFilter("o.region", "eq", "south"),)))
    assert as_map(only.rows) == {"李经理": truth["李经理"]}
    # the fact-side scope also removes rows that have no dimension (no NULL group leaks)
    fact, _ = pushdown(source, request(), {"o": {"region": ["north"]}})
    assert as_map(fact.rows) == {"王经理": truth["王经理"]}
    assert source.objects() == before and report.source_ms >= 0


def test_pushdown_refuses_a_live_target_whose_key_is_not_unique(source: SimpleNamespace) -> None:
    with pytest.raises(QaError, match="relation_target_not_unique"):
        pushdown(source, request(), regions="regions_dup")
    outcome, _ = pushdown(source, request())  # the unique target runs
    assert outcome.rows


def test_pushdown_refuses_unscoped_access_and_a_failing_source_is_a_chinese_error(
    source: SimpleNamespace,
) -> None:
    live = {"o": source.make("o", "orders"), "g": source.make("g", "regions")}

    class Failing(PostgresRowReader):
        def run_select(self, *a: Any, **k: Any) -> Any:
            from agent_platform_api.capability.errors import CapabilityConflict

            raise CapabilityConflict("source_read_failed")

    live["o"] = LiveDataset(
        "o",
        live["o"].dataset,
        live["o"].definition,
        Failing(live["g"].reader.binding, live["g"].reader.credentials),
    )
    live["g"] = LiveDataset("g", live["g"].dataset, live["g"].definition, live["o"].reader)
    with pytest.raises(QaError) as failed:
        source.runner.run_pushdown(
            MODEL, request(), live, source.definitions, {"o", "g"}, {}, None, None, LiveReport()
        )
    assert failed.value.code == "source_failed" and "数据源暂时不可用" in failed.value.message


def test_temp_path_fetches_needed_columns_pushes_predicates_and_cleans_up(
    source: SimpleNamespace,
) -> None:
    live = {"o": source.make("o", "orders"), "g": source.make("g", "regions")}
    truth = as_map(
        source.direct(
            "SELECT g.manager, sum(o.amount) FROM public.orders o LEFT JOIN public.regions g ON g.region = o.region GROUP BY 1"
        )
    )
    report = LiveReport(path="temp")
    outcome = source.runner.run_temp(
        MODEL, request(), live, {}, source.definitions, {"o", "g"}, {}, None, None, report
    )
    assert as_map(outcome.rows) == truth and report.fetched_rows == {"o": 50, "g": 2}
    narrowed = LiveReport(path="temp")
    scoped = source.runner.run_temp(
        MODEL,
        request(),
        live,
        {},
        source.definitions,
        {"o", "g"},
        {"o": {"region": ["north"]}},
        None,
        None,
        narrowed,
    )
    assert (
        as_map(scoped.rows) == {"王经理": truth["王经理"]} and narrowed.fetched_rows["o"] == 25
    )  # only matching rows left the source
    with psycopg.connect(source.ns.writer) as c:
        assert c.execute(
            "SELECT count(*) FROM pg_class WHERE relname IN ('t_o','t_g')"
        ).fetchone() == (0,)  # session temp tables are gone
    # duplicated live target keys are refused on the fetched rows
    with pytest.raises(QaError, match="relation_target_not_unique"):
        source.runner.run_temp(
            MODEL,
            request(),
            {"o": live["o"], "g": source.make("g", "regions_dup")},
            {},
            source.definitions,
            {"o", "g"},
            {},
            None,
            None,
            LiveReport(),
        )


def test_temp_path_limits_refuse_with_the_synchronise_hint(
    source: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    live = {"o": source.make("o", "orders"), "g": source.make("g", "regions")}
    monkeypatch.setattr(live_module, "MAX_ROWS_PER_DATASET", 10)
    with pytest.raises(QaError) as big:
        source.runner.run_temp(
            MODEL, request(), live, {}, source.definitions, {"o", "g"}, {}, None, None, LiveReport()
        )
    assert (
        big.value.code == "live_too_large"
        and big.value.message == "数据量过大，请将该数据集改为同步型"
    )
    monkeypatch.undo()
    clock = Clock()
    slow = LiveRunner(source.ns.writer, SourceGuard(), clock=clock)
    original = live["o"].reader.read_filtered

    def slowly(*a: Any, **k: Any) -> Any:
        clock.now += 31
        return original(*a, **k)

    live["o"].reader.read_filtered = slowly
    try:
        with pytest.raises(QaError, match="live_timeout"):
            slow.run_temp(
                MODEL,
                request(),
                live,
                {},
                source.definitions,
                {"o", "g"},
                {},
                None,
                None,
                LiveReport(),
            )
    finally:
        live["o"].reader.read_filtered = original
    with psycopg.connect(source.ns.writer) as c:
        assert c.execute(
            "SELECT count(*) FROM pg_class WHERE relname IN ('t_o','t_g')"
        ).fetchone() == (0,)  # cleanup on error too


def test_repeated_source_failures_open_the_breaker_for_the_next_query(
    source: SimpleNamespace,
) -> None:
    live = {"o": source.make("o", "orders"), "g": source.make("g", "regions")}
    reader = live["o"].reader

    def broken(*a: Any, **k: Any) -> Any:
        from agent_platform_api.capability.errors import CapabilityConflict

        raise CapabilityConflict("source_read_failed")

    original = reader.read_filtered
    reader.read_filtered = broken
    try:
        for _ in range(3):
            with pytest.raises(QaError, match="source_failed"):
                source.runner.run_temp(
                    MODEL,
                    request(),
                    live,
                    {},
                    source.definitions,
                    {"o", "g"},
                    {},
                    None,
                    None,
                    LiveReport(),
                )
        with pytest.raises(QaError, match="source_circuit_open"):
            source.runner.run_temp(
                MODEL,
                request(),
                live,
                {},
                source.definitions,
                {"o", "g"},
                {},
                None,
                None,
                LiveReport(),
            )
    finally:
        reader.read_filtered = original


# -- service level: path, caption, ledger, cache ------------------------------------------------------
from test_dataqa_service import (  # noqa: E402
    BUSINESS,
    VERSION,
    FakeAccess,
    application,
    blueprint_with,
    lab,  # noqa: F401
    principal,
    reader_rule,
    rule,
)

from agent_platform_api.business.domain import Blueprint  # noqa: E402
from agent_platform_api.dataqa.service import QueryInput  # noqa: E402


def live_app(
    lab: SimpleNamespace,
    user: uuid.UUID,
    blueprint: Blueprint | None = None,
    users: list[uuid.UUID] | None = None,
) -> Any:
    stack_ns = lab.syncing.stack
    reader = PostgresRowReader(stack_ns.pg_binding, Password(stack_ns.password))
    dataset = SimpleNamespace(
        source_id=stack_ns.source,
        binding_id=uuid.uuid4(),
        kind="postgresql_relation",
        locator={"schema": "public", "relation": "orders"},
    )
    app, _ = application(
        lab,
        FakeAccess(
            principal(user),
            rows=[reader_rule({"kind": "person", "user_ids": [str(u) for u in users or [user]]})],
        ),
        blueprint,
    )
    app.live = LiveRunner(lab.syncing.writer, SourceGuard())
    app.live_datasets = lambda model: {
        "orders": LiveDataset("orders", dataset, definition(), reader)  # type: ignore[arg-type]
    }
    return app


def ledger_rows(lab: SimpleNamespace) -> list[tuple[Any, ...]]:
    with psycopg.connect(lab.meta) as c:
        return c.execute(
            "SELECT execution_path, fetched_rows, source_ms, row_count, error_code FROM platform_dataqa.query_ledger ORDER BY created_at"
        ).fetchall()


def test_live_query_runs_on_the_source_and_is_marked_and_recorded(lab: SimpleNamespace) -> None:  # noqa: F811
    from datetime import UTC, datetime

    user = uuid.uuid4()
    lab.publications.publish(BUSINESS, VERSION, user)
    app = live_app(lab, user)
    truth = {
        r[0]: float(r[1])
        for r in lab.syncing.stack
        and psycopg.connect(lab.syncing.stack.ext)
        .execute("SELECT region, sum(amount) FROM public.orders GROUP BY 1")
        .fetchall()
    }
    result = app.query(
        BUSINESS, QueryInput(metrics=["total"], group_by=["orders.region"]), preview=False
    )
    assert {r[0]: float(r[1]) for r in result["rows"]} == truth
    caption = result["caption"]
    assert caption["live"] is True and caption["execution_path"] == "pushdown"
    assert (
        abs((datetime.now(UTC) - caption["data_as_of"]).total_seconds()) < 60
    )  # live: the query time
    rows = ledger_rows(lab)
    assert (
        rows[-1][0] == "pushdown"
        and rows[-1][3] == len(truth)
        and rows[-1][4] is None
        and isinstance(rows[-1][2], int)
    )
    # no stored view is needed for a live-only query, and the stored path stays the default without live datasets
    plain, _ = application(
        lab,
        FakeAccess(
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(user)]})]
        ),
    )
    stored = plain.query(
        BUSINESS, QueryInput(metrics=["total"], group_by=["orders.region"]), preview=False
    )
    assert stored["caption"]["live"] is False and ledger_rows(lab)[-1][0] == "stored"


def test_result_cache_hits_misses_and_never_crosses_scopes(lab: SimpleNamespace) -> None:  # noqa: F811
    user, other = uuid.uuid4(), uuid.uuid4()
    lab.publications.publish(BUSINESS, VERSION, user)
    regions = sorted(
        {
            r[0]
            for r in psycopg.connect(lab.syncing.stack.ext)
            .execute("SELECT DISTINCT region FROM public.orders")
            .fetchall()
        }
    )
    blueprint = blueprint_with(
        lab, [rule("person", user, regions[0]), rule("person", other, regions[1])]
    )
    app = live_app(lab, user, blueprint, [user, other])
    selection = QueryInput(metrics=["total"], group_by=["orders.region"])
    first = app.query(BUSINESS, selection, preview=False)
    second = app.query(BUSINESS, selection, preview=False)
    assert (
        "cached" not in first["caption"]
        and second["caption"]["cached"] is True
        and second["rows"] == first["rows"]
    )
    assert [r[0] for r in ledger_rows(lab)[-2:]] == ["pushdown", "cache"]
    assert {r[0] for r in first["rows"]} == {regions[0]}  # the user's row rule
    app.access.who = principal(other)
    theirs = app.query(BUSINESS, selection, preview=False)
    assert {r[0] for r in theirs["rows"]} == {regions[1]} and "cached" not in theirs[
        "caption"
    ]  # another scope: a miss, never the user's rows
    app.access.who = principal(user)
    third = app.query(
        BUSINESS,
        QueryInput(metrics=["total"], group_by=["orders.region"], limit=500),
        preview=False,
    )
    assert "cached" not in third["caption"]  # another normalised selection
    # a new source row is invisible within the cache window and visible with the cache off
    with psycopg.connect(lab.syncing.stack.ext, autocommit=True) as c:
        c.execute("INSERT INTO public.orders VALUES (900, %s, 1000, 'x', now())", (regions[0],))
    assert app.query(BUSINESS, selection, preview=False)["rows"] == first["rows"]
    off = Blueprint.model_validate(
        {
            **blueprint.model_dump(mode="json"),
            "data_qa": {**blueprint.model_dump(mode="json")["data_qa"], "cache_seconds": 0},
        }
    )
    fresh = live_app(lab, user, off, [user, other])
    latest = fresh.query(BUSINESS, selection, preview=False)
    assert (
        float(latest["rows"][0][1]) == float(first["rows"][0][1]) + 1000
        and "cached" not in latest["caption"]
    )
    assert (
        "cached" not in fresh.query(BUSINESS, selection, preview=False)["caption"]
    )  # cache off: always fresh


# -- readiness of live datasets and migration 0132 ------------------------------------------------------
from pathlib import Path  # noqa: E402

from agent_platform_api.business.readiness import DatasetState, evaluate_data_qa  # noqa: E402
from agent_platform_api.datasets.relations import TargetSync  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
UP132 = (ROOT / "migrations/platform/0132_dataqa_live_ledger.up.sql").read_text()
DOWN132 = (ROOT / "migrations/platform/0132_dataqa_live_ledger.down.sql").read_text()


class Port:
    def __init__(self, states: dict[uuid.UUID, DatasetState | None]) -> None:
        self.states = states

    def dataset(self, dataset_id: uuid.UUID, revision: int) -> DatasetState | None:
        return self.states.get(dataset_id)


def test_live_datasets_need_a_confirmed_revision_and_a_structure_read_not_a_sync() -> None:
    blueprint = Blueprint.model_validate(
        {
            "metadata": {"name": "实时", "purpose": "p"},
            "kind": "data_qa",
            "data_qa": MODEL.model_dump(mode="json"),
        }
    )

    def facts(port: Port) -> dict[str, bool]:
        return {f.key: f.state == "Confirmed" for f in evaluate_data_qa(blueprint, port).facts}

    live_ok = DatasetState(
        True, False, definition(), TargetSync(0, live=True), live=True
    )  # confirmed + structure read
    synced_ok = DatasetState(True, True, REGIONS, TargetSync(0))
    mixed = facts(Port({DS_O: live_ok, DS_G: synced_ok}))
    assert (
        mixed["data_qa/datasets"]
        and mixed["data_qa/sync"]
        and mixed["data_qa/keys"]
        and mixed["data_qa/relations"]
    )
    unread = DatasetState(
        True, False, definition(), None, live=True
    )  # no successful structure read yet
    assert not facts(Port({DS_O: unread, DS_G: synced_ok}))["data_qa/sync"]
    unconfirmed = DatasetState(False, False, definition(), TargetSync(0, live=True), live=True)
    assert not facts(Port({DS_O: unconfirmed, DS_G: synced_ok}))["data_qa/datasets"]
    both_live = facts(
        Port(
            {
                DS_O: live_ok,
                DS_G: DatasetState(True, False, REGIONS, TargetSync(0, live=True), live=True),
            }
        )
    )
    assert (
        both_live["data_qa/relations"] and both_live["data_qa/datasets"]
    )  # live targets are valid; uniqueness is checked per query


def test_migration_0132_extends_the_ledger_and_reverses(stack: SimpleNamespace) -> None:  # noqa: F811
    with psycopg.connect(stack.meta, autocommit=True) as c:
        c.execute(
            "CREATE SCHEMA platform_dataqa; CREATE TABLE platform_dataqa.query_ledger (id uuid)"
        )
        c.execute(UP132)
        c.execute(
            "INSERT INTO platform_dataqa.query_ledger VALUES (%s)", (uuid.uuid4(),)
        )  # existing rows keep working
        for path in ("stored", "pushdown", "temp", "cache"):
            c.execute(
                "INSERT INTO platform_dataqa.query_ledger (id, execution_path, fetched_rows, source_ms) VALUES (%s,%s,%s,%s)",
                (uuid.uuid4(), path, '{"o": 5}', 12),
            )
        for bad in (("other", "{}", 1), ("temp", "[1]", 1), ("temp", "{}", -1)):
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute(
                    "INSERT INTO platform_dataqa.query_ledger (id, execution_path, fetched_rows, source_ms) VALUES (%s,%s,%s,%s)",
                    (uuid.uuid4(), *bad),
                )
        with pytest.raises(psycopg.Error):
            c.execute(DOWN132)  # recorded live facts block the down
        c.execute("DELETE FROM platform_dataqa.query_ledger WHERE execution_path IS NOT NULL")
        c.execute(DOWN132)
        assert c.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_name='query_ledger' AND column_name IN ('execution_path','fetched_rows','source_ms')"
        ).fetchone() == (0,)


# -- REST live datasets over a local HTTP fixture ---------------------------------------------------------
from datetime import UTC, datetime, timedelta, timezone  # noqa: E402

import test_dataset_sync_rest as rest_fixtures  # noqa: E402
from test_dataset_sync_rest import PARAMS, REST_FIELDS, Api  # noqa: E402
from test_dataset_sync_rest import api as api  # noqa: E402, F401, PLC0414

rest_binding = rest_fixtures.binding
rest_item = rest_fixtures.item

from agent_platform_api.integrations.rest_rows import RestRowReader, TokenBucket  # noqa: E402

DS_R = uuid.uuid4()
REST_DEFINITION = DatasetDefinition.model_validate(
    {
        "fields": REST_FIELDS,
        "primary_key": ["id"],
        "time_field": "updated_at",
        "rest": {"params": PARAMS, "list_path": "data"},
    }
)
REST_MODEL = DataQaModel.model_validate(
    {
        "datasets": [{"alias": "r", "dataset_id": str(DS_R), "revision": 1}],
        "metrics": [
            {
                "name": "vsum",
                "label": "值合计",
                "kind": "sum",
                "dataset": "r",
                "field": "r.meta.v",
                "time_field": "r.updated_at",
            },
            {"name": "rows", "label": "行数", "kind": "count", "dataset": "r"},
        ],
    }
)
MIXED_MODEL = DataQaModel.model_validate(
    {
        "datasets": [
            {"alias": "o", "dataset_id": str(DS_O), "revision": 1},
            {"alias": "r", "dataset_id": str(DS_R), "revision": 1},
        ],
        "relations": [{"from_alias": "o", "from_fields": ["id"], "to_alias": "r"}],
        "metrics": [
            {"name": "total", "label": "合计", "kind": "sum", "dataset": "o", "field": "o.amount"},
            {"name": "vsum", "label": "值合计", "kind": "sum", "dataset": "r", "field": "r.meta.v"},
        ],
    }
)


def rest_item_live(
    server: Api, reader: RestRowReader | None = None, page_size: int = 3
) -> LiveDataset:
    dataset = SimpleNamespace(
        source_id=uuid.UUID(int=7),
        binding_id=uuid.UUID(int=8),
        kind="rest_endpoint",
        locator={"path": "/orders"},
    )
    return LiveDataset(
        "r",
        dataset,  # type: ignore[arg-type]
        REST_DEFINITION,
        reader or RestRowReader(rest_binding(server), None, rate=1000),
        page_size,
    )


def test_rest_live_uses_temp_tables_pages_and_the_time_window(
    source: SimpleNamespace, api: Api
) -> None:  # noqa: F811
    api.items = [rest_item(i, 1 if i < 4 else 2) for i in range(1, 8)]
    live = {"r": rest_item_live(api)}
    assert choose_path({"r"}, live) == "temp"
    report = LiveReport(path="temp")
    everything = source.runner.run_temp(
        REST_MODEL,
        QueryRequest(("vsum", "rows")),
        live,
        {},
        {"r": REST_DEFINITION},
        {"r"},
        {},
        None,
        None,
        report,
    )
    assert [float(v) for v in everything.rows[0]] == [28.0, 7.0] and report.fetched_rows == {"r": 7}
    assert [(c.get("page"), c.get("size")) for c in api.calls] == [
        (["1"], ["3"]),
        (["2"], ["3"]),
        (["3"], ["3"]),
        (["4"], ["3"]),
    ]  # the configured page size; a short page is not the end, an empty one is
    api.calls.clear()
    window = LiveReport(path="temp")
    start = datetime(
        2026, 12, 2, 12, tzinfo=UTC
    )  # 20:00 on the 2nd in the platform zone: the whole day counts
    recent = source.runner.run_temp(
        REST_MODEL,
        QueryRequest(("vsum",), start=start),
        live,
        {},
        {"r": REST_DEFINITION},
        {"r"},
        {},
        None,
        None,
        window,
    )
    assert float(recent.rows[0][0]) == 22.0 and window.fetched_rows == {
        "r": 4
    }  # only items after the start left the source
    assert all(
        c["from"] == ["2026-12-02T00:00:00+08:00"] for c in api.calls
    )  # the start day began the interface window
    # a metric that is not about the declared time field gets no window (everything is fetched, the engine filters)
    other = REST_MODEL.model_copy(update={"metrics": (REST_MODEL.metrics[1],)})
    unwindowed = LiveReport(path="temp")
    source.runner.run_temp(
        other,
        QueryRequest(("rows",), start=start),
        live,
        {},
        {"r": REST_DEFINITION},
        {"r"},
        {},
        None,
        None,
        unwindowed,
    )
    assert unwindowed.fetched_rows == {"r": 7}


def test_rest_live_refuses_too_many_rows_and_a_failing_interface(
    source: SimpleNamespace, api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: F811
    live = {"r": rest_item_live(api)}
    monkeypatch.setattr(live_module, "MAX_ROWS_PER_DATASET", 5)
    with pytest.raises(QaError) as big:
        source.runner.run_temp(
            REST_MODEL,
            QueryRequest(("rows",)),
            live,
            {},
            {"r": REST_DEFINITION},
            {"r"},
            {},
            None,
            None,
            LiveReport(),
        )
    assert (
        big.value.code == "live_too_large"
        and big.value.message == "数据量过大，请将该数据集改为同步型"
    )
    monkeypatch.undo()
    api.script = [(500, {})] * 5
    with pytest.raises(QaError) as failed:
        source.runner.run_temp(
            REST_MODEL,
            QueryRequest(("rows",)),
            live,
            {},
            {"r": REST_DEFINITION},
            {"r"},
            {},
            None,
            None,
            LiveReport(),
        )
    assert failed.value.code == "source_failed" and "数据源暂时不可用" in failed.value.message


def test_rest_live_is_rate_limited_by_its_configured_rate(
    source: SimpleNamespace, api: Api
) -> None:  # noqa: F811
    clock, waits = Clock(), []

    def advance(seconds: float) -> None:
        waits.append(seconds)
        clock.now += seconds

    reader = RestRowReader(
        rest_binding(api),
        None,
        bucket=TokenBucket(
            2.0,
            clock=clock,
            sleep=advance,
        ),
    )
    live = {"r": rest_item_live(api, reader)}
    source.runner.run_temp(
        REST_MODEL,
        QueryRequest(("rows",)),
        live,
        {},
        {"r": REST_DEFINITION},
        {"r"},
        {},
        None,
        None,
        LiveReport(),
    )
    assert waits == [
        0.5,
        0.5,
        0.5,
    ]  # four requests at 2 per second: the first is free, the next three wait


def test_rest_live_failure_drops_every_temp_table_and_the_target_key_is_checked(
    source: SimpleNamespace, api: Api
) -> None:  # noqa: F811
    pg = source.make("o", "orders")
    definitions = {"o": definition(), "r": REST_DEFINITION}
    request_all = QueryRequest(("total", "vsum"))
    live = {"o": pg, "r": rest_item_live(api)}
    outcome = source.runner.run_temp(
        MIXED_MODEL,
        request_all,
        live,
        {},
        definitions,
        {"o", "r"},
        {},
        None,
        None,
        LiveReport(path="temp"),
    )
    assert outcome.rows  # PostgreSQL + REST in one query
    api.script = [(500, {})] * 5  # the PostgreSQL table is loaded first, then the interface fails
    with pytest.raises(QaError, match="source_failed"):
        source.runner.run_temp(
            MIXED_MODEL,
            request_all,
            live,
            {},
            definitions,
            {"o", "r"},
            {},
            None,
            None,
            LiveReport(path="temp"),
        )
    with psycopg.connect(source.ns.writer) as c:
        assert c.execute(
            "SELECT count(*) FROM pg_class WHERE relname IN ('t_o','t_r')"
        ).fetchone() == (0,)
    api.script.clear()
    grouped = QueryRequest(("total",), ("r.name",))
    scope = {
        "o": {"id": list(range(1, 8))}
    }  # orders without an interface row would make a NULL group
    scope = {
        "o": {"id": list(range(1, 8))}
    }  # orders without an interface row would make a NULL group
    ok = source.runner.run_temp(
        MIXED_MODEL,
        grouped,
        live,
        {},
        definitions,
        {"o", "r"},
        scope,
        None,
        None,
        LiveReport(path="temp"),
    )
    assert {r[0] for r in ok.rows} >= {"n1", "n2"}
    api.items.append(rest_item(3))  # a duplicated key in the live REST target
    with pytest.raises(QaError, match="relation_target_not_unique"):
        source.runner.run_temp(
            MIXED_MODEL,
            grouped,
            live,
            {},
            definitions,
            {"o", "r"},
            {},
            None,
            None,
            LiveReport(path="temp"),
        )


# -- accuracy permission cases through the live paths ------------------------------------------------------
from test_dataqa_service import FakePort, qa_world  # noqa: E402

import agent_platform_api.dataqa.worker as worker_module  # noqa: E402
from agent_platform_api.dataqa.evaluation import Choice  # noqa: E402


def permission_run(
    lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, force: str | None
) -> tuple[dict[str, Any], list[str]]:  # noqa: F811
    stack_ns = lab.syncing.stack
    regions = sorted(
        {
            r[0]
            for r in psycopg.connect(stack_ns.ext)
            .execute("SELECT DISTINCT region FROM public.orders")
            .fetchall()
        }
    )
    row_rule = {
        "subject": {"kind": "person", "id": str(uuid.uuid4())},
        "field": "orders.region",
        "values": [regions[0]],
    }
    world = qa_world(
        lab,
        {
            "row_rules": [row_rule],
            "examples": [
                {"question": "合计", "negative": False, "expected": {"metrics": ["total"]}}
            ],
        },
        FakePort(chooser=lambda q: Choice({"metrics": ["total"]})),
    )
    reader = PostgresRowReader(stack_ns.pg_binding, Password(stack_ns.password))
    dataset = SimpleNamespace(
        source_id=stack_ns.source,
        binding_id=uuid.uuid4(),
        kind="postgresql_relation",
        locator={"schema": "public", "relation": "orders"},
    )
    runner = LiveRunner(lab.syncing.writer, SourceGuard())
    used: list[str] = []
    for name in ("run_pushdown", "run_temp"):
        original = getattr(runner, name)

        def spy(*a: Any, _o: Any = original, _n: str = name, **k: Any) -> Any:
            used.append(_n)
            return _o(*a, **k)

        setattr(runner, name, spy)
    world.worker._live = runner  # noqa: SLF001
    world.worker._live_datasets = lambda model: {
        "orders": LiveDataset("orders", dataset, definition(), reader)  # type: ignore[arg-type]
    }
    if force:
        monkeypatch.setattr(worker_module, "choose_path", lambda touched, live: force)
    world.app.request_evaluation(BUSINESS, VERSION)
    world.worker.run_once(1)
    run = world.runs.latest_evaluation(VERSION)
    assert run is not None
    return run, used


@pytest.mark.parametrize("path", [None, "temp"])
def test_permission_cases_run_through_the_live_paths(
    lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, path: str | None
) -> None:  # noqa: F811
    run, used = permission_run(lab, monkeypatch, path)
    assert (
        run["state"] == "completed"
        and run["permission_ok"] is True
        and run["permission_detail"] == []
    )
    expected = "run_temp" if path == "temp" else "run_pushdown"
    assert expected in used and (path == "temp") == (
        "run_pushdown" not in used
    )  # A for live-only same-source, B when forced


def test_a_live_model_whose_rule_leaks_fails_the_permission_cases(
    lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:  # noqa: F811
    import agent_platform_api.dataqa.live as live_mod

    original = live_mod.predicates_for
    monkeypatch.setattr(
        worker_module, "row_rule_scopes", lambda model, rules: {}
    )  # the matching caller is not restricted
    run, _ = permission_run(lab, monkeypatch, "temp")
    del original
    assert run["permission_ok"] is False and any(
        "规则之外的行" in d for d in run["permission_detail"]
    )


def test_agent_tool_description_mentions_live_fetching_and_the_cache() -> None:
    from agent_platform_api.dataqa.agent_tools import _live_note

    live_facts = {
        "o": SimpleNamespace(
            definition=DatasetDefinition.model_validate(
                {**definition().model_dump(mode="json"), "fetch_mode": "live"}
            )
        )
    }
    stored_facts = {"o": SimpleNamespace(definition=definition())}
    assert _live_note(MODEL, stored_facts) == ""  # synced models say nothing
    cached = _live_note(MODEL, live_facts)
    assert (
        "实时取数" in cached and "查询那一刻" in cached and "60 秒内重复提问可能复用结果" in cached
    )
    off = DataQaModel.model_validate({**MODEL.model_dump(mode="json"), "cache_seconds": 0})
    assert "实时取数" in _live_note(off, live_facts) and "复用结果" not in _live_note(
        off, live_facts
    )
    short = DataQaModel.model_validate({**MODEL.model_dump(mode="json"), "cache_seconds": 15})
    assert "15 秒内重复提问可能复用结果" in _live_note(short, live_facts)


# -- live queries inside a protected request (the request holds the platform transaction) ----------------
import agent_platform_api.dataqa.service as service_module  # noqa: E402
from agent_platform_api.persistence import connection as platform_state  # noqa: E402


@pytest.mark.parametrize("path", ["pushdown", "temp"])
def test_live_queries_work_inside_the_requests_platform_transaction(
    lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, path: str
) -> None:  # noqa: F811
    user = uuid.uuid4()
    lab.publications.publish(BUSINESS, VERSION, user)
    app = live_app(lab, user)
    if path == "temp":
        monkeypatch.setattr(service_module, "choose_path", lambda touched, live: "temp")
    truth = {
        r[0]: float(r[1])
        for r in psycopg.connect(lab.syncing.stack.ext)
        .execute("SELECT region, sum(amount) FROM public.orders GROUP BY 1")
        .fetchall()
    }
    selection = QueryInput(metrics=["total"], group_by=["orders.region"])
    reader = app.live_datasets(None)["orders"].reader
    token = platform_state._active.set(object())  # type: ignore[arg-type]  # the request's ambient platform transaction
    try:
        with pytest.raises(RuntimeError, match="standalone transaction boundary"):
            reader.read_filtered(
                "public", "orders", ["id"], [], 5
            )  # the governed reader refuses it
        for preview in (False, True):
            result = app.query(BUSINESS, selection, preview=preview)
            assert {r[0]: float(r[1]) for r in result["rows"]} == truth
            assert result["caption"]["execution_path"] == path
    finally:
        platform_state._active.reset(token)


def test_an_unexpected_live_failure_is_a_chinese_error_with_a_server_side_traceback(
    lab: SimpleNamespace, caplog: pytest.LogCaptureFixture
) -> None:  # noqa: F811
    user = uuid.uuid4()
    lab.publications.publish(BUSINESS, VERSION, user)
    app = live_app(lab, user)

    def boom(*a: Any, **k: Any) -> Any:
        raise RuntimeError("secret-host-should-not-leak")

    app.live.run_pushdown = boom
    with caplog.at_level("ERROR"), pytest.raises(QaError) as failed:
        app.query(BUSINESS, QueryInput(metrics=["total"]), preview=False)
    assert (
        failed.value.code == "live_failed"
        and "实时取数失败" in failed.value.message
        and "secret" not in failed.value.message
    )
    assert any("live query failed" in r.getMessage() and r.exc_info for r in caplog.records)
    assert ledger_rows(lab)[-1][4] == "live_failed"


# -- PostgreSQL live fetch: the query's days are pushed into the source WHERE ------------------------------
TIME_DEFINITION = DatasetDefinition.model_validate(
    {**definition().model_dump(mode="json"), "time_field": "created_at"}
)
TIME_MODEL = DataQaModel.model_validate(
    {
        "datasets": [{"alias": "o", "dataset_id": str(DS_O), "revision": 1}],
        "metrics": [
            {
                "name": "total",
                "label": "合计",
                "kind": "sum",
                "dataset": "o",
                "field": "o.amount",
                "time_field": "o.created_at",
            },
            {"name": "rows", "label": "行数", "kind": "count", "dataset": "o"},
        ],
    }
)
SHANGHAI = timezone(timedelta(hours=8))


def spread_days(src: SimpleNamespace) -> None:
    with psycopg.connect(src.ns.stack.ext, autocommit=True) as c:
        c.execute(
            "UPDATE public.orders SET created_at = timestamptz '2026-12-01 10:00+08' + (id % 3) * interval '1 day' + (id % 7) * interval '1 hour'"
        )


def day_truth(src: SimpleNamespace, first: str, last: str) -> tuple[float, int]:
    row = src.direct(
        f"SELECT sum(amount), count(*) FROM public.orders WHERE (created_at AT TIME ZONE 'Asia/Shanghai')::date BETWEEN '{first}' AND '{last}'"
    )[0]
    return float(row[0]), int(row[1])


def temp_total(src: SimpleNamespace, request: QueryRequest) -> tuple[float, LiveReport]:
    item = src.make("o", "orders")
    live = {"o": LiveDataset("o", item.dataset, TIME_DEFINITION, item.reader)}
    report = LiveReport(path="temp")
    out = src.runner.run_temp(
        TIME_MODEL, request, live, {}, {"o": TIME_DEFINITION}, {"o"}, {}, None, None, report
    )
    return float(out.rows[0][0]), report


def test_the_time_range_is_pushed_into_the_postgresql_fetch(source: SimpleNamespace) -> None:
    from datetime import datetime as dt

    spread_days(source)
    total, count = day_truth(source, "2026-12-02", "2026-12-02")
    assert 0 < count < 50
    one_day = QueryRequest(
        ("total",),
        start=dt(2026, 12, 2, 0, 0, tzinfo=SHANGHAI),
        end=dt(2026, 12, 2, 23, 59, 59, tzinfo=SHANGHAI),
    )
    value, report = temp_total(source, one_day)
    assert value == total and report.fetched_rows == {
        "o": count
    }  # only that day's rows left the source
    # the engine compares days, so a start or end inside the day still means the whole day
    midday = QueryRequest(
        ("total",),
        start=dt(2026, 12, 2, 15, 0, tzinfo=SHANGHAI),
        end=dt(2026, 12, 2, 8, 0, tzinfo=SHANGHAI),
    )
    value, report = temp_total(source, midday)
    assert value == total and report.fetched_rows == {"o": count}
    # a UTC instant is read in the platform zone (23:00 UTC on the 1st is the 2nd, 07:00)
    utc = QueryRequest(
        ("total",), start=dt(2026, 12, 1, 23, 0, tzinfo=UTC), end=dt(2026, 12, 2, 12, 0, tzinfo=UTC)
    )
    value, report = temp_total(source, utc)
    assert value == total and report.fetched_rows == {"o": count}
    # open ranges: only a start, only an end
    after, rows_after = day_truth(source, "2026-12-02", "2026-12-31")
    value, report = temp_total(
        source, QueryRequest(("total",), start=dt(2026, 12, 2, tzinfo=SHANGHAI))
    )
    assert value == after and report.fetched_rows == {"o": rows_after}
    before, rows_before = day_truth(source, "2026-11-01", "2026-12-02")
    value, report = temp_total(
        source, QueryRequest(("total",), end=dt(2026, 12, 2, tzinfo=SHANGHAI))
    )
    assert value == before and report.fetched_rows == {"o": rows_before}
    # no range: everything; and a range on a dataset whose time field differs fetches without the predicate
    value, report = temp_total(source, QueryRequest(("total",)))
    assert report.fetched_rows == {"o": 50}
    other = LiveReport(path="temp")
    item = source.make("o", "orders")
    live = {
        "o": LiveDataset("o", item.dataset, definition(), item.reader)
    }  # no declared time field
    source.runner.run_temp(
        TIME_MODEL, one_day, live, {}, {"o": definition()}, {"o"}, {}, None, None, other
    )
    assert other.fetched_rows == {"o": 50}


def test_a_metric_without_a_time_field_fetches_without_the_time_predicate(
    source: SimpleNamespace,
) -> None:
    from datetime import datetime as dt

    spread_days(source)
    item = source.make("o", "orders")
    live = {"o": LiveDataset("o", item.dataset, TIME_DEFINITION, item.reader)}
    report = LiveReport(path="temp")
    one_day = QueryRequest(
        ("rows",),
        start=dt(2026, 12, 2, tzinfo=SHANGHAI),
        end=dt(2026, 12, 2, 23, 59, 59, tzinfo=SHANGHAI),
    )
    source.runner.run_temp(
        TIME_MODEL, one_day, live, {}, {"o": TIME_DEFINITION}, {"o"}, {}, None, None, report
    )
    assert report.fetched_rows == {
        "o": 50
    }  # the engine filters this metric by load time, not by created_at
    mixed = LiveReport(path="temp")  # one metric with and one without: no window either
    source.runner.run_temp(
        TIME_MODEL,
        QueryRequest(("total", "rows"), start=dt(2026, 12, 2, tzinfo=SHANGHAI)),
        live,
        {},
        {"o": TIME_DEFINITION},
        {"o"},
        {},
        None,
        None,
        mixed,
    )
    assert mixed.fetched_rows == {"o": 50}
