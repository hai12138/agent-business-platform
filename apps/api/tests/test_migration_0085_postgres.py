"""Migration 0085 on a database whose installation_super_admin was materialised by the app."""

from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from test_access_postgres import DSN
from test_default_admin import ISSUER, Keycloak

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authentication import AuthenticatedExternalIdentity
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.default_admin import DefaultAdminInitializer
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.installation_admin import InstallationAdminRepository
from agent_platform_api.persistence.installation_admin_migrations import (
    InstallationAdminMigrationRunner,
)
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]
ROOT = Path(__file__).parents[3] / "migrations/platform"
UP = (ROOT / "0085_runtime_test_instance_terminate.up.sql").read_text()
DOWN = (ROOT / "0085_runtime_test_instance_terminate.down.sql").read_text()
IGNORED = {"id", "valid_from_version", "valid_until_version"}


@pytest.fixture
def fresh():
    assert DSN
    name = "abp5e_" + uuid4().hex
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn = psycopg.conninfo.make_conninfo(DSN, dbname=name)
    try:
        yield dsn
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def columns(c) -> list[str]:
    return [
        row[0]
        for row in c.execute(
            "SELECT column_name FROM information_schema.columns WHERE "
            "table_schema='platform_access' AND table_name='policy_revisions' "
            "ORDER BY ordinal_position"
        )
    ]


def test_grant_copies_every_column_adds_terminate_and_survives_up_down_up(fresh):
    dsn = fresh
    for runner in (
        MigrationRunner,
        OrganizationMigrationRunner,
        RoleMigrationRunner,
        AccessMigrationRunner,
        InstallationAdminMigrationRunner,
    ):
        runner(dsn).up()
    state = DefaultAdminInitializer(InstallationAdminRepository(dsn), Keycloak()).initialize(
        issuer=ISSUER, realm="deployment", environment="TEST"
    )
    other = IdentityService(PostgresIdentityRepository(dsn)).create_platform_user()
    IdentityService(PostgresIdentityRepository(dsn)).bind_identity(
        platform_user_id=other.id, issuer=ISSUER, subject="other"
    )

    class Verifier:
        def verify(self, token):
            return AuthenticatedExternalIdentity(
                ISSUER, state.external_subject if token == "admin" else "other"
            )

    app = AccessApplication(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        Verifier(),
        AuthorizationService(
            CasbinAuthorizationEngine(), platform_access_mode=PlatformAccessMode.ENFORCED
        ),
        environment="TEST",
    )
    authority = AgentAuthorization(app.repository, app.directory, app.authorization)
    admin_subject = Subject(state.platform_user_id, SubjectKind.HUMAN)
    other_subject = Subject(other.id, SubjectKind.HUMAN)

    def terminate(subject):
        return authority.require_platform(
            subject, "runtime_test_instance", "terminate", uuid4(), uuid4()
        )

    with psycopg.connect(dsn, autocommit=True) as c:
        # Simulate an admin role materialised before 5e.
        c.execute(
            "UPDATE platform_access.policy_revisions SET valid_until_version="
            "(SELECT policy_version + 1 FROM platform_access.state) "
            "WHERE resource_type='runtime_test_instance'"
        )
        c.execute("UPDATE platform_access.state SET policy_version=policy_version + 1")
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_runtime")
        c.execute(
            "CREATE TABLE platform_runtime.commands (kind text, CONSTRAINT commands_kind_check "
            "CHECK (kind IN ('deploy','start','task')))"
        )
        cols = columns(c)
        role = c.execute(
            "SELECT id FROM platform_role.platform_roles WHERE code='installation_super_admin'"
        ).fetchone()[0]
        compared = [x for x in cols if x not in IGNORED]

        def rows(clause: str):
            query = sql.SQL(
                "SELECT {} FROM platform_access.policy_revisions WHERE platform_role_id=%s AND "
            ).format(sql.SQL(",").join(map(sql.Identifier, compared))) + sql.SQL(clause)
            return sorted(map(repr, c.execute(query, (role,)).fetchall()))

        before_rows = rows("valid_until_version IS NULL")
        assert before_rows
        sample = c.execute(
            "SELECT action,resource_type FROM platform_access.policy_revisions WHERE "
            "platform_role_id=%s AND valid_until_version IS NULL ORDER BY resource_type,action",
            (role,),
        ).fetchall()

        for _ in range(2):
            start = c.execute("SELECT policy_version FROM platform_access.state").fetchone()[0]
            outbox = c.execute("SELECT count(*) FROM platform_access.outbox").fetchone()[0]
            c.execute(UP)
            assert c.execute("SELECT policy_version FROM platform_access.state").fetchone() == (
                start + 1,
            )
            assert c.execute("SELECT count(*) FROM platform_access.outbox").fetchone() == (
                outbox + 1,
            )
            assert (
                rows("valid_until_version IS NULL AND resource_type<>'runtime_test_instance'")
                == before_rows
            )
            granted = c.execute(
                "SELECT environment,data_scope,effect,domain FROM platform_access.policy_revisions "
                "WHERE platform_role_id=%s AND resource_type='runtime_test_instance' AND "
                "action='terminate' AND valid_until_version IS NULL",
                (role,),
            ).fetchall()
            envs = {
                r[0]
                for r in c.execute(
                    "SELECT DISTINCT environment FROM platform_access.policy_revisions WHERE "
                    "platform_role_id=%s AND valid_until_version IS NULL",
                    (role,),
                )
            }
            assert {g[0] for g in granted} == envs and len(granted) == len(envs)
            assert all(g[1:] == ("all", "allow", "platform") for g in granted)
            assert c.execute(
                "SELECT count(*) FROM platform_access.policy_revisions WHERE "
                "platform_role_id=%s AND valid_until_version=%s",
                (role, start + 1),
            ).fetchone()[0] == len(sample)
            terminate(admin_subject)
            assert app.execute("admin", Operation("create", "model_registry"), lambda: "ok") == "ok"
            with pytest.raises(AccessDeniedError):
                terminate(other_subject)
            c.execute(DOWN)
            assert c.execute("SELECT policy_version FROM platform_access.state").fetchone() == (
                start + 2,
            )
            with pytest.raises(AccessDeniedError):
                terminate(other_subject)
        c.execute(UP)
        terminate(admin_subject)
