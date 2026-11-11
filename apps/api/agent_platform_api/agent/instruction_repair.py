"""Exact-source TEST instruction repair requests; one model call per request, never applied."""

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import JsonValue

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context

from .domain import AssembledCapability
from .entry import AgentEntryService
from .errors import AgentError
from .instruction_repair_domain import (
    MAX_PASSED_CASES,
    REPAIRABLE,
    AgentInstructionRepair,
    AgentInstructionRepairReadback,
    AgentInstructionRepairRepository,
    AgentInstructionRepairRequest,
    AgentInstructionRepairResult,
    InstructionRepairGenerator,
    InstructionRepairModels,
)
from .knowledge import AgentKnowledge
from .publication import BusinessPublicationService
from .routing_evaluation import AgentRoutingEvaluations
from .routing_evaluation_domain import evaluation_state


def _state(
    result: AgentInstructionRepairResult | None,
) -> Literal["pending", "completed", "failed"]:
    if result is None:
        return "pending"
    return "failed" if result.error_code else "completed"


class AgentInstructionRepairs:
    def __init__(
        self,
        repository: AgentInstructionRepairRepository,
        evaluations: AgentRoutingEvaluations,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        models: InstructionRepairModels | None,
        generator: InstructionRepairGenerator | None,
        *,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.repository, self.evaluations, self.entry = repository, evaluations, entry
        self.publications, self.models, self.generator = publications, models, generator
        self.knowledge = knowledge

    def request(
        self,
        run_id: UUID,
        request: AgentInstructionRepairRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentInstructionRepair:
        request = AgentInstructionRepairRequest.model_validate(request.model_dump(mode="json"))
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
                raise AgentError("instruction_repair_source_mismatch")
            if version.configuration.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(
                    version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            results = self.evaluations.repository.results(run.id)
            if evaluation_state(run, results) != "completed":
                raise AgentError("instruction_repair_run_incomplete")
            analysed = self.evaluations.analysed(run, results)
            if not any(item.category in REPAIRABLE for item in analysed):
                raise AgentError("instruction_repair_nothing_repairable")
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
                    raise AgentError("instruction_repair_source_mismatch")
            previous = self.repository.existing(run.id, subject.id, request.idempotency_key)
            if previous is not None:
                if (
                    previous.run_hash != run.integrity_hash
                    or previous.agent_version_id != version.id
                    or previous.current_instruction != version.configuration.instruction
                ):
                    raise AgentError("instruction_repair_idempotency_conflict")
                return previous
            model = self.models.current() if self.models is not None else None
            if model is None:
                raise AgentError("instruction_repair_model_unavailable")
            if self.repository.has_pending(run.id, subject.id):
                raise AgentError("instruction_repair_in_progress")
            repair = AgentInstructionRepair(
                id=uuid4(),
                run_id=run.id,
                run_hash=run.integrity_hash,
                configuration_id=run.configuration_id,
                agent_id=version.agent_id,
                agent_version_id=version.id,
                agent_hash=version.integrity_hash,
                capabilities=version.capabilities,
                current_instruction=version.configuration.instruction,
                model=model,
                idempotency_key=request.idempotency_key,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            repair = repair.model_copy(
                update={"integrity_hash": snapshot_hash(repair.model_dump(mode="json"))}
            )
            self.repository.add_repair(repair)
            return repair

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentInstructionRepairReadback:
        with self.repository.transaction():
            repair = self.repository.repair(identifier)
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", repair.agent_version_id, trace_id
            )
            if repair.actor_id != subject.id:
                raise AccessDeniedError()
            result = self.repository.result(repair.id)
            return AgentInstructionRepairReadback(
                repair=repair, result=result, state=_state(result)
            )

    def list(
        self, run_id: UUID, *, subject: Subject, trace_id: UUID, limit: int, offset: int
    ) -> tuple[AgentInstructionRepairReadback, ...]:
        with self.repository.transaction():
            run = self.evaluations.repository.run(run_id)
            if run.actor_id != subject.id:
                raise AccessDeniedError()
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", run.agent_version_id, trace_id
            )
            items = []
            for repair in self.repository.repairs(run.id, subject.id, limit, offset):
                result = self.repository.result(repair.id)
                items.append(
                    AgentInstructionRepairReadback(
                        repair=repair, result=result, state=_state(result)
                    )
                )
            return tuple(items)

    def admit(self, identifier: UUID) -> AgentInstructionRepair:
        """Trusted worker replay admission derives the Human from the retained request."""
        with self.repository.transaction():
            repair = self.repository.repair(identifier)
            current = self.request(
                repair.run_id,
                AgentInstructionRepairRequest(idempotency_key=repair.idempotency_key),
                subject=Subject(repair.actor_id, SubjectKind.HUMAN),
                trace_id=repair.trace_id,
            )
            if current != repair:
                raise AgentError("instruction_repair_source_mismatch")
            return repair

    def prompt(self, repair: AgentInstructionRepair) -> dict[str, JsonValue]:
        from agent_platform_api.provider_execution.instruction_repair import (
            instruction_repair_prompt,
        )

        capabilities: list[dict[str, str]] = []
        names: dict[UUID, str] = {}
        business = {"name": "", "description": ""}
        with self.repository.transaction():
            for reference in repair.capabilities:
                candidate = self.publications.resolve_available(reference.publication_id)
                version = self.publications.modeling.version(
                    reference.business_id, reference.business_version_id
                )
                if not business["name"]:
                    metadata = version.blueprint.metadata
                    business = {"name": metadata.name, "description": metadata.purpose}
                names[reference.publication_id] = candidate.declaration.name
                capabilities.append(
                    {
                        "publication_id": str(reference.publication_id),
                        "name": candidate.declaration.name,
                        "kind": candidate.declaration.kind,
                        "description": candidate.declaration.semantics,
                    }
                )
            run = self.evaluations.repository.run(repair.run_id)
            analysed = self.evaluations.analysed(run, self.evaluations.repository.results(run.id))
        failed: list[dict[str, str]] = []
        passed: list[dict[str, str]] = []
        for item in analysed:
            case = run.cases[item.case_index]
            expected = (
                names.get(case.expected_publication_id, "")
                if case.expected_publication_id is not None
                else "不应匹配任何能力"
            )
            if item.category in REPAIRABLE:
                failed.append(
                    {
                        "utterance": case.utterance,
                        "expected": expected,
                        "category": item.category,
                        "selected": "、".join(
                            names.get(identifier, "")
                            for identifier in item.selected_publication_ids
                        ),
                    }
                )
            elif item.category == "passed" and len(passed) < MAX_PASSED_CASES:
                passed.append({"utterance": case.utterance, "capability": expected})
        return instruction_repair_prompt(
            business, capabilities, repair.current_instruction, failed, passed
        )
