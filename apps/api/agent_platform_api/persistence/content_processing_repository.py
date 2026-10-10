"""Trusted additive journal; callers own admission/authority, never an execution queue."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.content.domain import digest
from agent_platform_api.content.processing import (
    Action,
    Observation,
    ProcessingConflict,
    ProcessingState,
    transition,
)
from agent_platform_api.events.context import event_context

from .connection import platform_connection
from .content_repository import PostgresContentRepository
from .migrations import MIGRATION_ROOT


@dataclass(frozen=True)
class StoredCancellation:
    accepted: ProcessingState
    event_id: UUID
    created_at: datetime


class ProcessingMigrationRunner:
    """Explicit additive migration; never called by startup or the old content runner."""

    def __init__(self, dsn: str, root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute((self.root / "0053_content_processing_journal.up.sql").read_text())

    def down(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute((self.root / "0053_content_processing_journal.down.sql").read_text())


class PostgresProcessingRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.content = PostgresContentRepository(dsn)

    def cancellation_receipt(
        self, intent: UUID, actor: UUID, key: UUID
    ) -> StoredCancellation | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT state,event_id,created_at FROM platform_content.processing_journal "
                "WHERE intent_id=%s AND actor_id=%s AND command_key=%s AND action='cancel'",
                (intent, actor, key),
            ).fetchone()
        return (
            StoredCancellation(ProcessingState.model_validate(row[0]), row[1], row[2])
            if row
            else None
        )

    def state(self, intent: UUID) -> ProcessingState:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT state FROM platform_content.processing_journal "
                "WHERE intent_id=%s ORDER BY state_revision DESC LIMIT 1",
                (intent,),
            ).fetchone()
        if row is None:
            raise ProcessingConflict("processing_not_registered")
        return ProcessingState.model_validate(row[0])

    def register(self, intent: UUID, actor: UUID, trace: UUID, key: UUID) -> ProcessingState:
        with (
            event_context(actor_id=actor, actor_kind="human", trace_id=trace),
            platform_connection(self.dsn, row_factory=dict_row) as connection,
        ):
            row = connection.execute(
                "SELECT id AS intent_id,generation_id,asset_id,revision AS source_revision "
                "FROM platform_content.intent WHERE id=%s",
                (intent,),
            ).fetchone()
            if row is None:
                raise ProcessingConflict("intent_not_found")
            old = connection.execute(
                "SELECT state FROM platform_content.processing_journal WHERE intent_id=%s "
                "ORDER BY state_revision DESC LIMIT 1",
                (intent,),
            ).fetchone()
            if old is not None:
                return ProcessingState.model_validate(old["state"])
            state = ProcessingState.model_validate(row)
            self._append(
                state, "register", actor, trace, key, digest({"intent": intent}), None, "applied"
            )
            return state

    def act(
        self,
        intent: UUID,
        action: Action,
        expected_revision: int,
        actor: UUID,
        trace: UUID,
        key: UUID,
        *,
        observation: Observation | None = None,
        lease_seconds: int = 60,
    ) -> ProcessingState:
        request_digest = digest(
            {
                "action": action,
                "revision": expected_revision,
                "observation": observation.model_dump(mode="json") if observation else None,
                "lease_seconds": lease_seconds,
            }
        )
        with (
            event_context(actor_id=actor, actor_kind="human", trace_id=trace),
            platform_connection(self.dsn, row_factory=dict_row) as connection,
        ):
            old = connection.execute(
                "SELECT state,request_digest FROM platform_content.processing_journal "
                "WHERE intent_id=%s AND actor_id=%s AND command_key=%s",
                (intent, actor, key),
            ).fetchone()
            if old is not None:
                if old["request_digest"] != request_digest:
                    raise ProcessingConflict("processing_idempotency_conflict")
                return ProcessingState.model_validate(old["state"])
            current = self.state(intent)
            if current.state_revision != expected_revision:
                raise ProcessingConflict("processing_revision_conflict")
            if observation is not None:
                known = connection.execute(
                    "SELECT 1 FROM platform_content.processing_journal WHERE intent_id=%s "
                    "AND state->>'attempt_id'=%s AND state->>'fence'=%s LIMIT 1",
                    (intent, str(observation.attempt_id), str(observation.fence)),
                ).fetchone()
                if known is None:
                    raise ProcessingConflict("unknown_attempt_correlation")
            clock = connection.execute("SELECT clock_timestamp() AS now").fetchone()
            assert clock is not None
            updated, disposition = transition(
                current, action, clock["now"], lease_seconds=lease_seconds, observation=observation
            )
            self._append(
                updated, action, actor, trace, key, request_digest, observation, disposition
            )
            return updated

    def _append(
        self,
        state: ProcessingState,
        action: str,
        actor: UUID,
        trace: UUID,
        key: UUID,
        request_digest: str,
        observation: Observation | None,
        disposition: str,
    ) -> None:
        event = self.content.event("knowledge_processing." + action, state.asset_id, actor, trace)
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_content.processing_journal "
                "(intent_id,state_revision,action,state,observation,disposition,actor_id,"
                "trace_id,command_key,request_digest,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    state.intent_id,
                    state.state_revision,
                    action,
                    Jsonb(state.model_dump(mode="json")),
                    Jsonb(observation.model_dump(mode="json")) if observation else None,
                    disposition,
                    actor,
                    trace,
                    key,
                    request_digest,
                    event,
                ),
            )
