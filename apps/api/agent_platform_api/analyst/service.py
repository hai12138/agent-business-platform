from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.business.domain import Blueprint, Business, Metadata, RuntimeDefinition
from agent_platform_api.business.errors import RevisionConflict
from agent_platform_api.business.proposals import Proposal
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion, snapshot_hash

from .domain import (
    AnalystArchiveRequest,
    AnalystBindingRequest,
    AnalystCancellationRequest,
    AnalystConfirmation,
    AnalystConfirmationRequest,
    AnalystConversation,
    AnalystError,
    AnalystGenerationContext,
    AnalystGenerationJob,
    AnalystGenerationResult,
    AnalystMessage,
    AnalystMessageRequest,
    AnalystRejectionRequest,
    AnalystRepository,
    AnalystRevisionRequest,
    AnalystStart,
    AnalystTurn,
    Questions,
    StoredAnalystTurn,
)


class AnalystService:
    """Called only inside a trusted current-authority application transaction."""

    def __init__(self, repository: AnalystRepository, modeling: ModelingService) -> None:
        self.repository, self.modeling = repository, modeling

    def start(self, request: AnalystStart, actor: UUID, trace: UUID) -> AnalystConversation:
        request = AnalystStart.model_validate(request.model_dump())
        digest = snapshot_hash(request.model_dump(mode="json"))
        with self.repository.transaction():
            existing = self.repository.existing(actor, request.idempotency_key)
            if existing is not None:
                if existing.request_hash != digest:
                    raise AnalystError("analyst_idempotency_conflict")
                return existing
            business = self.modeling.create(
                Blueprint(
                    schema_version="4",
                    metadata=Metadata(name=request.name, purpose=request.goal),
                    runtime_definition=RuntimeDefinition(),
                ),
                actor_id=actor,
                trace_id=trace,
            )
            now = datetime.now(UTC)
            conversation = AnalystConversation(
                id=uuid4(),
                owner_id=actor,
                business_id=business.id,
                request=request,
                request_hash=digest,
                revision=1,
                trace_id=trace,
                created_at=now,
                updated_at=now,
            )
            self.repository.create(conversation)
            return conversation

    @staticmethod
    def active(conversation: AnalystConversation, expected: int | None = None) -> None:
        if conversation.status != "active":
            raise AnalystError("analyst_conversation_not_active")
        if expected is not None and conversation.revision != expected:
            raise AnalystError("analyst_conversation_revision_conflict")

    def archive(
        self, conversation: AnalystConversation, request: AnalystArchiveRequest, trace: UUID
    ) -> AnalystConversation:
        request = AnalystArchiveRequest.model_validate(request.model_dump())
        if conversation.revision != request.expected_conversation_revision:
            raise AnalystError("analyst_conversation_revision_conflict")
        if conversation.status == "archived":
            if self.repository.archive_record(conversation.id) != conversation:
                raise AnalystError("analyst_integrity_conflict")
            return conversation
        self.active(conversation)
        archived = conversation.model_copy(
            update={
                "status": "archived",
                "revision": conversation.revision + 1,
                "trace_id": trace,
                "updated_at": datetime.now(UTC),
            }
        )
        self.repository.archive(archived, conversation.revision)
        return archived

    def send(
        self, conversation: AnalystConversation, request: AnalystMessageRequest, trace: UUID
    ) -> StoredAnalystTurn:
        request = AnalystMessageRequest.model_validate(request.model_dump())
        self.active(conversation, request.expected_conversation_revision)
        digest = snapshot_hash(request.model_dump(mode="json"))
        existing = self.repository.existing_turn(conversation.id, request.idempotency_key)
        if existing is not None:
            if existing.input_hash != digest:
                raise AnalystError("analyst_idempotency_conflict")
            return existing
        if self.repository.has_open_turn(conversation.id):
            raise AnalystError("analyst_turn_in_progress")
        business = self.modeling.get(conversation.business_id)
        if business.revision != request.expected_business_revision:
            raise RevisionConflict(request.expected_business_revision, business.revision)
        now = datetime.now(UTC)
        turn = AnalystTurn(
            id=uuid4(),
            conversation_id=conversation.id,
            owner_id=conversation.owner_id,
            business_id=conversation.business_id,
            request=request,
            input_hash=digest,
            message_id=uuid4(),
            revision=1,
            trace_id=trace,
            created_at=now,
            updated_at=now,
        )
        message = AnalystMessage(
            id=turn.message_id,
            conversation_id=conversation.id,
            turn_id=turn.id,
            owner_id=conversation.owner_id,
            role="user",
            text=request.text,
            created_at=now,
        )
        self.repository.save_turn(turn, 0, message)
        return turn

    def prepare(
        self, conversation: AnalystConversation, turn_id: UUID, trace: UUID
    ) -> AnalystGenerationJob:
        self.active(conversation)
        turn = self.repository.turn(conversation.id, turn_id)
        if not isinstance(turn, AnalystTurn) or turn.status != "accepted":
            raise AnalystError("analyst_turn_not_accepted")
        business = self.modeling.get(conversation.business_id)
        if business.revision != turn.request.expected_business_revision:
            raise RevisionConflict(turn.request.expected_business_revision, business.revision)
        messages = self.repository.context_messages(conversation.id, turn.message_id, 100)
        if not messages or messages[-1].id != turn.message_id:
            raise AnalystError("analyst_message_not_found")
        message = messages[-1]
        context = AnalystGenerationContext(
            business_id=business.id,
            business_revision=business.revision,
            authoritative_draft=business.blueprint,
            message=message,
            conversation_history=messages,
        )
        job = AnalystGenerationJob(
            id=uuid4(),
            turn_id=turn.id,
            context=context,
            context_hash=snapshot_hash(context.model_dump(mode="json")),
        )
        claimed = turn.model_copy(
            update={
                "job": job,
                "status": "generating",
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": datetime.now(UTC),
            }
        )
        self.repository.save_turn(claimed, turn.revision)
        return job

    def complete(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        result: AnalystGenerationResult,
        trace: UUID,
    ) -> AnalystTurn:
        self.active(conversation)
        result = AnalystGenerationResult.model_validate(result.model_dump())
        turn = self.repository.turn(conversation.id, turn_id)
        if not isinstance(turn, AnalystTurn):
            raise AnalystError("analyst_generation_correlation_conflict")
        job = turn.job
        if turn.status == "cancelled":
            raise AnalystError("analyst_turn_cancelled")
        if (
            job is None
            or result.job_id != job.id
            or result.turn_id != turn.id
            or result.context_hash != job.context_hash
        ):
            raise AnalystError("analyst_generation_correlation_conflict")
        digest = snapshot_hash(result.model_dump(mode="json"))
        if turn.status in ("questions", "proposal") and turn.result_hash == digest:
            return turn
        if turn.status != "generating":
            raise AnalystError("analyst_turn_not_generating")
        business = self.modeling.get(conversation.business_id)
        if business.revision != turn.request.expected_business_revision:
            raise RevisionConflict(turn.request.expected_business_revision, business.revision)
        if isinstance(result.response, Questions):
            questions = result.response.questions
            proposal_id = None
            text = "\n".join(questions)
        else:
            proposal = self.modeling.propose(
                business.id,
                business.revision,
                result.response.interview,
                actor_id=conversation.owner_id,
                trace_id=trace,
                normalize=True,
            )
            questions = ()
            proposal_id = proposal.id
            text = result.response.interview.statement
        now = datetime.now(UTC)
        completed = turn.model_copy(
            update={
                "status": "questions" if proposal_id is None else "proposal",
                "questions": questions,
                "proposal_id": proposal_id,
                "result_hash": digest,
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": now,
            }
        )
        self.repository.save_turn(
            completed,
            turn.revision,
            AnalystMessage(
                id=uuid4(),
                conversation_id=conversation.id,
                turn_id=turn.id,
                owner_id=turn.owner_id,
                role="assistant",
                text=text,
                created_at=now,
            ),
        )
        return completed

    def cancel(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        request: AnalystCancellationRequest,
        trace: UUID,
    ) -> StoredAnalystTurn:
        request = AnalystCancellationRequest.model_validate(request.model_dump())
        self.active(conversation, request.expected_conversation_revision)
        turn = self.repository.turn(conversation.id, turn_id)
        if turn.revision != request.expected_turn_revision:
            raise AnalystError("analyst_turn_revision_conflict")
        if turn.status == "cancelled":
            return turn
        if turn.status not in ("accepted", "generating"):
            raise AnalystError("analyst_turn_not_cancellable")
        cancelled = turn.model_copy(
            update={
                "status": "cancelled",
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": datetime.now(UTC),
            }
        )
        self.repository.save_turn(cancelled, turn.revision)
        return cancelled

    def fail(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        job: AnalystGenerationJob,
        trace: UUID,
    ) -> AnalystTurn:
        """Trusted claim-only technical outcome; not a Human command or Business mutation."""
        job = AnalystGenerationJob.model_validate(job.model_dump())
        turn = self.repository.turn(conversation.id, turn_id)
        if not isinstance(turn, AnalystTurn):
            raise AnalystError("analyst_generation_correlation_conflict")
        if turn.job != job:
            raise AnalystError("analyst_generation_correlation_conflict")
        if turn.status != "generating":
            # A cancellation or successful completion that already won remains authoritative.
            return turn
        failed = turn.model_copy(
            update={
                "status": "failed",
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": datetime.now(UTC),
            }
        )
        self.repository.save_turn(failed, turn.revision)
        return failed

    def proposal(self, conversation: AnalystConversation, turn_id: UUID) -> Proposal:
        turn = self.repository.turn(conversation.id, turn_id)
        if turn.proposal_id is None:
            raise AnalystError("analyst_proposal_not_found")
        return self.modeling.get_proposal(conversation.business_id, turn.proposal_id)

    def confirm(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        request: AnalystConfirmationRequest,
        trace: UUID,
    ) -> AnalystConfirmation:
        request = AnalystConfirmationRequest.model_validate(request.model_dump())
        self.active(conversation, request.expected_conversation_revision)
        proposal = self.proposal(conversation, turn_id)
        if proposal.id != request.proposal_id:
            raise AnalystError("analyst_proposal_correlation_conflict")
        digest = snapshot_hash(
            {"turn_id": str(turn_id), "request": request.model_dump(mode="json")}
        )
        existing = self.repository.confirmation(conversation.id, request.idempotency_key)
        if existing is not None:
            if existing.request_hash != digest:
                raise AnalystError("analyst_idempotency_conflict")
            return existing
        business = self.modeling.confirm(
            conversation.business_id,
            proposal.id,
            request.expected_business_revision,
            actor_id=conversation.owner_id,
            trace_id=trace,
        )
        result = AnalystConfirmation(
            id=uuid4(),
            conversation_id=conversation.id,
            turn_id=turn_id,
            business_id=conversation.business_id,
            proposal_id=proposal.id,
            actor_id=conversation.owner_id,
            request=request,
            request_hash=digest,
            business_revision=business.revision,
            trace_id=trace,
            created_at=datetime.now(UTC),
        )
        self.repository.confirm(result)
        return result

    def reject(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        request: AnalystRejectionRequest,
        trace: UUID,
    ) -> Proposal:
        request = AnalystRejectionRequest.model_validate(request.model_dump())
        self.active(conversation, request.expected_conversation_revision)
        proposal = self.proposal(conversation, turn_id)
        if proposal.id != request.proposal_id:
            raise AnalystError("analyst_proposal_correlation_conflict")
        business = self.modeling.get(conversation.business_id)
        if business.revision != request.expected_business_revision:
            raise RevisionConflict(request.expected_business_revision, business.revision)
        return self.modeling.reject(
            conversation.business_id,
            proposal.id,
            actor_id=conversation.owner_id,
            trace_id=trace,
        )

    def bind(
        self, conversation: AnalystConversation, request: AnalystBindingRequest, trace: UUID
    ) -> Business:
        request = AnalystBindingRequest.model_validate(request.model_dump())
        self.active(conversation, request.expected_conversation_revision)
        return self.modeling.bind(
            conversation.business_id,
            request.expected_business_revision,
            request.requirement_id,
            request.resource_id,
            request.resource_version,
            actor_id=conversation.owner_id,
            trace_id=trace,
        )

    def freeze(
        self, conversation: AnalystConversation, request: AnalystRevisionRequest, trace: UUID
    ) -> BusinessVersion:
        request = AnalystRevisionRequest.model_validate(request.model_dump())
        self.active(conversation, request.expected_conversation_revision)
        return self.modeling.freeze(
            conversation.business_id,
            request.expected_business_revision,
            actor_id=conversation.owner_id,
            trace_id=trace,
        )
