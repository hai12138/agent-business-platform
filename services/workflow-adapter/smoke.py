"""Explicit isolated Compose + real REST gate. No SQL or embedded engine access."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4
from xml.etree import ElementTree

from gate_support import (
    arm64_compose,
    arm64_images,
    require_fresh_project,
    require_lifecycle_cases,
    run_runtime_gate,
)
from workflow_adapter import (
    EngineRecord,
    EngineResult,
    WorkflowEngineAdapter,
    WorkflowEnginePort,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).parent / "fixtures"
IMAGE = (
    "docker.io/flowable/flowable-rest:8.0.0@sha256:"
    "85fdcc11ef434cd49a4e5e101054390caa740096c5f75feeeecb26bdcc2f81d6"
)
POSTGRES = (
    "docker.io/library/postgres:16-alpine@sha256:"
    "1a66d744c1b459e13b05a8fca341da84cb63383e99ce262210efee5a319d4551"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-isolated-compose", action="store_true", required=True)
    parser.add_argument("--platform-runtime", action="store_true")
    parser.add_argument("--production-lifecycle", action="store_true")
    parser.add_argument("--arm64-dev", action="store_true")
    args = parser.parse_args()
    assert args.start_isolated_compose
    if args.platform_runtime and args.production_lifecycle:
        parser.error("select_one_platform_runtime_gate")
    development_images = arm64_images(ROOT) if args.arm64_dev else {}
    image_reference = development_images.get("flowable-rest", IMAGE)
    postgres_reference = development_images.get("postgres", POSTGRES)
    architecture = "arm64" if args.arm64_dev else "amd64"
    started = datetime.now(UTC).isoformat()
    run_id = "wf-gate-" + uuid4().hex[:12]
    folder = ROOT / ".local" / "workflow-gate" / run_id
    folder.mkdir(parents=True)
    checks: list[str] = []
    receipts: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {
        "status": "FAIL",
        "started_at": started,
        "project": run_id,
        "checks": checks,
        "receipts": receipts,
        "platform": "linux/" + architecture,
        "qualification_only": args.arm64_dev,
    }
    compose: list[str] = []
    created = False
    paused = False
    environment = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("FLOWABLE_", "PLATFORM_", "KEYCLOAK_", "COMPOSE_"))
    }

    def command(parts: list[str], timeout: int = 180) -> str:
        completed = subprocess.run(
            parts,
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if completed.returncode:
            # Never print compose interpolation, environment, credentials or server stacks.
            raise RuntimeError(
                "command_failed:" + parts[0] + ":" + str(completed.returncode)
            )
        return completed.stdout.strip() or completed.stderr.strip()

    def pass_check(name: str) -> None:
        checks.append(name)
        print("PASS " + name, flush=True)

    def ok(result: EngineResult) -> tuple[EngineRecord, ...]:
        receipts.append(asdict(result))
        assert result.error is None, result.error
        return result.records

    def failure(result: EngineResult, codes: set[str]) -> None:
        receipts.append(asdict(result))
        assert result.error is not None and result.error.code in codes, result
        assert result.trace_id

    def ready(adapter: WorkflowEnginePort) -> None:
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            result = adapter.health(str(uuid4()))
            if result.error is None:
                # The pinned REST app reports 8.0.0; the historical embedded Spike reports 8.0.0.0.
                assert result.engine_version in {"8.0.0", "8.0.0.0"}, (
                    result.engine_version
                )
                evidence["rest_engine_version"] = result.engine_version
                receipts.append(asdict(result))
                return
            time.sleep(0.5)  # Readiness polling, never a fabricated Timer outcome.
        raise RuntimeError("rest_readiness_deadline")

    try:
        if args.arm64_dev and (args.platform_runtime or args.production_lifecycle):
            assert environment.get("S1_TEST_ARM64_DEV") == "1", (
                "dedicated_arm64_test_db_required"
            )
        image = json.loads(command(["docker", "image", "inspect", image_reference]))[0]
        assert (
            "flowable/flowable-rest@" + image_reference.split("@", 1)[1]
            in image["RepoDigests"]
        )
        assert image["Architecture"] == architecture and image["Os"] == "linux"
        postgres_image = json.loads(
            command(["docker", "image", "inspect", postgres_reference])
        )[0]
        assert (
            postgres_image["Architecture"] == architecture
            and postgres_image["Os"] == "linux"
        )
        evidence["image"] = {
            "reference": image_reference,
            "id": image["Id"],
            "repo_digests": image["RepoDigests"],
        }
        evidence["postgres_image"] = postgres_reference
        evidence["docker"] = command(
            ["docker", "version", "--format", "{{.Server.Version}}"]
        )
        evidence["compose"] = command(["docker", "compose", "version", "--short"])
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 18090))
        variables = {}
        for prefix in ("PLATFORM", "KEYCLOAK", "FLOWABLE"):
            variables.update(
                {
                    prefix + "_DB_NAME": prefix.lower(),
                    prefix + "_DB_USER": prefix.lower() + "_app",
                    prefix + "_DB_PASSWORD": secrets.token_hex(24),
                }
            )
        variables.update(
            {
                "KEYCLOAK_ADMIN_USERNAME": "gate-admin",
                "KEYCLOAK_ADMIN_PASSWORD": secrets.token_hex(24),
                "FLOWABLE_ADMIN_USER": "gate-admin",
                "FLOWABLE_ADMIN_PASSWORD": secrets.token_hex(24),
            }
        )
        env_file = folder / "compose.env"
        env_file.write_text(
            "\n".join(k + "=" + v for k, v in variables.items()) + "\n",
            encoding="utf-8",
        )
        env_file.chmod(0o600)
        compose = [
            "docker",
            "compose",
            "--env-file",
            str(env_file),
            "-p",
            run_id,
            "-f",
            "infra/compose.yaml",
        ]
        if args.arm64_dev:
            compose = arm64_compose(ROOT, run_id, env_file, environment)
        configured = json.loads(command(compose + ["config", "--format", "json"]))
        assert configured["name"] == run_id
        volume_names = tuple(item["name"] for item in configured["volumes"].values())
        assert volume_names and all(isinstance(name, str) for name in volume_names)
        require_fresh_project(run_id, volume_names, command)
        created = True
        command(
            compose
            + [
                "up",
                "--detach",
                "--pull",
                "never",
                "--wait",
                "--wait-timeout",
                "180",
                "flowable-db",
                "flowable",
            ],
            timeout=210,
        )
        adapter: WorkflowEnginePort = WorkflowEngineAdapter(
            "http://127.0.0.1:18090/flowable-rest/service",
            variables["FLOWABLE_ADMIN_USER"],
            variables["FLOWABLE_ADMIN_PASSWORD"],
        )
        ready(adapter)
        java = command(compose + ["exec", "-T", "flowable", "java", "-version"])
        assert 'version "21' in java, java
        postgres = command(
            compose + ["exec", "-T", "flowable-db", "postgres", "--version"]
        )
        assert "16.15" in postgres, postgres
        evidence["java"] = java
        evidence["postgres_version"] = postgres
        flowable_id = command(compose + ["ps", "-q", "flowable"])
        flowable_container = json.loads(command(["docker", "inspect", flowable_id]))[0]
        assert flowable_container["Image"] == image["Id"]
        engine_environment = flowable_container["Config"]["Env"]
        assert (
            "SPRING_DATASOURCE_URL=jdbc:postgresql://flowable-db:5432/flowable"
            in engine_environment
        )
        logs = command(compose + ["logs", "--no-color", "flowable"])
        assert "Added connection org.postgresql.jdbc.PgConnection" in logs
        evidence["database_connection"] = (
            "Flowable Hikari log confirms PostgreSQL driver connection"
        )
        evidence["rest_endpoint"] = "http://127.0.0.1:18090/flowable-rest/service"
        evidence["source_commit"] = command(["git", "rev-parse", "HEAD"])
        evidence["input_sha256"] = {
            str(p.relative_to(ROOT)).replace("\\", "/"): hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in [
                ROOT / "infra/compose.yaml",
                ROOT / "infra/images.lock",
                Path(__file__),
                Path(__file__).with_name("workflow_adapter.py"),
                Path(__file__).with_name("gate_support.py"),
            ]
        }
        if args.arm64_dev:
            evidence["input_sha256"].update(
                {
                    name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                    for name in (
                        "infra/images.arm64-dev.lock.json",
                        "infra/compose.arm64-dev.yaml",
                    )
                }
            )
        db_id = command(compose + ["ps", "-q", "flowable-db"])
        db = json.loads(command(["docker", "inspect", db_id]))[0]
        assert db["State"]["Health"]["Status"] == "healthy"
        volumes = [m["Name"] for m in db["Mounts"] if m["Type"] == "volume"]
        assert volumes
        evidence["retained_volumes"] = volumes
        pass_check(
            "Frozen image, Java 21, PostgreSQL health and authenticated REST readiness"
        )

        def deploy_fixture(name: str) -> tuple[EngineRecord, EngineRecord]:
            xml = (FIXTURES / name).read_text(encoding="utf-8")
            deployment = ok(adapter.deploy(xml, str(uuid4())))[0]
            definition = ok(adapter.definitions(deployment.id, str(uuid4())))[0]
            assert definition.deployment_id == deployment.id
            return deployment, definition

        d1, v1 = deploy_fixture("human-v1.bpmn20.xml")
        assert v1.version == 1 and v1.key == "gateHuman"
        a = ok(adapter.start(v1.id, "gate-A", str(uuid4())))[0]
        task_a = ok(adapter.tasks(a.id, str(uuid4())))[0]
        assert task_a.name == "Human Review V1" and task_a.instance_id == a.id
        d2, v2 = deploy_fixture("human-v2.bpmn20.xml")
        assert v2.version == 2 and v2.key == v1.key and v2.id != v1.id
        b = ok(adapter.start(v2.id, "gate-B", str(uuid4())))[0]
        task_b = ok(adapter.tasks(b.id, str(uuid4())))[0]
        assert task_b.name == "Human Review V2"
        assert ok(adapter.instance(a.id, str(uuid4())))[0].definition_id == v1.id
        assert ok(adapter.instance(b.id, str(uuid4())))[0].definition_id == v2.id
        pass_check("REST deploy/start/query, Human Tasks and V1/V2 instance isolation")

        command(compose + ["restart", "flowable"])
        ready(adapter)
        assert command(compose + ["ps", "-q", "flowable-db"]) == db_id
        restored_db = json.loads(command(["docker", "inspect", db_id]))[0]
        assert [
            m["Name"] for m in restored_db["Mounts"] if m["Type"] == "volume"
        ] == volumes
        for deployment, definition, instance, task in (
            (d1, v1, a, task_a),
            (d2, v2, b, task_b),
        ):
            assert (
                ok(adapter.deployment(deployment.id, str(uuid4())))[0].id
                == deployment.id
            )
            assert (
                ok(adapter.instance(instance.id, str(uuid4())))[0].definition_id
                == definition.id
            )
            assert ok(adapter.tasks(instance.id, str(uuid4())))[0].id == task.id
        pass_check(
            "Controlled Flowable restart preserves deployments, exact versions, instances and tasks"
        )

        for instance, task in ((a, task_a), (b, task_b)):
            ok(adapter.complete(task.id, str(uuid4())))
            assert ok(adapter.tasks(instance.id, str(uuid4()))) == ()
            assert (
                ok(adapter.instance(instance.id, str(uuid4()), history=True))[0].ended
                is True
            )
        pass_check("Human Task completion reaches historic completed process state")

        _, timer_definition = deploy_fixture("timer.bpmn20.xml")
        timer = ok(adapter.start(timer_definition.id, "gate-timer", str(uuid4())))[0]
        assert ok(adapter.tasks(timer.id, str(uuid4()))) == ()
        assert len(ok(adapter.timers(timer.id, str(uuid4())))) == 1
        deadline = time.monotonic() + 60
        timer_tasks: tuple[EngineRecord, ...] = ()
        while time.monotonic() < deadline:
            timer_tasks = ok(adapter.tasks(timer.id, str(uuid4())))
            if timer_tasks:
                break
            time.sleep(0.25)
        assert len(timer_tasks) == 1 and timer_tasks[0].name == "After real timer"
        assert ok(adapter.timers(timer.id, str(uuid4()))) == ()
        ok(adapter.complete(timer_tasks[0].id, str(uuid4())))
        assert (
            ok(adapter.instance(timer.id, str(uuid4()), history=True))[0].ended is True
        )
        pass_check(
            "Real Timer job observed, automatically executed, continued and completed"
        )

        failure(
            adapter.deploy("<invalid-bpmn/>", str(uuid4())),
            {"invalid_request", "engine_http_error"},
        )
        failure(
            adapter.deployment("unknown-gate-deployment", str(uuid4())), {"not_found"}
        )
        failure(adapter.instance("unknown-gate-instance", str(uuid4())), {"not_found"})
        failure(
            adapter.start("unknown-gate-definition", "unknown", str(uuid4())),
            {"not_found", "invalid_request"},
        )
        failure(adapter.complete(task_a.id, str(uuid4())), {"not_found", "conflict"})
        failure(adapter.complete("unknown-gate-task", str(uuid4())), {"not_found"})
        command(compose + ["pause", "flowable"])
        paused = True
        bounded = WorkflowEngineAdapter(
            "http://127.0.0.1:18090/flowable-rest/service",
            variables["FLOWABLE_ADMIN_USER"],
            variables["FLOWABLE_ADMIN_PASSWORD"],
            timeout=0.2,
        )
        failure(bounded.health(str(uuid4())), {"engine_timeout"})
        command(compose + ["unpause", "flowable"])
        paused = False
        command(compose + ["stop", "flowable"])
        failure(
            adapter.health(str(uuid4())),
            {"engine_unavailable", "engine_timeout", "invalid_engine_response"},
        )
        command(compose + ["start", "flowable"])
        ready(adapter)
        pass_check(
            "Real invalid/unknown/duplicate, paused timeout and unavailable failures are controlled"
        )
        if args.platform_runtime or args.production_lifecycle:
            runtime_environment = dict(environment)
            runtime_environment.update(
                {
                    "S3_FLOWABLE_URL": "http://127.0.0.1:18090/flowable-rest/service",
                    "S3_FLOWABLE_USER": variables["FLOWABLE_ADMIN_USER"],
                    "S3_FLOWABLE_PASSWORD": variables["FLOWABLE_ADMIN_PASSWORD"],
                    "S3_GATE_PROJECT": run_id,
                    "S3_GATE_ENVFILE": str(folder / "compose.env"),
                    "PYTHONUNBUFFERED": "1",
                }
            )
            selected_test = "services/workflow-adapter/test_platform_runtime.py"
            if args.production_lifecycle:
                runtime_environment.pop("PYTEST_ADDOPTS", None)
                runtime_environment.pop("PYTEST_PLUGINS", None)
                selected_test = (
                    "services/workflow-adapter/test_production_lifecycle_real.py"
                )
                runtime_environment["S3_LIFECYCLE_GATE"] = run_id
                evidence["runtime_gate"] = "production_lifecycle"
                evidence["input_sha256"].update(
                    {
                        name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                        for name in (
                            selected_test,
                            "apps/api/agent_platform_api/main.py",
                            "apps/api/agent_platform_api/local_credential_server.py",
                            "apps/api/agent_platform_api/runtime/local_runtime.py",
                            "apps/api/tests/workflow_lifecycle_fixtures.py",
                        )
                    }
                )
            runtime_check = run_runtime_gate(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    selected_test,
                    "-o",
                    "pythonpath=apps/api apps/api/tests services/workflow-adapter",
                    "--tb=short",
                    "--junitxml=" + str(folder / "platform-runtime.xml"),
                    "-vv",
                    "--durations=18",
                ],
                root=ROOT,
                environment=runtime_environment,
                output_path=folder / "platform-runtime.log",
                secrets=tuple(
                    value for key, value in variables.items() if "PASSWORD" in key
                ),
                timeout=180,
            )
            evidence["platform_runtime_seconds"] = runtime_check.seconds
            evidence["platform_runtime_timed_out"] = runtime_check.timed_out
            if runtime_check.timed_out:
                raise RuntimeError(
                    "platform_runtime_timeout:180s:see_platform-runtime.log"
                )
            if runtime_check.returncode:
                raise RuntimeError("platform_runtime_integration_failed")
            suites = ElementTree.parse(folder / "platform-runtime.xml").getroot()
            if args.production_lifecycle:
                require_lifecycle_cases(suites)
            totals = {
                key: sum(int(suite.get(key, "0")) for suite in suites)
                for key in ("tests", "failures", "errors", "skipped")
            }
            evidence["platform_runtime_tests"] = totals
            if not totals["tests"] or any(
                totals[key] for key in ("failures", "errors", "skipped")
            ):
                raise RuntimeError("platform_runtime_incomplete_acceptance")
            pass_check(
                "Production lifespan HTTP queue, real Task/history, app restart, loss and revoke"
                if args.production_lifecycle
                else "Platform exact-version deployment/start, recovery, task management "
                "and required-work matrix"
            )
        evidence["fixture_sha256"] = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in FIXTURES.glob("*.xml")
        }
        if any(
            hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest
            for name, digest in evidence["input_sha256"].items()
        ):
            raise ValueError("qualification_sources_changed")
        evidence["status"] = "PASS"
    except Exception as error:  # noqa: BLE001 - persist unexpected gate failure before owned cleanup
        evidence["failure"] = type(error).__name__ + ":" + str(error)[:200]
        print("FAIL " + evidence["failure"], flush=True)
    finally:
        if created:
            try:
                if paused:
                    command(compose + ["unpause", "flowable"])
                command(compose + ["stop", "flowable", "flowable-db"])
                evidence["cleanup"] = (
                    "Owned services stopped; containers and named database volume retained"
                )
            except Exception:  # noqa: BLE001 - cleanup failure must never promote the gate
                evidence["status"] = "FAIL"
                evidence["cleanup"] = (
                    "Owned service stop failed; inspect isolated project"
                )
        evidence["finished_at"] = datetime.now(UTC).isoformat()
        (folder / "result.json").write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("Evidence: " + str(folder.relative_to(ROOT)), flush=True)
    return 0 if evidence["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
