"""Synthetic external engine only; production app/services/authorization/store stay real."""

from dataclasses import replace
from typing import Any
from xml.etree import ElementTree

import pytest
from test_access_http import SyntheticVerifier
from workflow_adapter import EngineError, EngineRecord, EngineResult, WorkflowEngineAdapter

from agent_platform_api import main
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration


class LifecycleEngine(WorkflowEngineAdapter):
    def __init__(self) -> None:
        super().__init__("http://127.0.0.1:1", "synthetic", "synthetic")
        self.health_calls = 0
        self.version: str | None = "8.0.0"
        self.deploys, self.starts, self.completes = 0, 0, 0
        self.lose_start = False
        self.lose_complete = False
        self.key = ""
        self.business_key = ""
        self.task = EngineRecord(
            "task", instance_id="process", definition_id="definition", node_id="review", ended=False
        )

    def _request(
        self,
        method: str,
        path: str,
        trace_id: str,
        data: bytes | None = None,
        content_type: str = "application/json",
        *,
        allow_empty: bool = False,
    ) -> tuple[Any, EngineError | None]:
        raise AssertionError("Synthetic boundary must never make a network request")

    def health(self, trace_id: str) -> EngineResult:
        self.health_calls += 1
        return EngineResult(trace_id, engine_version=self.version)

    def deploy(self, xml: str, trace_id: str) -> EngineResult:
        process = ElementTree.fromstring(xml).find(
            "{http://www.omg.org/spec/BPMN/20100524/MODEL}process"
        )
        assert process is not None
        self.key = process.attrib["id"]
        self.deploys += 1
        return EngineResult(trace_id, records=(EngineRecord("deployment"),))

    def definitions(self, deployment_id: str, trace_id: str) -> EngineResult:
        return EngineResult(
            trace_id,
            records=(EngineRecord("definition", deployment_id=deployment_id, key=self.key),),
        )

    def find_definitions(self, process_key: str, trace_id: str) -> EngineResult:
        return self.definitions("deployment", trace_id)

    def start(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult:
        self.starts += 1
        self.business_key = business_key
        if self.lose_start:
            return EngineResult(trace_id, error=EngineError("engine_timeout", True))
        return self.instance("process", trace_id)

    def find_instances(self, definition_id: str, business_key: str, trace_id: str) -> EngineResult:
        return self.instance("process", trace_id)

    def instance(self, instance_id: str, trace_id: str, *, history: bool = False) -> EngineResult:
        return EngineResult(
            trace_id,
            records=(
                EngineRecord(
                    "process",
                    definition_id="definition",
                    business_key=self.business_key,
                    ended=self.task.ended,
                ),
            ),
        )

    def tasks(self, instance_id: str, trace_id: str, *, offset: int = 0) -> EngineResult:
        records = () if self.task.ended else (self.task,)
        return EngineResult(trace_id, records=records, total=len(records))

    def read_task(self, task_id: str, trace_id: str, *, history: bool = False) -> EngineResult:
        return EngineResult(trace_id, records=(self.task,))

    def complete_task(
        self, task_id: str, outcome: str, marker: str, command_id: str, trace_id: str
    ) -> EngineResult:
        self.completes += 1
        self.task = replace(self.task, ended=True, command_id=command_id)
        if self.lose_complete:
            return EngineResult(trace_id, error=EngineError("engine_timeout", True))
        return EngineResult(trace_id)

    def completion_marker(self, instance_id: str, marker: str, trace_id: str) -> EngineResult:
        return EngineResult(trace_id, records=(self.task,))

    def finished_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> EngineResult:
        records = (
            (replace(self.task, id="occurrence", activity_type="userTask", task_id="task"),)
            if self.task.ended
            else ()
        )
        return EngineResult(trace_id, records=records, total=len(records))

    def deadletter_timers(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> EngineResult:
        return EngineResult(trace_id, total=0)


def configuration(dsn: str, engine: LifecycleEngine) -> WorkflowRuntimeConfiguration:
    return WorkflowRuntimeConfiguration(dsn, engine, engine, engine, engine, engine)


def access_factory(monkeypatch: pytest.MonkeyPatch, dsn: str) -> AccessApplication:
    access = AccessApplication(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
        environment="TEST",
    )
    monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: access)
    return access
