"""In-container integration check (run inside the platform container, no network, no model fee).

Runs one agent-session turn through /usr/local/bin/abp-sandbox-exec -> dsh-sandbox with a canned model
response and asserts the turn completes; run `docker compose exec -T platform python -I -B - < tools/deploy/sandbox_integration.py`."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path[:0] = ["/opt/abp/app"]
os.environ.setdefault("PLATFORM_SANDBOX_EXEC", "/usr/local/bin/abp-sandbox-exec")

from agent_platform_api.agent.agent_session_host import (
    AgentSessionArtifact,
    AgentSessionHost,
)


def chunked(text: str) -> dict[str, object]:
    events = [
        {
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": text},
                    "finish_reason": None,
                }
            ]
        },
        {"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]},
        {
            "choices": [],
            "usage": {"prompt_tokens": 20, "completion_tokens": 4, "total_tokens": 24},
        },
    ]
    body = (
        "".join("data: " + json.dumps(e) + "\n\n" for e in events) + "data: [DONE]\n\n"
    )
    return {"status": 200, "chunks": [body]}


def main() -> int:
    manifest = Path(
        os.environ.get(
            "AGENT_SESSION_ARTIFACT", "/run/abp/secrets/agent-session-manifest.json"
        )
    )
    host = AgentSessionHost(AgentSessionArtifact.from_manifest(manifest))
    seen: list[dict[str, object]] = []

    def http(frame: dict[str, object]) -> dict[str, object]:
        seen.append(json.loads(str(frame["body"])))
        return chunked("你好，这是一个固定的测试回复")

    result = host.run_turn(
        {
            "session_id": "s",
            "model": "synthetic",
            "system": "sys",
            "tools": [],
            "seed": [],
            "transcript": [],
            "text": "你好",
        },
        on_http=http,
        on_tool=lambda f: {"result": {}},
        cancelled=lambda: False,
        timeout_seconds=60,
    )
    assert result["steps"] == 1 and result["end"]["type"] == "turn_end", result
    assert len(seen) == 1
    print("agent session turn through the sandbox: ok", result["steps"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
