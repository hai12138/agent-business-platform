"""Agent queries reuse normal durable commands, with no model call during a read."""

import time
from collections.abc import Callable
from uuid import UUID, uuid5

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.persistence.connection import (
    platform_connection,
    require_standalone_dispatch,
)

from .domain import digest
from .execution_domain import ExecutionError
from .execution_publication import KnowledgePublication, NormalKnowledgePublications
from .execution_repository import SCHEMA
from .execution_retrieval import KnowledgeRetrieval
from .execution_service import NormalKnowledgeService, StartKnowledgeCommand


class AgentKnowledgeRetrieval:
    def __init__(
        self,
        service: NormalKnowledgeService,
        publications: NormalKnowledgePublications,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        wait_seconds: float = 45,
    ) -> None:
        if service.repository is not publications.repository or not 0 < wait_seconds <= 45:
            raise ValueError("agent_knowledge_retrieval_configuration")
        self.service, self.publications = service, publications
        self.repository = service.repository
        self.clock, self.sleep, self.wait_seconds = clock, sleep, wait_seconds

    def publication(self, reference: ResourceReference) -> KnowledgePublication | None:
        # The published-source reader validates exact numeric revision and current authority first.
        return self.publications.by_version(reference.resource_id, int(reference.version))

    def _shared_budget(self, publication: KnowledgePublication) -> UUID:
        with platform_connection(self.repository.dsn) as connection:
            rows = connection.execute(
                f"SELECT id FROM {SCHEMA}.budget WHERE generation_id=%s "
                "AND payload->>'kind'='retrieve' "
                "AND payload->>'audience'='authorized_knowledge_readers' "
                "AND (payload->>'expires_at')::timestamptz>%s ORDER BY id LIMIT 2",
                (publication.generation_id, self.repository.now()),
            ).fetchall()
        if not rows:
            raise ExecutionError("knowledge_shared_budget_required")
        if len(rows) != 1:
            raise ExecutionError("knowledge_shared_budget_ambiguous")
        return UUID(str(rows[0][0]))

    def query(
        self, publication: KnowledgePublication, text: str, actor: Subject, trace: UUID
    ) -> KnowledgeRetrieval:
        if not text.strip() or len(text) > 500:
            raise ExecutionError("knowledge_query_invalid")
        # Routing revalidation uses the same trace. Reader, publication and input all bind the key.
        key = uuid5(
            trace,
            "agent-knowledge:"
            + digest(
                {
                    "actor": str(actor.id),
                    "publication": str(publication.id),
                    "query": text,
                }
            ),
        )
        with self.repository.transaction():
            old = self.repository.receipt(actor.id, publication.asset_id, key)
            if old is not None:
                if (old.publication_id, old.query, old.generation_id, old.trace_id) != (
                    publication.id,
                    text,
                    publication.generation_id,
                    trace,
                ):
                    raise ExecutionError("knowledge_idempotency_conflict")
                receipt = self.service.read(publication.asset_id, old.id, actor, trace)
            else:
                receipt = None
        if receipt is None:
            # Never enqueue or wait while borrowing the routing commit's transaction/latch.
            require_standalone_dispatch()
            receipt = self.service.start(
                publication.asset_id,
                StartKnowledgeCommand(
                    generation_id=publication.generation_id,
                    budget_id=self._shared_budget(publication),
                    kind="retrieve",
                    publication_id=publication.id,
                    query=text,
                    limit=5,
                    idempotency_key=key,
                ),
                actor,
                trace,
            )
        deadline = self.clock() + self.wait_seconds
        while receipt.state.status in ("queued", "running", "waiting_engine"):
            require_standalone_dispatch()
            if self.clock() >= deadline:
                raise ExecutionError("knowledge_agent_query_pending")
            self.sleep(min(0.2, max(0, deadline - self.clock())))
            receipt = self.service.read(publication.asset_id, receipt.command.id, actor, trace)
        self.publications.require(receipt.command)
        if receipt.state.status != "completed":
            raise ExecutionError(
                receipt.state.diagnostic_code or "knowledge_agent_query_unverified"
            )
        value = KnowledgeRetrieval.model_validate(receipt.state.result)
        if (value.command_id, value.publication_id, value.generation_id, value.query) != (
            receipt.command.id,
            publication.id,
            publication.generation_id,
            text,
        ):
            raise ExecutionError("knowledge_retrieval_result_changed")
        return value
