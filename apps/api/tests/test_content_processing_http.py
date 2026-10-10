"""Real production composition/security transaction; no engine or credentials involved."""

import json
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import Event
from uuid import uuid4

import psycopg
import pytest
import uvicorn
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_http import request as tcp_request
from test_content_http import scenario as scenario
from test_content_persistence import ContentDatabase
from test_content_processing_postgres import Fixture, observed
from test_content_processing_postgres import governance as governance
from test_model_credential_ingress import assert_private, request

from agent_platform_api import main

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@pytest.fixture
def application(governance: Fixture, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PLATFORM_DATABASE_URL", governance.scenario.dsn)
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    monkeypatch.setattr(
        main,
        "build_access_application_from_environment",
        lambda: governance.scenario.secured.access,
    )
    return main.create_production_app()


def path(g: Fixture) -> str:
    return f"/v1/knowledge-assets/{g.asset}/ingestions/{g.intent}/processing"


def call(app, url: str, method: str = "GET", body: object = None, **kwargs):
    status, value, headers, _ = request(
        app,
        path=url,
        method=method,
        chunks=(b"" if body is None else json.dumps(body).encode(),),
        **kwargs,
    )
    assert_private(headers)
    return status, value


def test_register_cancel_and_recover_use_current_journal_without_rewriting_capture(
    governance: Fixture,
    application,
) -> None:
    g = governance
    before = g.service.content.intent(g.asset, g.intent, g.actor, uuid4())
    key = str(uuid4())
    assert call(application, path(g), "POST", {"idempotency_key": key})[0] == 200
    # Ensure-present did not create another event or falsely claim a cancel receipt.
    assert call(application, path(g) + "/command-receipts/" + key)[0] == 404
    status, value = call(application, path(g))
    assert status == 200 and value["state_revision"] == 1
    assert value["execution_allowed"] is False and value["source_matches_current"] is True
    assert not {"fence", "attempt_id", "lease_until", "observation"}.intersection(value)
    cancel_key = str(uuid4())
    command = {"idempotency_key": cancel_key, "expected_revision": 1}
    status, accepted = call(application, path(g) + "/cancel", "POST", command)
    assert status == 200 and accepted["state"] == "cancelled" and accepted["attempt"] == 0
    for _ in range(2):
        status, receipt = call(application, path(g) + "/command-receipts/" + cancel_key)
        assert status == 200 and receipt["accepted"] == accepted and receipt["current"] == accepted
        assert receipt["action"] == "cancel" and receipt["idempotency_key"] == cancel_key
    assert call(application, path(g) + "/cancel", "POST", command) == (200, accepted)
    assert (
        call(
            application,
            path(g) + "/cancel",
            "POST",
            {
                **command,
                "expected_revision": 2,
            },
        )[0]
        == 409
    )
    assert g.service.content.intent(g.asset, g.intent, g.actor, uuid4()) == before
    assert g.repository.state(g.intent).state_revision == 2


def test_unregistered_is_not_created_by_read_and_registration_can_be_recovered_by_read(
    governance: Fixture,
    application,
) -> None:
    g = governance
    _, asset, intent = ContentDatabase(
        g.scenario.dsn,
        g.service.content.repository,
        g.actor.id,
        g.scenario.secured,
    ).seed()
    url = f"/v1/knowledge-assets/{asset}/ingestions/{intent}/processing"
    assert call(application, url)[0] == 404
    key = str(uuid4())
    assert call(application, url, "POST", {"idempotency_key": key})[0] == 200
    status, value = call(application, url)
    assert status == 200 and value["state"] == "blocked" and value["state_revision"] == 1
    assert call(application, url + "/command-receipts/" + key)[0] == 404


@pytest.mark.parametrize("bad", (True, 0, -1, 1.0, "1", None))
def test_cancel_revision_is_strict_and_query_is_closed(
    governance: Fixture, application, bad
) -> None:
    assert (
        call(
            application,
            path(governance) + "/cancel",
            "POST",
            {
                "idempotency_key": str(uuid4()),
                "expected_revision": bad,
            },
        )[0]
        == 422
    )
    assert governance.repository.state(governance.intent).state_revision == 1


@pytest.mark.parametrize(
    "suffix", ("", "/cancel", "/command-receipts/00000000-0000-0000-0000-000000000001")
)
def test_private_failure_responses_and_closed_fields(
    governance: Fixture, application, suffix: str
) -> None:
    method = "POST" if suffix == "/cancel" else "GET"
    url = path(governance) + suffix
    assert call(application, url, method, {}, token=None)[0] == 401
    assert call(application, url, method, {}, query=b"worker=1&worker=2")[0] == 422
    governance.scenario.grant(())
    body = (
        {"idempotency_key": str(uuid4()), "expected_revision": 1} if suffix == "/cancel" else None
    )
    assert call(application, url, method, body)[0] == 403


@pytest.mark.parametrize(
    "field", ("queue", "claim", "observe", "reconcile", "execution_allowed", "actor_id")
)
def test_public_registration_cannot_supply_internal_execution_fields(
    governance: Fixture,
    application,
    field: str,
) -> None:
    assert (
        call(
            application,
            path(governance),
            "POST",
            {
                "idempotency_key": str(uuid4()),
                field: True,
            },
        )[0]
        == 422
    )
    assert governance.repository.state(governance.intent).state_revision == 1


def test_pending_cancel_receipt_separates_accepted_and_current(
    governance: Fixture, application
) -> None:
    g = governance
    claimed = g.claim()  # Synthetic trusted admission seam, never called by HTTP.
    key = str(uuid4())
    status, accepted = call(
        application,
        path(g) + "/cancel",
        "POST",
        {
            "idempotency_key": key,
            "expected_revision": claimed.state_revision,
        },
    )
    assert status == 200 and accepted["state"] == "pending_verification"
    assert accepted["cancel_requested"] is True and accepted["attempt"] == 1
    g.act("reconcile", observation=observed(claimed, "complete"))
    status, receipt = call(application, path(g) + "/command-receipts/" + key)
    assert status == 200 and receipt["accepted"] == accepted
    assert receipt["current"]["state"] == "complete"
    assert receipt["current"]["state_revision"] > accepted["state_revision"]
    g.scenario.grant(tuple(r for r in g.scenario.rules if r.action != "ingest"))
    assert call(application, path(g))[0] == 200
    assert call(application, path(g) + "/command-receipts/" + key)[0] == 403


def test_source_guard_and_outbox_failure_rollback_are_private(
    governance: Fixture,
    application,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g = governance
    key = str(uuid4())
    service = application.state.content_processing_service
    original = service.repository.state
    monkeypatch.setattr(
        service.repository,
        "state",
        lambda intent: original(intent).model_copy(
            update={"generation_id": uuid4()},
        ),
    )
    assert call(application, path(g)) == (409, {"code": "processing_state_source_mismatch"})
    monkeypatch.setattr(service.repository, "state", original)
    with psycopg.connect(g.scenario.dsn) as connection:
        connection.execute(
            "ALTER TABLE platform_content.outbox ADD CONSTRAINT "
            "processing_http_failure CHECK(false) NOT VALID"
        )
    try:
        assert (
            call(
                application,
                path(g) + "/cancel",
                "POST",
                {
                    "idempotency_key": key,
                    "expected_revision": 1,
                },
            )[0]
            == 503
        )
        assert g.repository.state(g.intent).state_revision == 1
        assert call(application, path(g) + "/command-receipts/" + key)[0] == 404
    finally:
        with psycopg.connect(g.scenario.dsn) as connection:
            connection.execute(
                "ALTER TABLE platform_content.outbox DROP CONSTRAINT processing_http_failure"
            )


def test_two_cancels_have_one_current_revision_winner(governance: Fixture, application) -> None:
    g = governance

    def cancel(_):
        return call(
            application,
            path(g) + "/cancel",
            "POST",
            {
                "idempotency_key": str(uuid4()),
                "expected_revision": 1,
            },
        )[0]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(cancel, range(2))) == [200, 409]
    assert g.repository.state(g.intent).state_revision == 2


def test_cancel_holds_authority_latch_until_commit_then_revocation_blocks_replay(
    governance: Fixture,
    application,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    g = governance
    service = application.state.content_processing_service
    original = service._authorize
    admitted, release, revoking = Event(), Event(), Event()

    def hold(*args):
        original(*args)
        admitted.set()
        assert release.wait(5)

    monkeypatch.setattr(service, "_authorize", hold)
    key = str(uuid4())
    command = {"idempotency_key": key, "expected_revision": 1}

    def revoke():
        revoking.set()
        g.scenario.grant(())

    with ThreadPoolExecutor(max_workers=2) as pool:
        cancel = pool.submit(call, application, path(g) + "/cancel", "POST", command)
        assert admitted.wait(5)
        revoked = pool.submit(revoke)
        assert revoking.wait(5)
        try:
            with pytest.raises(TimeoutError):
                revoked.result(timeout=0.1)
        finally:
            release.set()
        assert cancel.result(timeout=5)[0] == 200
        revoked.result(timeout=5)
    assert call(application, path(g) + "/cancel", "POST", command)[0] == 403
    assert g.repository.state(g.intent).state_revision == 2


def test_revocation_wins_before_cancel_without_journal_append(
    governance: Fixture, application
) -> None:
    g = governance
    started = Event()

    def cancel():
        started.set()
        return call(
            application,
            path(g) + "/cancel",
            "POST",
            {
                "idempotency_key": str(uuid4()),
                "expected_revision": 1,
            },
        )

    with ThreadPoolExecutor(max_workers=1) as pool:
        with g.service.content.repository.transaction():
            g.scenario.grant(())
            future = pool.submit(cancel)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                future.result(timeout=0.1)
        assert future.result(timeout=5)[0] == 403
    assert g.repository.state(g.intent).state_revision == 1


def test_receipt_is_actor_bound_and_rechecks_historical_source_authority(
    governance: Fixture,
    application,
) -> None:
    g = governance
    key = str(uuid4())
    assert (
        call(
            application,
            path(g) + "/cancel",
            "POST",
            {
                "idempotency_key": key,
                "expected_revision": 1,
            },
        )[0]
        == 200
    )
    g.scenario.secured.roles.assign_user(g.scenario.role, g.scenario.secured.admin_id)
    assert call(application, path(g) + "/command-receipts/" + key, token="admin-token")[0] == 404
    foreign = path(g).replace(str(g.asset), str(uuid4()))
    assert call(application, foreign + "/command-receipts/" + key)[0] == 404
    g.scenario.grant(tuple(r for r in g.scenario.rules if r.resource_type != "file"))
    assert call(application, path(g))[0] == 403
    assert call(application, path(g) + "/command-receipts/" + key)[0] == 403


def test_actual_loopback_http_cancel_and_get_receipt(governance: Fixture, application) -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(16)
    server = uvicorn.Server(uvicorn.Config(application, log_level="critical"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.01)
        assert server.started
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        url = path(governance).removeprefix("/v1/")
        key = str(uuid4())
        assert tcp_request(origin, url)[0] == 200
        status, accepted = tcp_request(
            origin,
            url + "/cancel",
            "POST",
            {
                "idempotency_key": key,
                "expected_revision": 1,
            },
        )
        assert status == 200 and accepted["state"] == "cancelled"
        status, recovered = tcp_request(origin, url + "/command-receipts/" + key)
        assert status == 200 and recovered["accepted"] == accepted
        assert recovered["current"] == accepted
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()
        assert not thread.is_alive()


def test_unconfigured_production_processing_errors_are_private(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: None)
    app = main.create_production_app()
    base = f"/v1/knowledge-assets/{uuid4()}/ingestions/{uuid4()}/processing"
    for method, suffix in (
        ("GET", ""),
        ("POST", ""),
        ("POST", "/cancel"),
        ("GET", f"/command-receipts/{uuid4()}"),
    ):
        assert call(app, base + suffix, method)[0] == 503


def test_production_malformed_processing_ids_fail_privately(
    governance: Fixture, application
) -> None:
    base = path(governance)
    assert call(application, base.replace(str(governance.asset), "invalid"))[0] == 422
    assert call(application, base + "/command-receipts/invalid")[0] == 422
    assert governance.repository.state(governance.intent).state_revision == 1
