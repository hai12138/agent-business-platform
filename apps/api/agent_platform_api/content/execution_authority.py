"""Current normal execution authority over existing platform facts, without old F/G windows."""

from typing import Protocol
from uuid import UUID

from pydantic import Field, SecretStr, model_validator

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.egress import Classification, EgressService, TestEgressRequest
from agent_platform_api.content_provider.domain import sha
from agent_platform_api.knowledge_engine.normal_rc2 import projection_filename
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

from .configuration import ConfiguredGeneration, ExactConfigurationReference
from .configuration_service import ConfiguredGenerationService
from .domain import digest
from .execution_domain import (
    EmbeddingConfiguration,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
    SpendLimit,
    Value,
)
from .execution_repository import PostgresKnowledgeExecution
from .execution_sources import SourceMappingError, attribute_chunks
from .extraction import DocumentText, extract_document


def normal_wire_model(model: EmbeddingConfiguration) -> str:
    return "platform-knowledge-" + digest(model.model_dump(mode="json"))


class InstalledKnowledgeExecution(Value):
    """Operator-loaded exact configuration, not supplied by a browser command."""

    engine_id: UUID
    engine: ExactConfigurationReference
    processing: ExactConfigurationReference
    engine_egress: ExactConfigurationReference
    provider_egress: ExactConfigurationReference
    engine_destination: UUID
    provider_destination: UUID
    model: EmbeddingConfiguration
    wire_model: str = Field(min_length=1, max_length=200)
    tenant_model: str = Field(pattern=r"^[A-Za-z0-9_-]{1,128}$")
    tenant_model_display: str | None = Field(default=None, min_length=1, max_length=300)
    ceiling: SpendLimit
    classification: Classification = "Internal"

    @model_validator(mode="after")
    def distinct_wire_binding(self) -> "InstalledKnowledgeExecution":
        if self.wire_model != normal_wire_model(self.model):
            raise ValueError("knowledge_wire_binding_mismatch")
        return self


class PublicationAuthority(Protocol):
    def require(self, command: ExecutionCommand) -> None:
        """Exact completed publication/generation and current caller read authority."""
        ...


