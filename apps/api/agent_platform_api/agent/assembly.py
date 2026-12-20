from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.tenancy import creation_tenant
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.model_governance.direct_model import DirectModelPolicies
from agent_platform_api.model_governance.domain import MetadataError
from agent_platform_api.tenancy_references import Guard

from .domain import (
    Agent,
    AgentConfiguration,
    AgentRepository,
    AgentRevision,
    AgentUsage,
    AgentVersion,
    AssembledCapability,
)
from .errors import AgentError
from .knowledge import AgentKnowledge
from .model_selection import resolve_agent_model
from .publication import BusinessPublicationService


class AgentAssemblyService:
    """Authoring only: exact published contracts, never Business edits or runtime activation."""

    def __init__(
        self,
        repository: AgentRepository,
        publications: BusinessPublicationService,
        *,
        knowledge: AgentKnowledge | None = None,
        direct_models: DirectModelPolicies | None = None,
        references: Guard | None = None,
        data_qa_published: Callable[[UUID], bool] | None = None,
    ) -> None:
        self.data_qa_published = data_qa_published
        self.direct_models = direct_models
        self.references = references
        self.repository, self.publications = repository, publications
        self.authority = publications.authority
        self.knowledge = knowledge

    def _require_tenant(self, owner: UUID | None, config: AgentConfiguration) -> None:
        """Publications and supplementary knowledge must belong to the agent's tenant."""
        if self.references is None:
            return
        self.references.check(owner, "publication", config.publication_ids)
        self.references.check(
            owner, "knowledge_asset", {item.resource_id for item in config.extra_knowledge}
        )
        self.references.check(owner, "business", set(config.data_qa_models))
        self.references.check(owner, "data_space", {item.space_id for item in config.data_spaces})

    def _require_published_models(self, config: AgentConfiguration) -> None:
        """Every assembled 问数 model needs an active publication."""
        if not config.data_qa_models:
            return
        if self.data_qa_published is None:
            raise AgentError("data_qa_unavailable")
        if any(not self.data_qa_published(model) for model in config.data_qa_models):
            raise AgentError("data_qa_model_not_published")

    def create(self, config: AgentConfiguration, *, subject: Subject, trace_id: UUID) -> Agent:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(subject, "agent_definition", "create", None, trace_id)
            self._require_tenant(creation_tenant(), config)
            return self.repository.create(config, subject.id, trace_id)

    def get(self, agent_id: UUID, *, subject: Subject, trace_id: UUID) -> Agent:
        with self.repository.transaction():
            self.authority.require_platform(subject, "agent_definition", "read", agent_id, trace_id)
            return self.repository.get(agent_id)

    def list_agents(
        self, *, subject: Subject, trace_id: UUID, limit: int = 100, offset: int = 0
    ) -> tuple[Agent, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise AgentError("invalid_page")
        with self.repository.transaction():
            principal = self.authority.directory.principal(subject)
            if (
                subject.kind is not SubjectKind.HUMAN
                or not principal.enabled
                or not principal.facts_complete
            ):
                raise AccessDeniedError()
            visible: list[Agent] = []
            for agent in self.repository.list_agents(limit, offset):
                try:
                    self.authority.require_platform(
                        subject, "agent_definition", "read", agent.id, trace_id
                    )
                except AccessDeniedError:
                    continue
                visible.append(agent)
            return tuple(visible)

    def usages(self, agent_id: UUID, *, subject: Subject, trace_id: UUID) -> tuple[AgentUsage, ...]:
        with self.repository.transaction():
            self.authority.require_platform(subject, "agent_definition", "read", agent_id, trace_id)
            self.repository.get(agent_id)
            return self.repository.usages(agent_id)

    def delete(self, agent_id: UUID, *, subject: Subject, trace_id: UUID) -> None:
        """Soft delete: same authority as updating; refused while the agent is still in use."""
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(
                subject, "agent_definition", "update", agent_id, trace_id
            )
            self.repository.get(agent_id)
            if self.repository.deleted(agent_id):
                return
            if self.repository.usages(agent_id):
                raise AgentError("agent_in_use")
            self.repository.delete(agent_id, subject.id, trace_id)

    def update(
        self,
        agent_id: UUID,
        expected: int,
        config: AgentConfiguration,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> Agent:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(
                subject, "agent_definition", "update", agent_id, trace_id
            )
            if self.repository.deleted(agent_id):
                raise AgentError("agent_deleted")
            if self.references is not None:
                owner = self.references.tenants.tenants_of("agent", (agent_id,)).get(agent_id)
                self._require_tenant(owner, config)
            return self.repository.update(
                agent_id,
                expected,
                self._with_direct_policy(agent_id, config, subject),
                subject.id,
                trace_id,
            )

    def _with_direct_policy(
        self, agent_id: UUID, config: AgentConfiguration, subject: Subject
    ) -> AgentConfiguration:
        """A directly selected model is recorded through its hidden, limit-free policy revision."""
        if config.model is None or self.direct_models is None:
            return config
        try:
            policy = self.direct_models.ensure(config.model, agent_id, subject.id)
        except MetadataError:
            raise AgentError("agent_model_unavailable") from None
        return config.model_copy(update={"model_policy": policy})

    def history(
        self, agent_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentRevision, ...]:
        with self.repository.transaction():
            self.get(agent_id, subject=subject, trace_id=trace_id)
            return self.repository.history(agent_id)

    def versions(
        self, agent_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentVersion, ...]:
        with self.repository.transaction():
            self.get(agent_id, subject=subject, trace_id=trace_id)
            return self.repository.versions(agent_id)

    def version(
        self, agent_id: UUID, version_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentVersion:
        with self.repository.transaction():
            self.get(agent_id, subject=subject, trace_id=trace_id)
            return self.repository.version(agent_id, version_id)

    def freeze(
        self, agent_id: UUID, expected: int, *, subject: Subject, trace_id: UUID
    ) -> AgentVersion:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(
                subject, "agent_definition", "freeze", agent_id, trace_id
            )
            current = self.repository.get(agent_id)
            if self.repository.deleted(agent_id):
                raise AgentError("agent_deleted")
            if current.revision != expected:
                raise AgentError("agent_revision_conflict")
            config = current.configuration
            if (
                not config.publication_ids
                and not config.data_qa_models
                and not config.extra_knowledge
                and not config.data_spaces
            ):
                raise AgentError("published_capability_required")
            self._require_published_models(config)
            if resolve_agent_model(config) is None or config.model_policy is None:
                raise AgentError("model_policy_reference_required")
            if not config.channel_intent:
                raise AgentError("channel_intent_required")
            if config.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(config.extra_knowledge, subject=subject, trace_id=trace_id)
            capabilities = []
            for publication_id in config.publication_ids:
                candidate = self.publications.resolve_available(publication_id)
                mapping = candidate.mapping
                capabilities.append(
                    AssembledCapability(
                        publication_id=publication_id,
                        candidate_id=candidate.id,
                        digest=candidate.digest,
                        business_id=mapping.business_id,
                        business_version_id=mapping.business_version_id,
                        business_hash=candidate.business_hash,
                        capability_id=mapping.capability_id,
                        capability_version=candidate.declaration.version,
                    )
                )
            previous = next(
                (v for v in self.repository.versions(agent_id) if v.revision == expected), None
            )
            if previous:
                return previous
            # Exact model/knowledge references are content, not proof of provider availability.
            # Testing and deployment must separately resolve and validate their runtime boundary.
            version = AgentVersion(
                id=uuid4(),
                agent_id=agent_id,
                revision=expected,
                configuration=config,
                capabilities=tuple(capabilities),
                integrity_hash="0" * 64,
                actor_id=subject.id,
                trace_id=trace_id,
                frozen_at=datetime.now(UTC),
            )
            version = version.model_copy(
                update={
                    "integrity_hash": snapshot_hash(
                        version.model_dump(mode="json", exclude={"integrity_hash"})
                    ),
                }
            )
            self.repository.store_version(version)
            return version
