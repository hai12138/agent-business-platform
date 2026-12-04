"""Exact-source TEST routing-case generation requests; one model call per request, never run."""

import builtins
from collections.abc import Callable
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
from .knowledge import AgentKnowledge
from .publication import BusinessPublicationService
from .routing_case_domain import (
    MAX_GENERATED_CASES,
    AgentRoutingCaseGeneration,
    AgentRoutingCaseGenerationReadback,
    AgentRoutingCaseGenerationRequest,
    AgentRoutingCaseGenerationResult,
    AgentRoutingCaseRepository,
    RoutingCaseGenerator,
    RoutingCaseModels,
)


def _state(
    result: AgentRoutingCaseGenerationResult | None,
) -> Literal["pending", "completed", "failed"]:
    if result is None:
        return "pending"
    return "failed" if result.error_code else "completed"


class AgentRoutingCaseGenerations:
    def __init__(
        self,
        repository: AgentRoutingCaseRepository,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        models: RoutingCaseModels | None,
        generator: RoutingCaseGenerator | None,
        *,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.repository, self.entry, self.publications = repository, entry, publications
        self.models, self.generator, self.knowledge = models, generator, knowledge

    def request(
        self,
        configuration_id: UUID,
        request: AgentRoutingCaseGenerationRequest,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRoutingCaseGeneration:
        request = AgentRoutingCaseGenerationRequest.model_validate(request.model_dump(mode="json"))
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            admitted = self.entry.require_test_entry(
                configuration_id, request.channel, subject=subject, trace_id=trace_id
            )
            configuration, version = admitted.configuration, admitted.version
            if request.expected_configuration_revision != configuration.revision:
                raise AgentError("agent_runtime_revision_conflict")
            if version.configuration.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(
                    version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            data_qa_models = tuple(version.configuration.data_qa_models)
            if (not version.capabilities and not data_qa_models) or tuple(
                item.publication_id for item in version.capabilities
            ) != version.configuration.publication_ids:
                raise AgentError("routing_case_generation_source_mismatch")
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
                    raise AgentError("routing_case_generation_source_mismatch")
            previous = self.repository.existing(
                configuration_id, subject.id, request.idempotency_key
            )
            if previous is not None:
                if (
                    previous.configuration_revision != configuration.revision
                    or previous.configuration_digest != configuration.digest
                    or previous.agent_version_id != version.id
                    or previous.agent_hash != version.integrity_hash
                    or previous.capabilities != version.capabilities
                    or previous.data_qa_models != data_qa_models
                    or previous.channel != request.channel
                    or previous.positives_per_capability != request.positives_per_capability
                    or previous.negative_count != request.negative_count
                ):
                    raise AgentError("routing_case_generation_idempotency_conflict")
                return previous
            if (
                len(version.capabilities) + len(data_qa_models)
            ) * request.positives_per_capability + request.negative_count > MAX_GENERATED_CASES:
                raise AgentError("routing_case_generation_count_invalid")
            model = self.models.current() if self.models is not None else None
            if model is None:
                raise AgentError("routing_case_generation_model_unavailable")
            if self.repository.has_pending(configuration_id, subject.id):
                raise AgentError("routing_case_generation_in_progress")
            generation = AgentRoutingCaseGeneration(
                id=uuid4(),
                configuration_id=configuration.id,
                configuration_revision=configuration.revision,
                configuration_digest=configuration.digest,
                agent_id=version.agent_id,
                agent_version_id=version.id,
                agent_hash=version.integrity_hash,
                capabilities=version.capabilities,
                data_qa_models=data_qa_models,
                channel=request.channel,
                positives_per_capability=request.positives_per_capability,
                negative_count=request.negative_count,
                model=model,
                idempotency_key=request.idempotency_key,
                actor_id=subject.id,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            generation = generation.model_copy(
                update={"integrity_hash": snapshot_hash(generation.model_dump(mode="json"))}
            )
            self.repository.add_generation(generation)
            return generation

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRoutingCaseGenerationReadback:
        with self.repository.transaction():
            generation = self.repository.generation(identifier)
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", generation.agent_version_id, trace_id
            )
            if generation.actor_id != subject.id:
                raise AccessDeniedError()
            result = self.repository.result(generation.id)
            state = _state(result)
            return AgentRoutingCaseGenerationReadback(
                generation=generation, result=result, state=state
            )

    def list(
        self, configuration_id: UUID, *, subject: Subject, trace_id: UUID, limit: int, offset: int
    ) -> tuple[AgentRoutingCaseGenerationReadback, ...]:
        with self.repository.transaction():
            configuration = self.entry.administration.read(
                configuration_id, subject=subject, trace_id=trace_id
            )
            self.entry.administration.authority.require_platform(
                subject, "agent_test_runtime", "read", configuration.agent_version_id, trace_id
            )
            items = []
            for generation in self.repository.generations(
                configuration_id, subject.id, limit, offset
            ):
                result = self.repository.result(generation.id)
                state = _state(result)
                items.append(
                    AgentRoutingCaseGenerationReadback(
                        generation=generation, result=result, state=state
                    )
                )
            return tuple(items)

    def admit(self, identifier: UUID) -> AgentRoutingCaseGeneration:
        """Trusted worker replay admission derives the Human from the retained request."""
        with self.repository.transaction():
            generation = self.repository.generation(identifier)
            current = self.request(
                generation.configuration_id,
                AgentRoutingCaseGenerationRequest(
                    expected_configuration_revision=generation.configuration_revision,
                    channel=generation.channel,
                    positives_per_capability=generation.positives_per_capability,
                    negative_count=generation.negative_count,
                    idempotency_key=generation.idempotency_key,
                ),
                subject=Subject(generation.actor_id, SubjectKind.HUMAN),
                trace_id=generation.trace_id,
            )
            if current != generation:
                raise AgentError("routing_case_generation_source_mismatch")
            return generation

    data_qa_targets: Callable[[tuple[UUID, ...]], builtins.list[dict[str, str]]] | None = None

    def _data_qa_targets(self, models: tuple[UUID, ...]) -> builtins.list[dict[str, str]]:
        """问数 models as capability-like prompt entries (name, metric and dimension labels,
        synonyms); the model id travels in `publication_id`."""
        if not models:
            return []
        if self.data_qa_targets is None:
            raise AgentError("routing_case_generation_source_mismatch")
        return self.data_qa_targets(models)

    def prompt(self, generation: AgentRoutingCaseGeneration) -> dict[str, JsonValue]:
        from agent_platform_api.provider_execution.routing_cases import routing_case_prompt

        businesses: dict[UUID, dict[str, str]] = {}
        capabilities: list[dict[str, str]] = []
        with self.repository.transaction():
            for reference in generation.capabilities:
                candidate = self.publications.resolve_available(reference.publication_id)
                version = self.publications.modeling.version(
                    reference.business_id, reference.business_version_id
                )
                metadata = version.blueprint.metadata
                businesses.setdefault(
                    reference.business_id,
                    {"name": metadata.name, "description": metadata.purpose},
                )
                capabilities.append(
                    {
                        "publication_id": str(reference.publication_id),
                        "name": candidate.declaration.name,
                        "kind": candidate.declaration.kind,
                        "description": candidate.declaration.semantics,
                        "business_name": metadata.name,
                    }
                )
        capabilities.extend(self._data_qa_targets(generation.data_qa_models))
        return routing_case_prompt(
            list(businesses.values()),
            capabilities,
            generation.positives_per_capability,
            generation.negative_count,
        )
