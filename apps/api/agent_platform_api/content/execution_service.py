"""Authenticated normal knowledge commands; reads never dispatch engine or provider work."""

from collections.abc import Callable
from datetime import timedelta
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import AwareDatetime, Field

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import platform_connection

from .configuration import ConfiguredGeneration, ExactConfigurationReference
from .domain import digest
from .execution_authority import NormalExecutionAuthority
from .execution_domain import (
    BudgetUsage,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
    ExecutionState,
    Hash,
    Kind,
    SpendLimit,
    Value,
)
from .execution_repository import SCHEMA


class KnowledgeBudgetOffer(Value):
    asset_id: UUID
    generation_id: UUID
    source_revision: int
    source_digest: Hash
    configuration_digest: Hash
    execution_binding_digest: Hash
    kind: Kind
    engine: ExactConfigurationReference
    model: ExactConfigurationReference
    model_name: str
    currency: Literal["CNY", "USD"]
    rate_numerator: int
    rate_denominator: int
    ceiling: SpendLimit
    max_lifetime_seconds: Literal[7776000] = 7776000

    def digest(self) -> str:
        return digest(self.model_dump(mode="json"))


class ConfirmKnowledgeBudget(Value):
    generation_id: UUID
    kind: Kind
    offer_digest: Hash
    audience: Literal["owner", "authorized_knowledge_readers"] = "owner"
    limit: SpendLimit
    expires_at: AwareDatetime
    idempotency_key: UUID


class KnowledgeBudgetView(Value):
    id: UUID
    asset_id: UUID
    generation_id: UUID
    kind: Kind
    audience: Literal["owner", "authorized_knowledge_readers"]
    owned: bool
    idempotency_key: UUID | None
    limit: SpendLimit
    usage: BudgetUsage
    currency: Literal["CNY", "USD"]
    expires_at: AwareDatetime
    expired: bool


class StartKnowledgeCommand(Value):
    generation_id: UUID
    budget_id: UUID | None = None
    kind: Kind
    publication_id: UUID | None = None
    query: str | None = Field(default=None, min_length=1, max_length=500, repr=False)
    limit: int = Field(default=5, strict=True, ge=1, le=20)
    idempotency_key: UUID


class KnowledgeCommandReceipt(Value):
    command: ExecutionCommand
    state: ExecutionState


