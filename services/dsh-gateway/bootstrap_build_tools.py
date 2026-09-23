"""Explicit online acquisition or offline installation of existing frozen build-only tools."""

import argparse
import base64
import hashlib
import io
import json
import tarfile
from pathlib import Path
from urllib.request import urlopen

# Exact entries in the frozen DSH pnpm-lock.yaml; no new production dependency.
PACKAGES = (
    (
        "esbuild",
        "esbuild-0.28.1.tgz",
        "sha512-HrJrvZv5ayxBzPfwphOoNzkzOIIlifzk0KJrGK2c8R4+LKpMtpYLQeUdjnwjWv/LZlkH2laZk+4w78pi99D4Vw==",
    ),
    (
        "@esbuild/win32-x64",
        "win32-x64-0.28.1.tgz",
        "sha512-bm4Mowrv+GXMlpWX++EcXw/iLyd1o3+bJkC2DkWXYVvgZCqD/bSj9ctZeAMC3cIxgjRVR2Dufaiu4YPxr5gW1A==",
    ),
)


def entries(data: bytes, integrity: str) -> dict[str, bytes]:
    actual = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    if actual != integrity:
        raise ValueError("build_tool_integrity_mismatch")
    result = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or not member.name.startswith("package/"):
                raise ValueError("unsafe_tool_archive")
            name = member.name.removeprefix("package/")
            if ".." in Path(name).parts or ":" in name or "\\" in name:
                raise ValueError("unsafe_tool_path")
            stream = archive.extractfile(member)
            assert stream is not None
            result[name] = stream.read()
    return result


def verify_tools(root: Path) -> dict[str, str]:
    hashes = {}
    for name, archive, integrity in PACKAGES:
        data = (root / "archives" / archive).read_bytes()
        for relative, value in entries(data, integrity).items():
            if (root / "node_modules" / name / relative).read_bytes() != value:
                raise ValueError("installed_tool_does_not_match_archive")
        hashes[archive] = hashlib.sha256(data).hexdigest()
    return hashes


def install(output: Path, archives: Path | None, download: bool) -> dict[str, str]:
    if (archives is None) == (not download):
        raise ValueError("choose --download or --archives, never both")
    output.mkdir(parents=True, exist_ok=False)
    (output / "archives").mkdir()
    for name, archive, integrity in PACKAGES:
        if download:
            with urlopen(
                f"https://registry.npmjs.org/{name}/-/{archive}", timeout=60
            ) as response:
                data = response.read(20_000_001)
            if len(data) > 20_000_000:
                raise ValueError("tool_archive_too_large")
        else:
            assert archives is not None
            data = (archives / archive).read_bytes()
        for relative, value in entries(data, integrity).items():
            target = output / "node_modules" / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(value)
        (output / "archives" / archive).write_bytes(data)
    return verify_tools(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--archives", type=Path)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            install(args.output.resolve(), args.archives, args.download), sort_keys=True
        )
    )
