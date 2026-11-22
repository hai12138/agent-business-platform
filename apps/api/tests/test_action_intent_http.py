from uuid import uuid4

import pytest
from publication_fixtures import publication_scenario
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_capability_action_intents import action_database as action_database
from test_dispatch_admission import admission_database as admission_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_action_http_requires_verified_human_confirmation_and_never_accepts_evidence(
    action_database: str,
) -> None:
    scenario = publication_scenario(action_database, operation="start")
    authority = scenario.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    app.state.publication_services = scenario.services
    human = scenario.services.testing.queries.human
    deployment = RuntimeService(human.runtime, human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(human.runtime.deployment(deployment.target_id).process_key)
    assert (
        RuntimeDispatcher(human.runtime, engine, human.authorization).dispatch(deployment.id).state
        == "succeeded"
    )
    path = f"/v1/business-capability-publications/candidates/{scenario.candidate.id}/action-tests"
    body = {
        "kind": "start",
        "deployment_id": str(deployment.target_id),
        "idempotency_key": "http",
        "confirmed": True,
        "fields": {},
    }
    headers = bearer("reader-token")
    assert access_request(app, "POST", path, body)[0] == 401
    for bad in (
        {"confirmed": False},
        {"actor_id": str(scenario.subject.id)},
        {"passed": True},
        {"source": "conversation"},
        {"fields": {str(uuid4()): "unmapped"}},
    ):
        assert access_request(app, "POST", path, {**body, **bad}, headers)[0] in (409, 422)
    status, intent = access_request(app, "POST", path, body, headers)
    assert status == 202 and isinstance(intent, dict), intent
    assert intent["actor_id"] == str(scenario.subject.id) and engine.instances == []
    assert access_request(app, "POST", path, body, headers) == (202, intent)
    read_path = f"/v1/business-capability-publications/action-tests/{intent['id']}"
    status, receipt = access_request(app, "GET", read_path, headers=headers)
    assert status == 200 and isinstance(receipt, dict) and receipt["state"] == "pending"
    identities = IdentityService(PostgresIdentityRepository(action_database))
    identities.bind_identity(
        platform_user_id=scenario.other.id, issuer="https://http.example.test", subject="admin"
    )
    assert access_request(app, "GET", read_path, headers=bearer("admin-token"))[0] == 403
    assert "ActionIntent" in app.openapi()["components"]["schemas"]
    assert "StartActionInput" in app.openapi()["components"]["schemas"]


def test_action_request_failures_name_their_reason_code() -> None:
    from agent_platform_api.agent.capability_actions import _action_request_code

    for code in ("action_target_mismatch", "reason_required", "invalid_comment_encoding"):
        assert _action_request_code(ValueError(f"1 validation error: Value error, {code}")) == code
    assert _action_request_code(ValueError("target_user_id none is not valid")) == (
        "invalid_action_request"
    )
