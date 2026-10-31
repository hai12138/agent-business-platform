"""Flowable project plan/start guards with command doubles; no Docker, image or container."""

import copy
import json
import os
import re
import stat
from pathlib import Path
from typing import Any, Self

import pytest

from tools.local_acceptance import workflow_engine, workflow_services
from tools.local_acceptance.launch import ROOT
from tools.local_acceptance.test_initialization import approval

PROFILE = ROOT / "infra/local-acceptance/profile.example.json"
LOCK = json.loads((ROOT / "infra/images.arm64-dev.lock.json").read_text())


def plan() -> dict[str, Any]:
    return workflow_services.workflow_plan(json.loads(PROFILE.read_text()), LOCK)


def effective(values: dict[str, str]) -> dict[str, Any]:
    """Shape of `docker compose config --format json` for workflow-compose.yaml."""
    current = plan()
    return {
        "name": current["project"],
        "networks": {"default": {"name": current["project"] + "_default", "ipam": {}}},
        "volumes": {"engine-data": {"name": current["volume"]}},
        "services": {
            "flowable-db": {
                "image": current["images"]["postgres"],
                "platform": "linux/arm64",
                "volumes": [
                    {
                        "type": "volume",
                        "source": "engine-data",
                        "target": "/var/lib/postgresql/data",
                        "volume": {},
                    }
                ],
                "environment": {"POSTGRES_PASSWORD": values["LOCAL_WORKFLOW_DB_PASSWORD"]},
            },
            "flowable": {
                "image": current["images"]["flowable-rest"],
                "platform": "linux/arm64",
                "ports": [
                    {
                        "mode": "ingress",
                        "host_ip": "127.0.0.1",
                        "target": 8080,
                        "published": "19446",
                        "protocol": "tcp",
                    }
                ],
                "environment": {
                    "SPRING_DATASOURCE_URL": (
                        "jdbc:postgresql://flowable-db:5432/local_workflow_engine"
                    ),
                    "SPRING_DATASOURCE_PASSWORD": values["LOCAL_WORKFLOW_DB_PASSWORD"],
                    "FLOWABLE_REST_APP_ADMIN_USER_ID": "local-workflow-admin",
                    "FLOWABLE_REST_APP_ADMIN_PASSWORD": values["LOCAL_WORKFLOW_ADMIN_PASSWORD"],
                    "FLOWABLE_REST_APP_CREATE_DEMO_DEFINITIONS": "false",
                },
            },
        },
    }


VALUES = {"LOCAL_WORKFLOW_DB_PASSWORD": "synthetic-db", "LOCAL_WORKFLOW_ADMIN_PASSWORD": "admin"}


def test_plan_uses_locked_images_fixed_loopback_port_and_separate_project() -> None:
    current = plan()
    assert current["project"] == "local_acceptance_manual_workflow"
    assert current["owner_project"] == "local_acceptance_manual"
    assert current["volume"] == "local_acceptance_manual_workflow_engine_data"
    assert current["images"] == {
        "postgres": LOCK["images"]["postgres"]["reference"],
        "flowable-rest": LOCK["images"]["flowable-rest"]["reference"],
    }
    assert current["base_url"] == "http://127.0.0.1:19446/flowable-rest/service"
    assert current["qualification_only"] is True and current["real_calls_allowed"] is False


