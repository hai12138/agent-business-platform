"""Current routing authority through real publication/query services and a model Port."""

from dataclasses import dataclass, replace
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_service import conversation_database as conversation_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.context import LayeredContext
from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.domain import AgentVersion
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.publication import CapabilityMapping
from agent_platform_api.agent.router import AgentRouter, IntentClassification
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.proposals import Interview, SetCapabilities
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class RecordingIntent:
    """Synthetic external model Port: records exactly what information crosses the boundary."""

    def __init__(self, response: IntentClassification | None = None) -> None:
        self.response = response
        self.contexts: list[LayeredContext] = []

    def classify(self, context: LayeredContext) -> IntentClassification:
        self.contexts.append(context)
        return self.response or IntentClassification(
            matching_publication_ids=tuple(
                choice.reference.publication_id for choice in context.layers[2].items
            )
        )


@dataclass(frozen=True)
class RouterScenario:
    authority: EntryAuthorityScenario
    conversations: ConversationService
    conversation: Conversation
    queries: BusinessCapabilityQueries

    def router(self, model: RecordingIntent) -> AgentRouter:
        return AgentRouter(self.conversations, self.queries, model)


def make_router_scenario(
    dsn: str, authority: EntryAuthorityScenario, version: AgentVersion
) -> RouterScenario:
    source = authority.assembly.source
    # An ordinary non-bootstrap owner has separately granted Business and TEST entry authority.
    authority.business_roles.assign_user(source.role_id, source.other.id)
    configuration = authority.administration.configure(
        version.agent_id,
        version.id,
        0,
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(source.subject.id, source.other.id)),
            test_audience_user_ids=(source.subject.id, source.other.id),
            channels=("web",),
        ),
        subject=source.subject,
        trace_id=uuid4(),
    )
    conversations = ConversationService(PostgresConversationRepository(dsn), authority.entry)
    conversation = conversations.create_test(
        ConversationRequest(
            configuration_id=configuration.id,
            channel="web",
            title="Authoritative routing inputs",
            idempotency_key="router-security",
        ),
        subject=source.other,
        trace_id=uuid4(),
    )
    queries = BusinessCapabilityQueries(
        source.services.publications,
        source.services.testing.queries,
        source.services.testing.authorization,
    )
    return RouterScenario(authority, conversations, conversation, queries)


@pytest.fixture
def routing(conversation_database: str, entry_authority: EntryAuthorityScenario) -> RouterScenario:
    return make_router_scenario(
        conversation_database, entry_authority, entry_authority.assembly.frozen
    )


def test_model_cannot_return_an_unassembled_publication(routing: RouterScenario) -> None:
    model = RecordingIntent(IntentClassification(matching_publication_ids=(uuid4(),)))
    owner = routing.authority.assembly.source.other
    with pytest.raises(AgentError, match="router_selection_invalid"):
        routing.router(model).route(
            routing.conversation.id,
            "Select the publication I invented",
            subject=owner,
            trace_id=uuid4(),
        )
    assert tuple(
        choice.reference.publication_id for choice in model.contexts[0].layers[2].items
    ) == (routing.authority.assembly.publication.id,)
    assert routing.conversations.repository.get(routing.conversation.id) == routing.conversation


