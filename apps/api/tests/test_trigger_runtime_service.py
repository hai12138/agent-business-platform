"""Trigger consent, original source matching, pause and one retained Runtime command."""

from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from test_notification_runtime_service import Scenario

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.automation.timers import TimerState
from agent_platform_api.automation.trigger_domain import ActivateTriggers
from agent_platform_api.automation.trigger_qualification import (
    LocalTriggerQualification,
    QualifiedTrigger,
    trigger_specs,
)
from agent_platform_api.automation.trigger_service import TriggerRuntimeService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.plugin_runtime.domain import PluginRuntimeError
from agent_platform_api.plugin_runtime.records import ChangeRuntimeControl, seal
from agent_platform_api.plugins.domain import digest
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.domain import BusinessStart, RuntimeValidationError
from agent_platform_api.runtime.service import RuntimeService


class Store:
    def __init__(self):
        self.rows = {
            name: []
            for name in (
                "trigger_activation",
                "trigger_control",
                "trigger_occurrence",
                "trigger_timer_state",
                "trigger_start_link",
            )
        }
        self.links = []

    def transaction(self):
        return nullcontext()

    def insert(self, table, row):
        self.rows[table].append(row)

    def activation(self, i):
        return next(r for r in self.rows["trigger_activation"] if r.id == i)

    def for_deployment(self, i):
        return next((r for r in self.rows["trigger_activation"] if r.deployment_id == i), None)

    def control(self, i):
        return [r for r in self.rows["trigger_control"] if r.activation_id == i][-1]

    def receipt(self, actor, key, control=False):
        return next(
            (
                r
                for r in self.rows["trigger_control" if control else "trigger_activation"]
                if (r.actor_id, r.idempotency_key) == (actor, key)
            ),
            None,
        )

    def subscribe(self, a, p, s):
        self.links.append((a, p, s.id))

    def subscriptions(self):
        return tuple(r for r in self.links if self.control(r[0]).enabled)

    def occurrence(self, i):
        return next(r for r in self.rows["trigger_occurrence"] if r.id == i)

    def existing(self, a, b, e):
        return next(
            (
                r
                for r in self.rows["trigger_occurrence"]
                if (r.activation_id, r.binding_id, r.source_event_id) == (a, b, e)
            ),
            None,
        )

    def state(self, i):
        return [r for r in self.rows["trigger_timer_state"] if r.occurrence_id == i][-1]

    def start_link(self, i):
        return next((r for r in self.rows["trigger_start_link"] if r.occurrence_id == i), None)


