"""Evaluation routing builds contexts under the shared security latch; writes stay exclusive."""

from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN, validated_test_dsn
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent import routing as routing_module
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.agent.routing import ConversationRouting
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.agent.turn_domain import MessageRequest
from agent_platform_api.persistence import connection as connection_module
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.routing_migrations import RoutingMigrationRunner
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def routing_database(turn_database: str) -> Iterator[str]:  # noqa: F811
    runner = RoutingMigrationRunner(turn_database)
    runner.up()
    try:
        yield turn_database
    finally:
        # Populated routing cannot operationally roll back into an accepted-only lifecycle.
        # Dispose only this validated isolated fixture's new children; parent turn fixture
        # removes its own tables. Unknown downstream references still block (no CASCADE).
        assert DSN is not None
        with psycopg.connect(validated_test_dsn(DSN)) as connection:
            connection.execute(
                "DROP TRIGGER IF EXISTS routing_turn_completion ON platform_conversation.turns"
            )
            connection.execute("DROP TABLE IF EXISTS platform_conversation.assistant_responses")
            connection.execute("DROP TABLE IF EXISTS platform_conversation.routing_claims")
            connection.execute("DROP FUNCTION IF EXISTS platform_conversation.routing_turn_guard()")
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_conversation.routing_claim_guard()"
            )
            connection.execute(
                "DROP FUNCTION IF EXISTS platform_conversation.routing_response_guard()"
            )


class DurableClaimIntent:
    """Explicit local model Port fixture; not real-model quality or production evidence."""

    def __init__(
        self, repository: PostgresRoutingRepository, turns: PostgresTurnRepository, turn_id: UUID
    ) -> None:
        self.repository, self.turns, self.turn_id = repository, turns, turn_id
        self.requests = 0

    def classify(self, context: LayeredContext) -> IntentClassification:
        require_standalone_dispatch()
        self.requests += 1
        claim = self.repository.claim_for_turn(self.turn_id)
        assert claim is not None and claim.evidence_kind == "test_adapter"
        assert self.turns.get(self.turn_id).status == "routing"
        return IntentClassification(
            matching_publication_ids=tuple(
                item.reference.publication_id for item in context.layers[2].items
            )
        )


