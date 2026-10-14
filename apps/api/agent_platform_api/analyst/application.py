from collections.abc import Callable
from uuid import UUID

from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import Business, ResourceKind
from agent_platform_api.business.proposals import Proposal
from agent_platform_api.business.readiness import Readiness
from agent_platform_api.business.resources import Resolution
from agent_platform_api.business.version import BusinessVersion

from .domain import (
    AnalystArchiveRequest,
    AnalystBindingRequest,
    AnalystCancellationRequest,
    AnalystConfirmation,
    AnalystConfirmationRequest,
    AnalystConversation,
    AnalystGenerationJob,
    AnalystGenerationResult,
    AnalystMessage,
    AnalystMessageRequest,
    AnalystRejectionRequest,
    AnalystRepository,
    AnalystRevisionRequest,
    AnalystStart,
    StoredAnalystTurn,
)
from .service import AnalystService


class AnalystApplication:
    """Owner-only modeling, never an Agent-entry or administrator authority shortcut."""

    def __init__(self, modeling: ModelingApplication, repository: AnalystRepository) -> None:
        self.modeling, self.repository = modeling, repository
        self.service = AnalystService(repository, modeling.service)

    def start(self, request: AnalystStart) -> AnalystConversation:
        return self.modeling.perform(
            "create", None, lambda actor, trace: self.service.start(request, actor, trace)
        )

    def _perform[T](
        self, identifier: UUID, action: str, command: Callable[[AnalystConversation, UUID], T]
    ) -> T:
        subject = self.modeling.access.current_subject()
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError(None)
        with self.repository.transaction():
            conversation = self.repository.get(identifier)
            if conversation.owner_id != subject.id:
                raise AccessDeniedError(None)
            return self.modeling.perform(
                action, conversation.business_id, lambda _actor, trace: command(conversation, trace)
            )

    def get(self, identifier: UUID) -> AnalystConversation:
        return self._perform(identifier, "read", lambda conversation, _trace: conversation)

    def discover(self, business_id: UUID) -> tuple[AnalystConversation, ...]:
        subject = self.modeling.access.current_subject()
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError(None)

        def read_owned(_actor: UUID, _trace: UUID) -> tuple[AnalystConversation, ...]:
            if self.modeling.service.get(business_id).owner_id != subject.id:
                raise AccessDeniedError(None)
            conversations = self.repository.for_business(business_id, subject.id)
            if any(
                item.business_id != business_id or item.owner_id != subject.id
                for item in conversations
            ):
                raise AccessDeniedError(None)
            return conversations

        with self.repository.transaction():
            return self.modeling.perform("read", business_id, read_owned)

    def send(self, identifier: UUID, request: AnalystMessageRequest) -> StoredAnalystTurn:
        return self._perform(
            identifier,
            "propose",
            lambda conversation, trace: self.service.send(conversation, request, trace),
        )

    def archive(self, identifier: UUID, request: AnalystArchiveRequest) -> AnalystConversation:
        return self._perform(
            identifier,
            "propose",
            lambda conversation, trace: self.service.archive(conversation, request, trace),
        )

    def get_turn(self, identifier: UUID, turn_id: UUID) -> StoredAnalystTurn:
        return self._perform(
            identifier,
            "read",
            lambda conversation, _trace: self.repository.turn(conversation.id, turn_id),
        )

    def messages(self, identifier: UUID) -> tuple[AnalystMessage, ...]:
        return self._perform(
            identifier,
            "read",
            lambda conversation, _trace: self.repository.messages(conversation.id),
        )

    def prepare_generation(self, identifier: UUID, turn_id: UUID) -> AnalystGenerationJob:
        return self._perform(
            identifier,
            "propose",
            lambda conversation, trace: self.service.prepare(conversation, turn_id, trace),
        )

    def complete_generation(
        self, identifier: UUID, turn_id: UUID, result: AnalystGenerationResult
    ) -> StoredAnalystTurn:
        """Trusted completion seam; not a public HTTP model-output submission endpoint."""
        return self._perform(
            identifier,
            "propose",
            lambda conversation, trace: self.service.complete(conversation, turn_id, result, trace),
        )

    def cancel(
        self, identifier: UUID, turn_id: UUID, request: AnalystCancellationRequest
    ) -> StoredAnalystTurn:
        return self._perform(
            identifier,
            "propose",
            lambda conversation, trace: self.service.cancel(conversation, turn_id, request, trace),
        )

    def get_proposal(self, identifier: UUID, turn_id: UUID) -> Proposal:
        return self._perform(
            identifier,
            "read",
            lambda conversation, _trace: self.service.proposal(conversation, turn_id),
        )

    def confirm(
        self, identifier: UUID, turn_id: UUID, request: AnalystConfirmationRequest
    ) -> AnalystConfirmation:
        return self._perform(
            identifier,
            "confirm",
            lambda conversation, trace: self.service.confirm(conversation, turn_id, request, trace),
        )

    def resources(self, identifier: UUID, kind: ResourceKind, query: str = "") -> Resolution:
        return self._perform(
            identifier,
            "read",
            lambda _conversation, _trace: self.modeling.service.resolver.search(kind, query),
        )

    def reject(
        self, identifier: UUID, turn_id: UUID, request: AnalystRejectionRequest
    ) -> Proposal:
        return self._perform(
            identifier,
            "confirm",
            lambda conversation, trace: self.service.reject(conversation, turn_id, request, trace),
        )

    def readiness(self, identifier: UUID) -> Readiness:
        return self._perform(
            identifier,
            "read",
            lambda conversation, _trace: self.modeling.service.readiness(conversation.business_id),
        )

    def bind(self, identifier: UUID, request: AnalystBindingRequest) -> Business:
        return self._perform(
            identifier,
            "bind",
            lambda conversation, trace: self.service.bind(conversation, request, trace),
        )

    def freeze(self, identifier: UUID, request: AnalystRevisionRequest) -> BusinessVersion:
        return self._perform(
            identifier,
            "freeze",
            lambda conversation, trace: self.service.freeze(conversation, request, trace),
        )
