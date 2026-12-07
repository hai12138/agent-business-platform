# ruff: noqa: E501
"""Manifest completeness, plan/refusal/resume logic and a full install on a scratch PostgreSQL."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from tools.local_runtime import install
from tools.local_runtime.install import (
    LEDGER_READY,
    InstallError,
    State,
    Step,
    install_platform,
    load_analytics,
    load_chain,
    make_plan,
)

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = json.loads((ROOT / "infra/local-acceptance/migrations.json").read_text())
LEDGER_STEP = "migrations/platform/0122_deploy_migration_ledger.up.sql"
DSN = os.environ.get("S1_TEST_DATABASE_URL")


# -- manifest completeness ---------------------------------------------------------------------------
def test_every_migration_file_is_in_the_chain_or_documented_as_excluded() -> None:
    files = {
        p.relative_to(ROOT).as_posix()
        for directory in install.SOURCE_DIRECTORIES
        for p in (ROOT / directory).glob("*.up.sql")
    }
    in_chain = {e["path"] for e in MANIFEST["chain"] if "path" in e}
    excluded = {e["path"]: e["reason"] for e in MANIFEST["excluded"]}
    assert files == in_chain | set(excluded)
    assert not in_chain & set(excluded)
    assert all(
        len(reason) > 40 for reason in excluded.values()
    )  # every exclusion carries its reason


def test_the_chain_is_hash_current_ordered_and_covers_the_deploy_manifest() -> None:
    steps = load_chain()
    names = [s.name for s in steps]
    assert len(names) == len(set(names))
    assert names.index(LEDGER_READY) == names.index(LEDGER_STEP) + 1
    numbered = [n for n in names if n.startswith("migrations/platform/") and n != LEDGER_READY]
    assert numbered == sorted(
        numbered, key=lambda n: Path(n).name
    )  # numbered files keep their order
    assert {e["path"] for e in MANIFEST["migrations"]} <= set(names)
    for step in steps:
        if step.kind == "sql":
            assert install.digest((ROOT / step.name).read_text(encoding="utf-8")) == step.sha256
    org = names.index("step:bootstrap_organization")
    assert org < names.index(
        "migrations/platform/0110_resource_tenants.up.sql"
    )  # the tenant backfill needs a root organization
    assert names.index("migrations/proposals/knowledge_execution.up.sql") < names.index(
        "migrations/platform/0100_knowledge_command_installation_admin.up.sql"
    )


def test_the_analytics_manifest_covers_every_analytics_migration() -> None:
    steps = load_analytics()
    files = {
        p.relative_to(ROOT).as_posix() for p in (ROOT / "migrations/analytics").glob("*.up.sql")
    }
    assert {s.name for s in steps} == files and [s.name for s in steps] == sorted(files)


def test_a_changed_file_stops_the_chain_before_anything_runs(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "infra/local-acceptance").mkdir(parents=True)
    shutil.copytree(ROOT / "migrations", root / "migrations")
    shutil.copy(ROOT / "infra/local-acceptance/migrations.json", root / "infra/local-acceptance/")
    assert len(load_chain(root)) == len(MANIFEST["chain"])
    target = root / "migrations/platform/0003_role_catalog.up.sql"
    target.write_text(target.read_text() + "\n-- edited\n")
    with pytest.raises(InstallError, match="migration_checksum_mismatch:migrations/platform/0003"):
        load_chain(root)
    target.unlink()
    with pytest.raises(FileNotFoundError):
        load_chain(root)
    manifest = json.loads((root / "infra/local-acceptance/migrations.json").read_text())
    manifest["chain"].append({"path": "../outside.up.sql", "sha256": "0" * 64})
    (root / "infra/local-acceptance/migrations.json").write_text(json.dumps(manifest))
    shutil.copy(ROOT / "migrations/platform/0003_role_catalog.up.sql", target)
    with pytest.raises(InstallError, match="migration_path_invalid"):
        load_chain(root)


# -- plan, refusal and resume (no database) -------------------------------------------------------------
def chain(*names: str) -> list[Step]:
    return [Step("sql", name, f"{i:064x}", "SELECT 1") for i, name in enumerate(names)]


STEPS = chain("a.up.sql", LEDGER_STEP, LEDGER_READY, "d.up.sql", "e.up.sql")


def test_an_offline_or_empty_database_plans_the_whole_chain() -> None:
    assert make_plan(STEPS, None, False).pending == STEPS
    assert make_plan(STEPS, State(empty=True, ledger=None), False).pending == STEPS
    assert make_plan(STEPS, State(empty=True, ledger=None), True).problems  # nothing to resume


def test_a_non_empty_database_is_refused_without_resume() -> None:
    plan = make_plan(STEPS, State(empty=False, ledger=None), False)
    assert plan.pending == [] and "not empty" in plan.problems[0]
    live = State(empty=False, ledger={s.name: s.sha256 for s in STEPS})  # even a completed install
    assert "not empty" in make_plan(STEPS, live, False).problems[0]


def test_resume_continues_from_the_ledger_and_refuses_anything_inconsistent() -> None:
    recorded = {s.name: s.sha256 for s in STEPS[:4]}
    plan = make_plan(STEPS, State(empty=False, ledger=recorded), True)
    assert (
        [s.name for s in plan.pending] == ["e.up.sql"]
        and not plan.problems
        and len(plan.applied) == 4
    )
    assert (
        make_plan(STEPS, State(empty=False, ledger={s.name: s.sha256 for s in STEPS}), True).pending
        == []
    )
    assert "deploy ledger" in make_plan(STEPS, State(empty=False, ledger=None), True).problems[0]
    changed = dict(recorded, **{"d.up.sql": "f" * 64})
    assert (
        "checksum differs" in make_plan(STEPS, State(empty=False, ledger=changed), True).problems[0]
    )
    gap = {n: h for n, h in recorded.items() if n != LEDGER_STEP}
    assert "prefix" in make_plan(STEPS, State(empty=False, ledger=gap), True).problems[0]
    foreign = dict(recorded, **{"z.up.sql": "1" * 64})
    assert any(
        "does not know" in p
        for p in make_plan(STEPS, State(empty=False, ledger=foreign), True).problems
    )
    early = {STEPS[0].name: STEPS[0].sha256}
    assert any(
        "before the ledger was ready" in p
        for p in make_plan(STEPS, State(empty=False, ledger=early), True).problems
    )


# -- a real install on a scratch PostgreSQL ------------------------------------------------------------------
pytestmark_db = pytest.mark.skipif(DSN is None, reason="isolated DB required")


@pytest.fixture
def scratch() -> Iterator[str]:
    assert DSN is not None
    name = "install_" + uuid.uuid4().hex[:10]
    with psycopg.connect(DSN, autocommit=True) as connection:
        connection.execute(f'CREATE DATABASE "{name}"')
    try:
        yield DSN.rsplit("/", 1)[0] + "/" + name
    finally:
        with psycopg.connect(DSN, autocommit=True) as connection:
            connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytestmark_db
def test_the_full_chain_installs_into_an_empty_database_and_is_recorded(scratch: str) -> None:
    steps = load_chain()
    logged: list[str] = []
    assert install_platform(scratch, steps, org=("测试组织", "t1"), out=logged.append) == len(steps)
    with psycopg.connect(scratch) as c:
        rows = c.execute(
            "SELECT path, sha256, source FROM platform_deploy.applied_migration WHERE database = 'platform'"
        ).fetchall()
        assert {r[0]: r[1] for r in rows} == {s.name: s.sha256 for s in steps} and {
            r[2] for r in rows
        } == {"fresh_install"}
        assert c.execute(
            "SELECT name, code FROM platform_organization.organizations WHERE status = 'enabled'"
        ).fetchall() == [("测试组织", "t1")]
        assert c.execute(
            "SELECT to_regclass('platform_release.candidate') IS NOT NULL, to_regclass('platform_knowledge_execution.budget') IS NOT NULL, to_regclass('platform_agent_delivery.intents') IS NULL"
        ).fetchone() == (True, True, True)
    with pytest.raises(InstallError, match="not empty"):
        install_platform(scratch, steps)
    assert install_platform(scratch, steps, resume=True) == 0  # a complete install has nothing left


@pytestmark_db
def test_an_interrupted_install_resumes_from_its_ledger_and_a_corrupted_one_is_refused(
    scratch: str,
) -> None:
    steps = load_chain()
    cut = [s.name for s in steps].index(LEDGER_READY) + 5
    assert install_platform(scratch, steps[:cut]) == cut  # stops after the ledger became ready
    again = install_platform(scratch, steps, resume=True)
    assert again == len(steps) - cut
    with psycopg.connect(scratch) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_deploy.applied_migration WHERE database = 'platform'"
        ).fetchone() == (len(steps),)
        c.execute("ALTER TABLE platform_deploy.applied_migration DISABLE TRIGGER ALL")
        c.execute(
            "UPDATE platform_deploy.applied_migration SET sha256 = %s WHERE path = %s",
            ("a" * 64, steps[3].name),
        )
        c.commit()
    with pytest.raises(InstallError, match="checksum differs"):
        install_platform(scratch, steps, resume=True)


@pytestmark_db
def test_an_install_that_stops_before_the_ledger_cannot_be_resumed(scratch: str) -> None:
    steps = load_chain()
    ledger = [s.name for s in steps].index(LEDGER_STEP)
    assert install_platform(scratch, steps[: ledger - 1]) == ledger - 1
    with pytest.raises(InstallError, match="deploy ledger"):
        install_platform(scratch, steps, resume=True)


@pytestmark_db
def test_a_failing_step_names_the_file_and_leaves_no_ledger_row_for_it(scratch: str) -> None:
    steps = load_chain()
    ledger = [s.name for s in steps].index(LEDGER_READY)
    broken = [
        *steps[: ledger + 1],
        Step("sql", "migrations/platform/9999_broken.up.sql", "b" * 64, "SELECT * FROM nowhere"),
        *steps[ledger + 1 :],
    ]
    with pytest.raises(InstallError, match=r"9999_broken.up.sql failed \(\d+/\d+\)"):
        install_platform(scratch, broken)
    with psycopg.connect(scratch) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_deploy.applied_migration WHERE path LIKE '%9999%'"
        ).fetchone() == (0,)
        assert c.execute("SELECT count(*) FROM platform_deploy.applied_migration").fetchone() == (
            ledger + 1,
        )


GENERIC_RULE = "OR NEW.cost_minor_units IS DISTINCT FROM c.reserved_minor_units THEN"
INVERTED_RULE = "OR NEW.cost_minor_units IS NOT DISTINCT FROM c.reserved_minor_units THEN"
SEAM = "platform_provider_execution.source_guard()"


@pytestmark_db
def test_backfill_checks_hold_on_a_fresh_install_and_0139_repairs_only_the_inverted_rule(
    scratch: str,
) -> None:
    from tools import local_deploy

    install_platform(scratch, load_chain())
    with psycopg.connect(scratch, autocommit=True) as c:
        for number, checks in local_deploy.BACKFILL_CHECKS.items():
            for description, statement in checks:
                assert c.execute(statement).fetchone() == (True,), f"{number}: {description}"
        up = (
            ROOT / "migrations/platform/0139_provider_generic_seam_receipt_rule.up.sql"
        ).read_text()
        source = str(c.execute(f"SELECT pg_get_functiondef('{SEAM}'::regprocedure)").fetchone()[0])  # type: ignore[index]
        assert (
            GENERIC_RULE in source
            and INVERTED_RULE
            not in source.split("ELSIF NEW.evidence_kind IS DISTINCT FROM 'synthetic_transport'")[1]
        )
        c.execute(up)  # a fresh install already has the correct text: no change
        assert (
            str(c.execute(f"SELECT pg_get_functiondef('{SEAM}'::regprocedure)").fetchone()[0])
            == source
        )  # type: ignore[index]
        marker = (
            "ELSIF NEW.evidence_kind IS DISTINCT FROM 'synthetic_transport'\n                "
            + GENERIC_RULE
        )
        assert source.count(marker) == 1
        c.execute(
            source.replace(marker, marker.replace(GENERIC_RULE, INVERTED_RULE))
        )  # the live hand patch
        assert INVERTED_RULE in str(
            c.execute(f"SELECT prosrc FROM pg_proc WHERE oid = '{SEAM}'::regprocedure").fetchone()[
                0
            ]
        )  # type: ignore[index]
        c.execute(up)
        repaired = str(
            c.execute(f"SELECT pg_get_functiondef('{SEAM}'::regprocedure)").fetchone()[0]
        )  # type: ignore[index]
        assert repaired == source  # byte for byte what a fresh install has
        c.execute(source.replace(marker, marker.replace(GENERIC_RULE, "OR true THEN")))
        with pytest.raises(psycopg.Error, match="not found in a known form"):
            c.execute(up)


def test_the_plan_states_the_restore_order_roles_first_and_with_privileges(
    capsys: pytest.CaptureFixture[str],
) -> None:
    install.describe(make_plan([], None, False), [])
    text = capsys.readouterr().out
    assert "restoring a backup copy" in text and text.index(
        "1. Create the roles first"
    ) < text.index("2. Create the empty databases")
    assert (
        "WITH ownership and privileges" in text
        and "never --no-owner" in text
        and "apply_roles" in text
    )
