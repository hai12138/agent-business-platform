from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.identity.api import PlatformUserResponse

from .application import AccessApplication
from .catalog import ACTION_CATALOG
from .domain import DataScope, DecisionEffect, PermissionDomain, PermissionPolicy, SubjectKind

router = APIRouter(prefix="/v1", tags=["access-control"])


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class DecisionRequest(StrictModel):
    action: str = Field(min_length=1, max_length=128)
    resource_type: str = Field(min_length=1, max_length=128)
    resource_id: UUID | None = None


class PolicyWrite(StrictModel):
    action: str = Field(min_length=1, max_length=128)
    resource_type: str = Field(min_length=1, max_length=128)
    effect: DecisionEffect
    scope: DataScope = DataScope.ALL
    resource_ids: tuple[UUID, ...] = ()
    environment: str = Field(default="default", min_length=1, max_length=64)
    business_id: UUID | None = None
    business_version_id: UUID | None = None

    def to_policy(self, domain: PermissionDomain, role_id: UUID) -> PermissionPolicy:
        """Map the public write contract; Application owns semantic validation and authority."""
        return PermissionPolicy(
            id=uuid4(),
            role_id=role_id,
            domain=domain,
            action=self.action,
            resource_type=self.resource_type,
            effect=self.effect,
            scope=self.scope,
            environment=self.environment,
            resource_ids=self.resource_ids,
            business_id=self.business_id,
            business_version_id=self.business_version_id,
        )


class PolicyReplacementRequest(StrictModel):
    expected_version: int = Field(ge=0, strict=True)
    policies: tuple[PolicyWrite, ...]


class PolicyResponse(PolicyWrite):
    id: UUID
    role_id: UUID
    domain: PermissionDomain


class PolicySnapshotResponse(StrictModel):
    policy_version: int = Field(ge=0)
    policies: list[PolicyResponse]


class DecisionResponse(StrictModel):
    subject_id: UUID
    subject_type: SubjectKind
    action: str
    resource_type: str
    resource_id: UUID | None
    decision: DecisionEffect
    decision_code: str
    reason: str
    policy_version: int
    trace_id: str
    timestamp: datetime


class SessionResponse(StrictModel):
    subject_id: UUID
    subject_type: SubjectKind
    policy_version: int = Field(ge=0)


class ActionResponse(StrictModel):
    domain: PermissionDomain
    resource_type: str
    action: str


class ActionCatalogResponse(StrictModel):
    actions: list[ActionResponse]


def get_access(request: Request) -> AccessApplication:
    application = getattr(request.app.state, "access_application", None)
    if not isinstance(application, AccessApplication):
        raise HTTPException(503, "access service is not configured")
    # A configured object is never authentication. Only the verified Application context qualifies.
    application.current_subject()
    return application


AccessDependency = Annotated[AccessApplication, Depends(get_access)]


@router.get("/access/session", response_model=SessionResponse)
def get_access_session(access: AccessDependency) -> SessionResponse:
    return SessionResponse.model_validate(access.session())


@router.post("/access/decisions", response_model=DecisionResponse)
def decide_access(request: DecisionRequest, access: AccessDependency) -> DecisionResponse:
    return DecisionResponse.model_validate(
        access.decide(request.action, request.resource_type, request.resource_id)
    )


@router.get("/access/catalog", response_model=ActionCatalogResponse)
def get_access_catalog(_access: AccessDependency) -> ActionCatalogResponse:
    return ActionCatalogResponse(
        actions=[ActionResponse.model_validate(action) for action in ACTION_CATALOG]
    )


@router.get("/access/role-policies/{role_kind}/{role_id}", response_model=PolicySnapshotResponse)
def get_role_policies(
    role_kind: Literal["platform", "business"], role_id: UUID, access: AccessDependency
) -> PolicySnapshotResponse:
    snapshot = access.policies_for_role(PermissionDomain(role_kind), role_id)
    return PolicySnapshotResponse(
        policy_version=snapshot.version,
        policies=[PolicyResponse.model_validate(policy) for policy in snapshot.policies],
    )


@router.put("/access/role-policies/{role_kind}/{role_id}", response_model=PolicySnapshotResponse)
def replace_role_policies(
    role_kind: Literal["platform", "business"],
    role_id: UUID,
    request: PolicyReplacementRequest,
    access: AccessDependency,
) -> PolicySnapshotResponse:
    domain = PermissionDomain(role_kind)
    snapshot = access.replace_role_policies(
        domain,
        role_id,
        tuple(policy.to_policy(domain, role_id) for policy in request.policies),
        expected_version=request.expected_version,
    )
    return PolicySnapshotResponse(
        policy_version=snapshot.version,
        policies=[PolicyResponse.model_validate(policy) for policy in snapshot.policies],
    )


@router.get("/platform-users", response_model=list[PlatformUserResponse])
def list_platform_users(access: AccessDependency) -> list[PlatformUserResponse]:
    return [
        PlatformUserResponse.model_validate(user, from_attributes=True)
        for user in access.list_users()
    ]


@router.get("/platform-users/{platform_user_id}", response_model=PlatformUserResponse)
def get_platform_user(platform_user_id: UUID, access: AccessDependency) -> PlatformUserResponse:
    return PlatformUserResponse.model_validate(
        access.get_user(platform_user_id), from_attributes=True
    )
