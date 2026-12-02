"""Accuracy test of an analytics model version: model selections versus expected selections,
numeric agreement and the permission case. The model is reached only through a port."""

from __future__ import annotations

import datetime as dt
import math
import threading
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError

from agent_platform_api.agent.session_time import time_line
from agent_platform_api.authorization.domain import Subject

from .execution import (
    AnalyticsError,
    ProcessAnalytics,
    ProcessQuery,
    PublishedModel,
    QueryResult,
    TimeRange,
)
from .isolation import run_outside_transaction
from .model_schema import (
    DraftProposalItems,
    Example,
    ModelContent,
    coverage_issues,
    to_process_query,
)
from .model_service import HEARTBEAT_SECONDS, AnalyticsModelService, ModelError, Run, Version
from .scope import ProcessScope, ProcessScopeResolver, VersionScope
from .tools import QUERY_TOOL_NAME, analytics_tools

ACCURACY_THRESHOLD = 0.9
NUMERIC_TOLERANCE = 0.01
ADDITIVE = frozenset(
    {"instance_count", "completed_count", "node_backlog_count", "return_count", "transfer_count"}
)
SYSTEM = (
    "你是流程数据分析助手。需要统计数字时调用 query_process_metrics；"
    "无法用给定指标和字段回答的问题，直接说明无法回答，不要调用工具。"
)


class ModelChoice(BaseModel):
    """What the model did with one question: a tool call, or an answer without one."""

    model_config = ConfigDict(extra="forbid")
    tool_name: str | None = None
    arguments: dict[str, Any] | None = None
    text: str = ""


@dataclass(frozen=True)
class ModelCallContext:
    """Who asked, for which business, and which run a call belongs to (evidence, claims)."""

    actor_id: UUID
    business_id: UUID
    run_id: UUID | None = None


class AnalyticsModelPort(Protocol):
    """The platform default model, behind the provider execution plumbing."""

    def registry(self) -> tuple[UUID | None, str | None]: ...

    def choose(
        self,
        question: str,
        tools: tuple[dict[str, Any], ...],
        system: str,
        context: ModelCallContext,
    ) -> ModelChoice: ...

    def draft(
        self, dictionary: list[dict[str, Any]], context: ModelCallContext
    ) -> dict[str, Any]: ...


def _filter_key(item: Any) -> tuple[str, str, str]:
    value = item.value
    text = ",".join(sorted(str(v) for v in value)) if isinstance(value, list) else str(value)
    return (item.field, item.op, text)


def clip_to_today(value: TimeRange | None, today: dt.date | None) -> TimeRange | None:
    """Data after today cannot exist, so a range ending later is the same as one ending today
    (a full-year choice equals this_year-to-date); start dates must still match."""
    if value is None or today is None or value.end <= today:
        return value
    return TimeRange(start=value.start, end=today)


def selections_equal(
    expected: ProcessQuery, actual: ProcessQuery, today: dt.date | None = None
) -> bool:
    """Semantic equality: metric, group and filter sets; grain only when time is grouped;
    the time range after both are clipped to end at `today`."""
    grouped_by_time = "time" in expected.group_by
    return (
        set(expected.metrics) == set(actual.metrics)
        and set(expected.group_by) == set(actual.group_by)
        and (not grouped_by_time or (expected.grain or "month") == (actual.grain or "month"))
        and expected.time_basis == actual.time_basis
        and clip_to_today(expected.time_range, today) == clip_to_today(actual.time_range, today)
        and {_filter_key(f) for f in expected.filters} == {_filter_key(f) for f in actual.filters}
    )


def rows_equal(left: QueryResult, right: QueryResult, tolerance: float = NUMERIC_TOLERANCE) -> bool:
    if [c["key"] for c in left.columns] != [c["key"] for c in right.columns]:
        return False
    if len(left.rows) != len(right.rows):
        return False

    def key(row: list[Any]) -> str:
        return "|".join(
            str(v) for v in row if not isinstance(v, int | float) or isinstance(v, bool)
        )

    def number(value: Any) -> bool:
        return isinstance(value, int | float) and not isinstance(value, bool)

    for a, b in zip(
        sorted(left.rows, key=lambda r: (key(r), str(r))),
        sorted(right.rows, key=lambda r: (key(r), str(r))),
        strict=True,
    ):
        for x, y in zip(a, b, strict=True):
            if number(x) and number(y):
                if not math.isclose(x, y, abs_tol=tolerance):
                    return False
            elif x != y:
                return False
    return True


