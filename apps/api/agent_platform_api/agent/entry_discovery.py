"""Ordinary Portal directory; selection metadata is never delegated Business authority."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition

from .domain import AssembledCapability
from .entry import AgentEntryService
from .errors import AgentError, PublicationError
from .publication import BusinessPublicationService, publication_resolution_cache


class AgentRuntimeEntryLabel(Definition):
    publication_id: UUID
    name: str = Field(min_length=1, max_length=160)
    kind: Literal["Query", "Action"]


class AgentRuntimeEntryItem(Definition):
    configuration_id: UUID
    configuration_revision: int = Field(ge=1)
    agent_id: UUID
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(max_length=4000)
    agent_version_id: UUID
    agent_hash: str = Field(pattern="^[a-f0-9]{64}$")
    capabilities: tuple[AgentRuntimeEntryLabel, ...] = Field(max_length=100)


class AgentEntryDiscovery:
    def __init__(self, entry: AgentEntryService, publications: BusinessPublicationService) -> None:
        self.entry, self.publications = entry, publications

    def list(
        self,
        channel: Literal["web", "h5", "wechat"],
        *,
        subject: Subject,
        trace_id: UUID,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[AgentRuntimeEntryItem, ...]:
        if channel not in ("web", "h5", "wechat") or not 1 <= limit <= 100 or offset < 0:
            raise AgentError("invalid_page")
        principal = self.entry.administration.authority.directory.principal(subject)
        if (
            subject.kind is not SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
        ):
            raise AccessDeniedError()
        items: list[AgentRuntimeEntryItem] = []
        with (
            self.entry.administration.repository.transaction(),
            publication_resolution_cache(),
        ):
            for configuration in self.entry.administration.repository.list_configurations(
                limit, offset
            ):
                try:
                    admitted = self.entry.require_entry(
                        configuration.id, channel, subject=subject, trace_id=trace_id
                    )
                    self.entry.require_new_admission(admitted, subject, trace_id)
                    labels: list[AgentRuntimeEntryLabel] = []
                    for reference in admitted.version.capabilities:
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
                        labels.append(
                            AgentRuntimeEntryLabel(
                                publication_id=reference.publication_id,
                                name=candidate.declaration.name,
                                kind=candidate.declaration.kind,
                            )
                        )
                except (AccessDeniedError, AgentError, PublicationError):
                    continue
                items.append(
                    AgentRuntimeEntryItem(
                        configuration_id=configuration.id,
                        configuration_revision=configuration.revision,
                        agent_id=admitted.version.agent_id,
                        name=admitted.version.configuration.name,
                        description=admitted.version.configuration.description,
                        agent_version_id=admitted.version.id,
                        agent_hash=admitted.version.integrity_hash,
                        capabilities=tuple(labels),
                    )
                )
        return tuple(items)
