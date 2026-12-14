"""Explicit single-process dispatch; defaults remain closed, no grants or discovery."""

import asyncio
import os
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Event
from uuid import UUID, uuid4

from fastapi import FastAPI

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)
from agent_platform_api.provider_boundary import chat_options

from .gateway_transport import GatewayTransport
from .repository import ProviderExecutionRepository
from .service import ProviderExecutionService
from .snapshot import DispatchSnapshot, OperatorSnapshotReader, TransportMode
from .transport import AdmittedHTTPStransport, ExecutionTransport


@dataclass(frozen=True)
class ProviderRuntimeConfiguration:
    dsn: str = field(repr=False)
    snapshot: OperatorSnapshotReader
    transport: ExecutionTransport
    worker_processes: int = 1
    reload_enabled: bool = False
    poll_seconds: float = 1.0
    transport_mode: TransportMode = "synthetic_transport"


class ProviderRuntime:
    """One serial background thread shares the API's exact credential service/store."""

    def __init__(
        self,
        config: ProviderRuntimeConfiguration,
        credentials: ModelCredentialService,
        analyst: AnalystApplication,
        access: AccessApplication,
    ) -> None:
        repository = credentials.repository
        if (
            access.environment != "TEST"
            or (config.transport_mode == "real_provider" and "SSLKEYLOGFILE" in os.environ)
            or type(config.worker_processes) is not int
            or config.worker_processes != 1
            or config.reload_enabled is not False
            or not 0.1 <= config.poll_seconds <= 60
            or config.transport_mode not in ("synthetic_transport", "real_provider")
            or config.transport.evidence_kind != config.transport_mode
            or config.snapshot.transport != config.transport_mode
            or (
                config.transport_mode == "real_provider"
                and type(config.transport) not in (GatewayTransport, AdmittedHTTPStransport)
            )
            or not isinstance(repository, PostgresCredentialRepository)
            or repository.dsn != config.dsn
            or not isinstance(credentials.authority, PlatformCredentialAuthority)
            or credentials.authority.access is not access
            or not isinstance(analyst.repository, PostgresAnalystRepository)
            or analyst.repository._dsn != config.dsn
            or getattr(access.repository, "_dsn", None) != config.dsn
            or analyst.modeling.access is not access
        ):
            raise ValueError("provider_runtime_configuration")
        self.config, self.credentials, self.analyst, self.access = (
            config,
            credentials,
            analyst,
            access,
        )
        self.repository = repository
        self.provider = ProviderExecutionService(
            ProviderExecutionRepository(config.dsn),
            credentials,
            access,
            PostgresModelGovernanceRepository(config.dsn),
            PostgresEgressRepository(config.dsn),
            transport=config.transport,
        )
        self.stopping = Event()
        self.last_code = "provider_dispatch_closed"
        self.active = False
        self.failed_turns: set[UUID] = set()
        self.snapshot_identity: str | None = None
        if config.transport_mode == "real_provider" and self._snapshot() is None:
            raise ValueError("provider_real_snapshot_required")
        credentials.configure_provider(self.provider, {}, eligibility=self.connection_allowed)

    def _snapshot(self) -> DispatchSnapshot | None:
        snapshot = self.config.snapshot.read()
        if snapshot is None or snapshot.selection.transport != self.config.transport_mode:
            return None
        return snapshot

    def _admission_matches(self, snapshot: DispatchSnapshot, identity: UUID) -> bool:
        if identity not in snapshot.selection.admitted_ids:
            return False
        if self.config.transport_mode == "synthetic_transport":
            return True
        admission = self.provider.repository.admission(identity)
        hashes = snapshot.selection.admission_hashes
        now = datetime.now(UTC)
        return (
            admission is not None
            and hashes is not None
            and hashes.get(identity) == snapshot_hash(admission.model_dump(mode="json"))
            and admission.expires_at > now
            and not self.provider.repository.revoked(identity)
            and admission.configuration.protocol in ("deepseek-chat/1", "openai-compatible/1")
            and (options := chat_options(admission.configuration)) is not None
            and options.price_valid_until > now
        )

    def _allowed(self, source: str, identity: UUID, admission: UUID) -> bool:
        if self.stopping.is_set() or not self.active:
            return False
        snapshot = self._snapshot()
        if snapshot is None:
            return False
        mapping = (
            snapshot.selection.connections
            if source == "connection"
            else snapshot.selection.analyst_turns
        )
        return mapping.get(identity) == admission and self._admission_matches(snapshot, admission)

    def connection_allowed(self, registry: UUID, admission: UUID) -> bool:
        return self._allowed("connection", registry, admission)

    def analyst_allowed(self, turn: UUID, admission: UUID) -> bool:
        return self._allowed("analyst", turn, admission)

    def tick(self) -> None:
        if self.stopping.is_set() or not self.active:
            return
        snapshot = self._snapshot()
        if snapshot is None or not all(
            self._admission_matches(snapshot, identity)
            for identity in snapshot.selection.admitted_ids
        ):
            self.provider.admitted_ids = frozenset()
            self.credentials.configure_provider(
                self.provider, {}, eligibility=self.connection_allowed
            )
            self.last_code = "provider_dispatch_closed"
            return
        identity = snapshot_hash(snapshot.model_dump(mode="json"))
        if identity != self.snapshot_identity:
            self.failed_turns.clear()
            self.snapshot_identity = identity
        selection = snapshot.selection
        self.provider.admitted_ids = frozenset(selection.admitted_ids)
        self.credentials.configure_provider(
            self.provider, selection.connections, eligibility=self.connection_allowed
        )
        # Filter explicit IDs before LIMIT. Each workload's own committed fence prevents retries.
        for test_id in self.repository.pending_provider(
            tuple(selection.connections.values()), limit=1
        ):
            if self.stopping.is_set():
                return
            try:
                self.credentials.run_once(test_id, uuid4())
            except Exception:
                self.last_code = "provider_dispatch_rejected"
        if self.stopping.is_set():
            return
        worker = ProviderAnalystWorker(
            ProviderAnalystService(self.analyst.service, self.provider.repository),
            self.access,
            self.provider,
            admissions=selection.analyst_turns,
            eligibility=self.analyst_allowed,
        )
        candidates = tuple(key for key in selection.analyst_turns if key not in self.failed_turns)
        for turn in self.analyst.repository.pending_provider(candidates, limit=100):
            if self.stopping.is_set():
                return
            try:
                worker.run(turn.conversation_id, turn.id)
            except Exception:
                # A rejected accepted turn must not starve valid selected turns or spin audits.
                # Explicitly changed operator snapshot is required to reconsider a rejection.
                self.failed_turns.add(turn.id)
                self.last_code = "provider_dispatch_rejected"

    @asynccontextmanager
    async def lifespan(self, _application: FastAPI) -> AsyncIterator[None]:
        if self.active:
            raise ValueError("provider_runtime_already_running")
        self.active = True
        self.stopping.clear()
        wake = asyncio.Event()
        executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="provider-local")
        loop = asyncio.get_running_loop()

        async def run() -> None:
            while not self.stopping.is_set():
                try:
                    await loop.run_in_executor(executor, self.tick)
                except Exception:
                    # Never retain/log raw exceptions, upstream bodies, paths or credential values.
                    self.last_code = "provider_dispatch_unavailable"
                if not self.stopping.is_set():
                    try:
                        await asyncio.wait_for(wake.wait(), self.config.poll_seconds)
                    except TimeoutError:
                        pass

        task = asyncio.create_task(run(), name="provider-local-dispatch")
        try:
            yield
        finally:
            self.stopping.set()
            wake.set()
            # Dispatch is bounded by the injected transport; cancellation is not network rollback.
            try:
                await asyncio.shield(task)
            finally:
                executor.shutdown(wait=True, cancel_futures=True)
                self.active = False
                self.provider.admitted_ids = frozenset()
                self.credentials.configure_provider(
                    self.provider, {}, eligibility=self.connection_allowed
                )


def install_provider_runtime(
    application: FastAPI, config: ProviderRuntimeConfiguration, access: AccessApplication | None
) -> None:
    credentials = getattr(application.state, "model_credentials", None)
    analyst = getattr(application.state, "analyst_application", None)
    if (
        access is None
        or not isinstance(credentials, ModelCredentialService)
        or not isinstance(analyst, AnalystApplication)
    ):
        raise ValueError("provider_runtime_configuration")
    runtime = ProviderRuntime(config, credentials, analyst, access)
    previous = application.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with previous(app), runtime.lifespan(app):
            yield

    application.state.provider_runtime = runtime
    application.router.lifespan_context = lifespan
