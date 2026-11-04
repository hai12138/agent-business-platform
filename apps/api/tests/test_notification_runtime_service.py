"""Notification effects use original task facts and survive control/receipt repetition."""

from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from fastapi import FastAPI
from runtime_http_fixtures import runtime_request
from test_runtime_blueprint_contract import runtime_blueprint_payload

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.content.api import get_subject
from agent_platform_api.events.delivery import EventEnvelope
from agent_platform_api.plugin_runtime.api import notification_error, router
from agent_platform_api.plugin_runtime.domain import ActivateNotificationRuntime, PluginRuntimeError
from agent_platform_api.plugin_runtime.records import ChangeRuntimeControl, checked
from agent_platform_api.plugin_runtime.service import NotificationRuntimeService
from agent_platform_api.plugins.domain import digest
from agent_platform_api.runtime.domain import RuntimeEvent, WorkflowDeployment


class Store:
    def __init__(self):
        self.activations = {}
        self.controls = []
        self.links = []
        self.occurrences = []
        self.notifications = {}
        self.reads = {}
        self.events = {}

    def transaction(self):
        return nullcontext()

    def activation(self, identity):
        return self.activations[identity]

    def activation_receipt(self, actor, key):
        return next(
            (
                v
                for v in self.activations.values()
                if (v.actor_id, v.idempotency_key) == (actor, key)
            ),
            None,
        )

    def for_deployment(self, identity):
        return next((v for v in self.activations.values() if v.deployment_id == identity), None)

    def save_activation(self, value):
        self.activations[value.id] = value

    def control(self, activation):
        return [v for v in self.controls if v.activation_id == activation][-1]

    def control_receipt(self, actor, key):
        return next(
            (v for v in self.controls if (v.actor_id, v.idempotency_key) == (actor, key)), None
        )

    def save_control(self, value):
        self.controls.append(value)

    def link(self, activation, service, subscription):
        self.links.append((activation, service, subscription.id))

    def subscriptions(self):
        return tuple(v for v in self.links if self.control(v[0]).enabled)

    def source(self, identity):
        return self.events.get(identity)

    def existing_occurrence(self, a, b, t, c):
        return any(
            (v.activation_id, v.binding_id, v.task_id, v.command_id) == (a, b, t, c)
            for v in self.occurrences
        )

    def save_occurrence(self, o, i):
        self.occurrences.append(o)
        self.notifications[i.id] = i

    def occurrence(self, identity):
        return next(v for v in self.occurrences if v.id == identity)

    def intent(self, identity):
        return self.notifications[identity]

    def intents(self, actor, after, limit):
        return tuple(
            sorted(
                (
                    v
                    for v in self.notifications.values()
                    if v.recipient_id == actor and (after is None or v.id > after)
                ),
                key=lambda v: v.id,
            )
        )[:limit]

    def read(self, identity, actor):
        return self.reads.get((identity, actor))

    def save_read(self, value):
        self.reads[value.intent_id, value.actor_id] = value

    def read_receipt(self, actor, key):
        return next(
            (v for v in self.reads.values() if (v.actor_id, v.idempotency_key) == (actor, key)),
            None,
        )


class Authority:
    denied = False
    recipient_denied = False

    def require(self, *args, **kwargs):
        if self.denied:
            raise AccessDeniedError()

    def recipient(self, *args):
        if self.recipient_denied:
            raise AccessDeniedError()


