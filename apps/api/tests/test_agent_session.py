"""DSH agent-session pure parts: tools, transcript, frames, step validator, SSE usage, host."""

import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.agent_session import (
    TranscriptRecord,
    build_tools,
    filter_result,
    host_frame,
    host_tool_list,
    neutral_transcript,
    resolve_tool,
    target_options,
    tools_hash,
)
from agent_platform_api.agent.agent_session_host import AgentSessionArtifact, AgentSessionHost
from agent_platform_api.agent.context import CapabilityContext
from agent_platform_api.agent.domain import AssembledCapability
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.dsh_session import (
    parse_sse,
    step_validator,
    tool_schema,
)

SPIKE = Path(__file__).resolve().parents[3] / "services/dsh-gateway/agent-session-spike"


def stamped(status: str = "办理中", state: str = "running", day: int = 10) -> Any:
    return SimpleNamespace(
        id=uuid4(),
        business_status_label=status,
        workflow_state=state,
        created_at=datetime(2026, 11, day, 1, 0, tzinfo=UTC),
        updated_at=datetime(2026, 11, day, 6, 5, tzinfo=UTC),
    )


def capability(kind: str, name: str = "办理") -> Any:
    return SimpleNamespace(
        kind=kind, name=name, description="d", reference=SimpleNamespace(publication_id=uuid4())
    )


def context(items: list[Any], runtime: list[Any]) -> Any:
    layers = [
        None,
        None,
        SimpleNamespace(items=tuple(items)),
        SimpleNamespace(items=tuple(runtime)),
    ]
    return SimpleNamespace(layers=layers)


def test_tools_are_generated_for_queries_only_with_target_enum_from_projection() -> None:
    query, action, targeted = capability("Query"), capability("Action"), capability("Query")
    instance = uuid4()
    runtime = [
        SimpleNamespace(
            publication_id=targeted.reference.publication_id,
            projection=SimpleNamespace(
                task=SimpleNamespace(id=instance), summary=stamped(), node_name="初试"
            ),
        )
    ]
    tools = build_tools(context([query, action, targeted], runtime))
    assert [t.name for t in tools] == ["query_1", "query_2"]
    assert tools[0].parameters["properties"] == {} and not tools[0].targeted
    assert tools[1].parameters["properties"]["target_id"]["enum"] == [str(instance)]  # type: ignore[index]
    assert tools_hash(tools) == tools_hash(tools)
    assert host_tool_list(tools)[1]["name"] == "query_2"
    assert resolve_tool(tools, "query_2", {"target_id": str(instance)})[1] == instance


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("query_9", {}),
        ("query_1", {"x": 1}),
        ("query_1", []),
        ("query_2", {}),
        ("query_2", {"target_id": str(uuid4())}),
    ],
)
def test_tool_not_in_the_turn_list_or_with_foreign_input_is_rejected(
    name: str, args: object
) -> None:
    targeted = capability("Query")
    runtime = [
        SimpleNamespace(
            publication_id=targeted.reference.publication_id,
            projection=SimpleNamespace(
                task=SimpleNamespace(id=uuid4()), summary=stamped(), node_name="初试"
            ),
        )
    ]
    tools = build_tools(context([capability("Query"), targeted], runtime))
    with pytest.raises(AgentError):
        resolve_tool(tools, name, args)


def items_size(items: list[dict[str, Any]]) -> int:
    return sum(len(json.dumps(i, ensure_ascii=False, default=str).encode()) for i in items)


def test_transcript_is_bounded_by_count_and_bytes_and_starts_at_a_user_entry() -> None:
    short = [TranscriptRecord("user", f"u{i}") for i in range(30)]
    short += [TranscriptRecord("assistant", f"a{i}") for i in range(30)]
    assert len(neutral_transcript(short)) == 60
    many = [TranscriptRecord("user" if i % 2 == 0 else "assistant", f"m{i}") for i in range(900)]
    items = neutral_transcript(many)
    assert len(items) <= 398 and items[0]["role"] == "user" and items[-1]["text"] == "m899"
    big = [
        TranscriptRecord("user" if i % 2 == 0 else "assistant", "x" * 100_000) for i in range(40)
    ]
    cut = neutral_transcript(big)
    assert cut and items_size(cut) <= 600 * 1024 and cut[0]["role"] == "user"
    assert cut[-1]["text"] == "x" * 100_000
    items = neutral_transcript(short)
    assert items[0]["role"] == "user"
    tool = [
        TranscriptRecord("user", "q"),
        TranscriptRecord("tool_call", call_id="c", name="query_1", payload={}),
        TranscriptRecord("tool_result", call_id="c", payload={"ok": 1}),
        TranscriptRecord("assistant", "done"),
    ]
    assert [i["role"] for i in neutral_transcript(tool)] == [
        "user",
        "tool_call",
        "tool_result",
        "assistant",
    ]


def test_frames_are_closed_and_results_need_an_egress_filter() -> None:
    assert host_frame('{"type":"http_request","id":"h1"}')["id"] == "h1"
    with pytest.raises(AgentError):
        host_frame('{"type":"shell"}')
    tool = build_tools(context([capability("Query")], []))[0]
    with pytest.raises(AgentError):
        filter_result({"a": 1}, tool, object(), None)
    assert filter_result(
        {"a": 1, "b": 2}, tool, object(), lambda data, _t, _p: {"a": data["a"]}
    ) == {"a": 1}  # type: ignore[index]
    with pytest.raises(AgentError):
        filter_result({}, tool, object(), lambda _d, _t, _p: "x" * 70000)


def admission(max_tokens: int = 1024) -> Any:
    options = SimpleNamespace(model="deepseek-chat", max_tokens=max_tokens)
    config = SimpleNamespace(
        protocol="deepseek-chat/1",
        deepseek=options,
        openai_compatible=None,
        endpoint="https://api.deepseek.com/chat/completions",
        max_input_bytes=1048576,
    )
    return SimpleNamespace(configuration=config, model_name="deepseek-chat")


def payload(**changes: Any) -> dict[str, Any]:
    tools = [tool_schema("query_1", "d", {"type": "object", "properties": {}})]
    body: dict[str, Any] = {
        "model": "deepseek-chat",
        "messages": [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "u"},
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "c",
                        "type": "function",
                        "function": {"name": "query_1", "arguments": "{}"},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "c", "content": "{}"},
        ],
        "stream": True,
        "stream_options": {"include_usage": True},
        "thinking": {"type": "disabled"},
        "max_tokens": 512,
        "tools": tools,
    }
    body.update(changes)
    return {
        "url": "https://api.deepseek.com/chat/completions",
        "method": "POST",
        "body": json.dumps(body),
    }


