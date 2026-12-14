"""Startup smoke test of the platform image (run by the release build; offline).

    docker run --rm --network none --entrypoint python <image> /opt/abp/app/tools/deploy/smoke_image.py

Checks: the gateway artifact against its own contents manifest; the gateway process starts the way
`tools/local_runtime/serve.py start_gateway` starts it and prints its port line; the platform package
and LiteLLM import offline.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

GATEWAY = Path(os.environ.get("ABP_GATEWAY_DIR", "/opt/abp/artifacts/gateway"))
NODE = os.environ.get("ABP_NODE", "/usr/local/bin/node")


def check_manifest() -> str:
    listed = json.loads((GATEWAY / "contents.sha256.json").read_text())
    for name, digest in listed.items():
        path = GATEWAY / name
        if not path.is_file():
            raise SystemExit(f"gateway artifact file missing: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"gateway artifact file differs: {name}")
    return f"gateway contents ok ({len(listed)} files)"


def start_gateway() -> str:
    with tempfile.TemporaryDirectory() as temporary:
        run = Path(temporary)
        configuration = run / "gateway.json"
        configuration.write_text(
            json.dumps(
                {
                    "bindings": [],
                    "platform_callback_url": "http://127.0.0.1:9/internal/agent-invocations/execute",
                    "callback_timeout_ms": 25000,
                }
            )
        )
        process = subprocess.Popen(
            [NODE, str(GATEWAY / "gateway.mjs"), "0", str(configuration), str(run / "state")],
            cwd=run,
            env={
                "DSH_GATEWAY_CONTEXT_KEY": "11" * 32,
                "DSH_PLATFORM_FORWARD_KEY": "22" * 32,
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 10
            line = ""
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise SystemExit(f"gateway exited early (code {process.returncode})")
                line = process.stdout.readline() if process.stdout else ""
                if line:
                    break
            port = json.loads(line)["port"]
            return f"gateway started on port {port}"
        finally:
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()


def check_imports() -> str:
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    import agent_platform_api.main  # noqa: F401
    import litellm
    from agent_platform_api.provider_execution import gateway

    gateway.litellm.completion  # noqa: B018 - forces the lazy import
    return f"imports ok (litellm {litellm.__name__})"


def main() -> int:
    for step in (check_manifest, start_gateway, check_imports):
        print(step(), flush=True)
    print("smoke ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
