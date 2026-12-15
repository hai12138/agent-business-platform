# ruff: noqa: E501
"""The deployment location of a model follows where its address resolves, not a stored selector."""

from __future__ import annotations

import socket
from typing import Any

import pytest
from pydantic import SecretStr

from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.provider_execution import gateway as gw
from agent_platform_api.provider_execution.gateway import (
    GatewayError,
    GatewayTarget,
    check_destination,
)
from agent_platform_api.provider_execution.location import (
    LocationError,
    clear_cache,
    derive_location,
    effective_location,
    endpoint_problem,
    location_for_save,
)
from agent_platform_api.provider_execution.readiness import approval_protocol, unsupported_code

TUNNEL = "https://code-cave.nat100.top/v1"
PUBLIC, PRIVATE, LINK_LOCAL = "93.184.216.34", "192.168.1.20", "169.254.169.254"


@pytest.fixture(autouse=True)
def fresh() -> Any:
    clear_cache()
    yield
    clear_cache()


def resolves(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", (item, 443)) for item in addresses]
    )


def config(
    endpoint: str,
    *,
    provider: str = "OpenAI-compatible-local",
    location: str = "local",
    type: str = "Chat",
) -> ModelConfiguration:  # noqa: A002
    return ModelConfiguration.model_validate(
        {
            "name": "m", "provider": provider, "model_id": "mimo-v2.6:9b", "endpoint": endpoint,
            "type": type, "location": location, "environment": "TEST", "credential_reference": None,
        }
    )  # fmt: skip


def code_of(call: Any) -> str:
    with pytest.raises(LocationError) as caught:
        call()
    return caught.value.code


def test_every_public_address_is_cloud_every_private_one_is_local(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    assert derive_location(TUNNEL) == "cloud"
    clear_cache()
    resolves(monkeypatch, PRIVATE, "10.0.0.7")
    assert derive_location("http://host.docker.internal:11434/v1") == "local"
    clear_cache()
    resolves(monkeypatch, "127.0.0.1")
    assert derive_location("http://localhost:11434/v1") == "local"


def test_ip_literals_need_no_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("no DNS for a literal"))
    assert derive_location("https://93.184.216.34/v1") == "cloud"
    assert derive_location("http://192.168.1.20:8000/v1") == "local"
    assert derive_location("http://[::1]:11434/v1") == "local"


def test_mixed_unresolvable_and_refused_addresses_are_named_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC, PRIVATE)
    assert code_of(lambda: derive_location(TUNNEL)) == "endpoint_mixed_addresses"
    clear_cache()
    resolves(monkeypatch, LINK_LOCAL)
    assert code_of(lambda: derive_location(TUNNEL)) == "endpoint_not_allowed"
    clear_cache()

    def fail(*a: Any, **k: Any) -> Any:
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    with pytest.raises(LocationError) as caught:
        derive_location(TUNNEL)
    assert (caught.value.code, caught.value.host) == (
        "endpoint_unresolvable",
        "code-cave.nat100.top",
    )
    assert "no such host" not in str(caught.value)


def test_plain_http_to_a_public_address_is_refused_with_its_own_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    problem = endpoint_problem("http://code-cave.nat100.top/v1")
    assert problem is not None and problem.code == "endpoint_http_requires_private"
    assert endpoint_problem(TUNNEL) is None
    clear_cache()
    resolves(monkeypatch, PRIVATE)
    assert endpoint_problem("http://host.docker.internal:11434/v1") is None
    assert endpoint_problem("https://models.corp.local/v1") is None


def test_a_public_https_tunnel_with_the_local_preset_is_approvable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    stored_local = config(TUNNEL, location="local")
    assert approval_protocol(stored_local) == "openai-compatible/1"
    assert approval_protocol(config(TUNNEL, location="cloud")) == "openai-compatible/1"
    assert effective_location(TUNNEL, "local") == "cloud"


def test_a_private_https_address_and_a_private_http_address_stay_local(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PRIVATE)
    assert (
        approval_protocol(config("https://models.corp.local/v1", location="cloud"))
        == "openai-compatible/1"
    )
    assert (
        approval_protocol(config("http://host.docker.internal:11434/v1")) == "openai-compatible/1"
    )
    assert effective_location("https://models.corp.local/v1", "cloud") == "local"


