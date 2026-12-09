import os
from dataclasses import dataclass, field

from psycopg import Error
from psycopg.conninfo import conninfo_to_dict

from agent_platform_api.authentication import KeycloakIntrospectionVerifier
from agent_platform_api.authentication.keycloak import validate_keycloak_issuer
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.reference_tenants import PostgresReferenceTenants
from agent_platform_api.persistence.tenant_resolver import PostgresTenantResolver
from agent_platform_api.tenancy_references import Guard

from .application import AccessApplication
from .casbin_adapter import CasbinAuthorizationEngine
from .development import PlatformAccessMode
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
    return _build_access_application(PlatformAccessMode.ENFORCED)


def build_development_access_application_from_environment() -> AccessApplication | None:
    """Only the explicit local-development factory calls this; no environment mode switch."""
    return _build_access_application(PlatformAccessMode.DEVELOPMENT)


def build_development_worker_authorization() -> AuthorizationService:
    """Explicit CLI activation; persisted Human actors still require current directory facts."""
    configuration = read_bootstrap_configuration_from_environment()
    if configuration is None:
        raise ValueError("development_access_unavailable")
    if configuration.environment.upper() == "PROD":
        raise ValueError("development_prod_forbidden")
    return AuthorizationService(
        CasbinAuthorizationEngine(),
        platform_access_mode=PlatformAccessMode.DEVELOPMENT,
        tenants=PostgresTenantResolver(configuration.dsn),
    )


def _build_access_application(mode: PlatformAccessMode) -> AccessApplication | None:
    configuration = read_bootstrap_configuration_from_environment()
    if configuration is None:
        return None
    if mode is PlatformAccessMode.DEVELOPMENT and configuration.environment.upper() == "PROD":
        raise ValueError("development_prod_forbidden")
    try:
        verifier = KeycloakIntrospectionVerifier(
            issuer=configuration.trusted_issuer,
            audience=os.getenv("KEYCLOAK_AUDIENCE", ""),
            client_id=os.getenv("KEYCLOAK_INTROSPECTION_CLIENT_ID", ""),
            client_secret=os.getenv("KEYCLOAK_INTROSPECTION_CLIENT_SECRET", ""),
            timeout=float(os.getenv("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", "5")),
            internal_base_url=os.getenv("KEYCLOAK_INTERNAL_BASE_URL") or None,
        )
    except (ValueError, OSError):
        return None
    return AccessApplication(
        PostgresAccessRepository(configuration.dsn),
        PostgresPrincipalDirectory(configuration.dsn),
        verifier,
        AuthorizationService(
            CasbinAuthorizationEngine(),
            platform_access_mode=mode,
            tenants=PostgresTenantResolver(configuration.dsn),
        ),
        environment=configuration.environment,
        references=Guard(PostgresReferenceTenants(configuration.dsn)),
    )
