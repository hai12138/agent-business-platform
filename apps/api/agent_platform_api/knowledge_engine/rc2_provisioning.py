"""Finite selected-rc2 operator provisioning; no discovery, retries or admission.

The trusted authority must reserve the create attempt durably before returning from
reserve_create. A timeout is unknown: use readback, never call create again. Detail
responses contain the new workload credential; compare in memory and never retain,
log or hash their body. This adapter does not accept supplier credentials.
"""

import hmac
import json
import re
from dataclasses import dataclass, field
from typing import Literal, Protocol
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import SecretStr

from agent_platform_api.content.configuration import ExactConfigurationReference

from .domain import KnowledgeEngineError
from .origins import host_allowed
from .rc2_codec import Rc2WireResponse, _data, _id

PROVIDER = "OpenAI-API-Compatible"
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}")
_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")


@dataclass(frozen=True)
class ProvisioningPlan:
    incarnation_id: UUID
    tenant_id: str
    provider_id: str
    wire_model: str
    broker_endpoint: str
    max_tokens: int

    @property
    def instance_name(self) -> str:
        return "workload-" + self.incarnation_id.hex

    def validate(self) -> None:
        _id(self.tenant_id)
        _id(self.provider_id)
        try:
            target = urlsplit(self.broker_endpoint)
            valid_endpoint = (
                target.scheme == "https"
                and host_allowed(target.hostname)
                and target.port is not None
                and 1 <= target.port <= 65535
                and self.broker_endpoint == f"https://{target.hostname}:{target.port}/v1"
            )
        except (TypeError, ValueError):
            valid_endpoint = False
        if (
            not isinstance(self.incarnation_id, UUID)
            or not isinstance(self.wire_model, str)
            or _MODEL.fullmatch(self.wire_model) is None
            or not valid_endpoint
            or type(self.max_tokens) is not int
            or not 512 <= self.max_tokens <= 1_000_000
        ):
            raise KnowledgeEngineError("rc2_provisioning_plan_denied")


@dataclass(frozen=True)
class ProvisioningRequest:
    """Ephemeral wire bytes. Intentionally has no body digest or serialization helper."""

    method: Literal["GET", "POST"]
    path: str
    body: bytes = field(default=b"", repr=False)


@dataclass(frozen=True)
class ProvisionedModel:
    """Observed public mapping, never a qualification or a budget."""

    incarnation_id: UUID
    tenant_id: str
    provider_id: str
    provider_instance_id: str
    instance_name: str
    dataset_tenant_model_ref: str
    wire_model: str
    broker_endpoint: str
    max_tokens: int


class ProvisioningAuthority(Protocol):
    def current(
        self, plan: ProvisioningPlan, qualification: ExactConfigurationReference
    ) -> None: ...

    def reserve_create(
        self, plan: ProvisioningPlan, qualification: ExactConfigurationReference
    ) -> None:
        """Atomically reserve this exact new incarnation once; reject any prior attempt."""
        ...

    def require_attempt(
        self, plan: ProvisioningPlan, qualification: ExactConfigurationReference
    ) -> None:
        """Require the exact durable create attempt before any secret-bearing readback."""
        ...


class ProvisioningTransport(Protocol):
    def send(
        self, request: ProvisioningRequest, qualification: ExactConfigurationReference
    ) -> Rc2WireResponse:
        """Bounded qualified local HTTPS, no redirects/proxy/retry/body logging."""
        ...


def _credential(value: SecretStr) -> str:
    if not isinstance(value, SecretStr) or _TOKEN.fullmatch(value.get_secret_value()) is None:
        raise KnowledgeEngineError("rc2_workload_credential_denied")
    return value.get_secret_value()


def _rows(response: Rc2WireResponse) -> list[dict[str, object]]:
    data = _data(response)
    if (
        not isinstance(data, list)
        or len(data) > 1000
        or any(not isinstance(row, dict) for row in data)
    ):
        raise KnowledgeEngineError("rc2_provisioning_readback_denied")
    return data


