"""Original source, calendar anchoring, current authority and retained SLA effects."""

from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from test_notification_runtime_service import Scenario as NotificationFixture

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.automation.qualification import (
    LocalAutomationQualification,
    NotificationQualificationError,
)
from agent_platform_api.automation.service import SlaRuntimeService
from agent_platform_api.automation.timers import TimerState
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.plugin_runtime.domain import PluginRuntimeError
from agent_platform_api.plugin_runtime.records import seal
from agent_platform_api.plugins.domain import digest


class Store:
    dsn = "memory-only"

    def __init__(self):
        self.rows = {
            k: []
            for k in (
                "sla_activation",
                "sla_control",
                "sla_occurrence",
                "sla_timer_state",
                "sla_notice",
                "sla_read",
            )
        }
        self.links = []

    def transaction(self):
        return nullcontext()

    def insert(self, table, value):
        self.rows[table].append(value)

    def activation(self, i):
        return next(r for r in self.rows["sla_activation"] if r.id == i)

    def for_deployment(self, i):
        return next((r for r in self.rows["sla_activation"] if r.deployment_id == i), None)

    def control(self, i):
        return [r for r in self.rows["sla_control"] if r.activation_id == i][-1]

    def receipt(self, a, k, control=False):
        return next(
            (
                r
                for r in self.rows["sla_control" if control else "sla_activation"]
                if (r.actor_id, r.idempotency_key) == (a, k)
            ),
            None,
        )

    def link(self, a, p, s):
        self.links.append((a, p, s.id))

    def subscriptions(self):
        return tuple(r for r in self.links if self.control(r[0]).enabled)

    def occurrence(self, i):
        return next(r for r in self.rows["sla_occurrence"] if r.id == i)

    def existing(self, a, b, t):
        return next(
            (
                r
                for r in self.rows["sla_occurrence"]
                if (r.activation_id, r.binding_id, r.task_id) == (a, b, t)
            ),
            None,
        )

    def state(self, i):
        return [r for r in self.rows["sla_timer_state"] if r.occurrence_id == i][-1]

    def notice(self, i):
        return next(r for r in self.rows["sla_notice"] if r.id == i)

    def notice_for(self, i):
        return next((r for r in self.rows["sla_notice"] if r.occurrence_id == i), None)

    def read(self, i):
        return next((r for r in self.rows["sla_read"] if r.notice_id == i), None)


class Fixture(NotificationFixture):
    def __init__(self):
        super().__init__()
        b = self.blueprint.model_dump(mode="json")
        binding = b["plugin_runtime"]["bindings"][0]
        binding.update(
            mechanism="sla",
            parameters=[
                {"name": "deadline_minutes", "value": 1},
                {"name": "recipient", "value": "applicant"},
            ],
        )
        b["configuration"]["sla"] = [{"node_id": "review", "deadline_minutes": 1, "calendar": None}]
        self.blueprint = Blueprint.model_validate(b)
        self.instance.workflow_state = "active"
        self.task.state = "available"
        self.task.created_at = self.now + timedelta(seconds=1)
        self.qualified = (
            NS(
                binding=self.blueprint.plugin_runtime.bindings[0],
                manifest=NS(configuration_digest="c" * 64),
                channel=NS(configuration_digest="d" * 64),
                calendar=None,
                minutes=1,
            ),
        )
        self.qualifier = NS(resolve_sla=lambda _: self.qualified)
        old = self.service
        self.store = Store()
        self.service = SlaRuntimeService(
            self.store,
            old.runtime,
            old.tasks,
            self.auth,
            self.qualifier,
            self.delivery,
            clock=lambda: self.now,
        )
        self.events = {}
        self.service.sources = NS(source=lambda i: self.events.get(i))
        self.request = self.request.model_copy(
            update={"configuration_digest": digest(self.blueprint.plugin_runtime)}
        )

    def event(self, **updates):
        self.store.events = self.events
        envelope = super().event(
            event_type="task.created", source="engine", command_id=None, revision=1, **updates
        )
        return envelope

    def captured(self):
        self.activate()
        self.consume(self.event())
        return self.store.rows["sla_occurrence"][0]

    def fired(self, o):
        self.now = o.due + timedelta(seconds=2)
        self.store.insert(
            "sla_timer_state",
            seal(
                TimerState,
                id=uuid4(),
                occurrence_id=o.id,
                revision=2,
                phase="fired",
                deployment_id="d",
                definition_id="p",
                instance_id="i",
                activity_id="a",
                fired_at=o.due + timedelta(seconds=1),
                created_at=self.now,
            ),
        )