class NormalExecutionAuthority:
    def __init__(
        self,
        configurations: ConfiguredGenerationService,
        models: ModelGovernanceService,
        credentials: ModelCredentialService,
        egress: PostgresEgressRepository,
        repository: PostgresKnowledgeExecution,
        installed: InstalledKnowledgeExecution,
        publications: PublicationAuthority,
    ) -> None:
        if any(
            value != repository.dsn
            for value in (
                configurations.repository.dsn,
                models.repository.dsn,
                getattr(credentials.repository, "dsn", None),
                egress._dsn,
            )
        ):
            raise ValueError("cross_database_knowledge_execution")
        self.configurations, self.content = configurations, configurations.content
        self.models, self.credentials, self.egress = models, credentials, egress
        self.repository, self.installed, self.publications = repository, installed, publications

    @staticmethod
    def actor(identity: UUID) -> Subject:
        return Subject(kind=SubjectKind.HUMAN, id=identity)

    def generation(self, command: ExecutionCommand) -> ConfiguredGeneration:
        actor, trace = self.actor(command.actor_id), command.trace_id
        generation = self.configurations.repository.generation(command.generation_id)
        source = self.content.asset(command.asset_id, actor, trace, command.source_revision)
        # Current disable/revision metadata matters; files added by an unrelated new draft do not
        # become prerequisites for reading the pinned published source.
        current = self.content.repository.asset(command.asset_id)
        binding = self.installed
        if (
            current.disabled
            or generation.asset_id != command.asset_id
            or source.disabled
            or current.environment != "TEST"
            or command.engine_id != binding.engine_id
            or (command.kind == "process" and current.revision != command.source_revision)
            or (
                generation.source_revision,
                generation.source_digest,
                generation.configuration_digest,
            )
            != (command.source_revision, command.source_digest, command.configuration_digest)
            or source.sources != generation.sources
            or (
                generation.configuration.engine,
                generation.configuration.processing,
                generation.configuration.embedding,
                generation.configuration.egress.id,
            )
            != (
                binding.engine,
                binding.processing,
                binding.model.model,
                binding.engine_egress.id,
            )
        ):
            raise ExecutionError("knowledge_execution_context_changed")
        self.configurations.catalog.resolve(generation.configuration.reference())
        self.content.require(
            actor,
            "knowledge_asset",
            "ingest" if command.kind == "process" else "retrieve",
            command.asset_id,
            "TEST",
            trace,
        )
        return generation

    def _model(self, budget: ExecutionBudget) -> None:
        owner, trace = self.actor(budget.owner_id), budget.trace_id
        expected = budget.model
        self.content.human(owner)
        model = self.models.get("registry", expected.model.id, owner, trace)
        configuration = model.configuration
        if (
            expected != self.installed.model
            or not isinstance(configuration, ModelConfiguration)
            or model.disabled
            or model.revision != expected.model.revision
            or configuration.type != "Embedding"
            or configuration.environment != "TEST"
            or sha(configuration.model_dump_json().encode()) != expected.model.sha256
            or (configuration.provider, configuration.model_id, configuration.endpoint)
            != (expected.provider, expected.upstream_model, expected.endpoint)
            or configuration.embedding_dimensions not in (None, expected.dimensions)
        ):
            raise ExecutionError("knowledge_model_changed")
        self.credentials.use_binding(
            model.id, model.revision, expected.credential_generation, owner, trace
        )

    def require(self, command: ExecutionCommand, budget: ExecutionBudget) -> dict[str, int]:
        """Raises on any context change; returns the egress policy revisions actually used."""
        try:
            return self._require(command, budget)
        except ExecutionError:
            raise
        except Exception:
            raise ExecutionError("knowledge_current_authority_denied") from None

    def _may_use_budget(self, budget: ExecutionBudget, command: ExecutionCommand) -> bool:
        """Owner, shared audience, or an installation administrator (Human decision 2026-11-19)."""
        if budget.owner_id == command.actor_id or budget.audience == "authorized_knowledge_readers":
            return True
        try:
            self.content.require(
                self.actor(command.actor_id),
                "installation_admin",
                "access",
                None,
                "TEST",
                command.trace_id,
            )
        except AccessDeniedError:
            return False
        return True

    def _require(self, command: ExecutionCommand, budget: ExecutionBudget) -> dict[str, int]:
        now = self.repository.now()
        if (
            not budget.created_at <= now < budget.expires_at
            or budget.classification != self.installed.classification
            or (budget.id, budget.generation_id, budget.configuration_digest, budget.kind)
            != (
                command.budget_id,
                command.generation_id,
                command.configuration_digest,
                command.kind,
            )
            or not self._may_use_budget(budget, command)
            or not budget.limit.within(self.installed.ceiling)
        ):
            raise ExecutionError("knowledge_budget_context")
        self.generation(command)
        if command.kind == "retrieve":
            self.publications.require(command)
        self._model(budget)
        policies = self.egress.policies()
        owner, trace = self.actor(budget.owner_id), command.trace_id
        used: dict[str, int] = {}
        # Follow the current policy by id: the installed revision/sha stay as installation evidence,
        # but every execution needs the current decision to allow both destinations.
        for role, reference, destination in (
            ("engine", self.installed.engine_egress, self.installed.engine_destination),
            ("provider", self.installed.provider_egress, self.installed.provider_destination),
        ):
            self.content.require(owner, "data_egress_policy", "read", reference.id, "TEST", trace)
            policy = next((value for value in policies if value.id == reference.id), None)
            if (
                policy is None
                or not EgressService()
                .decide_test(
                    TestEgressRequest(
                        destination_id=destination,
                        classifications=(self.installed.classification,),
                    ),
                    policies,
                )
                .allowed
            ):
                raise ExecutionError("knowledge_egress_changed")
            used[role] = policy.revision
        return used

    def sources(self, command: ExecutionCommand) -> tuple[DocumentText, ...]:
        generation = self.generation(command)
        actor = self.actor(command.actor_id)
        documents = []
        for source in generation.sources:
            file, raw = self.content.download(source.file_id, actor, command.trace_id)
            if file.sha256 != source.sha256 or file.environment != "TEST":
                raise ExecutionError("knowledge_source_changed")
            documents.append(extract_document(file, raw))
        return tuple(documents)

    def inputs(self, command: ExecutionCommand, inputs: tuple[str, ...]) -> None:
        if command.kind == "retrieve":
            if inputs != (command.query,):
                raise ExecutionError("knowledge_input_not_attributed")
            return
        documents = self.sources(command)
        names = {projection_filename(document.file_id) for document in documents}
        for text in inputs:
            if text in names:
                continue
            for document in documents:
                try:
                    attribute_chunks(document, (text,))
                    break
                except SourceMappingError:
                    continue
            else:
                raise ExecutionError("knowledge_input_not_attributed")

    def secret(self, budget: ExecutionBudget) -> SecretStr:
        self._model(budget)
        return self.credentials.resolve_for_use(
            budget.model.model.id,
            budget.model.model.revision,
            budget.model.credential_generation,
            self.actor(budget.owner_id),
            budget.trace_id,
        )
