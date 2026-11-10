"""Synthetic openai-compatible/1 fixtures: loopback server only, never a real provider."""

import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr, ValidationError
from test_provider_boundary import reference

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import CredentialBinding
from agent_platform_api.model_governance.domain import (
    Limits,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)
from agent_platform_api.openai_compatible_protocol import (
    parse_response_with_usage,
    prepare_request,
)
from agent_platform_api.provider_boundary import (
    OpenAICompatibleOptions,
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
    chat_options,
    openai_compatible_endpoint,
    openai_compatible_local_http,
    openai_operation_endpoint,
)
from agent_platform_api.provider_execution.deadline import NetworkDeadline
from agent_platform_api.provider_execution.destination import resolve_destination
from agent_platform_api.provider_execution.domain import (
    ExecutionError,
    ProviderAdmission,
)
from agent_platform_api.provider_execution.policy_limits import (
    PolicyUsage,
    check_limits,
    reserved_tokens,
)
from agent_platform_api.provider_execution.probe_confirmation import (
    ConfirmConnectionProbe,
    ConnectionProbePolicy,
    confirmed_admission,
    make_offer,
)
from agent_platform_api.provider_execution.transport import AdmittedHTTPStransport

FUTURE = datetime.now(UTC) + timedelta(days=1)
PAST = datetime.now(UTC) - timedelta(days=1)


def credential_binding(record: MetadataRecord) -> CredentialBinding:
    return CredentialBinding(
        registry_id=record.id,
        registry_revision=record.revision,
        generation=uuid4(),
        owner_id=uuid4(),
        session_id=uuid4(),
        provider="ExampleProvider",
        model_id="synthetic-model",
        endpoint="https://api.example.com/v1",
        created_at=datetime.now(UTC),
        expires_at=FUTURE,
    )


