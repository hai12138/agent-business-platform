"""Public wait/resume adapter seam; HTTP fixture is not real engine acceptance."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from workflow_adapter import WorkflowEngineAdapter


def test_wait_occurrence_and_resume_use_public_exact_execution_and_atomic_marker() -> None:
    requests: list[tuple[str, str, object]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            requests.append(("GET", self.path, None))
            record = {
                "id": "occurrence-1",
                "activityId": "effect",
                "activityType": "receiveTask",
                "executionId": "execution:1",
                "processInstanceId": "process:1",
                "processDefinitionId": "definition:1",
                "endTime": None,
            }
            body = json.dumps({"data": [record], "total": 1}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_PUT(self) -> None:
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(("PUT", self.path, payload))
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        adapter = WorkflowEngineAdapter(
            f"http://127.0.0.1:{server.server_port}", "fixture", "fixture"
        )
        result = adapter.waiting_activities("process:1", "trace")
        assert result.error is None and result.total == 1
        occurrence = result.records[0]
        assert occurrence.id == "occurrence-1" and occurrence.execution_id == "execution:1"
        assert occurrence.node_id == "effect" and occurrence.ended is False
        resumed = adapter.resume_execution(
            "execution:1", "platform_capability_marker", "command-1", "trace"
        )
        assert resumed.error is None
        assert requests[1] == (
            "PUT",
            "/runtime/executions/execution%3A1",
            {
                "action": "signal",
                "variables": [
                    {
                        "name": "platform_capability_marker",
                        "type": "string",
                        "value": "command-1",
                    }
                ],
            },
        )
        query = parse_qs(urlsplit(requests[0][1]).query)
        assert query["processInstanceId"] == ["process:1"]
        assert query["finished"] == ["false"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
