"""Explicit node knowledge reads on the existing authenticated task surface."""

from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from agent_platform_api.content.api import Actor, ContentRoute
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.published_knowledge import PlatformPublishedKnowledge
from agent_platform_api.content.service import ContentService
from agent_platform_api.persistence.task_knowledge import PostgresTaskKnowledge

from .api import get_runtime
from .task_knowledge import NodeKnowledgeEvidence, ReadNodeKnowledge, TaskKnowledgeService


class KnowledgeReadRoute(ContentRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            try:
                result = await original(request)
            except ContentError as error:
                result = JSONResponse(status_code=error.status, content={"code": error.code})
            result.headers["Cache-Control"] = "no-store"
            return result

        return handler


router = APIRouter(tags=["task-knowledge"], route_class=KnowledgeReadRoute)
BASE = "/v1/human-tasks/{task_id}/knowledge"


def get_service(request: Request) -> TaskKnowledgeService:
    runtime = get_runtime(request)
    content = getattr(request.app.state, "content_service", None)
    knowledge = getattr(request.app.state, "agent_knowledge", None)
    if runtime.tasks is None or not isinstance(content, ContentService) or knowledge is None:
        raise HTTPException(503, "task knowledge is not configured")
    return TaskKnowledgeService(
        runtime.tasks,
        PlatformPublishedKnowledge(content, documents=True),
        PostgresTaskKnowledge(content.repository),
        knowledge,
    )


Service = Annotated[TaskKnowledgeService, Depends(get_service)]


@router.get(BASE)
def configuration(task_id: UUID, service: Service, actor: Actor) -> dict[str, object]:
    value = service.configuration(task_id, actor, uuid4())
    return {
        "configuration": value.model_dump(mode="json"),
        "digest": digest(value.model_dump(mode="json")),
    }


@router.post(BASE + "/reads", status_code=201, response_model=NodeKnowledgeEvidence)
def read(
    task_id: UUID, body: ReadNodeKnowledge, service: Service, actor: Actor
) -> NodeKnowledgeEvidence:
    return service.read(task_id, body, actor, uuid4())


@router.get(BASE + "/receipts/{key}", response_model=NodeKnowledgeEvidence)
def receipt(task_id: UUID, key: UUID, service: Service, actor: Actor) -> NodeKnowledgeEvidence:
    return service.receipt(task_id, key, actor, uuid4())
