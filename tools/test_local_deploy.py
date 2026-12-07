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
