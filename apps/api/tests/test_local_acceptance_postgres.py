"""Fresh synthetic DB on the already authorized ARM test server; no manual realm or Keycloak."""

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_access_postgres import DSN, validated_test_dsn
from tools.local_acceptance import initialize_identity, migrate
from tools.local_acceptance.identity_admin import HUMANS
from tools.local_acceptance.test_initialization import AdminDouble, approval
from tools.local_acceptance.test_security import profile

from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
from agent_platform_api.persistence.access_repository import PostgresAccessRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated ARM DB required"),
]


def test_full_snapshot_is_atomic_and_two_humans_do_not_share_bootstrap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    assert DSN is not None
    base = validated_test_dsn(DSN)
    name = "manual_prep_" + uuid4().hex[:12]
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(name)))
    fields = conninfo_to_dict(base)
    fields["dbname"] = name
    dsn = make_conninfo(**{key: str(value) for key, value in fields.items() if value is not None})

    def test_target(value: str, _profile: Any, _environment: Any) -> None:
        assert value == dsn  # production target guard has separate pure negative coverage

    monkeypatch.setattr(migrate, "validate_database", test_target)
    monkeypatch.setattr(initialize_identity, "validate_database", test_target)
    plan = migrate.migration_plan()
    with monkeypatch.context() as fault:
        fault.setattr(
            migrate, "migration_plan", lambda: (*plan, ("synthetic-failure", "SELECT 1/0"))
        )
        with pytest.raises(psycopg.errors.DivisionByZero):
            migrate.apply(dsn, profile(), approval("initialize_local_platform_schema"))
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT to_regclass('platform_identity.platform_users')"
        ).fetchone() == (None,)

    migrate.apply(dsn, profile(), approval("initialize_local_platform_schema"))
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE "
            "table_schema='platform_model_credentials' AND table_name='connection_test' "
            "AND column_name LIKE 'provider_%' ORDER BY 1"
        ).fetchall() == [("provider_admission_id",), ("provider_completion_id",)]
        assert connection.execute(
            "SELECT 1 FROM pg_trigger WHERE tgname='connection_test_binding_source' "
            "AND tgrelid='platform_provider_execution.claim'::regclass"
        ).fetchone() == (1,)
    with pytest.raises(ValueError, match="fresh_platform_schema_required"):
        migrate.apply(dsn, profile(), approval("initialize_local_platform_schema"))
    identity = AdminDouble()
    identities = initialize_identity.initialize(
        dsn, profile(), approval("bind_local_humans_and_bootstrap_admin"), identity
    )
    assert set(identities) == set(HUMANS) and len(set(identities.values())) == 2
    access = PostgresAccessRepository(dsn)
    snapshot = access.policy_snapshot()
    assert len(snapshot.policies) == len(ADMIN_ACTIONS) == 46
    assert {(p.resource_type, p.action) for p in snapshot.policies} == {
        (a.resource_type, a.action) for a in ADMIN_ACTIONS
    }
    with psycopg.connect(dsn) as connection:
        assignments = connection.execute(
            "SELECT platform_user_id FROM platform_role.platform_role_assignments"
        ).fetchall()
        assert assignments == [(identities[HUMANS[0]],)]
        assert connection.execute(
            "SELECT count(*) FROM platform_identity.identity_bindings"
        ).fetchone() == (2,)
    with pytest.raises(ValueError, match="fresh_identity_state_required"):
        initialize_identity.initialize(
            dsn, profile(), approval("bind_local_humans_and_bootstrap_admin"), identity
        )
    assert access.policy_snapshot() == snapshot
    # Retain this synthetic target as evidence; no DROP/cleanup or old database mutation.
    # Each invocation owns its evidence directory; no dependency on a private old run.
    output = tmp_path / f"{name}-evidence.json"
    output.write_text(
        json.dumps(
            {
                "database": name,
                "migrations": len(plan),
                "humans": 2,
                "admin_actions": 46,
                "tester_grants": 0,
                "status": "PASS",
            },
            indent=2,
        )
    )
    assert json.loads(output.read_text()) == {
        "database": name,
        "migrations": len(plan),
        "humans": 2,
        "admin_actions": 46,
        "tester_grants": 0,
        "status": "PASS",
    }
