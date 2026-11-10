"""CR-PLATFORM-SIMPLIFY-001 3b-1 purpose defaults; fresh isolated PG, synthetic auth only."""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from uuid import uuid4

import psycopg
import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_governance_domain import model
from test_runtime_postgres import runtime_database as runtime_database
from tools.isolated_test_database import owned_mode

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.model_governance.domain import MetadataError
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.model_governance_migrations import (
    ModelGovernanceMigrationRunner,
)
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("S1_TEST_DATABASE_URL") is None and not owned_mode(),
    reason="isolated DB required",
)


@dataclass
class DefaultsScenario:
    dsn: str
    secured: SecuredHttp
    service: ModelGovernanceService

    @property
    def admin(self) -> Subject:
        return Subject(self.secured.admin_id, SubjectKind.HUMAN)

    @property
    def manager(self) -> Subject:
        return Subject(self.secured.reader_id, SubjectKind.HUMAN)


@pytest.fixture
def scenario(agent_database: str, secured: SecuredHttp) -> Iterator[DefaultsScenario]:
    runner = ModelGovernanceMigrationRunner(agent_database)
    runner.up()
    service = ModelGovernanceService(
        PostgresModelGovernanceRepository(agent_database), secured.access
    )
    secured.app.state.model_governance = service
    role = secured.roles.create_role(code="defaults-manager", name="Model defaults manager")
    secured.roles.assign_user(role.id, secured.reader_id)
    rules = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            action,
            "model_registry",
            DecisionEffect.ALLOW,
            environment=environment,
        )
        for environment, actions in (
            ("TEST", ("read", "create", "update", "disable")),
            ("PROD", ("read",)),
        )
        for action in actions
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        rules,
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    try:
        yield DefaultsScenario(agent_database, secured, service)
    finally:
        runner.down()


def registry(scenario: DefaultsScenario, **changes: object):
    configuration = model().model_copy(update=changes)
    return scenario.service.save(
        configuration, "synthetic registry", scenario.manager, uuid4()
    )


def test_defaults_reports_all_four_purposes_unset(scenario: DefaultsScenario) -> None:
    result = scenario.service.defaults(scenario.manager, uuid4())
    assert [item.purpose for item in result.items] == [
        "business_analysis",
        "agent_default",
        "knowledge_embedding",
        "knowledge_rerank",
    ]
    assert all(item.status == "unset" and item.revision == 0 for item in result.items)
    assert [item.type_required for item in result.items] == [
        "Chat",
        "Chat",
        "Embedding",
        "Reranker",
    ]
    assert all(item.registry_id is None and item.model_name is None for item in result.items)


def test_save_default_sets_and_reads_back_with_event(scenario: DefaultsScenario) -> None:
    chat = registry(scenario)
    saved = scenario.service.save_default(
        "business_analysis", chat.id, None, scenario.manager, uuid4()
    )
    assert saved.status == "set" and saved.revision == 1
    assert saved.registry_id == chat.id and saved.model_name == chat.configuration.name
    current = scenario.service.defaults(scenario.manager, uuid4())
    item = next(row for row in current.items if row.purpose == "business_analysis")
    assert item.status == "set" and item.registry_id == chat.id and item.revision == 1
    with psycopg.connect(scenario.dsn) as connection:
        events = connection.execute(
            "SELECT operation,payload->>'aggregate_type' AS aggregate_type "
            "FROM platform_model_governance.outbox WHERE aggregate_type='purpose_default'"
        ).fetchall()
    assert events == [("purpose_default.set", "purpose_default")]
    with psycopg.connect(scenario.dsn) as connection:
        audits = connection.execute(
            "SELECT action,resource_type,decision FROM platform_access.decision_audit "
            "WHERE resource_type='model_registry' AND action='update'"
        ).fetchall()
    assert audits and all(row[2] == "allow" for row in audits)


