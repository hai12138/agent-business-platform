"""Immutable explicit command/claim/outcome facts; no scanning, retry, startup DDL or authority."""

from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.live_contracts import LiveCommandReceipt, LiveCommandRecord
from agent_platform_api.content.live_domain import LivePublication

from .connection import platform_connection
from .content_live_process_recovery import process_entry_not_committed
from .content_live_repository import PostgresLiveContentRepository


class PostgresLiveCommandRepository(PostgresLiveContentRepository):
    def command_record(self, identity: UUID) -> LiveCommandRecord:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_command WHERE id=%s", (identity,)
            ).fetchone()
        if row is None:
            raise ContentError("live_command_not_found", 404)
        return LiveCommandRecord.model_validate(row[0])

    def command_by_key(self, asset: UUID, actor: UUID, key: UUID) -> LiveCommandRecord | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_command WHERE asset_id=%s "
                "AND actor_id=%s AND command_key=%s",
                (asset, actor, key),
            ).fetchone()
        return LiveCommandRecord.model_validate(row[0]) if row else None

    def require_no_publication_key(self, asset: UUID, actor: UUID, key: UUID) -> None:
        """Keep one actor/asset/key meaning across protocols; /1 works without G tables."""
        with platform_connection(self.dsn) as c:
            if c.execute(
                "SELECT to_regclass('platform_content.live_publication_command')"
            ).fetchone() == (None,):
                return
            if c.execute(
                "SELECT 1 FROM platform_content.live_publication_command WHERE asset_id=%s "
                "AND actor_id=%s AND command_key=%s",
                (asset, actor, key),
            ).fetchone() is not None:
                raise ContentError("live_command_idempotency_conflict")

    def save_command(self, value: LiveCommandRecord) -> None:
        with platform_connection(self.dsn) as c:
            event = self.content.event(
                "knowledge_live.command", value.asset_id, value.actor_id, value.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_command "
                "(id,asset_id,generation_id,actor_id,trace_id,operation,command_key,"
                "request_digest,qualification_id,payload,created_at,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.asset_id,
                    value.body.generation_id,
                    value.actor_id,
                    value.trace_id,
                    value.body.operation,
                    value.body.idempotency_key,
                    value.request_digest,
                    value.qualification_id,
                    Jsonb(value.model_dump(mode="json")),
                    value.created_at,
                    event,
                ),
            )

    def claim(self, value: LiveCommandRecord) -> bool:
        with platform_connection(self.dsn) as c:
            if self.claimed(value.id):
                return False
            event = self.content.event(
                "knowledge_live.command_claim", value.asset_id, value.actor_id, value.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_command_claim(command_id,event_id) "
                "VALUES (%s,%s)",
                (value.id, event),
            )
        return True

    def claimed(self, identity: UUID) -> bool:
        with platform_connection(self.dsn) as c:
            return (
                c.execute(
                    "SELECT 1 FROM platform_content.live_command_claim WHERE command_id=%s",
                    (identity,),
                ).fetchone()
                is not None
            )

    def outcome(self, identity: UUID) -> LiveCommandReceipt | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_command_result WHERE command_id=%s",
                (identity,),
            ).fetchone()
        return LiveCommandReceipt.model_validate(row[0]) if row else None

    def save_outcome(self, value: LiveCommandRecord, receipt: LiveCommandReceipt) -> None:
        receipt = LiveCommandReceipt.model_validate(receipt.model_dump())
        if (
            receipt.id,
            receipt.asset_id,
            receipt.generation_id,
            receipt.operation,
            receipt.idempotency_key,
        ) != (
            value.id,
            value.asset_id,
            value.body.generation_id,
            value.body.operation,
            value.body.idempotency_key,
        ):
            raise ContentError("live_command_result_conflict")
        with platform_connection(self.dsn) as c:
            old = self.outcome(value.id)
            if old is not None:
                if old != receipt:
                    raise ContentError("live_command_result_conflict")
                return
            event = self.content.event(
                "knowledge_live.command_result", value.asset_id, value.actor_id, value.trace_id
            )
            c.execute(
                "INSERT INTO platform_content.live_command_result(command_id,payload,event_id) "
                "VALUES (%s,%s,%s)",
                (value.id, Jsonb(receipt.model_dump(mode="json")), event),
            )

    def current_publication(self, asset: UUID, revision: int) -> LivePublication | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content.live_publication "
                "WHERE asset_id=%s AND source_revision=%s",
                (asset, revision),
            ).fetchone()
        return LivePublication.model_validate(row[0]) if row else None

    def generation_ids(self, asset: UUID, revision: int) -> tuple[UUID, ...]:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT id FROM platform_content.configured_generation "
                "WHERE asset_id=%s AND source_revision=%s ORDER BY id LIMIT 33",
                (asset, revision),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def require_no_pending(self, asset: UUID, actor: UUID) -> None:
        """One unknown write locks both protocol versions, with the security latch held."""
        with platform_connection(self.dsn) as c:
            for command, result in (
                ("live_command", "live_command_result"),
                ("live_publication_command", "live_publication_result"),
            ):
                exists = c.execute(
                    "SELECT to_regclass(%s)", ("platform_content." + command,)
                ).fetchone()
                if exists == (None,):
                    continue
                rows = c.execute(
                    "SELECT c.id FROM platform_content." + command
                    + " c LEFT JOIN platform_content." + result
                    + " r ON r.command_id=c.id WHERE c.asset_id=%s AND c.actor_id=%s AND "
                    "(r.command_id IS NULL OR r.payload->>'status'='pending_verification')",
                    (asset, actor),
                ).fetchall()
                for row in rows:
                    if command != "live_publication_command" or not process_entry_not_committed(
                        self.dsn, row[0], asset, actor
                    ):
                        raise ContentError("live_pending_command")
