"""No socket: validate single-dispatch TLS/credential/current ordering and unknown results."""

import socket
import ssl
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import SecretStr
from test_content_live_rc2 import synthetic_material

from agent_platform_api.content.live_domain import LiveQualification
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireCodec, Rc2WireRequest
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2HttpsTransport, LocalRc2Target


@pytest.fixture
def boundary(monkeypatch):
    import agent_platform_api.knowledge_engine.rc2_transport as module

    q = LiveQualification(
        id=uuid4(),
        material=synthetic_material(),
        actor_id=uuid4(),
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
    )
    seen = []
    options = {"status": 200, "body": b'{"code":0,"data":null}'}

    def current(request, qualification):
        seen.append("current")

    def resolve(qualification):
        seen.append("credential")
        return SecretStr("synthetic-engine-token")

    class Connection:
        def __init__(self, *args):
            seen.append("construct")

        def connect(self):
            seen.append("tls")

        def request(self, method, path, *, body, headers):
            seen.append("request")
            assert headers["Authorization"] == "Bearer synthetic-engine-token"

        def getresponse(self):
            seen.append("response")
            return SimpleNamespace(status=options["status"], read=lambda limit: options["body"])

        def close(self):
            seen.append("close")

    monkeypatch.setattr(module, "_LocalConnection", Connection)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 19447))],
    )
    target = LocalRc2Target(
        "https://localhost:19447",
        q.material.profile.reference(),
        q.material.engine_qualification,
        q.material.egress,
    )
    transport = LocalRc2HttpsTransport(target, current, resolve)
    return q, transport, seen, options


def request():
    return Rc2WireCodec().create_dataset(uuid4(), "exact-embedding")


def test_one_send_after_tls_and_current_checks(boundary):
    q, transport, seen, _ = boundary
    result = transport.send(request(), q)
    assert result.status == 200
    assert seen == [
        "current",
        "construct",
        "tls",
        "current",
        "credential",
        "current",
        "request",
        "response",
        "current",
        "close",
    ]


@pytest.mark.parametrize("status", [301, 302, 307, 401, 429, 500])
def test_status_never_redirects_or_retries(boundary, status):
    q, transport, seen, options = boundary
    options["status"] = status
    with pytest.raises(KnowledgeEngineError, match="rc2_transport_unverified"):
        transport.send(request(), q)
    assert seen.count("request") == 1 and seen[-1] == "close"


@pytest.mark.parametrize(
    "path",
    [
        "https://foreign.test/x",
        "/api/v1/users",
        "/api/v1/datasets/../x",
        "/api/v1/datasets/d/documents/d/chunks?page=2&page_size=20",
    ],
)
def test_outside_finite_routes_denies_before_dns_or_credential(boundary, path):
    q, transport, seen, _ = boundary
    with pytest.raises(KnowledgeEngineError, match="request_denied"):
        transport.send(Rc2WireRequest("POST", path, b"{}"), q)
    assert seen == []


def test_engine_token_never_resolved_when_current_check_revoked(boundary):
    q, transport, seen, _ = boundary

    def denied(*args):
        raise KnowledgeEngineError("current_revoked")

    transport.current = denied
    with pytest.raises(KnowledgeEngineError):
        transport.send(request(), q)
    assert seen == []


def test_current_revocation_after_credential_prevents_send(boundary):
    q, transport, seen, _ = boundary

    def changed(*args):
        if "credential" in seen:
            raise KnowledgeEngineError("current_revoked")

    transport.current = changed
    with pytest.raises(KnowledgeEngineError):
        transport.send(request(), q)
    assert "credential" in seen and "request" not in seen and seen[-1] == "close"


def test_response_bound_and_raw_error_are_not_exposed(boundary):
    q, transport, seen, options = boundary
    options["body"] = b"x" * 1_048_577
    with pytest.raises(KnowledgeEngineError, match="^rc2_transport_unverified$") as error:
        transport.send(request(), q)
    assert error.value.__cause__ is None and seen.count("request") == 1


def test_nonloopback_dns_denies_before_tls_or_token(boundary, monkeypatch):
    q, transport, seen, _ = boundary
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.5", 19447))
        ],
    )
    with pytest.raises(KnowledgeEngineError):
        transport.send(request(), q)
    assert seen == ["current"]


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:19447",
        "https://127.0.0.1:19447",
        "https://localhost:19447/",
        "https://localhost:19447?x=1",
        "https://key@localhost:19447",
        "https://other:19447",
    ],
)
def test_only_explicit_reviewed_localhost_https_origin(boundary, endpoint):
    q, _, _, _ = boundary
    with pytest.raises(KnowledgeEngineError):
        LocalRc2Target(
            endpoint,
            q.material.profile.reference(),
            q.material.engine_qualification,
            q.material.egress,
        ).port()


def test_tls_verification_cannot_be_disabled(boundary):
    q, transport, _, _ = boundary
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    with pytest.raises(KnowledgeEngineError, match="tls_required"):
        LocalRc2HttpsTransport(
            transport.target, transport.current, transport.resolve_engine_token, context=context
        )


def test_real_codec_multipart_boundary_is_allowed_once(boundary):
    from hashlib import sha256

    q, transport, seen, _ = boundary
    source = "原文".encode()
    transport.send(
        Rc2WireCodec().upload("dataset", source, sha256(source).hexdigest(), "text/plain"), q
    )
    assert seen.count("request") == 1
