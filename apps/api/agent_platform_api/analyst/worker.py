from dataclasses import replace
from uuid import UUID

from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.batch_isolation import IsolatedBatch, run_round
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .domain import AnalystConversation, AnalystError, StoredAnalystTurn
from .model import AnalystModelPort, AnalystModelRunner
from .service import AnalystService


class _AnalystPersistenceError(AnalystError):
    """Publicly bounded Analyst error that must still stop internal batch delivery."""


class _AnalystBatchRejection(Exception):
    """Internal marker for an isolatable domain rejection, without diagnostic content."""


class AnalystWorkerAuthority:
    def __init__(
        self,
        service: AnalystService,
        access_repository: AccessRepository,
        directory: PrincipalDirectory,
        authorization: AuthorizationService,
        *,
        environment: str,
    ) -> None:
        self.service, self.access_repository = service, access_repository
        self.directory, self.authorization = directory, authorization
        self.environment = environment

    def _require(self, conversation: AnalystConversation, turn: StoredAnalystTurn) -> Subject:
        if (
            turn.conversation_id != conversation.id
            or turn.business_id != conversation.business_id
            or turn.owner_id != conversation.owner_id
        ):
            raise AnalystError("analyst_turn_source_conflict")
        self.service.active(conversation, turn.request.expected_conversation_revision)
        return self.authorize_propose(conversation, turn.trace_id)

    def authorize_propose(self, conversation: AnalystConversation, trace_id: UUID) -> Subject:
        """The owner's current `business_definition` propose decision, audited like a send."""
        subject = Subject(conversation.owner_id, SubjectKind.HUMAN)
        snapshot = self.access_repository.policy_snapshot()
        principal = self.directory.principal(subject)
        if not snapshot.initialized:
            principal = replace(principal, facts_complete=False)
        resource = self.directory.resource(
            "business_definition", conversation.business_id, self.environment
        )
        if resource.owner != subject:
            raise AccessDeniedError()
        decision = self.authorization.authorize(
            AuthorizationContext(principal, "propose", resource),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace_id),
        )
        self.access_repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)
        return subject


class AnalystGenerationWorker(AnalystWorkerAuthority):
    """Trusted stored-Human work; no login session, actor parameter or HTTP model upload."""

    def __init__(
        self,
        service: AnalystService,
        access_repository: AccessRepository,
        directory: PrincipalDirectory,
        authorization: AuthorizationService,
        model: AnalystModelPort,
        *,
        environment: str,
    ) -> None:
        self.service, self.access_repository = service, access_repository
        self.directory, self.authorization = directory, authorization
        self.model, self.environment = model, environment

    def run_once(self, limit: int = 100) -> IsolatedBatch[StoredAnalystTurn]:
        """Poll committed requests outside HTTP/event-delivery transactions."""
        require_standalone_dispatch()
        if type(limit) is not int or not 1 <= limit <= 100:
            raise AnalystError("analyst_invalid_delivery_limit")

        def run_item(turn: StoredAnalystTurn) -> StoredAnalystTurn:
            try:
                return self.run(turn.conversation_id, turn.id)
            except _AnalystPersistenceError:
                raise
            except (AnalystError, AccessDeniedError):
                raise _AnalystBatchRejection() from None

        return run_round(
            self.service.repository.pending,
            run_item,
            (_AnalystBatchRejection,),
            limit,
        )

    def run(self, conversation_id: UUID, turn_id: UUID) -> StoredAnalystTurn:
        require_standalone_dispatch()
        repository = self.service.repository
        try:
            with self.access_repository.transaction():
                conversation = repository.get(conversation_id)
                turn = repository.turn(conversation.id, turn_id)
                subject = self._require(conversation, turn)
                with event_context(actor_id=subject.id, actor_kind="human", trace_id=turn.trace_id):
                    job = self.service.prepare(conversation, turn.id, turn.trace_id)
            # The retained generating job commits before potentially billed model latency.
            # An interrupted/failed attempt is never reset to accepted or automatically retried.
            try:
                result = AnalystModelRunner().generate(job, self.model)
            except Exception:
                # Only Model Port/response-contract faults terminate the retained claim.
                # This is technical history, not new propose authority after a revocation.
                # Never persist or expose arbitrary provider diagnostics, nor replace a cancel.
                try:
                    with self.access_repository.transaction():
                        current = repository.get(conversation_id)
                        current_turn = repository.turn(current.id, turn_id)
                        with event_context(
                            actor_id=current.owner_id,
                            actor_kind="human",
                            trace_id=current_turn.trace_id,
                        ):
                            self.service.fail(current, turn_id, job, current_turn.trace_id)
                except (AnalystError, AccessDeniedError):
                    raise AnalystError("analyst_generation_failed") from None
                except Exception:
                    # Persistence failure keeps the committed generating claim, not a retry.
                    # Neither the storage exception nor the provider exception chain is public.
                    raise _AnalystPersistenceError("analyst_generation_failed") from None
                raise AnalystError("analyst_generation_failed") from None
            with self.access_repository.transaction():
                current = repository.get(conversation_id)
                current_turn = repository.turn(current.id, turn_id)
                subject = self._require(current, current_turn)
                with event_context(
                    actor_id=subject.id, actor_kind="human", trace_id=current_turn.trace_id
                ):
                    return self.service.complete(current, turn_id, result, current_turn.trace_id)
        except AccessDeniedError as error:
            # The denied application transaction rolls back; retain only its denial audit.
            if error.decision is not None:
                self.access_repository.append_audit(error.decision)
            raise
