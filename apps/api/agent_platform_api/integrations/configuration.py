import ipaddress
import re
from typing import Literal, Self
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, model_validator

from agent_platform_api.capability.mapping import MappingDefinition
from agent_platform_api.capability.models import ContractModel
from agent_platform_api.environment import Environment

from .network import plaintext_allowed

TlsMode = Literal["verify-full", "require", "disable"]


class RestBinding(ContractModel):
    """Reviewed adapter configuration, not a Business or Enterprise Capability payload."""

    id: UUID
    kind: Literal["rest"] = "rest"
    revision: int = Field(ge=1)
    source_id: UUID
    environment: Environment = "TEST"
    origin: str = Field(max_length=500)
    path: str = Field(max_length=1000)
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    approved_addresses: tuple[str, ...] = Field(min_length=1, max_length=20)
    enabled: bool = True
    authentication: Literal["none", "bearer", "api_key", "basic"] = "none"
    api_key_in: Literal["header", "query"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    api_key_name: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_\-]{1,64}$")
    timeout_seconds: int = Field(default=30, ge=5, le=120)
    credential_ref: UUID | None = None
    request_mapping: MappingDefinition | None = Field(default=None, exclude_if=lambda v: v is None)
    response_mapping: MappingDefinition | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def bounded_endpoint(self) -> Self:
        if (self.authentication != "none") != (self.credential_ref is not None):
            raise ValueError("authentication requires a controlled credential reference")
        if self.api_key_name is not None and self.authentication != "api_key":
            raise ValueError("a key name belongs to API key authentication")
        parsed = urlsplit(self.origin)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("origin must not contain credentials, path or parameters")
        if (
            not self.path.startswith("/")
            or self.path.startswith("//")
            or any(char in self.path for char in ("?", "#", "\r", "\n", "\x00", "\\"))
        ):
            raise ValueError("fixed relative path required")
        for address in self.approved_addresses:
            ip = ipaddress.ip_address(address)
            if ip.is_unspecified or ip.is_multicast or ip.is_link_local:
                raise ValueError("unsafe destination")
        if parsed.scheme == "http" and not (
            self.environment == "TEST" and plaintext_allowed(self.approved_addresses)
        ):
            raise ValueError("TLS required unless every address is loopback or on a private network")
        return self


class PgFilter(ContractModel):
    column: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    input_field: str = Field(min_length=1, max_length=100)


class PgWrite(PgFilter):
    """Explicit input-to-column mapping for one approved insert operation."""


