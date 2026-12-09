"""Explicit operator launcher for one local HTTPS TEST process; never auto-started.

Defaults install no migrations, identities, grants or provider transport. Trusted Python
composition may inject the bounded synthetic runtime. TLS material is read only when the
operator runs this entry point with their explicitly selected files.
"""

import argparse
import os
import ssl
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypedDict
from urllib.parse import urlsplit
from uuid import UUID

if TYPE_CHECKING:
    from .content.admission import KnowledgeProfiles
    from .content.configuration import LocalKnowledgeConfiguration
    from .content.live_runtime import ContentLiveRuntimeConfiguration
    from .provider_execution.dsh_transport import DshArtifactConfiguration
    from .provider_execution.runtime import ProviderRuntimeConfiguration
    from .runtime.local_runtime import WorkflowRuntimeConfiguration

import uvicorn


def verify_server_tls(origin: str, certificate: str, private_key: str) -> int:
    """Verify the configured certificate with standard TLS and the runtime trust store.

    Memory BIOs perform an ordinary client/server TLS handshake without network/DNS.
    This verifies this Python runtime's chain/hostname/expiry, not browser trust or login.
    """
    # Python's default TLS context honors this environment variable and would
    # persist session secrets. Reject it even when empty, before any TLS/key read.
    if "SSLKEYLOGFILE" in os.environ:
        raise ValueError("tls_key_logging_denied")
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or "?" in origin
        or "#" in origin
        or "\\" in origin
        or any(char.isspace() for char in origin)
        or parsed.port is None
        or not 1024 <= parsed.port <= 65535
    ):
        raise ValueError("local_https_origin_required")
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.minimum_version = ssl.TLSVersion.TLSv1_2
    server_context.load_cert_chain(certificate, private_key)
    client_context = ssl.create_default_context()
    client_context.minimum_version = ssl.TLSVersion.TLSv1_2
    client_in, client_out, server_in, server_out = (ssl.MemoryBIO() for _ in range(4))
    client = client_context.wrap_bio(client_in, client_out, server_hostname=parsed.hostname)
    server = server_context.wrap_bio(server_in, server_out, server_side=True)
    client_ready = server_ready = False
    for _ in range(20):
        for endpoint, done in ((client, client_ready), (server, server_ready)):
            if done:
                continue
            try:
                endpoint.do_handshake()
                if endpoint is client:
                    client_ready = True
                else:
                    server_ready = True
            except ssl.SSLWantReadError:
                pass
        for outgoing, incoming in ((client_out, server_in), (server_out, client_in)):
            if outgoing.pending:
                incoming.write(outgoing.read())
        if client_ready and server_ready:
            return parsed.port
    raise ValueError("local_tls_verification_incomplete")


def bind_host() -> str:
    """Loopback unless the container entry sets PLATFORM_BIND_HOST (the edge reaches it over TLS)."""
    return os.environ.get("PLATFORM_BIND_HOST") or "127.0.0.1"


class _NotificationOptions(TypedDict, total=False):
    notification_runtime_enabled: bool


