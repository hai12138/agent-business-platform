"""Bind two verified local Humans atomically; bootstrap only the named administrator."""

from __future__ import annotations

import os
from typing import Any
from uuid import UUID, uuid4

from .identity_admin import HUMANS, AdminPort, identity_plan, resolve_humans
from .launch import ISSUER, approval_for_action
from .target import validate_database


def initialize(
    dsn: str, profile: dict[str, Any], approval: dict[str, Any], admin: AdminPort
) -> dict[str, UUID]:
    approval_for_action(
        approval,
        profile["resources"]["project"],
        "bind_local_humans_and_bootstrap_admin",
    )
    validate_database(dsn, profile, dict(os.environ))
    plan = identity_plan(resolve_humans(admin), str(approval["approval_reference"]))
    from agent_platform_api.events.context import event_context
    from agent_platform_api.identity.service import IdentityService
    from agent_platform_api.persistence.access_repository import (
        PostgresAccessRepository,
    )
    from agent_platform_api.persistence.connection import platform_connection
    from agent_platform_api.persistence.identity_repository import (
        PostgresIdentityRepository,
    )

    repository = PostgresIdentityRepository(dsn)
    service = IdentityService(repository)
    subjects = plan["humans"]
    assert isinstance(subjects, dict)
    identifiers = {}
    with platform_connection(dsn) as connection:
        connection.execute("SELECT pg_advisory_xact_lock(19445, 55434)")
        # Fresh installation only. An uncertain earlier write requires inspection,
        # never a second bootstrap or username-based adoption/rebinding.
        if (
            repository.get_provider_by_issuer(ISSUER) is not None
            or connection.execute(
                "SELECT 1 FROM platform_identity.platform_users LIMIT 1"
            ).fetchone()
        ):
            raise ValueError("fresh_identity_state_required")
        service.register_identity_provider(
            name="Local acceptance Keycloak", issuer=ISSUER
        )
        for name in HUMANS:
            user = service.create_platform_user()
            identifiers[name] = user.id
            with event_context(actor_id=user.id, actor_kind="human", trace_id=uuid4()):
                service.bind_identity(
                    platform_user_id=user.id, issuer=ISSUER, subject=subjects[name]
                )
        administrator = identifiers[HUMANS[0]]
        with event_context(
            actor_id=administrator, actor_kind="human", trace_id=uuid4()
        ):
            PostgresAccessRepository(dsn).bootstrap(
                administrator, "TEST", trusted_issuer=ISSUER
            )
    return identifiers
