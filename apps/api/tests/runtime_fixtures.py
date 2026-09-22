"""Synthetic workflow construction through public authoring and real platform role boundaries."""

from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.proposals import Interview, SetMetadata
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService


def freeze_human_workflow(
    dsn: str,
    applicant_id: UUID,
    reviewer_id: UUID,
    *,
    configure: Callable[[dict[str, Any], UUID], None] | None = None,
) -> tuple[BusinessVersion, UUID]:
    data = runtime_blueprint_payload()
    data["workflow"]["nodes"][-1]["role_need"] = "Existing reviewer"
    data["runtime_definition"]["human_tasks"][0]["assignment"]["user_ids"] = [str(reviewer_id)]
    role = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
        code="reviewer-" + uuid4().hex, name="Existing reviewer"
    )
    if configure is not None:
        configure(data, role.id)
    catalog = PostgresModelingResourceCatalog(dsn)
    modeling = ModelingService(PostgresBusinessRepository(dsn), catalog=catalog)
    business = modeling.create(
        Blueprint.model_validate(data), actor_id=applicant_id, trace_id=uuid4()
    )
    proposal = modeling.propose(
        business.id,
        1,
        Interview(
            statement="Analyze declared role need",
            operations=(SetMetadata(value=business.blueprint.metadata),),
        ),
        actor_id=applicant_id,
        trace_id=uuid4(),
    )
    confirmed = modeling.confirm(
        business.id, proposal.id, 1, actor_id=applicant_id, trace_id=uuid4()
    )
    role_resource = catalog.get(ResourceKind.ROLE, role.id)
    assert role_resource is not None
    bound = confirmed
    for requirement in confirmed.blueprint.requirements:
        assert requirement.kind is ResourceKind.ROLE
        bound = modeling.bind(
            business.id,
            bound.revision,
            requirement.id,
            role.id,
            role_resource.version,
            actor_id=applicant_id,
            trace_id=uuid4(),
        )
    return modeling.freeze(
        business.id, bound.revision, actor_id=applicant_id, trace_id=uuid4()
    ), role.id
