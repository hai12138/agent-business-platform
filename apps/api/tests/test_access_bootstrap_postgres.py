from uuid import UUID

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.bootstrap import main
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_operator_cli_initializes_once_without_credentials_or_additional_grants(
    database: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    issuer = "https://issuer.example.test/realms/cli"
    identities.register_identity_provider(name="Synthetic CLI", issuer=issuer)
    first = identities.create_platform_user()
    second = identities.create_platform_user()
    identities.bind_identity(platform_user_id=first.id, issuer=issuer, subject="first")
    identities.bind_identity(platform_user_id=second.id, issuer=issuer, subject="second")
    monkeypatch.setenv("PLATFORM_DATABASE_URL", database)
    monkeypatch.setenv("KEYCLOAK_ISSUER", issuer)
    monkeypatch.setenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", "production")
    monkeypatch.delenv("KEYCLOAK_INTROSPECTION_CLIENT_SECRET", raising=False)

    assert main(["--platform-user-id", str(first.id)]) == 0
    captured = capsys.readouterr()
    role_id = UUID(captured.out.strip().rsplit(" ", 1)[1])
    assert captured.err == ""
    repository = PostgresAccessRepository(database)
    snapshot = repository.policy_snapshot()
    assert snapshot.initialized and snapshot.version == 1
    assert all(policy.role_id == role_id for policy in snapshot.policies)
    assert repository.trust_configuration() == ("production", issuer)
    assert [event.actor_id for event in repository.list_events()] == [first.id]

    assert main(["--platform-user-id", str(second.id)]) == 1
    assert repository.policy_snapshot() == snapshot
    assert [event.actor_id for event in repository.list_events()] == [first.id]
    assert capsys.readouterr().out == ""


def test_operator_cli_cannot_initialize_from_a_different_provider_binding(
    database: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    identities = IdentityService(PostgresIdentityRepository(database))
    user = identities.create_platform_user()
    identities.register_identity_provider(name="Other", issuer="https://other.example.test")
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://other.example.test", subject="operator"
    )
    monkeypatch.setenv("PLATFORM_DATABASE_URL", database)
    monkeypatch.setenv("KEYCLOAK_ISSUER", "https://trusted.example.test")
    monkeypatch.setenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", "default")

    assert main(["--platform-user-id", str(user.id)]) == 1
    repository = PostgresAccessRepository(database)
    assert not repository.policy_snapshot().initialized
    assert repository.list_events() == ()
    captured = capsys.readouterr()
    assert captured.out == "" and "not confirmed" in captured.err
