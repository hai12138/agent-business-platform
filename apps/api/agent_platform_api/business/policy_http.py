"""Policy-only admission classification and response privacy; never grants authority."""
import json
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
_CONFLICTS = {
    "policy_etag_conflict": "Policy state changed; reread before a new command.",
    "policy_idempotency_conflict": "The command key is already bound to another request.",
    "policy_state_conflict": "The policy already has the requested state.",
    "policy_dependency_unavailable": "A required policy dependency is unavailable.",
}
_PRIVATE = [(b"cache-control", b"no-store"), (b"pragma", b"no-cache")]


def is_policy_read(method: str, path: str) -> bool:
    return method == "GET" and re.fullmatch(_ROOT +
        r"(?:/(?:commands/[^/]+|[^/]+(?:/(?:versions(?:/[^/]+)?|impact))?))?", path) is not None


def is_policy_write(method: str, path: str) -> bool:
    return method == "POST" and re.fullmatch(
        _ROOT + r"(?:/[^/]+/(?:revisions|enable|disable))?", path) is not None


def policy_error(status: int, code: str | None = None) -> JSONResponse:
    if status == 409 and code in _CONFLICTS:
        return JSONResponse({"detail": {"code": code, "message": _CONFLICTS[code]}},
                            status_code=409)
    if status == 409:
        status = 503
    status = status if status in _ERRORS else (503 if status >= 500 else 422)
    code, message = _ERRORS[status]
    return JSONResponse({"detail": {"code": code, "message": message}}, status_code=status,
                        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None)


def policy_write_error(code: str) -> JSONResponse:
    status = 409 if code in _CONFLICTS else {
        "policy_not_found": 404, "policy_request_invalid": 422,
    }.get(code, 503)
    return policy_error(status, code)


def _conflict(body: bytes) -> JSONResponse:
    try:
        value = json.loads(body)
        detail = value.get("detail") if isinstance(value, dict) else None
        code = detail.get("code") if isinstance(detail, dict) else None
        return policy_error(409, code if isinstance(code, str) else None)
    except (ValueError, RecursionError):
        return policy_error(503)


def policy_response_send(path: str, send: Send) -> Send:
    if re.fullmatch(_ROOT + r"(?:/.*)?", path) is None:
        return send
    error: JSONResponse | None = None
    emitted = False
    conflict = False
    buffered = bytearray()
    oversized = False

    async def private_send(message: Message) -> None:
        nonlocal error, emitted, conflict, oversized
        if message["type"] == "http.response.start" and message["status"] == 409:
            conflict = True
            return
        if conflict and message["type"] == "http.response.body":
            if emitted:
                return
            chunk = message.get("body", b"")
            if len(buffered) + len(chunk) > 2048:
                oversized = True
                buffered.clear()
            if not oversized:
                buffered.extend(chunk)
            if message.get("more_body", False):
                return
            error = policy_error(503) if oversized else _conflict(bytes(buffered))
            emitted = True
            await send({"type": "http.response.start", "status": error.status_code,
                        "headers": error.raw_headers + _PRIVATE})
            await send({"type": "http.response.body", "body": error.body, "more_body": False})
            return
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
