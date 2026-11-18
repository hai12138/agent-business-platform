"""Explicit TEST Workflow/Task lifecycle; no credentials, grants or implicit engine startup."""

import asyncio
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from math import isfinite
from threading import Event, Lock
from typing import Protocol
from uuid import UUID, uuid4

from fastapi import FastAPI

from agent_platform_api.agent.composition import PublicationServices
from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.operations import CapabilityOperations
from agent_platform_api.capability.runtime import CapabilityRuntime
from agent_platform_api.capability.workflow import CapabilityWorkflowPort, WorkflowCapabilityService
from agent_platform_api.integrations.dispatcher import GovernedProviderFactory
from agent_platform_api.persistence.capability_workflow_repository import (
    PostgresCapabilityWorkflowRepository,
)
from agent_platform_api.persistence.connection import platform_shared_latch
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.persistence.runtime_observations import PostgresRuntimeObservations
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository

from .admission import DispatchAdmission
from .dispatch import RuntimeDispatcher
from .domain import BusinessInstance, CommandReceipt, WorkflowDeployment
from .engine import EngineError, TaskActionEnginePort, TaskEnginePort, WorkflowEnginePort
from .monitor import RuntimeMonitor
from .observation import HistoryEnginePort, RuntimeObserver
from .service import RuntimeService
from .task_action_service import TaskActionService
from .task_dispatch import TaskDispatcher
from .task_observer import TaskObserver
from .termination import InstanceTerminationDispatcher


class EngineHealthResult(Protocol):
    @property
    def error(self) -> EngineError | None: ...
    @property
    def engine_version(self) -> str | None: ...


class EngineHealthPort(Protocol):
    def health(self, trace_id: str) -> EngineHealthResult: ...


@dataclass(frozen=True)
class WorkflowRuntimeConfiguration:
    """Trusted bounded adapter ports, all views of one exact engine; never request data."""

    dsn: str = field(repr=False)
    workflow: WorkflowEnginePort = field(repr=False)
    task_actions: TaskActionEnginePort = field(repr=False)
    tasks: TaskEnginePort = field(repr=False)
    history: HistoryEnginePort = field(repr=False)
    health: EngineHealthPort = field(repr=False)
    worker_processes: int = 1
    reload_enabled: bool = False
    poll_seconds: float = 1.0


class _OwnerAdmission:
    def __init__(
        self, publications: PublicationServices, agent: AgentRuntimeServices | None
    ) -> None:
        self.publications, self.agent = publications, agent

    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None:
        if admission.authority == "business_capability":
            self.publications.actions.require(admission, receipt)
        elif admission.authority == "conversation_action" and self.agent is not None:
            self.agent.execution.require(admission, receipt)
        else:
            raise AccessDeniedError()


def _same_store(dsn: str, *repositories: object) -> bool:
    return bool(dsn) and all(getattr(repo, "_dsn", None) == dsn for repo in repositories)


