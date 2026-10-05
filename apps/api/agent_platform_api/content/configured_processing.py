"""Configured targets reuse existing governance; no external execution transport."""

from typing import Literal
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.model_governance.domain import MetadataError
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_admission_repository import (
    PostgresConfiguredProcessingRepository,
)

from .admission import (
    AdmissionPreflight,
    ConfiguredProcessingStatus,
    QualificationEvidence,
    QualificationSource,
    UnavailableQualificationSource,
    validate_qualification,
)
from .configuration import ConfiguredGeneration
from .configuration_service import ConfiguredGenerationService
from .domain import ContentError
from .processing import Action, Observation, ProcessingConflict, ProcessingState
from .processing_service import ProcessingObserver, UnavailableProcessingObserver
from .reference_resolution import KnowledgeReferenceResolver

GovernedAction = Literal["queue", "claim", "expire", "cancel", "observe"]


class ConfiguredProcessingService:
    def __init__(
        self,
        configurations: ConfiguredGenerationService,
        references: KnowledgeReferenceResolver,
        repository: PostgresConfiguredProcessingRepository,
        *,
        qualification_source: QualificationSource | None = None,
        observer: ProcessingObserver | None = None,
    ) -> None:
        if (
            repository.dsn != configurations.content.repository.dsn
            or references.content is not configurations.content
        ):
            raise ValueError("cross_boundary_processing_forbidden")
        self.configurations, self.references, self.repository = (
            configurations,
            references,
            repository,
        )
        self.content = configurations.content
        self.qualification_source = qualification_source or UnavailableQualificationSource()
        self.observer = observer or UnavailableProcessingObserver()

    def _authorize(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID
    ) -> ConfiguredGeneration:
        record = self.configurations.read(asset, generation, actor, trace)
        current = self.content.asset(asset, actor, trace)
        self.content.require(actor, "knowledge_asset", "ingest", asset, current.environment, trace)
        if current.disabled:
            raise ContentError("knowledge_asset_disabled")
        return record

    def _qualify(
        self, record: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> QualificationEvidence:
        current = self.content.asset(record.asset_id, actor, trace)
        if current.revision != record.source_revision:
            raise ContentError("configured_generation_stale")
        self.configurations.catalog.resolve(record.configuration.reference())
        references = self.references.resolve(record, actor, trace)
        try:
            evidence = self.qualification_source.read(record.id)
            return validate_qualification(record, references, evidence, self.repository.clock())
        except ContentError:
            raise
        except ValueError:
            raise ContentError("invalid_qualification_contract") from None
        except Exception:
            raise ContentError("qualification_source_unavailable") from None

    def preflight(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID
    ) -> AdmissionPreflight:
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            resolved = False
            try:
                current = self.content.asset(asset, actor, trace)
                if current.revision != record.source_revision:
                    raise ContentError("configured_generation_stale")
                self.configurations.catalog.resolve(record.configuration.reference())
                self.references.resolve(record, actor, trace)
                resolved = True
                self._qualify(record, actor, trace)
            except ContentError as error:
                return AdmissionPreflight(
                    generation_id=generation, references_resolved=resolved, blockers=(error.code,)
                )
            except MetadataError:
                return AdmissionPreflight(
                    generation_id=generation,
                    references_resolved=False,
                    blockers=("embedding_reference_unavailable",),
                )
            return AdmissionPreflight(
                generation_id=generation,
                references_resolved=True,
                governance_permitted=True,
                evidence_provenance="contract_fixture",
                blockers=("contract_fixture_only", "execution_transport_unavailable"),
            )

    def register(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID, key: UUID
    ) -> ConfiguredProcessingStatus:
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            self.repository.register_configured(record, actor.id, trace, key)
            return self.read(asset, generation, actor, trace)

    def read(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID
    ) -> ConfiguredProcessingStatus:
        with self.content.repository.transaction():
            self.configurations.read(asset, generation, actor, trace)
            target = self.repository.target(generation)
            return ConfiguredProcessingStatus(
                processing=self.repository.state(target),
                evidence_provenance="contract_fixture"
                if self.repository.has_fixture_evidence(target)
                else "unavailable",
            )

    def _act(
        self,
        record: ConfiguredGeneration,
        action: Action,
        expected_revision: int,
        actor: Subject,
        trace: UUID,
        key: UUID,
        observation: Observation | None,
        lease_seconds: int,
    ) -> ProcessingState:
        evidence = (
            self._qualify(record, actor, trace)
            if action in ("queue", "claim", "observe", "reconcile")
            else None
        )
        result = self.repository.act(
            self.repository.target(record.id),
            action,
            expected_revision,
            actor.id,
            trace,
            key,
            observation=observation,
            lease_seconds=lease_seconds,
        )
        if evidence is not None:
            self.repository.record_admission(result, evidence)
        return result

    def command(
        self,
        asset: UUID,
        generation: UUID,
        action: GovernedAction,
        expected_revision: int,
        actor: Subject,
        trace: UUID,
        key: UUID,
        *,
        observation: Observation | None = None,
        lease_seconds: int = 60,
    ) -> ConfiguredProcessingStatus:
        if action not in ("queue", "claim", "expire", "cancel", "observe") or (
            action != "observe" and observation is not None
        ):
            raise ContentError("invalid_configured_processing_command")
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            result = self._act(
                record, action, expected_revision, actor, trace, key, observation, lease_seconds
            )
            return self._status(result)

    def reconcile(
        self,
        asset: UUID,
        generation: UUID,
        expected_revision: int,
        actor: Subject,
        trace: UUID,
        key: UUID,
    ) -> ConfiguredProcessingStatus:
        require_standalone_dispatch()
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            self._qualify(record, actor, trace)
            target = self.repository.target(generation)
            accepted = self.repository.reconciled_receipt(target, expected_revision, actor.id, key)
            if accepted is not None:
                return self._status(accepted)
            state = self.repository.state(target)
            if state.state_revision != expected_revision or state.state != "pending_verification":
                raise ProcessingConflict("not_pending_verification")
        try:
            observation = Observation.model_validate(self.observer.observe(state))
        except Exception:
            raise ProcessingConflict("processing_observation_unavailable") from None
        with self.content.repository.transaction():
            record = self._authorize(asset, generation, actor, trace)
            result = self._act(
                record, "reconcile", expected_revision, actor, trace, key, observation, 60
            )
            return self._status(result)

    def _status(self, state: ProcessingState) -> ConfiguredProcessingStatus:
        return ConfiguredProcessingStatus(
            processing=state,
            evidence_provenance="contract_fixture"
            if self.repository.has_fixture_evidence(state.intent_id)
            else "unavailable",
        )
