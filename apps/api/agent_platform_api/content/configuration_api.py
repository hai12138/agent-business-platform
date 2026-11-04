"""Normal source-processing selection over the existing immutable capture journal."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.business.domain import Definition

from .api import Actor
from .configuration import (
    CaptureConfiguredGeneration,
    ConfiguredGeneration,
    ExactConfigurationReference,
    LocalKnowledgeConfiguration,
)
from .configuration_service import ConfiguredGenerationService


class ConfigurationRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed = (
                {"revision", "limit", "offset"}
                if (request.method == "GET" and request.url.path.endswith("/generations"))
                else set()
            )
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(k)) != 1 for k in request.query_params
            ):
                return JSONResponse(
                    status_code=422,
                    content={"code": "invalid_content_query"},
                    headers={"Cache-Control": "no-store"},
                )
            try:
                result = await original(request)
            except RequestValidationError:
                result = JSONResponse(status_code=422, content={"code": "invalid_content_input"})
            result.headers["Cache-Control"] = "no-store"
            return result

        return handler


router = APIRouter(tags=["content-source-processing"], route_class=ConfigurationRoute)
BASE = "/v1/knowledge-assets/{asset_id}/source-processing"


def get_configurations(request: Request) -> ConfiguredGenerationService:
    get_access(request)
    result = getattr(request.app.state, "configured_generation_service", None)
    if not isinstance(result, ConfiguredGenerationService):
        raise HTTPException(503, "source processing unavailable")
    return result


Service = Annotated[ConfiguredGenerationService, Depends(get_configurations)]


class ConfigurationOption(Definition):
    reference: ExactConfigurationReference
    configuration: LocalKnowledgeConfiguration


class Options(Definition):
    asset_id: UUID
    source_revision: int = Field(ge=1)
    configurations: tuple[ConfigurationOption, ...] = Field(max_length=32)


class Generations(Definition):
    asset_id: UUID
    source_revision: int = Field(ge=1)
    items: tuple[ConfiguredGeneration, ...] = Field(max_length=50)
    next_offset: int | None


@router.get(BASE + "/options", response_model=Options)
def options(asset_id: UUID, service: Service, actor: Actor) -> Options:
    revision, choices = service.options(asset_id, actor, uuid4())
    return Options(
        asset_id=asset_id,
        source_revision=revision,
        configurations=tuple(
            ConfigurationOption(reference=item.reference(), configuration=item) for item in choices
        ),
    )


@router.get(BASE + "/generations", response_model=Generations)
def generations(
    asset_id: UUID,
    service: Service,
    actor: Actor,
    revision: Annotated[int, Query(ge=1)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> Generations:
    values, following = service.page(asset_id, revision, actor, uuid4(), limit=limit, offset=offset)
    return Generations(
        asset_id=asset_id, source_revision=revision, items=values, next_offset=following
    )


@router.post(BASE + "/generations", response_model=ConfiguredGeneration, status_code=201)
def capture(
    asset_id: UUID, body: CaptureConfiguredGeneration, service: Service, actor: Actor
) -> ConfiguredGeneration:
    return service.capture(asset_id, body, actor, uuid4())


@router.get(BASE + "/receipts/{key}", response_model=ConfiguredGeneration)
def receipt(asset_id: UUID, key: UUID, service: Service, actor: Actor) -> ConfiguredGeneration:
    return service.receipt(asset_id, key, actor, uuid4())
