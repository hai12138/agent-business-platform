"""build_bundle: manifest, dirty-tree refusal and a full build against a fake docker."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

import pytest

from tools.release import build_bundle as bb


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def test_dirty_packaged_path_is_refused_but_untracked_and_other_paths_are_not(
    tmp_path: Path,
) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.test")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations" / "0001.up.sql").write_text("select 1;")
    (tmp_path / "notes.txt").write_text("a")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    bb.check_clean(tmp_path)
    (tmp_path / "notes.txt").write_text("changed")  # not packaged
    (tmp_path / "migrations" / "new.sql").write_text("x")  # untracked
    bb.check_clean(tmp_path)
    (tmp_path / "migrations" / "0001.up.sql").write_text("select 2;")
    with pytest.raises(bb.BundleError, match="uncommitted changes"):
        bb.check_clean(tmp_path)


def test_manifest_and_images_env_carry_version_arch_kind_and_hashes() -> None:
    manifest = bb.build_manifest(
        version="0.1.0", commit="abc", arch="arm64", kind="full",
        images=[{"name": "edge", "ref": "abp-edge:0.1.0", "id": "sha256:1", "arch": "arm64"}],
        files={"b": "2", "a": "1"}, chain=[{"path": "m", "sha256": "x"}], created="2026-12-09T00:00:00Z",
    )  # fmt: skip
    assert manifest["schema"] == bb.SCHEMA and list(manifest["files"]) == ["a", "b"]
    text = bb.images_env(
        "0.1.0",
        "abc",
        "arm64",
        "full",
        {"ABP_POSTGRES_IMAGE": ("abp-ext/postgres:16-arm64", "sha256:9")},
    )
    assert (
        "ABP_VERSION=0.1.0" in text
        and "ABP_POSTGRES_IMAGE=abp-ext/postgres:16-arm64" in text
        and "ABP_POSTGRES_ID=sha256:9" in text
    )


def test_third_party_refs_use_the_per_arch_digest_of_the_lock() -> None:
    refs = {r["name"]: r for r in bb.third_party_refs(bb.ROOT, "amd64", "x")}
    lock = json.loads((bb.ROOT / "infra/deploy/release-images.lock.json").read_text())[
        "images"
    ]
    assert refs["keycloak"]["ref"].endswith("@" + lock["keycloak"]["linux/amd64"])
    assert refs["postgres"]["local"].endswith("-amd64")


def fake_image_tar(dest: Path, arch: str, name: str) -> None:
    config = json.dumps({"architecture": arch}).encode()
    config_name = "blobs/sha256/" + hashlib.sha256(config).hexdigest()
    manifest = json.dumps([{"Config": config_name, "RepoTags": [name]}]).encode()
    with tarfile.open(dest, "w") as tar:
        for member, data in (("manifest.json", manifest), (config_name, config)):
            info = tarfile.TarInfo(member)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def fake_run(calls: list[list[str]], arch: str):
    def run(*command: str, cwd: Path | None = None, capture: bool = False) -> str:
        command = tuple(command)
        calls.append(list(command))
        if command[0] == "git":
            return subprocess.run(
                command, cwd=cwd, check=True, text=True, capture_output=True
            ).stdout
        if list(command[:2]) == ["sh", str(bb.ROOT / "tools/release/build_context.sh")]:
            (Path(command[2]) / "x").mkdir(parents=True)
            (Path(command[2]).parent / "webctx").mkdir()
            return ""
        if list(command[:3]) == ["docker", "image", "inspect"]:
            return (
                arch + "\n"
                if "{{.Architecture}}" in command
                else "sha256:" + hashlib.sha256(command[-1].encode()).hexdigest() + "\n"
            )
        if list(command[:3]) == ["docker", "buildx", "build"]:
            spec = command[command.index("--output") + 1]
            dest = Path(spec.split("dest=")[1].split(",")[0])
            fake_image_tar(dest, arch, spec.split("name=")[1])
            return ""
        if list(command[:2]) == ["docker", "save"]:
            Path(command[3]).write_bytes(b"image:" + command[4].encode())
        return ""

    return run


@pytest.mark.parametrize("kind", ["full", "app"])
def test_build_writes_a_verifiable_bundle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(bb, "run", fake_run(calls, "arm64"))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    target = bb.build(bb.ROOT, "arm64", kind, "0.1.0", tmp_path, "HEAD")
    assert target.name == f"abp-{kind}-0.1.0-arm64.tar"
    with tarfile.open(target) as archive:
        names = set(archive.getnames())
        extracted = tmp_path / "x"
        archive.extractall(extracted, filter="data")
    assert {
        "manifest.json",
        "SHA256SUMS",
        "images.env",
        "compose.yaml",
        "abp",
        "images/platform.tar",
        "images/edge.tar",
    } <= names
    assert ("images/postgres.tar" in names) is (kind == "full")
    for line in (extracted / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        assert hashlib.sha256((extracted / name).read_bytes()).hexdigest() == digest
    manifest = json.loads((extracted / "manifest.json").read_text())
    assert (
        manifest["kind"] == kind
        and manifest["arch"] == "arm64"
        and manifest["migrations"]
    )
    assert any(
        c[:3] == ["docker", "buildx", "build"] and "linux/arm64" in c for c in calls
    )
    assert any(c[:2] == ["docker", "pull"] for c in calls) is (kind == "full")


def test_wrong_architecture_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bb, "run", fake_run([], "amd64"))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    with pytest.raises(bb.BundleError, match="expected arm64"):
        bb.build(bb.ROOT, "arm64", "app", "0.1.0", tmp_path, "HEAD")
