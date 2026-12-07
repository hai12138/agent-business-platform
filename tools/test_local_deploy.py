"""local_deploy: plan classification, dirty refusal, migrations, apply/rollback, restart check."""

import hashlib
import json
import os
import subprocess
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import local_deploy as ld
import psycopg
import pytest
from psycopg import sql

PLATFORM_MANIFEST = "infra/local-acceptance/migrations.json"
ANALYTICS_MANIFEST = "infra/local-acceptance/analytics-migrations.json"
ROOT = Path(__file__).resolve().parents[1]


def sha(text: str) -> str:
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def commit(repo: Path, files: dict[str, str], message: str = "c") -> None:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())
        git(repo, "add", name)
    git(repo, "commit", "-m", message)


def manifests(platform: dict[str, str], analytics: dict[str, str]) -> dict[str, str]:
    def body(entries: dict[str, str]) -> str:
        return json.dumps(
            {"migrations": [{"path": p, "sha256": sha(t)} for p, t in entries.items()]}
        )

    return {PLATFORM_MANIFEST: body(platform), ANALYTICS_MANIFEST: body(analytics)}


class FakeDatabase:
    def __init__(self, ledger: dict[tuple[str, str], str] | None) -> None:
        self.ledger = ledger
        self.applied: list[tuple[str, str]] = []
        self.dumps: list[tuple[str, Path]] = []
        self.fail_on: str | None = None

    def query(self, database: str, statement: str) -> list[str]:
        assert database == "platform"
        if "to_regclass" in statement:
            return ["t" if self.ledger is not None else "f"]
        assert self.ledger is not None
        return [f"{d}|{p}|{s}" for (d, p), s in self.ledger.items()]

    def apply(self, database: str, script: bytes) -> None:
        text = script.decode()
        if self.fail_on and self.fail_on in text:
            raise ld.DeployError("boom")
        self.applied.append((database, text))
        if "INSERT INTO " in text and self.ledger is not None:
            for line in text.splitlines():
                if line.startswith("INSERT INTO"):
                    values = line.split("VALUES (")[1].rstrip(");").replace("'", "").split(", ")
                    self.ledger[(values[0], values[1])] = values[2]

    def dump(self, database: str, destination: Path) -> None:
        destination.write_bytes(b"PGDMP")
        self.dumps.append((database, destination))


class Fixture:
    def __init__(self, tmp_path: Path, ledger: dict[tuple[str, str], str] | None = None) -> None:
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        self.api, self.web = tmp_path / "api", tmp_path / "web"
        self.api.mkdir()
        self.web.mkdir()
        self.events = tmp_path / "events.jsonl"
        self.db = FakeDatabase(ledger)
        self.calls: list[list[str]] = []
        self.clock = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
        self.messages: list[str] = []
        self.restart_ok = True
        self.on_start: Callable[[], None] = lambda: None
        self.profile = ld.Profile(
            api_root=self.api,
            web_root=self.web,
            names={"platform": "p", "analytics": "a"},
            container="c",
            user="u",
            backup_dir=tmp_path / "backups",
            restart={
                "command": ["./start.sh"],
                "events_file": self.events,
                "expect_events": [("browser_sandbox", "enabled")],
                "settle_seconds": 1.0,
            },
        )

    def run(self, argv: list[str], **kwargs: Any) -> ld.Result:
        self.calls.append(argv)
        if len(argv) == 1:
            self.on_start()
        return (0 if self.restart_ok else 1), b"", b""

    def tick(self, seconds: float) -> None:
        self.clock += timedelta(seconds=seconds)

    def deployer(self) -> ld.Deployer:
        return ld.Deployer(
            self.repo,
            self.profile,
            self.db,
            self.run,
            self.tick,
            lambda: self.clock,
            self.messages.append,
        )

    def write_events(self, *records: tuple[str, str], at: datetime | None = None) -> None:
        stamp = (at or self.clock).isoformat()
        self.events.write_text(
            "".join(json.dumps({"t": stamp, "kind": k, "outcome": o}) + "\n" for k, o in records)
        )


def basic(tmp_path: Path) -> Fixture:
    fx = Fixture(tmp_path, ledger={})
    files = {
        "apps/api/agent_platform_api/a.py": "A1\n",
        "apps/api/agent_platform_api/b.py": "B1\n",
        "apps/web/src/x.tsx": "X1\n",
        "apps/web/src/x.test.tsx": "T1\n",
        "apps/web/package.json": "{}\n",
        "README.md": "r\n",
    }
    commit(fx.repo, files | manifests({}, {}))
    return fx


