from collections.abc import Iterator
from uuid import uuid4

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
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import ConversationRequest
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.conversation_migrations import ConversationMigrationRunner
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def conversation_database(entry_database: str) -> Iterator[str]:
    runner = ConversationMigrationRunner(entry_database)
    runner.up()
    try:
        yield entry_database
    finally:
        runner.down()


def test_conversation_owner_current_entry_fixed_version_and_archive_history(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    owner, other = scenario.assembly.source.other, scenario.assembly.source.subject
    configuration = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id, other.id)),
            test_audience_user_ids=(owner.id, other.id),
            channels=("web", "h5"),
        )
    )
    repository = PostgresConversationRepository(conversation_database)
    service = ConversationService(repository, scenario.entry)
    request = ConversationRequest(
        configuration_id=configuration.id,
        channel="web",
        title="Exact version conversation",
        idempotency_key="create-1",
    )
    with pytest.raises(AccessDeniedError):
        service.create(request, subject=owner, trace_id=uuid4())
    assert repository.list_owned(owner.id, False, 100, 0) == ()
    created = service.create_test(request, subject=owner, trace_id=uuid4())
    assert created.owner_id == owner.id and created.agent_version_id == scenario.assembly.frozen.id
    assert created.agent_hash == scenario.assembly.frozen.integrity_hash
    assert created.entry_revision == 1 and created.entry_digest == configuration.digest
    assert created.mode == "candidate_test" and created.status == "active" and created.revision == 1
    assert service.create_test(request, subject=owner, trace_id=uuid4()) == created
    assert service.get(created.id, subject=owner, trace_id=uuid4()) == created
    assert service.list_owned(subject=owner, trace_id=uuid4()) == (created,)
    assert service.list_owned(subject=other, trace_id=uuid4()) == ()
    filtered = service.list_owned(
        subject=owner,
        trace_id=uuid4(),
        agent_id=created.agent_id,
        mode="candidate_test",
        newest=True,
    )
    assert filtered == (created,)
    assert service.list_owned(subject=owner, trace_id=uuid4(), mode="runtime") == ()
    assert service.list_owned(subject=owner, trace_id=uuid4(), agent_id=uuid4()) == ()
    with pytest.raises(AgentError, match="invalid_conversation_page"):
        service.list_owned(subject=owner, trace_id=uuid4(), mode="bogus")
    with pytest.raises(AccessDeniedError):
        service.get(created.id, subject=other, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        service.archive(created.id, 1, subject=other, trace_id=uuid4())
    with pytest.raises(AgentError, match="conversation_idempotency_conflict"):
        service.create_test(
            request.model_copy(update={"title": "Different input"}), subject=owner, trace_id=uuid4()
        )
    restricted = configuration.policy.model_copy(update={"test_audience_user_ids": (other.id,)})
    scenario.administration.configure(
        configuration.agent_id,
        configuration.agent_version_id,
        1,
        restricted,
        subject=other,
        trace_id=uuid4(),
    )
    with pytest.raises(AccessDeniedError):
        service.get(created.id, subject=owner, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        service.create_test(request, subject=owner, trace_id=uuid4())
    assert service.list_owned(subject=owner, trace_id=uuid4()) == ()
    assert repository.get(created.id) == created
    scenario.administration.configure(
        configuration.agent_id,
        configuration.agent_version_id,
        2,
        configuration.policy,
        subject=other,
        trace_id=uuid4(),
    )
    archived = service.archive(created.id, 1, subject=owner, trace_id=uuid4())
    assert archived.status == "archived" and archived.revision == 2
    assert archived.agent_version_id == created.agent_version_id and archived.owner_id == owner.id
    assert service.list_owned(subject=owner, trace_id=uuid4()) == ()
    assert service.list_owned(subject=owner, trace_id=uuid4(), include_archived=True) == (archived,)
    assert repository.history(created.id) == (created, archived)
    assert [e.operation for e in repository.events(created.id)] == [
        "conversation.created",
        "conversation.archived",
    ]
    assert (
        scenario.assembly.service.repository.version(created.agent_id, created.agent_version_id)
        == scenario.assembly.frozen
    )


def test_the_owner_list_can_be_limited_to_channels_before_paging(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    scenario = entry_authority
    owner = scenario.assembly.source.other
    configuration = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web", "h5"),
        )
    )
    repository = PostgresConversationRepository(conversation_database)
    service = ConversationService(repository, scenario.entry)
    made = {}
    for channel in ("web", "h5"):
        made[channel] = service.create_test(
            ConversationRequest(
                configuration_id=configuration.id,
                channel=channel,  # type: ignore[arg-type]
                title=f"{channel} conversation",
                idempotency_key=f"create-{channel}",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
    listed = lambda **kw: service.list_owned(subject=owner, trace_id=uuid4(), **kw)  # noqa: E731
    assert {c.id for c in listed()} == {made["web"].id, made["h5"].id}
    assert listed(channels=("web",)) == (made["web"],)
    assert listed(channels=("h5",)) == (made["h5"],)
    assert {c.id for c in listed(channels=("web", "h5"))} == {made["web"].id, made["h5"].id}
    assert listed(channels=("wechat",)) == ()
    # the filter is applied before LIMIT/OFFSET, so a page of one keeps its place
    assert listed(channels=("h5",), limit=1, offset=0) == (made["h5"],)
    assert listed(channels=("h5",), limit=1, offset=1) == ()
    assert listed(channels=("web",), limit=1, offset=0, newest=True) == (made["web"],)
    with pytest.raises(AgentError, match="invalid_conversation_page"):
        listed(channels=("web", "sms"))
