"""Local contract probes: real Conversation creation with a synthetic release repository."""

from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from copy import deepcopy
from types import SimpleNamespace
from typing import Literal, cast
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from test_release_governance import Scenario, base

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationEvent
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.entry_domain import AgentEntryContext
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.release_governance.domain import (
    BindChannel,
    Lifecycle,
    ReleaseError,
    Source,
)
from agent_platform_api.release_governance.routing import (
    ReleasedConversationService,
    RoutedConversationRequest,
)
from agent_platform_api.runtime.domain import RuntimeNotFound
from agent_platform_api.runtime.task_service import HumanTaskService


class Conversations:
    def __init__(self) -> None:
        self.rows: dict[UUID, Conversation] = {}

    @contextmanager
    def transaction(self) -> Iterator[None]:
        before = deepcopy(self.rows)
        try:
            yield
        except Exception:
            self.rows = before
            raise

    def existing(self, owner: UUID, key: str) -> Conversation | None:
        return next(
            (r for r in self.rows.values() if (r.owner_id, r.idempotency_key) == (owner, key)), None
        )

    def get(self, identifier: UUID) -> Conversation:
        return self.rows[identifier]

    def save(self, value: Conversation, expected: int) -> None:
        assert expected == 0 and self.existing(value.owner_id, value.idempotency_key) is None
        self.rows[value.id] = value

    def list_owned(
        self,
        owner_id: UUID,
        include_archived: bool,
        limit: int,
        offset: int,
        agent_id: UUID | None = None,
        mode: str | None = None,
        newest: bool = False,
        channels: tuple[str, ...] | None = None,
    ) -> tuple[Conversation, ...]:
        rows = [
            r
            for r in self.rows.values()
            if r.owner_id == owner_id
            and (agent_id is None or r.agent_id == agent_id)
            and (mode is None or r.mode == mode)
            and (channels is None or r.channel in channels)
        ]
        return tuple(reversed(rows) if newest else rows)[offset : offset + limit]

    def history(self, identifier: UUID) -> tuple[Conversation, ...]:
        return (self.get(identifier),)

    def events(self, identifier: UUID) -> tuple[ConversationEvent, ...]:
        return ()


class Entry:
    def __init__(self, scenario: Scenario) -> None:
        self.scenario = scenario
        self.sources = {scenario.source.configuration.id: scenario.source}
        self.revoked = False

    def require_entry(
        self, identifier: UUID, channel: str, *, subject: Subject, trace_id: UUID
    ) -> AgentEntryContext:
        source = self.sources[identifier]
        if (
            self.revoked
            or subject != self.scenario.actor
            or channel not in source.configuration.policy.channels
        ):
            raise AccessDeniedError()
        assert channel in ("web", "h5", "wechat")
        return AgentEntryContext(source.configuration, source.version, subject, channel, "runtime")

    def require_new_admission(
        self, context: AgentEntryContext, subject: Subject, trace: UUID
    ) -> None:
        self.scenario.service.require_new_entry(
            context.configuration, context.channel, subject, trace
        )


class RouteScenario(Scenario):
    def __init__(self) -> None:
        super().__init__()
        self.entry, self.conversations = Entry(self), Conversations()
        self.routing = ReleasedConversationService(
            self.service,
            ConversationService(self.conversations, cast(AgentEntryService, self.entry)),
        )

    def request(self) -> RoutedConversationRequest:
        return RoutedConversationRequest(
            agent_id=self.source.version.agent_id,
            channel="web",
            title="Synthetic route test",
            idempotency_key="open-" + str(uuid4()),
            fallback_configuration_id=self.source.configuration.id,
        )

    def open(self, request: RoutedConversationRequest) -> Conversation:
        return self.routing.open(request, self.actor, uuid4())

    def bind(self, channel_id: UUID, revision: int) -> UUID:
        published = self.publish()
        self.run(
            "channel_bind",
            BindChannel(
                **base(),
                expected_revision=revision,
                deployment_id=published.result_id,
                expected_deployment_revision=1,
            ),
            channel_id,
        )
        return published.result_id

    def next_version(self) -> None:
        original = self.source
        version = original.version.model_copy(update={"id": uuid4(), "revision": 2})
        version = version.model_copy(
            update={"integrity_hash": snapshot_hash(version.model_dump(mode="json"))}
        )
        config = original.configuration.model_copy(
            update={
                "id": uuid4(),
                "agent_version_id": version.id,
                "agent_hash": version.integrity_hash,
            }
        )
        availability = original.availability.model_copy(
            update={
                "configuration_id": config.id,
                "agent_version_id": version.id,
                "agent_hash": version.integrity_hash,
            }
        )
        self.source = Source(version=version, configuration=config, availability=availability)
        self.sources.source = self.source
        self.entry.sources[config.id] = self.source


