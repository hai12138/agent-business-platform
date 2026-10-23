"""Committed application results with real current Access/Casbin/PG authorization."""
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_schema import BUSINESS, USER, definition
from test_business_policy_write_failures import snapshot

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_commands import CreatePolicy, RevisePolicy, SetPolicyState
from agent_platform_api.persistence.connection import platform_connection

pytestmark = pytest.mark.integration


def create_request(f):
    with psycopg.connect(f.pg.dsn) as c:
        return CreatePolicy(expected_etag=0, idempotency_key=uuid4(), definition=definition(c))


def test_four_commands_commit_original_receipts_and_replays_after_later_heads(secured_policy):  # noqa: F811
    f = secured_policy
    body = create_request(f)
    first = f.service.command("writer", BUSINESS, "create", body)
    target = first.receipt.policy_id
    assert first.receipt.actor_id == USER and first.success_status == 201
    inputs = [("create", body, None, first)]
    for operation, request in (
        ("revise", RevisePolicy(**{**body.model_dump(), "expected_etag": 1,
                                  "idempotency_key": uuid4()})),
        ("enable", SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True)),
        ("disable", SetPolicyState(expected_etag=3, idempotency_key=uuid4(), confirmed=True)),
    ):
        result = f.service.command("writer", BUSINESS, operation, request, target)
        assert result.success_status == 200
        assert result.receipt.head_etag == request.expected_etag + 1
        inputs.append((operation, request, target, result))
    with psycopg.connect(f.pg.dsn) as c:
        before = snapshot(c)
    for operation, request, identity, result in inputs:
        assert f.service.command("writer", BUSINESS, operation, request, identity) == result
        assert f.service.receipt("writer", BUSINESS, request.idempotency_key) == result
        assert f.service.receipt("other", BUSINESS, request.idempotency_key) is None
    with psycopg.connect(f.pg.dsn) as c:
        assert snapshot(c) == before
    with platform_connection(f.pg.dsn), pytest.raises(RuntimeError, match="standalone"):
        f.service.command("writer", BUSINESS, "create", body)


def test_authentication_and_role_read_are_real_prerequisites(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    for token, error in (("invalid", AuthenticationError), ("admin", AccessDeniedError)):
        with pytest.raises(error):
            f.service.command(token, BUSINESS, "create", body)
    replace_grants(f, [p for p in f.grants if p.resource_type != "business_role"])
    with pytest.raises(AccessDeniedError):
        f.service.command("writer", BUSINESS, "create", body)
    assert f.service.receipt("writer", BUSINESS, body.idempotency_key) is None


def test_denied_command_and_receipt_retain_original_security_audit(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    f.service.command("writer", BUSINESS, "create", body)
    replace_grants(f, [p for p in f.grants if p.action != "create"])
    for call in (lambda: f.service.command("admin", BUSINESS, "create", body),
                 lambda: f.service.receipt("writer", BUSINESS, body.idempotency_key)):
        before = len(f.store.list_audits())
        with psycopg.connect(f.pg.dsn) as c:
            policies = snapshot(c)
        with pytest.raises(AccessDeniedError):
            call()
        audits = f.store.list_audits()
        assert len(audits) == before + 1 and audits[-1].decision.value == "deny"
        with psycopg.connect(f.pg.dsn) as c:
            assert snapshot(c) == policies


def test_owner_commit_failure_records_denial_without_policy_success(secured_policy, monkeypatch):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    before, execute = len(f.store.list_audits()), psycopg.Connection.execute
    with psycopg.connect(f.pg.dsn) as c:
        policies = snapshot(c)

    def omit_outbox(c, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(
            "INSERT INTO platform_business_policy.outbox"):
            return execute(c, "SELECT 1")  # Original deferred FK must reject the owner commit.
        return execute(c, query, *args, **kwargs)

    from agent_platform_api.business.policy_write import PolicyWriteError
    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", omit_outbox)
        with pytest.raises(PolicyWriteError, match="^policy_store_unavailable$"):
            f.service.command("writer", BUSINESS, "create", body)
    audits = f.store.list_audits()
    assert len(audits) == before + 1 and audits[-1].decision.value == "deny"
    with psycopg.connect(f.pg.dsn) as c:
        assert snapshot(c) == policies
