from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Callable
from contextlib import nullcontext
from contextvars import Context, copy_context
from dataclasses import dataclass, replace
from typing import Any, Literal, cast
from uuid import UUID

from anyio import CancelScope, CapacityLimiter, to_thread
from anyio.lowlevel import RunVar
from fastapi.encoders import jsonable_encoder
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agent_platform_api.account_labels.http import ROOT as ACCOUNT_LABEL_ROOT
from agent_platform_api.account_labels.http import is_account_label_path, read_account_body
from agent_platform_api.authentication import (
    AccountNotProvisionedError,
    AuthenticationError,
    IdentityProviderUnavailableError,
)
from agent_platform_api.business.policy_http import (
    is_policy_read,
    is_policy_write,
    policy_response_send,
)
from agent_platform_api.persistence.connection import platform_shared_latch
from agent_platform_api.security_directory.http import is_directory_read
from agent_platform_api.security_maintenance.http import is_maintenance_path as _maintenance_path

from .application import AccessApplication, Operation
from .domain import AuthorizationDecision, DecisionEffect
from .errors import (
    AccessConflictError,
    AccessDeniedError,
    CrossTenantReferenceError,
    DataAccessDuplicateSubjectError,
    InvalidPolicyRowError,
    LastAdministratorError,
    TenantNotAllowedError,
    TenantSelectionRequiredError,
)

_REQUEST_LIMIT = 1_048_576
_RESPONSE_LIMIT = 8_388_608
# A test set of up to 1000 cases (CR-ROUTING-EVAL-LIMIT-20261216).
_ROUTING_EVALUATION_REQUEST_LIMIT = 8_388_608
_CREDENTIAL_REQUEST_LIMIT = 16_384
_PRIVATE_HEADERS = [(b"cache-control", b"no-store"), (b"pragma", b"no-cache")]
_ENTRY_LIMITER: RunVar[CapacityLimiter] = RunVar("access_transaction_entry_limiter")


def _credential_path(path: str) -> bool:
    # Privacy covers malformed methods/suffixes too; admission below stays exact.
    return (
        path == "/v1/model-registry/configuration"
        or path == "/v1/people"
        or re.fullmatch(
            r"/v1/model-registry/[^/]+/(?:credential|connection-tests|configuration)(?:/.*)?",
            path,
        )
        is not None
        or re.fullmatch(r"/v1/platform-users/[^/]+/account/password", path) is not None
    )


def _account_path(path: str) -> bool:
    return (
        path == "/v1/people"
        or re.fullmatch(
            r"/v1/platform-users/[^/]+/account(?:/(?:password|status|link))?",
            path,
        )
        is not None
    )


def _credential_route(method: str, path: str) -> bool:
    root = r"/v1/model-registry/[^/]+"
    return (
        method == "POST"
        and re.fullmatch(r"/v1/model-registry(?:/[^/]+)?/configuration", path) is not None
        or method in ("GET", "POST")
        and re.fullmatch(root + r"/credential", path) is not None
        or method == "GET"
        and re.fullmatch(root + r"/credential/reveal-status", path) is not None
        or method == "POST"
        and re.fullmatch(root + r"/credential/reveal", path) is not None
        or method == "POST"
        and re.fullmatch(root + r"/credential/revoke", path) is not None
        or method == "POST"
        and re.fullmatch(root + r"/connection-tests(?:/(?:confirm|setup-preview|invoke))?", path)
        is not None
        or method == "GET"
        and re.fullmatch(root + r"/connection-tests/[^/]+", path) is not None
    )


@dataclass(frozen=True)
class _ListFilter:
    resource_type: str
    target_field: str = "id"
    parent_id: UUID | None = None
    user_id: UUID | None = None
    role_kind: str | None = None


@dataclass(frozen=True)
class _Route:
    operation: Operation | None
    list_filter: _ListFilter | None = None
    extra: tuple[Operation, ...] = ()


logger = logging.getLogger(__name__)


class _RejectedResponse(AccessDeniedError):
    def __init__(self, messages: list[Message], decision: AuthorizationDecision | None) -> None:
        super().__init__(decision)
        self.messages = messages


class _BodyTooLarge(ValueError):
    pass


TURN_STREAM_PATH = (
    "/v1/turn-streams"  # authorized by a single-use ticket; streams outside the access context
)
VISITOR_PREFIX = "/v1/visit/"  # anonymous visitors: signed cookie, never a bearer token


