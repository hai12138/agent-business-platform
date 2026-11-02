"""Pure tests: no browser, socket, subprocess, Docker, database or supplier is started."""

from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
import sys
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest

from tools import analyst_owned_postgres as pg
from tools import k03_cua_fixture as cua


@pytest.mark.parametrize(
    "memory,cpus", [(True, 1), (255, 1), (2049, 1), (512, 0), (512, True), (512, 5)]
)
def test_invalid_resource_caps_reject_without_io(memory: Any, cpus: Any) -> None:
    with pytest.raises(ValueError, match="resource_limits_invalid"):
        pg.OwnedResourceLimits(memory, cpus)


def test_resource_caps_no_swap_growth_and_exact_readback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    limits = pg.OwnedResourceLimits(512, 1)
    assert limits.arguments() == (
        "--memory",
        "512m",
        "--memory-swap",
        "512m",
        "--cpus",
        "1",
    )
    docker = Mock(
        return_value=json.dumps([512 * cua.MIB, 512 * cua.MIB, 1_000_000_000])
    )
    monkeypatch.setattr(pg, "_docker", docker)
    limits.verify("unix:///synthetic", "a" * 64)
    assert docker.call_args.args[-1] == "a" * 64
    docker.return_value = json.dumps([512 * cua.MIB, 1024 * cua.MIB, 1_000_000_000])
    with pytest.raises(ValueError, match="resource_limits_changed"):
        limits.verify("unix:///synthetic", "a" * 64)
    assert all(call.args[1] == "inspect" for call in docker.call_args_list)


@pytest.mark.parametrize(
    "value", ["1MB", "NaN MiB", "-1 MiB", "1e5 MiB", "1 GiB extra"]
)
def test_capacity_units_fail_closed(value: str) -> None:
    with pytest.raises(ValueError):
        cua.memory_bytes(value)


@pytest.mark.parametrize("used,expected", [(4000, True), (6000, False)])
def test_capacity_checks_full_caps_and_reserve_before_create(
    monkeypatch: pytest.MonkeyPatch,
    used: int,
    expected: bool,
) -> None:
    responses = iter(
        [
            json.dumps("unix:///synthetic.sock"),
            json.dumps([8192 * cua.MIB, 10]),
            "a" * 64,
            json.dumps({"id": "a" * 64, "memory": f"{used}MiB / 8GiB"}),
        ]
    )
    calls = []

    def docker(*args: str) -> str:
        calls.append(args)
        return next(responses)

    monkeypatch.setattr(cua, "_docker", docker)
    result = cua.capacity_observation()
    assert result["fits"] is expected
    assert result["planned_peak_bytes"] == 2048 * cua.MIB
    assert result["required_reserve_bytes"] == 1024 * cua.MIB
    assert not any("run" in call or "stop" in call for call in calls)


def authorize(identity: cua.SyntheticIdentity) -> tuple[str, str]:
    verifier = "a" * 43
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    target = identity.authorize(
        {
            "client_id": [cua.CLIENT],
            "redirect_uri": [identity.origin + "/login"],
            "response_type": ["code"],
            "scope": ["openid"],
            "response_mode": ["query"],
            "state": ["safe-state-123"],
            "code_challenge": [challenge],
            "code_challenge_method": ["S256"],
        }
    )
    return parse_qs(urlsplit(target).query)["code"][0], verifier


def exchange(
    identity: cua.SyntheticIdentity, code: str, verifier: str
) -> dict[str, Any]:
    return identity.token(
        {
            "grant_type": ["authorization_code"],
            "client_id": [cua.CLIENT],
            "redirect_uri": [identity.origin + "/login"],
            "code": [code],
            "code_verifier": [verifier],
        }
    )


