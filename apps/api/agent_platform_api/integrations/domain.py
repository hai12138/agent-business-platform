from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from agent_platform_api.capability.models import ContractModel

from .configuration import CallbackBinding, MysqlBinding, PgBinding, RestBinding

SourceKind = Literal["rest", "postgresql", "mysql", "event"]


class DataSource(ContractModel):
    id: UUID
    name: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00]+$")
    kind: SourceKind
    revision: int = Field(ge=1)
    enabled: bool = True
    created_at: datetime
    updated_at: datetime


BindingConfiguration = Annotated[
    RestBinding | PgBinding | MysqlBinding | CallbackBinding, Field(discriminator="kind")
]
binding_adapter: TypeAdapter[BindingConfiguration] = TypeAdapter(BindingConfiguration)


class IntegrationEvent(ContractModel):
    id: UUID
    source_id: UUID
    binding_id: UUID | None = None
    operation: str
    revision: int
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime
