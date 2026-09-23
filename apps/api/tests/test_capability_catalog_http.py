import json
from dataclasses import replace
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest
from capability_fixtures import query_contract
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_current_authority import authority_database as authority_database
from test_capability_governed_testing import contract_test_database as contract_test_database
from test_capability_http_provider import controlled_http_source as controlled_http_source
from test_capability_runtime import capability_runtime_database as capability_runtime_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.capability.contracts import ProviderReference, ValueSchema
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.capability.testing import ContractTesting
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("kind", ["Query", "Event"])
def test_catalog_http_only_publishes_current_durable_worker_test_evidence(
    secured: SecuredHttp,
    contract_test_database: str,
    controlled_http_source: str,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    dsn = contract_test_database
    sources = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = sources.create_source(
        name="Test source",
        kind="event" if kind == "Event" else "rest",
        actor_id=secured.admin_id,
        trace_id=uuid4(),
    )
    from agent_platform_api.integrations.configuration import CallbackBinding

    binding: RestBinding | CallbackBinding = RestBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        origin=controlled_http_source,
        path="/inventory",
        approved_addresses=("127.0.0.1",),
    )
    credential = uuid4()
    if kind == "Event":
        machine = secured.identities.create_service_identity(name="Candidate event source")
        binding = CallbackBinding(
            id=uuid4(),
            revision=1,
            source_id=source.id,
            environment="TEST",
            service_identity_id=machine.id,
            signing_credential_ref=credential,
        )
    monkeypatch.setenv("S4_HTTP_TEST_EVENT_SECRET", "disposable-http-candidate-test-only")
    sources.bind(binding, actor_id=secured.admin_id, trace_id=uuid4())
    egress = PostgresEgressRepository(dsn)
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(source.id,),
            classifications=("Internal",),
        ),
        expected=None,
        actor_id=secured.admin_id,
        trace_id=uuid4(),
    )
    from agent_platform_api.main import create_app

    monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
    monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
    monkeypatch.setenv(
        "PLATFORM_INTEGRATION_SETTINGS",
        json.dumps(
            {
                "credentials": [
                    {
                        "id": str(credential),
                        "environment": "TEST",
                        "kind": "callback_secret",
                        "variable": "S4_HTTP_TEST_EVENT_SECRET",
                    }
                ],
                "network_permits": [
                    {
                        "source_id": str(source.id),
                        "environment": "TEST",
                        "host": "127.0.0.1",
                        "port": urlsplit(controlled_http_source).port,
                        "addresses": ["127.0.0.1"],
                    }
                ],
            }
        ),
    )
    secured = replace(secured, app=create_app(access_application=secured.access))
    testing = secured.app.state.capability_testing
    assert isinstance(testing, ContractTesting)
    headers = bearer("reader-token")
    payload = {"name": "Inventory", "kind": kind, "source_id": str(source.id)}
    path = "/v1/enterprise-capabilities"
    assert access_request(secured.app, "POST", path, payload, headers)[0] == 403
    role = secured.roles.create_role(code="capability-manager", name="Capability manager")
    secured.roles.assign_user(role.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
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
                ("data_source", ("read",)),
                (
                    "enterprise_capability",
                    ("create", "read", "update", "review", "test", "publish"),
                ),
            )
            for action in actions
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, detected = access_request(secured.app, "POST", path, payload, headers)
    assert status == 201 and isinstance(detected, dict), detected
    assert detected["state"] == "Detected"
    path += "/" + detected["id"] + "/versions/1"
    assert access_request(secured.app, "GET", path, headers=headers)[0] == 200
    contract = query_contract(source.id).model_copy(
        update={
            "provider": ProviderReference(source_id=source.id, binding_id=binding.id, revision=1),
            "output_schema": ValueSchema(
                type="object",
                properties={"available": ValueSchema(type="integer")},
                required=("available",),
            ),
        }
    )
    if kind == "Event":
        from agent_platform_api.capability.contracts import EventContract

        contract = contract.model_copy(
            update={
                "kind": "Event",
                "side_effect": "external_event",
                "intent": "async",
                "authorization_action": "subscribe",
                "event": EventContract(name="inventory.updated"),
            }
        )
    status, configured = access_request(
        secured.app,
        "PUT",
        path + "/contract",
        {
            "expected_revision": 1,
            "contract": contract.model_dump(mode="json"),
        },
        headers,
    )
    assert status == 200 and isinstance(configured, dict), configured
    status, reviewed = access_request(
        secured.app, "POST", path + "/review", {"expected_revision": 2}, headers
    )
    assert status == 200 and isinstance(reviewed, dict), reviewed
    assert (
        access_request(secured.app, "POST", path + "/publish", {"expected_revision": 3}, headers)[0]
        == 409
    )
    request_id = str(uuid4())
    status, queued = access_request(
        secured.app, "POST", path + "/tests", {"request_id": request_id, "input": {}}, headers
    )
    assert status == 202 and isinstance(queued, dict), queued
    assert queued["state"] == "queued" and queued["actor"]["id"] == str(secured.reader_id)
    run_id = UUID(queued["id"])
    from agent_platform_api.capability.worker import CapabilityTestWorker
    from agent_platform_api.persistence.capability_test_repository import (
        PostgresCapabilityTestRepository,
    )

    if kind == "Event":
        assert CapabilityTestWorker(testing, PostgresCapabilityTestRepository(dsn)).run_once() == ()
    assert testing.repository.get(run_id).state == "queued"
    # Provider I/O occurs only after HTTP intent committed and its S1 transaction ended.
    test_path = "/v1/capability-tests/" + str(run_id)
    if kind == "Event":
        import hashlib
        import hmac
        from datetime import UTC, datetime

        specimen = {
            "purpose": "contract_test",
            "test_run_id": str(run_id),
            "event_id": str(uuid4()),
            "capability": queued["capability"],
            "provider": contract.provider.model_dump(mode="json"),
            "environment": "TEST",
            "name": "inventory.updated",
            "output": {"available": 7},
        }
        timestamp = str(int(datetime.now(UTC).timestamp()))
        signature = hmac.new(
            b"disposable-http-candidate-test-only",
            timestamp.encode() + b"." + json.dumps(specimen).encode(),
            hashlib.sha256,
        ).hexdigest()
        status, event_test = access_request(
            secured.app,
            "POST",
            test_path + "/event",
            specimen,
            [
                *headers,
                (b"x-event-timestamp", timestamp.encode()),
                (b"x-event-signature", signature.encode()),
            ],
        )
        assert status == 200 and isinstance(event_test, dict), event_test
        assert event_test["state"] == "passed"
    else:
        from agent_platform_api.capability.worker import CapabilityTestWorker
        from agent_platform_api.persistence.capability_test_repository import (
            PostgresCapabilityTestRepository,
        )

        worker = CapabilityTestWorker(testing, PostgresCapabilityTestRepository(dsn))
        (completed,) = worker.run_once()
        assert completed.id == run_id and completed.state == "passed"
        assert worker.run_once() == ()
        from agent_platform_api.capability.worker import main

        assert main([]) == 0
    assert access_request(secured.app, "GET", test_path, headers=headers)[0] == 200
    status, attached = access_request(secured.app, "POST", test_path + "/attach", {}, headers)
    assert status == 200 and isinstance(attached, dict), attached
    status, published = access_request(
        secured.app, "POST", path + "/publish", {"expected_revision": attached["revision"]}, headers
    )
    assert status == 200 and isinstance(published, dict), published
    assert published["state"] == "Published"
    assert (
        access_request(
            secured.app,
            "PUT",
            path + "/contract",
            {
                "expected_revision": published["revision"],
                "contract": contract.model_dump(mode="json"),
            },
            headers,
        )[0]
        == 409
    )
    assert access_request(secured.app, "POST", test_path + "/dispatch", {}, headers)[0] == 403
