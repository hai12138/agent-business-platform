from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.errors import AccessConflictError
from agent_platform_api.identity.domain import BindingStatus, IdentityProvider, LifecycleStatus
from agent_platform_api.identity.errors import IdentityConflictError
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.domain import AssignmentStatus, RoleStatus
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_machine_binding_has_own_stable_identity_and_atomic_event(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    issuer = "https://machine.example.test"
    provider = identities.register_identity_provider(name="Synthetic", issuer=issuer)
    directory = PostgresMachineDirectory(database)

    binding = directory.bind(machine.id, issuer, "external-machine", actor.id)

    assert binding.service_identity_id == machine.id
    assert binding.identity_provider_id == provider.id
    assert binding.subject == "external-machine"
    assert binding.status is BindingStatus.ENABLED
    assert binding.unbound_at is None
    assert directory.list_bindings(machine.id) == (binding,)
    events = PostgresAccessRepository(database).list_events()
    assert len(events) == 1
    assert events[0].event_type == "service_identity_bound"
    assert events[0].aggregate_id == binding.id
    assert events[0].actor_id == actor.id
    assert events[0].policy_version == 0


def test_unbind_is_terminal_idempotent_and_rebinding_retains_prior_record(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    issuer = "https://machine.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    directory = PostgresMachineDirectory(database)
    first = directory.bind(machine.id, issuer, "machine", actor.id)
    unbound = directory.unbind(first.id, actor.id)
    assert unbound.status is BindingStatus.UNBOUND and unbound.unbound_at is not None
    assert unbound.id == first.id and unbound.service_identity_id == machine.id
    assert directory.unbind(first.id, actor.id) == unbound
    replacement = directory.bind(machine.id, issuer, "machine", actor.id)
    assert replacement.id != first.id
    assert directory.list_bindings(machine.id) == (unbound, replacement)
    events = PostgresAccessRepository(database).list_events()
    assert [event.event_type for event in events] == [
        "service_identity_bound",
        "service_identity_unbound",
        "service_identity_bound",
    ]


def test_machine_business_assignment_revoke_and_reassign_keep_history(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(database))
    role = roles.create_role(code="machine-reader", name="Machine reader")
    directory = PostgresMachineDirectory(database)
    assigned = directory.assign_role(machine.id, role.id, actor.id)
    assert assigned.service_identity_id == machine.id and assigned.role_id == role.id
    assert assigned.status is AssignmentStatus.ACTIVE and assigned.revoked_at is None
    revoked = directory.revoke_assignment(assigned.id, actor.id)
    assert revoked.id == assigned.id and revoked.status is AssignmentStatus.DISABLED
    assert revoked.revoked_at is not None
    assert directory.revoke_assignment(assigned.id, actor.id) == revoked
    replacement = directory.assign_role(machine.id, role.id, actor.id)
    assert replacement.id != assigned.id
    assert directory.list_assignments(machine.id) == (revoked, replacement)
    events = PostgresAccessRepository(database).list_events()
    assert [event.event_type for event in events] == [
        "service_role_assigned",
        "service_role_revoked",
        "service_role_assigned",
    ]


def test_human_machine_external_subject_conflicts_are_rejected_in_both_directions(
    database: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    issuer = "https://machine.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    identities.bind_identity(platform_user_id=actor.id, issuer=issuer, subject="human")
    directory = PostgresMachineDirectory(database)
    with pytest.raises(AccessConflictError):
        directory.bind(machine.id, issuer, "human", actor.id)
    machine_binding = directory.bind(machine.id, issuer, "machine", actor.id)
    with pytest.raises(IdentityConflictError):
        identities.bind_identity(platform_user_id=actor.id, issuer=issuer, subject="machine")
    with pytest.raises(AccessConflictError):
        directory.bind(machine.id, issuer, "machine", actor.id)
    assert directory.list_bindings(machine.id) == (machine_binding,)
    assert identities.resolve_identity(issuer=issuer, subject="human") == actor.id
    assert len(PostgresAccessRepository(database).list_events()) == 1


def test_issuer_qualifies_subject_and_sql_looking_subject_is_only_data(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    issuers = ("https://first.example.test", "https://second.example.test")
    subject = "worker'); DROP SCHEMA platform_identity CASCADE; --"
    directory = PostgresMachineDirectory(database)
    for issuer in issuers:
        identities.register_identity_provider(name="Synthetic", issuer=issuer)
        directory.bind(machine.id, issuer, subject, actor.id)
    bindings = directory.list_bindings(machine.id)
    assert len(bindings) == 2 and bindings[0].id != bindings[1].id
    assert all(binding.subject == subject for binding in bindings)
    assert identities.get_platform_user(actor.id).id == actor.id


@pytest.mark.parametrize(
    "case",
    [
        "disabled_service",
        "human_id",
        "missing_service",
        "disabled_provider",
        "missing_provider",
        "blank_subject",
    ],
)
def test_new_machine_binding_requires_enabled_separate_subject_and_provider(
    database: str,
    case: str,
) -> None:
    repository = PostgresIdentityRepository(database)
    identities = IdentityService(repository)
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    issuer, now = "https://machine.example.test", datetime.now(UTC)
    if case != "missing_provider":
        repository.add_provider(
            IdentityProvider(
                uuid4(),
                "Synthetic",
                issuer,
                LifecycleStatus.DISABLED
                if case == "disabled_provider"
                else LifecycleStatus.ENABLED,
                now,
                now,
            )
        )
    if case == "disabled_service":
        identities.set_service_identity_status(machine.id, LifecycleStatus.DISABLED)
    service_id = (
        actor.id if case == "human_id" else (uuid4() if case == "missing_service" else machine.id)
    )
    directory = PostgresMachineDirectory(database)
    with pytest.raises(AccessConflictError):
        directory.bind(service_id, issuer, " " if case == "blank_subject" else "machine", actor.id)
    assert directory.list_bindings(machine.id) == ()
    assert PostgresAccessRepository(database).list_events() == ()


@pytest.mark.parametrize(
    "case",
    ["disabled_service", "human_id", "platform_role", "disabled_role", "missing_role", "duplicate"],
)
def test_machine_role_assignments_require_enabled_machine_and_active_business_role(
    database: str,
    case: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    business = BusinessRoleService(PostgresBusinessRoleRepository(database))
    role = business.create_role(code="worker", name="Worker")
    role_id = role.id
    if case == "disabled_role":
        business.set_role_status(role.id, RoleStatus.DISABLED)
    elif case == "missing_role":
        role_id = uuid4()
    elif case == "platform_role":
        role_id = (
            PlatformRoleService(PostgresPlatformRoleRepository(database))
            .create_role(code="platform", name="Platform")
            .id
        )
    if case == "disabled_service":
        identities.set_service_identity_status(machine.id, LifecycleStatus.DISABLED)
    directory = PostgresMachineDirectory(database)
    original = directory.assign_role(machine.id, role.id, actor.id) if case == "duplicate" else None
    with pytest.raises(AccessConflictError):
        directory.assign_role(actor.id if case == "human_id" else machine.id, role_id, actor.id)
    assert directory.list_assignments(machine.id) == ((original,) if original is not None else ())
    assert len(PostgresAccessRepository(database).list_events()) == (
        1 if original is not None else 0
    )


def test_concurrent_machine_assignments_have_one_winner_and_one_event(database: str) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    role = BusinessRoleService(PostgresBusinessRoleRepository(database)).create_role(
        code="worker", name="Worker"
    )

    def assign_once(_: int) -> bool:
        try:
            PostgresMachineDirectory(database).assign_role(machine.id, role.id, actor.id)
            return True
        except AccessConflictError:
            return False

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = tuple(executor.map(assign_once, range(4)))
    assert results.count(True) == 1
    assert len(PostgresMachineDirectory(database).list_assignments(machine.id)) == 1
    assert len(PostgresAccessRepository(database).list_events()) == 1


@pytest.mark.parametrize("mutation", ["bind", "unbind", "assign", "revoke"])
def test_machine_mutation_and_event_roll_back_together_on_outbox_failure(
    database: str,
    mutation: str,
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = identities.create_platform_user()
    machine = identities.create_service_identity(name="Synthetic worker")
    issuer = "https://machine.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    role = BusinessRoleService(PostgresBusinessRoleRepository(database)).create_role(
        code="worker", name="Worker"
    )
    directory = PostgresMachineDirectory(database)
    binding = directory.bind(machine.id, issuer, "existing", actor.id)
    assignment = directory.assign_role(machine.id, role.id, actor.id)
    bindings_before = directory.list_bindings(machine.id)
    assignments_before = directory.list_assignments(machine.id)
    events_before = PostgresAccessRepository(database).list_events()
    # External PostgreSQL failure injection; assertions remain at public Repository seams.
    with psycopg.connect(database) as connection:
        connection.execute("""ALTER TABLE platform_access.outbox ADD CONSTRAINT
                           machine_test_event_failure CHECK (false) NOT VALID""")
    try:
        with pytest.raises((AccessConflictError, psycopg.errors.CheckViolation)):
            if mutation == "bind":
                directory.bind(machine.id, issuer, "new", actor.id)
            elif mutation == "unbind":
                directory.unbind(binding.id, actor.id)
            elif mutation == "assign":
                second_role = BusinessRoleService(
                    PostgresBusinessRoleRepository(database)
                ).create_role(code="second", name="Second")
                directory.assign_role(machine.id, second_role.id, actor.id)
            else:
                directory.revoke_assignment(assignment.id, actor.id)
    finally:
        with psycopg.connect(database) as connection:
            connection.execute("""ALTER TABLE platform_access.outbox
                               DROP CONSTRAINT machine_test_event_failure""")
    assert directory.list_bindings(machine.id) == bindings_before
    assert directory.list_assignments(machine.id) == assignments_before
    assert PostgresAccessRepository(database).list_events() == events_before