def probe_model_policy(record: MetadataRecord) -> MetadataRecord:
    return MetadataRecord(
        id=UUID(int=3),
        revision=1,
        selected_revision=1,
        configuration=PolicyConfiguration(
            name="p",
            scope="platform",
            pool="platform_ai",
            environment="TEST",
            data_location="cloud",
            cloud_fallback=False,
            bindings={
                "business_modeling": ResourceReference(
                    resource_id=record.id, version=str(record.revision)
                )
            },
        ),
        actor_id=uuid4(),
        trace_id=uuid4(),
        reason="t",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def options(model_type: str = "Chat", **overrides: Any) -> OpenAICompatibleOptions:
    raw: dict[str, Any] = {
        "model_type": model_type,
        "model": "synthetic-model",
        "input_minor_units_per_million": 1000,
        "price_reference": reference(90),
        "price_valid_until": FUTURE,
    }
    if model_type == "Chat":
        raw.update(max_tokens=512, output_minor_units_per_million=2000)
    raw.update(overrides)
    return OpenAICompatibleOptions.model_validate(raw)


def configuration(
    model_type: str = "Chat",
    *,
    endpoint: str = "https://api.example.com/v1",
    **overrides: Any,
) -> ProviderOperatorConfiguration:
    raw: dict[str, Any] = {
        "evidence": {
            "pool": "platform_ai",
            "task": "business_modeling",
            "provider": reference(1).model_dump(mode="json"),
            "model": ResourceReference(resource_id=UUID(int=2), version="2").model_dump(
                mode="json"
            ),
            "policy": ResourceReference(resource_id=UUID(int=3), version="1").model_dump(
                mode="json"
            ),
            "destination": reference(4).model_dump(mode="json"),
            "credential_reference": ResourceReference(
                resource_id=UUID(int=5), version="1"
            ).model_dump(mode="json"),
            "approval": reference(6).model_dump(mode="json"),
            "egress_classification": "Public",
        },
        "protocol": "openai-compatible/1",
        "endpoint": endpoint,
        "openai_compatible": options(model_type).model_dump(mode="json"),
        "budget_reference": reference(7).model_dump(mode="json"),
        "currency": "USD",
        "max_cost_minor_units": 100000,
        "max_input_bytes": 65536,
        "max_output_bytes": 65536,
        "timeout_seconds": 30,
        "allowed_context": (
            "analyst-context/1" if model_type == "Chat" else "embedding-probe/1"
        ),
    }
    raw.update(overrides)
    return ProviderOperatorConfiguration.model_validate(raw)


def admission(config: ProviderOperatorConfiguration, **overrides: Any) -> ProviderAdmission:
    identity = overrides.get("id", uuid4())
    # The exact-admission validator pins evidence refs to the admission identity.
    evidence_raw = config.evidence.model_dump(mode="json")
    evidence_raw["approval"] = ResourceReference(
        resource_id=identity, version="1"
    ).model_dump(mode="json")
    config = ProviderOperatorConfiguration.model_validate(
        config.model_dump() | {"evidence": evidence_raw}
    )
    raw: dict[str, Any] = {
        "id": identity,
        "owner_id": uuid4(),
        "registry_id": UUID(int=2),
        "registry_revision": 2,
        "credential_generation": UUID(int=5),
        "policy_id": UUID(int=3),
        "policy_revision": 1,
        "provider_name": "ExampleProvider",
        "model_name": "synthetic-model",
        "allowed_addresses": ("93.184.216.34",),
        "total_minor_units": 100000,
        "attempt_limit": 1,
        "created_at": datetime.now(UTC),
        "expires_at": datetime.now(UTC) + timedelta(minutes=5),
        "trace_id": uuid4(),
        "configuration": config,
    }
    raw.update(overrides)
    return ProviderAdmission.model_validate(raw)


# --- endpoint and options boundary matrix ---------------------------------


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://api.example.com/v1",
        "https://api.example.com/v1/",
        "https://203.0.113.10:8443/openai/v1",
        "http://localhost:11434/v1",
        "http://127.0.0.1:8000/v1",
        "http://[::1]:8080/v1",
    ],
)
def test_openai_compatible_endpoint_accepts_https_and_loopback_http(endpoint: str) -> None:
    assert openai_compatible_endpoint(endpoint)
    assert configuration(endpoint=endpoint)


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://api.example.com/v1",
        "http://10.0.0.1:8000/v1",
        "http://192.168.1.10/v1",
        "http://user@localhost:11434/v1",
        "http://localhost:11434/v1?key=1",
        "https://api.example.com/v1#frag",
        "https://api.example.com/v1?x=1",
        "ftp://api.example.com/v1",
        "https://api.example.com/v1 with space",
        "https://api.example.com:65536/v1",
        "https://api.example.com:0/v1",
    ],
)
def test_openai_compatible_endpoint_rejects_non_loopback_http_and_unsafe_parts(
    endpoint: str,
) -> None:
    assert not openai_compatible_endpoint(endpoint)
    with pytest.raises(ValidationError):
        configuration(endpoint=endpoint)


def test_operation_endpoint_appends_model_type_path() -> None:
    assert (
        openai_operation_endpoint("https://api.example.com/v1/", "Chat")
        == "https://api.example.com/v1/chat/completions"
    )
    assert (
        openai_operation_endpoint("http://localhost:11434/v1", "Embedding")
        == "http://localhost:11434/v1/embeddings"
    )
    assert (
        openai_operation_endpoint("https://api.example.com/v1", "Reranker")
        == "https://api.example.com/v1/rerank"
    )
    assert openai_compatible_local_http("http://localhost:11434/v1")
    assert not openai_compatible_local_http("https://api.example.com/v1")


@pytest.mark.parametrize(
    "model_type,extra,code",
    [
        ("Chat", {"max_tokens": None}, "openai_compatible_chat_options_incomplete"),
        (
            "Chat",
            {"output_minor_units_per_million": None},
            "openai_compatible_chat_options_incomplete",
        ),
        ("Embedding", {"max_tokens": 100}, "openai_compatible_options_invalid"),
        ("Embedding", {"output_minor_units_per_million": 5}, "openai_compatible_options_invalid"),
        ("Embedding", {"json_mode": False}, "openai_compatible_options_invalid"),
        ("Reranker", {"max_tokens": 100}, "openai_compatible_options_invalid"),
    ],
)
def test_openai_compatible_options_per_type_fields(
    model_type: str, extra: dict[str, Any], code: str
) -> None:
    with pytest.raises(ValidationError, match=code):
        options(model_type, **extra)