class AccessMiddleware:
    """Production HTTP boundary: an unconfigured protected API never falls back to open access."""

    def __init__(
        self,
        app: ASGIApp,
        access: AccessApplication | None,
        content_request_limit: int = 3145728,
    ) -> None:
        self.app = app
        self.access = access
        if type(content_request_limit) is not int or not 1 <= content_request_limit <= 75_000_000:
            raise ValueError("content_request_limit_outside_tested_envelope")
        self.content_request_limit = content_request_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = _application_path(scope)
        if scope["type"] == "http":
            send = policy_response_send(path, send)
        protected = (
            (path == "/v1" or path.startswith("/v1/"))
            and path != TURN_STREAM_PATH
            and not path.startswith(VISITOR_PREFIX)
        )
        private = _credential_path(path)
        account_private = is_account_label_path(path)
        if (
            private
            or account_private
            or _processing_control_path(path)
            or re.fullmatch(r"/v1/knowledge-assets/[^/]+/live-[^/]+(?:/[^/]+)?", path) is not None
            or re.fullmatch(r"/v1/knowledge-assets/[^/]+/live-v2(?:/[^/]+){1,2}", path) is not None
            or is_directory_read(scope.get("method", ""), path)
            or path.startswith("/v1/release-center/")
            or path.startswith("/v1/operations/")
            or path.startswith("/v1/resources/")
            or re.fullmatch(r"/v1/model-policies/[^/]+/revisions/[1-9][0-9]*/execution", path)
            or _maintenance_path(path)
            or re.fullmatch(r"/v1/knowledge-assets/[^/]+/source-processing(?:/[^/]+){1,2}", path)
            is not None
            or re.fullmatch(r"/v1/knowledge-assets/[^/]+/execution(?:/[^/]+){1,3}", path)
            is not None
        ):
            original_send = send

            async def private_send(message: Message) -> None:
                if message["type"] == "http.response.start":
                    message = dict(message)
                    message["headers"] = [
                        (key, value)
                        for key, value in message.get("headers", [])
                        if key.lower() not in (b"cache-control", b"pragma")
                    ] + _PRIVATE_HEADERS
                await original_send(message)

            send = private_send
        if scope["type"] == "websocket" and protected:
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http" or not protected:
            await self.app(scope, receive, send)
            return
        if self.access is None:
            await _error(scope, receive, send, 503, "access_unavailable")
            return
        try:
            token = _bearer(scope)
            body = (
                await read_account_body(receive)
                if account_private
                else await _body(
                    receive,
                    _CREDENTIAL_REQUEST_LIMIT
                    if private
                    else (
                        self.content_request_limit
                        if scope["method"] == "POST" and path == "/v1/files"
                        else _ROUTING_EVALUATION_REQUEST_LIMIT
                        if scope["method"] == "POST"
                        and re.fullmatch(
                            r"/v1/agent-runtime-configurations/[^/]+/routing-evaluations", path
                        )
                        else _REQUEST_LIMIT
                    ),
                )
            )
            latch = platform_shared_latch() if scope["method"] in ("GET", "HEAD") else nullcontext()
            with latch:
                messages = await self._protected(scope, body, token)
        except _RejectedResponse as error:
            messages = error.messages
        except IdentityProviderUnavailableError:
            await _error(scope, receive, send, 503, "identity_provider_unavailable")
            return
        except AccountNotProvisionedError:
            await _error(scope, receive, send, 401, "account_not_provisioned")
            return
        except AuthenticationError:
            await _error(scope, receive, send, 401, "authentication_required")
            return
        except AccessDeniedError as error:
            payload: dict[str, object] = {
                "code": "access_denied",
                "detail": "Access denied.",
            }
            if error.decision is not None:
                payload.update(cast(dict[str, object], jsonable_encoder(error.decision)))
            await JSONResponse(
                {"code": "access_denied"} if private or account_private else payload,
                status_code=403,
            )(scope, receive, send)
            return
        except TenantNotAllowedError:
            await _error(scope, receive, send, 403, "tenant_not_allowed")
            return
        except TenantSelectionRequiredError:
            await _error(scope, receive, send, 409, "tenant_selection_required")
            return
        except CrossTenantReferenceError:
            await _error(scope, receive, send, 409, "cross_tenant_reference")
            return
        except LastAdministratorError:
            await _error(scope, receive, send, 409, "last_administrator")
            return
        except AccessConflictError:
            await _error(scope, receive, send, 409, "access_conflict")
            return
        except DataAccessDuplicateSubjectError:
            await _error(scope, receive, send, 422, "data_access_duplicate_subject")
            return
        except InvalidPolicyRowError:
            await _error(scope, receive, send, 422, "invalid_policy_row")
            return
        except _BodyTooLarge:
            await _error(scope, receive, send, 413, "request_too_large")
            return
        except Exception:
            logger.exception("protected request failed: %s %s", scope["method"], scope["path"])
            await _error(scope, receive, send, 503, "access_unavailable")
            return
        for message in messages:
            await send(message)

    async def _protected(self, scope: Scope, body: bytes, token: str) -> list[Message]:
        assert self.access is not None
        access = self.access
        context = copy_context()
        tenant_header = next(
            (v.decode("latin-1") for k, v in scope["headers"] if k == b"x-tenant-id"), None
        )
        manager = (
            access.authenticated(token, tenant_header)
            if tenant_header
            else access.authenticated(token)
        )
        entered = False

        def enter() -> None:
            nonlocal entered
            manager.__enter__()
            entered = True

        try:
            # Lock waiters must not consume the pool needed by the current latch holder.
            await _thread_call(context, enter, limiter=_entry_limiter())
            route, admission = await _thread_call(context, _admit, access, scope, body)
            messages: list[Message] = []
            sent_body = False
            size = 0

            async def receive() -> Message:
                nonlocal sent_body
                if sent_body:
                    return {"type": "http.disconnect"}
                sent_body = True
                return {"type": "http.request", "body": body, "more_body": False}

            async def send(message: Message) -> None:
                nonlocal size
                if message["type"] not in ("http.response.start", "http.response.body"):
                    raise RuntimeError("unsupported protected response")
                size += len(message.get("body", b""))
                if size > _RESPONSE_LIMIT:
                    raise RuntimeError("protected response too large")
                messages.append(dict(message))

            async def invoke() -> None:
                await self.app(scope, receive, send)

            await _complete(asyncio.create_task(invoke(), context=context))
            status, response_body = _response(messages)
            if status >= 400:
                if admission is None and route.operation is not None:
                    admission = await _thread_call(
                        context,
                        access.decide,
                        route.operation.action,
                        route.operation.resource_type,
                        route.operation.resource_id,
                    )
                failed = (
                    None
                    if admission is None
                    else replace(
                        admission,
                        decision=DecisionEffect.DENY,
                        decision_code="request_failed",
                        reason="Access denied.",
                    )
                )
                if status >= 500:
                    if _identity_admin_unavailable(_application_path(scope), status, response_body):
                        response = JSONResponse(
                            {"code": "identity_admin_unavailable"}, status_code=503
                        )
                        messages = [
                            {
                                "type": "http.response.start",
                                "status": 503,
                                "headers": [
                                    (key, value)
                                    for key, value in response.raw_headers
                                    if key.lower() not in (b"cache-control", b"pragma")
                                ]
                                + _PRIVATE_HEADERS,
                            },
                            {
                                "type": "http.response.body",
                                "body": response.body,
                                "more_body": False,
                            },
                        ]
                    else:
                        response = JSONResponse(
                            {
                                "code": "access_unavailable",
                                **(
                                    {}
                                    if (
                                        _credential_path(_application_path(scope))
                                        or is_account_label_path(_application_path(scope))
                                    )
                                    else {"detail": "Protected access is unavailable."}
                                ),
                            },
                            status_code=503,
                        )
                        messages = [
                            {
                                "type": "http.response.start",
                                "status": 503,
                                "headers": response.raw_headers,
                            },
                            {
                                "type": "http.response.body",
                                "body": response.body,
                                "more_body": False,
                            },
                        ]
                raise _RejectedResponse(messages, failed)
            if route.list_filter is not None:
                messages = await _thread_call(
                    context,
                    _filter_response,
                    access,
                    route.list_filter,
                    messages,
                )
        except BaseException as error:
            if entered:
                await _exit(context, manager, error)
            raise
        await _exit(context, manager, None)
        return messages


def _entry_limiter() -> CapacityLimiter:
    # A middleware instance may be reused by more than one event loop.
    try:
        return _ENTRY_LIMITER.get()
    except LookupError:
        limiter = CapacityLimiter(1)
        _ENTRY_LIMITER.set(limiter)
        return limiter


async def _complete[T](task: asyncio.Task[T]) -> T:
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # Neither raw Task.cancel() nor structured cancellation may leave a worker
        # using the request Context/connection while its transaction exits.
        with CancelScope(shield=True):
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except BaseException:
                    break
        if not task.cancelled():
            task.exception()  # Consume a failure that completed while cancellation drained.
        raise


async def _thread_call[T](
    context: Context,
    function: Callable[..., T],
    *args: Any,
    limiter: CapacityLimiter | None = None,
) -> T:
    return await _complete(
        asyncio.create_task(to_thread.run_sync(context.run, function, *args, limiter=limiter))
    )


