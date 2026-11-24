from dataclasses import dataclass
from typing import Literal, Protocol
from unicodedata import category
from uuid import UUID


class AccountLabelError(RuntimeError):
    def __init__(self, code: str, status_code: int = 403) -> None:
        super().__init__(code)
        self.code, self.status_code = code, status_code


def username(value: object) -> str | None:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= 256
        or value != value.strip()
        or any(category(character) in ("Cc", "Cf", "Cs") for character in value)
    ):
        return None
    return value


@dataclass(frozen=True, slots=True)
class AccountLabel:
    platform_user_id: UUID
    username: str | None
    deleted: bool = False

    @property
    def status(self) -> Literal["available", "unavailable", "deleted"]:
        if self.deleted:
            return "deleted"
        return "unavailable" if self.username is None else "available"


class AccountSource(Protocol):
    def subject(self, user_id: UUID) -> str | None:
        """Return only the uniquely resolved enabled Human binding at the trusted issuer."""
        ...

    def profile_name(self, user_id: UUID) -> str | None:
        """Return the retained profile name of a deleted Human, if any."""
        ...


class AccountReader(Protocol):
    def read(self, subjects: tuple[str, ...], deadline: float) -> dict[str, str | None]:
        """One bounded batch at the configured issuer; honor the absolute monotonic deadline."""
        ...
