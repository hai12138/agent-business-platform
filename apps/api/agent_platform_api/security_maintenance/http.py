import re
from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.responses import JSONResponse


def is_maintenance_path(path: str) -> bool:
    """Response privacy only; never a credential-body-limit or permission classifier."""
    return (
        re.fullmatch(
        r"/v1/(?:platform-users/[^/]+/profile|(?:organizations|organization-units)/[^/]+/metadata)"
        r"(?:/.*)?",
            path,
        )
        is not None
    )


class MetadataRoute(APIRoute):
    """Do not reflect personal input values in ordinary FastAPI validation errors."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()

        async def handler(request: Request) -> Response:
            if request.query_params:
                return JSONResponse({"code": "metadata_validation"}, status_code=422)
            try:
                return await original(request)
            except RequestValidationError:
                return JSONResponse({"code": "metadata_validation"}, status_code=422)

        return handler