def test_default_plan_never_touches_docker(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(workflow_services, "command", lambda *a: pytest.fail("docker"))
    assert workflow_services.main(["--profile", str(PROFILE)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "PLAN_ONLY"


@pytest.mark.parametrize("fault", ["unlocked", "production-lock", "amd64-lock"])
def test_plan_requires_the_arm_development_lock(fault: str) -> None:
    lock = copy.deepcopy(LOCK)
    if fault == "unlocked":
        lock["images"]["flowable-rest"]["reference"] = "docker.io/flowable/flowable-rest:8.0.0"
    elif fault == "production-lock":
        lock["production_consumption"] = True
    else:
        lock["platform"] = "linux/amd64"
    with pytest.raises(ValueError):
        workflow_services.workflow_plan(json.loads(PROFILE.read_text()), lock)


def test_actual_compose_config_shape_is_accepted() -> None:
    workflow_services.validate_effective_workflow_compose(plan(), effective(VALUES), VALUES)


@pytest.mark.parametrize(
    "fault",
    [
        "extra-service",
        "project",
        "image",
        "platform",
        "privileged",
        "database-port",
        "engine-volume",
        "all-interfaces",
        "other-port",
        "second-port",
        "external-volume",
        "volume-name",
        "custom-network",
        "datasource",
        "admin-password",
        "demo-definitions",
    ],
)
def test_effective_compose_drift_fails_closed(fault: str) -> None:
    config = effective(VALUES)
    services = config["services"]
    database, engine = services["flowable-db"], services["flowable"]
    if fault == "extra-service":
        services["shell"] = copy.deepcopy(database)
    elif fault == "project":
        config["name"] = "local_acceptance_manual"
    elif fault == "image":
        engine["image"] = "docker.io/flowable/flowable-rest:latest"
    elif fault == "platform":
        database["platform"] = "linux/amd64"
    elif fault == "privileged":
        engine["privileged"] = True
    elif fault == "database-port":
        database["ports"] = [dict(engine["ports"][0], published="55436", target=5432)]
    elif fault == "engine-volume":
        engine["volumes"] = [{"type": "bind", "source": "/", "target": "/host"}]
    elif fault == "all-interfaces":
        engine["ports"][0]["host_ip"] = "0.0.0.0"
    elif fault == "other-port":
        engine["ports"][0]["published"] = "18080"
    elif fault == "second-port":
        engine["ports"].append(dict(engine["ports"][0], published="19447"))
    elif fault == "external-volume":
        config["volumes"]["engine-data"]["external"] = True
    elif fault == "volume-name":
        config["volumes"]["engine-data"]["name"] = "local_acceptance_platform_data"
    elif fault == "custom-network":
        config["networks"]["default"]["external"] = True
    elif fault == "datasource":
        engine["environment"]["SPRING_DATASOURCE_URL"] = "jdbc:postgresql://platform-db:5432/x"
    elif fault == "admin-password":
        engine["environment"]["FLOWABLE_REST_APP_ADMIN_PASSWORD"] = "other"
    else:
        engine["environment"]["FLOWABLE_REST_APP_CREATE_DEMO_DEFINITIONS"] = "true"
    with pytest.raises(ValueError):
        workflow_services.validate_effective_workflow_compose(plan(), config, VALUES)


class Probe:
    def __init__(self, busy: bool) -> None:
        self.busy, self.bound = busy, []

    def __call__(self, *_args: object) -> "Probe":
        return self

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def bind(self, address: tuple[str, int]) -> None:
        if self.busy:
            raise OSError("in use")
        self.bound.append(address)


@pytest.mark.parametrize("fault", ["remote-endpoint", "container", "volume", "busy-port", None])
def test_fresh_resource_check_covers_labels_names_endpoint_and_port(
    monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    filters: list[str] = []

    def command(arguments: list[str], _environment: dict[str, str]) -> str:
        if arguments[1] == "context":
            return json.dumps("tcp://10.0.0.8:2376" if fault == "remote-endpoint" else "unix:///s")
        filters.append(arguments[-1])
        if fault == "container" and arguments[1] == "ps":
            return "abc\n"
        if fault == "volume" and arguments[-1].startswith(
            "name=^local_acceptance_manual_workflow_"
        ):
            return "existing\n"
        return ""

    probe = Probe(fault == "busy-port")
    monkeypatch.setattr(workflow_services, "command", command)
    monkeypatch.setattr(workflow_services.socket, "socket", probe)
    if fault is None:
        workflow_services.require_fresh_workflow_resources(plan(), {})
        label = "label=com.docker.compose.project=local_acceptance_manual_workflow"
        assert filters == [
            label,
            label,
            label,
            "name=^local_acceptance_manual_workflow_default$",
            "name=^local_acceptance_manual_workflow_engine_data$",
        ]
        assert probe.bound == [("127.0.0.1", 19446)]
    else:
        with pytest.raises((ValueError, OSError)):
            workflow_services.require_fresh_workflow_resources(plan(), {})


def private_directory(path: Path) -> Path:
    path.mkdir(mode=0o700)
    path.chmod(0o700)
    return path.resolve()


@pytest.mark.parametrize(
    "fault", ["relative", "inside-repository", "parent-mode", "existing", "symlink-parent"]
)
def test_engine_destination_must_be_new_owner_private_and_outside_repository(
    tmp_path: Path, fault: str
) -> None:
    directory = private_directory(tmp_path / "private")
    target = directory / "workflow-engine.json"
    if fault == "relative":
        target = Path("workflow-engine.json")
    elif fault == "inside-repository":
        target = ROOT / ".local/workflow-engine.json"
    elif fault == "parent-mode":
        directory.chmod(0o755)
    elif fault == "existing":
        target.write_text("{}")
    else:
        (tmp_path / "alias").symlink_to(directory)
        target = tmp_path.resolve() / "alias/workflow-engine.json"
    with pytest.raises((ValueError, OSError)):
        workflow_services.validate_engine_destination(target)


@pytest.mark.parametrize(
    "fault", ["no-record", "wrong-action", "other-project", "no-engine-file", "not-arm-mac"]
)
def test_up_requires_matching_record_destination_and_arm_mac_before_docker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    monkeypatch.setattr(workflow_services, "command", lambda *a: pytest.fail("docker"))
    monkeypatch.setattr(workflow_services.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(workflow_services.platform, "machine", lambda: "arm64")
    record = tmp_path / "record.json"
    value = approval(workflow_services.ACTION)
    if fault == "wrong-action":
        value = approval("start_isolated_local_services")
    elif fault == "other-project":
        value["project"] = "local_acceptance_manual_workflow"
    elif fault == "not-arm-mac":
        monkeypatch.setattr(workflow_services.platform, "machine", lambda: "x86_64")
    record.write_text(json.dumps(value))
    arguments = ["--profile", str(PROFILE), "--action", "up"]
    if fault != "no-record":
        arguments += ["--operator-record", str(record)]
    if fault != "no-engine-file":
        directory = private_directory(tmp_path / "private")
        arguments += ["--engine-file", str(directory / "workflow-engine.json")]
    assert workflow_services.main(arguments) == 2


def test_start_writes_private_state_validates_config_then_engine_file_then_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve() / "repository"
    (root / ".local").mkdir(parents=True)
    monkeypatch.setattr(workflow_services, "ROOT", root)
    monkeypatch.setattr(workflow_services.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(workflow_services.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(os, "environ", {"PATH": "/synthetic", "DOCKER_HOST": "tcp://x"})
    engine_file = private_directory(tmp_path / "private") / "workflow-engine.json"
    calls: list[tuple[str, dict[str, str]]] = []

    def command(arguments: list[str], environment: dict[str, str]) -> str:
        assert arguments[:2] == ["docker", "compose"]
        if "config" in arguments:
            calls.append(("config", environment))
            text = Path(arguments[arguments.index("--env-file") + 1]).read_text()
            values = dict(re.findall(r"^(LOCAL_[A-Z_]+)='([^']*)'$", text, re.MULTILINE))
            return json.dumps(effective(values))
        assert arguments[-7:] == [
            "up",
            "--detach",
            "--pull",
            "never",
            "--wait",
            "--wait-timeout",
            "180",
        ]
        calls.append(("up" if engine_file.stat().st_size else "up-without-engine", environment))
        return ""

    monkeypatch.setattr(workflow_services, "command", command)
    monkeypatch.setattr(
        workflow_services,
        "require_fresh_workflow_resources",
        lambda p, e: calls.append(("fresh", e)),
    )
    workflow_services.start(plan(), engine_file)
    assert [step for step, _ in calls] == ["fresh", "config", "up"]
    assert all(environment == {"PATH": "/synthetic"} for _, environment in calls)
    state = root / ".local/local-acceptance/local_acceptance_manual/workflow"
    assert stat.S_IMODE(state.stat().st_mode) == 0o700
    envfile = state / "workflow.env"
    assert stat.S_IMODE(envfile.stat().st_mode) == 0o600
    values = dict(re.findall(r"^(LOCAL_[A-Z_]+)='([^']*)'$", envfile.read_text(), re.MULTILINE))
    settings = workflow_engine.read_workflow_engine_file(engine_file)
    assert settings.base_url == "http://127.0.0.1:19446/flowable-rest/service"
    assert settings.username == "local-workflow-admin"
    assert settings.password == values["LOCAL_WORKFLOW_ADMIN_PASSWORD"]
    assert values["LOCAL_WORKFLOW_DB_PASSWORD"] != values["LOCAL_WORKFLOW_ADMIN_PASSWORD"]
    assert stat.S_IMODE(engine_file.stat().st_mode) == 0o600


def test_config_drift_stops_before_engine_file_or_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve() / "repository"
    (root / ".local").mkdir(parents=True)
    monkeypatch.setattr(workflow_services, "ROOT", root)
    monkeypatch.setattr(workflow_services.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(workflow_services.platform, "machine", lambda: "arm64")
    engine_file = private_directory(tmp_path / "private") / "workflow-engine.json"
    steps: list[str] = []

    def command(arguments: list[str], _environment: dict[str, str]) -> str:
        steps.append(arguments[-1])
        config = effective(VALUES)
        config["services"]["flowable"]["ports"][0]["host_ip"] = "0.0.0.0"
        return json.dumps(config)

    monkeypatch.setattr(workflow_services, "command", command)
    monkeypatch.setattr(workflow_services, "require_fresh_workflow_resources", lambda p, e: None)
    with pytest.raises(ValueError):
        workflow_services.start(plan(), engine_file)
    assert steps == ["json"] and not os.path.lexists(engine_file)