class NormalKnowledgeService:
    def __init__(self, authority: NormalExecutionAuthority, launch: Callable[[UUID], None]) -> None:
        self.authority, self.repository = authority, authority.repository
        self.content, self.configurations = authority.content, authority.configurations
        self.launch = launch

    def _generation(
        self, asset: UUID, generation: UUID, actor: Subject, trace: UUID, kind: Kind
    ) -> ConfiguredGeneration:
        self.content.human(actor)
        if actor.kind != SubjectKind.HUMAN:
            raise ExecutionError("knowledge_human_required")
        value = self.configurations.repository.generation(generation)
        if value.asset_id != asset:
            raise ExecutionError("knowledge_generation_not_found")
        selected = self.content.asset(asset, actor, trace, value.source_revision)
        current = self.content.repository.asset(asset)
        self.content.require(
            actor,
            "knowledge_asset",
            "ingest" if kind == "process" else "retrieve",
            asset,
            "TEST",
            trace,
        )
        if current.disabled or selected.disabled or selected.environment != "TEST":
            raise ExecutionError("knowledge_execution_context_changed")
        return value

    def _offer(self, generation: ConfiguredGeneration, kind: Kind) -> KnowledgeBudgetOffer:
        installed = self.authority.installed
        return KnowledgeBudgetOffer(
            asset_id=generation.asset_id,
            generation_id=generation.id,
            source_revision=generation.source_revision,
            source_digest=generation.source_digest,
            configuration_digest=generation.configuration_digest,
            kind=kind,
            execution_binding_digest=digest(installed.model_dump(mode="json")),
            engine=installed.engine,
            model=installed.model.model,
            model_name=installed.model.upstream_model,
            currency=installed.model.currency,
            rate_numerator=installed.model.rate_numerator,
            rate_denominator=installed.model.rate_denominator,
            ceiling=installed.ceiling,
        )

    def _draft_command(
        self,
        generation: ConfiguredGeneration,
        body: StartKnowledgeCommand,
        actor: Subject,
        trace: UUID,
    ) -> ExecutionCommand:
        return ExecutionCommand(
            id=uuid4(),
            actor_id=actor.id,
            asset_id=generation.asset_id,
            source_revision=generation.source_revision,
            generation_id=generation.id,
            source_digest=generation.source_digest,
            configuration_digest=generation.configuration_digest,
            engine_id=self.authority.installed.engine_id,
            created_at=self.repository.now(),
            trace_id=trace,
            **body.model_dump(exclude={"generation_id"}),
        )

    def _is_installation_admin(self, actor: Subject, trace: UUID) -> bool:
        try:
            self.content.require(actor, "installation_admin", "access", None, "TEST", trace)
        except AccessDeniedError:
            return False
        return True

    def _require_budget_authority(self, actor: Subject, trace: UUID) -> None:
        """The installed model's owner or an installation administrator (Human decision 2026-11-19).

        The budget itself stays owned by the model owner (database owner/model equality); the
        confirming actor is recorded by the event context.
        """
        if actor.id == self.authority.installed.model.owner_id:
            return
        if not self._is_installation_admin(actor, trace):
            raise ExecutionError("knowledge_budget_owner_required")

    def offer(
        self, asset: UUID, generation: UUID, kind: Kind, actor: Subject, trace: UUID
    ) -> KnowledgeBudgetOffer:
        with self.repository.transaction():
            value = self._generation(asset, generation, actor, trace, kind)
            self._require_budget_authority(actor, trace)
            self.configurations.catalog.resolve(value.configuration.reference())
            # The offer is not authority to spend. Confirmation rechecks exact binding/model.
            return self._offer(value, kind)

    def _budget_view(
        self, asset: UUID, budget: ExecutionBudget, actor: Subject, trace: UUID
    ) -> KnowledgeBudgetView:
        self._generation(asset, budget.generation_id, actor, trace, budget.kind)
        owned = budget.owner_id == actor.id
        if (
            not owned
            and budget.audience != "authorized_knowledge_readers"
            and not self._is_installation_admin(actor, trace)
        ):
            raise ExecutionError("knowledge_budget_not_found")
        return KnowledgeBudgetView(
            id=budget.id,
            asset_id=asset,
            generation_id=budget.generation_id,
            kind=budget.kind,
            audience=budget.audience,
            owned=owned,
            idempotency_key=budget.idempotency_key if owned else None,
            limit=budget.limit,
            usage=self.repository.usage(budget.id),
            currency=budget.model.currency,
            expires_at=budget.expires_at,
            expired=self.repository.now() >= budget.expires_at,
        )

    def confirm_budget(
        self, asset: UUID, body: ConfirmKnowledgeBudget, actor: Subject, trace: UUID
    ) -> KnowledgeBudgetView:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            generation = self._generation(asset, body.generation_id, actor, trace, body.kind)
            old = self.repository.budget_receipt(
                self.authority.installed.model.owner_id, body.idempotency_key
            )
            offer = self._offer(generation, body.kind)
            if old:
                if (old.generation_id, old.kind, old.audience, old.limit, old.expires_at) != (
                    body.generation_id,
                    body.kind,
                    body.audience,
                    body.limit,
                    body.expires_at,
                ) or body.offer_digest != offer.digest():
                    raise ExecutionError("knowledge_idempotency_conflict")
                return self._budget_view(asset, old, actor, trace)
            if body.offer_digest != offer.digest() or not body.limit.within(offer.ceiling):
                raise ExecutionError("knowledge_budget_offer_changed")
            self._require_budget_authority(actor, trace)
            now = self.repository.now()
            if not 0 < (body.expires_at - now).total_seconds() <= offer.max_lifetime_seconds:
                raise ExecutionError("knowledge_budget_expired")
            budget = ExecutionBudget(
                id=uuid4(),
                owner_id=self.authority.installed.model.owner_id,
                generation_id=generation.id,
                configuration_digest=generation.configuration_digest,
                kind=body.kind,
                audience=body.audience,
                model=self.authority.installed.model,
                limit=body.limit,
                classification=self.authority.installed.classification,
                created_at=now,
                expires_at=body.expires_at,
                trace_id=trace,
                idempotency_key=body.idempotency_key,
            )
            publication = self.authority.publications
            # Full current checks apply to an exact prospective command, without enqueuing it.
            publication_id = None
            if body.kind == "retrieve":
                from .execution_publication import NormalKnowledgePublications

                if not isinstance(publication, NormalKnowledgePublications):
                    raise ExecutionError("knowledge_publication_unavailable")
                published = publication.by_version(asset, generation.source_revision)
                if published is None or published.generation_id != generation.id:
                    raise ExecutionError("knowledge_publication_not_found")
                publication_id = published.id
            draft = self._draft_command(
                generation,
                StartKnowledgeCommand(
                    generation_id=generation.id,
                    budget_id=budget.id,
                    kind=body.kind,
                    publication_id=publication_id,
                    query="预算确认" if body.kind == "retrieve" else None,
                    idempotency_key=uuid4(),
                ),
                actor,
                trace,
            )
            self.authority.require(draft, budget)
            return self._budget_view(
                asset, self.repository.save_budget(budget, asset), actor, trace
            )

    def budget_receipt(
        self, asset: UUID, key: UUID, actor: Subject, trace: UUID
    ) -> KnowledgeBudgetView:
        with self.repository.transaction():
            value = self.repository.budget_receipt(actor.id, key)
            if value is None:
                raise ExecutionError("knowledge_budget_not_found")
            return self._budget_view(asset, value, actor, trace)

    def budgets(
        self,
        asset: UUID,
        generation: UUID,
        kind: Kind,
        actor: Subject,
        trace: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[KnowledgeBudgetView, ...]:
        if not 1 <= limit <= 50 or not 0 <= offset <= 100000:
            raise ExecutionError("knowledge_invalid_page")
        with self.repository.transaction():
            self._generation(asset, generation, actor, trace, kind)
            with platform_connection(self.repository.dsn) as c:
                rows = c.execute(
                    f"SELECT payload FROM {SCHEMA}.budget WHERE generation_id=%s "
                    "AND payload->>'kind'=%s AND (owner_id=%s OR "
                    "payload->>'audience'='authorized_knowledge_readers') "
                    "ORDER BY payload->>'created_at' DESC,id LIMIT %s OFFSET %s",
                    (generation, kind, actor.id, limit, offset),
                ).fetchall()
            return tuple(
                self._budget_view(asset, ExecutionBudget.model_validate(row[0]), actor, trace)
                for row in rows
            )

    def _read(
        self, asset: UUID, command: ExecutionCommand, actor: Subject, trace: UUID
    ) -> KnowledgeCommandReceipt:
        if command.asset_id != asset or command.actor_id != actor.id:
            raise ExecutionError("knowledge_command_not_found")
        self._generation(asset, command.generation_id, actor, trace, command.kind)
        return KnowledgeCommandReceipt(command=command, state=self.repository.state(command.id))

    def read(
        self, asset: UUID, identity: UUID, actor: Subject, trace: UUID
    ) -> KnowledgeCommandReceipt:
        with self.repository.transaction():
            return self._read(asset, self.repository.command(identity), actor, trace)

    def receipt(
        self, asset: UUID, key: UUID, actor: Subject, trace: UUID
    ) -> KnowledgeCommandReceipt:
        with self.repository.transaction():
            command = self.repository.receipt(actor.id, asset, key)
            if command is None:
                raise ExecutionError("knowledge_command_not_found")
            return self._read(asset, command, actor, trace)

    def start(
        self, asset: UUID, body: StartKnowledgeCommand, actor: Subject, trace: UUID
    ) -> KnowledgeCommandReceipt:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            generation = self._generation(asset, body.generation_id, actor, trace, body.kind)
            if body.budget_id is None:
                body = body.model_copy(
                    update={"budget_id": self._implicit_budget(asset, generation, body, trace).id}
                )
            assert body.budget_id is not None
            budget_id = body.budget_id
            command = self._draft_command(generation, body, actor, trace)
            old = self.repository.receipt(actor.id, asset, body.idempotency_key)
            if old:
                excluded = {"id", "created_at", "trace_id"}
                if old.model_dump(exclude=excluded) != command.model_dump(exclude=excluded):
                    raise ExecutionError("knowledge_idempotency_conflict")
                return self._read(asset, old, actor, trace)
            revisions = self.authority.require(command, self.repository.budget(budget_id))
            if (
                body.kind == "process"
                and self.content.repository.published_coverage(asset, generation.source_revision)
                is not None
            ):
                raise ExecutionError("knowledge_version_already_published")
            budget = self.repository.budget(budget_id)
            command = (
                self.repository.enqueue(command, delegated=True)
                if budget.owner_id != actor.id and budget.audience == "owner"
                else self.repository.enqueue(command)
            )
            record = getattr(self.repository, "record_egress", None)
            if record is not None:
                record(command, revisions)
            receipt = self._read(asset, command, actor, trace)
        self.launch(command.id)
        return receipt

    def _implicit_budget(
        self,
        asset: UUID,
        generation: ConfiguredGeneration,
        body: StartKnowledgeCommand,
        trace: UUID,
    ) -> ExecutionBudget:
        """A usage record under the model owner's credential; it limits nothing."""
        owner = self.authority.installed.model.owner_id
        key = uuid5(NAMESPACE_URL, "knowledge-implicit-budget:" + str(body.idempotency_key))
        now = self.repository.now()
        budget = ExecutionBudget(
            id=uuid4(),
            owner_id=owner,
            generation_id=generation.id,
            configuration_digest=generation.configuration_digest,
            kind=body.kind,
            audience="authorized_knowledge_readers" if body.kind == "retrieve" else "owner",
            model=self.authority.installed.model,
            limit=SpendLimit(
                max_requests=1000,
                max_input_bytes=20 * 1024 * 1024,
                max_tokens=10**12,
                max_cost_minor=10**12,
                request_max_tokens=10**6,
            ),
            classification=self.authority.installed.classification,
            created_at=now,
            expires_at=now + timedelta(days=90),
            trace_id=trace,
            idempotency_key=key,
        )
        return self.repository.save_budget(budget, asset)

    def resume(
        self, asset: UUID, identity: UUID, actor: Subject, trace: UUID
    ) -> KnowledgeCommandReceipt:
        with self.repository.transaction():
            receipt = self._read(asset, self.repository.command(identity), actor, trace)
            if receipt.state.status in ("completed", "failed"):
                return receipt
            self.authority.require(
                receipt.command, self.repository.budget(receipt.command.budget_id)
            )
        self.launch(identity)
        return receipt
