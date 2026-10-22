"""Actual DSH/stdio/host-HTTPS code with synthetic socket responses and memory stores.

Only the OS deny-network + DB-blocked driver may supply dsh_integration_tools. A
real_provider enum here tests the real transport mapping, not supplier qualification.
No PostgreSQL, actual network, live Key, billing or durable restart evidence is claimed.
"""

from __future__ import annotations

import json
import socket
import subprocess
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, NoReturn, Protocol, cast
from uuid import uuid4

import pytest
from dsh_integration_support import FIXTURE_KEY, FIXTURE_TOKEN, CountingTransport, IntegrationCase
from pydantic import JsonValue, SecretStr

from agent_platform_api.analyst.domain import (
    AnalystConfirmationRequest,
    ProviderAnalystContext,
    ProviderAnalystTurn,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution import dsh_offline, dsh_transport
from agent_platform_api.provider_execution.domain import (
    ProviderAdmission,
    ProviderClaim,
    ProviderResultRejected,
)
from agent_platform_api.provider_execution.dsh_transport import (
    DshArtifactConfiguration,
    DshExecutionTransport,
)
from agent_platform_api.provider_http import ProviderUsageResult


def no_canary(value: bytes | str) -> None:
    present = FIXTURE_KEY.encode() in value if isinstance(value, bytes) else FIXTURE_KEY in value
    if present:
        pytest.fail("host credential crossed a child/diagnostic boundary", pytrace=False)


@pytest.fixture(autouse=True)
def enforce_no_network_and_observe_child_inputs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[None]:
    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        pytest.fail("host integration attempted an actual network operation", pytrace=False)

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    original_encode = dsh_offline._encoded
    original_popen = subprocess.Popen
    frames: list[bytes] = []
    stderr_path = tmp_path / "synthetic-child-stderr"

    def encoded(value: object) -> bytes:
        frame = original_encode(value)
        no_canary(frame)
        frames.append(frame)
        return frame

    with stderr_path.open("wb") as stderr:

        def observed_popen(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
            # Check every subprocess input, not just the final receipt. No values are printed.
            no_canary(json.dumps(args))
            no_canary(json.dumps(kwargs.get("env", {})))
            assert kwargs["stderr"] == subprocess.DEVNULL
            kwargs["stderr"] = stderr
            return cast("subprocess.Popen[bytes]", original_popen(*args, **kwargs))

        monkeypatch.setattr(dsh_offline, "_encoded", encoded)
        monkeypatch.setattr(subprocess, "Popen", observed_popen)
        yield
    no_canary(stderr_path.read_bytes())
    assert frames, "the actual stdio adapter did not write a frame"


class ObservedHostTransport(DshExecutionTransport):
    """Count and delegate; leave claim checks, IPC and HTTPS implementation untouched."""

    def __init__(self, configuration: DshArtifactConfiguration) -> None:
        super().__init__(configuration)
        self.calls = 0
        self.current_checks = 0
        self.safe_error: dict[str, JsonValue] | None = None
        self.model_matches: bool | None = None

    def diagnostic(self, plan: SocketPlan) -> str:
        # Deliberately exclude output, exception messages, local variables and identifiers.
        observation = self.last_observation or {}
        safe_observation = {
            key: value
            for key, value in observation.items()
            if key in {"dispatch_count", "transport_state", "content_state", "usage_state"}
            and isinstance(value, (str, int))
            and value
            in {
                0,
                1,
                "complete",
                "failed",
                "unproven",
                "probe_ok",
                "analyst_valid",
                "reported",
                "missing",
                "invalid",
                "not_checked",
            }
        }
        return json.dumps(
            {
                "calls": self.calls,
                "sent": self.sent,
                "requests": plan.requests,
                "connections": plan.connections,
                "closed": plan.closed,
                "model_matches": self.model_matches,
                "safe_error": self.safe_error,
                "observation_present": self.last_observation is not None,
                "observation": safe_observation,
            },
            sort_keys=True,
        )

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        self.calls += 1
        options = admission.configuration.deepseek
        self.model_matches = options is not None and options.model == admission.model_name

        def observed_current() -> bool:
            self.current_checks += 1
            return cancelled()

        try:
            return super().run_claim(claim, admission, context, resolve, observed_current)
        except Exception as error:
            frame = error.__traceback__
            while frame is not None and frame.tb_next is not None:
                frame = frame.tb_next
            self.safe_error = {
                "type": type(error).__name__,
                "file": Path(frame.tb_frame.f_code.co_filename).name if frame else "unavailable",
                "function": frame.tb_frame.f_code.co_name if frame else "unavailable",
                "line": frame.tb_lineno if frame else 0,
            }
            contexts: list[JsonValue] = []
            current = error.__context__
            seen = {id(error)}
            while current is not None and id(current) not in seen and len(contexts) < 6:
                seen.add(id(current))
                nested_frame = current.__traceback__
                while nested_frame is not None and nested_frame.tb_next is not None:
                    nested_frame = nested_frame.tb_next
                contexts.append(
                    {
                        "type": type(current).__name__,
                        "file": Path(nested_frame.tb_frame.f_code.co_filename).name
                        if nested_frame
                        else "unavailable",
                        "function": nested_frame.tb_frame.f_code.co_name
                        if nested_frame
                        else "unavailable",
                        "line": nested_frame.tb_lineno if nested_frame else 0,
                    }
                )
                current = current.__context__
            self.safe_error["contexts"] = contexts
            if isinstance(error, ProviderBoundaryError):
                codes = {
                    "provider_configuration_invalid",
                    "provider_price_unavailable",
                    "provider_budget_insufficient",
                    "provider_timeout",
                    "provider_response_unproven",
                    "provider_invalid_key",
                    "provider_rejected",
                    "provider_response_too_large",
                    "provider_usage_unproven",
                    "provider_cancelled",
                    "provider_offline_credential_rejected",
                    "provider_offline_pin_invalid",
                    "provider_offline_cleanup_unproven",
                }
                self.safe_error["code"] = (
                    error.code if error.code in codes else "other_boundary_code"
                )
                self.safe_error["outcome_unknown"] = error.outcome_unknown
            raise
        finally:
            no_canary(json.dumps(self.last_observation))


@dataclass
class SocketPlan:
    text: str
    status: int = 200
    usage: bool = True
    timeout: bool = False
    retain_http_tail: bool = False
    tail_reads: int = 0
    read_size: int = 65536
    reasoning: str = ""
    reasoning_tokens: int = 0
    reads: int = 0
    finish_reason: str = "stop"
    requests: int = 0
    connections: int = 0
    closed: int = 0
    authorized: bool = False
    wire: dict[str, Any] = field(default_factory=dict)

    def body(self) -> bytes:
        if self.status != 200:
            return b'{"error":{"type":"synthetic_error","message":"Synthetic failure"}}'
        common = {
            "id": "host-fixture",
            "object": "chat.completion.chunk",
            "created": 1,
            "model": "deepseek-flash",
        }
        chunks = [
            {
                **common,
                "choices": [{"index": 0, "delta": {"content": self.text}, "finish_reason": None}],
            },
            {**common, "choices": [{"index": 0, "delta": {}, "finish_reason": self.finish_reason}]},
        ]
        if self.reasoning:
            chunks.insert(
                0,
                {
                    **common,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"reasoning_content": self.reasoning},
                            "finish_reason": None,
                        }
                    ],
                },
            )
        if self.usage:
            chunks[-1]["usage"] = {
                "prompt_tokens": 5,
                "completion_tokens": 2,
                "total_tokens": 7,
                "prompt_cache_hit_tokens": 1,
                "prompt_cache_miss_tokens": 4,
                "completion_tokens_details": {"reasoning_tokens": self.reasoning_tokens},
            }
        return (
            "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks) + "data: [DONE]\n\n"
        ).encode()


