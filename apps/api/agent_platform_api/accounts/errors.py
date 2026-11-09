"""Bounded account-administration failures; messages never carry provider detail."""


class AccountError(Exception):
    """Base error for the platform account service."""


class IdentityAdminUnavailableError(AccountError):
    """The configured identity administrator cannot answer safely."""


class AccountConflictError(AccountError):
    """The requested account state is ambiguous or already exists."""


class AccountNotFoundError(AccountError):
    """The requested account or identity binding does not exist."""


class AccountBindingUnconfirmedError(AccountError):
    """Keycloak created the login but the platform binding was not confirmed."""


class AccountValidationError(AccountError):
    """Caller-supplied account fields failed platform validation."""


class AccountRoleUnavailableError(AccountError):
    """The required platform role for the account grant is not active."""