def test_save_default_revises_and_conflicts(scenario: DefaultsScenario) -> None:
    first, second = registry(scenario), registry(scenario, name="Second")
    scenario.service.save_default("agent_default", first.id, None, scenario.manager, uuid4())
    with pytest.raises(MetadataError, match="metadata_revision_conflict"):
        scenario.service.save_default("agent_default", second.id, 7, scenario.manager, uuid4())
    with pytest.raises(MetadataError, match="metadata_revision_conflict"):
        scenario.service.save_default("agent_default", second.id, None, scenario.manager, uuid4())
    saved = scenario.service.save_default(
        "agent_default", second.id, 1, scenario.manager, uuid4()
    )
    assert saved.revision == 2 and saved.registry_id == second.id
    item = next(
        row
        for row in scenario.service.defaults(scenario.manager, uuid4()).items
        if row.purpose == "agent_default"
    )
    assert item.status == "set" and item.registry_id == second.id and item.revision == 2


def test_save_default_validates_type_and_availability(scenario: DefaultsScenario) -> None:
    chat = registry(scenario)
    embedding = registry(scenario, type="Embedding")
    reranker = registry(scenario, type="Reranker")
    prod = scenario.service.repository.save(
        "registry",
        model().model_copy(update={"environment": "PROD"}),
        scenario.secured.reader_id,
        uuid4(),
        "synthetic prod registry",
    )
    with pytest.raises(MetadataError, match="model_default_type_mismatch"):
        scenario.service.save_default(
            "business_analysis", embedding.id, None, scenario.manager, uuid4()
        )
    with pytest.raises(MetadataError, match="model_default_type_mismatch"):
        scenario.service.save_default(
            "knowledge_embedding", chat.id, None, scenario.manager, uuid4()
        )
    with pytest.raises(MetadataError, match="model_default_type_mismatch"):
        scenario.service.save_default(
            "knowledge_rerank", embedding.id, None, scenario.manager, uuid4()
        )
    with pytest.raises(MetadataError, match="model_default_unavailable"):
        scenario.service.save_default(
            "agent_default", prod.id, None, scenario.manager, uuid4()
        )
    scenario.service.save_default(
        "knowledge_embedding", embedding.id, None, scenario.manager, uuid4()
    )
    scenario.service.save_default(
        "knowledge_rerank", reranker.id, None, scenario.manager, uuid4()
    )
    items = {
        row.purpose: row
        for row in scenario.service.defaults(scenario.manager, uuid4()).items
    }
    assert items["knowledge_embedding"].status == "set"
    assert items["knowledge_rerank"].status == "set"


def test_save_default_rejects_missing_registry(scenario: DefaultsScenario) -> None:
    with pytest.raises(MetadataError, match="metadata_not_found"):
        scenario.service.save_default(
            "business_analysis", uuid4(), None, scenario.manager, uuid4()
        )


def test_disabled_registry_reports_unavailable(scenario: DefaultsScenario) -> None:
    chat = registry(scenario)
    scenario.service.save_default(
        "business_analysis", chat.id, None, scenario.manager, uuid4()
    )
    scenario.service.disable(chat.id, chat.revision, "retire", scenario.manager, uuid4())
    item = next(
        row
        for row in scenario.service.defaults(scenario.manager, uuid4()).items
        if row.purpose == "business_analysis"
    )
    assert item.status == "unavailable" and item.registry_id == chat.id
    with pytest.raises(MetadataError, match="model_default_unavailable"):
        scenario.service.save_default(
            "business_analysis", chat.id, 1, scenario.manager, uuid4()
        )


