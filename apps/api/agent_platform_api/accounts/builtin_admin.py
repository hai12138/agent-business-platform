"""Operator command: create or confirm the built-in ``admin`` account.

Not an HTTP route. For already-initialized installations only: ensures the
Keycloak ``admin`` login (fixed documented initial password, non-temporary),
its trusted-issuer platform binding and the active ``installation_super_admin``
assignment. Idempotent; output is non-secret JSON only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from typing import NoReturn
from uuid import UUID, uuid4

from psycopg import Error as ConnInfoError
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr

from agent_platform_api.authentication.keycloak import validate_keycloak_issuer
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.installation_admin import InstallationAdminRepository
from agent_platform_api.persistence.role_repository import PostgresPlatformRoleRepository
from agent_platform_api.role.domain import AssignmentStatus, PlatformRole, RoleStatus
from agent_platform_api.role.service import PlatformRoleService

from ..authorization.default_admin import BUILTIN_ADMIN_PASSWORD, BUILTIN_ADMIN_USERNAME
from .configuration import build_identity_admin
from .keycloak_admin import KeycloakUserAdmin
from .service import _BUILTIN_ATTRIBUTE, _MANAGED_ATTRIBUTE


class _ArgumentError(Exception):
    pass


class _SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's default error includes raw argv, which could contain a secret.
        raise _ArgumentError


def _environment() -> tuple[str, str, str] | None:
    dsn = os.getenv("PLATFORM_DATABASE_URL", "")
    issuer = os.getenv("KEYCLOAK_ISSUER", "")
    environment = os.getenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", "")
    try:
        target = conninfo_to_dict(dsn)
        if (
            not target.get("dbname")
            or not target.get("user")
            or not (target.get("host") or target.get("hostaddr"))
        ):
            return None
        validate_keycloak_issuer(issuer)
    except (ConnInfoError, ValueError):
        return None
    if not environment or environment != environment.strip() or len(environment) > 64:
        return None
    return dsn, issuer, environment


def _super_admin_role(roles: PlatformRoleService) -> PlatformRole | None:
    for role in roles.list_roles():
        if role.code == "installation_super_admin" and role.status is RoleStatus.ACTIVE:
            return role
    return None


def _ensure_assignment(roles: PlatformRoleService, role: PlatformRole, user_id: UUID) -> None:
    for assignment in roles.list_assignments(role.id):
        if assignment.platform_user_id == user_id and assignment.status is AssignmentStatus.ACTIVE:
            return
    with event_context(actor_id=user_id, actor_kind="human", trace_id=uuid4()):
        roles.assign_user(role.id, user_id)


def main(argv: Sequence[str] | None = None) -> int:
    parser = _SafeParser(
        description="Create or confirm the built-in platform administrator account."
    )
    try:
        parser.parse_args(argv)
    except _ArgumentError:
        print("No arguments are accepted; use --help for usage.", file=sys.stderr)
        return 2
    values = _environment()
    if values is None:
        print(
            "Explicit valid database, trusted issuer and environment are required.",
            file=sys.stderr,
        )
        return 2
    dsn, issuer, _environment_name = values
    admin = build_identity_admin(issuer)
    if admin is None:
        print("Identity administrator is not configured.", file=sys.stderr)
        return 2
    try:
        return _run(admin, dsn, issuer)
    except Exception:
        # Process boundary: connection and provider failures must not leak detail.
        print("builtin_admin_not_confirmed_inspect_before_retry", file=sys.stderr)
        return 2


def _run(admin: KeycloakUserAdmin, dsn: str, issuer: str) -> int:
    identity_repo = PostgresIdentityRepository(dsn)
    identity = IdentityService(identity_repo)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    remote = admin.find_by_username(BUILTIN_ADMIN_USERNAME)
    created = False
    adopted = False
    user = None
    subject: str
    if remote is None:
        subject = admin.create_user(
            BUILTIN_ADMIN_USERNAME,
            SecretStr(BUILTIN_ADMIN_PASSWORD),
            {_MANAGED_ATTRIBUTE: ["true"], _BUILTIN_ATTRIBUTE: ["true"]},
        )
        created = True
    else:
        if (
            remote.attributes.get(_BUILTIN_ATTRIBUTE) != ("true",)
            or remote.service_account_client_id is not None
        ):
            print("builtin_admin_identity_collision", file=sys.stderr)
            return 2
        provider = identity_repo.get_provider_by_issuer(issuer)
        user_id = (
            identity_repo.resolve_platform_user_id(provider.id, remote.id)
            if provider is not None
            else None
        )
        if user_id is not None:
            user = identity.get_platform_user(user_id)
            if user.status is not LifecycleStatus.ENABLED:
                print("builtin_admin_binding_unavailable", file=sys.stderr)
                return 2
        else:
            # The Keycloak login carries the built-in marker but has no platform
            # binding (e.g. an earlier run failed inside the platform transaction).
            adopted = True
        subject = remote.id
    if user is None:
        with platform_connection(dsn, exclusive=True):
            provider = identity_repo.get_provider_by_issuer(issuer)
            if provider is None:
                identity.register_identity_provider(
                    name="Platform identity provider", issuer=issuer
                )
            user = identity.create_platform_user()
            with event_context(actor_id=user.id, actor_kind="human", trace_id=uuid4()):
                identity.bind_identity(platform_user_id=user.id, issuer=issuer, subject=subject)
    role = _super_admin_role(roles)
    if role is None:
        print("builtin_admin_role_unavailable", file=sys.stderr)
        return 2
    _ensure_assignment(roles, role, user.id)
    InstallationAdminRepository(dsn).seed_super_admin(user.id)
    print(
        json.dumps(
            {
                "platform_user_id": str(user.id),
                "subject": subject,
                "role_id": str(role.id),
                "created": created,
                "adopted": adopted,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
