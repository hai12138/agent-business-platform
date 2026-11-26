"""Hidden, limit-free policy revisions that let an agent select a registered model directly.

Admission rows and the frozen-version guards still record a policy revision, so choosing a model
materializes one agent-scope policy (and a shared platform parent) per registered model. They
carry no limits, never appear as a user concept, and are created on demand.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

from .domain import (
    Limits,
    MetadataError,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)
from .service import DIRECT_MODEL_PREFIX as PREFIX

PAGE = 100


class DirectModelPolicies:
    def __init__(self, repository: PostgresModelGovernanceRepository) -> None:
        self.repository = repository

    def _scan(self) -> list[tuple[UUID, MetadataRecord]]:
        rows: list[tuple[UUID, MetadataRecord]] = []
        offset = 0
        while True:
            ids = self.repository.ids("policy", PAGE, offset)
            rows.extend((identity, self.repository.get("policy", identity)) for identity in ids)
            if len(ids) < PAGE:
                return rows
            offset += PAGE

    def _find(self, name: str) -> ResourceReference | None:
        for identity, record in self._scan():
            config = record.configuration
            if (
                isinstance(config, PolicyConfiguration)
                and config.name == name
                and not record.disabled
            ):
                return ResourceReference(
                    resource_id=identity, version=str(record.selected_revision)
                )
        return None

    def _parent(
        self, source: ModelConfiguration, data_location: Literal["local", "cloud"], actor: UUID
    ) -> ResourceReference:
        """The platform agent-runtime policy (one is allowed per environment), created if absent."""
        for identity, record in self._scan():
            config = record.configuration
            if (
                isinstance(config, PolicyConfiguration)
                and config.scope == "platform"
                and config.pool == "agent_runtime"
                and config.environment == source.environment
                and not record.disabled
            ):
                if config.data_location != data_location:
                    raise MetadataError("model_reference_unavailable")
                return ResourceReference(
                    resource_id=identity, version=str(record.selected_revision)
                )
        saved = self.repository.save(
            "policy",
            PolicyConfiguration(
                name=f"{PREFIX}platform",
                scope="platform",
                pool="agent_runtime",
                environment=source.environment,
                bindings={},
                limits=Limits(),
                data_location=data_location,
                cloud_fallback=False,
            ),
            actor,
            uuid4(),
            "direct model parent",
        )
        return ResourceReference(resource_id=saved.id, version=str(saved.selected_revision))

    def ensure(self, model: ResourceReference, agent_id: UUID, actor: UUID) -> ResourceReference:
        """The agent-scope direct policy reference for this exact registry model revision."""
        if not model.version.isdecimal():
            raise MetadataError("model_reference_unavailable")
        record = self.repository.get("registry", model.resource_id, int(model.version))
        source = record.configuration
        if (
            not isinstance(source, ModelConfiguration)
            or record.disabled
            or source.type != "Chat"
            or record.revision != record.selected_revision
        ):
            raise MetadataError("model_reference_unavailable")
        tag = f"{model.resource_id}:{model.version}"
        trace = uuid4()
        data_location: Literal["local", "cloud"] = (
            "local" if source.location == "local" else "cloud"
        )
        parent = self._parent(source, data_location, actor)
        name = f"{PREFIX}agent:{agent_id}:{tag}"
        existing = self._find(name)
        if existing is not None:
            return existing
        saved = self.repository.save(
            "policy",
            PolicyConfiguration(
                name=name,
                scope="agent",
                pool="agent_runtime",
                environment=source.environment,
                agent_id=agent_id,
                parent_policy=parent,
                bindings={"fast": model},
                limits=Limits(),
                data_location=data_location,
                cloud_fallback=False,
            ),
            actor,
            trace,
            "direct model agent policy",
        )
        return ResourceReference(resource_id=saved.id, version=str(saved.selected_revision))
