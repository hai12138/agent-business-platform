"""Hold the original owned K03 graph for CUA, with an actual localhost Web origin.

Only the external IdP and intentional lost responses are synthetic. There is no browser
controller, retained target, model, DSH, arbitrary upstream or arbitrary SQL entry point.
Importing this module does not create resources. --start-owned is explicitly required.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import mimetypes
import re
import secrets
import signal
import socket
import subprocess
import threading
import time
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import uuid4

from tools.analyst_owned_postgres import (
    OwnedResourceLimits,
    _docker,
    closed_environment,
)

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
PG_LIMITS = OwnedResourceLimits(512, 1)
WORKFLOW_LIMITS = OwnedResourceLimits(1024, 2)
REQUIRED_RESERVE = 1024 * MIB
PLANNED_BYTES = 2048 * MIB
CLIENT = "k03-cua-owned"
CHECKS = (
    "deploy-command-read-lost-write-locked",
    "deploy-ready-real-flowable",
    "deploy-foreign-selector-denied",
    "deploy-response-lost-write-locked",
    "deploy-reopen-retains-unknown",
    "role-policy-cancel-zero-write",
    "role-policy-saved-exact-rule",
    "role-policy-real-conflict",
    "role-policy-response-lost-narrow",
    "role-policy-reopen-retains-unknown",
    "role-policy-readonly-recovery",
    "role-policy-reader-denied",
    "modal-keyboard-focus",
    "identity-change-clears-draft",
)
FAULTS = ("lose-command-read", "lose-deploy", "lose-policy", "race-policy")


def memory_bytes(value: str) -> int:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(B|KiB|MiB|GiB)\s*", value)
    if match is None:
        raise ValueError("unrecognized_docker_memory_unit")
    return int(
        float(match[1]) * {"B": 1, "KiB": 1024, "MiB": MIB, "GiB": 1024 * MIB}[match[2]]
    )


def capacity_observation() -> dict[str, Any]:
    """Fresh allowlisted observation, performed before any create; no Env or logs."""
    endpoint = json.loads(
        _docker("", "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}")
    )
    if not isinstance(endpoint, str) or not endpoint.startswith("unix:///"):
        raise ValueError("owned_local_docker_required")
    info = json.loads(
        _docker(endpoint, "info", "--format", "[{{json .MemTotal}},{{json .NCPU}}]")
    )
    if (
        not isinstance(info, list)
        or len(info) != 2
        or any(type(value) is not int for value in info)
        or not 1024 * MIB <= info[0] <= 1024 * 1024 * MIB
        or not 1 <= info[1] <= 1024
    ):
        raise ValueError("capacity_info_invalid_no_create")
    total, cpus = info
    running = _docker(endpoint, "ps", "--quiet", "--no-trunc").splitlines()
    if (
        not running
        or len(set(running)) != len(running)
        or any(
            re.fullmatch(r"[a-f0-9]{64}", identifier) is None for identifier in running
        )
    ):
        raise ValueError("capacity_inventory_missing_no_create")
    stats = _docker(
        endpoint,
        "stats",
        "--no-stream",
        "--no-trunc",
        "--format",
        '{"id":{{json .ID}},"memory":{{json .MemUsage}}}',
    )
    rows = [json.loads(line) for line in stats.splitlines() if line.strip()]
    observed = set()
    used = 0
    for row in rows:
        if (
            not isinstance(row, dict)
            or set(row) != {"id", "memory"}
            or not isinstance(row["id"], str)
            or row["id"] not in running
            or row["id"] in observed
            or not isinstance(row["memory"], str)
            or row["memory"].count("/") != 1
        ):
            raise ValueError("capacity_stats_invalid_no_create")
        consumption, limit = (memory_bytes(part) for part in row["memory"].split("/"))
        if not 0 <= consumption <= limit or not 0 < limit <= total:
            raise ValueError("capacity_memory_invalid_no_create")
        used += consumption
        observed.add(row["id"])
    if observed != set(running):
        raise ValueError("capacity_stats_incomplete_no_create")
    margin = total - used - PLANNED_BYTES
    return {
        "observed_unix": time.time(),
        "vm_total_bytes": total,
        "vm_cpus": cpus,
        "reported_used_bytes": used,
        "running_count": len(rows),
        "planned_peak_bytes": PLANNED_BYTES,
        "required_reserve_bytes": REQUIRED_RESERVE,
        "nominal_margin_bytes": margin,
        "fits": margin >= REQUIRED_RESERVE and cpus >= 4,
        "limitation": "Working-set estimate excludes future growth; not a capacity guarantee.",
    }


def web_source_inputs() -> dict[str, str]:
    files = {
        path
        for folder in ("apps/web/src", "apps/web/public")
        for path in (ROOT / folder).rglob("*")
        if path.is_file()
    }
    files.update(
        ROOT / name
        for name in (
            "apps/web/index.html",
            "apps/web/package.json",
            "pnpm-lock.yaml",
            "tools/frontend-k03-cua-build.mjs",
        )
    )
    if any(path.is_symlink() for path in files):
        raise ValueError("web_source_symlink_rejected")
    return {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(files)
    }


def web_asset_inputs(assets: Path) -> dict[str, str]:
    manifest = json.loads((assets / "build-manifest.json").read_text())
    if not isinstance(manifest, dict) or manifest.get("sources") != web_source_inputs():
        raise ValueError("web_build_sources_changed")
    files = [path for path in assets.rglob("*") if path.is_file()]
    if any(path.is_symlink() for path in files):
        raise ValueError("web_asset_symlink_rejected")
    actual = {
        str(path.relative_to(assets)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(files)
    }
    declared = manifest.get("assets")
    if (
        not isinstance(declared, dict)
        or not declared
        or declared
        != {
            name: digest
            for name, digest in actual.items()
            if name != "build-manifest.json"
        }
    ):
        raise ValueError("web_build_assets_changed")
    return actual


def source_inputs() -> dict[str, str]:
    files: set[Path] = set()
    for folder in (
        "apps/api/agent_platform_api",
        "apps/api/tests",
        "services/workflow-adapter",
    ):
        files.update((ROOT / folder).rglob("*.py"))
    files.update((ROOT / "migrations/platform").rglob("*.sql"))
    files.update(
        ROOT / name
        for name in (
            "tools/analyst_owned_postgres.py",
            "tools/business_policy_owned_workflow.py",
            "tools/local_acceptance/k03_ui.py",
            "tools/local_acceptance/migrate.py",
            "tools/k03_cua_fixture.py",
            "tools/frontend-k03-cua-build.mjs",
            "infra/images.lock",
            "infra/images.arm64-dev.lock.json",
            "infra/local-acceptance/migrations.json",
            "apps/api/uv.lock",
        )
    )
    return web_source_inputs() | {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(files)
    }


def write_new(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
    path.chmod(0o600)


def policy_values(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        (
            {
                key: value
                for key, value in row.items()
                if key not in {"id", "role_id", "domain"}
            }
            for row in rows
        ),
        key=lambda row: json.dumps(row, sort_keys=True),
    )


class SyntheticIdentity:
    """Finite PKCE identities; tokens remain inside fixture/browser transports."""

    def __init__(self, origin: str) -> None:
        self.origin = origin
        self.codes: dict[str, tuple[str, str, float]] = {}
        self.access: dict[str, tuple[str, float]] = {}
        self.refresh: dict[str, tuple[str, float]] = {}
        self.login_actor = "writer"
        self.next_refresh_actor: str | None = None

    def authorize(self, values: dict[str, list[str]]) -> str:
        required = {
            "client_id",
            "redirect_uri",
            "response_type",
            "scope",
            "response_mode",
            "state",
            "code_challenge",
            "code_challenge_method",
        }
        if (
            not required <= values.keys()
            or set(values) - required - {"prompt"}
            or any(len(value) != 1 for value in values.values())
            or values["client_id"] != [CLIENT]
            or values["redirect_uri"] != [self.origin + "/login"]
            or values["response_type"] != ["code"]
            or values["scope"] != ["openid"]
            or values["response_mode"] != ["query"]
            or values["code_challenge_method"] != ["S256"]
            or not re.fullmatch(r"[A-Za-z0-9_-]{43}", values["code_challenge"][0])
            or not re.fullmatch(r"[A-Za-z0-9._~-]{8,512}", values["state"][0])
        ):
            raise ValueError("synthetic_oidc_request_rejected")
        code = secrets.token_urlsafe(32)
        self.codes[code] = (
            self.login_actor,
            values["code_challenge"][0],
            time.monotonic() + 60,
        )
        return (
            self.origin
            + "/login?"
            + urlencode(
                {
                    "code": code,
                    "state": values["state"][0],
                    "iss": self.origin + "/oidc",
                }
            )
        )

    def token(self, values: dict[str, list[str]]) -> dict[str, Any]:
        if any(len(value) != 1 for value in values.values()) or values.get(
            "client_id"
        ) != [CLIENT]:
            raise ValueError("synthetic_oidc_request_rejected")
        now = time.monotonic()
        if values.get("grant_type") == ["authorization_code"]:
            if set(values) != {
                "grant_type",
                "client_id",
                "redirect_uri",
                "code",
                "code_verifier",
            }:
                raise ValueError("synthetic_oidc_request_rejected")
            code = self.codes.pop(values["code"][0], None)
            verifier = values["code_verifier"][0]
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .decode()
                .rstrip("=")
            )
            if (
                code is None
                or code[2] <= now
                or digest != code[1]
                or values["redirect_uri"] != [self.origin + "/login"]
                or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier)
            ):
                raise ValueError("synthetic_oidc_grant_rejected")
            actor, expires = code[0], now + 3600
        elif values.get("grant_type") == ["refresh_token"]:
            if set(values) != {"grant_type", "client_id", "refresh_token"}:
                raise ValueError("synthetic_oidc_request_rejected")
            refresh = self.refresh.pop(values["refresh_token"][0], None)
            if refresh is None or refresh[1] <= now:
                raise ValueError("synthetic_oidc_grant_rejected")
            actor, expires = self.next_refresh_actor or refresh[0], refresh[1]
            self.next_refresh_actor = None
        else:
            raise ValueError("synthetic_oidc_request_rejected")
        access, refresh_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        self.access[access] = actor, now + 30
        self.refresh[refresh_token] = actor, expires
        return {
            "access_token": access,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "expires_in": 30,
        }

    def actor(self, authorization: str) -> str:
        row = self.access.get(authorization.removeprefix("Bearer "))
        if (
            not authorization.startswith("Bearer ")
            or row is None
            or row[1] <= time.monotonic()
        ):
            raise PermissionError("synthetic_session_expired")
        return row[0]


class BrowserState:
    def __init__(self, fixture: Any, origin: str, output: Path) -> None:
        self.fixture, self.origin, self.output = fixture, origin, output
        self.identity = SyntheticIdentity(origin)
        self.lock = threading.RLock()
        self.armed: set[str] = set()
        self.fault_counts = dict.fromkeys(FAULTS, 0)
        self.observed: set[str] = set()
        self.calls: list[dict[str, Any]] = []
        self.deployments: list[dict[str, Any]] = []
        self.deployment_requests: list[dict[str, Any]] = []
        self.policy_writes: list[dict[str, Any]] = []
        self.stop = threading.Event()
        self.outcome = "ABORTED"

    @property
    def policy_path(self) -> str:
        return "/v1/access/role-policies/business/" + str(self.fixture.role)

    def rule(self, action: str, capability: Any) -> dict[str, Any]:
        return {
            "action": action,
            "resource_type": "business_capability",
            "effect": "allow",
            "scope": "explicit_resources",
            "environment": "TEST",
            "resource_ids": [str(capability)],
            "business_id": str(self.fixture.business),
            "business_version_id": str(self.fixture.version),
        }

    def forward(
        self, method: str, path: str, body: Any, actor: str
    ) -> tuple[int, Any, bool]:
        if (
            actor not in {"writer", "reader"}
            or not path.startswith("/v1/")
            or "#" in path
        ):
            raise ValueError("owned_browser_request_rejected")
        with self.lock:
            if len(self.calls) >= 10000:
                raise ValueError("owned_browser_request_limit")
            if (
                method == "PUT"
                and path == self.policy_path
                and "race-policy" in self.armed
            ):
                self.armed.remove("race-policy")
                status, current = self.fixture.request(path)
                assert status == 200
                status, _ = self.fixture.request(
                    path,
                    method="PUT",
                    body={
                        "expected_version": current["policy_version"],
                        "policies": [
                            *policy_values(current["policies"]),
                            self.rule("query", self.fixture.rival_capability),
                        ],
                    },
                )
                assert status == 200
                self.fault_counts["race-policy"] += 1
            status, value = self.fixture.request(
                path, method=method, body=body, actor=actor
            )
            self.calls.append(
                {"method": method, "path": path, "status": status, "actor": actor}
            )
            if (
                method == "POST"
                and path == "/v1/workflow-deployments"
                and status == 202
            ):
                self.deployments.append(value)
                self.deployment_requests.append({"request": body, "actor": actor})
            if method == "PUT" and path == self.policy_path:
                self.policy_writes.append(
                    {
                        "request": body,
                        "status": status,
                        "response": value,
                        "actor": actor,
                    }
                )
            fault = (
                "lose-command-read"
                if method == "GET" and path.startswith("/v1/runtime-commands/")
                else "lose-deploy"
                if method == "POST" and path == "/v1/workflow-deployments"
                else "lose-policy"
                if method == "PUT" and path == self.policy_path
                else None
            )
            lost = fault is not None and fault in self.armed and 200 <= status < 300
            if lost and fault is not None:
                self.armed.remove(fault)
                self.fault_counts[fault] += 1
            return status, value, lost

    def verify(self) -> dict[str, Any]:
        """Original real HTTP/PG assertions plus public Flowable association evidence."""
        with self.lock:
            assert self.observed == set(CHECKS), "browser_observations_incomplete"
            assert not self.armed and all(
                value == 1 for value in self.fault_counts.values()
            )
            assert len(self.deployments) == len(self.deployment_requests) == 2
            assert (
                sum(
                    c["method"] == "POST" and c["path"] == "/v1/workflow-deployments"
                    for c in self.calls
                )
                == 2
            ), "deployment_replayed"
            writes = [row for row in self.policy_writes if row["actor"] == "writer"]
            assert [row["status"] for row in writes] == [200, 409, 200], (
                "policy_write_replayed"
            )
            status, current = self.fixture.request(self.policy_path)
            assert status == 200
            expected = [
                self.rule("query", self.fixture.capability),
                self.rule("query", self.fixture.rival_capability),
                self.rule("action", self.fixture.action_capability),
            ]
            assert policy_values(current["policies"]) == policy_values(expected)
            assert (
                current["policy_version"]
                == writes[-1]["request"]["expected_version"] + 1
            )
            assert policy_values(current["policies"]) == policy_values(
                writes[-1]["request"]["policies"]
            )
            # Actual persisted repository snapshot, not a browser/mock response.
            snapshot = self.fixture.store.policy_snapshot()
            stored = [p for p in snapshot.policies if p.role_id == self.fixture.role]
            assert len(stored) == 3
            assert {
                (p.action, tuple(str(v) for v in p.resource_ids)) for p in stored
            } == {
                ("query", (str(self.fixture.capability),)),
                ("query", (str(self.fixture.rival_capability),)),
                ("action", (str(self.fixture.action_capability),)),
            }
            assert all(
                p.environment == "TEST"
                and p.business_id == self.fixture.business
                and p.business_version_id == self.fixture.version
                and p.resource_type == "business_capability"
                and p.effect.value == "allow"
                and p.scope.value == "explicit_resources"
                for p in stored
            )
            status, _ = self.fixture.request(
                self.policy_path,
                method="PUT",
                actor="reader",
                body={"expected_version": 0, "policies": []},
            )
            assert status == 403
            assert self.fixture.store.policy_snapshot() == snapshot, (
                "denied_write_changed_state"
            )
            associations = []
            expected_pairs = {
                (str(self.fixture.business), str(self.fixture.version)),
                (str(self.fixture.lost_business), str(self.fixture.lost_version)),
            }
            actual_pairs = set()
            command_ids, deployment_ids = set(), set()
            for submitted, command in zip(
                self.deployment_requests, self.deployments, strict=True
            ):
                request = submitted["request"]
                assert submitted["actor"] == "writer"
                assert set(request) == {
                    "business_id",
                    "version_id",
                    "environment",
                    "idempotency_key",
                }
                pair = (request["business_id"], request["version_id"])
                assert pair in expected_pairs and pair not in actual_pairs, (
                    "wrong_owned_version"
                )
                actual_pairs.add(pair)
                assert request["environment"] == "TEST"
                assert (
                    command["kind"] == "deploy"
                    and command["key"] == request["idempotency_key"]
                )
                assert (command["business_id"], command["version_id"]) == pair
                assert command["actor_id"] == str(self.fixture.writer)
                assert (
                    command["id"] not in command_ids
                    and command["target_id"] not in deployment_ids
                )
                command_ids.add(command["id"])
                deployment_ids.add(command["target_id"])
                status, receipt = self.fixture.request(
                    "/v1/runtime-commands/" + command["id"]
                )
                assert status == 200 and receipt["state"] == "succeeded"
                for key in (
                    "id",
                    "target_id",
                    "business_id",
                    "version_id",
                    "actor_id",
                    "kind",
                    "key",
                    "request_hash",
                    "trace_id",
                ):
                    assert receipt[key] == command[key], "saved_command_changed"
                status, deployment = self.fixture.request(
                    "/v1/workflow-deployments/" + receipt["target_id"]
                )
                assert status == 200 and deployment["id"] == receipt["target_id"]
                assert (deployment["business_id"], deployment["version_id"]) == pair
                assert deployment["environment"] == "TEST"
                engine = self.fixture.flowable.adapter()
                definitions = engine.definitions(
                    deployment["engine_deployment_id"], str(uuid4())
                )
                assert (
                    definitions.error is None
                    and definitions.total == 1
                    and len(definitions.records) == 1
                )
                actual = definitions.records[0]
                assert (actual.id, actual.deployment_id) == (
                    deployment["definition_id"],
                    deployment["engine_deployment_id"],
                )
                associations.append(
                    {
                        "business_id": pair[0],
                        "version_id": pair[1],
                        "command_id": command["id"],
                        "platform_deployment_id": deployment["id"],
                        "definition": actual.id,
                        "deployment": actual.deployment_id,
                    }
                )
            assert actual_pairs == expected_pairs

            return {
                "status": "PASS_WITH_LIMITATIONS",
                "evidence": "cua_real_owned_api_pg_flowable",
                "original_pytest_browser_node_executed": False,
                "human_visual_approval": False,
                "observations": sorted(self.observed),
                "fault_counts": self.fault_counts,
                "calls": self.calls,
                "policy_writes": self.policy_writes,
                "policy_version": current["policy_version"],
                "flowable_associations": associations,
            }

    def control(self, values: dict[str, list[str]]) -> None:
        if set(values) != {"action"} or len(values["action"]) != 1:
            raise ValueError("control_rejected")
        action = values["action"][0]
        with self.lock:
            if action in FAULTS:
                if action in self.armed or self.fault_counts[action]:
                    raise ValueError("fault_already_armed_or_consumed")
                self.armed.add(action)
            elif action == "next-refresh-reader":
                self.identity.next_refresh_actor = "reader"
                self.identity.login_actor = "reader"
            elif action.startswith("observed:") and action[9:] in CHECKS:
                self.observed.add(action[9:])
            elif action == "verify-and-close":
                result = self.verify()
                write_new(self.output / "browser-result.json", result)
                self.outcome = "VERIFIED"
                self.stop.set()
            elif action == "abort-and-close":
                self.stop.set()
            else:
                raise ValueError("control_rejected")

    def page(self) -> bytes:
        def button(action: str, label: str) -> str:
            return (
                '<form method="post" action="/__k03__/control"><button name="action" value="'
                + html.escape(action)
                + '">'
                + html.escape(label)
                + "</button></form>"
            )

        f = self.fixture
        links = [
            ("Main version", f"/businesses/{f.business}/versions"),
            ("Foreign version", f"/businesses/{f.other_business}/versions"),
            ("Lost-response version", f"/businesses/{f.lost_business}/versions"),
            ("Business roles", "/security/business-roles"),
        ]
        text = (
            '<!doctype html><meta charset="utf-8"><title>K03 owned CUA controller</title>'
            "<h1>K03 owned fixture</h1><p>Synthetic identity only; "
            "real owned API, PG, worker and Flowable.</p>"
        )
        text += (
            "<pre>"
            + html.escape(
                json.dumps(
                    {
                        "ids": {k: v for k, v in f.public().items() if k != "owner"},
                        "armed": sorted(self.armed),
                        "fault_counts": self.fault_counts,
                        "observed": sorted(self.observed),
                        "requests": len(self.calls),
                    },
                    indent=2,
                )
            )
            + "</pre>"
        )
        text += "".join(
            '<p><a target="_blank" href="' + path + '">' + label + "</a></p>"
            for label, path in links
        )
        text += "".join(button(fault, "Arm once: " + fault) for fault in FAULTS)
        text += button(
            "next-refresh-reader",
            "Switch next actual renewal to reader (within 30 seconds)",
        )
        text += "<h2>Record only after observing the named browser assertion</h2>"
        text += "".join(
            button("observed:" + check, "Observed: " + check) for check in CHECKS
        )
        text += button(
            "verify-and-close", "Verify real saved facts and close owned fixture"
        )
        text += button("abort-and-close", "Abort and close owned fixture")
        return text.encode()


def handler_for(state: BrowserState, assets: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def setup(self) -> None:
            super().setup()
            self.connection.settimeout(20)

        def log_message(self, *_: Any) -> None:
            pass  # Never log auth URLs, headers, bodies or synthetic tokens.

        def send_value(
            self,
            status: int,
            body: bytes,
            content_type: str = "application/json",
            location: str | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            if location is not None:
                self.send_header("Location", location)
            self.end_headers()
            self.wfile.write(body)

        def dispatch(self) -> None:
            parsed = urlsplit(self.path)
            if (
                self.headers.get("Host") != urlsplit(state.origin).netloc
                or parsed.scheme
                or parsed.netloc
                or parsed.fragment
                or not self.path.startswith("/")
                or self.headers.get("Origin", state.origin) != state.origin
            ):
                self.send_value(403, b'{"error":"origin_rejected"}')
                return
            if self.command != "GET" and self.headers.get("Origin") != state.origin:
                self.send_value(403, b'{"error":"origin_required"}')
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 <= length <= 262144 or self.headers.get("Transfer-Encoding"):
                    raise ValueError("body_limit")
                body = self.rfile.read(length).decode("utf-8") if length else ""
                path = parsed.path
                if path == "/__k03__/" and self.command == "GET":
                    self.send_value(200, state.page(), "text/html; charset=utf-8")
                elif path == "/__k03__/control" and self.command == "POST":
                    state.control(parse_qs(body, keep_blank_values=True))
                    self.send_value(303, b"", location="/__k03__/")
                elif (
                    path == "/oidc/protocol/openid-connect/auth"
                    and self.command == "GET"
                ):
                    with state.lock:
                        target = state.identity.authorize(
                            parse_qs(parsed.query, keep_blank_values=True)
                        )
                    self.send_value(302, b"", location=target)
                elif (
                    path == "/oidc/protocol/openid-connect/token"
                    and self.command == "POST"
                ):
                    with state.lock:
                        token = state.identity.token(
                            parse_qs(body, keep_blank_values=True)
                        )
                    self.send_value(200, json.dumps(token).encode())
                elif path.startswith("/api/v1/"):
                    with state.lock:
                        actor = state.identity.actor(
                            self.headers.get("Authorization", "")
                        )
                    status, value, lost = state.forward(
                        self.command,
                        self.path[4:],
                        json.loads(body) if body else None,
                        actor,
                    )
                    if lost:
                        self.close_connection = True
                        self.connection.shutdown(socket.SHUT_RDWR)
                        self.connection.close()
                    else:
                        self.send_value(status, json.dumps(value).encode())
                elif self.command == "GET" and not path.startswith(
                    ("/api/", "/oidc/", "/__k03__")
                ):
                    asset_target = (assets / path.lstrip("/")).resolve()
                    if not asset_target.is_relative_to(assets.resolve()):
                        raise ValueError("asset_path_rejected")
                    if not asset_target.is_file():
                        asset_target = assets / "index.html"
                    self.send_value(
                        200,
                        asset_target.read_bytes(),
                        mimetypes.guess_type(asset_target.name)[0]
                        or "application/octet-stream",
                    )
                else:
                    self.send_value(404, b'{"error":"not_found"}')
            except PermissionError:
                self.send_value(401, b'{"error":"unauthorized"}')
            except (ValueError, AssertionError, KeyError, TypeError):
                self.send_value(409, b'{"error":"owned_fixture_check_failed"}')
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

        do_GET = dispatch
        do_POST = dispatch
        do_PUT = dispatch
        do_DELETE = dispatch

    return Handler


def request_stop(state: BrowserState | None) -> None:
    if state is None:
        raise KeyboardInterrupt("owned_fixture_stop_before_ready")
    state.stop.set()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-owned", action="store_true")
    parser.add_argument("--evidence-dir", type=Path, required=True)
    args = parser.parse_args()
    if not args.start_owned:
        parser.error("explicit --start-owned required; no resources created")
    output = args.evidence_dir
    if not output.is_absolute() or ".." in output.parts or output.exists():
        raise ValueError("fresh_absolute_evidence_directory_required")
    environment = closed_environment()
    output.mkdir(mode=0o700)
    inputs = source_inputs()
    write_new(output / "source-before.json", inputs)
    try:
        capacity = capacity_observation()
    except (ValueError, TypeError, KeyError):
        write_new(
            output / "capacity-before-create.json",
            {
                "fits": False,
                "status": "INVALID_OBSERVATION",
                "resources_created": 0,
            },
        )
        raise
    write_new(output / "capacity-before-create.json", capacity)
    if not capacity["fits"]:
        raise RuntimeError("capacity_headroom_insufficient_no_create")
    # Delayed import keeps the pure unit module independent of runtime/test fixtures.
    from tools.business_policy_owned_workflow import _localhost_endpoint
    from tools.local_acceptance.k03_ui import owned_k03

    properties: dict[str, Any] = {}
    state: BrowserState | None = None
    assets = output / "web"
    built_assets: dict[str, str] | None = None
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: request_stop(state))
    try:
        with ExitStack() as stack:
            fixture = stack.enter_context(
                owned_k03(
                    properties, pg_limits=PG_LIMITS, workflow_limits=WORKFLOW_LIMITS
                )
            )
            # Reserve the exact host port before building; no race/retry to a different origin.
            server = ThreadingHTTPServer(("localhost", 0), BaseHTTPRequestHandler)
            stack.callback(server.server_close)
            origin = _localhost_endpoint(server.server_port)
            state = BrowserState(fixture, origin, output)
            built = subprocess.run(
                [
                    "node",
                    str(ROOT / "tools/frontend-k03-cua-build.mjs"),
                    origin,
                    str(assets),
                ],
                cwd=ROOT,
                env=environment,
                capture_output=True,
                timeout=120,
                check=False,
            )
            if built.returncode:
                server.server_close()
                raise RuntimeError("owned_web_build_failed")
            built_assets = web_asset_inputs(assets)
            write_new(output / "web-assets-before.json", built_assets)
            server.RequestHandlerClass = handler_for(state, assets)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            write_new(
                output / "ready.json",
                {
                    "origin": origin,
                    "control": origin + "/__k03__/",
                    "state": "READY",
                    "source": "owned_k03",
                },
            )
            print(
                json.dumps({"control": origin + "/__k03__/", "state": "READY"}),
                flush=True,
            )
            try:
                state.stop.wait(2400)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=10)
                assert not thread.is_alive()
                properties["browser_fixture_outcome"] = state.outcome
                properties["browser_host_stopped"] = True
    finally:
        # Original owned_k03 verifies exact API/worker shutdown and Docker before/after identity.
        current_inputs = source_inputs()
        write_new(output / "source-after.json", current_inputs)
        properties["source_inputs_unchanged"] = inputs == current_inputs
        properties["web_assets_unchanged"] = False
        if built_assets is not None:
            try:
                current_assets = web_asset_inputs(assets)
                write_new(output / "web-assets-after.json", current_assets)
                properties["web_assets_unchanged"] = built_assets == current_assets
            except (ValueError, TypeError, KeyError, OSError):
                properties["web_build_verification_failed"] = True
        write_new(output / "owned-outcome.json", properties)
        if inputs != current_inputs:
            raise RuntimeError("owned_source_changed_during_run")
        if built_assets is not None and not properties["web_assets_unchanged"]:
            raise RuntimeError("owned_web_build_changed_during_run")
    if state is None or state.outcome != "VERIFIED":
        raise RuntimeError("owned_cua_acceptance_incomplete")


if __name__ == "__main__":
    main()
