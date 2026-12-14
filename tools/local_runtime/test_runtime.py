# ruff: noqa: E501
"""Runtime profile validation, build manifest verification and the launcher's resolved configuration."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from tools.local_runtime import build, compare, profile, serve

ROOT = Path(__file__).resolve().parents[2]
HEX = "a" * 64


def sample(tmp: Path) -> dict:
    def p(name: str) -> str:
        return str(tmp / name)

    return {
        "schema": "runtime-profile/1",
        "installation_root": p("install"),
        "candidate_root": p("api"),
        "state_dir": p("state"),
        "launch": {
            k: p(k)
            for k in (
                "operator_record",
                "certificate",
                "private_key",
                "credential_master_key_file",
                "dsh_artifact_manifest",
            )
        },
        "node": p("node"),
        "gateway_dir": p("gateway"),
        "agent_session_manifest": p("session.json"),
        "provider_stages_file": p("stages.jsonl"),
        "workflow_engine_file": p("engine.json"),
        "agent": {
            "model_policies": [["11111111-1111-4111-8111-111111111111", "4"]],
            "litellm_policy_resource": "22222222-2222-4222-8222-222222222222",
        },
        "content": {
            "facts_file": p("facts.json"),
            "normal_facts_file": p("normal.json"),
            "ca_bundle": p("ca.pem"),
            "engine_token_file": p("token"),
            "engine_origin": "https://localhost:19448",
            "broker_origin": "https://localhost:19449",
        },
        "connector": {
            "dir": p("connector"),
            "api_port": 19444,
            "postgres_port": 55434,
            "postgres_database": "specimen",
        },
        "account_label_reader_file": p("reader.json"),
        "identity_admin_file": p("admin.json"),
        "calendar": {
            "opening_hours_wheel": p("a.whl"),
            "candidate_site": p("site"),
            "pytz_wheel": p("b.whl"),
        },
        "pins": {"content.facts_file": HEX, "content.normal_facts_file": HEX},
    }


# -- profile --------------------------------------------------------------------------------------------
def test_a_complete_profile_parses_and_the_template_is_secret_free() -> None:
    parsed = profile.parse(sample(Path("/runtime")))
    assert parsed.candidate_root == Path("/runtime/api") and parsed.file(
        "launch.private_key"
    ) == Path("/runtime/private_key")
    template = json.loads((ROOT / "infra/local-runtime/runtime-profile.example.json").read_text())
    assert set(template) == profile.TOP_KEYS
    text = json.dumps(template)
    assert "/Users/" not in text and "password" not in text.lower() and "BEGIN" not in text


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.pop("node"), "profile fields differ"),
        (lambda d: d.update(extra=1), "profile fields differ"),
        (lambda d: d.update(schema="runtime-profile/2"), "unknown profile schema"),
        (lambda d: d.update(node="relative/node"), "absolute path"),
        (lambda d: d.update(node="<node binary>"), "absolute path"),
        (lambda d: d["launch"].pop("private_key"), "launch must hold exactly"),
        (lambda d: d["content"].update(engine_origin="http://localhost:1"), "https://localhost"),
        (lambda d: d["connector"].update(api_port=0), "connector.api_port"),
        (lambda d: d["connector"].update(postgres_database=""), "postgres_database"),
        (lambda d: d["agent"].update(model_policies=[["only one"]]), "model_policies"),
        (lambda d: d["pins"].pop("content.facts_file"), "pin required"),
        (lambda d: d["pins"].update({"content.nowhere": HEX}), "unknown field"),
        (lambda d: d["pins"].update({"launch.operator_record": "zz"}), "not a sha256"),
    ],
)
def test_an_invalid_profile_is_refused(change, message: str) -> None:  # type: ignore[no-untyped-def]
    raw = sample(Path("/runtime"))
    change(raw)
    with pytest.raises(profile.ProfileError, match=message):
        profile.parse(raw)


def test_loading_needs_an_owner_only_file_without_duplicate_fields(tmp_path: Path) -> None:
    path = tmp_path / "runtime-profile.json"
    path.write_text(json.dumps(sample(tmp_path)))
    path.chmod(0o644)
    with pytest.raises(profile.ProfileError, match="0600"):
        profile.load(path)
    path.chmod(0o600)
    assert profile.load(path).path == path
    path.write_text('{"schema": "runtime-profile/1", "schema": "runtime-profile/1"}')
    with pytest.raises(profile.ProfileError, match="duplicate field"):
        profile.load(path)
    link = tmp_path / "link.json"
    link.symlink_to(path)
    with pytest.raises(profile.ProfileError, match="0600"):
        profile.load(link)


def test_pins_must_still_match_the_data_files(tmp_path: Path) -> None:
    raw = copy.deepcopy(sample(tmp_path))
    facts, normal = tmp_path / "facts.json", tmp_path / "normal.json"
    facts.write_text("facts")
    normal.write_text("normal")
    raw["pins"] = {
        "content.facts_file": hashlib.sha256(b"facts").hexdigest(),
        "content.normal_facts_file": hashlib.sha256(b"normal").hexdigest(),
    }
    parsed = profile.parse(raw)
    parsed.verify_pins()
    facts.write_text("changed")
    with pytest.raises(profile.ProfileError, match="pinned file changed: content.facts_file"):
        parsed.verify_pins()
    assert parsed.redacted()["pins"] == [
        "content.facts_file",
        "content.normal_facts_file",
    ]  # names only


# -- build manifest -----------------------------------------------------------------------------------------
def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def source(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    files = {
        "apps/api/agent_platform_api/main.py": "MAIN\n",
        "apps/api/agent_platform_api/test_x.py": "T\n",
        "apps/api/pyproject.toml": "[project]\n",
        "tools/local_acceptance/api.py": "A\n",
        "tools/local_runtime/serve.py": "S\n",
        "infra/local-acceptance/profile.example.json": "{}\n",
        "migrations/platform/0001_a.up.sql": "SELECT 1;\n",
        "services/workflow-adapter/workflow_adapter.py": "W\n",
        "services/workflow-adapter/worker.py": "NOT INCLUDED\n",
        "apps/web/package.json": "{}\n",
        "apps/web/index.html": "<html>\n",
        "apps/web/vite.local-acceptance.config.mjs": "export default {}\n",
        "apps/web/src/App.tsx": "APP\n",
        "apps/web/src/App.test.tsx": "TEST\n",
        "package.json": "{}\n",
        "pnpm-lock.yaml": "lock\n",
        "pnpm-workspace.yaml": "packages: []\n",
        "docs/readme.md": "docs\n",
        "tools/local_deploy.py": "D\n",
    }
    repo.mkdir()
    git(repo, "init", "-q")
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "c")
    (repo / "apps/api/agent_platform_api/main.py").write_text("UNCOMMITTED\n")
    return repo


def test_a_build_holds_only_runtime_files_from_the_commit_and_verifies(
    source: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    logged: list[str] = []
    result = build.build(source, out, "HEAD", install_web=False, log=logged.append)
    api, web = Path(result["api"]), Path(result["web"])
    assert (
        api / "apps/api/agent_platform_api/main.py"
    ).read_text() == "MAIN\n"  # the commit, not the working tree
    names = {p.relative_to(api).as_posix() for p in api.rglob("*") if p.is_file()}
    assert (
        "apps/api/agent_platform_api/test_x.py" not in names
        and "services/workflow-adapter/worker.py" not in names
        and "docs/readme.md" not in names
    )
    assert (
        "services/workflow-adapter/workflow_adapter.py" in names
        and "tools/local_runtime/serve.py" in names
        and "tools/local_deploy.py" not in names
    )
    web_names = {p.relative_to(web).as_posix() for p in web.rglob("*") if p.is_file()}
    assert (
        "apps/web/src/App.tsx" in web_names
        and "apps/web/src/App.test.tsx" not in web_names
        and "pnpm-lock.yaml" in web_names
    )
    assert (
        build.verify_build(api) == {"commit": result["commit"], "kind": "api"}
        and build.verify_build(web)["kind"] == "web"
    )
    assert not any(p.is_symlink() for p in out.rglob("*"))
    with pytest.raises(build.BuildError, match="already exists"):
        build.build(source, out, "HEAD", install_web=False)


def test_the_web_dependencies_are_installed_from_the_offline_lockfile(
    source: Path, tmp_path: Path
) -> None:
    calls: list[tuple[list[str], Path]] = []

    def runner(args, cwd):  # type: ignore[no-untyped-def]
        calls.append((list(args), cwd))
        return subprocess.CompletedProcess(args, 0, b"", b"")

    result = build.build(
        source, tmp_path / "out", "HEAD", run=runner, pnpm=["pnpm"], log=lambda _m: None
    )
    assert calls == [(["pnpm", "install", "--frozen-lockfile", "--offline"], Path(result["web"]))]
    stored: list[list[str]] = []

    def keep(args, cwd):  # type: ignore[no-untyped-def]
        stored.append(list(args))
        return subprocess.CompletedProcess(args, 0, b"", b"")

    build.build(
        source,
        tmp_path / "out3",
        "HEAD",
        run=keep,
        pnpm=["pnpm"],
        store_dir=tmp_path / "store",
        log=lambda _m: None,
    )
    assert stored == [
        [
            "pnpm",
            "install",
            "--frozen-lockfile",
            "--offline",
            "--store-dir",
            str(tmp_path / "store"),
        ]
    ]
    (tmp_path / "out/web/node_modules").mkdir()
    (tmp_path / "out/web/node_modules/dep.js").write_text("dep")
    assert (
        build.verify_build(Path(result["web"]))["kind"] == "web"
    )  # installed packages are outside the manifest
    failing = lambda args, cwd: subprocess.CompletedProcess(args, 1, b"", b"offline store lacks x")  # noqa: E731
    with pytest.raises(build.BuildError, match="pnpm install failed: offline store lacks x"):
        build.build(
            source, tmp_path / "out2", "HEAD", run=failing, pnpm=["pnpm"], log=lambda _m: None
        )


def test_verification_catches_changed_missing_extra_and_linked_files(
    source: Path, tmp_path: Path
) -> None:
    api = Path(
        build.build(source, tmp_path / "out", "HEAD", install_web=False, log=lambda _m: None)["api"]
    )
    main = api / "apps/api/agent_platform_api/main.py"
    main.write_text("EDITED\n")
    with pytest.raises(
        build.BuildError, match="build file changed: apps/api/agent_platform_api/main.py"
    ):
        build.verify_build(api)
    main.write_text("MAIN\n")
    (api / "extra.py").write_text("x")
    with pytest.raises(build.BuildError, match="file not in the build manifest: extra.py"):
        build.verify_build(api)
    (api / "extra.py").unlink()
    (api / "__pycache__").mkdir()
    (api / "__pycache__/a.pyc").write_text("cache")
    build.verify_build(api)  # bytecode caches are ignored
    removed = api / "tools/local_acceptance/api.py"
    removed.unlink()
    with pytest.raises(build.BuildError, match="build file missing"):
        build.verify_build(api)
    removed.symlink_to(main)
    with pytest.raises(build.BuildError, match="symbolic link"):
        build.verify_build(api)
    removed.unlink()
    (api / build.MANIFEST_NAME).unlink()
    with pytest.raises(build.BuildError, match="manifest missing"):
        build.verify_build(api)


def test_a_bad_commit_or_a_tree_without_runtime_sources_is_refused(
    source: Path, tmp_path: Path
) -> None:
    with pytest.raises(build.BuildError, match="git rev-parse"):
        build.build(source, tmp_path / "a", "no-such-commit", install_web=False)
    (source / "empty.txt").write_text("x")
    git(source, "rm", "-q", "-r", "apps/web")
    git(source, "commit", "-qm", "no web")
    with pytest.raises(build.BuildError, match="does not hold the runtime sources"):
        build.build(source, tmp_path / "b", "HEAD", install_web=False)


# -- resolved configuration ------------------------------------------------------------------------------------
def test_resolve_prints_locations_workers_and_never_file_contents(tmp_path: Path) -> None:
    raw = sample(tmp_path)
    (tmp_path / "token").write_text("TOP-SECRET-VALUE")
    serve.configure(profile.parse(raw, tmp_path / "runtime-profile.json"))
    resolved = serve.resolve("candidate")
    text = json.dumps(resolved)
    assert "TOP-SECRET-VALUE" not in text and HEX not in text
    assert resolved["pins"] == ["content.facts_file", "content.normal_facts_file"]
    assert resolved["content"]["engine_token_file"] == {
        "path": str(tmp_path / "token"),
        "exists": True,
    }
    assert (
        resolved["workers"][:3] == ["test_claim", "query", "action"]
        and "node_notification" in resolved["workers"]
    )
    arguments = resolved["api_arguments"]
    assert (
        arguments[0] == "--serve"
        and "--model-key-reveal" in arguments
        and "--local-state" in arguments
    )
    assert arguments[arguments.index("--certificate") + 1] == str(tmp_path / "certificate")
    assert arguments[arguments.index("--profile") + 1] == str(
        tmp_path / "api/infra/local-acceptance/profile.example.json"
    )
    assert resolved["sys_path"] == [
        str(tmp_path / "api"),
        str(tmp_path / "api/apps/api"),
        str(tmp_path / "api/services/workflow-adapter"),
    ]
    assert resolved["worker_process"][-2:] == ["--profile", str(tmp_path / "runtime-profile.json")]
    assert resolved["environment_overrides"] == {
        "PLATFORM_ACCOUNT_LABEL_READER_FILE": str(tmp_path / "reader.json"),
        "PLATFORM_IDENTITY_ADMIN_FILE": str(tmp_path / "admin.json"),
    }
    assert resolved["events_file"] == str(tmp_path / "state/worker-events.jsonl")


def test_the_launcher_resolves_through_its_command_line(tmp_path: Path) -> None:
    path = tmp_path / "runtime-profile.json"
    path.write_text(json.dumps(sample(tmp_path)))
    path.chmod(0o600)
    done = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/local_runtime/serve.py"),
            "worker",
            "--profile",
            str(path),
            "--resolve",
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["mode"] == "worker"
    refused = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/local_runtime/serve.py"),
            "candidate",
            "--profile",
            str(path),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert (
        refused.returncode == 2 and "FAIL" in refused.stdout
    )  # run modes insist on the isolated interpreter flags


def test_the_repository_holds_no_machine_path_or_import_from_local() -> None:
    for name in (
        "serve",
        "profile",
        "build",
        "compare",
        "approval_scope",
        "egress_approval",
        "rc2_runtime",
        "connector_runtime",
        "bounded_observer",
    ):
        text = (ROOT / f"tools/local_runtime/{name}.py").read_text()
        assert "/Users/" not in text, name
        assert ".local/" not in text.replace("`.local/runtime-profile.json`", "").replace(
            ".local/local-acceptance", ""
        ) or name in {"compare", "profile"}, name


# -- equivalence with the legacy launcher (only where that launcher exists on this machine) ---------------------------
LEGACY = ROOT / ".local/agent-intent-20261015"
PRIVATE = ROOT / ".local/runtime-profile.json"


@pytest.mark.skipif(
    not (LEGACY / "serve_agent.py").exists() or not PRIVATE.exists(),
    reason="the private launcher is not on this machine",
)
def test_the_resolved_configuration_matches_the_running_launcher_except_for_justified_differences() -> (
    None
):
    serve.configure(profile.load(PRIVATE))
    justified, unexplained = compare.compare(LEGACY, serve.resolve("candidate"))
    assert unexplained == []
    assert {line.split(":")[0] for line in justified} == set(compare.JUSTIFIED) - {"startup_record"}


# -- rehearsal switches ------------------------------------------------------------------------------------------
def test_workers_and_rehearsal_are_optional_and_validated(tmp_path: Path) -> None:
    raw = sample(tmp_path)
    assert profile.parse(raw).workers_enabled is True and profile.parse(raw).rehearsal is None
    raw["workers"] = False
    raw["rehearsal"] = {
        "api_port": 19464,
        "platform_database_port": 55440,
        "api_profile": str(tmp_path / "launch.json"),
    }
    parsed = profile.parse(raw)
    assert parsed.workers_enabled is False and parsed.rehearsal == raw["rehearsal"]
    for change, message in (
        ({"workers": "no"}, "workers must be"),
        ({"rehearsal": {"api_port": 19464}}, "rehearsal must hold exactly"),
        ({"rehearsal": {**raw["rehearsal"], "api_port": 0}}, "rehearsal.api_port"),
        ({"rehearsal": {**raw["rehearsal"], "api_profile": "relative.json"}}, "absolute path"),
    ):
        with pytest.raises(profile.ProfileError, match=message):
            profile.parse({**raw, **change})


def test_a_rehearsal_profile_resolves_to_its_own_launch_profile_and_ports(tmp_path: Path) -> None:
    raw = sample(tmp_path)
    raw["workers"] = False
    raw["rehearsal"] = {
        "api_port": 19464,
        "platform_database_port": 55440,
        "api_profile": str(tmp_path / "launch.json"),
    }
    serve.configure(profile.parse(raw, tmp_path / "runtime-profile.json"))
    resolved = serve.resolve("candidate")
    assert resolved["workers_enabled"] is False and resolved["rehearsal"]["api_port"] == 19464
    assert resolved["api_arguments"][resolved["api_arguments"].index("--profile") + 1] == str(
        tmp_path / "launch.json"
    )


def test_the_port_override_moves_the_closed_api_checks_with_it() -> None:
    from tools.local_acceptance import launch

    before = (dict(launch.PORTS), dict(launch.ORIGINS))
    try:
        launch.override_ports(api=19464, platform_database=55440)
        assert launch.PORTS["api"] == 19464 and launch.ORIGINS["api"] == "https://localhost:19464"
        assert (
            launch.PORTS["platform_database"] == 55440
            and launch.ORIGINS["identity"] == before[1]["identity"]
        )
    finally:
        launch.PORTS.clear()
        launch.PORTS.update(before[0])
        launch.ORIGINS.clear()
        launch.ORIGINS.update(before[1])


def test_container_profile_leaves_the_feature_sections_and_agent_keys_out(tmp_path: Path) -> None:
    raw = json.loads(json.dumps(sample(tmp_path)))
    for key in ("connector", "content", "calendar"):
        raw.pop(key)
    raw["agent"] = {}
    raw["pins"] = {}
    raw["launch"].pop("operator_record")
    parsed = profile.parse(raw)
    assert parsed.optional("agent.model_policies") is None and parsed.optional("content.facts_file") is None
    raw["agent"] = {"model_policies": []}
    assert profile.parse(raw).optional("agent.model_policies") == []


def test_the_gateway_probe_gate_is_strict_only_when_a_launch_artifact_is_configured() -> None:
    from types import SimpleNamespace

    from agent_platform_api.provider_execution.gateway_transport import GatewayTransport

    gateway = SimpleNamespace(transport=GatewayTransport())
    other = SimpleNamespace(transport=SimpleNamespace())
    assert serve.gateway_probe_expected(gateway, True) is True
    assert serve.gateway_probe_expected(gateway, False) is False
    assert serve.gateway_probe_expected(other, False) is False
    with pytest.raises(AssertionError):
        serve.gateway_probe_expected(other, True)


def test_container_installation_allows_internal_origins_only_when_flagged(tmp_path: Path) -> None:
    raw = sample(tmp_path)
    raw["content"]["engine_origin"] = "https://platform:19601"
    raw["content"]["broker_origin"] = "https://platform:19602"
    with pytest.raises(profile.ProfileError, match="https://localhost"):
        profile.parse(copy.deepcopy(raw))
    raw["installation"] = "container"
    assert profile.parse(copy.deepcopy(raw)).container_installation is True
    raw["content"]["engine_origin"] = "https://other:19601"
    with pytest.raises(profile.ProfileError):
        profile.parse(copy.deepcopy(raw))
    raw["installation"] = "local"
    with pytest.raises(profile.ProfileError, match="installation"):
        profile.parse(copy.deepcopy(raw))
