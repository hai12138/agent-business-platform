# ruff: noqa: E501
"""问数 model management and queries: management reuses the business machinery; a query needs
tenant membership, a matching data-permission subject ("who may use") and applies the caller's
row rules (person / org unit with descendants / unit leader)."""

from __future__ import annotations

import copy
import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationInfo,
    field_validator,
)

from agent_platform_api.analytics.execution import caption_time
from agent_platform_api.analytics.isolation import run_in_clean_thread
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import PrincipalFacts, Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import (
    Blueprint,
    Business,
    Metadata,
    SubjectOrgUnit,
)
from agent_platform_api.business.domain import Subject as SubjectModel
from agent_platform_api.datasets.storage import TableInfo
from agent_platform_api.runtime.assignment import subject_matches

from .domain import (
    GRAINS,
    DataQaModel,
    ModelRelation,
    ProcessSource,
    RowRule,
    relation_problems,
    row_rule_scopes,
    suggest_relations,
)
from .engine import (
    DatasetFacts,
    QaError,
    QaExecutor,
    QueryFilter,
    QueryOutcome,
    QueryRequest,
    build_engine,
    canonical,
    column_of,
    flat_view,
    manifest_documents,
)
from .evaluation import gate_facts, gate_passed, parse_instant
from .explore import ExploreInput, Plan
from .facts import PostgresDataQaFacts
from .ledger import QueryLedger
from .live import (
    LiveDataset,
    LiveReport,
    LiveRunner,
    choose_path,
    complete_needs,
    restricted_model,
    touched_aliases,
)
from .live import (
    Path as LivePath,
)
from .process_exec import flatten_analytics_select, kinds_for, process_facts
from .process_sql import scoped_process_sql
from .publication import DataQaPublications
from .result_cache import ResultCache, cache_key
from .runs import QaRuns
from .validation import describe, process_fingerprint, reference_problems
from .viewsets import ViewSets, dataset_view

_SUBJECT: TypeAdapter[Any] = TypeAdapter(SubjectModel)
PREVIEW_NAMESPACE = uuid.UUID("5d0f2d4e-8f3b-4b8e-9f43-0d1c1b6e7a11")

logger = logging.getLogger(__name__)


class FilterInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=3, max_length=200)
    op: str = Field(pattern="^(eq|ne|lt|lte|gt|gte|in)$")
    value: str | int | float | bool | list[str | int | float]


class QueryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metrics: list[str] = Field(min_length=1, max_length=10)
    group_by: list[str] = Field(default=[], max_length=5)
    filters: list[FilterInput] = Field(default=[], max_length=10)
    start: datetime | None = None
    end: datetime | None = None
    limit: int = Field(default=1000, ge=1, le=1000)

    @field_validator("start", "end", mode="before")
    @classmethod
    def _platform_time(cls, value: Any, info: ValidationInfo) -> Any:
        if value is None or (isinstance(value, datetime) and value.tzinfo is not None):
            return value
        parsed = parse_instant(value, info.field_name == "end")
        if parsed is None:
            raise ValueError("time_invalid")
        return parsed


def _matches(principal: PrincipalFacts, rule: RowRule, now: datetime) -> bool:
    subject = rule.subject
    if subject.kind == "person":
        return principal.subject.id == subject.id
    if subject.kind == "unit_leader":
        return subject.id in principal.leader_of
    return subject_matches(
        principal,
        SubjectOrgUnit(
            kind="org_unit", unit_ids=(subject.id,), include_descendants=subject.include_descendants
        ),
        now,
        None,
    )


