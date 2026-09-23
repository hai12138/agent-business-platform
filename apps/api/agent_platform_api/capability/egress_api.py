from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import Field

from agent_platform_api.authorization.api import get_access

from .egress import EgressPolicy
from .egress_application import EgressApplication, EgressPolicyRepository
from .models import ContractModel

router = APIRouter(prefix="/v1/data-egress-policies", tags=["data-egress"])


class SaveEgressPolicy(ContractModel):
    expected_revision: int | None = Field(ge=1)
    policy: EgressPolicy


def get_egress(request: Request) -> EgressApplication:
    access = get_access(request)
    repository = getattr(request.app.state, "egress_repository", None)
    if not isinstance(repository, EgressPolicyRepository):
        raise HTTPException(503, "egress service is not configured")
    return EgressApplication(access, repository)


EgressDependency = Annotated[EgressApplication, Depends(get_egress)]


@router.get("", response_model=tuple[EgressPolicy, ...])
def list_policies(
    app: EgressDependency,
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> tuple[EgressPolicy, ...]:
    return app.list(limit, offset)


@router.get("/{policy_id}", response_model=EgressPolicy)
def get_policy(policy_id: UUID, app: EgressDependency) -> EgressPolicy:
    return app.get(policy_id)


@router.put("/{policy_id}", response_model=EgressPolicy)
def save_policy(policy_id: UUID, request: SaveEgressPolicy, app: EgressDependency) -> EgressPolicy:
    return app.save(policy_id, request.policy, request.expected_revision)
