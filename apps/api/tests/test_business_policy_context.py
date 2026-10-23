"""The HTTP seam borrows exactly one authenticated owner; results remain provisional."""
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_authorized_replay import facts, prepare
from test_business_policy_schema import BUSINESS

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("operation", ["create", "revise", "enable", "disable"])
def test_context_command_borrows_owner_and_never_commits(secured_policy, operation):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, operation)
    before = facts(f)
    with pytest.raises(RuntimeError, match="synthetic-owner-rollback"):
        with f.access.authenticated("writer"):
            provisional = f.service.command_in_context(BUSINESS, operation, body, target)
            assert provisional.receipt.operation == operation
            assert facts(f) == before  # Fresh connection cannot see uncommitted effects.
            raise RuntimeError("synthetic-owner-rollback")
    assert facts(f) == before
    assert f.store.list_audits()[-1].decision.value == "deny"
    with f.access.authenticated("writer"):
        result = f.service.command_in_context(BUSINESS, operation, body, target)
        assert facts(f) == before
    assert f.service.receipt("writer", BUSINESS, body.idempotency_key) == result
    after = facts(f)
    with f.access.authenticated("writer"):
        assert f.service.command_in_context(BUSINESS, operation, body, target) == result
    assert facts(f) == after and after != before


def test_context_guard_and_current_revocation_are_not_bypassed(secured_policy):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, "create")
    other = AccessApplication(f.store, f.access.directory, f.access.verifier,
                              f.access.authorization, "TEST")
    before = facts(f)
    with pytest.raises(AuthenticationError):
        f.service.command_in_context(BUSINESS, "create", body, target)
    with other.authenticated("writer"), pytest.raises(AuthenticationError):
        f.service.command_in_context(BUSINESS, "create", body, target)
    replace_grants(f, [p for p in f.grants if p.action != "create"])
    with pytest.raises(AccessDeniedError), f.access.authenticated("writer"):
        f.service.command_in_context(BUSINESS, "create", body, target)
    assert facts(f) == before and f.service.access is f.access
    assert f.store.list_audits()[-1].decision.value == "deny"