class PgBinding(ContractModel):
    """Reviewed allowlisted relation/columns, never raw SQL or a Business DB connection."""

    id: UUID
    kind: Literal["postgresql"] = "postgresql"
    revision: int = Field(ge=1)
    source_id: UUID
    environment: Environment = "TEST"
    host: str = Field(min_length=1, max_length=253, pattern="^[A-Za-z0-9.:-]+$")
    port: int = Field(ge=1, le=65535)
    database: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    username: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    credential_ref: UUID
    approved_addresses: tuple[str, ...] = Field(min_length=1, max_length=20)
    schema_name: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    table_name: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    columns: tuple[str, ...] = Field(min_length=1, max_length=100)
    filters: tuple[PgFilter, ...] = Field(default=(), max_length=100)
    operation: Literal["select", "insert"] = "select"
    writes: tuple[PgWrite, ...] = Field(default=(), max_length=100)
    idempotency_column: str | None = Field(default=None, pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    row_limit: int = Field(default=100, ge=1, le=1000)
    enabled: bool = True
    tls: TlsMode = Field(default="verify-full", exclude_if=lambda value: value == "verify-full")
    response_mapping: MappingDefinition | None = Field(default=None, exclude_if=lambda v: v is None)

    @classmethod
    def _valid_identifier(cls, value: str) -> bool:
        import re

        return re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", value) is not None

    @model_validator(mode="after")
    def allowlisted_relation(self) -> Self:
        if self.operation == "select" and (self.writes or self.idempotency_column):
            raise ValueError("Query cannot declare writes")
        if self.operation == "insert" and (
            not self.writes or not self.idempotency_column or self.filters
        ):
            raise ValueError("Action requires explicit writes and unique idempotency column")
        if len({w.input_field for w in self.writes}) != len(self.writes) or len(
            {w.column for w in self.writes}
        ) != len(self.writes):
            raise ValueError("duplicate write mapping")
        if self.idempotency_column in {w.column for w in self.writes}:
            raise ValueError("idempotency column cannot come from payload")
        if (
            self.schema_name.lower().startswith(("pg_", "platform_"))
            or self.schema_name.lower() in ("information_schema", "keycloak", "flowable")
            or self.table_name.lower().startswith("act_")
            or self.database.lower() in ("platform", "keycloak", "flowable", "s1_identity_test")
        ):
            raise ValueError("private or platform database access prohibited")
        if len(set(self.columns)) != len(self.columns) or not all(
            self._valid_identifier(c) for c in self.columns
        ):
            raise ValueError("explicit unique columns required")
        if len({f.input_field for f in self.filters}) != len(self.filters):
            raise ValueError("duplicate filter mapping")
        for address in self.approved_addresses:
            ip = ipaddress.ip_address(address)
            if ip.is_unspecified or ip.is_multicast or ip.is_link_local:
                raise ValueError("unsafe destination")
        if self.tls != "verify-full" and not plaintext_allowed(self.approved_addresses):
            raise ValueError("unencrypted or unverified TLS only on private networks")
        return self


class MysqlBinding(ContractModel):
    """Reviewed allowlisted table/columns of one MySQL database (schema = database)."""

    id: UUID
    kind: Literal["mysql"] = "mysql"
    revision: int = Field(ge=1)
    source_id: UUID
    environment: Environment = "TEST"
    host: str = Field(min_length=1, max_length=253, pattern="^[A-Za-z0-9.:-]+$")
    port: int = Field(default=3306, ge=1, le=65535)
    database: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_$]{0,63}$")
    username: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_.$-]{0,31}$")
    credential_ref: UUID
    approved_addresses: tuple[str, ...] = Field(min_length=1, max_length=20)
    table_name: str = Field(pattern="^[A-Za-z_][A-Za-z0-9_$]{0,63}$")
    columns: tuple[str, ...] = Field(min_length=1, max_length=100)
    filters: tuple[PgFilter, ...] = Field(default=(), max_length=100)
    operation: Literal["select", "insert"] = "select"
    writes: tuple[PgWrite, ...] = Field(default=(), max_length=100)
    idempotency_column: str | None = Field(default=None, pattern="^[A-Za-z_][A-Za-z0-9_]{0,62}$")
    row_limit: int = Field(default=100, ge=1, le=1000)
    enabled: bool = True
    tls: TlsMode = Field(default="verify-full", exclude_if=lambda value: value == "verify-full")
    response_mapping: MappingDefinition | None = Field(default=None, exclude_if=lambda v: v is None)

    @property
    def schema_name(self) -> str:
        return self.database

    @model_validator(mode="after")
    def allowlisted_relation(self) -> Self:
        if self.operation == "select" and (self.writes or self.idempotency_column):
            raise ValueError("Query cannot declare writes")
        if self.operation == "insert" and (
            not self.writes or not self.idempotency_column or self.filters
        ):
            raise ValueError("Action requires explicit writes and unique idempotency column")
        if len({w.input_field for w in self.writes}) != len(self.writes) or len(
            {w.column for w in self.writes}
        ) != len(self.writes):
            raise ValueError("duplicate write mapping")
        if self.idempotency_column in {w.column for w in self.writes}:
            raise ValueError("idempotency column cannot come from payload")
        if self.database.lower() in (
            "mysql",
            "sys",
            "information_schema",
            "performance_schema",
            "platform",
            "keycloak",
            "flowable",
            "ragflow",
            "rag_flow",
        ) or self.table_name.lower().startswith(("act_", "platform_")):
            raise ValueError("private or platform database access prohibited")
        if len(set(self.columns)) != len(self.columns) or not all(
            re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", c) for c in self.columns
        ):
            raise ValueError("explicit unique columns required")
        if len({f.input_field for f in self.filters}) != len(self.filters):
            raise ValueError("duplicate filter mapping")
        for address in self.approved_addresses:
            ip = ipaddress.ip_address(address)
            if ip.is_unspecified or ip.is_multicast or ip.is_link_local:
                raise ValueError("unsafe destination")
        if self.tls != "verify-full" and not plaintext_allowed(self.approved_addresses):
            raise ValueError("unencrypted or unverified TLS only on private networks")
        return self


class CallbackBinding(ContractModel):
    id: UUID
    kind: Literal["event"] = "event"
    source_id: UUID
    revision: int = Field(ge=1)
    environment: Environment = "TEST"
    service_identity_id: UUID
    signing_credential_ref: UUID
    enabled: bool = True