class HostFactory(Protocol):
    def __call__(self, plan: SocketPlan) -> ObservedHostTransport: ...


@pytest.fixture
def host_factory(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> HostFactory:
    tools: object = getattr(request.config, "dsh_integration_tools", None)
    if not isinstance(tools, dict):
        pytest.fail("explicit OS deny-network/DB-blocked driver required; no fallback runtime")
    assert set(tools) == {"node", "runner", "bundle", "bundle_sha256", "python"}
    assert all(isinstance(tools[key], Path) for key in ("node", "runner", "bundle", "python"))
    assert isinstance(tools["bundle_sha256"], str)

    def make(plan: SocketPlan) -> ObservedHostTransport:
        class Response:
            status = plan.status

            def __init__(self) -> None:
                self.remaining = plan.body()

            def getheader(self, name: str, default: str = "") -> str:
                assert name == "Content-Type"
                return "text/event-stream" if plan.status == 200 else "application/json"

            def read1(self, size: int) -> bytes:
                plan.reads += 1
                if plan.timeout:
                    raise TimeoutError("synthetic socket timeout")
                if not self.remaining and plan.retain_http_tail:
                    plan.tail_reads += 1
                    raise TimeoutError("synthetic retained HTTP tail")
                size = min(size, plan.read_size)
                value, self.remaining = self.remaining[:size], self.remaining[size:]
                return value

        class Connection:
            def __init__(self, host: str, port: int, address: str, _deadline: object) -> None:
                assert (host, port, address) == ("api.deepseek.com", 443, "1.1.1.1")

            def connect(self) -> None:
                plan.connections += 1

            def request(
                self, method: str, path: str, *, body: bytes, headers: dict[str, str]
            ) -> None:
                assert plan.connections == 1 and (method, path) == ("POST", "/chat/completions")
                plan.requests += 1
                plan.authorized = headers.get("Authorization") == "Bearer " + FIXTURE_KEY
                no_canary(body)
                plan.wire = json.loads(body)

            def getresponse(self) -> Response:
                return Response()

            def close(self) -> None:
                plan.closed += 1

        monkeypatch.setattr(
            dsh_transport, "resolve_destination", lambda *_: ("api.deepseek.com", 443, "1.1.1.1")
        )
        monkeypatch.setattr(dsh_transport, "PinnedHTTPSConnection", Connection)
        return ObservedHostTransport(
            DshArtifactConfiguration(
                node=tools["node"],
                runner=tools["runner"].with_name("host-runner.mjs"),
                bundle=tools["bundle"],
                bundle_sha256=tools["bundle_sha256"],
                python=tools["python"],
                index_root=tmp_path / str(uuid4()),
            )
        )

    return make


def case_transport(transport: ObservedHostTransport) -> CountingTransport:
    # The existing fixture helper annotates its argument with its offline observer class.
    # It only passes run_claim/evidence_kind through; no runtime object/authority is replaced.
    return cast(CountingTransport, transport)


def test_host_probe_runs_actual_dsh_ipc_https_once_and_keeps_key_in_host(
    host_factory: HostFactory,
) -> None:
    case, plan = IntegrationCase(), SocketPlan("Plain host transport proof")
    transport = host_factory(plan)
    accepted, command, _ = case.accept_probe(case_transport(transport))
    assert transport.calls == plan.requests == 0
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "passed" and result.evidence_kind == "real_provider", (
        transport.diagnostic(plan)
    )
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None and receipt.status == "passed"
    assert (receipt.input_tokens, receipt.output_tokens) == (5, 2)
    assert receipt.output_hash is not None and receipt.cost_minor_units is not None
    assert plan.authorized and plan.closed == 1
    assert plan.wire["stream"] is True and plan.wire["stream_options"] == {"include_usage": True}
    assert case.credentials.accept_test(case.registry_id, command, case.actor, uuid4()) == result
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert transport.calls == transport.sent == plan.requests == len(case.state.data["claims"]) == 1


@pytest.mark.parametrize("read_size,framing", [(65536, "lf"), (1, "lf"), (1, "crlf"), (1, "bom")])
def test_host_complete_sse_does_not_wait_for_http_eof(
    host_factory: HostFactory, monkeypatch: pytest.MonkeyPatch, read_size: int, framing: str
) -> None:
    case = IntegrationCase()
    plan = SocketPlan("Synthetic complete stream", retain_http_tail=True, read_size=read_size)
    body = plan.body()
    if framing == "crlf":
        body = body.replace(b"\n", b"\r\n")
    elif framing == "bom":
        body = b"\xef\xbb\xbf" + body
    monkeypatch.setattr(plan, "body", lambda: body)
    transport = host_factory(plan)
    accepted, _, _ = case.accept_probe(case_transport(transport))
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "passed", transport.diagnostic(plan)
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None and receipt.status == "passed"
    assert (receipt.input_tokens, receipt.output_tokens) == (5, 2)
    assert plan.tail_reads == 0 and plan.closed == 1 and plan.authorized
    assert transport.calls == transport.sent == plan.requests == 1


@pytest.mark.parametrize("failure", ["missing-usage", "length"])
def test_host_done_still_requires_dsh_usage_finish_and_analyst_schema(
    host_factory: HostFactory, failure: str
) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    original = case.modeling.get(conversation.business_id)
    plan = SocketPlan(
        '{"kind":"questions","questions":["Q?"]}',
        retain_http_tail=True,
        usage=failure != "missing-usage",
        finish_reason="length" if failure == "length" else "stop",
    )
    transport = host_factory(plan)
    worker = case.analyst_worker(conversation, turn, case_transport(transport))
    with pytest.raises(ProviderResultRejected, match="^provider_call_unknown$"):
        worker.run(conversation.id, turn.id)
    assert case.modeling.get(conversation.business_id) == original
    stored = case.analyst.service.repository.turn(conversation.id, turn.id)
    assert stored is not None and stored.status == "generating" and stored.proposal_id is None
    assert not case.state.data["proposals"]
    assert plan.tail_reads == 0 and plan.closed == 1 and plan.authorized
    assert transport.calls == transport.sent == plan.requests == 1
    observation = transport.last_observation
    assert observation is not None
    assert observation["transport_state"] == "complete"
    assert (observation["content_state"], observation["usage_state"]) == {
        "missing-usage": ("analyst_valid", "unavailable"),
        "length": ("invalid", "reported"),
    }[failure]


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ("invalid json", "analyst_output_invalid_json"),
        ('{"kind":"questions","questions":[]}', "analyst_output_schema"),
    ],
)
def test_host_completed_invalid_content_fails_turn_with_structure_only_feedback(
    host_factory: HostFactory, content: str, code: str
) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    original = case.modeling.get(conversation.business_id)
    plan = SocketPlan(content, retain_http_tail=True, usage=True, finish_reason="stop")
    transport = host_factory(plan)
    worker = case.analyst_worker(conversation, turn, case_transport(transport))
    failed = worker.run(conversation.id, turn.id)
    assert isinstance(failed, ProviderAnalystTurn)
    assert failed.status == "failed" and failed.proposal_id is None
    assert failed.failure is not None and failed.failure.code == code
    assert case.modeling.get(conversation.business_id) == original
    assert not case.state.data["proposals"]
    assert failed.job is not None
    receipt = case.ledger.completion(failed.job.id)
    assert receipt is not None and receipt.status == "passed"
    assistant = case.analyst.service.repository.messages(conversation.id)[-1]
    assert assistant.role == "assistant" and assistant.turn_id == turn.id
    assert content not in assistant.text
    assert transport.calls == transport.sent == plan.requests == 1


