from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.events.context import event_context
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.fact_migrations import FactOutboxMigrationRunner
from agent_platform_api.persistence.fact_outbox_repository import PostgresFactOutboxRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_future_identity_and_organization_facts_commit_with_minimal_outbox_and_context(
    database: str,
) -> None:  # noqa: F811
    identities = IdentityService(PostgresIdentityRepository(database))
    organizations = OrganizationService(PostgresOrganizationRepository(database))
    historical = identities.create_platform_user()
    migration = FactOutboxMigrationRunner(database)
    migration.up()
    outbox = PostgresFactOutboxRepository(database)
    try:
        assert outbox.events() == ()
        trace = uuid4()
        with event_context(actor_id=historical.id, actor_kind="human", trace_id=trace):
            user = identities.create_platform_user()
            identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
            provider = identities.register_identity_provider(
                name="Synthetic", issuer="https://s4-outbox.example.test"
            )
            binding = identities.bind_identity(
                platform_user_id=historical.id,
                issuer=provider.issuer,
                subject="private-subject-not-in-events",
            )
            identities.unbind_identity(binding.id)
            machine = identities.create_service_identity(name="Worker")
            company = organizations.create_organization(name="Example", code="EX")
            unit = organizations.create_organization_unit(
                organization_id=company.id, parent_id=None, name="Root", code="ROOT", sort_order=0
            )
            membership = organizations.add_membership(
                platform_user_id=historical.id,
                organization_unit_id=unit.id,
                membership_type="member",
                is_primary=True,
            )
        events = outbox.events()
        assert len(events) == 9
        assert {event.aggregate_id for event in events} == {
            user.id,
            provider.id,
            binding.id,
            machine.id,
            company.id,
            unit.id,
            membership.id,
        }
        assert all(event.actor_id == historical.id and event.trace_id == trace for event in events)
        assert all(event.schema_version == 1 for event in events)
        assert all(
            "private-subject" not in event.model_dump_json()
            and "example.test" not in event.model_dump_json()
            for event in events
        )
        with pytest.raises(RuntimeError, match="cancelled"):
            with PostgresAccessRepository(database).transaction():
                identities.create_service_identity(name="Rolled back worker")
                raise RuntimeError("cancelled")
        assert outbox.events() == events
        migration.up()
        assert outbox.events() == events
    finally:
        migration.down()
    assert identities.get_platform_user(historical.id) == historical


def test_fact_capture_rollback_refuses_unknown_reference_without_losing_capture(
    database: str,
) -> None:  # noqa: F811
    import psycopg

    migration = FactOutboxMigrationRunner(database)
    migration.up()
    try:
        identities = IdentityService(PostgresIdentityRepository(database))
        user = identities.create_platform_user()
        repository = PostgresFactOutboxRepository(database)
        first = repository.events()[0]
        with psycopg.connect(database) as connection:
            connection.execute("""CREATE TABLE public.s4_fact_rollback_reference (
                event_id uuid REFERENCES platform_fact.outbox(id))""")
            connection.execute(
                "INSERT INTO public.s4_fact_rollback_reference VALUES (%s)", (first.id,)
            )
        try:
            with pytest.raises(psycopg.Error):
                migration.down()
            assert repository.events() == (first,)
            identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)
            assert len(repository.events()) == 2
        finally:
            with psycopg.connect(database) as connection:
                connection.execute("DROP TABLE public.s4_fact_rollback_reference")
    finally:
        migration.down()


def test_authenticated_fact_event_uses_verified_actor_and_audit_trace_without_context_leak(
    database: str,
) -> None:  # noqa: F811
    from test_access_application import bootstrapped

    from agent_platform_api.authorization.application import Operation

    app, access = bootstrapped(database)
    migration = FactOutboxMigrationRunner(database)
    migration.up()
    try:
        identities = IdentityService(PostgresIdentityRepository(database))
        user = app.execute(
            "synthetic-access-token",
            Operation("create", "platform_user"),
            identities.create_platform_user,
        )
        event = PostgresFactOutboxRepository(database).events()[0]
        audit = access.list_audits()[-1]
        assert event.aggregate_id == user.id
        assert event.actor_id == audit.subject_id
        assert event.actor_kind == "human"
        assert str(event.trace_id) == audit.trace_id
        identities.create_service_identity(name="Unattributed maintenance")
        later = PostgresFactOutboxRepository(database).events()[-1]
        assert later.actor_id is None and later.actor_kind == "unattributed"
    finally:
        migration.down()