def test_pkce_code_single_use_and_normal_refresh_actor_change() -> None:
    identity = cua.SyntheticIdentity("http://localhost:15000")
    code, verifier = authorize(identity)
    token = exchange(identity, code, verifier)
    assert identity.actor("Bearer " + token["access_token"]) == "writer"
    with pytest.raises(ValueError):
        exchange(identity, code, verifier)
    identity.next_refresh_actor = "reader"
    new = identity.token(
        {
            "grant_type": ["refresh_token"],
            "client_id": [cua.CLIENT],
            "refresh_token": [token["refresh_token"]],
        }
    )
    assert identity.actor("Bearer " + new["access_token"]) == "reader"
    assert identity.next_refresh_actor is None
    with pytest.raises(ValueError):
        identity.token(
            {
                "grant_type": ["refresh_token"],
                "client_id": [cua.CLIENT],
                "refresh_token": [token["refresh_token"]],
            }
        )


def test_pkce_wrong_verifier_cannot_borrow_writer_session() -> None:
    identity = cua.SyntheticIdentity("http://localhost:15000")
    code, _ = authorize(identity)
    with pytest.raises(ValueError):
        exchange(identity, code, "b" * 43)
    assert not identity.access
    with pytest.raises(PermissionError):
        identity.actor("Bearer writer")


def fixture() -> SimpleNamespace:
    value = SimpleNamespace(
        **{
            name: uuid4()
            for name in (
                "role",
                "writer",
                "business",
                "version",
                "capability",
                "action_capability",
                "rival_capability",
                "other_business",
                "other_version",
                "lost_business",
                "lost_version",
            )
        }
    )
    value.request = Mock(return_value=(200, {}))
    value.public = lambda: {
        "owner": "private-run-proof",
        "business": str(value.business),
    }
    return value


def test_response_loss_occurs_after_one_real_forward_without_replay(
    tmp_path: Path,
) -> None:
    f = fixture()
    state = cua.BrowserState(f, "http://localhost:15000", tmp_path)
    state.control({"action": ["lose-deploy"]})
    f.request.return_value = (202, {"id": "actual-command"})
    assert state.forward(
        "POST", "/v1/workflow-deployments", {"business_id": str(f.business)}, "writer"
    ) == (202, {"id": "actual-command"}, True)
    assert f.request.call_count == 1 and state.fault_counts["lose-deploy"] == 1
    assert state.deployments == [{"id": "actual-command"}]
    with pytest.raises(ValueError):
        state.control({"action": ["lose-deploy"]})
    assert f.request.call_count == 1


def test_fault_does_not_turn_denied_write_into_unknown(tmp_path: Path) -> None:
    f = fixture()
    state = cua.BrowserState(f, "http://localhost:15000", tmp_path)
    state.control({"action": ["lose-policy"]})
    f.request.return_value = (403, {"error": "denied"})
    assert state.forward("PUT", state.policy_path, {}, "reader")[2] is False
    assert state.fault_counts["lose-policy"] == 0


def test_race_uses_second_real_put_and_preserves_original_body(tmp_path: Path) -> None:
    f = fixture()
    state = cua.BrowserState(f, "http://localhost:15000", tmp_path)
    state.control({"action": ["race-policy"]})
    f.request.side_effect = [
        (200, {"policy_version": 7, "policies": []}),
        (200, {}),
        (409, {"error": "conflict"}),
    ]
    original = {"expected_version": 7, "policies": [state.rule("query", f.capability)]}
    assert state.forward("PUT", state.policy_path, original, "writer")[0] == 409
    calls = f.request.call_args_list
    assert len(calls) == 3
    assert calls[1].kwargs["body"]["policies"] == [
        state.rule("query", f.rival_capability)
    ]
    assert calls[2].kwargs["body"] is original
    assert state.fault_counts["race-policy"] == 1


def test_finalizer_cannot_claim_pass_without_browser_observations(
    tmp_path: Path,
) -> None:
    f = fixture()
    state = cua.BrowserState(f, "http://localhost:15000", tmp_path)
    with pytest.raises(AssertionError, match="browser_observations_incomplete"):
        state.control({"action": ["verify-and-close"]})
    assert state.outcome == "ABORTED" and not state.stop.is_set()
    f.request.assert_not_called()
    assert not (tmp_path / "browser-result.json").exists()


