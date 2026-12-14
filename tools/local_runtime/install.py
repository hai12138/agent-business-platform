# ruff: noqa: E501
"""Fresh installation of the platform and analytics databases from the ordered migration chain.

`plan` (default) is read-only; `apply` executes. The chain comes from the `chain` list of
infra/local-acceptance/migrations.json: every platform migration file, the content/notification
proposals that were installed outside the numbered series, and declared steps, in the order that
produces the reference installation's schema. Every file is hash-verified before anything runs, each
step runs in its own transaction and is recorded in the deploy ledger (platform_deploy.applied_migration,
source `fresh_install`). A platform database that already holds platform schemas is refused unless
`--resume` continues an earlier fresh install from its ledger. Secrets come from environment
variables only and are never printed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[2]
PLATFORM_MANIFEST = ROOT / "infra/local-acceptance/migrations.json"
ANALYTICS_MANIFEST = ROOT / "infra/local-acceptance/analytics-migrations.json"
LEDGER = "platform_deploy.applied_migration"
LEDGER_SOURCE = "fresh_install"
LEDGER_READY = "migrations/platform/0138_deploy_ledger_fresh_install.up.sql"
BOOTSTRAP_ORGANIZATION = "bootstrap_organization"
LOCK_KEY = (19443, 55436)
SOURCE_DIRECTORIES = ("migrations/platform", "migrations/proposals")

MANUAL_STEPS = (
    (
        "Keycloak realm and named humans",
        "python -m tools.local_acceptance.initialize --profile <profile> --action realm --operator-record <record>",
    ),
    (
        "Identity bindings and bootstrap administrator",
        "python -m tools.local_acceptance.initialize --profile <profile> --action bindings --operator-record <record>",
    ),
    (
        "Default administrator",
        "python -m tools.local_acceptance.default_admin --profile <profile> --execute --operator-record <record>",
    ),
    (
        "API token introspection",
        "python -m tools.local_acceptance.initialize --profile <profile> --action introspection --operator-record <record>",
    ),
    (
        "TLS certificates",
        "docker compose bootstrap in infra/local-acceptance (certificates and CA bundle under .local/local-acceptance-tls)",
    ),
    (
        "Credential master key",
        "model-credentials.key.json in the operator's private secrets directory",
    ),
    (
        "Operator launch records",
        "start-api.json and approvals created with tools.local_acceptance.launch",
    ),
    (
        "Service profiles",
        "for a one-command local run use ./local.sh up or .\\local.ps1 up; the legacy deploy-profile.example.json is copied to .local and filled in",
    ),
)


RESTORE_STEPS = (
    "1. Create the roles first: platform DB `local_platform` (owner, from the container), analytics DB roles `analytics_writer` and `analytics_reader` (same names as the source; any password).",
    "2. Create the empty databases, then `pg_restore --exit-on-error` WITH ownership and privileges (never --no-owner / --no-privileges / --no-acl): runtime-created qa_*/ext_* schemas and views depend on those ACLs.",
    "3. A single-database dump does not carry database-level grants: re-run `apply_roles` for the analytics database (CONNECT, TEMPORARY, role settings) with the new passwords.",
    "4. Verify: compare pg_namespace/pg_class/pg_proc owners and ACLs, pg_default_acl and the database ACL between source and copy (they must be identical), then start the API.",
)


class InstallError(ValueError):
    pass


@dataclass(frozen=True)
class Step:
    kind: str  # "sql" or a declared step name
    name: str  # the manifest path, or "step:<name>"
    sha256: str
    text: str = ""


def lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def load_chain(root: Path = ROOT, manifest: Path | None = None) -> list[Step]:
    """The verified ordered chain; raises before any database work when a file differs."""
    raw = json.loads((manifest or root / "infra/local-acceptance/migrations.json").read_text())
    if raw.get("text_encoding") != "utf-8-lf" or not isinstance(raw.get("chain"), list):
        raise InstallError("migration_manifest_without_chain")
    steps: list[Step] = []
    seen: set[str] = set()
    excluded = {entry["path"] for entry in raw.get("excluded", [])}
    for entry in raw["chain"]:
        if "step" in entry:
            if entry["step"] != BOOTSTRAP_ORGANIZATION:
                raise InstallError(f"unknown_step:{entry['step']}")
            name = "step:" + entry["step"]
            steps.append(Step(entry["step"], name, digest(name + ":v1")))
        else:
            name = entry["path"]
            if name in excluded:
                raise InstallError(f"migration_excluded_file_in_chain:{name}")
            path = root / name
            if (
                Path(name).parent.as_posix() not in SOURCE_DIRECTORIES
                or not name.endswith(".up.sql")
                or path.is_symlink()
                or not path.resolve().is_relative_to(root.resolve())
            ):
                raise InstallError(f"migration_path_invalid:{name}")
            text = path.read_text(encoding="utf-8")
            if digest(text) != entry["sha256"]:
                raise InstallError(f"migration_checksum_mismatch:{name}")
            steps.append(Step("sql", name, entry["sha256"], text))
        if name in seen:
            raise InstallError(f"migration_duplicate:{name}")
        seen.add(name)
    files = {
        p.relative_to(root).as_posix()
        for directory in SOURCE_DIRECTORIES
        for p in (root / directory).glob("*.up.sql")
    }
    listed = {name for name in seen if not name.startswith("step:")}
    if files != listed | excluded:
        raise InstallError("migration_chain_incomplete:" + sorted(files ^ (listed | excluded))[0])
    numbered = [
        s.name
        for s in steps
        if s.name.startswith("migrations/platform/") and s.name != LEDGER_READY
    ]
    if numbered != sorted(numbered, key=lambda n: Path(n).name):
        raise InstallError("migration_chain_out_of_order")
    if (
        LEDGER_READY not in seen
        or "migrations/platform/0122_deploy_migration_ledger.up.sql" not in seen
    ):
        raise InstallError("ledger_steps_missing")
    names = [s.name for s in steps]
    if (
        names.index(LEDGER_READY)
        != names.index("migrations/platform/0122_deploy_migration_ledger.up.sql") + 1
    ):
        raise InstallError("ledger_extension_must_follow_the_ledger")
    return steps


def load_analytics(root: Path = ROOT) -> list[Step]:
    raw = json.loads((root / "infra/local-acceptance/analytics-migrations.json").read_text())
    steps = []
    for entry in raw["migrations"]:
        text = (root / entry["path"]).read_text(encoding="utf-8")
        if digest(text) != entry["sha256"]:
            raise InstallError(f"migration_checksum_mismatch:{entry['path']}")
        steps.append(Step("sql", entry["path"], entry["sha256"], text))
    return steps


def bootstrap_organization_sql(name: str, code: str) -> sql.Composed:
    return sql.SQL(
        "INSERT INTO platform_organization.organizations (id, name, code, status, created_at, updated_at)"
        " SELECT gen_random_uuid(), {name}, {code}, 'enabled', now(), now()"
        " WHERE NOT EXISTS (SELECT 1 FROM platform_organization.organizations WHERE status = 'enabled')"
    ).format(name=sql.Literal(name), code=sql.Literal(code))


@dataclass
class State:
    empty: bool
    ledger: dict[str, str] | None  # path -> sha256 of fresh_install rows; None without a ledger


def read_state(connection: psycopg.Connection[Any]) -> State:
    schemas = connection.execute(
        "SELECT 1 FROM pg_namespace WHERE nspname LIKE 'platform\\_%' ESCAPE '\\' LIMIT 1"
    ).fetchone()
    ledger: dict[str, str] | None = None
    present = connection.execute("SELECT to_regclass(%s) IS NOT NULL", (LEDGER,)).fetchone()
    if present and present[0]:
        rows = connection.execute(
            f"SELECT path, sha256 FROM {LEDGER} WHERE database = 'platform' AND source = %s",  # noqa: S608
            (LEDGER_SOURCE,),
        ).fetchall()
        ledger = {str(path): str(value) for path, value in rows}
    return State(empty=schemas is None, ledger=ledger)


@dataclass
class Plan:
    pending: list[Step]
    applied: list[str]
    problems: list[str]


def make_plan(steps: Sequence[Step], state: State | None, resume: bool) -> Plan:
    """Which steps would run. `state` is None for an offline plan (an empty database is assumed)."""
    if state is None or state.empty:
        if resume and state is not None:
            return Plan(
                list(steps), [], ["--resume needs an earlier fresh install, the database is empty"]
            )
        return Plan(list(steps), [], [])
    if not resume:
        return Plan(
            [],
            [],
            [
                "the platform database is not empty; a fresh install needs an empty one (or --resume)"
            ],
        )
    if state.ledger is None:
        return Plan([], [], ["--resume needs the deploy ledger, which this database does not have"])
    names = [s.name for s in steps]
    done = [name for name in names if name in state.ledger]
    problems = []
    if names[: len(done)] != done:
        problems.append(
            "the ledger is not a prefix of the chain: "
            + ", ".join(sorted(set(state.ledger) - set(names[: len(done)]))[:3])
        )
    for step in steps:
        known = state.ledger.get(step.name)
        if known is not None and known != step.sha256:
            problems.append(f"ledger checksum differs from the manifest: {step.name}")
    extra = sorted(set(state.ledger) - set(names))
    if extra:
        problems.append("ledger holds steps the chain does not know: " + ", ".join(extra[:3]))
    if LEDGER_READY not in state.ledger and done:
        problems.append("the install stopped before the ledger was ready; recreate the database")
    return Plan([s for s in steps if s.name not in state.ledger], done, problems)


def record(connection: psycopg.Connection[Any], database: str, steps: Sequence[Step]) -> None:
    for step in steps:
        connection.execute(
            f"INSERT INTO {LEDGER} (database, path, sha256, source) VALUES (%s, %s, %s, %s)"  # noqa: S608
            " ON CONFLICT (database, path) DO NOTHING",
            (database, step.name, step.sha256, LEDGER_SOURCE),
        )


def run_step(connection: psycopg.Connection[Any], step: Step, org: tuple[str, str]) -> None:
    if step.kind == BOOTSTRAP_ORGANIZATION:
        connection.execute(bootstrap_organization_sql(*org))
    else:
        connection.execute(step.text)


def install_platform(
    dsn: str,
    steps: Sequence[Step],
    *,
    resume: bool = False,
    org: tuple[str, str] = ("默认组织", "default"),
    out: Callable[[str], None] = print,
) -> int:
    """Runs the pending steps; returns how many ran."""
    with psycopg.connect(dsn, autocommit=True) as connection:
        connection.execute("SELECT pg_advisory_lock(%s, %s)", LOCK_KEY)
        try:
            plan = make_plan(steps, read_state(connection), resume)
            if plan.problems:
                raise InstallError("; ".join(plan.problems))
            before_ledger: list[Step] = []
            ledger_ready = LEDGER_READY in plan.applied
            for number, step in enumerate(plan.pending, 1):
                try:
                    with connection.transaction():
                        run_step(connection, step, org)
                        if ledger_ready:
                            record(connection, "platform", [step])
                        elif step.name == LEDGER_READY:
                            record(connection, "platform", [*before_ledger, step])
                            ledger_ready = True
                except psycopg.Error as error:
                    first = str(error).splitlines()[0][:200] if str(error) else type(error).__name__
                    raise InstallError(
                        f"{step.name} failed ({number}/{len(plan.pending)}): {first}"
                    ) from None
                if not ledger_ready:
                    before_ledger.append(step)
                out(f"applied {step.name}")
            return len(plan.pending)
        finally:
            connection.execute("SELECT pg_advisory_unlock(%s, %s)", LOCK_KEY)


def install_analytics(
    admin_dsn: str,
    platform_dsn: str,
    database: str,
    *,
    writer_password: str,
    reader_password: str,
    out: Callable[[str], None] = print,
) -> None:
    """Creates the analytics database when missing, applies its migrations and roles (including the
    TEMPORARY grant of the writer) and records the files in the platform ledger."""
    sys.path.insert(0, str(ROOT / "apps/api"))
    from agent_platform_api.analytics.migrations import AnalyticsMigrationRunner
    from agent_platform_api.analytics.roles import apply_roles

    steps = load_analytics()
    with psycopg.connect(admin_dsn, autocommit=True) as connection:
        if not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (database,)
        ).fetchone():
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    target = make_conninfo(admin_dsn, dbname=database)
    with psycopg.connect(target) as connection:
        present = connection.execute("SELECT to_regclass('analytics.process_instance')").fetchone()
    if present is not None and present[0] is not None:
        raise InstallError("the analytics database already holds the analytics schema")
    AnalyticsMigrationRunner(target).up()
    apply_roles(
        admin_dsn,
        target,
        database,
        writer_password=writer_password,
        reader_password=reader_password,
    )
    with psycopg.connect(platform_dsn, autocommit=True) as connection, connection.transaction():
        for step in steps:
            connection.execute(
                f"INSERT INTO {LEDGER} (database, path, sha256, source) VALUES ('analytics', %s, %s, %s)"  # noqa: S608
                " ON CONFLICT (database, path) DO NOTHING",
                (step.name, step.sha256, LEDGER_SOURCE),
            )
    out(f"analytics database {database}: {len(steps)} migrations, roles and grants applied")


def describe(plan: Plan, analytics: Sequence[Step], out: Callable[[str], None] = print) -> None:
    out(f"platform chain: {len(plan.pending)} step(s) to run, {len(plan.applied)} already recorded")
    for step in plan.pending:
        out(f"  {step.name}")
    out(
        f"analytics: {len(analytics)} migration(s), then roles and grants (writer TEMPORARY on the database)"
    )
    for problem in plan.problems:
        out(f"PROBLEM: {problem}")
    out(
        "restoring a backup copy instead of a fresh install (rehearsals, recovery) - order matters:"
    )
    for step in RESTORE_STEPS:
        out(f"  {step}")
    out("manual steps this installer does not perform:")
    for title, command in MANUAL_STEPS:
        out(f"  - {title}: {command}")


def env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise InstallError(f"environment variable {name} is required")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=("plan", "apply"), default="plan")
    parser.add_argument("--platform-dsn-env", default="PLATFORM_ADMIN_DSN")
    parser.add_argument("--analytics-admin-dsn-env", default="ANALYTICS_ADMIN_DSN")
    parser.add_argument("--analytics-database", default="platform_analytics")
    parser.add_argument("--writer-password-env", default="ANALYTICS_WRITER_PASSWORD")
    parser.add_argument("--reader-password-env", default="ANALYTICS_READER_PASSWORD")
    parser.add_argument("--org-name", default="默认组织")
    parser.add_argument("--org-code", default="default")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--skip-analytics", action="store_true")
    args = parser.parse_args(argv)
    try:
        steps = load_chain()
        analytics = load_analytics()
        dsn = os.environ.get(args.platform_dsn_env, "")
        state: State | None = None
        if dsn:
            with psycopg.connect(dsn) as connection:
                state = read_state(connection)
        plan = make_plan(steps, state, args.resume)
        if args.command == "plan":
            describe(plan, analytics)
            return 1 if plan.problems else 0
        if not dsn:
            raise InstallError(f"environment variable {args.platform_dsn_env} is required")
        if args.resume and state is not None and state.empty:
            raise InstallError("--resume needs an earlier fresh install, the database is empty")
        install_platform(dsn, steps, resume=args.resume, org=(args.org_name, args.org_code))
        if not args.skip_analytics:
            install_analytics(
                env(args.analytics_admin_dsn_env),
                dsn,
                args.analytics_database,
                writer_password=env(args.writer_password_env),
                reader_password=env(args.reader_password_env),
            )
        print("remaining manual steps:")
        for title, command in MANUAL_STEPS:
            print(f"  - {title}: {command}")
        return 0
    except InstallError as error:
        print(f"install failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
