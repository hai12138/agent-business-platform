"""Bounded account-administration failures; messages never carry provider detail."""


class AccountError(Exception):
    """Base error for the platform account service."""


class IdentityAdminUnavailableError(AccountError):
    """The configured identity administrator cannot answer safely."""


class AccountConflictError(AccountError):
    """The requested account state is ambiguous or already exists."""


class PersonRemovalError(AccountError):
    """A person cannot be deleted; `code` is the stable public reason."""

    def __init__(self, code: str, open_tasks: int = 0) -> None:
        super().__init__(code)
        self.code = code
        self.open_tasks = open_tasks


class AccountNotFoundError(AccountError):
    """The requested account or identity binding does not exist."""


class AccountBindingUnconfirmedError(AccountError):
    """Keycloak created the login but the platform binding was not confirmed."""


class AccountValidationError(AccountError):
    """Caller-supplied account fields failed platform validation."""


class AccountRoleUnavailableError(AccountError):
    """The required platform role for the account grant is not active."""


class AccountTypeError(AccountError):
    """An account-type rule forbids the operation; `code` is the stable public reason."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code
