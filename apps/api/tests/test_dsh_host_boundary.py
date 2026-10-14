"""Host wire/credential boundaries; no network, subprocess, real Key or database."""

import base64
import hashlib
import importlib.util
import json
import threading
import time
from collections.abc import Callable
from contextvars import ContextVar
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from dsh_integration_support import IntegrationCase
from pydantic import SecretStr, TypeAdapter, ValidationError

from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution import dsh_transport as host


@pytest.fixture
def boundary(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    case = IntegrationCase()
    admission = case.admission()
    options = admission.configuration.deepseek
    assert options is not None
    state: dict[str, Any] = {
        "events": [],
        "status": 200,
        "mime": "text/event-stream",
        "body": b"data: [DONE]\n\n",
        "cancel": False,
        "cancel_tls": False,
        "cancel_key": False,
        "fail_read": False,
        "retain_tail": False,
        "read_sizes": [],
        "current_calls": 0,
        "stages": [],
    }

    class Response:
        @property
        def status(self) -> int:
            return int(state["status"])

        def getheader(self, _name: str, _default: str) -> str:
            return str(state["mime"])

        def read1(self, size: int) -> bytes:
            state["events"].append("read")
            if state.get("before_read"):
                state["before_read"]()
            if state["fail_read"]:
                raise TimeoutError
            if not state["body"] and state["retain_tail"]:
                raise TimeoutError("synthetic retained HTTP tail")
            if state["read_sizes"]:
                size = min(size, state["read_sizes"].pop(0))
            data: bytes = state["body"][:size]
            state["body"] = state["body"][size:]
            if state.get("cancel_after_read"):
                state["cancel"] = True
            if state.get("after_read"):
                state["after_read"]()
            return data

    class Connection:
        def __init__(self, *args: object) -> None:
            assert args[:3] == ("api.deepseek.com", 443, "8.8.8.8")

        def connect(self) -> None:
            state["events"].append("tls")
            if state["cancel_tls"]:
                state["cancel"] = True

        def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
            assert method == "POST" and path == "/chat/completions"
            assert headers["Authorization"] == "Bearer fixture-host-only-canary"
            assert b"fixture-host-only-canary" not in body
            state["events"].append("send")
            if state.get("during_request"):
                state["during_request"]()

        def getresponse(self) -> Response:
            if state.get("before_headers"):
                state["before_headers"]()
            return Response()

        def close(self) -> None:
            state["events"].append("close")
            if state.get("on_close"):
                state["on_close"]()

    def destination(*_args: object) -> tuple[str, int, str]:
        state["events"].append("dns")
        return "api.deepseek.com", 443, "8.8.8.8"

    def credential() -> SecretStr:
        state["events"].append("key")
        if state["cancel_key"]:
            state["cancel"] = True
        return SecretStr("fixture-host-only-canary")

    monkeypatch.setattr(host, "resolve_destination", destination)
    monkeypatch.setattr(host, "PinnedHTTPSConnection", Connection)
    monkeypatch.setattr(
        host, "observe", lambda stage, **_kwargs: state["stages"].append(stage.value)
    )
    state["admission"] = admission
    state["resolve"] = credential
    state["payload"] = {
        "url": admission.configuration.endpoint,
        "method": "POST",
        "body": json.dumps(
            {
                "model": admission.model_name,
                "messages": [{"role": "user", "content": "Reply with OK."}],
                "stream": True,
                "stream_options": {"include_usage": True},
                "thinking": {"type": "disabled"},
                "max_tokens": options.max_tokens,
            }
        ),
    }
    return state


def exchange(state: dict[str, Any]) -> Any:
    def cancelled() -> bool:
        state["current_calls"] += 1
        return bool(state["cancel"])

    return host._https_exchange(
        state["admission"],
        state["payload"],
        state["resolve"],
        cancelled,
        time.monotonic() + 3,
    )


def test_tls_then_credential_then_one_send_and_raw_sse(boundary: dict[str, Any]) -> None:
    result = exchange(boundary)
    assert boundary["events"] == ["dns", "tls", "key", "send", "read", "close"]
    assert result == {
        "status": 200,
        "content_type": "text/event-stream",
        "body_base64": base64.b64encode(b"data: [DONE]\n\n").decode(),
    }
    assert "fixture-host-only-canary" not in json.dumps(result)


def test_complete_sse_does_not_wait_for_http_eof(boundary: dict[str, Any]) -> None:
    body = b'data: {"choices":[{"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
    boundary.update(body=body, retain_tail=True)
    result = exchange(boundary)
    assert base64.b64decode(result["body_base64"]) == body
    assert boundary["events"].count("read") == boundary["events"].count("send") == 1
    assert boundary["events"][-1] == "close"
    assert boundary["stages"].count("response_body_started") == 1
    assert boundary["stages"].count("sse_terminal_received") == 1
    assert "response_eof_received" not in boundary["stages"]
    assert boundary["current_calls"] == 6


def test_body_current_check_is_once_at_entry_and_after_each_read(
    boundary: dict[str, Any],
) -> None:
    boundary.update(body=b": keepalive\n\n: another\n\n", read_sizes=[13])
    exchange(boundary)
    # Four checks protect DNS/TLS/credential/send; body entry and all read results
    # retain revocation checks without repeating the previous read's check.
    assert boundary["current_calls"] == 8
    assert boundary["events"].count("read") == 3
    assert boundary["stages"].count("response_eof_received") == 1
    assert "sse_terminal_received" not in boundary["stages"]


@pytest.mark.parametrize(
    "body",
    [
        b"data:[DONE]\n\n",
        b"data: [DONE]\r\n\r\n",
        b"data:[DONE]\r\rx",
        b"\xef\xbb\xbfdata:[DONE]\n\n",
        b"\xc3\xaf\xc2\xbb\xc2\xbfdata:[DONE]\n\n",
        b": comment\r\nevent: finish\r\nid: 1\r\ndata:[DONE]\r\n\r\n",
        b"data: first\ndata: second\n\ndata:[DONE]\n\n",
    ],
)
def test_terminal_framing_survives_every_byte_split(boundary: dict[str, Any], body: bytes) -> None:
    for split in range(1, len(body)):
        boundary.update(body=body, read_sizes=[split], retain_tail=True, events=[], stages=[])
        result = exchange(boundary)
        assert base64.b64decode(result["body_base64"]) == body
        assert boundary["events"].count("send") == 1
        assert boundary["events"].count("read") == 2
        assert boundary["stages"].count("sse_terminal_received") == 1
        assert "response_eof_received" not in boundary["stages"]


@pytest.mark.parametrize(
    "body",
    [
        b'data: {"content":"[DONE]"}\n\n',
        b": [DONE]\n\nevent: [DONE]\nid: [DONE]\nretry: [DONE]\n\n",
        b"Data: [DONE]\n\n",
        b"data:  [DONE]\n\n",
        b"data:\t[DONE]\n\n",
        b"data: [DONE]suffix\n\n",
        b"data: [DONE]\ndata:\n\n",
        b"data\ndata: [DONE]\n\n",
        b"data: [DO\ndata: NE]\n\n",
        b"data: [DONE]\n",
        b"data: [DONE]\r\r",
        b"data: [DONE]",
        b"\xef\xbbdata: [DONE]\n\n",
    ],
)
def test_false_or_incomplete_terminal_cannot_end_http_read(
    boundary: dict[str, Any], body: bytes
) -> None:
    boundary.update(body=body, read_sizes=[1] * len(body), retain_tail=True)
    with pytest.raises(ProviderBoundaryError, match="^provider_timeout$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown
    assert "sse_terminal_received" not in boundary["stages"]
    assert "response_eof_received" not in boundary["stages"]
    assert boundary["events"].count("send") == 1 and boundary["events"][-1] == "close"


@pytest.mark.parametrize("body", [b"data: [DONE]\n\n", b""])
def test_terminal_and_eof_still_require_post_read_authority(
    boundary: dict[str, Any], body: bytes
) -> None:
    boundary.update(body=body, cancel_after_read=True)
    with pytest.raises(ProviderBoundaryError, match="^provider_cancelled$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown and boundary["events"].count("send") == 1
    stage = "sse_terminal_received" if body else "response_eof_received"
    assert boundary["stages"].count(stage) == 1 and boundary["events"][-1] == "close"


def test_terminal_cannot_extend_absolute_deadline(
    boundary: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [time.monotonic()]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])

    def expire() -> None:
        now[0] += 4

    boundary["after_read"] = expire
    with pytest.raises(ProviderBoundaryError, match="^provider_timeout$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown and boundary["events"].count("send") == 1
    assert boundary["stages"].count("sse_terminal_received") == 1


def test_done_in_oversized_response_does_not_bypass_wire_limit(boundary: dict[str, Any]) -> None:
    boundary.update(body=b":" + b"x" * 262130 + b"\n\ndata: [DONE]\n\n")
    with pytest.raises(ProviderBoundaryError, match="^provider_response_too_large$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown and boundary["events"].count("send") == 1
    assert "sse_terminal_received" not in boundary["stages"]


@pytest.mark.parametrize("status", [400, 401, 403, 413, 429, 500, 503])
def test_http_refusal_never_waits_for_body_or_hides_status(
    boundary: dict[str, Any],
    status: int,
) -> None:
    boundary.update(status=status, mime="text/html", fail_read=True)
    result = exchange(boundary)
    assert result["status"] == status
    assert "read" not in boundary["events"] and boundary["events"].count("send") == 1
    assert boundary["events"][-1] == "close"


@pytest.mark.parametrize(
    "flag,expected",
    [("cancel_tls", ["dns", "tls", "close"]), ("cancel_key", ["dns", "tls", "key", "close"])],
)
def test_revocation_during_tls_or_credential_never_sends(
    boundary: dict[str, Any],
    flag: str,
    expected: list[str],
) -> None:
    boundary[flag] = True
    with pytest.raises(ProviderBoundaryError, match="^provider_cancelled$") as caught:
        exchange(boundary)
    assert not caught.value.outcome_unknown and boundary["events"] == expected


@pytest.mark.parametrize("status,mime", [(302, "text/event-stream"), (200, "application/json")])
def test_redirect_and_nonstream_success_are_refused_without_followup(
    boundary: dict[str, Any],
    status: int,
    mime: str,
) -> None:
    boundary.update(status=status, mime=mime)
    with pytest.raises(ProviderBoundaryError, match="^provider_response_unproven$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown
    assert boundary["events"].count("send") == 1 and "read" not in boundary["events"]


def test_response_timeout_and_limit_do_not_retry(boundary: dict[str, Any]) -> None:
    boundary["fail_read"] = True
    with pytest.raises(ProviderBoundaryError, match="^provider_timeout$") as caught:
        exchange(boundary)
    assert caught.value.outcome_unknown and boundary["events"].count("send") == 1
    boundary.update(fail_read=False, body=b"x" * 262145, events=[])
    with pytest.raises(ProviderBoundaryError, match="^provider_response_too_large$"):
        exchange(boundary)
    assert boundary["events"].count("send") == 1 and boundary["events"][-1] == "close"


@pytest.mark.parametrize(
    "field,value",
    [
        ("model", "another-model"),
        ("max_tokens", 999999),
        ("stream", False),
        ("thinking", {"type": "enabled"}),
        ("tools", []),
        ("response_format", {"type": "json_object"}),
    ],
)
def test_mismatched_dsh_wire_fails_before_dns_or_key(
    boundary: dict[str, Any],
    field: str,
    value: Any,
) -> None:
    wire = json.loads(boundary["payload"]["body"])
    wire[field] = value
    boundary["payload"]["body"] = json.dumps(wire)
    with pytest.raises(ProviderBoundaryError, match="^provider_configuration_invalid$"):
        exchange(boundary)
    assert boundary["events"] == []


def test_manifest_closed_owner_private_and_bundle_pin(tmp_path: Path) -> None:
    tmp_path = tmp_path.resolve()
    tmp_path.chmod(0o700)
    bundle = tmp_path / "bundle.mjs"
    bundle.write_text("synthetic artifact; never execute")
    value = {
        "node": str(tmp_path / "node"),
        "runner": str(tmp_path / "host-runner.mjs"),
        "bundle": str(bundle),
        "bundle_sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
        "python": str(tmp_path / "python"),
        "index_root": str(tmp_path / "index"),
    }
    manifest = tmp_path / "artifact.json"
    manifest.write_text(json.dumps(value))
    manifest.chmod(0o600)
    result = host.DshArtifactConfiguration.from_manifest(manifest)
    assert result.bundle == bundle
    manifest.chmod(0o644)
    with pytest.raises(ValueError, match="^dsh_artifact_manifest$"):
        host.DshArtifactConfiguration.from_manifest(manifest)
    manifest.chmod(0o600)
    manifest.write_text(json.dumps(value | {"secret": "fixture-unused"}))
    with pytest.raises(ValueError, match="^dsh_artifact_manifest$"):
        host.DshArtifactConfiguration.from_manifest(manifest)
    manifest.write_text(json.dumps(value))
    bundle.write_text("changed")
    with pytest.raises(ValueError, match="^dsh_artifact_manifest$"):
        host.DshArtifactConfiguration.from_manifest(manifest)


def test_callback_timeout_has_one_slot_and_discards_late_credential() -> None:
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    calls = []

    def hung() -> SecretStr:
        calls.append("one")
        entered.set()
        release.wait(2)
        finished.set()
        return SecretStr("fixture-late-not-dispatched")

    started = time.monotonic()
    try:
        with pytest.raises(ProviderBoundaryError, match="^provider_timeout$"):
            host._bounded_callback(hung, started + 0.1)
        assert entered.is_set() and time.monotonic() - started < 0.75
        with pytest.raises(ProviderBoundaryError, match="^provider_timeout$"):
            host._bounded_callback(hung, time.monotonic() + 1)
        assert calls == ["one"]
    finally:
        release.set()
        assert finished.wait(1)
    # Wait on the owned semaphore, not a sleep or a retry of the callback.
    assert host._CALLBACK_SLOT.acquire(timeout=1)
    host._CALLBACK_SLOT.release()
    assert host._bounded_callback(lambda: "fresh", time.monotonic() + 1) == "fresh"


def test_callback_copies_identity_context_and_propagates_failure() -> None:
    identity: ContextVar[str] = ContextVar("fixture_identity", default="missing")
    token = identity.set("fixture-owner")
    try:
        assert host._bounded_callback(identity.get, time.monotonic() + 1) == "fixture-owner"

        def rejected() -> bool:
            raise ValueError("synthetic_rejection")

        with pytest.raises(ValueError, match="^synthetic_rejection$"):
            host._bounded_callback(rejected, time.monotonic() + 1)
    finally:
        identity.reset(token)


def analyst_stream(state: dict[str, Any]) -> host._HostStream:
    admission = state["admission"]
    raw = admission.configuration.model_dump(mode="json")
    raw.update(
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    raw["deepseek"]["max_tokens"] = 32768
    state["admission"] = admission.model_copy(
        update={
            "configuration": ProviderOperatorConfiguration.model_validate(raw),
            "business_id": uuid4(),
        }
    )
    wire = json.loads(state["payload"]["body"])
    wire.update(
        thinking={"type": "enabled"},
        reasoning_effort="max",
        max_tokens=32768,
        response_format={"type": "json_object"},
    )
    state["payload"]["body"] = json.dumps(wire)

    def current() -> bool:
        state["current_calls"] += 1
        return bool(state["cancel"])

    return host._HostStream(state["admission"], state["resolve"], current, time.monotonic() + 3)


def test_analyst_pull_has_bounded_chunks_and_no_current_per_chunk(boundary: dict[str, Any]) -> None:
    stream = analyst_stream(boundary)
    body = b"data: " + b"x" * 70000 + b"\n\ndata: [DONE]\n\n"
    boundary.update(body=body, retain_tail=True)
    opened = stream.operation("http_open", boundary["payload"])
    assert isinstance(opened, dict)
    checks = boundary["current_calls"]
    chunks: list[bytes] = []
    while True:
        reply = stream.operation(
            "http_read", {"stream_id": opened["stream_id"], "sequence": len(chunks)}
        )
        assert isinstance(reply, dict)
        chunk = base64.b64decode(str(reply["chunk_base64"]))
        assert 0 < len(chunk) <= 32768
        chunks.append(chunk)
        if reply["done"]:
            break
    assert b"".join(chunks) == body and len(chunks) == 3
    assert boundary["current_calls"] == checks == 5
    assert boundary["events"].count("send") == boundary["events"].count("close") == 1


@pytest.mark.parametrize("mutation", ["off", "downgrade", "retry", "duplicate-open", "sequence"])
def test_analyst_stream_refuses_downgrade_or_extra_actions(
    boundary: dict[str, Any], mutation: str
) -> None:
    stream = analyst_stream(boundary)
    wire = json.loads(boundary["payload"]["body"])
    if mutation == "off":
        wire["thinking"] = {"type": "disabled"}
    elif mutation == "downgrade":
        wire["reasoning_effort"] = "high"
    elif mutation == "retry":
        wire["retry"] = 1
    boundary["payload"]["body"] = json.dumps(wire)
    with pytest.raises(ProviderBoundaryError):
        opened = stream.operation("http_open", boundary["payload"])
        assert isinstance(opened, dict)
        if mutation == "duplicate-open":
            stream.operation("http_open", boundary["payload"])
        elif mutation == "sequence":
            stream.operation("http_read", {"stream_id": opened["stream_id"], "sequence": 1})
    assert boundary["events"].count("send") == (
        1 if mutation in {"duplicate-open", "sequence"} else 0
    )


@pytest.mark.parametrize("phase", ["write", "headers", "body"])
@pytest.mark.parametrize("reason", ["cancelled", "timeout"])
def test_analyst_stream_cancel_interrupts_pending_io(
    boundary: dict[str, Any], phase: str, reason: str
) -> None:
    stream = analyst_stream(boundary)
    waiting, closed = threading.Event(), threading.Event()
    boundary["on_close"] = closed.set

    def block() -> None:
        waiting.set()
        assert closed.wait(1), "cancel failed to close the pending synthetic I/O"
        raise OSError("synthetic closed socket")

    errors = []
    if phase == "body":
        opened = stream.operation("http_open", boundary["payload"])
        assert isinstance(opened, dict)
        boundary["before_read"] = block
        operation, payload = "http_read", {"stream_id": opened["stream_id"], "sequence": 0}
        cancel = {"stream_id": opened["stream_id"]}
    else:
        boundary["during_request" if phase == "write" else "before_headers"] = block
        operation, payload, cancel = "http_open", boundary["payload"], {}

    def run() -> None:
        try:
            stream.operation(operation, payload)
        except ProviderBoundaryError as error:
            errors.append(error)

    worker = threading.Thread(target=run)
    worker.start()
    assert waiting.wait(1)
    assert stream.operation("http_cancel", {**cancel, "reason": reason}) == {"closed": True}
    worker.join(1)
    assert not worker.is_alive() and len(errors) == 1
    assert errors[0].code == "provider_" + reason and errors[0].outcome_unknown
    assert boundary["events"].count("send") == boundary["events"].count("close") == 1


def test_analyst_stream_watcher_revokes_without_chunk_db_checks(
    boundary: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(host, "_CURRENT_INTERVAL", 0.01)
    stream = analyst_stream(boundary)
    opened = stream.operation("http_open", boundary["payload"])
    assert isinstance(opened, dict)
    boundary["cancel"] = True
    assert stream.monitor is not None
    stream.monitor.join(1)
    assert not stream.monitor.is_alive() and boundary["current_calls"] == 6
    with pytest.raises(ProviderBoundaryError, match="provider_cancelled"):
        stream.operation("http_read", {"stream_id": opened["stream_id"], "sequence": 0})
    assert "read" not in boundary["events"] and boundary["events"].count("close") == 1


def analyst_schema_module() -> Any:
    path = Path(__file__).parents[3] / "services/dsh-gateway/model-validation/validate_analyst.py"
    spec = importlib.util.spec_from_file_location("offline_analyst_schema", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("nested", [False, True])
def test_prompt_requires_union_tags_that_the_real_validator_cannot_default(nested: bool) -> None:
    adapter: TypeAdapter[AnalystResponse] = TypeAdapter(AnalystResponse)
    original = adapter.json_schema()
    value: dict[str, Any] = (
        {
            "kind": "interview",
            "interview": {
                "statement": "Synthetic metadata proposal",
                "operations": [{"value": {"name": "Synthetic demo", "purpose": "Offline only"}}],
            },
        }
        if nested
        else {"questions": ["Synthetic question?"]}
    )
    branch = "SetMetadata" if nested else "Questions"
    assert "kind" not in original["$defs"][branch]["required"]
    with pytest.raises(ValidationError) as rejected:
        adapter.validate_python(value)
    tag_errors = [
        error for error in rejected.value.errors() if error["type"] == "union_tag_not_found"
    ]
    assert len(tag_errors) == 1
    assert tag_errors[0]["loc"] == (("interview", "interview", "operations", 0) if nested else ())
    assert "kind" in analyst_schema_module().prompt_schema(original)["$defs"][branch]["required"]
    if nested:
        value["interview"]["operations"][0]["kind"] = "set_metadata"
    else:
        value["kind"] = "questions"
    assert adapter.validate_python(value).kind == value["kind"]


def test_analyst_schema_reduction_preserves_operations_and_named_fields(
    record_property: Callable[[str, object], None],
) -> None:
    module = analyst_schema_module()
    original = TypeAdapter(AnalystResponse).json_schema()
    reduced = module.prompt_schema(original)
    assert reduced["discriminator"] == original["discriminator"]
    assert reduced["oneOf"] == original["oneOf"]
    assert set(reduced["$defs"]) == set(original["$defs"])
    required_tags: dict[int, set[str]] = {}

    def tagged_branches(schema: Any) -> None:
        if isinstance(schema, dict):
            if "discriminator" in schema:
                tag = schema["discriminator"]["propertyName"]
                for member in schema["oneOf"]:
                    name = member["$ref"].removeprefix("#/$defs/")
                    required_tags.setdefault(id(original["$defs"][name]), set()).add(tag)
            for child in schema.values():
                tagged_branches(child)
        elif isinstance(schema, list):
            for child in schema:
                tagged_branches(child)

    tagged_branches(original)
    assert len(required_tags) >= 12  # questions/interview and all ten operation branches.

    # Every schema's validation constraints and every union member survive;
    # only annotations disappear and actual discriminator requirements become explicit.
    def compare(before: Any, after: Any, named: bool = False) -> None:
        if isinstance(before, dict):
            permitted = set() if named else {"title", "description", "default", "examples"}
            tags = required_tags.get(id(before), set())
            assert set(after) == (set(before) - permitted) | ({"required"} if tags else set())
            for key in after:
                if key == "required" and tags:
                    required = before.get(key, [])
                    assert after[key] == [*required, *sorted(tags - set(required))]
                    continue
                compare(
                    before[key],
                    after[key],
                    not named
                    and key in {"properties", "$defs", "patternProperties", "dependentSchemas"},
                )
        elif isinstance(before, list):
            assert len(before) == len(after)
            for left, right in zip(before, after, strict=True):
                compare(left, right)
        else:
            assert before == after

    compare(original, reduced)
    assert len(json.dumps(reduced)) < len(json.dumps(original))
    record_property(
        "schema_metrics",
        json.dumps(
            {
                "before_bytes": len(
                    json.dumps(original, ensure_ascii=False, separators=(",", ":")).encode()
                ),
                "after_bytes": len(
                    json.dumps(reduced, ensure_ascii=False, separators=(",", ":")).encode()
                ),
                "definitions_before": len(original["$defs"]),
                "definitions_after": len(reduced["$defs"]),
            }
        ),
    )
    assert module.prompt_schema(
        {
            "properties": {
                "title": {"type": "string", "title": "Display label"},
                "default": {"const": "fixed"},
            },
            "required": ["title", "default"],
        }
    ) == {
        "properties": {"title": {"type": "string"}, "default": {"const": "fixed"}},
        "required": ["title", "default"],
    }


def test_prompt_tags_cover_inline_refs_and_nested_arrays_without_changing_optional_defaults() -> (
    None
):
    literal = {
        "discriminator": {"propertyName": "kind"},
        "oneOf": [
            {
                "properties": {"kind": {"const": "literal"}},
            }
        ],
    }
    schema = {
        "$defs": {
            "Choice/with~escape": {
                "properties": {
                    "kind": {"const": "tagged", "default": "tagged"},
                    "optional": {"type": "string", "default": "unchanged"},
                }
            },
            "Alias": {"$ref": "#/$defs/Choice~1with~0escape"},
            "Unused": {"properties": {"kind": {"default": "optional", "type": "string"}}},
        },
        "type": "array",
        "items": {
            "discriminator": {"propertyName": "kind"},
            "oneOf": [
                {"$ref": "#/$defs/Alias"},
                {"type": "object", "properties": {"kind": {"const": "inline"}}},
            ],
        },
        "const": literal,
    }
    before = json.dumps(schema, sort_keys=True)
    reduced = analyst_schema_module().prompt_schema(schema)
    assert reduced["$defs"]["Choice/with~escape"]["required"] == ["kind"]
    assert reduced["items"]["oneOf"][1]["required"] == ["kind"]
    assert "required" not in reduced["$defs"]["Unused"]
    assert reduced["$defs"]["Choice/with~escape"]["properties"]["optional"] == {"type": "string"}
    assert reduced["const"] == literal
    assert json.dumps(schema, sort_keys=True) == before
    assert analyst_schema_module().prompt_schema(reduced) == reduced


def test_analyst_close_does_not_wait_model_budget_for_pending_monitor(
    boundary: dict[str, Any],
) -> None:
    stream = analyst_stream(boundary)
    stream.operation("http_open", boundary["payload"])
    assert stream.monitor is not None
    stream.stop.set()
    stream.monitor.join(1)
    release = threading.Event()
    stream.monitor = threading.Thread(target=release.wait)
    stream.monitor.start()
    started = time.monotonic()
    try:
        stream.operation("close", None)
        assert time.monotonic() - started < 1.5
        assert boundary["events"].count("close") == 1
    finally:
        release.set()
        stream.monitor.join(1)


def test_analyst_monitor_revocation_interrupts_request_write(
    boundary: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(host, "_CURRENT_INTERVAL", 0.01)
    stream = analyst_stream(boundary)
    closed = threading.Event()
    boundary["on_close"] = closed.set

    def blocked_write() -> None:
        boundary["cancel"] = True
        assert closed.wait(1), "authority monitor must cover the blocked request write"
        raise OSError("synthetic closed socket")

    boundary["during_request"] = blocked_write
    with pytest.raises(ProviderBoundaryError, match="provider_cancelled"):
        stream.operation("http_open", boundary["payload"])
    assert boundary["current_calls"] == 5  # Four dispatch checks and one monitor.
    assert boundary["events"].count("send") == boundary["events"].count("close") == 1
    assert "read" not in boundary["events"]


@pytest.mark.parametrize("phase", ["before-start", "first-current", "credential"])
def test_generic_close_fences_late_predispatch_callbacks(
    boundary: dict[str, Any], phase: str
) -> None:
    stream = analyst_stream(boundary)
    entered, release = threading.Event(), threading.Event()
    errors: list[ProviderBoundaryError] = []
    original_current, original_resolve = stream.cancelled, stream.resolve

    def block() -> None:
        entered.set()
        assert release.wait(1)

    if phase == "first-current":

        def current() -> bool:
            block()
            return original_current()

        stream.cancelled = current
    elif phase == "credential":

        def credential() -> SecretStr:
            block()
            return original_resolve()

        stream.resolve = credential
    else:
        stream.operation("close", None)
        release.set()

    def run() -> None:
        try:
            stream.operation("http_open", boundary["payload"])
        except ProviderBoundaryError as error:
            errors.append(error)

    worker = threading.Thread(target=run)
    worker.start()
    try:
        if phase != "before-start":
            assert entered.wait(1)
            stream.operation("close", None)
    finally:
        release.set()
        worker.join(1)
    assert not worker.is_alive() and len(errors) == 1
    assert errors[0].code == "provider_cancelled" and not errors[0].outcome_unknown
    assert "send" not in boundary["events"]
    assert boundary["events"].count("tls") == boundary["events"].count("close")
