"""Local unresolved references; no credential, endpoint, engine or admission authority."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition

from .domain import ContentError, Environment, SourceRecord, digest


class ExactConfigurationReference(Definition):
    id: UUID
    revision: int = Field(ge=1, strict=True)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class LocalKnowledgeConfiguration(Definition):
    id: UUID
    revision: int = Field(ge=1, strict=True)
    environment: Environment
    engine: ExactConfigurationReference
    processing: ExactConfigurationReference
    embedding: ExactConfigurationReference
    egress: ExactConfigurationReference

    def reference(self) -> ExactConfigurationReference:
        return ExactConfigurationReference(
            id=self.id, revision=self.revision, sha256=digest(self.model_dump(mode="json"))
        )


class LocalKnowledgeCatalog:
    def __init__(self, configurations: tuple[LocalKnowledgeConfiguration, ...] = ()) -> None:
        if type(configurations) is not tuple or len(configurations) > 32:
            raise ValueError("invalid_local_configuration_catalog")
        self._configurations = tuple(
            LocalKnowledgeConfiguration.model_validate(item.model_dump()) for item in configurations
        )
        identities = {(item.id, item.revision) for item in self._configurations}
        if len(identities) != len(self._configurations):
            raise ValueError("duplicate_local_configuration")

    def resolve(self, reference: ExactConfigurationReference) -> LocalKnowledgeConfiguration:
        reference = ExactConfigurationReference.model_validate(reference.model_dump())
        for item in self._configurations:
            if item.id == reference.id and item.revision == reference.revision:
                if item.reference() != reference:
                    raise ContentError("knowledge_configuration_digest_conflict")
                return item
        raise ContentError("knowledge_configuration_unavailable")

    def entries(self, environment: Environment) -> tuple[LocalKnowledgeConfiguration, ...]:
        return tuple(item for item in self._configurations if item.environment == environment)


class CaptureConfiguredGeneration(Definition):
    expected_revision: int = Field(ge=1, strict=True)
    configuration: ExactConfigurationReference
    idempotency_key: UUID


class ConfiguredGeneration(Definition):
    id: UUID
    asset_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    sources: tuple[SourceRecord, ...] = Field(min_length=1, max_length=20)
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    configuration: LocalKnowledgeConfiguration
    configuration_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    actor_id: UUID
    trace_id: UUID
    idempotency_key: UUID
    request_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    event_id: UUID
    created_at: datetime
    state: Literal["blocked"] = "blocked"
    attempt: Literal[0] = 0
    published: Literal[False] = False
    runtime_eligible: Literal[False] = False


class ConfigurationAdmission(Definition):
    generation_id: UUID
    allowed: Literal[False] = False
    blockers: tuple[str, ...] = (
        "configuration_references_unverified",
        "engine_not_admitted",
        "embedding_not_admitted",
        "egress_not_admitted",
        "processing_transport_unavailable",
    )
