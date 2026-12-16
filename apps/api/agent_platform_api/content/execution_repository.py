"""Normal knowledge journal. No DDL, transport, credentials or automatic dispatch here."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.content_repository import PostgresContentRepository

from .execution_domain import (
    BudgetUsage,
    DispatchPlan,
    DispatchResult,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
    ExecutionState,
    Status,
    allows_transition,
)

SCHEMA = "platform_knowledge_execution"
ABANDONED = "platform_content.abandoned_knowledge_command"


class PostgresKnowledgeExecution:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.content = PostgresContentRepository(dsn)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def now(self) -> datetime:
        with platform_connection(self.dsn) as c:
            row = c.execute("SELECT clock_timestamp()").fetchone()
        if row is None or not isinstance(row[0], datetime):
            raise ExecutionError()
        return row[0]

    def budget(self, identity: UUID) -> ExecutionBudget:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.budget WHERE id=%s FOR UPDATE", (identity,)
            ).fetchone()
        if row is None:
            raise ExecutionError("knowledge_budget_not_found")
        return ExecutionBudget.model_validate(row[0])

    def budget_receipt(self, owner: UUID, key: UUID) -> ExecutionBudget | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.budget WHERE owner_id=%s AND idempotency_key=%s",
                (owner, key),
            ).fetchone()
        return ExecutionBudget.model_validate(row[0]) if row else None

    def save_budget(self, value: ExecutionBudget, asset_id: UUID) -> ExecutionBudget:
        with platform_connection(self.dsn) as c:
            previous = self.budget_receipt(value.owner_id, value.idempotency_key)
            if previous:
                excluded = {"id", "trace_id", "created_at"}
                if previous.model_dump(exclude=excluded) != value.model_dump(exclude=excluded):
                    raise ExecutionError("knowledge_idempotency_conflict")
                return previous
            row = c.execute(
                "SELECT asset_id,configuration_digest FROM platform_content.configured_generation "
                "WHERE id=%s",
                (value.generation_id,),
            ).fetchone()
            if row is None or row != (asset_id, value.configuration_digest):
                raise ExecutionError("knowledge_budget_context")
            now = self.now()
            if not value.created_at <= now < value.expires_at:
                raise ExecutionError("knowledge_budget_expired")
            event = self.content.event(
                "knowledge_execution.budget", asset_id, value.owner_id, value.trace_id
            )
            c.execute(
                f"INSERT INTO {SCHEMA}.budget "
                "(id,owner_id,generation_id,idempotency_key,payload,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.owner_id,
                    value.generation_id,
                    value.idempotency_key,
                    Jsonb(value.model_dump(mode="json")),
                    event,
                ),
            )
        return value

    def command(self, identity: UUID) -> ExecutionCommand:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.command WHERE id=%s FOR UPDATE", (identity,)
            ).fetchone()
        if row is None:
            raise ExecutionError("knowledge_command_not_found")
        return ExecutionCommand.model_validate(row[0])

    def receipt(self, actor: UUID, asset: UUID, key: UUID) -> ExecutionCommand | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.command WHERE actor_id=%s AND asset_id=%s "
                "AND idempotency_key=%s",
                (actor, asset, key),
            ).fetchone()
        return ExecutionCommand.model_validate(row[0]) if row else None

    def _event(self, operation: str, command: ExecutionCommand) -> UUID:
        return self.content.event(
            "knowledge_execution." + operation,
            command.asset_id,
            command.actor_id,
            command.trace_id,
        )

    def record_egress(self, command: ExecutionCommand, revisions: dict[str, int]) -> None:
        """Traceability: the egress policy revisions actually checked for this command."""
        self.content.event(
            "knowledge_execution.egress_checked",
            command.asset_id,
            command.actor_id,
            command.trace_id,
            {"command_id": str(command.id)}
            | {f"egress_{role}_revision": revision for role, revision in revisions.items()},
        )

    def _state(self, value: ExecutionState, command: ExecutionCommand) -> None:
        with platform_connection(self.dsn) as c:
            c.execute(
                f"INSERT INTO {SCHEMA}.state(command_id,revision,payload,event_id) "
                "VALUES (%s,%s,%s,%s)",
                (
                    value.command_id,
                    value.revision,
                    Jsonb(value.model_dump(mode="json")),
                    self._event("state", command),
                ),
            )

    def enqueue(self, value: ExecutionCommand, delegated: bool = False) -> ExecutionCommand:
        with platform_connection(self.dsn) as c:
            previous = self.receipt(value.actor_id, value.asset_id, value.idempotency_key)
            if previous:
                excluded = {"id", "trace_id", "created_at"}
                if previous.model_dump(exclude=excluded) != value.model_dump(exclude=excluded):
                    raise ExecutionError("knowledge_idempotency_conflict")
                return previous
            budget = self.budget(value.budget_id)
            if (
                budget.generation_id != value.generation_id
                or budget.configuration_digest != value.configuration_digest
                or budget.kind != value.kind
                or (
                    budget.owner_id != value.actor_id
                    and budget.audience == "owner"
                    and not delegated
                )
                or not budget.created_at <= self.now() < budget.expires_at
            ):
                raise ExecutionError("knowledge_budget_context")
            c.execute(
                f"INSERT INTO {SCHEMA}.command (id,actor_id,asset_id,generation_id,budget_id,"
                "engine_id,idempotency_key,payload,status,revision,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'queued',1,%s)",
                (
                    value.id,
                    value.actor_id,
                    value.asset_id,
                    value.generation_id,
                    value.budget_id,
                    value.engine_id,
                    value.idempotency_key,
                    Jsonb(value.model_dump(mode="json")),
                    self._event("queued", value),
                ),
            )
            self._state(
                ExecutionState(
                    command_id=value.id, revision=1, status="queued", created_at=self.now()
                ),
                value,
            )
        return value

    def state(self, identity: UUID) -> ExecutionState:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT s.payload FROM {SCHEMA}.state s JOIN {SCHEMA}.command c "
                "ON c.id=s.command_id AND c.revision=s.revision WHERE c.id=%s",
                (identity,),
            ).fetchone()
        if row is None:
            raise ExecutionError("knowledge_command_not_found")
        return ExecutionState.model_validate(row[0])

    def active(self, engine_id: UUID) -> ExecutionCommand | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.command WHERE engine_id=%s "
                "AND status IN ('running','waiting_engine','unknown')",
                (engine_id,),
            ).fetchone()
        return ExecutionCommand.model_validate(row[0]) if row else None

    def abandon(self, identity: UUID, reason: str) -> None:
        """Record that nobody waits for this command again (idempotent). It lets the command be
        marked failed although a dispatch outcome is unknown; the dispatch facts are not touched."""
        with platform_connection(self.dsn) as c:
            c.execute(
                f"INSERT INTO {ABANDONED} (command_id,reason) VALUES (%s,%s) "
                "ON CONFLICT DO NOTHING",
                (identity, reason),
            )

    def next_queued(self, engine_id: UUID) -> ExecutionCommand | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload FROM {SCHEMA}.command WHERE engine_id=%s AND status='queued' "
                "ORDER BY payload->>'created_at',id LIMIT 1",
                (engine_id,),
            ).fetchone()
        return ExecutionCommand.model_validate(row[0]) if row else None

    def transition(
        self,
        identity: UUID,
        expected_revision: int,
        status: Status,
        *,
        diagnostic_code: str | None = None,
        result: dict[str, object] | None = None,
    ) -> ExecutionState:
        with platform_connection(self.dsn) as c:
            command = self.command(identity)
            before = self.state(identity)
            if before.revision != expected_revision or not allows_transition(before.status, status):
                raise ExecutionError("knowledge_state_conflict")
            if status in ("running", "waiting_engine", "unknown"):
                active = self.active(command.engine_id)
                if active and active.id != identity:
                    raise ExecutionError("knowledge_engine_busy")
            if status in ("completed", "failed") or before.status == "unknown":
                kept = c.execute("SELECT to_regclass(%s) IS NOT NULL", (ABANDONED,)).fetchone()
                given_up = (
                    f"AND NOT EXISTS (SELECT 1 FROM {ABANDONED} ab "
                    "WHERE ab.command_id=d.command_id) "
                    if kept and kept[0]
                    else ""
                )
                unresolved = c.execute(
                    f"SELECT 1 FROM {SCHEMA}.dispatch d "
                    f"JOIN {SCHEMA}.claim cl ON cl.dispatch_id=d.id "
                    f"LEFT JOIN {SCHEMA}.result r ON r.dispatch_id=d.id WHERE d.command_id=%s "
                    "AND (r.dispatch_id IS NULL OR r.payload->>'disposition'='unknown') "
                    f"AND NOT EXISTS (SELECT 1 FROM {SCHEMA}.engine_recovery er "
                    "WHERE er.dispatch_id=d.id) " + given_up + "LIMIT 1",
                    (identity,),
                ).fetchone()
                if unresolved:
                    raise ExecutionError("knowledge_unresolved_dispatch")
            value = ExecutionState(
                command_id=identity,
                revision=before.revision + 1,
                status=status,
                diagnostic_code=diagnostic_code,
                result=result,
                created_at=self.now(),
            )
            c.execute(
                f"UPDATE {SCHEMA}.command SET status=%s,revision=%s WHERE id=%s",
                (status, value.revision, identity),
            )
            self._state(value, command)
        return value

    def usage(self, budget_id: UUID) -> BudgetUsage:
        with platform_connection(self.dsn) as c:
            self.budget(budget_id)
            rows = c.execute(
                f"SELECT d.payload,r.payload FROM {SCHEMA}.dispatch d "
                f"JOIN {SCHEMA}.command c ON c.id=d.command_id "
                f"LEFT JOIN {SCHEMA}.result r ON r.dispatch_id=d.id "
                "WHERE c.budget_id=%s AND d.kind='embedding'",
                (budget_id,),
            ).fetchall()
        count = size = tokens = cost = 0
        for plan_data, result_data in rows:
            plan = DispatchPlan.model_validate(plan_data)
            completion = DispatchResult.model_validate(result_data) if result_data else None
            count += 1
            size += plan.input_bytes
            if completion and completion.disposition == "cancelled":
                continue
            tokens += (
                completion.actual_tokens
                if completion and completion.actual_tokens is not None
                else plan.max_tokens
            )
            cost += (
                completion.actual_cost_minor
                if completion and completion.actual_cost_minor is not None
                else plan.max_cost_minor
            )
        return BudgetUsage(requests=count, input_bytes=size, tokens=tokens, cost_minor=cost)

    def dispatch(self, identity: UUID) -> tuple[DispatchPlan, bytes]:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload,request_body FROM {SCHEMA}.dispatch WHERE id=%s FOR UPDATE",
                (identity,),
            ).fetchone()
        if row is None:
            raise ExecutionError("knowledge_dispatch_not_found")
        return DispatchPlan.model_validate(row[0]), bytes(row[1])

    def embedding_origin(
        self, command: ExecutionCommand, budget: ExecutionBudget, request_digest: str
    ) -> DispatchPlan | None:
        """The earliest SUCCEEDED dispatch of this exact input (engine, model, digest) in any
        command. An unknown or failed one is never reusable and must not shut the input out for
        ever: a later, explicit command dispatches it afresh (its own claim and charge)."""
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT d.payload FROM {SCHEMA}.dispatch d "
                f"JOIN {SCHEMA}.command k ON k.id=d.command_id "
                f"JOIN {SCHEMA}.budget b ON b.id=k.budget_id "
                f"JOIN {SCHEMA}.result r ON r.dispatch_id=d.id "
                "WHERE d.kind='embedding' AND d.request_digest=%s AND k.engine_id=%s "
                "AND b.payload->'model'=%s AND r.payload->>'disposition'='succeeded' "
                "ORDER BY d.payload->>'created_at', d.id LIMIT 1",
                (request_digest, command.engine_id, Jsonb(budget.model.model_dump(mode="json"))),
            ).fetchone()
        return DispatchPlan.model_validate(row[0]) if row else None

    def reuse_embedding(self, command: ExecutionCommand, origin: UUID) -> bytes:
        """Retain attribution without a new provider reservation, claim or charge."""
        with platform_connection(self.dsn) as c:
            plan, _ = self.dispatch(origin)
            previous = self.command(plan.command_id)
            if (
                plan.kind != "embedding"
                or previous.engine_id != command.engine_id
                or self.budget(previous.budget_id).model != self.budget(command.budget_id).model
            ):
                raise ExecutionError("knowledge_embedding_origin_mismatch")
            retained = self.result(origin)
            if not retained or retained[0].disposition != "succeeded" or retained[1] is None:
                raise ExecutionError("knowledge_dispatch_unknown")
            if (
                previous.id != command.id
                and not c.execute(
                    f"SELECT 1 FROM {SCHEMA}.embedding_reuse "
                    "WHERE command_id=%s AND dispatch_id=%s",
                    (command.id, origin),
                ).fetchone()
            ):
                c.execute(
                    f"INSERT INTO {SCHEMA}.embedding_reuse(command_id,dispatch_id,event_id) "
                    "VALUES (%s,%s,%s)",
                    (command.id, origin, self._event("embedding_reused", command)),
                )
            return retained[1]

    def engine_response(self, identity: UUID) -> bytes | None:
        plan, _ = self.dispatch(identity)
        if plan.kind != "engine":
            raise ExecutionError("knowledge_recovery_kind")
        result = self.result(identity)
        if result and result[0].disposition in ("succeeded", "acknowledged"):
            return result[1]
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT recovered_response FROM {SCHEMA}.engine_recovery WHERE dispatch_id=%s",
                (identity,),
            ).fetchone()
        return bytes(row[0]) if row else None

    def recover_engine(self, identity: UUID, observation: bytes, response: bytes) -> bytes:
        """Called only after exact public readback has proven the original engine effect."""
        if not observation or not response or max(len(observation), len(response)) > 1048576:
            raise ExecutionError("knowledge_recovery_size")
        with platform_connection(self.dsn) as c:
            plan, _ = self.dispatch(identity)
            command = self.command(plan.command_id)
            row = c.execute(
                f"SELECT observation,recovered_response FROM {SCHEMA}.engine_recovery "
                "WHERE dispatch_id=%s",
                (identity,),
            ).fetchone()
            if row:
                if bytes(row[1]) != response:
                    raise ExecutionError("knowledge_idempotency_conflict")
                return bytes(row[1])
            c.execute(
                f"INSERT INTO {SCHEMA}.engine_recovery "
                "(dispatch_id,observation,recovered_response,event_id) VALUES (%s,%s,%s,%s)",
                (identity, observation, response, self._event("engine_recovered", command)),
            )
        return response

    def reserve(self, value: DispatchPlan, request: bytes) -> DispatchPlan:
        if len(request) > 3 * 1024 * 1024 or sha256(request).hexdigest() != value.request_digest:
            raise ExecutionError("knowledge_request_mismatch")
        with platform_connection(self.dsn) as c:
            command = self.command(value.command_id)
            row = c.execute(
                f"SELECT payload,request_body FROM {SCHEMA}.dispatch WHERE command_id=%s "
                "AND (step=%s OR (kind=%s AND request_digest=%s))",
                (value.command_id, value.step, value.kind, value.request_digest),
            ).fetchone()
            if row:
                old = DispatchPlan.model_validate(row[0])
                excluded = {"id", "created_at"}
                if (
                    old.model_dump(exclude=excluded) != value.model_dump(exclude=excluded)
                    or bytes(row[1]) != request
                ):
                    raise ExecutionError("knowledge_idempotency_conflict")
                return old
            if self.state(command.id).status not in ("running", "waiting_engine"):
                raise ExecutionError("knowledge_workload_inactive")
            if value.kind == "embedding":
                budget = self.budget(command.budget_id)
                if self.now() >= budget.expires_at:
                    raise ExecutionError("knowledge_budget_expired")
                if not self.usage(budget.id).permits(value, budget):
                    raise ExecutionError("knowledge_budget_exhausted")
            c.execute(
                f"INSERT INTO {SCHEMA}.dispatch (id,command_id,step,kind,request_digest,"
                "payload,request_body,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    value.id,
                    value.command_id,
                    value.step,
                    value.kind,
                    value.request_digest,
                    Jsonb(value.model_dump(mode="json")),
                    request,
                    self._event("reserved", command),
                ),
            )
        return value

    def claim(self, identity: UUID) -> bool:
        """The caller must commit this return before any possible external send."""
        with platform_connection(self.dsn) as c:
            plan, _ = self.dispatch(identity)
            command = self.command(plan.command_id)
            if c.execute(
                f"SELECT 1 FROM {SCHEMA}.claim WHERE dispatch_id=%s", (identity,)
            ).fetchone():
                return False
            if self.result(identity) or self.state(command.id).status not in (
                "running",
                "waiting_engine",
            ):
                raise ExecutionError("knowledge_claim_unavailable")
            if plan.kind == "embedding" and self.now() >= self.budget(command.budget_id).expires_at:
                raise ExecutionError("knowledge_budget_expired")
            c.execute(
                f"INSERT INTO {SCHEMA}.claim(dispatch_id,event_id) VALUES (%s,%s)",
                (identity, self._event("claimed", command)),
            )
        return True

    def result(self, identity: UUID) -> tuple[DispatchResult, bytes | None] | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                f"SELECT payload,response_body FROM {SCHEMA}.result WHERE dispatch_id=%s",
                (identity,),
            ).fetchone()
        return (
            (DispatchResult.model_validate(row[0]), bytes(row[1]) if row[1] is not None else None)
            if row
            else None
        )

    def finish(self, value: DispatchResult, response: bytes | None) -> DispatchResult:
        if (
            sha256(response).hexdigest() if response is not None else None
        ) != value.response_sha256 or (response is not None and len(response) > 8 * 1024 * 1024):
            raise ExecutionError("knowledge_response_mismatch")
        with platform_connection(self.dsn) as c:
            plan, _ = self.dispatch(value.dispatch_id)
            command = self.command(plan.command_id)
            previous = self.result(value.dispatch_id)
            if previous:
                if (
                    previous[0].model_dump(exclude={"created_at"})
                    != value.model_dump(exclude={"created_at"})
                    or previous[1] != response
                ):
                    raise ExecutionError("knowledge_idempotency_conflict")
                return previous[0]
            claimed = (
                c.execute(
                    f"SELECT 1 FROM {SCHEMA}.claim WHERE dispatch_id=%s", (value.dispatch_id,)
                ).fetchone()
                is not None
            )
            if claimed == (value.disposition == "cancelled"):
                raise ExecutionError("knowledge_result_claim_mismatch")
            budget = self.budget(command.budget_id)
            if (
                (plan.kind == "engine" and value.actual_tokens is not None)
                or (plan.kind == "embedding" and value.disposition == "acknowledged")
                or (
                    plan.kind == "embedding"
                    and value.disposition == "succeeded"
                    and value.actual_tokens is None
                )
                or (
                    value.actual_tokens is not None
                    and value.actual_cost_minor != budget.model.cost(value.actual_tokens)
                )
            ):
                raise ExecutionError("knowledge_usage_mismatch")
            c.execute(
                f"INSERT INTO {SCHEMA}.result(dispatch_id,payload,response_body,event_id) "
                "VALUES (%s,%s,%s,%s)",
                (
                    value.dispatch_id,
                    Jsonb(value.model_dump(mode="json")),
                    response,
                    self._event("dispatch_result", command),
                ),
            )
        return value
