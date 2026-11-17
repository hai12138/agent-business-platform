"""Login failure classification: provider outages vs bad credentials vs unprovisioned accounts."""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from email.message import Message
from http.client import HTTPException
from typing import Any, cast
from urllib.error import HTTPError, URLError
from uuid import uuid4

import pytest
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.types import Message as ASGIMessage
from test_authentication import introspection_endpoint

from agent_platform_api.authentication import (
    AccountNotProvisionedError,
    AuthenticatedExternalIdentity,
    AuthenticationError,
    IdentityProviderUnavailableError,
    KeycloakIntrospectionVerifier,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.authorization.repository import AccessRepository, PrincipalDirectory
from agent_platform_api.authorization.service import AuthorizationService

ISSUER = "https://idp.example/realms/test"
ENVIRONMENT = "test-env"


def _claims(**overrides: object) -> bytes:
    claims: dict[str, object] = {
        "active": True,
        "iss": ISSUER,
        "sub": "external-subject",
        "aud": ["platform-api"],
        "exp": 4102444800,
        "token_type": "Bearer",
    }
    claims.update(overrides)
    return json.dumps(claims).encode()


@dataclass
class _StubResponse:
    status: int = 200
    content_type: str = "application/json"
    content_encoding: str | None = None
    body: bytes = b"{}"

    def __enter__(self) -> _StubResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    @property
    def headers(self) -> Message:
        headers = Message()
        headers["Content-Type"] = self.content_type
        if self.content_encoding is not None:
            headers["Content-Encoding"] = self.content_encoding
        return headers

    def read(self, limit: int = -1) -> bytes:
        return self.body if limit < 0 else self.body[:limit]


class _StubOpener:
    def __init__(self, outcome: BaseException | _StubResponse) -> None:
        self.outcome = outcome
        self.calls = 0

    def open(self, request: object, timeout: float | None = None) -> _StubResponse:
        self.calls += 1
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


def _stub_verifier(
    outcome: BaseException | _StubResponse,
) -> tuple[KeycloakIntrospectionVerifier, _StubOpener]:
    verifier = KeycloakIntrospectionVerifier(ISSUER, "platform-api", "client", "synthetic-secret")
    opener = _StubOpener(outcome)

    def post(_body: bytes, _headers: dict[str, str]) -> tuple[int, str, str | None, bytes]:
        response = opener.open(None, timeout=1)
        return (
            response.status,
            response.headers.get_content_type(),
            response.headers.get("Content-Encoding"),
            response.read(65537),
        )

    verifier._post_with_one_retry = cast(Any, post)  # type: ignore[method-assign]
    return verifier, opener


@pytest.mark.parametrize(
    "failure",
    [
        URLError("unreachable"),
        TimeoutError("timed out"),
        OSError("connection reset"),
        HTTPException("broken response"),
        HTTPError(
            "https://idp.example/realms/test/protocol/openid-connect/token/introspect",
            503,
            "unavailable",
            Message(),
            io.BytesIO(b""),
        ),
    ],
    ids=["url-error", "timeout", "os-error", "http-exception", "http-error"],
)
def test_provider_transport_failures_are_unavailable(failure: BaseException) -> None:
    verifier, _ = _stub_verifier(failure)

    with pytest.raises(IdentityProviderUnavailableError) as caught:
        verifier.verify("synthetic-token")

    assert isinstance(caught.value, AuthenticationError)


@pytest.mark.parametrize("status", [201, 302, 400, 500])
def test_provider_non_200_status_is_unavailable(status: int) -> None:
    verifier, _ = _stub_verifier(_StubResponse(status=status, body=_claims()))

    with pytest.raises(IdentityProviderUnavailableError) as caught:
        verifier.verify("synthetic-token")

    assert isinstance(caught.value, AuthenticationError)


@pytest.mark.parametrize(
    "response",
    [
        _StubResponse(content_type="text/html", body=_claims()),
        _StubResponse(content_encoding="gzip", body=_claims()),
        _StubResponse(body=b"not-json"),
        _StubResponse(body=b"[]"),
        _StubResponse(body=b'{"active": true, "active": false}'),
        _StubResponse(body=b"x" * 65537),
    ],
    ids=[
        "wrong-content-type",
        "wrong-content-encoding",
        "not-json",
        "non-dict",
        "duplicate-key",
        "oversized",
    ],
)
def test_provider_malformed_responses_are_unavailable(response: _StubResponse) -> None:
    verifier, _ = _stub_verifier(response)

    with pytest.raises(IdentityProviderUnavailableError) as caught:
        verifier.verify("synthetic-token")

    assert isinstance(caught.value, AuthenticationError)


@pytest.mark.parametrize(
    "claims",
    [
        _claims(active=False),
        _claims(iss="https://untrusted.example/realms/test"),
        _claims(sub=""),
        _claims(aud="other-api"),
        _claims(token_type="ID"),
    ],
    ids=["inactive", "issuer-mismatch", "empty-subject", "audience-mismatch", "token-type"],
)
def test_invalid_claims_stay_generic_authentication_error(claims: bytes) -> None:
    verifier, _ = _stub_verifier(_StubResponse(body=claims))

    with pytest.raises(AuthenticationError) as caught:
        verifier.verify("synthetic-token")

    assert type(caught.value) is AuthenticationError


def test_valid_claims_still_authenticate() -> None:
    verifier, _ = _stub_verifier(_StubResponse(body=_claims()))

    identity = verifier.verify("synthetic-token")

    assert identity == AuthenticatedExternalIdentity(issuer=ISSUER, subject="external-subject")


def test_malformed_token_is_rejected_before_provider_call() -> None:
    verifier, opener = _stub_verifier(_StubResponse(body=_claims()))

    with pytest.raises(AuthenticationError) as caught:
        verifier.verify("bad token")

    assert type(caught.value) is AuthenticationError
    assert opener.calls == 0


def test_real_http_error_status_is_unavailable() -> None:
    with introspection_endpoint() as endpoint:
        endpoint.status = 500

        with pytest.raises(IdentityProviderUnavailableError) as caught:
            endpoint.verifier().verify("synthetic-token")

    assert isinstance(caught.value, AuthenticationError)


def test_unreachable_real_provider_is_unavailable() -> None:
    with introspection_endpoint() as endpoint:
        verifier = endpoint.verifier(timeout=0.1)

    with pytest.raises(IdentityProviderUnavailableError) as caught:
        verifier.verify("synthetic-token")

    assert isinstance(caught.value, AuthenticationError)


class _Verifier:
    def __init__(self, identity: AuthenticatedExternalIdentity) -> None:
        self._identity = identity

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        return self._identity


class _Directory:
    def __init__(self, subject: Subject | None) -> None:
        self._subject = subject

    def resolve(self, issuer: str, subject: str) -> Subject | None:
        return self._subject


class _Repository:
    def __init__(self, environment: str, trusted_issuer: str | None) -> None:
        self._environment = environment
        self._trusted_issuer = trusted_issuer

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def trust_configuration(self) -> tuple[str, str | None]:
        return (self._environment, self._trusted_issuer)


def _application(
    *,
    subject: Subject | None,
    trusted_issuer: str | None = ISSUER,
    trusted_environment: str = ENVIRONMENT,
    app_environment: str = ENVIRONMENT,
) -> AccessApplication:
    identity = AuthenticatedExternalIdentity(issuer=ISSUER, subject="external-subject")
    return AccessApplication(
        cast(AccessRepository, _Repository(trusted_environment, trusted_issuer)),
        cast(PrincipalDirectory, _Directory(subject)),
        _Verifier(identity),
        AuthorizationService(CasbinAuthorizationEngine()),
        environment=app_environment,
    )


def test_unbound_subject_is_account_not_provisioned() -> None:
    app = _application(subject=None)

    with pytest.raises(AccountNotProvisionedError) as caught:
        with app.authenticated("synthetic-token"):
            pass

    assert isinstance(caught.value, AuthenticationError)
    assert type(caught.value) is AccountNotProvisionedError


def test_resolved_subject_still_authenticates() -> None:
    subject = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    app = _application(subject=subject)

    with app.authenticated("synthetic-token") as resolved:
        assert resolved is subject


@pytest.mark.parametrize(
    ("trusted_issuer", "trusted_environment", "app_environment"),
    [
        ("https://other.example/realms/test", ENVIRONMENT, ENVIRONMENT),
        (ISSUER, "other-env", ENVIRONMENT),
        (ISSUER, ENVIRONMENT, "other-env"),
    ],
    ids=["issuer-mismatch", "environment-mismatch", "app-environment-mismatch"],
)
def test_trust_mismatch_stays_generic_authentication_error(
    trusted_issuer: str | None,
    trusted_environment: str,
    app_environment: str,
) -> None:
    app = _application(
        subject=Subject(id=uuid4(), kind=SubjectKind.HUMAN),
        trusted_issuer=trusted_issuer,
        trusted_environment=trusted_environment,
        app_environment=app_environment,
    )

    with pytest.raises(AuthenticationError) as caught:
        with app.authenticated("synthetic-token"):
            pass

    assert type(caught.value) is AuthenticationError


class _FailingManager:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def __enter__(self) -> Subject:
        raise self._error

    def __exit__(self, *args: object) -> None:
        return None


class _Access:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def authenticated(self, token: str) -> _FailingManager:
        return _FailingManager(self._error)


async def _downstream(scope: Scope, receive: Receive, send: Send) -> None:
    await JSONResponse({"ok": True})(scope, receive, send)


async def _protected_request(
    app: ASGIApp, path: str
) -> tuple[int, dict[str, str], dict[str, object]]:
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"test"),
            (b"authorization", b"Bearer synthetic-token"),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }
    incoming: list[ASGIMessage] = [{"type": "http.request", "body": b"", "more_body": False}]
    outgoing: list[ASGIMessage] = []

    async def receive() -> ASGIMessage:
        return incoming.pop(0) if incoming else {"type": "http.disconnect"}

    async def send(message: ASGIMessage) -> None:
        outgoing.append(message)

    await app(scope, receive, send)
    start = next(item for item in outgoing if item["type"] == "http.response.start")
    encoded = b"".join(
        bytes(cast(bytes, item.get("body", b"")))
        for item in outgoing
        if item["type"] == "http.response.body"
    )
    headers = {
        key.decode("latin-1").lower(): value.decode("latin-1")
        for key, value in cast(list[tuple[bytes, bytes]], start.get("headers", []))
    }
    return int(start["status"]), headers, json.loads(encoded) if encoded else {}


def _middleware(error: Exception) -> AccessMiddleware:
    return AccessMiddleware(_downstream, cast(AccessApplication, _Access(error)))


def test_middleware_maps_provider_unavailable_to_503() -> None:
    status, headers, body = asyncio.run(
        _protected_request(_middleware(IdentityProviderUnavailableError()), "/v1/platform-roles")
    )

    assert status == 503
    assert body == {
        "code": "identity_provider_unavailable",
        "detail": "Protected request was not completed.",
    }
    assert "www-authenticate" not in headers


def test_middleware_maps_account_not_provisioned_to_401() -> None:
    status, headers, body = asyncio.run(
        _protected_request(_middleware(AccountNotProvisionedError()), "/v1/platform-roles")
    )

    assert status == 401
    assert body == {"code": "account_not_provisioned", "detail": "Authentication required."}
    assert headers["www-authenticate"] == "Bearer"


def test_middleware_keeps_generic_authentication_required() -> None:
    status, headers, body = asyncio.run(
        _protected_request(_middleware(AuthenticationError()), "/v1/platform-roles")
    )

    assert status == 401
    assert body == {"code": "authentication_required", "detail": "Authentication required."}
    assert headers["www-authenticate"] == "Bearer"