@dataclass(frozen=True)
class CaseOutcome:
    example_id: str
    negative: bool
    selection_ok: bool
    numeric_ok: bool | None
    selection: dict[str, Any] | None
    detail: str

    def row(self) -> dict[str, Any]:
        return {
            "example_id": self.example_id,
            "negative": self.negative,
            "selection_ok": self.selection_ok,
            "numeric_ok": self.numeric_ok,
            "selection": self.selection,
            "detail": self.detail,
        }


def score_case(
    example: Example,
    choice: ModelChoice,
    business_id: UUID,
    today: dt.date,
    run_query: Any,
) -> CaseOutcome:
    """`run_query(ProcessQuery) -> QueryResult` executes under the administrator scope."""
    called = choice.tool_name == QUERY_TOOL_NAME
    if example.negative:
        ok = not called
        return CaseOutcome(
            example.id,
            True,
            ok,
            None,
            choice.arguments if called else None,
            "" if ok else "反例不应调用分析工具",
        )
    assert example.expected is not None
    if not called or choice.arguments is None:
        return CaseOutcome(example.id, False, False, None, None, "模型没有调用分析工具")
    arguments = dict(choice.arguments)
    if str(arguments.pop("business", business_id)) != str(business_id):
        return CaseOutcome(example.id, False, False, None, choice.arguments, "选择了其他业务")
    try:
        actual = ProcessQuery.model_validate(arguments)
    except ValidationError:
        return CaseOutcome(example.id, False, False, None, choice.arguments, "选择参数无效")
    expected = to_process_query(example.expected, today)
    selection_ok = selections_equal(expected, actual, today)
    if not selection_ok:
        return CaseOutcome(example.id, False, False, None, choice.arguments, "选择与期望不一致")
    try:
        numeric_ok = rows_equal(run_query(expected), run_query(actual))
    except (AnalyticsError, ValueError):
        numeric_ok = False
    detail = "" if numeric_ok else "数值与期望不一致"
    return CaseOutcome(example.id, False, True, numeric_ok, choice.arguments, detail)


def summarize(outcomes: list[CaseOutcome]) -> tuple[float, bool]:
    accuracy = sum(o.selection_ok for o in outcomes) / len(outcomes) if outcomes else 0.0
    numeric = all(o.numeric_ok for o in outcomes if o.numeric_ok is not None) and not any(
        o.numeric_ok is False for o in outcomes
    )
    return accuracy, numeric


def passes(accuracy: float, numeric_ok: bool, permission_ok: bool, coverage_ok: bool) -> bool:
    return accuracy >= ACCURACY_THRESHOLD and numeric_ok and permission_ok and coverage_ok


