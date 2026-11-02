"""Read-only proof of an ended /2 process worker's uncommitted entry transaction.

The immutable result is never rewritten. This is deliberately not external reconciliation:
all process dispatch requires the command-specific queue/claim transaction to commit first.
"""

from uuid import UUID, uuid5

from pydantic import ValidationError

from agent_platform_api.content.domain import digest
from agent_platform_api.content.live_publication_domain import (
    ProcessLive,
    PublicationCommand,
    PublicationReceipt,
)
from agent_platform_api.content_provider.g_domain import OwnerConsent

from .connection import platform_connection


def process_entry_not_committed(dsn: str, identity: UUID, asset: UUID, actor: UUID) -> bool:
    """Caller retains current authority; absence/errors never authorize another dispatch.

    A persisted result ends the unique claimed worker. Original command-specific entry
    keys, qualification and consent must have no committed effect. Later commands use
    different identities, so their entry cannot turn this historical proof back to unknown.
    Missing relations/read failures propagate; they are never interpreted as empty facts.
    """
    with platform_connection(dsn) as c:
        row = c.execute(
            "SELECT c.payload,r.payload FROM platform_content.live_publication_command c "
            "JOIN platform_content.live_publication_claim x ON x.command_id=c.id "
            "JOIN platform_content.live_publication_result r ON r.command_id=c.id "
            "WHERE c.id=%s AND c.asset_id=%s AND c.actor_id=%s AND c.operation='process'",
            (identity, asset, actor),
        ).fetchone()
        if row is None:
            return False
        try:
            command = PublicationCommand.model_validate(row[0])
            result = PublicationReceipt.model_validate(row[1])
        except ValidationError:
            return False
        body = command.body
        if not isinstance(body, ProcessLive) or (
            command.id,
            command.asset_id,
            command.actor_id,
        ) != (identity, asset, actor):
            return False
        if (
            result.id,
            result.asset_id,
            result.generation_id,
            result.operation,
            result.idempotency_key,
            result.status,
            result.diagnostic_code,
            result.result,
        ) != (
            identity,
            asset,
            body.generation_id,
            "process",
            body.idempotency_key,
            "pending_verification",
            "live_dispatch_unknown",
            None,
        ) or command.request_digest != digest(
            {"asset": asset, "body": body.model_dump(mode="json", exclude={"budget"})}
        ):
            return False
        rows = c.execute(
            "SELECT payload FROM platform_content_provider.g_consent "
            "WHERE payload#>>'{offer,actor_id}'=%s AND payload#>>'{offer,command_key}'=%s",
            (str(actor), str(body.idempotency_key)),
        ).fetchall()
        if len(rows) != 1:
            return False
        try:
            consent = OwnerConsent.model_validate(rows[0][0])
        except ValidationError:
            return False
        if (
            consent.offer.actor_id,
            consent.offer.asset_id,
            consent.offer.generation_id,
            consent.offer.command_key,
            consent.offer.request_digest,
            consent.offer.purpose,
            consent.confirmed,
        ) != (
            actor,
            asset,
            body.generation_id,
            body.idempotency_key,
            command.request_digest,
            "document_embedding",
            body.budget,
        ):
            return False
        # Include register as a conservative partial-entry guard; queue/claim are mandatory
        # even when registration was performed earlier. No generation-wide emptiness test.
        absent = c.execute(
            "SELECT NOT EXISTS(SELECT 1 FROM platform_content.processing_journal "
            "WHERE command_key IN (%s,%s,%s)) "
            "AND NOT EXISTS(SELECT 1 FROM platform_content.live_processing_admission "
            "WHERE qualification_id=%s) "
            "AND NOT EXISTS(SELECT 1 FROM platform_content.live_operation "
            "WHERE qualification_id=%s) "
            "AND NOT EXISTS(SELECT 1 FROM platform_content_provider.g_admission_link "
            "WHERE consent_id=%s) "
            "AND NOT EXISTS(SELECT 1 FROM platform_content_provider.admission "
            "WHERE policy_id=%s)",
            (
                uuid5(identity, "register"),
                uuid5(identity, "queue"),
                uuid5(identity, "claim"),
                command.qualification_id,
                command.qualification_id,
                consent.id,
                consent.policy.id,
            ),
        ).fetchone()
        return absent == (True,)
