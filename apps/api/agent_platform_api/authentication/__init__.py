"""Provider-neutral authentication seam and its supported Keycloak adapter."""

from .contract import (
    AuthenticatedExternalIdentity,
    AuthenticationError,
    AuthenticationVerifier,
)
from .keycloak import KeycloakIntrospectionVerifier

__all__ = [
    "AuthenticatedExternalIdentity",
    "AuthenticationError",
    "AuthenticationVerifier",
    "KeycloakIntrospectionVerifier",
]
