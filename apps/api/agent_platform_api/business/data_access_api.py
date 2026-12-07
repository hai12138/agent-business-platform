"""Version-free data-access rules of one Business (who may read its process data, and how much)."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from agent_platform_api.authorization.api import AccessDependency, StrictModel
from agent_platform_api.business.domain import SubjectOrgUnit, SubjectPerson, SubjectUnitLeader
from agent_platform_api.business.service import ModelingService

router = APIRouter(prefix="/v1/businesses", tags=["business-data-access"])


SubjectModel = Annotated[
    SubjectPerson | SubjectOrgUnit | SubjectUnitLeader, Field(discriminator="kind")
]


class DataAccessRule(StrictModel):
    subject: SubjectModel
    scope: Literal["participants", "all"]
    fields: Literal["own_nodes", "all_nodes"]


class DataAccessReplacement(StrictModel):
    expected_version: int = Field(ge=0, strict=True)
    rules: tuple[DataAccessRule, ...] = Field(max_length=100)


class DataAccessResponse(StrictModel):
    version: int
    rules: list[DataAccessRule]


def _response(version: int, rules: list[dict[str, Any]]) -> DataAccessResponse:
    return DataAccessResponse(
        version=version, rules=[DataAccessRule.model_validate(rule) for rule in rules]
    )


def _versions(request: Request, business_id: UUID) -> tuple[UUID, ...]:
    service = getattr(request.app.state, "modeling_service", None)
    if not isinstance(service, ModelingService):
        raise HTTPException(503, "modeling service is not configured")
    return tuple(version.id for version in service.versions(business_id))


@router.get("/{business_id}/data-access", response_model=DataAccessResponse)
def get_data_access(business_id: UUID, access: AccessDependency) -> DataAccessResponse:
    return _response(*access.data_access(business_id))


@router.put("/{business_id}/data-access", response_model=DataAccessResponse)
def replace_data_access(
    business_id: UUID,
    body: DataAccessReplacement,
    request: Request,
    access: AccessDependency,
) -> DataAccessResponse:
    versions = _versions(request, business_id)
    if body.rules and not versions:
        # Rules bind to frozen versions; without one they would be accepted and silently dropped.
        raise HTTPException(409, {"code": "data_access_requires_frozen_version"})
    return _response(
        *access.replace_data_access(
            business_id,
            tuple(rule.model_dump(mode="json") for rule in body.rules),
            body.expected_version,
            versions,
        )
    )