def test_openai_compatible_options_exact_price_reference() -> None:
    with pytest.raises(ValidationError, match="exact_provider_price_reference_required"):
        options(price_reference=ResourceReference(resource_id=UUID(int=90), version="latest"))


def test_openai_compatible_options_mutually_exclusive_with_other_protocols() -> None:
    raw = configuration().model_dump()
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(
            raw | {"deepseek": {"model": "m", "max_tokens": 1,
                                "input_minor_units_per_million": 1,
                                "output_minor_units_per_million": 1,
                                "price_reference": reference(91).model_dump(mode="json"),
                                "price_valid_until": FUTURE}}
        )
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(
            raw | {"protocol": "deepseek-chat/1",
                   "endpoint": "https://api.deepseek.com/chat/completions"}
        )
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(raw | {"openai_compatible": None})


def test_execution_profiles_accept_openai_chat_and_reject_embedding() -> None:
    analyst = configuration(
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
        openai_compatible=options("Chat", max_tokens=65536).model_dump(mode="json"),
    )
    assert analyst.execution_profile == "business-analyst-max/1"
    with pytest.raises(ValidationError, match="analyst_execution_profile_invalid"):
        configuration(
            model_type="Embedding",
            execution_profile="business-analyst-max/1",
            timeout_seconds=600,
            max_input_bytes=131072,
            max_output_bytes=262144,
            allowed_context="analyst-context/1",
        )


def test_chat_options_returns_only_chat_wire_options() -> None:
    chat = configuration()
    assert chat_options(chat) is not None
    embedding = configuration("Embedding")
    assert chat_options(embedding) is None
    assert chat_options(configuration("Reranker")) is None


# --- wire adapter ----------------------------------------------------------


