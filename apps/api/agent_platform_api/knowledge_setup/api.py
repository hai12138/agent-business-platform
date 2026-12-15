"""Knowledge setup on a container installation: the administrator picks the embedding model.

The model-independent half is done by `abp install/upgrade` (RAGFlow service token).
`POST /v1/knowledge-setup` runs the model half in this process with the caller as the approver,
then lets the process exit so the restart policy brings it back with the knowledge profile."""

from __future__ import annotations

import logging
import os
import signal
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.model_governance.service import ModelGovernanceService

logger = logging.getLogger(__name__)
SECRETS_DIR = Path("/run/abp/secrets")
RESTART_DELAY = 1.5
FORCE_EXIT_DELAY = 20.0

router = APIRouter(tags=["knowledge-setup"])


class EmbeddingModel(BaseModel):
    id: str
    name: str


class SetupState(BaseModel):
    state: Literal["unavailable", "ready", "enabled"]
    embedding_model: EmbeddingModel | None = None


class EnableBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    embedding_model_id: UUID


class Restarting(BaseModel):
    state: Literal["restarting"] = "restarting"


def knowledge_enabled(secrets_dir: Path | None = None) -> bool:
    """The marker `KnowledgeSetup.state` reports as 已启用 (written when the model half is done)."""
    return ((secrets_dir or SECRETS_DIR) / "content" / "enabled.json").exists()


def graceful_exit() -> None:
    """SIGTERM to this process once the response has flushed; a hard exit if it does not stop."""

    def terminate() -> None:
        os.kill(os.getpid(), signal.SIGTERM)
        threading.Timer(FORCE_EXIT_DELAY, lambda: os._exit(0)).start()

    timer = threading.Timer(RESTART_DELAY, terminate)
    timer.daemon = True
    timer.start()


class KnowledgeSetup:
    def __init__(
        self,
        dsn: str,
        governance: ModelGovernanceService,
        *,
        secrets_dir: Path = SECRETS_DIR,
        restart: Callable[[], None] = graceful_exit,
        phase: Callable[..., list[str]] | None = None,
    ) -> None:
        self.dsn, self.governance, self.secrets_dir = dsn, governance, secrets_dir
        self.restart, self._phase = restart, phase
        self._lock = threading.Lock()

    def _tools(self) -> Any:
        from tools.deploy import init_content

        return init_content

    def state(self) -> SetupState:
        tools = self._tools()
        if tools.model_enabled(self.secrets_dir):
            import json

            marker = json.loads((self.secrets_dir / "content" / "enabled.json").read_text())
            return SetupState(
                state="enabled",
                embedding_model=EmbeddingModel(
                    id=str(marker.get("model_id", "")), name=str(marker.get("model", ""))
                ),
            )
        return SetupState(state="ready" if tools.engine_ready(self.secrets_dir) else "unavailable")

    def read(self, subject: Subject) -> SetupState:
        self.governance.require(subject, "registry", "create", None, "TEST", uuid4())
        return self.state()

    def enable(self, subject: Subject, model_id: UUID) -> Restarting:
        trace = uuid4()
        self.governance.require(subject, "registry", "update", model_id, "TEST", trace)
        tools = self._tools()
        if not self._lock.acquire(blocking=False):
            raise SetupError("knowledge_setup_busy", 409)
        try:
            state = self.state()
            if state.state == "enabled":
                raise SetupError("knowledge_already_enabled", 409)
            if state.state != "ready":
                raise SetupError("knowledge_setup_unavailable", 409)
            import psycopg

            with psycopg.connect(self.dsn) as connection:
                login, tenant = tools.admin_identity(connection, subject.id)
            try:
                (self._phase or tools.model_phase)(
                    self.dsn,
                    self.secrets_dir,
                    admin=subject.id,
                    tenant=tenant,
                    login=login,
                    model_key=str(model_id),
                    reason=tools.UI_REASON.format(login=login),
                )
            except tools.InitError as error:
                raise SetupError(error.code, 409, str(error)) from error
            except KnowledgeEngineError as error:
                raise SetupError("knowledge_engine_unready", 409, str(error)) from error
        finally:
            self._lock.release()
        self.restart()
        return Restarting()


class SetupError(Exception):
    def __init__(self, code: str, status: int, detail: str = "") -> None:
        super().__init__(code)
        self.code, self.status, self.detail = code, status, detail


def get_setup(request: Request) -> KnowledgeSetup | None:
    get_access(request)
    state = request.app.state
    setup = getattr(state, "knowledge_setup", None)
    if isinstance(setup, KnowledgeSetup):
        return setup
    # Built on first use: the model governance service is composed after the routes are installed.
    dsn = getattr(state, "knowledge_setup_dsn", None)
    governance = getattr(state, "model_governance", None)
    if dsn and isinstance(governance, ModelGovernanceService):
        state.knowledge_setup = KnowledgeSetup(dsn, governance)
        return state.knowledge_setup  # type: ignore[no-any-return]
    return None


def get_subject(request: Request) -> Subject:
    return get_access(request).current_subject()


Setup = Annotated[KnowledgeSetup | None, Depends(get_setup)]
Actor = Annotated[Subject, Depends(get_subject)]


@router.get("/v1/knowledge-setup", response_model=SetupState)
def read_setup(setup: Setup, actor: Actor, request: Request) -> SetupState:
    if setup is None:
        return SetupState(state="unavailable")
    try:
        return setup.read(actor)
    except AccessDeniedError:
        raise HTTPException(403, "denied") from None


@router.post("/v1/knowledge-setup", response_model=Restarting, status_code=202)
def enable_setup(body: EnableBody, setup: Setup, actor: Actor) -> Restarting:
    if setup is None:
        return JSONResponse(  # type: ignore[return-value]
            status_code=409, content={"code": "knowledge_setup_unavailable"}
        )
    try:
        return setup.enable(actor, body.embedding_model_id)
    except AccessDeniedError:
        raise HTTPException(403, "denied") from None
    except SetupError as error:
        # The shape the web http layer reads: a top-level finite `code`.
        return JSONResponse(  # type: ignore[return-value]
            status_code=error.status, content={"code": error.code}
        )
    except HTTPException:
        raise
    except Exception as error:
        logger.warning("knowledge_setup_failed: %s", type(error).__name__)
        return JSONResponse(  # type: ignore[return-value]
            status_code=500, content={"code": "knowledge_setup_failed"}
        )


def install_knowledge_setup(application: Any, dsn: str, *, container: bool) -> None:
    """Routes always (local: `unavailable`); the service only on a container installation."""
    application.include_router(router)
    if container:
        application.state.knowledge_setup_dsn = dsn
