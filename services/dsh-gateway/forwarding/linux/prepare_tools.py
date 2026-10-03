"""Offline restore of A2's exact Linux build tools; never downloads or selects a version."""

import argparse
import hashlib
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
entries = importlib.import_module("bootstrap_build_tools").entries

PACKAGES = (
    ("esbuild", "esbuild-0.28.1.tgz",
     "sha512-HrJrvZv5ayxBzPfwphOoNzkzOIIlifzk0KJrGK2c8R4+LKpMtpYLQeUdjnwjWv/LZlkH2laZk+4w78pi99D4Vw=="),
    ("@esbuild/linux-x64", "linux-x64-0.28.1.tgz",
     "sha512-u/anNYF2mmVOEDwLtnQ1wOr3EZ9sTNGLWrsYGYwHWzGA3Si84IOkHXlbWTD1NB+9/1lcnweYKO54uhxZydNzfA=="),
)


def verify(root: Path) -> dict[str, str]:
    hashes = {}
    for package, archive, integrity in PACKAGES:
        data = (root / "archives" / archive).read_bytes()
        for name, content in entries(data, integrity).items():
            if (root / "node_modules" / package / name).read_bytes() != content:
                raise ValueError("installed_linux_tool_does_not_match_archive")
        hashes[archive] = hashlib.sha256(data).hexdigest()
    return hashes


def restore(archives: Path, output: Path) -> dict[str, str]:
    verified = [(package, archive, (archives / archive).read_bytes(),
                 entries((archives / archive).read_bytes(), integrity))
                for package, archive, integrity in PACKAGES]
    output.mkdir(parents=True, exist_ok=False)
    (output / "archives").mkdir()
    for package, archive, data, files in verified:
        (output / "archives" / archive).write_bytes(data)
        for name, content in files.items():
            target = output / "node_modules" / package / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            if name == "bin/esbuild":
                target.chmod(0o755)
    return verify(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(restore(args.archives.resolve(), args.output.resolve())))