def test_clear_default_removes_row_and_emits_event(scenario: DefaultsScenario) -> None:
    embedding = registry(scenario, type="Embedding")
    scenario.service.save_default(
        "knowledge_embedding", embedding.id, None, scenario.manager, uuid4()
    )
    cleared = scenario.service.save_default(
        "knowledge_embedding", None, 1, scenario.manager, uuid4()
    )
    assert cleared.status == "unset" and cleared.revision == 0 and cleared.registry_id is None
    item = next(
        row
        for row in scenario.service.defaults(scenario.manager, uuid4()).items
        if row.purpose == "knowledge_embedding"
    )
    assert item.status == "unset" and item.revision == 0
    with psycopg.connect(scenario.dsn) as connection:
        operations = [
            row[0]
            for row in connection.execute(
                "SELECT operation FROM platform_model_governance.outbox "
                "WHERE aggregate_type='purpose_default' ORDER BY revision"
            ).fetchall()
        ]
    assert operations == ["purpose_default.set", "purpose_default.cleared"]
    again = scenario.service.save_default(
        "knowledge_embedding", embedding.id, None, scenario.manager, uuid4()
    )
    assert again.revision == 3


def test_defaults_require_authorization(scenario: DefaultsScenario) -> None:
    with pytest.raises(AccessDeniedError):
        scenario.service.defaults(scenario.admin, uuid4())
    chat = registry(scenario)
    with pytest.raises(AccessDeniedError):
        scenario.service.save_default(
            "business_analysis", chat.id, None, scenario.admin, uuid4()
        )
    with pytest.raises(AccessDeniedError):
        scenario.service.save_default(
            "business_analysis", None, 0, scenario.admin, uuid4()
        )


def test_update_without_read_still_denied_for_ungranted(scenario: DefaultsScenario) -> None:
    chat = registry(scenario)
    outsider = scenario.secured.identities.create_platform_user()
    role = scenario.secured.roles.create_role(code="defaults-reader", name="Read only")
    scenario.secured.roles.assign_user(role.id, outsider.id)
    scenario.secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                "read",
                "model_registry",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        ),
        expected_version=scenario.secured.store.policy_snapshot().version,
        actor_id=scenario.secured.admin_id,
    )
    reader = Subject(outsider.id, SubjectKind.HUMAN)
    assert scenario.service.defaults(reader, uuid4()).items
    with pytest.raises(AccessDeniedError):
        scenario.service.save_default(
            "business_analysis", chat.id, None, reader, uuid4()
        )


def test_http_routes_shape_conflict_and_validation(scenario: DefaultsScenario) -> None:
    status, payload = access_request(
        scenario.secured.app, "GET", "/v1/model-defaults", headers=bearer("reader-token")
    )
    assert status == 200
    assert isinstance(payload, dict) and len(payload["items"]) == 4
    status, payload = access_request(
        scenario.secured.app,
        "GET",
        "/v1/model-defaults",
        headers=bearer("admin-token"),
    )
    assert status == 403
    status, _ = access_request(
        scenario.secured.app,
        "PUT",
        "/v1/model-defaults/not_a_purpose",
        {"registry_id": None, "expected_revision": 0},
        bearer("reader-token"),
    )
    assert status == 422
    chat = registry(scenario)
    status, payload = access_request(
        scenario.secured.app,
        "PUT",
        "/v1/model-defaults/business_analysis",
        {"registry_id": str(chat.id), "expected_revision": 0},
        bearer("reader-token"),
    )
    assert status == 200
    assert payload["status"] == "set" and payload["revision"] == 1
    status, _ = access_request(
        scenario.secured.app,
        "PUT",
        "/v1/model-defaults/business_analysis",
        {"registry_id": None, "expected_revision": 0},
        bearer("reader-token"),
    )
    assert status == 409
    status, payload = access_request(
        scenario.secured.app,
        "PUT",
        "/v1/model-defaults/business_analysis",
        {"registry_id": str(chat.id), "expected_revision": 1},
        bearer("reader-token"),
    )
    assert status == 200 and payload["revision"] == 2
    status, _ = access_request(
        scenario.secured.app,
        "PUT",
        "/v1/model-defaults/business_analysis",
        {"registry_id": None, "expected_revision": 2},
        bearer("reader-token"),
    )
    assert status == 200