def test_source_task_time_not_worker_time_and_replay():
    f = Fixture()
    f.activate()
    e = f.event()
    f.now += timedelta(hours=2)
    f.consume(e)
    f.consume(e)
    assert len(f.store.rows["sla_occurrence"]) == 1
    o = f.store.rows["sla_occurrence"][0]
    assert o.started_at == f.task.created_at and o.due == f.task.created_at + timedelta(minutes=1)
    assert f.store.state(o.id).phase == "queued"


def test_calendar_result_is_retained_and_only_calculated_once():
    f = Fixture()
    calls = []
    f.qualified[0].calendar = NS(
        configuration_digest="f" * 64, configuration=NS(calendar="pinned-calendar")
    )
    # Explicit typed calendar result, not wall-clock addition.
    from agent_platform_api.plugins.calendar_domain import CalendarResult

    r = CalendarResult(
        configuration_digest="e" * 64,
        timezone="UTC",
        timezone_sha256="f" * 64,
        start=f.task.created_at,
        due=f.task.created_at + timedelta(days=2),
        working_seconds=60,
        inverse=False,
    )
    f.qualifier.calendar = NS(calculate=lambda c, q: calls.append((c, q)) or r)
    o = f.captured()
    f.consume(f.event())
    assert o.calendar_result == r and o.due == r.due and len(calls) == 1


@pytest.mark.parametrize("change", ["missing", "wrong-task-time", "command-source", "wrong-stream"])
def test_untrusted_or_mismatched_original_event_rejected(change):
    f = Fixture()
    f.activate()
    e = f.event()
    if change == "missing":
        f.events.clear()
    elif change == "wrong-task-time":
        f.task.created_at += timedelta(seconds=1)
    elif change == "command-source":
        f.events[e.id] = f.events[e.id].model_copy(update={"command_id": uuid4()})
    else:
        e = e.model_copy(update={"stream": "role"})
    with pytest.raises(PluginRuntimeError):
        f.consume(e)
    assert not f.store.rows["sla_occurrence"]


def test_pause_restart_preserves_absolute_deadline_and_delivers_once():
    f = Fixture()
    o = f.captured()
    f.fired(o)
    f.toggle(False)
    assert f.service.deliver(o.id) is None
    f.toggle(True)
    n = f.service.deliver(o.id)
    assert n.state == "queued"
    assert f.service.deliver(o.id) == n and f.store.occurrence(o.id).due == o.due
    assert len(f.store.rows["sla_notice"]) == 1


@pytest.mark.parametrize("blocked", ["task", "instance", "authority"])
def test_terminal_or_revoked_recipient_does_not_receive_reminder(blocked):
    f = Fixture()
    o = f.captured()
    f.fired(o)
    if blocked == "task":
        f.task.state = "completed"
    elif blocked == "instance":
        f.instance.workflow_state = "cancelled"
    else:
        f.auth.recipient = lambda *a: (_ for _ in ()).throw(AccessDeniedError())
    assert f.service.deliver(o.id).state == "blocked"


def test_no_time_based_effect_without_engine_fired_fact():
    f = Fixture()
    o = f.captured()
    f.now = o.due + timedelta(days=20)
    assert f.service.deliver(o.id) is None


def test_structural_qualification_requires_matching_business_owned_sla():
    f = Fixture()
    LocalAutomationQualification.structural(f.blueprint)
    malformed = f.blueprint.model_copy(
        update={"configuration": f.blueprint.configuration.model_copy(update={"sla": ()})}
    )
    with pytest.raises(NotificationQualificationError, match="sla_declaration_binding_mismatch"):
        LocalAutomationQualification.structural(malformed)


@pytest.mark.parametrize("minutes", [True, 2, 0])
def test_structural_qualification_rejects_parameter_drift(minutes):
    f = Fixture()
    binding = f.blueprint.plugin_runtime.bindings[0]
    param = binding.parameters[0].model_copy(update={"value": minutes})
    binding = binding.model_copy(update={"parameters": (param, binding.parameters[1])})
    bad = f.blueprint.model_copy(
        update={
            "plugin_runtime": f.blueprint.plugin_runtime.model_copy(update={"bindings": (binding,)})
        }
    )
    with pytest.raises(NotificationQualificationError, match="sla_parameters_unqualified"):
        LocalAutomationQualification.structural(bad)
