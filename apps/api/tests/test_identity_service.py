from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict, cast
from uuid import uuid4

import pytest

from agent_platform_api.identity.domain import (
    BindingStatus,
    LifecycleStatus,
    PlatformUser,
    ServiceIdentity,
)
from agent_platform_api.identity.errors import (
    IdentityConflictError,
    IdentityNotFoundError,
    PrincipalDisabledError,
)
from agent_platform_api.identity.in_memory import InMemoryIdentityRepository
from agent_platform_api.identity.service import IdentityService


class OidcClaims(TypedDict):
    iss: str
    sub: str


FIXTURE = Path(__file__).parent / "fixtures" / "oidc_claims.json"


def load_claims() -> OidcClaims:
    return cast(OidcClaims, json.loads(FIXTURE.read_text(encoding="utf-8")))


def test_new_identity_binds_and_resolves_to_stable_platform_user_id() -> None:
    claims = load_claims()
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="local-keycloak", issuer=claims["iss"])
    user = identities.create_platform_user()

    binding = identities.bind_identity(
        platform_user_id=user.id,
        issuer=claims["iss"],
        subject=claims["sub"],
    )

    assert binding.platform_user_id == user.id
    assert identities.resolve_identity(issuer=claims["iss"], subject=claims["sub"]) == user.id
    assert str(user.id) != claims["sub"]


def test_same_issuer_and_subject_cannot_bind_to_a_second_platform_user() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="issuer", issuer="https://issuer.example")
    first = identities.create_platform_user()
    second = identities.create_platform_user()
    identities.bind_identity(
        platform_user_id=first.id,
        issuer="https://issuer.example",
        subject="shared-subject",
    )

    with pytest.raises(IdentityConflictError):
        identities.bind_identity(
            platform_user_id=second.id,
            issuer="https://issuer.example",
            subject="shared-subject",
        )

    assert (
        identities.resolve_identity(
            issuer="https://issuer.example",
            subject="shared-subject",
        )
        == first.id
    )


def test_identity_provider_issuer_is_unique() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="first", issuer="https://issuer.example")

    with pytest.raises(IdentityConflictError):
        identities.register_identity_provider(
            name="second",
            issuer="https://issuer.example",
        )


def test_identity_cannot_bind_to_an_unknown_platform_user() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="issuer", issuer="https://issuer.example")

    with pytest.raises(IdentityNotFoundError):
        identities.bind_identity(
            platform_user_id=uuid4(),
            issuer="https://issuer.example",
            subject="subject",
        )


def test_one_platform_user_can_have_two_identity_bindings() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="issuer", issuer="https://issuer.example")
    user = identities.create_platform_user()

    identities.bind_identity(
        platform_user_id=user.id,
        issuer="https://issuer.example",
        subject="first-subject",
    )
    identities.bind_identity(
        platform_user_id=user.id,
        issuer="https://issuer.example",
        subject="second-subject",
    )

    assert identities.resolve_identity(
        issuer="https://issuer.example",
        subject="first-subject",
    ) == user.id
    assert identities.resolve_identity(
        issuer="https://issuer.example",
        subject="second-subject",
    ) == user.id


def test_same_subject_under_different_issuers_is_distinct() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="first", issuer="https://first.example")
    identities.register_identity_provider(name="second", issuer="https://second.example")
    first_user = identities.create_platform_user()
    second_user = identities.create_platform_user()

    identities.bind_identity(
        platform_user_id=first_user.id,
        issuer="https://first.example",
        subject="same-subject",
    )
    identities.bind_identity(
        platform_user_id=second_user.id,
        issuer="https://second.example",
        subject="same-subject",
    )

    assert identities.resolve_identity(
        issuer="https://first.example",
        subject="same-subject",
    ) == first_user.id
    assert identities.resolve_identity(
        issuer="https://second.example",
        subject="same-subject",
    ) == second_user.id


def test_disabled_platform_user_fails_closed_until_explicitly_enabled() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="issuer", issuer="https://issuer.example")
    user = identities.create_platform_user()
    identities.bind_identity(
        platform_user_id=user.id,
        issuer="https://issuer.example",
        subject="subject",
    )

    disabled = identities.set_platform_user_status(user.id, LifecycleStatus.DISABLED)

    assert disabled.status is LifecycleStatus.DISABLED
    with pytest.raises(PrincipalDisabledError):
        identities.resolve_identity(issuer="https://issuer.example", subject="subject")

    identities.set_platform_user_status(user.id, LifecycleStatus.ENABLED)
    assert (
        identities.resolve_identity(issuer="https://issuer.example", subject="subject")
        == user.id
    )


def test_unbinding_preserves_platform_user_and_historical_binding() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    identities.register_identity_provider(name="issuer", issuer="https://issuer.example")
    user = identities.create_platform_user()
    binding = identities.bind_identity(
        platform_user_id=user.id,
        issuer="https://issuer.example",
        subject="subject",
    )

    unbound = identities.unbind_identity(binding.id)

    assert unbound.status is BindingStatus.UNBOUND
    assert unbound.platform_user_id == user.id
    assert identities.get_platform_user(user.id).id == user.id
    with pytest.raises(IdentityNotFoundError):
        identities.resolve_identity(issuer="https://issuer.example", subject="subject")


def test_service_identity_is_not_a_human_platform_user() -> None:
    identities = IdentityService(InMemoryIdentityRepository())

    service_identity = identities.create_service_identity(name="document-worker")

    assert isinstance(service_identity, ServiceIdentity)
    assert not isinstance(service_identity, PlatformUser)


def test_service_identity_has_an_independent_enabled_disabled_lifecycle() -> None:
    identities = IdentityService(InMemoryIdentityRepository())
    service_identity = identities.create_service_identity(name="document-worker")

    disabled = identities.set_service_identity_status(
        service_identity.id,
        LifecycleStatus.DISABLED,
    )
    enabled = identities.set_service_identity_status(
        service_identity.id,
        LifecycleStatus.ENABLED,
    )

    assert disabled.status is LifecycleStatus.DISABLED
    assert enabled.status is LifecycleStatus.ENABLED
