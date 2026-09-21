class OrganizationError(Exception):
    """Base error exposed by the organization application interface."""


class OrganizationNotFoundError(OrganizationError):
    """The requested organization resource does not exist."""


class OrganizationConflictError(OrganizationError):
    """The requested change conflicts with existing organization state."""


class OrganizationHierarchyError(OrganizationConflictError):
    """The requested parent relationship is invalid."""
