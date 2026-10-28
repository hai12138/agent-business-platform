"""Real pinned Gateway and product CLI; only the authenticated Platform callback is synthetic.

These tests do not claim real business effects, providers or Platform database integration.
The retained original Flowable test uses the same real Gateway fixtures and owned engine/PG.
"""

import json
import os
import signal
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead, RemoteDisconnected
from urllib.error import URLError
from uuid import uuid4

import pytest
from platform_gateway_owned_fixtures import GatewayFactory
from platform_gateway_owned_fixtures import gateway_factory as gateway_factory
from platform_gateway_owned_fixtures import pinned_gateway as pinned_gateway
from platform_gateway_test_callback import CONTRACT, encoded, events, execution, health, post

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(os.environ.get("T22_OWNED_INTEGRATION") != "1",
                       reason="T22 owned real Gateway integration opt-in required"),
]


def test_product_cli_replays_completed_query_and_action_after_restart(
    gateway_factory: GatewayFactory,
) -> None:
    factory = gateway_factory
    first = factory.start()
    originals = [execution("query"), execution("action")]
    receipts: list[bytes] = []
    for value in originals:
        status, payload = post(first.endpoint, encoded(value))
        assert status == 200
        stream = events(payload)
        assert [item["event"] for item in stream] == ["accepted", "running", "completed"]
        assert all(item["execution_id"] == value["execution_id"] for item in stream)
        assert all(item["trace_id"] == value["context"]["trace_id"] for item in stream)
        final = stream[-1]["result"]
        assert final["status"] == "success" and final["outcome_unknown"] is False
        assert final["data"]["invocation_ref"] == value["input"]["invocation_ref"]
        assert final["data"]["result"]["kind"] == value["mode"]
        if value["mode"] == "action":
            assert final["data"]["result"]["state"] == "pending"
        receipts.append(payload)
    assert factory.callback.count() == 2
    first.stop()
    restarted = factory.start()
    for value, receipt in zip(originals, receipts, strict=True):
        status, payload = post(restarted.endpoint, encoded(value))
        assert status == 200 and payload == receipt  # Exact persisted SSE, not recomputed results.
        changed = {**value, "input": {"invocation_ref": str(uuid4())}}
        status, payload = post(restarted.endpoint, changed)
        assert status == 409
        assert json.loads(payload) == {"contract": CONTRACT, "error": "execution_conflict"}
    duplicate = {**originals[1], "execution_id": str(uuid4())}
    status, payload = post(restarted.endpoint, duplicate)
    assert status == 409
    assert json.loads(payload) == {"contract": CONTRACT, "error": "idempotency_conflict"}
    assert factory.callback.count() == 2
    restarted.stop()


def test_product_cli_recovers_a_real_interrupted_action_without_forwarding_again(
    gateway_factory: GatewayFactory,
) -> None:
    factory, value = gateway_factory, execution("action")
    factory.callback.block(value)
    first = factory.start()
    with ThreadPoolExecutor(max_workers=1) as requests:
        pending = requests.submit(post, first.endpoint, encoded(value))
        assert factory.callback.arrived.wait(5), "real DSH worker did not forward the Action"
        assert factory.callback.count() == 1
        status, payload = post(first.endpoint, encoded(value))
        assert status == 409
        assert json.loads(payload) == {"contract": CONTRACT, "error": "execution_running"}
        first.interrupt_node()  # The fixed artifact created this admitted journal; no seed file.
        factory.callback.release.set()
        try:
            pending.result(timeout=5)
        except (IncompleteRead, RemoteDisconnected, URLError, ConnectionError):
            pass  # The interrupted SSE may terminate with a partial stream or connection error.
    restarted = factory.start()
    status, payload = post(restarted.endpoint, encoded(value))
    assert status == 200
    stream = events(payload)
    final = stream[-1]["result"]
    assert final["status"] == "unknown"
    assert final["error"] == {"code": "interrupted_execution", "retryable": False}
    assert final["outcome_unknown"] is True and final["data"] is None
    assert all(item["execution_id"] == value["execution_id"] for item in stream)
    assert factory.callback.count() == 1
    duplicate = {**value, "execution_id": str(uuid4())}
    status, error = post(restarted.endpoint, duplicate)
    assert status == 409
    assert json.loads(error) == {"contract": CONTRACT, "error": "idempotency_conflict"}
    restarted.stop()
    again = factory.start()
    assert post(again.endpoint, encoded(value)) == (200, payload)
    assert factory.callback.count() == 1
    again.stop()


@pytest.mark.parametrize("termination", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "sigint"])
def test_product_cli_signal_stops_real_gateway_and_releases_single_instance_state(
    gateway_factory: GatewayFactory, termination: int,
) -> None:
    factory = gateway_factory
    first = factory.start()
    factory.reject_concurrent()
    assert health(first.endpoint)["active_executions"] == 0
    first.stop(termination)  # Asserts wrapper exit, Node disappearance and closed listening port.
    assert factory.callback.count() == 0
    restarted = factory.start()
    value = execution()
    status, payload = post(restarted.endpoint, value)
    assert status == 200 and events(payload)[-1]["result"]["status"] == "success"
    assert factory.callback.count() == 1
    restarted.stop(termination)
