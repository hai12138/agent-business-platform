from __future__ import annotations

import json
from base64 import b64decode
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from time import sleep, time
from urllib.parse import parse_qs

import pytest

from agent_platform_api.authentication import (
    AuthenticatedExternalIdentity,
    AuthenticationError,
    AuthenticationVerifier,
    KeycloakIntrospectionVerifier,
)


@dataclass
class IntrospectionEndpoint:
    issuer: str = ""
    claims: dict[str, object] = field(default_factory=dict)
    received: list[tuple[str, str, dict[str, list[str]]]] = field(default_factory=list)
    status: int = 200
    content_type: str = "application/json"
    raw_response: bytes | None = None
    delay: float = 0

    def verifier(self, *, timeout: float = 5) -> KeycloakIntrospectionVerifier:
        return KeycloakIntrospectionVerifier(
            issuer=self.issuer,
            audience="platform-api",
            client_id="introspection-client",
            client_secret="synthetic-test-secret",
            timeout=timeout,
            allow_loopback_http=True,
        )


@contextmanager
def introspection_endpoint() -> Iterator[IntrospectionEndpoint]:
    endpoint = IntrospectionEndpoint()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            endpoint.received.append(
                (self.path, self.headers.get("Authorization", ""), parse_qs(body.decode()))
            )
            self.respond()

        def do_GET(self) -> None:
            endpoint.received.append((self.path, self.headers.get("Authorization", ""), {}))
            self.respond()

        def respond(self) -> None:
            sleep(endpoint.delay)
            encoded = endpoint.raw_response
            if encoded is None:
                encoded = json.dumps(endpoint.claims).encode()
            self.send_response(endpoint.status)
            self.send_header("Content-Type", endpoint.content_type)
            self.send_header("Content-Length", str(len(encoded)))
            if 300 <= endpoint.status < 400:
                self.send_header("Location", "/credential-leak-target")
            self.end_headers()
            try:
                self.wfile.write(encoded)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    endpoint.issuer = f"http://127.0.0.1:{server.server_port}/realms/synthetic"
    endpoint.claims = {
        "active": True,
        "iss": endpoint.issuer,
        "sub": "external-subject",
        "aud": ["platform-api", "account"],
        "exp": int(time()) + 300,
        "nbf": int(time()) - 1,
        "token_type": "Bearer",
        "client_id": "browser-client",
    }
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
    thread.start()
    try:
        yield endpoint
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_valid_access_token_yields_only_verified_external_identity() -> None:
    with introspection_endpoint() as endpoint:
        verifier: AuthenticationVerifier = endpoint.verifier()

        identity = verifier.verify("opaque.synthetic.access-token")

        assert identity == AuthenticatedExternalIdentity(
            issuer=endpoint.issuer, subject="external-subject", client_id="browser-client"
        )
        path, authentication, form = endpoint.received[0]
        assert path == "/realms/synthetic/protocol/openid-connect/token/introspect"
        assert b64decode(authentication.removeprefix("Basic ")) == (
            b"introspection-client:synthetic-test-secret"
        )
        assert form == {
            "token": ["opaque.synthetic.access-token"],
            "token_type_hint": ["access_token"],
        }


@pytest.mark.parametrize(
    ("claim", "value"),
    [
        ("active", False),
        ("active", 1),
        ("active", "true"),
        ("active", None),
        ("iss", "https://untrusted.example/realms/synthetic"),
        ("iss", None),
        ("sub", ""),
        ("sub", " subject "),
        ("sub", 12),
        ("sub", "subject\x00"),
        ("sub", "subject\ud800"),
        ("aud", "other-api"),
        ("aud", ["platform-api", 4]),
        ("aud", ["platform-api", ""]),
        ("aud", None),
        ("exp", 1),
        ("exp", None),
        ("exp", "9999999999"),
        ("exp", True),
        ("exp", float("inf")),
        ("nbf", 9999999999),
        ("nbf", "0"),
        ("nbf", None),
        ("iat", 9999999999),
        ("iat", True),
        ("token_type", "Refresh"),
        ("token_type", "ID"),
        ("token_type", None),
        ("client_id", 4),
        ("client_id", ""),
    ],
)
def test_untrusted_or_invalid_introspection_claims_fail_closed(claim: str, value: object) -> None:
    with introspection_endpoint() as endpoint:
        endpoint.claims[claim] = value
        with pytest.raises(AuthenticationError, match="^Authentication failed$"):
            endpoint.verifier().verify("opaque.synthetic.access-token")


