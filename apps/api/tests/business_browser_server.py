"""Isolated S2 browser composition: real platform PostgreSQL/API, synthetic external OIDC only."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from uuid import uuid4

import uvicorn
from access_browser_server import fixture_application, reset_disposable_database
from test_access_postgres import validated_test_dsn

from agent_platform_api.authorization.catalog import MODELING_ACTIONS
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--initialize-disposable-db", action="store_true")
    action.add_argument("--cleanup-disposable-db", action="store_true")
    parser.add_argument("--frontend-dir", type=Path)
    parser.add_argument("--port", type=int, default=18082)
    args = parser.parse_args()
    dsn = validated_test_dsn(os.environ.get("S1_TEST_DATABASE_URL", ""))
    runner = BusinessMigrationRunner(dsn)
    if args.cleanup_disposable_db:
        runner.down()
        return
    root = Path(__file__).resolve().parents[3]
    frontend = args.frontend_dir.resolve() if args.frontend_dir else root
    if not frontend.is_relative_to(root / ".local" / "s2-browser"):
        parser.error("Frontend must be an ignored S2 browser build")
    if not (frontend / "index.html").is_file() or not 1024 <= args.port <= 65535:
        parser.error("Existing build and loopback port required")
    runner.down()
    dsn = reset_disposable_database(os.environ.get("S1_TEST_DATABASE_URL", ""))
    runner.up()
    origin = f"http://127.0.0.1:{args.port}"
    app = fixture_application(dsn, origin, frontend)
    identities = IdentityService(PostgresIdentityRepository(dsn))
    admin = identities.resolve_identity(issuer=origin + "/synthetic-oidc", subject="admin")
    author = identities.resolve_identity(issuer=origin + "/synthetic-oidc", subject="reader")
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="s2_browser_author", name="S2 explicit modeling author")
    roles.assign_user(role.id, author)
    access = PostgresAccessRepository(dsn)
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action.action,
                action.resource_type,
                DecisionEffect.ALLOW,
            )
            for action in MODELING_ACTIONS
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=admin,
    )
    BusinessRoleService(PostgresBusinessRoleRepository(dsn)).create_role(
        code="s2_browser_reviewer",
        name="S2 existing reviewer",
    )
    app.state.modeling_service = ModelingService(
        PostgresBusinessRepository(dsn),
        catalog=PostgresModelingResourceCatalog(dsn),
    )
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
