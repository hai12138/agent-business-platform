"""Opt-in TEST application wiring; no listener, HTTP route, capture or admission at startup.

The broker remains a separate internal ASGI application. It must be served by a separately
configured localhost TLS listener, never mounted through the ordinary Human API middleware.
"""

from __future__ import annotations

import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import FastAPI
from pydantic import SecretStr

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content_provider.g_repository import PostgresWorkloadLedger
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2Target
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.content_live_publication_repository import (
    PostgresPublicationRepository,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

from .configuration import CaptureConfiguredGeneration, ConfiguredGeneration
from .configuration_service import ConfiguredGenerationService
from .live_composition import LiveRc2Composition, compose_live_rc2
from .live_domain import LiveQualification, Rc2Descriptor
from .service import ContentService

if TYPE_CHECKING:
    from .execution_runtime import NormalKnowledgeRuntimeConfiguration


@dataclass(frozen=True)
class ContentLiveRuntimeConfiguration:
    profiles: tuple[Rc2Descriptor, ...]
    target: LocalRc2Target
    resolve_engine_token: Callable[[LiveQualification], SecretStr] = field(repr=False)
    tls_context: ssl.SSLContext = field(repr=False)
    normal: NormalKnowledgeRuntimeConfiguration | None = field(default=None, repr=False)


@dataclass(frozen=True)
class ContentLiveRuntime:
    """Installed services, not a qualification or proof of running engine connectivity."""

    composition: LiveRc2Composition
    access: AccessApplication = field(repr=False)
    normal_broker_app: FastAPI | None = field(default=None, repr=False)

    @property
    def broker_app(self) -> FastAPI:
        return self.normal_broker_app or self.composition.broker_app

    def capture(
        self, asset: UUID, body: CaptureConfiguredGeneration, trace: UUID
    ) -> ConfiguredGeneration:
        """Explicit internal command under this application's authenticated Human context.

        Call inside access.authenticated(token); never accept a caller-provided Human ID.
        The existing service owns current File/asset checks, exact config and durable receipt.
        """
        actor = self.access.current_subject()
        if actor.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        return self.composition.live.configurations.capture(asset, body, actor, trace)

    def capture_receipt(self, asset: UUID, key: UUID, trace: UUID) -> ConfiguredGeneration:
        actor = self.access.current_subject()
        if actor.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        return self.composition.live.configurations.receipt(asset, key, actor, trace)


def install_content_live_runtime(
    application: FastAPI,
    configuration: ContentLiveRuntimeConfiguration,
    access: AccessApplication | None,
) -> ContentLiveRuntime:
    """Validate one existing enforced TEST graph, then bind only its live service state.

    Call once during application construction. No DDL, secret resolution, qualification import,
    listener, task or network operation is performed. The ordinary API route table is unchanged.
    """
    if not isinstance(access, AccessApplication):
        raise ValueError("content_live_runtime_configuration")
    state = application.state
    content = getattr(state, "content_service", None)
    configurations = getattr(state, "configured_generation_service", None)
    models = getattr(state, "model_governance", None)
    credentials = getattr(state, "model_credentials", None)
    egress = getattr(state, "egress_repository", None)
    if (
        not isinstance(configuration, ContentLiveRuntimeConfiguration)
        or access.environment != "TEST"
        or access.authorization.platform_access_mode is not PlatformAccessMode.ENFORCED
        or getattr(state, "access_application", None) is not access
        or application.middleware_stack is not None
        or any(
            hasattr(state, name)
            for name in ("content_live_runtime", "content_live_service", "content_live_v2_service")
        )
        or not isinstance(content, ContentService)
        or not isinstance(configurations, ConfiguredGenerationService)
        or not isinstance(models, ModelGovernanceService)
        or not isinstance(credentials, ModelCredentialService)
        or not isinstance(egress, PostgresEgressRepository)
    ):
        raise ValueError("content_live_runtime_configuration")
    dsn = content.repository.dsn
    if (
        content.access is not access
        or configurations.content is not content
        or models.access is not access
        or not isinstance(credentials.repository, PostgresCredentialRepository)
        or not isinstance(credentials.authority, PlatformCredentialAuthority)
        or credentials.authority.access is not access
        or any(
            value != dsn
            for value in (
                configurations.repository.dsn,
                models.repository.dsn,
                credentials.repository.dsn,
                egress._dsn,
                getattr(access.repository, "_dsn", None),
                getattr(access.directory, "_dsn", None),
            )
        )
    ):
        raise ValueError("content_live_runtime_configuration")
    composition = compose_live_rc2(
        configurations=configurations,
        models=models,
        credentials=credentials,
        egress=egress,
        repository=PostgresPublicationRepository(dsn),
        ledger=PostgresWorkloadLedger(dsn),
        profiles=configuration.profiles,
        target=configuration.target,
        resolve_engine_token=configuration.resolve_engine_token,
        tls_context=configuration.tls_context,
    )
    runtime = ContentLiveRuntime(composition, access)
    # Publish no partial graph if validation/construction above fails.
    state.content_live_service = composition.commands
    state.content_live_v2_service = composition.publication
    state.content_live_runtime = runtime
    if configuration.normal is not None:
        from .execution_runtime import install_normal_knowledge_execution

        install_normal_knowledge_execution(application, configuration.normal)
        installed = state.content_live_runtime
        assert isinstance(installed, ContentLiveRuntime)
        return installed
    return runtime