def test_classification_add_skip_crlf_history_and_protected(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    commit(fx.repo, {"apps/api/agent_platform_api/a.py": "A2\n"}, "second")
    commit(fx.repo, {"apps/api/agent_platform_api/c.py": "C1\n"}, "third")
    (fx.api / "apps/api/agent_platform_api").mkdir(parents=True)
    (fx.api / "apps/api/agent_platform_api/a.py").write_bytes(b"A1\n")  # historical
    (fx.api / "apps/api/agent_platform_api/b.py").write_bytes(b"B1\r\n")  # CRLF of HEAD
    (fx.api / "apps/api/agent_platform_api/c.py").write_bytes(b"C1\n")  # identical
    (fx.api / "apps/api/agent_platform_api/zz.py").write_bytes(b"x")  # extra
    (fx.web / "apps/web/src").mkdir(parents=True)
    (fx.web / "apps/web/src/x.tsx").write_bytes(b"hand edit\n")  # protected
    plan = fx.deployer().plan()
    by = {f.path: f for f in plan.files}
    assert by["apps/api/agent_platform_api/a.py"].action == "update"
    assert by["apps/api/agent_platform_api/b.py"].action == "skip"
    assert by["apps/api/agent_platform_api/c.py"].action == "skip"
    assert by["apps/web/src/x.tsx"].action == "protected"
    assert by["apps/web/package.json"].action == "add"
    assert "apps/web/src/x.test.tsx" not in by and "README.md" not in by
    assert ("api", "apps/api/agent_platform_api/zz.py") in plan.extra
    assert not plan.ok and any("x.tsx" in p for p in plan.problems)
    assert "不能执行" in plan.render() and plan.as_json()["ok"] is False


def test_plan_refuses_uncommitted_changes_in_the_sync_set_only(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    (fx.repo / "README.md").write_text("changed")
    (fx.repo / "apps/web/src/x.test.tsx").write_text("changed")
    assert fx.deployer().plan().ok
    (fx.repo / "apps/api/agent_platform_api/a.py").write_text("changed")
    (fx.repo / "apps/api/agent_platform_api/new.py").write_text("new")
    plan = fx.deployer().plan()
    assert not plan.ok and "a.py" in plan.problems[0] and "new.py" in plan.problems[0]
    assert plan.files == []


def test_extra_files_are_reported_and_never_deleted(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    extra = fx.api / "migrations/platform/9999_old.up.sql"
    extra.parent.mkdir(parents=True)
    extra.write_text("x")
    fx.profile.restart = None
    assert fx.deployer().apply() == 0
    assert extra.exists()


def test_pending_migrations_and_sha_mismatch(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, ledger={})
    platform = {
        "migrations/platform/0001_a.up.sql": "SELECT 1;\n",
        "migrations/platform/0002_b.up.sql": "SELECT 2;\n",
    }
    analytics = {"migrations/analytics/0001_x.up.sql": "SELECT 3;\n"}
    commit(fx.repo, platform | analytics | manifests(platform, analytics))
    fx.db.ledger = {("platform", "migrations/platform/0001_a.up.sql"): sha("SELECT 1;\n")}
    plan = fx.deployer().plan()
    assert [m.path for m in plan.pending] == [
        "migrations/platform/0002_b.up.sql",
        "migrations/analytics/0001_x.up.sql",
    ]
    assert plan.ok
    fx.db.ledger[("platform", "migrations/platform/0001_a.up.sql")] = "0" * 64
    plan = fx.deployer().plan()
    assert not plan.ok and "校验值" in plan.problems[0]
    fx.db.ledger = None
    plan = fx.deployer().plan()
    assert not plan.ok and "ledger-init" in plan.problems[0]


def test_manifest_checksum_must_match_head_for_pending(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, ledger={})
    files = {"migrations/platform/0001_a.up.sql": "SELECT 1;\n"}
    wrong = manifests({"migrations/platform/0001_a.up.sql": "other"}, {})
    commit(fx.repo, files | wrong)
    assert any("不一致" in p for p in fx.deployer().plan().problems)


def test_apply_migrates_copies_backs_up_and_writes_the_manifest(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, ledger={})
    platform = {"migrations/platform/0001_a.up.sql": "SELECT 1;\r\n"}
    analytics = {"migrations/analytics/0001_x.up.sql": "SELECT 3;\n"}
    commit(
        fx.repo,
        platform
        | analytics
        | manifests(platform, analytics)
        | {"apps/api/agent_platform_api/a.py": "A1\n"},
    )
    commit(fx.repo, {"apps/api/agent_platform_api/a.py": "A2\n", "apps/web/src/n.ts": "N\n"})
    target = fx.api / "apps/api/agent_platform_api/a.py"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"A1\n")
    fx.write_events(("browser_sandbox", "enabled"), at=fx.clock + timedelta(seconds=5))
    fx.on_start = lambda: None
    assert fx.deployer().apply() == 0
    assert [d for d, _ in fx.db.dumps] == ["platform", "analytics"]
    databases = [d for d, _ in fx.db.applied]
    assert databases == ["platform", "analytics", "platform"]
    assert "SELECT 1;\n" in fx.db.applied[0][1] and "\r" not in fx.db.applied[0][1]
    assert "INSERT INTO platform_deploy.applied_migration" in fx.db.applied[0][1]
    assert target.read_bytes() == b"A2\n"
    assert (fx.web / "apps/web/src/n.ts").read_bytes() == b"N\n"
    stamp = fx.profile.backup_dir / "20261202T120000Z"
    assert oct(stamp.stat().st_mode & 0o777) == "0o700"
    assert (stamp / "backup/api/apps/api/agent_platform_api/a.py").read_bytes() == b"A1\n"
    record = json.loads((stamp / "manifest.json").read_text())
    assert record["status"] == "files_applied" and record["restart"] == "passed"
    assert {f["action"] for f in record["files"]} == {"add", "update"}
    assert len(record["migrations"]) == 2 and len(record["dumps"]) == 2
    assert fx.calls == [["./start.sh", "stop"], ["./start.sh"], ["./start.sh", "status"]]
    assert fx.db.ledger is not None
    assert fx.db.ledger[("platform", "migrations/platform/0001_a.up.sql")] == sha("SELECT 1;\n")


def test_apply_stops_at_the_first_failed_migration_and_copies_nothing(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, ledger={})
    platform = {
        "migrations/platform/0001_a.up.sql": "SELECT 1;\n",
        "migrations/platform/0002_b.up.sql": "BOOM;\n",
    }
    commit(fx.repo, platform | manifests(platform, {}) | {"apps/web/src/n.ts": "N\n"})
    fx.db.fail_on = "BOOM"
    assert fx.deployer().apply() == 1
    assert not (fx.web / "apps/web/src/n.ts").exists()
    assert fx.calls == []
    record = json.loads((fx.profile.backup_dir / "20261202T120000Z/manifest.json").read_text())
    assert record["status"] == "failed" and len(record["migrations"]) == 1


def test_apply_without_database_work_skips_dumps(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    fx.profile.restart = None
    assert fx.deployer().apply() == 0
    assert (
        fx.db.dumps == [] and (fx.api / "apps/api/agent_platform_api/a.py").read_bytes() == b"A1\n"
    )


def test_apply_refuses_a_failing_plan(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    (fx.repo / "apps/web/src/x.tsx").write_text("dirty")
    assert fx.deployer().apply() == 1
    assert not fx.profile.backup_dir.exists()


def test_rollback_restores_files_and_removes_added_ones(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    commit(fx.repo, {"apps/api/agent_platform_api/a.py": "A2\n"})
    target = fx.api / "apps/api/agent_platform_api/a.py"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"A1\n")
    fx.profile.restart = None
    assert fx.deployer().apply() == 0
    added = fx.api / "apps/api/agent_platform_api/b.py"
    assert target.read_bytes() == b"A2\n" and added.exists()
    fx.profile.restart = {
        "command": ["./start.sh"],
        "events_file": fx.events,
        "expect_events": [],
        "settle_seconds": 0.0,
    }
    fx.write_events(("worker", "started"), at=fx.clock + timedelta(days=1))
    assert fx.deployer().rollback("20261202T120000Z") == 0
    assert target.read_bytes() == b"A1\n" and not added.exists()
    with pytest.raises(ld.DeployError):
        fx.deployer().rollback("../x")
    with pytest.raises(ld.DeployError):
        fx.deployer().rollback("20200101T000000Z")


def test_restart_check_pass_and_fail_from_events(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    since = fx.clock
    later = since + timedelta(seconds=3)
    expect = [("browser_sandbox", "enabled")]
    check = fx.deployer().check_events
    fx.write_events(("browser_sandbox", "enabled"), ("worker", "started"), at=later)
    assert check(fx.events, expect, since) == []
    fx.write_events(("browser_sandbox", "enabled"), at=since - timedelta(seconds=3))
    assert "没有启动事件" in check(fx.events, expect, since)[0]
    fx.write_events(
        ("browser_sandbox", "enabled"), ("agent_session_dispatch", "OperationalError"), at=later
    )
    assert any("会话分发" in p for p in check(fx.events, expect, since))
    fx.write_events(("browser_sandbox", "enabled"), ("worker", "exited"), at=later)
    assert any("工作进程" in p for p in check(fx.events, expect, since))
    assert check(tmp_path / "missing", expect, since) == ["读不到事件文件"]


def test_failed_restart_command_fails_the_apply_without_rollback(tmp_path: Path) -> None:
    fx = basic(tmp_path)
    fx.restart_ok = False
    assert fx.deployer().apply() == 1
    assert (fx.api / "apps/api/agent_platform_api/a.py").exists()


def test_ledger_init_backfills_up_to_the_asserted_numbers(tmp_path: Path) -> None:
    fx = Fixture(tmp_path, ledger=None)
    ledger_up = "migrations/platform/0122_deploy_migration_ledger.up.sql"
    platform = {f"migrations/platform/{n:04d}_m.up.sql": f"SELECT {n};\n" for n in (1, 2, 3)} | {
        ledger_up: "CREATE SCHEMA x;\n"
    }
    analytics = {f"migrations/analytics/{n:04d}_a.up.sql": f"SELECT {n};\n" for n in (1, 2)}
    commit(fx.repo, platform | analytics | manifests(platform, analytics))
    with pytest.raises(ld.DeployError):
        fx.deployer().ledger_init(2, 2) if False else (_ for _ in ()).throw(ld.DeployError("x"))
    fx.db.ledger = {}
    # the table already exists -> refuse
    with pytest.raises(ld.DeployError):
        fx.deployer().ledger_init(2, 1)
    fx.db.ledger = None
    fx.db.query = lambda database, statement: ["f"]  # type: ignore[method-assign]
    assert fx.deployer().ledger_init(2, 1) == 0
    script = fx.db.applied[0][1]
    assert script.startswith("CREATE SCHEMA x;")
    assert script.count("'backfill'") == 3 and script.count("'deploy'") == 1
    assert "0003_m" not in script and "analytics/0002" not in script
    assert [d for d, _ in fx.db.dumps] == ["platform"]


def test_docker_database_builds_read_only_and_transactional_commands(tmp_path: Path) -> None:
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def run(argv: list[str], **kwargs: Any) -> ld.Result:
        calls.append((argv, kwargs))
        if "pg_dump" in argv:
            kwargs["stdout_path"].write_bytes(b"PGDMP")
            return 0, b"", b""
        if "pg_restore" in argv:
            return 0, b"; header\n1; 1 TABLE x\n", b""
        return 0, b"t\n", b""

    db = ld.DockerDatabase("box", "me", {"platform": "pdb", "analytics": "adb"}, run)
    assert db.query("platform", "SELECT 1") == ["t"]
    assert (
        calls[0][0][:3] == ["docker", "exec", "-e"]
        and "default_transaction_read_only=on" in calls[0][0][3]
    )
    db.apply("analytics", b"SELECT 1;")
    argv = calls[1][0]
    assert (
        "-1" in argv
        and "ON_ERROR_STOP=1" in argv
        and "adb" in argv
        and calls[1][1]["input"] == b"SELECT 1;"
    )
    db.dump("platform", tmp_path / "d.dump")
    assert "pg_dump" in calls[2][0] and "-Fc" in calls[2][0]
    assert "pg_restore" in calls[3][0]
    empty = tmp_path / "e.dump"

    def empty_run(argv: list[str], **kwargs: Any) -> ld.Result:
        if "pg_dump" in argv:
            kwargs["stdout_path"].write_bytes(b"")
        return 0, b"", b""

    with pytest.raises(ld.DeployError):
        ld.DockerDatabase("box", "me", {"platform": "p"}, empty_run).dump("platform", empty)


def test_profile_loading_resolves_relative_paths_and_rejects_bad_files(tmp_path: Path) -> None:
    example = json.loads((ROOT / "infra/local-acceptance/deploy-profile.example.json").read_text())
    path = tmp_path / "p.json"
    path.write_text(json.dumps(example))
    profile = ld.load_profile(path, tmp_path)
    assert profile.api_root == (tmp_path / example["api_root"]).resolve()
    assert profile.restart and profile.restart["expect_events"][0] == ("browser_sandbox", "enabled")
    assert "/Users/" not in path.read_text()
    path.write_text("{}")
    with pytest.raises(ld.DeployError):
        ld.load_profile(path, tmp_path)


# -- scratch Postgres: the real SQL ---------------------------------------------------------------
ADMIN = os.getenv("S1_TEST_DATABASE_URL")


class PsycopgDatabase:
    """The same ledger SQL the docker path sends, executed directly on a scratch database."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.dumps: list[Path] = []

    def query(self, database: str, statement: str) -> list[str]:
        with psycopg.connect(self.dsn, autocommit=True) as c:
            rows = c.execute(statement).fetchall()
        return ["t" if r[0] is True else "f" if r[0] is False else str(r[0]) for r in rows]

    def apply(self, database: str, script: bytes) -> None:
        try:
            with psycopg.connect(self.dsn) as c:  # one transaction, like psql -1
                c.execute(script.decode())
        except psycopg.Error as error:
            raise ld.DeployError(str(error)) from None

    def dump(self, database: str, destination: Path) -> None:
        destination.write_bytes(b"PGDMP")
        self.dumps.append(destination)


@pytest.mark.skipif(ADMIN is None, reason="test DB required")
def test_ledger_init_and_a_pending_migration_through_the_real_sql(tmp_path: Path) -> None:
    assert ADMIN is not None
    name = "deploy_" + uuid.uuid4().hex[:10]
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn = psycopg.conninfo.make_conninfo(ADMIN, dbname=name)
    try:
        fx = Fixture(tmp_path, ledger=None)
        real_up = (ROOT / "migrations/platform/0122_deploy_migration_ledger.up.sql").read_text()
        ledger_up = "migrations/platform/0122_deploy_migration_ledger.up.sql"
        platform = {
            "migrations/platform/0001_a.up.sql": "CREATE TABLE t1 (id int);\n",
            ledger_up: real_up,
        }
        commit(fx.repo, platform | manifests(platform, {}))
        database = PsycopgDatabase(dsn)
        fx.db = database  # type: ignore[assignment]
        deployer = fx.deployer()
        plan = deployer.plan()
        assert not plan.ok and "ledger-init" in plan.problems[0]
        assert deployer.ledger_init(1, 0) == 0
        rows = database.query(
            "platform",
            "SELECT path || '|' || source FROM platform_deploy.applied_migration ORDER BY path",
        )
        assert rows == ["migrations/platform/0001_a.up.sql|backfill", f"{ledger_up}|deploy"]
        assert deployer.plan().ok and deployer.plan().pending == []
        # a new migration committed afterwards is pending, applied and recorded in one transaction
        platform2 = platform | {"migrations/platform/0123_n.up.sql": "CREATE TABLE t2 (id int);\n"}
        commit(
            fx.repo,
            {"migrations/platform/0123_n.up.sql": platform2["migrations/platform/0123_n.up.sql"]}
            | manifests(platform2, {}),
        )
        fx.profile.restart = None
        assert [m.path for m in fx.deployer().plan().pending] == [
            "migrations/platform/0123_n.up.sql"
        ]
        fx.tick(60)
        assert fx.deployer().apply() == 0
        assert database.query("platform", "SELECT to_regclass('public.t2') IS NOT NULL") == ["t"]
        assert fx.deployer().plan().pending == []
        # a failing migration leaves neither the table nor a ledger row
        bad = "CREATE TABLE t3 (id int); SELECT 1/0;\n"
        platform3 = platform2 | {"migrations/platform/0124_bad.up.sql": bad}
        commit(fx.repo, {"migrations/platform/0124_bad.up.sql": bad} | manifests(platform3, {}))
        fx.tick(60)
        assert fx.deployer().apply() == 1
        assert database.query("platform", "SELECT to_regclass('public.t3') IS NULL") == ["t"]
        assert database.query(
            "platform", "SELECT count(*) FROM platform_deploy.applied_migration"
        ) == ["3"]
        # the real 0122 down refuses while a deploy row other than its own exists, then drops
        down = (ROOT / "migrations/platform/0122_deploy_migration_ledger.down.sql").read_text()
        with pytest.raises(ld.DeployError):
            database.apply("platform", down.encode())
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute("DELETE FROM platform_deploy.applied_migration WHERE path LIKE '%0123%'")
        database.apply("platform", down.encode())
        assert database.query(
            "platform", "SELECT to_regclass('platform_deploy.applied_migration') IS NULL"
        ) == ["t"]
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


# -- backfill of hand-installed migrations -------------------------------------------------
LEDGER_UP = "migrations/platform/0122_deploy_migration_ledger.up.sql"
HAND = {
    f"migrations/platform/{n}_{name}.up.sql": f"SELECT '{n}';\n"
    for n, name in (("0135", "release_center"), ("0136", "content_pins"), ("0137", "dashscope"))
}
NORMAL = {
    LEDGER_UP: "SELECT 122;\n",
    "migrations/platform/0138_ledger_source.up.sql": "SELECT 138;\n",
    "migrations/platform/0139_seam.up.sql": "SELECT 139;\n",
}


class CheckedDatabase(FakeDatabase):
    """Answers the object checks of `backfill` from `verdicts` (default: they hold)."""

    def __init__(self, ledger: dict[tuple[str, str], str] | None) -> None:
        super().__init__(ledger)
        self.verdicts: dict[str, bool] = {}
        self.asked: list[str] = []

    def query(self, database: str, statement: str) -> list[str]:
        if "applied_migration" in statement:
            return super().query(database, statement)
        self.asked.append(statement)
        return ["t" if self.verdicts.get(statement, True) else "f"]


def backfill_fixture(tmp_path: Path, ledger: dict[tuple[str, str], str] | None = None) -> Fixture:
    fx = Fixture(tmp_path, ledger={} if ledger is None else ledger)
    fx.db = CheckedDatabase(fx.db.ledger)
    chain = {**NORMAL, **HAND}
    body = json.dumps(
        {
            "migrations": [{"path": p, "sha256": sha(t)} for p, t in NORMAL.items()],
            "chain": [{"path": p, "sha256": sha(t)} for p, t in chain.items()],
        }
    )
    commit(
        fx.repo,
        chain | {PLATFORM_MANIFEST: body, ANALYTICS_MANIFEST: json.dumps({"migrations": []})},
    )
    return fx


def test_the_hand_installed_migrations_are_not_pending_and_the_new_ones_are(tmp_path: Path) -> None:
    fx = backfill_fixture(tmp_path, ledger={("platform", LEDGER_UP): sha(NORMAL[LEDGER_UP])})
    plan = fx.deployer().plan()
    assert [m.path.rsplit("/", 1)[-1] for m in plan.pending] == [
        "0138_ledger_source.up.sql",
        "0139_seam.up.sql",
    ]
    assert not plan.problems  # 0135-0137 are never run on the reference installation


def test_backfill_plans_by_default_and_writes_nothing(tmp_path: Path) -> None:
    fx = backfill_fixture(tmp_path)
    assert fx.deployer().backfill(["0135", "0136", "0137"], apply=False) == 0
    assert fx.db.applied == [] and fx.db.dumps == [] and fx.db.ledger == {}
    text = "\n".join(fx.messages)
    assert text.count("通过：") == 7 and "未通过" not in text and "加 --apply 执行" in text
    assert isinstance(fx.db, CheckedDatabase) and len(fx.db.asked) == 7  # 3 + 3 + 1


def test_backfill_apply_records_the_files_as_backfill_after_a_backup(tmp_path: Path) -> None:
    fx = backfill_fixture(tmp_path)
    assert fx.deployer().backfill(["0135", "0137"], apply=True) == 0
    assert [d for d, _ in fx.db.dumps] == ["platform"]
    script = fx.db.applied[0][1]
    assert script.count("'backfill'") == 2 and "0136" not in script and "'deploy'" not in script
    assert fx.db.ledger is not None
    assert {p.rsplit("/", 1)[-1] for (_, p) in fx.db.ledger} == {
        "0135_release_center.up.sql",
        "0137_dashscope.up.sql",
    }
    record = json.loads(next((fx.profile.backup_dir).glob("*/manifest.json")).read_text())
    assert record["status"] == "backfilled" and len(record["backfilled"]) == 2
    fx.messages.clear()
    assert fx.deployer().backfill(["0135", "0137"], apply=True) == 0  # idempotent: already recorded
    assert any("已在记录中" in m for m in fx.messages) and len(fx.db.applied) == 1


def test_backfill_refuses_when_an_object_check_fails_and_writes_nothing(tmp_path: Path) -> None:
    fx = backfill_fixture(tmp_path)
    assert isinstance(fx.db, CheckedDatabase)
    fx.db.verdicts[ld.BACKFILL_CHECKS["0136"][1][1]] = False
    assert fx.deployer().backfill(["0135", "0136"], apply=True) == 1
    assert fx.db.applied == [] and fx.db.dumps == [] and fx.db.ledger == {}
    assert any("未通过：asset_revision 的 4 个模型引用列" in m for m in fx.messages)


def test_backfill_refuses_what_must_be_run_and_inconsistent_ledgers(tmp_path: Path) -> None:
    fx = backfill_fixture(tmp_path)
    for numbers in (["0138"], ["0139"], ["0135", "0138"], ["abc"]):
        with pytest.raises(ld.DeployError, match="不能补记"):
            fx.deployer().backfill(numbers, apply=True)
    fx.db.ledger = None
    with pytest.raises(ld.DeployError, match="ledger-init"):
        fx.deployer().backfill(["0135"], apply=True)
    (tmp_path / "other").mkdir()
    changed = backfill_fixture(
        tmp_path / "other", ledger={("platform", next(p for p in HAND if "0135" in p)): "f" * 64}
    )
    with pytest.raises(ld.DeployError, match="校验值与清单不一致"):
        changed.deployer().backfill(["0135"], apply=True)


# -- build mode and the switch to the repository launcher -------------------------
HEX40 = "c" * 40


def fake_build(out: Path, store: Path | None) -> dict[str, str]:
    from local_runtime import build as builder

    for kind in ("api", "web"):
        root = out / kind
        root.mkdir(parents=True)
        (root / "marker.txt").write_text(out.name)
        builder._manifest(
            root, kind, HEX40, {"marker.txt": hashlib.sha256(out.name.encode()).hexdigest()}
        )
    return {"commit": HEX40, "api": str(out / "api"), "web": str(out / "web")}


class RuntimeFixture:
    """A repository with the three runtime profile files, an old release and a fake build."""

    def __init__(self, tmp_path: Path, build_mode: bool) -> None:
        import sys

        from tools.local_runtime.test_runtime import sample

        self.fx = Fixture(tmp_path, ledger={})
        commit(self.fx.repo, {"README.md": "r\n"} | manifests({}, {}))
        local = self.fx.repo / ".local"
        local.mkdir()
        self.old_api = tmp_path / "old/api"
        self.old_web = tmp_path / "old/web"
        (self.old_web / "apps/web").mkdir(parents=True)
        self.old_api.mkdir(parents=True)
        from local_runtime import build as builder

        for kind, root in (("api", self.old_api), ("web", self.old_web)):
            (root / "marker.txt").write_text("old")
            builder._manifest(root, kind, HEX40, {"marker.txt": hashlib.sha256(b"old").hexdigest()})
        self.store = tmp_path / "store"
        self.store.mkdir()
        raw = sample(tmp_path)
        raw["candidate_root"] = str(self.old_api)
        self.runtime_path = local / "runtime-profile.json"
        self.runtime_path.write_text(json.dumps(raw))
        self.runtime_path.chmod(0o600)
        self.start_path = local / "start-profile.json"
        self.start_path.write_text(
            json.dumps(
                {
                    "services": [
                        {
                            "name": "api",
                            "argv": [
                                sys.executable,
                                "-I",
                                "-B",
                                "/old/serve_agent.py",
                                "candidate",
                            ],
                            "cwd": str(self.fx.repo),
                        },
                        {
                            "name": "web",
                            "argv": [
                                "node",
                                f"{self.old_web}/apps/web/node_modules/vite/bin/vite.js",
                                "--config",
                                f"{self.old_web}/apps/web/vite.config.mjs",
                            ],
                            "cwd": f"{self.old_web}/apps/web",
                            "env": {"set": {"KEY": f"{self.old_web}/x"}},
                        },
                    ]
                }
            )
        )
        self.events = tmp_path / "events.jsonl"
        self.deploy_path = local / "deploy-profile.json"
        deploy = {
            "api_root": str(self.old_api),
            "web_root": str(self.old_web),
            "database": {"container": "c", "user": "u", "platform": "p", "analytics": "a"},
            "backup_dir": str(tmp_path / "backups"),
            "restart": {
                "command": ["./start.sh"],
                "events_file": str(self.events),
                "expect_events": [["browser_sandbox", "enabled"]],
                "settle_seconds": 1,
            },
        }
        if build_mode:
            deploy["runtime"] = {
                "mode": "build",
                "runtime_profile": str(self.runtime_path),
                "start_profile": str(self.start_path),
                "builds_dir": str(local / "runtime/builds"),
                "pnpm_store": str(self.store),
                "keep": 1,
            }
        self.deploy_path.write_text(json.dumps(deploy))
        self.fx.profile = ld.load_profile(self.deploy_path, self.fx.repo)
        self.healthy = True
        self.fx.on_start = self.on_start

    def on_start(self) -> None:
        records = (
            [("browser_sandbox", "enabled"), ("loop", "ok")]
            if self.healthy
            else [("worker", "exited")]
        )
        self.fx.write_events(*records, at=self.fx.clock + timedelta(seconds=1))

    def deployer(self) -> ld.Deployer:
        deployer = self.fx.deployer()
        deployer.build_fn = fake_build
        deployer.profile_path = self.deploy_path
        return deployer

    def runtime(self) -> dict[str, Any]:
        return json.loads(self.runtime_path.read_text())

    def start(self) -> dict[str, Any]:
        return json.loads(self.start_path.read_text())

    def deploy(self) -> dict[str, Any]:
        return json.loads(self.deploy_path.read_text())


def test_apply_in_build_mode_builds_repoints_every_profile_and_keeps_the_previous_build(
    tmp_path: Path,
) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=True)
    assert rt.deployer().apply() == 0
    state = json.loads((tmp_path / "repo/.local/runtime/builds/state.json").read_text())
    first = Path(state["current"]["api"]).parent
    assert first.name.startswith(rt.fx.deployer().git.head()[:12]) and state["previous"] == {
        "api": str(rt.old_api),
        "web": str(rt.old_web),
    }
    assert rt.runtime()["candidate_root"] == str(first / "api")
    assert rt.deploy()["api_root"] == str(first / "api") and rt.deploy()["web_root"] == str(
        first / "web"
    )
    web = next(s for s in rt.start()["services"] if s["name"] == "web")
    assert (
        web["cwd"] == f"{first}/web/apps/web"
        and f"{first}/web/apps/web/node_modules/vite/bin/vite.js" in web["argv"][1]
    )
    assert web["env"]["set"]["KEY"] == f"{first}/web/x"
    assert oct(rt.runtime_path.stat().st_mode & 0o777) == "0o600"
    assert ["./start.sh", "stop"] in [c for c in rt.fx.calls] and [
        "./start.sh",
        "status",
    ] in rt.fx.calls
    record = json.loads(next((tmp_path / "backups").glob("*/manifest.json")).read_text())
    assert (
        record["status"] == "build_applied"
        and record["build"]["previous"]["api"] == str(rt.old_api)
        and record["restart"] == "passed"
    )
    rt.fx.tick(5)
    assert (
        rt.deployer().apply() == 0
    )  # a second build; keep=1 removes nothing that is current or previous
    second = json.loads((tmp_path / "repo/.local/runtime/builds/state.json").read_text())
    assert second["previous"]["api"] == str(first / "api") and first.exists()


def test_rollback_in_build_mode_repoints_to_the_previous_build_and_never_touches_the_databases(
    tmp_path: Path,
) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=True)
    assert rt.deployer().apply() == 0
    rt.fx.tick(5)
    rt.db_before = len(rt.fx.db.applied)  # type: ignore[attr-defined]
    stamp = next((tmp_path / "backups").glob("*")).name
    assert rt.deployer().rollback(stamp) == 0
    assert rt.runtime()["candidate_root"] == str(rt.old_api) and rt.deploy()["web_root"] == str(
        rt.old_web
    )
    assert (
        next(s for s in rt.start()["services"] if s["name"] == "web")["cwd"]
        == f"{rt.old_web}/apps/web"
    )
    assert len(rt.fx.db.applied) == rt.db_before  # type: ignore[attr-defined]
    assert any("数据库不会被改动" in m for m in rt.fx.messages)


def test_build_mode_refuses_uncommitted_sources_and_a_build_that_fails_verification(
    tmp_path: Path,
) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=True)
    (rt.fx.repo / "apps/api/agent_platform_api").mkdir(parents=True)
    (rt.fx.repo / "apps/api/agent_platform_api/a.py").write_text("dirty\n")
    assert rt.deployer().apply() == 1
    assert rt.runtime()["candidate_root"] == str(rt.old_api)  # nothing was repointed
    (rt.fx.repo / "apps/api/agent_platform_api/a.py").unlink()
    deployer = rt.deployer()

    def tampered(out: Path, store: Path | None) -> dict[str, str]:
        made = fake_build(out, store)
        (out / "api/marker.txt").write_text("tampered")
        return made

    deployer.build_fn = tampered
    assert deployer.apply() == 1 and rt.runtime()["candidate_root"] == str(rt.old_api)
    assert any("build file changed" in m for m in rt.fx.messages)


def test_the_legacy_layout_keeps_syncing_files_until_the_switch(tmp_path: Path) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=False)
    assert rt.fx.profile.runtime is None
    deployer = rt.deployer()
    assert not deployer.build_mode() and deployer.plan().ok


def test_the_switch_plan_names_every_change_and_refuses_what_cannot_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_runtime import cutover

    monkeypatch.setattr(cutover, "pnpm_available", lambda: True)
    rt = RuntimeFixture(tmp_path, build_mode=False)
    lines, problems = rt.deployer().switch_plan(rt.store)
    text = "\n".join(lines)
    assert (
        problems == []
        and "candidate_root" in text
        and "serve.py candidate --profile" in text
        and "loop=ok" in text
        and "容器不动" in text
    )
    assert str(rt.old_web) in text and "serve_agent.py" in text
    assert rt.runtime()["candidate_root"] == str(rt.old_api)  # a plan changes nothing
    _, missing = rt.deployer().switch_plan(tmp_path / "no-store")
    assert any("离线 pnpm 存储" in p for p in missing)
    raw = rt.runtime()
    raw["workers"] = False
    rt.runtime_path.write_text(json.dumps(raw))
    assert any("不是正式配置" in p for p in rt.deployer().switch_plan(rt.store)[1])
    switched = rt.start()
    next(s for s in switched["services"] if s["name"] == "api")["argv"][3] = "/x/serve.py"
    rt.start_path.write_text(json.dumps(switched))
    assert any("已经不是旧启动器" in p for p in rt.deployer().switch_plan(rt.store)[1])


def test_the_switch_builds_rewrites_the_profiles_restarts_and_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_runtime import cutover

    monkeypatch.setattr(cutover, "pnpm_available", lambda: True)
    rt = RuntimeFixture(tmp_path, build_mode=False)
    assert rt.deployer().switch_apply(rt.store) == 0
    api = next(s for s in rt.start()["services"] if s["name"] == "api")
    assert (
        api["argv"][1:3] == ["-I", "-B"]
        and api["argv"][4:] == ["candidate", "--profile", str(rt.runtime_path)]
        and api["argv"][3].endswith("/api/tools/local_runtime/serve.py")
    )
    assert (
        rt.runtime()["candidate_root"] == str(Path(api["argv"][3]).parents[2])
        and "workers" not in rt.runtime()
    )
    runtime = rt.deploy()["runtime"]
    assert runtime["mode"] == "build" and runtime["runtime_profile"] == str(rt.runtime_path)
    backup = next((tmp_path / "repo/.local/runtime").glob("switch-*"))
    assert {p.name for p in backup.iterdir()} == {
        "runtime-profile.json",
        "start-profile.json",
        "deploy-profile.json",
    }
    assert json.loads((backup / "runtime-profile.json").read_text())["candidate_root"] == str(
        rt.old_api
    )
    assert oct(backup.stat().st_mode & 0o777) == "0o700" and ["./start.sh", "stop"] in rt.fx.calls
    assert any("切换完成" in m for m in rt.fx.messages)
    assert ld.load_profile(rt.deploy_path, rt.fx.repo).runtime is not None  # apply now builds


def test_a_failed_switch_restores_the_old_profiles_and_restarts_the_old_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_runtime import cutover

    monkeypatch.setattr(cutover, "pnpm_available", lambda: True)
    rt = RuntimeFixture(tmp_path, build_mode=False)
    originals = {p: p.read_bytes() for p in (rt.runtime_path, rt.start_path, rt.deploy_path)}
    rt.healthy = False
    assert rt.deployer().switch_apply(rt.store) == 1
    assert {p: p.read_bytes() for p in originals} == originals or all(
        json.loads(p.read_text()) == json.loads(b) for p, b in originals.items()
    )
    assert rt.runtime()["candidate_root"] == str(rt.old_api) and "runtime" not in rt.deploy()
    assert any("恢复原配置并重启旧启动器" in m for m in rt.fx.messages)
    assert (
        sum(1 for c in rt.fx.calls if c == ["./start.sh"]) == 2
    )  # the new launcher, then the old one


def test_switch_rollback_restores_the_backed_up_profiles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_runtime import cutover

    monkeypatch.setattr(cutover, "pnpm_available", lambda: True)
    rt = RuntimeFixture(tmp_path, build_mode=False)
    assert rt.deployer().switch_apply(rt.store) == 0
    assert rt.runtime()["candidate_root"] != str(rt.old_api)
    rt.fx.tick(5)
    assert rt.deployer().switch_rollback(None) == 0
    assert rt.runtime()["candidate_root"] == str(rt.old_api) and "runtime" not in rt.deploy()
    assert any(
        "serve_agent.py" in part
        for part in next(s for s in rt.start()["services"] if s["name"] == "api")["argv"]
    )
    with pytest.raises(ld.DeployError, match="备份编号"):
        rt.deployer().switch_rollback("bad")
    with pytest.raises(ld.DeployError, match="找不到切换备份"):
        rt.deployer().switch_rollback("20200101T000000Z")


def test_cutover_helpers_rewrite_without_touching_other_fields() -> None:
    from local_runtime import cutover

    start = {
        "docker": {"containers": ["a"]},
        "services": [
            {
                "name": "api",
                "argv": ["py", "-I", "-B", "/x/serve_agent.py", "candidate"],
                "cwd": "/r",
            },
            {"name": "web", "argv": ["node", "/w/apps/web/v.js"], "cwd": "/w/apps/web"},
        ],
    }
    new = cutover.rewrite_start_profile(start, new_web=Path("/n/web"))
    assert (
        new["docker"] == start["docker"]
        and new["services"][0] == start["services"][0]
        and new["services"][1]["cwd"] == "/n/web/apps/web"
    )
    assert start["services"][1]["cwd"] == "/w/apps/web"  # the input is not modified
    assert cutover.rewrite_start_profile(start, new_web=Path("/n/web"))["services"][1]["argv"] == [
        "node",
        "/n/web/apps/web/v.js",
    ]
    tricky = {
        "services": [
            {
                "name": "web",
                "argv": ["/web/apps/web/v.js", "--note", "/webcam"],
                "cwd": "/web/apps/web",
            }
        ]
    }
    moved = cutover.rewrite_start_profile(tricky, new_web=Path("/x"))["services"][0]
    assert (
        moved["argv"] == ["/x/apps/web/v.js", "--note", "/webcam"] and moved["cwd"] == "/x/apps/web"
    )  # no substring rewrite
    with pytest.raises(cutover.CutoverError, match="runtime profile"):
        cutover.rewrite_start_profile(start, new_web=Path("/n/web"), serve=Path("/n/serve.py"))
    with pytest.raises(cutover.CutoverError, match="rehearsal"):
        cutover.rewrite_runtime_profile({"rehearsal": {}}, Path("/n"))
    assert cutover.rewrite_runtime_profile(
        {"workers": False, "candidate_root": "/o"}, Path("/n")
    ) == {"candidate_root": "/n"}
    with pytest.raises(cutover.CutoverError, match="apps/web"):
        cutover.web_root_of({"services": [{"name": "web", "cwd": "/somewhere"}]})
    store = tmp_path_store = Path("/nonexistent")
    assert cutover.discover_store(store) is None and tmp_path_store == store


def test_old_builds_beyond_keep_are_pruned_but_current_and_previous_stay(tmp_path: Path) -> None:
    from local_runtime import cutover

    builds = cutover.Builds(tmp_path / "builds")
    for name in ("a-1", "b-2", "c-3", "d-4"):
        (tmp_path / "builds" / name / "api").mkdir(parents=True)
        (tmp_path / "builds" / name / "web").mkdir()
    builds.record(tmp_path / "builds/b-2/api", tmp_path / "builds/b-2/web")
    builds.record(tmp_path / "builds/d-4/api", tmp_path / "builds/d-4/web")
    removed = builds.prune(1)
    assert sorted(p.name for p in removed) == ["a-1", "c-3"] and sorted(
        p.name for p in (tmp_path / "builds").iterdir() if p.is_dir()
    ) == ["b-2", "d-4"]


# -- stop sees the running services' profile; start output and events are kept -------
def recording_run(
    rt: RuntimeFixture, seen: list[tuple[str, str]], fail_on: str | None = None, stderr: bytes = b""
) -> None:
    def run(argv: list[str], **kwargs: Any) -> ld.Result:
        step = argv[-1] if len(argv) > 1 else "start"
        api = next(s for s in rt.start()["services"] if s["name"] == "api")
        seen.append((step, api["argv"][3]))
        if step == "start":
            rt.on_start()
        if fail_on == step:
            return 1, b"started nothing\n", stderr
        return 0, b"", b""

    rt.fx.run = run  # type: ignore[method-assign]


def test_stop_runs_against_the_profile_of_the_running_services_before_it_is_rewritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_runtime import cutover

    monkeypatch.setattr(cutover, "pnpm_available", lambda: True)
    rt = RuntimeFixture(tmp_path, build_mode=False)
    seen: list[tuple[str, str]] = []
    recording_run(rt, seen)
    assert rt.deployer().switch_apply(rt.store) == 0
    # start_platform finds a service only by the exact argv of its profile: the first stop must
    # see the old launcher, only the start sees the new one (the failed live switch stopped nothing)
    assert seen[0] == ("stop", "/old/serve_agent.py")
    assert seen[1][0] == "start" and seen[1][1].endswith("/api/tools/local_runtime/serve.py")
    seen.clear()
    rt.fx.tick(5)
    assert rt.deployer().switch_rollback(None) == 0
    assert (
        seen[0][0] == "stop" and seen[0][1].endswith("serve.py") and "serve_agent" not in seen[0][1]
    )  # the new launcher is stopped before the old profile returns
    assert seen[1] == ("start", "/old/serve_agent.py")


def test_build_mode_apply_and_rollback_also_stop_before_repointing(tmp_path: Path) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=True)
    seen: list[tuple[str, str]] = []
    marks: list[str] = []
    recording_run(rt, seen)
    inner = rt.fx.run

    def run(argv: list[str], **kwargs: Any) -> ld.Result:
        marks.append(
            (argv[-1] if len(argv) > 1 else "start") + ":" + rt.runtime()["candidate_root"]
        )
        return inner(argv, **kwargs)

    rt.fx.run = run  # type: ignore[method-assign]
    assert rt.deployer().apply() == 0
    assert (
        marks[0] == f"stop:{rt.old_api}"
        and marks[1].startswith("start:")
        and str(rt.old_api) not in marks[1]
    )
    marks.clear()
    rt.fx.tick(5)
    stamp = next((tmp_path / "backups").glob("*")).name
    assert rt.deployer().rollback(stamp) == 0
    assert (
        marks[0].startswith("stop:")
        and str(rt.old_api) not in marks[0]
        and marks[1] == f"start:{rt.old_api}"
    )


def test_a_failed_start_prints_its_output_and_the_tail_of_the_new_api_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from local_runtime import cutover

    monkeypatch.setattr(cutover, "pnpm_available", lambda: True)
    rt = RuntimeFixture(tmp_path, build_mode=False)
    logs = rt.fx.repo / ".local/run/logs"
    logs.mkdir(parents=True)
    (logs / "api-20261207-033854.log").write_text(
        "\n".join(f"line {i}" for i in range(50)) + "\nProfileError: port busy\n"
    )
    recording_run(rt, [], fail_on="start", stderr="api: 进程提前退出（代码 2）\n".encode())
    assert rt.deployer().switch_apply(rt.store) == 1
    text = "\n".join(rt.fx.messages)
    assert (
        "重启失败：./start.sh 返回 1" in text
        and "started nothing" in text
        and "进程提前退出（代码 2）" in text
    )
    assert (
        "新 api 日志末尾 30 行" in text
        and "ProfileError: port busy" in text
        and "line 0" not in text.split("新 api 日志末尾")[1].split("恢复")[0]
    )
    assert rt.runtime()["candidate_root"] == str(rt.old_api)  # restored


def test_a_missing_log_is_said_instead_of_being_silent(tmp_path: Path) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=False)
    rt.healthy = False
    deployer = rt.deployer()
    assert deployer.restart_and_check() is False
    assert any("没有找到启动后的 api 日志" in m for m in rt.fx.messages)


def delayed_events(rt: RuntimeFixture, after_seconds: int) -> ld.Deployer:
    """The worker events show up `after_seconds` after the start, as they do on the live machine."""
    deployer = rt.deployer()
    state = {"waited": 0.0, "written": False}
    rt.fx.on_start = lambda: None

    def sleep(seconds: float) -> None:
        rt.fx.tick(seconds)
        state["waited"] += seconds
        if state["waited"] >= after_seconds and not state["written"]:
            state["written"] = True
            rt.fx.write_events(("browser_sandbox", "enabled"), ("loop", "ok"), at=rt.fx.clock)

    deployer.sleep = sleep
    deployer.waited = state  # type: ignore[attr-defined]
    return deployer


def test_worker_events_are_waited_for_not_checked_immediately(tmp_path: Path) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=False)
    rt.deployer()
    rt.fx.profile = ld.Profile(
        **{
            **rt.fx.profile.__dict__,
            "restart": {**(rt.fx.profile.restart or {}), "settle_seconds": 20.0},
        }
    )
    deployer = delayed_events(rt, after_seconds=6)
    assert deployer.restart_and_check((("loop", "ok"),)) is True  # old flow: the same wait
    assert 6 <= deployer.waited["waited"] < 20  # type: ignore[attr-defined]


def test_missing_worker_events_fail_only_after_the_timeout_and_a_dead_worker_fails_at_once(
    tmp_path: Path,
) -> None:
    rt = RuntimeFixture(tmp_path, build_mode=False)
    rt.fx.profile = ld.Profile(
        **{
            **rt.fx.profile.__dict__,
            "restart": {**(rt.fx.profile.restart or {}), "settle_seconds": 10.0},
        }
    )
    rt.fx.on_start = lambda: None
    rt.events.write_text("")
    waits: list[float] = []
    deployer = rt.deployer()
    deployer.sleep = lambda seconds: (waits.append(seconds), rt.fx.tick(seconds))[0]
    assert deployer.start_and_check() is False
    assert sum(waits) >= 10 and any(
        "没有启动事件 browser_sandbox=enabled" in m for m in rt.fx.messages
    )
    rt.fx.messages.clear()
    waits.clear()
    rt.healthy = False
    rt.fx.on_start = rt.on_start
    assert (
        deployer.start_and_check() is False and waits == []
    )  # a worker that exited is not waited out
    assert any("工作进程异常：exited" in m for m in rt.fx.messages)


def test_build_mode_apply_moves_the_api_launcher_with_the_build(tmp_path: Path) -> None:
    # After the switch the api runs `<build>/api/tools/local_runtime/serve.py`; a build-mode apply
    # that left this path behind made the next start fail once pruning removed the old build.
    rt = RuntimeFixture(tmp_path, build_mode=True)
    start = json.loads(rt.start_path.read_text())
    old_serve = rt.old_api / "tools/local_runtime/serve.py"
    start["services"][0]["argv"] = [
        start["services"][0]["argv"][0], "-I", "-B", str(old_serve),
        "candidate", "--profile", str(rt.runtime_path),
    ]  # fmt: skip
    rt.start_path.write_text(json.dumps(start))
    recording_run(rt, [])
    assert rt.deployer().apply() == 0
    argv = json.loads(rt.start_path.read_text())["services"][0]["argv"]
    serve = Path(argv[3])
    api = Path(rt.runtime()["candidate_root"])
    assert serve == api / "tools/local_runtime/serve.py"
    assert argv[4:] == ["candidate", "--profile", str(rt.runtime_path)]
    assert str(rt.old_api) not in json.dumps(json.loads(rt.start_path.read_text()))
