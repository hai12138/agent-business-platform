import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from tools.release import build_bundle as bb
from tools.release import build_context as bc


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "t@example.test")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "package.json").write_text("{}\n")
    (tmp_path / "apps/web").mkdir(parents=True)
    (tmp_path / "apps/web/index.html").write_bytes(b"line1\r\nline2\r\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_archive_extracts_committed_bytes_without_line_ending_conversion(
    repo: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    bc.archive(repo, "HEAD", ("package.json", "apps/web"), out)
    assert (out / "apps/web/index.html").read_bytes() == b"line1\r\nline2\r\n"
    assert (out / "package.json").read_text() == "{}\n"


def test_a_modified_packaged_path_is_refused_for_releases(repo: Path) -> None:
    bc.check_clean(repo)
    (repo / "package.json").write_text("{ }\n")
    with pytest.raises(bc.ContextError, match="uncommitted"):
        bc.check_clean(repo)


def make_artifacts(out: Path, tweak: str | None = None) -> None:
    gateway = out / "artifacts/gateway"
    (gateway / "runtime").mkdir(parents=True)
    files = {"gateway.mjs": b"g", "runtime/worker.mjs": b"w"}
    for name, data in files.items():
        (gateway / name).write_bytes(data)
    (gateway / "contents.sha256.json").write_text(
        json.dumps({n: hashlib.sha256(d).hexdigest() for n, d in files.items()})
    )
    entries = []
    for name, relative in bc.LOCKED.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(name.encode())
        entries.append(
            {"name": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        )
    (out / "artifacts.lock.json").write_text(json.dumps({"artifacts": entries}))
    if tweak == "missing":
        (gateway / "runtime/worker.mjs").unlink()
    if tweak == "changed":
        (gateway / "runtime/worker.mjs").write_bytes(b"x")


def test_every_locked_artifact_and_every_gateway_file_must_match(
    tmp_path: Path,
) -> None:
    make_artifacts(tmp_path)
    bc.verify_artifacts(tmp_path)
    for tweak, message in (("missing", "missing"), ("changed", "differs")):
        broken = tmp_path / tweak
        make_artifacts(broken, tweak)
        with pytest.raises(bc.ContextError, match=message):
            bc.verify_artifacts(broken)


def test_local_source_is_head_when_clean_and_a_stash_commit_when_modified(
    repo: Path,
) -> None:
    assert bb.local_source(repo) == ("HEAD", False)
    (repo / "package.json").write_text('{"a": 1}\n')
    ref, modified = bb.local_source(repo)
    assert modified and ref != "HEAD"
    assert git(repo, "show", f"{ref}:package.json") == '{"a": 1}\n'
    assert git(repo, "stash", "list") == ""
    assert (repo / "package.json").read_text() == '{"a": 1}\n'


def test_only_older_local_images_are_pruned(monkeypatch: pytest.MonkeyPatch) -> None:
    listing = (
        "\n".join(
            f"abp-platform:0.0.0-local.{stamp}-arm64"
            for stamp in ("20260101000000", "20260102000000", "20260103000000")
        )
        + "\nabp-platform:1.0.5-arm64\npostgres:16\nabp-edge:0.0.0-local.20260101000000-arm64"
    )
    monkeypatch.setattr(bb, "run", lambda *a, **k: listing)
    removed: list[str] = []
    monkeypatch.setattr(
        bb.subprocess, "run", lambda command, **k: removed.append(command[-1]) or None
    )
    gone = bb.prune_local_images("0.0.0-local.20260104000000")
    assert sorted(gone) == [
        "abp-edge:0.0.0-local.20260101000000-arm64",
        "abp-platform:0.0.0-local.20260101000000-arm64",
        "abp-platform:0.0.0-local.20260102000000-arm64",
    ]
    assert removed == gone or sorted(removed) == sorted(gone)


def test_ragflow_scripts_are_executable_whatever_the_checkout_gave(tmp_path: Path) -> None:
    root, out = tmp_path / "repo", tmp_path / "out"
    (root / "infra/deploy/ragflow").mkdir(parents=True)
    script = root / "infra/deploy/ragflow/entrypoint.sh"
    script.write_text("#!/bin/sh\n")
    script.chmod(0o644)
    (root / "infra/deploy/ragflow/init.sql").write_text("x")
    out.mkdir()
    bb.copy_ragflow(root, out)
    assert (out / "ragflow/entrypoint.sh").stat().st_mode & 0o111 == 0o111
