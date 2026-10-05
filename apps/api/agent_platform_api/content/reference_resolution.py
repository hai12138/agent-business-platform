"""Actual platform metadata reads; no model calls, credentials or inferred egress approval."""

from hashlib import sha256
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

from .admission import KnowledgeProfiles, ResolvedKnowledgeReferences
from .configuration import ConfiguredGeneration
from .domain import ContentError, digest
from .service import ContentService


class KnowledgeReferenceResolver:
    def __init__(
        self,
        content: ContentService,
        models: ModelGovernanceService,
        egress: PostgresEgressRepository,
        profiles: KnowledgeProfiles | None = None,
    ) -> None:
        if content.repository.dsn != models.repository.dsn or content.repository.dsn != egress._dsn:
            raise ValueError("cross_database_reference_forbidden")
        self.content, self.models, self.egress = content, models, egress
        self.profiles = KnowledgeProfiles.model_validate(
            (profiles or KnowledgeProfiles()).model_dump()
        )

    def resolve(
        self,
        generation: ConfiguredGeneration,
        actor: Subject,
        trace: UUID,
    ) -> ResolvedKnowledgeReferences:
        with self.content.repository.transaction():
            config = generation.configuration
            if config.environment != "TEST":
                raise ContentError("knowledge_processing_test_only")
            engine = next(
                (r for r in self.profiles.engines if r.reference() == config.engine), None
            )
            processing = next(
                (r for r in self.profiles.processing if r.reference() == config.processing), None
            )
            if engine is None or processing is None:
                raise ContentError("knowledge_descriptor_unresolved")
            if processing.engine != config.engine or processing.embedding != config.embedding:
                raise ContentError("knowledge_descriptor_binding_conflict")
            model = self.models.get(
                "registry", config.embedding.id, actor, trace, config.embedding.revision
            )
            metadata = model.configuration
            if (
                not isinstance(metadata, ModelConfiguration)
                or model.disabled
                or metadata.environment != config.environment
                or metadata.type != "Embedding"
                or (
                    metadata.embedding_dimensions is not None
                    and metadata.embedding_dimensions != processing.dimensions
                )
                or model.revision != config.embedding.revision
                or sha256(metadata.model_dump_json().encode()).hexdigest()
                != config.embedding.sha256
            ):
                raise ContentError("embedding_reference_conflict")
            self.content.require(
                actor, "data_egress_policy", "read", config.egress.id, "TEST", trace
            )
            policy = next((p for p in self.egress.policies() if p.id == config.egress.id), None)
            if (
                policy is None
                or not policy.enabled
                or policy.scope != "platform"
                or policy.environment != "TEST"
                or policy.revision != config.egress.revision
                or digest(policy.model_dump(mode="json")) != config.egress.sha256
            ):
                raise ContentError("egress_reference_conflict")
            return ResolvedKnowledgeReferences(
                configuration_digest=generation.configuration_digest,
                engine=config.engine,
                processing=config.processing,
                embedding=config.embedding,
                egress=config.egress,
                provider=metadata.provider,
                model_id=metadata.model_id,
                endpoint_digest=sha256(metadata.endpoint.encode()).hexdigest(),
                dimensions=processing.dimensions,
            )
