"""State changes on a fresh owned full-schema PG; no running database or HTTP grant."""
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from test_business_policy_migrations import synthetic_policy
from test_business_policy_repository import record
from test_business_policy_schema import BUSINESS, POLICY, ROLE
from test_business_policy_write_failures import snapshot
from test_business_policy_writes import command
from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.business.policy_state import PolicyStateWrite
from agent_platform_api.business.policy_write import PolicyWriteError
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_state import PostgresBusinessPolicyState
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def state_db():
    with owned_postgres() as pg:
        with psycopg.connect(pg.dsn) as c:
            for _, statement in migration_plan():
                c.execute(statement)
            synthetic_policy(c)
        yield pg


@pytest.fixture
def state_access(state_db, request):
    record(request, state_db)
    with platform_connection(state_db.dsn) as c:
        try:
            yield PostgresBusinessPolicyState(state_db.dsn), c
        finally:
            c.rollback()


def state_command(c, expected=1, **changes):
    fields = {**command(c, expected).model_dump(exclude={"definition"}), "confirmed": True}
    return PolicyStateWrite.model_validate({**fields, **changes})


def test_all_versions_share_state_and_duplicate_returns_original_result(state_access, state_db):
    state, c = state_access
    PostgresBusinessPolicyWrites(state_db.dsn).revise(POLICY, command(c, 1))
    before = snapshot(c)[1:3]
    enabled_command = state_command(c, 2)
    enabled = state.enable(POLICY, enabled_command)
    assert (enabled.head.current_version, enabled.head.etag, enabled.head.enabled) == (2, 3, True)
    disabled_command = state_command(c, 3)
    disabled = state.disable(POLICY, disabled_command)
    assert (disabled.head.current_version, disabled.head.etag, disabled.head.enabled) == (
        2, 4, False)
    after = snapshot(c)
    assert state.enable(POLICY, enabled_command) == enabled
    assert state.disable(POLICY, disabled_command) == disabled
    assert snapshot(c) == after and after[1:3] == before
    reader = PostgresBusinessPolicyRepository(state_db.dsn)
    for version in (1, 2):
        assert reader.version(BUSINESS, POLICY, version) is not None
        assert reader.head(BUSINESS, POLICY).enabled is False
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")
    assert c.execute("SELECT operation,definition_version,head_etag,success_status FROM "
        "platform_business_policy.command_receipts WHERE operation IN ('enable','disable') "
        "ORDER BY head_etag").fetchall() == [("enable", 2, 3, 200), ("disable", 2, 4, 200)]


def test_disable_closes_invalid_role_but_new_enable_revalidates(state_access):
    state, c = state_access
    original = state_command(c)
    enabled = state.enable(POLICY, original)
    c.execute("UPDATE platform_role.business_roles SET status='disabled' WHERE id=%s", (ROLE,))
    state.disable(POLICY, state_command(c, 2))
    before = snapshot(c)
    with pytest.raises(PolicyWriteError, match="^policy_dependency_unavailable$"):
        state.enable(POLICY, state_command(c, 3))
    assert state.enable(POLICY, original) == enabled  # Stored result, never re-enables the head.
    assert snapshot(c) == before


@pytest.mark.parametrize("field,value", [("confirmed", v) for v in (False, 1, "true", None)] +
                         [("expected_etag", v) for v in (0, True, 1.0, "1")] +
                         [("definition", {}), ("actor", uuid4())])
def test_state_command_is_closed_and_requires_strict_confirmation(state_access, field, value):
    with pytest.raises(ValidationError):
        state_command(state_access[1], **{field: value})


@pytest.mark.parametrize("case", ["already-disabled", "already-enabled", "old-etag", "changed-etag",
                                  "changed-operation", "changed-target"])
def test_state_preconditions_and_changed_key_binding_do_not_write(state_access, case):
    state, c = state_access
    value = state_command(c)
    if case == "already-disabled":
        call, error = lambda: state.disable(POLICY, value), "policy_state_conflict"
    else:
        state.enable(POLICY, value)
        if case == "already-enabled":
            call, error = lambda: state.enable(POLICY, state_command(c, 2)), "policy_state_conflict"
        elif case == "old-etag":
            call, error = lambda: state.disable(POLICY, state_command(c)), "policy_etag_conflict"
        else:
            error = "policy_idempotency_conflict"
            target = uuid4() if case == "changed-target" else POLICY
            changed = (value.model_copy(update={"expected_etag": 2})
                       if case == "changed-etag" else value)
            call = (lambda: state.disable(POLICY, value)) if case == "changed-operation" else (
                lambda: state.enable(target, changed))
    before = snapshot(c)
    with pytest.raises(PolicyWriteError, match="^" + error + "$"):
        call()
    assert snapshot(c) == before
