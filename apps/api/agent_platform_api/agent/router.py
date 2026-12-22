import time
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any, Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, JsonValue, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.request_scope import request_read_memo
from agent_platform_api.runtime.domain import RuntimeConflict, RuntimeNotFound

from .action_projection import (
    BusinessActionProjection,
    EnterpriseActionInteraction,
    StartTarget,
    TaskTarget,
)
from .agent_session import projection_rows
from .capability_queries import BusinessCapabilityQueries, QueryInput
from .context import (
    IN_PROGRESS_STATES,
    MAX_TARGETS,
    CapabilityContext,
    ContextBuilder,
    LayeredContext,
    RuntimeContext,
)
from .conversation import ConversationService
from .errors import AgentError, PublicationError
from .knowledge import AgentKnowledge
from .publication import publication_resolution_cache


class IntentClassification(Definition):
    matching_publication_ids: tuple[UUID, ...] = Field(default=(), max_length=100)
    clarification: str | None = Field(default=None, min_length=1, max_length=1000)
    dialogue_reply: str | None = Field(default=None, min_length=1, max_length=4000)

    @model_validator(mode="after")
    def distinct_choices(self) -> Self:
        if len(set(self.matching_publication_ids)) != len(self.matching_publication_ids):
            raise ValueError("duplicate_intent_choice")
        if self.dialogue_reply is not None and (
            self.matching_publication_ids or self.clarification is not None
        ):
            raise ValueError("dialogue_reply_requires_no_business_match")
        return self


class IntentProvider(Protocol):
    """Governed model Port; context provenance is not authority or permission to execute."""

    def classify(self, context: LayeredContext) -> IntentClassification: ...


class RoutingDecision(Definition):
    outcome: Literal["single_match", "ambiguous", "no_match", "clarification_required"]
    choices: tuple[CapabilityContext, ...]
    requires_confirmation: bool
    clarification: str | None = None


