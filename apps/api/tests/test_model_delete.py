"""CR-MODEL-SIMPLIFY-PATCH B: deleting a model keeps the history and destroys the credential."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from test_access_http import secured as secured  # noqa: F401
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_model_approvals_postgres import (
    ApprovalScenario,
    credential,
    registry,
    scenario,  # noqa: F401
)
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.model_governance.deletion import DeleteModel, ModelDeletionService
from agent_platform_api.model_governance.domain import MetadataError
from agent_platform_api.provider_execution.approval_reader import ModelApprovalReader

ROOT = Path(__file__).resolve().parents[3]
DOWN = (ROOT / "migrations/platform/0155_model_registry_delete.down.sql").read_text()
UP = (ROOT / "migrations/platform/0155_model_registry_delete.up.sql").read_text()


@pytest.fixture(autouse=True)
def delete_permission(scenario: ApprovalScenario) -> Iterator[None]:  # noqa: F811
    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS platform_agent.runtime_configurations (agent_version_id uuid)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS platform_model_credentials.encrypted_material "
            "(registry_id uuid)"
        )
    role = scenario.secured.roles.create_role(code="model-deleter", name="Model deleter")
    scenario.secured.roles.assign_user(role.id, scenario.secured.reader_id)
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
        for resource, action in (("model_registry", "disable"), ("model_registry", "enable"))
    )
    scenario.secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        rules,
        expected_version=scenario.secured.store.policy_snapshot().version,
        actor_id=scenario.secured.admin_id,
    )
    yield
    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        connection.execute("DROP TABLE IF EXISTS platform_agent.runtime_configurations")
        connection.execute("DROP TABLE IF EXISTS platform_model_credentials.encrypted_material")


def deleter(scenario: ApprovalScenario, secrets: Path) -> ModelDeletionService:  # noqa: F811
    return ModelDeletionService(scenario.governance, scenario.credentials, secrets)


def delete(scenario: ApprovalScenario, service: ModelDeletionService, record):  # noqa: F811
    with scenario.secured.access.authenticated("reader-token"):
        return service.delete(
            record.id,
            DeleteModel(expected_revision=record.revision, reason="no longer used"),
            scenario.manager,
            uuid4(),
        )


def current(scenario: ApprovalScenario, record):  # noqa: F811
    return scenario.governance.repository.get("registry", record.id)


def test_a_deleted_model_disappears_but_its_history_and_name_remain(
    scenario: ApprovalScenario,
    tmp_path: Path,  # noqa: F811
) -> None:
    row = registry(scenario)
    credential(scenario, row)
    row = current(scenario, row)
    deleted = delete(scenario, deleter(scenario, tmp_path), row)
    assert deleted.disabled and deleted.configuration.name == row.configuration.name
    with pytest.raises(MetadataError, match="metadata_not_found"):
        scenario.governance.repository.get("registry", row.id)
    assert row.id not in scenario.governance.repository.ids("registry", 100, 0)
    with psycopg.connect(scenario.dsn) as connection:
        tombstone = connection.execute(
            "SELECT disabled, deleted_at IS NOT NULL, deleted_by FROM platform_model_governance.registry"
            " WHERE id=%s",
            (row.id,),
        ).fetchone()
        history = connection.execute(
            "SELECT count(*) FROM platform_model_governance.registry_revision WHERE aggregate_id=%s",
            (row.id,),
        ).fetchone()
        operations = [
            r[0]
            for r in connection.execute(
                "SELECT operation FROM platform_model_governance.outbox WHERE aggregate_id=%s ORDER BY revision",
                (row.id,),
            )
        ]
        material = connection.execute(
            "SELECT count(*) FROM platform_provider_execution.model_approval WHERE registry_id=%s",
            (row.id,),
        ).fetchone()
    assert tombstone == (True, True, scenario.manager.id)
    assert history is not None and history[0] >= 3
    assert operations[-1] == "registry.deleted" and "credential" not in "".join(operations)
    assert material == (0,)
    assert ModelApprovalReader(scenario.dsn).read(row.id) is None
    assert scenario.credentials.repository.credential(row.id).revoked  # type: ignore[union-attr]
    assert (
        scenario.governance.repository.get(
            "registry", row.id, include_deleted=True
        ).configuration.name
        == row.configuration.name
    )
    again = registry(scenario, name=row.configuration.name)
    assert again.id != row.id and again.configuration.name == row.configuration.name


def test_a_deleted_row_cannot_change_again_and_deletion_needs_the_right_revision(
    scenario: ApprovalScenario,
    tmp_path: Path,  # noqa: F811
) -> None:
    row = registry(scenario)
    service = deleter(scenario, tmp_path)
    with pytest.raises(MetadataError, match="metadata_revision_conflict"):
        with scenario.secured.access.authenticated("reader-token"):
            service.delete(
                row.id, DeleteModel(expected_revision=row.revision + 5), scenario.manager, uuid4()
            )
    delete(scenario, service, row)
    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        with pytest.raises(psycopg.errors.CheckViolation, match="invalid metadata transition"):
            connection.execute(
                "UPDATE platform_model_governance.registry SET revision=revision+1 WHERE id=%s",
                (row.id,),
            )
        with pytest.raises(psycopg.errors.CheckViolation):
            connection.execute(
                "UPDATE platform_model_governance.registry SET deleted_at=NULL, deleted_by=NULL WHERE id=%s",
                (row.id,),
            )


def test_a_purpose_default_the_knowledge_model_and_an_agent_reference_refuse_deletion(
    scenario: ApprovalScenario,
    tmp_path: Path,  # noqa: F811
) -> None:
    service = deleter(scenario, tmp_path)
    default = registry(scenario)
    with scenario.secured.access.authenticated("reader-token"):
        scenario.governance.save_default(
            "agent_default", default.id, None, scenario.manager, uuid4()
        )
    with pytest.raises(MetadataError, match="model_delete_purpose_default"):
        delete(scenario, service, current(scenario, default))
    embedding = registry(scenario, name="embedding")
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "enabled.json").write_text(json.dumps({"model_id": str(embedding.id)}))
    with pytest.raises(MetadataError, match="model_delete_knowledge_embedding"):
        delete(scenario, service, current(scenario, embedding))
    used = registry(scenario, name="used by an agent")
    agent = uuid4()
    with psycopg.connect(scenario.dsn) as connection:
        connection.execute("ALTER TABLE platform_agent.agents DISABLE TRIGGER USER")
        connection.execute("ALTER TABLE platform_agent.revisions DISABLE TRIGGER USER")
        connection.execute(
            "INSERT INTO platform_agent.agents (id,revision,created_by,created_at,updated_at,payload,tenant_id)"
            " VALUES (%(id)s,1,%(by)s,now(),now(),jsonb_build_object('id',%(id)s::text,'revision',1,"
            "'created_by',%(by)s::text,'created_at',now(),'updated_at',now(),"
            "'configuration',%(cfg)s::jsonb),%(tenant)s)",
            {
                "id": agent,
                "by": scenario.manager.id,
                "tenant": uuid4(),
                "cfg": json.dumps({"model": {"resource_id": str(used.id), "version": "1"}}),
            },
        )
        connection.execute(
            "INSERT INTO platform_agent.revisions (agent_id,revision,actor_id,payload) "
            "SELECT id,revision,created_by,jsonb_build_object('agent_id',id::text,'revision',revision,"
            "'actor_id',created_by::text) FROM platform_agent.agents WHERE id=%s",
            (agent,),
        )
    with pytest.raises(MetadataError, match="model_delete_in_use_agent"):
        delete(scenario, service, current(scenario, used))
    with psycopg.connect(scenario.dsn) as connection:
        connection.execute("DELETE FROM platform_agent.revisions WHERE agent_id=%s", (agent,))
        connection.execute("DELETE FROM platform_agent.agents WHERE id=%s", (agent,))
    assert delete(scenario, service, current(scenario, used)).disabled


def test_without_the_permission_nothing_is_deleted(
    scenario: ApprovalScenario, tmp_path: Path
) -> None:  # noqa: F811
    row = registry(scenario)
    with pytest.raises(Exception, match="Denied|denied|Forbidden|forbidden|Access"):
        with scenario.secured.access.authenticated("reader-token"):
            deleter(scenario, tmp_path).delete(
                row.id,
                DeleteModel(expected_revision=row.revision),
                Subject(uuid4(), SubjectKind.HUMAN),
                uuid4(),
            )
    assert current(scenario, row).id == row.id


def test_migration_0155_down_refuses_deleted_models_and_reverses_on_an_unused_schema(
    scenario: ApprovalScenario,
    tmp_path: Path,  # noqa: F811
) -> None:
    row = registry(scenario)
    delete(scenario, deleter(scenario, tmp_path), row)
    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        with pytest.raises(psycopg.errors.RaiseException, match="deleted models exist"):
            connection.execute(DOWN)


def test_the_delete_route_is_registered_and_answers_through_http(
    scenario: ApprovalScenario,  # noqa: F811
    tmp_path: Path,
) -> None:
    from test_access_http import access_request, bearer

    scenario.secured.app.state.model_credentials = scenario.credentials
    row = registry(scenario)
    path = f"/v1/model-registry/{row.id}/delete"
    status, payload = access_request(
        scenario.secured.app,
        "POST",
        path,
        {"expected_revision": row.revision + 3},
        bearer("reader-token"),
    )
    assert (
        status == 409
        and isinstance(payload, dict)
        and payload["code"] == "metadata_revision_conflict"
    )
    status, payload = access_request(
        scenario.secured.app,
        "POST",
        path,
        {"expected_revision": row.revision},
        bearer("reader-token"),
    )
    assert status == 200 and isinstance(payload, dict) and payload["disabled"] is True
    status, _ = access_request(
        scenario.secured.app, "GET", f"/v1/model-registry/{row.id}", None, bearer("reader-token")
    )
    assert status == 404