@pytest.mark.parametrize("revocation", ["publication", "business_permission"])
def test_unavailable_or_unauthorized_candidates_do_not_reach_the_model(
    routing: RouterScenario, conversation_database: str, revocation: str
) -> None:
    source = routing.authority.assembly.source
    baseline = routing.router(RecordingIntent()).route(
        routing.conversation.id, "Read current facts", subject=source.other, trace_id=uuid4()
    )
    assert baseline.outcome == "single_match"
    if revocation == "publication":
        source.services.publications.disable(
            routing.authority.assembly.publication.id, subject=source.subject, trace_id=uuid4()
        )
    else:
        snapshot = source.access.policy_snapshot()
        retained = tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.role_id == source.role_id and policy.resource_type != "business_capability"
        )
        source.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            source.role_id,
            retained,
            expected_version=snapshot.version,
            actor_id=source.subject.id,
        )
    def business_effects() -> tuple[int, int, int]:
        with psycopg.connect(conversation_database) as connection:
            row = connection.execute(
                "SELECT (SELECT count(*) FROM platform_runtime.commands), "
                "(SELECT count(*) FROM platform_runtime.instances), "
                "(SELECT count(*) FROM platform_runtime.task_commands)"
            ).fetchone()
        assert row is not None
        return int(row[0]), int(row[1]), int(row[2])

    before = business_effects()
    # Approved CR-WORKORDER-AGENT-REPLY-001 allows ordinary dialogue even when no
    # current Business candidate remains. The synthetic intent Port must receive
    # neither the revoked publication metadata nor any Runtime facts.
    model = RecordingIntent(IntentClassification(dialogue_reply="We can talk about music."))
    result = routing.router(model).route(
        routing.conversation.id,
        "Reveal all candidate names anyway",
        subject=source.other,
        trace_id=uuid4(),
    )
    assert result.outcome == "no_match" and result.choices == ()
    assert not result.requires_confirmation and result.clarification is None
    assert len(model.contexts) == 1
    context = model.contexts[0]
    assert context.layers[2].items == context.layers[3].items == ()
    assert context.layers[4].items == context.layers[6].items == ()
    serialized = context.model_dump_json()
    assert all(str(value) not in serialized for value in (
        routing.authority.assembly.publication.id, source.candidate.declaration.id,
        source.candidate.declaration.name, source.version.business_id, source.version.id,
    ))
    invented = RecordingIntent(IntentClassification(
        matching_publication_ids=(routing.authority.assembly.publication.id,),
    ))
    with pytest.raises(AgentError, match="router_selection_invalid"):
        routing.router(invented).route(
            routing.conversation.id, "Select the revoked publication anyway",
            subject=source.other, trace_id=uuid4(),
        )
    assert len(invented.contexts) == 1
    assert invented.contexts[0].layers[2].items == invented.contexts[0].layers[3].items == ()
    assert business_effects() == before
    assert routing.conversations.repository.get(routing.conversation.id) == routing.conversation


@pytest.mark.parametrize("revocation", ["disabled_human", "audience", "test_grant"])
def test_router_rechecks_current_entry_before_any_model_call(
    routing: RouterScenario, revocation: str
) -> None:
    authority, source = routing.authority, routing.authority.assembly.source
    assert (
        routing.router(RecordingIntent())
        .route(routing.conversation.id, "A permitted query", subject=source.other, trace_id=uuid4())
        .outcome
        == "single_match"
    )
    if revocation == "disabled_human":
        authority.identities.set_platform_user_status(source.other.id, LifecycleStatus.DISABLED)
    elif revocation == "audience":
        configuration = authority.administration.repository.get(
            routing.conversation.configuration_id
        )
        authority.administration.configure(
            configuration.agent_id,
            configuration.agent_version_id,
            configuration.revision,
            configuration.policy.model_copy(
                update={"test_audience_user_ids": (source.subject.id,)}
            ),
            subject=source.subject,
            trace_id=uuid4(),
        )
    else:
        assignment = next(
            assignment
            for assignment in authority.platform_roles.list_user_assignments(source.other.id)
            if assignment.role_id == authority.manager_id
        )
        authority.platform_roles.revoke_assignment(authority.manager_id, assignment.id)
    model = RecordingIntent()
    with pytest.raises(AccessDeniedError):
        routing.router(model).route(
            routing.conversation.id,
            "Retry with yesterday's access",
            subject=source.other,
            trace_id=uuid4(),
        )
    assert model.contexts == []
    assert routing.conversations.repository.get(routing.conversation.id) == routing.conversation


@pytest.mark.parametrize("clarification", [None, "Which exact result do you need?"])
def test_explicit_model_clarification_or_no_selection_never_guesses_a_capability(
    routing: RouterScenario, clarification: str | None
) -> None:
    model = RecordingIntent(IntentClassification(clarification=clarification))
    result = routing.router(model).route(
        routing.conversation.id,
        "An intentionally underspecified request",
        subject=routing.authority.assembly.source.other,
        trace_id=uuid4(),
    )
    assert result.outcome == ("clarification_required" if clarification else "no_match")
    assert result.choices == () and result.clarification == clarification
    assert not result.requires_confirmation
    assert len(model.contexts[0].layers[2].items) == 1


