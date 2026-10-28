"""Health CLI observes real product processes, owned PG, and isolated public Flowable."""

import json
import os
import time
from typing import Any
from uuid import uuid4

import pytest
from platform_gateway_owned_fixtures import pinned_gateway as pinned_gateway
from platform_health_owned_fixtures import HealthStack, wait_for
from platform_health_owned_fixtures import health_flowable as health_flowable
from platform_health_owned_fixtures import health_stack as health_stack
from tools.business_policy_owned_workflow import OwnedWorkflow

from agent_platform_api.platform_health import WORKER_HEARTBEAT_MAX_AGE_SECONDS

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("T24_OWNED_INTEGRATION") != "1",
                       reason="T24 owned real process integration opt-in required"),
]


def assert_ready(stack: HealthStack, *, gateway_enabled: bool = True) -> None:
    code, lines = stack.health(gateway_enabled=gateway_enabled)
    assert code == 0 and lines["ready"] == "yes" and lines["api"] == "up"
    assert lines["worker"].startswith("up last_success_at=")
    if gateway_enabled:
        assert lines["gateway"] == "up"
    else:
        assert "gateway" not in lines


def assert_down(stack: HealthStack, component: str) -> None:
    code, lines = stack.health()
    assert code == 1 and lines["ready"] == "no"
    assert lines[component].split()[0] == "down"
    for name in {"api", "worker", "gateway"} - {component}:
        assert lines[name].split()[0] == "up"


def flowable_before(stack: HealthStack, flowable: OwnedWorkflow) -> tuple[Any, str]:
    stack.pg.verify()
    flowable.verify()
    assert stack.pg.container_id != flowable.database.container_id
    assert stack.pg.volume != flowable.database.volume and stack.pg.port != flowable.database.port
    engine = flowable.adapter()
    before = engine.health(str(uuid4()))
    assert before.error is None and before.engine_version
    return engine, before.engine_version


def flowable_after(
    flowable: OwnedWorkflow, engine: Any, version: str, request: pytest.FixtureRequest,
) -> None:
    after = engine.health(str(uuid4()))
    assert after.error is None and after.engine_version == version
    flowable.verify()
    request.node.user_properties.append(("t24_flowable_public_observation", json.dumps({
        "version_before": version, "version_after": after.engine_version,
        "public_health_before_after": True, "workflow_writes": 0,
    })))


def test_real_health_entry_tracks_each_required_process_without_relaxing_authorization(
    health_stack: HealthStack, health_flowable: OwnedWorkflow, request: pytest.FixtureRequest,
) -> None:
    stack = health_stack
    engine, version = flowable_before(stack, health_flowable)
    facts = stack.facts()
    assert any(count for count, _ in facts.values())
    stack.assert_authorization()
    assert_ready(stack)

    stack.api.close()
    assert_down(stack, "api")
    stack.start_api()
    assert_ready(stack)
    stack.assert_authorization()

    stack.worker.close()
    assert_down(stack, "worker")
    stack.assert_authorization()
    stack.start_worker()
    assert_ready(stack)

    stack.gateway.stop()
    assert_down(stack, "gateway")
    assert_ready(stack, gateway_enabled=False)
    stack.assert_authorization()
    stack.start_gateway()
    assert_ready(stack)

    assert stack.facts() == facts
    request.node.user_properties.append(("t24_retained_platform_facts", json.dumps(facts)))
    flowable_after(health_flowable, engine, version, request)


def test_real_worker_stall_expires_heartbeat_and_recovers_only_after_another_loop(
    health_stack: HealthStack, health_flowable: OwnedWorkflow, request: pytest.FixtureRequest,
) -> None:
    stack = health_stack
    engine, version = flowable_before(stack, health_flowable)
    facts = stack.facts()
    first = stack.worker_body()["last_success_at"]
    wait_for(lambda: stack.worker_body().get("last_success_at", 0) > first)
    assert_ready(stack)
    stack.worker.pause()
    try:
        # SIGSTOP really suspends the product process; no status file or clock is faked.
        paused = stack.worker_body()["last_success_at"]
        wait_for(lambda: time.time() - paused > WORKER_HEARTBEAT_MAX_AGE_SECONDS + 1,
                 timeout=WORKER_HEARTBEAT_MAX_AGE_SECONDS + 5)
        assert stack.worker.process.poll() is None
        assert stack.worker_body()["last_success_at"] == paused
        assert_down(stack, "worker")
        stack.assert_authorization()
    finally:
        stack.worker.resume()
    wait_for(lambda: stack.worker_body().get("last_success_at", 0) > paused)
    assert_ready(stack)
    assert stack.facts() == facts
    request.node.user_properties.append(("t24_real_worker_heartbeat", json.dumps({
        "first": first, "paused": paused,
        "recovered": stack.worker_body()["last_success_at"],
        "expiry_seconds": WORKER_HEARTBEAT_MAX_AGE_SECONDS,
        "real_sigstop_sigcont": True,
    })))
    flowable_after(health_flowable, engine, version, request)
