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
        "publication_ids": [publication["id"], action_publication["id"]],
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
    conversation_request = {
        "configuration_id": runtime["id"],
        "channel": "web",
        "title": "Synthetic ordinary Start Action",
        "idempotency_key": "synthetic-conversation-" + uuid4().hex,
    }
    request("POST", "/v1/conversations", conversation_request, status=403)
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
    # Query evidence enables this mixed Agent. The following Action is independently
    # verified against its current original S3 receipt; it never becomes TEST passing evidence.
    assert readback["result"]["coverage"]["kind"] == "selected_query"
    before = request("GET", "/__test_fixture/info", token=None)
    conversation = request(
        "POST", "/v1/conversations", conversation_request, status=201
    )
    assert (
        request("POST", "/v1/conversations", conversation_request, status=201)
        == conversation
    )
    assert conversation["mode"] == "runtime"
    conversation_path = "/v1/conversations/" + conversation["id"]
    message = {
        "expected_conversation_revision": conversation["revision"],
        "text": "\u0085\u00a0 synthetic-start-process — I confirm in text (not Human confirmation) \u3000",
        "idempotency_key": "synthetic-message-" + uuid4().hex,
    }
    request(
        "POST",
        conversation_path + "/messages",
        {**message, "text": "\u0085\u00a0 \u3000"},
        status=422,
    )
    turn = request("POST", conversation_path + "/messages", message, status=201)
    turn_path = conversation_path + "/turns/" + turn["id"]
    deadline = time.monotonic() + 20
    while request("GET", turn_path)["status"] != "completed":
        assert time.monotonic() < deadline, "ordinary_routing_not_completed"
        assert not request("GET", "/__test_fixture/info", token=None)["worker_errors"]
        time.sleep(0.2)
    interaction = request("GET", turn_path + "/interaction")
    normalized_message = {
        **message,
        "text": "synthetic-start-process — I confirm in text (not Human confirmation)",
    }
    assert (
        request(
            "POST", conversation_path + "/messages", normalized_message, status=201
        )["id"]
        == turn["id"]
    )
    request(
        "POST",
        conversation_path + "/messages",
        {**message, "text": "changed text"},
        status=409,
    )
    stored_messages = request("GET", conversation_path + "/messages")
    assert (
        len(stored_messages) == 1
        and stored_messages[0]["text"] == normalized_message["text"]
    )
    assert len(interaction["choices"]) == 1
    choice = interaction["choices"][0]
    assert choice["capability"]["kind"] == "Action"
    assert (
        choice["capability"]["reference"]["publication_id"] == action_publication["id"]
    )
    assert len(choice["projections"]) == 1
    assert choice["projections"][0]["deployment"]["id"] == info["deployment_id"]
    text_fields = [
        field
        for field in choice["projections"][0]["fields"]
        if field["field_type"] == "text" and not field["readonly"]
    ]
    assert len(text_fields) == 1
    field_id = text_fields[0]["id"]
    normalized_fields = {field_id: "Synthetic  HTTP input"}
    normalized_offer_key = "synthetic-offer-" + uuid4().hex
    current = request("GET", conversation_path)
    preparation = {
        "publication_id": action_publication["id"],
        "target": {"kind": "start", "deployment_id": info["deployment_id"]},
        "fields": {field_id: "\u0085\u00a0 Synthetic  HTTP input \u3000"},
        "expected_conversation_revision": current["revision"],
        "idempotency_key": "\u0085 " + normalized_offer_key + " \u3000",
    }
    request(
        "POST",
        turn_path + "/action-offers",
        preparation,
        status=403,
        token="synthetic-denied-token",
    )
    request(
        "POST",
        turn_path + "/action-offers",
        {**preparation, "expected_conversation_revision": current["revision"] + 1},
        status=409,
    )
    offer = request("POST", turn_path + "/action-offers", preparation, status=201)
    normalized_preparation = {
        **preparation,
        "fields": normalized_fields,
        "idempotency_key": normalized_offer_key,
    }
    assert offer["request"] == normalized_preparation
    assert text_fields[0]["required"] is False
    blank_offer = request(
        "POST",
        turn_path + "/action-offers",
        {
            **preparation,
            "fields": {field_id: "\u0085 \u3000"},
            "idempotency_key": normalized_offer_key + "-blank",
        },
        status=201,
    )
    assert blank_offer["request"]["fields"] == {field_id: ""}
    assert (
        request("POST", turn_path + "/action-offers", preparation, status=201) == offer
    )
    assert (
        request(
            "POST", turn_path + "/action-offers", normalized_preparation, status=201
        )
        == offer
    )
    changed_offer = request(
        "POST",
        turn_path + "/action-offers",
        {**preparation, "fields": {field_id: "Changed semantic input"}},
        status=409,
    )
    assert changed_offer["code"] == "action_offer_idempotency_conflict"
    unconfirmed = request("GET", "/__test_fixture/info", token=None)
    assert (
        unconfirmed["ordinary_action_counts"]["confirmations"]
        == before["ordinary_action_counts"]["confirmations"]
    )
    assert (
        unconfirmed["ordinary_action_counts"]["executions"]
        == before["ordinary_action_counts"]["executions"]
    )
    assert (
        unconfirmed["synthetic_workflow_start_count"]
        == before["synthetic_workflow_start_count"]
    )
    confirmation_path = "/v1/conversation-action-offers/" + offer["id"] + "/confirm"
    normalized_confirmation_key = "synthetic-confirm-" + uuid4().hex
    confirmation = {
        "offer_hash": offer["integrity_hash"],
        "expected_conversation_revision": offer["conversation_revision"],
        "confirmed": True,
        "idempotency_key": "\u0085 " + normalized_confirmation_key + " \u3000",
    }
    request(
        "POST",
        confirmation_path,
        confirmation,
        status=403,
        token="synthetic-denied-token",
    )
    request("POST", confirmation_path, {**confirmation, "confirmed": False}, status=422)
    request(
        "POST", confirmation_path, {**confirmation, "offer_hash": "0" * 64}, status=409
    )
    rejected = request("GET", "/__test_fixture/info", token=None)
    assert rejected["ordinary_action_counts"] == unconfirmed["ordinary_action_counts"]
    assert (
        rejected["synthetic_workflow_start_count"]
        == unconfirmed["synthetic_workflow_start_count"]
    )
    discard_response_body("POST", confirmation_path, confirmation, 201)
    invocation = request("POST", confirmation_path, confirmation, status=201)
    assert request("POST", confirmation_path, confirmation, status=201) == invocation
    normalized_confirmation = {
        **confirmation,
        "idempotency_key": normalized_confirmation_key,
    }
    assert invocation["request"] == normalized_confirmation
    assert (
        request("POST", confirmation_path, normalized_confirmation, status=201)
        == invocation
    )
    action_receipt_path = (
        "/v1/conversation-action-invocations/" + invocation["id"] + "/receipt"
    )
    request("GET", action_receipt_path, status=403, token="synthetic-denied-token")
    deadline = time.monotonic() + 75
    while True:
        receipt = request("GET", action_receipt_path, status=(200, 404))
        diagnostics = request("GET", "/__test_fixture/info", token=None)
        assert not diagnostics["worker_errors"], diagnostics["worker_errors"]
        if receipt.get("result", {}).get("state") == "succeeded":
            break
        assert time.monotonic() < deadline, (receipt, diagnostics)
        time.sleep(0.2)
    assert (
        receipt["invocation_ref"],
        receipt["execution_id"],
        receipt["trace_id"],
    ) == (invocation["id"], invocation["execution_id"], invocation["trace_id"])
    command = request("GET", "/v1/runtime-commands/" + receipt["result"]["command_ref"])
    instance = request("GET", "/v1/business-instances/" + command["target_id"])
    assert command["kind"] == "start" and command["state"] == "succeeded"
    assert command["actor_id"] == info["actor_id"]
    assert (
        instance["source"] == "conversation"
        and instance["applicant_id"] == info["actor_id"]
    )
    assert instance["fields"][field_id] == normalized_fields[field_id]
    after = request("GET", "/__test_fixture/info", token=None)
    assert (
        after["ordinary_action_counts"]["confirmations"]
        == before["ordinary_action_counts"]["confirmations"] + 1
    )
    assert (
        after["ordinary_action_counts"]["executions"]
        == before["ordinary_action_counts"]["executions"] + 1
    )
    assert (
        after["ordinary_action_counts"]["test_results"]
        == before["ordinary_action_counts"]["test_results"]
    )
    assert (
        after["synthetic_workflow_start_count"]
        == before["synthetic_workflow_start_count"] + 1
    )
    assert after["ordinary_action_deliveries"][invocation["id"]]["status"] == "success"
    assert request("GET", action_receipt_path) == receipt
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
    request("GET", conversation_path, status=403)
    request("GET", action_receipt_path, status=403)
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
        "ordinary_action": {
            "conversation_id": conversation["id"],
            "turn_id": turn["id"],
            "offer_id": offer["id"],
            "invocation_id": invocation["id"],
            "command_id": command["id"],
            "instance_id": instance["id"],
            "command_state": receipt["result"]["state"],
            "instance_source": instance["source"],
            "workflow_effect_count_delta": after["synthetic_workflow_start_count"]
            - before["synthetic_workflow_start_count"],
            "agent_passing_result_count_delta": after["ordinary_action_counts"][
                "test_results"
            ]
            - before["ordinary_action_counts"]["test_results"],
            "evidence": "ordinary_start_action_execution_not_agent_passing_result",
        },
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
            "mixed Agent ordinary Action routing/explicit owner confirmation/Gateway/S3 receipt",
            "ordinary Action 403/422/409, keyed replay and lost-confirmation-response recovery",
            "Unicode whitespace normalization for message/offer fields/offer-confirm keys, same normalized key replay, changed semantic input conflict",
            "unconfirmed text/offer has no Business effect; one original conversation-source command",
            "disabled availability denies historical Conversation and Action receipt",
        ],
        "limitations": [
            "synthetic IdP/model",
            "no real Flowable/channel/provider",
            "Agent TEST selected Query; independent ordinary Start Action, not Action-only TEST pass",
            "browser/human visual approval separate",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:18141")
    print(json.dumps(run(parser.parse_args().origin), ensure_ascii=False, indent=2))
