from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_domain import AssistantResponse, RoutingClaim
from agent_platform_api.business.version import snapshot_hash

from .connection import platform_connection


class PostgresRoutingRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def claim_for_turn(self, turn_id: UUID) -> RoutingClaim | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_conversation.routing_claims "
                "WHERE turn_id=%s",
                (turn_id,),
            ).fetchone()
        if row is None:
            return None
        claim = RoutingClaim.model_validate(row[0])
        if claim.integrity_hash != row[1] or snapshot_hash(row[0]) != row[1]:
            raise AgentError("routing_integrity_conflict")
        return claim

    def add_claim(self, claim: RoutingClaim) -> None:
        claim = RoutingClaim.model_validate(claim.model_dump(mode="json"))
        if snapshot_hash(claim.model_dump(mode="json")) != claim.integrity_hash:
            raise AgentError("routing_integrity_conflict")
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.routing_claims "
                "(id,turn_id,turn_revision,conversation_id,owner_id,agent_version_id,agent_hash,"
                "message_id,input_hash,integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    claim.id,
                    claim.turn_id,
                    claim.turn_revision,
                    claim.conversation_id,
                    claim.owner_id,
                    claim.agent_version_id,
                    claim.agent_hash,
                    claim.message_id,
                    claim.input_hash,
                    claim.integrity_hash,
                    Jsonb(claim.model_dump(mode="json")),
                ),
            )

    def response(self, turn_id: UUID) -> AssistantResponse | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload,integrity_hash FROM platform_conversation.assistant_responses "
                "WHERE turn_id=%s",
                (turn_id,),
            ).fetchone()
            if row is None:
                return None
            response = AssistantResponse.model_validate(row[0])
            if response.integrity_hash != row[1] or snapshot_hash(row[0]) != row[1]:
                raise AgentError("routing_integrity_conflict")
            self._source(response)
            return response

    def _source(self, response: AssistantResponse) -> None:
        claim = self.claim_for_turn(response.turn_id)
        if claim is None or (
            response.claim_id,
            response.turn_id,
            response.conversation_id,
            response.owner_id,
            response.evidence_kind,
        ) != (claim.id, claim.turn_id, claim.conversation_id, claim.owner_id, claim.evidence_kind):
            raise AgentError("routing_integrity_conflict")
        if any(choice.reference not in claim.allowed for choice in response.decision.choices):
            raise AgentError("routing_selection_invalid")

    def add_response(self, response: AssistantResponse) -> None:
        response = AssistantResponse.model_validate(response.model_dump(mode="json"))
        if snapshot_hash(response.model_dump(mode="json")) != response.integrity_hash:
            raise AgentError("routing_integrity_conflict")
        with platform_connection(self._dsn) as connection:
            self._source(response)
            connection.execute(
                "INSERT INTO platform_conversation.assistant_responses "
                "(id,claim_id,turn_id,turn_revision,conversation_id,owner_id,"
                "integrity_hash,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    response.id,
                    response.claim_id,
                    response.turn_id,
                    response.turn_revision,
                    response.conversation_id,
                    response.owner_id,
                    response.integrity_hash,
                    Jsonb(response.model_dump(mode="json")),
                ),
            )
