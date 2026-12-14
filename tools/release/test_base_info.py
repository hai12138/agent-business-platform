"""Patches built from a server base descriptor decide exactly like patches built from the base tar."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

from tools.release import build_bundle as bb
from tools.release import test_build_bundle as fixtures

ROOT = bb.ROOT


def build_patch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, **base: Path
) -> Path:
    monkeypatch.setattr(bb, "run", fixtures.patch_fake_run([], "arm64", {"platform"}))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    monkeypatch.setattr(
        bb.build_context, "make_context", lambda root, out, **_: out.mkdir(parents=True)
    )
    monkeypatch.setattr(bb, "smoke_platform", lambda *a: None)
    out = tmp_path / name
    out.mkdir()
    target = bb.build(bb.ROOT, "arm64", "patch", "1.0.1", out, "HEAD", **base)
    extracted = tmp_path / ("x-" + name)
    with tarfile.open(target) as archive:
        archive.extractall(extracted, filter="data")
    return extracted


def decisions(extracted: Path) -> tuple[str, str, list[dict[str, object]]]:
    manifest = json.loads((extracted / "manifest.json").read_text())
    rows = [
        {
            k: v
            for k, v in row.items()
            if k in ("name", "unchanged", "included", "diff_ids")
        }
        for row in manifest["images"]
    ]
    return (
        (extracted / "patch/patch.list").read_text(),
        (extracted / "images.env").read_text(),
        rows,
    )


def test_a_descriptor_of_the_base_tar_builds_the_same_patch_as_the_tar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "abp-full-1.0.0-arm64.tar"
    fixtures.full_bundle(base, "arm64")
    descriptor = tmp_path / "base-info.json"
    descriptor.write_text(json.dumps(bb.describe_bundle(base)))
    from_tar = build_patch(tmp_path, monkeypatch, "tar", base_bundle=base)
    from_info = build_patch(tmp_path, monkeypatch, "info", base_info=descriptor)
    assert decisions(from_info) == decisions(from_tar)
    assert {p.name for p in (from_info / "patch").iterdir()} == {
        p.name for p in (from_tar / "patch").iterdir()
    }
    for name in ("platform.patch.tar",):
        assert (from_info / "patch" / name).read_bytes() == (
            from_tar / "patch" / name
        ).read_bytes()


def test_the_base_version_of_an_installed_patch_release_is_its_own_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "abp-full-1.0.0-arm64.tar"
    fixtures.full_bundle(base, "arm64")
    document = bb.describe_bundle(base)
    document["env"].update(
        ABP_KIND="patch", ABP_VERSION="1.0.5", ABP_BASE_VERSION="1.0.0"
    )
    document["version"], document["kind"], document["base_version"] = (
        "1.0.5",
        "patch",
        "1.0.0",
    )
    descriptor = tmp_path / "installed.json"
    descriptor.write_text(json.dumps(document))
    extracted = build_patch(tmp_path, monkeypatch, "installed", base_info=descriptor)
    env = (extracted / "images.env").read_text()
    assert "ABP_BASE_VERSION=1.0.0" in env and "ABP_KIND=patch" in env


def facts(tmp_path: Path, mutate) -> Path:  # type: ignore[no-untyped-def]
    base = tmp_path / "abp-full-1.0.0-arm64.tar"
    if not base.exists():
        fixtures.full_bundle(base, "arm64")
    document = bb.describe_bundle(base)
    mutate(document)
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(document))
    return path


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.update(schema="other"), "abp-base-info/1"),
        (lambda d: d["env"].update(ABP_ARCH="amd64"), "expected arm64"),
        (lambda d: d["env"].update(ABP_KIND="app"), "full or patch"),
        (
            lambda d: d["env"].update(ABP_POSTGRES_IMAGE="abp-ext/postgres:other"),
            "third-party images changed",
        ),
        (lambda d: d["env"].pop("ABP_POSTGRES_LAYERS"), "no layer fingerprints"),
        (
            lambda d: d["images"]["edge"].update(diff_ids=["x"]),
            "valid layer list for edge",
        ),
        (lambda d: d["images"].pop("platform"), "valid layer list for platform"),
    ],
)
def test_a_descriptor_that_does_not_fit_is_refused(
    tmp_path: Path, mutate, message: str
) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(bb.BundleError, match=message):
        bb.base_facts_from_descriptor(facts(tmp_path, mutate), "arm64", ROOT)


def test_the_patch_may_not_reuse_the_installed_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "abp-full-1.0.0-arm64.tar"
    fixtures.full_bundle(base, "arm64")
    descriptor = tmp_path / "info.json"
    descriptor.write_text(json.dumps(bb.describe_bundle(base)))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    out = tmp_path / "o"
    out.mkdir()
    with pytest.raises(bb.BundleError, match="equals the base version"):
        bb.build(bb.ROOT, "arm64", "patch", "1.0.0", out, "HEAD", base_info=descriptor)
    with pytest.raises(bb.BundleError, match="either"):
        bb.build(bb.ROOT, "arm64", "patch", "1.0.1", out, "HEAD", base, descriptor)


def test_the_server_script_and_abp_print_the_same_valid_descriptor(
    tmp_path: Path,
) -> None:
    home = tmp_path / "abp"
    release = home / "releases/1.1.1"
    release.mkdir(parents=True)
    env = [
        "ABP_VERSION=1.1.1",
        "ABP_COMMIT=abc",
        "ABP_ARCH=arm64",
        "ABP_KIND=patch",
        "ABP_BASE_VERSION=1.0.5",
        "ABP_PLATFORM_IMAGE=abp-platform:1.1.1-arm64",
        "ABP_EDGE_IMAGE=abp-edge:1.1.1-arm64",
        "ABP_BROWSER_SANDBOX_IMAGE=abp-browser-sandbox:1.1.1-arm64",
        "ABP_POSTGRES_IMAGE=abp-ext/postgres:16-arm64",
        "ABP_POSTGRES_ID=sha256:" + "a" * 64,
        "ABP_POSTGRES_LAYERS=" + "b" * 64,
    ]
    (release / "images.env").write_text("\n".join(env) + "\n")
    (home / "current").symlink_to("releases/1.1.1")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "docker"
    stub.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        "  *abp-platform*) echo 'sha256:"
        + "1" * 64
        + '|["sha256:'
        + "2" * 64
        + '","sha256:'
        + "3" * 64
        + "\"]' ;;\n"
        "  *abp-edge*) echo 'sha256:" + "4" * 64 + '|["sha256:' + "5" * 64 + "\"]' ;;\n"
        "  *) echo 'sha256:" + "6" * 64 + '|["sha256:' + "7" * 64 + "\"]' ;;\n"
        "esac\n"
    )
    stub.chmod(stub.stat().st_mode | stat.S_IXUSR)
    environment = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "ABP_HOME": str(home),
    }
    script = subprocess.run(
        ["sh", str(ROOT / "tools/release/base_info.sh")],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    inline = subprocess.run(
        ["sh", str(ROOT / "infra/deploy/abp"), "base-info"],
        env=environment,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert script == inline
    document = json.loads(script)
    assert (
        document["schema"] == "abp-base-info/1" and document["base_version"] == "1.0.5"
    )
    assert (
        document["env"]["ABP_POSTGRES_LAYERS"] == "b" * 64
        and document["env"]["ABP_KIND"] == "patch"
    )
    assert document["images"]["platform"]["diff_ids"] == [
        "sha256:" + "2" * 64,
        "sha256:" + "3" * 64,
    ]
    assert document["images"]["edge"]["config_digest"] == "sha256:" + "4" * 64
    for secret in ("password", "secret", "token"):
        assert secret not in script.lower()