def test_string_audience_and_optional_not_before_and_client_are_supported() -> None:
    with introspection_endpoint() as endpoint:
        endpoint.claims["aud"] = "platform-api"
        del endpoint.claims["nbf"]
        del endpoint.claims["client_id"]

        assert endpoint.verifier().verify("opaque.synthetic.access-token") == (
            AuthenticatedExternalIdentity(issuer=endpoint.issuer, subject="external-subject")
        )


def test_revoked_token_is_denied_on_next_verification_without_cached_success() -> None:
    with introspection_endpoint() as endpoint:
        verifier = endpoint.verifier()
        assert verifier.verify("same-token").subject == "external-subject"
        endpoint.claims = {"active": False}

        with pytest.raises(AuthenticationError):
            verifier.verify("same-token")


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308, 401, 403, 429, 500])
def test_http_errors_and_redirects_fail_closed_without_forwarding_credentials(status: int) -> None:
    with introspection_endpoint() as endpoint:
        endpoint.status = status

        with pytest.raises(AuthenticationError, match="^Authentication failed$"):
            endpoint.verifier().verify("synthetic-token")

        assert len(endpoint.received) == 1


@pytest.mark.parametrize(
    "raw_response",
    [b"not-json", b"[]", b"null", b"\xff", b'{"active": false, "active": true}', b"x" * 65537],
    ids=["not-json", "array", "null", "invalid-utf8", "duplicate-key", "oversized"],
)
def test_malformed_ambiguous_or_oversized_response_fails_closed(raw_response: bytes) -> None:
    with introspection_endpoint() as endpoint:
        endpoint.raw_response = raw_response

        with pytest.raises(AuthenticationError, match="^Authentication failed$"):
            endpoint.verifier().verify("synthetic-token")


def test_valid_looking_claims_served_as_html_are_not_trusted() -> None:
    with introspection_endpoint() as endpoint:
        endpoint.content_type = "text/html"

        with pytest.raises(AuthenticationError):
            endpoint.verifier().verify("synthetic-token")


def test_otherwise_valid_claims_with_duplicate_active_are_rejected() -> None:
    with introspection_endpoint() as endpoint:
        endpoint.raw_response = (
            json.dumps(endpoint.claims)
            .replace('"active": true', '"active": false, "active": true')
            .encode()
        )

        with pytest.raises(AuthenticationError):
            endpoint.verifier().verify("synthetic-token")


def test_otherwise_valid_response_above_size_limit_is_rejected() -> None:
    with introspection_endpoint() as endpoint:
        endpoint.raw_response = json.dumps(endpoint.claims).encode().ljust(65537, b" ")

        with pytest.raises(AuthenticationError):
            endpoint.verifier().verify("synthetic-token")


def test_timeout_fails_closed_without_exposing_provider_error() -> None:
    with introspection_endpoint() as endpoint:
        endpoint.delay = 0.1

        with pytest.raises(AuthenticationError, match="^Authentication failed$"):
            endpoint.verifier(timeout=0.02).verify("synthetic-token")


def test_unreachable_identity_provider_fails_closed() -> None:
    with introspection_endpoint() as endpoint:
        verifier = endpoint.verifier(timeout=0.1)

    with pytest.raises(AuthenticationError, match="^Authentication failed$"):
        verifier.verify("synthetic-token")


