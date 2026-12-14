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


@pytest.fixture(autouse=True)
def smoked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    monkeypatch.setattr(bb, "smoke_platform", lambda archive, tag, arch: seen.append(tag))

    def fake_context(root: Path, out: Path, **_: object) -> Path:
        (out / "x").mkdir(parents=True)
        (out.parent / "webctx").mkdir(exist_ok=True)
        return out

    monkeypatch.setattr(bb.build_context, "make_context", fake_context)
    return seen


def test_a_failing_smoke_test_stops_the_build(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    monkeypatch.setattr(bb, "run", lambda *a, **k: "")
    monkeypatch.setattr(
        bb.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "gateway exited early"),
    )
    with pytest.raises(bb.BundleError, match="smoke test failed"):
        bb.smoke_platform(Path("x.tar"), "abp-platform:1", "arm64")


def fake_image_tar(dest: Path, arch: str, name: str) -> None:
    config = json.dumps({"architecture": arch, "rootfs": {"diff_ids": []}}).encode()
    config_name = "blobs/sha256/" + hashlib.sha256(config).hexdigest()
    manifest = json.dumps(
        [{"Config": config_name, "RepoTags": [name], "Layers": []}]
    ).encode()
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
            fake_image_tar(Path(command[3]), arch, command[4])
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
        "abp.ps1",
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


# ---- patch bundles ------------------------------------------------------------------------------