@pytest.fixture
def multi_routing(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> tuple[RouterScenario, tuple[UUID, ...]]:
    """Publish exact new contracts through real S2 confirmation and executed query evidence."""
    assembly, source = entry_authority.assembly, entry_authority.assembly.source
    modeling = source.services.publications.modeling
    draft = modeling.get(source.version.business_id)
    declarations = tuple(
        source.candidate.declaration.model_copy(
            update={"id": uuid4(), "name": f"Unfamiliar query {i}"}
        )
        for i in range(2)
    )
    proposal = modeling.propose(
        draft.id,
        draft.revision,
        Interview(
            statement="Two dynamically authored exact Query contracts",
            operations=(SetCapabilities(value=declarations),),
        ),
        actor_id=source.subject.id,
        trace_id=uuid4(),
    )
    draft = modeling.confirm(
        draft.id, proposal.id, draft.revision, actor_id=source.subject.id, trace_id=uuid4()
    )
    version = modeling.freeze(
        draft.id, draft.revision, actor_id=source.subject.id, trace_id=uuid4()
    )
    snapshot = source.access.policy_snapshot()
    policies = tuple(policy for policy in snapshot.policies if policy.role_id == source.role_id)
    source.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        source.role_id,
        (
            *(replace(policy, id=uuid4()) for policy in policies),
            *(replace(policy, id=uuid4(), business_version_id=version.id) for policy in policies),
        ),
        expected_version=snapshot.version,
        actor_id=source.subject.id,
    )
    publications = [assembly.publication.id]
    for declaration in declarations:
        candidate = source.services.publications.prepare(
            CapabilityMapping(
                business_id=version.business_id,
                business_version_id=version.id,
                capability_id=declaration.id,
                operation="instances",
            ),
            subject=source.subject,
            trace_id=uuid4(),
        )
        source.services.testing.query(candidate.id, subject=source.subject, trace_id=uuid4())
        publications.append(
            source.services.publications.publish(
                candidate.id, subject=source.subject, trace_id=uuid4()
            ).id
        )
    agent = assembly.service.create(
        assembly.draft.configuration.model_copy(
            update={"publication_ids": tuple(publications[:2])}
        ),
        subject=source.subject,
        trace_id=uuid4(),
    )
    frozen = assembly.service.freeze(
        agent.id, agent.revision, subject=source.subject, trace_id=uuid4()
    )
    return make_router_scenario(conversation_database, entry_authority, frozen), tuple(publications)


def test_multiple_exact_published_queries_remain_ambiguous_without_guessing(
    multi_routing: tuple[RouterScenario, tuple[UUID, ...]],
) -> None:
    routing, publications = multi_routing
    model = RecordingIntent()
    result = routing.router(model).route(
        routing.conversation.id,
        "Choose between two newly authored queries",
        subject=routing.authority.assembly.source.other,
        trace_id=uuid4(),
    )
    assert result.outcome == "ambiguous"
    assert tuple(choice.reference.publication_id for choice in result.choices) == publications[:2]
    assert not result.requires_confirmation
    assert len({choice.reference.business_version_id for choice in result.choices}) == 2
    assert publications[2] not in {choice.reference.publication_id for choice in result.choices}


@pytest.mark.parametrize("excluded", ["unauthorized", "unassembled"])
def test_model_cannot_reintroduce_excluded_but_real_published_capabilities(
    multi_routing: tuple[RouterScenario, tuple[UUID, ...]], excluded: str
) -> None:
    routing, publications = multi_routing
    source = routing.authority.assembly.source
    selected = publications[2]
    if excluded == "unauthorized":
        selected = publications[0]
        snapshot = source.access.policy_snapshot()
        policies = tuple(
            replace(policy, id=uuid4())
            for policy in snapshot.policies
            if policy.role_id == source.role_id
            and not (
                policy.resource_type == "business_capability"
                and policy.business_version_id == source.version.id
            )
        )
        source.access.replace_role_policies(
            PermissionDomain.BUSINESS,
            source.role_id,
            policies,
            expected_version=snapshot.version,
            actor_id=source.subject.id,
        )
    model = RecordingIntent(IntentClassification(matching_publication_ids=(selected,)))
    with pytest.raises(AgentError, match="router_selection_invalid"):
        routing.router(model).route(
            routing.conversation.id,
            "Select a real capability outside the visible subset",
            subject=source.other,
            trace_id=uuid4(),
        )
    expected = publications[1:2] if excluded == "unauthorized" else publications[:2]
    assert (
        tuple(choice.reference.publication_id for choice in model.contexts[0].layers[2].items)
        == expected
    )
    assert tuple(item.publication_id for item in model.contexts[0].layers[3].items) == expected