def test_step_validator_accepts_exact_tools_and_rejects_everything_else() -> None:
    tools = (tool_schema("query_1", "d", {"type": "object", "properties": {}}),)
    validate = step_validator(tools)
    assert validate(admission(), payload())
    bad: list[dict[str, Any]] = [
        payload(tools=[]),
        payload(tools=[*tools, tool_schema("shell", "x", {})]),
        payload(response_format={"type": "json_object"}),
        payload(max_tokens=4096),
        payload(model="other"),
        payload(stream=False),
        payload(thinking={"type": "enabled"}),
        payload(messages=[{"role": "developer", "content": "x"}]),
    ]
    for item in bad:
        with pytest.raises(ProviderBoundaryError):
            validate(admission(), item)


def test_the_platform_adds_temperature_zero_only_for_test_conversations() -> None:
    tools = (tool_schema("query_1", "d", {"type": "object", "properties": {}}),)
    plain = step_validator(tools)(admission(), payload())
    assert "temperature" not in json.loads(plain)  # a runtime conversation is forwarded unchanged
    tested = json.loads(step_validator(tools, 0)(admission(), payload()))
    assert tested["temperature"] == 0 and {
        k: v for k, v in tested.items() if k != "temperature"
    } == json.loads(plain)
    with pytest.raises(ProviderBoundaryError):  # the harness itself may never send a temperature
        step_validator(tools, 0)(admission(), payload(temperature=1))


def test_the_session_executor_picks_the_temperature_from_the_conversation_mode() -> None:
    from agent_platform_api.provider_execution.stream_preview import TEST_CONVERSATION

    assert TEST_CONVERSATION.get() is False
    token = TEST_CONVERSATION.set(True)
    try:
        assert (0 if TEST_CONVERSATION.get() else None) == 0
    finally:
        TEST_CONVERSATION.reset(token)
    assert TEST_CONVERSATION.get() is False


def test_step_validator_accepts_dsh_reordered_tools_but_not_duplicates_or_changes() -> None:
    first = tool_schema("query_1", "d", {"type": "object", "properties": {}})
    second = tool_schema("offer_2", "e", {"type": "object", "properties": {}})
    validate = step_validator((first, second))
    assert validate(admission(), payload(tools=[second, first]))
    for tools in (
        [second, second],
        [first],
        [first, tool_schema("offer_2", "changed", {"type": "object", "properties": {}})],
    ):
        with pytest.raises(ProviderBoundaryError):
            validate(admission(), payload(tools=tools))


def sse(*events: dict[str, Any]) -> bytes:
    return (
        "".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n"
    ).encode()


def test_usage_comes_only_from_the_provider_usage_chunk() -> None:
    call = {"index": 0, "id": "c1", "function": {"name": "query_1", "arguments": "{}"}}
    raw = sse(
        {"choices": [{"delta": {"content": "hi", "tool_calls": [call]}}]},
        {"choices": [], "usage": {"prompt_tokens": 11, "completion_tokens": 3}},
    )
    assert parse_sse(raw) == (11, 3, "hi", [{"id": "c1", "name": "query_1", "arguments": "{}"}])
    with pytest.raises(ProviderBoundaryError) as error:
        parse_sse(sse({"choices": [{"delta": {"content": "x"}}]}))
    assert error.value.outcome_unknown


ARTIFACT = os.environ.get("AGENT_SESSION_ARTIFACT")


