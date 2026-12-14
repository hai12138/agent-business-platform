"""Explicit trusted rc2 composition; construction creates no authority or external effects.

The execution context carries only a durable command locator, never evidence. Every transport
checkpoint rereads that command, its claim, qualification, current authority and exact wire
intent. Direct calls outside these command executors cannot reach the engine.
"""

import ssl
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from fastapi import FastAPI
from pydantic import SecretStr

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content_provider.authority import PlatformSecretResolver
from agent_platform_api.content_provider.g_domain import OwnerConsent, QualifiedBinding
from agent_platform_api.content_provider.g_issuer import (
    GExecutionGuard,
    GQualifiedEvidence,
    TrustedWorkloadIssuer,
)
from agent_platform_api.content_provider.g_repository import PostgresWorkloadLedger
from agent_platform_api.content_provider.g_service import (
    GWorkloadBroker,
    create_workload_broker_app,
)
from agent_platform_api.content_provider.transport import GatewayEmbeddingTransport
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.domain import (
    EngineRequest,
    KnowledgeEngineError,
    KnowledgeGeneration,
    KnowledgeSource,
)
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest
from agent_platform_api.knowledge_engine.rc2_readback import Rc2ReadbackCodec
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2HttpsTransport, LocalRc2Target
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

from .configuration import ConfiguredGeneration
from .configuration_service import ConfiguredGenerationService
from .domain import digest
from .live_commands import LiveCommandService
from .live_contracts import LiveCommandRecord, RetrieveLive
from .live_domain import LiveOperation, LiveQualification, OperationKind, Rc2Descriptor
from .live_provider import document_context, query_context
from .live_publication_domain import ProcessLive, PublicationCommand, VerifyProcess
from .live_service import LiveRc2Service
from .live_v2_service import LiveV2Service
from .live_validation import LiveExactTextValidator
from .processing import ProcessingState


@dataclass(frozen=True)
class _Execution:
    kind: Literal["command", "publication"]
    identity: UUID


def _require(condition: bool) -> None:
    if not condition:
        raise KnowledgeEngineError("rc2_committed_intent_changed")


class _BoundCommands(LiveCommandService):
    def __init__(
        self,
        live: LiveRc2Service,
        repository: PostgresPublicationRepository,
        execution: ContextVar[_Execution | None],
    ) -> None:
        super().__init__(live, repository)
        self._execution = execution

    def execute(self, identity: UUID) -> None:
        token = self._execution.set(_Execution("command", identity))
        try:
            super().execute(identity)
        finally:
            self._execution.reset(token)


class _BoundV2(LiveV2Service):
    def __init__(
        self,
        commands: LiveCommandService,
        repository: PostgresPublicationRepository,
        validation: LiveExactTextValidator,
        *,
        issuer: TrustedWorkloadIssuer,
        execution: ContextVar[_Execution | None],
    ) -> None:
        super().__init__(commands, repository, validation, issuer=issuer)
        self._execution = execution

    def execute(self, identity: UUID) -> None:
        token = self._execution.set(_Execution("publication", identity))
        try:
            super().execute(identity)
        finally:
            self._execution.reset(token)


