"""Socketless HTTP boundary tests; all credential material and service doubles are synthetic."""

import asyncio
import json
import socket
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, HTTPException
from starlette.types import Message, Receive, Scope, Send

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessConflictError, AccessDeniedError
from agent_platform_api.model_credentials.api import (
    MAX_REQUEST_BYTES,
    get_service,
    get_subject,
    router,
)
from agent_platform_api.model_credentials.domain import (
    ConnectionTest,
    CredentialError,
    CredentialState,
    ProvisionCredential,
    RequestConnectionTest,
    RevokeCredential,
)

SECRET = "synthetic-only-credential-not-for-provider"
REGISTRY = uuid4()
GENERATION = uuid4()
ACTOR = Subject(uuid4(), SubjectKind.HUMAN)
PATH = f"/v1/model-registry/{REGISTRY}"
NOW = datetime(2026, 10, 8, tzinfo=UTC)


@pytest.fixture(autouse=True)
def deny_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network is forbidden in credential API tests")

    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)


@dataclass(frozen=True)
class HttpResult:
    status: int
    body: dict[str, Any]
    headers: dict[bytes, bytes]
    receives: int


def request(
    app: FastAPI,
    method: str,
    path: str,
    payload: dict[str, object] | None = None,
    *,
    raw: bytes | None = None,
    headers: list[tuple[bytes, bytes]] | None = None,
    query: bytes = b"",
    chunks: list[bytes] | None = None,
    scheme: str = "https",
) -> HttpResult:
    body = json.dumps(payload).encode() if payload is not None else (raw or b"")
    request_headers = [(b"host", b"test.invalid")]
    request_headers.extend(
        headers if headers is not None else [(b"content-type", b"application/json")]
    )
    incoming = list(chunks) if chunks is not None else [body]
    outgoing: list[Message] = []
    receives = 0

    async def receive() -> Message:
        nonlocal receives
        receives += 1
        if incoming:
            part = incoming.pop(0)
            return {"type": "http.request", "body": part, "more_body": bool(incoming)}
        return {"type": "http.disconnect"}

    async def send(message: Message) -> None:
        outgoing.append(message)

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": scheme,
        "path": path,
        "raw_path": path.encode(),
        "query_string": query,
        "root_path": "",
        "headers": request_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("test.invalid", 443),
    }
    asyncio.run(app(scope, cast(Receive, receive), cast(Send, send)))
    start = next(item for item in outgoing if item["type"] == "http.response.start")
    response = b"".join(
        cast(bytes, item.get("body", b""))
        for item in outgoing
        if item["type"] == "http.response.body"
    )
    return HttpResult(start["status"], json.loads(response), dict(start["headers"]), receives)