@pytest.mark.parametrize("suffix", [b"", b"data: [DONE]\r\r", b"data: [DONE]\ndata:\n\n"])
def test_host_eof_cannot_replace_dsh_terminal_event(
    host_factory: HostFactory, monkeypatch: pytest.MonkeyPatch, suffix: bytes
) -> None:
    case = IntegrationCase()
    plan = SocketPlan("Synthetic complete content without terminal event")
    body = plan.body().removesuffix(b"data: [DONE]\n\n") + suffix
    monkeypatch.setattr(plan, "body", lambda: body)
    transport = host_factory(plan)
    accepted, command, _ = case.accept_probe(case_transport(transport))
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "unknown" and result.provider_completion_id is None
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None and receipt.status == "unknown" and receipt.output_hash is None
    assert case.credentials.accept_test(case.registry_id, command, case.actor, uuid4()) == result
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert plan.closed == 1 and transport.calls == transport.sent == plan.requests == 1


@pytest.mark.parametrize("failure", ["401", "500", "429", "timeout", "missing-usage"])
def test_host_failures_cannot_pass_or_resend(host_factory: HostFactory, failure: str) -> None:
    case = IntegrationCase()
    plan = SocketPlan(
        "Synthetic output",
        status=int(failure) if failure.isdigit() else 200,
        timeout=failure == "timeout",
        usage=failure != "missing-usage",
    )
    transport = host_factory(plan)
    accepted, command, _ = case.accept_probe(case_transport(transport))
    result = case.credentials.run_once(accepted.id, uuid4())
    assert result.status == "unknown" and result.attempt_count == 1, transport.diagnostic(plan)
    assert result.provider_completion_id is None and result.evidence_kind is None
    receipt = case.ledger.completion(accepted.id)
    assert receipt is not None and receipt.status == "unknown"
    assert (
        receipt.diagnostic_code
        == {
            "401": "invalid_key",
            "500": "provider_rejected",
            "429": "provider_rejected",
            "timeout": "timeout",
            "missing-usage": "unknown",
        }[failure]
    )
    assert (receipt.output_hash, receipt.evidence_kind, receipt.cost_minor_units) == (
        None,
        None,
        None,
    )
    assert case.credentials.accept_test(case.registry_id, command, case.actor, uuid4()) == result
    assert case.credentials.run_once(accepted.id, uuid4()) == result
    assert plan.authorized and plan.closed == 1
    assert transport.calls == transport.sent == plan.requests == len(case.state.data["claims"]) == 1


