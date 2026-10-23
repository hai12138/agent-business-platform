"""Read original receipts from real owned PG; no public endpoint or authorization claim."""
from datetime import timedelta
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from test_business_policy_schema import BUSINESS, USER
from test_business_policy_state import state_access, state_command, state_db  # noqa: F401
from test_business_policy_write_failures import snapshot
from test_business_policy_writes import command

from agent_platform_api.business.policy_commands import CreatePolicy, RevisePolicy, SetPolicyState
from agent_platform_api.business.policy_repository import PolicyReadUnavailable
from agent_platform_api.persistence.business_policy_receipts import PostgresBusinessPolicyReceipts
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites

pytestmark = pytest.mark.integration


def test_original_four_operations_and_actor_parent_key_partition(state_access, state_db):  # noqa:F811
    state, c = state_access
    writer, reader = PostgresBusinessPolicyWrites(state_db.dsn), PostgresBusinessPolicyReceipts(
        state_db.dsn)
    create, revise = command(c), command(c, 1)
    created = writer.create(create)
    identity = created.head.id
    revised = writer.revise(identity, revise)
    enable, disable = state_command(c, 2), state_command(c, 3)
    enabled, disabled = state.enable(identity, enable), state.disable(identity, disable)
    before = snapshot(c)
    for op, value, result in zip(("create", "revise", "enable", "disable"),
        (create, revise, enable, disable), (created, revised, enabled, disabled), strict=True):
        found = reader.find(USER, BUSINESS, value.idempotency_key)
        assert found.command_id == result.command_id
        assert found.success_status == (201 if op == "create" else 200)
        receipt = found.receipt
        assert (receipt.operation, receipt.policy_id, receipt.business_id, receipt.actor_id) == (
            op, identity, BUSINESS, USER)
        assert (receipt.definition_version, receipt.head_etag, receipt.enabled) == (
            result.head.current_version, result.head.etag, result.head.enabled)
        assert receipt.applied_at.utcoffset() == timedelta(0)
        assert receipt.idempotency_key == value.idempotency_key
        assert found == reader.find(USER, BUSINESS, value.idempotency_key)
        for actor, business, key in [(uuid4(), BUSINESS, value.idempotency_key),
            (USER, uuid4(), value.idempotency_key), (USER, BUSINESS, uuid4())]:
            assert reader.find(actor, business, key) is None
        with pytest.raises(ValidationError):
            receipt.enabled = True
    assert snapshot(c) == before
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.parametrize("kind,field,value", [(CreatePolicy, "expected_etag", v)
    for v in (True, "0", 0.0, 1)] + [(RevisePolicy, "expected_etag", v)
    for v in (0, True, "1", 1.0)] + [(SetPolicyState, "confirmed", v)
    for v in (False, 1, "true", None)] + [(CreatePolicy, "actor_id", uuid4()),
    (RevisePolicy, "authority_version", 1), (SetPolicyState, "definition", {})])
def test_closed_requests_reject_attribution_coercion_and_unconfirmed(
    state_access, kind, field, value  # noqa: F811
):
    payload = {"expected_etag": 0 if kind is CreatePolicy else 1, "idempotency_key": uuid4()}
    payload.update({"confirmed": True} if kind is SetPolicyState else {
        "definition": command(state_access[1]).definition})
    with pytest.raises(ValidationError):
        kind.model_validate({**payload, field: value})


def test_sql_unavailable_never_looks_like_missing_receipt(state_access, state_db, monkeypatch):  # noqa:F811
    execute = psycopg.Connection.execute

    def fail(connection, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith("SELECT * FROM platform_business_policy"):
            return execute(connection, "SELECT 1/0")
        return execute(connection, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail)
        with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
            PostgresBusinessPolicyReceipts(state_db.dsn).find(USER, BUSINESS, uuid4())
    assert state_access[1].execute("SELECT 1").fetchone() == (1,)
