"""Explicit, checksum-pinned fresh-schema installation; never used at API startup.

Delegates to tools/local_runtime/install.py, which owns the manifest-driven chain."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from tools.local_runtime.install import (
    bootstrap_organization_sql,
    install_platform,
    load_chain,
)

from .launch import ROOT, SafeParser, approval_for_action, parse_local_launch_profile
from .preflight import _unique_object
from .target import validate_database

MANIFEST = ROOT / "infra/local-acceptance/migrations.json"


def migration_plan(root: Path = ROOT, manifest: Path = MANIFEST) -> tuple[tuple[str, str], ...]:
    """The verified fresh-install chain as (name, SQL text); the manifest owns the order."""
    steps = load_chain(root, manifest)
    return tuple(
        (
            step.name,
            step.text
            if step.kind == "sql"
            else bootstrap_organization_sql("默认组织", "default").as_string(),
        )
        for step in steps
    )


def apply(dsn: str, profile: dict[str, Any], approval: dict[str, Any]) -> None:
    approval_for_action(
        approval, profile["resources"]["project"], "initialize_local_platform_schema"
    )
    validate_database(dsn, profile, dict(os.environ))
    # Every file is verified before the database is touched; a database that already holds
    # platform schemas is refused, and each step is recorded in the deploy ledger.
    install_platform(dsn, load_chain())


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--operator-record", type=Path)
        parser.add_argument("--local-state", action="store_true")
        args = parser.parse_args(argv)
        profile = parse_local_launch_profile(args.profile.read_text())
        plan = migration_plan()
        if args.execute:
            if (
                args.operator_record is None
                or "SSLKEYLOGFILE" in os.environ
                or any(key.startswith("PG") for key in os.environ)
            ):
                raise ValueError("operator_record_required")
            approval = json.loads(
                args.operator_record.read_text(), object_pairs_hook=_unique_object
            )
            approval_for_action(
                approval,
                profile["resources"]["project"],
                "initialize_local_platform_schema",
            )
            if args.local_state:
                if "PLATFORM_DATABASE_URL" in os.environ:
                    raise ValueError("ambiguous_database_configuration")
                from .initialize import new_service_configuration, service_dsn

                dsn = service_dsn(profile, new_service_configuration(profile))
            else:
                dsn = os.environ.get("PLATFORM_DATABASE_URL", "")
            apply(
                dsn,
                profile,
                approval,
            )
        print(
            json.dumps(
                {
                    "status": "MIGRATED_NOT_ACCEPTED" if args.execute else "PLAN_ONLY",
                    "migrations": [name for name, _text in plan],
                }
            )
        )
        return 0
    except Exception:  # noqa: BLE001 -- never expose driver configuration/diagnostics
        print("local_migration_not_confirmed")
        return 2
