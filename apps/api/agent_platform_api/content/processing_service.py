"""Current-authority processing governance; no queue/claim/write engine port is exposed."""

from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.content_processing_repository import (
    PostgresProcessingRepository,
)

from .processing import Observation, ProcessingConflict, ProcessingState
from .processing_contracts import CancellationReceipt, ProcessingView
from .service import ContentService


class ProcessingObserver(Protocol):
    """Read-only exact correlation; absence of proof must return unknown, not no_effect."""

    def observe(self, state: ProcessingState) -> Observation: ...


class UnavailableProcessingObserver:
    def observe(self, state: ProcessingState) -> Observation:
        raise ProcessingConflict("engine_observation_not_admitted")


class ContentProcessingService:
    def __init__(
        self,
        content: ContentService,
        repository: PostgresProcessingRepository,
        observer: ProcessingObserver | None = None,
    ) -> None:
        self.content, self.repository = content, repository
        self.observer = observer or UnavailableProcessingObserver()
        if content.repository.dsn != repository.dsn:
            raise ValueError("cross_database_processing_forbidden")

    def _authorize(self, asset: UUID, intent: UUID, actor: Subject, trace: UUID) -> None:
        record = self.content.intent(asset, intent, actor, trace)
        current = self.content.asset(asset, actor, trace)
        self.content.require(actor, "knowledge_asset", "ingest", asset, current.environment, trace)
        if current.disabled or record.generation.asset_id != asset:
            raise ProcessingConflict("processing_asset_unavailable")

    def register(
        self, asset: UUID, intent: UUID, actor: Subject, trace: UUID, key: UUID
    ) -> ProcessingState:
        with self.content.repository.transaction():
            self._authorize(asset, intent, actor, trace)
            return self.repository.register(intent, actor.id, trace, key)

    def read(self, asset: UUID, intent: UUID, actor: Subject, trace: UUID) -> ProcessingState:
        with self.content.repository.transaction():
            self.content.intent(asset, intent, actor, trace)
            return self.repository.state(intent)

    def view(
        self,
        asset: UUID,
        intent: UUID,
        actor: Subject,
        trace: UUID,
        state: ProcessingState | None = None,
    ) -> ProcessingView:
        with self.content.repository.transaction():
            capture = self.content.intent(asset, intent, actor, trace)
            current = self.content.asset(asset, actor, trace)
            state = self.repository.state(intent) if state is None else state
            if (state.asset_id, state.intent_id, state.generation_id, state.source_revision) != (
                asset,
                capture.id,
                capture.generation.id,
                capture.generation.revision,
            ):
                raise ProcessingConflict("processing_state_source_mismatch")
            return ProcessingView(
                asset_id=asset,
                intent_id=intent,
                generation_id=state.generation_id,
                source_revision=state.source_revision,
                state_revision=state.state_revision,
                state=state.state,
                attempt=state.attempt,
                cancel_requested=state.cancel_requested,
                source_matches_current=(
                    not current.disabled and current.revision == state.source_revision
                ),
            )

    def cancellation_receipt(
        self,
        asset: UUID,
        intent: UUID,
        actor: Subject,
        trace: UUID,
        key: UUID,
    ) -> CancellationReceipt:
        with self.content.repository.transaction():
            self._authorize(asset, intent, actor, trace)
            stored = self.repository.cancellation_receipt(intent, actor.id, key)
            if stored is None:
                raise ProcessingConflict("processing_receipt_not_found")
            return CancellationReceipt(
                idempotency_key=key,
                event_id=stored.event_id,
                created_at=stored.created_at,
                accepted=self.view(asset, intent, actor, trace, stored.accepted),
                current=self.view(asset, intent, actor, trace),
            )

    def cancel(
        self,
        asset: UUID,
        intent: UUID,
        expected_revision: int,
        actor: Subject,
        trace: UUID,
        key: UUID,
    ) -> ProcessingState:
        with self.content.repository.transaction():
            self._authorize(asset, intent, actor, trace)
            return self.repository.act(intent, "cancel", expected_revision, actor.id, trace, key)

    def reconcile(
        self,
        asset: UUID,
        intent: UUID,
        expected_revision: int,
        actor: Subject,
        trace: UUID,
        key: UUID,
    ) -> ProcessingState:
        require_standalone_dispatch()
        with self.content.repository.transaction():
            self._authorize(asset, intent, actor, trace)
            state = self.repository.state(intent)
            if state.state_revision != expected_revision or state.state != "pending_verification":
                raise ProcessingConflict("not_pending_verification")
        # No database transaction/security latch across external observation.
        try:
            observation = Observation.model_validate(self.observer.observe(state))
        except Exception:
            raise ProcessingConflict("processing_observation_unavailable") from None
        with self.content.repository.transaction():
            self._authorize(asset, intent, actor, trace)
            return self.repository.act(
                intent,
                "reconcile",
                expected_revision,
                actor.id,
                trace,
                key,
                observation=observation,
            )
