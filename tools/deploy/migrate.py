"""Idempotent platform migration for the `migrate` service.

An empty database gets the fresh-install chain of tools/local_runtime/install.py; an installed one
gets only the steps its deploy ledger does not list (hash-verified, one transaction each). Nothing
pending exits 0; a hash mismatch or an inconsistent ledger exits non-zero without changes. The
logic is install.py's own (`install_platform`, `make_plan`), not a copy."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

import psycopg

from tools.local_runtime.install import (
    InstallError,
    install_platform,
    load_chain,
    make_plan,
    read_state,
)

ROOT = Path(__file__).resolve().parents[2]


def migrate(dsn: str, root: Path = ROOT, out: Callable[[str], None] = print) -> int:
    """Number of steps applied. Raises InstallError on any inconsistency."""
    steps = load_chain(root)
    with psycopg.connect(dsn, autocommit=True) as connection:
        empty = read_state(connection).empty
    if empty:
        return install_platform(dsn, steps, resume=False, out=out)
    with psycopg.connect(dsn, autocommit=True) as connection:
        plan = make_plan(steps, read_state(connection), resume=True)
    if plan.problems:
        raise InstallError("; ".join(plan.problems))
    if not plan.pending:
        out("nothing pending")
        return 0
    return install_platform(dsn, steps, resume=True, out=out)


def main() -> int:
    dsn = os.environ.get("PLATFORM_ADMIN_DSN", "")
    if not dsn:
        print("PLATFORM_ADMIN_DSN is required", file=sys.stderr)
        return 2
    try:
        applied = migrate(dsn)
    except InstallError as error:
        print(f"migration refused: {error}", file=sys.stderr)
        return 1
    print(f"migrations applied: {applied}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