class WorkflowRuntime:
    def __init__(
        self,
        config: WorkflowRuntimeConfiguration,
        service: RuntimeService,
        tasks: TaskActionService,
        publications: PublicationServices,
        access: AccessApplication,
        agent: AgentRuntimeServices | None = None,
        capabilities: CapabilityRuntime | None = None,
        operations: CapabilityOperations | None = None,
    ) -> None:
        human, authority = tasks.human, tasks.human.authorization
        owner = publications.actions
        if (
            access.environment != "TEST"
            or service.binding.environment != access.environment
            or human.binding.environment != service.binding.environment
            or type(config.worker_processes) is not int
            or config.worker_processes != 1
            or config.reload_enabled is not False
            or type(config.poll_seconds) not in (int, float)
            or not isfinite(config.poll_seconds)
            or not 0.1 <= config.poll_seconds <= 60
            or any(
                id(port) != id(config.workflow)
                for port in (config.task_actions, config.tasks, config.history, config.health)
            )
            or not isinstance(service.repository, PostgresRuntimeRepository)
            or human.runtime is not service.repository
            or authority.repository is not access.repository
            or authority.directory is not access.directory
            or authority.authorization is not access.authorization
            or owner.publications is not publications.publications
            or owner.authorization.repository is not access.repository
            or owner.authorization.directory is not access.directory
            or owner.authorization.authorization is not access.authorization
            or not _same_store(
                config.dsn,
                access.repository,
                access.directory,
                service.repository,
                service.versions,
                human.tasks,
                human.versions,
                human.people,
                tasks.commands,
                owner.repository,
                owner.runtime,
                owner.tasks.commands,
                owner.publications.repository,
            )
            or (
                agent is not None
                and (
                    agent.execution.projections.publications is not publications.publications
                    or agent.execution.runtime is not owner.runtime
                    or not _same_store(
                        config.dsn,
                        agent.execution.repository,
                        agent.confirmations.repository,
                        agent.conversations.repository,
                        agent.entry.administration.repository,
                        agent.availability.repository,
                    )
                )
            )
        ):
            raise ValueError("workflow_runtime_configuration")
        self.config, self.service, self.access = config, service, access
        self.repository = service.repository
        history = None
        self.capabilities = None
        self.capability_operations = operations
        if operations is not None and (
            capabilities is None
            or operations.runtime is not capabilities
            or not _same_store(config.dsn, operations.repository)
        ):
            raise ValueError("workflow_capability_operations_configuration")
        if capabilities is not None:
            if (
                not isinstance(config.workflow, CapabilityWorkflowPort)
                or not all(
                    callable(getattr(config.workflow, method, None))
                    for method in (
                        "instance",
                        "waiting_activities",
                        "finished_activities",
                        "execution",
                        "resume_execution",
                        "completion_marker",
                    )
                )
                or not isinstance(capabilities.providers, GovernedProviderFactory)
                or not _same_store(
                    config.dsn,
                    capabilities.ledger.repository,
                    capabilities.registry.repository,
                    capabilities.authority.repository,
                    capabilities.authority.directory,
                    capabilities.authority.egress,
                    capabilities.providers.registry.repository,
                )
            ):
                raise ValueError("workflow_capability_configuration")
            history = PostgresCapabilityWorkflowRepository(config.dsn)
            self.capabilities = WorkflowCapabilityService(
                self.repository, service.versions, history, capabilities, config.workflow
            )
        admission = _OwnerAdmission(publications, agent)
        self.dispatcher = RuntimeDispatcher(
            self.repository,
            config.workflow,
            authority,
            admission=admission,
            environment=service.binding.environment,
        )
        self.tasks = TaskDispatcher(tasks, config.task_actions, admission=admission)
        self.terminations = InstanceTerminationDispatcher(
            self.repository, self.tasks.commands, self.tasks.engine  # type: ignore[arg-type]
        )
        self.monitor = RuntimeMonitor(
            TaskObserver(human, config.tasks),
            RuntimeObserver(
                self.repository,
                service.versions,
                PostgresRuntimeObservations(config.dsn),
                config.history,
                capability_history=history,
            ),
            PostgresRuntimeDiagnostics(config.dsn),
        )
        self.stopping = Event()
        self.active = False
        self.last_code = "workflow_dispatch_closed"
        self._running = False
        self._tick_lock = Lock()
        self._command_cursor: UUID | None = None
        self._instance_cursor: UUID | None = None

    def _require_test(self) -> None:
        with self.access.repository.transaction():
            environment, issuer = self.access.repository.trust_configuration()
            if environment != "TEST" or not issuer or not self.access.repository.policy_state()[1]:
                raise ValueError("workflow_runtime_test_trust_required")

    def _start(self) -> None:
        self.repository.require_dispatch_boundary()
        self._require_test()
        health = self.config.health.health(str(uuid4()))
        if health.error or health.engine_version not in ("8.0.0", "8.0.0.0"):
            raise ValueError("workflow_runtime_engine_unavailable")

    def _deployment_supported(self, deployment: WorkflowDeployment) -> bool:
        version = self.service.versions.version(deployment.business_id, deployment.version_id)
        if deployment.environment != "TEST":
            return False
        if version.blueprint.schema_version in ("1", "2", "3", "4"):
            return True
        if self.dispatcher.plugin_admission is None:
            return False
        # Pausing notifications stops their consumer, not an already running Human task.
        # Exact current dependencies remain required; start commands also require activation.
        self.dispatcher.plugin_admission.admit(deployment, start=False)
        return True

    def _instance_supported(self, instance: BusinessInstance) -> bool:
        deployment = self.repository.deployment(instance.deployment_id)
        return (instance.business_id, instance.version_id, instance.definition_id) == (
            deployment.business_id,
            deployment.version_id,
            deployment.definition_id,
        ) and self._deployment_supported(deployment)

    def _command_supported(self, receipt: CommandReceipt) -> bool:
        if receipt.kind == "deploy":
            deployment = self.repository.deployment(receipt.target_id)
            return (receipt.business_id, receipt.version_id) == (
                deployment.business_id,
                deployment.version_id,
            ) and self._deployment_supported(deployment)
        if receipt.kind == "task":
            command = self.tasks.commands.command(receipt.id)
            if command.before.id != receipt.target_id:
                return False
            instance = self.repository.instance(command.instance_id)
        else:
            instance = self.repository.instance(receipt.target_id)
        return (receipt.business_id, receipt.version_id) == (
            instance.business_id,
            instance.version_id,
        ) and self._instance_supported(instance)

    def tick(self) -> None:
        if not self.active or self.stopping.is_set() or not self._tick_lock.acquire(False):
            return
        try:
            self.repository.require_dispatch_boundary()
            self._require_test()
            self.last_code = "workflow_dispatch_ready"
            with platform_shared_latch():
                commands = self.repository.pending_commands(after_id=self._command_cursor)
            for receipt in commands:
                if self.stopping.is_set():
                    return
                try:
                    if not self._command_supported(receipt):
                        self.last_code = "workflow_plugin_runtime_unavailable"
                        continue
                    dispatcher = (
                        self.tasks
                        if receipt.kind == "task"
                        else self.terminations
                        if receipt.kind == "terminate"
                        else self.dispatcher
                    )
                    if receipt.state == "pending":
                        dispatcher.dispatch(receipt.id)
                    else:
                        dispatcher.reconcile(receipt.id)
                except Exception:
                    # Durable fences remain authoritative; never retain upstream exception text.
                    self.last_code = "workflow_dispatch_unavailable"
            self._command_cursor = commands[-1].id if len(commands) == 100 else None
            if self.stopping.is_set():
                return
            with platform_shared_latch():
                instances = self.repository.active_instances(after_id=self._instance_cursor)
            for instance in instances:
                if self.stopping.is_set():
                    return
                try:
                    with platform_shared_latch():
                        supported = self._instance_supported(instance)
                    if not supported:
                        self.last_code = "workflow_plugin_runtime_unavailable"
                        continue
                    if self.capabilities is not None and instance.workflow_state == "running":
                        with platform_shared_latch():
                            version = self.service.versions.version(
                                instance.business_id, instance.version_id
                            )
                        definition = version.blueprint.runtime_definition
                        if definition and definition.capability_nodes:
                            self._dispatch_capability_operations(instance)
                            for occurrence in self.capabilities.synchronize(instance.id):
                                if self.stopping.is_set():
                                    return
                                self.capabilities.dispatch(occurrence.id)
                    if self.stopping.is_set():
                        return
                    if any(item.failure for item in self.monitor.synchronize(instance.id)):
                        self.last_code = "workflow_observation_unverified"
                except Exception:
                    self.last_code = "workflow_observation_unavailable"
            self._instance_cursor = instances[-1].id if len(instances) == 100 else None
        finally:
            self._tick_lock.release()

    def _dispatch_capability_operations(self, instance: BusinessInstance) -> None:
        if self.capabilities is None or self.capability_operations is None:
            return
        # Only explicit pending operations linked to this supported, active workflow.
        # Claimed/unknown operations are never redispatched on restart.
        identifiers = {row.invocation_id for row in self.capabilities.repository.list(instance.id)}
        for operation in self.capability_operations.repository.pending(
            invocation_ids=tuple(identifiers)
        ):
            if self.stopping.is_set():
                return
            if operation.invocation_id in identifiers:
                self.capability_operations.dispatch(operation.id)

    @asynccontextmanager
    async def lifespan(self, _application: FastAPI) -> AsyncIterator[None]:
        if self._running:
            raise ValueError("workflow_runtime_already_running")
        self._running = True
        self.stopping.clear()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="workflow-local")
        loop, wake = asyncio.get_running_loop(), asyncio.Event()
        task: asyncio.Task[None] | None = None

        async def run() -> None:
            while not self.stopping.is_set():
                try:
                    await loop.run_in_executor(executor, self.tick)
                except Exception:
                    self.last_code = "workflow_dispatch_unavailable"
                if not self.stopping.is_set():
                    try:
                        await asyncio.wait_for(wake.wait(), self.config.poll_seconds)
                    except TimeoutError:
                        pass

        try:
            try:
                await loop.run_in_executor(executor, self._start)
            except Exception:
                raise ValueError("workflow_runtime_start_unavailable") from None
            self.active = True
            task = asyncio.create_task(run(), name="workflow-local-dispatch")
            yield
        finally:
            self.stopping.set()
            wake.set()
            cancelled = False
            try:
                if task is not None:
                    # Shield keeps the worker alive, but does not defer cancellation of this
                    # cleanup coroutine. Join it fully before a later lifespan can clear stop.
                    while not task.done():
                        try:
                            await asyncio.shield(task)
                        except asyncio.CancelledError:
                            cancelled = True
            finally:
                executor.shutdown(wait=True, cancel_futures=True)
                self.active, self._running = False, False
                self.last_code = "workflow_dispatch_closed"
            if cancelled:
                raise asyncio.CancelledError


def install_workflow_runtime(
    application: FastAPI, config: WorkflowRuntimeConfiguration, access: AccessApplication | None
) -> None:
    service = getattr(application.state, "runtime_service", None)
    tasks = getattr(application.state, "task_action_service", None)
    publications = getattr(application.state, "publication_services", None)
    agent = getattr(application.state, "agent_runtime_services", None)
    capabilities = getattr(application.state, "capability_runtime", None)
    operations = getattr(application.state, "capability_operations", None)
    if (
        access is None
        or not isinstance(service, RuntimeService)
        or not isinstance(tasks, TaskActionService)
        or not isinstance(publications, PublicationServices)
        or (agent is not None and not isinstance(agent, AgentRuntimeServices))
        or (capabilities is not None and not isinstance(capabilities, CapabilityRuntime))
        or (operations is not None and not isinstance(operations, CapabilityOperations))
        or hasattr(application.state, "workflow_runtime")
    ):
        raise ValueError("workflow_runtime_configuration")
    runtime = WorkflowRuntime(
        config, service, tasks, publications, access, agent, capabilities, operations
    )
    previous = application.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with previous(app), runtime.lifespan(app):
            yield

    application.state.workflow_runtime = runtime
    application.router.lifespan_context = lifespan
