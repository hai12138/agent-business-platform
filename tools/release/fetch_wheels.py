"""Puts the pinned calendar wheels (opening_hours_py for both architectures, pytz) into a directory.

    python3 tools/release/fetch_wheels.py <dest-dir>

Sources, in order: $ABP_WHEEL_DIR (offline: a directory holding the exact files), the cache
`.local/build-cache/wheels/` (reused only when the sha256 matches infra/deploy/artifacts.lock.json), then
PyPI (JSON API, the exact file name). Every file must match the lock's sha256; a mismatch is fatal.
Standard library only.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "infra/deploy/artifacts.lock.json"
CACHE = ROOT / ".local/build-cache/wheels"
WHEELS = ("opening-hours-aarch64", "opening-hours-x86_64", "pytz")
PYPI = "https://pypi.org/pypi/{name}/{version}/json"


class WheelError(Exception):
    pass


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pinned(lock_path: Path = LOCK) -> dict[str, tuple[str, str]]:
    """file name -> (sha256, source) for the wheels in the lock."""
    entries = {
        item["name"]: item for item in json.loads(lock_path.read_text())["artifacts"]
    }
    return {
        Path(entries[name]["path"]).name: (
            entries[name]["sha256"],
            entries[name].get("source", ""),
        )
        for name in WHEELS
    }


def project_and_version(filename: str) -> tuple[str, str]:
    parts = filename.split("-")
    return parts[0], parts[1]


def download(filename: str, destination: Path, fetch=urllib.request.urlopen) -> None:
    name, version = project_and_version(filename)
    try:
        with fetch(PYPI.format(name=name, version=version), timeout=60) as response:
            files = json.load(response)["urls"]
        url = next(item["url"] for item in files if item["filename"] == filename)
        with fetch(url, timeout=600) as response:
            destination.write_bytes(response.read())
    except (OSError, StopIteration, KeyError, ValueError) as error:
        raise WheelError(
            f"cannot download {filename} from PyPI ({type(error).__name__}); "
            "offline? put the exact files in a directory and set ABP_WHEEL_DIR"
        ) from None


def fetch_wheels(
    dest: Path,
    *,
    lock_path: Path = LOCK,
    cache: Path = CACHE,
    wheel_dir: Path | None = None,
    fetch=urllib.request.urlopen,
) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    produced = []
    for filename, (expected, _source) in pinned(lock_path).items():
        candidates = [cache / filename]
        if wheel_dir is not None:
            candidates.insert(0, wheel_dir / filename)
        chosen = next(
            (p for p in candidates if p.is_file() and sha256(p) == expected), None
        )
        if wheel_dir is not None and chosen is None:
            raise WheelError(
                f"{filename} is missing or differs from the lock in ABP_WHEEL_DIR"
            )
        if chosen is None:
            temporary = cache / (filename + ".part")
            download(filename, temporary, fetch)
            if sha256(temporary) != expected:
                temporary.unlink()
                raise WheelError(
                    f"{filename} downloaded from PyPI differs from artifacts.lock.json"
                )
            temporary.replace(cache / filename)
            chosen = cache / filename
        elif chosen.parent != cache:
            shutil.copy2(chosen, cache / filename)
        shutil.copy2(chosen, dest / filename)
        produced.append(dest / filename)
    return produced


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: fetch_wheels.py <dest-dir>", file=sys.stderr)
        return 2
    override = os.environ.get("ABP_WHEEL_DIR")
    try:
        files = fetch_wheels(
            Path(argv[1]), wheel_dir=Path(override) if override else None
        )
    except WheelError as error:
        print(f"fetch_wheels: {error}", file=sys.stderr)
        return 1
    for path in files:
        print(f"wheel ok: {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
