"""Non-sending policy resolution and metadata-only usage receipts."""

from collections.abc import Callable
from dataclasses import asdict
from typing import Literal
from uuid import UUID

from psycopg.rows import dict_row
from pydantic import AwareDatetime

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.provider_execution.policy_limits import PolicyUsageRepository

from .domain import Limits, MetadataError, PolicyConfiguration
from .execution import PolicyRecords, resolve_policy


class ExecutionRoute(Definition):
    task: str
    model: ResourceReference
    model_name: str | None = None
    limits: Limits | None = None
    state: Literal["configured", "runtime_bound", "unavailable"]
    reason: str | None = None


class ModelCallRead(Definition):
    id: UUID
    policy_revision: int
    model: ResourceReference
    created_at: AwareDatetime
    state: Literal["pending", "passed", "unknown", "blocked"]
    evidence_kind: Literal["real_provider", "synthetic_transport"] | None
    currency: str
    reserved_minor_units: int
    cost_minor_units: int | None
    input_tokens: int | None
    output_tokens: int | None
    trace_id: UUID


class ModelExecutionRead(Definition):
    policy: ResourceReference
    routes: tuple[ExecutionRoute, ...]
    usage: dict[str, int | tuple[str, ...]]
    calls: tuple[ModelCallRead, ...]
    call_limit: Literal[25] = 25
    accounting_timezone: Literal["UTC"] = "UTC"
    token_reservation: Literal["full_model_context_plus_output"] = "full_model_context_plus_output"


def execution_read(
    dsn: str,
    records: PolicyRecords,
    reference: ResourceReference,
    configuration: PolicyConfiguration,
    runtime_bound: Callable[[ResourceReference], bool] | None = None,
) -> ModelExecutionRead:
    routes = []
    for task, model in configuration.bindings.items():
        try:
            resolved = resolve_policy(records, reference, task)
            bound = bool(task == "fast" and runtime_bound and runtime_bound(reference))
            routes.append(
                ExecutionRoute(
                    task=task,
                    model=model,
                    model_name=resolved.configuration.name,
                    limits=resolved.limits,
                    state="runtime_bound" if bound else "configured",
                    reason=None if bound else "runtime_binding_unavailable",
                )
            )
        except (MetadataError, AgentError) as error:
            routes.append(
                ExecutionRoute(task=task, model=model, state="unavailable", reason=str(error))
            )
    with platform_connection(dsn, row_factory=dict_row) as connection:
        rows = connection.execute(
            """SELECT c.id,a.policy_revision,a.registry_id,a.registry_revision,c.created_at,
              COALESCE(f.status,'pending') state,f.evidence_kind,
              a.payload->'configuration'->>'currency' currency,c.reserved_minor_units,
              f.cost_minor_units,f.input_tokens,f.output_tokens,c.trace_id
              FROM platform_provider_execution.claim c
              JOIN platform_provider_execution.admission a ON a.id=c.admission_id
              LEFT JOIN platform_provider_execution.completion f ON f.claim_id=c.id
              WHERE a.policy_id=%s ORDER BY c.created_at DESC,c.id DESC LIMIT 25""",
            (reference.resource_id,),
        ).fetchall()
    calls = []
    for row in rows:
        model = ResourceReference(
            resource_id=row.pop("registry_id"), version=str(row.pop("registry_revision"))
        )
        calls.append(ModelCallRead.model_validate({**row, "model": model}))
    return ModelExecutionRead(
        policy=reference,
        routes=tuple(routes),
        usage=asdict(PolicyUsageRepository(dsn).usage(reference.resource_id)),
        calls=tuple(calls),
    )
