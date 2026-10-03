"""Explicit approved Linux target gate; original Windows pin remains independently tested."""

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path


def test_linux_target_rebuild_and_closed_install(tmp_path: Path) -> None:
    gate = Path(__file__).resolve().parent
    pin = json.loads((gate / "artifact.lock.json").read_bytes())
    artifacts = []
    for name in ("first", "second"):
        result = subprocess.run(
            [sys.executable, str(gate / "build.py"), "--source", os.environ["DSH_GATE_SOURCE"],
             "--tools", os.environ["DSH_LINUX_TOOLS"], "--output", str(tmp_path / name)],
            capture_output=True, text=True, timeout=120, check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        receipt = json.loads(result.stdout)
        assert receipt["sha256"] == pin["sha256"]
        assert receipt["payload_sha256"] == pin["payload_sha256"]
        artifact = tmp_path / name / receipt["artifact"]
        data = artifact.read_bytes()
        assert hashlib.sha256(data).hexdigest() == receipt["sha256"]
        artifacts.append(data)
        with zipfile.ZipFile(artifact) as archive:
            provenance = json.loads(archive.read("provenance.json"))
            assert provenance["target_platform"] == "linux-x64"
            assert provenance["bundle_platform"] == "linux-x64"
            assert provenance["core_clean"] is True
            assert provenance["runtime"] == "node@24.13.0"
            assert provenance["source_commit"] == "ddefc45fbc7f8e46dd73185e68295696d1297887"
            assert provenance["runtime_external_packages"] == []
            assert archive.read("licenses/DSH-LICENSE").startswith(b"MIT License")
            assert b"process.platform !== 'linux'" in archive.read("gateway.mjs")
            assert receipt["payload_sha256"] == hashlib.sha256(
                archive.read("contents.sha256.json")
            ).hexdigest()
        installed = tmp_path / (name + "-installed")
        command = [sys.executable, str(gate.parent.parent / "install.py"), "--artifact",
                   str(artifact), "--sha256", receipt["sha256"], "--output", str(installed)]
        accepted = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
        assert accepted.returncode == 0, accepted.stderr
        assert (installed / "gateway-runtime.mjs").is_file()
        wrong_platform = subprocess.run(
            ["node", str(installed / "gateway.mjs")], capture_output=True, text=True, timeout=10,
            check=False,
        )
        assert wrong_platform.returncode != 0
        assert "linux_target_runtime_mismatch" in wrong_platform.stderr
    assert artifacts[0] == artifacts[1]
