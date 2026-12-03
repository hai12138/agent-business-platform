"""Tenant ownership of resources, for list pages that show the owning tenant."""

from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict

from .authorization.api import AccessDependency
from .capability.authorization import capability_resource_id
from .capability.contracts import CapabilityReference
from .capability.management import ManagementAuthorization

router = APIRouter(prefix="/v1/tenancy", tags=["tenancy"])

Kind = Literal[
    "business",
    "agent",
    "knowledge_asset",
    "data_source",
    "enterprise_capability",
    "plugin_manifest",
    "notification_channel",
    "data_egress_policy",
    "service_identity",
    "dataset",
]
MAX_IDS = 200
# Resource type of the per-row read decision the matching list endpoint makes.
_READ_TYPE = {"agent": "agent_definition"}


class OwnershipItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    tenant_id: UUID | None
    tenant_name: str | None


class OwnershipResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[OwnershipItem]


def _readable(request: Request, access: Any, kind: str, identity: UUID) -> bool:
    if kind == "business":
        return bool(access.decide("read", "business_definition", identity).allowed)
    if kind == "service_identity":
        return bool(access.decide("read", "service_identity", identity).allowed)
    resource = _READ_TYPE.get(kind, kind)
    target = identity
    if kind == "enterprise_capability":
        registry = getattr(request.app.state, "capability_registry", None)
        versions = registry.versions(identity) if registry is not None else ()
        if not versions:
            return False
        latest = max(value.version for value in versions)
        target = capability_resource_id(CapabilityReference(capability_id=identity, version=latest))
    return bool(
        ManagementAuthorization(access).decision("read", resource, target).allowed  # type: ignore[arg-type]
    )


@router.get("/ownership", response_model=OwnershipResponse)
def ownership(
    request: Request,
    access: AccessDependency,
    type: Annotated[Kind, Query()],
    ids: Annotated[str, Query(max_length=MAX_IDS * 37)],
) -> OwnershipResponse:
    try:
        wanted = list(dict.fromkeys(UUID(part) for part in ids.split(",") if part))
    except ValueError:
        raise HTTPException(422, "Invalid ids.") from None
    if not wanted or len(wanted) > MAX_IDS:
        raise HTTPException(422, "Between 1 and 200 ids are required.")
    references = getattr(request.app.state, "reference_tenants", None)
    if references is None:
        raise HTTPException(503, "tenancy service is not configured")
    owners = references.tenants_of(type, wanted)
    names = {tenant: name for tenant, name in access.directory.tenant_names(None)}
    items = [
        OwnershipItem(
            id=identity, tenant_id=owners[identity], tenant_name=names.get(owners[identity])
        )
        for identity in wanted
        if identity in owners and _readable(request, access, type, identity)
    ]
    return OwnershipResponse(items=items)
