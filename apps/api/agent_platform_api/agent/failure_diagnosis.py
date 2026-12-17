"""Exact-source TEST routing failure diagnoses; one model call per request, never applied."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import JsonValue

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .domain import AssembledCapability
from .entry import AgentEntryService
from .errors import AgentError
from .failure_diagnosis_domain import (
    MAX_PASSED_CASES,
    AgentFailureDiagnosis,
    AgentFailureDiagnosisReadback,
    AgentFailureDiagnosisRepository,
    AgentFailureDiagnosisRequest,
    AgentFailureDiagnosisResult,
    AgentFailureDiagnosisResultBody,
    CaseClassification,
    FailureDiagnosisGenerator,
    FailureDiagnosisModel,
    FailureDiagnosisModels,
    is_flow_code,
)
from .instruction_repair_domain import REPAIRABLE
from .knowledge import AgentKnowledge
from .publication import BusinessPublicationService
from .routing_evaluation import AgentRoutingEvaluations
from .routing_evaluation_domain import evaluation_state

ENVIRONMENT_REASON = "环境问题（准备待办或识别过程未能正常完成），修复方式是重新准备并重跑。"
FLOW_REASON = "平台预判：运行前未能准备出可执行该动作的待办，属于流程逻辑问题。"


def _state(
    result: AgentFailureDiagnosisResult | None,
) -> Literal["pending", "completed", "failed"]:
    if result is None:
        return "pending"
    return "failed" if result.error_code else "completed"


def classify_failures(
    analysed: tuple[Any, ...],
    preparation: dict[int, str],
) -> tuple[tuple[int, ...], tuple[int, ...], tuple[int, ...]]:
    """Pre-classification: (to_classify by the model, platform flow, environment)."""
    to_classify: list[int] = []
    flow: list[int] = []
    environment: list[int] = []
    for item in analysed:
        index = item.case_index
        if item.category == "passed":
            continue
        if item.category in REPAIRABLE or item.category == "data_qa_mismatch":
            to_classify.append(index)
        elif item.category == "capability_unavailable" and is_flow_code(preparation.get(index, "")):
            flow.append(index)
        else:
            environment.append(index)
    return tuple(to_classify), tuple(flow), tuple(environment)


MAX_REPLY_CHARACTERS = 400


class AgentFailureDiagnoses:
    def __init__(
        self,
        repository: AgentFailureDiagnosisRepository,
        evaluations: AgentRoutingEvaluations,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        models: FailureDiagnosisModels | None,
        generator: FailureDiagnosisGenerator | None,
        *,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.repository, self.evaluations, self.entry = repository, evaluations, entry
        self.publications, self.models, self.generator = publications, models, generator
        self.knowledge = knowledge
        # how the routing model sees 问数 models (name + tool description, no data); set at wiring
        self.data_qa_describe: Callable[[tuple[UUID, ...]], list[dict[str, str]]] | None = None

    def request(
        self,
        run_id: UUID,
        request: AgentFailureDiagnosisRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentFailureDiagnosis:
        request = AgentFailureDiagnosisRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            run = self.evaluations.repository.run(run_id)
            if run.actor_id != subject.id:
                raise AccessDeniedError()
            admitted = self.entry.require_test_entry(
                run.configuration_id, run.channel, subject=subject, trace_id=trace_id
            )
            version = admitted.version
            if (
                version.id != run.agent_version_id
                or version.integrity_hash != run.agent_hash
                or version.capabilities != run.capabilities
                or tuple(item.publication_id for item in version.capabilities)
                != version.configuration.publication_ids
            ):
                raise AgentError("failure_diagnosis_source_mismatch")
            if version.configuration.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(
                    version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            results = self.evaluations.repository.results(run.id)
            if evaluation_state(run, results) != "completed":
                raise AgentError("failure_diagnosis_run_incomplete")
            if any(item.case_index >= len(run.cases) for item in request.preparation):
                raise AgentError("failure_diagnosis_preparation_invalid")
            preparation = {item.case_index: item.code for item in request.preparation}
            if len(preparation) != len(request.preparation):
                raise AgentError("failure_diagnosis_preparation_invalid")
            analysed = self.evaluations.analysed(run, results)
            if all(item.category == "passed" for item in analysed):
                raise AgentError("failure_diagnosis_nothing_to_diagnose")
            to_classify, flow, environment = classify_failures(analysed, preparation)
            unstable: tuple[int, ...] = ()
            if request.case_indexes is not None:
                failing = {item.case_index for item in analysed if item.category != "passed"}
                stable = set(request.case_indexes)
                if not stable or not stable <= failing:
                    raise AgentError("failure_diagnosis_case_indexes_invalid")
                to_classify = tuple(i for i in to_classify if i in stable)
                flow = tuple(i for i in flow if i in stable)
                environment = tuple(i for i in environment if i in stable)
                unstable = tuple(sorted(failing - stable))
            for reference in version.capabilities:
                candidate = self.publications.resolve_available(reference.publication_id)
                mapping = candidate.mapping
                current = AssembledCapability(
                    publication_id=reference.publication_id,
                    candidate_id=candidate.id,
                    digest=candidate.digest,
                    business_id=mapping.business_id,
                    business_version_id=mapping.business_version_id,
                    business_hash=candidate.business_hash,
                    capability_id=mapping.capability_id,
                    capability_version=candidate.declaration.version,
                )
                if current != reference:
                    raise AgentError("failure_diagnosis_source_mismatch")
            previous = self.repository.existing(run.id, subject.id, request.idempotency_key)
            if previous is not None:
                if (
                    previous.run_hash != run.integrity_hash
                    or previous.agent_version_id != version.id
                    or previous.current_instruction != version.configuration.instruction
                    or previous.preparation != request.preparation
                    or previous.unstable_case_indexes != unstable
                ):
                    raise AgentError("failure_diagnosis_idempotency_conflict")
                return previous
            needs_model = bool(to_classify or flow)
            model: FailureDiagnosisModel | None = None
            if needs_model:
                model = self.models.current() if self.models is not None else None
                if model is None:
                    raise AgentError("failure_diagnosis_model_unavailable")
                if self.repository.has_pending(run.id, subject.id):
                    raise AgentError("failure_diagnosis_in_progress")
            diagnosis = AgentFailureDiagnosis(
                id=uuid4(),
                run_id=run.id,
                run_hash=run.integrity_hash,
                configuration_id=run.configuration_id,
                agent_id=version.agent_id,
                agent_version_id=version.id,
                agent_hash=version.integrity_hash,
                capabilities=version.capabilities,
                current_instruction=version.configuration.instruction,
                preparation=request.preparation,
                to_classify=to_classify,
                platform_flow=flow,
                environment_cases=environment,
                unstable_case_indexes=unstable,
                model=model,
                idempotency_key=request.idempotency_key,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            diagnosis = diagnosis.model_copy(
                update={"integrity_hash": snapshot_hash(diagnosis.model_dump(mode="json"))}
            )
            self.repository.add_diagnosis(diagnosis)
            if not needs_model:
                self.record(diagnosis, body=None, error=None)
            return diagnosis

    def record(
        self,
        diagnosis: AgentFailureDiagnosis,
        *,
        body: AgentFailureDiagnosisResultBody | None,
        error: str | None,
    ) -> AgentFailureDiagnosisResult:
        """Stores the result; platform classes (flow/environment) are always included."""
        cases: list[CaseClassification] = []
        if error is None:
            if body is not None:
                cases.extend(body.cases)
            cases.extend(
                CaseClassification.model_validate(
                    {"case_index": index, "class": "flow", "reason": FLOW_REASON}
                )
                for index in diagnosis.platform_flow
            )
            cases.extend(
                CaseClassification.model_validate(
                    {"case_index": index, "class": "environment", "reason": ENVIRONMENT_REASON}
                )
                for index in diagnosis.environment_cases
            )
        result = AgentFailureDiagnosisResult(
            id=uuid4(),
            diagnosis_id=diagnosis.id,
            diagnosis_hash=diagnosis.integrity_hash,
            cases=tuple(sorted(cases, key=lambda item: item.case_index)),
            corpus_fixes=body.corpus_fixes if body else (),
            instruction=body.instruction if body else None,
            capability_fixes=body.capability_fixes if body else (),
            flow_request=body.flow_request if body else None,
            error_code=error,
            actor_id=diagnosis.actor_id,
            trace_id=diagnosis.trace_id,
            created_at=datetime.now(UTC),
            integrity_hash="0" * 64,
        )
        result = result.model_copy(
            update={"integrity_hash": snapshot_hash(result.model_dump(mode="json"))}
        )
        self.repository.add_result(result)
        return result

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentFailureDiagnosisReadback:
        with self.repository.transaction():
            diagnosis = self.repository.diagnosis(identifier)
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", diagnosis.agent_version_id, trace_id
            )
            if diagnosis.actor_id != subject.id:
                raise AccessDeniedError()
            result = self.repository.result(diagnosis.id)
            return AgentFailureDiagnosisReadback(
                diagnosis=diagnosis, result=result, state=_state(result)
            )

    def list(
        self, run_id: UUID, *, subject: Subject, trace_id: UUID, limit: int, offset: int
    ) -> tuple[AgentFailureDiagnosisReadback, ...]:
        with self.repository.transaction():
            run = self.evaluations.repository.run(run_id)
            if run.actor_id != subject.id:
                raise AccessDeniedError()
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", run.agent_version_id, trace_id
            )
            items = []
            for diagnosis in self.repository.diagnoses(run.id, subject.id, limit, offset):
                result = self.repository.result(diagnosis.id)
                items.append(
                    AgentFailureDiagnosisReadback(
                        diagnosis=diagnosis, result=result, state=_state(result)
                    )
                )
            return tuple(items)

    def admit(self, identifier: UUID) -> AgentFailureDiagnosis:
        """Trusted worker replay admission derives the Human from the retained request."""
        with self.repository.transaction():
            diagnosis = self.repository.diagnosis(identifier)
            # A diagnosis of the stable failures (some were unstable on retest) was requested with
            # their indexes: every failing case is in exactly one of the three groups.
            stable = sorted(
                {*diagnosis.to_classify, *diagnosis.platform_flow, *diagnosis.environment_cases}
            )
            current = self.request(
                diagnosis.run_id,
                AgentFailureDiagnosisRequest(
                    idempotency_key=diagnosis.idempotency_key,
                    preparation=diagnosis.preparation,
                    case_indexes=tuple(stable) if diagnosis.unstable_case_indexes else None,
                ),
                subject=Subject(diagnosis.actor_id, SubjectKind.HUMAN),
                trace_id=diagnosis.trace_id,
            )
            if current != diagnosis:
                raise AgentError("failure_diagnosis_source_mismatch")
            return diagnosis

    def prompt(self, diagnosis: AgentFailureDiagnosis) -> dict[str, JsonValue]:
        from agent_platform_api.provider_execution.failure_diagnosis import (
            failure_diagnosis_prompt,
        )

        capabilities: list[dict[str, str]] = []
        names: dict[UUID, str] = {}
        steps: list[dict[str, object]] = []
        business = {"name": "", "description": ""}
        seen_versions: set[UUID] = set()
        with self.repository.transaction():
            for reference in diagnosis.capabilities:
                candidate = self.publications.resolve_available(reference.publication_id)
                version = self.publications.modeling.version(
                    reference.business_id, reference.business_version_id
                )
                blueprint = version.blueprint
                nodes = {
                    node.id: node
                    for node in (blueprint.workflow.nodes if blueprint.workflow else ())
                }
                if reference.business_version_id not in seen_versions:
                    seen_versions.add(reference.business_version_id)
                    if not business["name"]:
                        business = {
                            "name": blueprint.metadata.name,
                            "description": blueprint.metadata.purpose,
                        }
                    tasks = {
                        task.node_id: task
                        for task in (
                            blueprint.runtime_definition.human_tasks
                            if blueprint.runtime_definition
                            else ()
                        )
                    }
                    roles = {
                        need.source_node_id: need.description
                        for need in blueprint.requirements
                        if need.kind.value == "business_role" and need.source_node_id
                    }
                    for node in nodes.values():
                        task = tasks.get(node.id)
                        steps.append(
                            {
                                "name": node.name,
                                "kind": node.kind,
                                "handling_role": roles.get(node.id, "")[:160],
                                "actions": [action.action for action in task.actions]
                                if task
                                else [],
                            }
                        )
                mapping = candidate.mapping
                step = nodes.get(mapping.node_id) if mapping.node_id else None
                names[reference.publication_id] = candidate.declaration.name
                capabilities.append(
                    {
                        "publication_id": str(reference.publication_id),
                        "name": candidate.declaration.name,
                        "kind": candidate.declaration.kind,
                        "description": candidate.declaration.semantics,
                        "step": step.name if step else "",
                        "action": str(mapping.task_action or mapping.operation),
                    }
                )
            run = self.evaluations.repository.run(diagnosis.run_id)
            analysed = {
                item.case_index: item
                for item in self.evaluations.analysed(
                    run, self.evaluations.repository.results(run.id)
                )
            }
        codes = {item.case_index: item.code for item in diagnosis.preparation}
        rounds: dict[int, list[dict[str, str]]] = {}
        for follow in self.evaluations.repository.follow_ups(run.id):
            reply = ""
            if self.evaluations.session_view is not None:
                shown = self.evaluations.session_view(follow.turn_id)
                texts = [i["text"] for i in shown["items"] if i["kind"] == "text"] if shown else []
                reply = "\n".join(texts)[:MAX_REPLY_CHARACTERS]
            rounds.setdefault(follow.case_index, []).append(
                {"kind": follow.kind, "text": follow.text[:300], "assistant_reply": reply}
            )

        data_qa = self._data_qa_models(run)

        def expected(case: Any) -> str:
            if case.expected_data_qa_model_id is not None:
                return "问数：" + data_qa.get(case.expected_data_qa_model_id, {}).get("name", "")
            if case.expected_publication_id is not None:
                return names.get(case.expected_publication_id, "")
            return "不应匹配任何能力"

        def describe(index: int) -> dict[str, object]:
            item, case = analysed[index], run.cases[index]
            chosen = [names.get(i, "") for i in item.selected_publication_ids] + [
                "问数：" + data_qa.get(i, {}).get("name", "")
                for i in getattr(item, "selected_data_qa_model_ids", ())
            ]
            return {
                "follow_ups": rounds.get(index, [])[:3],
                "case_index": index,
                "utterance": case.utterance,
                "expected": expected(case),
                "category": item.category,
                "selected": "、".join(chosen),
                "preparation": codes.get(index, "none"),
            }

        passed: list[dict[str, str]] = []
        for index, item in sorted(analysed.items()):
            if item.category == "passed" and len(passed) < MAX_PASSED_CASES:
                case = run.cases[index]
                passed.append({"utterance": case.utterance, "capability": expected(case)})
        return failure_diagnosis_prompt(
            business,
            steps,
            capabilities,
            diagnosis.current_instruction,
            [describe(i) for i in diagnosis.to_classify],
            [describe(i) for i in diagnosis.platform_flow],
            passed,
            [
                {"model_id": str(k), **v}
                for k, v in sorted(data_qa.items(), key=lambda kv: str(kv[0]))
            ],
        )

    def _data_qa_models(self, run: Any) -> dict[UUID, dict[str, str]]:
        """Name and description of the 问数 models the run's cases expect, as the routing model
        sees them when available (names only: no data, no examples)."""
        wanted = tuple(
            dict.fromkeys(
                case.expected_data_qa_model_id
                for case in run.cases
                if case.expected_data_qa_model_id is not None
            )
        )
        described: dict[str, dict[str, str]] = {}
        if wanted and self.data_qa_describe is not None:
            try:
                described = {item["publication_id"]: item for item in self.data_qa_describe(wanted)}
            except Exception:  # noqa: BLE001 - fall back to the model's metadata
                described = {}
        found: dict[UUID, dict[str, str]] = {}
        for model_id in wanted:
            entry = described.get(str(model_id))
            if entry is not None:
                found[model_id] = {"name": entry["name"], "description": entry["description"]}
                continue
            try:
                business = self.publications.modeling.get(model_id)
                metadata = business.blueprint.metadata
                found[model_id] = {"name": metadata.name, "description": metadata.purpose[:500]}
            except Exception:  # noqa: BLE001 - an unreadable model is described by id only
                found[model_id] = {"name": str(model_id)[:8], "description": ""}
        return found

    def data_qa_targets(
        self, diagnosis: AgentFailureDiagnosis
    ) -> tuple[frozenset[UUID], frozenset[int]]:
        """(问数 model ids a corpus fix may expect, indices of the 问数 cases to classify)."""
        with self.repository.transaction():
            run = self.evaluations.repository.run(diagnosis.run_id)
        ids = frozenset(
            case.expected_data_qa_model_id
            for case in run.cases
            if case.expected_data_qa_model_id is not None
        )
        cases = frozenset(
            index
            for index in diagnosis.to_classify
            if run.cases[index].expected_data_qa_model_id is not None
        )
        return ids, cases

    def other_utterances(self, diagnosis: AgentFailureDiagnosis) -> frozenset[str]:
        with self.repository.transaction():
            run = self.evaluations.repository.run(diagnosis.run_id)
        return frozenset(
            case.utterance
            for index, case in enumerate(run.cases)
            if index not in diagnosis.to_classify
        )