class Fixture(Scenario):
    def __init__(self, kind="event"):
        super().__init__()
        before = self.blueprint.model_dump(mode="json")
        self.source_version = self.deployment.version_id
        self.source_business = self.deployment.business_id
        self.deployment = self.deployment.model_copy(update={"version_id": uuid4()})
        declaration = {"kind": kind, "name": "generic trigger", "timezone": "UTC"}
        parameters = [{"name": "trigger_name", "value": "generic trigger"}]
        if kind == "schedule":
            declaration["schedule"] = (self.now + timedelta(minutes=1)).isoformat()
        else:
            declaration["event_name"] = "task.completed"
            parameters.extend(
                {"name": name, "value": value}
                for name, value in [
                    ("source_business_id", str(self.source_business)),
                    ("source_version_id", str(self.source_version)),
                    ("source_node_id", "review"),
                ]
            )
        before["configuration"]["triggers"] = [declaration]
        binding = before["plugin_runtime"]["bindings"][0]
        binding.update(mechanism="trigger", node_id=None, channel=None, parameters=parameters)
        self.blueprint = Blueprint.model_validate(before)
        self.qualified = tuple(
            QualifiedTrigger(s, NS(configuration_digest="c" * 64))
            for s in trigger_specs(self.blueprint)
        )
        old = self.service
        old.tasks.human.authorization.require_start = lambda *args: None
        self.instance.business_id = self.source_business
        self.instance.version_id = self.source_version
        self.events = {}
        self.starts = []
        self.store = Store()
        self.qualifier = NS(resolve_triggers=lambda _: self.qualified)
        self.sla = NS(
            runtime=old.runtime,
            tasks=old.tasks,
            authority=self.auth,
            delivery=self.delivery,
            blueprint=lambda _: self.blueprint,
            sources=NS(source=lambda i: self.events.get(i)),
        )
        self.service = TriggerRuntimeService(
            self.store, self.sla, self.qualifier, clock=lambda: self.now
        )
        self.request = ActivateTriggers(
            **self.request.model_dump(exclude={"version_id", "configuration_digest"}),
            version_id=self.deployment.version_id,
            configuration_digest=digest(self.blueprint.plugin_runtime),
            applicant_id=self.actor.id,
            fields={str(self.blueprint.fields[0].id): "retained original"},
        )
        self.sla.runtime.start_from_trigger = self.start

    def start(self, request, **kwargs):
        self.starts.append((request, kwargs))
        self.accepted = NS(
            id=uuid4(),
            target_id=uuid4(),
            actor_id=kwargs["actor_id"],
            kind="start",
            key=request.idempotency_key,
            trace_id=kwargs["trace_id"],
        )
        self.target = NS(
            id=self.accepted.target_id,
            applicant_id=kwargs["actor_id"],
            fields=request.fields,
            source=request.source,
            deployment_id=request.deployment_id,
        )
        source = self.instance
        self.sla.runtime.repository.instance = lambda i: (
            self.target if i == self.target.id else source
        )
        return self.accepted

    def event(self, **updates):
        self.store.events = self.events
        return super().event(
            **({"version_id": self.source_version, "business_id": self.source_business} | updates)
        )

    def toggle(self, enabled):
        a = self.view.activation
        return self.service.change(
            a.id,
            ChangeRuntimeControl(
                expected_revision=self.store.control(a.id).revision,
                enabled=enabled,
                idempotency_key=uuid4(),
                reason="test control",
            ),
            self.actor,
            uuid4(),
        )

    def consume(self, event):
        self.service.consume(self.view.activation.id, self.worker, event)

    def fired(self, o):
        self.now = o.due + timedelta(seconds=1)
        self.store.insert(
            "trigger_timer_state",
            seal(
                TimerState,
                id=uuid4(),
                occurrence_id=o.id,
                revision=2,
                phase="fired",
                created_at=self.now,
                fired_at=self.now,
                activity_id="timer",
                deployment_id="d",
                definition_id="p",
                instance_id="i",
            ),
        )


def test_event_replay_enqueues_one_original_command_with_confirming_applicant():
    f = Fixture()
    f.activate()
    e = f.event()
    f.consume(e)
    f.consume(e)
    assert len(f.store.rows["trigger_occurrence"]) == 1
    o = f.store.rows["trigger_occurrence"][0]
    a = f.service.enqueue(o.id)
    assert f.service.enqueue(o.id) == a
    assert len(f.starts) == 1
    request, kw = f.starts[0]
    assert request.source == "event" and request.fields == f.request.fields
    assert kw["actor_id"] == f.actor.id and kw["occurrence_id"] == o.id
    assert request.idempotency_key == "trigger:" + str(o.id)
    f.service.require(
        DispatchAdmission(authority="business_trigger", reference_id=o.id), f.accepted
    )


def test_schedule_requires_engine_evidence_and_retains_original_absolute_date():
    f = Fixture("schedule")
    f.activate()
    o = f.store.rows["trigger_occurrence"][0]
    assert f.service.enqueue(o.id) is None and not f.starts
    f.now = o.due + timedelta(hours=2)
    assert f.service.enqueue(o.id) is None
    f.fired(o)
    f.toggle(False)
    assert f.service.enqueue(o.id) is None
    f.toggle(True)
    assert f.service.enqueue(o.id) is not None
    assert f.store.occurrence(o.id) == o and len(f.starts) == 1


def test_pause_before_source_then_resume_original_event():
    f = Fixture()
    f.activate()
    e = f.event()
    f.toggle(False)
    with pytest.raises(PluginRuntimeError, match="suspended"):
        f.consume(e)
    assert not f.store.rows["trigger_occurrence"]
    f.toggle(True)
    f.consume(e)
    assert len(f.store.rows["trigger_occurrence"]) == 1


