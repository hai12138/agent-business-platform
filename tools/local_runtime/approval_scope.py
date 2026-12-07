# ruff: noqa: E501, F841
"""Approval-scoped analyst guard (CR-PLATFORM-SIMPLIFY-001 3b-3a).

Replaces the scope.json CoreGuard. Analyst turns are allowed for any TEST
business the requester may modify when the selected registry holds an active
usage approval carrying the business_analysis purpose. The approval reader
already enforces registry revision, credential generation, TEST environment
and expiry; this guard keeps the conversation integrity checks that are not
file-specific and delegates business modify authority to the egress callback
and the execution service's own propose authorization.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.provider_execution.domain import ExecutionError


def _denied() -> CredentialError:
    return CredentialError("analyst_scope_denied")


@dataclass(frozen=True)
class ConversationFacts:
    conversation_id: UUID
    business_id: UUID
    owner_id: UUID
    business_owner_id: UUID
    status: str
    conversation_created_at: datetime
    business_created_at: datetime
    name: str
    goal: str
    initial_name: str
    initial_goal: str


def _time(value: object) -> datetime:
    if not isinstance(value, str):
        raise _denied()
    timestamp = datetime.fromisoformat(value)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise _denied()
    return timestamp


class PostgresLookup:
    """Read only platform metadata; never select credential material or request bodies."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def conversation(self, conversation: UUID) -> ConversationFacts | None:
        from agent_platform_api.persistence.connection import platform_connection

        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT c.id,c.business_id,c.owner_id,b.owner_id,c.status,"
                "c.payload->>'created_at',b.created_at,c.payload->'request'->>'name',"
                "c.payload->'request'->>'goal',r.blueprint->'metadata'->>'name',"
                "r.blueprint->'metadata'->>'purpose' "
                "FROM platform_business.analyst_conversations c "
                "JOIN platform_business.businesses b ON b.id=c.business_id "
                "JOIN platform_business.revisions r ON r.business_id=b.id AND r.number=1 "
                "WHERE c.id=%s",
                (conversation,),
            ).fetchone()
        if row is None:
            return None
        return ConversationFacts(
            row[0],
            row[1],
            row[2],
            row[3],
            row[4],
            _time(row[5]),
            row[6],
            row[7],
            row[8],
            row[9],
            row[10],
        )


class ApprovalScope:
    """Conversation integrity only; approvals and egress live in the runtime."""

    def __init__(self, dsn: str, lookup: Any = None) -> None:
        self.lookup = lookup or PostgresLookup(dsn)

    def select(self, conversation_id: UUID) -> UUID:
        facts = self.lookup.conversation(conversation_id)
        if (
            facts is None
            or facts.status != "active"
            or facts.initial_name != facts.name
            or facts.initial_goal != facts.goal
            or not isinstance(facts.name, str)
            or not 1 <= len(facts.name) <= 160
            or not isinstance(facts.goal, str)
            or not 1 <= len(facts.goal) <= 4000
        ):
            raise _denied()
        return facts.business_id


def install(
    probe: Any,
    *,
    on_selected: Callable[[UUID, UUID, Any, UUID, UUID], None] | None = None,
    lookup: Any = None,
) -> ApprovalScope:
    scope = ApprovalScope(probe.dsn, lookup)
    original_policy, original_confirm, original_run = (
        probe.policy,
        probe.confirm,
        probe.run_analyst,
    )
    original_preflight = probe.preflight_analyst

    def policy(registry_id: UUID) -> Any:
        try:
            current = original_policy(registry_id)
            if current is None or current.registry_id != registry_id:
                return None
            return current
        except Exception:  # noqa: BLE001 - any unavailable metadata closes admission.
            return None

    def confirm(registry: UUID, command: Any, actor: Any, trace: UUID) -> Any:
        record, _binding = probe.credentials._current(registry)
        configuration = getattr(record, "configuration", None)
        # Every provider with a valid usage approval that carries the connection_test purpose is
        # tested through the same exact offer/confirm flow; policy(registry) is None otherwise.
        return original_confirm(registry, command, actor, trace)

    def select(registry: UUID, conversation: UUID, actor: Any, trace: UUID) -> None:
        current = policy(registry)
        if current is None or not current.allow_analyst:
            raise ExecutionError("provider_business_unapproved")
        business = scope.select(conversation)
        if on_selected is not None:
            on_selected(business, conversation, actor, trace, registry)

    def preflight(
        registry: UUID, conversation: UUID, turn: UUID, actor: Any, trace: UUID, analyst: Any
    ) -> Any:
        # Called only by explicit invoke POST. API owns/relinquishes its acquired slot.
        select(registry, conversation, actor, trace)
        return original_preflight(registry, conversation, turn, actor, trace, analyst)

    def run(
        registry: UUID,
        conversation: UUID,
        turn: UUID,
        actor: Any,
        trace: UUID,
        analyst: Any,
        *,
        slot_owned: bool = False,
    ) -> Any:
        delegated = False
        try:
            select(registry, conversation, actor, trace)
            delegated = True
            return original_run(
                registry,
                conversation,
                turn,
                actor,
                trace,
                analyst,
                slot_owned=slot_owned,
            )
        finally:
            if slot_owned and not delegated:
                probe.slot.release()

    probe.policy, probe.confirm, probe.run_analyst = policy, confirm, run
    probe.preflight_analyst = preflight
    return scope
