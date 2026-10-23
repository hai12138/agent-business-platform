"""Unknown outcomes only read back; management and revocation use the same security lock."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_schema import BUSINESS
from test_business_policy_state_failures import blocked

from agent_platform_api.authorization.application import Operation
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_write import PolicyWriteError
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("committed", [False, True])
def test_unknown_before_or_after_commit_uses_only_readback(secured_policy, monkeypatch, committed):  # noqa: F811
    f, attempted = secured_policy, []
    body, commit = create_request(f), psycopg.Connection.commit

    def unknown(c):
        if attempted:
            return commit(c)
        attempted.append(True)
        if committed:
            commit(c)
        raise psycopg.OperationalError("synthetic transport outcome unknown")

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "commit", unknown)
        with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
            f.service.command("writer", BUSINESS, "create", body)
    before = facts(f)

    def no_write(*args, **kwargs):
        pytest.fail("unknown recovery attempted a write")

    monkeypatch.setattr(f.service, "command", no_write)
    for _ in range(3):
        result = f.service.receipt("writer", BUSINESS, body.idempotency_key)
        assert (result is not None) is committed
        assert f.service.receipt("writer", BUSINESS, uuid4()) is None
        if result is not None:
            with f.access.authenticated("writer"):
                f.access.require(Operation("read", "business_policy_management", BUSINESS))
                reader = PostgresBusinessPolicyRepository(f.pg.dsn)
                head = reader.head(BUSINESS, result.receipt.policy_id)
                version = reader.version(BUSINESS, head.id, result.receipt.definition_version)
                assert head.etag == result.receipt.head_etag == 1 and not head.enabled
                assert version.definition == body.definition
    assert facts(f) == before and attempted == [True]
    replace_grants(f, [])
    with pytest.raises(AccessDeniedError):
        f.service.receipt("writer", BUSINESS, body.idempotency_key)
    assert facts(f) == before  # Denied readback remains unresolved, never permission expansion.


@pytest.mark.parametrize("revoke_first", [True, False])
def test_both_security_lock_orders_for_command_and_current_revocation(
    secured_policy, monkeypatch, revoke_first  # noqa: F811
):
    f, futures = secured_policy, []
    body = create_request(f)
    grants = [p for p in f.grants if p.action != "create"]
    with ThreadPoolExecutor(max_workers=1) as pool:
        if revoke_first:
            with platform_connection(f.pg.dsn) as owner:
                replace_grants(f, grants)
                future = pool.submit(f.service.command, "writer", BUSINESS, "create", body)
                blocked(f.pg.dsn, owner.info.backend_pid)
                assert not future.done()
            with pytest.raises(AccessDeniedError):
                future.result(timeout=10)
        else:
            find = f.service._receipts.find

            def after_auth(*args):
                if not futures:
                    with platform_connection(f.pg.dsn) as owner:
                        futures.append(pool.submit(replace_grants, f, grants))
                        blocked(f.pg.dsn, owner.info.backend_pid)
                        assert not futures[0].done()
                return find(*args)

            monkeypatch.setattr(f.service._receipts, "find", after_auth)
            assert f.service.command("writer", BUSINESS, "create", body).success_status == 201
            futures[0].result(timeout=10)
    before = facts(f)
    with pytest.raises(AccessDeniedError):
        f.service.command("writer", BUSINESS, "create", body)
    assert facts(f) == before
