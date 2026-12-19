import os
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID


class CredentialUnavailable(ValueError):
    def __init__(self) -> None:
        super().__init__("credential_unavailable")


@dataclass(frozen=True)
class CredentialMaterial:
    """Adapter-private ephemeral material; never serialize into platform contracts or logs."""

    bearer_token: str | None = field(default=None, repr=False)
    database_password: str | None = field(default=None, repr=False)
    callback_secret: str | None = field(default=None, repr=False)
    api_key: str | None = field(default=None, repr=False)
    api_key_name: str | None = None
    api_key_in: str | None = None
    basic_username: str | None = field(default=None, repr=False)
    basic_password: str | None = field(default=None, repr=False)


class CredentialPort(Protocol):
    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial: ...


class EnvironmentCredentialResolver:
    """Operator-supplied reference map; clients cannot select environment variable names."""

    def __init__(self, bindings: dict[tuple[UUID, str], tuple[str, str]]) -> None:
        self._bindings = dict(bindings)

    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial:
        binding = self._bindings.get((credential_id, environment))
        if binding is None:
            raise CredentialUnavailable()
        kind, name = binding
        value = os.environ.get(name)
        if not value or "\x00" in value:
            raise CredentialUnavailable()
        if kind == "bearer":
            return CredentialMaterial(bearer_token=value)
        if kind == "database_password":
            return CredentialMaterial(database_password=value)
        if kind == "callback_secret":
            return CredentialMaterial(callback_secret=value)
        if kind == "api_key":
            return CredentialMaterial(api_key=value)
        if kind == "basic":
            user, separator, password = value.partition(":")
            if not separator or not user:
                raise CredentialUnavailable()
            return CredentialMaterial(basic_username=user, basic_password=password)
        raise CredentialUnavailable()
