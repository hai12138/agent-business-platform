class IdentityError(Exception):
    """Base error exposed by the identity application interface."""


class IdentityNotFoundError(IdentityError):
    """The requested identity resource does not exist."""


class IdentityConflictError(IdentityError):
    """The requested identity would violate a uniqueness invariant."""


class PrincipalDisabledError(IdentityError):
    """The principal exists but cannot participate in a new request."""
