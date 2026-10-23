"""Real owned PG reads; malformed projection probes never disable database guards."""
import json
from uuid import uuid4

import psycopg
import pytest
from psycopg.rows import dict_row
from test_business_policy_commands_schema import UP, create, evidence
from test_business_policy_migrations import prerequisites, synthetic_policy
from test_business_policy_schema import (  # noqa: F401 -- imported owned fixture
    BUSINESS,
    OTHER,
    POLICY,
    ROLE,
    append,
    definition,
    target,
)
from tools.analyst_owned_postgres import owned_postgres

from agent_platform_api.business.policy_repository import (
    PolicyReadRepository,
    PolicyReadUnavailable,
)
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.business_policy_migrations import BusinessPolicyMigrationRunner
from agent_platform_api.persistence.business_policy_repository import (
    _SELECT,
    PostgresBusinessPolicyRepository,
    _decode,
)
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration


def record(request, pg):
    request.node.user_properties.append(("owned_postgres", json.dumps({
        "id": pg.container_id, "port": pg.port, "volume": pg.volume, "image": pg.image_id})))


@pytest.fixture(scope="module")
def store(target):  # noqa: F811 -- pytest imports owned fixture
    with psycopg.connect(target.dsn) as c:
        c.execute(UP.read_text())
    return target


@pytest.fixture
def access(store, request):
    record(request, store)
    with platform_connection(store.dsn) as c:
        try:
            yield PostgresBusinessPolicyRepository(store.dsn), c
        finally:
            c.rollback()


def test_borrowed_transaction_parent_isolation_and_read_only(access, store):
    repo, c = access
    create(c)
    evidence(c)
    tables = ("heads", "versions", "role_dependencies", "command_receipts", "audit", "outbox")
    before = [c.execute(f"TABLE platform_business_policy.{t}").fetchall()
              for t in tables]
    assert repo.head(BUSINESS, POLICY).enabled is False
    assert repo.version(BUSINESS, POLICY, 1).definition.name == "（虚构）读取策略"
    assert repo.role_dependencies(BUSINESS, POLICY, 1)[0].resource_id == ROLE
    for parent, policy in ((OTHER, POLICY), (uuid4(), POLICY), (BUSINESS, uuid4())):
        assert repo.head(parent, policy) is None
        assert repo.version(parent, policy, 1) is None
        assert repo.role_dependencies(parent, policy, 1) is None
    for absent in (2, 10**30):
        assert repo.version(BUSINESS, POLICY, absent) is None
        assert repo.role_dependencies(BUSINESS, POLICY, absent) is None
    assert before == [c.execute(f"TABLE platform_business_policy.{t}").fetchall()
                      for t in tables]
    with psycopg.connect(store.dsn) as other:
        assert other.execute(
            "SELECT count(*) FROM platform_business_policy.heads").fetchone() == (0,)
    c.rollback()  # The read repository did not commit its caller's transaction.
    assert repo.head(BUSINESS, POLICY) is None


@pytest.mark.parametrize("number", [0, -1, True, 1.0, "1", "latest", None])
def test_exact_version_never_coerces_or_substitutes_current(access, number):
    repo, _ = access
    for read in (repo.version, repo.role_dependencies):
        with pytest.raises(ValueError, match="^policy_version_invalid$"):
            read(BUSINESS, POLICY, number)


@pytest.mark.parametrize("fault", ["missing-name", "normalized-name", "unknown-field", "action"])
def test_invalid_stored_definition_is_unavailable_without_rewriting_it(access, fault):
    repo, c = access
    value = definition(c)
    if fault == "missing-name":
        value.pop("name")
    elif fault == "normalized-name":
        value["name"] = "  （虚构）名称  "
    else:
        value["unexpected" if fault == "unknown-field" else "action"] = "unsupported"
    c.execute("INSERT INTO platform_business_policy.heads(id,business_id) VALUES (%s,%s)",
              (POLICY, BUSINESS))
    append(c, value=value)
    evidence(c)
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")
    for read in (lambda: repo.head(BUSINESS, POLICY), lambda: repo.version(BUSINESS, POLICY, 1),
                 lambda: repo.role_dependencies(BUSINESS, POLICY, 1)):
        with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
            read()
    assert c.execute(
        "SELECT definition FROM platform_business_policy.versions").fetchone() == (value,)


@pytest.mark.parametrize("fault", ["missing", "wrong-id", "wrong-version", "duplicate"])
def test_synthetic_inconsistent_dependency_projection_fails_closed(access, fault):
    repo, c = access
    create(c)
    evidence(c)
    with c.cursor(row_factory=dict_row) as cursor:
        row = cursor.execute(_SELECT, (1, BUSINESS, POLICY)).fetchone()
    if fault == "missing":
        row["dependencies"] = []
    elif fault == "duplicate":
        row["dependencies"] *= 2
    else:
        row["dependencies"][0]["resource_id" if fault == "wrong-id" else "version"] = str(uuid4())
    with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
        _decode(row)  # Fault injection after real SELECT, no trigger/constraint changes.
    assert len(repo.role_dependencies(BUSINESS, POLICY, 1)) == 1


def test_committed_history_hash_and_roles_survive_revision_disable_and_reopen(request):
    with owned_postgres() as pg:
        record(request, pg)
        prerequisites(pg)
        BusinessPolicyMigrationRunner(pg.dsn).up()
        with psycopg.connect(pg.dsn) as c:
            synthetic_policy(c)
        repo: PolicyReadRepository = PostgresBusinessPolicyRepository(pg.dsn)
        original = repo.version(BUSINESS, POLICY, 1)
        roles = repo.role_dependencies(BUSINESS, POLICY, 1)
        digest = snapshot_hash(original.model_dump(mode="json", exclude_none=True))
        with psycopg.connect(pg.dsn) as c:
            value = definition(c)
            value["name"] = "（虚构）第二版策略"
            append(c, 2, value=value)
            c.execute("UPDATE platform_business_policy.heads SET current_version=2,etag=2")
            evidence(c, "revise", idempotency_key=uuid4())
            for operation, enabled, etag in (("enable", True, 3), ("disable", False, 4)):
                c.execute("UPDATE platform_business_policy.heads SET enabled=%s,etag=%s",
                          (enabled, etag))
                evidence(c, operation, idempotency_key=uuid4())
            c.execute("UPDATE platform_role.business_roles "
                      "SET status='disabled',updated_at=clock_timestamp()")
        reopened = PostgresBusinessPolicyRepository(pg.dsn)
        head = reopened.head(BUSINESS, POLICY)
        assert (head.current_version, head.etag, head.enabled) == (2, 4, False)
        assert reopened.version(BUSINESS, POLICY, 2).definition.name == "（虚构）第二版策略"
        assert reopened.version(BUSINESS, POLICY, 1) == original
        assert reopened.role_dependencies(BUSINESS, POLICY, 1) == roles
        assert snapshot_hash(reopened.version(BUSINESS, POLICY, 1).model_dump(
            mode="json", exclude_none=True)) == digest


def test_missing_schema_is_not_an_empty_success(request):
    with owned_postgres() as pg:
        record(request, pg)
        repo = PostgresBusinessPolicyRepository(pg.dsn)
        for read in (lambda: repo.head(BUSINESS, POLICY), lambda: repo.version(BUSINESS, POLICY, 1),
                     lambda: repo.role_dependencies(BUSINESS, POLICY, 1)):
            with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
                read()
