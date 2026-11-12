"""Acquire the DSH-locked rolldown build tool (darwin-arm64) with the lock's sha512 integrity.

Same pattern as ../bootstrap_build_tools.py: exact entries of the frozen DSH pnpm-lock.yaml, verified before
extraction; build-only, never a runtime dependency. The pinned tarballs come from registry.npmjs.org.
"""

import argparse
import base64
import hashlib
import io
import json
import tarfile
from pathlib import Path
from urllib.request import urlopen

PACKAGES = (
    ("rolldown", "rolldown-1.1.1.tgz", "https://registry.npmjs.org/rolldown/-/rolldown-1.1.1.tgz",
     "sha512-IN750c0p+s3jqJIsFLRZrQazmbAB1kkQDTtQjSt/gbS2ywLhlv4R5Shazer0FZKmuo/BsO3/w2UoYnUjuOZqHg=="),
    ("@rolldown/binding-darwin-arm64", "binding-darwin-arm64-1.1.1.tgz",
     "https://registry.npmjs.org/@rolldown/binding-darwin-arm64/-/binding-darwin-arm64-1.1.1.tgz",
     "sha512-rRZRPy/Ynb+Mxu0O6tfPldHeDgAn0sRij+IOUy6sFdUlv3hArGW/DloE3GfAxtqpOJuRNgF74Nr5gM4xBeU2jQ=="),
    ("@rolldown/pluginutils", "pluginutils-1.0.1.tgz",
     "https://registry.npmjs.org/@rolldown/pluginutils/-/pluginutils-1.0.1.tgz",
     "sha512-2j9bGt5Jh8hj+vPtgzPtl72j0yRxHAyumoo6TNfAjsLB04UtpSvPbPcDcBMxz7n+9CYB0c1GxQFxYRg2jimqGw=="),
    ("@oxc-project/types", "types-0.133.0.tgz", "https://registry.npmjs.org/@oxc-project/types/-/types-0.133.0.tgz",
     "sha512-KzkdCd6Uxqnf6l3HOw1xfatAlUURA0g14cvBYFyJ5SaNOQbOUvBr9PKArcPcrNIeRsBdgcUzOGrhKveVpvOIGA=="),
)
LIMIT = 60_000_000


def entries(data: bytes, integrity: str) -> dict[str, bytes]:
    actual = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    if actual != integrity:
        raise ValueError("build_tool_integrity_mismatch")
    result: dict[str, bytes] = {}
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
    for name, archive, _url, integrity in PACKAGES:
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
    for name, archive, url, integrity in PACKAGES:
        if download:
            with urlopen(url, timeout=120) as response:  # noqa: S310 -- fixed https registry URLs above
                data = response.read(LIMIT + 1)
            if len(data) > LIMIT:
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--download", action="store_true")
    group.add_argument("--archives", type=Path)
    args = parser.parse_args()
    print(json.dumps(install(args.output, args.archives, args.download), indent=2))


if __name__ == "__main__":
    main()