@pytest.mark.parametrize("kind", ["web", "h5"])
def test_stale_portal_resolves_current_version_and_recovery_pins_original(
    kind: Literal["web", "h5"],
) -> None:
    s = RouteScenario()
    request = s.request().model_copy(update={"channel": kind})
    channel = s.channel(kind)
    first = s.bind(channel.id, 2)
    original = s.open(request)
    s.next_version()
    second = s.bind(channel.id, 3)
    # The browser still has the original configuration. The server selects the active route.
    new_request = request.model_copy(update={"idempotency_key": "new-" + str(uuid4())})
    current = s.open(new_request)
    assert current.configuration_id == s.source.configuration.id != original.configuration_id
    assert s.open(request) == original
    assert s.routing.recover(request.idempotency_key, s.actor, uuid4()) == original
    s.run(
        "rollback",
        BindChannel(
            **base(), expected_revision=4, deployment_id=first, expected_deployment_revision=1
        ),
        channel.id,
    )
    assert s.open(new_request) == current
    assert (
        s.open(request.model_copy(update={"idempotency_key": "after-rollback"})).configuration_id
        == original.configuration_id
    )
    assert s.repo.deployment(second).state == "active"
    assert len(s.conversations.rows) == 3


def test_pause_preserves_original_receipt_but_blocks_new_open_without_legacy_fallback() -> None:
    s = RouteScenario()
    channel = s.channel()
    deployment = s.bind(channel.id, 2)
    request = s.request()
    original = s.open(request)
    s.run("pause", Lifecycle(**base(), expected_revision=1), deployment)
    assert s.open(request) == original
    with pytest.raises(AccessDeniedError):
        s.open(request.model_copy(update={"idempotency_key": "different"}))
    s.entry.revoked = True
    with pytest.raises(AccessDeniedError):
        s.routing.recover(request.idempotency_key, s.actor, uuid4())
    assert len(s.conversations.rows) == 1


@pytest.mark.parametrize(
    "field,value", [("title", "Changed"), ("channel", "h5"), ("agent_id", uuid4())]
)
def test_changed_request_cannot_reuse_original_key(field: str, value: object) -> None:
    s = RouteScenario()
    request = s.request()
    s.open(request)
    with pytest.raises(AgentError, match="idempotency_conflict"):
        s.open(request.model_copy(update={field: value}))
    assert len(s.conversations.rows) == 1


def test_legacy_entry_is_explicit_and_cannot_nominate_another_agent_or_machine() -> None:
    s = RouteScenario()
    request = s.request()
    with pytest.raises(AccessDeniedError):
        s.open(request.model_copy(update={"fallback_configuration_id": None}))
    with pytest.raises(AccessDeniedError):
        s.open(request.model_copy(update={"agent_id": uuid4()}))
    for kind in (SubjectKind.HUMAN, SubjectKind.SERVICE):
        other = Subject(uuid4(), kind)
        with pytest.raises((AccessDeniedError, AgentError)):
            s.routing.recover(request.idempotency_key, other, uuid4())
        with pytest.raises(AccessDeniedError):
            s.routing.open(request, other, uuid4())
    assert not s.conversations.rows
    assert s.open(request).configuration_id == request.fallback_configuration_id


