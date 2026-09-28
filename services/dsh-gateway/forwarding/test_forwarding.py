"""Public offline build/install and HTTP/DSH boundary gate; no PostgreSQL fixture."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_offline_forwarding_artifact_and_public_http_boundaries() -> None:
    source = os.environ.get("DSH_GATE_SOURCE")
    tools = os.environ.get("DSH_GATE_TOOLS")
    if not source or not tools:
        pytest.fail("DSH_GATE_SOURCE and DSH_GATE_TOOLS required: no skipped forwarding gate")
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("run_tests.py")),
            "--source",
            source,
            "--tools",
            tools,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
