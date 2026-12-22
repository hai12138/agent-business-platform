"""Readonly intersection of ordinary Agent entry and shared, currently authorized Runtime facts."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.agent.publication import publication_resolution_cache
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.request_scope import request_read_memo
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.query_models import InstancePage, TaskPage

from .domain import AssembledCapability
from .entry import AgentEntryService
from .errors import AgentError
from .publication import BusinessPublicationService


class AgentMyWorkQuery(Definition):
    channel: Literal["web", "h5"]
    kind: Literal["tasks", "instances"]
    after_id: UUID | None = None


class AgentMyWorkSource(Definition):
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    agent_id: UUID
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")


class AgentTaskPage(AgentMyWorkSource):
    kind: Literal["tasks"] = "tasks"
    page: TaskPage


class AgentInstancePage(AgentMyWorkSource):
    kind: Literal["instances"] = "instances"
    page: InstancePage


AgentMyWorkPage = Annotated[AgentTaskPage | AgentInstancePage, Field(discriminator="kind")]


class AgentMyWorkService:
    def __init__(
        self,
        entry: AgentEntryService,
        publications: BusinessPublicationService,
        queries: RuntimeQueries,
    ) -> None:
        self.entry, self.publications, self.queries = entry, publications, queries

    def read(
        self, configuration_id: UUID, query: AgentMyWorkQuery, *, subject: Subject, trace_id: UUID
    ) -> AgentTaskPage | AgentInstancePage:
        # The same platform transaction/latch covers entry, immutable source resolution and
        # current per-row authorization. No creator/tester identity or permission is borrowed.
        with (
            self.entry.administration.repository.transaction(),
            request_read_memo(),
            publication_resolution_cache(),
        ):
            admitted = self.entry.require_entry(
                configuration_id, query.channel, subject=subject, trace_id=trace_id
            )
            version, config = admitted.version, admitted.configuration
            if tuple(c.publication_id for c in version.capabilities) != (
                version.configuration.publication_ids
            ):
                raise AgentError("agent_runtime_source_mismatch")
            scope: set[tuple[UUID, UUID]] = set()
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
                    raise AgentError("agent_runtime_source_mismatch")
                scope.add((current.business_id, current.business_version_id))
            source = AgentMyWorkSource(
                configuration_id=config.id,
                configuration_revision=config.revision,
                agent_id=version.agent_id,
                agent_version_id=version.id,
                agent_hash=version.integrity_hash,
            ).model_dump()
            if query.kind == "instances":
                instances = self.queries.instances(subject, after_id=query.after_id)
                return AgentInstancePage(
                    **source,
                    page=instances.model_copy(
                        update={
                            "items": tuple(
                                item
                                for item in instances.items
                                if (item.business_id, item.version_id) in scope
                            )
                        }
                    ),
                )
            tasks = self.queries.my_work(subject, after_id=query.after_id, with_summary=True)
            selected = []
            for task in tasks.items:
                instance = self.queries.human.runtime.instance(task.instance_id)
                if (instance.business_id, instance.version_id) in scope:
                    selected.append(task)
            # Keep the underlying cursor even when all 100 rows were omitted. The caller
            # must continue explicitly; a sparse page is neither a total nor exhaustion.
            return AgentTaskPage(**source, page=tasks.model_copy(update={"items": tuple(selected)}))