@pytest.mark.parametrize("retain_http_tail", [False, True])
def test_host_analyst_still_requires_schema_proposal_and_human_confirmation(
    host_factory: HostFactory,
    retain_http_tail: bool,
) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    original = case.modeling.get(conversation.business_id)
    purpose = "Retain fictional filing decisions after confirmation"
    output = {
        "kind": "interview",
        "interview": {
            "statement": "Clarify fictional filing",
            "operations": [
                {
                    "kind": "set_metadata",
                    "value": {
                        **original.blueprint.metadata.model_dump(mode="json"),
                        "purpose": purpose,
                    },
                }
            ],
        },
    }
    plan = SocketPlan(json.dumps(output), retain_http_tail=retain_http_tail)
    transport = host_factory(plan)
    worker = case.analyst_worker(conversation, turn, case_transport(transport))
    try:
        completed = worker.run(conversation.id, turn.id)
    except Exception:
        pytest.fail(transport.diagnostic(plan), pytrace=False)
    assert completed.status == "proposal" and completed.evidence_kind == "real_provider"
    assert case.modeling.get(conversation.business_id) == original
    with case.access.authenticated(FIXTURE_TOKEN):
        proposal = case.analyst.get_proposal(conversation.id, turn.id)
        assert proposal.status == "pending"
        command = AnalystConfirmationRequest(
            proposal_id=proposal.id,
            expected_conversation_revision=1,
            expected_business_revision=1,
            idempotency_key="host-fixture-confirmation",
        )
        confirmed = case.analyst.confirm(conversation.id, turn.id, command)
        assert case.analyst.confirm(conversation.id, turn.id, command) == confirmed
    draft = case.modeling.get(conversation.business_id)
    assert draft.revision == 2 and draft.blueprint.metadata.purpose == purpose
    assert plan.authorized and plan.closed == 1
    assert transport.calls == transport.sent == plan.requests == 1
    assert plan.tail_reads == 0


