"""Public adapter contract; real engine integration is a separate explicit gate."""

import hashlib
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from uuid import uuid4

import pytest
from workflow_adapter import WorkflowEngineAdapter, WorkflowEnginePort


def test_deadletter_timer_query_is_read_only_exact_and_sanitized() -> None:
    from urllib.parse import parse_qs, urlsplit

    requests: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append(self.path)
            payload = json.dumps(
                {
                    "data": [
                        {
                            "id": "job",
                            "processInstanceId": "process:1",
                            "processDefinitionId": "definition:1",
                            "exceptionMessage": "private-engine-secret",
                        }
                    ],
                    "total": 1,
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        engine = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "test", "test"
        )
        result = engine.deadletter_timers("process:1", str(uuid4()), offset=100)
        assert result.error is None and result.total == 1
        (record,) = result.records
        assert record.id == "job" and record.instance_id == "process:1"
        assert (
            record.definition_id == "definition:1"
            and "private-engine-secret" not in repr(result)
        )
        assert len(requests) == 1
        query = urlsplit(requests[0])
        assert query.path == "/management/deadletter-jobs"
        assert parse_qs(query.query) == {
            "processInstanceId": ["process:1"],
            "timersOnly": ["true"],
            "size": ["100"],
            "start": ["100"],
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize(
    "kind,task_id", [("intermediateCatchEvent", None), ("userTask", "task:1")]
)
def test_finished_activity_query_preserves_exact_identity_time_and_pagination(
    kind: str, task_id: str | None
) -> None:
    requests: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            requests.append(self.path)
            payload = json.dumps(
                {
                    "data": [
                        {
                            "id": "occurrence",
                            "activityId": "wait",
                            "activityType": kind,
                            "taskId": task_id,
                            "processInstanceId": "process:1",
                            "processDefinitionId": "definition:1",
                            "endTime": "2026-09-23T01:00:00Z",
                        }
                    ],
                    "total": 101,
                }
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        engine = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "test", "test"
        )
        result = engine.finished_activities("process:1", str(uuid4()), offset=100)
        assert result.error is None and result.total == 101
        (record,) = result.records
        assert (
            record.node_id == "wait"
            and record.id == "occurrence"
            and record.ended is True
        )
        assert record.ended_at == "2026-09-23T01:00:00Z"
        assert record.task_id == task_id and record.activity_type == kind
        assert (
            record.instance_id == "process:1" and record.definition_id == "definition:1"
        )
        assert len(requests) == 1
        from urllib.parse import parse_qs, urlsplit

        query = urlsplit(requests[0])
        assert query.path == "/history/historic-activity-instances"
        assert parse_qs(query.query) == {
            "processInstanceId": ["process:1"],
            "finished": ["true"],
            "size": ["100"],
            "start": ["100"],
            "sort": ["endTime"],
            "order": ["asc"],
        }
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize(
    "action", ["claim", "release", "assign", "delegate", "resolve", "cancel"]
)
def test_management_effect_uses_one_public_request_and_retains_history(
    action: str,
) -> None:
    writes: list[tuple[str, str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def record(self) -> None:
            data = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            writes.append((self.command, self.path, json.loads(data) if data else None))
            self.send_response(204)
            self.end_headers()

        do_POST = record
        do_PUT = record
        do_DELETE = record

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        engine = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "test", "test"
        )
        trace = str(uuid4())
        expected: tuple[str, str, object]
        if action == "claim":
            result = engine.claim_task("task:1", "human", trace)
            expected = (
                "POST",
                "/runtime/tasks/task%3A1",
                {"action": "claim", "assignee": "human"},
            )
        elif action == "release":
            result = engine.release_task("task:1", "command", trace)
            expected = (
                "PUT",
                "/runtime/tasks/task%3A1",
                {
                    "assignee": None,
                    "owner": None,
                    "delegationState": None,
                    "description": "platform-command:command",
                },
            )
        elif action == "assign":
            result = engine.assign_task("task:1", "human", "command", trace)
            expected = (
                "PUT",
                "/runtime/tasks/task%3A1",
                {
                    "assignee": "human",
                    "owner": None,
                    "delegationState": None,
                    "description": "platform-command:command",
                },
            )
        elif action == "delegate":
            result = engine.delegate_task(
                "task:1", "owner", "delegate", "command", trace
            )
            expected = (
                "PUT",
                "/runtime/tasks/task%3A1",
                {
                    "assignee": "delegate",
                    "owner": "owner",
                    "delegationState": "pending",
                    "description": "platform-command:command",
                },
            )
        elif action == "resolve":
            result = engine.resolve_task("task:1", trace)
            expected = ("POST", "/runtime/tasks/task%3A1", {"action": "resolve"})
        else:
            result = engine.cancel_instance("process:1", "command", trace)
            expected = (
                "DELETE",
                "/runtime/process-instances/process%3A1?deleteReason=platform-command%3Acommand",
                None,
            )
        assert result.error is None and writes == [expected]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_complete_task_writes_outcome_and_unique_command_marker_atomically() -> None:
    writes: list[tuple[str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            writes.append(
                (
                    self.path,
                    json.loads(self.rfile.read(int(self.headers["Content-Length"]))),
                )
            )
            self.send_response(204)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        engine = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "test", "test"
        )
        result = engine.complete_task(
            "task:1", "accepted", "platform_command_task1", "command1", str(uuid4())
        )
        assert result.error is None
        assert writes == [
            (
                "/runtime/tasks/task%3A1",
                {
                    "action": "complete",
                    "variables": [
                        {
                            "name": "platform_outcome",
                            "type": "string",
                            "value": "accepted",
                        },
                        {
                            "name": "platform_route",
                            "type": "string",
                            "value": hashlib.sha256(b"accepted").hexdigest(),
                        },
                        {
                            "name": "platform_command_task1",
                            "type": "string",
                            "value": "command1",
                        },
                    ],
                },
            )
        ]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_task_observation_maps_only_identifiers_and_exposes_bounded_paging() -> None:
    import json
    from urllib.parse import parse_qs, urlsplit

    queries: list[dict[str, list[str]]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            queries.append(parse_qs(urlsplit(self.path).query))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    {
                        "data": [
                            {
                                "id": "task-1",
                                "taskDefinitionKey": "review",
                                "processDefinitionUrl": "http://engine.invalid/repository/process-definitions/exact%3A1",
                                "processInstanceUrl": "http://engine.invalid/runtime/process-instances/instance-1",
                            }
                        ],
                        "total": 101,
                        "start": 100,
                        "size": 1,
                    }
                ).encode()
            )

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "fixture", "fixture"
        )
        result = adapter.tasks("instance-1", str(uuid4()), offset=100)
        assert result.error is None and result.total == 101
        (record,) = result.records
        assert record.node_id == "review" and record.definition_id == "exact:1"
        assert record.instance_id == "instance-1"
        assert queries == [
            {"processInstanceId": ["instance-1"], "size": ["100"], "start": ["100"]}
        ]
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_reconciliation_uses_exact_keys_and_preserves_provider_business_key() -> None:
    import json
    from urllib.parse import parse_qs, urlsplit

    queries: list[tuple[str, dict[str, list[str]]]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            queries.append((parsed.path, parse_qs(parsed.query)))
            row = {
                "id": "process-1",
                "processDefinitionId": "definition:1:2",
                "businessKey": "platform-instance",
                "endTime": "2026-09-23T00:00:00Z",
            }
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"data": [row], "total": 1}).encode())

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "fixture", "fixture"
        )
        result = adapter.find_instances(
            "definition:1:2", "platform-instance", str(uuid4())
        )
        assert (
            result.error is None
            and result.records[0].business_key == "platform-instance"
        )
        assert result.records[0].ended is True
        assert queries == [
            (
                "/history/historic-process-instances",
                {
                    "processDefinitionId": ["definition:1:2"],
                    "businessKey": ["platform-instance"],
                    "size": ["2"],
                    "start": ["0"],
                },
            )
        ]
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_deploy_failure_preserves_trace_and_does_not_blindly_retry() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{listener.getsockname()[1]}/service",
            "fixture",
            "fixture",
        )
        trace = str(uuid4())
        # Close the selected loopback port: a bound non-listening socket times out on macOS.
        listener.close()
        result = adapter.deploy("<definitions/>", trace)
    assert result.trace_id == trace
    assert result.error is not None and result.error.code == "engine_unavailable"
    assert result.error.outcome_unknown is True