def layer_tar(label: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        data = label.encode()
        info = tarfile.TarInfo(label)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def image_archive(dest: Path, arch: str, tag: str, labels: list[str]) -> list[str]:
    """A docker-save style archive (OCI blobs, gzip layers); returns its diff ids."""
    layers = [layer_tar(label) for label in labels]
    diffs = ["sha256:" + hashlib.sha256(x).hexdigest() for x in layers]
    config = json.dumps(
        {"architecture": arch, "rootfs": {"type": "layers", "diff_ids": diffs}}
    ).encode()
    config_name = "blobs/sha256/" + hashlib.sha256(config).hexdigest()
    import gzip

    names = []
    with tarfile.open(dest, "w") as tar:
        for data in layers:
            blob = gzip.compress(data)
            name = "blobs/sha256/" + hashlib.sha256(blob).hexdigest()
            names.append(name)
            info = tarfile.TarInfo(name)
            info.size = len(blob)
            tar.addfile(info, io.BytesIO(blob))
        for member, data in (
            (config_name, config),
            (
                "manifest.json",
                json.dumps(
                    [{"Config": config_name, "RepoTags": [tag], "Layers": names}]
                ).encode(),
            ),
        ):
            info = tarfile.TarInfo(member)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return diffs


def test_a_patch_image_carries_only_the_layers_the_base_lacks(tmp_path: Path) -> None:
    base = tmp_path / "base.tar"
    new = tmp_path / "new.tar"
    old_diffs = image_archive(base, "arm64", "abp-platform:1", ["os", "deps", "code-1"])
    new_diffs = image_archive(new, "arm64", "abp-platform:2", ["os", "deps", "code-2"])
    row = bb.make_patch(
        base,
        new,
        tmp_path / "p.tar",
        name="platform",
        ref="abp-platform:2",
        arch="arm64",
    )
    assert row["unchanged"] is False and row["diff_ids"] == new_diffs
    assert row["included"] == [new_diffs[2]] and new_diffs[2] not in old_diffs
    with tarfile.open(tmp_path / "p.tar") as tar:
        names = tar.getnames()
        manifest = json.loads(tar.extractfile("manifest.json").read())  # type: ignore[union-attr]
    assert sorted(n for n in names if n.startswith("layers/")) == [
        "layers/" + new_diffs[2].removeprefix("sha256:")
    ]
    assert (
        manifest[0]["RepoTags"] == ["abp-platform:2"]
        and len(manifest[0]["Layers"]) == 3
    )
    assert (
        bb.patch_list([row])
        == f"platform\tabp-platform:2\tpatched\t{''.join(d + ',' for d in new_diffs)}\n"
    )


def test_an_unchanged_image_ships_nothing(tmp_path: Path) -> None:
    base, new = tmp_path / "base.tar", tmp_path / "new.tar"
    image_archive(base, "arm64", "abp-edge:1", ["os", "web"])
    diffs = image_archive(new, "arm64", "abp-edge:1", ["os", "web"])
    destination = tmp_path / "p.tar"
    row = bb.make_patch(
        base, new, destination, name="edge", ref="abp-edge:2", arch="arm64"
    )
    assert (
        row["unchanged"] is True and row["included"] == [] and row["diff_ids"] == diffs
    )
    assert not destination.exists()
    assert "\tunchanged\t" in bb.patch_list([row])


def full_bundle(
    path: Path, arch: str, *, third_tag: str | None = None, with_layers: bool = True
) -> dict[str, str]:
    """A minimal full bundle (images.env, manifest.json and three image archives)."""
    from tools.deploy import assemble_patch  # noqa: F401

    env = ["ABP_VERSION=1.0.0", "ABP_KIND=full", f"ABP_ARCH={arch}"]
    sources = {}
    for item in bb.third_party_refs(bb.ROOT, arch, ""):
        env += [
            f"{item['variable']}={third_tag or item['local']}",
            f"{item['variable'].removesuffix('_IMAGE')}_ID=sha256:" + "a" * 64,
        ]
        if with_layers:
            env.append(f"{item['variable'].removesuffix('_IMAGE')}_LAYERS=" + "b" * 64)
        sources[item["name"]] = item["ref"]
    manifest = {"images": [{"name": n, "source": r} for n, r in sources.items()]}
    work = path.parent / "fb"
    work.mkdir()
    with tarfile.open(path, "w") as tar:
        for member, data in (
            ("images.env", "\n".join(env) + "\n"),
            ("manifest.json", json.dumps(manifest)),
        ):
            info = tarfile.TarInfo(member)
            info.size = len(data.encode())
            tar.addfile(info, io.BytesIO(data.encode()))
        for name in bb.PATCH_IMAGES:
            archive = work / f"{name}.tar"
            image_archive(
                archive, arch, f"abp-{name}:1.0.0-{arch}", ["os", f"{name}-code-1"]
            )
            tar.add(archive, arcname=f"images/{name}.tar")
    return sources


def patch_fake_run(calls: list[list[str]], arch: str, changed: set[str]):
    inner = fake_run(calls, arch)

    def run(*command: str, cwd: Path | None = None, capture: bool = False) -> str:
        if list(command[:3]) == ["docker", "buildx", "build"]:
            calls.append(list(command))
            spec = command[command.index("--output") + 1]
            dest = Path(spec.split("dest=")[1].split(",")[0])
            name = Path(command[-1]).name
            kind = (
                "platform"
                if "platform.Dockerfile" in " ".join(command)
                else "edge"
                if "edge.Dockerfile" in " ".join(command)
                else "browser-sandbox"
            )
            image_archive(
                dest,
                arch,
                spec.split("name=")[1].split(",")[0],
                ["os", f"{kind}-code-{2 if kind in changed else 1}"],
            )
            del name
            return ""
        return inner(*command, cwd=cwd, capture=capture)

    return run


def test_a_patch_bundle_lists_changed_and_unchanged_images_and_copies_the_third_party_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "abp-full-1.0.0-arm64.tar"
    full_bundle(base, "arm64")
    calls: list[list[str]] = []
    monkeypatch.setattr(bb, "run", patch_fake_run(calls, "arm64", {"platform"}))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    out = tmp_path / "out"
    out.mkdir()
    target = bb.build(bb.ROOT, "arm64", "patch", "1.0.1", out, "HEAD", base)
    assert target.name == "abp-patch-1.0.1-arm64.tar"
    extracted = tmp_path / "x"
    with tarfile.open(target) as archive:
        names = set(archive.getnames())
        archive.extractall(extracted, filter="data")
    assert {
        "patch/platform.patch.tar",
        "patch/patch.list",
        "assemble_patch.py",
        "images.env",
    } <= names
    assert (
        "patch/edge.patch.tar" not in names
        and "patch/browser-sandbox.patch.tar" not in names
    )
    assert not any(n.startswith("images/") for n in names)
    lines = {
        line.split("\t")[0]: line.split("\t")[2]
        for line in (extracted / "patch/patch.list").read_text().splitlines()
    }
    assert lines == {
        "platform": "patched",
        "edge": "unchanged",
        "browser-sandbox": "unchanged",
    }
    env = (extracted / "images.env").read_text()
    assert (
        "ABP_KIND=patch" in env
        and "ABP_BASE_VERSION=1.0.0" in env
        and "ABP_POSTGRES_ID=sha256:" + "a" * 64 in env
    )
    for line in (extracted / "SHA256SUMS").read_text().splitlines():
        digest, member = line.split("  ", 1)
        assert hashlib.sha256((extracted / member).read_bytes()).hexdigest() == digest
    manifest = json.loads((extracted / "manifest.json").read_text())
    assert (
        manifest["kind"] == "patch"
        and {r["name"]: r["unchanged"] for r in manifest["images"]}["edge"] is True
    )
    assert all(
        "SOURCE_DATE_EPOCH=" + bb.SOURCE_DATE_EPOCH in c
        and any("rewrite-timestamp=true" in a for a in c)
        for c in calls
        if c[:3] == ["docker", "buildx", "build"]
    )


def test_the_layer_fingerprint_is_the_text_abp_hashes(tmp_path: Path) -> None:
    diffs = ["sha256:" + "1" * 64, "sha256:" + "2" * 64]
    text = "".join(d + "," for d in diffs)
    shell = subprocess.run(
        ["sh", "-c", "printf '%s' \"$1\" | shasum -a 256 | cut -d' ' -f1", "x", text],
        check=True, capture_output=True, text=True,
    ).stdout.strip()  # fmt: skip
    assert bb.layers_fingerprint(diffs) == shell
    assert (
        "{{range .RootFS.Layers}}{{.}},{{end}}"
        in (bb.ROOT / "infra/deploy/abp").read_text()
    )


def test_a_full_bundle_records_layer_fingerprints_of_its_saved_third_party_images(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bb, "run", fake_run([], "arm64"))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    target = bb.build(bb.ROOT, "arm64", "full", "0.1.0", tmp_path, "HEAD")
    with tarfile.open(target) as archive:
        env = archive.extractfile("images.env").read().decode()  # type: ignore[union-attr]
    empty = bb.layers_fingerprint([])
    assert f"ABP_POSTGRES_LAYERS={empty}" in env and "ABP_KVROCKS_LAYERS=" in env


def test_a_base_bundle_without_fingerprints_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "old.tar"
    full_bundle(base, "arm64", with_layers=False)
    with pytest.raises(bb.BundleError, match="layer fingerprints"):
        bb.base_bundle_info(base, "arm64", bb.ROOT)


def test_a_patch_is_refused_when_the_third_party_images_changed_or_the_base_is_not_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(bb, "run", patch_fake_run([], "arm64", set()))
    monkeypatch.setattr(bb, "check_clean", lambda root: None)
    changed = tmp_path / "changed.tar"
    full_bundle(changed, "arm64", third_tag="abp-ext/postgres:0-arm64")
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(bb.BundleError, match="third-party images changed"):
        bb.build(bb.ROOT, "arm64", "patch", "1.0.1", out, "HEAD", changed)
    wrong_arch = tmp_path / "wrong" / "b.tar"
    wrong_arch.parent.mkdir()
    full_bundle(wrong_arch, "amd64")
    with pytest.raises(bb.BundleError, match="expected arm64"):
        bb.build(bb.ROOT, "arm64", "patch", "1.0.1", out, "HEAD", wrong_arch)
    with pytest.raises(bb.BundleError, match="needs --base-bundle"):
        bb.build(bb.ROOT, "arm64", "patch", "1.0.1", out, "HEAD", None)


def test_third_party_ids_are_read_for_the_requested_architecture_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []

    def fake_id(ref: str) -> str:
        asked.append(ref)
        return "sha256:" + hashlib.sha256(ref.encode()).hexdigest()

    monkeypatch.setattr(bb, "image_id", fake_id)
    ids = bb._recorded_third_party_ids(bb.ROOT, "amd64")
    assert ids and asked and all(ref.endswith("-amd64") for ref in asked)
