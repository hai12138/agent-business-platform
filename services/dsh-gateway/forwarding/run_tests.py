"""Run the public forwarding tests using verified, existing offline DSH build inputs."""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run(source: Path, tools: Path) -> None:
    root = Path(__file__).resolve().parent
    gate = root.parent
    spec = importlib.util.spec_from_file_location(
        "gateway_tools", gate / "bootstrap_build_tools.py"
    )
    assert spec is not None and spec.loader is not None
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    lock = json.loads((gate / "artifact.lock.json").read_text())

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", "-C", str(source), *args], timeout=30)

    assert git("rev-parse", "HEAD").decode().strip() == lock["source_commit"]
    assert (
        git("rev-parse", lock["source_tag"] + "^{commit}").decode().strip() == lock["source_commit"]
    )
    assert git("remote", "get-url", "origin").decode().strip() == lock["source_url"]
    assert not git("status", "--porcelain")
    hashes = verifier.verify_tools(tools)
    assert hashes == {item["archive"]: item["sha256"] for item in lock["build_tools"]}
    with tempfile.TemporaryDirectory(prefix="dsh-forwarding-test-") as output:
        subprocess.run(
            ["node", str(root / "bundle_test_worker.mjs"), str(source), output, str(tools)],
            check=True,
            timeout=60,
        )
        # DSH public llm attribution reads the original ../package.json.
        (Path(output) / "package.json").write_bytes(
            git("show", "HEAD:packages/llm/llm/package.json")
        )
        # Keep the worker adjacent to the public package metadata as expected by DSH attribution.
        (Path(output) / "runtime/package.json").write_bytes(
            git("show", "HEAD:packages/llm/llm/package.json")
        )
        environment = dict(
            os.environ, DSH_FORWARD_WORKER=str(Path(output) / "runtime/src/worker.mjs")
        )
        built = subprocess.run(
            [
                sys.executable,
                str(root / "build.py"),
                "--source",
                str(source),
                "--tools",
                str(tools),
                "--output",
                str(Path(output) / "build"),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        receipt = json.loads(built.stdout)
        recorded = json.loads((root / "artifact.lock.json").read_text())
        assert receipt["sha256"] == recorded["sha256"]
        assert receipt["payload_sha256"] == recorded["payload_sha256"]
        rebuilt = subprocess.run(
            [
                sys.executable,
                str(root / "build.py"),
                "--source",
                str(source),
                "--tools",
                str(tools),
                "--output",
                str(Path(output) / "rebuild"),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        second = json.loads(rebuilt.stdout)
        assert second["sha256"] == receipt["sha256"]
        assert (Path(output) / "build" / receipt["artifact"]).read_bytes() == (
            Path(output) / "rebuild" / second["artifact"]
        ).read_bytes()
        subprocess.run(
            [
                sys.executable,
                str(gate / "install.py"),
                "--artifact",
                str(Path(output) / "build" / receipt["artifact"]),
                "--sha256",
                receipt["sha256"],
                "--output",
                str(Path(output) / "installed"),
            ],
            check=True,
            timeout=30,
        )
        environment["DSH_FORWARD_GATEWAY"] = str(Path(output) / "installed/gateway.mjs")
        subprocess.run(
            [
                "node",
                "--test",
                str(root / "test_transport.mjs"),
                str(root / "test_executor.mjs"),
                str(root / "test_gateway.mjs"),
                str(Path(output) / "runtime/test_tools.mjs"),
            ],
            env=environment,
            check=True,
            timeout=60,
        )
    assert not git("status", "--porcelain")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--tools", type=Path, required=True)
    args = parser.parse_args()
    run(args.source.resolve(), args.tools.resolve())