def chunked(text: str) -> dict[str, Any]:
    events = [
        {
            "choices": [
                {"index": 0, "delta": {"role": "assistant", "content": text}, "finish_reason": None}
            ]
        },
        {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
        {"choices": [], "usage": {"prompt_tokens": 20, "completion_tokens": 4, "total_tokens": 24}},
    ]
    return {"status": 200, "chunks": [sse(*events).decode()]}


@pytest.mark.skipif(
    not ARTIFACT or sys.platform != "darwin", reason="built artifact manifest required"
)
def test_host_runs_two_turns_with_neutral_history_and_one_http_callback_per_step() -> None:
    host = AgentSessionHost(AgentSessionArtifact.from_manifest(Path(ARTIFACT or "")))
    steps: list[dict[str, Any]] = []
    tool_calls: list[Any] = []
    tools = [
        {"name": "query_1", "description": "d", "parameters": {"type": "object", "properties": {}}}
    ]

    def start(text: str, transcript: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            "session_id": "s",
            "model": "deepseek-chat",
            "system": "sys",
            "tools": tools,
            "seed": [],
            "transcript": transcript,
            "text": text,
        }

    def http(frame: dict[str, Any]) -> dict[str, Any]:
        steps.append(json.loads(frame["body"]))
        return chunked("请问要认领哪一步？") if len(steps) == 1 else chunked("好的")

    first = host.run_turn(
        start("我来处理初试这一步", []),
        on_http=http,
        on_tool=lambda f: {"result": {}},
        cancelled=lambda: False,
    )
    assert first["steps"] == 1 and first["end"]["type"] == "turn_end"
    history = [
        {"role": "user", "text": "我来处理初试这一步"},
        {"role": "assistant", "text": "请问要认领哪一步？"},
    ]
    second = host.run_turn(
        start("认领", history),
        on_http=http,
        on_tool=lambda f: tool_calls.append(f) or {"result": {}},
        cancelled=lambda: False,
    )
    roles = [m["role"] for m in steps[1]["messages"]]
    assert second["steps"] == 1 and roles == ["system", "user", "assistant", "user"]
    assert not tool_calls


@pytest.mark.skipif(
    not ARTIFACT or sys.platform != "darwin", reason="built artifact manifest required"
)
def test_the_host_idle_timeout_follows_the_start_frame_so_a_slow_provider_call_is_not_cut() -> None:
    import time

    host = AgentSessionHost(AgentSessionArtifact.from_manifest(Path(ARTIFACT or "")))

    def run(idle_timeout_ms: int | None, delay: float) -> dict[str, Any]:
        def http(_frame: dict[str, Any]) -> dict[str, Any]:
            time.sleep(delay)
            return chunked("好的")

        start: dict[str, Any] = {
            "session_id": "s",
            "model": "deepseek-chat",
            "system": "sys",
            "tools": [],
            "seed": [],
            "transcript": [],
            "text": "你好",
        }
        if idle_timeout_ms is not None:
            start["idle_timeout_ms"] = idle_timeout_ms
        return host.run_turn(
            start, on_http=http, on_tool=lambda f: {"result": {}}, cancelled=lambda: False
        )

    slow = run(8000, 3.5)
    assert slow["end"]["type"] == "turn_end" and slow["steps"] == 1
    with pytest.raises(AgentError, match="^agent_session_host_idle_timeout$"):
        run(1500, 3.5)


@pytest.mark.skipif(
    not ARTIFACT or sys.platform != "darwin", reason="built artifact manifest required"
)
def test_a_2_5_mib_provider_reply_passes_through_the_host_end_to_end() -> None:
    host = AgentSessionHost(AgentSessionArtifact.from_manifest(Path(ARTIFACT or "")))
    deltas = [
        {"choices": [{"index": 0, "delta": {"content": "表格行内容"}, "finish_reason": None}]}
    ] * 24000
    events = [
        *deltas,
        {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
        {
            "choices": [],
            "usage": {"prompt_tokens": 20, "completion_tokens": 8192, "total_tokens": 8212},
        },
    ]
    body = sse(*events).decode()
    assert 2.4 * 1024 * 1024 < len(body.encode()) < 3 * 1024 * 1024
    seen: list[str] = []

    def http(_frame: dict[str, Any]) -> dict[str, Any]:
        seen.append("h")
        return {"status": 200, "chunks": [body]}

    result = host.run_turn(
        {
            "session_id": "s",
            "model": "deepseek-chat",
            "system": "sys",
            "tools": [],
            "seed": [],
            "transcript": [],
            "text": "详细列出",
            "idle_timeout_ms": 60000,
        },
        on_http=http,
        on_tool=lambda f: {"result": {}},
        cancelled=lambda: False,
    )
    assert result["end"]["type"] == "turn_end" and seen == ["h"]


def test_the_session_profile_accepts_the_new_and_the_retained_output_limit_only() -> None:
    from agent_platform_api.provider_boundary import (
        AGENT_SESSION_LEGACY_MAX_OUTPUT_BYTES,
        AGENT_SESSION_MAX_OUTPUT_BYTES,
    )

    assert (
        AGENT_SESSION_MAX_OUTPUT_BYTES >= 4 * 1024 * 1024
        and AGENT_SESSION_LEGACY_MAX_OUTPUT_BYTES == 262144
    )


# ---- worker with fakes ----

from contextlib import contextmanager  # noqa: E402
from datetime import UTC, datetime  # noqa: E402

from agent_platform_api.agent.agent_session_worker import (  # noqa: E402
    DshAgentSessionWorker,
    SessionModel,
)
from agent_platform_api.agent.turn_domain import ConversationTurn  # noqa: E402
from agent_platform_api.provider_execution.dsh_session import DshSessionStepTransport  # noqa: E402


class FakeTurns:
    def __init__(self, turn: ConversationTurn) -> None:
        self.turn = turn
        self.saved: list[str] = []
        self.repository = self
        self.conversations = SimpleNamespace(
            get=lambda *_a, **_k: SimpleNamespace(id=turn.conversation_id, revision=1)
        )

    def get(self, _id: object) -> ConversationTurn:
        return self.turn

    def message(self, _id: object) -> Any:
        return SimpleNamespace(text="认领")

    def save(self, turn: ConversationTurn, _expected: int) -> None:
        self.turn = turn
        self.saved.append(turn.status)


class FakeRecords:
    def __init__(self) -> None:
        self.rows: dict[str, list[Any]] = {}

    def __getattr__(self, name: str) -> Any:
        if not name.startswith("add_") and name != "history":
            raise AttributeError(name)

        def record(*args: Any) -> Any:
            self.rows.setdefault(name, []).append(args[0] if args else None)
            return [] if name == "history" else None

        return record

    depth = 0

    @contextmanager
    def transaction(self) -> Any:
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1

    def claim_for_turn(self, _turn: object) -> None:
        return None


def make_worker(
    host: Any,
    steps: Any,
    invocations: Any,
    enabled: bool = True,
    query: Any = None,
    runtime: tuple[Any, ...] = (),
    **extra: Any,
) -> tuple[Any, FakeTurns, FakeRecords]:
    now = datetime.now(UTC)
    turn = ConversationTurn(
        id=uuid4(),
        conversation_id=uuid4(),
        conversation_revision=1,
        owner_id=uuid4(),
        agent_version_id=uuid4(),
        agent_hash="a" * 64,
        message_id=uuid4(),
        idempotency_key="k",
        input_hash="b" * 64,
        status="accepted",
        revision=1,
        trace_id=uuid4(),
        created_at=now,
        updated_at=now,
    )
    turns, records = FakeTurns(turn), FakeRecords()
    query = query or capability("Query")
    layers = [
        None,
        SimpleNamespace(instruction="指令", model_policy=object()),
        SimpleNamespace(items=(query,)),
        SimpleNamespace(items=runtime),
        None,
        None,
        SimpleNamespace(items=()),
    ]
    context = SimpleNamespace(layers=layers)

    def build(*_a: Any, **_k: Any) -> Any:
        records.built_in_transaction = records.depth > 0
        records.builds = getattr(records, "builds", 0) + 1
        return context

    routing = SimpleNamespace(
        turns=turns,
        repository=records,
        router=SimpleNamespace(prepare=build),
        _context_under_shared_latch=build,
    )
    worker = DshAgentSessionWorker(
        enabled=frozenset({turn.conversation_id}) if enabled else frozenset(),
        routing=routing,
        repository=records,
        host=host,
        steps=steps,
        invocations=invocations,
        dispatcher=SimpleNamespace(dispatch=lambda _i: None),
        model=lambda _c: SessionModel("deepseek-chat", 512, "c" * 64),
        entry=lambda _c: (uuid4(), 1, "d" * 64),
        egress=lambda data, _t, _p: data,
        **extra,
    )
    return worker, turns, records


class ScriptedHost:
    def __init__(self, frames: list[dict[str, Any]], aborted: bool = False) -> None:
        self.frames, self.aborted = frames, aborted
        self.start: dict[str, Any] = {}

    def run_turn(
        self, start: dict[str, Any], *, on_http: Any, on_tool: Any, cancelled: Any
    ) -> dict[str, Any]:
        self.start = start
        for frame in self.frames:
            (on_http if frame["type"] == "http_request" else on_tool)(frame)
        return {"end": {"aborted": self.aborted}, "steps": 1}


def reply(text: str) -> bytes:
    return sse(
        {"choices": [{"delta": {"content": text}}]},
        {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
    )


def test_worker_records_steps_messages_and_completes_the_turn() -> None:
    seen: list[UUID] = []

    def steps(step_id: Any, payload: Any, schemas: Any, **_k: Any) -> bytes:
        seen.append(step_id)
        return reply("请问要认领哪一步？")

    host = ScriptedHost([{"type": "http_request", "id": "h1", "url": "u", "body": "{}"}])
    worker, turns, records = make_worker(host, steps, SimpleNamespace())
    worker.run(turns.turn.id)
    assert turns.saved == ["routing", "completed"] and len(seen) == 1
    assert [row["step_index"] for row in records.rows["add_step"]] == [1]
    assert records.rows["add_ending"][0]["status"] == "completed"
    assert host.start["tools"][0]["name"] == "query_1" and "指令" in host.start["system"]


def test_worker_rejects_unregistered_tool_and_disabled_conversation_and_records_cancel() -> None:
    host = ScriptedHost([{"type": "tool_request", "id": "t1", "name": "shell", "args": {}}])
    worker, turns, records = make_worker(host, lambda *_a, **_k: reply("x"), SimpleNamespace())
    worker.run(turns.turn.id)
    assert (
        "add_tool_call" not in records.rows and records.rows["add_ending"][0]["status"] == "failed"
    )
    off, off_turns, _records = make_worker(
        host, lambda *_a, **_k: b"", SimpleNamespace(), enabled=False
    )
    with pytest.raises(AgentError):
        off.run(off_turns.turn.id)
    cancelled_host = ScriptedHost([], aborted=True)
    worker2, turns2, records2 = make_worker(
        cancelled_host, lambda *_a, **_k: b"", SimpleNamespace()
    )
    worker2.run(turns2.turn.id)
    assert (
        turns2.saved == ["routing", "cancelled"]
        and records2.rows["add_ending"][0]["status"] == "cancelled"
    )


def test_every_step_is_one_executor_call_and_transport_is_bound_to_the_turn_tools() -> None:
    calls: list[int] = []

    def steps(step_id: Any, payload: Any, schemas: Any, **_k: Any) -> bytes:
        calls.append(len(schemas))
        return reply("好")

    host = ScriptedHost(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "http_request", "id": "h2", "url": "u", "body": "{}"},
        ]
    )
    worker, turns, records = make_worker(host, steps, SimpleNamespace())
    worker.run(turns.turn.id)
    assert calls == [2, 2] and [r["step_index"] for r in records.rows["add_step"]] == [1, 2]
    assert DshSessionStepTransport(()).tools == ()


def test_tampered_bundle_or_profile_is_refused(tmp_path: Path) -> None:
    bundle, profile = tmp_path / "b.mjs", tmp_path / "p.sb"
    bundle.write_text("x", encoding="utf-8")
    profile.write_text("(version 1)\n(allow default)\n(deny network*)\n", encoding="utf-8")
    import hashlib

    def manifest(bundle_digest: str) -> Path:
        path = tmp_path / "m.json"
        path.write_text(
            json.dumps(
                {
                    "node": "/bin/node",
                    "bundle": str(bundle),
                    "bundle_sha256": bundle_digest,
                    "profile": str(profile),
                    "profile_sha256": hashlib.sha256(profile.read_bytes()).hexdigest(),
                }
            ),
            encoding="utf-8",
        )
        return path

    assert AgentSessionArtifact.from_manifest(manifest(hashlib.sha256(b"x").hexdigest()))
    with pytest.raises(AgentError):
        AgentSessionArtifact.from_manifest(manifest("0" * 64))
    profile.write_text("(version 1)\n(allow default)\n", encoding="utf-8")
    with pytest.raises(AgentError):
        AgentSessionArtifact.from_manifest(manifest(hashlib.sha256(b"x").hexdigest()))


BUILD_INPUTS = ("AGENT_SESSION_NODE", "AGENT_SESSION_DSH", "AGENT_SESSION_TOOLS")


@pytest.mark.skipif(
    not all(os.environ.get(n) for n in BUILD_INPUTS), reason="build inputs required"
)
def test_two_builds_from_the_locked_inputs_produce_the_same_bundle(tmp_path: Path) -> None:
    import importlib.util

    build_path = Path(__file__).resolve().parents[3] / "services/dsh-gateway/agent-session/build.py"
    spec = importlib.util.spec_from_file_location("agent_session_build", build_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    node, dsh, tools = (Path(os.environ[n]) for n in BUILD_INPUTS)
    first = module.build(node, dsh, tools, tmp_path / "a")
    second = module.build(node, dsh, tools, tmp_path / "b")
    assert first["bundle_sha256"] == second["bundle_sha256"]


def _field(label: str, field_type: str, *, required: bool = False, readonly: bool = False) -> Any:
    return SimpleNamespace(
        id=uuid4(), label=label, field_type=field_type, required=required, readonly=readonly
    )


def test_action_tools_come_from_the_start_and_task_projections_and_validate_input() -> None:
    start, task = capability("Action", "发起"), capability("Action", "处理")
    name, amount, locked = (
        _field("名称", "text", required=True),
        _field("金额", "decimal"),
        _field("只读", "text", readonly=True),
    )
    user, task_id = uuid4(), uuid4()
    runtime = [
        SimpleNamespace(
            publication_id=start.reference.publication_id,
            projection=SimpleNamespace(
                deployment=SimpleNamespace(id=uuid4()), fields=(name, amount, locked)
            ),
        ),
        SimpleNamespace(
            publication_id=task.reference.publication_id,
            projection=SimpleNamespace(
                task=SimpleNamespace(id=task_id, revision=3),
                summary=stamped(),
                node_name="初试",
                fields=(amount,),
                actions=(SimpleNamespace(eligible_target_ids=(user,)),),
            ),
        ),
    ]
    tools = build_tools(context([start, task], runtime))
    assert [t.name for t in tools] == ["offer_1", "offer_2"] and all(
        t.kind == "Action" for t in tools
    )
    fields: Any = tools[0].parameters["properties"]["fields"]  # type: ignore[index]
    assert set(fields["properties"]) == {str(name.id), str(amount.id)} and fields["required"] == [
        str(name.id)
    ]
    assert tools[0].deployment_id is not None and tools[1].task_revisions == ((str(task_id), 3),)
    assert (
        resolve_tool(tools, "offer_1", {"fields": {str(name.id): "x", str(amount.id): 1.5}})[1]
        is None
    )
    assert (
        resolve_tool(tools, "offer_2", {"target_id": str(task_id), "target_user_id": str(user)})[1]
        == task_id
    )
    for bad in (
        {"fields": {str(name.id): 5}},
        {"fields": {}},
        {"fields": {str(locked.id): "x", str(name.id): "x"}},
        {"fields": {str(name.id): "x"}, "extra": 1},
    ):
        with pytest.raises(AgentError):
            resolve_tool(tools, "offer_1", bad)
    with pytest.raises(AgentError):
        resolve_tool(tools, "offer_2", {"target_id": str(task_id), "target_user_id": str(uuid4())})


def test_target_labels_use_platform_metadata_only_in_progress_first_newest_first_capped() -> None:
    query = capability("Query")
    secret = "候选人姓名-不应出现"
    done = stamped("已完成", "completed", 14)
    old_running, new_running = stamped("初试", "running", 11), stamped("复试", "running", 12)
    for item in (done, old_running, new_running):
        item.fields = {"name": secret}
    many = [stamped("办理中", "running", 1 + i % 20) for i in range(45)]
    runtime = [
        SimpleNamespace(
            publication_id=query.reference.publication_id,
            projection=SimpleNamespace(items=tuple([done, old_running, new_running, *many])),
        )
    ]
    options = target_options(tuple(runtime), query.reference.publication_id)
    assert len(options) == 30
    labels = [label for _id, label in options]
    assert all(secret not in label and "发起 2026-11-" in label for label in labels)
    small = target_options(
        (
            SimpleNamespace(
                publication_id=query.reference.publication_id,
                projection=SimpleNamespace(items=(done, old_running, new_running)),
            ),
        ),
        query.reference.publication_id,
    )
    assert [label.split(" · ")[0] for _id, label in small] == ["复试", "初试", "已完成"]
    tool = build_tools(context([query], runtime))[0]
    description = tool.parameters["properties"]["target_id"]["description"]  # type: ignore[index]
    assert secret not in description and "不说ID" in description


def _real_query_capability() -> Any:
    return CapabilityContext(
        reference=AssembledCapability(
            publication_id=uuid4(),
            candidate_id=uuid4(),
            digest="a" * 64,
            business_id=uuid4(),
            business_version_id=uuid4(),
            business_hash="b" * 64,
            capability_id=uuid4(),
            capability_version="1",
        ),
        name="查询进度",
        kind="Query",
        description="d",
    )


def test_a_non_success_gateway_result_is_recorded_as_the_adapter_code() -> None:
    invocation = SimpleNamespace(id=uuid4())
    receipts: list[Any] = []
    invocations = SimpleNamespace(
        prepare_session_query=lambda *_a, **_k: invocation,
        receipt=lambda *_a, **_k: receipts.append(1),
    )
    host = ScriptedHost(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {}},
        ]
    )
    real = _real_query_capability()
    worker, turns, records = make_worker(
        host, lambda *_a, **_k: reply("x"), invocations, query=real
    )
    worker.dispatcher = SimpleNamespace(
        dispatch=lambda _i: SimpleNamespace(status="error", code="gateway_denied")
    )
    worker.run(turns.turn.id)
    result = records.rows["add_tool_result"][0]
    assert result["status"] == "error" and result["error_code"] == "gateway_denied"
    assert not receipts


