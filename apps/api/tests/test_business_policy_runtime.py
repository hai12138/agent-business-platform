"""Runtime constraint intersections and unsupported consumers retain frozen boundaries."""

from dataclasses import replace
from uuid import uuid4

import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from business_policy_runtime_fixtures import runtime_policy  # noqa: F401
from test_business_policy_runtime_postgres import authorize, grant, ready

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.policy_authoring import BusinessPolicyAuthoring


@pytest.mark.integration
def test_runtime_rejects_wrong_subject_business_role_scope_and_forged_version(runtime_policy):  # noqa: F811
    f = ready(runtime_policy)
    grant(f)
    assert authorize(f).allowed
    for actor in (
        Subject(f.subject.id, SubjectKind.SERVICE),
        Subject(f.other.id, SubjectKind.HUMAN),
    ):
        with pytest.raises(AccessDeniedError):
            f.authority.require(actor, f.capability, f.resource, uuid4())
    # Cross-version live grants never turn into a grant for the pinned version.
    from agent_platform_api.authorization.domain import PermissionDomain

    f.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        f.live_grant.role_id,
        (replace(f.live_grant, id=uuid4(), business_version_id=uuid4()),),
        expected_version=f.store.policy_snapshot().version,
        actor_id=f.admin.id,
    )
    with pytest.raises(AccessDeniedError):
        authorize(f)
    grant(f)
    with pytest.raises(ModelingError):
        f.guard.policies.frozen(f.version.model_copy(update={"dependencies": ()}))
    with pytest.raises(ModelingError):
        f.guard.policies.frozen(f.version.model_copy(update={"integrity_hash": "0" * 64}))
    assert f.model.version(f.business, f.version.id) == f.version


@pytest.mark.parametrize("position", ["top", "node"])
def test_unsupported_policy_positions_do_not_acquire_execution_support(position):
    from business_fixtures import structurally_ready_blueprint

    data = {
        **structurally_ready_blueprint().model_dump(mode="json"),
        "schema_version": "4",
        "runtime_definition": {},
    }
    before = Blueprint.model_validate(data)
    ref = dict(resource_id=str(uuid4()), version="1")
    if position == "top":
        data["permission_policies"] = [ref]
    else:
        data["workflow"]["nodes"][0]["permission_policy"] = ref
    after = Blueprint.model_validate(data)
    with pytest.raises(ModelingError, match="unsupported_policy_consumer"):
        BusinessPolicyAuthoring.positions(None, before, after)