@pytest.mark.parametrize("read_size", [1, 32768])
def test_analyst_max_native_dsh_stream_reasoning_and_metering(
    host_factory: HostFactory, read_size: int, record_property: Callable[[str, object], None]
) -> None:
    analyst_max_native_stream(host_factory, read_size, 65536, record_property)


@pytest.mark.integration
def test_stored_32768_analyst_admission_still_streams_through_pinned_dsh(
    host_factory: HostFactory, record_property: Callable[[str, object], None]
) -> None:
    # CR-DEMO-19: admissions stored before the raise keep dispatching unchanged.
    analyst_max_native_stream(host_factory, 1, 32768, record_property)


def analyst_max_native_stream(
    host_factory: HostFactory,
    read_size: int,
    max_tokens: int,
    record_property: Callable[[str, object], None],
) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    admission = case.admission(service.context(conversation, turn.id))
    raw = admission.configuration.model_dump(mode="json")
    raw.update(
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
        max_cost_minor_units=1,
    )
    assert isinstance(raw["deepseek"], dict)
    raw["deepseek"]["max_tokens"] = max_tokens
    # A cost above the retained reservation field remains honest metering,
    # not a business Analyst rejection.
    raw["deepseek"]["output_minor_units_per_million"] = 1_000_000
    admission = admission.model_copy(
        update={
            "configuration": ProviderOperatorConfiguration.model_validate(raw),
        }
    )
    case.state.data["admissions"][admission.id] = admission
    output = {"kind": "questions", "questions": ["Which fictional devices require inspection?"]}
    reason = "fixture-private-reasoning-must-not-be-retained"
    plan = SocketPlan(
        json.dumps(output),
        reasoning=reason,
        reasoning_tokens=1,
        read_size=read_size,
        retain_http_tail=True,
    )
    transport = host_factory(plan)
    execution = case.execution(admission, case_transport(transport))
    worker = ProviderAnalystWorker(
        service, case.access, execution, admissions={turn.id: admission.id}
    )
    try:
        completed = worker.run(conversation.id, turn.id)
    except Exception:
        pytest.fail(transport.diagnostic(plan), pytrace=False)
    assert completed.status == "questions", transport.diagnostic(plan)
    assert completed.questions == tuple(output["questions"])
    assert plan.wire["thinking"] == {"type": "enabled"}
    assert plan.wire["reasoning_effort"] == "max" and plan.wire["max_tokens"] == max_tokens
    assert plan.requests == plan.closed == transport.sent == 1 and plan.tail_reads == 0
    assert plan.reads > 1 if read_size == 1 else plan.reads == 1
    observation = transport.last_observation
    assert observation is not None and isinstance(observation["usage"], dict)
    assert observation["usage"]["reasoning_tokens"] == 1
    assert observation["usage"]["output_tokens"] == 2
    assert reason not in json.dumps(observation)
    assert reason not in completed.model_dump_json()
    completion = next(iter(case.state.data["completions"].values()))
    assert completion.status == "passed" and completion.cost_minor_units == 3
    assert (completion.input_tokens, completion.output_tokens) == (5, 2)
    assert transport.current_checks <= 20
    if read_size == 1:
        assert plan.reads > 20 * transport.current_checks
    record_property(
        "stream_metrics",
        json.dumps(
            {
                "chunk_size": read_size,
                "reads": plan.reads,
                "current_checks": transport.current_checks,
                "sends": plan.requests,
                "result": completed.status,
                "reasoning_tokens": 1,
                "output_tokens": completion.output_tokens,
                "cost_minor_units": completion.cost_minor_units,
                "thinking": plan.wire["thinking"],
                "reasoning_effort": plan.wire["reasoning_effort"],
                "max_tokens": plan.wire["max_tokens"],
            }
        ),
    )