class Scenario:
    def __init__(self, recipient="applicant"):
        self.now = datetime.now(UTC)
        self.actor = Subject(uuid4(), SubjectKind.HUMAN)
        self.worker = uuid4()
        data = runtime_blueprint_payload()
        data["schema_version"] = "5"
        data["plugin_runtime"] = {
            "bindings": [
                dict(
                    id=str(uuid4()),
                    node_id="review",
                    mechanism="notification",
                    manifest=dict(resource_id=str(uuid4()), version="2"),
                    channel=dict(resource_id=str(uuid4()), version="2"),
                    service_identity=dict(resource_id=str(self.worker), version="1"),
                    parameters=[
                        dict(name="event", value="task.completed"),
                        dict(name="recipient", value=recipient),
                    ],
                )
            ]
        }
        self.blueprint = Blueprint.model_validate(data)
        self.deployment = WorkflowDeployment(
            id=uuid4(),
            business_id=uuid4(),
            version_id=uuid4(),
            snapshot_hash="a" * 64,
            artifact_hash="b" * 64,
            process_key="test",
            artifact="<test/>",
            engine_deployment_id="engine",
            definition_id="definition",
            created_at=self.now,
        )
        self.instance = NS(id=uuid4(), deployment_id=self.deployment.id, applicant_id=uuid4())
        self.task = NS(
            id=uuid4(),
            node_id="review",
            instance_id=self.instance.id,
            state="completed",
            revision=3,
        )
        self.command = NS(
            id=uuid4(), actor_id=uuid4(), kind="task", state="succeeded", target_id=self.task.id
        )
        self.store = Store()
        self.auth = Authority()
        self.registered = []
        self.scans = []
        binding = self.blueprint.plugin_runtime.bindings[0]
        self.qualified = (
            NS(
                binding=binding,
                manifest=NS(configuration_digest="c" * 64),
                channel=NS(configuration_digest="d" * 64),
            ),
        )
        self.qualifier = NS(resolve=lambda _: self.qualified)
        self.delivery = NS(
            transaction=nullcontext,
            register=lambda s: self.registered.append(s),
            scan=lambda s, state: self.scans.append(state),
            subscription=lambda i: next(s for s in self.registered if s.id == i),
            deliveries=lambda _: (),
        )
        runtime = NS(
            versions=NS(
                version=lambda *args: NS(blueprint=self.blueprint, integrity_hash="a" * 64)
            ),
            repository=NS(
                deployment=lambda _: self.deployment,
                instance=lambda _: self.instance,
                receipt=lambda _: self.command,
            ),
        )
        tasks = NS(
            human=NS(
                tasks=NS(task=lambda _: self.task),
                authorization=NS(require_instance_read=lambda *args: None),
            )
        )
        self.service = NotificationRuntimeService(
            self.store,
            runtime,
            tasks,
            self.auth,
            self.qualifier,
            self.delivery,
            clock=lambda: self.now,
        )
        self.request = ActivateNotificationRuntime(
            version_id=self.deployment.version_id,
            deployment_id=self.deployment.id,
            snapshot_hash="a" * 64,
            configuration_digest=digest(self.blueprint.plugin_runtime),
            idempotency_key=uuid4(),
            reason="unit notification",
        )

    def activate(self):
        self.view = self.service.activate(
            self.deployment.business_id, self.request, self.actor, uuid4()
        )
        return self.view

    def event(self, **updates):
        e = RuntimeEvent(
            id=uuid4(),
            aggregate_id=self.task.id,
            business_id=self.deployment.business_id,
            version_id=self.deployment.version_id,
            actor_id=self.command.actor_id,
            event_type="task.completed",
            revision=3,
            command_id=self.command.id,
            trace_id=uuid4(),
            occurred_at=self.now + timedelta(seconds=1),
            instance_id=self.instance.id,
            node_id="review",
            outcome="accepted",
        )
        e = e.model_copy(update=updates)
        self.store.events[e.id] = e
        return EventEnvelope(
            id=e.id, stream="workflow", payload={"outcome": "forged payload ignored"}
        )

    def consume(self, e):
        self.service.consume(self.view.activation.id, self.worker, e)

    def toggle(self, enabled):
        return self.service.change(
            self.view.activation.id,
            ChangeRuntimeControl(
                expected_revision=self.store.control(self.view.activation.id).revision,
                enabled=enabled,
                reason="control test",
                idempotency_key=uuid4(),
            ),
            self.actor,
            uuid4(),
        )


def test_explicit_activation_receipt_and_immutable_dependency_snapshot():
    f = Scenario()
    first = f.activate()
    assert f.activate() == first
    assert len(f.store.activations) == len(f.registered) == 1 and f.scans == ["skipped"]
    assert checked(type(first.activation), first.activation.model_dump()) == first.activation
    f.request = f.request.model_copy(update={"reason": "different"})
    with pytest.raises(PluginRuntimeError, match="idempotency_conflict"):
        f.activate()
    f.auth.denied = True
    with pytest.raises(AccessDeniedError):
        f.service.get(first.activation.id, f.actor, uuid4())


