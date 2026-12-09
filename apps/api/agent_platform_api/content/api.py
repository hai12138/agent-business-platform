from collections.abc import Callable, Coroutine
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject

from .disposition import attachment_response
from .domain import (
    AssetPage,
    AssetRecord,
    Capabilities,
    CommandReceipt,
    ContentError,
    CreateAsset,
    DisableAsset,
    DisableFile,
    FileRecord,
    IntentPage,
    Operation,
    ProcessingIntent,
    StartIngestion,
    UpdateAsset,
    Upload,
)
from .extraction import DocumentText, extract_document
from .ragflow_index import RagflowIndexService
from .service import ContentService
from .web_capture import CaptureWebSource, WebCaptureService, WebOrigin


class ContentRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            allowed: set[str] = set()
            if request.method == "GET":
                if request.url.path.endswith("/knowledge-assets"):
                    allowed = {"limit", "offset"}
                elif "/content-command-receipts/" in request.url.path:
                    allowed = {"operation", "scope_id"}
                elif request.url.path.startswith(("/v1/conversations/", "/v1/business-instances/")):
                    if request.url.path.endswith("/attachments"):
                        allowed = {"limit", "offset"}
                    elif "/attachment-receipts/" in request.url.path:
                        allowed = {"operation"}
            if set(request.query_params) - allowed or any(
                len(request.query_params.getlist(key)) != 1
                for key in request.query_params
            ):
                return JSONResponse(
                    status_code=422, content={"code": "invalid_content_query"}
                )
            try:
                return await original(request)
            except RequestValidationError:
                # Validation must never reflect original bytes or caller-supplied credentials.
                return JSONResponse(
                    status_code=422, content={"code": "invalid_content_input"}
                )

        return handler


router = APIRouter(tags=["content"], route_class=ContentRoute)


def get_service(request: Request) -> ContentService:
    get_access(request)
    service = getattr(request.app.state, "content_service", None)
    if not isinstance(service, ContentService):
        raise HTTPException(503, "content service is not configured")
    return service


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


def get_index(request: Request) -> RagflowIndexService:
    get_access(request)
    service = getattr(request.app.state, "ragflow_index", None)
    if not isinstance(service, RagflowIndexService):
        raise HTTPException(503, "knowledge engine is not configured")
    return service


class EngineRetrieval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=5, ge=1, le=10)


class PublishKnowledge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)
    coverage: list[str] = Field(min_length=1, max_length=8)


Service = Annotated[ContentService, Depends(get_service)]
Index = Annotated[RagflowIndexService, Depends(get_index)]
Actor = Annotated[Subject, Depends(get_subject)]


def get_web_capture(request: Request) -> WebCaptureService:
    get_access(request)
    service = getattr(request.app.state, "web_capture_service", None)
    if not isinstance(service, WebCaptureService):
        raise HTTPException(503, "web capture is not configured")
    return service


@router.post("/v1/web-source-captures", response_model=CommandReceipt, status_code=201)
def capture_web(
    body: CaptureWebSource,
    service: Annotated[WebCaptureService, Depends(get_web_capture)],
    actor: Actor,
) -> CommandReceipt:
    return service.capture(body, actor, uuid4())


@router.get("/v1/files/{identity}/web-origin", response_model=WebOrigin)
def web_origin(
    identity: UUID, service: Annotated[WebCaptureService, Depends(get_web_capture)], actor: Actor,
    response: Response,
) -> WebOrigin:
    response.headers["Cache-Control"] = "no-store"
    return service.origin(identity, actor, uuid4())


@router.get("/v1/content-capabilities", response_model=Capabilities)
def capabilities(service: Service, actor: Actor) -> Capabilities:
    return service.capabilities(actor)


@router.post("/v1/files", response_model=CommandReceipt, status_code=201)
def upload(body: Upload, service: Service, actor: Actor) -> CommandReceipt:
    return service.upload(body, actor, uuid4())


@router.get("/v1/files/{identity}", response_model=FileRecord)
def file(identity: UUID, service: Service, actor: Actor) -> FileRecord:
    return service.file(identity, actor, uuid4())


@router.get("/v1/files/{identity}/content", response_class=Response)
def download(identity: UUID, service: Service, actor: Actor) -> Response:
    record, data = service.download(identity, actor, uuid4())
    return attachment_response(record.name, record.media_type, data)


@router.get("/v1/files/{identity}/text", response_model=DocumentText)
def document_text(
    identity: UUID, service: Service, actor: Actor, response: Response
) -> DocumentText:
    record, data = service.download(identity, actor, uuid4())
    response.headers["Cache-Control"] = "no-store"
    return extract_document(record, data)