@pytest.mark.parametrize("change", ["old", "version", "business", "node"])
def test_unrelated_or_prior_source_cannot_start(change):
    f = Fixture()
    f.activate()
    changes = {
        "old": {"occurred_at": f.now},
        "version": {"version_id": uuid4()},
        "business": {"business_id": uuid4()},
        "node": {"node_id": "other"},
    }
    f.consume(f.event(**changes[change]))
    assert not f.store.rows["trigger_occurrence"] and not f.starts


def test_envelope_payload_cannot_change_original_source_or_fields():
    f = Fixture()
    f.activate()
    e = f.event()
    f.consume(e.model_copy(update={"payload": {"fields": {"forged": True}, "event_type": "other"}}))
    o = f.store.rows["trigger_occurrence"][0]
    f.service.enqueue(o.id)
    assert f.starts[0][0].fields == f.request.fields


@pytest.mark.parametrize("change", ["task", "command", "source", "instance"])
def test_mismatched_completed_task_evidence_rejected(change):
    f = Fixture()
    f.activate()
    e = f.event()
    if change == "task":
        f.task.state = "assigned"
    elif change == "command":
        f.command.state = "pending"
    elif change == "instance":
        f.instance.version_id = uuid4()
    else:
        f.events[e.id] = f.events[e.id].model_copy(update={"source": "system"})
    with pytest.raises(PluginRuntimeError):
        f.consume(e)
    assert not f.starts and not f.store.rows["trigger_occurrence"]


def test_named_human_consent_cannot_be_another_human_or_service():
    f = Fixture()
    for actor in [Subject(uuid4(), SubjectKind.HUMAN), Subject(f.actor.id, SubjectKind.SERVICE)]:
        with pytest.raises(AccessDeniedError):
            f.service.activate(f.deployment.business_id, f.request, actor, uuid4())
    assert not f.store.rows["trigger_activation"]


def test_already_accepted_command_survives_pause_but_not_revoked_authority():
    f = Fixture()
    f.activate()
    f.consume(f.event())
    o = f.store.rows["trigger_occurrence"][0]
    f.service.enqueue(o.id)
    f.toggle(False)
    admission = DispatchAdmission(authority="business_trigger", reference_id=o.id)
    f.service.require(admission, f.accepted)
    f.auth.denied = True
    with pytest.raises(AccessDeniedError):
        f.service.require(admission, f.accepted)
    assert len(f.starts) == 1


def test_past_schedule_rejected_but_same_request_after_expiry_returns_original_activation():
    f = Fixture("schedule")
    accepted = f.activate()
    f.now += timedelta(days=2)
    assert f.activate() == accepted
    f = Fixture("schedule")
    f.now += timedelta(days=2)
    with pytest.raises(PluginRuntimeError, match="future"):
        f.activate()


def test_finite_trigger_profile_preserves_original_wire_and_rejects_raw_schedule():
    f = Fixture("schedule")
    LocalTriggerQualification.structural(f.blueprint)
    before = f.blueprint.model_dump(mode="json")
    bad = f.blueprint.model_copy(
        update={
            "configuration": f.blueprint.configuration.model_copy(
                update={
                    "triggers": (
                        f.blueprint.configuration.triggers[0].model_copy(
                            update={"schedule": "*/5 * * * *"}
                        ),
                    )
                }
            )
        }
    )
    with pytest.raises(ValueError, match="absolute_utc"):
        LocalTriggerQualification.structural(bad)
    assert f.blueprint.model_dump(mode="json") == before


def test_public_runtime_start_still_rejects_event_and_schedule_before_repository_access():
    service = RuntimeService(None, None)
    for source in ["event", "schedule"]:
        with pytest.raises(RuntimeValidationError, match="start_source_not_enabled"):
            service.start(
                BusinessStart(deployment_id=uuid4(), source=source, idempotency_key="test"),
                actor_id=uuid4(),
                trace_id=uuid4(),
            )