def chat_response(
    content: str = '{"kind":"questions","questions":["q"]}',
    *,
    model: str = "synthetic-model",
    usage: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "id": "chatcmpl-1",
        "object": "chat.completion",
        "created": 1,
        "model": model,
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
        "usage": (
            {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
            if usage is None
            else usage
        ),
    }


def test_chat_request_body_json_mode_and_wire_path() -> None:
    config = configuration()
    body = json.loads(prepare_request(config, {"input": "synthetic"}))
    assert body["model"] == "synthetic-model"
    assert body["stream"] is False and body["max_tokens"] == 512
    assert body["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert json.loads(body["messages"][1]["content"]) == {"input": "synthetic"}


def test_chat_request_body_without_json_mode_omits_response_format() -> None:
    config = configuration(
        openai_compatible=options("Chat", json_mode=False).model_dump(mode="json")
    )
    body = json.loads(prepare_request(config, {"input": "synthetic"}))
    assert "response_format" not in body


def test_chat_parse_usage_and_cost() -> None:
    config = configuration()
    output, cost, prompt, completion = parse_response_with_usage(
        config, chat_response()
    )
    assert output == {"kind": "questions", "questions": ["q"]}
    # (10*1000 + 5*2000 + 999999) // 1000000 == 1
    assert (cost, prompt, completion) == (1, 10, 5)


def test_chat_parse_missing_usage_meters_reserved_bound() -> None:
    config = configuration()
    raw = chat_response()
    del raw["usage"]
    output, cost, prompt, completion = parse_response_with_usage(config, raw)
    assert output == {"kind": "questions", "questions": ["q"]}
    assert cost == config.max_cost_minor_units
    assert (prompt, completion) == (1048576, 512)


@pytest.mark.parametrize(
    "raw,exc",
    [
        ({"object": "chat.completion"}, ValidationError),
        (chat_response(model="other-model"), ProviderBoundaryError),
        (chat_response(content="not-json"), ValueError),
        (chat_response(content='{"a":1,"a":2}'), ValueError),
        (
            {**chat_response(), "usage": {"prompt_tokens": 10, "completion_tokens": 5,
                                          "total_tokens": 16}},
            ProviderBoundaryError,
        ),
        (
            {**chat_response(), "usage": {"prompt_tokens": 10, "completion_tokens": 600,
                                          "total_tokens": 610}},
            ProviderBoundaryError,
        ),
        (
            {**chat_response(), "choices": [{"index": 0, "finish_reason": "length",
                                             "message": {"role": "assistant",
                                                         "content": "{}"}}]},
            ValidationError,
        ),
        ({**chat_response(), "object": "text_completion"}, ValidationError),
    ],
)
def test_chat_parse_rejects_unproven_responses(
    raw: dict[str, Any], exc: type[Exception]
) -> None:
    with pytest.raises(exc):
        parse_response_with_usage(configuration(), raw)


def test_chat_parse_partial_usage_falls_back_to_estimated_bound() -> None:
    config = configuration()
    raw = chat_response(usage={"prompt_tokens": 10})
    output, cost, _prompt, _completion = parse_response_with_usage(config, raw)
    assert output == {"kind": "questions", "questions": ["q"]}
    assert cost == config.max_cost_minor_units


def test_chat_prepare_rejects_expired_price_before_any_request() -> None:
    config = configuration(
        openai_compatible=options("Chat", price_valid_until=PAST).model_dump(mode="json")
    )
    with pytest.raises(ProviderBoundaryError, match="provider_price_unavailable"):
        prepare_request(config, {"input": "synthetic"})


def test_chat_prepare_rejects_insufficient_worst_case_budget() -> None:
    config = configuration(max_cost_minor_units=1)
    with pytest.raises(ProviderBoundaryError, match="provider_budget_insufficient"):
        prepare_request(config, {"input": "synthetic"})


# --- loopback transport end to end ----------------------------------------


class _FakeOpenAI(BaseHTTPRequestHandler):
    requests: list[tuple[str, dict[str, Any]]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length))
        type(self).requests.append((self.path, body))
        if self.path.endswith("/chat/completions"):
            payload = chat_response()
        elif self.path.endswith("/embeddings"):
            payload = {
                "object": "list",
                "data": [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}],
                "usage": {"prompt_tokens": 3, "total_tokens": 3},
            }
        elif self.path.endswith("/rerank"):
            payload = {
                "id": "r1",
                "results": [{"index": 0, "relevance_score": 0.9}],
                "usage": {"prompt_tokens": 4, "total_tokens": 4},
            }
        else:
            self.send_response(404)
            self.end_headers()
            return
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *_args: Any) -> None:
        pass


@pytest.fixture
def fake_openai() -> Any:
    _FakeOpenAI.requests = []
    server = HTTPServer(("127.0.0.1", 0), _FakeOpenAI)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    thread.join(timeout=5)


def loopback_admission(
    port: int, model_type: str, *, host: str = "127.0.0.1"
) -> ProviderAdmission:
    config = configuration(
        model_type,
        endpoint=f"http://{host}:{port}/v1",
        allowed_context=(
            "analyst-context/1" if model_type == "Chat" else "embedding-probe/1"
        ),
    )
    return admission(config, allowed_addresses=("127.0.0.1", "::1"))


def test_loopback_chat_embedding_and_rerank_probes(fake_openai: int) -> None:
    transport = AdmittedHTTPStransport()

    def resolve() -> SecretStr:
        return SecretStr("synthetic-only")

    chat = transport.run(
        loopback_admission(fake_openai, "Chat"), {"input": "synthetic"}, resolve, lambda: False
    )
    assert chat.output == {"kind": "questions", "questions": ["q"]}
    assert chat.content_kind == "analyst"
    embedding = transport.run(
        loopback_admission(fake_openai, "Embedding"), {}, resolve, lambda: False
    )
    assert embedding.output == "ok" and embedding.content_kind == "connection_probe"
    rerank = transport.run(
        loopback_admission(fake_openai, "Reranker"), {}, resolve, lambda: False
    )
    assert rerank.output == "ok" and rerank.content_kind == "connection_probe"
    paths = [path for path, _ in _FakeOpenAI.requests]
    assert paths == [
        "/v1/chat/completions",
        "/v1/embeddings",
        "/v1/rerank",
    ]
    chat_body = _FakeOpenAI.requests[0][1]
    assert chat_body["response_format"] == {"type": "json_object"}
    assert _FakeOpenAI.requests[1][1]["input"] == ["ping"]
    assert _FakeOpenAI.requests[2][1]["documents"] == ["pong"]


