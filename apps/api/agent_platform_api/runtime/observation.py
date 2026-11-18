"""Reconcile independently observed engine facts; a read failure is never a business outcome."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID, uuid4

from agent_platform_api.business.repository import BusinessRepository
from agent_platform_api.persistence.connection import platform_shared_latch

from .domain import BusinessInstance, RuntimeConflict
from .engine import EngineError
from .graph import ControlledGraph
from .repository import RuntimeRepository


class RuntimeObservationRepository(Protocol):
    def complete(self, expected: BusinessInstance, *, trace_id: UUID) -> bool: ...
    def observe(
        self,
        expected: BusinessInstance,
        timers: tuple[TimerOccurrence, ...],
        *,
        completed: bool,
        trace_id: UUID,
        human_tasks: tuple[tuple[str, str], ...] = (),
    ) -> bool: ...


@dataclass(frozen=True)
class TimerOccurrence:
    id: str
    node_id: str
    ended_at: datetime


class HistoryRecord(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def definition_id(self) -> str | None: ...
    @property
    def instance_id(self) -> str | None: ...
    @property
    def node_id(self) -> str | None: ...
    @property
    def activity_type(self) -> str | None: ...
    @property
    def task_id(self) -> str | None: ...
    @property
    def ended(self) -> bool | None: ...
    @property
    def ended_at(self) -> str | None: ...
    @property
    def business_key(self) -> str | None: ...
    @property
    def delete_reason(self) -> str | None: ...


class HistoryResult(Protocol):
    @property
    def error(self) -> EngineError | None: ...
    @property
    def records(self) -> tuple[HistoryRecord, ...]: ...
    @property
    def total(self) -> int | None: ...


class HistoryEnginePort(Protocol):
    def instance(
        self, instance_id: str, trace_id: str, *, history: bool = False
    ) -> HistoryResult: ...
    def finished_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> HistoryResult: ...
    def deadletter_timers(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> HistoryResult: ...


@dataclass(frozen=True)
class ObservationSummary:
    instance_id: UUID
    applied: bool = False
    error_code: str | None = None


class CapabilityHistoryReader(Protocol):
    def reconciled(
        self, instance_id: UUID, occurrences: tuple[tuple[str, str], ...], *, completed: bool = True
    ) -> bool: ...


class RuntimeObserver:
    def __init__(
        self,
        runtime: RuntimeRepository,
        versions: BusinessRepository,
        observations: RuntimeObservationRepository,
        engine: HistoryEnginePort,
        *,
        capability_history: CapabilityHistoryReader | None = None,
    ) -> None:
        self.runtime, self.versions, self.observations, self.engine = (
            runtime,
            versions,
            observations,
            engine,
        )
        self.capability_history = capability_history

    def synchronize(self, instance_id: UUID, *, allow_effects: bool = True) -> ObservationSummary:
        self.runtime.require_dispatch_boundary()
        with platform_shared_latch():
            instance = self.runtime.instance(instance_id)
        if not instance.process_instance_id or instance.workflow_state not in (
            "running",
            "intervention_required",
        ):
            return ObservationSummary(instance_id)
        trace = uuid4()
        result = self.engine.instance(instance.process_instance_id, str(trace), history=True)
        if result.error:
            return ObservationSummary(instance_id, error_code=result.error.code)
        if not result.records:
            return ObservationSummary(instance_id, error_code="engine_history_unavailable")
        if len(result.records) != 1:
            return ObservationSummary(instance_id, error_code="engine_history_ambiguous")
        record = result.records[0]
        if (
            record.id != instance.process_instance_id
            or record.definition_id != instance.definition_id
            or record.business_key != str(instance.id)
        ):
            return ObservationSummary(instance_id, error_code="engine_history_association_mismatch")
        if record.delete_reason is not None:
            return ObservationSummary(instance_id, error_code="unreconciled_engine_cancellation")
        jobs = self.engine.deadletter_timers(instance.process_instance_id, str(trace))
        if jobs.error or jobs.total is None:
            return ObservationSummary(
                instance_id, error_code="engine_timer_observation_unavailable"
            )
        if any(
            job.instance_id != instance.process_instance_id
            or job.definition_id != instance.definition_id
            for job in jobs.records
        ):
            return ObservationSummary(instance_id, error_code="engine_timer_association_mismatch")
        if jobs.records:
            return ObservationSummary(instance_id, error_code="timer_execution_failed")
        if jobs.total:
            return ObservationSummary(
                instance_id, error_code="engine_timer_observation_unavailable"
            )
        with platform_shared_latch():
            blueprint = self.versions.version(instance.business_id, instance.version_id).blueprint
        if blueprint.workflow is None:
            return ObservationSummary(instance_id, error_code="workflow_definition_unavailable")
        nodes = {node.id: node for node in blueprint.workflow.nodes}
        flow_ids = {identifier for identifier, _, _ in ControlledGraph(blueprint).edges}
        timers: list[TimerOccurrence] = []
        human_tasks: list[tuple[str, str]] = []
        capabilities: list[tuple[str, str]] = []
        identifiers: set[str] = set()
        offset = 0
        expected_total: int | None = None
        while True:
            page = self.engine.finished_activities(
                instance.process_instance_id, str(trace), offset=offset
            )
            if (
                page.error
                or page.total is None
                or not 0 <= page.total <= 10000
                or expected_total is not None
                and page.total != expected_total
                or page.total is not None
                and offset + len(page.records) > page.total
            ):
                return ObservationSummary(
                    instance_id, error_code="engine_activity_history_unavailable"
                )
            expected_total = page.total
            for activity in page.records:
                if (
                    activity.instance_id != instance.process_instance_id
                    or activity.definition_id != instance.definition_id
                    or activity.id in identifiers
                    or not (
                        activity.node_id in nodes
                        or activity.activity_type == "sequenceFlow"
                        and activity.node_id in flow_ids
                    )
                    or activity.ended is not True
                ):
                    return ObservationSummary(
                        instance_id, error_code="engine_activity_association_mismatch"
                    )
                identifiers.add(activity.id)
                if activity.node_id in nodes and nodes[activity.node_id].kind == "capability":
                    if activity.activity_type != "receiveTask":
                        return ObservationSummary(
                            instance_id, error_code="engine_capability_history_unverified"
                        )
                    capabilities.append((activity.id, activity.node_id))
                if activity.node_id in nodes and nodes[activity.node_id].kind == "human_task":
                    if not activity.task_id:
                        return ObservationSummary(
                            instance_id, error_code="engine_human_history_unverified"
                        )
                    human_tasks.append((activity.task_id, activity.node_id))
                if activity.node_id in nodes and nodes[activity.node_id].kind == "timer":
                    try:
                        ended_at = datetime.fromisoformat(activity.ended_at or "")
                        if ended_at.utcoffset() is None:
                            raise ValueError("timezone required")
                    except ValueError:
                        return ObservationSummary(
                            instance_id, error_code="engine_activity_time_invalid"
                        )
                    timers.append(TimerOccurrence(activity.id, activity.node_id, ended_at))
            offset += len(page.records)
            if offset >= page.total:
                break
            if not page.records:
                return ObservationSummary(
                    instance_id, error_code="engine_activity_history_incomplete"
                )
        timers.sort(key=lambda item: (item.ended_at, item.id))
        if not allow_effects:
            return ObservationSummary(instance_id)
        if any(node.kind == "capability" for node in nodes.values()) and (
            self.capability_history is None
            or not self.capability_history.reconciled(
                instance_id, tuple(capabilities), completed=record.ended is not False
            )
        ):
            return ObservationSummary(
                instance_id, error_code="engine_capability_history_unverified"
            )
        try:
            applied = self.observations.observe(
                instance,
                tuple(timers),
                completed=record.ended is True,
                trace_id=trace,
                human_tasks=tuple(human_tasks),
            )
        except RuntimeConflict as error:
            return ObservationSummary(instance_id, error_code=str(error))
        return ObservationSummary(instance_id, applied=applied)
