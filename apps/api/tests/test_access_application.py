from __future__ import annotations

# ruff: noqa: F811 -- pytest imports the shared public database fixture
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import database  # noqa: F401

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError, LastAdministratorError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.domain import OrganizationStatus
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository


def bootstrapped(database: str) -> tuple[AccessApplication, PostgresAccessRepository]:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://issuer.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://issuer.example.test", subject="actor"
    )
    store = PostgresAccessRepository(database)
    store.bootstrap(user.id, trusted_issuer="https://issuer.example.test")
    return AccessApplication(
        store,
        PostgresPrincipalDirectory(database),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    ), store


class SyntheticVerifier:
    """External IdP boundary double, not production authentication or a caller-supplied actor."""

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        assert token == "synthetic-access-token"
        return AuthenticatedExternalIdentity("https://issuer.example.test", "actor")


def test_application_denies_uninitialized_request_before_real_command(database: str) -> None:  # noqa: F811
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Synthetic", issuer="https://issuer.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://issuer.example.test", subject="actor"
    )
    store = PostgresAccessRepository(database)
    application = AccessApplication(
        store,
        PostgresPrincipalDirectory(database),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    executed: list[str] = []
    with pytest.raises(AccessDeniedError):
        application.execute(
            "synthetic-access-token",
            Operation("create", "platform_user"),
            lambda: executed.append("forbidden"),
        )
    assert executed == []
    assert store.list_audits()[-1].decision.value == "deny"


def test_creation_selectors_resolve_parent_and_reject_disabled_or_cross_org(database: str) -> None:  # noqa: F811
    app, _ = bootstrapped(database)
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    org = organizations.create_organization(name="Org", code="org")
    parent = organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Parent", code="parent", sort_order=0
    )
    operation = Operation(
        "create",
        "organization_unit",
        target_resource_type="organization_unit",
        target_resource_id=parent.id,
        context_organization_id=org.id,
    )
    assert app.execute("synthetic-access-token", operation, lambda: "allowed") == "allowed"
    from dataclasses import replace

    for invalid in (
        replace(operation, target_resource_id=uuid4()),
        replace(operation, context_organization_id=uuid4()),
        replace(operation, target_resource_type="platform_user"),
    ):
        with pytest.raises(AccessDeniedError):
            app.execute("synthetic-access-token", invalid, lambda: pytest.fail("must not execute"))
    organizations.set_organization_unit_status(parent.id, OrganizationStatus.DISABLED)
    with pytest.raises(AccessDeniedError):
        app.execute("synthetic-access-token", operation, lambda: pytest.fail("must not execute"))


def test_failed_command_rolls_back_and_retains_safe_denial_audit(database: str) -> None:  # noqa: F811
    app, store = bootstrapped(database)
    initial = store.users()

    def fail_after_write() -> None:
        IdentityService(PostgresIdentityRepository(database)).create_platform_user()
        raise ValueError("sensitive command detail")

    with pytest.raises(ValueError, match="sensitive command detail"):
        app.execute(
            "synthetic-access-token", Operation("create", "platform_user"), fail_after_write
        )
    assert store.users() == initial
    decision = store.list_audits()[-1]
    assert decision.decision.value == "deny"
    assert decision.decision_code == "request_failed"
    assert "sensitive" not in decision.reason


def test_audit_storage_failure_prevents_successful_command(database: str) -> None:
    app, store = bootstrapped(database)
    before = store.users()
    with psycopg.connect(database) as connection:
        connection.execute(
            "ALTER TABLE platform_access.decision_audit ADD CONSTRAINT test_reject_audit "
            "CHECK (decision_code = 'operator_bootstrap') NOT VALID"
        )
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            app.execute(
                "synthetic-access-token",
                Operation("create", "platform_user"),
                lambda: IdentityService(
                    PostgresIdentityRepository(database)
                ).create_platform_user(),
            )
        assert store.users() == before
        assert len(store.list_audits()) == 1
    finally:
        with psycopg.connect(database) as connection:
            connection.execute(
                "ALTER TABLE platform_access.decision_audit DROP CONSTRAINT test_reject_audit"
            )


def test_deferred_administrator_guard_retains_failed_command_audit(database: str) -> None:
    app, store = bootstrapped(database)
    user = store.users()[0]
    with pytest.raises(LastAdministratorError):
        app.execute(
            "synthetic-access-token",
            Operation("update", "platform_user", user.id),
            lambda: IdentityService(PostgresIdentityRepository(database)).set_platform_user_status(
                user.id,
                LifecycleStatus.DISABLED,
            ),
        )
    assert store.user(user.id) == user
    decision = store.list_audits()[-1]
    assert decision.decision.value == "deny" and decision.decision_code == "request_failed"
    assert decision.resource_id == user.id and decision.action == "update"


def _plain_human(database: str) -> Subject:
    return Subject(
        IdentityService(PostgresIdentityRepository(database)).create_platform_user().id,
        SubjectKind.HUMAN,
    )


def test_acting_as_audits_a_denied_operation_for_the_bound_human(database: str) -> None:  # noqa: F811
    app, store = bootstrapped(database)
    human = _plain_human(database)
    before = len(store.list_audits())
    with pytest.raises(AccessDeniedError), app.acting_as(human):
        app.require(Operation("create", "platform_user"))
    audits = store.list_audits()
    assert len(audits) == before + 1
    last = audits[-1]
    assert last.decision.value == "deny" and last.subject_id == human.id


def test_acting_as_audits_a_failure_after_a_recorded_decision_as_request_failed(
    database: str,
) -> None:  # noqa: F811
    app, store = bootstrapped(database)
    admin = Subject(store.users()[0].id, SubjectKind.HUMAN)
    before = len(store.list_audits())
    with pytest.raises(ValueError, match="sensitive"), app.acting_as(admin):
        app.require(Operation("create", "platform_user"))
        raise ValueError("sensitive command detail")
    audits = store.list_audits()
    assert len(audits) == before + 1
    last = audits[-1]
    assert (last.decision.value, last.decision_code, last.subject_id) == (
        "deny",
        "request_failed",
        admin.id,
    )
    assert "sensitive" not in last.reason


def test_acting_as_success_and_precondition_refusals_append_no_denial(database: str) -> None:  # noqa: F811
    app, store = bootstrapped(database)
    admin = Subject(store.users()[0].id, SubjectKind.HUMAN)
    before = len(store.list_audits())
    with app.acting_as(admin) as acting:
        assert app.current_subject() == acting == admin
        app.require(Operation("create", "platform_user"))
    assert all(a.decision.value != "deny" for a in store.list_audits()[before:])
    after_success = len(store.list_audits())
    with pytest.raises(AccessDeniedError), app.acting_as(Subject(uuid4(), SubjectKind.SERVICE)):
        pytest.fail("a service is not a bound human")
    with pytest.raises(AccessDeniedError), app.acting_as(Subject(uuid4(), SubjectKind.HUMAN)):
        pytest.fail("an unknown person is not enabled")
    assert len(store.list_audits()) == after_success  # nothing recorded
    with pytest.raises(AuthenticationError):
        app.current_subject()  # the acting context does not leak
