import os
from dataclasses import dataclass, field

from psycopg import Error
from psycopg.conninfo import conninfo_to_dict

from agent_platform_api.authentication import KeycloakIntrospectionVerifier
from agent_platform_api.authentication.keycloak import validate_keycloak_issuer
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository

from .application import AccessApplication
from .casbin_adapter import CasbinAuthorizationEngine
from .service import AuthorizationService


@dataclass(frozen=True, slots=True)
class BootstrapConfiguration:
    dsn: str = field(repr=False)
    trusted_issuer: str
    environment: str


def read_bootstrap_configuration_from_environment() -> BootstrapConfiguration | None:
    """Read explicit operator targets without opening a database or identity-provider connection."""
    dsn = os.getenv("PLATFORM_DATABASE_URL", "")
    issuer = os.getenv("KEYCLOAK_ISSUER", "")
    environment = os.getenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", "default")
    if (
        not dsn.strip()
        or not environment
        or environment != environment.strip()
        or len(environment) > 64
        or "\x00" in environment
    ):
        return None
    try:
        target = conninfo_to_dict(dsn)
        if (
            not target.get("dbname")
            or not target.get("user")
            or not (target.get("host") or target.get("hostaddr"))
        ):
            return None
        validate_keycloak_issuer(issuer)
    except (Error, ValueError):
        return None
    return BootstrapConfiguration(dsn, issuer, environment)


def build_access_application_from_environment() -> AccessApplication | None:
    """Missing/invalid security configuration is unavailable, never an authorization bypass."""
    configuration = read_bootstrap_configuration_from_environment()
    if configuration is None:
        return None
    try:
        verifier = KeycloakIntrospectionVerifier(
            issuer=configuration.trusted_issuer,
            audience=os.getenv("KEYCLOAK_AUDIENCE", ""),
            client_id=os.getenv("KEYCLOAK_INTROSPECTION_CLIENT_ID", ""),
            client_secret=os.getenv("KEYCLOAK_INTROSPECTION_CLIENT_SECRET", ""),
            timeout=float(os.getenv("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", "5")),
        )
    except (ValueError, OSError):
        return None
    return AccessApplication(
        PostgresAccessRepository(configuration.dsn),
        PostgresPrincipalDirectory(configuration.dsn),
        verifier,
        AuthorizationService(CasbinAuthorizationEngine()),
        environment=configuration.environment,
    )
