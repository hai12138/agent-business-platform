"""Unknown timer transport never resends; due effects require independent engine facts."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as N
from uuid import uuid4
from xml.etree import ElementTree as ET

import pytest

from agent_platform_api.automation.timers import AbsoluteTimer, TimerDispatcher, TimerState
from agent_platform_api.plugin_runtime.records import seal


class Store:
    def __init__(self):
        self.definition = AbsoluteTimer(
            id=uuid4(), due=datetime(2026, 11, 5, 4, tzinfo=UTC), trace_id=uuid4()
        )
        self.rows = [
            seal(
                TimerState,
                id=uuid4(),
                occurrence_id=self.definition.id,
                revision=1,
                phase="queued",
                created_at=datetime.now(UTC),
            )
        ]
        self.depth = 0
        self.committed = self.rows[-1]

    @contextmanager
    def transaction(self):
        self.depth += 1
        try:
            yield
            if self.depth == 1:
                self.committed = self.rows[-1]
        finally:
            self.depth -= 1

    def require_dispatch_boundary(self):
        assert self.depth == 0

    def timer(self, identity):
        assert identity == self.definition.id
        return self.definition

    def state(self, identity):
        assert identity == self.definition.id
        return self.rows[-1]

    def advance(self, expected, phase, **values):
        assert expected == self.rows[-1]
        payload = expected.model_dump(exclude={"integrity_hash"})
        payload.update(
            id=uuid4(),
            revision=expected.revision + 1,
            phase=phase,
            created_at=datetime.now(UTC),
            error_code=None,
        )
        payload.update(values)
        self.rows.append(seal(TimerState, **payload))
        return self.rows[-1]


def record(**kw):
    defaults = dict(
        id="engine",
        definition_id="definition",
        deployment_id="deployment",
        key=None,
        ended=False,
        business_key=None,
        delete_reason=None,
        node_id=None,
        activity_type=None,
        instance_id="engine",
        ended_at=None,
    )
    return N(**(defaults | kw))


def response(*rows, error=None):
    return N(records=rows, error=error, total=len(rows))


class Engine:
    def __init__(self, store):
        self.store = store
        self.deploy_calls = 0
        self.start_calls = 0
        self.definitions = ()
        self.instances = ()
        self.activities = ()
        self.history = response()
        self.unknown = False

    def deploy(self, xml, trace):
        assert self.store.committed.phase == "deploying"
        assert (
            "timeDate" in xml
            and "userTask" not in xml
            and trace == str(self.store.definition.trace_id)
        )
        self.deploy_calls += 1
        self.definitions = (record(id="definition", key=self.store.definition.process_key),)
        return (
            response(error=N(outcome_unknown=True, code="engine_timeout"))
            if self.unknown
            else response(record())
        )

    def find_definitions(self, key, trace):
        assert key == self.store.definition.process_key
        return response(*self.definitions)

    def start(self, definition, key, trace):
        assert self.store.committed.phase == "starting"
        assert definition == "definition"
        assert key == str(self.store.definition.id)
        self.start_calls += 1
        self.instances = (record(business_key=key),)
        return (
            response(error=N(outcome_unknown=True, code="engine_timeout"))
            if self.unknown
            else response(record())
        )

    def find_instances(self, definition, key, trace):
        return response(*self.instances)

    def instance(self, identity, trace, history=False):
        assert history
        return self.history

    def finished_activities(self, identity, trace, offset=0):
        return response(*self.activities)

    def finish(self):
        self.history = response(record(business_key=str(self.store.definition.id), ended=True))
        self.activities = (
            record(
                id="timer-activity",
                node_id="deadline",
                activity_type="intermediateCatchEvent",
                ended=True,
                ended_at=(self.store.definition.due + timedelta(seconds=1)).isoformat(),
            ),
        )


def scenario():
    store = Store()
    engine = Engine(store)
    state = {"control": "active"}
    worker = TimerDispatcher(store, engine, lambda _id: state["control"])
    return store, engine, state, worker


def test_absolute_artifact_contains_only_fixed_nodes_and_utc_date():
    value = Store().definition
    root = ET.fromstring(value.artifact())
    assert [x.tag.rsplit("}", 1)[-1] for x in root[0]] == [
        "startEvent",
        "intermediateCatchEvent",
        "endEvent",
        "sequenceFlow",
        "sequenceFlow",
    ]
    assert "${" not in value.artifact() and value.due.isoformat() in value.artifact()


def test_durable_dispatch_then_actual_engine_expiry_is_one_effect():
    store, engine, _, worker = scenario()
    identity = store.definition.id
    assert worker.run(identity).phase == "deployed"
    assert worker.run(identity).phase == "waiting"
    assert worker.run(identity).phase == "waiting"
    engine.finish()
    assert worker.run(identity).phase == "fired"
    count = len(store.rows)
    assert worker.run(identity).phase == "fired"
    assert len(store.rows) == count
    assert engine.deploy_calls == engine.start_calls == 1


def test_unknown_deploy_and_start_reconcile_original_markers_without_resending():
    store, engine, _, worker = scenario()
    identity = store.definition.id
    engine.unknown = True
    assert worker.run(identity).phase == "deploying"
    for _ in range(3):
        current = engine.definitions
        engine.definitions = ()
        assert worker.run(identity).phase == "deploying"
        engine.definitions = current
    assert worker.run(identity).phase == "deployed"
    assert worker.run(identity).phase == "starting"
    assert TimerDispatcher(store, engine, lambda _: "active").run(identity).phase == "waiting"
    assert engine.deploy_calls == engine.start_calls == 1


def test_ambiguous_definition_does_not_repeat_write_or_choose_first():
    store, engine, _, worker = scenario()
    identity = store.definition.id
    engine.unknown = True
    worker.run(identity)
    engine.definitions = engine.definitions * 2
    assert worker.run(identity).phase == "deploying"
    assert engine.deploy_calls == 1


def test_pause_and_restart_retains_absolute_due_and_observes_original_timer():
    store, engine, state, worker = scenario()
    identity = store.definition.id
    original = store.definition
    worker.run(identity)
    worker.run(identity)
    state["control"] = "paused"
    engine.finish()
    assert worker.run(identity).phase == "waiting"
    state["control"] = "active"
    assert TimerDispatcher(store, engine, lambda _: state["control"]).run(identity).phase == "fired"
    assert store.definition == original and engine.start_calls == 1


def test_task_completion_suppresses_late_reminder_without_human_action():
    store, engine, state, worker = scenario()
    identity = store.definition.id
    worker.run(identity)
    worker.run(identity)
    state["control"] = "suppressed"
    engine.finish()
    assert worker.run(identity).phase == "suppressed"
    assert engine.start_calls == 1


@pytest.mark.parametrize("fault", ["early", "missing", "wrong-node", "wrong-instance", "cancelled"])
def test_clock_or_partial_wrong_engine_evidence_cannot_fire(fault):
    store, engine, _, worker = scenario()
    identity = store.definition.id
    worker.run(identity)
    worker.run(identity)
    engine.finish()
    if fault == "early":
        engine.activities[0].ended_at = (store.definition.due - timedelta(seconds=1)).isoformat()
    elif fault == "missing":
        engine.activities = ()
    elif fault == "wrong-node":
        engine.activities[0].node_id = "other"
    elif fault == "wrong-instance":
        engine.activities[0].instance_id = "other"
    else:
        engine.history.records[0].delete_reason = "cancelled"
    assert worker.run(identity).phase == "waiting"


def test_pause_between_marker_and_send_is_explicitly_unsent_and_can_resume():
    store, engine, _, _ = scenario()
    calls = 0

    def guard(_):
        nonlocal calls
        calls += 1
        return "paused" if calls == 2 else "active"

    worker = TimerDispatcher(store, engine, guard)
    assert worker.run(store.definition.id).phase == "queued"
    assert engine.deploy_calls == 0
    assert worker.run(store.definition.id).phase == "deployed"
    assert engine.deploy_calls == 1
