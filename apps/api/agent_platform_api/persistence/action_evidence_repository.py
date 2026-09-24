from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.agent.action_evidence import ActionExecutionEvidence
from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import PublicationTest

from .connection import platform_connection
from .publication_repository import PostgresPublicationRepository


class PostgresActionEvidenceRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def get(self, identifier: UUID) -> ActionExecutionEvidence:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.action_executions WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise PublicationError("action_evidence_not_found")
        return ActionExecutionEvidence.model_validate(row[0])

    def tested(self, intent_id: UUID) -> PublicationTest | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT t.payload FROM platform_publication.tests t "
                "JOIN platform_publication.action_executions e ON e.id=t.execution_ref "
                "WHERE e.intent_id=%s",
                (intent_id,),
            ).fetchone()
        return PublicationTest.model_validate(row[0]) if row else None

    def record(self, evidence: ActionExecutionEvidence, tested: PublicationTest) -> None:
        if (evidence.id, evidence.candidate_id, evidence.digest, evidence.actor_id) != (
            tested.execution_ref,
            tested.candidate_id,
            tested.digest,
            tested.actor_id,
        ) or tested.state != "passed":
            raise PublicationError("publication_evidence_mismatch")
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_publication.action_executions "
                "(id,intent_id,candidate_id,digest,actor_id,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    evidence.id,
                    evidence.intent_id,
                    evidence.candidate_id,
                    evidence.digest,
                    evidence.actor_id,
                    Jsonb(evidence.model_dump(mode="json")),
                ),
            )
            connection.execute(
                "INSERT INTO platform_publication.tests "
                "(id,candidate_id,digest,state,execution_ref,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    tested.id,
                    tested.candidate_id,
                    tested.digest,
                    tested.state,
                    tested.execution_ref,
                    Jsonb(tested.model_dump(mode="json")),
                ),
            )
            PostgresPublicationRepository(self._dsn).record_event(
                evidence.candidate_id, "candidate.tested", tested.actor_id, tested.trace_id
            )
