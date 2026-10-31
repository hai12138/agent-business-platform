import pytest
import test_security_directory_postgres as postgres
from test_security_directory_service import ISSUER

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.account_label_repository import PostgresAccountLabelRepository
from agent_platform_api.persistence.connection import platform_connection

directory_target = postgres.directory_target
directory_database = postgres.directory_database
pg_fixture = postgres.pg_fixture


@pytest.mark.integration
def test_trusted_source_preserves_identity_policy_and_event_facts(
    pg_fixture: postgres.PgFixture,
) -> None:
    f = pg_fixture
    source = PostgresAccountLabelRepository(f.dsn, f.access)
    before = (
        f.store.users(),
        f.store.policy_snapshot(),
        f.store.list_events(),
        f.source.human_bindings(f.user_id, 100, 0),
    )
    with f.access.authenticated("human"):
        assert source.subject(f.user_id) == "human"
    assert before == (
        f.store.users(),
        f.store.policy_snapshot(),
        f.store.list_events(),
        f.source.human_bindings(f.user_id, 100, 0),
    )


@pytest.mark.integration
@pytest.mark.parametrize("state", ["unbound", "disabled", "multiple", "foreign", "service"])
def test_postgres_source_requires_one_current_trusted_human_binding(
    pg_fixture: postgres.PgFixture, state: str
) -> None:
    f = pg_fixture
    source = PostgresAccountLabelRepository(f.dsn, f.access)
    target = f.identities.create_platform_user()
    issuer = ISSUER
    if state == "foreign":
        issuer = "https://other-issuer.example.test"
        f.identities.register_identity_provider(name="Other issuer", issuer=issuer)
    binding = f.identities.bind_identity(
        platform_user_id=target.id, issuer=issuer, subject="target-account"
    )
    if state == "unbound":
        f.identities.unbind_identity(binding.id)
    elif state == "disabled":
        f.identities.set_platform_user_status(target.id, LifecycleStatus.DISABLED)
    elif state == "multiple":
        f.identities.bind_identity(
            platform_user_id=target.id, issuer=ISSUER, subject="second-account"
        )
    target_id = (
        f.identities.create_service_identity(name="Separate service").id
        if state == "service" else target.id
    )
    with f.access.authenticated("human"):
        assert source.subject(target_id) is None


@pytest.mark.integration
def test_disabled_provider_is_unavailable_without_removing_last_administrator(
    pg_fixture: postgres.PgFixture,
) -> None:
    f = pg_fixture
    source = PostgresAccountLabelRepository(f.dsn, f.access)
    # Observe an uncommitted synthetic lifecycle change, then roll it back before the guard.
    class Rollback(Exception):
        pass

    with pytest.raises(Rollback), platform_connection(f.dsn) as connection:
        connection.execute(
            "UPDATE platform_identity.identity_providers SET status = 'disabled' WHERE issuer = %s",
            (ISSUER,),
        )
        assert source.subject(f.user_id) is None
        raise Rollback
    with f.access.authenticated("human"):
        assert source.subject(f.user_id) == "human"
