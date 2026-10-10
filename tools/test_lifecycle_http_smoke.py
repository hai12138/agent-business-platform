"""Real HTTP smoke for a fresh test_lifecycle_fixture, never a deployment acceptance claim."""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4


def run(origin: str) -> dict:
    target = urlsplit(origin)
    if (
        target.scheme != "http"
        or target.hostname != "127.0.0.1"
        or not target.port
        or target.path
        or target.query
        or target.fragment
        or target.username is not None
    ):
        raise ValueError("isolated_loopback_fixture_required")

    def request(
        method: str,
        path: str,
        payload=None,
        *,
        status=200,
        token="synthetic-reader-token",
    ):
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        body = None if payload is None else json.dumps(payload).encode()
        try:
            with build_opener(ProxyHandler({})).open(
                Request(origin + path, body, headers, method=method), timeout=15
            ) as response:
                actual, value = response.status, json.load(response)
        except HTTPError as error:
            actual, value = error.code, json.load(error)
        assert actual in (status if isinstance(status, tuple) else (status,)), (
            method,
            path,
            actual,
            value,
        )
        return value

    def discard_response_body(method: str, path: str, payload, expected_status: int):
        # The committed HTTP response body is deliberately never consumed. Recovery
        # must use the exact original semantic key or revision via public contracts.
        connection = HTTPConnection("127.0.0.1", target.port, timeout=15)
        try:
            connection.request(
                method,
                path,
                json.dumps(payload),
                {
                    "Authorization": "Bearer synthetic-reader-token",
                    "Content-Type": "application/json",
                },
            )
            response = connection.getresponse()
            assert response.status == expected_status, (path, response.status)
            response.close()
        finally:
            connection.close()

    info = request("GET", "/__test_fixture/info", token=None)
    assert (
        info["evidence"] == "REAL_HTTP_PLATFORM_POSTGRES_SYNTHETIC_IDP_MODEL"
        and info["environment"] == "TEST"
    )
    request("GET", "/v1/businesses")
    request("GET", "/v1/businesses/" + info["business_id"] + "/versions")
    business = "/v1/business-capability-publications"
    candidate = business + "/candidates/" + info["candidate_id"]
    request("GET", candidate, status=401, token=None)
    request("GET", candidate, status=403, token="synthetic-denied-token")
    denied = request("POST", candidate + "/publish", {"confirmed": True}, status=409)
    assert denied["code"] == "passing_execution_evidence_required"
    mapping = {
        "business_id": info["business_id"],
        "business_version_id": info["business_version_id"],
        "capability_id": info["capability_id"],
        "operation": "instances",
    }
    prepared = request("POST", business + "/candidates", mapping, status=201)
    assert prepared["id"] == info["candidate_id"]
    tested = request("POST", candidate + "/tests", {}, status=201)
    assert tested["state"] == "passed"
    publication = request(
        "POST", candidate + "/publish", {"confirmed": True}, status=201
    )
    assert (
        request("POST", candidate + "/publish", {"confirmed": True}, status=201)
        == publication
    )
    action_path = business + "/candidates/" + info["action_candidate_id"]
    raw_key = "synthetic-action-" + uuid4().hex
    action_request = {
        "kind": "start",
        "deployment_id": info["deployment_id"],
        "confirmed": True,
        "idempotency_key": raw_key,
    }
    discard_response_body("POST", action_path + "/action-tests", action_request, 202)
    intent = request("POST", action_path + "/action-tests", action_request, status=202)
    assert (
        request("POST", action_path + "/action-tests", action_request, status=202)
        == intent
    )
    receipt_path = business + "/action-tests/" + intent["id"]
    deadline = time.monotonic() + 15
    while True:
        receipt = request("GET", receipt_path)
        assert receipt["key"] != raw_key and receipt["key"].startswith("bc-test:")
        if receipt["state"] == "succeeded":
            break
        assert receipt["state"] in ("pending", "dispatching"), receipt
        assert time.monotonic() < deadline, receipt
        time.sleep(0.2)
    action_evidence = request("POST", receipt_path + "/evidence", {}, status=201)
    assert action_evidence["state"] == "passed"
    assert (
        request("POST", receipt_path + "/evidence", {}, status=201) == action_evidence
    )
    action_publication = request(
        "POST", action_path + "/publish", {"confirmed": True}, status=201
    )
    assert action_publication["test_id"] == action_evidence["id"]
    configuration = {
        "name": "Synthetic HTTP lifecycle",
        "instruction": "Read the explicitly selected TEST capability.",
        "model_policy": info["model_policy"],
        "publication_ids": [publication["id"]],
        "channel_intent": ["web"],
    }
    agent = request("POST", "/v1/agents", configuration, status=201)
    agent_path = "/v1/agents/" + agent["id"]

    def concurrent_update(instruction):
        return request(
            "PUT",
            agent_path + "/draft",
            {
                "expected_revision": 1,
                "configuration": {**configuration, "instruction": instruction},
            },
            status=(200, 409),
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(
            executor.map(
                concurrent_update,
                ("Concurrent instruction A", "Concurrent instruction B"),
            )
        )
    assert sum(item.get("revision") == 2 for item in outcomes) == 1
    assert sum(item.get("code") == "agent_revision_conflict" for item in outcomes) == 1
    updated = request("GET", agent_path)
    request(
        "PUT",
        agent_path + "/draft",
        {"expected_revision": 1, "configuration": configuration},
        status=409,
    )
    assert updated["revision"] == 2
    version = request(
        "POST",
        agent_path + "/versions",
        {"expected_revision": 2, "confirmed": True},
        status=201,
    )
    assert (
        request(
            "POST",
            agent_path + "/versions",
            {"expected_revision": 2, "confirmed": True},
            status=201,
        )
        == version
    )
    config_path = agent_path + "/versions/" + version["id"] + "/runtime-configuration"
    assert request("GET", config_path) is None
    policy = {
        "access": {"kind": "users", "user_ids": [info["actor_id"]]},
        "test_audience_user_ids": [info["actor_id"]],
        "channels": ["web"],
    }
    runtime = request("PUT", config_path, {"expected_revision": 0, "policy": policy})
    request("PUT", config_path, {"expected_revision": 0, "policy": policy}, status=409)
    runtime_path = "/v1/agent-runtime-configurations/" + runtime["id"]
    assert request("GET", runtime_path + "/availability") is None
    request(
        "POST",
        runtime_path + "/deploy",
        {
            "expected_configuration_revision": 1,
            "expected_availability_revision": 0,
            "result_id": str(uuid4()),
        },
        status=404,
    )
    test_request = {
        "expected_configuration_revision": 1,
        "channel": "web",
        "user_input": "Show the synthetic test work",
        "idempotency_key": "synthetic-http-" + uuid4().hex,
    }
    discard_response_body("POST", runtime_path + "/tests", test_request, 202)
    claim = request("POST", runtime_path + "/tests", test_request, status=202)
    assert request("POST", runtime_path + "/tests", test_request, status=202) == claim
    request(
        "POST",
        runtime_path + "/tests",
        {**test_request, "user_input": "Changed input with old key"},
        status=409,
    )
    read_path = "/v1/agent-runtime-tests/" + claim["id"]
    pending = request("GET", read_path)
    assert pending["state"] in (
        "requested",
        "accepted",
        "routing",
        "routing_completed",
        "outcome_unproven",
        "passed",
    )
    deadline = time.monotonic() + 75
    while True:
        readback = request("GET", read_path)
        if readback["result"] is not None:
            break
        diagnostics = request("GET", "/__test_fixture/info", token=None)
        assert not diagnostics["worker_errors"], diagnostics["worker_errors"]
        if time.monotonic() >= deadline:
            raise AssertionError("verified_gateway_result_not_observed")
        time.sleep(0.5)
    assert (
        readback["state"] == "passed" and readback["result"]["claim_id"] == claim["id"]
    )
    deploy_request = {
        "expected_configuration_revision": 1,
        "expected_availability_revision": 0,
        "result_id": readback["result"]["id"],
    }
    availability = request("POST", runtime_path + "/deploy", deploy_request)
    assert availability["enabled"] is True and availability["revision"] == 1
    request("POST", runtime_path + "/deploy", deploy_request, status=409)
    assert request("GET", runtime_path + "/availability") == availability
    disabled = request(
        "POST", runtime_path + "/disable", {"expected_availability_revision": 1}
    )
    assert disabled["enabled"] is False and disabled["revision"] == 2
    request(
        "POST",
        runtime_path + "/disable",
        {"expected_availability_revision": 1},
        status=409,
    )
    assert request("GET", runtime_path + "/availability") == disabled
    assert request("GET", read_path)["result"] == readback["result"]
    return {
        "status": "PASS_WITH_LIMITATIONS",
        "evidence": info["evidence"],
        "gateway_payload_sha256": readback["result"]["gateway_payload_sha256"],
        "candidate_id": info["candidate_id"],
        "publication_id": publication["id"],
        "agent_id": agent["id"],
        "agent_version_id": version["id"],
        "claim_id": claim["id"],
        "result_id": readback["result"]["id"],
        "checks": [
            "401/403",
            "publish evidence prerequisite",
            "candidate/publication idempotency",
            "Action intent/receipt bc-test key/evidence/publication",
            "concurrent draft winner/conflict and stale configuration",
            "real HTTP Action/Agent TEST response body loss replay",
            "exact freeze replay",
            "missing deployment result rejected",
            "TEST request replay/key conflict",
            "real pinned Gateway result",
            "enable/disable/replay",
            "retained execution evidence",
        ],
        "limitations": [
            "synthetic IdP/model",
            "no real Flowable/channel/provider",
            "Agent TEST selected Query; Business Action start covered",
            "browser/human visual approval separate",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:18141")
    print(json.dumps(run(parser.parse_args().origin), ensure_ascii=False, indent=2))