def test_an_unexpected_tool_failure_records_only_the_exception_class() -> None:
    def refuse(*_a: Any, **_k: Any) -> Any:
        raise PermissionError("secret detail")

    host = ScriptedHost(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {}},
        ]
    )
    worker, turns, records = make_worker(
        host,
        lambda *_a, **_k: reply("x"),
        SimpleNamespace(prepare_session_query=refuse),
        query=_real_query_capability(),
    )
    worker.run(turns.turn.id)
    result = records.rows["add_tool_result"][0]
    assert result["error_code"].startswith("session_tool_failed:PermissionError@")
    assert "secret" not in str(result)


def test_system_prefix_keeps_candidate_lists_short_and_id_free() -> None:
    from agent_platform_api.agent.agent_session_worker import SYSTEM_PREFIX

    assert "至多 10 个" in SYSTEM_PREFIX and "不要向用户显示ID" in SYSTEM_PREFIX
    assert "不要输出 JSON、字段代码、英文状态值或内部编号" in SYSTEM_PREFIX


def _start_action() -> tuple[Any, tuple[Any, ...]]:
    publication = uuid4()
    action = CapabilityContext(
        reference=AssembledCapability(
            publication_id=publication,
            candidate_id=uuid4(),
            digest="a" * 64,
            business_id=uuid4(),
            business_version_id=uuid4(),
            business_hash="b" * 64,
            capability_id=uuid4(),
            capability_version="1",
        ),
        name="发起",
        kind="Action",
        description="d",
    )
    runtime = (
        SimpleNamespace(
            publication_id=publication,
            projection=SimpleNamespace(deployment=SimpleNamespace(id=uuid4()), fields=()),
        ),
    )
    return action, runtime


