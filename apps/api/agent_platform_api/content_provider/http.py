"""Explicit internal application factory; never mounted by the ordinary platform API."""

from typing import Protocol
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from pydantic import SecretStr

from .domain import BrokerError


class EngineIdentity(Protocol):
    async def require(self, request: Request) -> UUID:
        """Deployment-owned authenticated engine identity, not a caller-supplied header/body ID."""
        ...


class EmbeddingBroker(Protocol):
    def execute(self, token: SecretStr, engine: UUID, raw: bytes, trace_id: UUID) -> bytes: ...


def create_broker_app(service: EmbeddingBroker, identity: EngineIdentity | None = None) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/v1/embeddings")
    async def embeddings(request: Request) -> Response:
        try:
            if identity is None:
                raise BrokerError()
            if (
                request.headers.get("content-type", "").split(";", 1)[0].strip()
                != "application/json"
            ):
                raise BrokerError("content_provider_invalid_request")
            if request.headers.get("content-encoding", "identity") != "identity":
                raise BrokerError("content_provider_invalid_request")
            authorization = request.headers.getlist("authorization")
            if len(authorization) != 1 or not authorization[0].startswith("Bearer "):
                raise BrokerError("content_provider_denied")
            engine = await identity.require(request)
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > 65536:
                    raise BrokerError("content_provider_invalid_request")
            # Blocking provider work is isolated from the event loop; no ambient transaction.
            from starlette.concurrency import run_in_threadpool

            body = await run_in_threadpool(
                service.execute, SecretStr(authorization[0][7:]), engine, bytes(raw), uuid4()
            )
            return Response(
                body, media_type="application/json", headers={"Cache-Control": "no-store"}
            )
        except BrokerError as error:
            status = 400 if error.code == "content_provider_invalid_request" else 503
            if error.code == "content_provider_denied":
                status = 403
            return JSONResponse(
                {"code": error.code}, status_code=status, headers={"Cache-Control": "no-store"}
            )
        except Exception:
            return JSONResponse(
                {"code": "content_provider_unavailable"},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )

    return app
