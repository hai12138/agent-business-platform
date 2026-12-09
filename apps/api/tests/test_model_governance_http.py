"""Real isolated PostgreSQL and TCP HTTP; only the external identity verifier is synthetic."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from fastapi import FastAPI
from test_access_http import SecuredHttp, SyntheticVerifier, access_request
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_governance_domain import model, policy
from test_runtime_postgres import runtime_database as runtime_database
from tools.business_policy_owned_workflow import _localhost_endpoint

from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.events.delivery import EventDispatcher, EventEnvelope
from agent_platform_api.main import create_app
from agent_platform_api.model_governance.events import ModelMetadataConsumer
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.agent_repository import PostgresAgentRepository
from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.persistence.model_governance_migrations import (
    ModelGovernanceMigrationRunner,
)
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def restart_app() -> FastAPI:
    """Child process uses production composition with only its external IdP port synthetic."""
    from test_access_postgres import validated_test_dsn

    dsn = validated_test_dsn(os.environ["S1_TEST_DATABASE_URL"])
    os.environ["PLATFORM_DATABASE_URL"] = dsn
    access = AccessApplication(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    return create_app(access_application=access)


@dataclass
class Scenario:
    dsn: str
    secured: SecuredHttp
    service: ModelGovernanceService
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
def scenario(agent_database: str, secured: SecuredHttp) -> Iterator[Scenario]:
    runner = ModelGovernanceMigrationRunner(agent_database)
    runner.up()
    delivery, journal = (
        DeliveryMigrationRunner(agent_database),
        JournalMigrationRunner(agent_database),
    )
    delivery.up()
    journal.up()
    service = ModelGovernanceService(
        PostgresModelGovernanceRepository(agent_database), secured.access
    )
    secured.app.state.model_governance = service
    role = secured.roles.create_role(code="metadata-manager", name="Explicit metadata manager")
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
            ("model_registry", ("read", "create", "update", "disable")),
            ("model_policy", ("read", "create", "update")),
        )
        for action in actions
    )
    value = Scenario(agent_database, secured, service, role.id, rules)
    value.grant(rules)
    try:
        yield value
    finally:
        journal.down()
        delivery.down()
        runner.down()


@pytest.fixture
def origin(scenario: Scenario) -> Iterator[str]:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(64)
    server = uvicorn.Server(uvicorn.Config(scenario.secured.app, log_level="critical"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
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
    origin: str, path: str, method: str = "GET", body: object = None, token: str = "reader-token"
) -> tuple[int, Any]:
    req = Request(
        origin + "/v1/" + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        with urlopen(req, timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def test_direct_model_api_rechecks_menu_roles_and_current_revocation(
    origin: str, scenario: Scenario
) -> None:
    secured = scenario.secured
    identity = create(origin)["id"]
    path = "model-registry/" + identity
    scenario.grant(())
    assert access_request(secured.app, "GET", "/v1/" + path)[0] == 401
    assert request(origin, path)[0] == 403
    assert request(origin, path, token="admin-token")[0] == 403
    assert request(origin, "model-registry")[1]["items"] == []

    menu_role = secured.roles.create_role(code="http-model-menu", name="HTTP model menu")
    secured.roles.assign_user(menu_role.id, secured.reader_id)
    menu_policy = PermissionPolicy(
        uuid4(),
        menu_role.id,
        PermissionDomain.PLATFORM,
        "access",
        "menu_models",
        DecisionEffect.ALLOW,
        environment="TEST",
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        menu_role.id,
        (menu_policy,),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    assert request(origin, path)[0] == 200
    assert any(row["id"] == identity for row in request(origin, "model-registry")[1]["items"])

    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        menu_role.id,
        (),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    assert request(origin, path)[0] == 403
    assert request(origin, "model-registry")[1]["items"] == []
    scenario.grant(
        (
            PermissionPolicy(
                uuid4(),
                scenario.role,
                PermissionDomain.PLATFORM,
                "access",
                "installation_admin",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        )
    )
    assert request(origin, path)[0] == 200


def create(origin: str) -> dict[str, Any]:
    status, value = request(
        origin,
        "model-registry",
        "POST",
        {"configuration": model().model_dump(mode="json"), "reason": "metadata"},
    )
    assert status == 201, value
    assert value["runtime_eligible"] is False and value["verified_capabilities"] == []
    return dict(value)


def test_real_http_history_conflict_disable_and_fresh_repository_retention(
    scenario: Scenario,
    origin: str,
) -> None:
    first = create(origin)
    config = {**first["configuration"], "name": "New revision"}
    payload = {"configuration": config, "expected_revision": 1, "reason": "revise"}
    path = "model-registry/" + first["id"]
    assert request(origin, path, "PUT", payload)[0] == 200
    assert request(origin, path, "PUT", payload)[0] == 409
    old = request(origin, path + "/revisions/1")[1]
    assert old["configuration"] == first["configuration"] and old["selected_revision"] == 1
    restarted = PostgresModelGovernanceRepository(scenario.dsn).get("registry", UUID(first["id"]))
    assert restarted.revision == 2 and restarted.configuration.name == "New revision"
    assert (
        request(origin, path + "/disable", "POST", {"expected_revision": 2, "reason": "stop"})[0]
        == 200
    )
    assert request(origin, path + "/revisions/1")[1]["disabled"] is True
    history = request(origin, path + "/revisions?limit=2")[1]
    assert len(history["items"]) == 2 and history["next_offset"] == 2
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_governance.outbox"
        ).fetchone() == (3,)


def test_reference_replacement_dimension_validation_and_revocation(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)
    path = "model-registry/" + first["id"]
    config = {**first["configuration"], "type": "Embedding", "embedding_dimensions": 1024}
    payload = {"expected_revision": 1, "configuration": config, "reason": "declare dimension"}
    invalid = {**payload, "configuration": {**config, "embedding_dimensions": True}}
    assert request(origin, path, "PUT", invalid)[0] == 422
    assert request(origin, path)[1]["revision"] == 1
    config["credential_reference"] = "credential://synthetic-reference-v2"
    status, saved = request(origin, path, "PUT", payload)
    assert status == 200 and saved["configuration"] == config
    assert saved["credential_status"] == "unresolved" and not saved["runtime_eligible"]
    assert saved["verification_status"] == "unverified" and not saved["verified_capabilities"]
    assert request(origin, path, "PUT", payload)[0] == 409
    assert request(origin, path + "/revisions/1")[1]["configuration"] == first["configuration"]
    reread = PostgresModelGovernanceRepository(scenario.dsn).get("registry", UUID(first["id"]))
    assert reread.configuration.model_dump(mode="json") == config
    scenario.grant(())
    assert request(origin, path, "PUT", {**payload, "expected_revision": 2})[0] == 403
    assert (
        PostgresModelGovernanceRepository(scenario.dsn).get("registry", UUID(first["id"])).revision
        == 2
    )


def test_no_bootstrap_grant_revocation_service_denial_and_environment_scope(
    scenario: Scenario,
    origin: str,
) -> None:
    data: dict[str, Any] = {"configuration": model().model_dump(mode="json"), "reason": "metadata"}
    assert request(origin, "model-registry", "POST", data, "admin-token")[0] == 403
    data["configuration"]["environment"] = "PROD"
    assert request(origin, "model-registry", "POST", data)[0] == 422
    first = create(origin)
    scenario.grant(())
    assert request(origin, "model-registry/" + first["id"])[0] == 403
    assert request(origin, "model-registry")[1]["items"] == []
    with pytest.raises(AccessDeniedError):
        scenario.service.get(
            "registry",
            UUID(first["id"]),
            Subject(scenario.secured.reader_id, SubjectKind.SERVICE),
            uuid4(),
        )


@pytest.mark.parametrize(
    "extra",
    [{"api_key": "synthetic-rejected-value"}, {"verified": True}, {"runtime_eligible": True}],
)
def test_closed_input_never_reflects_or_admits_forged_evidence(
    origin: str,
    extra: dict[str, object],
) -> None:
    status, body = request(
        origin,
        "model-registry",
        "POST",
        {"configuration": {**model().model_dump(), **extra}, "reason": "draft"},
    )
    assert status == 422 and "synthetic-rejected-value" not in json.dumps(body)
    assert request(origin, "model-registry?owner=any")[0] == 422


def test_concurrent_writers_commit_one_revision_and_one_event(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)

    def update(name: str) -> int:
        return request(
            origin,
            "model-registry/" + first["id"],
            "PUT",
            {
                "expected_revision": 1,
                "configuration": {**first["configuration"], "name": name},
                "reason": "concurrent",
            },
        )[0]

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sorted(executor.map(update, ("A", "B"))) == [200, 409]
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_governance.outbox"
        ).fetchone() == (2,)


def test_policy_exact_bindings_parent_tightening_and_agent_authority(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)
    config = policy().model_dump(mode="json")
    config["limits"]["context_tokens"] = 100
    config["limits"]["daily_money"] = {"amount": "0.000002", "currency": "CNY"}
    config["limits"]["monthly_money"] = {"amount": "999999999999999999.000001", "currency": "CNY"}
    config["bindings"] = {"fast": {"resource_id": first["id"], "version": "1"}}
    status, parent = request(
        origin, "model-policies", "POST", {"configuration": config, "reason": "parent"}
    )
    assert status == 201, parent
    assert (
        request(origin, "model-policies", "POST", {"configuration": config, "reason": "duplicate"})[
            0
        ]
        == 409
    )
    agent = PostgresAgentRepository(scenario.dsn).create(
        AgentConfiguration(name="Exact Agent"), scenario.secured.reader_id, uuid4()
    )
    child = {
        **config,
        "scope": "agent",
        "agent_id": str(agent.id),
        "parent_policy": {"resource_id": parent["id"], "version": "1"},
    }
    assert (
        request(origin, "model-policies", "POST", {"configuration": child, "reason": "child"})[0]
        == 403
    )
    scenario.grant(
        (
            *scenario.rules,
            *(
                PermissionPolicy(
                    uuid4(),
                    scenario.role,
                    PermissionDomain.PLATFORM,
                    action,
                    "agent_definition",
                    DecisionEffect.ALLOW,
                    DataScope.EXPLICIT_RESOURCES,
                    environment="TEST",
                    resource_ids=(agent.id,),
                )
                for action in ("read", "update")
            ),
        )
    )
    child["limits"] = {"concurrency": 3}
    assert (
        request(origin, "model-policies", "POST", {"configuration": child, "reason": "loose"})[0]
        == 409
    )
    child["limits"] = {"concurrency": 1}
    for money in (
        {"amount": "0.000003", "currency": "CNY"},
        {"amount": "0.000001", "currency": "USD"},
    ):
        assert (
            request(
                origin,
                "model-policies",
                "POST",
                {
                    "configuration": {**child, "limits": {"daily_money": money}},
                    "reason": "reject budget widening or currency conversion",
                },
            )[0]
            == 409
        )
    assert (
        request(
            origin,
            "model-policies",
            "POST",
            {
                "configuration": {**child, "limits": {"max_output_tokens": 101}},
                "reason": "inconsistent inherited context",
            },
        )[0]
        == 409
    )
    status, saved = request(
        origin, "model-policies", "POST", {"configuration": child, "reason": "tight"}
    )
    assert status == 201, saved
    status, view = request(origin, "model-policies/" + saved["id"] + "/constraint-projection")
    assert status == 200 and view["limits"]["concurrency"] == 1
    assert view["limits"]["timeout_seconds"] == 30 and view["effective"] is False
    assert "models_unverified" in view["reasons"]
    assert view["limits"]["daily_money"] == config["limits"]["daily_money"]
    assert view["limits"]["monthly_money"] == config["limits"]["monthly_money"]
    assert "money_limits_incomplete" not in view["reasons"]
    update_body = {
        "expected_revision": 1,
        "configuration": {**child, "limits": {"concurrency": 1, "timeout_seconds": 20}},
        "reason": "tighten timeout",
    }
    policy_path = "model-policies/" + saved["id"]
    status, updated = request(origin, policy_path, "PUT", update_body)
    assert status == 200 and updated["revision"] == 2
    assert request(origin, policy_path, "PUT", update_body)[0] == 409
    status, original = request(origin, policy_path + "/revisions/1")
    assert status == 200 and original["configuration"]["limits"]["timeout_seconds"] is None
    status, view = request(origin, policy_path + "/constraint-projection")
    assert status == 200 and view["limits"]["timeout_seconds"] == 20
    assert request(origin, policy_path + "?scope=platform")[0] == 422
    assert request(origin, "model-policies?limit=1&limit=2")[0] == 422
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_model_governance.outbox WHERE aggregate_id=%s",
            (saved["id"],),
        ).fetchone() == (2,)
    request(
        origin,
        "model-registry/" + first["id"] + "/disable",
        "POST",
        {"expected_revision": 1, "reason": "revoke"},
    )
    assert (
        "current_reference_unavailable"
        in request(origin, "model-policies/" + saved["id"] + "/constraint-projection")[1]["reasons"]
    )
    scenario.grant(scenario.rules)
    assert request(origin, "model-policies/" + saved["id"])[0] == 403


def test_atomic_failure_immutable_history_and_ordered_restrictive_down(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)
    with (
        pytest.raises(psycopg.errors.ForeignKeyViolation),
        psycopg.connect(scenario.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_model_governance.registry SET revision=2 WHERE id=%s", (first["id"],)
        )
    # With a valid revision present, missing Outbox must independently reject the transaction.
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "UPDATE platform_model_governance.registry SET revision=2 WHERE id=%s", (first["id"],)
        )
        connection.execute(
            "INSERT INTO platform_model_governance.registry_revision "
            "SELECT aggregate_id,2,configuration,digest,actor_id,trace_id,reason,created_at "
            "FROM platform_model_governance.registry_revision WHERE aggregate_id=%s AND revision=1",
            (first["id"],),
        )
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "UPDATE platform_model_governance.registry_revision SET reason='tampered'"
        )
    with pytest.raises(psycopg.Error), psycopg.connect(scenario.dsn) as connection:
        connection.execute((MIGRATION_ROOT / "0048_model_registry.down.sql").read_text())
    assert request(origin, "model-registry/" + first["id"])[1]["revision"] == 1
    with psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "CREATE TABLE public.s6_restrict_test (model_id uuid REFERENCES "
            "platform_model_governance.registry(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            ModelGovernanceMigrationRunner(scenario.dsn).down()
        assert request(origin, "model-registry/" + first["id"])[0] == 200
    finally:
        with psycopg.connect(scenario.dsn) as connection:
            connection.execute("DROP TABLE public.s6_restrict_test")


def test_explicit_delivery_future_only_retry_and_deduplication(
    scenario: Scenario, origin: str
) -> None:
    create(origin)
    journal = PostgresEventJournalRepository(scenario.dsn)

    class Flaky(ModelMetadataConsumer):
        fails = True

        def consume(self, event: EventEnvelope) -> None:
            super().consume(event)
            if self.fails:
                raise RuntimeError("controlled local consumer failure")

    consumer = Flaky(journal)
    now = datetime.now(UTC)
    dispatcher = EventDispatcher(
        PostgresDeliveryRepository(scenario.dsn), (consumer,), clock=lambda: now
    )
    subscription = dispatcher.register(
        consumer=consumer.name,
        version=1,
        stream="model_governance",
        actor_id=scenario.secured.reader_id,
        trace_id=uuid4(),
    )
    create(origin)
    assert dispatcher.scan(subscription.id) == 1
    now = datetime.now(UTC)
    failed = dispatcher.dispatch_one(subscription.id)
    assert failed is not None and failed.state == "retry" and journal.events() == ()
    consumer.fails = False
    now += timedelta(minutes=1)
    result = dispatcher.dispatch_one(subscription.id)
    assert result is not None and result.state == "delivered"
    assert (
        dispatcher.scan(subscription.id) == 0 and dispatcher.dispatch_one(subscription.id) is None
    )
    assert len(journal.events()) == 1


def test_real_api_process_restart_preserves_metadata_and_current_revocation(
    scenario: Scenario,
) -> None:
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    address = _localhost_endpoint(port)
    retained: dict[str, Any] | None = None
    for cycle in range(2):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "test_model_governance_http:restart_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "critical",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            ready = False
            for _ in range(100):
                assert process.poll() is None, "isolated API process exited"
                try:
                    ready = request(address, "model-registry")[0] == 200
                except (OSError, json.JSONDecodeError):
                    # Startup may return an empty 503 before the owned API is listening.
                    pass
                if ready:
                    break
                time.sleep(0.05)
            assert ready
            if cycle == 0:
                retained = create(address)
            else:
                assert retained is not None
                assert request(address, "model-registry/" + retained["id"])[1] == retained
                scenario.grant(())
                assert request(address, "model-registry/" + retained["id"])[0] == 403
        finally:
            process.terminate()
            process.wait(timeout=5)
