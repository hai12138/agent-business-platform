class OrganizationError(Exception):
    """Base error exposed by the organization application interface."""


class OrganizationNotFoundError(OrganizationError):
    """The requested organization resource does not exist."""


class OrganizationConflictError(OrganizationError):
    """The requested change conflicts with existing organization state."""


class OrganizationHierarchyError(OrganizationConflictError):
    """The requested parent relationship is invalid."""


class OrganizationCodedConflictError(OrganizationConflictError):
    """A conflict that exposes a stable public code."""

    code = "organization_conflict"


class UnitHasChildrenError(OrganizationCodedConflictError):
    code = "unit_has_children"


class UnitHasActiveMembersError(OrganizationCodedConflictError):
    code = "unit_has_active_members"


class OrganizationHasUnitsError(OrganizationCodedConflictError):
    code = "organization_has_units"


class MembershipNotActiveError(OrganizationCodedConflictError):
    code = "membership_not_active"


class PrimaryMembershipChangedError(OrganizationCodedConflictError):
    code = "primary_membership_changed"