class _CommittedCurrent:
    def __init__(
        self,
        commands: LiveCommandService,
        repository: PostgresPublicationRepository,
        issuer: TrustedWorkloadIssuer,
        target: LocalRc2Target,
        execution: ContextVar[_Execution | None],
    ) -> None:
        self.commands, self.repository, self.issuer = commands, repository, issuer
        self.live, self.target, self.execution = commands.live, target, execution

    def __call__(self, wire: Rc2WireRequest, qualification: LiveQualification) -> None:
        require_standalone_dispatch()
        locator = self.execution.get()
        _require(locator is not None)
        assert locator is not None
        with self.live.content.repository.transaction():
            value: LiveCommandRecord | PublicationCommand
            if locator.kind == "command":
                value = self.repository.command_record(locator.identity)
                _require(
                    self.repository.claimed(value.id) and self.repository.outcome(value.id) is None
                )
            else:
                value = self.repository.publication_command(locator.identity)
                _require(
                    self.repository.publication_claimed(value.id)
                    and self.repository.publication_outcome(value.id) is None
                )
            _require(value.id == locator.identity and value.qualification_id == qualification.id)
            actor = Subject(id=value.actor_id, kind=SubjectKind.HUMAN)
            with event_context(actor_id=actor.id, actor_kind="human", trace_id=value.trace_id):
                if isinstance(value, LiveCommandRecord) and isinstance(value.body, RetrieveLive):
                    self._query(wire, qualification, value, actor)
                elif isinstance(value, PublicationCommand) and isinstance(
                    value.body, (ProcessLive, VerifyProcess)
                ):
                    self._processing(wire, qualification, value, actor)
                else:
                    _require(False)

    def _qualification(
        self,
        record: ConfiguredGeneration,
        value: LiveCommandRecord | PublicationCommand,
        qualification: LiveQualification,
        actor: Subject,
    ) -> OwnerConsent:
        current = self.live._qualify(record, qualification.id, actor, value.trace_id)
        _require(current == qualification)
        material = current.material
        consent = self.issuer.repository.exact(OwnerConsent, material.issuer)
        binding = self.issuer.repository.exact(QualifiedBinding, consent.offer.binding)
        _require(
            material.profile.reference() == self.target.profile
            and material.engine_qualification == self.target.engine_qualification
            and material.egress == self.target.egress == binding.engine_egress
            and binding.engine_endpoint == self.target.endpoint
            and material.issued_at <= self.repository.clock() < material.expires_at
            and (
                consent.offer.actor_id,
                consent.offer.asset_id,
                consent.offer.generation_id,
                consent.offer.source_digest,
                consent.offer.configuration_digest,
            )
            == (
                actor.id,
                record.asset_id,
                record.id,
                record.source_digest,
                record.configuration_digest,
            )
        )
        return consent

    def _query(
        self,
        wire: Rc2WireRequest,
        qualification: LiveQualification,
        value: LiveCommandRecord,
        actor: Subject,
    ) -> None:
        body = value.body
        assert isinstance(body, RetrieveLive)
        _require(
            value.request_digest
            == digest({"asset": value.asset_id, "body": body.model_dump(mode="json")})
        )
        record, allowed = self.commands._retrieval_scope(
            value.asset_id, body.generation_id, actor, value.trace_id
        )
        _require(bool(allowed))  # Empty intersection is a local answer, never an engine request.
        consent = self._qualification(record, value, qualification, actor)
        _require(
            (
                consent.offer.purpose,
                consent.offer.command_key,
                consent.offer.request_digest,
                consent.offer.query,
            )
            == ("query_embedding", body.idempotency_key, value.request_digest, body.query)
        )
        completion = self.repository.completion(record.id)
        mappings = self.live._exact_mappings(record)
        _require(
            completion.material.generation_id == record.id
            and completion.material.source_digest == record.source_digest
            and completion.material.configuration_digest == record.configuration_digest
            and completion.material.mapping_digest
            == digest([m.model_dump(mode="json") for m in mappings])
        )
        self.live.provider.require(
            query_context(record, value.id, actor), record, qualification, actor, value.trace_id
        )
        request = EngineRequest(
            generation=KnowledgeGeneration(
                id=record.id,
                asset_id=record.asset_id,
                asset_version=record.source_revision,
                sources=tuple(
                    KnowledgeSource(id=s.id, file_id=s.file_id, sha256=s.sha256)
                    for s in record.sources
                ),
            ),
            source_ids=allowed,
            query=body.query,
            limit=body.limit,
        )
        _require(wire == self.live.codec.retrieve(request, mappings))

    def _processing(
        self,
        wire: Rc2WireRequest,
        qualification: LiveQualification,
        value: PublicationCommand,
        actor: Subject,
    ) -> None:
        body = value.body
        assert isinstance(body, (ProcessLive, VerifyProcess))
        record = self.live._authorize(value.asset_id, body.generation_id, actor, value.trace_id)
        _require(record.source_revision == body.expected_revision)
        consent = self._qualification(record, value, qualification, actor)
        state = self.repository.state(self.repository.target(record.id))
        _require(
            (state.generation_id, state.asset_id, state.source_revision)
            == (record.id, record.asset_id, record.source_revision)
            and not state.cancel_requested
            and state.attempt_id is not None
            and state.fence is not None
        )
        if isinstance(body, ProcessLive):
            _require(
                self.repository.processing_qualification(state.intent_id, state.state_revision)
                == qualification
            )
            _require(
                value.request_digest == LiveV2Service.process_digest(value.asset_id, body)
                and (
                    consent.offer.purpose,
                    consent.offer.command_key,
                    consent.offer.request_digest,
                    consent.confirmed,
                )
                == ("document_embedding", body.idempotency_key, value.request_digest, body.budget)
                and state.state == "dispatching"
                and state.lease_until is not None
                and self.repository.clock() < state.lease_until
            )
            self._write(wire, qualification, value, actor, record, state)
        else:
            _require(
                value.request_digest
                == digest({"asset": value.asset_id, "body": body.model_dump(mode="json")})
                and consent.offer.purpose == "document_embedding"
                and state.state == "pending_verification"
            )
            original = self.repository.processing_qualification(
                state.intent_id, state.state_revision, document_evidence=True
            )
            if original != qualification:
                self.live.document_evidence_origin(
                    record, original, qualification, actor, value.trace_id
                )
            self._readback(wire, qualification, value, actor, record, state)

    def _write(
        self,
        wire: Rc2WireRequest,
        qualification: LiveQualification,
        value: PublicationCommand,
        actor: Subject,
        record: ConfiguredGeneration,
        state: ProcessingState,
    ) -> None:
        assert state.attempt_id is not None
        kinds: list[tuple[OperationKind, UUID | None]] = [
            ("create_dataset", None),
            *(("upload_source", s.id) for s in record.sources),
            ("parse_documents", None),
        ]
        matches = []
        for kind, source in kinds:
            operation = self.repository.operation(state.intent_id, state.attempt_id, kind, source)
            if operation is not None and operation.request_digest == wire.digest():
                _require(operation.kind == kind and operation.source_id == source)
                matches.append(operation)
        _require(len(matches) == 1)
        operation = matches[0]
        self._operation(operation, qualification, actor, record, state)
        _require(
            operation.state_revision == state.state_revision
            and operation.trace_id == value.trace_id
            and self.repository.operation_result(operation.id) is None
        )
        handle = self.live.provider.require(
            document_context(record, state, actor), record, qualification, actor, value.trace_id
        )
        expected, _ = self.live._prepare(
            record,
            state,
            qualification,
            operation.kind,
            operation.source_id,
            actor,
            value.trace_id,
            handle,
        )
        _require(wire == expected)

    @staticmethod
    def _operation(
        operation: LiveOperation,
        qualification: LiveQualification,
        actor: Subject,
        record: ConfiguredGeneration,
        state: ProcessingState,
    ) -> None:
        _require(
            (
                operation.target_id,
                operation.generation_id,
                operation.attempt_id,
                operation.fence,
                operation.qualification,
                operation.actor_id,
            )
            == (
                state.intent_id,
                record.id,
                state.attempt_id,
                state.fence,
                qualification.reference(),
                actor.id,
            )
        )

    def _readback(
        self,
        wire: Rc2WireRequest,
        qualification: LiveQualification,
        value: PublicationCommand,
        actor: Subject,
        record: ConfiguredGeneration,
        state: ProcessingState,
    ) -> None:
        assert state.attempt_id is not None
        parse = self.repository.operation(
            state.intent_id, state.attempt_id, "parse_documents", None
        )
        _require(parse is not None)
        assert parse is not None
        original = qualification
        if parse.qualification != qualification.reference():
            original = self.repository.qualification_for_document_evidence(parse.qualification.id)
            _require(original.reference() == parse.qualification)
            self.live.document_evidence_origin(
                record, original, qualification, actor, value.trace_id
            )
        self._operation(parse, original, actor, record, state)
        result = self.repository.operation_result(parse.id)
        _require(
            parse.kind == "parse_documents"
            and parse.source_id is None
            and parse.state_revision < state.state_revision
            and result is not None
            and result.operation_id == parse.id
            and result.disposition == "acknowledged"
        )
        self.live.provider.require(
            document_context(record, parse, actor),
            record,
            qualification,
            actor,
            value.trace_id,
            completed=True,
        )
        expected = [Rc2ReadbackCodec().request(m) for m in self.live._exact_mappings(record)]
        _require(sum(wire == item for item in expected) == 1)