@pytest.mark.parametrize(
    "action", ["observed:invented", "grant-admin", "start-engine", "retry-write"]
)
def test_control_catalog_cannot_expand_execution(tmp_path: Path, action: str) -> None:
    f = fixture()
    state = cua.BrowserState(f, "http://localhost:15000", tmp_path)
    with pytest.raises(ValueError):
        state.control({"action": [action]})
    f.request.assert_not_called()


def test_control_page_does_not_expose_owner_proof_or_token(tmp_path: Path) -> None:
    state = cua.BrowserState(fixture(), "http://localhost:15000", tmp_path)
    code, verifier = authorize(state.identity)
    token = exchange(state.identity, code, verifier)
    page = state.page()
    assert b"private-run-proof" not in page
    assert all(
        value.encode() not in page
        for key, value in token.items()
        if key.endswith("token")
    )
    assert b"Arm once: lose-deploy" in page


@pytest.mark.parametrize(
    "host,origin",
    [
        ("127.0.0.1:15000", "http://localhost:15000"),
        ("localhost:15000", "http://foreign.example"),
        ("localhost:15000", None),
    ],
)
def test_control_rejects_foreign_host_origin_and_missing_post_origin(
    tmp_path: Path,
    host: str,
    origin: str | None,
) -> None:
    state = cua.BrowserState(fixture(), "http://localhost:15000", tmp_path)
    handler: Any = object.__new__(cua.handler_for(state, tmp_path))
    handler.headers = Message()
    handler.headers["Host"] = host
    if origin is not None:
        handler.headers["Origin"] = origin
    handler.command = "POST"
    handler.path = "/__k03__/control"
    handler.rfile = io.BytesIO(b"action=abort-and-close")
    handler.send_value = Mock()
    handler.dispatch()
    assert handler.send_value.call_args.args[0] == 403
    assert not state.stop.is_set()


