# mypy: disable-error-code="arg-type,unused-ignore,assignment,attr-defined"
# ruff: noqa: E501, F811
"""Process analytics model: schema, scoring, gates, lifecycle and runtime (scratch databases)."""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import sql
from pydantic import ValidationError
from test_analytics_postgres import (
    ADMIN,
    APPLICANT,
    BUSINESS,
    F_AMOUNT,
    F_NAME,
    F_NOTE,
    OTHER,
    databases,  # noqa: F401 - fixture
)
from test_process_analytics import (  # noqa: F401 - fixtures
    ADMINISTRATOR,
    USERS,
    resolver,
    stack,
)

from agent_platform_api.analytics.execution import (
    AnalyticsError,
    ProcessAnalytics,
    ProcessQuery,
    PublishedModel,
    TimeRange,
)
from agent_platform_api.analytics.model_evaluation import (
    ACCURACY_THRESHOLD,
    CaseOutcome,
    ModelChoice,
    ModelEvaluator,
    passes,
    rows_equal,
    score_case,
    selections_equal,
    summarize,
)
from agent_platform_api.analytics.model_schema import (
    ExpectedSelection,
    ModelContent,
    RelativeRange,
    content_hash,
    coverage_issues,
    forbidden_field_ids,
    resolve_time_range,
    structural_issues,
    to_process_query,
)
from agent_platform_api.analytics.model_service import (
    AnalyticsModelService,
    ModelError,
    ModelRepository,
)
from agent_platform_api.analytics.tools import analytics_tools

MANAGES_TENANCY = True
TYPES = {F_NAME: "text", F_AMOUNT: "decimal", F_NOTE: "text"}
TODAY = dt.date(2026, 12, 1)
UP = (
    Path(__file__).resolve().parents[3] / "migrations/platform/0113_process_analytics_models.up.sql"
)
DOWN = UP.with_name("0113_process_analytics_models.down.sql")
EXECUTION = UP.with_name("0114_analytics_model_execution.up.sql")
REQUESTS = UP.with_name("0115_analytics_model_draft_requests.up.sql")
DIAGNOSTICS = UP.with_name("0116_analytics_draft_diagnostics.up.sql")


def execution_tables_sql() -> str:
    """The part of 0114 that lives in the analytics schema (the rest patches provider guards)."""
    return EXECUTION.read_text(encoding="utf-8").split("ALTER TABLE platform_provider_execution")[0]


def example(identifier: str, question: str, **expected: Any) -> dict[str, Any]:
    return {
        "id": identifier,
        "question": question,
        "expected": {"metrics": ["instance_count"], **expected},
    }