def test_loopback_localhost_hostname(fake_openai: int) -> None:
    transport = AdmittedHTTPStransport()
    result = transport.run(
        loopback_admission(fake_openai, "Embedding", host="localhost"),
        {},
        lambda: SecretStr("synthetic-only"),
        lambda: False,
    )
    assert result.output == "ok"


def test_non_loopback_http_endpoint_rejected_before_dns(fake_openai: int) -> None:
    with pytest.raises(ValidationError):
        configuration("Chat", endpoint=f"http://10.0.0.1:{fake_openai}/v1")


def test_resolve_destination_pins_only_listed_loopback(fake_openai: int) -> None:
    loopback = loopback_admission(fake_openai, "Embedding")
    deadline = NetworkDeadline(10)
    try:
        host, port, address = resolve_destination(loopback, deadline)
        assert host == "127.0.0.1" and port == fake_openai
        assert address in ("127.0.0.1", "::1")
    finally:
        deadline.close()
    denied = admission(
        configuration(
            "Embedding",
            endpoint=f"http://localhost:{fake_openai}/v1",
            allowed_context="embedding-probe/1",
        ),
        allowed_addresses=("93.184.216.34",),
    )
    # A public-only pin set cannot contain the loopback resolution.
    deadline = NetworkDeadline(10)
    try:
        with pytest.raises(ExecutionError, match="provider_destination_denied"):
            resolve_destination(denied, deadline)
    finally:
        deadline.close()


# --- probe policy ----------------------------------------------------------


def probe_policy(**overrides: Any) -> ConnectionProbePolicy:
    raw: dict[str, Any] = {
        "id": uuid4(),
        "provider_name": "ExampleProvider",
        "protocol": "openai-compatible/1",
        "endpoint": "https://api.example.com/v1",
        "provider": reference(1).model_dump(mode="json"),
        "destination": reference(4).model_dump(mode="json"),
        "budget": reference(8).model_dump(mode="json"),
        "currency": "USD",
        "max_cost_minor_units": 100,
        "total_minor_units": 10000,
        "attempt_limit": 1,
        "openai_compatible": options("Chat").model_dump(mode="json"),
        "allowed_addresses": ("93.184.216.34",),
        "expires_at": FUTURE,
        "approved_by": "operator",
        "approval_reference": "approval-1",
    }
    raw.update(overrides)
    return ConnectionProbePolicy.model_validate(raw)


def registry_record(
    *,
    model_type: str = "Chat",
    endpoint: str = "https://api.example.com/v1",
    location: str = "cloud",
    provider: str = "ExampleProvider",
    model_id: str = "synthetic-model",
) -> MetadataRecord:
    return MetadataRecord(
        id=UUID(int=2),
        revision=3,
        selected_revision=3,
        configuration=ModelConfiguration(
            name="example",
            provider=provider,
            model_id=model_id,
            endpoint=endpoint,
            type=model_type,  # type: ignore[arg-type]
            location=location,  # type: ignore[arg-type]
            environment="TEST",
        ),
        actor_id=uuid4(),
        trace_id=uuid4(),
        reason="test",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )


def test_probe_policy_supports_openai_chat_and_types() -> None:
    policy = probe_policy()
    assert policy.supports(registry_record())
    for model_type in ("Embedding", "Reranker"):
        typed = probe_policy(
            openai_compatible=options(model_type).model_dump(mode="json"),
            endpoint="https://api.example.com/v1",
        )
        assert typed.supports(
            registry_record(model_type=model_type, model_id="synthetic-model")
        )


