"""Immutable audit provenance, fail-closed writes, and outer rollback retention."""

from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from business_policy_runtime_fixtures import runtime_policy  # noqa: F401
from test_business_policy_runtime_postgres import audits, authorize, grant, ready

from agent_platform_api.persistence.business_policy_runtime_migrations import (
    BusinessPolicyRuntimeMigrationRunner,
)
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration


def test_audit_history_rejects_mutation_and_wrong_source(runtime_policy):  # noqa: F811
    f = ready(runtime_policy)
    grant(f)
    authorize(f)
    for statement in (
        "UPDATE platform_business_policy.runtime_audit SET decision=decision",
        "DELETE FROM platform_business_policy.runtime_audit",
        "TRUNCATE platform_business_policy.runtime_audit",
    ):
        with pytest.raises(psycopg.DatabaseError), psycopg.connect(f.pg.dsn) as c:
            c.execute(statement)
    with psycopg.connect(f.pg.dsn, row_factory=psycopg.rows.dict_row) as c:
        value = c.execute("SELECT * FROM platform_business_policy.runtime_audit LIMIT 1").fetchone()
    for field, invalid in (
        ("capability_id", uuid4()),
        ("business_id", uuid4()),
        ("definition_version", 2),
        ("head_etag", 987),
        ("command_id", uuid4()),
    ):
        record = {**value, "id": uuid4(), field: invalid}
        with pytest.raises(psycopg.DatabaseError), psycopg.connect(f.pg.dsn) as c:
            from agent_platform_api.persistence.business_policy_runtime_audit import (
                _COLUMNS,
                _INSERT,
            )

            c.execute(_INSERT, tuple(record[k] for k in _COLUMNS))
    with pytest.raises(psycopg.DatabaseError):
        BusinessPolicyRuntimeMigrationRunner(f.pg.dsn).down()
    assert len(audits(f)) == 1


def test_outer_rollback_retains_captured_allow_without_committing_work(runtime_policy):  # noqa: F811
    f = ready(runtime_policy)
    grant(f)
    with pytest.raises(RuntimeError, match="outer rollback"), platform_connection(f.pg.dsn) as c:
        authorize(f)
        c.execute("CREATE TABLE public.must_roll_back (id integer)")
        raise RuntimeError("outer rollback")
    assert audits(f)[-1][3:] == ("allow", True)
    with psycopg.connect(f.pg.dsn) as c:
        assert c.execute("SELECT to_regclass('public.must_roll_back')").fetchone() == (None,)
    assert authorize(f).allowed
    assert audits(f)[-1][3:] == ("allow", False)


def test_audit_storage_failure_never_returns_authorized(runtime_policy, monkeypatch):  # noqa: F811
    f = ready(runtime_policy)
    grant(f)
    execute = psycopg.Connection.execute

    def fail_audit(c, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(
            "INSERT INTO platform_business_policy.runtime_audit"
        ):
            raise psycopg.OperationalError("synthetic unavailable audit storage")
        return execute(c, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail_audit)
        with pytest.raises(psycopg.OperationalError, match="audit storage"):
            authorize(f)
    assert audits(f) == []
    assert authorize(f).allowed
