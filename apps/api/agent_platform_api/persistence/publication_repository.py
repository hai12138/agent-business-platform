from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.agent.errors import PublicationError
from agent_platform_api.agent.publication import (
    PublicationCandidate,
    PublicationEvent,
    PublicationTest,
    QueryExecutionEvidence,
    TestPublication,
)

from .connection import platform_connection


class PostgresPublicationRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def candidate(self, identifier: UUID) -> PublicationCandidate:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.candidates WHERE id=%s", (identifier,)
            ).fetchone()
        if row is None:
            raise PublicationError("publication_candidate_not_found")
        return PublicationCandidate.model_validate(row[0])

    def find_candidate(self, digest: str) -> PublicationCandidate | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.candidates WHERE digest=%s", (digest,)
            ).fetchone()
        return PublicationCandidate.model_validate(row[0]) if row else None

    def add_candidate(self, candidate: PublicationCandidate, trace_id: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_publication.candidates "
                "(id,business_id,business_version_id,capability_id,digest,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    candidate.id,
                    candidate.mapping.business_id,
                    candidate.mapping.business_version_id,
                    candidate.mapping.capability_id,
                    candidate.digest,
                    Jsonb(candidate.model_dump(mode="json")),
                ),
            )
            self._event(candidate.id, "candidate.prepared", candidate.created_by, trace_id)

    def passing_test(self, candidate_id: UUID, digest: str) -> PublicationTest | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.tests "
                "WHERE candidate_id=%s AND digest=%s AND state=%s "
                "ORDER BY payload->>'created_at' DESC,id DESC LIMIT 1",
                (candidate_id, digest, "passed"),
            ).fetchone()
        return PublicationTest.model_validate(row[0]) if row else None

    def find_test(self, identifier: UUID) -> PublicationTest | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.tests WHERE id=%s", (identifier,)
            ).fetchone()
        return PublicationTest.model_validate(row[0]) if row else None

    def query_execution(self, identifier: UUID) -> QueryExecutionEvidence:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT payload FROM platform_publication.query_executions WHERE id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise PublicationError("publication_execution_not_found")
        return QueryExecutionEvidence.model_validate(row[0])

    def publications(self) -> tuple[TestPublication, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT p.payload,s.enabled,s.revision FROM platform_publication.publications p "
                "JOIN platform_publication.lifecycle s ON s.publication_id=p.id ORDER BY p.id"
            ).fetchall()
        return tuple(
            TestPublication.model_validate({**row[0], "enabled": row[1], "revision": row[2]})
            for row in rows
        )

    def publication(self, identifier: UUID) -> TestPublication:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT p.payload,s.enabled,s.revision FROM platform_publication.publications p "
                "JOIN platform_publication.lifecycle s ON s.publication_id=p.id WHERE p.id=%s",
                (identifier,),
            ).fetchone()
        if row is None:
            raise PublicationError("publication_not_found")
        return TestPublication.model_validate({**row[0], "enabled": row[1], "revision": row[2]})

    def publication_page(
        self, limit: int, offset: int, business_id: UUID | None, version_id: UUID | None
    ) -> tuple[TestPublication, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise PublicationError("invalid_page")
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT p.payload,s.enabled,s.revision FROM platform_publication.publications p "
                "JOIN platform_publication.lifecycle s ON s.publication_id=p.id "
                "JOIN platform_publication.candidates c ON c.id=p.candidate_id "
                "WHERE (%s::uuid IS NULL OR c.business_id=%s) "
                "AND (%s::uuid IS NULL OR c.business_version_id=%s) "
                "ORDER BY p.id LIMIT %s OFFSET %s",
                (business_id, business_id, version_id, version_id, limit, offset),
            ).fetchall()
        return tuple(
            TestPublication.model_validate({**row[0], "enabled": row[1], "revision": row[2]})
            for row in rows
        )

    def disable(self, identifier: UUID, actor_id: UUID, trace_id: UUID) -> TestPublication:
        with platform_connection(self._dsn) as connection:
            publication = self.publication(identifier)
            if publication.enabled:
                connection.execute(
                    "UPDATE platform_publication.lifecycle SET enabled=%s,revision=revision+1 "
                    "WHERE publication_id=%s",
                    (False, identifier),
                )
                self._event(publication.candidate_id, "capability.disabled", actor_id, trace_id)
            return self.publication(identifier)

    def add_publication(self, publication: TestPublication, trace_id: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            candidate = self.candidate(publication.candidate_id)
            connection.execute(
                "INSERT INTO platform_publication.publications "
                "(id,candidate_id,test_id,digest,payload,business_version_id,capability_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    publication.id,
                    publication.candidate_id,
                    publication.test_id,
                    candidate.digest,
                    Jsonb(publication.model_dump(mode="json")),
                    candidate.mapping.business_version_id,
                    candidate.mapping.capability_id,
                ),
            )
            connection.execute(
                "INSERT INTO platform_publication.lifecycle (publication_id) VALUES (%s)",
                (publication.id,),
            )
            self._event(
                publication.candidate_id, "capability.published", publication.published_by, trace_id
            )

    def record_query_test(self, evidence: QueryExecutionEvidence, test: PublicationTest) -> None:
        if (evidence.id, evidence.candidate_id, evidence.digest, evidence.actor_id) != (
            test.execution_ref,
            test.candidate_id,
            test.digest,
            test.actor_id,
        ):
            raise PublicationError("publication_evidence_mismatch")
        candidate = self.candidate(evidence.candidate_id)
        if candidate.digest != evidence.digest:
            raise PublicationError("publication_evidence_mismatch")
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_publication.query_executions "
                "(id,candidate_id,digest,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (
                    evidence.id,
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
                    test.id,
                    test.candidate_id,
                    test.digest,
                    test.state,
                    test.execution_ref,
                    Jsonb(test.model_dump(mode="json")),
                ),
            )
            self._event(candidate.id, "candidate.tested", test.actor_id, test.trace_id)

    def record_enterprise_action_test(self, test: PublicationTest, invocation_state: str) -> None:
        """Evidence in the enterprise Action table (id = invocation id), then the test."""
        if test.id != test.execution_ref:
            raise PublicationError("publication_evidence_mismatch")
        candidate = self.candidate(test.candidate_id)
        if candidate.digest != test.digest:
            raise PublicationError("publication_evidence_mismatch")
        payload = {
            "id": str(test.id),
            "candidate_id": str(test.candidate_id),
            "digest": test.digest,
            "actor_id": str(test.actor_id),
            "invocation_state": invocation_state,
            "trace_id": str(test.trace_id),
            "created_at": test.created_at.isoformat(),
        }
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_publication.enterprise_action_executions "
                "(id,candidate_id,digest,actor_id,payload) VALUES (%s,%s,%s,%s,%s)",
                (test.id, test.candidate_id, test.digest, test.actor_id, Jsonb(payload)),
            )
            connection.execute(
                "INSERT INTO platform_publication.tests "
                "(id,candidate_id,digest,state,execution_ref,payload) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    test.id,
                    test.candidate_id,
                    test.digest,
                    test.state,
                    test.execution_ref,
                    Jsonb(test.model_dump(mode="json")),
                ),
            )
            self._event(candidate.id, "candidate.tested", test.actor_id, test.trace_id)

    def _event(self, aggregate_id: UUID, operation: str, actor_id: UUID, trace_id: UUID) -> None:
        self.record_event(aggregate_id, operation, actor_id, trace_id)

    def record_event(
        self, aggregate_id: UUID, operation: str, actor_id: UUID, trace_id: UUID
    ) -> None:
        event = PublicationEvent(
            id=uuid4(),
            aggregate_id=aggregate_id,
            operation=operation,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=datetime.now(UTC),
        )
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_publication.outbox "
                "(id,aggregate_id,payload) VALUES (%s,%s,%s)",
                (event.id, aggregate_id, Jsonb(event.model_dump(mode="json"))),
            )

    def events(self, aggregate_id: UUID) -> tuple[PublicationEvent, ...]:
        with platform_connection(self._dsn) as connection:
            rows = connection.execute(
                "SELECT payload FROM platform_publication.outbox "
                "WHERE aggregate_id=%s ORDER BY sequence",
                (aggregate_id,),
            ).fetchall()
        return tuple(PublicationEvent.model_validate(row[0]) for row in rows)
