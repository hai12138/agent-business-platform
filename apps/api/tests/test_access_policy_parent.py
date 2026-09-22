from typing import cast
from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("requested_kind", ["platform", "business"])
@pytest.mark.parametrize("parent", ["cross_catalog", "unknown"])
@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_authenticated_policy_set_rejects_wrong_catalog_or_unknown_parent_without_mutation(
    secured: SecuredHttp, requested_kind: str, parent: str, method: str
) -> None:
    actual_kind = "business" if requested_kind == "platform" else "platform"
    actual_domain = PermissionDomain(actual_kind)
    status, body = access_request(
        secured.app,
        "POST",
        f"/v1/{actual_kind}-roles",
        {"code": "catalog-parent", "name": "Catalog parent"},
        bearer("admin-token"),
    )
    assert status == 201
    actual_id = UUID(cast(str, cast(dict[str, object], body)["id"]))
    rule = PermissionPolicy(
        uuid4(),
        actual_id,
        actual_domain,
        "read",
        "business_resource" if actual_domain is PermissionDomain.BUSINESS else "platform_user",
        DecisionEffect.ALLOW,
        business_id=uuid4() if actual_domain is PermissionDomain.BUSINESS else None,
        business_version_id=uuid4() if actual_domain is PermissionDomain.BUSINESS else None,
    )
    secured.store.replace_role_policies(
        actual_domain, actual_id, (rule,), expected_version=1, actor_id=secured.admin_id
    )
    target_id = actual_id if parent == "cross_catalog" else uuid4()
    before = secured.store.policy_snapshot()
    history = secured.store.policy_history(actual_domain, actual_id)
    rejected_history = secured.store.policy_history(PermissionDomain(requested_kind), target_id)
    events = secured.store.list_events()

    status, denied = access_request(
        secured.app,
        method,
        f"/v1/access/role-policies/{requested_kind}/{target_id}",
        {"expected_version": before.version, "policies": []} if method == "PUT" else None,
        bearer("admin-token"),
    )

    assert status == 403
    assert cast(dict[str, object], denied)["decision"] == "deny"
    assert secured.store.policy_snapshot() == before
    assert secured.store.policy_history(actual_domain, actual_id) == history == (rule,)
    assert (
        secured.store.policy_history(PermissionDomain(requested_kind), target_id)
        == rejected_history
        == ()
    )
    assert secured.store.list_events() == events