def test_unavailable_engine_returns_safe_correlated_failure() -> None:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        # Select a temporary loopback port without requiring an external service.
        adapter: WorkflowEnginePort = WorkflowEngineAdapter(
            f"http://127.0.0.1:{port}/flowable-rest/service",
            "fixture-user",
            "fixture-secret",
            timeout=5.0,
        )
        trace = str(uuid4())
        # A bound non-listening socket may discard connects on macOS; a closed port refuses.
        listener.close()
        result = adapter.health(trace)
    assert result.error is not None
    assert result.error.code == "engine_unavailable"
    assert result.trace_id == trace
    assert result.error.outcome_unknown is False
    assert "fixture-secret" not in repr(result)
    assert "Traceback" not in repr(result)


@pytest.mark.parametrize(
    "status,body,expected",
    [
        (200, b'{"version":"8.0.0.0"}', None),
        (401, b"private-engine-stack fixture-secret", "engine_denied"),
        (500, b"private-engine-stack fixture-secret", "engine_http_error"),
        (200, b'{"version":null}', "invalid_engine_response"),
        (200, b"not-json", "invalid_engine_response"),
        (0, b"malformed-http\r\n", "invalid_engine_response"),
    ],
)
def test_health_maps_external_http_without_leaking_provider_errors(
    status: int, body: bytes, expected: str | None
) -> None:
    traces: list[str | None] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            traces.append(self.headers.get("X-Correlation-ID"))
            if status == 0:
                self.connection.sendall(body)
                self.close_connection = True
                return
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}/service",
            "fixture-user",
            "fixture-secret",
        )
        trace = str(uuid4())
        result = adapter.health(trace)
        assert result.trace_id == trace and traces == [trace]
        if expected is None:
            assert result.error is None and result.engine_version == "8.0.0.0"
        else:
            assert result.error is not None and result.error.code == expected
        assert "private-engine-stack" not in repr(result)
        assert "fixture-secret" not in repr(result)
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_stalled_http_response_returns_correlated_timeout() -> None:
    release = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            release.wait(2)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}/service",
            "fixture",
            "fixture",
            timeout=0.1,
        )
        trace = str(uuid4())
        result = adapter.health(trace)
        assert result.trace_id == trace
        assert result.error is not None and result.error.code == "engine_timeout"
        assert result.error.outcome_unknown is False
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_successful_task_completion_accepts_empty_200_response() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}/service", "fixture", "fixture"
        )
        trace = str(uuid4())
        result = adapter.complete("existing-task", trace)
        assert result.error is None
        assert result.trace_id == trace
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)
