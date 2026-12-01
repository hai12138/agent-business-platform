from .domain import AuthorizationDecision


class LastAdministratorError(ValueError):
    """A mutation would remove the final recoverable access administrator."""


class AccessConflictError(ValueError):
    """Security state changed or violates a controlled binding/policy invariant."""


class AccessDeniedError(PermissionError):
    """The current request has no authoritative grant."""

    def __init__(self, decision: AuthorizationDecision | None = None) -> None:
        super().__init__("Access denied.")
        self.decision = decision


class TenantNotAllowedError(PermissionError):
    """The selected tenant is malformed or not among the caller's tenants."""


class TenantSelectionRequiredError(PermissionError):
    """A new tenant-owned resource needs one explicit tenant and none can be inferred."""


class CrossTenantReferenceError(ValueError):
    """A resource references a tenant-owned resource of another tenant."""
