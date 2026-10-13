from collections.abc import Callable
from typing import Literal, Protocol, runtime_checkable

from pydantic import JsonValue, SecretStr

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.provider_http import ProviderHttpClient, ProviderUsageResult

from .deadline import NetworkDeadline
from .destination import PinnedHTTPSConnection, resolve_destination
from .domain import ExecutionError, ProviderAdmission, ProviderClaim
from .observer import ProviderStage, exception_class, observe_failure


class ExecutionTransport(Protocol):
    @property
    def evidence_kind(self) -> Literal["real_provider", "synthetic_transport"]: ...

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult: ...


@runtime_checkable
class ClaimExecutionTransport(Protocol):
    """A transport receiving the platform's already-reserved execution identity.

    The claim owns purpose and identity; neither comes from model input. Legacy
    transports remain unchanged, and production composition is not selected here.
    """

    @property
    def evidence_kind(self) -> Literal["real_provider", "synthetic_transport"]: ...

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult: ...


class AdmittedHTTPStransport:
    """Explicitly composed only after actual operator/provider protocol qualification."""

    evidence_kind: Literal["real_provider"] = "real_provider"

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        if admission.configuration.protocol != "deepseek-chat/1":
            raise ExecutionError("provider_protocol_unqualified")
        deadline = NetworkDeadline(admission.configuration.timeout_seconds)

        def credential(reference: ResourceReference) -> SecretStr:
            if reference != admission.configuration.evidence.credential_reference:
                raise ExecutionError("provider_credential_mismatch")
            return resolve()

        def connection(request_host: str, request_port: int, timeout: int) -> PinnedHTTPSConnection:
            if (request_host, request_port) != (host, port):
                raise ExecutionError("provider_destination_denied")
            return PinnedHTTPSConnection(host, port, address, deadline)

        try:
            host, port, address = resolve_destination(admission, deadline)
            return ProviderHttpClient(
                admission.configuration, credential, connection_factory=connection
            ).generate_with_usage(
                evidence=admission.configuration.evidence,
                context_kind=admission.configuration.allowed_context,
                context=context,
                cancelled=cancelled,
                network_deadline=deadline,
            )
        except Exception as error:
            observe_failure(
                ProviderStage.DISPATCH_FAILED, exception_class(ProviderStage.DISPATCH_FAILED, error)
            )
            raise
        finally:
            deadline.close()