class ServiceDouble:
    """Independent route double; domain authorization and transaction tests live separately."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, object, Subject, UUID]] = []
        self.error: Exception | None = None
        self.state_result = CredentialState(
            registry_id=REGISTRY,
            registry_revision=2,
            credential_reference=f"credential://test-memory/{uuid4()}/{GENERATION}",
            generation=GENERATION,
            owner_id=ACTOR.id,
            status="unavailable",
            expires_at=NOW + timedelta(minutes=30),
        )
        self.test_result = ConnectionTest(
            id=uuid4(),
            registry_id=REGISTRY,
            registry_revision=2,
            credential_generation=GENERATION,
            status="accepted",
            created_at=NOW,
        )

    def _record(self, operation: str, value: object, actor: Subject, trace: UUID) -> None:
        if self.error is not None:
            raise self.error
        self.calls.append((operation, value, actor, trace))

    def state(self, registry_id: UUID, actor: Subject, trace: UUID) -> CredentialState:
        assert registry_id == REGISTRY
        self._record("state", registry_id, actor, trace)
        return self.state_result

    def provision(
        self, registry_id: UUID, body: ProvisionCredential, actor: Subject, trace: UUID
    ) -> CredentialState:
        assert registry_id == REGISTRY
        self._record("provision", body, actor, trace)
        return self.state_result

    def revoke(
        self, registry_id: UUID, body: RevokeCredential, actor: Subject, trace: UUID
    ) -> CredentialState:
        assert registry_id == REGISTRY
        self._record("revoke", body, actor, trace)
        return self.state_result.model_copy(update={"status": "revoked"})

    def accept_test(
        self, registry_id: UUID, body: RequestConnectionTest, actor: Subject, trace: UUID
    ) -> ConnectionTest:
        assert registry_id == REGISTRY
        self._record("accept_test", body, actor, trace)
        return self.test_result

    def get_test(
        self, registry_id: UUID, test_id: UUID, actor: Subject, trace: UUID
    ) -> ConnectionTest:
        assert registry_id == REGISTRY
        assert test_id == self.test_result.id
        self._record("get_test", test_id, actor, trace)
        return self.test_result

    def run_once(self, *_args: object) -> None:
        raise AssertionError("a public route must never dispatch")


def configured() -> tuple[FastAPI, ServiceDouble]:
    service = ServiceDouble()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_subject] = lambda: ACTOR
    app.dependency_overrides[get_service] = lambda: service
    return app, service


def provision_body() -> dict[str, object]:
    return {
        "expected_revision": 1,
        "secret": SECRET,
        "reason": "synthetic test only",
        "idempotency_key": str(uuid4()),
    }


def assert_safe(result: HttpResult) -> None:
    assert result.headers[b"cache-control"] == b"no-store"
    assert result.headers[b"pragma"] == b"no-cache"
    assert SECRET not in json.dumps(result.body)
    assert SECRET.encode() not in repr(result.headers).encode()


def test_provision_returns_only_safe_metadata_and_uses_verified_actor() -> None:
    app, service = configured()
    result = request(app, "POST", PATH + "/credential", provision_body())
    assert result.status == 201
    assert result.body == service.state_result.model_dump(mode="json")
    assert result.body["status"] == "unavailable"
    assert result.body["storage"] == "process_memory"
    assert result.body["test_admission"] == "unconfigured"
    assert len(service.calls) == 1
    operation, command, actor, trace = service.calls[0]
    assert operation == "provision" and actor == ACTOR and isinstance(trace, UUID)
    assert isinstance(command, ProvisionCredential)
    assert command.secret.get_secret_value() == SECRET
    assert SECRET not in repr(command) and "secret" not in command.model_dump()
    assert_safe(result)


def test_read_and_revoke_have_exact_safe_results() -> None:
    app, service = configured()
    state = request(app, "GET", PATH + "/credential")
    assert state.status == 200 and state.body == service.state_result.model_dump(mode="json")
    assert_safe(state)
    revoked = request(
        app,
        "POST",
        PATH + "/credential/revoke",
        {
            "expected_revision": 2,
            "generation": str(GENERATION),
            "reason": "synthetic revoke",
            "idempotency_key": str(uuid4()),
        },
    )
    assert revoked.status == 200 and revoked.body == {**state.body, "status": "revoked"}
    assert isinstance(service.calls[-1][1], RevokeCredential)
    assert [item[0] for item in service.calls] == ["state", "revoke"]
    assert_safe(revoked)


def test_test_post_accepts_once_and_get_only_reads_no_public_dispatch() -> None:
    app, service = configured()
    accepted = request(
        app,
        "POST",
        PATH + "/connection-tests",
        {
            "expected_revision": 2,
            "credential_generation": str(GENERATION),
            "idempotency_key": str(uuid4()),
        },
    )
    assert accepted.status == 202
    assert accepted.body == service.test_result.model_dump(mode="json")
    assert accepted.body["status"] == "accepted" and accepted.body["attempt_count"] == 0
    assert accepted.body["evidence_kind"] is None
    assert isinstance(service.calls[0][1], RequestConnectionTest)
    read = request(app, "GET", PATH + f"/connection-tests/{service.test_result.id}")
    assert read.status == 200 and read.body == accepted.body
    assert [item[0] for item in service.calls] == ["accept_test", "get_test"]
    assert_safe(accepted)
    assert_safe(read)


@pytest.mark.parametrize(
    ("method", "suffix"),
    [
        ("GET", "/credential"),
        ("POST", "/credential"),
        ("POST", "/credential/revoke"),
        ("POST", "/connection-tests"),
        ("GET", "/connection-tests/offer"),
        ("POST", "/connection-tests/confirm"),
        ("GET", f"/connection-tests/{uuid4()}"),
    ],
)
def test_http_never_reads_body_authenticates_or_accepts_forwarded_proto(
    method: str, suffix: str
) -> None:
    app, service = configured()

    def forbidden_subject() -> Subject:
        raise RuntimeError("must not authenticate an insecure credential route")

    app.dependency_overrides[get_subject] = forbidden_subject
    result = request(
        app,
        method,
        PATH + suffix,
        provision_body(),
        scheme="http",
        headers=[
            (b"content-type", b"application/json"),
            (b"x-forwarded-proto", b"https"),
            (b"forwarded", b"proto=https"),
        ],
    )
    assert result.status == 400 and result.body == {"code": "credential_https_required"}
    assert result.receives == 0 and service.calls == []
    assert_safe(result)


@pytest.mark.parametrize("state", [None, object()])
def test_missing_or_wrong_service_fails_without_fallback(state: object) -> None:
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_subject] = lambda: ACTOR
    app.state.model_credentials = state
    result = request(app, "POST", PATH + "/credential", provision_body())
    assert result.status == 503
    assert result.body == {"code": "credential_service_unavailable"}
    assert result.receives == 0
    assert_safe(result)


def test_no_configured_access_is_unavailable_and_no_verified_context_is_unauthenticated() -> None:
    app = FastAPI()
    app.include_router(router)
    unavailable = request(app, "POST", PATH + "/credential", provision_body())
    assert unavailable.status == 503 and unavailable.receives == 0
    assert_safe(unavailable)
    # current_subject consults its ContextVar before any collaborators; this cannot reach a DB.
    app.state.access_application = object.__new__(AccessApplication)
    unauthenticated = request(app, "POST", PATH + "/credential", provision_body())
    assert unauthenticated.status == 401
    assert unauthenticated.body == {"code": "authentication_required"}
    assert unauthenticated.receives == 0
    assert_safe(unauthenticated)


def test_subject_dependency_reads_current_verified_subject() -> None:
    app, service = configured()
    del app.dependency_overrides[get_subject]
    calls: list[str] = []

    class VerifiedAccessDouble:
        def current_subject(self) -> Subject:
            calls.append("current_subject")
            return ACTOR

    app.dependency_overrides[get_access] = VerifiedAccessDouble
    result = request(app, "POST", PATH + "/credential", provision_body())
    assert result.status == 201
    assert calls == ["current_subject"]
    assert service.calls[0][2] == ACTOR


@pytest.mark.parametrize(
    ("mutation", "value"),
    [
        ("expected_revision", True),
        ("expected_revision", "1"),
        ("expected_revision", 0),
        ("secret", None),
        ("secret", 4),
        ("secret", ""),
        ("secret", "synthetic with spaces"),
        ("secret", "x" * 4097),
        ("idempotency_key", SECRET),
        ("reason", ""),
        ("reason", "x" * 2001),
        ("actor_id", SECRET),
        ("provider", SECRET),
        ("endpoint", "https://test.invalid"),
        ("environment", "PROD"),
        ("test_success", True),
    ],
)
def test_closed_provision_validation_never_echoes_secret(mutation: str, value: object) -> None:
    app, service = configured()
    body = {**provision_body(), mutation: value}
    result = request(app, "POST", PATH + "/credential", body)
    assert result.status == 422 and result.body == {"code": "invalid_credential_input"}
    assert service.calls == []
    assert_safe(result)


@pytest.mark.parametrize("operation", ["credential/revoke", "connection-tests"])
@pytest.mark.parametrize("field", ["secret", "actor_id", "endpoint", "prompt", "success"])
def test_revoke_and_test_cannot_accept_secret_destination_or_result(
    operation: str, field: str
) -> None:
    app, service = configured()
    body: dict[str, object] = {"expected_revision": 2, "idempotency_key": str(uuid4())}
    if operation == "credential/revoke":
        body.update(generation=str(GENERATION), reason="synthetic revoke")
    else:
        body["credential_generation"] = str(GENERATION)
    body[field] = SECRET
    result = request(app, "POST", PATH + "/" + operation, body)
    assert result.status == 422 and result.body == {"code": "invalid_credential_input"}
    assert service.calls == []
    assert_safe(result)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"null",
        b'"' + SECRET.encode() + b'"',
        b'{"secret":"' + SECRET.encode() + b'","secret":"another"}',
        b'{"nested":{"secret":1,"secret":2}}',
        b'{"secret":"' + SECRET.encode() + b'","n":NaN}',
        b'{"n":Infinity}',
        b'{"n":-Infinity}',
        b'{"n":1e9999}',
        b'{"secret":"' + SECRET.encode() + b'",}',
        b"\xff",
        b"[" * 1100 + b"]" * 1100,
    ],
)
def test_invalid_duplicate_nonfinite_and_recursive_json_is_bounded(raw: bytes) -> None:
    app, service = configured()
    result = request(app, "POST", PATH + "/credential", raw=raw)
    assert result.status == 422 and result.body == {"code": "invalid_credential_input"}
    assert service.calls == []
    assert_safe(result)


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_query_rejected_without_reading_body_or_dispatch(method: str) -> None:
    app, service = configured()
    result = request(
        app, method, PATH + "/credential", provision_body(), query=b"secret=" + SECRET.encode()
    )
    assert result.status == 422 and result.body == {"code": "unknown_credential_query"}
    assert result.receives == 0 and service.calls == []
    assert_safe(result)


@pytest.mark.parametrize(
    "headers",
    [
        [],
        [(b"content-type", b"text/plain")],
        [(b"content-type", b"application/json"), (b"content-type", b"application/json")],
        [(b"content-type", b"application/json; charset=iso-8859-1")],
        [(b"content-type", b"application/json; secret=" + SECRET.encode())],
        [(b"content-type", b"application/json; " + b"x" * 150)],
        [(b"content-type", b"application/json"), (b"content-encoding", b"gzip")],
    ],
)
def test_content_type_and_encoding_rejected_before_body_read(
    headers: list[tuple[bytes, bytes]],
) -> None:
    app, service = configured()
    result = request(app, "POST", PATH + "/credential", provision_body(), headers=headers)
    assert result.status == 415
    assert result.body == {"code": "unsupported_credential_content_type"}
    assert result.receives == 0 and service.calls == []
    assert_safe(result)


def test_utf8_json_header_accepted() -> None:
    app, _service = configured()
    result = request(
        app,
        "POST",
        PATH + "/credential",
        provision_body(),
        headers=[(b"content-type", b"Application/JSON; Charset=UTF-8")],
    )
    assert result.status == 201


def test_correct_content_length_and_chunked_request_are_accepted() -> None:
    app, service = configured()
    raw = json.dumps(provision_body()).encode()
    result = request(
        app,
        "POST",
        PATH + "/credential",
        chunks=[raw[:10], raw[10:]],
        headers=[
            (b"content-type", b"application/json"),
            (b"content-length", str(len(raw)).encode()),
        ],
    )
    assert result.status == 201 and result.receives == 2
    assert len(service.calls) == 1
    assert_safe(result)


def test_declared_overflow_does_not_read_and_stream_overflow_stops_at_limit() -> None:
    app, service = configured()
    declared = request(
        app,
        "POST",
        PATH + "/credential",
        provision_body(),
        headers=[
            (b"content-type", b"application/json"),
            (b"content-length", str(MAX_REQUEST_BYTES + 1).encode()),
        ],
    )
    assert declared.status == 413 and declared.receives == 0
    assert_safe(declared)
    streamed = request(
        app,
        "POST",
        PATH + "/credential",
        chunks=[b" " * MAX_REQUEST_BYTES, b"x", SECRET.encode()],
    )
    assert streamed.status == 413 and streamed.receives == 2
    assert streamed.body == {"code": "credential_request_too_large"}
    assert service.calls == []
    assert_safe(streamed)


@pytest.mark.parametrize("lengths", [[b"-1"], [b"+4"], [b"x"], [b"1", b"1"], [b"9"]])
def test_invalid_or_mismatched_content_length_rejects(lengths: list[bytes]) -> None:
    app, service = configured()
    result = request(
        app,
        "POST",
        PATH + "/credential",
        provision_body(),
        headers=[(b"content-type", b"application/json")]
        + [(b"content-length", length) for length in lengths],
    )
    assert result.status == 422 and service.calls == []
    assert_safe(result)


def test_get_rejects_body_without_service_call() -> None:
    app, service = configured()
    result = request(app, "GET", PATH + "/credential", provision_body())
    assert result.status == 422 and service.calls == []
    assert_safe(result)


@pytest.mark.parametrize(
    "path", [f"/v1/model-registry/{SECRET}/credential", PATH + "/connection-tests/" + SECRET]
)
def test_path_validation_never_reflects_invalid_uuid(path: str) -> None:
    app, service = configured()
    result = request(app, "GET", path)
    assert result.status == 422 and result.body == {"code": "invalid_credential_input"}
    assert service.calls == []
    assert_safe(result)


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (AuthenticationError(), 401, "authentication_required"),
        (AccessDeniedError(), 403, "access_denied"),
        (AccessConflictError(SECRET), 409, "access_conflict"),
        (CredentialError("credential_denied"), 403, "credential_denied"),
        (CredentialError("credential_not_found"), 404, "credential_not_found"),
        (CredentialError("credential_revision_conflict"), 409, "credential_revision_conflict"),
        (CredentialError("connection_test_unconfigured"), 503, "connection_test_unconfigured"),
        (CredentialError(SECRET), 409, "credential_unavailable"),
        (RuntimeError(SECRET), 503, "credential_service_unavailable"),
        (
            HTTPException(503, SECRET, headers={"secret": SECRET}),
            503,
            "credential_service_unavailable",
        ),
        (HTTPException(403, SECRET), 403, "access_denied"),
    ],
)
def test_dependency_service_and_storage_errors_have_only_bounded_codes(
    error: Exception,
    status: int,
    code: str,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    app, service = configured()
    service.error = error
    result = request(app, "POST", PATH + "/credential", provision_body())
    assert result.status == status and result.body == {"code": code}
    assert_safe(result)
    assert SECRET not in caplog.text
    captured = capsys.readouterr()
    assert SECRET not in captured.out + captured.err


def test_malformed_service_result_is_not_serialized() -> None:
    app, service = configured()
    service.state_result = cast(CredentialState, {"secret": SECRET})
    result = request(app, "GET", PATH + "/credential")
    assert result.status == 503 and result.body == {"code": "credential_service_unavailable"}
    assert_safe(result)


@pytest.mark.parametrize("operation", ["offer", "confirm"])
def test_manual_probe_default_is_private_unconfigured_and_cannot_dispatch(operation: str) -> None:
    app, service = configured()
    body = {
        "expected_revision": 2,
        "credential_generation": str(GENERATION),
        "idempotency_key": str(uuid4()),
        "offer_hash": "a" * 64,
        "confirmed": True,
    }
    result = request(
        app,
        "GET" if operation == "offer" else "POST",
        PATH + "/connection-tests/" + operation,
        body if operation == "confirm" else None,
    )
    assert result.status == 503 and result.body == {"code": "connection_test_unconfigured"}
    assert [call[0] for call in service.calls] == ["state"]
    assert_safe(result)
    service.error = AccessDeniedError()
    denied = request(
        app,
        "GET" if operation == "offer" else "POST",
        PATH + "/connection-tests/" + operation,
        body if operation == "confirm" else None,
    )
    assert denied.status == 403 and denied.body == {"code": "access_denied"}
    assert_safe(denied)


def test_openapi_exposes_exact_credential_and_confirmation_operations() -> None:
    app, _service = configured()
    schema = app.openapi()
    paths = schema["paths"]
    assert {path: set(methods) for path, methods in paths.items()} == {
        "/v1/model-registry/configuration": {"post"},
        "/v1/model-registry/{identity}/configuration": {"post"},
        "/v1/model-registry/{identity}/connection-tests/qualification": {"get"},
        "/v1/model-registry/{identity}/connection-tests/invoke": {"post"},
        "/v1/model-registry/{identity}/credential": {"get", "post"},
        "/v1/model-registry/{identity}/credential/revoke": {"post"},
        "/v1/model-registry/{identity}/credential/reveal-status": {"get"},
        "/v1/model-registry/{identity}/credential/reveal": {"post"},
        "/v1/model-registry/{identity}/connection-tests": {"post"},
        "/v1/model-registry/{identity}/connection-tests/offer": {"get"},
        "/v1/model-registry/{identity}/connection-tests/confirm": {"post"},
        "/v1/model-registry/{identity}/connection-tests/readiness": {"get"},
        "/v1/model-registry/{identity}/connection-tests/setup-preview": {"post"},
        "/v1/model-registry/{identity}/connection-tests/{test_id}": {"get"},
    }
    provision = paths["/v1/model-registry/{identity}/credential"]["post"]
    body_schema = provision["requestBody"]["content"]["application/json"]["schema"]
    assert body_schema["additionalProperties"] is False
    assert set(body_schema["properties"]) == {
        "expected_revision",
        "secret",
        "reason",
        "idempotency_key",
    }
    secret = body_schema["properties"]["secret"]
    assert secret["writeOnly"] is True and secret["format"] == "password"
    assert "example" not in secret and "default" not in secret
    reveal = paths["/v1/model-registry/{identity}/credential/reveal"]["post"]
    reveal_schema = reveal["requestBody"]["content"]["application/json"]["schema"]
    assert reveal_schema["additionalProperties"] is False
    assert set(reveal_schema["properties"]) == {"expected_revision", "generation", "confirmed"}
    assert reveal_schema["properties"]["confirmed"]["const"] is True
    models = schema["components"]["schemas"]
    for model in ("CredentialState", "ConnectionTest", "CredentialRevealStatus"):
        assert models[model]["additionalProperties"] is False
        assert "secret" not in models[model]["properties"]
    assert "HTTPValidationError" not in models
    assert SECRET not in json.dumps(schema)


def test_readiness_and_draft_http_keep_https_closed_input_and_admin_boundary() -> None:
    from test_probe_readiness import command
    from test_probe_readiness import configured as diagnostics_fixture

    from agent_platform_api.model_credentials.api import get_probe_diagnostics

    case, diagnostics = diagnostics_fixture()
    app, _ = configured()
    app.dependency_overrides[get_probe_diagnostics] = lambda: diagnostics
    app.dependency_overrides[get_subject] = lambda: case.actor
    path = f"/v1/model-registry/{case.repository.record.id}/connection-tests"

    class Access:
        allowed = False

        def require(self, operation: object) -> None:
            if not self.allowed:
                raise AccessDeniedError()

    access = Access()
    app.dependency_overrides[get_access] = lambda: access
    read = request(app, "GET", path + "/readiness")
    assert read.status == 200 and read.body["ready"] is False
    assert_safe(read)
    assert request(app, "GET", path + "/readiness", scheme="http").status == 400
    assert request(app, "GET", path + "/readiness", query=b"unknown=yes").status == 422
    body = command(case.repository.record.revision).model_dump(mode="json")
    assert request(app, "POST", path + "/setup-preview", body).status == 403
    access.allowed = True
    assert (
        request(
            app, "POST", path + "/setup-preview", body | {"endpoint": "https://unapproved.invalid"}
        ).status
        == 422
    )
    result = request(app, "POST", path + "/setup-preview", body)
    assert result.status == 200 and result.body["status"] == "draft_not_applied"
    assert result.body["dispatches"] is False and result.body["grants_egress"] is False
    assert_safe(result)
    assert case.repository.persisted == [] and case.transport.calls == 0
