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


# --- CR-MODEL-PUBLIC-HTTP-20261216: a public plain-http model only with an explicit risk flag ---------

PUBLIC_HTTP = f"http://{PUBLIC}:20090/v1"


def flagged(endpoint: str = PUBLIC_HTTP, **changes: Any) -> ModelConfiguration:
    raw: dict[str, Any] = {
        "name": "m", "provider": "OpenAI-compatible-local", "model_id": "mimo-v2.6:9b",
        "endpoint": endpoint, "type": "Chat", "location": "cloud", "environment": "TEST",
        "credential_reference": None,
    }  # fmt: skip
    raw.update(changes)
    return ModelConfiguration.model_validate(raw)


def test_public_http_is_refused_without_the_flag_and_accepted_with_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    refused = endpoint_problem(PUBLIC_HTTP)
    assert refused is not None and refused.code == "endpoint_http_requires_private"
    assert endpoint_problem(PUBLIC_HTTP, True) is None
    assert endpoint_problem(TUNNEL, True) is None  # https never needs it
    assert (
        location_for_save(PUBLIC_HTTP, "OpenAI-compatible-local", "local") == "local"
    )  # old fallback
    assert location_for_save(PUBLIC_HTTP, "OpenAI-compatible-local", "local", True) == "cloud"
    assert effective_location(PUBLIC_HTTP, "local") == "cloud"


def test_the_flag_makes_a_public_http_model_approvable_and_is_part_of_its_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)
    with pytest.raises(ValueError, match="endpoint_http_requires_private"):
        config(PUBLIC_HTTP)  # a numeric public http address cannot even be stored without the flag
    assert approval_protocol(config("http://models.example.test/v1")) is None
    model = flagged(allow_plaintext_public_http=True)
    assert approval_protocol(model) == "openai-compatible/1"
    assert model.model_dump()["allow_plaintext_public_http"] is True
    from agent_platform_api.business.version import snapshot_hash

    named = "http://models.example.test/v1"  # a name: the address is only judged at save
    changed = flagged(named, allow_plaintext_public_http=True, location="local")
    unchanged = flagged(named, allow_plaintext_public_http=False, location="local")
    assert snapshot_hash(changed.model_dump(mode="json")) != snapshot_hash(
        unchanged.model_dump(mode="json")
    )
    # an unflagged configuration does not carry the key, so historical digests stay as they were
    assert "allow_plaintext_public_http" not in unchanged.model_dump(mode="json")


def test_the_flag_is_only_for_plain_http_generic_models() -> None:
    with pytest.raises(ValueError, match="plaintext_public_http_not_applicable"):
        flagged(TUNNEL, allow_plaintext_public_http=True)
    with pytest.raises(ValueError, match="plaintext_public_http_not_applicable"):
        flagged(PUBLIC_HTTP, allow_plaintext_public_http=True, provider="DeepSeek")
    with pytest.raises(ValueError, match="endpoint_http_requires_private"):
        flagged(PUBLIC_HTTP)  # plain http to a public address without the flag


def test_private_and_https_models_ignore_the_flag_question(monkeypatch: pytest.MonkeyPatch) -> None:
    resolves(monkeypatch, PRIVATE)
    assert endpoint_problem("http://host.docker.internal:11434/v1") is None
    assert (
        location_for_save(
            "http://host.docker.internal:11434/v1", "OpenAI-compatible-local", "local"
        )
        == "local"
    )
    clear_cache()
    resolves(monkeypatch, PUBLIC)
    assert location_for_save(TUNNEL, "OpenAI-compatible-local", "local") == "cloud"


def test_the_gateway_reaches_a_flagged_public_http_address_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolves(monkeypatch, PUBLIC)

    def target(**changes: Any) -> GatewayTarget:
        raw: dict[str, Any] = dict(
            provider="OpenAI-compatible-local", model_id="m", api_base=PUBLIC_HTTP, model_type="Chat",
            location="cloud", reasoning=None, timeout_seconds=30, approved_addresses=(PUBLIC,),
        )  # fmt: skip
        raw.update(changes)
        return GatewayTarget(**raw)

    with pytest.raises(GatewayError):
        check_destination(target())  # plain http to a public address, no flag
    check_destination(target(allow_plaintext_public_http=True))
    resolves(monkeypatch, PRIVATE)
    with pytest.raises(GatewayError):
        check_destination(
            target(allow_plaintext_public_http=True)
        )  # the address changed to a private one
    resolves(monkeypatch, "169.254.169.254")
    with pytest.raises(GatewayError):
        check_destination(
            target(allow_plaintext_public_http=True, approved_addresses=("169.254.169.254",))
        )


def test_the_flag_travels_from_the_admission_to_the_gateway_target() -> None:
    from types import SimpleNamespace

    from agent_platform_api.provider_execution.gateway_transport import target_of

    def admission(flag: bool) -> Any:
        return SimpleNamespace(
            configuration=SimpleNamespace(
                deepseek=None,
                openai_compatible=SimpleNamespace(
                    model="m", model_type="Chat", reasoning=None, allow_plaintext_public_http=flag
                ),
                embedding=None, endpoint=PUBLIC_HTTP, timeout_seconds=30,
            ),
            model_name="m", provider_name="OpenAI-compatible-local", allowed_addresses=(PUBLIC,),
        )  # fmt: skip

    assert target_of(admission(True)).allow_plaintext_public_http is True
    assert target_of(admission(False)).allow_plaintext_public_http is False
    assert target_of(admission(True)).location == "cloud"
