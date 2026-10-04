"""Owned PostgreSQL + TCP HTTP. External IdP only is a contract double."""

import base64
import json
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.content.service import ContentService
from agent_platform_api.persistence.content_migrations import ContentMigrationRunner
from agent_platform_api.persistence.content_repository import PostgresContentRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="owned PG required"),
]


@dataclass
class Scenario:
    dsn: str
    secured: SecuredHttp
    role: UUID
    rules: tuple[PermissionPolicy, ...]

    def grant(self, rules: tuple[PermissionPolicy, ...]) -> None:
        self.secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            self.role,
            tuple(replace(rule, id=uuid4()) for rule in rules),
            expected_version=self.secured.store.policy_snapshot().version,
            actor_id=self.secured.admin_id,
        )


@pytest.fixture
def scenario(database: str, secured: SecuredHttp) -> Iterator[Scenario]:
    runner = ContentMigrationRunner(database)
    runner.up()
    secured.app.state.content_service = ContentService(
        PostgresContentRepository(database), secured.access
    )
    role = secured.roles.create_role(
        code="content-fixture", name="Explicit content fixture"
    )
    secured.roles.assign_user(role.id, secured.reader_id)
    rules = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            action,
            resource,
            DecisionEffect.ALLOW,
            environment="TEST",
        )
        for resource, actions in (
            ("file", ("read", "create", "disable")),
            ("knowledge_asset", ("read", "create", "update", "ingest", "disable")),
        )
        for action in actions
    )
    value = Scenario(database, secured, role.id, rules)
    try:
        yield value
    finally:
        runner.down()


@pytest.fixture
def origin(scenario: Scenario) -> Iterator[str]:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(64)
    server = uvicorn.Server(uvicorn.Config(scenario.secured.app, log_level="critical"))
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [listener]}, daemon=True
    )
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()
        assert not thread.is_alive()


