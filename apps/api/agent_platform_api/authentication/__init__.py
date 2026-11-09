"""Provider-neutral authentication seam and its supported Keycloak adapter."""

from .contract import (
    AccountNotProvisionedError,
    AuthenticatedExternalIdentity,
    AuthenticationError,
    AuthenticationVerifier,
    IdentityProviderUnavailableError,
)
from .keycloak import KeycloakIntrospectionVerifier

__all__ = [
    "AccountNotProvisionedError",
    "AuthenticatedExternalIdentity",
    "AuthenticationError",
    "AuthenticationVerifier",
    "IdentityProviderUnavailableError",
    "KeycloakIntrospectionVerifier",
]
