"""Explicit reads of the node's frozen, Human-confirmed published knowledge bindings."""

from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Protocol, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from agent_platform_api.agent.knowledge import AgentKnowledge
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind, ResourceReference
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.execution_domain import Hash, Value
from agent_platform_api.content.extraction import DocumentText
from agent_platform_api.content.published_knowledge import PublishedKnowledgeReader
from agent_platform_api.events.context import event_context

from .task_action_service import TaskActionService


class NodeKnowledgeBinding(Value):
    requirement_id: UUID
    description: str
    reference: ResourceReference


class NodeKnowledgeConfiguration(Value):
    task_id: UUID
    task_revision: int
    instance_id: UUID
    business_id: UUID
    business_version_id: UUID
    node_id: str
    bindings: tuple[NodeKnowledgeBinding, ...]


class ReadNodeKnowledge(Value):
    expected_task_revision: int = Field(strict=True, ge=1)
    configuration_digest: Hash
    idempotency_key: UUID


class NodeSource(Value):
    reference: ResourceReference
    knowledge_name: str
    label: str
    file_name: str
    document: DocumentText


class NodeKnowledgeEvidence(Value):
    id: UUID
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    configuration: NodeKnowledgeConfiguration
    configuration_digest: Hash
    source_digest: Hash
    sources: tuple[NodeSource, ...] = Field(min_length=1, max_length=100)
    created_at: datetime

    @model_validator(mode="after")
    def retained_digests(self) -> Self:
        if self.configuration_digest != digest(self.configuration.model_dump(mode="json")):
            raise ValueError("node configuration digest mismatch")
        if self.source_digest != digest([s.model_dump(mode="json") for s in self.sources]):
            raise ValueError("node source digest mismatch")
        return self


class TaskKnowledgeRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def existing(self, task: UUID, actor: UUID, key: UUID) -> NodeKnowledgeEvidence | None: ...
    def save(self, value: NodeKnowledgeEvidence) -> None: ...


class TaskKnowledgeService:
    def __init__(
        self,
        tasks: TaskActionService,
        reader: PublishedKnowledgeReader,
        repository: TaskKnowledgeRepository,
        knowledge: AgentKnowledge,
    ) -> None:
        self.tasks, self.reader, self.repository, self.knowledge = (
            tasks,
            reader,
            repository,
            knowledge,
        )

    def configuration(self, task: UUID, actor: Subject, trace: UUID) -> NodeKnowledgeConfiguration:
        if actor.kind != SubjectKind.HUMAN:
            raise AccessDeniedError()
        with self.repository.transaction():
            current = self.tasks.read(task, subject=actor, trace_id=trace)
            human = self.tasks.human
            instance = human.runtime.instance(current.instance_id)
            version = human.versions.version(instance.business_id, instance.version_id)
            blueprint = version.blueprint
            if blueprint.workflow is None or not any(
                n.id == current.node_id and n.kind == "human_task" for n in blueprint.workflow.nodes
            ):
                raise ContentError("knowledge_node_not_configured")
            requirements = tuple(
                r
                for r in blueprint.requirements
                if r.source_node_id == current.node_id and r.kind == ResourceKind.KNOWLEDGE
            )
            bindings = {b.requirement_id: b for b in blueprint.bindings}
            if any(not r.confirmed or r.id not in bindings for r in requirements):
                raise ContentError("knowledge_node_binding_unresolved")
            configured = tuple(
                NodeKnowledgeBinding(
                    requirement_id=r.id,
                    description=r.description,
                    reference=bindings[r.id].reference,
                )
                for r in requirements
            )
            references = tuple(dict.fromkeys(b.reference for b in configured))
            self.knowledge.validate(references, subject=actor, trace_id=trace)
            for reference in references:
                source = self.reader.read(reference, subject=actor, trace_id=trace)
                if any(
                    b.description not in source.coverage
                    for b in configured
                    if b.reference == reference
                ):
                    raise ContentError("knowledge_node_coverage_unresolved")
            return NodeKnowledgeConfiguration(
                task_id=current.id,
                task_revision=current.revision,
                instance_id=instance.id,
                business_id=instance.business_id,
                business_version_id=instance.version_id,
                node_id=current.node_id,
                bindings=configured,
            )

    def _sources(
        self, configuration: NodeKnowledgeConfiguration, actor: Subject, trace: UUID
    ) -> tuple[NodeSource, ...]:
        result: list[NodeSource] = []
        for reference in dict.fromkeys(b.reference for b in configuration.bindings):
            knowledge = self.reader.read(reference, subject=actor, trace_id=trace)
            for source in knowledge.sources:
                if source.projection is None:
                    raise ContentError("knowledge_original_text_unavailable")
                result.append(
                    NodeSource(
                        reference=reference,
                        knowledge_name=knowledge.name,
                        label=source.label,
                        file_name=source.name,
                        document=source.projection,
                    )
                )
        # A task-read response is a bounded complete original, never a guessed/truncated excerpt.
        if not result or len(result) > 100 or sum(s.document.byte_length for s in result) > 262144:
            raise ContentError("knowledge_node_source_limit")
        return tuple(result)

    def _verify_original(
        self,
        evidence: NodeKnowledgeEvidence,
        current: NodeKnowledgeConfiguration,
        actor: Subject,
        trace: UUID,
    ) -> NodeKnowledgeEvidence:
        if evidence.actor_id != actor.id or evidence.configuration.model_dump(
            exclude={"task_revision"}
        ) != current.model_dump(exclude={"task_revision"}):
            raise ContentError("knowledge_node_evidence_changed")
        sources = self._sources(current, actor, trace)
        if digest([s.model_dump(mode="json") for s in sources]) != evidence.source_digest:
            raise ContentError("knowledge_node_evidence_changed")
        return evidence

    def receipt(self, task: UUID, key: UUID, actor: Subject, trace: UUID) -> NodeKnowledgeEvidence:
        with self.repository.transaction():
            current = self.configuration(task, actor, trace)
            previous = self.repository.existing(task, actor.id, key)
            if previous is None:
                raise ContentError("knowledge_node_receipt_not_found", 404)
            return self._verify_original(previous, current, actor, trace)

    def read(
        self, task: UUID, request: ReadNodeKnowledge, actor: Subject, trace: UUID
    ) -> NodeKnowledgeEvidence:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            current = self.configuration(task, actor, trace)
            previous = self.repository.existing(task, actor.id, request.idempotency_key)
            if previous:
                if (request.expected_task_revision, request.configuration_digest) != (
                    previous.configuration.task_revision,
                    previous.configuration_digest,
                ):
                    raise ContentError("knowledge_idempotency_conflict")
                return self._verify_original(previous, current, actor, trace)
            if request.expected_task_revision != current.task_revision or (
                request.configuration_digest != digest(current.model_dump(mode="json"))
            ):
                raise ContentError("knowledge_node_configuration_changed")
            sources = self._sources(current, actor, trace)
            result = NodeKnowledgeEvidence(
                id=uuid4(),
                actor_id=actor.id,
                trace_id=trace,
                idempotency_key=request.idempotency_key,
                configuration=current,
                configuration_digest=request.configuration_digest,
                source_digest=digest([s.model_dump(mode="json") for s in sources]),
                sources=sources,
                created_at=datetime.now(UTC),
            )
            self.repository.save(result)
            return result