@pytest.mark.parametrize("recipient", ["applicant", "completing_actor"])
def test_original_source_repetition_recipient_read_and_revoke(recipient):
    f = Scenario(recipient)
    f.activate()
    e = f.event()
    f.consume(e)
    f.consume(e)
    f.consume(f.event())
    assert len(f.store.notifications) == len(f.store.occurrences) == 1
    intent = next(iter(f.store.notifications.values()))
    expected = f.instance.applicant_id if recipient == "applicant" else f.command.actor_id
    actor = Subject(expected, SubjectKind.HUMAN)
    item = f.service.inbox_item(intent.id, actor, uuid4())
    assert (
        item.outcome == "accepted"
        and item.transport == "platform_inbox"
        and not item.external_delivery
    )
    first = f.service.mark_read(intent.id, uuid4(), actor, uuid4())
    assert f.service.mark_read(intent.id, uuid4(), actor, uuid4()) == first
    with pytest.raises(AccessDeniedError):
        f.service.inbox_item(intent.id, f.actor, uuid4())
    f.auth.recipient_denied = True
    with pytest.raises(AccessDeniedError):
        f.service.mark_read(intent.id, first.idempotency_key, actor, uuid4())


def test_pause_resume_keeps_original_source_and_cas():
    f = Scenario()
    f.activate()
    e = f.event()
    paused = f.toggle(False)
    assert not paused.control.enabled and not f.store.subscriptions()
    with pytest.raises(PluginRuntimeError, match="suspended"):
        f.consume(e)
    assert not f.store.notifications
    with pytest.raises(PluginRuntimeError, match="activation_required"):
        f.service.admit(f.deployment, start=True)
    f.service.admit(f.deployment, start=False)
    with pytest.raises(PluginRuntimeError, match="control_changed"):
        f.toggle(False)
    resumed = f.toggle(True)
    f.consume(e)
    assert resumed.control.revision == 3 and len(f.store.notifications) == 1


@pytest.mark.parametrize(
    "updates",
    [
        {"event_type": "task.created"},
        {"occurred_at": datetime(2000, 1, 1, tzinfo=UTC)},
        {"business_id": uuid4()},
        {"version_id": uuid4()},
    ],
)
def test_unrelated_or_pre_activation_events_create_no_notification(updates):
    f = Scenario()
    f.activate()
    f.consume(f.event(**updates))
    assert not f.store.notifications


@pytest.mark.parametrize(
    "updates",
    [
        {"source": "engine"},
        {"error_code": "failure"},
        {"command_id": None},
        {"instance_id": None},
        {"revision": 8},
    ],
)
def test_invalid_original_task_facts_are_refused(updates):
    f = Scenario()
    f.activate()
    with pytest.raises(PluginRuntimeError, match="source_invalid"):
        f.consume(f.event(**updates))
    assert not f.store.notifications


def test_revoked_dependency_and_ineligible_recipient_are_distinct():
    f = Scenario()
    f.activate()
    e = f.event()
    f.auth.recipient_denied = True
    f.consume(e)
    intent = next(iter(f.store.notifications.values()))
    assert intent.state == "blocked"
    f.qualifier.resolve = lambda _: ()
    with pytest.raises(PluginRuntimeError, match="dependencies_changed"):
        f.service.admit(f.deployment, start=True)
    f.toggle(False)
    with pytest.raises(PluginRuntimeError, match="dependencies_changed"):
        f.toggle(True)
    assert f.store.control(f.view.activation.id).revision == 2


def test_inbox_route_accepts_bounded_pagination_and_does_not_echo_invalid_input():
    f = Scenario()
    f.activate()
    f.consume(f.event())
    actor = Subject(f.instance.applicant_id, SubjectKind.HUMAN)
    app = FastAPI()
    app.include_router(router)
    app.state.notification_runtime = f.service
    app.dependency_overrides[get_subject] = lambda: actor
    app.add_exception_handler(PluginRuntimeError, notification_error)
    headers = []

    async def observed(scope, receive, send):
        async def capture(message):
            if message["type"] == "http.response.start":
                headers.extend(message["headers"])
            await send(message)

        await app(scope, receive, capture)

    status, body = runtime_request(observed, "GET", "/v1/notification-inbox?limit=1")
    assert status == 200 and len(body["items"]) == 1
    assert (b"cache-control", b"no-store") in headers
    for query in [
        "limit=0",
        "limit=1&limit=2",
        "unexpected=private-marker",
        "after_id=private-marker",
    ]:
        status, body = runtime_request(app, "GET", "/v1/notification-inbox?" + query)
        assert status == 422 and "private-marker" not in str(body)
