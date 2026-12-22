"""Pure command/state probes; no sockets, retained data, model calls or migration fixtures."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import UTC, datetime
from typing import Literal, TypedDict
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.availability_domain import AgentRuntimeAvailabilityState
from agent_platform_api.agent.domain import AgentConfiguration, AgentVersion, AssembledCapability
from agent_platform_api.agent.entry_domain import (
    AgentEntryPolicy,
    AgentRuntimeConfiguration,
    HumanEntrySelector,
)
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.release_governance.domain import (
    AuthorityTarget,
    BindChannel,
    BrowserSettings,
    Candidate,
    Capture,
    Channel,
    ChannelConfiguration,
    Check,
    Command,
    CreateChannel,
    Deployment,
    Environment,
    Lifecycle,
    Operation,
    Preflight,
    Promote,
    Receipt,
    ReleaseError,
    Source,
    WechatSettings,
)
from agent_platform_api.release_governance.repository import Kind
from agent_platform_api.release_governance.service import ReleaseService


class MemoryRepository:
    def __init__(self) -> None:
        self.candidates: dict[UUID, Candidate] = {}
        self.preflights: dict[UUID, Preflight] = {}
        self.deployments: dict[UUID, Deployment] = {}
        self.channels: dict[UUID, Channel] = {}
        self.channel_revisions: list[Channel] = []
        self.deployment_revisions: list[Deployment] = []
        self.receipts: list[Receipt] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        before = deepcopy(self.__dict__)
        try:
            yield
        except Exception:
            self.__dict__.update(before)
            raise

    def candidate(self, identifier: UUID) -> Candidate:
        return self.candidates[identifier]

    def preflight(self, identifier: UUID) -> Preflight:
        return self.preflights[identifier]

    def deployment(self, identifier: UUID) -> Deployment:
        return self.deployments[identifier]

    def channel(self, identifier: UUID) -> Channel:
        return self.channels[identifier]

    def add_candidate(self, value: Candidate) -> None:
        self.candidates[value.id] = value

    def add_preflight(self, value: Preflight) -> None:
        self.preflights[value.id] = value

    def save_deployment(self, value: Deployment, expected: int) -> None:
        assert (
            self.deployments[value.id].revision if value.id in self.deployments else 0
        ) == expected
        self.deployments[value.id] = value
        self.deployment_revisions.append(value)

    def save_channel(self, value: Channel, expected: int) -> None:
        assert (self.channels[value.id].revision if value.id in self.channels else 0) == expected
        self.channels[value.id] = value
        self.channel_revisions.append(value)

    def channel_history(self, identifier: UUID) -> tuple[Channel, ...]:
        return tuple(row for row in self.channel_revisions if row.id == identifier)

    def deployment_history(self, identifier: UUID) -> tuple[Deployment, ...]:
        return tuple(row for row in self.deployment_revisions if row.id == identifier)

    def ids(
        self, kind: Kind, environment: Environment, limit: int, offset: int
    ) -> tuple[UUID, ...]:
        rows: dict[Kind, dict[UUID, Candidate] | dict[UUID, Deployment] | dict[UUID, Channel]] = {
            "candidate": self.candidates,
            "deployment": self.deployments,
            "channel": self.channels,
        }
        return tuple(row.id for row in rows[kind].values() if row.environment == environment)[
            offset : offset + limit
        ]

    def receipt(self, actor: UUID, operation: Operation, key: UUID) -> Receipt | None:
        return next(
            (
                r
                for r in self.receipts
                if (r.actor_id, r.operation, r.key) == (actor, operation, key)
            ),
            None,
        )

    def record(self, receipt: Receipt) -> None:
        self.receipts.append(receipt)

    def binding(self, agent: UUID, environment: Environment, channel: str) -> Channel | None:
        return next(
            (
                r
                for r in self.channels.values()
                if (r.agent_id, r.environment, r.configuration.settings.kind)
                == (agent, environment, channel)
            ),
            None,
        )


class Authority:
    def __init__(self) -> None:
        self.denied: set[UUID | str] = set()

    def require(self, target: AuthorityTarget, subject: Subject, trace: UUID) -> None:
        if subject.id in self.denied or target.action in self.denied or target.id in self.denied:
            raise AccessDeniedError()


class Sources:
    def __init__(self, source: Source) -> None:
        self.source, self.healthy = source, True

    def require_agent(self, agent: UUID, subject: Subject, trace: UUID) -> None:
        assert agent == self.source.version.agent_id

    def capture(self, configuration: UUID, subject: Subject, trace: UUID) -> Source:
        assert configuration == self.source.configuration.id
        return self.source

    def inspect(self, candidate: Candidate, subject: Subject, trace: UUID) -> tuple[Check, ...]:
        return (
            Check(code="dependencies", passed=self.healthy),
            Check(code="environment_runtime", passed=candidate.environment == "TEST"),
        )

    def verify_channel(self, channel: Channel) -> tuple[Check, ...]:
        return (
            Check(
                code="adapter",
                passed=channel.configuration.settings.kind in ("web", "h5", "wechat"),
            ),
        )


def source_for(actor: Subject) -> Source:
    now, trace, agent = datetime.now(UTC), uuid4(), uuid4()
    capability = AssembledCapability(
        publication_id=uuid4(),
        candidate_id=uuid4(),
        digest="1" * 64,
        business_id=uuid4(),
        business_version_id=uuid4(),
        business_hash="2" * 64,
        capability_id=uuid4(),
        capability_version="1",
    )
    version = AgentVersion(
        id=uuid4(),
        agent_id=agent,
        revision=1,
        configuration=AgentConfiguration(
            name="Synthetic release", publication_ids=(capability.publication_id,)
        ),
        capabilities=(capability,),
        integrity_hash="0" * 64,
        actor_id=actor.id,
        trace_id=trace,
        frozen_at=now,
    )
    version = version.model_copy(
        update={"integrity_hash": snapshot_hash(version.model_dump(mode="json"))}
    )
    config = AgentRuntimeConfiguration(
        id=uuid4(),
        agent_id=agent,
        agent_version_id=version.id,
        agent_hash=version.integrity_hash,
        revision=1,
        policy=AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(actor.id,)),
            test_audience_user_ids=(actor.id,),
            channels=("web", "h5", "wechat"),
        ),
        digest="3" * 64,
        actor_id=actor.id,
        trace_id=trace,
        configured_at=now,
    )
    state = AgentRuntimeAvailabilityState(
        configuration_id=config.id,
        configuration_revision=1,
        configuration_digest=config.digest,
        agent_id=agent,
        agent_version_id=version.id,
        agent_hash=version.integrity_hash,
        claim_id=uuid4(),
        claim_hash="4" * 64,
        result_id=uuid4(),
        result_hash="5" * 64,
        model_evidence_hash="6" * 64,
        capabilities=(capability,),
        revision=1,
        actor_id=actor.id,
        trace_id=trace,
        changed_at=now,
        integrity_hash="7" * 64,
    )
    return Source(version=version, configuration=config, availability=state)


class Scenario:
    def __init__(self) -> None:
        self.actor = Subject(uuid4(), SubjectKind.HUMAN)
        self.source = source_for(self.actor)
        self.repo, self.authority = MemoryRepository(), Authority()
        self.sources = Sources(self.source)
        self.service = ReleaseService(self.repo, self.authority, self.sources)

    def run(self, operation: Operation, body: Command, identifier: UUID | None = None) -> Receipt:
        return self.service.execute(operation, body, self.actor, uuid4(), identifier)

    def publish(self, environment: Environment = "TEST") -> Receipt:
        candidate = self.run(
            "capture",
            Capture(
                **base(),
                configuration_id=self.source.configuration.id,
                expected_configuration_revision=1,
                expected_availability_revision=1,
                environment=environment,
            ),
        )
        preflight = self.run("preflight", Command(**base()), candidate.result_id)
        return self.run(
            "promote", Promote(**base(), preflight_id=preflight.result_id), candidate.result_id
        )

    def channel(
        self,
        kind: Literal["web", "h5", "wechat"] = "web",
        audience: tuple[UUID, ...] | None = None,
    ) -> Channel:
        receipt = self.run(
            "channel_create",
            CreateChannel(
                **base(),
                agent_id=self.source.version.agent_id,
                environment="TEST",
                configuration=ChannelConfiguration(
                    name=kind.upper(),
                    settings=WechatSettings(kind="wechat")
                    if kind == "wechat"
                    else BrowserSettings(kind=kind),
                    audience_user_ids=(self.actor.id,) if audience is None else audience,
                ),
            ),
        )
        self.run("channel_verify", Lifecycle(**base(), expected_revision=1), receipt.result_id)
        return self.repo.channel(receipt.result_id)


class BaseCommand(TypedDict):
    idempotency_key: UUID
    reason: str
    confirmed: Literal[True]


def base() -> BaseCommand:
    return {"idempotency_key": uuid4(), "reason": "Synthetic verification", "confirmed": True}


@pytest.mark.parametrize("kind", ("web", "h5"))
def test_lifecycle_blocks_new_entry_but_keeps_original_sources_and_old_receipt(
    kind: Literal["web", "h5"],
) -> None:
    s = Scenario()
    original = s.source.model_dump_json()
    deployment, channel = s.publish(), s.channel(kind)
    binding = BindChannel(
        **base(),
        expected_revision=2,
        deployment_id=deployment.result_id,
        expected_deployment_revision=1,
    )
    bound = s.run("channel_bind", binding, channel.id)
    s.service.require_new_entry(s.source.configuration, kind, s.actor, uuid4())
    s.run("pause", Lifecycle(**base(), expected_revision=1), deployment.result_id)
    with pytest.raises(AccessDeniedError):
        s.service.require_new_entry(s.source.configuration, kind, s.actor, uuid4())
    assert s.run("channel_bind", binding, channel.id) == bound
    assert s.repo.deployment(deployment.result_id).state == "paused"
    s.run("resume", Lifecycle(**base(), expected_revision=2), deployment.result_id)
    s.service.require_new_entry(s.source.configuration, kind, s.actor, uuid4())
    s.sources.healthy = False
    s.run("disable", Lifecycle(**base(), expected_revision=3), deployment.result_id)
    with pytest.raises(ReleaseError):
        s.run("resume", Lifecycle(**base(), expected_revision=4), deployment.result_id)
    assert s.source.model_dump_json() == original


def test_rollback_only_historical_target_and_replay_does_not_switch_again() -> None:
    s = Scenario()
    first, second, channel = s.publish(), s.publish(), s.channel()
    for revision, deployment in ((2, first), (3, second)):
        s.run(
            "channel_bind",
            BindChannel(
                **base(),
                expected_revision=revision,
                deployment_id=deployment.result_id,
                expected_deployment_revision=1,
            ),
            channel.id,
        )
    rollback = BindChannel(
        **base(), expected_revision=4, deployment_id=first.result_id, expected_deployment_revision=1
    )
    receipt = s.run("rollback", rollback, channel.id)
    s.run(
        "channel_bind",
        BindChannel(
            **base(),
            expected_revision=5,
            deployment_id=second.result_id,
            expected_deployment_revision=1,
        ),
        channel.id,
    )
    assert s.run("rollback", rollback, channel.id) == receipt
    assert s.repo.channel(channel.id).deployment_id == second.result_id
    unrelated = s.publish()
    with pytest.raises(ReleaseError, match="not_in_history"):
        s.run(
            "rollback",
            BindChannel(
                **base(),
                expected_revision=6,
                deployment_id=unrelated.result_id,
                expected_deployment_revision=1,
            ),
            channel.id,
        )
    assert len(s.repo.channel_history(channel.id)) == 6


def test_revision_and_digest_conflict_and_current_authority_on_recovery() -> None:
    s = Scenario()
    published = s.publish()
    command = Lifecycle(**base(), expected_revision=1)
    receipt = s.run("pause", command, published.result_id)
    with pytest.raises(ReleaseError, match="idempotency_conflict"):
        s.run("pause", command.model_copy(update={"reason": "Changed"}), published.result_id)
    with pytest.raises(ReleaseError, match="revision_conflict"):
        s.run("resume", Lifecycle(**base(), expected_revision=1), published.result_id)
    s.authority.denied.add("pause")
    with pytest.raises(AccessDeniedError):
        s.service.recover("pause", receipt.key, s.actor, uuid4())
    with pytest.raises(ReleaseError, match="not_found"):
        s.service.recover("pause", receipt.key, Subject(uuid4(), SubjectKind.HUMAN), uuid4())


def test_missing_environment_and_dependency_evidence_cannot_promote() -> None:
    s = Scenario()
    with pytest.raises(ValueError, match="Input should be 'TEST'"):
        s.publish("PROD")
    assert not s.repo.deployments
    s.sources.healthy = False
    with pytest.raises(ReleaseError, match="preflight_blocked"):
        s.publish()
    assert not s.repo.deployments


def test_audience_and_channel_binding_never_widen_pinned_entry() -> None:
    s = Scenario()
    deployment, channel = s.publish(), s.channel()
    outsider = Subject(uuid4(), SubjectKind.HUMAN)
    s.run(
        "channel_bind",
        BindChannel(
            **base(),
            expected_revision=2,
            deployment_id=deployment.result_id,
            expected_deployment_revision=1,
        ),
        channel.id,
    )
    with pytest.raises(AccessDeniedError):
        s.service.require_new_entry(s.source.configuration, "web", outsider, uuid4())
    other_config = s.source.configuration.model_copy(update={"id": uuid4()})
    with pytest.raises(AccessDeniedError):
        s.service.require_new_entry(other_config, "web", s.actor, uuid4())
    assert s.repo.deployment(deployment.result_id).revision == 1


def test_write_journal_failure_rolls_back_effect_and_source_is_unchanged(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = Scenario()
    deployment = s.publish()
    original = s.repo.deployment(deployment.result_id)

    def failed_record(receipt: Receipt) -> None:
        raise RuntimeError("synthetic outbox failure")

    monkeypatch.setattr(s.repo, "record", failed_record)
    with pytest.raises(RuntimeError, match="outbox failure"):
        s.run("pause", Lifecycle(**base(), expected_revision=1), deployment.result_id)
    assert s.repo.deployment(deployment.result_id) == original
    assert s.repo.deployment_history(original.id) == (original,)


def test_routes_are_registered_but_closed_without_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    from test_access_http import access_request

    from agent_platform_api.main import create_app

    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    app = create_app()
    for method, path in (
        ("GET", "test-versions"),
        ("GET", "records/candidate"),
        ("POST", "candidates"),
        ("POST", "channels"),
    ):
        assert (
            access_request(
                app, method, "/v1/release-center/" + path, {} if method == "POST" else None
            )[0]
            == 503
        )
    schema = app.openapi()
    for name in (
        "Capture",
        "Promote",
        "BindChannel",
        "CreateChannel",
        "UpdateChannel",
        "Lifecycle",
    ):
        definitions = schema["components"]["schemas"]
        matches = [value for value in definitions.values() if value.get("title") == name]
        definition = next(value for value in matches if "confirmed" in value["properties"])
        assert definition["additionalProperties"] is False
        assert not {"actor_id", "passed", "state", "authority"}.intersection(
            definition["properties"]
        )
    from agent_platform_api.authorization.catalog import ADMIN_ACTIONS

    assert not any(
        row.resource_type in ("agent_release", "conversation_channel_binding")
        for row in ADMIN_ACTIONS
    )


@pytest.mark.parametrize("kind", ("web", "h5"))
def test_conversation_replay_and_existing_reads_survive_release_pause_but_not_revocation(
    kind: Literal["web", "h5"],
) -> None:
    """Exercise the real ConversationService hook order, including its existing authority check."""
    from contextlib import nullcontext
    from unittest.mock import Mock

    from agent_platform_api.agent.conversation import ConversationService
    from agent_platform_api.agent.conversation_domain import (
        Conversation,
        ConversationRepository,
        ConversationRequest,
    )
    from agent_platform_api.agent.entry import AgentEntryService
    from agent_platform_api.agent.entry_domain import AgentEntryContext

    s = Scenario()
    rows: dict[UUID, Conversation] = {}
    repository = Mock(spec=ConversationRepository)
    repository.transaction.side_effect = nullcontext
    repository.existing.side_effect = lambda owner, key: next(
        (row for row in rows.values() if (row.owner_id, row.idempotency_key) == (owner, key)), None
    )
    repository.get.side_effect = rows.__getitem__
    repository.save.side_effect = lambda row, expected: rows.update({row.id: row})
    entry = Mock(spec=AgentEntryService)
    entry.require_entry.return_value = AgentEntryContext(
        s.source.configuration, s.source.version, s.actor, kind, "runtime"
    )
    entry.require_new_admission.side_effect = lambda context, actor, trace: (
        s.service.require_new_entry(context.configuration, context.channel, actor, trace)
    )
    conversations = ConversationService(repository, entry)
    request = ConversationRequest(
        configuration_id=s.source.configuration.id,
        channel=kind,
        title="Retained conversation",
        idempotency_key="before-release-binding",
    )
    old = conversations.create(request, subject=s.actor, trace_id=uuid4())
    deployment, channel = s.publish(), s.channel(kind)
    s.run(
        "channel_bind",
        BindChannel(
            **base(),
            expected_revision=2,
            deployment_id=deployment.result_id,
            expected_deployment_revision=1,
        ),
        channel.id,
    )
    s.run("pause", Lifecycle(**base(), expected_revision=1), deployment.result_id)
    with pytest.raises(AccessDeniedError):
        conversations.create(
            request.model_copy(update={"idempotency_key": "new-after-pause"}),
            subject=s.actor,
            trace_id=uuid4(),
        )
    assert conversations.create(request, subject=s.actor, trace_id=uuid4()) == old
    assert conversations.get(old.id, subject=s.actor, trace_id=uuid4()) == old
    assert tuple(rows.values()) == (old,)
    entry.require_entry.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        conversations.get(old.id, subject=s.actor, trace_id=uuid4())
    with pytest.raises(AccessDeniedError):
        conversations.create(request, subject=s.actor, trace_id=uuid4())
    assert rows[old.id] == old


def test_preflight_checks_each_current_knowledge_and_model_source_without_provider_call() -> None:
    from types import SimpleNamespace
    from unittest.mock import MagicMock, Mock

    from agent_platform_api.agent.assembly import AgentAssemblyService
    from agent_platform_api.agent.availability import AgentRuntimeAvailability
    from agent_platform_api.agent.model_policy import AgentTestModelEvidence
    from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
    from agent_platform_api.business.domain import ResourceReference
    from agent_platform_api.release_governance.source import PlatformReleaseSource

    s = Scenario()
    reference = ResourceReference(resource_id=uuid4(), version="2")
    policy = ResourceReference(resource_id=uuid4(), version="1")
    evidence = AgentTestModelEvidence(policy=policy, adapter_id="synthetic", adapter_version="1")
    version = s.source.version.model_copy(
        update={
            "configuration": (
                s.source.version.configuration.model_copy(
                    update={"extra_knowledge": (reference,), "model_policy": policy}
                )
            )
        }
    )
    version = version.model_copy(
        update={"integrity_hash": snapshot_hash(version.model_dump(mode="json"))}
    )
    configuration = s.source.configuration.model_copy(update={"agent_hash": version.integrity_hash})
    state = s.source.availability.model_copy(
        update={
            "agent_hash": version.integrity_hash,
            "model_evidence_hash": snapshot_hash(evidence.model_dump(mode="json")),
        }
    )
    source = Source(version=version, configuration=configuration, availability=state)
    candidate = Candidate(
        id=uuid4(),
        owner_id=s.actor.id,
        environment="TEST",
        source=source,
        content_hash=source.content_hash,
        captured_at=datetime.now(UTC),
    )
    runtime = Mock(spec=AgentRuntimeServices)
    availability = Mock(spec=AgentRuntimeAvailability)
    runtime.availability = availability
    availability.administration = Mock()
    availability.administration.repository.get.return_value = configuration
    availability.repository = Mock()
    availability.repository.find.return_value = state
    availability.publications = Mock()
    availability.publications.resolve_available.return_value = SimpleNamespace(
        id=source.version.capabilities[0].candidate_id,
        digest=source.version.capabilities[0].digest,
        declaration=SimpleNamespace(kind="Query"),
    )
    availability.publications.repository.passing_test.return_value = SimpleNamespace(state="passed")
    availability.knowledge = Mock()
    availability.model_policies = Mock()
    model = Mock()
    model.evidence = evidence
    availability.model_policies.resolve.return_value = model
    capability = source.version.capabilities[0]
    passing_run = SimpleNamespace(
        id=uuid4(),
        integrity_hash="a" * 64,
        created_at=datetime.now(UTC),
        capabilities=source.version.capabilities,
        cases=(
            SimpleNamespace(expected_publication_id=capability.publication_id),
            SimpleNamespace(expected_publication_id=None),
        ),
    )
    runtime.routing_evaluations = MagicMock()
    runtime.routing_evaluations.repository.latest_completed.return_value = passing_run
    runtime.routing_evaluations.repository.results.return_value = (
        SimpleNamespace(case_index=0, verdict="passed"),
        SimpleNamespace(case_index=1, verdict="passed"),
    )
    reader = PlatformReleaseSource(Mock(spec=AgentAssemblyService), runtime)
    current_actor = Subject(uuid4(), SubjectKind.HUMAN)
    trace = uuid4()
    passed = reader.inspect(candidate, current_actor, trace)
    assert all(check.passed for check in passed)
    assert {check.code for check in passed} >= {
        "knowledge_publication",
        "model_binding",
        "capability_query_execution",
        "routing_evaluation_passed",
    }
    availability.knowledge.validate.assert_called_once_with(
        (reference,), subject=current_actor, trace_id=trace
    )
    availability.knowledge.validate.side_effect = AccessDeniedError()
    model.evidence = evidence.model_copy(update={"adapter_version": "2"})
    failed = reader.inspect(candidate, current_actor, uuid4())
    assert {check.code for check in failed if not check.passed} == {
        "knowledge_publication",
        "model_binding",
    }
    model.classify.assert_not_called()


def test_web_and_h5_routes_are_independent_and_never_accept_another_channels_audience() -> None:
    s = Scenario()
    web_deployment, h5_deployment = s.publish(), s.publish()
    web, h5 = s.channel("web"), s.channel("h5")
    for channel, deployment in ((web, web_deployment), (h5, h5_deployment)):
        s.run(
            "channel_bind",
            BindChannel(
                **base(),
                expected_revision=2,
                deployment_id=deployment.result_id,
                expected_deployment_revision=1,
            ),
            channel.id,
        )
    s.run("pause", Lifecycle(**base(), expected_revision=1), web_deployment.result_id)
    with pytest.raises(AccessDeniedError):
        s.service.require_new_entry(s.source.configuration, "web", s.actor, uuid4())
    s.service.require_new_entry(s.source.configuration, "h5", s.actor, uuid4())
    outsider = Subject(uuid4(), SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        s.service.require_new_entry(s.source.configuration, "h5", outsider, uuid4())
    assert s.repo.channel(h5.id).deployment_id == h5_deployment.result_id
    assert s.repo.deployment(h5_deployment.result_id).state == "active"
    assert len(s.repo.channel_history(h5.id)) == 3


def _bound(
    s: Scenario, kind: Literal["web", "h5"] = "web", audience: tuple[UUID, ...] | None = None
) -> tuple[Receipt, Channel]:
    deployment, channel = s.publish(), s.channel(kind, audience)
    s.run(
        "channel_bind",
        BindChannel(
            **base(),
            expected_revision=2,
            deployment_id=deployment.result_id,
            expected_deployment_revision=1,
        ),
        channel.id,
    )
    return deployment, s.repo.channel(channel.id)


def test_a_live_binding_serves_only_the_exact_configuration_on_its_own_channel() -> None:
    s = Scenario()
    outsider = Subject(uuid4(), SubjectKind.HUMAN)
    assert s.service.serves(s.source.configuration, "web", s.actor) is False  # nothing published
    _bound(s, audience=())
    assert s.service.serves(s.source.configuration, "web", s.actor) is True
    assert s.service.serves(s.source.configuration, "web", outsider) is True  # no channel audience
    assert s.service.serves(s.source.configuration, "h5", outsider) is False  # no binding there
    older = s.source.configuration.model_copy(update={"revision": 2})
    assert s.service.serves(older, "web", outsider) is False
    other_digest = s.source.configuration.model_copy(update={"digest": "f" * 64})
    assert s.service.serves(other_digest, "web", outsider) is False
    other = s.source.configuration.model_copy(update={"id": uuid4()})
    assert s.service.serves(other, "web", outsider) is False


def test_the_channels_own_audience_limits_who_a_live_binding_serves() -> None:
    s = Scenario()
    outsider = Subject(uuid4(), SubjectKind.HUMAN)
    _bound(s, audience=(s.actor.id,))
    assert s.service.serves(s.source.configuration, "web", s.actor) is True
    assert s.service.serves(s.source.configuration, "web", outsider) is False


def test_a_paused_deployment_or_disabled_channel_serves_nobody() -> None:
    s = Scenario()
    outsider = Subject(uuid4(), SubjectKind.HUMAN)
    deployment, channel = _bound(s, audience=())
    assert s.service.serves(s.source.configuration, "web", outsider) is True
    s.repo.channels[channel.id] = channel.model_copy(update={"enabled": False})
    assert s.service.serves(s.source.configuration, "web", outsider) is False
    s.repo.channels[channel.id] = channel
    s.run("pause", Lifecycle(**base(), expected_revision=1), deployment.result_id)
    assert s.service.serves(s.source.configuration, "web", outsider) is False


def test_a_visitor_channel_or_a_missing_deployment_never_serves_people() -> None:
    s = Scenario()
    outsider = Subject(uuid4(), SubjectKind.HUMAN)
    _, channel = _bound(s, audience=())
    visitor = channel.configuration.model_copy(
        update={"settings": BrowserSettings(kind="web", audience="visitor")}
    )
    s.repo.channels[channel.id] = channel.model_copy(update={"configuration": visitor})
    assert s.service.serves(s.source.configuration, "web", outsider) is False
    s.repo.channels[channel.id] = channel
    s.repo.deployments.clear()
    assert s.service.serves(s.source.configuration, "web", outsider) is False