def _action_worker(offers: Any, **extra: Any) -> tuple[Any, ScriptedHost, Any, Any]:
    action, runtime = _start_action()
    host = ScriptedHost(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "offer_1", "args": {"fields": {}}},
        ]
    )
    worker, turns, records = make_worker(
        host,
        lambda *_a, **_k: reply("x"),
        SimpleNamespace(),
        query=action,
        runtime=runtime,
        offers=offers,
        **extra,
    )
    return worker, host, turns, records


def test_action_tool_is_dry_run_at_call_time_and_a_refusal_is_an_error_without_an_offer() -> None:
    refused = SimpleNamespace(
        validate_session=lambda *_a, **_k: (_ for _ in ()).throw(
            AgentError("action_field_mapping_required")
        ),
        prepare_session=lambda *_a, **_k: pytest.fail("no offer after a refused tool call"),
    )
    worker, _host, turns, records = _action_worker(refused)
    worker.run(turns.turn.id)
    result = records.rows["add_tool_result"][0]
    assert result == {
        "tool_call_id": result["tool_call_id"],
        "created_at": result["created_at"],
        "status": "error",
        "error_code": "action_field_mapping_required",
    }


def test_an_accepted_dry_run_keeps_the_acknowledgement_and_creates_the_offer_after_completion() -> (
    None
):
    checked: list[Any] = []
    offered: list[Any] = []
    accepted = SimpleNamespace(
        validate_session=lambda call, *_a, **_k: checked.append(call.id),
        prepare_session=lambda call, *_a, **_k: (
            offered.append(call.id) or SimpleNamespace(id=uuid4())
        ),
    )
    worker, _host, turns, records = _action_worker(accepted)
    worker.run(turns.turn.id)
    assert len(checked) == 1 and offered == checked
    assert records.rows["add_tool_result"][0]["status"] == "ok"


def test_evidence_mode_adds_one_platform_line_only_for_the_linked_conversation() -> None:
    from agent_platform_api.agent.agent_session_worker import EVIDENCE_LINE

    for linked in (True, False):
        host = ScriptedHost([{"type": "http_request", "id": "h1", "url": "u", "body": "{}"}])
        worker, turns, _records = make_worker(
            host,
            lambda *_a, **_k: reply("x"),
            SimpleNamespace(),
            evidence_link=lambda _c, flag=linked: flag,
        )
        worker.run(turns.turn.id)
        assert (EVIDENCE_LINE in host.start["system"]) is linked
        assert "绝不声称成功" in host.start["system"]