def content_dict(extra_examples: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    examples = [
        example("total", "一共多少流程"),
        example("done", "完成了多少", metrics=["completed_count"]),
        example("rate", "完成率是多少", metrics=["completion_rate"]),
        example("monthly", "各月发起多少", group_by=["time"], grain="month"),
        example("amount", "总金额", metrics=["amount_total"]),
        example("avg", "平均金额", metrics=["amount_avg"]),
        example("dept", "各部门多少", group_by=["department"]),
        example("backlog", "各节点积压", metrics=["node_backlog_count"], group_by=["node"]),
        example("returns", "退回多少次", metrics=["return_count"]),
        example("year", "今年发起多少", time_range={"relative": "this_year"}),
        {"id": "weather", "question": "今天天气如何", "negative": True},
        *(extra_examples or []),
    ]
    return {
        "attributes": [
            {"field_id": F_AMOUNT, "role": "measure", "unit": "元"},
            {"field_id": F_NAME, "role": "dimension"},
            {"field_id": F_NOTE, "role": "forbidden"},
        ],
        "metrics": [
            {"id": "amount_total", "name": "总金额", "type": "sum", "measure_field_id": F_AMOUNT},
            {"id": "amount_avg", "name": "平均金额", "type": "avg", "measure_field_id": F_AMOUNT},
        ],
        "synonyms": [{"term": "报修量", "target_kind": "metric", "target": "instance_count"}],
        "examples": examples,
    }


def content(extra: list[dict[str, Any]] | None = None) -> ModelContent:
    return ModelContent.model_validate(content_dict(extra))


# -- schema -----------------------------------------------------------------------------------
def test_schema_is_strict_and_shapes_are_checked() -> None:
    with pytest.raises(ValidationError):
        ModelContent.model_validate({"unknown": 1})
    with pytest.raises(ValidationError):  # ratio needs both parts
        ModelContent.model_validate(
            {"metrics": [{"id": "r", "name": "比", "type": "ratio", "numerator": "a"}]}
        )
    with pytest.raises(ValidationError):  # sum needs a measure field
        ModelContent.model_validate({"metrics": [{"id": "s", "name": "和", "type": "sum"}]})
    with pytest.raises(
        ValidationError
    ):  # an example is positive or negative, never both or neither
        ModelContent.model_validate(
            {
                "examples": [
                    {
                        "id": "e1",
                        "question": "问题？？",
                        "negative": True,
                        "expected": {"metrics": ["instance_count"]},
                    }
                ]
            }
        )
    with pytest.raises(ValidationError):
        ModelContent.model_validate({"examples": [{"id": "e1", "question": "问题？？"}]})
    with pytest.raises(ValidationError):  # identifiers are plain
        ModelContent.model_validate({"metrics": [{"id": "Bad Id", "name": "x", "type": "count"}]})
    assert content().metrics[0].time_basis == "started"
    assert forbidden_field_ids(content()) == {F_NOTE}


def test_references_and_forbidden_fields_are_checked() -> None:
    assert structural_issues(content(), TYPES) == []
    bad = content_dict()
    bad["metrics"].append({"id": "instance_count", "name": "重名", "type": "count"})
    bad["metrics"].append(
        {"id": "note_cnt", "name": "备注数", "type": "count_distinct", "measure_field_id": F_NOTE}
    )
    bad["metrics"].append(
        {"id": "name_sum", "name": "姓名和", "type": "sum", "measure_field_id": F_NAME}
    )
    bad["metrics"].append(
        {"id": "ghost", "name": "幽灵", "type": "sum", "measure_field_id": "nope"}
    )
    bad["examples"].append(example("forbidden", "按备注分组", group_by=[f"field:{F_NOTE}"]))
    bad["synonyms"].append({"term": "某", "target_kind": "metric", "target": "missing"})
    issues = structural_issues(ModelContent.model_validate(bad), TYPES)
    for expected in (
        "metric_id_collides_with_standard",
        "forbidden_field_used:note_cnt",
        "metric_measure_not_numeric:name_sum",
        "metric_field_unknown:ghost",
        "forbidden_field_used:forbidden",
        "synonym_target_unknown:某",
    ):
        assert expected in issues, expected


def test_relative_ranges_resolve_against_the_run_date() -> None:
    today = dt.date(2026, 3, 15)
    resolved = {
        n: resolve_time_range(RelativeRange(relative=n), today)
        for n in ("this_month", "last_month", "last_30_days", "this_year", "last_year")
    }
    assert resolved["this_month"] == TimeRange(start=dt.date(2026, 3, 1), end=today)
    assert resolved["last_month"] == TimeRange(start=dt.date(2026, 2, 1), end=dt.date(2026, 2, 28))
    assert resolved["last_30_days"] == TimeRange(start=dt.date(2026, 2, 14), end=today)
    assert resolved["this_year"] == TimeRange(start=dt.date(2026, 1, 1), end=today)
    assert resolved["last_year"] == TimeRange(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
    assert resolve_time_range(
        RelativeRange(relative="last_month"), dt.date(2026, 1, 5)
    ) == TimeRange(start=dt.date(2025, 12, 1), end=dt.date(2025, 12, 31))
    assert resolve_time_range(None, today) is None


def test_coverage_rules() -> None:
    assert coverage_issues(content()) == []
    short = ModelContent.model_validate(
        {**content_dict(), "examples": content_dict()["examples"][:5]}
    )
    assert "examples_fewer_than_10" in coverage_issues(
        short
    ) and "no_negative_example" in coverage_issues(short)
    unused = content_dict()
    unused["metrics"].append({"id": "extra", "name": "未用", "type": "count"})
    assert "metric_without_example:extra" in coverage_issues(ModelContent.model_validate(unused))


# -- scoring ----------------------------------------------------------------------------------
def query(**fields: Any) -> ProcessQuery:
    return ProcessQuery.model_validate({"metrics": ["instance_count"], **fields})


def test_selection_equality_is_semantic() -> None:
    expected = to_process_query(
        ExpectedSelection.model_validate(
            {
                "metrics": ["instance_count", "completed_count"],
                "group_by": ["time", "department"],
                "grain": "month",
                "time_range": {"relative": "this_year"},
            }
        ),
        TODAY,
    )
    same = query(
        metrics=["completed_count", "instance_count"],
        group_by=["department", "time"],
        grain="month",
        time_range={"start": "2026-01-01", "end": "2026-12-01"},
    )
    assert selections_equal(expected, same)
    assert not selections_equal(
        expected,
        query(
            metrics=["instance_count"],
            group_by=["time", "department"],
            grain="month",
            time_range={"start": "2026-01-01", "end": "2026-12-01"},
        ),
    )
    assert not selections_equal(expected, same.model_copy(update={"grain": "week"}))
    assert not selections_equal(
        expected,
        same.model_copy(
            update={"time_range": TimeRange(start=dt.date(2026, 1, 2), end=dt.date(2026, 12, 1))}
        ),
    )
    plain = query()
    assert selections_equal(plain, query(grain="week"))  # grain only matters when time is grouped
    filtered = query(filters=[{"field": "status", "op": "in", "value": ["a", "b"]}])
    assert selections_equal(
        filtered, query(filters=[{"field": "status", "op": "in", "value": ["b", "a"]}])
    )
    assert not selections_equal(filtered, plain)


def test_case_scoring_for_positive_negative_and_invalid_calls() -> None:
    from agent_platform_api.analytics.execution import QueryResult

    def run(_q: ProcessQuery) -> QueryResult:
        return QueryResult(
            columns=[{"key": "instance_count", "label": "x"}], rows=[[3]], caption={}
        )

    positive = ModelContent.model_validate(content_dict()).examples[0]
    negative = ModelContent.model_validate(content_dict()).examples[-1]
    call = ModelChoice(
        tool_name="query_process_metrics",
        arguments={"business": str(BUSINESS), "metrics": ["instance_count"]},
    )
    assert score_case(positive, call, BUSINESS, TODAY, run).selection_ok
    assert not score_case(positive, ModelChoice(text="我不知道"), BUSINESS, TODAY, run).selection_ok
    assert not score_case(
        positive,
        ModelChoice(
            tool_name="query_process_metrics",
            arguments={"business": str(uuid.uuid4()), "metrics": ["instance_count"]},
        ),
        BUSINESS,
        TODAY,
        run,
    ).selection_ok
    broken = score_case(
        positive,
        ModelChoice(
            tool_name="query_process_metrics", arguments={"business": str(BUSINESS), "metrics": []}
        ),
        BUSINESS,
        TODAY,
        run,
    )
    assert not broken.selection_ok and broken.numeric_ok is None
    assert score_case(negative, ModelChoice(text="无法回答"), BUSINESS, TODAY, run).selection_ok
    assert not score_case(negative, call, BUSINESS, TODAY, run).selection_ok


def test_numeric_check_applies_only_to_selection_correct_positive_cases() -> None:
    from agent_platform_api.analytics.execution import QueryResult

    seen: list[ProcessQuery] = []

    def run(q: ProcessQuery) -> QueryResult:
        seen.append(q)
        return QueryResult(
            columns=[{"key": "instance_count", "label": "x"}], rows=[[len(seen)]], caption={}
        )

    positive = ModelContent.model_validate(content_dict()).examples[0]
    wrong = ModelChoice(
        tool_name="query_process_metrics",
        arguments={"business": str(BUSINESS), "metrics": ["completed_count"]},
    )
    outcome = score_case(positive, wrong, BUSINESS, TODAY, run)
    assert (
        not outcome.selection_ok and outcome.numeric_ok is None and seen == []
    )  # nothing executed
    right = ModelChoice(
        tool_name="query_process_metrics",
        arguments={"business": str(BUSINESS), "metrics": ["instance_count"]},
    )
    good = score_case(positive, right, BUSINESS, TODAY, run)
    assert good.selection_ok and len(seen) == 2
    assert (
        good.numeric_ok is False
    )  # the stub returns different rows per call: a real disagreement fails
    # a wrong selection costs accuracy only; the numeric gate stays open
    accuracy, numeric = summarize([outcome, CaseOutcome("ok", False, True, True, None, "")])
    assert accuracy == 0.5 and numeric is True


def test_numeric_comparison_uses_a_tolerance_and_row_order_is_free() -> None:
    from agent_platform_api.analytics.execution import QueryResult

    def result(rows: list[list[Any]]) -> QueryResult:
        return QueryResult(
            columns=[{"key": "d", "label": "d"}, {"key": "n", "label": "n"}], rows=rows, caption={}
        )

    assert rows_equal(result([["a", 1.0], ["b", 2.0]]), result([["b", 2.004], ["a", 1.0]]))
    assert not rows_equal(result([["a", 1.0]]), result([["a", 1.5]]))
    assert not rows_equal(result([["a", 1.0]]), result([["a", 1.0], ["b", 2.0]]))


def test_pass_rule_needs_accuracy_numbers_permission_and_coverage() -> None:
    def outcomes(correct: int, total: int) -> list[CaseOutcome]:
        return [CaseOutcome(str(i), False, i < correct, True, None, "") for i in range(total)]

    accuracy, numeric = summarize(outcomes(9, 10))
    assert accuracy == pytest.approx(0.9) and numeric and ACCURACY_THRESHOLD == 0.9
    assert passes(accuracy, numeric, True, True)
    assert not passes(summarize(outcomes(8, 10))[0], True, True, True)
    assert (
        not passes(1.0, False, True, True)
        and not passes(1.0, True, False, True)
        and not passes(1.0, True, True, False)
    )
    assert not summarize([CaseOutcome("x", False, True, False, None, "")])[1]


def test_tool_declaration_lists_published_business_metrics_and_synonyms() -> None:
    declared = analytics_tools(
        ((str(BUSINESS), "测试业务", (("amount_total", "总金额", "金额合计、总额"),)),)
    )
    query_tool = declared[0]["parameters"]["properties"]["metrics"]
    assert "amount_total" in query_tool["items"]["enum"] and "金额合计" in query_tool["description"]
    plain = analytics_tools(((str(BUSINESS), "测试业务"),))
    assert "amount_total" not in plain[0]["parameters"]["properties"]["metrics"]["items"]["enum"]


# -- migration --------------------------------------------------------------------------------
pg = pytest.mark.skipif(ADMIN is None, reason="test DB required")


def prepare_platform_tables(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_business")
        c.execute("CREATE TABLE IF NOT EXISTS platform_business.businesses (id uuid PRIMARY KEY)")
        c.execute(
            "INSERT INTO platform_business.businesses VALUES (%s) ON CONFLICT DO NOTHING",
            (BUSINESS,),
        )


@pg
def test_migration_0113_up_down_up_and_immutability(databases: tuple[str, str]) -> None:  # noqa: F811
    _src, dst = databases
    prepare_platform_tables(dst)
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute(UP.read_text(encoding="utf-8"))
        c.execute(DOWN.read_text(encoding="utf-8"))
        assert c.execute("SELECT to_regnamespace('platform_process_analytics')").fetchone() == (
            None,
        )
        c.execute(UP.read_text(encoding="utf-8"))
        version = uuid.uuid4()
        c.execute(
            "INSERT INTO platform_process_analytics.model_version (id, business_id, number, content, content_hash, created_by) VALUES (%s,%s,1,'{}',%s,%s)",
            (version, BUSINESS, "a" * 64, uuid.uuid4()),
        )
        with pytest.raises(psycopg.Error):
            c.execute("UPDATE platform_process_analytics.model_version SET number = 2")
        with pytest.raises(psycopg.Error):
            c.execute("DELETE FROM platform_process_analytics.model_version")
        with pytest.raises(
            psycopg.Error
        ):  # a publication must point at a version of the same business
            c.execute(
                "INSERT INTO platform_process_analytics.model_publication (business_id, version_id, revision, published_by) VALUES (%s,%s,1,%s)",
                (uuid.uuid4(), version, uuid.uuid4()),
            )
        with pytest.raises(psycopg.Error):
            c.execute(DOWN.read_text(encoding="utf-8"))  # retained versions block down


# -- lifecycle against the analytics scratch stack ---------------------------------------------
class FakePort:
    def __init__(self, breaker: set[str] | None = None, registry: str = "4") -> None:
        self.breaker, self._registry = breaker or set(), registry
        self.asked: list[str] = []

    def registry(self) -> tuple[uuid.UUID | None, str | None]:
        return uuid.UUID(int=7), self._registry

    def choose(
        self, question: str, tools: tuple[dict[str, Any], ...], system: str, context: Any = None
    ) -> ModelChoice:
        self.asked.append(question)
        assert tools[0]["name"] == "query_process_metrics" and "无法回答" in system
        assert "当前时间：" in system  # the same time line the agent session carries
        properties = tools[0]["parameters"]["properties"]
        assert any(i.startswith("field:") for i in properties["group_by"]["items"]["enum"])
        assert "金额" in properties["group_by"]["description"]
        match = next((e for e in content().examples if e.question == question), None)
        if match is None or match.negative or question in self.breaker:
            if question in self.breaker and match is not None and not match.negative:
                return ModelChoice(
                    tool_name="query_process_metrics",
                    arguments={"business": str(BUSINESS), "metrics": ["return_count"]},
                )
            return ModelChoice(text="这个问题我无法回答")
        assert match.expected is not None
        q = to_process_query(match.expected, TODAY)
        return ModelChoice(
            tool_name="query_process_metrics",
            arguments={"business": str(BUSINESS), **q.model_dump(mode="json", exclude_none=True)},
        )

    def draft(self, dictionary: list[dict[str, Any]], context: Any = None) -> dict[str, Any]:
        return {"metrics": []}


class Lifecycle:
    def __init__(self, stack: Any, port: FakePort) -> None:
        prepare_platform_tables(stack.dst)
        with psycopg.connect(stack.dst, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS platform_process_analytics CASCADE")
            c.execute(UP.read_text(encoding="utf-8"))
            c.execute(execution_tables_sql())
            c.execute(REQUESTS.read_text(encoding="utf-8"))
            c.execute(DIAGNOSTICS.read_text(encoding="utf-8"))
        self.port = port
        self.analytics = ProcessAnalytics(stack.reader, resolver(), row_cap=1000)
        self.service = AnalyticsModelService(
            ModelRepository(stack.dst), self.analytics, port.registry
        )
        self.analytics._models = self.service.published
        self.evaluator = ModelEvaluator(
            self.service, self.analytics, port, resolver(), today=lambda: TODAY
        )
        self.actor = uuid.uuid4()

    def freeze(self, data: dict[str, Any] | None = None) -> Any:
        draft = self.service.repository.draft(BUSINESS)
        saved = self.service.save_draft(
            BUSINESS,
            draft.revision,
            ModelContent.model_validate(data or content_dict()),
            self.actor,
        )
        return self.service.freeze(BUSINESS, saved.revision, self.actor)

    def evaluate(self, version: Any) -> Any:
        run = self.evaluator.request(BUSINESS, version.id, self.actor)
        self.evaluator.run(run.id)
        finished = self.service.repository.run(run.id)
        assert finished is not None
        return finished


@pg
def test_draft_revisions_freeze_validation_and_immutable_versions(stack: Any) -> None:
    life = Lifecycle(stack, FakePort())
    first = life.service.save_draft(BUSINESS, 0, ModelContent(), life.actor)
    assert first.revision == 1
    with pytest.raises(ModelError) as conflict:
        life.service.save_draft(BUSINESS, 0, ModelContent(), life.actor)
    assert conflict.value.status == 409
    with pytest.raises(ModelError) as stale:
        life.service.save_draft(BUSINESS, 5, ModelContent(), life.actor)
    assert stale.value.code == "model_revision_conflict"
    # a forbidden field inside a metric blocks freezing; so does an example that cannot execute
    bad = content_dict()
    bad["metrics"].append(
        {"id": "note_cnt", "name": "备注数", "type": "count_distinct", "measure_field_id": F_NOTE}
    )
    life.service.save_draft(BUSINESS, 1, ModelContent.model_validate(bad), life.actor)
    with pytest.raises(ModelError) as invalid:
        life.service.freeze(BUSINESS, 2, life.actor)
    assert invalid.value.status == 422 and any(
        i.startswith("forbidden_field_used") for i in invalid.value.issues
    )
    broken = content_dict(
        [example("broken", "按不存在的字段", group_by=["field:" + str(uuid.uuid4())])]
    )
    life.service.save_draft(BUSINESS, 2, ModelContent.model_validate(broken), life.actor)
    with pytest.raises(ModelError) as refused:
        life.service.freeze(BUSINESS, 3, life.actor)
    assert any(i.startswith("example_field_unknown") for i in refused.value.issues)
    version = life.freeze()
    assert version.number == 1 and version.content_hash == content_hash(content())
    assert life.freeze().number == 2
    assert [v.number for v in life.service.repository.versions(BUSINESS)] == [2, 1]
    with pytest.raises(ModelError):
        life.service.freeze(BUSINESS, 99, life.actor)


@pg
def test_accuracy_run_evidence_publish_gate_and_runtime(stack: Any) -> None:
    port = FakePort()
    life = Lifecycle(stack, port)
    version = life.freeze()
    with pytest.raises(ModelError) as gated:  # no evidence yet
        life.service.publish(BUSINESS, version.id, life.actor)
    assert gated.value.code == "evaluation_required"
    run = life.evaluate(version)
    assert run.state == "completed" and run.passed is True
    assert (
        run.selection_accuracy == 1.0 and run.numeric_ok and run.permission_ok and run.coverage_ok
    )
    assert (run.model_registry_id, run.model_registry_version) == (uuid.UUID(int=7), "4")
    cases = life.service.repository.cases(run.id)
    assert (
        len(cases) == 11
        and all(c["selection_ok"] for c in cases)
        and [c["negative"] for c in cases].count(True) == 1
    )
    # before publishing the runtime knows only the standard metrics
    assert life.analytics.published(BUSINESS) is None
    with pytest.raises(AnalyticsError):
        life.analytics.query(ADMINISTRATOR, BUSINESS, ProcessQuery(metrics=["amount_total"]))
    life.service.publish(BUSINESS, version.id, life.actor)
    published = life.analytics.published(BUSINESS)
    assert published is not None and published.version_id == version.id
    result = life.analytics.query(ADMINISTRATOR, BUSINESS, ProcessQuery(metrics=["amount_total"]))
    assert (
        result.rows == [[12.5]]
        and result.model_version_id == str(version.id)
        and result.caption["metrics"] == ["总金额"]
    )
    # the published model hides a forbidden field from everyone, administrators included
    with pytest.raises(AnalyticsError) as hidden:
        life.analytics.query(
            ADMINISTRATOR,
            BUSINESS,
            ProcessQuery(metrics=["instance_count"], group_by=[f"field:{F_NOTE}"]),
        )
    assert hidden.value.code == "field_not_visible"
    catalog = life.analytics.catalog(ADMINISTRATOR, BUSINESS)
    assert F_NOTE not in {f["id"] for f in catalog["fields"]} and "amount_total" in {
        m["name"] for m in catalog["metrics"]
    }
    assert (
        catalog["model_version_id"] == str(version.id)
        and catalog["synonyms"][0]["term"] == "报修量"
    )
    # the runtime follows the latest PUBLISHED version; a newer frozen one changes nothing until published
    newer = life.freeze(content_dict([example("extra", "再问一次", metrics=["transfer_count"])]))
    assert life.analytics.published(BUSINESS).version_id == version.id  # type: ignore[union-attr]
    assert life.service.passing_run(newer) is None
    # evidence is bound to the registered model: a different model version invalidates it
    life.port._registry = "5"
    assert life.service.passing_run(version) is None
    with pytest.raises(ModelError):
        life.service.publish(BUSINESS, version.id, life.actor)


@pg
def test_a_model_that_picks_wrong_selections_fails_the_gate(stack: Any) -> None:
    life = Lifecycle(stack, FakePort(breaker={"各月发起多少", "总金额", "平均金额"}))
    version = life.freeze()
    run = life.evaluate(version)
    assert run.state == "completed" and run.passed is False
    assert (
        run.selection_accuracy == pytest.approx(8 / 11)
        and run.selection_accuracy < ACCURACY_THRESHOLD
    )
    failed = [c for c in life.service.repository.cases(run.id) if not c["selection_ok"]]
    assert len(failed) == 3 and all(c["detail"] for c in failed)
    with pytest.raises(ModelError) as refused:
        life.service.publish(BUSINESS, version.id, life.actor)
    assert refused.value.code == "evaluation_required"
    assert life.analytics.published(BUSINESS) is None


@pg
def test_a_failing_model_call_records_a_failed_run(stack: Any) -> None:
    life = Lifecycle(stack, FakePort())
    version = life.freeze()

    def explode(*_a: Any, **_k: Any) -> ModelChoice:
        raise RuntimeError("provider unavailable")

    life.port.choose = explode  # type: ignore[method-assign]
    run = life.evaluate(version)
    assert run.state == "failed" and run.error_code == "RuntimeError" and run.passed is None


@pg
def test_permission_case_uses_a_restricted_scope_and_refuses_hidden_fields(stack: Any) -> None:
    life = Lifecycle(stack, FakePort())
    version = life.freeze()
    published = PublishedModel(version.id, version.content, version.content_hash)
    scope = life.evaluator._restricted_scope(BUSINESS, None)
    assert scope is not None and scope.subject_id in {APPLICANT, OTHER} and not scope.administrator
    assert life.evaluator._permission(BUSINESS, version.content, published, None, TODAY) is True
    narrow = life.analytics.execute(scope, ProcessQuery(metrics=["instance_count"]), published)
    wide = life.analytics.execute(
        life.analytics.administrator_scope(BUSINESS),
        ProcessQuery(metrics=["instance_count"]),
        published,
    )
    assert narrow.rows[0][0] <= wide.rows[0][0] and narrow.rows == [[1]]
    # a chosen real member is used when given
    chosen = life.evaluator._restricted_scope(BUSINESS, USERS[APPLICANT].id)
    assert chosen is not None and chosen.subject_id == APPLICANT


def test_ddl_files_are_registered() -> None:
    import hashlib
    import json

    manifest = json.loads((UP.parents[2] / "infra/local-acceptance/migrations.json").read_text())
    entry = next(
        m
        for m in manifest["migrations"]
        if m["path"].endswith("0113_process_analytics_models.up.sql")
    )
    assert entry["sha256"] == hashlib.sha256(UP.read_text(encoding="utf-8").encode()).hexdigest()
    assert (UP.parent / "README.md").read_text(encoding="utf-8").count(
        "0113 process analytics models"
    ) == 1
    _ = (ProcessAnalytics, sql)


@pg
def test_caption_is_chinese_and_records_the_platform_zone_time(stack: Any) -> None:
    import re

    analytics = ProcessAnalytics(stack.reader, resolver(), timezone="Asia/Shanghai")
    result = analytics.query(ADMINISTRATOR, BUSINESS, query(group_by=["time"], grain="quarter"))
    assert result.caption["grain_label"] == "按季度" and result.caption["dimensions"] == [
        "时间（按季度）"
    ]
    assert re.fullmatch(r"\d{4}年\d{1,2}月\d{1,2}日 \d{2}:\d{2}", result.caption["data_as_of_text"])
    assert re.fullmatch(
        r"\d{4}年\d{1,2}月\d{1,2}日 \d{2}:\d{2}",
        analytics.catalog(ADMINISTRATOR, BUSINESS)["data_as_of_text"],
    )


def age_heartbeat(dsn: str, run_id: Any, seconds: int | None) -> None:
    with psycopg.connect(dsn, autocommit=True) as c:
        if seconds is None:
            c.execute(
                "UPDATE platform_process_analytics.evaluation_run SET heartbeat_at = NULL, created_at = now() - interval '300 seconds' WHERE id = %s",
                (run_id,),
            )
        else:
            c.execute(
                "UPDATE platform_process_analytics.evaluation_run SET heartbeat_at = now() - %s * interval '1 second' WHERE id = %s",
                (seconds, run_id),
            )


@pg
def test_open_runs_are_unique_per_version_and_stale_ones_are_interrupted(stack: Any) -> None:
    life = Lifecycle(stack, FakePort())
    repository = life.service.repository
    version = life.freeze()
    first = life.evaluator.request(BUSINESS, version.id, life.actor)
    with pytest.raises(ModelError) as busy:  # a second open run for the same version
        life.evaluator.request(BUSINESS, version.id, life.actor)
    assert busy.value.status == 409 and busy.value.code == "evaluation_in_progress"
    other = life.freeze(content_dict([example("extra", "再问一次", metrics=["transfer_count"])]))
    second = life.evaluator.request(BUSINESS, other.id, life.actor)
    assert second.state == "queued"  # another version is free
    repository.start_run(first.id)
    # another process starting up leaves live runs alone: a fresh heartbeat and a just-queued run
    assert repository.interrupt_stale_runs() == 0
    repository.beat(first.id)
    age_heartbeat(stack.dst, first.id, 30)
    assert repository.interrupt_stale_runs() == 0
    # a heartbeat older than 60 seconds is dead; so is a run that never started beating
    age_heartbeat(stack.dst, first.id, 90)
    age_heartbeat(stack.dst, second.id, None)
    assert repository.interrupt_stale_runs() == 2
    for stopped in (repository.run(first.id), repository.run(second.id)):
        assert (
            stopped is not None
            and stopped.state == "failed"
            and stopped.error_code == "interrupted"
            and stopped.finished_at
        )
    assert repository.interrupt_stale_runs() == 0
    again = life.evaluator.request(
        BUSINESS, version.id, life.actor
    )  # the version can be tested again
    assert again.state == "queued"
    life.evaluator.run(again.id)
    finished = repository.run(again.id)
    assert finished is not None and finished.passed is True


@pg
def test_a_new_request_clears_a_stale_run_and_the_running_task_beats(stack: Any) -> None:
    import time

    life = Lifecycle(stack, FakePort())
    repository = life.service.repository
    version = life.freeze()
    stuck = life.evaluator.request(BUSINESS, version.id, life.actor)
    repository.start_run(stuck.id)
    age_heartbeat(stack.dst, stuck.id, 120)
    replacement = life.evaluator.request(
        BUSINESS, version.id, life.actor
    )  # no 409: the old run is dead
    assert replacement.state == "queued"
    old = repository.run(stuck.id)
    assert old is not None and old.error_code == "interrupted"
    # while a run is executing its heartbeat advances
    beats: list[Any] = []

    class SlowPort(FakePort):
        def choose(
            self, question: str, tools: tuple[dict[str, Any], ...], system: str, context: Any = None
        ) -> ModelChoice:
            time.sleep(0.25)
            with psycopg.connect(stack.dst) as c:
                row = c.execute(
                    "SELECT heartbeat_at FROM platform_process_analytics.evaluation_run WHERE id = %s",
                    (replacement.id,),
                ).fetchone()
            beats.append(row[0] if row else None)
            return super().choose(question, tools, system, context)

    slow = Lifecycle(stack, SlowPort())  # recreates the schema: use a fresh run on the new schema
    fresh_version = slow.freeze()
    fresh = slow.evaluator.request(BUSINESS, fresh_version.id, slow.actor)
    slow.evaluator._heartbeat_seconds = 0.1
    replacement = fresh
    slow.evaluator.run(fresh.id)
    seen = [b for b in beats if b is not None]
    assert len(seen) >= 3 and len(set(seen)) >= 2  # the beat moved while the model was answering


def test_count_distinct_may_use_a_dimension_field_but_never_a_forbidden_one() -> None:
    data = content_dict()
    data["attributes"].append({"field_id": "dim", "role": "dimension"})
    data["metrics"].append(
        {"id": "kinds", "name": "种类数", "type": "count_distinct", "measure_field_id": "dim"}
    )
    data["examples"].append(example("kinds_q", "几种", metrics=["kinds"]))
    types = {**TYPES, "dim": "text"}
    assert structural_issues(ModelContent.model_validate(data), types) == []
    summed = content_dict()
    summed["attributes"].append({"field_id": "num", "role": "dimension"})
    summed["metrics"].append(
        {"id": "sum_dim", "name": "和", "type": "sum", "measure_field_id": "num"}
    )
    assert "metric_measure_not_marked:sum_dim" in structural_issues(
        ModelContent.model_validate(summed), {**TYPES, "num": "integer"}
    )
    forbidden = content_dict()
    forbidden["metrics"].append(
        {"id": "bad", "name": "坏", "type": "count_distinct", "measure_field_id": F_NOTE}
    )
    assert "forbidden_field_used:bad" in structural_issues(
        ModelContent.model_validate(forbidden), TYPES
    )


@pg
def test_an_evaluation_run_dispatches_outside_the_ambient_transaction(stack: Any) -> None:
    from test_routing_case_unit import approved, default_row, runtime_with

    from agent_platform_api.analytics.model_output import AnalyticsModelOutput
    from agent_platform_api.analytics.model_port import ProviderAnalyticsModelPort
    from agent_platform_api.provider_execution import analytics_model, routing_cases

    fake = FakePort()
    guarded = pytest.MonkeyPatch()
    try:
        guarded.setattr(routing_cases, "ModelExecutionPolicy", __import__("types").SimpleNamespace)
        runtime = runtime_with([default_row()], approved())
        provider = analytics_model.RealAnalyticsModelProvider(lambda: runtime, "dsn")  # type: ignore[arg-type,return-value]
        provider._record_call = lambda *args: None  # type: ignore[method-assign]
        provider._record_result = lambda call_id, error: None  # type: ignore[method-assign]
        provider.registry = fake.registry  # type: ignore[method-assign]

        def execute(
            call_id: Any, trace: Any, actor: Any, model: Any, context: dict[str, Any]
        ) -> AnalyticsModelOutput:
            choice = fake.choose(
                context["question"],
                tuple(context["tools"]),
                "无法回答 " + context["instructions"],
                None,
            )
            return AnalyticsModelOutput(
                tool_name=choice.tool_name, arguments=choice.arguments, text=choice.text
            )  # type: ignore[arg-type]

        provider._execute = execute  # type: ignore[method-assign]
        life = Lifecycle(stack, ProviderAnalyticsModelPort(provider))  # type: ignore[arg-type]
        version = life.freeze()
        run = life.evaluator.request(BUSINESS, version.id, life.actor)
        life.evaluator.run(run.id, None, life.actor)  # the real complete() guard is crossed
        finished = life.service.repository.run(run.id)
        assert finished is not None and finished.state == "completed" and finished.passed is True
    finally:
        guarded.undo()


# -- the worker runs queued drafts and evaluation runs; requests only queue ----------------------
class Requests:
    """The routes as the platform calls them: inside an open request transaction."""

    def __init__(self, life: Any) -> None:
        from types import SimpleNamespace

        self.life = life
        state = SimpleNamespace(
            analytics_model_service=life.service,
            analytics_model_port=life.port,
            process_analytics=life.analytics,
        )
        self.request = SimpleNamespace(app=SimpleNamespace(state=state))
        self.access = SimpleNamespace(
            require=lambda _op: None, current_subject=lambda: SimpleNamespace(id=life.actor)
        )

    def call(self, function: Any, *args: Any) -> Any:
        from agent_platform_api.persistence import connection as platform_connection

        token = platform_connection._active.set(("dsn", object(), "exclusive"))
        try:
            return function(*args)
        finally:
            platform_connection._active.reset(token)


def make_worker(life: Any) -> Any:
    from agent_platform_api.analytics.model_worker import AnalyticsModelWorker

    return AnalyticsModelWorker(
        life.service,
        lambda: life.evaluator,
        lambda: life.port,
        lambda _b: [
            {
                "field_id": "f",
                "name": "金额",
                "type": "decimal",
                "options": [],
                "source_node": "提交",
                "classification": "Internal",
            }
        ],
        heartbeat_seconds=0.05,
    )


@pg
def test_evaluation_is_queued_by_the_route_and_executed_by_the_worker(stack: Any) -> None:
    from agent_platform_api.analytics import model_api

    port = FakePort()
    life = Lifecycle(stack, port)
    version = life.freeze()
    requests = Requests(life)
    queued = requests.call(
        model_api.start_evaluation,
        BUSINESS,
        version.id,
        model_api.EvaluationBody(restricted_user_id=None),
        requests.request,
        requests.access,
    )
    assert queued["state"] == "queued" and port.asked == []  # nothing dispatched inside the request
    with pytest.raises(Exception) as busy:  # one open run per version
        requests.call(
            model_api.start_evaluation,
            BUSINESS,
            version.id,
            model_api.EvaluationBody(),
            requests.request,
            requests.access,
        )
    assert (
        getattr(busy.value, "status_code", None) == 409
        and busy.value.detail["code"] == "evaluation_in_progress"
    )  # type: ignore[attr-defined]
    worker = make_worker(life)
    assert worker.run_once(1) == 1
    run = life.service.repository.run(uuid.UUID(queued["id"]))
    assert (
        run is not None
        and run.state == "completed"
        and run.passed is True
        and len(port.asked) == 11
    )
    assert worker.run_once(1) == 0  # nothing left to do
    finished = life.service.repository.cases(run.id)
    assert len(finished) == 11
    # the chosen restricted user is remembered for the worker
    other = life.freeze(content_dict([example("extra", "再问一次", metrics=["transfer_count"])]))
    chosen = requests.call(
        model_api.start_evaluation,
        BUSINESS,
        other.id,
        model_api.EvaluationBody(restricted_user_id=APPLICANT),
        requests.request,
        requests.access,
    )
    assert life.service.repository.queued_runs()[0][2] == APPLICANT and chosen["state"] == "queued"


@pg
def test_draft_is_queued_by_the_route_and_executed_by_the_worker(stack: Any) -> None:
    from agent_platform_api.analytics import model_api

    drafted: list[Any] = []

    class DraftingPort(FakePort):
        def draft(self, dictionary: list[dict[str, Any]], context: Any = None) -> dict[str, Any]:
            drafted.append(dictionary)
            return {
                "metrics": [
                    {"id": "avg_amount", "name": "平均金额", "type": "avg", "measure_field_id": "f"}
                ]
            }

    life = Lifecycle(stack, DraftingPort())
    requests = Requests(life)
    queued = requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    assert queued["state"] == "queued" and drafted == []  # no model call inside the request
    with pytest.raises(Exception) as busy:
        requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    assert (
        getattr(busy.value, "status_code", None) == 409
        and busy.value.detail["code"] == "draft_in_progress"
    )  # type: ignore[attr-defined]
    waiting = model_api.read_proposal(
        BUSINESS, uuid.UUID(queued["id"]), requests.request, requests.access
    )
    assert waiting["state"] == "queued" and waiting["items"] is None
    assert make_worker(life).run_once(1) == 1
    done = model_api.read_proposal(
        BUSINESS, uuid.UUID(queued["id"]), requests.request, requests.access
    )
    assert (
        done["state"] == "completed"
        and done["items"]["metrics"][0]["id"] == "avg_amount"
        and "流程数据" in done["note"]
    )
    assert len(drafted) == 1 and set(drafted[0][0]) == {
        "field_id",
        "name",
        "type",
        "options",
        "source_node",
        "classification",
    }  # dictionary only
    with pytest.raises(Exception) as foreign:
        model_api.read_proposal(
            uuid.uuid4(), uuid.UUID(queued["id"]), requests.request, requests.access
        )
    assert getattr(foreign.value, "status_code", None) == 404  # type: ignore[attr-defined]


@pg
def test_a_failing_draft_and_an_interrupted_draft_are_visible(stack: Any) -> None:
    from agent_platform_api.agent.errors import AgentError
    from agent_platform_api.analytics import model_api

    class FailingPort(FakePort):
        def draft(self, dictionary: list[dict[str, Any]], context: Any = None) -> dict[str, Any]:
            raise AgentError("provider_timeout")

    life = Lifecycle(stack, FailingPort())
    requests = Requests(life)
    first = requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    make_worker(life).run_once(1)
    failed = model_api.read_proposal(
        BUSINESS, uuid.UUID(first["id"]), requests.request, requests.access
    )
    assert (
        failed["state"] == "failed"
        and failed["error_code"] == "provider_timeout"
        and failed["items"] is None
    )

    # a proposal that does not fit the schema fails with a stable code too
    class BadPort(FakePort):
        def draft(self, dictionary: list[dict[str, Any]], context: Any = None) -> dict[str, Any]:
            return {"metrics": "nope"}

    life.port = BadPort()
    second = requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    make_worker(life).run_once(1)
    bad = model_api.read_proposal(
        BUSINESS, uuid.UUID(second["id"]), requests.request, requests.access
    )
    assert bad["state"] == "failed" and bad["error_code"] == "proposal_invalid"
    assert bad["raw_output"] == {"metrics": "nope"} and bad["validation_errors"]
    assert any(e.startswith("metrics") for e in bad["validation_errors"]) and bad["items"] is None
    # a draft nobody picks up is interrupted once it is stale, and a new one may be requested
    third = requests.call(model_api.propose, BUSINESS, requests.request, requests.access)
    with psycopg.connect(stack.dst, autocommit=True) as c:
        c.execute(
            "UPDATE platform_process_analytics.draft_request SET created_at = now() - interval '300 seconds' WHERE id = %s",
            (third["id"],),
        )
    assert life.service.repository.interrupt_stale_runs() == 1
    gone = model_api.read_proposal(
        BUSINESS, uuid.UUID(third["id"]), requests.request, requests.access
    )
    assert gone["state"] == "failed" and gone["error_code"] == "interrupted"
    assert (
        requests.call(model_api.propose, BUSINESS, requests.request, requests.access)["state"]
        == "queued"
    )


def test_a_range_is_clipped_to_today_before_comparing() -> None:
    from agent_platform_api.analytics.model_evaluation import clip_to_today

    this_year = to_process_query(
        ExpectedSelection.model_validate(
            {"metrics": ["instance_count"], "time_range": {"relative": "this_year"}}
        ),
        TODAY,
    )
    whole_year = query(time_range={"start": "2026-01-01", "end": "2026-12-31"})
    assert selections_equal(this_year, whole_year, TODAY)  # data after today cannot exist
    assert not selections_equal(this_year, whole_year)  # without the clip they differ
    assert not selections_equal(
        this_year, query(time_range={"start": "2026-01-02", "end": "2026-12-31"}), TODAY
    )  # starts must match
    last_month = to_process_query(
        ExpectedSelection.model_validate(
            {"metrics": ["instance_count"], "time_range": {"relative": "last_month"}}
        ),
        TODAY,
    )
    assert not selections_equal(
        last_month, query(time_range={"start": "2026-11-01", "end": "2026-12-31"}), TODAY
    )  # earlier ends still matter
    assert clip_to_today(None, TODAY) is None
    already = TimeRange(start=dt.date(2026, 1, 1), end=TODAY)
    assert clip_to_today(already, TODAY) == already


def test_the_tool_schema_lists_visible_fields_basis_and_ranges() -> None:
    fields = (("f-amount", "金额"), ("f-name", "姓名"))
    declared = analytics_tools(((str(BUSINESS), "测试业务", (), fields),))
    properties = declared[0]["parameters"]["properties"]
    assert properties["group_by"]["items"]["enum"][-2:] == ["field:f-amount", "field:f-name"]
    assert (
        "field:f-amount=金额" in properties["group_by"]["description"]
        and "department=发起人部门" in properties["group_by"]["description"]
    )
    filter_enum = properties["filters"]["items"]["properties"]["field"]["enum"]
    assert (
        "field:f-name" in filter_enum and "node" not in filter_enum and "department" in filter_enum
    )
    assert (
        "发起时间" in properties["time_basis"]["description"]
        and "缺省" in properties["time_basis"]["description"]
    )
    for phrase in ("本月", "上月", "近30天", "今年", "去年", "YYYY-MM-DD", "今天"):
        assert phrase in properties["time_range"]["description"]
    plain = analytics_tools(((str(BUSINESS), "测试业务"),))
    assert plain[0]["parameters"]["properties"]["group_by"]["items"] == {
        "type": "string"
    }  # no field list, no enum