def test_plain_http_to_a_public_address_has_no_protocol_and_a_precise_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    bad = config("http://code-cave.nat100.top/v1")
    assert approval_protocol(bad) is None
    from agent_platform_api.model_governance.domain import MetadataRecord

    record = MetadataRecord.model_construct(configuration=bad, disabled=False)
    assert unsupported_code(record) == "endpoint_http_requires_private"
    other = MetadataRecord.model_construct(
        configuration=config(TUNNEL, type="Chat"), disabled=False
    )
    assert unsupported_code(other) == "provider_profile_unsupported"


def test_an_unresolvable_address_falls_back_to_the_stored_value_without_flapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*a: Any, **k: Any) -> Any:
        raise socket.gaierror("temporary")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert effective_location(TUNNEL, "local") == "local"
    assert (
        approval_protocol(config("http://models.corp.local/v1", location="local"))
        == "openai-compatible/1"
    )


def test_deepseek_and_bailian_keep_their_fixed_cloud_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    resolves(monkeypatch, PRIVATE)  # even a poisoned resolution cannot change them
    deepseek = config(
        "https://api.deepseek.com/chat/completions", provider="DeepSeek", location="cloud"
    )
    assert approval_protocol(deepseek) == "deepseek-chat/1"
    bailian = config(
        "https://dashscope.aliyuncs.com/compatible-mode/v1", provider="阿里百炼", location="cloud"
    )
    assert approval_protocol(bailian) == "openai-compatible/1"
    assert location_for_save(bailian.endpoint, bailian.provider, "cloud") == "cloud"
    assert location_for_save(deepseek.endpoint, "DeepSeek", "cloud") == "cloud"


def test_saving_records_the_derived_location_and_never_blocks_the_save(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    assert location_for_save(TUNNEL, "OpenAI-compatible-local", "local") == "cloud"
    clear_cache()
    resolves(monkeypatch, PRIVATE)
    assert (
        location_for_save("https://models.corp.local/v1", "OpenAI-compatible", "cloud") == "local"
    )
    clear_cache()
    resolves(monkeypatch, PUBLIC)
    # plain http to a public address would be an invalid record: the stored value stays, the reason is shown later
    assert (
        location_for_save("http://code-cave.nat100.top/v1", "OpenAI-compatible-local", "local")
        == "local"
    )
    clear_cache()
    resolves(monkeypatch, PUBLIC, PRIVATE)
    assert location_for_save(TUNNEL, "OpenAI-compatible-local", "local") == "local"


def test_the_gateway_calls_a_public_tunnel_as_a_cloud_target_and_a_private_one_as_local(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    from agent_platform_api.provider_execution.gateway_transport import target_of

    resolves(monkeypatch, PUBLIC)
    configuration = SimpleNamespace(
        deepseek=None,
        openai_compatible=SimpleNamespace(model="mimo-v2.6:9b", model_type="Chat", reasoning=None),
        embedding=None, endpoint=TUNNEL, timeout_seconds=30,
    )  # fmt: skip
    admission = SimpleNamespace(
        configuration=configuration, model_name="mimo-v2.6:9b",
        provider_name="OpenAI-compatible-local", allowed_addresses=(PUBLIC,),
    )  # fmt: skip
    target = target_of(admission)  # type: ignore[arg-type]
    assert (target.location, target.api_base) == ("cloud", TUNNEL)
    check_destination(target)
    private = GatewayTarget(
        provider="OpenAI-compatible-local", model_id="m", api_base="https://models.corp.local/v1",
        model_type="Chat", location="local", reasoning=None, timeout_seconds=30,
        approved_addresses=(PRIVATE,),
    )  # fmt: skip
    resolves(monkeypatch, PRIVATE)
    check_destination(private)
    resolves(monkeypatch, "10.9.9.9")
    with pytest.raises(GatewayError):
        check_destination(private)
    assert gw.SecretStr is SecretStr
