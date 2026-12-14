"""One address policy for every model/embedding check: cloud = public, local = loopback/private."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.provider_boundary import (
    connected_networks,
    model_address_allowed,
    model_addresses_allowed,
    model_destination_location,
    model_literal_host_allowed,
    model_scheme_allowed,
)

ROUTES = (
    "Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n"
    "eth0\t00000000\t010012AC\t0003\t0\t0\t0\t00000000\t0\t0\t0\n"  # default via 172.18.0.1
    "eth0\t000012AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"  # 172.18.0.0/16 connected
    "eth1\t0002A8C0\t00000000\t0001\t0\t0\t0\t00FFFFFF\t0\t0\t0\n"  # 192.168.2.0/24 connected
)


@pytest.mark.parametrize(
    ("address", "location", "allowed"),
    [
        ("8.8.8.8", "cloud", True),
        ("2606:4700::1111", "cloud", True),
        ("10.0.0.1", "cloud", False),
        ("127.0.0.1", "cloud", False),
        ("127.0.0.1", "local", True),
        ("::1", "local", True),
        ("10.1.2.3", "local", True),
        ("172.16.0.1", "local", True),
        ("172.31.255.254", "local", True),
        ("192.168.1.5", "local", True),
        ("100.64.0.1", "local", True),
        ("100.127.255.255", "local", True),
        ("fd12::1", "local", True),
        ("8.8.8.8", "local", False),
        ("172.32.0.1", "local", False),
        ("100.128.0.1", "local", False),
        ("169.254.169.254", "local", False),
        ("169.254.169.254", "cloud", False),
        ("fe80::1", "local", False),
        ("224.0.0.1", "local", False),
        ("ff02::1", "local", False),
        ("0.0.0.0", "local", False),
        ("::", "local", False),
        ("240.0.0.1", "local", False),
        ("not-an-address", "local", False),
        ("10.0.0.1", "elsewhere", False),
    ],
)
def test_the_address_table(address: str, location: str, allowed: bool) -> None:
    assert model_address_allowed(address, location, connected=()) is allowed


def test_a_public_and_a_private_answer_together_are_refused() -> None:
    assert model_addresses_allowed(("10.0.0.1", "192.168.1.1"), "local", connected=())
    assert not model_addresses_allowed(("10.0.0.1", "8.8.8.8"), "local", connected=())
    assert not model_addresses_allowed(("10.0.0.1", "8.8.8.8"), "cloud", connected=())
    assert not model_addresses_allowed((), "local", connected=())
    assert model_destination_location("https", ("8.8.8.8",)) == "cloud"
    assert model_destination_location("http", ("8.8.8.8",)) is None
    assert model_destination_location("http", ("192.168.1.9",)) == "local"
    assert model_destination_location("https", ("192.168.1.9",)) == "local"
    assert model_destination_location("http", ("192.168.1.9", "8.8.8.8")) is None


def test_the_containers_own_docker_networks_are_refused(tmp_path: Path) -> None:
    table = tmp_path / "route"
    table.write_text(ROUTES)
    networks = connected_networks(str(table))
    assert [str(network) for network in networks] == ["172.18.0.0/16", "192.168.2.0/24"]
    assert not model_address_allowed("172.18.0.5", "local", connected=networks)  # platform, ragflow
    assert not model_address_allowed("192.168.2.7", "local", connected=networks)
    assert model_address_allowed(
        "192.168.1.7", "local", connected=networks
    )  # the LAN, via the gateway
    assert model_address_allowed("172.19.0.5", "local", connected=networks)
    assert connected_networks(str(tmp_path / "missing")) == ()


def test_scheme_and_literal_host_rules() -> None:
    assert model_scheme_allowed("https", "cloud") and not model_scheme_allowed("http", "cloud")
    assert model_scheme_allowed("http", "local") and model_scheme_allowed("https", "local")
    assert not model_scheme_allowed("ftp", "local")
    assert model_literal_host_allowed("model.corp.local", "local")  # a name: checked when resolved
    assert model_literal_host_allowed("192.168.1.5", "local")
    assert not model_literal_host_allowed("169.254.169.254", "local")
    assert not model_literal_host_allowed("8.8.8.8", "local")


def configuration(endpoint: str, location: str) -> ModelConfiguration:
    return ModelConfiguration(
        name="m",
        provider="OpenAI-compatible",
        model_id="m",
        endpoint=endpoint,
        type="Chat",
        location=location,  # type: ignore[arg-type]
        environment="TEST",
        credential_reference=None,
    )


@pytest.mark.parametrize(
    ("endpoint", "location", "valid"),
    [
        ("https://api.example.com/v1", "cloud", True),
        ("http://api.example.com/v1", "cloud", False),
        ("http://127.0.0.1:8000/v1", "local", True),
        ("http://192.168.1.5:8000/v1", "local", True),
        ("http://10.0.0.7/v1", "local", True),
        ("http://model.corp.local/v1", "local", True),
        ("https://model.corp.local/v1", "local", True),
        ("http://169.254.169.254/v1", "local", False),
        ("http://8.8.8.8/v1", "local", False),
        ("http://[fe80::1]/v1", "local", False),
        ("http://192.168.1.5/v1", "cloud", False),
    ],
)
def test_domain_validation_follows_the_policy(endpoint: str, location: str, valid: bool) -> None:
    if valid:
        configuration(endpoint, location)
    else:
        with pytest.raises(ValueError):
            configuration(endpoint, location)


def test_the_embedding_operation_url_is_derived_from_the_saved_endpoint() -> None:
    from agent_platform_api.provider_boundary import embedding_operation_endpoint as op

    assert (
        op("http://host.docker.internal:18099/v1")
        == "http://host.docker.internal:18099/v1/embeddings"
    )
    assert op("http://10.0.0.5/v1/") == "http://10.0.0.5/v1/embeddings"
    assert op("https://api.example.com/v1/embeddings") == "https://api.example.com/v1/embeddings"
    assert (
        op("https://dashscope.aliyuncs.com/compatible-mode/v1")
        == "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
    )
    assert (
        op("https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings")
        == "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
    )


def test_a_saved_root_digest_matches_the_derived_admission_endpoint() -> None:
    from hashlib import sha256

    from agent_platform_api.content.live_provider import _saved_endpoint
    from agent_platform_api.provider_boundary import embedding_operation_endpoint

    saved = "http://10.0.0.5:8000/v1"
    derived = embedding_operation_endpoint(saved)
    assert _saved_endpoint(derived) == saved
    assert (
        sha256(_saved_endpoint(derived).encode()).hexdigest() == sha256(saved.encode()).hexdigest()
    )
    full = "https://dashscope.aliyuncs.com/compatible-mode/v1/embeddings"
    assert sha256(full.encode()).hexdigest() != sha256(_saved_endpoint(full).encode()).hexdigest()


def test_the_gateway_embedding_transport_uses_the_api_root_of_a_local_address(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import json
    import socket
    from types import SimpleNamespace

    from pydantic import SecretStr

    import agent_platform_api.content_provider.transport as transport
    from agent_platform_api.provider_execution.gateway import GatewayUsage, ModelGateway

    seen: dict[str, object] = {}

    class Gateway(ModelGateway):
        def embed(self, target, api_key, inputs, *, dimensions=None):  # type: ignore[no-untyped-def,override]
            seen.update(base=target.api_base, location=target.location, model=target.model_id)
            return [[0.1]], GatewayUsage(2, 0, None)

    monkeypatch.setattr(transport, "require_standalone_dispatch", lambda: None)
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("192.168.65.254", 80))]
    )
    admission = SimpleNamespace(
        endpoint="http://host.docker.internal:18099/v1/embeddings",
        allowed_addresses=("192.168.65.254",),
        deadline_seconds=5,
        provider="OpenAI-compatible-local",
        upstream_model="m",
    )
    body = json.dumps({"model": "m", "input": ["x"], "dimensions": 1}).encode()
    reply = transport.GatewayEmbeddingTransport(Gateway()).send(
        admission, body, SecretStr("k12345"), before_send=lambda: 5.0
    )
    assert json.loads(reply)["data"][0]["embedding"] == [0.1]
    assert seen == {
        "base": "http://host.docker.internal:18099/v1",
        "location": "local",
        "model": "m",
    }
