"""Synthetic IdP HTTP plus real platform middleware/PG; not a real Keycloak logout proof."""

import pytest
from test_access_http import access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_authentication import introspection_endpoint

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_same_access_token_fails_next_protected_request_after_idp_revocation(database: str) -> None:
    with introspection_endpoint() as endpoint:
        identities = IdentityService(PostgresIdentityRepository(database))
        human = identities.create_platform_user()
        identities.register_identity_provider(name="Synthetic logout HTTP", issuer=endpoint.issuer)
        identities.bind_identity(
            platform_user_id=human.id, issuer=endpoint.issuer, subject="external-subject"
        )
        repository = PostgresAccessRepository(database)
        repository.bootstrap(human.id, trusted_issuer=endpoint.issuer)
        access = AccessApplication(
            repository,
            PostgresPrincipalDirectory(database),
            endpoint.verifier(),
            AuthorizationService(CasbinAuthorizationEngine()),
        )
        roles = PlatformRoleService(PostgresPlatformRoleRepository(database))
        app = create_app(
            identities,
            OrganizationService(PostgresOrganizationRepository(database)),
            roles,
            BusinessRoleService(PostgresBusinessRoleRepository(database)),
            access_application=access,
        )
        credential = bearer("synthetic-same-access-token")
        assert access_request(app, "GET", "/v1/access/session", headers=credential)[0] == 200
        assert access_request(app, "GET", "/v1/platform-roles", headers=credential)[0] == 200
        before = roles.list_roles()
        # The test supplies inactive status; actual Keycloak session termination is a separate gate.
        endpoint.claims = {"active": False}
        assert access_request(app, "GET", "/v1/access/session", headers=credential)[0] == 401
        assert access_request(app, "GET", "/v1/platform-roles", headers=credential)[0] == 401
        assert (
            access_request(
                app,
                "POST",
                "/v1/platform-roles",
                {"code": "must-not-exist", "name": "Denied"},
                credential,
            )[0]
            == 401
        )
        assert roles.list_roles() == before
        assert len(endpoint.received) == 5
        assert all(row[2]["token"] == ["synthetic-same-access-token"] for row in endpoint.received)