def test_probe_policy_supports_rejects_mismatch_and_wrong_location() -> None:
    policy = probe_policy()
    assert not policy.supports(registry_record(model_id="other-model"))
    assert not policy.supports(registry_record(endpoint="https://other.example.com/v1"))
    assert not policy.supports(registry_record(provider="OtherProvider"))
    local_http = probe_policy(endpoint="http://localhost:11434/v1")
    # Registry metadata itself refuses plain http outside location=local.
    with pytest.raises(ValidationError):
        registry_record(endpoint="http://localhost:11434/v1", location="cloud")
    assert local_http.supports(
        registry_record(endpoint="http://localhost:11434/v1", location="local")
    )
    https = probe_policy()
    assert not https.supports(
        registry_record(endpoint="https://api.example.com/v1", location="local")
    )


def test_probe_policy_bounded_allows_loopback_only_for_openai() -> None:
    deepseek = {
        "model": "synthetic-model",
        "max_tokens": 512,
        "input_minor_units_per_million": 1000,
        "output_minor_units_per_million": 2000,
        "price_reference": reference(91).model_dump(mode="json"),
        "price_valid_until": FUTURE,
    }
    with pytest.raises(ValidationError):
        probe_policy(
            protocol="deepseek-chat/1",
            endpoint="https://api.deepseek.com/chat/completions",
            openai_compatible=None,
            deepseek=deepseek,
            allowed_addresses=("127.0.0.1",),
        )
    local = probe_policy(
        endpoint="http://localhost:11434/v1",
        allowed_addresses=("127.0.0.1", "::1"),
    )
    assert set(local.allowed_addresses) == {"127.0.0.1", "::1"}


def test_confirmed_admission_builds_openai_configuration() -> None:
    policy = probe_policy()
    record = registry_record()
    binding = credential_binding(record)
    offer = make_offer(policy, record, binding, probe_model_policy(record))
    command = ConfirmConnectionProbe(
        expected_revision=record.revision,
        credential_generation=binding.generation,
        idempotency_key=uuid4(),
        confirmed=True,
        offer_hash=snapshot_hash(offer.model_dump(mode="json")),
    )
    admission = confirmed_admission(
        policy, offer, command, identity=uuid4(), owner=binding.owner_id, trace=uuid4()
    )
    config = admission.configuration
    assert config.protocol == "openai-compatible/1"
    assert config.endpoint == "https://api.example.com/v1"
    assert config.openai_compatible is not None
    assert config.openai_compatible.model_type == "Chat"
    assert config.allowed_context == "analyst-context/1"
    assert admission.model_name == "synthetic-model"


def test_confirmed_admission_embedding_probe_context() -> None:
    policy = probe_policy(
        openai_compatible=options("Embedding").model_dump(mode="json")
    )
    record = registry_record(model_type="Embedding")
    binding = credential_binding(record)
    offer = make_offer(policy, record, binding, probe_model_policy(record))
    command = ConfirmConnectionProbe(
        expected_revision=record.revision,
        credential_generation=binding.generation,
        idempotency_key=uuid4(),
        confirmed=True,
        offer_hash=snapshot_hash(offer.model_dump(mode="json")),
    )
    admission = confirmed_admission(
        policy, offer, command, identity=uuid4(), owner=binding.owner_id, trace=uuid4()
    )
    assert admission.configuration.allowed_context == "embedding-probe/1"


# --- policy limits ---------------------------------------------------------


def test_reserved_tokens_and_check_limits_for_openai_chat() -> None:
    chat = admission(configuration())
    assert reserved_tokens(chat) == 1048576 + 512
    check_limits(Limits(), PolicyUsage(), chat)
    with pytest.raises(Exception, match="policy_limit_context_tokens"):
        check_limits(Limits(context_tokens=1000), PolicyUsage(), chat)
    with pytest.raises(Exception, match="policy_token_bound_unavailable"):
        reserved_tokens(admission(configuration("Embedding")))
