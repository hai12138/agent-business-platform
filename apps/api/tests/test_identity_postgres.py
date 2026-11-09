from __future__ import annotations

import os

import pytest

from agent_platform_api.identity.domain import LifecycleStatus, PlatformUser, ServiceIdentity
from agent_platform_api.identity.errors import (
    IdentityConflictError,
    IdentityNotFoundError,
    PrincipalDisabledError,
)
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")


@pytest.mark.integration
@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set")
def test_postgres_identity_repository_acceptance_scenarios() -> None:
    assert TEST_DATABASE_URL is not None
    migrations = MigrationRunner(TEST_DATABASE_URL)
    migrations.down()
    migrations.up()
    identities = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))

    try:
        first_issuer = "https://issuer-one.example"
        second_issuer = "https://issuer-two.example"
        identities.register_identity_provider(name="issuer-one", issuer=first_issuer)
        identities.register_identity_provider(name="issuer-two", issuer=second_issuer)
        first_user = identities.create_platform_user()
        second_user = identities.create_platform_user()

        first_binding = identities.bind_identity(
            platform_user_id=first_user.id,
            issuer=first_issuer,
            subject="shared-subject",
        )
        second_binding = identities.bind_identity(
            platform_user_id=first_user.id,
            issuer=second_issuer,
            subject="second-subject",
        )

        assert identities.resolve_identity(
            issuer=first_issuer,
            subject="shared-subject",
        ) == first_user.id
        assert identities.resolve_identity(
            issuer=second_issuer,
            subject="second-subject",
        ) == first_user.id
        assert first_binding.platform_user_id == second_binding.platform_user_id

        with pytest.raises(IdentityConflictError):
            identities.bind_identity(
                platform_user_id=second_user.id,
                issuer=first_issuer,
                subject="shared-subject",
            )

        identities.bind_identity(
            platform_user_id=second_user.id,
            issuer=second_issuer,
            subject="shared-subject",
        )
        assert identities.resolve_identity(
            issuer=second_issuer,
            subject="shared-subject",
        ) == second_user.id

        identities.set_platform_user_status(first_user.id, LifecycleStatus.DISABLED)
        with pytest.raises(PrincipalDisabledError):
            identities.resolve_identity(
                issuer=first_issuer,
                subject="shared-subject",
            )
        repository = PostgresIdentityRepository(TEST_DATABASE_URL)
        assert (
            repository.enabled_binding_for_issuer(first_user.id, first_issuer)
            is not None
        )
        identities.set_platform_user_status(first_user.id, LifecycleStatus.ENABLED)

        unbound = identities.unbind_identity(first_binding.id)
        assert unbound.platform_user_id == first_user.id
        assert identities.get_platform_user(first_user.id).id == first_user.id
        with pytest.raises(IdentityNotFoundError):
            identities.resolve_identity(
                issuer=first_issuer,
                subject="shared-subject",
            )

        machine = identities.create_service_identity(name="document-worker")
        assert isinstance(machine, ServiceIdentity)
        assert not isinstance(machine, PlatformUser)
    finally:
        migrations.down()