def test_exclusive_evidence_write_preserves_old_result(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    cua.write_new(path, {"original": True})
    with pytest.raises(FileExistsError):
        cua.write_new(path, {"replacement": True})
    assert json.loads(path.read_text()) == {"original": True}


@pytest.mark.parametrize(
    "tamper",
    [
        None,
        "duplicate_deploy",
        "missing_policy",
        "wrong_version",
        "engine",
        "foreign",
        "main_twice",
        "reader",
        "kind",
        "key",
        "saved_target",
        "deployment_business",
        "deployment_id",
        "deployment_environment",
    ],
)
def test_finalizer_requires_exact_saved_real_facts_and_no_replay(
    tmp_path: Path, tamper: str | None
) -> None:
    f = fixture()
    state = cua.BrowserState(f, "http://localhost:15000", tmp_path)
    state.observed = set(cua.CHECKS)
    state.fault_counts = dict.fromkeys(cua.FAULTS, 1)
    rules = [
        state.rule("query", f.capability),
        state.rule("query", f.rival_capability),
        state.rule("action", f.action_capability),
    ]
    current = {"policy_version": 6, "policies": rules}
    state.policy_writes = [
        {
            "actor": "writer",
            "status": status,
            "request": {"expected_version": 5, "policies": rules},
        }
        for status in (200, 409, 200)
    ]
    state.deployments = [
        {
            "id": name,
            "target_id": name + "-target",
            "business_id": str(business),
            "version_id": str(version),
            "actor_id": str(f.writer),
            "kind": "deploy",
            "key": name + "-key",
            "request_hash": name + "-hash",
            "trace_id": name + "-trace",
        }
        for name, business, version in (
            ("first", f.business, f.version),
            ("lost", f.lost_business, f.lost_version),
        )
    ]
    state.deployment_requests = [
        {
            "actor": "writer",
            "request": {
                "business_id": command["business_id"],
                "version_id": command["version_id"],
                "environment": "TEST",
                "idempotency_key": command["key"],
            },
        }
        for command in state.deployments
    ]
    persisted_commands = copy.deepcopy(state.deployments)
    state.calls = [{"method": "POST", "path": "/v1/workflow-deployments"}] * 2
    stored = [
        SimpleNamespace(
            role_id=f.role,
            action=rule["action"],
            resource_ids=rule["resource_ids"],
            environment="TEST",
            business_id=f.business,
            business_version_id=f.version,
            resource_type="business_capability",
            effect=SimpleNamespace(value="allow"),
            scope=SimpleNamespace(value="explicit_resources"),
        )
        for rule in rules
    ]
    snapshot = SimpleNamespace(policies=stored)
    f.store = SimpleNamespace(policy_snapshot=Mock(return_value=snapshot))

    def request(path: str, **kwargs: Any) -> tuple[int, Any]:
        if path == state.policy_path:
            return (403, {}) if kwargs.get("method") == "PUT" else (200, current)
        if path.startswith("/v1/runtime-commands/"):
            command = next(
                row for row in persisted_commands if row["id"] == path.rsplit("/", 1)[1]
            )
            return 200, command | {
                "state": "succeeded",
                "target_id": (
                    "wrong-target" if tamper == "saved_target" else command["target_id"]
                ),
            }
        if path.startswith("/v1/workflow-deployments/"):
            target = path.rsplit("/", 1)[1]
            command = next(
                row for row in persisted_commands if row["target_id"] == target
            )
            return 200, {
                "id": "wrong-id" if tamper == "deployment_id" else target,
                "business_id": str(f.other_business)
                if tamper == "deployment_business"
                else command["business_id"],
                "version_id": command["version_id"],
                "environment": "PROD" if tamper == "deployment_environment" else "TEST",
                "definition_id": target + "-definition",
                "engine_deployment_id": target,
            }
        raise AssertionError("unexpected request")

    f.request = Mock(side_effect=request)

    def definitions(identifier: str, trace: str) -> Any:
        return SimpleNamespace(
            error=None,
            total=1,
            records=[
                SimpleNamespace(
                    id=identifier + ("-wrong" if tamper == "engine" else "-definition"),
                    deployment_id=identifier,
                )
            ],
        )

    f.flowable = SimpleNamespace(
        adapter=lambda: SimpleNamespace(definitions=definitions)
    )
    if tamper == "duplicate_deploy":
        state.calls.append(state.calls[0])
    elif tamper == "missing_policy":
        snapshot.policies = stored[:2]
    elif tamper == "wrong_version":
        stored[0].business_version_id = uuid4()
    elif tamper in {"foreign", "main_twice"}:
        business, version = (
            (f.other_business, f.other_version)
            if tamper == "foreign"
            else (f.business, f.version)
        )
        for row in (state.deployments[1], state.deployment_requests[1]["request"]):
            row.update(business_id=str(business), version_id=str(version))
    elif tamper == "reader":
        state.deployment_requests[0]["actor"] = "reader"
    elif tamper == "kind":
        state.deployments[0]["kind"] = "start"
    elif tamper == "key":
        state.deployment_requests[0]["request"]["idempotency_key"] = "changed-key"
    if tamper is not None:
        with pytest.raises(AssertionError):
            state.verify()
        assert not state.stop.is_set()
    else:
        result = state.verify()
        assert result["original_pytest_browser_node_executed"] is False
        assert result["human_visual_approval"] is False
        assert len(result["flowable_associations"]) == 2
        assert (
            f.request.call_args_list[-1].args[0]
            == "/v1/workflow-deployments/lost-target"
        )


@pytest.mark.parametrize(
    "info",
    [
        [],
        [True, 4],
        [8192 * cua.MIB, True],
        [8192 * cua.MIB, 0],
        [0, 4],
        {"memory": 8192},
        [8192 * cua.MIB, 4, 1],
    ],
)
def test_capacity_invalid_info_never_reaches_create(
    monkeypatch: pytest.MonkeyPatch, info: Any
) -> None:
    docker = Mock(side_effect=[json.dumps("unix:///synthetic.sock"), json.dumps(info)])
    monkeypatch.setattr(cua, "_docker", docker)
    with pytest.raises(ValueError, match="capacity_info_invalid_no_create"):
        cua.capacity_observation()
    assert [call.args[1] for call in docker.call_args_list] == ["context", "info"]


@pytest.mark.parametrize(
    "stats",
    [
        "",
        "\n",
        "null",
        "[]",
        '{"id":"bad","memory":"1MiB / 8GiB"}',
        json.dumps({"id": "a" * 64, "memory": "9000MiB / 8GiB"}),
        json.dumps({"id": "a" * 64, "memory": "1MiB / 8GiB"})
        + "\n"
        + json.dumps({"id": "a" * 64, "memory": "1MiB / 8GiB"}),
    ],
)
def test_capacity_missing_or_invalid_stats_zero_create(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stats: str
) -> None:
    output = tmp_path / "new-evidence"
    docker = Mock(
        side_effect=[
            json.dumps("unix:///synthetic.sock"),
            json.dumps([8192 * cua.MIB, 10]),
            "a" * 64,
            stats,
        ]
    )
    monkeypatch.setattr(cua, "_docker", docker)
    monkeypatch.setattr(cua, "closed_environment", lambda: {})
    monkeypatch.setattr(cua, "source_inputs", lambda: {})
    monkeypatch.setattr(
        sys, "argv", ["k03_cua_fixture", "--start-owned", "--evidence-dir", str(output)]
    )
    with pytest.raises(ValueError):
        cua.main()
    assert [call.args[1] for call in docker.call_args_list] == [
        "context",
        "info",
        "ps",
        "stats",
    ]
    receipt = json.loads((output / "capacity-before-create.json").read_text())
    assert receipt["fits"] is False and receipt["resources_created"] == 0
    assert not (output / "ready.json").exists()


@pytest.mark.parametrize(
    "tamper",
    [None, "source", "added_source", "asset", "added_asset", "manifest", "symlink"],
)
def test_build_manifest_and_final_assets_lock_source_and_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tamper: str | None
) -> None:
    root, assets = tmp_path / "source", tmp_path / "built"
    for name in (
        "apps/web/src/App.tsx",
        "apps/web/public/assets/logo.svg",
        "apps/web/index.html",
        "apps/web/package.json",
        "pnpm-lock.yaml",
        "tools/frontend-k03-cua-build.mjs",
    ):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    monkeypatch.setattr(cua, "ROOT", root)
    assets.mkdir()
    (assets / "index.html").write_text("actual build")
    manifest = {
        "sources": cua.web_source_inputs(),
        "assets": {"index.html": hashlib.sha256(b"actual build").hexdigest()},
    }
    (assets / "build-manifest.json").write_text(json.dumps(manifest))
    before = cua.web_asset_inputs(assets)
    if tamper == "source":
        (root / "apps/web/src/App.tsx").write_text("changed")
    elif tamper == "added_source":
        (root / "apps/web/src/Added.tsx").write_text("added")
    elif tamper == "asset":
        (assets / "index.html").write_text("changed")
    elif tamper == "added_asset":
        (assets / "unexpected.js").write_text("added")
    elif tamper == "manifest":
        manifest["assets"] = {}
        (assets / "build-manifest.json").write_text(json.dumps(manifest))
    elif tamper == "symlink":
        (assets / "linked.js").symlink_to(root / "apps/web/src/App.tsx")
    if tamper:
        with pytest.raises(ValueError):
            cua.web_asset_inputs(assets)
    else:
        assert cua.web_asset_inputs(assets) == before


def test_stop_before_ready_unwinds_context_and_ready_stop_sets_event(
    tmp_path: Path,
) -> None:
    with pytest.raises(KeyboardInterrupt, match="owned_fixture_stop_before_ready"):
        cua.request_stop(None)
    state = cua.BrowserState(fixture(), "http://localhost:15000", tmp_path)
    cua.request_stop(state)
    assert state.stop.is_set() and state.outcome == "ABORTED"