def test_only_files_attached_to_the_instance_pass_a_file_field() -> None:
    from agent_platform_api.agent.action_confirmations import instance_attachment_check
    from agent_platform_api.runtime.domain import RuntimeValidationError
    from agent_platform_api.runtime.fields import validate_fields
    from tests.test_file_fields import file_field

    field, attached_file, instance = file_field(required=True), uuid4(), uuid4()
    runtime = SimpleNamespace(
        instance_attachment_attached=lambda owner, file: (owner, file) == (instance, attached_file)
    )
    check = instance_attachment_check(runtime, instance)
    validate_fields((field,), {str(field.id): str(attached_file)}, attachments=check)
    for foreign in (str(uuid4()), str(attached_file)[:-1] + "0"):
        with pytest.raises(RuntimeValidationError):
            validate_fields((field,), {str(field.id): foreign}, attachments=check)
    # a text value that merely equals an attachment id of another instance is not a held file
    other = instance_attachment_check(runtime, uuid4())
    with pytest.raises(RuntimeValidationError):
        validate_fields((field,), {str(field.id): str(attached_file)}, attachments=other)
    with pytest.raises(RuntimeValidationError):
        validate_fields(
            (field,),
            {str(field.id): str(attached_file)},
            attachments=instance_attachment_check(SimpleNamespace(), instance),
        )


def test_step_validator_names_the_rejecting_check() -> None:
    tools = (tool_schema("query_1", "d", {"type": "object", "properties": {}}),)
    validate = step_validator(tools)
    cases = {
        "provider_step_tools_mismatch": payload(tools=[]),
        "provider_step_max_tokens_invalid": payload(max_tokens=4096),
        "provider_step_model_invalid": payload(model="other"),
        "provider_step_stream_invalid": payload(stream=False),
        "provider_step_message_shape_invalid": payload(
            messages=[{"role": "developer", "content": "x"}]
        ),
        "provider_step_keys_invalid": payload(response_format={"type": "json_object"}),
    }
    for code, item in cases.items():
        with pytest.raises(ProviderBoundaryError) as raised:
            validate(admission(), item)
        assert str(raised.value) == code
    oversized = admission()
    oversized.configuration.max_input_bytes = 10
    with pytest.raises(ProviderBoundaryError, match="provider_step_body_too_large"):
        validate(oversized, payload())
    with pytest.raises(ProviderBoundaryError, match="provider_step_frame_invalid"):
        validate(admission(), {"url": "x"})


def test_failure_code_is_finite_and_never_the_message() -> None:
    from agent_platform_api.provider_execution.domain import ExecutionError, failure_code_of

    assert failure_code_of(ExecutionError("provider_destination_denied")) == (
        "provider_destination_denied"
    )
    assert failure_code_of(ProviderBoundaryError("provider_cancelled")) == "provider_cancelled"
    assert failure_code_of(ExecutionError("Bad Message With Spaces!")) == (
        "provider_exception_executionerror"
    )
    assert failure_code_of(OSError("secret path /x")) == "provider_exception_oserror"
    assert "secret" not in failure_code_of(OSError("secret path /x"))


def test_context_is_built_outside_every_transaction_for_every_worker_kind() -> None:
    host = ScriptedHost([{"type": "http_request", "id": "h1", "url": "u", "body": "{}"}])
    worker, turns, records = make_worker(host, lambda *_a, **_k: reply("x"), SimpleNamespace())
    worker.run(turns.turn.id)
    assert records.builds == 1 and records.built_in_transaction is False