@pytest.mark.parametrize(
    "issuer",
    [
        "http://keycloak.example/realms/customer",
        "http://127.0.0.1:8080/realms/customer",
        "ftp://keycloak.example/realms/customer",
        "https://user:password@keycloak.example/realms/customer",
        "https://keycloak.example/realms/customer?other=endpoint",
        "https://keycloak.example/realms/customer#fragment",
        "https:///realms/customer",
        "https://keycloak.example:99999/realms/customer",
        " https://keycloak.example/realms/customer",
        "https://keycloak.example/realms/customer\n",
        "https://keycloak.example\\attacker.example/realms/customer",
    ],
)
def test_insecure_or_ambiguous_issuer_configuration_is_rejected(issuer: str) -> None:
    with pytest.raises(ValueError, match="^Invalid authentication configuration$"):
        KeycloakIntrospectionVerifier(issuer, "api", "client", "synthetic-secret")


@pytest.mark.parametrize("issuer", ["http://localhost:8080/realms/test", "http://example.com/test"])
def test_development_http_exception_requires_literal_loopback_address(issuer: str) -> None:
    with pytest.raises(ValueError):
        KeycloakIntrospectionVerifier(
            issuer, "api", "client", "synthetic-secret", allow_loopback_http=True
        )


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), 31])
def test_unbounded_or_invalid_timeout_configuration_is_rejected(timeout: float) -> None:
    with pytest.raises(ValueError):
        KeycloakIntrospectionVerifier(
            "https://keycloak.example/realms/test", "api", "client", "synthetic", timeout
        )


@pytest.mark.parametrize(
    ("audience", "client_id", "client_secret"),
    [("", "client", "secret"), ("api", "", "secret"), ("api", "client", "")],
)
def test_incomplete_authentication_configuration_is_rejected(
    audience: str, client_id: str, client_secret: str
) -> None:
    with pytest.raises(ValueError):
        KeycloakIntrospectionVerifier(
            "https://keycloak.example/realms/test", audience, client_id, client_secret
        )


@pytest.mark.parametrize(
    "token",
    ["", "token with spaces", "token\n", "token\x00", "非ASCII", "x" * 16385],
    ids=["empty", "spaces", "newline", "control", "non-ascii", "oversized"],
)
def test_invalid_or_oversized_token_is_rejected_before_network_io(token: str) -> None:
    with introspection_endpoint() as endpoint:
        with pytest.raises(AuthenticationError):
            endpoint.verifier().verify(token)

        assert endpoint.received == []


@pytest.mark.parametrize("claim", ["act", "cnf"])
def test_delegated_or_proof_bound_token_is_not_silently_downgraded_to_bearer(claim: str) -> None:
    with introspection_endpoint() as endpoint:
        endpoint.claims[claim] = {"unhandled": "security-fact"}

        with pytest.raises(AuthenticationError):
            endpoint.verifier().verify("synthetic-token")


def test_confidential_client_credentials_are_form_encoded_before_basic_authentication() -> None:
    with introspection_endpoint() as endpoint:
        verifier = KeycloakIntrospectionVerifier(
            endpoint.issuer,
            "platform-api",
            "client:one",
            "secret+percent%",
            allow_loopback_http=True,
        )

        verifier.verify("synthetic-token")

        _, authentication, form = endpoint.received[0]
        assert b64decode(authentication.removeprefix("Basic ")) == (
            b"client%3Aone:secret%2Bpercent%25"
        )
        assert set(form) == {"token", "token_type_hint"}


class _FakeResponse:
    def __init__(self, status: int, body: bytes) -> None:
        self.status, self._body, self.will_close = status, body, False
        from email.message import Message

        self.headers = Message()
        self.headers["Content-Type"] = "application/json"

    def read(self, _limit: int) -> bytes:
        return self._body


class _FakeConnection:
    def __init__(self, script: list[object], log: list[str]) -> None:
        self.script, self.log = script, log

    def request(self, *_a: object, **_k: object) -> None:
        self.log.append("request")
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        self.response = step

    def getresponse(self) -> _FakeResponse:
        return self.response  # type: ignore[return-value]

    def close(self) -> None:
        self.log.append("close")