async def _exit(context: Context, manager: Any, error: BaseException | None) -> None:
    # Exit deliberately uses the ordinary pool, never the contended entry limiter.
    await _thread_call(
        context,
        manager.__exit__,
        None if error is None else type(error),
        error,
        None if error is None else error.__traceback__,
    )


async def _error(scope: Scope, receive: Receive, send: Send, status: int, code: str) -> None:
    detail = "Authentication required." if status == 401 else "Protected request was not completed."
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    await JSONResponse(
        {"code": code}
        if (
            _credential_path(_application_path(scope))
            or is_account_label_path(_application_path(scope))
        )
        else {"code": code, "detail": detail},
        status_code=status,
        headers=headers,
    )(scope, receive, send)


def _bearer(scope: Scope) -> str:
    values = [value for key, value in scope.get("headers", []) if key.lower() == b"authorization"]
    if len(values) != 1:
        raise AuthenticationError()
    match = re.fullmatch(rb"(?i:Bearer) ([A-Za-z0-9\-._~+/]+=*)", values[0])
    if match is None:
        raise AuthenticationError()
    return match.group(1).decode("ascii")


async def _body(receive: Receive, limit: int = _REQUEST_LIMIT) -> bytes:
    result = bytearray()
    while True:
        message = await receive()
        if message["type"] != "http.request":
            raise AuthenticationError()
        chunk = message.get("body", b"")
        if len(result) + len(chunk) > limit:
            raise _BodyTooLarge()
        result.extend(chunk)
        if not message.get("more_body", False):
            return bytes(result)


def _identity_admin_unavailable(path: str, status: int, body: bytes) -> bool:
    if status != 503 or not _account_path(path):
        return False
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return False
    return isinstance(payload, dict) and payload == {"code": "identity_admin_unavailable"}


def _response(messages: list[Message]) -> tuple[int, bytes]:
    starts = [message for message in messages if message["type"] == "http.response.start"]
    bodies = [message for message in messages if message["type"] == "http.response.body"]
    if len(starts) != 1 or not bodies or bodies[-1].get("more_body", False):
        raise RuntimeError("incomplete protected response")
    return cast(int, starts[0]["status"]), b"".join(message.get("body", b"") for message in bodies)


def _admit(
    access: AccessApplication, scope: Scope, body: bytes
) -> tuple[_Route, AuthorizationDecision | None]:
    try:
        route = _route(scope["method"], _application_path(scope), body)
    except (ValueError, TypeError, KeyError):
        route = _Route(Operation("unknown", "unknown"))
    if route.operation is None:
        return route, None
    if route.list_filter is None:
        decision = access.require(route.operation)
    else:
        access.require_query(route.operation)
        decision = None
    for operation in route.extra:
        access.require(operation)
    return route, decision


def _application_path(scope: Scope) -> str:
    """Match the router's ASGI mount/root-path segment semantics without rewriting its scope."""
    path = cast(str, scope.get("path", ""))
    root_path = cast(str, scope.get("root_path", ""))
    if root_path and path.startswith(root_path):
        relative = path[len(root_path) :]
        if not relative or relative.startswith("/"):
            return relative
    return path


def _filter_response(
    access: AccessApplication, rule: _ListFilter, messages: list[Message]
) -> list[Message]:
    status, body = _response(messages)
    if status != 200:
        raise RuntimeError("unexpected protected query status")
    rows = json.loads(body)
    if not isinstance(rows, list):
        raise RuntimeError("unexpected protected query shape")
    visible: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise RuntimeError("unexpected protected query row")
        UUID(row["id"])
        target = UUID(row[rule.target_field])
        if rule.parent_id is not None and target != rule.parent_id:
            raise RuntimeError("query parent does not match")
        if rule.user_id is not None and UUID(row["platform_user_id"]) != rule.user_id:
            raise RuntimeError("query user does not match")
        if rule.role_kind is not None and row.get("role_kind") != rule.role_kind:
            raise RuntimeError("query role catalog does not match")
        if access.decide("read", rule.resource_type, target).allowed:
            visible.append(row)
    encoded = json.dumps(visible, separators=(",", ":")).encode("utf-8")
    start = next(dict(message) for message in messages if message["type"] == "http.response.start")
    start["headers"] = [
        (key, value) for key, value in start.get("headers", []) if key.lower() != b"content-length"
    ] + [(b"content-length", str(len(encoded)).encode())]
    return [start, {"type": "http.response.body", "body": encoded, "more_body": False}]


def _json_object(body: bytes) -> dict[str, object]:
    value = json.loads(body)
    if not isinstance(value, dict):
        raise ValueError("target selector requires an object")
    return value


def _uuid(value: object) -> UUID:
    if not isinstance(value, str):
        raise ValueError("target requires a stable ID")
    return UUID(value)


def _target(
    action: str,
    resource: str,
    kind: Literal["platform_user", "organization", "organization_unit"],
    target: UUID,
    organization_id: UUID | None = None,
) -> Operation:
    return Operation(
        action,
        resource,
        target_resource_type=kind,
        target_resource_id=target,
        context_organization_id=organization_id,
    )


def _content_live_route(method: str, path: str) -> bool:
    root = r"/v1/knowledge-assets/[^/]+"
    return (
        method == "GET"
        and re.fullmatch(root + r"/live-capabilities", path) is not None
        or method == "POST"
        and re.fullmatch(root + r"/live-commands", path) is not None
        or (
            method == "GET"
            and re.fullmatch(root + r"/live-command-receipts/[^/]+", path) is not None
        )
        or (
            method == "GET"
            and re.fullmatch(
                root + r"/live-v2/(?:capabilities|publication-requirements|command-receipts/[^/]+)",
                path,
            )
            is not None
        )
        or (
            method == "POST"
            and re.fullmatch(
                root + r"/live-v2/(?:commands|budget-offer|process-budget-offer)", path
            )
            is not None
        )
    )


def _content_configuration_route(method: str, path: str) -> bool:
    root = r"/v1/knowledge-assets/[^/]+/source-processing"
    return (
        method == "GET"
        and re.fullmatch(root + r"/(?:options|generations|receipts/[^/]+)", path) is not None
        or method == "POST"
        and re.fullmatch(root + r"/generations", path) is not None
    )


def _knowledge_execution_route(method: str, path: str) -> bool:
    root = r"/v1/knowledge-assets/[^/]+/execution"
    return (
        method == "GET"
        and re.fullmatch(
            root + r"/(?:offer|budgets|publications|(?:commands|reports|receipts|"
            r"budget-receipts|publication-receipts)/[^/]+)",
            path,
        )
        is not None
        or method == "POST"
        and re.fullmatch(root + r"/(?:budgets|commands|publications|commands/[^/]+/resume)", path)
        is not None
        or method in ("GET", "POST")
        and re.fullmatch(r"/v1/knowledge-assets/[^/]+/auto-process", path) is not None
        or method == "POST"
        and re.fullmatch(r"/v1/knowledge-assets/[^/]+/auto-process/stop", path) is not None
        or method == "GET"
        and re.fullmatch(r"/v1/knowledge-assets/[^/]+/document-deletions", path) is not None
        or method == "POST"
        and re.fullmatch(r"/v1/knowledge-assets/[^/]+/documents/[^/]+/deletion(?:/retry)?", path)
        is not None
    )


