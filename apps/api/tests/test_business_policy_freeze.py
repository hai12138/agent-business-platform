"""Real API/PG freeze, exact transitive dependencies and stale Draft refusal."""

from uuid import UUID, uuid4

import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from business_policy_runtime_fixtures import (  # noqa: F401
    call,
    confirm_capability,
    freeze,
    runtime_policy,
)
from test_business_policy_application import create_request
from test_business_policy_schema import ROLE

from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.business.policy_resolution import BusinessPolicyResolution
from agent_platform_api.business.version import snapshot_hash

pytestmark = pytest.mark.integration


def test_formal_freeze_retains_transitive_dependencies_and_old_version(runtime_policy):  # noqa: F811
    f = runtime_policy
    confirm_capability(f)
    result = freeze(f)
    version = f.model.version(f.business, UUID(result["id"]))
    deps = version.dependencies
    assert any(d.resource_id == f.policy and d.version == "1" for d in deps)
    assert any(d.resource_id == ROLE and "/permission/roles/" in d.path for d in deps)
    assert snapshot_hash(version.model_dump(mode="json")) == version.integrity_hash
    reader = BusinessPolicyResolution(f.pg.dsn)
    reader.frozen(version)
    f.service.command(
        "writer",
        f.business,
        "revise",
        RevisePolicy(
            expected_etag=2, idempotency_key=uuid4(), definition=create_request(f).definition
        ),
        f.policy,
    )
    reader.frozen(version)
    assert f.model.version(f.business, version.id) == version
    call(f, "/versions", dict(expected_revision=f.model.get(f.business).revision), 422)
    f.pg.restart()
    assert f.model.version(f.business, version.id) == version
    reader.frozen(version)


def test_disabled_policy_does_not_freeze_or_upgrade(runtime_policy):  # noqa: F811
    f = runtime_policy
    confirm_capability(f)
    f.service.command(
        "writer",
        f.business,
        "disable",
        SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True),
        f.policy,
    )
    call(f, "/versions", dict(expected_revision=f.model.get(f.business).revision), 422)
    assert f.model.versions(f.business) == ()
