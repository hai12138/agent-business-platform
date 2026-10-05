"""Configured identities reuse the existing processing journal and transition kernel."""

from datetime import datetime
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from agent_platform_api.content.admission import QualificationEvidence
from agent_platform_api.content.configuration import ConfiguredGeneration
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.processing import ProcessingConflict, ProcessingState
from agent_platform_api.events.context import event_context

from .connection import platform_connection
from .content_processing_repository import PostgresProcessingRepository
from .migrations import MIGRATION_ROOT


class AdmissionMigrationRunner:
    def __init__(self, dsn: str, root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / "0055_content_processing_targets.up.sql").read_text(encoding="utf-8")
            )

    def down(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / "0055_content_processing_targets.down.sql").read_text(encoding="utf-8")
            )


class PostgresConfiguredProcessingRepository(PostgresProcessingRepository):
    def clock(self) -> datetime:
        with platform_connection(self.dsn) as connection:
            row = connection.execute("SELECT clock_timestamp()").fetchone()
            assert row is not None
            return cast(datetime, row[0])

    def target(self, generation: UUID) -> UUID:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT id FROM platform_content.processing_target "
                "WHERE configured_generation_id=%s",
                (generation,),
            ).fetchone()
            if row is None:
                raise ContentError("configured_processing_not_registered", 404)
            return UUID(str(row[0]))

    def register_configured(
        self,
        generation: ConfiguredGeneration,
        actor: UUID,
        trace: UUID,
        key: UUID,
    ) -> ProcessingState:
        with (
            event_context(actor_id=actor, actor_kind="human", trace_id=trace),
            platform_connection(self.dsn) as connection,
        ):
            row = connection.execute(
                "SELECT id FROM platform_content.processing_target "
                "WHERE configured_generation_id=%s",
                (generation.id,),
            ).fetchone()
            if row is not None:
                return self.state(row[0])
            identity = uuid4()
            connection.execute(
                "INSERT INTO platform_content.processing_target(id,configured_generation_id) "
                "VALUES (%s,%s)",
                (identity, generation.id),
            )
            state = ProcessingState(
                intent_id=identity,
                generation_id=generation.id,
                asset_id=generation.asset_id,
                source_revision=generation.source_revision,
            )
            self._append(
                state,
                "register",
                actor,
                trace,
                key,
                digest({"generation": generation.id}),
                None,
                "applied",
            )
            return state

    def record_admission(self, state: ProcessingState, evidence: QualificationEvidence) -> None:
        payload = evidence.model_dump(mode="json")
        evidence_digest = digest(payload)
        with platform_connection(self.dsn) as connection:
            prior = connection.execute(
                "SELECT evidence_digest FROM platform_content.processing_admission "
                "WHERE evidence_id=%s LIMIT 1",
                (evidence.id,),
            ).fetchone()
            if prior is not None and prior[0] != evidence_digest:
                raise ContentError("qualification_identity_conflict")
            old = connection.execute(
                "SELECT evidence_digest FROM platform_content.processing_admission "
                "WHERE intent_id=%s AND state_revision=%s",
                (state.intent_id, state.state_revision),
            ).fetchone()
            if old is not None:
                if old[0] != evidence_digest:
                    raise ContentError("qualification_receipt_conflict")
                return
            connection.execute(
                "INSERT INTO platform_content.processing_admission "
                "(intent_id,state_revision,evidence_id,evidence_digest,evidence) "
                "VALUES (%s,%s,%s,%s,%s)",
                (
                    state.intent_id,
                    state.state_revision,
                    evidence.id,
                    evidence_digest,
                    Jsonb(payload),
                ),
            )

    def has_fixture_evidence(self, target: UUID) -> bool:
        with platform_connection(self.dsn) as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM platform_content.processing_admission "
                "WHERE intent_id=%s LIMIT 1",
                    (target,),
                ).fetchone()
                is not None
            )

    def reconciled_receipt(
        self,
        target: UUID,
        expected_revision: int,
        actor: UUID,
        key: UUID,
    ) -> ProcessingState | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT action,state FROM platform_content.processing_journal "
                "WHERE intent_id=%s AND actor_id=%s AND command_key=%s",
                (target, actor, key),
            ).fetchone()
            if row is None:
                return None
            state = ProcessingState.model_validate(row[1])
            if row[0] != "reconcile" or state.state_revision != expected_revision + 1:
                raise ProcessingConflict("processing_idempotency_conflict")
            return state
