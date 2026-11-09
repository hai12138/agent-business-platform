from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class AuthenticatedExternalIdentity:
    """Verified external key only; platform binding determines principal kind and ID."""

    issuer: str
    subject: str
    client_id: str | None = None


class AuthenticationError(Exception):
    """Safe public failure; never contains the token, secret or provider response."""

    def __init__(self) -> None:
        super().__init__("Authentication failed")


class IdentityProviderUnavailableError(AuthenticationError):
    """The trusted identity provider could not answer introspection."""


class AccountNotProvisionedError(AuthenticationError):
    """A verified identity has no unique enabled human platform binding."""


class AuthenticationVerifier(Protocol):
    def verify(self, token: str) -> AuthenticatedExternalIdentity: ...
