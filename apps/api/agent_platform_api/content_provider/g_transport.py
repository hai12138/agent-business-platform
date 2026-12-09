"""Concrete finite operator provisioning transport; no original rc2 allowlist changes."""

import hmac
import ipaddress
import socket
import ssl
from collections.abc import Callable

from pydantic import SecretStr

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.origins import address_allowed
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireResponse
from agent_platform_api.knowledge_engine.rc2_provisioning import (
    ProvisioningPlan,
    ProvisioningRequest,
)
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2Target, _LocalConnection
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_execution.deadline import NetworkDeadline

from . import codec
from .domain import canonical, sha
from .g_domain import QualificationReceipt, WorkloadIncarnation
from .g_operator import ReviewedOperatorImport, plan_digest
from .g_service import token_digest


def provisioning_target_digest(target: LocalRc2Target, plan: ProvisioningPlan) -> str:
    target.port()
    return sha(
        canonical(
            {
                "target": target.endpoint,
                "plan": plan_digest(plan),
                "profile": target.profile.model_dump(mode="json"),
                "qualification": target.engine_qualification.model_dump(mode="json"),
                "egress": target.egress.model_dump(mode="json"),
            }
        )
    )


class LocalWorkloadProvisioningTransport:
    def __init__(
        self,
        target: LocalRc2Target,
        plan: ProvisioningPlan,
        authority: ReviewedOperatorImport,
        resolve_engine_token: Callable[[Reference], SecretStr],
        *,
        context: ssl.SSLContext | None = None,
    ):
        self.target, self.plan, self.authority = target, plan, authority
        self.resolve_engine_token = resolve_engine_token
        self.context = context or ssl.create_default_context()
        if (
            self.context.verify_mode != ssl.CERT_REQUIRED
            or not self.context.check_hostname
            or self.context.minimum_version < ssl.TLSVersion.TLSv1_2
        ):
            raise KnowledgeEngineError("rc2_destination_denied")

    def _current(self, request: ProvisioningRequest, qualification: Reference) -> float:
        if (
            provisioning_target_digest(self.target, self.plan) not in self.authority.approved
            or qualification != self.target.engine_qualification
        ):
            raise KnowledgeEngineError("rc2_provisioning_unqualified")
        self.authority.current(self.plan, qualification)
        base = f"/api/v1/providers/{self.plan.provider_id}/instances"
        paths = {
            base,
            base + "/" + self.plan.instance_name,
            base + "/" + self.plan.instance_name + "/models",
            "/api/v1/models?type=embedding",
        }
        if (
            not isinstance(request, ProvisioningRequest)
            or type(request.body) is not bytes
            or len(request.body) > 16384
            or not (
                (request.method == "GET" and request.path in paths and not request.body)
                or (
                    request.method == "POST"
                    and request.path == base
                    and 0 < len(request.body) <= 16384
                )
            )
        ):
            raise KnowledgeEngineError("rc2_provisioning_plan_denied")
        if request.method == "POST" or request.path != base:
            self.authority.require_attempt(self.plan, qualification)
        incarnation = self.authority.repository.read(WorkloadIncarnation, self.plan.incarnation_id)
        if request.method == "POST":
            value = codec.decode(request.body, 16384)
            if set(value) != {
                "instance_name",
                "api_key",
                "base_url",
                "region",
                "model_info",
            } or not isinstance(value["api_key"], str):
                raise KnowledgeEngineError("rc2_provisioning_plan_denied")
            token = value.pop("api_key")
            expected = {
                "instance_name": self.plan.instance_name,
                "base_url": self.plan.broker_endpoint,
                "region": "",
                "model_info": [
                    {
                        "model_name": self.plan.wire_model,
                        "model_type": ["embedding"],
                        "max_tokens": self.plan.max_tokens,
                        "extra": {},
                    }
                ],
            }
            if value != expected or not hmac.compare_digest(
                token_digest(SecretStr(token)), incarnation.token_digest
            ):
                raise KnowledgeEngineError("rc2_provisioning_plan_denied")
            del token
        receipt = self.authority.repository.exact(QualificationReceipt, qualification)
        network = self.authority.repository.exact(QualificationReceipt, incarnation.network_proof)
        return min(
            20.0,
            (
                min(receipt.expires_at, network.expires_at, incarnation.expires_at)
                - self.authority.repository.now()
            ).total_seconds(),
        )

    def send(self, request: ProvisioningRequest, qualification: Reference) -> Rc2WireResponse:
        require_standalone_dispatch()
        deadline = NetworkDeadline(self._current(request, qualification))
        connection = None
        try:
            port = self.target.port()
            host = self.target.host()
            rows = deadline.resolve(lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
            addresses = {str(ipaddress.ip_address(r[4][0])) for r in rows}
            if not addresses or any(not address_allowed(host, a) for a in addresses):
                raise KnowledgeEngineError("rc2_destination_denied")
            connection = _LocalConnection(port, sorted(addresses)[0], deadline, self.context, host)
            connection.connect()
            self._current(request, qualification)
            token = self.resolve_engine_token(qualification).get_secret_value()
            if not token or len(token) > 8192 or any(not 33 <= ord(c) <= 126 for c in token):
                raise KnowledgeEngineError("rc2_credential_unavailable")
            self._current(request, qualification)
            deadline.remaining()
            connection.request(
                request.method,
                request.path,
                body=request.body or None,
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                },
            )
            del token
            response = connection.getresponse()
            raw = response.read(1048577)
            deadline.remaining()
            if response.status != 200 or len(raw) > 1048576:
                raise KnowledgeEngineError("rc2_provisioning_outcome_unknown")
            self._current(request, qualification)
            return Rc2WireResponse(200, raw)
        except Exception:
            raise KnowledgeEngineError("rc2_provisioning_outcome_unknown") from None
        finally:
            if connection is not None:
                connection.close()
            deadline.close()
