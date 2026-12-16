"""Opt-in normal knowledge graph on the existing local listeners and current platform facts."""

import ssl
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from hmac import compare_digest
from uuid import UUID

from fastapi import FastAPI, Request
from pydantic import SecretStr

from agent_platform_api.agent.knowledge import ConfiguredAgentKnowledge, LocalAgentKnowledge
from agent_platform_api.agent.online_knowledge import OnlineAgentKnowledge
from agent_platform_api.content_provider.domain import BrokerError, sha
from agent_platform_api.content_provider.g_service import (
    GWorkloadBroker,
    WorkloadCredentialIdentity,
)
from agent_platform_api.content_provider.http import create_broker_app
from agent_platform_api.content_provider.transport import GatewayEmbeddingTransport
from agent_platform_api.knowledge_engine.normal_rc2_transport import NormalRc2Transport
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2HttpsTransport
from agent_platform_api.provider_execution.gateway import warm_up

from .agent_retrieval import AgentKnowledgeRetrieval
from .execution_authority import InstalledKnowledgeExecution, NormalExecutionAuthority
from .execution_broker import NormalKnowledgeBroker
from .execution_processor import NormalKnowledgeProcessor
from .execution_publication import NormalKnowledgePublications
from .execution_repository import PostgresKnowledgeExecution
from .execution_retrieval import NormalKnowledgeRetrieval
from .execution_service import NormalKnowledgeService
from .execution_worker import NormalKnowledgeWorker
from .live_runtime import ContentLiveRuntime
from .published_knowledge import PlatformPublishedKnowledge
from .web_capture import WebCaptureService, WebSourceTransport


class CombinedKnowledgeBroker:
    def __init__(self, normal: NormalKnowledgeBroker, retained: GWorkloadBroker) -> None:
        self.normal, self.retained = normal, retained
        self.old_identity = WorkloadCredentialIdentity(retained.workloads)

    def _normal(self, token: SecretStr) -> bool:
        return compare_digest(sha(token.get_secret_value().encode()), self.normal.token_sha256)

    async def require(self, request: Request) -> UUID:
        values = request.headers.getlist("authorization")
        if len(values) != 1 or not values[0].startswith("Bearer "):
            raise BrokerError("content_provider_denied")
        if self._normal(SecretStr(values[0][7:])):
            return self.normal.engine_id
        return await self.old_identity.require(request)

    def execute(self, token: SecretStr, engine: UUID, raw: bytes, trace_id: UUID) -> bytes:
        # A normal failure never falls through to a legacy budget or qualification.
        target = self.normal if self._normal(token) else self.retained
        return target.execute(token, engine, raw, trace_id)


@dataclass(frozen=True)
class NormalKnowledgeRuntimeConfiguration:
    installed: InstalledKnowledgeExecution
    broker_token_sha256: str
    engine_endpoint: str
    engine_token: Callable[[], SecretStr] = field(repr=False)
    tls_context: ssl.SSLContext = field(repr=False)


@dataclass(frozen=True)
class NormalKnowledgeRuntime:
    service: NormalKnowledgeService
    publications: NormalKnowledgePublications
    processor: NormalKnowledgeProcessor
    retrieval: NormalKnowledgeRetrieval
    broker: NormalKnowledgeBroker
    worker: NormalKnowledgeWorker


def install_normal_knowledge_execution(
    application: FastAPI, configuration: NormalKnowledgeRuntimeConfiguration
) -> NormalKnowledgeRuntime:
    """Construct only; no DDL, budget, provider/engine request or secret resolution at install."""
    state = application.state
    retained = getattr(state, "content_live_runtime", None)
    if (
        application.middleware_stack is not None
        or not isinstance(retained, ContentLiveRuntime)
        or retained.normal_broker_app is not None
        or hasattr(state, "knowledge_execution_runtime")
        or retained.access.environment != "TEST"
        or getattr(state, "access_application", None) is not retained.access
        or not isinstance(retained.composition.live.transport, LocalRc2HttpsTransport)
        or configuration.engine_endpoint != retained.composition.live.transport.target.endpoint
    ):
        raise ValueError("knowledge_runtime_configuration")
    configurations = retained.composition.live.configurations
    repository = PostgresKnowledgeExecution(configurations.repository.dsn)
    publications = NormalKnowledgePublications(configurations, repository)
    authority = NormalExecutionAuthority(
        configurations,
        state.model_governance,
        state.model_credentials,
        state.egress_repository,
        repository,
        configuration.installed,
        publications,
    )
    transport = NormalRc2Transport(
        configuration.engine_endpoint,
        configuration.engine_token,
        context=configuration.tls_context,
    )
    broker = NormalKnowledgeBroker(
        repository,
        engine_id=configuration.installed.engine_id,
        token_sha256=configuration.broker_token_sha256,
        model_handle=configuration.installed.wire_model,
        authority=authority,
        transport=GatewayEmbeddingTransport(),
    )
    process = NormalKnowledgeProcessor(
        repository,
        authority,
        transport,
        tenant_model=configuration.installed.tenant_model,
        tenant_model_display=configuration.installed.tenant_model_display,
    )
    retrieval = NormalKnowledgeRetrieval(process, publications)
    worker = NormalKnowledgeWorker(process, retrieval, configuration.installed.engine_id)
    service = NormalKnowledgeService(authority, worker.launch)
    runtime = NormalKnowledgeRuntime(service, publications, process, retrieval, broker, worker)
    combined = CombinedKnowledgeBroker(broker, retained.composition.broker)
    application.router.add_event_handler("startup", worker.start)
    application.router.add_event_handler("startup", warm_up)
    application.router.add_event_handler("shutdown", worker.stop)
    state.content_live_runtime = replace(
        retained, normal_broker_app=create_broker_app(combined, combined)
    )
    state.knowledge_execution_service = service
    state.knowledge_execution_publications = publications
    from .autopilot import KnowledgeAutopilot, start_ticker
    from .document_deletion import DocumentDeletionService

    autopilot = KnowledgeAutopilot(
        configurations.repository.dsn,
        lambda: getattr(state, "configured_generation_service", None),
        service,
        publications,
    )
    state.knowledge_autopilot = autopilot
    state.knowledge_document_deletion = DocumentDeletionService(
        configurations.content,
        lambda request, current: transport.send(request, current=current),
        autopilot.stop,
    )
    ticker = start_ticker(autopilot)
    application.router.add_event_handler("startup", ticker.start)
    application.router.add_event_handler("shutdown", ticker.stop)
    state.knowledge_execution_runtime = runtime
    online = OnlineAgentKnowledge(
        LocalAgentKnowledge(PlatformPublishedKnowledge(configurations.content)),
        AgentKnowledgeRetrieval(service, publications),
        PlatformPublishedKnowledge(configurations.content, documents=True),
    )
    # Existing assembly/entry/runtime/model-policy graphs all retain this same startup port.
    port = getattr(state, "agent_knowledge", None)
    if isinstance(port, ConfiguredAgentKnowledge):
        port.delegate = online
    else:
        state.agent_knowledge = ConfiguredAgentKnowledge(online)
    state.web_capture_service = WebCaptureService(
        configurations.content, WebSourceTransport(configuration.tls_context).fetch
    )
    return runtime
