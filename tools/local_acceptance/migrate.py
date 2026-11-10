"""Explicit, checksum-pinned fresh-schema installation; never used at API startup."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import psycopg

from .launch import ROOT, SafeParser, approval_for_action, parse_local_launch_profile
from .preflight import _unique_object
from .target import validate_database

MANIFEST = ROOT / "infra/local-acceptance/migrations.json"


def migration_plan(
    root: Path = ROOT, manifest: Path = MANIFEST
) -> tuple[tuple[str, str], ...]:
    raw = json.loads(manifest.read_text())
    if raw["text_encoding"] != "utf-8-lf":
        raise ValueError("migration_encoding_mismatch")
    rows = raw["migrations"]
    names = [row["path"] for row in rows]
    if (
        len(rows) != 75
        or len(set(names)) != len(rows)
        or names != sorted(names)
        or [int(Path(name).name.split("_")[0]) for name in names]
        != [*range(1, 60), 61, 62, 63, 64, 65, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79]
    ):
        raise ValueError("fixed_migration_manifest_required")
    result = []
    for row in rows:
        name = row["path"]
        path = root / name
        if (
            Path(name).parent.as_posix() != "migrations/platform"
            or not name.endswith(".up.sql")
            or path.is_symlink()
            or not path.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("migration_path_invalid")
        text = path.read_text(encoding="utf-8")  # universal newline normalization
        if hashlib.sha256(text.encode()).hexdigest() != row["sha256"]:
            raise ValueError("migration_checksum_mismatch")
        result.append((name, text))
    return tuple(result)


def apply(dsn: str, profile: dict[str, Any], approval: dict[str, Any]) -> None:
    approval_for_action(
        approval, profile["resources"]["project"], "initialize_local_platform_schema"
    )
    validate_database(dsn, profile, dict(os.environ))
    statements = migration_plan()  # validate every byte before opening the database
    with psycopg.connect(dsn) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(19443, 55434)")
        if connection.execute(
            "SELECT 1 FROM pg_namespace WHERE nspname LIKE 'platform\\_%' ESCAPE '\\' LIMIT 1"
        ).fetchone():
            raise ValueError("fresh_platform_schema_required")
        for _name, statement in statements:
            connection.execute(statement)
        connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
    # All migrations commit once; failure retains the fresh DB and never invokes down.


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