def _fake_verifier(script: list[object]) -> tuple[KeycloakIntrospectionVerifier, list[str]]:
    with introspection_endpoint() as endpoint:
        verifier = endpoint.verifier()
        claims = json.dumps(endpoint.claims).encode()
    log: list[str] = []
    verifier._connection = lambda: (_FakeConnection(script, log), False)  # type: ignore[method-assign]
    script[:] = [claims if item == "ok" else item for item in script]
    script[:] = [_FakeResponse(200, item) if isinstance(item, bytes) else item for item in script]
    return verifier, log


def test_a_connect_failure_is_retried_once_and_then_authenticates() -> None:
    verifier, log = _fake_verifier([ConnectionRefusedError(), "ok"])
    assert verifier.verify("synthetic-token").subject == "external-subject"
    assert log.count("request") == 2


def test_a_timeout_is_retried_once_but_two_failures_are_unavailable() -> None:
    verifier, log = _fake_verifier([TimeoutError(), TimeoutError(), "ok"])
    with pytest.raises(AuthenticationError, match="^Authentication failed$"):
        verifier.verify("synthetic-token")
    assert log.count("request") == 2


def test_an_http_response_is_never_retried() -> None:
    verifier, log = _fake_verifier([_FakeResponse(401, b"{}"), "ok"])
    with pytest.raises(AuthenticationError):
        verifier.verify("synthetic-token")
    assert log.count("request") == 1


def test_connections_are_reused_between_verifications(monkeypatch: pytest.MonkeyPatch) -> None:
    import agent_platform_api.authentication.keycloak as module

    with introspection_endpoint() as endpoint:
        verifier = endpoint.verifier()
        claims = json.dumps(endpoint.claims).encode()
    created: list[_FakeConnection] = []

    class Reusable(_FakeConnection):
        def __init__(self, *_a: object, **_k: object) -> None:
            super().__init__([], [])
            created.append(self)

        def request(self, *_a: object, **_k: object) -> None:
            self.log.append("request")
            self.response = _FakeResponse(200, claims)

    monkeypatch.setattr(module, "HTTPConnection", Reusable)
    for _ in range(3):
        assert verifier.verify("same-token").subject == "external-subject"
    assert len(created) == 1 and created[0].log.count("request") == 3


def test_internal_base_url_routes_the_call_internally_but_keeps_the_public_issuer_check() -> None:
    with introspection_endpoint() as endpoint:
        public = "https://platform.example.test/auth/realms/synthetic"
        # the endpoint answers `iss` with endpoint.issuer; a different public issuer is refused
        verifier = KeycloakIntrospectionVerifier(
            issuer=public,
            audience="platform-api",
            client_id="introspection-client",
            client_secret="synthetic-test-secret",
            internal_base_url=endpoint.issuer.rsplit("/realms/", 1)[0],
        )
        assert verifier._endpoint.startswith(
            endpoint.issuer.rsplit("/realms/", 1)[0] + "/realms/synthetic"
        )
        with pytest.raises(AuthenticationError):
            verifier.verify("opaque.synthetic.access-token")
        assert endpoint.received  # the call reached the internal endpoint
        accepting = KeycloakIntrospectionVerifier(
            issuer=endpoint.issuer,
            audience="platform-api",
            client_id="introspection-client",
            client_secret="synthetic-test-secret",
            allow_loopback_http=True,
            internal_base_url=endpoint.issuer.rsplit("/realms/", 1)[0],
        )
        assert accepting.verify("opaque.synthetic.access-token").issuer == endpoint.issuer


def test_without_an_internal_base_url_the_issuer_is_used_and_a_bad_one_is_refused() -> None:
    verifier = KeycloakIntrospectionVerifier(
        "https://id.example.test/realms/r", "a", "c", "synthetic-secret"
    )
    assert (
        verifier._endpoint
        == "https://id.example.test/realms/r/protocol/openid-connect/token/introspect"
    )
    with pytest.raises(ValueError):
        KeycloakIntrospectionVerifier(
            "https://id.example.test/realms/r",
            "a",
            "c",
            "synthetic-secret",
            internal_base_url="ftp://x",
        )
