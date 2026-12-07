"""One-command local deployment of the committed HEAD (stdlib only; shells out to git and docker).

Commands: `plan` (default, read-only), `apply`, `rollback <stamp>`, `ledger-init` and
`backfill <numbers> [--apply]` (records hand-installed migrations after live object checks) and
`build --out <dir> [--commit HEAD]` (a fresh runtime directory from a committed tree) and
`switch --plan|--apply|--rollback` (move the runtime to the repository launcher on verified builds).
Everything machine specific lives in a local profile JSON (see
infra/local-acceptance/deploy-profile.example.json); this file holds no paths or secrets. Only
committed content is deployed: the source of every file is `git show HEAD:<path>`, never the working
tree. Target files that are neither HEAD's content nor an earlier committed version of that path are
protected and are never overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE = Path(".local/deploy-profile.json")
LEDGER = "platform_deploy.applied_migration"
MANIFESTS = {
    "platform": "infra/local-acceptance/migrations.json",
    "analytics": "infra/local-acceptance/analytics-migrations.json",
}
LEDGER_UP = re.compile(r"^migrations/platform/0122_[A-Za-z0-9_]+\.up\.sql$")
SAFE_PATH = re.compile(r"^[A-Za-z0-9_./-]{1,300}$")
STAMP = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")
BAD_WORKER = ("agent_session_dispatch",)
SWITCH_EXPECT = (("loop", "ok"),)
GOOD_WORKER = ("ok", "started")


class DeployError(Exception):
    pass


Result = tuple[int, bytes, bytes]


class Runner(Protocol):
    def __call__(
        self,
        argv: list[str],
        *,
        input: bytes | None = None,
        stdin_path: Path | None = None,
        stdout_path: Path | None = None,
        cwd: Path | None = None,
        timeout: float = 600,
    ) -> Result: ...


def subprocess_runner(
    argv: list[str],
    *,
    input: bytes | None = None,
    stdin_path: Path | None = None,
    stdout_path: Path | None = None,
    cwd: Path | None = None,
    timeout: float = 600,
) -> Result:
    stdin_file = stdin_path.open("rb") if stdin_path else None
    stdout_file = stdout_path.open("wb") if stdout_path else None
    try:
        done = subprocess.run(
            argv,
            input=input,
            stdin=stdin_file if stdin_file else (None if input is not None else subprocess.DEVNULL),
            stdout=stdout_file if stdout_file else subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=cwd,
            timeout=timeout,
            check=False,
        )
    finally:
        if stdin_file:
            stdin_file.close()
        if stdout_file:
            stdout_file.close()
    return done.returncode, done.stdout or b"", done.stderr or b""


# -- the platform and analytics databases ---------------------------------------------------------
class Database(Protocol):
    """The four things the deployment needs from the databases (docker in production)."""

    def query(self, database: str, statement: str) -> list[str]: ...
    def apply(self, database: str, script: bytes) -> None: ...
    def dump(self, database: str, destination: Path) -> None: ...


class DockerDatabase:
    def __init__(self, container: str, user: str, names: dict[str, str], run: Runner) -> None:
        self.container, self.user, self.names, self.run = container, user, names, run

    def _exec(self, *args: str, readonly: bool = False, interactive: bool = False) -> list[str]:
        env = ["-e", "PGOPTIONS=-c default_transaction_read_only=on"] if readonly else []
        return ["docker", "exec", *(["-i"] if interactive else []), *env, self.container, *args]

    def query(self, database: str, statement: str) -> list[str]:
        code, out, err = self.run(
            self._exec(
                "psql",
                "-U",
                self.user,
                "-d",
                self.names[database],
                "-X",
                "-At",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                statement,
                readonly=True,
            )
        )
        if code != 0:
            raise DeployError("数据库查询失败：" + err.decode("utf-8", "replace").strip()[:300])
        return [line for line in out.decode("utf-8").splitlines() if line]

    def apply(self, database: str, script: bytes) -> None:
        code, _out, err = self.run(
            self._exec(
                "psql",
                "-U",
                self.user,
                "-d",
                self.names[database],
                "-X",
                "-q",
                "-1",
                "-v",
                "ON_ERROR_STOP=1",
                "-f",
                "-",
                interactive=True,
            ),
            input=script,
        )
        if code != 0:
            raise DeployError("迁移执行失败：" + err.decode("utf-8", "replace").strip()[:300])

    def dump(self, database: str, destination: Path) -> None:
        code, _out, err = self.run(
            self._exec("pg_dump", "-U", self.user, "-Fc", "-d", self.names[database]),
            stdout_path=destination,
        )
        if code != 0:
            raise DeployError("备份失败：" + err.decode("utf-8", "replace").strip()[:300])
        if not destination.is_file() or destination.stat().st_size == 0:
            raise DeployError("备份文件为空：" + destination.name)
        code, out, _err = self.run(
            self._exec("pg_restore", "-l", interactive=True), stdin_path=destination
        )
        if code != 0 or not any(
            line and not line.startswith(";") for line in out.decode().splitlines()
        ):
            raise DeployError("备份无法读取目录：" + destination.name)


# -- git ------------------------------------------------------------------------------------------
class Git:
    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self._history: dict[str, set[str]] = {}

    def _run(self, *args: str, input: bytes | None = None) -> bytes:
        done = subprocess.run(
            ["git", *args], cwd=self.repo, input=input, capture_output=True, check=False
        )
        if done.returncode != 0:
            raise DeployError(
                "git " + args[0] + " 失败：" + done.stderr.decode("utf-8", "replace")[:200]
            )
        return done.stdout

    def head(self) -> str:
        return self._run("rev-parse", "HEAD").decode().strip()

    def head_files(self) -> list[str]:
        raw = self._run("ls-tree", "-r", "-z", "--name-only", "HEAD")
        return [p for p in raw.decode("utf-8").split("\0") if p]

    def blobs(self, paths: list[str]) -> dict[str, bytes]:
        if not paths:
            return {}
        request = "".join(f"HEAD:{p}\n" for p in paths).encode()
        out = self._run("cat-file", "--batch", input=request)
        result: dict[str, bytes] = {}
        position = 0
        for path in paths:
            end = out.index(b"\n", position)
            header = out[position:end].split()
            if len(header) != 3 or header[1] != b"blob":
                raise DeployError("HEAD 中找不到：" + path)
            size = int(header[2])
            result[path] = out[end + 1 : end + 1 + size]
            position = end + 1 + size + 1
        return result

    def dirty(self, in_set: Callable[[str], bool]) -> list[str]:
        raw = self._run("status", "--porcelain=v1", "-z", "-uall").decode("utf-8")
        entries = [e for e in raw.split("\0") if e]
        paths: list[str] = []
        skip_next = False
        for entry in entries:
            if skip_next:
                skip_next = False
                paths.append(entry)
                continue
            status, name = entry[:2], entry[3:]
            paths.append(name)
            if "R" in status or "C" in status:
                skip_next = True
        return sorted({p for p in paths if in_set(p)})

    def history_shas(self, path: str) -> set[str]:
        if path not in self._history:
            out = self._run("log", "--all", "--pretty=format:", "--raw", "--no-abbrev", "--", path)
            self._history[path] = {
                line.split()[3] for line in out.decode().splitlines() if line.startswith(":")
            }
        return self._history[path]


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()  # noqa: S324 -- git object id


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


# -- the sync set ---------------------------------------------------------------------------------
API_EXACT = {
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "infra/local-acceptance/migrations.json",
    "infra/local-acceptance/analytics-migrations.json",
}
API_PREFIXES = ("apps/api/agent_platform_api/", "migrations/platform/", "migrations/analytics/")
WEB_PREFIX = "apps/web/src/"


def target_kind(path: str) -> str | None:
    """'api', 'web' or None when the path is not part of the deployed set."""
    if "__pycache__" in path.split("/") or path.endswith(".pyc"):
        return None
    if path in API_EXACT or path.startswith(API_PREFIXES):
        return "api"
    if path == "apps/web/package.json":
        return "web"
    if path.startswith(WEB_PREFIX) and not path.endswith((".test.ts", ".test.tsx")):
        return "web"
    return None


EXTRA_DIRS = {
    "api": ("apps/api/agent_platform_api", "migrations/platform", "migrations/analytics"),
    "web": ("apps/web/src",),
}


@dataclass
class Profile:
    api_root: Path
    web_root: Path
    names: dict[str, str]
    container: str
    user: str
    backup_dir: Path
    restart: dict[str, Any] | None
    runtime: dict[str, Any] | None = None


def load_profile(path: Path, repo: Path = ROOT) -> Profile:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        database = raw["database"]

        def resolve(value: str) -> Path:
            return (repo / value).resolve() if not os.path.isabs(value) else Path(value)

        restart = raw.get("restart")
        if restart is not None:
            command = restart["command"]
            if (
                not isinstance(command, list)
                or not command
                or not all(isinstance(c, str) for c in command)
            ):
                raise ValueError("restart.command")
            restart = {
                "command": command,
                "events_file": resolve(restart["events_file"]),
                "expect_events": [tuple(e) for e in restart.get("expect_events", [])],
                "settle_seconds": float(restart.get("settle_seconds", 20)),
            }
        runtime = raw.get("runtime")
        if runtime is not None:
            if runtime.get("mode") != "build":
                raise ValueError("runtime.mode")
            store = runtime.get("pnpm_store")
            runtime = {
                "mode": "build",
                "runtime_profile": resolve(runtime["runtime_profile"]),
                "start_profile": resolve(runtime["start_profile"]),
                "builds_dir": resolve(runtime["builds_dir"]),
                "pnpm_store": resolve(store) if store else None,
                "keep": int(runtime.get("keep", 3)),
            }
        return Profile(
            api_root=resolve(raw["api_root"]),
            web_root=resolve(raw["web_root"]),
            names={"platform": database["platform"], "analytics": database["analytics"]},
            container=database["container"],
            user=database["user"],
            backup_dir=resolve(raw["backup_dir"]),
            restart=restart,
            runtime=runtime,
        )
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as error:
        raise DeployError(f"部署配置不可用：{path}（{type(error).__name__}）") from None


# -- plan -----------------------------------------------------------------------------------------
@dataclass
class FileAction:
    kind: str
    path: str
    action: str  # add | update | skip | protected
    reason: str = ""
    before: str | None = None
    after: str | None = None


@dataclass
class Migration:
    database: str
    path: str
    sha256: str


@dataclass
class Plan:
    head: str = ""
    files: list[FileAction] = field(default_factory=list)
    extra: list[tuple[str, str]] = field(default_factory=list)
    pending: list[Migration] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    ledger_ready: bool = False

    @property
    def ok(self) -> bool:
        return not self.problems

    def changes(self) -> list[FileAction]:
        return [f for f in self.files if f.action in ("add", "update")]

    def as_json(self) -> dict[str, Any]:
        return {
            "head": self.head,
            "ok": self.ok,
            "problems": self.problems,
            "ledger_ready": self.ledger_ready,
            "files": [f.__dict__ for f in self.files if f.action != "skip"],
            "skipped": sum(1 for f in self.files if f.action == "skip"),
            "extra": [{"kind": k, "path": p} for k, p in self.extra],
            "pending_migrations": [m.__dict__ for m in self.pending],
        }

    def render(self) -> str:
        lines = [f"部署计划（HEAD {self.head[:12]}）"]
        labels = {"add": "新增", "update": "更新", "protected": "受保护（手工改动）"}
        for item in self.files:
            if item.action in labels:
                lines.append(
                    f"  {labels[item.action]} [{item.kind}] {item.path}"
                    + (f" — {item.reason}" if item.reason else "")
                )
        lines.append(f"  无需同步：{sum(1 for f in self.files if f.action == 'skip')} 个文件")
        for kind, path in self.extra:
            lines.append(f"  多余（仅报告，不删除） [{kind}] {path}")
        for migration in self.pending:
            lines.append(f"  待执行迁移 [{migration.database}] {migration.path}")
        if not self.pending and self.ledger_ready:
            lines.append("  无待执行迁移")
        for problem in self.problems:
            lines.append(f"  失败：{problem}")
        lines.append("结果：可以执行" if self.ok else "结果：不能执行")
        return "\n".join(lines)


def _exists(*names: str) -> str:
    return "SELECT " + " AND ".join(f"to_regclass('{n}') IS NOT NULL" for n in names)


def _guard_text(token: str, count: int) -> str:
    return (
        "SELECT (length(prosrc) - length(replace(prosrc, '"
        + token
        + "', ''))) / length('"
        + token
        + "') >= "
        + str(count)
        + " FROM pg_proc"
        " WHERE oid = 'platform_provider_execution.source_guard()'::regprocedure"
    )


# Migrations that exist on the reference installation from hand installs; `backfill` records them in
# the ledger only after catalog checks specific to each file hold on the live database.
BACKFILL_CHECKS: dict[str, tuple[tuple[str, str], ...]] = {
    "0135": (
        (
            "platform_release 的 8 张表",
            _exists(
                *(
                    "platform_release." + t
                    for t in (
                        "candidate",
                        "channel",
                        "channel_revision",
                        "deployment",
                        "deployment_revision",
                        "outbox",
                        "preflight",
                        "receipt",
                    )
                )
            ),
        ),
        (
            "platform_release 的 5 个守卫函数",
            "SELECT count(*) = 5 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace"
            " WHERE n.nspname = 'platform_release' AND p.proname IN ('candidate_guard',"
            " 'head_guard', 'immutable', 'journal_guard', 'receipt_guard')",
        ),
        (
            "回执唯一索引 release_effect_once / release_preflight_once",
            _exists(
                "platform_release.release_effect_once", "platform_release.release_preflight_once"
            ),
        ),
    ),
    "0136": (
        (
            "content.engine_binding 与 content.publication",
            _exists("platform_content.engine_binding", "platform_content.publication"),
        ),
        (
            "asset_revision 的 4 个模型引用列",
            "SELECT count(*) = 4 FROM information_schema.columns"
            " WHERE table_schema = 'platform_content' AND table_name = 'asset_revision'"
            " AND column_name IN ('embedding_registry_id',"
            " 'embedding_revision', 'reranker_registry_id', 'reranker_revision')",
        ),
        (
            "约束 asset_revision_knowledge_models_check",
            "SELECT count(*) = 1 FROM pg_constraint"
            " WHERE conname = 'asset_revision_knowledge_models_check'"
            " AND conrelid = 'platform_content.asset_revision'::regclass",
        ),
    ),
    "0137": (
        (
            "source_guard 含两处 dashscope-compatible/1 分支",
            _guard_text("dashscope-compatible/1", 2),
        ),
    ),
}
BACKFILL_NUMBER = re.compile(r"^\d{4}$")


class Deployer:
    def __init__(
        self,
        repo: Path,
        profile: Profile,
        database: Database,
        run: Runner = subprocess_runner,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        out: Callable[[str], None] = print,
    ) -> None:
        self.repo, self.profile, self.db, self.run = repo, profile, database, run
        self.sleep, self.now, self.out = sleep, now, out
        self.git = Git(repo)
        self.build_fn: Callable[[Path, Path | None], dict[str, str]] = self.default_build
        self.profile_path = profile_path_for(repo)

    def root(self, kind: str) -> Path:
        return self.profile.api_root if kind == "api" else self.profile.web_root

    # -- manifests and ledger ---------------------------------------------------------------------
    def manifest(self, database: str, blobs: dict[str, bytes] | None = None) -> list[Migration]:
        path = MANIFESTS[database]
        data = (blobs or self.git.blobs([path]))[path]
        entries = json.loads(data.decode("utf-8"))["migrations"]
        return [Migration(database, e["path"], e["sha256"]) for e in entries]

    def ledger(self) -> dict[tuple[str, str], str] | None:
        present = self.db.query("platform", f"SELECT to_regclass('{LEDGER}') IS NOT NULL")
        if present != ["t"]:
            return None
        rows = self.db.query(
            "platform", f"SELECT database || '|' || path || '|' || sha256 FROM {LEDGER}"
        )
        return {(r.split("|")[0], r.split("|")[1]): r.split("|")[2] for r in rows}

    def pending_migrations(self, blobs: dict[str, bytes], plan: Plan) -> None:
        recorded = self.ledger()
        if recorded is None:
            plan.problems.append("迁移记录表尚未建立，请先执行 ledger-init")
            return
        plan.ledger_ready = True
        for database in ("platform", "analytics"):
            for entry in self.manifest(database, blobs):
                known = recorded.get((database, entry.path))
                if known is None:
                    if entry.path not in blobs:
                        plan.problems.append("HEAD 中缺少迁移文件：" + entry.path)
                    elif sha256(lf(blobs[entry.path])) != entry.sha256:
                        plan.problems.append("迁移文件与清单校验值不一致：" + entry.path)
                    plan.pending.append(entry)
                elif known != entry.sha256:
                    plan.problems.append("迁移记录的校验值与清单不一致：" + entry.path)

    # -- plan -------------------------------------------------------------------------------------
    def plan(self) -> Plan:
        if self.build_mode():
            return self.plan_build()
        plan = Plan(head=self.git.head())
        dirty = self.git.dirty(lambda p: target_kind(p) is not None)
        if dirty:
            plan.problems.append("同步范围内有未提交改动，只部署已提交的 HEAD：" + "、".join(dirty))
            return plan
        paths = sorted(p for p in self.git.head_files() if target_kind(p))
        blobs = self.git.blobs(sorted(set(paths) | {MANIFESTS["platform"], MANIFESTS["analytics"]}))
        wanted = set(paths)
        for path in paths:
            kind = target_kind(path) or ""
            plan.files.append(self.classify(kind, path, blobs[path], plan))
        for kind, directories in EXTRA_DIRS.items():
            for directory in directories:
                base = self.root(kind) / directory
                if not base.is_dir():
                    continue
                for found in sorted(base.rglob("*")):
                    relative = found.relative_to(self.root(kind)).as_posix()
                    if found.is_file() and target_kind(relative) == kind and relative not in wanted:
                        plan.extra.append((kind, relative))
        try:
            self.pending_migrations(blobs, plan)
        except DeployError as error:
            plan.problems.append(str(error))
        return plan

    def classify(self, kind: str, path: str, head: bytes, plan: Plan) -> FileAction:
        after = sha256(head)
        target = self.root(kind) / path
        if not target.is_file():
            return FileAction(kind, path, "add", after=after)
        current = target.read_bytes()
        before = sha256(current)
        if current == head:
            return FileAction(kind, path, "skip", "相同", before, after)
        if lf(current) == lf(head):
            return FileAction(kind, path, "skip", "仅换行符不同", before, after)
        history = self.git.history_shas(path)
        if blob_sha(current) in history or blob_sha(lf(current)) in history:
            return FileAction(kind, path, "update", "运行目录是历史版本", before, after)
        plan.problems.append(f"运行目录中的文件不是任何历史版本，疑似手工改动：[{kind}] {path}")
        return FileAction(kind, path, "protected", "不是任何历史版本", before, after)

    # -- apply ------------------------------------------------------------------------------------
    def stamp_dir(self) -> tuple[str, Path]:
        stamp = self.now().strftime("%Y%m%dT%H%M%SZ")
        directory = self.profile.backup_dir / stamp
        directory.parent.mkdir(parents=True, exist_ok=True)
        directory.mkdir(mode=0o700)
        directory.chmod(0o700)
        return stamp, directory

    def dump_databases(self, directory: Path, databases: list[str]) -> list[str]:
        dumps = []
        for database in databases:
            destination = directory / f"{self.profile.names[database]}.dump"
            self.db.dump(database, destination)
            self.out(f"已备份 {database}：{destination}")
            dumps.append(str(destination))
        return dumps

    @staticmethod
    def ledger_insert(entry: Migration, source: str) -> bytes:
        if not SAFE_PATH.match(entry.path) or not re.fullmatch(r"[a-f0-9]{64}", entry.sha256):
            raise DeployError("迁移清单项不合法：" + entry.path)
        return (
            f"INSERT INTO {LEDGER} (database, path, sha256, source) "
            f"VALUES ('{entry.database}', '{entry.path}', '{entry.sha256}', '{source}');\n"
        ).encode()

    def apply(self) -> int:
        if self.build_mode():
            return self.apply_build()
        plan = self.plan()
        self.out(plan.render())
        if not plan.ok:
            return 1
        stamp, directory = self.stamp_dir()
        record: dict[str, Any] = {
            "stamp": stamp,
            "head": plan.head,
            "files": [],
            "migrations": [],
            "dumps": [],
            "status": "started",
        }
        manifest_path = directory / "manifest.json"

        def save() -> None:
            manifest_path.write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        save()
        try:
            if plan.pending:
                databases = ["platform"] + (
                    ["analytics"] if any(m.database == "analytics" for m in plan.pending) else []
                )
                record["dumps"] = self.dump_databases(directory, databases)
                save()
                blobs = self.git.blobs([m.path for m in plan.pending])
                for entry in plan.pending:
                    self.apply_migration(entry, blobs[entry.path])
                    record["migrations"].append({"database": entry.database, "path": entry.path})
                    save()
            blobs = self.git.blobs([f.path for f in plan.changes()])
            for item in plan.changes():
                target = self.root(item.kind) / item.path
                if item.action == "update":
                    saved = directory / "backup" / item.kind / item.path
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    saved.write_bytes(target.read_bytes())
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blobs[item.path])
                record["files"].append(
                    {
                        "kind": item.kind,
                        "path": item.path,
                        "action": item.action,
                        "before": item.before,
                        "after": item.after,
                    }
                )
                save()
        except (DeployError, OSError) as error:
            record["status"] = "failed"
            record["error"] = str(error)
            save()
            self.out(f"失败：{error}（清单 {manifest_path}；不自动回滚数据库）")
            return 1
        record["status"] = "files_applied"
        save()
        self.out(
            f"已同步 {len(record['files'])} 个文件，执行 {len(record['migrations'])} 个迁移；"
            f"清单 {manifest_path}"
        )
        if self.profile.restart is not None:
            passed = self.restart_and_check()
            record["restart"] = "passed" if passed else "failed"
            save()
            return 0 if passed else 1
        return 0

    def apply_migration(self, entry: Migration, content: bytes) -> None:
        if entry.database == "platform":
            script = lf(content) + b"\n" + self.ledger_insert(entry, "deploy")
            self.db.apply("platform", script)
        else:
            self.db.apply("analytics", lf(content))
            self.db.apply("platform", self.ledger_insert(entry, "deploy"))
        self.out(f"已执行迁移 [{entry.database}] {entry.path}")

    # -- rollback ---------------------------------------------------------------------------------
    def rollback(self, stamp: str) -> int:
        if not STAMP.match(stamp):
            raise DeployError("备份编号格式不正确：" + stamp)
        directory = self.profile.backup_dir / stamp
        try:
            record = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise DeployError("找不到备份清单：" + str(directory)) from None
        if record.get("build"):
            return self.rollback_build(record)
        for item in record["files"]:
            target = self.root(item["kind"]) / item["path"]
            if item["action"] == "add":
                if target.exists():
                    target.unlink()
                continue
            saved = directory / "backup" / item["kind"] / item["path"]
            if not saved.is_file():
                raise DeployError("备份文件缺失：" + str(saved))
            target.write_bytes(saved.read_bytes())
        self.out(f"已恢复 {len(record['files'])} 个文件")
        if record.get("dumps"):
            self.out("数据库不会自动恢复；备份文件（需手工恢复，先征得同意）：")
            for dump in record["dumps"]:
                self.out("  " + dump)
        if self.profile.restart is not None:
            return 0 if self.restart_and_check() else 1
        return 0

    # -- restart ----------------------------------------------------------------------------------
    def restart_and_check(self, extra_expect: tuple[tuple[str, str], ...] = ()) -> bool:
        if not self.stop_platform():
            return False
        return self.start_and_check(extra_expect)

    def show_output(self, out: bytes, err: bytes) -> None:
        for name, data in (("输出", out), ("错误输出", err)):
            lines = data.decode("utf-8", "replace").strip().splitlines()[-20:]
            if lines:
                self.out(f"  {name}（末尾 {len(lines)} 行）：")
                for line in lines:
                    self.out("    " + line)

    def api_log_tail(self, since: datetime, lines: int = 30) -> list[str]:
        """The newest api log written since `since` (start_platform names them api-<stamp>.log)."""
        start = (
            self.profile.runtime["start_profile"]
            if self.profile.runtime
            else self.repo / ".local/start-profile.json"
        )
        try:
            raw = json.loads(Path(start).read_text(encoding="utf-8"))
            log_dir = Path(start).parent / raw.get("log_dir", "run/logs")
            candidates = [
                p for p in log_dir.glob("api-*.log") if p.stat().st_mtime >= since.timestamp() - 5
            ]
            newest = max(candidates, key=lambda p: p.stat().st_mtime)
            return newest.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
        except (OSError, ValueError, TypeError):
            return []

    def show_api_log(self, since: datetime) -> None:
        tail = self.api_log_tail(since)
        if tail:
            self.out(f"  新 api 日志末尾 {len(tail)} 行：")
            for line in tail:
                self.out("    " + line)
        else:
            self.out("  没有找到启动后的 api 日志（进程可能没有被启动）")

    def stop_platform(self) -> bool:
        """Stops api and web with the start profile that is on disk NOW: start_platform finds a
        service only by the exact argv of the profile, so stop before any profile is rewritten."""
        restart = self.profile.restart
        assert restart is not None
        command = [*restart["command"], "stop"]
        code, out, err = self.run(command, cwd=self.repo, timeout=900)
        if code != 0:
            self.out(f"停止失败：{' '.join(command)} 返回 {code}")
            self.show_output(out, err)
            return False
        return True

    def start_and_check(self, extra_expect: tuple[tuple[str, str], ...] = ()) -> bool:
        restart = self.profile.restart
        assert restart is not None
        command: list[str] = restart["command"]
        started = self.now()  # the stop's own worker exit record is not a failure
        for extra in ([], ["status"]):
            code, out, err = self.run([*command, *extra], cwd=self.repo, timeout=900)
            if code != 0:
                self.out(f"重启失败：{' '.join([*command, *extra])} 返回 {code}")
                self.show_output(out, err)
                self.show_api_log(started)
                return False
        expected = [*restart["expect_events"], *extra_expect]
        deadline = started.timestamp() + restart["settle_seconds"]
        while True:
            problems = self.check_events(restart["events_file"], expected, started)
            waiting = all(p.startswith(("没有启动事件", "读不到")) for p in problems)
            if not problems or not waiting or self.now().timestamp() >= deadline:
                break
            self.sleep(1.0)  # worker events appear a few seconds after the start
        for problem in problems:
            self.out("检查失败：" + problem)
        if problems:
            self.show_api_log(started)
        self.out("重启检查通过" if not problems else "重启检查未通过（不自动回滚）")
        return not problems

    @staticmethod
    def check_events(
        events_file: Path, expect: list[tuple[str, str]], since: datetime
    ) -> list[str]:
        records: list[dict[str, Any]] = []
        try:
            lines = events_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            return ["读不到事件文件"]
        for line in lines:
            try:
                item = json.loads(line)
                stamp = datetime.fromisoformat(item["t"])
            except (ValueError, KeyError, TypeError):
                continue
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
            if stamp > since:
                records.append(item)
        problems = []
        for kind, outcome in expect:
            if not any(r.get("kind") == kind and r.get("outcome") == outcome for r in records):
                problems.append(f"没有启动事件 {kind}={outcome}")
        for item in records:
            if item.get("kind") in BAD_WORKER:
                problems.append(f"会话分发出错：{item.get('outcome')}")
            if item.get("kind") == "worker" and item.get("outcome") not in GOOD_WORKER:
                problems.append(f"工作进程异常：{item.get('outcome')}")
        return problems

    # -- build mode (after the switch to the repository launcher) ---------------------------
    @staticmethod
    def default_build(out: Path, store: Path | None) -> dict[str, str]:
        from local_runtime import build as builder  # type: ignore[import-not-found]

        return builder.build(ROOT, out, "HEAD", store_dir=store)  # type: ignore[no-any-return]

    def build_mode(self) -> bool:
        return self.profile.runtime is not None

    def runtime(self) -> dict[str, Any]:
        assert self.profile.runtime is not None
        return self.profile.runtime

    def plan_build(self) -> Plan:
        """HEAD only, migrations as before; the runtime is a new build, so nothing is synced."""
        plan = Plan(head=self.git.head())
        dirty = self.git.dirty(lambda p: target_kind(p) is not None)
        if dirty:
            plan.problems.append("同步范围内有未提交改动，只部署已提交的 HEAD：" + "、".join(dirty))
            return plan
        paths = sorted(p for p in self.git.head_files() if target_kind(p))
        blobs = self.git.blobs(sorted(set(paths) | {MANIFESTS["platform"], MANIFESTS["analytics"]}))
        try:
            self.pending_migrations(blobs, plan)
        except DeployError as error:
            plan.problems.append(str(error))
        return plan

    def new_build_dir(self, stamp: str) -> Path:
        return self.runtime()["builds_dir"] / f"{self.git.head()[:12]}-{stamp}"

    def repoint(self, api: Path, web: Path) -> None:
        """Atomically points the runtime, start and deploy profiles at a build."""
        from local_runtime import cutover  # type: ignore[import-not-found]

        runtime = self.runtime()
        start = json.loads(runtime["start_profile"].read_text(encoding="utf-8"))
        profile = json.loads(runtime["runtime_profile"].read_text(encoding="utf-8"))
        deploy = json.loads(self.profile_path.read_text(encoding="utf-8"))
        api_argv = cutover.service(start, "api")["argv"]
        launcher = any(str(a).endswith("tools/local_runtime/serve.py") for a in api_argv)
        # The api service runs the launcher of the build itself: it must move with the build, or
        # pruning removes the file the next start needs.
        new_start = cutover.rewrite_start_profile(
            start,
            new_web=web,
            serve=api / "tools" / "local_runtime" / "serve.py" if launcher else None,
            runtime_profile=runtime["runtime_profile"] if launcher else None,
        )
        new_profile = cutover.rewrite_runtime_profile(profile, api)
        new_deploy = cutover.rewrite_deploy_profile(deploy, api_root=api, web_root=web)
        cutover.atomic_write_json(runtime["runtime_profile"], new_profile)
        cutover.atomic_write_json(runtime["start_profile"], new_start)
        cutover.atomic_write_json(self.profile_path, new_deploy)

    def apply_build(self) -> int:
        from local_runtime import build as builder  # type: ignore[import-not-found]
        from local_runtime import cutover  # type: ignore[import-not-found]

        plan = self.plan()
        self.out(plan.render())
        if not plan.ok:
            return 1
        runtime = self.runtime()
        stamp, directory = self.stamp_dir()
        builds = cutover.Builds(runtime["builds_dir"])
        before = builds.load()["current"]
        record: dict[str, Any] = {
            "stamp": stamp,
            "head": plan.head,
            "files": [],
            "migrations": [],
            "dumps": [],
            "status": "started",
        }
        manifest_path = directory / "manifest.json"

        def save() -> None:
            manifest_path.write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        save()
        try:
            if plan.pending:
                databases = ["platform"] + (
                    ["analytics"] if any(m.database == "analytics" for m in plan.pending) else []
                )
                record["dumps"] = self.dump_databases(directory, databases)
                save()
                blobs = self.git.blobs([m.path for m in plan.pending])
                for entry in plan.pending:
                    self.apply_migration(entry, blobs[entry.path])
                    record["migrations"].append({"database": entry.database, "path": entry.path})
                    save()
            made = self.build_fn(self.new_build_dir(stamp), runtime["pnpm_store"])
            api, web = Path(made["api"]), Path(made["web"])
            builder.verify_build(api)
            builder.verify_build(web)
            previous = before or {
                "api": str(self.profile.api_root),
                "web": str(self.profile.web_root),
            }
            record["build"] = {"api": str(api), "web": str(web), "previous": previous}
            if self.profile.restart is not None and not self.stop_platform():
                raise DeployError("停止服务失败，未改动配置")
            self.repoint(api, web)
            builds.record(Path(previous["api"]), Path(previous["web"])) if before is None else None
            builds.record(api, web)
            save()
        except (
            DeployError,
            OSError,
            ValueError,
            KeyError,
            cutover.CutoverError,
            builder.BuildError,
        ) as error:
            record["status"] = "failed"
            record["error"] = str(error)
            save()
            self.out(f"失败：{error}（清单 {manifest_path}；不自动回滚数据库）")
            return 1
        record["status"] = "build_applied"
        save()
        removed = builds.prune(runtime["keep"])
        self.out(
            f"已构建并切换到 {api.parent.name}；执行 {len(record['migrations'])} 个迁移；"
            f"清单 {manifest_path}"
        )
        if removed:
            self.out("已清理旧构建：" + "、".join(p.name for p in removed))
        if self.profile.restart is not None:
            passed = self.start_and_check()
            record["restart"] = "passed" if passed else "failed"
            save()
            return 0 if passed else 1
        return 0

    def rollback_build(self, record: dict[str, Any]) -> int:
        """Repoints to the previous build; the databases are not touched."""
        from local_runtime import build as builder  # type: ignore[import-not-found]
        from local_runtime import cutover  # type: ignore[import-not-found]

        previous = record["build"].get("previous")
        if not previous:
            raise DeployError("清单没有记录上一个构建")
        api, web = Path(previous["api"]), Path(previous["web"])
        try:
            builder.verify_build(api)
            builder.verify_build(web)
        except builder.BuildError as error:
            raise DeployError("上一个构建不可用：" + str(error)) from None
        if self.profile.restart is not None and not self.stop_platform():
            raise DeployError("停止服务失败，未改动配置")
        self.repoint(api, web)
        cutover.Builds(self.runtime()["builds_dir"]).record(api, web)
        self.out(f"已指回上一个构建 {api.parent.name}；数据库不会被改动")
        if record.get("dumps"):
            self.out("本次部署前的数据库备份（需手工恢复，先征得同意）：")
            for dump in record["dumps"]:
                self.out("  " + dump)
        if self.profile.restart is not None:
            return 0 if self.start_and_check() else 1
        return 0

    # -- switch to the repository launcher ----------------------------------------------
    def switch_paths(self, pnpm_store: Path | None = None) -> dict[str, Any]:
        store = pnpm_store
        if store is None:
            from local_runtime import cutover  # type: ignore[import-not-found]

            store = cutover.discover_store(self.repo)
        return {
            "runtime_profile": self.repo / ".local/runtime-profile.json",
            "start_profile": self.repo / ".local/start-profile.json",
            "builds_dir": self.repo / ".local/runtime/builds",
            "pnpm_store": store,
        }

    def switch_plan(self, pnpm_store: Path | None = None) -> tuple[list[str], list[str]]:
        """(plan lines, problems); reads only."""
        from local_runtime import cutover  # type: ignore[import-not-found]
        from local_runtime import profile as runtime_profile  # type: ignore[import-not-found]

        paths = self.switch_paths(pnpm_store)
        problems: list[str] = []
        lines: list[str] = []
        head = self.git.head()
        stamp = self.now().strftime("%Y%m%dT%H%M%SZ")
        target = paths["builds_dir"] / f"{head[:12]}-{stamp}"
        dirty = self.git.dirty(
            lambda p: target_kind(p) is not None or p.startswith("tools/local_runtime/")
        )
        if dirty:
            problems.append("同步范围内有未提交改动，只构建已提交的 HEAD：" + "、".join(dirty))
        if self.profile.runtime is not None:
            problems.append("部署配置已经是构建模式，不需要再切换")
        try:
            start = json.loads(paths["start_profile"].read_text(encoding="utf-8"))
            legacy = cutover.api_uses_legacy_launcher(start)
            old_web = cutover.web_root_of(start)
            api_service = cutover.service(start, "api")
            if not legacy:
                problems.append("start-profile 的 api 服务已经不是旧启动器")
            if not Path(api_service["argv"][0]).exists():
                problems.append("api 服务的 Python 解释器不存在：" + api_service["argv"][0])
        except (OSError, ValueError, cutover.CutoverError) as error:
            problems.append(f"start-profile 不可用：{error}")
            start, old_web, api_service = {}, Path("?"), {"argv": ["?"]}
        try:
            current = runtime_profile.load(paths["runtime_profile"])
            if current.rehearsal is not None or not current.workers_enabled:
                problems.append("运行配置不是正式配置（演练开关或关闭了工作进程）")
            old_api = current.candidate_root
        except (OSError, ValueError) as error:
            problems.append(f"运行配置不可用：{error}")
            old_api = Path("?")
        if not cutover.pnpm_available():
            problems.append("找不到 pnpm 或 corepack")
        if paths["pnpm_store"] is None or not Path(paths["pnpm_store"]).is_dir():
            problems.append("找不到离线 pnpm 存储，请用 --pnpm-store 指定")
        if self.profile.restart is None:
            problems.append("部署配置没有重启检查（restart）")
        new_api, new_web = target / "api", target / "web"
        lines += [
            f"提交 {head[:12]}（只构建已提交的内容）",
            f"新构建：{target}",
            f"  api：{new_api}",
            f"  web：{new_web}（依赖用离线存储 {paths['pnpm_store']} 安装）",
            "运行配置 .local/runtime-profile.json（工作进程开启，正式端口与数据库不变）：",
            f"  candidate_root：{old_api} → {new_api}",
            "启动配置 .local/start-profile.json：",
            f"  api：{cutover.api_launcher(start) if start else '?'}",
            f"    → {api_service['argv'][0]} -I -B {new_api}/tools/local_runtime/serve.py"
            f" candidate --profile {paths['runtime_profile']}",
            f"  web：{old_web} → {new_web}",
            "部署配置 .local/deploy-profile.json：",
            "  api_root、web_root 指向新构建；新增 runtime（构建模式，"
            f"构建目录 {paths['builds_dir']}，保留 3 个）",
            "备份：.local/runtime/switch-<时间>/ 下保存以上三个配置的原文件",
            "步骤：构建并校验 → 写新配置 → ./start-platform.sh stop"
            "（只停 api 与 web，容器不动）→ start → status",
            "启动检查：健康地址与 TLS（start 内置）、工作进程事件（"
            + "、".join(
                f"{k}={o}"
                for k, o in [
                    *(self.profile.restart["expect_events"] if self.profile.restart else []),
                    *SWITCH_EXPECT,
                ]
            )
            + "）、无会话分发错误",
            "失败时：自动恢复三个配置并重启旧启动器；`switch --rollback` 同样恢复；"
            "数据库与容器不受影响",
        ]
        return lines, problems

    def switch_apply(self, pnpm_store: Path | None = None) -> int:
        from local_runtime import build as builder  # type: ignore[import-not-found]
        from local_runtime import cutover  # type: ignore[import-not-found]

        lines, problems = self.switch_plan(pnpm_store)
        self.out("\n".join(lines))
        if problems:
            for problem in problems:
                self.out("不能执行：" + problem)
            return 1
        paths = self.switch_paths(pnpm_store)
        stamp = self.now().strftime("%Y%m%dT%H%M%SZ")
        backup = self.repo / ".local/runtime" / f"switch-{stamp}"
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.mkdir(mode=0o700)
        backup.chmod(0o700)
        originals = {
            "runtime-profile.json": paths["runtime_profile"],
            "start-profile.json": paths["start_profile"],
            "deploy-profile.json": self.profile_path,
        }
        for name, source in originals.items():
            target = backup / name
            target.write_bytes(source.read_bytes())
            target.chmod(0o600)
        self.out(f"已备份三个配置到 {backup}")
        try:
            target_dir = paths["builds_dir"] / f"{self.git.head()[:12]}-{stamp}"
            made = self.build_fn(target_dir, paths["pnpm_store"])
            api, web = Path(made["api"]), Path(made["web"])
            builder.verify_build(api)
            builder.verify_build(web)
            start = json.loads(paths["start_profile"].read_text(encoding="utf-8"))
            runtime_raw = json.loads(paths["runtime_profile"].read_text(encoding="utf-8"))
            deploy = json.loads(self.profile_path.read_text(encoding="utf-8"))
            runtime_entry = {
                "mode": "build",
                "runtime_profile": str(paths["runtime_profile"]),
                "start_profile": str(paths["start_profile"]),
                "builds_dir": str(paths["builds_dir"]),
                "keep": 3,
                **({"pnpm_store": str(paths["pnpm_store"])} if paths["pnpm_store"] else {}),
            }
            new_profile = cutover.rewrite_runtime_profile(runtime_raw, api)
            new_start = cutover.rewrite_start_profile(
                start,
                new_web=web,
                serve=api / "tools/local_runtime/serve.py",
                runtime_profile=paths["runtime_profile"],
            )
            new_deploy = cutover.rewrite_deploy_profile(
                deploy, api_root=api, web_root=web, runtime=runtime_entry
            )
        except (
            DeployError,
            OSError,
            ValueError,
            KeyError,
            cutover.CutoverError,
            builder.BuildError,
        ) as error:
            self.out(f"失败：{error}（尚未改动任何配置）")
            return 1
        if self.profile.restart is not None and not self.stop_platform():
            self.out("停止服务失败（尚未改动任何配置）")
            return 1
        cutover.atomic_write_json(paths["runtime_profile"], new_profile)
        cutover.atomic_write_json(paths["start_profile"], new_start)
        cutover.atomic_write_json(self.profile_path, new_deploy)
        cutover.Builds(paths["builds_dir"]).record(api, web)
        self.out("已停止旧服务并写入新配置，启动…")
        # the checks run against the new deploy profile's expectations
        self.profile = load_profile(self.profile_path, self.repo)
        if self.profile.restart is not None and self.start_and_check(SWITCH_EXPECT):
            self.out(f"切换完成；回退命令：local_deploy.py switch --rollback --stamp {stamp}")
            return 0
        self.out("启动检查未通过，恢复原配置并重启旧启动器…")
        return self.switch_restore(backup, automatic=True)

    def switch_restore(self, backup: Path, automatic: bool = False) -> int:
        names = {
            "runtime-profile.json": self.switch_paths()["runtime_profile"],
            "start-profile.json": self.switch_paths()["start_profile"],
            "deploy-profile.json": self.profile_path,
        }
        from local_runtime import cutover  # type: ignore[import-not-found]

        if self.profile.restart is not None and not self.stop_platform():
            self.out("停止当前服务失败，未恢复配置")
            return 1
        for name, target in names.items():
            saved = backup / name
            if not saved.is_file():
                raise DeployError("备份文件缺失：" + str(saved))
            cutover.atomic_write_json(target, json.loads(saved.read_text(encoding="utf-8")))
        self.profile = load_profile(self.profile_path, self.repo)
        self.out(f"已恢复三个配置（来自 {backup}）")
        passed = self.profile.restart is None or self.start_and_check()
        if not passed:
            self.out("旧启动器重启检查未通过，请人工检查")
        return 1 if automatic else (0 if passed else 1)

    def switch_rollback(self, stamp: str | None) -> int:
        base = self.repo / ".local/runtime"
        if stamp is not None:
            if not STAMP.match(stamp):
                raise DeployError("备份编号格式不正确：" + stamp)
            backup = base / f"switch-{stamp}"
        else:
            found = sorted(base.glob("switch-*")) if base.is_dir() else []
            if not found:
                raise DeployError("没有切换备份")
            backup = found[-1]
        if not backup.is_dir():
            raise DeployError("找不到切换备份：" + str(backup))
        return self.switch_restore(backup)

    # -- backfill ---------------------------------------------------------------------------------
    def backfill(self, numbers: list[str], apply: bool) -> int:
        """Records hand-installed migrations in the ledger after verifying their objects live."""
        unknown = [n for n in numbers if not BACKFILL_NUMBER.match(n) or n not in BACKFILL_CHECKS]
        if unknown:
            raise DeployError(
                "不能补记这些编号（只有已手工安装且有对象检查的迁移可以补记）："
                + "、".join(unknown)
                + "；可补记："
                + "、".join(sorted(BACKFILL_CHECKS))
            )
        recorded = self.ledger()
        if recorded is None:
            raise DeployError("迁移记录表尚未建立，请先执行 ledger-init")
        manifest_path = MANIFESTS["platform"]
        chain = json.loads(self.git.blobs([manifest_path])[manifest_path].decode("utf-8")).get(
            "chain", []
        )
        entries = {}
        for number in numbers:
            found = [
                e
                for e in chain
                if "path" in e and e["path"].rsplit("/", 1)[-1].startswith(number + "_")
            ]
            if len(found) != 1:
                raise DeployError(f"清单 chain 中找不到唯一的 {number} 迁移")
            entries[number] = found[0]
        blobs = self.git.blobs([e["path"] for e in entries.values()])
        failed: list[str] = []
        todo: list[Migration] = []
        for number, entry in entries.items():
            path = entry["path"]
            if sha256(lf(blobs[path])) != entry["sha256"]:
                raise DeployError("迁移文件与清单校验值不一致：" + path)
            known = recorded.get(("platform", path))
            if known is not None:
                if known != entry["sha256"]:
                    raise DeployError("迁移记录的校验值与清单不一致：" + path)
                self.out(f"{number} 已在记录中，跳过")
                continue
            self.out(f"{number} {path}")
            for description, statement in BACKFILL_CHECKS[number]:
                ok = self.db.query("platform", statement) == ["t"]
                self.out(f"  {'通过' if ok else '未通过'}：{description}")
                if not ok:
                    failed.append(f"{number} {description}")
            todo.append(Migration("platform", path, entry["sha256"]))
        if failed:
            self.out("对象检查未通过，不补记：" + "；".join(failed))
            return 1
        if not todo:
            self.out("没有需要补记的迁移")
            return 0
        if not apply:
            self.out(f"将补记 {len(todo)} 个迁移（来源 backfill）；加 --apply 执行")
            return 0
        stamp, directory = self.stamp_dir()
        dumps = self.dump_databases(directory, ["platform"])
        script = b"".join(self.ledger_insert(entry, "backfill") for entry in todo)
        self.db.apply("platform", script)
        (directory / "manifest.json").write_text(
            json.dumps(
                {
                    "stamp": stamp,
                    "head": self.git.head(),
                    "files": [],
                    "migrations": [],
                    "backfilled": [m.path for m in todo],
                    "dumps": dumps,
                    "status": "backfilled",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self.out(f"已补记 {len(todo)} 个迁移；备份与清单 {directory}")
        return 0

    # -- ledger-init ------------------------------------------------------------------------------
    def ledger_init(self, platform_through: int, analytics_through: int) -> int:
        if self.ledger() is not None:
            raise DeployError("迁移记录表已存在，不需要 ledger-init")
        files = self.git.head_files()
        up = [p for p in files if LEDGER_UP.match(p)]
        if len(up) != 1:
            raise DeployError("HEAD 中找不到唯一的 0122 迁移文件")
        blobs = self.git.blobs([up[0], *MANIFESTS.values()])
        script = lf(blobs[up[0]]) + b"\n"
        for database, through in (("platform", platform_through), ("analytics", analytics_through)):
            for entry in self.manifest(database, blobs):
                number = re.match(r"^(\d{4})_", entry.path.rsplit("/", 1)[-1])
                if number is None:
                    raise DeployError("迁移文件名没有编号：" + entry.path)
                if entry.path == up[0]:
                    script += self.ledger_insert(entry, "deploy")
                elif int(number[1]) <= through:
                    script += self.ledger_insert(entry, "backfill")
        stamp, directory = self.stamp_dir()
        dumps = self.dump_databases(directory, ["platform"])
        self.db.apply("platform", script)
        (directory / "manifest.json").write_text(
            json.dumps(
                {
                    "stamp": stamp,
                    "head": self.git.head(),
                    "files": [],
                    "migrations": [up[0]],
                    "dumps": dumps,
                    "status": "ledger_initialised",
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        self.out(
            f"迁移记录表已建立（平台 ≤{platform_through:04d}，"
            f"分析 ≤{analytics_through:04d} 已补记）"
        )
        return 0


def build(args: argparse.Namespace) -> Deployer:
    repo = Path(args.repo).resolve() if args.repo else ROOT
    profile_path = Path(args.profile)
    profile = load_profile(
        profile_path if profile_path.is_absolute() else repo / profile_path, repo
    )
    database = DockerDatabase(profile.container, profile.user, profile.names, subprocess_runner)
    deployer = Deployer(repo, profile, database)
    deployer.profile_path = profile_path if profile_path.is_absolute() else repo / profile_path
    return deployer


def profile_path_for(repo: Path) -> Path:
    return repo / DEFAULT_PROFILE


def build_runtime(args: argparse.Namespace) -> int:
    """Builds a fresh runtime directory (api/, web/, each with a build manifest) from a commit."""
    from local_runtime import build as builder  # type: ignore[import-not-found]

    repo = Path(args.repo).resolve() if args.repo else ROOT
    try:
        result = builder.build(
            repo,
            Path(args.out).resolve(),
            args.commit,
            install_web=not args.no_install,
            store_dir=Path(args.pnpm_store).resolve() if args.pnpm_store else None,
        )
    except builder.BuildError as error:
        raise DeployError(str(error)) from None
    print(json.dumps(result, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default=str(DEFAULT_PROFILE))
    parser.add_argument("--repo", default=None, help=argparse.SUPPRESS)
    parser.add_argument("--json", action="store_true", help="machine readable plan")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("plan")
    commands.add_parser("apply")
    rollback = commands.add_parser("rollback")
    rollback.add_argument("stamp")
    make = commands.add_parser("build")
    make.add_argument("--commit", default="HEAD")
    make.add_argument("--out", required=True)
    make.add_argument("--no-install", action="store_true")
    make.add_argument("--pnpm-store", default=None, help="the offline pnpm store (store-dir)")
    switch = commands.add_parser("switch")
    mode = switch.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--rollback", action="store_true")
    switch.add_argument("--stamp", default=None)
    switch.add_argument("--pnpm-store", default=None)
    fill = commands.add_parser("backfill")
    fill.add_argument("numbers", nargs="+")
    fill.add_argument("--apply", action="store_true")
    init = commands.add_parser("ledger-init")
    init.add_argument("--platform-through", type=int, required=True)
    init.add_argument("--analytics-through", type=int, required=True)
    args = parser.parse_args(argv)
    command = args.command or "plan"
    try:
        if command == "build":
            return build_runtime(args)
        deployer = build(args)
        if command == "plan":
            plan = deployer.plan()
            print(
                json.dumps(plan.as_json(), ensure_ascii=False, indent=2)
                if args.json
                else plan.render()
            )
            return 0 if plan.ok else 1
        if command == "apply":
            return deployer.apply()
        if command == "rollback":
            return deployer.rollback(args.stamp)
        if command == "switch":
            store = Path(args.pnpm_store).resolve() if args.pnpm_store else None
            if args.rollback:
                return deployer.switch_rollback(args.stamp)
            if args.apply:
                return deployer.switch_apply(store)
            lines, problems = deployer.switch_plan(store)
            print("\n".join(lines))
            for problem in problems:
                print("不能执行：" + problem)
            print("结果：可以执行" if not problems else "结果：不能执行")
            return 0 if not problems else 1
        if command == "backfill":
            return deployer.backfill(args.numbers, args.apply)
        return deployer.ledger_init(args.platform_through, args.analytics_through)
    except DeployError as error:
        print(f"失败：{error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