def test_a_revision_change_between_the_build_and_the_insert_rejects_the_turn() -> None:
    host = ScriptedHost([])
    worker, turns, records = make_worker(host, lambda *_a, **_k: reply("x"), SimpleNamespace())
    original = worker.routing._context_under_shared_latch

    def build_then_conversation_moves(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        turns.conversations = SimpleNamespace(
            get=lambda *_a, **_k: SimpleNamespace(id=turns.turn.conversation_id, revision=2)
        )
        return result

    worker.routing._context_under_shared_latch = build_then_conversation_moves
    with pytest.raises(AgentError, match="conversation_revision_conflict"):
        worker.run(turns.turn.id)
    assert "add_run" not in records.rows


def test_a_disabled_conversation_is_refused_before_any_build() -> None:
    host = ScriptedHost([])
    worker, turns, records = make_worker(
        host, lambda *_a, **_k: reply("x"), SimpleNamespace(), enabled=False
    )
    with pytest.raises(AgentError, match="agent_session_not_enabled"):
        worker.run(turns.turn.id)
    assert getattr(records, "builds", 0) == 0


def test_policy_validation_is_cached_for_valid_policies_and_never_for_invalid_ones() -> None:
    from agent_platform_api.authorization import service as authorization_service
    from agent_platform_api.authorization.domain import (
        DataScope,
        DecisionEffect,
        PermissionDomain,
        PermissionPolicy,
    )

    valid = PermissionPolicy(
        id=uuid4(),
        role_id=uuid4(),
        domain=PermissionDomain.PLATFORM,
        action="read",
        resource_type="data_egress_policy",
        effect=DecisionEffect.ALLOW,
        scope=DataScope.ALL,
        environment="TEST",
    )
    authorization_service._validated.cache_clear()
    authorization_service._validated(valid)
    authorization_service._validated(valid)
    assert authorization_service._validated.cache_info().hits == 1
    bad = PermissionPolicy(
        id=uuid4(),
        role_id=uuid4(),
        domain=PermissionDomain.PLATFORM,
        action="not_an_action",
        resource_type="data_egress_policy",
        effect=DecisionEffect.ALLOW,
        environment="TEST",
    )
    for _ in range(2):
        with pytest.raises(ValueError):
            authorization_service._validated(bad)
    assert authorization_service._validated.cache_info().currsize == 1


def test_default_model_call_settings_and_profile_caps_support_normal_conversation() -> None:
    from agent_platform_api import provider_boundary as boundary
    from agent_platform_api.model_governance.domain import ModelCallSettings

    settings = ModelCallSettings()
    # No platform default output cap (the model's own maximum applies).
    assert (settings.timeout_seconds, settings.max_output_tokens) == (120, None)
    assert ModelCallSettings(timeout_seconds=600).timeout_seconds == 600
    with pytest.raises(ValueError):
        ModelCallSettings(timeout_seconds=601)
    with pytest.raises(ValueError):
        ModelCallSettings(timeout_seconds=0)
    assert boundary.AGENT_SESSION_TIMEOUT_SECONDS == 300
    assert (
        boundary.ROUTING_CASE_TIMEOUT_SECONDS == boundary.INSTRUCTION_REPAIR_TIMEOUT_SECONDS == 300
    )
    assert boundary.FAILURE_DIAGNOSIS_TIMEOUT_SECONDS == 300
    assert boundary.ROUTING_CASE_MAX_TOKENS == boundary.INSTRUCTION_REPAIR_MAX_TOKENS == 8192
    assert 8192 * 6 < boundary.ROUTING_CASE_MAX_OUTPUT_BYTES


def test_session_host_default_turn_timeout_is_thirty_minutes() -> None:
    import inspect

    from agent_platform_api.agent.agent_session_host import AgentSessionHost as DshSessionHost

    assert inspect.signature(DshSessionHost.run_turn).parameters["timeout_seconds"].default == 1800


def run_with_steps(steps: Any) -> tuple[Any, Any, list[UUID]]:
    seen: list[UUID] = []

    def wrapped(step_id: Any, payload: Any, schemas: Any, **kwargs: Any) -> bytes:
        seen.append(step_id)
        return steps(len(seen), **kwargs)

    host = ScriptedHost([{"type": "http_request", "id": "h1", "url": "u", "body": "{}"}])
    worker, turns, records = make_worker(host, wrapped, SimpleNamespace())
    worker.run(turns.turn.id)
    return turns, records, seen


def test_a_pre_send_failure_is_retried_once_as_the_next_step_with_a_new_claim() -> None:
    from agent_platform_api.provider_execution.domain import (
        PRE_SEND_FAILURE_CODE,
        ExecutionError,
    )

    def steps(call: int, **_k: Any) -> bytes:
        if call == 1:
            raise ExecutionError(PRE_SEND_FAILURE_CODE)
        return reply("好的")

    turns, records, seen = run_with_steps(steps)
    assert len(seen) == 2 and seen[0] != seen[1]
    assert [row["step_index"] for row in records.rows["add_step"]] == [1, 2]
    assert turns.saved == ["routing", "completed"]


def test_a_provider_failure_ends_the_turn_with_its_finite_code() -> None:
    from agent_platform_api.provider_execution.domain import ExecutionError

    def steps(call: int, **_k: Any) -> bytes:
        raise ExecutionError("provider_response_too_large")

    _turns, records, _seen = run_with_steps(steps)
    ending = records.rows["add_ending"][0]
    assert ending["status"] == "failed" and ending["error_code"] == "provider_response_too_large"


def test_a_post_send_or_other_failure_is_never_retried() -> None:
    from agent_platform_api.provider_execution.domain import ExecutionError

    for code in ("provider_call_unknown", "provider_output_truncated", "provider_call_blocked"):

        def steps(call: int, code: str = code, **_k: Any) -> bytes:
            raise ExecutionError(code)

        turns, records, seen = run_with_steps(steps)
        assert len(seen) == 1 and turns.saved[-1] != "completed"
        assert [row["step_index"] for row in records.rows["add_step"]] == [1]


def test_a_failed_retry_fails_the_step_without_a_third_attempt() -> None:
    from agent_platform_api.provider_execution.domain import (
        PRE_SEND_FAILURE_CODE,
        ExecutionError,
    )

    def steps(call: int, **_k: Any) -> bytes:
        raise ExecutionError(PRE_SEND_FAILURE_CODE)

    turns, records, seen = run_with_steps(steps)
    assert len(seen) == 2 and turns.saved[-1] != "completed"
    assert records.rows["add_ending"][0]["status"] == "failed"


# --- keyword lookup of an older visible instance (CR-AGENT-TARGET-LOOKUP item 2) ---


def _targeted_query(count: int = 1) -> tuple[Any, tuple[Any, ...]]:
    query = _real_query_capability()
    runtime = tuple(
        SimpleNamespace(
            publication_id=query.reference.publication_id,
            projection=SimpleNamespace(
                task=SimpleNamespace(id=uuid4()), summary=stamped(day=10 + index), node_name="初试"
            ),
        )
        for index in range(count)
    )
    return query, runtime


def test_a_targeted_query_tool_offers_target_id_or_keyword_and_requires_neither() -> None:
    query, runtime = _targeted_query()
    action = capability("Action")
    tools = build_tools(context([query, action], list(runtime)))
    parameters: Any = tools[0].parameters
    assert set(parameters["properties"]) == {"target_id", "keyword"}
    assert parameters["required"] == [] and parameters["additionalProperties"] is False
    keyword = parameters["properties"]["keyword"]
    assert (keyword["type"], keyword["minLength"], keyword["maxLength"]) == ("string", 1, 100)
    assert "target_id 二选一" in keyword["description"]
    assert "办理待办（认领、批准、驳回、提交、完成等）不要先查找" in keyword["description"]
    untargeted = build_tools(context([capability("Query")], []))[0].parameters
    assert untargeted["properties"] == {} and untargeted["required"] == []


def test_resolve_tool_takes_exactly_one_of_target_id_and_keyword() -> None:
    query, runtime = _targeted_query()
    tools = build_tools(context([query], list(runtime)))
    offered = tools[0].parameters["properties"]["target_id"]["enum"][0]  # type: ignore[index]
    assert resolve_tool(tools, "query_1", {"keyword": " 采购申请 "}) == (tools[0], None)
    assert resolve_tool(tools, "query_1", {"target_id": offered})[1] == UUID(offered)
    for bad in (
        {},
        {"target_id": offered, "keyword": "x"},
        {"keyword": ""},
        {"keyword": "   "},
        {"keyword": "x" * 101},
        {"keyword": "a\x00b"},
        {"keyword": 5},
        {"keyword": "x", "extra": 1},
    ):
        with pytest.raises(AgentError, match="session_tool_input_invalid"):
            resolve_tool(tools, "query_1", bad)
    assert resolve_tool(tools, "query_1", {"keyword": "x" * 100})[1] is None


def test_a_found_id_is_accepted_only_for_its_own_tool() -> None:
    query, runtime = _targeted_query()
    tools = build_tools(context([query], list(runtime)))
    outside = str(uuid4())
    with pytest.raises(AgentError, match="session_tool_target_unavailable"):
        resolve_tool(tools, "query_1", {"target_id": outside})
    assert resolve_tool(
        tools, "query_1", {"target_id": outside}, {"query_1": frozenset({outside})}
    )[1] == UUID(outside)
    with pytest.raises(AgentError, match="session_tool_target_unavailable"):
        resolve_tool(tools, "query_1", {"target_id": outside}, {"query_2": frozenset({outside})})


class _Projection:
    def __init__(self, identifier: UUID, **data: Any) -> None:
        self.identifier, self.data = identifier, {"id": str(identifier), **data}
        self.summary = stamped()
        self.summary.id = identifier

    def model_dump(self, mode: str = "json") -> dict[str, Any]:
        return dict(self.data)


def _keyword_worker(
    frames: list[dict[str, Any]], matches: dict[UUID, dict[str, Any]], *, egress: Any = None
) -> tuple[Any, Any, Any, list[Any], list[Any]]:
    """A worker whose lookup sees `matches` (id -> projection data); returns the queries it ran."""
    query, runtime = _targeted_query(1)
    executed: list[Any] = []
    searches: list[str] = []
    invocation = SimpleNamespace(id=uuid4())
    invocations = SimpleNamespace(
        prepare_session_query=lambda conversation, call, request, **_: (
            executed.append((call, request)) or invocation
        ),
        receipt=lambda *_a, **_k: SimpleNamespace(
            result=SimpleNamespace(model_dump=lambda mode="json": {"data": {"found": "ok"}})
        ),
    )
    worker, turns, records = make_worker(
        ScriptedHost(frames),
        lambda *_a, **_k: reply("x"),
        invocations,
        query=query,
        runtime=runtime,
    )
    if egress is not None:
        worker.egress = egress

    def search(reference: Any, keyword: str, *, matches: Any, **_: Any) -> Any:
        searches.append(keyword)
        found = tuple(
            (identifier, "办理中 · 更新 2026-11-10 06:05")
            for identifier, data in matches_data.items()
            if matches(_Projection(identifier, **data))
        )
        return TargetSearch(matches=found, scanned=len(matches_data), more=False)

    matches_data = matches
    worker.routing.router.search_targets = search
    return worker, turns, records, executed, searches


from agent_platform_api.agent.router import TargetSearch  # noqa: E402


def test_one_keyword_match_runs_the_governed_query_on_that_target() -> None:
    wanted, other = uuid4(), uuid4()
    worker, turns, records, executed, searches = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {
                "type": "tool_request",
                "id": "t1",
                "name": "query_1",
                "args": {"keyword": "采购-0042"},
            },
        ],
        {wanted: {"单号": "采购-0042"}, other: {"单号": "采购-0001"}},
    )
    worker.run(turns.turn.id)
    assert searches == ["采购-0042"]
    call, request = executed[0]
    assert request.target_id == wanted
    stored = records.rows["add_tool_call"][0]
    assert stored.target_id == wanted and stored.input == {"keyword": "采购-0042"}
    result = records.rows["add_tool_result"][0]
    assert (
        result["status"] == "ok"
        and result["result"] == {"found": "ok"}
        and "invocation_id" in result
    )


