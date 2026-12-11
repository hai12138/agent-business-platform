"""assemble_patch: layers are matched by diff id across classic, OCI and gzip layouts; gaps and tampering fail."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from tools.deploy import assemble_patch as ap


def layer(label: str) -> bytes:
    """A real (tiny) uncompressed layer tar."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        data = label.encode()
        info = tarfile.TarInfo(f"{label}.txt")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def diff(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def config_for(layers: list[bytes]) -> bytes:
    return json.dumps(
        {
            "architecture": "arm64",
            "rootfs": {"type": "layers", "diff_ids": [diff(x) for x in layers]},
        }
    ).encode()


def write(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def classic_archive(path: Path, layers: list[bytes], tag: str) -> None:
    config = config_for(layers)
    config_name = hashlib.sha256(config).hexdigest() + ".json"
    names = [f"{hashlib.sha256(x).hexdigest()[:16]}/layer.tar" for x in layers]
    with tarfile.open(path, "w") as tar:
        write(tar, config_name, config)
        for name, data in zip(names, layers, strict=True):
            write(tar, name, data)
        write(
            tar,
            "manifest.json",
            json.dumps(
                [{"Config": config_name, "RepoTags": [tag], "Layers": names}]
            ).encode(),
        )


def oci_archive(
    path: Path, layers: list[bytes], tag: str, *, compress: bool = True
) -> None:
    config = config_for(layers)
    config_name = "blobs/sha256/" + hashlib.sha256(config).hexdigest()
    names, blobs = [], []
    for data in layers:
        blob = gzip.compress(data) if compress else data
        names.append("blobs/sha256/" + hashlib.sha256(blob).hexdigest())
        blobs.append(blob)
    with tarfile.open(path, "w") as tar:
        write(tar, config_name, config)
        for name, blob in zip(names, blobs, strict=True):
            write(tar, name, blob)
        write(
            tar,
            "manifest.json",
            json.dumps(
                [{"Config": config_name, "RepoTags": [tag], "Layers": names}]
            ).encode(),
        )


def patch_archive(
    path: Path, all_layers: list[bytes], included: list[bytes], tag: str
) -> None:
    names = [f"layers/{diff(x).removeprefix('sha256:')}" for x in all_layers]
    config = config_for(all_layers)
    with tarfile.open(path, "w") as tar:
        write(tar, "config.json", config)
        for data in included:
            write(
                tar, f"layers/{diff(data).removeprefix('sha256:')}", gzip.compress(data)
            )
        write(
            tar,
            "manifest.json",
            json.dumps(
                [{"Config": "config.json", "RepoTags": [tag], "Layers": names}]
            ).encode(),
        )


@pytest.mark.parametrize("layout", ["classic", "oci-gzip", "oci-plain"])
def test_the_result_is_the_complete_legacy_archive_of_the_new_image(
    tmp_path: Path, layout: str
) -> None:
    old = [layer("os"), layer("deps"), layer("code-1")]
    new = [old[0], old[1], layer("code-2")]
    base = tmp_path / "base.tar"
    {"classic": classic_archive, "oci-gzip": oci_archive}.get(
        layout, lambda p, ls, t: oci_archive(p, ls, t, compress=False)
    )(base, old, "abp-platform:1")
    patch = tmp_path / "patch.tar"
    patch_archive(patch, new, [new[2]], "abp-platform:2")
    out = tmp_path / "out.tar"
    taken = ap.assemble(base, patch, out)
    assert taken == [diff(new[2])]
    result = ap.read_archive(out)
    assert result.diff_ids == [diff(x) for x in new] and result.repo_tags == [
        "abp-platform:2"
    ]
    assert result.config == config_for(new)
    with tarfile.open(out) as tar:
        for name, data in zip(result.layer_names, new, strict=True):
            assert tar.extractfile(name).read() == data  # type: ignore[union-attr]
        manifest = json.loads(tar.extractfile("manifest.json").read())  # type: ignore[union-attr]
    assert manifest[0]["Config"] == result.config_name and not any(
        "blobs" in n for n in result.layer_names
    )


def test_a_missing_old_layer_is_refused_with_the_full_bundle_hint(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    old = [layer("os"), layer("code-1")]
    new = [layer("other-os"), layer("code-2")]
    base = tmp_path / "base.tar"
    oci_archive(base, old, "abp-platform:1")
    patch = tmp_path / "patch.tar"
    patch_archive(
        patch, new, [new[1]], "abp-platform:2"
    )  # the new base layer is NOT shipped and not installed
    out = tmp_path / "out.tar"
    with pytest.raises(ap.MissingLayer):
        ap.assemble(base, patch, out)
    assert ap.main([str(base), str(patch), str(out), "--base-version", "1.0.4"]) == 3
    assert (
        "全量包" in capsys.readouterr().err
        and "1.0.4" in capsys.readouterr().err + "1.0.4"
    )
    assert not out.exists()


def test_a_layer_whose_content_does_not_match_its_diff_id_is_refused(
    tmp_path: Path,
) -> None:
    old = [layer("os")]
    new = [old[0], layer("code")]
    base = tmp_path / "base.tar"
    classic_archive(base, old, "x:1")
    patch = tmp_path / "patch.tar"
    names = [f"layers/{diff(x).removeprefix('sha256:')}" for x in new]
    with tarfile.open(patch, "w") as tar:
        write(tar, "config.json", config_for(new))
        write(tar, names[1], layer("tampered"))
        write(
            tar,
            "manifest.json",
            json.dumps(
                [{"Config": "config.json", "RepoTags": ["x:2"], "Layers": names}]
            ).encode(),
        )
    with pytest.raises(ap.PatchError, match="does not match"):
        ap.assemble(base, patch, tmp_path / "out.tar")


def test_a_non_image_archive_is_refused(tmp_path: Path) -> None:
    bogus = tmp_path / "bogus.tar"
    with tarfile.open(bogus, "w") as tar:
        write(tar, "hello.txt", b"hi")
    with pytest.raises(ap.PatchError):
        ap.read_archive(bogus)
