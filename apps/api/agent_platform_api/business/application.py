from collections.abc import Callable
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError

from .domain import Business
from .resource_context import modeling_resource_context
from .service import ModelingService


class ModelingApplication:
    """S1 is the only authority; Domain/Repository have no external claims or engine DTOs."""

    def __init__(self, access: AccessApplication, service: ModelingService) -> None:
        self.access, self.service = access, service

    def perform[T](
        self,
        action: str,
        business_id: UUID | None,
        command: Callable[[UUID, UUID], T],
    ) -> T:
        subject = self.access.current_subject()
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError(None)
        self.access.require(Operation(action, "business_definition", business_id))
        trace = uuid4()
        with modeling_resource_context(business_id, subject.id, trace):
            return command(subject.id, trace)

    def list_businesses(
        self, limit: int, offset: int, kind: str = "process"
    ) -> tuple[Business, ...]:
        self.access.require_query(Operation("read", "business_definition"))
        return tuple(
            business
            for business in self.service.list_businesses(limit, offset, kind)
            if self.access.decide("read", "business_definition", business.id).allowed
        )