@dataclass(frozen=True)
class LiveRc2Composition:
    live: LiveRc2Service
    commands: LiveCommandService
    publication: LiveV2Service
    issuer: TrustedWorkloadIssuer
    broker: GWorkloadBroker
    broker_app: FastAPI


def compose_live_rc2(
    *,
    configurations: ConfiguredGenerationService,
    models: ModelGovernanceService,
    credentials: ModelCredentialService,
    egress: PostgresEgressRepository,
    repository: PostgresPublicationRepository,
    ledger: PostgresWorkloadLedger,
    profiles: tuple[Rc2Descriptor, ...],
    target: LocalRc2Target,
    resolve_engine_token: Callable[[LiveQualification], SecretStr],
    tls_context: ssl.SSLContext,
) -> LiveRc2Composition:
    """Build inert services for an explicit deployment; callers mount/start them separately.

    All operator qualifications, configuration, budget consents and engine workload bindings
    must already exist and remain current. This factory does not create or import any of them.
    """
    if repository.dsn != ledger.dsn or sum(p.reference() == target.profile for p in profiles) != 1:
        raise ValueError("invalid_live_rc2_composition")
    issuer = TrustedWorkloadIssuer(
        configurations, models, credentials, egress, ledger, profiles=profiles
    )
    broker = GWorkloadBroker(
        ledger,
        authority=issuer,
        credentials=PlatformSecretResolver(credentials),
        transport=GatewayEmbeddingTransport(),
    )
    live = LiveRc2Service(
        configurations,
        repository,
        evidence=GQualifiedEvidence(issuer),
        provider=GExecutionGuard(broker),
    )
    validation = LiveExactTextValidator(live, broker, repository)
    live.validation = validation
    execution: ContextVar[_Execution | None] = ContextVar("committed_rc2_execution", default=None)
    commands = _BoundCommands(live, repository, execution)
    publication = _BoundV2(commands, repository, validation, issuer=issuer, execution=execution)
    current = _CommittedCurrent(commands, repository, issuer, target, execution)
    live.transport = LocalRc2HttpsTransport(
        target, current, resolve_engine_token, context=tls_context
    )
    return LiveRc2Composition(
        live, commands, publication, issuer, broker, create_workload_broker_app(broker)
    )
