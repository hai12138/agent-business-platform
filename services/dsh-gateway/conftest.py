import json
import os
import secrets
import subprocess
import sys
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def artifact_directory(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("dsh-standalone")
    source = os.environ.get("DSH_GATE_SOURCE")
    if not source:
        pytest.fail("DSH_GATE_SOURCE required: no skipped artifact gate")
    built = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("build.py")),
            "--source",
            source,
            "--tools",
            os.environ["DSH_GATE_TOOLS"],
            "--output",
            str(root / "build"),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )
    archive = root / "build" / json.loads(built.stdout)["artifact"]
    target = root / "installed"
    with zipfile.ZipFile(archive) as package:
        package.extractall(target)
    return target


def launch_gateway(
    artifact_directory: Path, tmp_path: Path, bindings: list[dict[str, str]]
) -> Iterator[tuple[str, bytes]]:
    key = secrets.token_bytes(32)
    config = tmp_path / "bindings.json"
    config.write_text(json.dumps({"bindings": bindings}), encoding="utf-8")
    process = subprocess.Popen(
        [
            "node",
            str(artifact_directory / "gateway.mjs"),
            "0",
            str(config),
            str(tmp_path / "execution-state"),
        ],
        cwd=tmp_path,
        env={**os.environ, "DSH_GATEWAY_CONTEXT_KEY": key.hex(), "NODE_PATH": ""},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        ready = json.loads(process.stdout.readline())
        yield f"http://127.0.0.1:{ready['port']}", key
    finally:
        process.terminate()
        process.communicate(timeout=10)


@pytest.fixture
def gateway(artifact_directory: Path, tmp_path: Path) -> Iterator[tuple[str, bytes]]:
    yield from launch_gateway(
        artifact_directory,
        tmp_path,
        [
            {
                "capability_id": "gate.query",
                "capability_version": "1",
                "mode": "query",
                "tool": "conformance_query",
            },
            {
                "capability_id": "gate.action",
                "capability_version": "1",
                "mode": "action",
                "tool": "conformance_action",
            },
        ],
    )


@pytest.fixture
def gateway_factory(artifact_directory: Path, tmp_path: Path) -> Iterator[Callable]:
    running = []

    def start(bindings: list[dict[str, str]]) -> tuple[str, bytes]:
        directory = tmp_path / str(len(running))
        directory.mkdir()
        generator = launch_gateway(artifact_directory, directory, bindings)
        running.append(generator)
        return next(generator)

    yield start
    for generator in running:
        generator.close()