@router.post("/v1/files/{identity}/disable", response_model=CommandReceipt)
def disable_file(
    identity: UUID, body: DisableFile, service: Service, actor: Actor
) -> CommandReceipt:
    return service.disable("file", identity, body, actor, uuid4())


@router.get("/v1/knowledge-assets", response_model=AssetPage)
def assets(
    service: Service,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AssetPage:
    return service.page(actor, uuid4(), limit, offset)


@router.post("/v1/knowledge-assets", response_model=CommandReceipt, status_code=201)
def create(body: CreateAsset, service: Service, actor: Actor) -> CommandReceipt:
    return service.create(body, actor, uuid4())


@router.get("/v1/knowledge-assets/{identity}", response_model=AssetRecord)
def asset(identity: UUID, service: Service, actor: Actor) -> AssetRecord:
    return service.asset(identity, actor, uuid4())


@router.put("/v1/knowledge-assets/{identity}", response_model=CommandReceipt)
def update(
    identity: UUID, body: UpdateAsset, service: Service, actor: Actor
) -> CommandReceipt:
    return service.update(identity, body, actor, uuid4())


@router.get(
    "/v1/knowledge-assets/{identity}/revisions/{revision}", response_model=AssetRecord
)
def revision(
    identity: UUID,
    revision: Annotated[int, Path(ge=1)],
    service: Service,
    actor: Actor,
) -> AssetRecord:
    return service.asset(identity, actor, uuid4(), revision)


@router.get("/v1/knowledge-assets/{identity}/ingestions", response_model=IntentPage)
def intents(identity: UUID, service: Service, actor: Actor) -> IntentPage:
    return service.intents(identity, actor, uuid4())


@router.get("/v1/knowledge-assets/{identity}/engine-index")
def engine_index(identity: UUID, service: Index, actor: Actor) -> dict[str, object]:
    return service.status(identity, actor, uuid4())


@router.post("/v1/knowledge-assets/{identity}/engine-index")
def build_engine_index(identity: UUID, service: Index, actor: Actor) -> dict[str, object]:
    return service.build(identity, actor, uuid4())


@router.post("/v1/knowledge-assets/{identity}/publications")
def publish_knowledge(
    identity: UUID, body: PublishKnowledge, service: Index, actor: Actor
) -> dict[str, object]:
    return service.publish(identity, body.expected_revision, body.coverage, actor, uuid4())


@router.post("/v1/knowledge-assets/{identity}/engine-retrieval")
def engine_retrieval(
    identity: UUID, body: EngineRetrieval, service: Index, actor: Actor
) -> dict[str, object]:
    return service.retrieve(identity, body.query, body.limit, actor, uuid4())


@router.post(
    "/v1/knowledge-assets/{identity}/ingestions", response_model=CommandReceipt
)
def capture(
    identity: UUID, body: StartIngestion, service: Service, actor: Actor
) -> CommandReceipt:
    return service.capture(identity, body, actor, uuid4())


@router.get(
    "/v1/knowledge-assets/{identity}/ingestions/{intent_id}",
    response_model=ProcessingIntent,
)
def intent(
    identity: UUID, intent_id: UUID, service: Service, actor: Actor
) -> ProcessingIntent:
    return service.intent(identity, intent_id, actor, uuid4())


class SetPublic(BaseModel):
    model_config = ConfigDict(extra="forbid")
    public: bool


@router.put("/v1/knowledge-assets/{identity}/public", response_model=AssetRecord)
def set_asset_public(
    identity: UUID, body: SetPublic, service: Service, actor: Actor
) -> AssetRecord:
    return service.set_public(identity, body.public, actor, uuid4())


@router.post("/v1/knowledge-assets/{identity}/disable", response_model=CommandReceipt)
def disable_asset(
    identity: UUID,
    body: DisableAsset,
    service: Service,
    actor: Actor,
) -> CommandReceipt:
    return service.disable("knowledge_asset", identity, body, actor, uuid4())


@router.get("/v1/content-command-receipts/{key}", response_model=CommandReceipt)
def receipt(
    key: UUID,
    operation: Operation,
    scope_id: UUID,
    service: Service,
    actor: Actor,
) -> CommandReceipt:
    return service.receipt(key, operation, scope_id, actor, uuid4())


async def content_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, ContentError)
    return JSONResponse(status_code=error.status, content={"code": error.code})
