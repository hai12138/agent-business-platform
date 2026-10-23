"""New-command transactions on the original owned PG fixture, never a supplied DSN."""
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from test_business_policy_commands_schema import create, evidence
from test_business_policy_repository import record, store  # noqa: F401 -- owned fixtures
from test_business_policy_schema import (  # noqa: F401 -- owned fixture
    BUSINESS,
    POLICY,
    USER,
    definition,
    target,
)

from agent_platform_api.business.policy_write import PolicyWrite
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration


def command(c, expected=0, **changes):
    values = dict(business_id=BUSINESS, actor_id=USER, authority_version=7, trace_id=uuid4(),
                  idempotency_key=uuid4(), expected_etag=expected, definition=definition(c))
    values.update(changes)
    return PolicyWrite.model_validate(values)


@pytest.fixture
def writes(store, request):  # noqa: F811 -- imported owned fixture
    record(request, store)
    with platform_connection(store.dsn) as c:
        try:
            yield PostgresBusinessPolicyWrites(store.dsn), PostgresBusinessPolicyRepository(
                store.dsn), c
        finally:
            c.rollback()


def test_create_and_identical_revision_are_atomic_and_preserve_history(writes, store):  # noqa: F811
    writer, reader, c = writes
    first = command(c)
    created = writer.create(first)
    identity = created.head.id
    assert (created.head.current_version, created.head.etag, created.head.enabled) == (1, 1, False)
    original = reader.version(BUSINESS, identity, 1)
    updated = command(c, 1)
    revised = writer.revise(identity, updated)
    assert (revised.head.current_version, revised.head.etag, revised.head.enabled) == (2, 2, False)
    assert reader.version(BUSINESS, identity, 1) == original
    assert reader.version(BUSINESS, identity, 2).definition == original.definition
    assert reader.role_dependencies(BUSINESS, identity, 2) == original.definition.any_of_roles
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert c.execute("SELECT r.command_id,r.actor_id,r.business_id,r.policy_id,r.operation,"
        "r.request_digest,r.expected_etag,r.definition_version,r.head_etag,r.enabled,"
        "r.success_status,a.authority_version,a.trace_id FROM platform_business_policy.outbox o "
        "JOIN platform_business_policy.audit a ON a.id=o.id JOIN "
        "platform_business_policy.command_receipts r ON r.command_id=a.id ORDER BY o.sequence"
    ).fetchall() == [
        (created.command_id, USER, BUSINESS, identity, "create", first.digest("create", None),
         0, 1, 1, False, 201, 7, first.trace_id),
        (revised.command_id, USER, BUSINESS, identity, "revise", updated.digest("revise", identity),
         1, 2, 2, False, 200, 7, updated.trace_id)]
    with psycopg.connect(store.dsn) as separate:
        assert separate.execute(
            "SELECT count(*) FROM platform_business_policy.heads").fetchone() == (0,)


def test_revision_preserves_existing_enabled_state_and_independent_etag(writes):
    writer, reader, c = writes
    create(c)
    evidence(c)
    c.execute("UPDATE platform_business_policy.heads SET enabled=true,etag=2 WHERE id=%s",
              (POLICY,))
    evidence(c, "enable", idempotency_key=uuid4())  # Existing-state fixture, no A6 writer.
    value = definition(c)
    value["name"] = "（虚构）修订名称"
    changed = writer.revise(POLICY, command(c, 2, definition=value))
    assert (changed.head.current_version, changed.head.etag, changed.head.enabled) == (2, 3, True)
    assert reader.version(BUSINESS, POLICY, 2).definition.name == value["name"]
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.parametrize("field,value", [(f, v) for f in ("expected_etag", "authority_version")
    for v in (True, 1.0, "1", -1)] + [("actor", str(uuid4()))])
def test_internal_values_reject_coerced_revisions_and_extra_fields(writes, field, value):
    with pytest.raises(ValidationError):
        command(writes[2], **{field: value})


def test_digest_binds_whole_normalized_request_but_not_current_audit_context(writes):
    first = command(writes[2])
    digest = first.digest("create", None)
    assert len(digest) == 64
    changes = [{"expected_etag": 1}, {"idempotency_key": uuid4()}, {"business_id": uuid4()},
               {"definition": {**definition(writes[2]), "name": "（虚构）不同定义"}}]
    for change in changes:
        altered = PolicyWrite.model_validate({**first.model_dump(exclude_none=True), **change})
        assert altered.digest("create", None) != digest
    assert first.digest("revise", POLICY) != digest
    assert first.digest("revise", uuid4()) != first.digest("revise", POLICY)
    audit = first.model_copy(update={"authority_version": 8, "trace_id": uuid4()})
    assert audit.digest("create", None) == digest