def test_evaluation_mode_gives_the_same_decision_with_shared_read_latch_and_exclusive_writes(
    routing_database: str, entry_authority: EntryAuthorityScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario, source = entry_authority, entry_authority.assembly.source
    owner = source.subject
    configuration = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    conversations = ConversationService(
        PostgresConversationRepository(routing_database), scenario.entry
    )
    turns = ConversationTurns(PostgresTurnRepository(routing_database), conversations)
    repository = PostgresRoutingRepository(routing_database)
    queries = BusinessCapabilityQueries(
        source.services.publications,
        source.services.testing.queries,
        source.services.testing.authorization,
    )

    def new_turn(label: str) -> UUID:
        conversation = conversations.create_test(
            ConversationRequest(
                configuration_id=configuration.id,
                channel="web",
                title=label,
                idempotency_key="conversation-" + label,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        return turns.send(
            conversation.id,
            MessageRequest(
                expected_conversation_revision=conversation.revision,
                idempotency_key="message-" + label,
                text="Find the current work " + label,
            ),
            subject=owner,
            trace_id=uuid4(),
        ).id

    modes: dict[str, list[str]] = {"prepare": [], "save": []}
    original_prepare, original_save = AgentRouter.prepare, turns.repository.save

    def spy_prepare(self: AgentRouter, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        modes["prepare"].append(connection_module._latch_mode.get())  # noqa: SLF001
        return original_prepare(self, *args, **kwargs)

    def spy_save(*args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        modes["save"].append(connection_module._latch_mode.get())  # noqa: SLF001
        return original_save(*args, **kwargs)

    monkeypatch.setattr(AgentRouter, "prepare", spy_prepare)
    monkeypatch.setattr(turns.repository, "save", spy_save)
    entered: list[bool] = []
    original_latch = routing_module.platform_shared_latch

    def counting_latch():  # type: ignore[no-untyped-def]
        entered.append(True)
        return original_latch()

    monkeypatch.setattr(routing_module, "platform_shared_latch", counting_latch)

    results = {}
    for mode in ("exclusive", "shared"):
        turn_id = new_turn(mode)
        intent = DurableClaimIntent(repository, PostgresTurnRepository(routing_database), turn_id)
        service = ConversationRouting(
            repository,
            turns,
            AgentRouter(conversations, queries, intent),
            model_evidence="test_adapter",
            read_latch=mode,  # type: ignore[arg-type]
        )
        modes["prepare"].clear()
        modes["save"].clear()
        entered.clear()
        response = service.run(turn_id)
        results[mode] = (
            response.decision.outcome,
            tuple(c.reference.publication_id for c in response.decision.choices),
            response.decision.requires_confirmation,
            response.text,
        )
        assert modes["save"] == ["exclusive", "exclusive"]
        if mode == "exclusive":
            assert not entered and set(modes["prepare"]) == {"exclusive"}
        else:
            assert entered
            assert modes["prepare"][0] == "share"
            assert modes["prepare"].count("exclusive") == len(modes["prepare"]) - 1
            assert intent.requests == 1
        assert service.run(turn_id) == response and intent.requests == 1
    assert results["shared"] == results["exclusive"]
    assert ConversationRouting.__init__.__kwdefaults__["read_latch"] == "exclusive"


def test_only_the_evaluation_worker_selects_the_shared_read_latch() -> None:
    import inspect

    from agent_platform_api.agent import routing_evaluation_worker as worker_module

    assert 'read_latch="shared"' in inspect.getsource(worker_module)
    for name in ("conversation_runtime_worker", "runtime_evidence_worker", "invocation_dispatch"):
        try:
            module = __import__("agent_platform_api.agent." + name, fromlist=["x"])
        except ModuleNotFoundError:
            continue
        assert "read_latch" not in inspect.getsource(module)


def test_a_plain_no_match_does_not_rebuild_the_full_context_under_the_write_latch(
    routing_database: str, entry_authority: EntryAuthorityScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario, source = entry_authority, entry_authority.assembly.source
    owner = source.subject
    configuration = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    conversations = ConversationService(
        PostgresConversationRepository(routing_database), scenario.entry
    )
    turns = ConversationTurns(PostgresTurnRepository(routing_database), conversations)
    repository = PostgresRoutingRepository(routing_database)
    queries = BusinessCapabilityQueries(
        source.services.publications,
        source.services.testing.queries,
        source.services.testing.authorization,
    )

    class NoMatch:
        def classify(self, context: LayeredContext) -> IntentClassification:
            return IntentClassification()

    full_exclusive: list[str] = []
    original = AgentRouter.prepare

    def spy(self: AgentRouter, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        if kwargs.get("only") is None:
            full_exclusive.append(connection_module._latch_mode.get())  # noqa: SLF001
        return original(self, *args, **kwargs)

    monkeypatch.setattr(AgentRouter, "prepare", spy)
    counts = {}
    for mode in ("exclusive", "shared"):
        conversation = conversations.create_test(
            ConversationRequest(
                configuration_id=configuration.id,
                channel="web",
                title=mode,
                idempotency_key="nm-conversation-" + mode,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        turn = turns.send(
            conversation.id,
            MessageRequest(
                expected_conversation_revision=conversation.revision,
                idempotency_key="nm-message-" + mode,
                text="something unrelated " + mode,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        service = ConversationRouting(
            repository,
            turns,
            AgentRouter(conversations, queries, NoMatch()),
            model_evidence="test_adapter",
            read_latch=mode,  # type: ignore[arg-type]
        )
        full_exclusive.clear()
        response = service.run(turn.id)
        assert response.decision.outcome == "no_match"
        counts[mode] = list(full_exclusive)
    assert counts["exclusive"] == ["exclusive", "exclusive"]
    assert counts["shared"] == ["share"]


def test_a_clarification_builds_its_full_context_under_the_shared_latch(
    routing_database: str, entry_authority: EntryAuthorityScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario, source = entry_authority, entry_authority.assembly.source
    owner = source.subject
    configuration = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    conversations = ConversationService(
        PostgresConversationRepository(routing_database), scenario.entry
    )
    turns = ConversationTurns(PostgresTurnRepository(routing_database), conversations)
    repository = PostgresRoutingRepository(routing_database)
    queries = BusinessCapabilityQueries(
        source.services.publications,
        source.services.testing.queries,
        source.services.testing.authorization,
    )

    class NoMatch:
        def classify(self, context: LayeredContext) -> IntentClassification:
            return IntentClassification(clarification="哪一个？")

    full_exclusive: list[str] = []
    original = AgentRouter.prepare

    def spy(self: AgentRouter, *args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        if kwargs.get("only") is None:
            full_exclusive.append(connection_module._latch_mode.get())  # noqa: SLF001
        return original(self, *args, **kwargs)

    monkeypatch.setattr(AgentRouter, "prepare", spy)
    counts = {}
    for mode in ("exclusive", "shared"):
        conversation = conversations.create_test(
            ConversationRequest(
                configuration_id=configuration.id,
                channel="web",
                title=mode,
                idempotency_key="cl-conversation-" + mode,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        turn = turns.send(
            conversation.id,
            MessageRequest(
                expected_conversation_revision=conversation.revision,
                idempotency_key="cl-message-" + mode,
                text="clarify please " + mode,
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        service = ConversationRouting(
            repository,
            turns,
            AgentRouter(conversations, queries, NoMatch()),
            model_evidence="test_adapter",
            read_latch=mode,  # type: ignore[arg-type]
        )
        full_exclusive.clear()
        response = service.run(turn.id)
        assert response.decision.outcome == "clarification_required"
        counts[mode] = list(full_exclusive)
    assert counts["exclusive"] == ["exclusive", "exclusive"]
    assert counts["shared"] == ["share", "share"]
