"""Assembles a complete docker-legacy image archive from an installed image and a layer patch.

    python assemble_patch.py BASE.tar PATCH.tar OUT.tar [--base-version X]

BASE.tar is `docker save` of the installed image (either the classic layout `<id>/layer.tar` or the
OCI-style `blobs/sha256/...` layout of Docker 25+ with the containerd image store; layers may be gzip).
PATCH.tar is made by tools/release/build_bundle.py: `manifest.json` (legacy list: Config, RepoTags, Layers),
`config.json` and `layers/<diff id hex>` for ONLY the layers the base image does not have.
Layers are matched by diff id (sha256 of the uncompressed layer tar) and every written layer is hashed
against it. Standard library only: it runs inside the installed platform image."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

GZIP_MAGIC = b"\x1f\x8b"


class PatchError(Exception):
    pass


class MissingLayer(PatchError):
    def __init__(self, diff_id: str) -> None:
        super().__init__(f"missing layer {diff_id}")
        self.diff_id = diff_id


@dataclass
class ImageArchive:
    path: Path
    config_name: str
    config: bytes
    repo_tags: list[str]
    diff_ids: list[str]
    layer_names: list[str]

    @property
    def config_digest(self) -> str:
        return "sha256:" + hashlib.sha256(self.config).hexdigest()


def read_archive(path: Path) -> ImageArchive:
    with tarfile.open(path) as tar:
        try:
            entries = json.loads(_read(tar, "manifest.json"))
            entry = entries[0]
            config_name = entry["Config"]
            config = _read(tar, config_name)
            layer_names = list(entry["Layers"])
            tags = list(entry.get("RepoTags") or [])
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise PatchError(f"not an image archive: {path.name}") from error
    document = json.loads(config)
    diff_ids = list(document.get("rootfs", {}).get("diff_ids") or [])
    if len(diff_ids) != len(layer_names):
        raise PatchError(f"layer list and diff ids disagree in {path.name}")
    return ImageArchive(path, config_name, config, tags, diff_ids, layer_names)


def _read(tar: tarfile.TarFile, name: str) -> bytes:
    handle = tar.extractfile(name)
    if handle is None:
        raise KeyError(name)
    return handle.read()


@contextmanager
def open_layer(tar: tarfile.TarFile, name: str) -> Iterator[IO[bytes]]:
    """The UNCOMPRESSED layer bytes of a member (a gzip blob is decompressed while streaming)."""
    handle = tar.extractfile(name)
    if handle is None:
        raise PatchError(f"layer member not found: {name}")
    with handle:
        head = handle.read(2)
        handle.seek(0)
        if head == GZIP_MAGIC:
            with gzip.GzipFile(fileobj=handle) as stream:
                yield stream  # type: ignore[misc]
        else:
            yield handle


def hex_of(diff_id: str) -> str:
    return diff_id.removeprefix("sha256:")


def assemble(base_path: Path, patch_path: Path, out_path: Path) -> list[str]:
    """Writes the complete legacy archive; returns the diff ids taken from the patch."""
    base = read_archive(base_path)
    patch = read_archive(patch_path)
    base_members = dict(zip(base.diff_ids, base.layer_names, strict=True))
    patch_members = dict(zip(patch.diff_ids, patch.layer_names, strict=True))
    taken: list[str] = []
    with (
        tarfile.open(base_path) as base_tar,
        tarfile.open(patch_path) as patch_tar,
        tempfile.TemporaryDirectory(dir=out_path.parent) as scratch,
        tarfile.open(out_path, "w") as out,
    ):
        patch_names = set(patch_tar.getnames())
        layers: list[str] = []
        for diff_id in patch.diff_ids:
            source_tar, member = None, None
            if patch_members[diff_id] in patch_names:
                source_tar, member = patch_tar, patch_members[diff_id]
                taken.append(diff_id)
            elif diff_id in base_members:
                source_tar, member = base_tar, base_members[diff_id]
            else:
                raise MissingLayer(diff_id)
            staged = Path(scratch) / hex_of(diff_id)
            digest = hashlib.sha256()
            with open_layer(source_tar, member) as stream, staged.open("wb") as target:
                for block in iter(lambda: stream.read(1 << 20), b""):
                    digest.update(block)
                    target.write(block)
            if "sha256:" + digest.hexdigest() != diff_id:
                raise PatchError(f"layer content does not match its diff id: {diff_id}")
            name = f"{hex_of(diff_id)}.tar"
            out.add(staged, arcname=name)
            staged.unlink()
            layers.append(name)
        config_name = hex_of(patch.config_digest) + ".json"
        _add_bytes(out, config_name, patch.config)
        manifest: list[dict[str, Any]] = [
            {"Config": config_name, "RepoTags": patch.repo_tags, "Layers": layers}
        ]
        _add_bytes(out, "manifest.json", json.dumps(manifest).encode())
    return taken


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("patch", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--base-version", default="")
    arguments = parser.parse_args(argv)
    try:
        assemble(arguments.base, arguments.patch, arguments.out)
    except MissingLayer:
        arguments.out.unlink(missing_ok=True)
        hint = arguments.base_version or "该补丁的基础版本"
        print(
            f"abp: 缺少所需的旧镜像层：需要全量包，或先升级到 {hint}", file=sys.stderr
        )
        return 3
    except PatchError as error:
        arguments.out.unlink(missing_ok=True)
        print(f"abp: 补丁无法组装：{error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