def _processing_control_path(path: str) -> bool:
    # Independent response privacy classification; credential body limits stay separate.
    return (
        re.fullmatch(
            r"/v1/knowledge-assets/[^/]+/ingestions/[^/]+/processing"
            r"(?:/cancel|/command-receipts/[^/]+)?",
            path,
        )
        is not None
    )


def _route(method: str, path: str, body: bytes) -> _Route:
    if method == "GET" and (
        path == "/v1/resources/catalog" or re.fullmatch(r"/v1/resources/graph/[^/]+/[^/]+", path)
    ):
        return _Route(None)  # Authenticated; projection checks every resource before returning it.
    if (
        method == "GET"
        and path in ("/v1/operations/summary", "/v1/operations/audit", "/v1/operations/runtime")
    ) or (
        method == "POST"
        and path in ("/v1/operations/audit/export", "/v1/operations/runtime/export")
    ):
        return _Route(None)  # Endpoint requires current observation read/export authority.
    if _content_live_route(method, path):
        return _Route(None)  # D1 service owns current exact target/source authority.
    if _content_configuration_route(method, path):
        return _Route(None)  # Existing capture service owns current ingest/source authority.
    if _knowledge_execution_route(method, path):
        return _Route(None)  # Normal execution owns exact source/action/budget authority.
    if is_policy_read(method, path) or is_policy_write(method, path):
        return _Route(None)  # Dedicated policy services enforce current parent/action authority.
    # Authenticate first; the dedicated service applies exact Human and target gates.
    if method == "GET" and path == ACCOUNT_LABEL_ROOT:
        return _Route(None)
    if method in ("GET", "PUT"):
        for metadata_collection, metadata_suffix in (
            ("platform-users", "profile"),
            ("organizations", "metadata"),
            ("organization-units", "metadata"),
        ):
            metadata = re.fullmatch(rf"/v1/{metadata_collection}/([^/]+)/{metadata_suffix}", path)
            if metadata is not None:
                UUID(metadata.group(1))
                return _Route(None)
    # Bounded directories retain current parent/row authority inside SecurityDirectory.
    if is_directory_read(method, path):
        if directory_parent := re.fullmatch(
            r"/v1/(?:platform-users/([^/]+)/identity-bindings|organizations/([^/]+)/units)", path
        ):
            _uuid(directory_parent[1] or directory_parent[2])
        return _Route(None)
    processing_base = r"/v1/knowledge-assets/[^/]+/ingestions/[^/]+/processing"
    if method in ("GET", "POST") and re.fullmatch(processing_base, path):
        return _Route(None)
    if method == "POST" and re.fullmatch(processing_base + r"/cancel", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(processing_base + r"/command-receipts/[^/]+", path):
        return _Route(None)
    # Closed credential routes, including CR-S6-MODEL-REVEAL-001, authenticate here.
    # The service retains every current permission/owner check under this transaction.
    if _credential_route(method, path):
        return _Route(None)
    # Closed content routes authenticate here; ContentService checks current independent
    # environment/resource grants and every selected File under the same security latch.
    if method == "GET" and path == "/v1/content-capabilities":
        return _Route(None)
    if method == "POST" and path in ("/v1/files", "/v1/web-source-captures"):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/files/[^/]+(?:/(?:content|text|web-origin))?", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/files/[^/]+/disable", path):
        return _Route(None)
    if method in ("GET", "POST") and path == "/v1/knowledge-assets":
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(r"/v1/knowledge-assets/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/knowledge-assets/[^/]+/revisions/[1-9][0-9]*", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/knowledge-assets/[^/]+/engine-index", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/knowledge-assets/[^/]+/engine-retrieval", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/knowledge-assets/[^/]+/publications", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/knowledge-assets/[^/]+/ingestions", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/knowledge-assets/[^/]+/ingestions/[^/]+", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/knowledge-assets/[^/]+/disable", path):
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/knowledge-assets/[^/]+/public", path):
        return _Route(None)
    if method in ("GET", "POST") and path == "/v1/knowledge-setup":
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/content-command-receipts/[^/]+", path):
        return _Route(None)
    # CR-S6-C5-001: authenticate closed Manifest routes; PluginService owns current
    # Human permissions and resource facts under the same security transaction latch.
    if method == "GET" and path == "/v1/calendar-runtime":
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/plugin-manifests/[^/]+/revisions/[^/]+/calendar-preview", path
    ):
        return _Route(None)
    if method in ("GET", "POST") and path == "/v1/plugin-manifests":
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/plugin-manifests/[^/]+", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/plugin-manifests/[^/]+/revisions", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/plugin-manifests/[^/]+/(?:revisions|versions)/[^/]+", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/plugin-manifests/[^/]+/(?:versions|availability)", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/plugin-manifests/[^/]+/receipts/[^/]+/[^/]+", path):
        return _Route(None)
    # CR-S6-C5-003: authenticate closed Channel routes; ChannelService owns current
    # Human permissions and resource facts under the same security transaction latch.
    from agent_platform_api.automation.api import is_sla_route
    from agent_platform_api.automation.trigger_api import is_trigger_route
    from agent_platform_api.plugin_runtime.api import is_notification_route

    if method == "GET" and re.fullmatch(
        r"/v1/(?:plugin-manifest|notification-channel)-creation-receipts/[^/]+", path
    ):
        return _Route(None)
    if (
        is_notification_route(method, path)
        or is_sla_route(method, path)
        or is_trigger_route(method, path)
    ):
        return _Route(None)  # Current activation/recipient authority is owned by the service.
    if method in ("GET", "POST") and path == "/v1/notification-channels":
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/notification-channels/[^/]+", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(
        r"/v1/notification-channels/[^/]+/revisions", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/notification-channels/[^/]+/(?:revisions|versions)/[^/]+", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/notification-channels/[^/]+/(?:versions|availability)", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/notification-channels/[^/]+/receipts/[^/]+/[^/]+", path
    ):
        return _Route(None)
    # CR-S6-001: authenticated closed routes; service owns current finite grants.
    if method in ("GET", "POST") and path in (
        "/v1/model-registry",
        "/v1/model-policies",
    ):
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(
        r"/v1/(?:model-registry|model-policies)/[^/]+", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/(?:model-registry|model-policies)/[^/]+/revisions(?:/[1-9][0-9]*)?", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/model-registry/[^/]+/(?:disable|enable|delete)", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/model-policies/[^/]+/constraint-projection", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/model-policies/[^/]+/revisions/[1-9][0-9]*/execution", path
    ):
        return _Route(None)  # Current policy/Agent read authority, no provider invocation.
    if method == "GET" and path == "/v1/model-defaults":
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/model-defaults/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/model-registry/[^/]+/approval", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/model-registry/[^/]+/approval/(?:resolve|revoke)", path
    ):
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/model-registry/[^/]+/approval", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/data-sources/[^/]+/discovery/postgresql", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/data-sources/[^/]+/discovery/(?:jobs|requests)/[^/]+", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/capability-invocations/[^/]+/(?:reconcile|compensate)", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/capability-invocations/[^/]+/(?:operations|operation-requests)/[^/]+", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/capability-invocations/by-instance/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/data-sources/[^/]+/discovery", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/data-sources/[^/]+/discovery/openapi", path):
        return _Route(None)
    if method == "GET" and path == "/v1/data-egress-policies":
        return _Route(None)
    # The handler decides read per row; unreadable or missing ids are omitted.
    if method == "GET" and path == "/v1/tenancy/ownership":
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(r"/v1/data-egress-policies/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/capability-invocations/[^/]+", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/capability-invocations/[^/]+/callbacks", path):
        return _Route(None)
    if method in ("GET", "POST") and path == "/v1/enterprise-capabilities":
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/(?:enterprise-capability-requests|data-sources/requests)/[^/]+", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/(?:enterprise-capabilities/[^/]+/versions/[1-9][0-9]*|capability-tests/[^/]+)",
        path,
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/enterprise-capabilities/[^/]+/versions/[1-9][0-9]*/test-requests/[^/]+", path
    ):
        return _Route(None)  # The application checks current read, exact actor and target.
    if method == "PUT" and re.fullmatch(
        r"/v1/enterprise-capabilities/[^/]+/versions/[1-9][0-9]*/contract", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/(?:enterprise-capabilities/[^/]+/versions/[1-9][0-9]*/(?:review|publish|disable|deprecate|revise|tests)"
        r"|capability-tests/[^/]+/(?:attach|event))",
        path,
    ):
        return _Route(None)
    # E1a datasets: the application derives the current actor and evaluates the dataset grants.
    if method in ("GET", "POST") and path == "/v1/datasets":
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/datasets/[^/]+(?:/revisions(?:/[1-9][0-9]*)?|/snapshots/latest|/jobs/latest)?", path
    ):
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/datasets/[^/]+/draft", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/datasets/[^/]+/(?:confirm|structure|analyze|archive)", path
    ):
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(r"/v1/datasets/[^/]+/sync", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/datasets/[^/]+/sync/runs", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/datasets/[^/]+/sync/(?:run|reconcile|pause|resume)", path
    ):
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(r"/v1/data-sources/[^/]+/storage-consent", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/data-sources/[^/]+/relations", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/dataset-jobs/[^/]+", path):
        return _Route(None)
    # S4 control-plane application derives current actor and evaluates independent finite grants.
    if method in ("GET", "POST") and path in ("/v1/data-sources", "/v1/integration-credentials"):
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(r"/v1/integration-credentials/[^/]+", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/integration-credentials/[^/]+/(?:reveal|disable)", path
    ):
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/data-sources/[^/]+/network-permit", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/data-sources/[^/]+/network-permits", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/data-sources/[^/]+/network-permits/[^/]+/resolve", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/data-sources/[^/]+(?:/bindings)?", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/data-sources/[^/]+/(?:bindings|disable)", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/human-tasks/[^/]+/knowledge(?:/receipts/[^/]+)?", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/human-tasks/[^/]+/knowledge/reads", path):
        return _Route(None)
    # RuntimeApplication checks stored resources and current S1 policies in this transaction.
    if method == "GET" and (
        path in ("/v1/human-tasks", "/v1/business-instances", "/v1/workflow-deployments")
        or re.fullmatch(
            r"/v1/(?:human-tasks/[^/]+/interaction|business-instances/[^/]+/(?:detail|timeline)"
            r"|workflow-deployments/[^/]+/start-interaction)",
            path,
        )
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/human-tasks/[^/]+/actions", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/business-instances/[^/]+/terminate", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/human-tasks/[^/]+", path):
        return _Route(None)
    if method == "POST" and path in (
        "/v1/workflow-deployments",
        "/v1/business-instances",
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/(?:workflow-deployments|runtime-commands|business-instances)/[^/]+", path
    ):
        return _Route(None)
    # Release services authorize stored objects; exact routes only, never prefix admission.
    if (
        method == "POST"
        and path == "/v1/release-center/conversations"
        or method == "GET"
        and re.fullmatch(r"/v1/release-center/conversation-receipts/[^/]+", path)
        or method == "GET"
        and path in ("/v1/release-center/my-agents", "/v1/release-center/work-agent")
    ):
        return _Route(None)
    if method == "GET" and (
        path == "/v1/release-center/test-versions"
        or re.fullmatch(
            r"/v1/release-center/records/(?:candidate|deployment|channel)(?:/[^/]+)?", path
        )
        or re.fullmatch(r"/v1/release-center/history/(?:deployment|channel)/[^/]+", path)
        or re.fullmatch(r"/v1/release-center/preflights/[^/]+", path)
        or re.fullmatch(
            r"/v1/release-center/receipts/(?:capture|preflight|promote|pause|resume|disable|rollback|"
            r"channel_create|channel_update|channel_verify|channel_bind)/[^/]+",
            path,
        )
    ):
        return _Route(None)
    if method == "POST" and (
        path in ("/v1/release-center/candidates", "/v1/release-center/channels")
        or re.fullmatch(r"/v1/release-center/candidates/[^/]+/(?:preflight|promote)", path)
        or re.fullmatch(r"/v1/release-center/deployments/[^/]+/(?:pause|resume|disable)", path)
        or re.fullmatch(
            r"/v1/release-center/channels/[^/]+/(?:configuration|verify|bind|rollback)", path
        )
    ):
        return _Route(None)
    # Exact S5 routes authenticate here; application services enforce independent TEST grants.
    if method == "GET" and path == "/v1/agent-runtime-entries":
        return _Route(None)
    # Ordinary entry + shared per-row read authority, never Agent administration authority.
    if method == "GET" and re.fullmatch(r"/v1/agent-runtime-configurations/[^/]+/my-work", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/agent-runtime-tests/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/agent-runtime-configurations/[^/]+/(?:tests|dataqa-tests|routing-auto-cases)", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/routing-evaluations/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/agent-runtime-configurations/[^/]+/routing-gate", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/routing-case-generations/[^/]+", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(
        r"/v1/agent-runtime-configurations/[^/]+/routing-case-generations", path
    ):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(
        r"/v1/agent-runtime-configurations/[^/]+/routing-evaluations", path
    ):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(
        r"/v1/routing-evaluations/[^/]+/cases/\d+/(?:conversation|messages|override)", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/instruction-repairs/[^/]+", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/failure-diagnoses/[^/]+", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/routing-evaluations/[^/]+/repair-rollback", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/routing-evaluations/[^/]+/repair-source", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/routing-evaluations/[^/]+/diagnoses", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/routing-evaluations/[^/]+/repairs", path):
        return _Route(None)
    # Analyst ownership does not grant modeling authority; each operation applies its S2 action.
    if method in ("GET", "POST") and path == "/v1/analyst-conversations":
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/analyst-conversations/[^/]+(?:/(?:messages|readiness)|/resources/[^/]+"
        r"|/turns/[^/]+(?:/(?:proposal|execution-status))?)?",
        path,
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/analyst-conversations/[^/]+/(?:(?:messages|bindings|versions|archive)"
        r"|turns/[^/]+/(?:confirm|reject|cancel))",
        path,
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/conversations/[^/]+/turns/[^/]+/(?:query-invocations|action-offers)", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/conversation-action-offers/[^/]+/confirm", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/conversation-action-offers/[^/]+(?:/(?:display|context))?", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/conversation-action-invocations/[^/]+/receipt", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/agent-invocations/[^/]+/receipt", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/conversations/[^/]+/messages", path):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(
        r"/v1/business-instances/[^/]+/attachments", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/business-instances/[^/]+/(?:attachments/[^/]+(?:/content)?|attachment-receipts/[^/]+)",
        path,
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/business-instances/[^/]+/attachments/[^/]+/remove", path
    ):
        return _Route(None)
    if method in ("GET", "POST") and re.fullmatch(r"/v1/conversations/[^/]+/attachments", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/conversations/[^/]+/(?:attachments/[^/]+(?:/content)?|attachment-receipts/[^/]+)",
        path,
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/conversations/[^/]+/attachments/[^/]+/remove", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/conversations/[^/]+/turns/[^/]+(?:/(?:interaction|operations|session))?", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/conversations/[^/]+/turns/[^/]+/(?:cancel|stream-ticket)", path
    ):
        return _Route(None)
    if method == "POST" and path in (
        "/v1/conversations",
        "/v1/agent-test-conversations",
    ):
        return _Route(None)
    if method == "GET" and (
        path == "/v1/conversations" or re.fullmatch(r"/v1/conversations/[^/]+(?:/revisions)?", path)
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/conversations/[^/]+/archive", path):
        return _Route(None)
    if method in ("GET", "PUT") and re.fullmatch(
        r"/v1/agents/[^/]+/versions/[^/]+/runtime-configuration", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/agent-runtime-configurations/[^/]+(?:/(?:revisions|availability))?", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/agent-runtime-configurations/[^/]+/(?:tests|dataqa-tests|deploy|disable)", path
    ):
        return _Route(None)
    if path == "/v1/agents" and method in ("GET", "POST"):
        return _Route(None)
    if path in ("/v1/agents/knowledge-options", "/v1/agent-base-capabilities") and method == "GET":
        return _Route(None)
    if path == "/v1/node-notifications" and method == "GET":
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/node-notifications/[^/]+/read", path):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/agents/[^/]+(?:/(?:revisions|versions)(?:/[^/]+)?)?", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/agents/[^/]+/usages", path):
        return _Route(None)
    if method == "DELETE" and re.fullmatch(r"/v1/agents/[^/]+", path):
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/agents/[^/]+/draft", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(r"/v1/agents/[^/]+/versions", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/business-capability-publications/action-tests/[^/]+/evidence", path
    ):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/business-capability-publications/(?:candidates(?:/[^/]+/(?:tests|action-tests|publish))?|[^/]+/disable)",
        path,
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/business-capability-publications/candidates/[^/]+/test-requests/[^/]+", path
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/business-capability-publications/(?:(?:candidates|action-tests)/[^/]+|[^/]+)",
        path,
    ):
        return _Route(None)
    if method == "GET" and path == "/v1/business-capability-publications":
        return _Route(None)
    # S2 commands have their own typed Application boundary, reusing this verified transaction.
    if path == "/v1/businesses" and method in ("GET", "POST"):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/businesses/[^/]+(?:/(?:draft|revisions|readiness|dependencies|executable-check"
        r"|versions|proposals)"
        r"|/versions/[^/]+|/proposals/[^/]+|/resources/[^/]+)?",
        path,
    ):
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/businesses/[^/]+/draft", path):
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/businesses/[^/]+/(?:proposals|bindings|versions|proposals/[^/]+/(?:confirm|reject))",
        path,
    ):
        return _Route(None)
    if path == "/v1/data-qa/models" and method in ("GET", "POST"):
        return _Route(None)
    if method == "GET" and re.fullmatch(
        r"/v1/data-qa/models/[^/]+(?:/(?:draft|readiness|suggested-relations|process-sources|versions|publication"
        r"|draft-requests/latest|evaluations/latest|gate|explore/assist/latest))?",
        path,
    ):
        _uuid(path.split("/")[4])
        return _Route(None)
    if method == "PUT" and re.fullmatch(r"/v1/data-qa/models/[^/]+/draft", path):
        _uuid(path.split("/")[4])
        return _Route(None)
    if method == "POST" and re.fullmatch(
        r"/v1/data-qa/models/[^/]+/(?:versions|publish|query|draft-query|draft-requests|evaluations"
        r"|explore|explore/metric|explore/assist)",
        path,
    ):
        _uuid(path.split("/")[4])
        return _Route(None)
    if (method, path) in (
        ("GET", "/v1/access/session"),
        ("GET", "/v1/access/catalog"),
        ("POST", "/v1/access/decisions"),
        ("GET", "/v1/platform-users"),
        ("GET", "/v1/people"),
    ):
        return _Route(None)
    if method == "GET" and re.fullmatch(r"/v1/platform-users/[^/]+", path):
        _uuid(path.rsplit("/", 1)[-1])
        return _Route(None)
    if method in ("GET", "PUT") and (
        match := re.fullmatch(r"/v1/access/role-policies/(platform|business)/([^/]+)", path)
    ):
        _uuid(match[2])
        return _Route(None)
    if method in ("GET", "PUT") and (
        match := re.fullmatch(r"/v1/access/subject-policies/([^/]+)", path)
    ):
        _uuid(match[1])
        return _Route(None)
    if method in ("GET", "PUT") and (
        match := re.fullmatch(r"/v1/businesses/([^/]+)/data-access", path)
    ):
        _uuid(match[1])
        return _Route(None)
    if re.fullmatch(r"/v1/businesses/[^/]+/analytics-model(?:/.+)?", path) and method in (
        "GET",
        "PUT",
        "POST",
    ):
        _uuid(path.split("/")[3])
        return _Route(None)
    if method == "GET" and (match := re.fullmatch(r"/v1/browser-steps/([^/]+)/screenshot", path)):
        _uuid(match[1])
        return _Route(None)
    if (
        match := re.fullmatch(r"/v1/browser-takeovers/([^/]+)(?:/(frame|input|end))?", path)
    ) and method == ("POST" if match[2] in ("input", "end") else "GET"):
        _uuid(match[1])
        return _Route(None)
    if (match := re.fullmatch(r"/v1/browser-plans/([^/]+)(?:/(confirm|decline|end))?", path)) and (
        method == ("POST" if match[2] else "GET")
    ):
        _uuid(match[1])
        return _Route(None)
    if (match := re.fullmatch(r"/v1/scheduled-tasks/([^/]+)(?:/(confirm|decline))?", path)) and (
        method == ("POST" if match[2] else "GET")
    ):
        _uuid(match[1])
        return _Route(None)
    if (match := re.fullmatch(r"/v1/data-proposals/([^/]+)(?:/(confirm|decline))?", path)) and (
        method == ("POST" if match[2] else "GET")
    ):
        _uuid(match[1])
        return _Route(None)
    if method == "GET" and (match := re.fullmatch(r"/v1/data-tables/([^/]+)/options", path)):
        _uuid(match[1])
        return _Route(None)
    if path == "/v1/data-spaces" and method in ("GET", "POST"):
        return _Route(None)
    if match := re.fullmatch(
        r"/v1/data-spaces/([^/]+)(/archive|/tables|/tables/import|/tables/link)?", path
    ):
        if (
            method
            == (
                {
                    None: method if method in ("GET", "PUT") else "",
                    "/archive": "POST",
                    "/tables": "POST",
                    "/tables/import": "POST",
                    "/tables/link": "POST",
                }[match[2]]
            )
        ):
            _uuid(match[1])
            return _Route(None)
    if match := re.fullmatch(
        r"/v1/data-tables/([^/]+)(/archive|/rows/query|/rows|/rows/[^/]+|/import|/history|/link)?",
        path,
    ):
        allowed = {
            None: ("GET", "PUT"),
            "/archive": ("POST",),
            "/rows/query": ("POST",),
            "/rows": ("POST",),
            "/import": ("POST",),
            "/history": ("GET",),
        }.get(match[2], ("PUT",))
        if method in allowed:
            _uuid(match[1])
            if match[2] and match[2].startswith("/rows/") and match[2] != "/rows/query":
                _uuid(match[2].removeprefix("/rows/"))
            return _Route(None)
    if (
        (path in ("/v1/wechat-clawbot/login", "/v1/wechat-clawbot/binding/current-agent"))
        and method == ("POST" if path.endswith("login") else "PUT")
    ) or (
        (path == "/v1/wechat-clawbot/binding" and method in ("GET", "DELETE"))
        or (path == "/v1/wechat-clawbot/binding/agents" and method == "GET")
        or (path == "/v1/wechat-clawbot/enrollment" and method == "GET")
        or (path == "/v1/wechat-clawbot/enrollment-links" and method in ("GET", "POST"))
    ):
        return _Route(None)
    if (
        match := re.fullmatch(r"/v1/wechat-clawbot/login/([^/]+)(/verify-code)?", path)
    ) and method == ("POST" if match[2] else "GET"):
        _uuid(match[1])
        return _Route(None)
    if method == "POST" and (
        match := re.fullmatch(r"/v1/wechat-clawbot/enrollment-links/([^/]+)/revoke", path)
    ):
        _uuid(match[1])
        return _Route(None)
    if path == "/v1/me/site-accounts" and method in ("GET", "POST"):
        return _Route(None)
    if method in ("PUT", "DELETE") and (
        match := re.fullmatch(r"/v1/me/site-accounts/([^/]+)", path)
    ):
        _uuid(match[1])
        return _Route(None)
    if (
        match := re.fullmatch(
            r"/v1/browser-actions/([^/]+)(?:/(screenshot|confirm|cancel|answer))?", path
        )
    ) and method == ("GET" if match[2] in (None, "screenshot") else "POST"):
        _uuid(match[1])
        return _Route(None)
    if method == "GET" and (match := re.fullmatch(r"/v1/analytics/process/([^/]+)/catalog", path)):
        _uuid(match[1])
        return _Route(None)
    if method == "POST" and (match := re.fullmatch(r"/v1/analytics/process/([^/]+)/query", path)):
        _uuid(match[1])
        return _Route(None)
    if method == "GET" and (match := re.fullmatch(r"/v1/analytics/results/([^/]+)", path)):
        _uuid(match[1])
        return _Route(None)
    # These six exact routes enforce current authority and child ownership in
    # MachineAdministration. Unknown methods/paths remain denied below.
    if method in ("GET", "POST") and (
        match := re.fullmatch(
            r"/v1/service-identities/([^/]+)/(identity-bindings|business-role-assignments)",
            path,
        )
    ):
        _uuid(match[1])
        return _Route(None)
    if method == "DELETE" and (
        match := re.fullmatch(
            r"/v1/service-identities/([^/]+)/(identity-bindings|business-role-assignments)/([^/]+)",
            path,
        )
    ):
        _uuid(match[1])
        _uuid(match[3])
        return _Route(None)
    if method == "DELETE" and (match := re.fullmatch(r"/v1/platform-users/([^/]+)", path)):
        return _Route(
            Operation("update", "platform_user", _uuid(match[1]), administrative_lifecycle=True)
        )
    if method == "POST" and (match := re.fullmatch(r"/v1/organization-units/([^/]+)/remove", path)):
        return _Route(Operation("delete", "organization_unit", _uuid(match[1])))
    if method == "POST" and (match := re.fullmatch(r"/v1/organizations/([^/]+)/remove", path)):
        return _Route(Operation("update", "organization", _uuid(match[1])))
    collection = {
        ("POST", "/v1/identity-providers"): ("create", "identity_provider"),
        ("POST", "/v1/platform-users"): ("create", "platform_user"),
        ("POST", "/v1/service-identities"): ("create", "service_identity"),
        ("POST", "/v1/organizations"): ("create", "organization"),
        ("POST", "/v1/identity-resolutions"): ("read", "identity_binding"),
    }.get((method, path))
    if collection:
        return _Route(Operation(*collection))
    for route, resource, action in (
        (r"/v1/platform-users/([^/]+)", "platform_user", "update"),
        (r"/v1/service-identities/([^/]+)", "service_identity", "update"),
        (r"/v1/organizations/([^/]+)", "organization", "update"),
        (r"/v1/organization-units/([^/]+)/lifecycle", "organization_unit", "update"),
        (r"/v1/identity-bindings/([^/]+)", "identity_binding", "delete"),
        (r"/v1/organization-units/([^/]+)", "organization_unit", "delete"),
    ):
        if method == ("DELETE" if action == "delete" else "PATCH") and (
            match := re.fullmatch(route, path)
        ):
            return _Route(
                Operation(
                    action,
                    resource,
                    _uuid(match[1]),
                    administrative_lifecycle=action == "update",
                )
            )
    if method == "POST" and (
        match := re.fullmatch(r"/v1/platform-users/([^/]+)/identity-bindings", path)
    ):
        return _Route(_target("create", "identity_binding", "platform_user", _uuid(match[1])))
    if method == "POST" and path == "/v1/people":
        return _Route(Operation("create", "platform_user"))
    if (
        account := re.fullmatch(r"/v1/platform-users/([^/]+)/account/(password|status|link)", path)
    ) and method in ("GET", "PUT", "POST"):
        user_id = _uuid(account[1])
        if account[2] == "link":
            if method == "POST":
                return _Route(_target("create", "identity_binding", "platform_user", user_id))
        elif method == "PUT" and account[2] == "password":
            return _Route(Operation("update", "platform_user", user_id))
        elif method == "PUT" and account[2] == "status":
            return _Route(
                Operation(
                    "update",
                    "platform_user",
                    user_id,
                    administrative_lifecycle=True,
                )
            )
    if match := re.fullmatch(r"/v1/platform-users/([^/]+)/account-type", path):
        if method == "GET":
            return _Route(Operation("read", "platform_user", _uuid(match[1])))
        if method == "PUT":
            return _Route(
                Operation("update", "platform_user", _uuid(match[1]), administrative_lifecycle=True)
            )
    if method == "GET" and (match := re.fullmatch(r"/v1/platform-users/([^/]+)/account", path)):
        return _Route(Operation("read", "platform_user", _uuid(match[1])))
    if method == "POST" and (match := re.fullmatch(r"/v1/organizations/([^/]+)/units", path)):
        organization = _uuid(match[1])
        parent = _json_object(body).get("parent_id")
        return _Route(
            _target(
                "create",
                "organization_unit",
                "organization" if parent is None else "organization_unit",
                organization if parent is None else _uuid(parent),
                organization,
            )
        )
    if method == "POST" and path == "/v1/organization-memberships":
        return _Route(
            _target(
                "create",
                "organization_membership",
                "organization_unit",
                _uuid(_json_object(body)["organization_unit_id"]),
            )
        )
    if method == "POST" and (
        match := re.fullmatch(r"/v1/organization-memberships/([^/]+)/(end|transfer|primary)", path)
    ):
        membership = _uuid(match[1])
        source = Operation("update", "organization_membership", membership)
        if match[2] == "end":
            return _Route(source)
        payload = _json_object(body)
        if match[2] == "transfer":
            return _Route(
                source,
                extra=(
                    _target(
                        "create",
                        "organization_membership",
                        "organization_unit",
                        _uuid(payload["organization_unit_id"]),
                    ),
                ),
            )
        replaced = payload["replaces_primary_membership_id"]
        return _Route(
            source,
            extra=()
            if replaced is None
            else (Operation("update", "organization_membership", _uuid(replaced)),),
        )
    if method == "POST" and path == "/v1/external-organization-bindings":
        payload = _json_object(body)
        selected_organization = payload.get("organization_id")
        unit = payload.get("organization_unit_id")
        if (selected_organization is None) == (unit is None):
            raise ValueError("one external target required")
        return _Route(
            _target(
                "create",
                "external_organization_binding",
                "organization_unit" if unit is not None else "organization",
                _uuid(unit if unit is not None else selected_organization),
            )
        )
    if method == "PATCH" and (
        match := re.fullmatch(r"/v1/organization-units/([^/]+)/parent", path)
    ):
        parent = _json_object(body)["parent_id"]
        source = Operation("update", "organization_unit", _uuid(match[1]))
        extra = (
            _target("update", "organization", "organization_unit", _uuid(match[1]))
            if parent is None
            else Operation("update", "organization_unit", _uuid(parent)),
        )
        return _Route(source, extra=extra)
    if method == "PUT" and (match := re.fullmatch(r"/v1/organization-units/([^/]+)/leader", path)):
        return _Route(Operation("update", "organization_unit", _uuid(match[1])))
    if method == "GET" and (
        match := re.fullmatch(r"/v1/organization-units/([^/]+)/(path|ancestors|descendants)", path)
    ):
        return _Route(
            Operation("read", "organization_unit", _uuid(match[1])),
            _ListFilter("organization_unit"),
        )
    if method == "GET" and (
        match := re.fullmatch(r"/v1/platform-users/([^/]+)/organization-memberships", path)
    ):
        user_id = _uuid(match[1])
        return _Route(
            _target("read", "organization_membership", "platform_user", user_id),
            _ListFilter("organization_membership", user_id=user_id),
        )
    for kind in ("platform", "business"):
        resource, assignment = f"{kind}_role", f"{kind}_role_assignment"
        root = f"/v1/{kind}-roles"
        if path == root and method in ("GET", "POST"):
            return _Route(
                Operation("read" if method == "GET" else "create", resource),
                _ListFilter(resource, role_kind=kind) if method == "GET" else None,
            )
        if method in ("GET", "DELETE") and (match := re.fullmatch(root + r"/([^/]+)", path)):
            return _Route(
                Operation("read" if method == "GET" else "delete", resource, _uuid(match[1]))
            )
        if method == "PATCH" and (match := re.fullmatch(root + r"/([^/]+)/lifecycle", path)):
            return _Route(Operation("update", resource, _uuid(match[1])))
        if method in ("GET", "POST") and (
            match := re.fullmatch(root + r"/([^/]+)/assignments", path)
        ):
            role = _uuid(match[1])
            return _Route(
                Operation("read" if method == "GET" else "assign", assignment, role),
                _ListFilter(assignment, "role_id", role, role_kind=kind)
                if method == "GET"
                else None,
            )
        if method == "DELETE" and (
            match := re.fullmatch(root + r"/([^/]+)/assignments/([^/]+)", path)
        ):
            return _Route(
                Operation("revoke", assignment, _uuid(match[1]), child_id=_uuid(match[2]))
            )
        if method == "GET" and (
            match := re.fullmatch(r"/v1/platform-users/([^/]+)/" + kind + r"-roles", path)
        ):
            return _Route(
                _target("read", resource, "platform_user", _uuid(match[1])),
                _ListFilter(resource, role_kind=kind),
            )
        if method == "GET" and (
            match := re.fullmatch(
                r"/v1/platform-users/([^/]+)/" + kind + r"-role-assignments", path
            )
        ):
            user_id = _uuid(match[1])
            return _Route(
                _target("read", assignment, "platform_user", user_id),
                _ListFilter(assignment, "role_id", user_id=user_id, role_kind=kind),
            )
    return _Route(Operation("unknown", "unknown"))