class CapabilityLayerCache:
    """Run-scoped capability layer for the evaluation worker only; entries expire after the TTL."""

    def __init__(
        self, ttl_seconds: float = 120.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.ttl, self.clock = ttl_seconds, clock
        self._entries: dict[
            tuple[Any, ...],
            tuple[float, tuple[tuple[CapabilityContext, ...], tuple[RuntimeContext, ...]]],
        ] = {}
        self.builds = 0

    def get(
        self, key: tuple[Any, ...]
    ) -> tuple[tuple[CapabilityContext, ...], tuple[RuntimeContext, ...]] | None:
        entry = self._entries.get(key)
        if entry is None or entry[0] <= self.clock():
            self._entries.pop(key, None)
            return None
        return entry[1]

    def put(
        self,
        key: tuple[Any, ...],
        value: tuple[tuple[CapabilityContext, ...], tuple[RuntimeContext, ...]],
    ) -> None:
        self.builds += 1
        self._entries[key] = (self.clock() + self.ttl, value)


def _recency(item: Any) -> float:
    """Sort key: newest update (or creation) first; an item without a time sorts last."""
    stamp = getattr(item, "updated_at", None) or getattr(item, "created_at", None)
    return -stamp.timestamp() if stamp is not None else 0.0


@dataclass(frozen=True)
class TargetSearch:
    """Targets of one keyword lookup: (id, label) pairs, how many were checked, and whether the
    population had more than was checked. Labels carry status and times, never field values."""

    matches: tuple[tuple[UUID, str], ...]
    scanned: int
    more: bool


class AgentRouter:
    """An ephemeral current-authority selection, never an executable authorization token."""

    def __init__(
        self,
        conversations: ConversationService,
        queries: BusinessCapabilityQueries,
        intent: IntentProvider,
        *,
        actions: BusinessActionProjection | None = None,
        knowledge: AgentKnowledge | None = None,
        capability_cache: CapabilityLayerCache | None = None,
    ) -> None:
        self.conversations, self.queries, self.intent = conversations, queries, intent
        self.actions, self.knowledge = actions, knowledge
        self.capability_cache = capability_cache

    def knowledge_answer(
        self, context: LayeredContext, *, subject: Subject, trace_id: UUID
    ) -> str | None:
        references = context.layers[1].extra_knowledge
        if not references:
            return None
        if self.knowledge is None:
            raise AgentError("agent_knowledge_policy_unresolved")
        return self.knowledge.answer(
            references, context.layers[5].text, subject=subject, trace_id=trace_id
        )

    def route(
        self, conversation_id: UUID, text: str, *, subject: Subject, trace_id: UUID
    ) -> RoutingDecision:
        require_standalone_dispatch()
        context = self.prepare(conversation_id, text, subject=subject, trace_id=trace_id)
        response = self.classify(context)
        return self.complete(
            conversation_id, text, context, response, subject=subject, trace_id=trace_id
        )

    def classify(self, context: LayeredContext) -> IntentClassification:
        """Provider dispatch outside platform transactions; never an HTTP result-input API."""
        require_standalone_dispatch()
        # An empty Business candidate set still permits ordinary dialogue through the
        # configured model boundary. complete() rejects every non-existent selection.
        response = self.intent.classify(context)
        return IntentClassification.model_validate(response.model_dump())

    def complete(
        self,
        conversation_id: UUID,
        text: str,
        prepared: LayeredContext,
        response: IntentClassification,
        *,
        subject: Subject,
        trace_id: UUID,
        current_context: LayeredContext | None = None,
    ) -> RoutingDecision:
        """Trusted application completion, not authorization inferred from model output.

        `current_context` (evaluation worker only) is a full context built just before this call
        under the shared latch; it replaces the full re-prepare of the clarification path.
        """
        response = IntentClassification.model_validate(response.model_dump())
        allowed = {item.reference.publication_id: item for item in prepared.layers[2].items}
        if any(identifier not in allowed for identifier in response.matching_publication_ids):
            raise AgentError("router_selection_invalid")
        # Model latency never holds the security latch. Recheck current entry and dependencies
        # before returning any selection; the result remains non-executable context.
        with self.conversations.repository.transaction():
            selected = frozenset(response.matching_publication_ids)
            if not response.clarification and not selected:
                # Nothing to re-validate: the outcome is no_match exactly as the full path gives it.
                self.prepare(
                    conversation_id, text, subject=subject, trace_id=trace_id, only=selected
                )
                return RoutingDecision(outcome="no_match", choices=(), requires_confirmation=False)
            if response.clarification and current_context is not None:
                current = current_context
            else:
                current = self.prepare(
                    conversation_id,
                    text,
                    subject=subject,
                    trace_id=trace_id,
                    only=None if response.clarification else selected,
                )
            available = {item.reference.publication_id: item for item in current.layers[2].items}
            choices = tuple(
                available[identifier]
                for identifier in response.matching_publication_ids
                if identifier in available
            )
            if not available:
                return RoutingDecision(outcome="no_match", choices=(), requires_confirmation=False)
            current_references = {choice.reference for choice in available.values()}
            if response.clarification and any(
                choice.reference not in current_references for choice in allowed.values()
            ):
                # Free-form model text may echo any context it saw, not just chosen refs.
                # Keep only current exact choices; never persist text derived from revoked input.
                response = response.model_copy(update={"clarification": None})
            outcome: Literal["single_match", "ambiguous", "no_match", "clarification_required"] = (
                "clarification_required"
                if response.clarification
                else "single_match"
                if len(choices) == 1
                else "ambiguous"
                if choices
                else "no_match"
            )
            return RoutingDecision(
                outcome=outcome,
                choices=choices,
                requires_confirmation=any(choice.kind == "Action" for choice in choices),
                clarification=response.clarification,
            )

    def prepare(
        self,
        conversation_id: UUID,
        text: str,
        *,
        subject: Subject,
        trace_id: UUID,
        require_active: bool = True,
        only: frozenset[UUID] | None = None,
        capability_cache: "CapabilityLayerCache | None" = None,
        short_transactions: bool = False,
    ) -> LayeredContext:
        """Trusted prefilter; historical reads may retain archived, currently authorized context."""
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            nullcontext() if short_transactions else self.conversations.repository.transaction(),
            request_read_memo(),
            publication_resolution_cache(),
        ):
            conversation = self.conversations.get(
                conversation_id, subject=subject, trace_id=trace_id
            )
            if require_active and conversation.status != "active":
                raise AgentError("conversation_not_active")
            agent = self.conversations.entry.administration.agents.version(
                conversation.agent_id, conversation.agent_version_id
            )
            if agent.configuration.extra_knowledge:
                if self.knowledge is None:
                    raise AgentError("agent_knowledge_policy_unresolved")
                self.knowledge.validate(
                    agent.configuration.extra_knowledge, subject=subject, trace_id=trace_id
                )
            only_ids = only
            key = (
                subject.id,
                conversation.agent_version_id,
                conversation.agent_hash,
                conversation.configuration_id,
                conversation.entry_revision,
                conversation.entry_digest,
            )
            cached = capability_cache.get(key) if capability_cache and only_ids is None else None
            if cached is None:
                cached = self._capability_layer(agent, subject, trace_id, only_ids)
                if capability_cache is not None and only_ids is None:
                    capability_cache.put(key, cached)
            capabilities, runtime = cached
            return ContextBuilder().build(
                agent=agent,
                capabilities=capabilities,
                runtime=runtime,
                user_input=text,
            )

    def _capability_layer(
        self,
        agent: Any,
        subject: Subject,
        trace_id: UUID,
        only: frozenset[UUID] | None,
    ) -> tuple[tuple[CapabilityContext, ...], tuple[RuntimeContext, ...]]:
        capabilities: list[CapabilityContext] = []
        grouped: list[tuple[RuntimeContext, ...]] = []
        listings: dict[tuple[str, UUID], tuple[Any, ...]] = {}
        for reference in agent.capabilities:
            if only is not None and reference.publication_id not in only:
                continue
            try:
                candidate = self._verified_candidate(reference)
                mapping = candidate.mapping
                projections: tuple[RuntimeContext, ...]
                enterprise: dict[str, JsonValue] | None = None
                if (
                    mapping.operation == "enterprise_query"
                    and candidate.declaration.kind == "Query"
                ):
                    self.queries.authorize_enterprise(candidate, subject, trace_id)
                    enterprise = self.queries.enterprise_parameters(candidate)
                    projections = ()
                elif (
                    mapping.operation == "enterprise_action"
                    and candidate.declaration.kind == "Action"
                ):
                    self.queries.authorize_enterprise(candidate, subject, trace_id)
                    enterprise = self.queries.enterprise_parameters(candidate)
                    projections = ()
                elif mapping.operation == "instances" and candidate.declaration.kind == "Query":
                    projection = self.queries.query(
                        reference.publication_id,
                        QueryInput(),
                        subject=subject,
                        trace_id=trace_id,
                    )
                    projections = (
                        RuntimeContext(
                            publication_id=reference.publication_id, projection=projection
                        ),
                    )
                elif (
                    mapping.operation in ("instance", "task")
                    and candidate.declaration.kind == "Query"
                ):
                    projections = self._query_targets(
                        reference.publication_id,
                        reference.business_id,
                        reference.business_version_id,
                        mapping.operation,
                        mapping.node_id,
                        subject,
                        trace_id,
                        listings,
                    )
                    if not projections:
                        continue
                elif mapping.operation == "start" and candidate.declaration.kind == "Action":
                    projections = self._starts(
                        reference.publication_id,
                        reference.business_id,
                        reference.business_version_id,
                        subject,
                        trace_id,
                        listings,
                    )
                    if not projections:
                        continue
                elif mapping.operation == "task_action" and candidate.declaration.kind == "Action":
                    projections = self._tasks(
                        reference.publication_id,
                        reference.business_id,
                        reference.business_version_id,
                        mapping.node_id,
                        subject,
                        trace_id,
                        listings,
                    )
                    if not projections:
                        continue
                else:
                    continue
            except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
                continue
            capabilities.append(
                CapabilityContext(
                    reference=reference,
                    name=candidate.declaration.name,
                    kind=candidate.declaration.kind,
                    description=candidate.declaration.semantics,
                    enterprise_parameters=enterprise,
                )
            )
            grouped.append(projections)
        return tuple(capabilities), self._bounded(grouped)

    def _verified_candidate(self, reference: Any) -> Any:
        candidate = self.queries.publications.resolve_available(reference.publication_id)
        mapping = candidate.mapping
        if (
            candidate.id,
            candidate.digest,
            candidate.business_hash,
            mapping.business_id,
            mapping.business_version_id,
            candidate.declaration.id,
            candidate.declaration.version,
        ) != (
            reference.candidate_id,
            reference.digest,
            reference.business_hash,
            reference.business_id,
            reference.business_version_id,
            reference.capability_id,
            reference.capability_version,
        ):
            raise AgentError("router_capability_source_mismatch")
        return candidate

    @staticmethod
    def _bounded(grouped: list[tuple[RuntimeContext, ...]]) -> tuple[RuntimeContext, ...]:
        """The runtime layer holds at most 100 items. Beyond that, capabilities take turns by rank
        (each one's projections are already in priority order), so every capability that has
        targets keeps at least one; the kept items stay grouped by capability."""
        limit = 100
        if sum(len(group) for group in grouped) <= limit:
            return tuple(item for group in grouped for item in group)
        kept = [0] * len(grouped)
        total = 0
        rank = 0
        while total < limit and any(rank < len(group) for group in grouped):
            for index, group in enumerate(grouped):
                if total < limit and rank < len(group):
                    kept[index] += 1
                    total += 1
            rank += 1
        return tuple(
            item for group, count in zip(grouped, kept, strict=True) for item in group[:count]
        )

    @staticmethod
    def _listing(
        listings: dict[tuple[str, UUID], tuple[Any, ...]],
        key: tuple[str, UUID],
        fetch: Callable[[UUID | None], Any],
    ) -> tuple[Any, ...]:
        """All pages of one read-only listing, fetched once per prepare() call."""
        if key not in listings:
            items: list[Any] = []
            after: UUID | None = None
            while True:
                page = fetch(after)
                items.extend(page.items)
                if page.next_cursor is None:
                    break
                after = page.next_cursor
            listings[key] = tuple(items)
        return listings[key]

    def _population(
        self,
        business_id: UUID,
        version_id: UUID,
        operation: str,
        node_id: str | None,
        subject: Subject,
        listings: dict[tuple[str, UUID], tuple[Any, ...]],
        limit: int,
    ) -> tuple[UUID, ...]:
        """The visible targets of an instance or task query, in-progress first then newest, at
        most `limit` of them."""
        if operation == "instance":
            items = self._listing(
                listings,
                ("instances", business_id),
                lambda after: self.queries.queries.instances(
                    subject, business_id=business_id, after_id=after
                ),
            )
            matching = [item for item in items if item.version_id == version_id]
            matching.sort(
                key=lambda item: (
                    getattr(item, "workflow_state", None) not in IN_PROGRESS_STATES,
                    _recency(item),
                )
            )
            return tuple(item.id for item in matching[:limit])
        items = self._listing(
            listings,
            ("work", business_id),
            lambda after: self.queries.queries.my_work(
                subject, business_id=business_id, after_id=after
            ),
        )
        tasks = [item for item in items if item.node_id == node_id]
        tasks.sort(key=_recency)
        return tuple(item.id for item in tasks[:limit])

    def search_targets(
        self,
        reference: Any,
        keyword: str,
        *,
        subject: Subject,
        trace_id: UUID,
        matches: Callable[[Any], bool],
        scan_limit: int = 300,
        match_limit: int = 10,
    ) -> TargetSearch:
        """Look an older visible instance or task up by content: the same population and order as
        the offered targets, but up to `scan_limit` of them; each is projected through the shared
        Query (current authority) and kept when `matches` accepts that projection."""
        del keyword  # the caller's callback owns the matching rule
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            request_read_memo(),
            publication_resolution_cache(),
        ):
            candidate = self._verified_candidate(reference)
            mapping = candidate.mapping
            if mapping.operation not in ("instance", "task") or candidate.declaration.kind != (
                "Query"
            ):
                raise AgentError("router_search_unsupported")
            listings: dict[tuple[str, UUID], tuple[Any, ...]] = {}
            targets = self._population(
                reference.business_id,
                reference.business_version_id,
                mapping.operation,
                mapping.node_id,
                subject,
                listings,
                scan_limit + 1,
            )
            more = len(targets) > scan_limit
            if mapping.operation == "instance":
                try:
                    self.queries.queries.prefetch_instance_tasks(
                        subject, reference.business_id, targets[:scan_limit]
                    )
                except (AccessDeniedError, RuntimeConflict, RuntimeNotFound):
                    pass
            found: list[tuple[UUID, str]] = []
            scanned = 0
            for target in targets[:scan_limit]:
                if len(found) >= match_limit:
                    more = True
                    break
                scanned += 1
                try:
                    projection = self.queries.query(
                        reference.publication_id,
                        QueryInput(target_id=target),
                        subject=subject,
                        trace_id=trace_id,
                    )
                except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
                    continue
                if matches(projection):
                    rows = projection_rows(projection)
                    label = next((row[1] for row in rows if row[0] == str(target)), "")
                    found.append((target, label or str(target)))
            return TargetSearch(matches=tuple(found), scanned=scanned, more=more)

    def _query_targets(
        self,
        publication_id: UUID,
        business_id: UUID,
        version_id: UUID,
        operation: str,
        node_id: str | None,
        subject: Subject,
        trace_id: UUID,
        listings: dict[tuple[str, UUID], tuple[Any, ...]],
    ) -> tuple[RuntimeContext, ...]:
        contexts: list[RuntimeContext] = []
        targets = self._population(
            business_id, version_id, operation, node_id, subject, listings, MAX_TARGETS
        )
        if operation == "instance":
            try:
                self.queries.queries.prefetch_instance_tasks(subject, business_id, targets)
            except (AccessDeniedError, RuntimeConflict, RuntimeNotFound):
                pass  # each target then reads its own tasks exactly as before
        for target in targets:
            try:
                # Enumeration grants nothing: the shared Query module re-resolves the
                # exact version, owner and capability/S3 permissions for every target.
                projection = self.queries.query(
                    publication_id,
                    QueryInput(target_id=target),
                    subject=subject,
                    trace_id=trace_id,
                )
            except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
                continue
            contexts.append(RuntimeContext(publication_id=publication_id, projection=projection))
        return tuple(contexts)

    def _starts(
        self,
        publication_id: UUID,
        business_id: UUID,
        version_id: UUID,
        subject: Subject,
        trace_id: UUID,
        listings: dict[tuple[str, UUID], tuple[Any, ...]],
    ) -> tuple[RuntimeContext, ...]:
        if self.actions is None:
            return ()
        actions = self.actions
        contexts: list[RuntimeContext] = []
        deployments = self._listing(
            listings,
            ("deployments", business_id),
            lambda after: actions.queries.deployments(
                subject, business_id=business_id, after_id=after
            ),
        )
        for deployment in deployments:
            if len(contexts) >= MAX_TARGETS:
                break
            if deployment.version_id != version_id or not deployment.ready:
                continue
            try:
                projected = actions.inspect(
                    publication_id,
                    StartTarget(deployment_id=deployment.id),
                    subject=subject,
                    trace_id=trace_id,
                )
            except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
                continue
            if isinstance(projected.interaction, EnterpriseActionInteraction):
                continue
            contexts.append(
                RuntimeContext(publication_id=publication_id, projection=projected.interaction)
            )
        return tuple(contexts)

    def _task_instance(
        self,
        listings: dict[tuple[str, UUID], tuple[Any, ...]],
        instance_id: UUID,
    ) -> Any:
        """One instance read per task across all capabilities of this prepare() call."""
        assert self.actions is not None
        key = ("instance", instance_id)
        if key not in listings:
            try:
                listings[key] = (self.actions.queries.human.runtime.instance(instance_id),)
            except RuntimeNotFound:
                listings[key] = ()
        found = listings[key]
        return found[0] if found else None

    def _tasks(
        self,
        publication_id: UUID,
        business_id: UUID,
        business_version_id: UUID,
        node_id: str | None,
        subject: Subject,
        trace_id: UUID,
        listings: dict[tuple[str, UUID], tuple[Any, ...]],
    ) -> tuple[RuntimeContext, ...]:
        if self.actions is None:
            return ()
        actions = self.actions
        contexts: list[RuntimeContext] = []
        tasks = self._listing(
            listings,
            ("open_work", business_id),
            lambda after: actions.queries.my_work(
                subject, business_id=business_id, after_id=after, open_only=True
            ),
        )
        candidates: list[tuple[Any, Any]] = []
        for task in tasks:
            if task.node_id != node_id:
                continue
            # Pre-filter on exactly the rules inspect() applies first and always rejects with an
            # exception skipped below: a task of another business version (action_target_mismatch)
            # and a task whose instance is not running (no action is enabled, action_not_available).
            instance = self._task_instance(listings, task.instance_id)
            if (
                instance is None
                or (instance.business_id, instance.version_id) != (business_id, business_version_id)
                or instance.workflow_state != "running"
            ):
                continue
            candidates.append((task, instance))
        # Newest instance update first; only the bounded set is projected.
        candidates.sort(key=lambda pair: _recency(pair[1]))
        for task, _instance in candidates[:MAX_TARGETS]:
            try:
                # The shared projection verifies exact version, original owner, current
                # task state and the independently granted mapped action before any model.
                projected = actions.inspect(
                    publication_id,
                    TaskTarget(task_id=task.id),
                    subject=subject,
                    trace_id=trace_id,
                )
            except (AccessDeniedError, PublicationError, RuntimeConflict, RuntimeNotFound):
                continue
            if isinstance(projected.interaction, EnterpriseActionInteraction):
                continue
            contexts.append(
                RuntimeContext(publication_id=publication_id, projection=projected.interaction)
            )
        return tuple(contexts)