def test_max_context_escape_envelope_crosses_real_ipc_once(
    host_factory: HostFactory, record_property: Callable[[str, object], None]
) -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    context = ProviderAnalystService(case.analyst.service, case.ledger).context(
        conversation, turn.id
    )
    raw_context = context.model_dump(mode="json")
    raw_context["conversation_history"] = [
        {**raw_context["message"], "id": str(uuid4()), "text": "\\" * 4000} for _ in range(16)
    ] + [raw_context["message"]]
    while len(dsh_offline._encoded(raw_context)) > 130000:
        raw_context["conversation_history"][-2]["text"] = raw_context["conversation_history"][-2][
            "text"
        ][:-100]
    context = ProviderAnalystContext.model_validate(raw_context)
    assert 125000 < len(dsh_offline._encoded(context.model_dump(mode="json"))) < 131072
    admission = case.admission(context)
    raw = admission.configuration.model_dump(mode="json")
    raw.update(
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    raw["deepseek"]["max_tokens"] = 65536
    admission = admission.model_copy(
        update={
            "configuration": ProviderOperatorConfiguration.model_validate(raw),
        }
    )
    identity = uuid4()
    context_json = context.model_dump(mode="json")
    claim = ProviderClaim(
        id=identity,
        source_id=identity,
        admission_id=admission.id,
        owner_id=admission.owner_id,
        source="analyst_job",
        business_id=conversation.business_id,
        context_hash=snapshot_hash(context_json),
        evidence_hash="0" * 64,
        reserved_minor_units=1,
        egress_revisions=((uuid4(), 1),),
        created_at=admission.created_at,
        trace_id=uuid4(),
    )
    plan = SocketPlan('{"kind":"questions","questions":["Which devices?"]}')
    transport = host_factory(plan)
    result = transport.run_claim(
        claim, admission, context_json, lambda: SecretStr(FIXTURE_KEY), lambda: False
    )
    assert result.output == {"kind": "questions", "questions": ["Which devices?"]}
    assert plan.requests == transport.sent == plan.closed == 1
    wire_body = json.dumps(plan.wire, ensure_ascii=False, separators=(",", ":"))
    assert 262144 < len(wire_body.encode()) < 524288
    envelope = dsh_offline._encoded(
        {
            "type": "callback",
            "id": 3,
            "operation": "http_open",
            "payload": {
                "url": admission.configuration.endpoint,
                "method": "POST",
                "body": wire_body,
            },
        }
    )
    assert 524288 < len(envelope) < 1048576
    sent_context = json.loads(plan.wire["messages"][1]["content"])
    assert len(sent_context["conversation_history"]) == 16
    assert all(
        item["id"] != str(context.message.id) for item in sent_context["conversation_history"]
    )
    assert len(context.conversation_history) == 17
    record_property(
        "envelope_metrics",
        json.dumps(
            {
                "context_bytes": len(dsh_offline._encoded(context_json)) - 1,
                "wire_bytes": len(wire_body.encode()),
                "ipc_bytes": len(envelope),
                "sends": plan.requests,
                "history_before": 17,
                "history_sent": 16,
            }
        ),
    )