def request(
    origin: str,
    path: str,
    method: str = "GET",
    body: object = None,
    token: str = "reader-token",
) -> tuple[int, Any]:
    req = Request(
        origin + "/v1/" + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def upload_body() -> dict[str, object]:
    return {
        "name": "source.txt",
        "media_type": "text/plain",
        "environment": "TEST",
        "content_base64": base64.b64encode("original\r\n中文\n".encode()).decode(),
        "idempotency_key": str(uuid4()),
    }


def test_content_capabilities_are_authenticated_and_honestly_blocked(
    scenario: Scenario,
    origin: str,
) -> None:
    status, capabilities = request(origin, "content-capabilities")
    assert status == 200
    assert capabilities["processing_available"] is False
    assert capabilities["retrieval_available"] is False
    assert capabilities["publication_available"] is False
    assert "engine_not_admitted" in capabilities["blockers"]
    assert request(origin, "content-capabilities", token="invalid")[0] == 401
    assert request(origin, "files", "POST", upload_body(), "admin-token")[0] == 403
    assert request(origin, "files", "POST", upload_body())[0] == 403


def create_asset(origin: str) -> str:
    status, receipt = request(
        origin,
        "knowledge-assets",
        "POST",
        {
            "name": "Governed",
            "description": "",
            "environment": "TEST",
            "reason": "isolated fixture",
            "idempotency_key": str(uuid4()),
        },
    )
    assert status == 201
    return str(receipt["resource_id"])


def attach(origin: str, identity: str, file_id: str) -> dict[str, object]:
    return {
        "name": "Governed",
        "description": "original",
        "expected_revision": 1,
        "sources": [{"file_id": file_id, "label": "Original"}],
        "reason": "explicit source",
        "idempotency_key": str(uuid4()),
    }


def test_real_http_sources_history_blockers_conflict_and_idempotent_receipts(
    scenario: Scenario,
    origin: str,
) -> None:
    scenario.grant(scenario.rules)
    body = upload_body()
    status, uploaded = request(origin, "files", "POST", body)
    assert status == 201
    assert request(origin, "files", "POST", body) == (201, uploaded)
    assert request(origin, "files", "POST", {**body, "name": "changed.txt"})[0] == 409
    key = str(body["idempotency_key"])
    scope = "00000000-0000-0000-0000-000000000000"
    assert request(
        origin, f"content-command-receipts/{key}?operation=file.create&scope_id={scope}"
    ) == (
        200,
        uploaded,
    )
    assert (
        request(
            origin,
            f"content-command-receipts/{key}?operation=file.create&scope_id={scope}",
            token="admin-token",
        )[0]
        == 404
    )
    identity = create_asset(origin)
    update = attach(origin, identity, uploaded["resource_id"])
    assert request(origin, "knowledge-assets/" + identity, "PUT", update)[0] == 200
    assert request(origin, "knowledge-assets/" + identity, "PUT", update)[0] == 200
    assert (
        request(
            origin,
            "knowledge-assets/" + identity,
            "PUT",
            {**update, "idempotency_key": str(uuid4())},
        )[0]
        == 409
    )
    assert (
        request(origin, f"knowledge-assets/{identity}/revisions/1")[1]["sources"] == []
    )
    current = request(origin, "knowledge-assets/" + identity)[1]
    assert current["revision"] == 2 and len(current["sources"]) == 1
    capture = {"expected_revision": 2, "idempotency_key": str(uuid4())}
    status, receipt = request(
        origin, f"knowledge-assets/{identity}/ingestions", "POST", capture
    )
    assert status == 200
    assert request(
        origin, f"knowledge-assets/{identity}/ingestions", "POST", capture
    ) == (
        200,
        receipt,
    )
    intent = request(
        origin, f"knowledge-assets/{identity}/ingestions/{receipt['target_id']}"
    )[1]
    assert intent["state"] == "blocked" and intent["attempt"] == 0
    assert intent["generation"]["sources"] == current["sources"]
    assert intent["runtime_eligible"] is False and intent["published"] is False
    assert request(origin, f"knowledge-assets/{identity}/ingestions")[1]["items"] == [
        intent
    ]
    with urlopen(
        Request(
            origin + "/v1/files/" + uploaded["resource_id"] + "/content",
            headers={"Authorization": "Bearer reader-token"},
        ),
        timeout=5,
    ) as response:
        assert response.read() == "original\r\n中文\n".encode()
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Content-Disposition"].startswith("attachment;")


def test_revocation_disable_and_cross_environment_fail_closed(
    scenario: Scenario, origin: str
) -> None:
    scenario.grant(scenario.rules)
    body = upload_body()
    assert request(origin, "files", "POST", {**body, "environment": "PROD"})[0] == 403
    file_id = request(origin, "files", "POST", body)[1]["resource_id"]
    identity = create_asset(origin)
    assert (
        request(
            origin,
            "knowledge-assets/" + identity,
            "PUT",
            attach(origin, identity, file_id),
        )[0]
        == 200
    )
    scenario.grant(
        tuple(rule for rule in scenario.rules if rule.resource_type != "file")
    )
    assert request(origin, "files/" + file_id)[0] == 403
    assert request(origin, "knowledge-assets/" + identity)[0] == 403
    assert request(origin, "knowledge-assets")[1]["items"] == []
    scenario.grant(scenario.rules)
    assert (
        request(
            origin,
            "files/" + file_id + "/disable",
            "POST",
            {
                "reason": "disable source",
                "idempotency_key": str(uuid4()),
            },
        )[0]
        == 200
    )
    assert request(origin, "knowledge-assets/" + identity)[0] == 409
    assert request(origin, "knowledge-assets/" + identity + "/revisions/2")[0] == 409
    assert (
        request(
            origin,
            "knowledge-assets/" + identity + "/ingestions",
            "POST",
            {
                "expected_revision": 2,
                "idempotency_key": str(uuid4()),
            },
        )[0]
        == 409
    )
    with pytest.raises(HTTPError) as error:
        urlopen(
            Request(
                origin + "/v1/files/" + file_id + "/content",
                headers={"Authorization": "Bearer reader-token"},
            ),
            timeout=5,
        )
    assert error.value.code == 409


def test_closed_inputs_body_limits_and_empty_capture(
    scenario: Scenario, origin: str
) -> None:
    scenario.grant(scenario.rules)
    body = upload_body()
    assert request(origin, "files", "POST", {**body, "actor_id": str(uuid4())}) == (
        422,
        {"code": "invalid_content_input"},
    )
    assert (
        request(origin, "files", "POST", {**body, "content_base64": "A" * 3145728})[0]
        == 413
    )
    assert request(origin, "content-capabilities?caller_grant=all")[0] == 422
    assert request(origin, "knowledge-assets?limit=1&limit=2")[0] == 422
    assert request(origin, "knowledge-assets?limit=101")[0] == 422
    identity = create_asset(origin)
    assert request(
        origin,
        "knowledge-assets/" + identity + "/ingestions",
        "POST",
        {
            "expected_revision": 1,
            "idempotency_key": str(uuid4()),
        },
    ) == (409, {"code": "knowledge_sources_required"})


def test_receipt_outbox_and_capture_rollback_on_database_failure(
    scenario: Scenario,
    origin: str,
) -> None:
    scenario.grant(scenario.rules)
    file_id = request(origin, "files", "POST", upload_body())[1]["resource_id"]
    identity = create_asset(origin)
    assert (
        request(
            origin,
            "knowledge-assets/" + identity,
            "PUT",
            attach(origin, identity, file_id),
        )[0]
        == 200
    )
    with psycopg.connect(scenario.dsn) as connection:
        before = connection.execute(
            "SELECT count(*) FROM platform_content.outbox"
        ).fetchone()
        connection.execute("""CREATE FUNCTION platform_content.fixture_receipt_failure()
            RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
            RAISE EXCEPTION 'isolated injected persistence failure'; END $$""")
        connection.execute("""CREATE TRIGGER fixture_receipt_failure BEFORE INSERT
            ON platform_content.command_receipt FOR EACH ROW
            EXECUTE FUNCTION platform_content.fixture_receipt_failure()""")
    body = {"expected_revision": 2, "idempotency_key": str(uuid4())}
    try:
        assert (
            request(
                origin, "knowledge-assets/" + identity + "/ingestions", "POST", body
            )[0]
            == 503
        )
        with psycopg.connect(scenario.dsn) as connection:
            assert (
                connection.execute(
                    "SELECT count(*) FROM platform_content.outbox"
                ).fetchone()
                == before
            )
            assert connection.execute(
                "SELECT count(*) FROM platform_content.generation"
            ).fetchone() == (0,)
            assert connection.execute(
                "SELECT count(*) FROM platform_content.intent"
            ).fetchone() == (0,)
        assert (
            request(
                origin,
                f"content-command-receipts/{body['idempotency_key']}"
                f"?operation=knowledge_asset.ingest&scope_id={identity}",
            )[0]
            == 404
        )
    finally:
        with psycopg.connect(scenario.dsn) as connection:
            connection.execute(
                "DROP TRIGGER fixture_receipt_failure ON platform_content.command_receipt"
            )
            connection.execute(
                "DROP FUNCTION platform_content.fixture_receipt_failure()"
            )
    assert (
        request(origin, "knowledge-assets/" + identity + "/ingestions", "POST", body)[0]
        == 200
    )


def test_content_outbox_future_only_and_deduplicated_local_delivery(
    scenario: Scenario,
    origin: str,
) -> None:
    from agent_platform_api.content.events import ContentConsumer
    from agent_platform_api.events.delivery import EventDispatcher
    from agent_platform_api.persistence.delivery_migrations import (
        DeliveryMigrationRunner,
    )
    from agent_platform_api.persistence.delivery_repository import (
        PostgresDeliveryRepository,
    )
    from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
    from agent_platform_api.persistence.journal_repository import (
        PostgresEventJournalRepository,
    )

    scenario.grant(scenario.rules)
    create_asset(origin)
    delivery, journal = (
        DeliveryMigrationRunner(scenario.dsn),
        JournalMigrationRunner(scenario.dsn),
    )
    delivery.up()
    journal.up()
    try:
        dispatcher = EventDispatcher(
            PostgresDeliveryRepository(scenario.dsn),
            (ContentConsumer(PostgresEventJournalRepository(scenario.dsn)),),
        )
        subscription = dispatcher.register(
            consumer="content-journal",
            version=1,
            stream="content",
            actor_id=scenario.secured.reader_id,
            trace_id=uuid4(),
        )
        assert dispatcher.dispatch_one(subscription.id) is None
        assert dispatcher.deliveries(subscription.id)[0].state == "skipped"
        create_asset(origin)
        assert dispatcher.scan(subscription.id) == 1
        assert dispatcher.scan(subscription.id) == 0
        result = dispatcher.dispatch_one(subscription.id)
        assert result is not None and result.state == "delivered"
        assert result.event.stream == "content"
        assert set(result.event.payload) == {
            "schema",
            "id",
            "operation",
            "resource_id",
            "actor_id",
            "trace_id",
        }
        assert dispatcher.dispatch_one(subscription.id) is None
    finally:
        journal.down()
        delivery.down()


def test_upload_envelope_is_not_a_global_request_limit_relaxation(
    scenario: Scenario, origin: str,
) -> None:
    scenario.grant(scenario.rules)
    body = upload_body()
    body["content_base64"] = base64.b64encode(b"x" * 1100000).decode()
    assert request(origin, "files", "POST", body)[0] == 201
    assert request(origin, "knowledge-assets", "POST", {
        "name": "not accepted", "description": "x" * 1100000,
        "reason": "oversized nonupload", "environment": "TEST", "idempotency_key": str(uuid4()),
    })[0] == 413


def test_explicit_resource_scope_filters_reads_and_preserves_sparse_pagination(
    scenario: Scenario, origin: str,
) -> None:
    from agent_platform_api.authorization.domain import DataScope

    scenario.grant(scenario.rules)
    identities = [create_asset(origin) for _ in range(3)]
    selected = max(identities)
    scenario.grant(tuple(
        replace(rule, scope=DataScope.EXPLICIT_RESOURCES, resource_ids=(UUID(selected),))
        for rule in scenario.rules
        if rule.resource_type == "knowledge_asset" and rule.action == "read"
    ))
    assert request(origin, "knowledge-assets/" + min(identities))[0] == 403
    first = request(origin, "knowledge-assets?limit=1&offset=0")[1]
    second = request(origin, "knowledge-assets?limit=1&offset=1")[1]
    third = request(origin, "knowledge-assets?limit=1&offset=2")[1]
    assert first == {"items": [], "next_offset": 1}
    assert second == {"items": [], "next_offset": 2}
    assert len(third["items"]) == 1 and third["items"][0]["id"] == selected
    assert third["next_offset"] is None


def test_production_composition_uses_lowered_tested_limits_and_rejects_expansion(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.main import create_app

    monkeypatch.setenv("PLATFORM_DATABASE_URL", scenario.dsn)
    monkeypatch.setenv("CONTENT_FILE_MAX_BYTES", "1024")
    monkeypatch.setenv("CONTENT_REQUEST_MAX_BYTES", "4096")
    monkeypatch.setenv("CONTENT_STORED_BYTES_LIMIT", "16384")
    app = create_app(access_application=scenario.secured.access)
    assert app.state.content_service.settings.file_max_bytes == 1024
    assert app.state.content_service.settings.request_max_bytes == 4096
    monkeypatch.setenv("CONTENT_FILE_MAX_BYTES", "2097153")
    with pytest.raises(ValueError, match="outside_tested_envelope"):
        create_app(access_application=scenario.secured.access)