class Rc2ProvisioningAdapter:
    """Only explicit new-instance create and its public readback; closed by default."""

    def __init__(
        self,
        transport: ProvisioningTransport,
        authority: ProvisioningAuthority | None = None,
    ) -> None:
        self.transport, self.authority = transport, authority

    def _current(
        self, plan: ProvisioningPlan, qualification: ExactConfigurationReference | None
    ) -> ExactConfigurationReference:
        plan.validate()
        if qualification is None or self.authority is None:
            raise KnowledgeEngineError("rc2_provisioning_unqualified")
        qualification = ExactConfigurationReference.model_validate(qualification.model_dump())
        self.authority.current(plan, qualification)
        return qualification

    def _send(
        self,
        plan: ProvisioningPlan,
        qualification: ExactConfigurationReference,
        request: ProvisioningRequest,
    ) -> Rc2WireResponse:
        self._current(plan, qualification)
        try:
            response = self.transport.send(request, qualification)
        except Exception:
            raise KnowledgeEngineError("rc2_provisioning_outcome_unknown") from None
        self._current(plan, qualification)
        return response

    def create(
        self,
        plan: ProvisioningPlan,
        credential: SecretStr,
        qualification: ExactConfigurationReference | None = None,
    ) -> ProvisionedModel:
        qualification = self._current(plan, qualification)
        token = _credential(credential)
        base = f"/api/v1/providers/{plan.provider_id}/instances"
        # This list contains no Keys. Never inspect the detail of a pre-existing instance.
        rows = _rows(self._send(plan, qualification, ProvisioningRequest("GET", base)))
        for row in rows:
            if (
                set(row) != {"id", "instance_name", "provider_id", "region", "status"}
                or row["provider_id"] != plan.provider_id
                or row["instance_name"] == plan.instance_name
            ):
                raise KnowledgeEngineError("rc2_instance_not_fresh")
        assert self.authority is not None
        self.authority.reserve_create(plan, qualification)
        body = json.dumps(
            {
                "instance_name": plan.instance_name,
                "api_key": token,
                "base_url": plan.broker_endpoint,
                "region": "",
                "model_info": [
                    {
                        "model_name": plan.wire_model,
                        "model_type": ["embedding"],
                        "max_tokens": plan.max_tokens,
                        "extra": {},
                    }
                ],
            },
            separators=(",", ":"),
        ).encode()
        del token
        result = self._send(plan, qualification, ProvisioningRequest("POST", base, body))
        del body
        if _data(result) is not None:
            raise KnowledgeEngineError("rc2_provisioning_ack_unverified")
        return self.readback(plan, credential, qualification)

    def readback(
        self,
        plan: ProvisioningPlan,
        credential: SecretStr,
        qualification: ExactConfigurationReference | None = None,
    ) -> ProvisionedModel:
        qualification = self._current(plan, qualification)
        token = _credential(credential)
        assert self.authority is not None
        self.authority.require_attempt(plan, qualification)
        base = f"/api/v1/providers/{plan.provider_id}/instances/{plan.instance_name}"
        detail = _data(self._send(plan, qualification, ProvisioningRequest("GET", base)))
        if not isinstance(detail, dict) or set(detail) != {
            "id",
            "instance_name",
            "provider_id",
            "region",
            "base_url",
            "api_key",
            "status",
        }:
            raise KnowledgeEngineError("rc2_provisioning_readback_denied")
        observed_token = detail.pop("api_key")
        if not isinstance(observed_token, str) or not hmac.compare_digest(
            observed_token.encode(), token.encode()
        ):
            raise KnowledgeEngineError("rc2_workload_credential_mismatch")
        del observed_token
        if (
            detail["instance_name"] != plan.instance_name
            or detail["provider_id"] != plan.provider_id
            or detail["base_url"] != plan.broker_endpoint
            or detail["region"] != ""
            or detail["status"] != "active"
        ):
            raise KnowledgeEngineError("rc2_instance_mapping_mismatch")
        instance_id = _id(detail["id"])
        models = _rows(
            self._send(plan, qualification, ProvisioningRequest("GET", base + "/models"))
        )
        expected = {
            "name": plan.wire_model,
            "model_type": ["embedding"],
            "max_tokens": plan.max_tokens,
            "status": "active",
            "verify": "unknown",
            "features": [],
            "extra": {"max_tokens": plan.max_tokens},
        }
        if len(models) != 1 or models[0] != expected or type(models[0]["max_tokens"]) is not int:
            raise KnowledgeEngineError("rc2_model_configuration_mismatch")
        # Unlike instance/models, this endpoint exposes the immutable tenant model ID.
        # The upstream GET can repair old model_type=0 rows; this is operator scope.
        rows = _rows(
            self._send(
                plan, qualification, ProvisioningRequest("GET", "/api/v1/models?type=embedding")
            )
        )
        keys = {
            "model_id",
            "tenant_id",
            "tenant_name",
            "model_type",
            "name",
            "provider_id",
            "provider_name",
            "instance_id",
            "instance_name",
            "rank",
        }
        matches = [row for row in rows if row.get("instance_id") == instance_id]
        if len(matches) != 1:
            raise KnowledgeEngineError("rc2_tenant_model_ambiguous")
        row = matches[0]
        if (
            set(row) != keys
            or row["tenant_id"] != plan.tenant_id
            or row["provider_id"] != plan.provider_id
            or row["provider_name"] != PROVIDER
            or row["instance_name"] != plan.instance_name
            or row["name"] != plan.wire_model
            or row["model_type"] != ["embedding"]
        ):
            raise KnowledgeEngineError("rc2_tenant_model_mismatch")
        model_id = _id(row["model_id"])
        if any(token in value for value in (instance_id, model_id)):
            raise KnowledgeEngineError("rc2_provisioning_readback_denied")
        del token
        self._current(plan, qualification)
        return ProvisionedModel(
            plan.incarnation_id,
            plan.tenant_id,
            plan.provider_id,
            instance_id,
            plan.instance_name,
            model_id,
            plan.wire_model,
            plan.broker_endpoint,
            plan.max_tokens,
        )
