"""Synthetic connection only: finite G setup cannot redirect, expand its plan, or leak keys."""

import json
import socket
import ssl
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from test_content_provider_workload_g import seed

from agent_platform_api.content_provider.domain import BrokerError, canonical
from agent_platform_api.content_provider.g_transport import (
    LocalWorkloadProvisioningTransport,
    provisioning_target_digest,
)
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_provisioning import (
    ProvisioningPlan,
    ProvisioningRequest,
)
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2Target


@pytest.fixture
def boundary(monkeypatch):
    import agent_platform_api.content_provider.g_transport as module

    f = seed()
    seen = []
    options = {
        "status": 200,
        "body": b'{"code":0,"data":null}',
        "revoked": False,
        "at_tls": False,
        "attempt": True,
    }
    plan = ProvisioningPlan(
        f.incarnation.id,
        "synthetic-tenant",
        "synthetic-provider",
        "fixed-wire",
        f.incarnation.broker_endpoint,
        512,
    )
    target = LocalRc2Target(
        "https://localhost:19992",
        f.incarnation.engine_artifact,
        f.incarnation.qualification,
        f.admission.engine_egress,
    )

    class Authority:
        repository = f.repository
        approved = frozenset({provisioning_target_digest(target, plan)})

        def current(self, *args):
            seen.append("current")
            if options["revoked"]:
                raise KnowledgeEngineError("current_revoked")

        def require_attempt(self, *args):
            seen.append("attempt")
            if not options["attempt"]:
                raise KnowledgeEngineError("no_durable_attempt")

    class Connection:
        def __init__(self, *args):
            seen.append("construct")

        def connect(self):
            seen.append("tls")
            if options["at_tls"]:
                options["revoked"] = True

        def request(self, method, path, *, body, headers):
            seen.append("request")
            assert headers["Authorization"] == "Bearer synthetic-engine-token"
            assert "synthetic-provider-key" not in str(headers)

        def getresponse(self):
            return SimpleNamespace(status=options["status"], read=lambda size: options["body"])

        def close(self):
            seen.append("close")

    def resolve(ref):
        seen.append("credential")
        return SecretStr("synthetic-engine-token")

    monkeypatch.setattr(module, "_LocalConnection", Connection)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 19992))],
    )
    transport = LocalWorkloadProvisioningTransport(target, plan, Authority(), resolve)
    body = {
        "instance_name": plan.instance_name,
        "api_key": f.token.get_secret_value(),
        "base_url": plan.broker_endpoint,
        "region": "",
        "model_info": [
            {
                "model_name": plan.wire_model,
                "model_type": ["embedding"],
                "max_tokens": plan.max_tokens,
                "extra": {},
            }
        ],
    }
    request = ProvisioningRequest(
        "POST", f"/api/v1/providers/{plan.provider_id}/instances", canonical(body)
    )
    return transport, request, seen, options


def test_exact_plan_has_one_send_after_tls_current_and_durable_attempt(boundary):
    t, r, seen, _ = boundary
    assert t.send(r, t.target.engine_qualification).status == 200
    assert seen.count("request") == 1 and seen.index("tls") < seen.index("credential") < seen.index(
        "request"
    )
    assert seen[seen.index("tls") + 1 : seen.index("credential")] == ["current", "attempt"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("base_url", "https://foreign.test"),
        ("instance_name", "old"),
        ("api_key", "x" * 43),
        ("model_info", []),
        ("region", "elsewhere"),
    ],
)
def test_transport_rejects_direct_body_expansion_before_dns_or_engine_key(boundary, field, value):
    t, r, seen, _ = boundary
    body = json.loads(r.body)
    body[field] = value
    with pytest.raises((KnowledgeEngineError, BrokerError)):
        t.send(
            ProvisioningRequest(r.method, r.path, canonical(body)), t.target.engine_qualification
        )
    assert "construct" not in seen and "credential" not in seen and "request" not in seen


def test_unknown_create_readback_requires_exact_attempt(boundary):
    t, r, seen, options = boundary
    options["attempt"] = False
    with pytest.raises(KnowledgeEngineError):
        t.send(
            ProvisioningRequest("GET", r.path + "/" + t.plan.instance_name),
            t.target.engine_qualification,
        )
    assert "credential" not in seen and "construct" not in seen


def test_revocation_during_tls_prevents_key_resolution_or_post(boundary):
    t, r, seen, options = boundary
    options["at_tls"] = True
    with pytest.raises(KnowledgeEngineError):
        t.send(r, t.target.engine_qualification)
    assert (
        "tls" in seen and "credential" not in seen and "request" not in seen and seen[-1] == "close"
    )


@pytest.mark.parametrize("status", [301, 302, 307, 401, 429, 500])
def test_no_redirect_or_retry_and_no_raw_body_error(boundary, status):
    t, r, seen, options = boundary
    options["status"] = status
    options["body"] = b"synthetic-secret-echo"
    with pytest.raises(KnowledgeEngineError, match="^rc2_provisioning_outcome_unknown$") as result:
        t.send(r, t.target.engine_qualification)
    assert result.value.__cause__ is None and seen.count("request") == 1 and seen[-1] == "close"


def test_foreign_dns_denied_before_engine_key(boundary, monkeypatch):
    t, r, seen, _ = boundary
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *args, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.1", 19992))
        ],
    )
    with pytest.raises(KnowledgeEngineError):
        t.send(r, t.target.engine_qualification)
    assert "credential" not in seen and "request" not in seen


def test_no_insecure_tls_override(boundary):
    t, _, _, _ = boundary
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    with pytest.raises(KnowledgeEngineError):
        LocalWorkloadProvisioningTransport(
            t.target, t.plan, t.authority, t.resolve_engine_token, context=context
        )


def test_tls_minimum_below_12_is_denied(boundary):
    t, _, seen, _ = boundary
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.MINIMUM_SUPPORTED
    with pytest.raises(KnowledgeEngineError, match="rc2_destination_denied"):
        LocalWorkloadProvisioningTransport(
            t.target, t.plan, t.authority, t.resolve_engine_token, context=context
        )
    assert "construct" not in seen and "credential" not in seen and "request" not in seen