@pytest.mark.parametrize(
    "extra",
    [{"actor_id": str(uuid4())}, {"environment": "PROD"}, {"channel": "api"}, {"confirmed": True}],
)
def test_routed_request_does_not_widen_environment_identity_or_confirmation(
    extra: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        RoutedConversationRequest.model_validate(
            {**RouteScenario().request().model_dump(), **extra}
        )


def test_http_routes_are_closed_without_composition(monkeypatch: pytest.MonkeyPatch) -> None:
    from test_access_http import access_request

    from agent_platform_api.main import create_app

    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    app = create_app()
    for method, path in (("POST", "conversations"), ("GET", "conversation-receipts/open-original")):
        assert (
            access_request(
                app, method, "/v1/release-center/" + path, {} if method == "POST" else None
            )[0]
            == 503
        )
    schema = app.openapi()["components"]["schemas"]["RoutedConversationRequest"]
    assert schema["additionalProperties"] is False


def test_my_agents_lists_only_what_open_would_accept() -> None:
    s = RouteScenario()
    channel = s.channel()
    # unbound channel: not openable, not listed
    assert s.routing.my_agents("web", s.actor, uuid4()) == ()
    deployment = s.bind(channel.id, 2)
    listed = s.routing.my_agents("web", s.actor, uuid4())
    assert [item.agent_id for item in listed] == [s.source.version.agent_id]
    item = listed[0]
    assert (item.environment, item.channel_id, item.deployment_id) == (
        "TEST",
        channel.id,
        deployment,
    )
    assert item.configuration_id == s.source.configuration.id and item.name
    # the same agent opens through the routed conversation service
    assert s.open(s.request()).agent_id == item.agent_id
    # other channel kind has no channel
    assert s.routing.my_agents("h5", s.actor, uuid4()) == ()
    # a human outside the audience sees nothing and open is still denied
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    assert s.routing.my_agents("web", stranger, uuid4()) == ()
    with pytest.raises(AccessDeniedError):
        s.routing.open(
            s.request().model_copy(update={"idempotency_key": "x-" + str(uuid4())}),
            stranger,
            uuid4(),
        )
    # non-human subjects are refused outright
    with pytest.raises(AccessDeniedError):
        s.routing.my_agents("web", Subject(uuid4(), SubjectKind.SERVICE), uuid4())


def test_my_agents_drops_a_paused_deployment_like_open_does() -> None:
    s = RouteScenario()
    channel = s.channel()
    deployment = s.bind(channel.id, 2)
    assert len(s.routing.my_agents("web", s.actor, uuid4())) == 1
    s.run("pause", Lifecycle(**base(), expected_revision=1), deployment)
    assert s.routing.my_agents("web", s.actor, uuid4()) == ()
    with pytest.raises(AccessDeniedError):
        s.open(s.request().model_copy(update={"idempotency_key": "paused-" + str(uuid4())}))


def test_the_wechat_channel_opens_a_released_conversation_for_audience_members_only() -> None:
    s = RouteScenario()
    channel = s.channel("wechat")
    s.bind(channel.id, 2)
    request = s.request().model_copy(
        update={"channel": "wechat", "fallback_configuration_id": None}
    )
    mine = s.routing.my_agents("wechat", s.actor, uuid4())
    assert [m.agent_id for m in mine] == [s.source.version.agent_id]
    opened = s.open(request)
    assert opened.channel == "wechat" and opened.owner_id == s.actor.id and opened.mode == "runtime"
    assert s.open(request) == opened  # idempotent by key
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    assert s.routing.my_agents("wechat", stranger, uuid4()) == ()
    with pytest.raises(AccessDeniedError):
        s.routing.open(
            request.model_copy(update={"idempotency_key": "stranger"}), stranger, uuid4()
        )
    assert s.routing.my_agents("web", s.actor, uuid4()) == ()  # a wechat channel is not a web one


def test_a_disabled_or_unbound_wechat_channel_is_not_selectable_or_openable() -> None:
    s = RouteScenario()
    channel = s.channel("wechat")
    request = s.request().model_copy(
        update={"channel": "wechat", "fallback_configuration_id": None}
    )
    with pytest.raises(AccessDeniedError):  # not bound to a deployment yet
        s.open(request)
    assert s.routing.my_agents("wechat", s.actor, uuid4()) == ()
    deployment = s.bind(channel.id, 2)
    assert s.routing.my_agents("wechat", s.actor, uuid4())
    s.run("pause", Lifecycle(**base(), expected_revision=1), deployment)
    assert s.routing.my_agents("wechat", s.actor, uuid4()) == ()
    with pytest.raises(AccessDeniedError):
        s.open(request.model_copy(update={"idempotency_key": "after-pause"}))


def test_an_empty_channel_audience_follows_the_entry_audience() -> None:
    s = RouteScenario()
    channel = s.channel("wechat", audience=())
    assert channel.configuration.audience_user_ids == ()
    s.bind(channel.id, 2)
    request = s.request().model_copy(
        update={"channel": "wechat", "fallback_configuration_id": None}
    )
    assert [m.agent_id for m in s.routing.my_agents("wechat", s.actor, uuid4())] == [
        s.source.version.agent_id
    ]
    assert s.open(request).channel == "wechat"  # an entry-audience member needs no channel audience
    stranger = Subject(
        uuid4(), SubjectKind.HUMAN
    )  # outside the entry audience: the entry checks still run
    assert s.routing.my_agents("wechat", stranger, uuid4()) == ()
    with pytest.raises(AccessDeniedError):
        s.routing.open(
            request.model_copy(update={"idempotency_key": "stranger"}), stranger, uuid4()
        )
    s.entry.revoked = True  # an entry that no longer admits the person refuses on every path
    assert s.routing.my_agents("wechat", s.actor, uuid4()) == ()
    with pytest.raises(AccessDeniedError):
        s.open(request.model_copy(update={"idempotency_key": "revoked"}))


def test_a_non_empty_channel_audience_behaves_as_before_and_never_widens() -> None:
    s = RouteScenario()
    channel = s.channel("web", audience=(s.actor.id,))
    s.bind(channel.id, 2)
    assert s.open(s.request()).channel == "web"
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    assert s.routing.my_agents("web", stranger, uuid4()) == ()
    wide = RouteScenario()
    widened = wide.channel(
        "web", audience=(wide.actor.id, uuid4())
    )  # the extra person is not in the entry audience
    with pytest.raises(ReleaseError, match="release_audience_widening"):
        wide.bind(widened.id, 2)


class Human:
    """The runtime side of `work_agent`: the instance and the caller's current read authority."""

    def __init__(self, scenario: Scenario, *, instance: SimpleNamespace | None = None) -> None:
        capability = scenario.source.version.capabilities[0]
        self.instance = instance or SimpleNamespace(
            id=uuid4(),
            business_id=capability.business_id,
            version_id=capability.business_version_id,
        )
        self.readable = True
        self.runtime = SimpleNamespace(transaction=nullcontext, instance=self._instance)
        self.authorization = SimpleNamespace(require_instance_read=self._require)

    def _instance(self, identifier: UUID) -> SimpleNamespace:
        if identifier != self.instance.id:
            raise RuntimeNotFound("instance_not_found")
        return self.instance

    def _require(self, subject: Subject, instance: object, trace: UUID) -> None:
        if not self.readable:
            raise AccessDeniedError()


def work_scenario() -> tuple[RouteScenario, Human]:
    s = RouteScenario()
    version = s.source.version
    s.entry.administration = SimpleNamespace(  # type: ignore[attr-defined]
        agents=SimpleNamespace(version=lambda agent, version_id: version)
    )
    s.bind(s.channel().id, 2)
    return s, Human(s)


def ask(
    s: RouteScenario,
    human: Human,
    instance: UUID,
    channel: Literal["web", "h5"] = "web",
    subject: Subject | None = None,
) -> UUID | None:
    return s.routing.work_agent(
        instance, channel, subject or s.actor, uuid4(), cast(HumanTaskService, human)
    )


def test_work_agent_returns_the_agent_that_covers_the_instance_for_this_caller() -> None:
    s, human = work_scenario()
    assert ask(s, human, human.instance.id) == s.source.version.agent_id
    # an agent the caller cannot open is never returned (no h5 channel, a stranger)
    assert ask(s, human, human.instance.id, "h5") is None
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    assert ask(s, human, human.instance.id, subject=stranger) is None


def test_work_agent_is_none_when_no_agent_covers_the_business_version() -> None:
    s, _human = work_scenario()
    capability = s.source.version.capabilities[0]
    other_business = Human(
        s, instance=SimpleNamespace(id=uuid4(), business_id=uuid4(), version_id=uuid4())
    )
    assert ask(s, other_business, other_business.instance.id) is None
    other_version = Human(
        s,
        instance=SimpleNamespace(
            id=uuid4(), business_id=capability.business_id, version_id=uuid4()
        ),
    )
    assert ask(s, other_version, other_version.instance.id) is None


def test_work_agent_needs_current_read_access_and_an_existing_instance() -> None:
    s, human = work_scenario()
    human.readable = False  # not a participant and not a candidate of an open task
    with pytest.raises(AccessDeniedError):
        ask(s, human, human.instance.id)
    human.readable = True
    with pytest.raises(RuntimeNotFound):
        ask(s, human, uuid4())
    with pytest.raises(AccessDeniedError):
        ask(s, human, human.instance.id, subject=Subject(uuid4(), SubjectKind.SERVICE))
