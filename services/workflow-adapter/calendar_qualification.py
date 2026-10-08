"""Pinned public REST Calendar diagnosis in fresh ARM resources; never a positive issuer.

This conformance harness retains expected capability rejections as blockers. It neither
alters the engine configuration nor substitutes elapsed timers for a working calendar.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from gate_support import arm64_compose, arm64_images

ROOT = Path(__file__).resolve().parents[2]
BASE = "http://127.0.0.1:18090/flowable-rest/service"
SOURCE = "0779d68e5a3385b74d8acb8bc37901ff54513249"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


class Probe:
    def __init__(self, username: str, password: str) -> None:
        self.authorization = (
            "Basic " + base64.b64encode((username + ":" + password).encode()).decode()
        )
        self.http = build_opener(ProxyHandler({}), NoRedirect())
        self.receipts: list[dict[str, Any]] = []

    def call(
        self,
        path: str,
        method: str = "GET",
        body: dict[str, Any] | None = None,
        *,
        raw: bytes | None = None,
        content_type: str = "application/json",
    ) -> tuple[int, Any]:
        request = Request(
            BASE + path,
            method=method,
            data=json.dumps(body).encode() if body is not None else raw,
            headers={"Authorization": self.authorization, "Content-Type": content_type},
        )
        try:
            with self.http.open(request, timeout=5) as response:
                status, data = response.status, response.read(1048577)
        except HTTPError as error:
            status, data = error.code, error.read(1048577)
        assert len(data) <= 1048576
        payload = json.loads(data) if data else None
        self.receipts.append(
            {"method": method, "path": path, "status": status, "body": payload}
        )
        return status, payload

    def ok(
        self, path: str, method: str = "GET", body: dict[str, Any] | None = None
    ) -> Any:
        status, result = self.call(path, method, body)
        assert 200 <= status < 300, (path, status, result)
        return result

    def deploy(self, timer: str, calendar: str = "") -> str:
        key = "calendarQualification" + uuid4().hex
        # Synthetic diagnostic input, never a Business Definition or production compiler.
        xml = (
            '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" '
            'xmlns:flowable="http://flowable.org/bpmn" targetNamespace="urn:calendar-qualification">'
            f'<process id="{key}" isExecutable="true"><startEvent id="start"/>'
            '<userTask id="work"/><endEvent id="end"/>'
            '<sequenceFlow id="a" sourceRef="start" targetRef="work"/>'
            '<sequenceFlow id="b" sourceRef="work" targetRef="end"/>'
            '<boundaryEvent id="deadline" attachedToRef="work" cancelActivity="false">'
            f"<timerEventDefinition {calendar}>{timer}</timerEventDefinition></boundaryEvent>"
            '<userTask id="notice"/><endEvent id="noticeEnd"/>'
            '<sequenceFlow id="c" sourceRef="deadline" targetRef="notice"/>'
            '<sequenceFlow id="d" sourceRef="notice" targetRef="noticeEnd"/>'
            "</process></definitions>"
        ).encode()
        boundary = uuid4().hex
        raw = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="{key}.bpmn20.xml"\r\nContent-Type: application/xml\r\n\r\n'
            ).encode()
            + xml
            + f"\r\n--{boundary}--\r\n".encode()
        )
        status, deployed = self.call(
            "/repository/deployments",
            "POST",
            raw=raw,
            content_type="multipart/form-data; boundary=" + boundary,
        )
        assert status == 201, deployed
        definitions = self.ok(
            "/repository/process-definitions?"
            + urlencode({"deploymentId": deployed["id"]})
        )["data"]
        assert len(definitions) == 1
        return str(definitions[0]["id"])

    def start(self, definition: str) -> str:
        return str(
            self.ok(
                "/runtime/process-instances",
                "POST",
                {
                    "processDefinitionId": definition,
                    "businessKey": "qualification-" + uuid4().hex,
                },
            )["id"]
        )

    def rows(self, collection: str, instance: str) -> list[dict[str, Any]]:
        result = self.ok(
            collection + "?" + urlencode({"processInstanceId": instance, "size": 100})
        )
        assert result["total"] == len(result["data"]) <= 100
        return list(result["data"])

    def wait_tasks(self, instance: str, notice_count: int) -> list[dict[str, Any]]:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            rows = self.rows("/runtime/tasks", instance)
            if (
                sum(row["taskDefinitionKey"] == "notice" for row in rows)
                == notice_count
            ):
                return rows
            time.sleep(0.2)
        raise AssertionError("engine_occurrence_deadline")


def main() -> int:
    project = "armdev-c5-calendar-" + uuid4().hex[:12]
    folder = ROOT / ".local" / "workflow-calendar" / project
    folder.mkdir(parents=True)
    env_file = folder / "compose.env"
    values: dict[str, str] = {}
    for prefix in ("PLATFORM", "KEYCLOAK", "FLOWABLE"):
        values.update(
            {
                prefix + "_DB_NAME": prefix.lower(),
                prefix + "_DB_USER": prefix.lower(),
                prefix + "_DB_PASSWORD": secrets.token_hex(24),
            }
        )
    values.update(
        {
            "KEYCLOAK_ADMIN_USERNAME": "qualification",
            "KEYCLOAK_ADMIN_PASSWORD": secrets.token_hex(24),
            "FLOWABLE_ADMIN_USER": "qualification",
            "FLOWABLE_ADMIN_PASSWORD": secrets.token_hex(24),
        }
    )
    env_file.write_text(
        "\n".join(key + "=" + value for key, value in values.items()) + "\n"
    )
    env_file.chmod(0o600)
    environment = dict(os.environ)
    compose = arm64_compose(ROOT, project, env_file, environment)
    images = arm64_images(ROOT)
    probe = Probe(values["FLOWABLE_ADMIN_USER"], values["FLOWABLE_ADMIN_PASSWORD"])
    result: dict[str, Any] = {
        "status": "FAIL",
        "calendar_qualification": "BLOCKED",
        "project": project,
        "source_commit": SOURCE,
        "image": images["flowable-rest"],
        "checks": [],
        "receipts": probe.receipts,
        "positive_calendar_issuer": False,
    }

    def check(name: str) -> None:
        result["checks"].append(name)
        print("PASS " + name, flush=True)

    started = False
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 18090))
        started = True
        launcher = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/arm64_dev.py"),
                "--project",
                project,
                "--env-file",
                str(env_file),
                "--service",
                "flowable",
                "--action",
                "up",
            ],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        (folder / "start.log").write_text(launcher.stdout + launcher.stderr)
        assert launcher.returncode == 0, "isolated_start_failed"

        def command(arguments: list[str]) -> str:
            completed = subprocess.run(
                arguments,
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            assert completed.returncode == 0, "identity_command_failed"
            return completed.stdout.strip()

        identity = json.loads(
            command(
                [
                    "docker",
                    "image",
                    "inspect",
                    images["flowable-rest"],
                    "--format",
                    "{{json .Id}}",
                ]
            )
        )
        container = command(compose + ["ps", "--quiet", "flowable"])
        assert container and "\n" not in container
        assert (
            command(["docker", "inspect", container, "--format", "{{.Image}}"])
            == identity
        )
        assert (
            command(
                [
                    "docker",
                    "image",
                    "inspect",
                    images["flowable-rest"],
                    "--format",
                    "{{.Os}}/{{.Architecture}}",
                ]
            )
            == "linux/arm64"
        )
        result["actual_image_id"] = identity
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                status, health = probe.call("/management/engine")
                if status == 200:
                    assert health["version"] == "8.0.0"
                    break
            except (OSError, URLError):
                pass
            time.sleep(0.2)
        else:
            raise AssertionError("engine_readiness_deadline")
        check("exact_engine_8_0_0_public_rest")

        cases = (
            (
                "registered_duration",
                "<timeDuration>PT60S</timeDuration>",
                'flowable:businessCalendarName="duration"',
                None,
            ),
            (
                "registered_cycle",
                "<timeCycle>0 0 9 ? * MON-FRI *</timeCycle>",
                'flowable:businessCalendarName="cycle"',
                None,
            ),
            (
                "custom_calendar",
                "<timeDuration>PT60S</timeDuration>",
                'flowable:businessCalendarName="qualification-holidays"',
                "Requested business calendar",
            ),
            (
                "advanced_name",
                "<timeCycle>0 0 9 ? * MON-FRI *</timeCycle>",
                'flowable:businessCalendarName="advancedCycle"',
                "Requested business calendar",
            ),
            (
                "six_field_dstzone",
                "<timeCycle>0 0 9 ? * MON-FRI DSTZONE:America/New_York</timeCycle>",
                "",
                "Failed to parse cron expression",
            ),
        )
        for name, timer, calendar, rejection in cases:
            definition = probe.deploy(timer, calendar)
            status, body = probe.call(
                "/runtime/process-instances",
                "POST",
                {"processDefinitionId": definition},
            )
            if rejection:
                assert status == 500 and rejection in json.dumps(body), (
                    name,
                    status,
                    body,
                )
            else:
                assert status == 201, (name, status, body)
                assert len(probe.rows("/management/timer-jobs", body["id"])) == 1
            check(
                name + ("_expected_capability_rejection" if rejection else "_supported")
            )

        instants = []
        for suffix in (
            "",
            " DSTZONE:America/New_York",
            " DSTZONE:Asia/Tokyo",
            " VER:2 DSTZONE:America/New_York",
        ):
            instance = probe.start(
                probe.deploy(f"<timeCycle>0 0 9 ? * MON-FRI *{suffix}</timeCycle>")
            )
            instants.append(
                probe.rows("/management/timer-jobs", instance)[0]["dueDate"]
            )
        # Seven fields consume the optional year, silently ignoring subsequent tokens.
        # In different zones local 09:00 cannot have the same absolute instant.
        assert len(set(instants)) == 1, instants
        result["ignored_timezone_instants"] = instants
        check("seven_field_dstzone_and_ver2_accepted_but_ignored_semantic_failure")

        # Offset specimens verify absolute instants only; no IANA gap/fold interpretation.
        for local, utc in (
            ("2027-03-14T03:30:00-04:00", "2027-03-14T07:30:00+00:00"),
            ("2027-11-07T01:30:00-04:00", "2027-11-07T05:30:00+00:00"),
            ("2027-11-07T01:30:00-05:00", "2027-11-07T06:30:00+00:00"),
        ):
            instance = probe.start(probe.deploy(f"<timeDate>{local}</timeDate>"))
            due = probe.rows("/management/timer-jobs", instance)[0]["dueDate"]
            assert datetime.fromisoformat(
                due.replace("Z", "+00:00")
            ) == datetime.fromisoformat(utc)
        check("absolute_offsets_distinguish_fold_instants_without_iana_qualification")

        instance = probe.start(probe.deploy("<timeDuration>PT2S</timeDuration>"))
        original = probe.rows("/runtime/tasks", instance)[0]["id"]
        rows = probe.wait_tasks(instance, 1)
        assert original in {row["id"] for row in rows} and len(rows) == 2
        check("elapsed_noninterrupting_occurrence_retains_original_task")

        instance = probe.start(probe.deploy("<timeDuration>PT60S</timeDuration>"))
        assert len(probe.rows("/management/timer-jobs", instance)) == 1
        work = probe.rows("/runtime/tasks", instance)[0]["id"]
        probe.ok("/runtime/tasks/" + work, "POST", {"action": "complete"})
        assert probe.rows("/management/timer-jobs", instance) == []
        assert probe.rows("/runtime/tasks", instance) == []
        check("elapsed_completion_cancels_unfired_sla")

        instance = probe.start(probe.deploy("<timeDuration>PT2S</timeDuration>"))
        due = probe.rows("/management/timer-jobs", instance)[0]["dueDate"]
        probe.ok("/runtime/process-instances/" + instance, "PUT", {"action": "suspend"})
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            rows = probe.rows("/runtime/tasks", instance)
            assert len(rows) == 1 and rows[0]["taskDefinitionKey"] == "work"
            time.sleep(0.2)
        suspended = probe.rows("/management/suspended-jobs", instance)
        assert len(suspended) == 1 and suspended[0]["dueDate"] == due
        probe.ok(
            "/runtime/process-instances/" + instance, "PUT", {"action": "activate"}
        )
        rows = probe.wait_tasks(instance, 1)
        assert len(rows) == 2
        assert probe.rows("/management/timer-jobs", instance) == []
        check("elapsed_suspend_retains_due_date_and_resumes_one_overdue_occurrence")

        instance = probe.start(probe.deploy("<timeCycle>R2/PT2S</timeCycle>"))
        rows = probe.wait_tasks(instance, 2)
        assert (
            len(rows) == 3
            and sum(row["taskDefinitionKey"] == "work" for row in rows) == 1
        )
        assert probe.rows("/management/timer-jobs", instance) == []
        check("bounded_repeat_has_two_distinct_engine_occurrences")
        result["status"] = "PASS_WITH_LIMITATIONS"
        result["blockers"] = [
            "holiday_and_working_hours_not_registered",
            "per_schedule_iana_not_registered",
            "gap_fold_policy_and_rule_tzdata_replay_unqualified",
        ]
    except (AssertionError, OSError, ValueError, subprocess.SubprocessError) as error:
        result["error"] = type(error).__name__ + ":" + str(error)
    finally:
        if started:
            stopped = subprocess.run(
                compose + ["stop", "flowable", "flowable-db"],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            (folder / "stop.log").write_text(stopped.stdout + stopped.stderr)
            result["owned_services_stopped"] = stopped.returncode == 0
            if stopped.returncode:
                result["status"] = "FAIL"
        (folder / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(
            json.dumps(
                {
                    "status": result["status"],
                    "calendar_qualification": "BLOCKED",
                    "project": project,
                    "checks": len(result["checks"]),
                    "evidence": str(folder.relative_to(ROOT) / "result.json"),
                }
            ),
            flush=True,
        )
    return 0 if result["status"] == "PASS_WITH_LIMITATIONS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
