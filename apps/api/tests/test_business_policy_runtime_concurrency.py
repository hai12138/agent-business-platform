"""Real PostgreSQL latch orders every current-authority mutation with policy admission."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from business_policy_runtime_fixtures import runtime_policy  # noqa: F401
from test_business_policy_runtime_postgres import authorize, grant, ready
from test_business_policy_schema import ROLE, USER

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import DecisionEffect, PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_commands import SetPolicyState
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration


def wait_for_waiter(dsn):
    import time

    import psycopg

    deadline = time.monotonic() + 5
    with psycopg.connect(dsn, autocommit=True) as connection:
        while time.monotonic() < deadline:
            if connection.execute(
                "SELECT EXISTS (SELECT FROM pg_stat_activity WHERE datname=current_database() "
                "AND cardinality(pg_blocking_pids(pid))>0 AND wait_event_type='Lock')"
            ).fetchone()[0]:
                return
            time.sleep(0.02)
    raise AssertionError("Revocation never reached the real PostgreSQL latch")


def revoke(f, mutation):
    if mutation == "policy":
        f.service.command(
            "writer",
            f.business,
            "disable",
            SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True),
            f.policy,
        )
    elif mutation == "user":
        f.identities.set_platform_user_status(USER, LifecycleStatus.DISABLED)
    elif mutation == "identity":
        f.identities.unbind_identity(f.bindings["writer"].id)
    elif mutation == "role":
        f.roles.set_role_status(ROLE, RoleStatus.DISABLED)
    elif mutation == "assignment":
        f.roles.revoke_assignment(ROLE, f.role_assignment.id)
    elif mutation == "deny":
        grant(f, effect=DecisionEffect.DENY)
    else:
        f.store.replace_role_policies(
            PermissionDomain.BUSINESS,
            ROLE,
            (),
            expected_version=f.store.policy_snapshot().version,
            actor_id=f.admin.id,
        )


@pytest.mark.parametrize(
    "mutation", ["policy", "user", "identity", "role", "assignment", "grant", "deny"]
)
@pytest.mark.parametrize("first", ["revoke", "admit"])
def test_both_orders_of_current_authority_latch(runtime_policy, mutation, first):  # noqa: F811
    f = ready(runtime_policy)
    grant(f)
    entered, release, second_started = Event(), Event(), Event()
    effects = []
    dsn = f.pg.dsn
    # A login-binding revocation governs the next authenticated request, not the
    # lifetime of an already stored stable Platform User. Keep that boundary explicit.
    denied = AuthenticationError if mutation == "identity" else AccessDeniedError

    def current_admission():
        if mutation == "identity":
            with f.access.authenticated("writer") as actor:
                assert actor == f.subject
                return authorize(f)
        return authorize(f)

    def admission():
        with platform_connection(f.pg.dsn):
            current_admission()
            if first == "admit":
                entered.set()
                assert release.wait(10)
            effects.append("admitted")

    def revocation():
        # The service itself owns the policy command transaction; holding the latch in
        # a separate connection lets us prove the second operation is queued in PG.
        if first == "revoke":
            revoke(f, mutation)
            entered.set()
            assert release.wait(10)
        else:
            second_started.set()
            revoke(f, mutation)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(admission if first == "admit" else revocation)
        assert entered.wait(10)
        b = pool.submit(revocation if first == "admit" else admission)
        try:
            if first == "admit":
                assert second_started.wait(10)
                wait_for_waiter(dsn)
                # A future cannot finish while the real DB security latch is held.
                from concurrent.futures import TimeoutError

                with pytest.raises(TimeoutError):
                    b.result(timeout=0.2)
            else:
                with pytest.raises(denied):
                    b.result(timeout=10)
        finally:
            release.set()
        a.result(timeout=10)
        if first == "admit":
            b.result(timeout=10)
    assert effects == (["admitted"] if first == "admit" else [])
    with pytest.raises(denied):
        current_admission()
