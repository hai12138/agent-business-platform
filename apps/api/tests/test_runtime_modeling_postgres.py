from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_explicit_v2_revision_preserves_v1_frozen_snapshot(modeling_database: str) -> None:
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    service = ModelingService(PostgresBusinessRepository(modeling_database))
    created = service.create(structurally_ready_blueprint(), actor_id=actor.id, trace_id=uuid4())
    legacy = service.freeze(created.id, 1, actor_id=actor.id, trace_id=uuid4())
    payload = legacy.blueprint.model_dump(mode="json")
    payload.update(
        schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []}
    )
    with pytest.raises(ModelingError, match="workflow_revision_reused"):
        service.save(
            created.id, 1, Blueprint.model_validate(payload), actor_id=actor.id, trace_id=uuid4()
        )
    payload["workflow"]["revision"] = 2
    updated = service.save(
        created.id, 1, Blueprint.model_validate(payload), actor_id=actor.id, trace_id=uuid4()
    )
    candidate = service.freeze(created.id, 2, actor_id=actor.id, trace_id=uuid4())
    assert candidate.id != legacy.id
    assert candidate.blueprint.schema_version == "2"
    assert updated.draft_id == created.draft_id
    assert service.version(created.id, legacy.id).model_dump_json() == legacy.model_dump_json()
    assert [revision.blueprint.schema_version for revision in service.history(created.id)] == [
        "1",
        "2",
    ]
    assert service.version(created.id, candidate.id) == candidate
