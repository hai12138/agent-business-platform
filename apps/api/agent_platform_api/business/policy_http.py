"""Policy-only admission classification and response privacy; never grants authority."""
import re

from starlette.responses import JSONResponse
from starlette.types import Message, Send

_ROOT = r"/v1/businesses/[^/]+/permission-policies"
_ERRORS = {
    401: ("authentication_required", "Verified authentication is required."),
    403: ("policy_access_denied", "Current policy access is denied."),
    404: ("policy_not_found", "The requested policy record is unavailable."),
    422: ("policy_request_invalid", "The policy request is invalid."),
    503: ("policy_store_unavailable", "Policy state is unavailable; do not retry a pending write."),
}
_PRIVATE = [(b"cache-control", b"no-store"), (b"pragma", b"no-cache")]


def is_policy_read(method: str, path: str) -> bool:
    return method == "GET" and re.fullmatch(_ROOT +
        r"(?:/(?:commands/[^/]+|[^/]+(?:/(?:versions(?:/[^/]+)?|impact))?))?", path) is not None


def policy_error(status: int) -> JSONResponse:
    status = status if status in _ERRORS else (503 if status >= 500 else 422)
    code, message = _ERRORS[status]
    return JSONResponse({"detail": {"code": code, "message": message}}, status_code=status,
                        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None)


def policy_response_send(path: str, send: Send) -> Send:
    if re.fullmatch(_ROOT + r"(?:/.*)?", path) is None:
        return send
    error: JSONResponse | None = None
    emitted = False

    async def private_send(message: Message) -> None:
        nonlocal error, emitted
        if message["type"] == "http.response.start":
            message = dict(message)
            if message["status"] >= 400:
                error = policy_error(message["status"])
                message.update(status=error.status_code, headers=error.raw_headers)
            message["headers"] = [(k, v) for k, v in message.get("headers", [])
                                  if k.lower() not in (b"cache-control", b"pragma")] + _PRIVATE
        if message["type"] == "http.response.body" and error is not None:
            if emitted:
                return
            emitted = True
            message = {"type": "http.response.body", "body": error.body, "more_body": False}
        await send(message)

    return private_send
