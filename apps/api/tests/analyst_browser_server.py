"""Isolated Analyst browser composition.

Real platform PostgreSQL and formal API, synthetic loopback OIDC, and the existing
test_adapter model. Model language quality remains NOT_VALIDATED.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path
from uuid import UUID, uuid4

import uvicorn
from access_browser_server import fixture_application, reset_disposable_database
from test_access_postgres import validated_test_dsn
from test_analyst_resources import RoleWorkflowModel

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import AnalystResponse, Questions
from agent_platform_api.analyst.model import AnalystGenerationContext
from agent_platform_api.analyst.worker import AnalystGenerationWorker
from agent_platform_api.authorization.catalog import MODELING_ACTIONS
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.analyst_migrations import AnalystMigrationRunner
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

ROLE_NAME = "Existing reviewer"


class BrowserAnalystModel:
    """Closed test adapter. Question and proposal markers are not language acceptance."""

    def __init__(self, reviewer_id: UUID, role_name: str) -> None:
        self._delegate = RoleWorkflowModel(reviewer_id, role_name)

    def analyze(self, context: AnalystGenerationContext) -> AnalystResponse:
        if "提问" in context.message.text and "提案" not in context.message.text:
            return Questions(questions=("请说明申请必须包含哪些信息？",))
        return self._delegate.analyze(context)


def _down_modeling(dsn: str) -> None:
    analyst = AnalystMigrationRunner(dsn)
    business = BusinessMigrationRunner(dsn)
    if analyst.is_applied():
        analyst.down()
    if business.is_applied():
        business.down()


def _prepare(raw_dsn: str) -> str:
    _down_modeling(validated_test_dsn(raw_dsn))
    pinned = reset_disposable_database(raw_dsn)
    BusinessMigrationRunner(pinned).up()
    AnalystMigrationRunner(pinned).up()
    return pinned


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--initialize-disposable-db", action="store_true")
    action.add_argument("--cleanup-disposable-db", action="store_true")
    parser.add_argument("--frontend-dir", type=Path)
    parser.add_argument("--port", type=int, default=18083)
    args = parser.parse_args()
    raw_dsn = os.environ.get("S1_TEST_DATABASE_URL", "")
    if args.cleanup_disposable_db:
        _down_modeling(validated_test_dsn(raw_dsn))
        return
    root = Path(__file__).resolve().parents[3]
    frontend = args.frontend_dir.resolve() if args.frontend_dir else root
    if not frontend.is_relative_to(root / ".local"):
        parser.error("Frontend must be an ignored local browser build")
    if not (frontend / "index.html").is_file() or not 1024 <= args.port <= 65535:
        parser.error("Existing build and loopback port required")
    dsn = _prepare(raw_dsn)
    origin = f"http://127.0.0.1:{args.port}"
    app = fixture_application(dsn, origin, frontend)
    identities = IdentityService(PostgresIdentityRepository(dsn))
    admin = identities.resolve_identity(issuer=origin + "/synthetic-oidc", subject="admin")
    author = identities.resolve_identity(issuer=origin + "/synthetic-oidc", subject="reader")
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    role = roles.create_role(code="s5_browser_author", name="S5 explicit modeling author")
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
        code="s5_browser_reviewer",
        name=ROLE_NAME,
    )
    modeling = ModelingService(
        PostgresBusinessRepository(dsn),
        catalog=PostgresModelingResourceCatalog(dsn),
    )
    app.state.modeling_service = modeling
    analyst = AnalystApplication(
        ModelingApplication(app.state.access_application, modeling),
        PostgresAnalystRepository(dsn),
    )
    app.state.analyst_application = analyst
    authority = app.state.access_application
    worker = AnalystGenerationWorker(
        analyst.service,
        authority.repository,
        authority.directory,
        authority.authorization,
        BrowserAnalystModel(admin, ROLE_NAME),
        environment=authority.environment,
    )

    def poll() -> None:
        while True:
            try:
                worker.run_once()
            except Exception as error:
                print(f"analyst-worker {type(error).__name__}", file=sys.stderr)
            threading.Event().wait(0.2)

    threading.Thread(target=poll, name="analyst-test-adapter", daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
