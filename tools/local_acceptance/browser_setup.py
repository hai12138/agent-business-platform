"""Create the site-credential master key for the agent browser (0600, in a 0700 directory).

Idempotent: an existing key is never replaced or printed. Usage:
    python tools/local_acceptance/browser_setup.py [--root PATH]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/api"))

from agent_platform_api.browser import site_key  # noqa: E402


def ensure_key(root: Path) -> tuple[Path, bool]:
    """(path, created): the key under `root/.local/browser`, created only when missing."""
    path = root / site_key.KEY_NAME
    if path.exists():
        site_key.read(path)  # validates mode, owner and content without exposing them
        return path, False
    site_key.create(path)
    return path, True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    path, created = ensure_key(parser.parse_args(argv).root)
    print(("created " if created else "kept ") + str(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