def test_runtime_owns_one_command_and_exact_dispatch_admission():
    f = Fixture()
    commands, instances, admissions = {}, {}, {}
    repository = NS(
        transaction=nullcontext,
        deployment=lambda _: f.deployment,
        existing=lambda actor, key: next(
            (r for r in commands.values() if r.actor_id == actor and r.key == key), None
        ),
        admission=lambda identity: admissions.get(identity),
        bind_admission=lambda identity, admission: admissions.__setitem__(identity, admission),
    )

    def store(instance, receipt):
        instances[instance.id] = instance
        commands[receipt.id] = receipt

    repository.store_instance = store
    runtime = RuntimeService(
        repository,
        NS(version=lambda *_: NS(blueprint=f.blueprint)),
        plugin_admission=NS(admit=lambda *_a, **_k: None),
    )
    occurrence, trace = uuid4(), uuid4()
    request = BusinessStart(
        deployment_id=f.deployment.id,
        source="event",
        idempotency_key="trigger:" + str(occurrence),
        fields=f.request.fields,
    )
    first = runtime.start_from_trigger(
        request, actor_id=f.actor.id, trace_id=trace, occurrence_id=occurrence
    )
    again = runtime.start_from_trigger(
        request, actor_id=f.actor.id, trace_id=trace, occurrence_id=occurrence
    )
    assert first == again and len(commands) == len(instances) == len(admissions) == 1
    assert instances[first.target_id].applicant_id == f.actor.id
    assert instances[first.target_id].source == "event"
    assert instances[first.target_id].fields == f.request.fields
    assert admissions[first.id] == DispatchAdmission(
        authority="business_trigger", reference_id=occurrence
    )
    with pytest.raises(ValueError, match="trigger_start_admission_conflict"):
        runtime.start_from_trigger(
            request, actor_id=f.actor.id, trace_id=trace, occurrence_id=uuid4()
        )


def test_trigger_route_catalog_does_not_admit_suffix_or_write_aliases():
    from agent_platform_api.automation.trigger_api import is_trigger_route

    assert is_trigger_route("GET", "/v1/workflow-deployments/any/triggers")
    assert is_trigger_route("POST", "/v1/businesses/any/trigger-activations")
    assert is_trigger_route("GET", "/v1/trigger-activation-receipts/any")
    for method, path in [
        ("DELETE", "/v1/trigger-activations/any"),
        ("POST", "/v1/workflow-deployments/any/triggers"),
        ("GET", "/v1/trigger-activation-receipts/any/extra"),
    ]:
        assert not is_trigger_route(method, path)


def test_admission_preserves_previous_owners_and_converts_revocation():
    from agent_platform_api.automation.trigger_composition import TriggerAdmission

    old, new = [], []
    port = TriggerAdmission(
        NS(require=lambda a, r: new.append((a, r))), NS(require=lambda a, r: old.append((a, r)))
    )
    a, receipt = DispatchAdmission(authority="conversation_action", reference_id=uuid4()), NS()
    port.require(a, receipt)
    assert old == [(a, receipt)] and not new
    t = DispatchAdmission(authority="business_trigger", reference_id=uuid4())
    port.require(t, receipt)
    assert new == [(t, receipt)]

    def revoked(*_):
        raise PluginRuntimeError("trigger_dependency_unavailable")

    port.service = NS(require=revoked)
    with pytest.raises(AccessDeniedError):
        port.require(t, receipt)


@pytest.mark.parametrize("state", ["pending", "succeeded", "failed", "outcome_unknown"])
def test_deployment_read_uses_shared_command_view_including_failure(state):
    from agent_platform_api.automation.trigger_api import deployment_triggers
    from agent_platform_api.runtime.api import CommandView
    from agent_platform_api.runtime.domain import CommandReceipt

    f = Fixture()
    f.activate()
    f.consume(f.event())
    occurrence = f.store.rows["trigger_occurrence"][0]
    f.service.enqueue(occurrence.id)
    receipt = CommandReceipt(
        **vars(f.accepted),
        business_id=f.deployment.business_id,
        version_id=f.deployment.version_id,
        request_hash="a" * 64,
        state=state,
        revision=1,
        created_at=f.now,
        updated_at=f.now,
    )
    f.service.runtime.repository.receipt = lambda _: receipt
    f.store.recent = lambda _: (occurrence,)
    view = deployment_triggers(f.deployment.id, f.service, f.actor)
    wire = view.model_dump(mode="json")["recent"][0]["command"]
    assert wire == CommandView.from_receipt(receipt).model_dump(mode="json")
    assert "failure" in wire
    assert (wire["failure"] is None) == (state in ("pending", "succeeded"))
