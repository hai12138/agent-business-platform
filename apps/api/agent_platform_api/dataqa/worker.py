# ruff: noqa: E501
"""问数 AI drafts and accuracy-test runs, executed outside any request (worker only)."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any
from uuid import UUID

from agent_platform_api.analytics.isolation import run_outside_transaction
from agent_platform_api.authorization.domain import Subject, SubjectKind

from .domain import DataQaModel, row_rule_scopes
from .drafting import draft_description, validate_proposal
from .engine import (
    QaError,
    QaExecutor,
    QueryFilter,
    QueryRequest,
    build_engine,
    canonical,
    manifest_documents,
)
from .evaluation import TOOL_NAME as TOOL_NAME
from .evaluation import (
    Choice,
    evaluate_examples,
    filter_fields_of,
    parse_instant,
    permission_cases,
    tool_schema,
    validate_choice,
)
from .explore import assist_tool, validate_assist
from .facts import PostgresDataQaFacts
from .live import (
    LiveDataset,
    LiveReport,
    LiveRunner,
    choose_path,
    restricted_model,
    touched_aliases,
)
from .live_wiring import live_kwargs
from .model_port import DataQaModelPort
from .process_exec import process_definition, process_facts
from .process_run import as_datasets, process_sql_for, run_process_query
from .runs import QaRuns
from .viewsets import ViewSets

logger = logging.getLogger(__name__)
GRAINS = ("day", "week", "month", "quarter", "year")


class DataQaWorker:
    def __init__(
        self,
        runs: QaRuns,
        service: Any,
        facts: PostgresDataQaFacts,
        dataset_names: Callable[[UUID], str],
        viewsets: ViewSets | None,
        reader_dsn: str,
        port: Callable[[], DataQaModelPort | None],
        heartbeat_seconds: float = 10.0,
        live: LiveRunner | None = None,
        live_datasets: Callable[[DataQaModel], dict[str, LiveDataset]] | None = None,
        process: Any = None,
    ) -> None:
        self._live, self._live_datasets, self._process = live, live_datasets, process
        self._runs, self._service, self._facts = runs, service, facts
        self._names, self._viewsets, self._reader = dataset_names, viewsets, reader_dsn
        self._port, self._beat = port, heartbeat_seconds

    def run_once(self, limit: int = 1) -> int:
        self._runs.recover()
        handled = 0
        for _ in range(max(1, limit)):
            draft = self._runs.claim_draft()
            if draft is not None:
                self._run_draft(draft)
                handled += 1
                continue
            assist = self._runs.claim_explore()
            if assist is not None:
                self._guarded(
                    lambda assist=assist: self._assist(assist),  # type: ignore[misc]
                    lambda assist=assist: self._runs.beat_explore(assist["id"]),  # type: ignore[misc]
                )
                handled += 1
                continue
            run = self._runs.claim_evaluation()
            if run is None:
                break
            self._run_evaluation(run)
            handled += 1
        return handled

    def _run_draft(self, draft: dict[str, Any]) -> None:
        self._guarded(lambda: self._draft(draft), lambda: self._runs.beat_draft(draft["id"]))

    def _run_evaluation(self, run: dict[str, Any]) -> None:
        self._guarded(lambda: self._evaluate(run), lambda: self._runs.beat_evaluation(run["id"]))

    def _guarded(self, task: Callable[[], None], beat: Callable[[], None]) -> None:
        stop = threading.Event()

        def pulse() -> None:
            while not stop.wait(self._beat):
                try:
                    beat()
                except Exception:  # noqa: BLE001 - retried on the next beat
                    continue

        threading.Thread(target=pulse, daemon=True).start()
        try:
            task()
        finally:
            stop.set()

    # -- AI draft -----------------------------------------------------------------------------
    def _draft(self, request: dict[str, Any]) -> None:
        request_id, business_id = request["id"], request["business_id"]
        port = self._port()
        if port is None:
            self._runs.finish_draft(request_id, "failed", code="dataqa_model_unavailable")
            return
        try:
            model = self._service.get(business_id).blueprint.data_qa
            states = {
                d.alias: self._facts.dataset(d.dataset_id, d.revision) for d in model.datasets
            }
            definitions = {a: (s.definition if s else None) for a, s in states.items()}
            definitions.update({p.alias: process_definition(p) for p in model.processes})
            syncs = {a: (s.sync if s else None) for a, s in states.items()}
            names = {d.alias: self._names(d.dataset_id) for d in model.datasets}
            spans = self._viewsets.time_spans(model) if self._viewsets is not None else {}
            description = draft_description(model, definitions, names, spans)
            registry, revision = port.registry()
            proposal = run_outside_transaction(
                lambda: port.draft(description, request["requested_by"], business_id)
            )
        except Exception as error:  # noqa: BLE001 - stable code stored
            code = str(getattr(error, "code", None) or error.args[0:1] or type(error).__name__)
            self._runs.finish_draft(request_id, "failed", code=code[:120])
            return
        checked = validate_proposal(proposal, model, definitions, syncs, spans)
        valid = sum(len(v) for v in checked["items"].values())
        if not valid:
            self._runs.finish_draft(
                request_id,
                "failed",
                raw=proposal,
                errors=checked["invalid"],
                code="proposal_invalid",
            )
            return
        result = {
            **checked,
            "model": {"registry_id": str(registry) if registry else None, "revision": revision},
        }
        self._runs.finish_draft(request_id, "completed", result=result, raw=proposal)

    # -- AI-assisted explore (translation only; the selection is never executed here) -----------
    def _assist(self, request: dict[str, Any]) -> None:
        request_id, business_id = request["id"], request["business_id"]
        port = self._port()
        if port is None or not hasattr(port, "explore"):
            self._runs.finish_explore(request_id, "failed", code="dataqa_model_unavailable")
            return
        try:
            if request["draft"]:
                model = self._service.get(business_id).blueprint.data_qa
            else:
                model = self._service.version(business_id, request["version_id"]).blueprint.data_qa
            states = {
                d.alias: self._facts.dataset(d.dataset_id, d.revision) for d in model.datasets
            }
            definitions = {a: (s.definition if s else None) for a, s in states.items()}
            definitions.update({p.alias: process_definition(p) for p in model.processes})
            names = {d.alias: self._names(d.dataset_id) for d in model.datasets}
            description = draft_description(model, definitions, names)
            tool = assist_tool(model, definitions)
            question = request["question"]
            actor = request["requested_by"]
            choice = run_outside_transaction(
                lambda: port.explore(question, tool, description, actor, business_id)
            )
        except Exception as error:  # noqa: BLE001 - stable code stored
            code = str(getattr(error, "code", None) or error.args[0:1] or type(error).__name__)
            self._runs.finish_explore(request_id, "failed", code=code[:120])
            return
        if choice.selection is None:
            self._runs.finish_explore(
                request_id, "failed", raw={"text": choice.text},
                errors=[choice.text or "这句话无法转成探索选择"], code="not_translatable",
            )  # fmt: skip
            return
        known = {a: d for a, d in definitions.items() if d is not None}
        selection, reasons = validate_assist(model, known, choice.selection)
        if selection is None:
            self._runs.finish_explore(
                request_id, "failed", raw=choice.selection, errors=reasons, code="proposal_invalid"
            )
            return
        self._runs.finish_explore(
            request_id,
            "completed",
            result={"selection": selection, "text": choice.text},
            raw=choice.selection,
        )

    # -- accuracy test -----------------------------------------------------------------------
    def _evaluate(self, run: dict[str, Any]) -> None:
        run_id = run["id"]
        port = self._port()
        if port is None or self._viewsets is None:
            self._runs.fail_evaluation(run_id, "dataqa_model_unavailable")
            return
        try:
            version = self._service.version(run["business_id"], run["version_id"])
            model: DataQaModel = version.blueprint.data_qa
            schema, kinds = self._viewsets.ensure(run["version_id"], model)
            stored_facts = self._viewsets.facts(model)
            facts = {**stored_facts, **{p.alias: process_facts(p) for p in model.processes}}
            process_aliases_all = {p.alias for p in model.processes}
            asked = Subject(run["requested_by"], SubjectKind.HUMAN)
            live_map = self._live_datasets(model) if self._live_datasets else {}
            # the stored engine covers stored datasets only: process aliases and live datasets
            # have no static views, so their metrics, relations and aliases are not in it
            stored_model = (
                restricted_model(model, set(kinds)) if (model.processes or live_map) else model
            )
            engines: list[Any] = []

            def stored_engine() -> Any:
                """Built on first use, so a model whose metrics are all on process data never
                builds one."""
                if not engines:
                    engines.append(
                        build_engine(
                            manifest_documents(schema, stored_model, stored_facts, kinds),
                            [m.name for m in stored_model.metrics],
                        )
                    )
                return engines[0]

            executor = QaExecutor(self._reader, schema)
            references = _dimension_references(model, facts)
            fields = filter_fields_of(references)
            tool = tool_schema(model, references, fields)
            metric_names = [m.name for m in model.metrics]
            glossary = {
                "metrics": {m.name: m.label for m in model.metrics},
                "dimensions": {ref: _label(ref, facts) for ref in references},
                "synonyms": {s.term: s.target for s in model.synonyms},
            }

            def run_request(
                request: QueryRequest,
                row_values: dict[str, dict[str, list[Any]]] | None = None,
                no_rows: bool = False,
            ) -> tuple[list[str], list[Any]]:
                """The published query path: stored views, source pushdown or temp tables."""
                touched = touched_aliases(model, request)
                path = choose_path(touched, live_map)
                process_aliases = touched & process_aliases_all
                if process_aliases:
                    if no_rows:
                        return [], []
                    process_sql, _as_of = process_sql_for(
                        self._process, model, process_aliases, asked
                    )
                    if touched & set(live_map):
                        if self._live is None:
                            raise QaError("dataqa_unavailable", "实时取数未配置")
                        outcome = self._live.run_temp(
                            as_datasets(model), request, live_map,
                            {a: facts[a] for a in touched if a not in live_map},
                            {a: facts[a].definition for a in touched}, touched,
                            row_values or {}, None, None, LiveReport(path="temp"),
                            process_sql=process_sql,
                        )  # fmt: skip
                    else:
                        outcome = run_process_query(
                            self._reader, model, schema, facts, touched, process_sql, request,
                            row_values or {}, None, None,
                        )  # fmt: skip
                elif path == "stored":
                    outcome = executor.query(
                        stored_engine(), stored_model, kinds, request,
                        row_values=row_values, no_rows=no_rows,
                    )  # fmt: skip
                elif self._live is None:
                    raise QaError("dataqa_unavailable", "实时取数未配置")
                elif no_rows:
                    return [], []
                else:
                    definitions = {a: facts[a].definition for a in touched}
                    report = LiveReport(path=path)
                    if path == "pushdown":
                        outcome = self._live.run_pushdown(
                            model, request, live_map, definitions, touched, row_values or {},
                            None, None, report,
                        )  # fmt: skip
                    else:
                        outcome = self._live.run_temp(
                            model, request, live_map,
                            {a: facts[a] for a in touched if a not in live_map},
                            definitions, touched, row_values or {}, None, None, report,
                        )  # fmt: skip
                return outcome.columns, outcome.rows

            def execute(selection: Any) -> tuple[list[str], list[Any]]:
                return run_request(_request(selection))

            def choose(question: str) -> Choice:
                return run_outside_transaction(
                    lambda: port.choose(
                        question, tool, glossary, run["requested_by"], run["business_id"], run_id
                    )
                )

            labels = {**glossary["metrics"], **glossary["dimensions"]}
            cases = evaluate_examples(
                model,
                choose,
                execute,
                volatile=bool(live_map),
                validate=lambda chosen: validate_choice(chosen, metric_names, references, fields),
                labels=labels,
            )

            def as_rule(rule: Any, matching: bool) -> tuple[list[str], list[Any]]:
                metric = next(
                    (
                        m
                        for m in model.metrics
                        if rule.field.split(".")[0] in _reach(model, m.dataset)
                    ),
                    None,
                )
                if metric is None:
                    return [], []
                request = QueryRequest((metric.name,), (rule.field,))
                return run_request(
                    request,
                    row_rule_scopes(model, [rule]) if matching else None,
                    no_rows=not matching,
                )

            def value_column(rule: Any) -> int | None:
                return 0 if rule.field else None

            permission_ok, detail = permission_cases(model, as_rule, value_column)
            positives = [c for c in cases if not c.negative]
            accuracy = sum(c.selection_ok for c in cases) / len(cases) if cases else 0.0
            numeric = all(c.numeric_ok is not False for c in positives)
            registry, revision = port.registry()
            self._runs.finish_evaluation(
                run_id, accuracy=accuracy, numeric_ok=numeric, permission_ok=permission_ok,
                permission_detail=detail,
                model={"registry_id": str(registry) if registry else None, "revision": revision},
                cases=[
                    {"question": c.question, "negative": c.negative, "selection_ok": c.selection_ok,
                     "numeric_ok": c.numeric_ok, "detail": c.detail, "chosen": c.chosen}
                    for c in cases
                ],
            )  # fmt: skip
        except Exception as error:  # noqa: BLE001
            logger.exception("dataqa evaluation failed")
            code = str(getattr(error, "code", None) or error.args[0:1] or type(error).__name__)
            self._runs.fail_evaluation(run_id, code[:120])


def _reach(model: DataQaModel, alias: str) -> list[str]:
    found = [alias]
    for i in range(len(found)):
        for r in model.relations:
            if r.from_alias == found[i] and r.to_alias not in found:
                found.append(r.to_alias)
    return found


def _dimension_references(model: DataQaModel, facts: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for metric in model.metrics:
        for alias in _reach(model, metric.dataset):
            item = facts.get(alias)
            for f in item.definition.fields if item else ():
                if f.type in ("date", "datetime"):
                    options = [f"{alias}.{f.source_name}__{g}" for g in GRAINS]
                elif f.role == "dimension":
                    options = [f"{alias}.{f.source_name}"]
                else:
                    options = []
                seen.extend(o for o in options if o not in seen)
    return seen


def _label(reference: str, facts: dict[str, Any]) -> str:
    alias, _, name = reference.partition("__")[0].partition(".")
    item = facts.get(alias)
    field = (
        next((f for f in item.definition.fields if f.source_name == name), None) if item else None
    )
    return field.label if field else reference


def _request(selection: Any) -> QueryRequest:
    return QueryRequest(
        tuple(selection.get("metrics") or ()),
        tuple(selection.get("group_by") or ()),
        tuple(QueryFilter(f["field"], f["op"], f["value"]) for f in selection.get("filters") or ()),
        parse_instant(selection.get("start")),
        parse_instant(selection.get("end"), True),
        1000,
    )


_ = canonical


def build_dataqa_worker(app: Any) -> DataQaWorker | None:
    """The 问数 draft / accuracy worker for an application with the 问数 services composed."""
    state = getattr(app, "state", None)
    service: Any = getattr(state, "modeling_service", None)
    facts: Any = getattr(state, "dataqa_facts", None)
    runs: Any = getattr(state, "dataqa_runs", None)
    datasets: Any = getattr(state, "dataqa_dataset_repository", None) or getattr(
        state, "dataset_repository", None
    )
    if service is None or facts is None or runs is None or datasets is None:
        return None

    extra = live_kwargs(state)

    def name_of(dataset_id: UUID) -> str:
        try:
            return str(datasets.get(dataset_id).name)
        except Exception:  # noqa: BLE001 - the alias is shown instead
            return str(dataset_id)[:8]

    return DataQaWorker(
        runs, service, facts, name_of, getattr(state, "dataqa_viewsets", None),
        str(getattr(state, "dataqa_reader_dsn", "")),
        lambda: getattr(state, "dataqa_model_port", None),
        live=extra.get("live"),
        live_datasets=extra.get("live_datasets"),
        process=extra.get("process"),
    )  # fmt: skip