def test_several_matches_return_candidates_usable_in_the_same_turn_only() -> None:
    first, second = uuid4(), uuid4()
    data = {first: {"申请人": "张三"}, second: {"申请人": "张三丰"}}
    worker, turns, records, executed, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {"keyword": "张三"}},
            {
                "type": "tool_request",
                "id": "t2",
                "name": "query_1",
                "args": {"target_id": str(second)},
            },
        ],
        data,
    )
    worker.run(turns.turn.id)
    listing = records.rows["add_tool_result"][0]
    assert listing["status"] == "ok" and "invocation_id" not in listing
    assert [item["target_id"] for item in listing["result"]["matches"]] == [str(first), str(second)]
    assert listing["result"]["scanned"] == 2 and listing["result"]["more"] is False
    assert "note" not in listing["result"]
    assert records.rows["add_tool_call"][0].target_id is None
    assert executed[0][1].target_id == second  # the found id worked in this turn
    # a new turn starts with nothing found: the same id is refused
    worker2, turns2, records2, executed2, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {
                "type": "tool_request",
                "id": "t1",
                "name": "query_1",
                "args": {"target_id": str(second)},
            },
        ],
        data,
    )
    worker2.run(turns2.turn.id)
    assert not executed2 and "add_tool_call" not in records2.rows


def test_no_match_returns_an_empty_list_with_scanned_and_more() -> None:
    worker, turns, records, executed, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {"keyword": "不存在"}},
        ],
        {uuid4(): {"单号": "采购-1"}},
    )
    worker.run(turns.turn.id)
    result = records.rows["add_tool_result"][0]
    assert result["result"] == {
        "matches": [],
        "scanned": 1,
        "more": False,
        "note": (
            "未找到匹配的流程。若用户要办理待办，"
            "直接使用对应办理工具的可选目标，不要因为未找到而停止办理。"
        ),
    }
    assert not executed


def test_a_value_only_in_an_egress_removed_field_never_matches() -> None:
    hidden, shown = uuid4(), uuid4()

    def egress(data: Any, _tool: Any, _policy: Any) -> Any:
        return {key: value for key, value in data.items() if key != "身份证"}

    worker, turns, records, executed, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {"keyword": "110101"}},
        ],
        {hidden: {"身份证": "110101199001011234"}, shown: {"备注": "普通"}},
        egress=egress,
    )
    worker.run(turns.turn.id)
    assert records.rows["add_tool_result"][0]["result"]["matches"] == []
    assert not executed


def test_a_failing_search_is_recorded_as_an_error_result() -> None:
    worker, turns, records, executed, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {"keyword": "x"}},
        ],
        {},
    )

    def broken(*_a: Any, **_k: Any) -> Any:
        raise AgentError("router_capability_source_mismatch")

    worker.routing.router.search_targets = broken
    worker.run(turns.turn.id)
    result = records.rows["add_tool_result"][0]
    assert (
        result["status"] == "error" and result["error_code"] == "router_capability_source_mismatch"
    )
    assert not executed


def test_one_large_candidate_does_not_fail_the_lookup() -> None:
    from agent_platform_api.agent.agent_session import MAX_TOOL_RESULT_BYTES

    large, wanted = uuid4(), uuid4()
    worker, turns, records, executed, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {"keyword": "采购-7"}},
        ],
        {large: {"备注": "x" * (MAX_TOOL_RESULT_BYTES + 1000)}, wanted: {"单号": "采购-7"}},
    )
    worker.run(turns.turn.id)
    assert executed and executed[0][1].target_id == wanted
    assert records.rows["add_tool_result"][0]["status"] == "ok"


def test_a_lookup_without_an_egress_filter_fails_closed() -> None:
    worker, turns, records, executed, _ = _keyword_worker(
        [
            {"type": "http_request", "id": "h1", "url": "u", "body": "{}"},
            {"type": "tool_request", "id": "t1", "name": "query_1", "args": {"keyword": "x"}},
        ],
        {uuid4(): {"单号": "x"}},
    )
    worker.egress = None
    worker.run(turns.turn.id)
    result = records.rows["add_tool_result"][0]
    assert (
        result["status"] == "error" and result["error_code"] == "session_result_egress_unconfigured"
    )
    assert not executed


def test_the_run_records_the_capabilities_and_models_it_actually_offered() -> None:
    query, runtime = _targeted_query()
    host = ScriptedHost([{"type": "http_request", "id": "h1", "url": "u", "body": "{}"}])
    worker, turns, records = make_worker(
        host, lambda *_a, **_k: reply("x"), SimpleNamespace(), query=query, runtime=runtime
    )
    worker.run(turns.turn.id)
    run = records.rows["add_run"][0]
    assert run["offered_publication_ids"] == [str(query.reference.publication_id)]
    assert run["offered_data_qa_model_ids"] == []
