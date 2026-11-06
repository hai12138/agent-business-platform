from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from agent_platform_api.authorization.api import AccessDependency

from .models import AssetGraph, AssetPage, DirectoryQuery, Kind
from .repository import ResourceRepository

router = APIRouter(prefix="/v1/resources", tags=["resource-governance"])


def repository(request: Request) -> ResourceRepository:
    repo = getattr(request.app.state, "resource_repository", None)
    if not isinstance(repo, ResourceRepository):
        raise HTTPException(503, "resource_projection_unavailable")
    return repo


Repo = Annotated[ResourceRepository, Depends(repository)]


@router.get("/catalog", response_model=AssetPage)
def catalog(
    query: Annotated[DirectoryQuery, Query()], access: AccessDependency, repo: Repo
) -> AssetPage:
    return repo.projection(access).page(query)


@router.get("/graph/{kind}/{identity}", response_model=AssetGraph)
def graph(
    kind: Kind,
    identity: UUID,
    access: AccessDependency,
    repo: Repo,
    version: Annotated[str | None, Query(max_length=200)] = None,
) -> AssetGraph:
    return repo.projection(access).graph(kind, identity, version)