def configured_server(
    origin: str,
    certificate: str,
    private_key: str,
    *,
    provider_runtime: "ProviderRuntimeConfiguration | None" = None,
    workflow_runtime: "WorkflowRuntimeConfiguration | None" = None,
    knowledge_configurations: "tuple[LocalKnowledgeConfiguration, ...]" = (),
    knowledge_profiles: "KnowledgeProfiles | None" = None,
    content_live_runtime: "ContentLiveRuntimeConfiguration | None" = None,
    notification_runtime_enabled: bool = False,
    connection_probe_policy: Path | None = None,
    model_execution_policy: Path | None = None,
    model_usage_approvals: bool = False,
    credential_master_key_file: Path | None = None,
    model_credential_reveal_enabled: bool = False,
    development_platform_access: bool = False,
    business_policy_management_enabled: bool = False,
    business_policy_runtime_enabled: bool = False,
    dsh_artifact: "DshArtifactConfiguration | None" = None,
) -> uvicorn.Server:
    if type(notification_runtime_enabled) is not bool:
        raise ValueError("invalid_notification_runtime_enabled")
    notification_options: _NotificationOptions = (
        {"notification_runtime_enabled": True} if notification_runtime_enabled else {}
    )
    if type(development_platform_access) is not bool:
        raise ValueError("invalid_development_platform_access")
    if development_platform_access and content_live_runtime is not None:
        raise ValueError("content_live_runtime_requires_enforced_access")
    if model_credential_reveal_enabled and credential_master_key_file is None:
        raise ValueError("persistent_credentials_required_for_reveal")
    if dsh_artifact is not None:
        if (
            provider_runtime is not None
            or (
                connection_probe_policy is None
                and model_execution_policy is None
                and not model_usage_approvals
            )
            or (connection_probe_policy is not None and model_execution_policy is not None)
            or (
                model_usage_approvals
                and (connection_probe_policy is not None or model_execution_policy is not None)
            )
        ):
            raise ValueError("dsh_explicit_policy_composition_required")
        from .provider_execution.dsh_transport import DshArtifactConfiguration

        if not isinstance(dsh_artifact, DshArtifactConfiguration):
            raise ValueError("dsh_artifact_configuration_required")
    port = verify_server_tls(origin, certificate, private_key)
    from .main import create_development_app, create_production_app

    # Only explicitly supplied, trusted Python configurations enable background work.
    # Do not discover engine credentials or change the closed CLI environment.
    if development_platform_access:
        application = create_development_app(
            development_platform_access=True,
            model_credentials_enabled=True,
            agent_runtime_management_enabled=True,
            knowledge_configurations=knowledge_configurations,
            knowledge_profiles=knowledge_profiles,
            business_policy_management_enabled=business_policy_management_enabled,
            business_policy_runtime_enabled=business_policy_runtime_enabled,
            provider_runtime=provider_runtime,
            workflow_runtime=workflow_runtime,
            **notification_options,
            model_credential_reveal_enabled=model_credential_reveal_enabled,
        )
    else:
        application = create_production_app(
            content_live_runtime=content_live_runtime,
            model_credentials_enabled=True,
            agent_runtime_management_enabled=True,
            knowledge_configurations=knowledge_configurations,
            knowledge_profiles=knowledge_profiles,
            business_policy_management_enabled=business_policy_management_enabled,
            business_policy_runtime_enabled=business_policy_runtime_enabled,
            provider_runtime=provider_runtime,
            workflow_runtime=workflow_runtime,
            **notification_options,
            model_credential_reveal_enabled=model_credential_reveal_enabled,
        )
    if credential_master_key_file is not None:
        from .model_credentials.encrypted_store import EncryptedCredentialStore
        from .persistence.connection import platform_connection

        dsn = os.environ["PLATFORM_DATABASE_URL"]
        store = EncryptedCredentialStore(dsn, credential_master_key_file)
        with platform_connection(dsn) as connection:
            if connection.execute(
                "SELECT to_regclass('platform_model_credentials.encrypted_material')"
            ).fetchone() == (None,):
                raise ValueError("encrypted_credential_schema_unavailable")
        # Startup selection only; no exported entries or fallback from the memory store.
        application.state.model_credentials.store = store
    if connection_probe_policy is not None and model_execution_policy is not None:
        raise ValueError("connection_probe_exclusive_configuration")
    if model_usage_approvals and (
        connection_probe_policy is not None or model_execution_policy is not None
    ):
        raise ValueError("connection_probe_exclusive_configuration")
    if (
        connection_probe_policy is not None
        or model_execution_policy is not None
        or model_usage_approvals
    ):
        if provider_runtime is not None or "SSLKEYLOGFILE" in os.environ:
            raise ValueError("connection_probe_exclusive_configuration")
        from fastapi import FastAPI

        from .provider_execution.configured_model import ConfiguredModelRuntime
        from .provider_execution.configured_model_file import ModelExecutionPolicyReader
        from .provider_execution.manual_probe import ManualConnectionProbe
        from .provider_execution.probe_policy_file import ConnectionProbePolicyReader
        from .provider_execution.transport import (
            AdmittedHTTPStransport,
            ClaimExecutionTransport,
            ExecutionTransport,
        )

        policy_source: Callable[[UUID], Any]
        if model_usage_approvals:
            from .provider_execution.approval_reader import ModelApprovalReader

            policy_source = ModelApprovalReader(os.environ["PLATFORM_DATABASE_URL"]).read
        else:
            reader: ConnectionProbePolicyReader
            if model_execution_policy is not None:
                reader = ModelExecutionPolicyReader(model_execution_policy)
            else:
                assert connection_probe_policy is not None
                reader = ConnectionProbePolicyReader(connection_probe_policy)
            if reader.read() is None:
                raise ValueError("connection_probe_policy_unavailable")
            file_read = reader.read

            def policy_source(_registry_id: UUID, read: Callable[[], Any] = file_read) -> Any:
                return read()

        selected_transport: ExecutionTransport | ClaimExecutionTransport
        if dsh_artifact is None:
            selected_transport = AdmittedHTTPStransport()
        else:
            from .provider_execution.dsh_transport import DshExecutionTransport

            selected_transport = DshExecutionTransport(dsh_artifact)
        probe = (
            ConfiguredModelRuntime
            if model_execution_policy is not None or model_usage_approvals
            else ManualConnectionProbe
        )(
            os.environ["PLATFORM_DATABASE_URL"],
            application.state.model_credentials,
            application.state.access_application,
            policy_source,
            selected_transport,
        )
        application.state.manual_connection_probe = probe
        previous = application.router.lifespan_context

        @asynccontextmanager
        async def lifespan(app: FastAPI) -> AsyncIterator[None]:
            async with previous(app):
                try:
                    yield
                finally:
                    import asyncio

                    await asyncio.to_thread(probe.close)

        application.router.lifespan_context = lifespan
    return uvicorn.Server(
        uvicorn.Config(
            application,
            host=bind_host(),
            port=port,
            workers=1,
            reload=False,
            proxy_headers=False,
            forwarded_allow_ips="",
            access_log=False,
            log_level="warning",
            ssl_certfile=certificate,
            ssl_keyfile=private_key,
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Explicit local single-process TEST HTTPS server")
    parser.add_argument("--origin", required=True)
    parser.add_argument("--certificate", required=True)
    parser.add_argument("--private-key", required=True)
    args = parser.parse_args()
    try:
        server = configured_server(args.origin, args.certificate, args.private_key)
        server.run()
        return 0 if server.started else 2
    except Exception:
        # Never print connection settings, TLS key paths, request values or tracebacks.
        print("local_credential_server_unavailable")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