class DataQaApplication:
    def __init__(
        self,
        access: AccessApplication,
        modeling: ModelingApplication,
        publications: DataQaPublications,
        viewsets: ViewSets | None,
        facts: PostgresDataQaFacts,
        ledger: QueryLedger,
        reader_dsn: str,
        clock: Any = None,
        runs: QaRuns | None = None,
        live: LiveRunner | None = None,
        live_datasets: Callable[[DataQaModel], dict[str, LiveDataset]] | None = None,
        cache: ResultCache | None = None,
        process: Any | None = None,
    ) -> None:
        self.runs = runs
        # process analytics (`ProcessAnalytics`): scope resolver, catalog, participation facts
        self.process = process
        self.live, self.live_datasets = live, live_datasets
        self.cache = cache if cache is not None else ResultCache()
        self.access, self.modeling, self.publications = access, modeling, publications
        self.viewsets, self.facts, self.ledger, self.reader_dsn = (
            viewsets,
            facts,
            ledger,
            reader_dsn,
        )
        self._clock = clock or (lambda: datetime.now(UTC))
        self._engines: dict[tuple[str, str], Any] = {}

    # -- management ---------------------------------------------------------------------------
    def _model_of(self, business: Business) -> DataQaModel:
        if business.blueprint.kind != "data_qa" or business.blueprint.data_qa is None:
            raise QaError("not_a_data_qa_model", "这不是问数模型")
        return business.blueprint.data_qa

    def list(self, limit: int, offset: int) -> tuple[Business, ...]:
        return self.modeling.list_businesses(limit, offset, "data_qa")

    def create(self, name: str, purpose: str) -> Business:
        blueprint = Blueprint(
            metadata=Metadata(name=name, purpose=purpose or name),
            kind="data_qa",
            data_qa=DataQaModel(),
        )
        return self.modeling.perform(
            "create",
            None,
            lambda actor, trace: self.modeling.service.create(
                blueprint, actor_id=actor, trace_id=trace
            ),
        )

    def get(self, business_id: UUID) -> Business:
        business = self.modeling.perform(
            "read", business_id, lambda _a, _t: self.modeling.service.get(business_id)
        )
        self._model_of(business)
        return business

    def save(
        self, business_id: UUID, expected: int, content: DataQaModel, name: str | None
    ) -> Business:
        def command(actor: UUID, trace: UUID) -> Business:
            current = self.modeling.service.get(business_id)
            self._model_of(current)
            metadata = (
                current.blueprint.metadata
                if name is None
                else Metadata(name=name, purpose=current.blueprint.metadata.purpose)
            )
            pinned = self._pin_processes(business_id, content)
            self._check_references(pinned)
            blueprint = current.blueprint.model_copy(
                update={"data_qa": pinned, "metadata": metadata}
            )
            return self.modeling.service.save(
                business_id,
                expected,
                Blueprint.model_validate(blueprint.model_dump(mode="json")),
                actor_id=actor,
                trace_id=trace,
            )

        return self.modeling.perform("update", business_id, command)

    def _process_catalog(self, business_id: UUID) -> dict[str, Any]:
        """Fields of a business's process data as the 问数 model pins them (Chinese labels, types,
        classification from the latest version), with the version set the views cover."""
        if self.process is None:
            raise QaError("dataqa_unavailable", "流程数据分析未配置，不能引用流程数据")
        try:
            catalog = self.process.load_catalog(business_id)
        except Exception as error:  # noqa: BLE001
            raise QaError("process_not_ready", "流程数据还没有准备好，请稍后再试") from error
        business = self.modeling.service.get(business_id)
        classes = {str(f.id): f.classification for f in business.blueprint.fields}
        kinds = PROCESS_PIN_TYPES
        return {
            "business_id": str(business_id),
            "name": business.blueprint.metadata.name,
            "version_ids": [str(v) for v in catalog.version_ids],
            "fields": [
                {
                    "field_id": f.field_id,
                    "column": f.column,
                    "label": f.label,
                    "type": kinds.get(f.field_type, f.field_type),
                    "classification": classes.get(f.field_id, "Internal"),
                }
                for f in catalog.fields
                if not f.deprecated and kinds.get(f.field_type, f.field_type) is not None
            ],
        }

    def process_sources(self, business_id: UUID) -> dict[str, Any]:
        """Businesses of the model's tenant that have process data, with their fields."""

        def read(_actor: UUID, _trace: UUID) -> dict[str, Any]:
            self._model_of(self.modeling.service.get(business_id))
            tenant = self.modeling.service.repository.business_tenant(business_id)
            found: list[dict[str, Any]] = []
            for other in self.modeling.service.list_businesses(100, 0, "process"):
                if self.modeling.service.repository.business_tenant(other.id) != tenant:
                    continue
                try:
                    found.append(self._process_catalog(other.id))
                except QaError:
                    continue
            return {"sources": found}

        return self.modeling.perform("read", business_id, read)

    def _pin_processes(self, business_id: UUID, content: DataQaModel) -> DataQaModel:
        """Re-pin every process source from the current process catalog: only businesses of the
        model's tenant, only existing fields; columns, types, labels, versions and fingerprint
        always come from the platform, never from the client."""
        if not content.processes:
            return content
        tenant = self.modeling.service.repository.business_tenant(business_id)
        data = content.model_dump(mode="json")
        pinned: list[dict[str, Any]] = []
        for source in content.processes:
            if self.modeling.service.repository.business_tenant(source.business_id) != tenant:
                raise QaError("process_tenant_mismatch", "只能引用本租户业务的流程数据")
            catalog = self._process_catalog(source.business_id)
            by_id = {f["field_id"]: f for f in catalog["fields"]}
            missing = [f.field_id for f in source.fields if f.field_id not in by_id]
            if missing:
                raise QaError("process_field_unknown", "引用了流程数据中不存在的字段")
            item = {
                **source.model_dump(mode="json"),
                "version_ids": catalog["version_ids"],
                "fields": [by_id[f.field_id] for f in source.fields],
            }
            draft = ProcessSource.model_validate({**item, "fingerprint": "0" * 64})
            item["fingerprint"] = process_fingerprint(draft)
            pinned.append(item)
        data["processes"] = pinned
        return DataQaModel.model_validate(data)

    def _check_references(self, content: DataQaModel) -> None:
        states = {d.alias: self.facts.dataset(d.dataset_id, d.revision) for d in content.datasets}
        definitions = {a: s.definition for a, s in states.items() if s is not None and s.definition}
        problems = reference_problems(content, definitions)
        if problems:
            raise QaError("model_invalid", "问数模型内容不合法：" + describe(problems))

    def readiness(self, business_id: UUID) -> Any:
        return self.modeling.perform(
            "read", business_id, lambda _a, _t: self.modeling.service.readiness(business_id)
        )

    def suggestions(self, business_id: UUID) -> dict[str, Any]:
        model = self._model_of(self.get(business_id))
        states = {d.alias: self.facts.dataset(d.dataset_id, d.revision) for d in model.datasets}
        definitions = {a: s.definition for a, s in states.items() if s and s.definition}
        syncs = {a: (s.sync if s else None) for a, s in states.items()}
        problems = relation_problems(model, definitions, syncs)
        suggested: list[ModelRelation] = suggest_relations(model, definitions)
        return {
            "suggestions": [r.model_dump(mode="json") for r in suggested],
            "problems": [
                {"from_alias": a, "to_alias": b, "codes": codes}
                for (a, b), codes in problems.items()
            ],
        }

    def freeze(self, business_id: UUID, expected: int) -> Any:
        return self.modeling.perform(
            "freeze",
            business_id,
            lambda actor, trace: self.modeling.service.freeze(
                business_id, expected, actor_id=actor, trace_id=trace
            ),
        )

    def versions(self, business_id: UUID) -> Any:
        return self.modeling.perform(
            "read", business_id, lambda _a, _t: self.modeling.service.versions(business_id)
        )

    def publish(self, business_id: UUID, version_id: UUID) -> dict[str, Any]:
        def command(actor: UUID, _trace: UUID) -> dict[str, Any]:
            version = self.modeling.service.version(business_id, version_id)
            model = version.blueprint.data_qa
            if version.blueprint.kind != "data_qa" or model is None:
                raise QaError("not_a_data_qa_model", "这不是问数模型的版本")
            if self.viewsets is None:
                raise QaError("dataqa_unavailable", "分析库未配置，不能发布问数模型")
            self._require_gate(version_id, model)
            self.viewsets.ensure(version_id, model)
            return self.publications.publish(business_id, version_id, actor)

        return self.modeling.perform("freeze", business_id, command)

    def _runs(self) -> QaRuns:
        if self.runs is None:
            raise QaError("dataqa_unavailable", "问数模型的起草和测试服务未配置")
        return self.runs

    def _require_gate(self, version_id: UUID, model: DataQaModel) -> None:
        run = self.runs.latest_completed(version_id) if self.runs is not None else None
        if not gate_passed(model, run):
            failing = "；".join(f.detail for f in gate_facts(model, run) if not f.ok)
            raise QaError("gate_not_passed", "发布门槛未通过：" + failing)

    def gate(self, business_id: UUID, version_id: UUID) -> dict[str, Any]:
        def command(_actor: UUID, _trace: UUID) -> dict[str, Any]:
            version = self.modeling.service.version(business_id, version_id)
            model = version.blueprint.data_qa
            if model is None:
                raise QaError("not_a_data_qa_model", "这不是问数模型的版本")
            run = self.runs.latest_completed(version_id) if self.runs is not None else None
            facts = gate_facts(model, run)
            return {
                "passed": all(f.ok for f in facts) and len(facts) == 7,
                "facts": [{"key": f.key, "ok": f.ok, "detail": f.detail} for f in facts],
            }

        return self.modeling.perform("read", business_id, command)

    def request_draft(self, business_id: UUID) -> dict[str, Any]:
        def command(actor: UUID, _trace: UUID) -> dict[str, Any]:
            business = self.modeling.service.get(business_id)
            model = self._model_of(business)
            if not model.datasets:
                raise QaError("datasets_required", "请先选用数据集再让 AI 起草")
            return self._runs().enqueue_draft(business_id, business.revision, actor)

        return self.modeling.perform("update", business_id, command)

    def latest_draft(self, business_id: UUID) -> dict[str, Any] | None:
        return self.modeling.perform(
            "read", business_id, lambda _a, _t: self._runs().latest_draft(business_id)
        )

    def request_evaluation(self, business_id: UUID, version_id: UUID) -> dict[str, Any]:
        def command(actor: UUID, _trace: UUID) -> dict[str, Any]:
            version = self.modeling.service.version(business_id, version_id)
            if version.blueprint.data_qa is None:
                raise QaError("not_a_data_qa_model", "这不是问数模型的版本")
            return self._runs().enqueue_evaluation(business_id, version_id, actor)

        return self.modeling.perform("freeze", business_id, command)

    def latest_evaluation(self, business_id: UUID, version_id: UUID) -> dict[str, Any] | None:
        return self.modeling.perform(
            "read", business_id, lambda _a, _t: self._runs().latest_evaluation(version_id)
        )

    def publication(self, business_id: UUID) -> dict[str, Any] | None:
        return self.modeling.perform(
            "read", business_id, lambda _a, _t: self.publications.active(business_id)
        )

    # -- queries ------------------------------------------------------------------------------
    def _caller(
        self, business_id: UUID, version_id: UUID | None, subject: Subject | None = None
    ) -> tuple[PrincipalFacts, bool]:
        subject = subject or self.access.current_subject()
        principal, everything = self.access.tenant_principal(subject)
        tenant = self.modeling.service.repository.business_tenant(business_id)
        if tenant is None or (not everything and tenant not in principal.tenant_ids):
            raise AccessDeniedError()
        if everything:
            return principal, True
        now = self._clock()
        for row in self.access.repository.subject_policies(business_id):
            if (
                row["action"] == "read"
                and row["resource_type"] == "business_resource"
                and row["effect"] == "allow"
                and row.get("business_version_id") in (None, version_id)
                and subject_matches(principal, _SUBJECT.validate_python(row["subject"]), now, None)
            ):
                return principal, False
        raise AccessDeniedError()

    def query(
        self,
        business_id: UUID,
        selection: QueryInput,
        *,
        preview: bool,
        subject: Subject | None = None,
        session: UUID | None = None,
    ) -> dict[str, Any]:
        version_id: UUID | None = None
        if preview:
            business = self.modeling.perform(
                "read", business_id, lambda _a, _t: self.modeling.service.get(business_id)
            )
            model = self._model_of(business)
            principal, everything = self.access.tenant_principal(
                subject or self.access.current_subject()
            )
            key = uuid.uuid5(PREVIEW_NAMESPACE, str(business_id))
        else:
            published = self.publications.active(business_id)
            if published is None:
                raise QaError("not_published", "问数模型还没有发布")
            version_id = published["version_id"]
            principal, everything = self._caller(business_id, version_id, subject)
            version = self.modeling.service.version(business_id, version_id)
            if version.blueprint.data_qa is None:
                raise QaError("not_a_data_qa_model", "这不是问数模型的版本")
            model = version.blueprint.data_qa
            key = version_id
        caller = principal.subject.id
        now = self._clock()
        matching = [] if everything else [r for r in model.row_rules if _matches(principal, r, now)]
        no_rows = bool(model.row_rules) and not matching and not everything
        for reference in selection.group_by:
            grain = reference.partition("__")[2]
            if grain and grain not in GRAINS:
                raise QaError("grain_invalid", "时间粒度不在允许范围内")
        live_map = self.live_datasets(model) if self.live_datasets is not None else {}
        data_as_of = self.facts.data_as_of(
            [d.dataset_id for d in model.datasets],
            [d.dataset_id for d in model.datasets if d.alias in live_map],
        )
        row_rules_applied = bool(matching) or no_rows
        request = QueryRequest(
            tuple(selection.metrics),
            tuple(selection.group_by),
            tuple(QueryFilter(f.field, f.op, f.value) for f in selection.filters),
            selection.start,
            selection.end,
            selection.limit,
        )
        row_values = row_rule_scopes(model, matching)
        touched = touched_aliases(model, request)
        path = choose_path(touched, live_map)
        process_aliases = touched & {p.alias for p in model.processes}
        # live datasets with process data: the live temp path, process members caller-scoped
        mixed = bool(process_aliases and touched & set(live_map))
        if process_aliases:
            path = "temp" if mixed else "process"
        process_refs = [
            {"business_id": str(p.business_id), "version_ids": [str(v) for v in p.version_ids]}
            for p in model.processes
            if p.alias in process_aliases
        ] or None
        report = LiveReport(path=path)
        cache_id: str | None = None
        if (
            not preview
            and version_id is not None
            and model.cache_seconds > 0
            and not model.processes
        ):
            cache_id = cache_key(
                version_id,
                {
                    "metrics": selection.metrics,
                    "group_by": selection.group_by,
                    "filters": [f.model_dump(mode="json") for f in selection.filters],
                    "start": selection.start,
                    "end": selection.end,
                    "limit": selection.limit,
                },
                self.modeling.service.repository.business_tenant(business_id),
                row_values,
                no_rows,
            )
            hit = self.cache.get(cache_id)
            if hit is not None:
                self._ledger(
                    business_id, version_id, preview, caller, selection, hit["row_count"], 0,
                    hit["caption"]["data_as_of"], row_rules_applied, None, session, "cache", {}, 0,
                )  # fmt: skip
                return copy.deepcopy({**hit, "caption": {**hit["caption"], "cached": True}})
        try:
            if self.viewsets is None:
                raise QaError("dataqa_unavailable", "分析库未配置，不能查询问数模型")
            schema, kinds = self.viewsets.ensure(key, model, record=not preview)
            facts: dict[str, Any] = {
                **self.viewsets.facts(model),
                **{p.alias: process_facts(p) for p in model.processes},
            }
            classifications = self._classifications(model, facts, selection)
            if path == "process":
                if no_rows:
                    outcome = QueryOutcome([], [], [], data_as_of, 0)
                else:
                    asked = subject or self.access.current_subject()
                    process_sql, process_as_of = self._process_sql(model, process_aliases, asked)
                    outcome = self._run_process(
                        model, schema, facts, touched, process_sql, request, row_values,
                        classifications, data_as_of,
                    )  # fmt: skip
                    if process_as_of is not None:
                        data_as_of = _earliest(data_as_of, process_as_of)
            elif path == "stored":
                sub = restricted_model(model, {a for a in kinds}) if live_map else model
                engine = self._engine(key, schema, sub, facts, kinds)
                outcome = QaExecutorFor(self.reader_dsn, schema).query(
                    engine, sub, kinds, request, row_values=row_values, no_rows=no_rows,
                    classifications=classifications, data_as_of=data_as_of,
                )  # fmt: skip
            else:
                if self.live is None:
                    raise QaError("dataqa_unavailable", "实时取数未配置，不能查询实时数据集")
                if no_rows:
                    outcome = QueryOutcome([], [], [], data_as_of, 0)
                else:
                    definitions = {a: facts[a].definition for a in touched}
                    runner = self.live
                    synced = {a: facts[a] for a in touched if a not in live_map}
                    mixed_sql: dict[str, str] | None = None
                    if mixed:
                        asked = subject or self.access.current_subject()
                        mixed_sql, process_as_of = self._process_sql(model, process_aliases, asked)
                        if process_as_of is not None:
                            data_as_of = _earliest(data_as_of, process_as_of)

                    def run_live() -> QueryOutcome:
                        if mixed_sql is not None:
                            return runner.run_temp(
                                as_datasets(model), request, live_map, synced, definitions,
                                touched, row_values, classifications, data_as_of, report,
                                process_sql=mixed_sql,
                            )  # fmt: skip
                        if path == "pushdown":
                            return runner.run_pushdown(
                                model, request, live_map, definitions, touched, row_values,
                                classifications, data_as_of, report,
                            )  # fmt: skip
                        return runner.run_temp(
                            model, request, live_map, synced, definitions, touched, row_values,
                            classifications, data_as_of, report,
                        )  # fmt: skip

                    try:
                        # Source access (governed readers, TEMP session) must start from a clean
                        # context: the request holds the platform transaction and its latch.
                        outcome = run_in_clean_thread(run_live)
                    except QaError:
                        raise
                    except Exception as error:  # noqa: BLE001
                        logger.exception("live query failed: %s", type(error).__name__)
                        raise QaError(
                            "live_failed", "实时取数失败，请稍后再试或联系管理员查看服务日志"
                        ) from error
                data_as_of = _earliest(data_as_of, self._clock())
        except QaError as error:
            self._ledger(
                business_id, version_id, preview, caller, selection, 0, 0, data_as_of,
                row_rules_applied, error.code, session, path, report.fetched_rows, report.source_ms,
                process_refs,
            )  # fmt: skip
            raise
        self._ledger(
            business_id, version_id, preview, caller, selection, len(outcome.rows), outcome.duration_ms,
            data_as_of, row_rules_applied, None, session, path, report.fetched_rows, report.source_ms,
            process_refs,
        )  # fmt: skip
        result = {
            "columns": self._columns(model, facts, selection),
            "rows": [list(r) for r in outcome.rows],
            "masked_columns": outcome.masked_columns,
            "row_count": len(outcome.rows),
            "row_rules_applied": row_rules_applied,
            "caption": {
                "data_as_of": data_as_of,
                "data_as_of_text": caption_time(data_as_of, "Asia/Shanghai"),
                "preview": preview,
                "model_version_id": None if version_id is None else str(version_id),
                "live": path in ("pushdown", "temp"),
                "execution_path": path,
            },
        }
        if cache_id is not None:
            self.cache.put(cache_id, copy.deepcopy(result), model.cache_seconds)
        return result

    def explore(
        self,
        business_id: UUID,
        request: ExploreInput,
        *,
        draft: bool,
        subject: Subject | None = None,
    ) -> dict[str, Any]:
        """A structured explore query inside one 问数 model. Published versions need the same
        use permission, tenant and row rules as `query`; the draft needs model edit permission."""
        version_id: UUID | None = None
        if draft:
            business = self.modeling.perform(
                "update", business_id, lambda _a, _t: self.modeling.service.get(business_id)
            )
            model = self._model_of(business)
            principal, everything = self.access.tenant_principal(
                subject or self.access.current_subject()
            )
            key = uuid.uuid5(PREVIEW_NAMESPACE, str(business_id))
        else:
            published = self.publications.active(business_id)
            if published is None:
                raise QaError("not_published", "问数模型还没有发布")
            version_id = published["version_id"]
            principal, everything = self._caller(business_id, version_id, subject)
            version = self.modeling.service.version(business_id, version_id)
            if version.blueprint.data_qa is None:
                raise QaError("not_a_data_qa_model", "这不是问数模型的版本")
            model = version.blueprint.data_qa
            key = version_id
        caller = principal.subject.id
        now = self._clock()
        matching = [] if everything else [r for r in model.row_rules if _matches(principal, r, now)]
        no_rows = bool(model.row_rules) and not matching and not everything
        row_rules_applied = bool(matching) or no_rows
        live_map = self.live_datasets(model) if self.live_datasets is not None else {}
        data_as_of = self.facts.data_as_of(
            [d.dataset_id for d in model.datasets],
            [d.dataset_id for d in model.datasets if d.alias in live_map],
        )
        row_values = row_rule_scopes(model, matching)
        path: LivePath = "stored"
        report = LiveReport()
        plan: Plan | None = None
        fields: dict[str, list[str]] = {"metrics": [], "group_by": [], "filters": []}
        cache_id: str | None = None
        try:
            if self.viewsets is None:
                raise QaError("dataqa_unavailable", "分析库未配置，不能查询问数模型")
            schema, kinds = self.viewsets.ensure(key, model, record=not draft)
            facts = self.viewsets.facts(model)
            facts.update({p.alias: process_facts(p) for p in model.processes})
            planned = as_datasets(model) if model.processes else model
            plan = Plan(planned, {a: f.definition for a, f in facts.items()}, request)
            fields = plan.ledger_fields()
            touched = plan.touched()
            path = choose_path(touched, live_map)
            process_aliases = touched & {p.alias for p in model.processes}
            if process_aliases:
                if touched & set(live_map):
                    raise QaError(
                        "process_live_unsupported", "暂不支持实时数据集与流程数据同时使用"
                    )
                path = "process"
            report = LiveReport(path=path)
            if (
                not draft
                and version_id is not None
                and model.cache_seconds > 0
                and request.kind != "detail"
            ):
                cache_id = cache_key(
                    version_id,
                    {"explore": request.model_dump(mode="json")},
                    self.modeling.service.repository.business_tenant(business_id),
                    row_values,
                    no_rows,
                )
                hit = self.cache.get(cache_id)
                if hit is not None:
                    self._ledger_explore(
                        business_id,
                        version_id,
                        draft,
                        caller,
                        request,
                        fields,
                        hit["row_count"],
                        0,
                        hit["caption"]["data_as_of"],
                        row_rules_applied,
                        None,
                        "cache",
                        {},
                        0,
                    )
                    return copy.deepcopy({**hit, "caption": {**hit["caption"], "cached": True}})
            if path == "process":
                asked = subject or self.access.current_subject()
                process_sql, process_as_of = self._process_sql(model, process_aliases, asked)
                executable, process_kinds, sources = self._process_plan(
                    model, schema, facts, touched, process_sql
                )
                executor = QaExecutor(self.reader_dsn, schema, sources=sources)
                outcome = plan.run(
                    executor, executable, process_kinds, row_values, no_rows, null_groups=True
                )
                if process_as_of is not None:
                    data_as_of = _earliest(data_as_of, process_as_of)
            elif path == "stored":
                sub = restricted_model(model, set(kinds)) if live_map else model
                executor = QaExecutorFor(self.reader_dsn, schema)
                outcome = plan.run(executor, sub, kinds, row_values, no_rows)
            else:
                if self.live is None:
                    raise QaError("dataqa_unavailable", "实时取数未配置，不能查询实时数据集")
                runner = self.live
                definitions = {a: facts[a].definition for a in touched}
                shim = QueryRequest((), (), plan.filters())
                needs = complete_needs(model, plan.needs(), row_values, definitions)
                active = plan

                def job(executor: Any, sub: DataQaModel, live_kinds: Any) -> QueryOutcome:
                    return active.run(executor, sub, live_kinds, row_values, no_rows)

                def run_live() -> QueryOutcome:
                    if path == "pushdown":
                        return runner.run_pushdown(
                            model,
                            shim,
                            live_map,
                            definitions,
                            touched,
                            row_values,
                            None,
                            data_as_of,
                            report,
                            structured=job,
                            needs=needs,
                        )
                    synced = {a: facts[a] for a in touched if a not in live_map}
                    return runner.run_temp(
                        model,
                        shim,
                        live_map,
                        synced,
                        definitions,
                        touched,
                        row_values,
                        None,
                        data_as_of,
                        report,
                        structured=job,
                        needs=needs,
                    )

                try:
                    outcome = run_in_clean_thread(run_live)
                except QaError:
                    raise
                except Exception as error:  # noqa: BLE001
                    logger.exception("live explore failed: %s", type(error).__name__)
                    raise QaError(
                        "live_failed", "实时取数失败，请稍后再试或联系管理员查看服务日志"
                    ) from error
                data_as_of = _earliest(data_as_of, self._clock())
            shaped = plan.shape(outcome)
        except QaError as error:
            self._ledger_explore(
                business_id,
                version_id,
                draft,
                caller,
                request,
                fields,
                0,
                0,
                data_as_of,
                row_rules_applied,
                error.code,
                path,
                report.fetched_rows,
                report.source_ms,
            )
            raise
        self._ledger_explore(
            business_id,
            version_id,
            draft,
            caller,
            request,
            fields,
            shaped["row_count"],
            outcome.duration_ms,
            data_as_of,
            row_rules_applied,
            None,
            path,
            report.fetched_rows,
            report.source_ms,
            shaped.get("detail_rows"),
        )
        result = {
            "kind": request.kind,
            **shaped,
            "masked_columns": [],
            "row_rules_applied": row_rules_applied,
            "caption": {
                "data_as_of": data_as_of,
                "data_as_of_text": caption_time(data_as_of, "Asia/Shanghai"),
                "preview": draft,
                "model_version_id": None if version_id is None else str(version_id),
                "live": path in ("pushdown", "temp"),
                "execution_path": path,
            },
        }
        if cache_id is not None:
            self.cache.put(cache_id, copy.deepcopy(result), model.cache_seconds)
        return result

    def request_explore_assist(
        self, business_id: UUID, question: str, *, draft: bool, subject: Subject | None = None
    ) -> dict[str, Any]:
        """Queue the translation of a sentence into a structured explore selection."""
        if self.runs is None:
            raise QaError("dataqa_unavailable", "问数后台任务未配置")
        if draft:
            self.modeling.perform("update", business_id, lambda _a, _t: None)
            actor = (subject or self.access.current_subject()).id
            version_id = None
        else:
            published = self.publications.active(business_id)
            if published is None:
                raise QaError("not_published", "问数模型还没有发布")
            version_id = published["version_id"]
            principal, _ = self._caller(business_id, version_id, subject)
            actor = principal.subject.id
        return self.runs.enqueue_explore(business_id, version_id, question.strip(), actor)

    def latest_explore_assist(self, business_id: UUID) -> dict[str, Any] | None:
        if self.runs is None:
            return None
        subject = self.access.current_subject()
        tenant = self.modeling.service.repository.business_tenant(business_id)
        principal, everything = self.access.tenant_principal(subject)
        if tenant is None or (not everything and tenant not in principal.tenant_ids):
            raise AccessDeniedError()
        return self.runs.latest_explore(business_id, principal.subject.id)

    def explore_metric(self, business_id: UUID, request: ExploreInput) -> dict[str, Any]:
        """The aggregate as a draft metric (editors only); the page merges it and saves the draft."""
        business = self.modeling.perform(
            "update", business_id, lambda _a, _t: self.modeling.service.get(business_id)
        )
        model = self._model_of(business)
        if self.viewsets is None:
            raise QaError("dataqa_unavailable", "分析库未配置")
        facts = self.viewsets.facts(model)
        plan = Plan(model, {a: f.definition for a, f in facts.items()}, request)
        return plan.metric_suggestion()

    def _ledger_explore(
        self, business_id: UUID, version_id: UUID | None, draft: bool, caller: UUID,
        request: ExploreInput, fields: dict[str, Any], rows: int, duration: int,
        data_as_of: datetime | None, rules: bool, error: str | None, path: str,
        fetched: dict[str, int], source_ms: int | None, detail_rows: int | None = None,
    ) -> None:  # fmt: skip
        self.ledger.record(
            business_id=business_id, version_id=version_id, preview=draft, caller=caller,
            metrics=fields["metrics"], group_by=fields["group_by"], filter_fields=fields["filters"],
            row_count=rows, duration_ms=duration, data_as_of=data_as_of, row_rules_applied=rules,
            error_code=error, execution_path=path, fetched_rows=fetched, source_ms=source_ms,
            explore_kind=request.kind, detail_rows=detail_rows,
        )  # fmt: skip

    def _process_sql(
        self, model: DataQaModel, aliases: set[str], subject: Subject
    ) -> tuple[dict[str, str], datetime | None]:
        """Caller-scoped SQL per touched process alias (the audited process analytics scope),
        and the projection's data-as-of time."""
        if self.process is None:
            raise QaError("dataqa_unavailable", "流程数据分析未配置，不能查询流程数据")
        found: dict[str, str] = {}
        for source in model.processes:
            if source.alias not in aliases:
                continue
            try:
                scope = self.process._scopes.resolve(subject, source.business_id)
            except AccessDeniedError:
                raise QaError("process_forbidden", "你没有查看该业务流程数据的权限") from None
            try:
                catalog = self.process.load_catalog(source.business_id)
            except Exception as error:  # noqa: BLE001
                raise QaError("process_not_ready", "流程数据还没有准备好，请稍后再试") from error
            handled, applicant = self.process._handled(scope)
            columns = [
                {
                    "field_id": f.field_id,
                    "column": f.column,
                    "field_type": PROCESS_PIN_TYPES.get(f.field_type, f.field_type) or "",
                }
                for f in catalog.fields
            ]
            found[source.alias] = scoped_process_sql(
                source, scope, catalog, handled, applicant, columns
            )
        as_of, _error = self.process.data_as_of()
        return found, as_of

    def _run_process(
        self,
        model: DataQaModel,
        schema: str,
        facts: dict[str, Any],
        touched: set[str],
        process_sql: dict[str, str],
        request: QueryRequest,
        row_values: Any,
        classifications: dict[str, str],
        data_as_of: datetime | None,
    ) -> QueryOutcome:
        """A query touching process data: every touched flat view is a platform-built SELECT
        (scoped process subqueries + stored datasets), injected as `sources`."""
        executable, kinds, sources = self._process_plan(model, schema, facts, touched, process_sql)
        engine = build_engine(
            manifest_documents(
                schema, executable, self._process_facts(schema, facts, process_sql), kinds
            ),
            [m.name for m in executable.metrics] + sorted(touched),
        )
        return QaExecutor(self.reader_dsn, schema, sources=sources).query(
            engine, executable, kinds, request, row_values=row_values,
            classifications=classifications, data_as_of=data_as_of,
            # Out-of-scope process rows are excluded by the scoped subquery and dataset row rules
            # are pushed into every flat view carrying the column, so a NULL group here is a
            # hidden field, an empty form value or an unmatched key, not an out-of-scope leak.
            null_groups=True,
        )  # fmt: skip

    @staticmethod
    def _process_facts(
        schema: str, facts: dict[str, Any], process_sql: dict[str, str]
    ) -> dict[str, Any]:
        """Stored datasets are read through the model's own `qa_` views (reader rights), never
        their `ext_` tables."""
        return {
            alias: (
                DatasetFacts(
                    alias,
                    item.definition,
                    TableInfo(schema, dataset_view(alias), item.table.revision, item.table.columns),
                )
                if item.table.table and alias not in process_sql
                else item
            )
            for alias, item in facts.items()
        }

    def _process_plan(
        self,
        model: DataQaModel,
        schema: str,
        facts: dict[str, Any],
        touched: set[str],
        process_sql: dict[str, str],
    ) -> tuple[DataQaModel, dict[str, dict[str, str]], dict[str, Any]]:
        """(executable model, kinds, flat-view sources) for a query or explore over process data."""
        executable = restricted_model(as_datasets(model), touched)
        readable = self._process_facts(schema, facts, process_sql)
        kinds = {a: kinds_for(a, executable, readable) for a in touched}
        sources = {
            flat_view(a): flatten_analytics_select(a, model, readable, process_sql) for a in touched
        }
        return executable, kinds, sources

    def _engine(self, key: UUID, schema: str, model: DataQaModel, facts: Any, kinds: Any) -> Any:
        signature = self.viewsets.signature(facts) if self.viewsets else ""
        cached = self._engines.get((str(key), signature))
        if cached is None:
            if len(self._engines) > 32:
                self._engines.clear()
            cached = build_engine(
                manifest_documents(schema, model, facts, kinds),
                [m.name for m in model.metrics] + [d.alias for d in model.datasets],
            )
            self._engines[(str(key), signature)] = cached
        return cached

    @staticmethod
    def _columns(model: DataQaModel, facts: Any, selection: QueryInput) -> Any:
        """`{key, label, kind, unit}` per result column, in result order (Chinese labels)."""
        grains = {"day": "日", "week": "周", "month": "月", "quarter": "季", "year": "年"}

        def field_of(reference: str) -> Any:
            alias, _, name = reference.partition("__")[0].partition(".")
            item = facts.get(alias)
            return (
                next((f for f in item.definition.fields if f.source_name == name), None)
                if item
                else None
            )

        columns: Any = []
        for reference in selection.group_by:
            field = field_of(reference)
            grain = reference.partition("__")[2]
            label = field.label if field else reference.partition("__")[0]
            columns.append(
                {
                    "key": canonical(reference),
                    "label": label + ("（按" + grains[grain] + "）" if grain in grains else ""),
                    "kind": "dimension",
                    "unit": None,
                }
            )
        by_name = {m.name: m for m in model.metrics}
        for name in selection.metrics:
            metric = by_name.get(name)
            field = field_of(metric.field) if metric is not None and metric.field else None
            columns.append(
                {
                    "key": name,
                    "label": metric.label if metric is not None else name,
                    "kind": "metric",
                    "unit": (field.unit if field is not None else None) or None,
                }
            )
        return columns

    @staticmethod
    def _classifications(model: DataQaModel, facts: Any, selection: QueryInput) -> dict[str, str]:
        order = ["Public", "Internal", "Sensitive", "Restricted"]
        found: dict[str, str] = {}

        def level(reference: str) -> str:
            alias, _, name = reference.partition("__")[0].partition(".")
            item = facts.get(alias)
            field = (
                next((f for f in item.definition.fields if f.source_name == name), None)
                if item
                else None
            )
            return field.classification if field else "Public"

        for reference in selection.group_by:
            found[canonical(reference)] = level(reference)
        by_name = {m.name: m for m in model.metrics}
        for name in selection.metrics:
            metric = by_name.get(name)
            if metric is None:
                continue
            fields: list[str] = [metric.field] if metric.field else []
            if metric.kind == "ratio":
                for part in (metric.numerator, metric.denominator):
                    inner = by_name.get(part) if part else None
                    if inner is not None and inner.field:
                        fields.append(inner.field)
            found[name] = max((level(f) for f in fields), key=order.index, default="Public")
        return found

    def _ledger(
        self, business_id: UUID, version_id: UUID | None, preview: bool, caller: UUID,
        selection: QueryInput, rows: int, duration: int, data_as_of: datetime | None,
        rules: bool, error: str | None, session: UUID | None = None,
        path: str | None = None, fetched: dict[str, int] | None = None, source_ms: int | None = None,
        processes: Any = None,
    ) -> None:  # fmt: skip
        self.ledger.record(
            business_id=business_id, version_id=version_id, preview=preview, caller=caller,
            metrics=list(selection.metrics), group_by=[column_of(g) for g in selection.group_by],
            filter_fields=[column_of(f.field) for f in selection.filters], row_count=rows,
            duration_ms=duration, data_as_of=data_as_of, row_rules_applied=rules, error_code=error,
            conversation_id=session, execution_path=path, fetched_rows=fetched, source_ms=source_ms,
            process_sources=processes,
        )  # fmt: skip


QaExecutorFor = QaExecutor
# business form field types as a 问数 model pins them (`file` fields are never offered)
PROCESS_PIN_TYPES: dict[str, str | None] = {"choice": "enum", "file": None}


def as_datasets(model: DataQaModel) -> DataQaModel:
    """For execution only: process sources join the dataset list (their facts are virtual), so
    the engine's per-alias machinery (manifest, scopes, kinds) covers them unchanged."""
    data = model.model_dump(mode="json")
    data["datasets"] = [
        *data["datasets"],
        *(
            {"alias": p["alias"], "dataset_id": p["business_id"], "revision": 1}
            for p in data.get("processes", [])
        ),
    ]
    data["processes"] = []
    return DataQaModel.model_validate(data)


def _earliest(left: datetime | None, right: datetime) -> datetime:
    return right if left is None else min(left, right)
