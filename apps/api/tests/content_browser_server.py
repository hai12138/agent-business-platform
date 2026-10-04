"""Explicit test-only IdP, real API and newly owned PG. Never a deployment entry."""

import json
import os
from dataclasses import replace
from inspect import unwrap
from uuid import uuid4

import uvicorn
from test_access_http import secured
from test_access_postgres import database, validated_test_dsn
from test_content_http import scenario

from agent_platform_api.authorization.domain import PermissionDomain


def main() -> None:
    if os.environ.get("CONTENT_TEST_OWNER") != "contentclose-20261004":
        raise ValueError("explicit owned fixture required")
    validated_test_dsn(os.environ["S1_TEST_DATABASE_URL"])
    fixture = unwrap(database)()
    dsn = next(fixture)
    content = None
    try:
        # Only the verified new resource may be initialized. No real credentials loaded.
        os.environ["PLATFORM_DATABASE_URL"] = dsn
        security = unwrap(secured)(dsn)
        content = unwrap(scenario)(dsn, security)
        value = next(content)
        value.grant(value.rules)
        # Independently granted read-only fixture survives creation-role revocation.
        role = security.roles.create_role(
            code="content-readonly-fixture", name="Explicit content read-only fixture"
        )
        security.roles.assign_user(role.id, security.reader_id)
        security.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(replace(rule, id=uuid4(), role_id=role.id)
                  for rule in value.rules if rule.action == "read"),
            expected_version=security.store.policy_snapshot().version,
            actor_id=security.admin_id,
        )
        print(
            json.dumps({"boundary": "REAL_PG_HTTP_SYNTHETIC_EXTERNAL_IDP", "port": 18876}),
            flush=True,
        )
        uvicorn.run(security.app, host="0.0.0.0", port=18876, log_level="critical")
    finally:
        if content is not None:
            content.close()
        fixture.close()


if __name__ == "__main__":
    main()
