"""Durable, single-attempt absolute timers over the existing public Workflow port."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID
from xml.etree import ElementTree as ET

from pydantic import AwareDatetime, Field

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition
from agent_platform_api.runtime.engine import WorkflowEnginePort
from agent_platform_api.runtime.observation import HistoryEnginePort

TimerPhase = Literal[
    "queued", "deploying", "deployed", "starting", "waiting", "fired", "suppressed", "failed"
]
TERMINAL = {"fired", "suppressed", "failed"}
NS = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"


class AbsoluteTimer(Definition):
    id: UUID
    due: AwareDatetime
    trace_id: UUID

    @property
    def process_key(self) -> str:
        return "platform_timer_" + self.id.hex

    def artifact(self) -> str:
        root = ET.Element(NS + "definitions", {"targetNamespace": "urn:platform:absolute-timer"})
        process = ET.SubElement(
            root, NS + "process", {"id": self.process_key, "isExecutable": "true"}
        )
        ET.SubElement(process, NS + "startEvent", {"id": "start"})
        timer = ET.SubElement(process, NS + "intermediateCatchEvent", {"id": "deadline"})
        definition = ET.SubElement(timer, NS + "timerEventDefinition")
        ET.SubElement(definition, NS + "timeDate").text = self.due.astimezone(UTC).isoformat()
        ET.SubElement(process, NS + "endEvent", {"id": "end"})
        for identity, source, target in (("a", "start", "deadline"), ("b", "deadline", "end")):
            ET.SubElement(
                process,
                NS + "sequenceFlow",
                {"id": identity, "sourceRef": source, "targetRef": target},
            )
        return ET.tostring(root, encoding="unicode")


class TimerState(Definition):
    id: UUID
    occurrence_id: UUID
    revision: int = Field(strict=True, ge=1)
    phase: TimerPhase
    deployment_id: str | None = None
    definition_id: str | None = None
    instance_id: str | None = None
    activity_id: str | None = None
    fired_at: AwareDatetime | None = None
    error_code: str | None = None
    created_at: AwareDatetime
    integrity_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class TimerStore(Protocol):
    def require_dispatch_boundary(self) -> None: ...
    def transaction(self) -> AbstractContextManager[None]: ...
    def timer(self, identity: UUID) -> AbsoluteTimer: ...
    def state(self, identity: UUID) -> TimerState: ...
    def advance(self, expected: TimerState, phase: TimerPhase, **values: object) -> TimerState: ...


class TimerEngine(WorkflowEnginePort, HistoryEnginePort, Protocol):
    pass


class TimerDispatcher:
    def __init__(
        self,
        store: TimerStore,
        engine: TimerEngine,
        guard: Callable[[UUID], Literal["active", "paused", "suppressed"]],
    ) -> None:
        self.store, self.engine, self.guard = store, engine, guard

    def run(self, identity: UUID) -> TimerState:
        self.store.require_dispatch_boundary()
        with self.store.transaction():
            timer, state = self.store.timer(identity), self.store.state(identity)
            if state.phase in TERMINAL:
                return state
            decision = self.guard(identity)
            if decision == "paused":
                return state
            if decision == "suppressed":
                return self.store.advance(state, "suppressed")
            if state.phase == "queued":
                # This commit is deliberately before the external write.
                state = self.store.advance(state, "deploying")
                operation = "deploy"
            elif state.phase == "deployed":
                state = self.store.advance(state, "starting")
                operation = "start"
            else:
                operation = "observe"
        with self.store.transaction():
            current = self.store.state(identity)
            if current != state:
                return current
            # Recheck current authority after the durable attempt marker.
            try:
                decision = self.guard(identity)
            except AccessDeniedError:
                if operation == "observe":
                    raise
                return self.store.advance(
                    state,
                    "queued" if operation == "deploy" else "deployed",
                    error_code="authority_changed_before_send",
                )
            if decision != "active":
                # The durable attempt was never sent. Retain an explicit aborted step,
                # not an invented unknown engine result that would strand resume.
                if operation != "observe":
                    return self.store.advance(
                        state,
                        "queued" if operation == "deploy" else "deployed",
                        error_code="control_changed_before_send",
                    )
                return state
            if operation == "deploy":
                result = self.engine.deploy(timer.artifact(), str(timer.trace_id))
                if result.error:
                    if not result.error.outcome_unknown:
                        return self.store.advance(state, "failed", error_code=result.error.code)
                    return state
            elif operation == "start":
                assert state.definition_id is not None
                result = self.engine.start(state.definition_id, str(timer.id), str(timer.trace_id))
                if result.error:
                    if not result.error.outcome_unknown:
                        return self.store.advance(state, "failed", error_code=result.error.code)
                    return state
            # Even a successful reply is independently reconciled by exact markers.
            return self._observe(timer, state)

    def _observe(self, timer: AbsoluteTimer, state: TimerState) -> TimerState:
        trace = str(timer.trace_id)
        if state.phase == "deploying":
            result = self.engine.find_definitions(timer.process_key, trace)
            if result.error or len(result.records) != 1:
                return state
            found = result.records[0]
            if found.key != timer.process_key or not found.id or not found.deployment_id:
                return state
            return self.store.advance(
                state, "deployed", definition_id=found.id, deployment_id=found.deployment_id
            )
        if state.phase == "starting":
            assert state.definition_id is not None
            result = self.engine.find_instances(state.definition_id, str(timer.id), trace)
            if result.error or len(result.records) != 1:
                return state
            found = result.records[0]
            if (
                found.definition_id != state.definition_id
                or found.business_key != str(timer.id)
                or not found.id
            ):
                return state
            return self.store.advance(state, "waiting", instance_id=found.id)
        if state.phase != "waiting":
            return state
        assert state.instance_id is not None and state.definition_id is not None
        observation = self.engine.instance(state.instance_id, trace, history=True)
        if observation.error or len(observation.records) != 1:
            return state
        instance = observation.records[0]
        if (
            instance.id != state.instance_id
            or instance.definition_id != state.definition_id
            or instance.business_key != str(timer.id)
            or instance.delete_reason
            or instance.ended is not True
        ):
            return state
        history = self.engine.finished_activities(state.instance_id, trace)
        if (
            history.error
            or history.total is None
            or history.total != len(history.records)
            or history.total > 10
        ):
            return state
        hits = [x for x in history.records if x.node_id == "deadline"]
        if len(hits) != 1:
            return state
        hit = hits[0]
        if (
            hit.instance_id != state.instance_id
            or hit.definition_id != state.definition_id
            or hit.ended is not True
            or hit.activity_type != "intermediateCatchEvent"
        ):
            return state
        try:
            ended = datetime.fromisoformat(hit.ended_at or "")
            if ended.utcoffset() is None or ended < timer.due:
                return state
        except ValueError:
            return state
        return self.store.advance(state, "fired", activity_id=hit.id, fired_at=ended)
