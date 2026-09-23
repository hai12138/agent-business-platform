"""Gate checks use the build CLI and independently extracted artifact only."""

import hashlib
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

GATE = Path(__file__).parent


def test_two_builds_are_identical_and_carry_verified_provenance(tmp_path: Path) -> None:
    source = os.environ.get("DSH_GATE_SOURCE")
    if not source:
        pytest.fail("DSH_GATE_SOURCE must name the frozen source for the required artifact gate")
    archives = []
    for name in ("first", "different-directory"):
        output = tmp_path / name
        result = subprocess.run(
            [
                sys.executable,
                str(GATE / "build.py"),
                "--source",
                source,
                "--output",
                str(output),
                "--tools",
                os.environ["DSH_GATE_TOOLS"],
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        record = json.loads(result.stdout)
        artifact = output / record["artifact"]
        assert hashlib.sha256(artifact.read_bytes()).hexdigest() == record["sha256"]
        pin = json.loads((GATE / "artifact.lock.json").read_bytes())
        assert record["sha256"] == pin["sha256"], "artifact drift requires explicit new provenance"
        archives.append(artifact.read_bytes())
        with zipfile.ZipFile(artifact) as archive:
            assert "gateway.mjs" in archive.namelist()
            assert "runtime/worker.mjs" in archive.namelist()
            assert not any(
                "node_modules" in value or value.endswith(".ts") for value in archive.namelist()
            )
            provenance = json.loads(archive.read("provenance.json"))
            assert provenance["source_commit"] == "ddefc45fbc7f8e46dd73185e68295696d1297887"
            assert provenance["source_tag"] == "dsh-v0.1.6-alpha.2"
            assert provenance["core_clean"] is True
            assert provenance["runtime"] == "node@24.13.0"
            assert archive.read("licenses/DSH-LICENSE").startswith(b"MIT License")
            assert provenance["runtime_dependencies"]
    assert archives[0] == archives[1]


def test_install_rejects_wrong_hash_and_tampered_archive_before_extract(
    artifact_directory: Path,
    tmp_path: Path,
) -> None:
    artifact = next((artifact_directory.parent / "build").glob("*.zip"))
    target = tmp_path / "rejected"
    result = subprocess.run(
        [
            sys.executable,
            str(GATE / "install.py"),
            "--artifact",
            str(artifact),
            "--sha256",
            "0" * 64,
            "--output",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0 and "artifact_sha256_mismatch" in result.stderr
    assert not target.exists()
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    installed = tmp_path / "offline-install"
    accepted = subprocess.run(
        [
            sys.executable,
            str(GATE / "install.py"),
            "--artifact",
            str(artifact),
            "--sha256",
            digest,
            "--output",
            str(installed),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert accepted.returncode == 0, accepted.stderr
    assert (installed / "gateway.mjs").read_bytes() == (
        artifact_directory / "gateway.mjs"
    ).read_bytes()
    tampered = tmp_path / "tampered.zip"
    with (
        zipfile.ZipFile(artifact) as original,
        zipfile.ZipFile(tampered, "w") as changed,
    ):
        for info in original.infolist():
            data = original.read(info.filename)
            changed.writestr(info, data + b"\n" if info.filename == "gateway.mjs" else data)
    changed_digest = hashlib.sha256(tampered.read_bytes()).hexdigest()
    rejected = subprocess.run(
        [
            sys.executable,
            str(GATE / "install.py"),
            "--artifact",
            str(tampered),
            "--sha256",
            changed_digest,
            "--output",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert rejected.returncode != 0 and "artifact_contents_mismatch" in rejected.stderr
    assert not target.exists()
