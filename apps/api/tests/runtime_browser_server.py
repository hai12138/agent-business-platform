"""S3 isolated browser composition: real Runtime/PG/Flowable, synthetic external OIDC only."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import uvicorn
from access_browser_server import fixture_application, reset_disposable_database
from runtime_fixtures import freeze_human_workflow
from runtime_graph_fixtures import return_timer_blueprint
from test_access_postgres import validated_test_dsn

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.runtime_migrations import RuntimeMigrationRunner
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initialize-disposable-db", action="store_true", required=True)
    parser.add_argument("--frontend-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18083)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    frontend = args.frontend_dir.resolve()
    if not frontend.is_relative_to(root / ".local" / "s3-browser"):
        parser.error("Frontend must be an ignored S3 browser build")
    if not (frontend / "index.html").is_file() or not 1024 <= args.port <= 65535:
        parser.error("Existing build and loopback port required")
    if os.environ.get("FLOWABLE_REST_URL") != "http://127.0.0.1:18090/flowable-rest/service":
        parser.error("Explicit isolated approved Flowable endpoint required")
    if not os.environ.get("FLOWABLE_ADMIN_USER") or not os.environ.get("FLOWABLE_ADMIN_PASSWORD"):
        parser.error("Explicit isolated Flowable credentials required")
    dsn = validated_test_dsn(os.environ.get("S1_TEST_DATABASE_URL", ""))
    runtime_migrations, business_migrations = (
        RuntimeMigrationRunner(dsn),
        BusinessMigrationRunner(dsn),
    )
    runtime_migrations.down()
    business_migrations.down()
    dsn = reset_disposable_database(os.environ.get("S1_TEST_DATABASE_URL", ""))
    business_migrations.up()
    runtime_migrations.up()
    # Retain the existing authentication/S1 composition and create real Runtime services.
    os.environ["PLATFORM_DATABASE_URL"] = dsn
    origin = f"http://127.0.0.1:{args.port}"
    app = fixture_application(dsn, origin, frontend)
    identities = IdentityService(PostgresIdentityRepository(dsn))
    applicant = identities.resolve_identity(issuer=origin + "/synthetic-oidc", subject="admin")
    reviewer = identities.resolve_identity(issuer=origin + "/synthetic-oidc", subject="reader")
    final_id = uuid4()

    def configure(data: dict[str, Any], role: UUID) -> None:
        graph = return_timer_blueprint()
        data["workflow"] = graph["workflow"]
        data["runtime_definition"] = graph["runtime_definition"]
        data["metadata"] = {"name": "浏览器动态业务", "purpose": "真实 TEST 审核、补录和 Timer"}
        field_id = data["fields"][0]["id"]
        data["fields"][0]["required"] = True
        data["ui_fields"][0].update({"label": "核对说明", "section": "业务详情", "editable": True})
        datetime_id = str(uuid4())
        data["fields"].append(
            {
                "id": datetime_id,
                "name": "核对时间",
                "field_type": "datetime",
                "source": {"kind": "PlatformOwned"},
            }
        )
        data["ui_fields"].append(
            {"field_id": datetime_id, "label": "核对时间", "editable": True}
        )
        for node in data["workflow"]["nodes"]:
            if node["id"] in ("review", "supplement"):
                node["role_need"] = "Existing reviewer"
                node["name"] = "审核" if node["id"] == "review" else "申请人补录"
        for task in data["runtime_definition"]["human_tasks"]:
            task["editable_field_ids"] = [field_id, datetime_id]
            if task["node_id"] == "review":
                task["assignment"] = {"mode": "designated", "user_ids": [str(reviewer)]}
        data["statuses"][0]["label"] = "待审核"
        data["statuses"].append(
            {"id": str(final_id), "code": "verified", "label": "核验完成", "terminal": True}
        )
        data["runtime_definition"]["status_mappings"] = [
            {
                "event": "instance.completed",
                "from_id": data["statuses"][0]["id"],
                "to_id": str(final_id),
            }
        ]

    version, role_id = freeze_human_workflow(dsn, applicant, reviewer, configure=configure)
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    roles.assign_user(role_id, reviewer)
    roles.assign_user(role_id, applicant)
    starter = roles.create_role(code="s3_browser_starter", name="Explicit TEST starter")
    roles.assign_user(starter.id, applicant)
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    deployer = platform_roles.create_role(code="s3_browser_deployer", name="Explicit TEST deployer")
    platform_roles.assign_user(deployer.id, applicant)
    access = PostgresAccessRepository(dsn)
    for domain, role, resource, actions in (
        (PermissionDomain.BUSINESS, role_id, "human_task", ("read", "approve", "return", "submit")),
        (PermissionDomain.BUSINESS, role_id, "business_resource", ("read",)),
        (PermissionDomain.BUSINESS, starter.id, "business_resource", ("read", "execute")),
        (PermissionDomain.PLATFORM, deployer.id, "workflow_deployment", ("deploy",)),
    ):
        # Preserve other explicit resource grants on the same role as a new policy revision.
        from dataclasses import replace

        previous = tuple(
            replace(p, id=uuid4()) for p in access.policy_snapshot().policies if p.role_id == role
        )
        access.replace_role_policies(
            domain,
            role,
            (
                *previous,
                *(
                    PermissionPolicy(
                        uuid4(),
                        role,
                        domain,
                        action,
                        resource,
                        DecisionEffect.ALLOW,
                        environment="TEST",
                        business_id=version.business_id
                        if domain is PermissionDomain.BUSINESS
                        else None,
                        business_version_id=version.id
                        if domain is PermissionDomain.BUSINESS
                        else None,
                    )
                    for action in actions
                ),
            ),
            expected_version=access.policy_state()[0],
            actor_id=applicant,
        )
    app.state.runtime_service.deploy(
        version.business_id,
        version.id,
        actor_id=applicant,
        key="browser-explicit-deployment",
        trace_id=uuid4(),
    )
    # The browser harness owns the separately launched worker and stops both exact processes.
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