class ModelEvaluator:
    def __init__(
        self,
        service: AnalyticsModelService,
        analytics: ProcessAnalytics,
        port: AnalyticsModelPort,
        scopes: ProcessScopeResolver | None = None,
        today: Any = None,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
    ) -> None:
        self._heartbeat_seconds = heartbeat_seconds
        self._service, self._analytics, self._port = service, analytics, port
        self._scopes = scopes
        self._today = today or (lambda: dt.datetime.now(dt.UTC).date())

    def request(
        self,
        business_id: UUID,
        version_id: UUID,
        actor: UUID,
        restricted_user: UUID | None = None,
    ) -> Run:
        """Only queues the run; a worker executes it outside any request."""
        version = self._service.repository.version(business_id, version_id)
        if version is None:
            raise ModelError("model_version_not_found", 404)
        return self._service.repository.create_run(
            version, actor, self._port.registry(), restricted_user
        )

    def run(
        self, run_id: UUID, restricted_user: UUID | None = None, actor_id: UUID | None = None
    ) -> None:
        """Executed outside any ambient transaction: provider dispatch needs a clean context."""
        run_outside_transaction(self._run, run_id, restricted_user, actor_id)

    def _run(
        self, run_id: UUID, restricted_user: UUID | None = None, actor_id: UUID | None = None
    ) -> None:
        repository = self._service.repository
        run = repository.run(run_id)
        if run is None or not repository.start_run(run_id):
            return
        stop = threading.Event()
        beat = threading.Thread(target=self._heartbeat, args=(run_id, stop), daemon=True)
        beat.start()
        try:
            version = repository.version(run.business_id, run.version_id)
            if version is None:
                raise ModelError("model_version_not_found", 404)
            self._execute(run, version, restricted_user, actor_id or UUID(int=0))
        except Exception as error:  # noqa: BLE001 - recorded as a failed run, never raised
            repository.fail_run(run_id, getattr(error, "code", type(error).__name__))
        finally:
            stop.set()

    def _heartbeat(self, run_id: UUID, stop: threading.Event) -> None:
        """A live run proves itself every few seconds; a stopped process stops proving it."""
        while not stop.wait(self._heartbeat_seconds):
            try:
                self._service.repository.beat(run_id)
            except Exception:  # noqa: BLE001 - a missed beat is retried on the next tick
                continue

    def _execute(
        self, run: Run, version: Version, restricted_user: UUID | None, actor_id: UUID
    ) -> None:
        content = version.content
        published = PublishedModel(version.id, content, version.content_hash)
        admin = self._analytics.administrator_scope(run.business_id)
        today = self._today()

        def as_admin(query: ProcessQuery) -> QueryResult:
            return self._analytics.execute(admin, query, published)

        fields = self._analytics.administrator_fields(run.business_id, published)
        limits = self._analytics.time_limits(run.business_id)
        tools = analytics_tools(
            (
                (
                    str(run.business_id),
                    "本业务",
                    self._notes(content),
                    fields,
                    *((limits,) if limits else ()),
                ),
            )
        )
        moment = dt.datetime.combine(today, dt.time(12, 0), tzinfo=dt.UTC)
        system = SYSTEM + "\n" + time_line(moment)[0]
        outcomes = [
            score_case(
                example,
                self._port.choose(
                    example.question,
                    tools,
                    system,
                    ModelCallContext(actor_id, run.business_id, run.id),
                ),
                run.business_id,
                today,
                as_admin,
            )
            for example in content.examples
        ]
        accuracy, numeric_ok = summarize(outcomes)
        permission_ok = self._permission(
            run.business_id, content, published, restricted_user, today
        )
        coverage_ok = not coverage_issues(content)
        self._service.repository.finish_run(
            run.id,
            accuracy=accuracy,
            numeric_ok=numeric_ok,
            permission_ok=permission_ok,
            coverage_ok=coverage_ok,
            passed=passes(accuracy, numeric_ok, permission_ok, coverage_ok),
            cases=[o.row() for o in outcomes],
        )

    @staticmethod
    def _notes(content: ModelContent) -> tuple[tuple[str, str, str], ...]:
        return tuple(
            (m.id, m.name, "、".join(s.term for s in content.synonyms if s.target == m.id))
            for m in content.metrics
        )

    def _restricted_scope(self, business_id: UUID, user: UUID | None) -> ProcessScope | None:
        if user is not None and self._scopes is not None:
            from agent_platform_api.authorization.domain import SubjectKind

            return self._scopes.resolve(Subject(user, SubjectKind.HUMAN), business_id)
        catalog = self._analytics.load_catalog(business_id)
        sampled = self._analytics.sample_applicant(business_id)
        if sampled is None:
            return None
        return ProcessScope(
            business_id,
            UUID(int=0),
            sampled,
            False,
            tuple(VersionScope(v, "participant", "own_nodes") for v in catalog.version_ids),
        )

    def _permission(
        self,
        business_id: UUID,
        content: ModelContent,
        published: PublishedModel,
        user: UUID | None,
        today: dt.date,
    ) -> bool:
        """Restricted results are a subset of the administrator's, and a field the restricted
        principal cannot see is refused."""
        scope = self._restricted_scope(business_id, user)
        if scope is None:
            return False
        admin = self._analytics.administrator_scope(business_id)
        probe = next(
            (
                e.expected
                for e in content.examples
                if e.expected
                and not e.expected.filters
                and not any(g.startswith("field:") for g in e.expected.group_by)
                and not any(m not in ADDITIVE for m in e.expected.metrics)
            ),
            None,
        )
        if probe is not None:
            query = to_process_query(probe, today)
            wide = self._analytics.execute(admin, query, published)
            narrow = self._analytics.execute(scope, query, published)
            if not _subset(narrow, wide):
                return False
        hidden = self._analytics.hidden_field(scope, published)
        if hidden is None:
            return True
        try:
            self._analytics.execute(
                scope,
                ProcessQuery(metrics=["instance_count"], group_by=[f"field:{hidden}"]),
                published,
            )
        except AnalyticsError as error:
            return error.code == "field_not_visible"
        return False


def _subset(narrow: QueryResult, wide: QueryResult) -> bool:
    metric_columns = [i for i, c in enumerate(narrow.columns) if c["key"] in ADDITIVE]

    def group(row: list[Any], skip: list[int]) -> tuple[str, ...]:
        return tuple(str(v) for i, v in enumerate(row) if i not in skip)

    wide_rows = {group(r, metric_columns): r for r in wide.rows}
    for row in narrow.rows:
        match = wide_rows.get(group(row, metric_columns))
        if match is None:
            if any(isinstance(v, int | float) and v for v in row):
                return False
            continue
        for index in metric_columns:
            if (row[index] or 0) > (match[index] or 0) + NUMERIC_TOLERANCE:
                return False
    return True


def proposal_from(raw: dict[str, Any]) -> DraftProposalItems:
    return DraftProposalItems.model_validate(raw)
