# ruff: noqa: E501, F841
"""Current TEST's explicit graph configuration; public local files, no startup admission.

This private launcher companion consumes reviewed nonsecret configuration. Constructing refs
does not qualify them: the production issuer re-reads retained current authority before I/O.
The existing engine API credential is read only at the already authorized transport boundary.
"""

from __future__ import annotations

import hashlib
import json
import ssl
from pathlib import Path
from uuid import UUID

from pydantic import SecretStr

from agent_platform_api.content.configuration import (
    ExactConfigurationReference,
    LocalKnowledgeCatalog,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.live_domain import LiveQualification, Rc2Descriptor
from agent_platform_api.content.live_network_runner import ContentLocalNetwork
from agent_platform_api.content.live_runtime import ContentLiveRuntimeConfiguration
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisioningPlan
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2Target


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("rc2_current_duplicate_field")
        result[name] = value
    return result


def _engine_token(token_file: Path) -> SecretStr:
    # Never log, return in metadata, hash, or put this value in an environment/argv.
    try:
        with token_file.open("rb") as stream:
            value = stream.read(8193)
        if not value or len(value) > 8192:
            raise ValueError
        token = value.decode("ascii").strip()
        if not token or any(not 33 <= ord(char) <= 126 for char in token):
            raise ValueError
        return SecretStr(token)
    except Exception:
        raise KnowledgeEngineError("rc2_credential_unavailable") from None


def configurations(
    facts_path: Path,
    expected_sha256: str,
    certificate: Path,
    private_key: Path,
    *,
    ca_bundle: Path,
    engine_token_file: Path,
    engine_origin: str,
    broker_origin: str,
    normal_facts_path: Path,
    normal_facts_sha256: str,
) -> tuple[ContentLiveRuntimeConfiguration, ContentLocalNetwork, LocalKnowledgeCatalog]:
    """No engine token, repository, provider, listener or subprocess is touched here.

    Every location comes from the runtime profile; the logic is the reviewed launcher companion's."""
    ENGINE_ORIGIN, BROKER_ORIGIN = engine_origin, broker_origin

    def _engine_token_value() -> SecretStr:
        return _engine_token(engine_token_file)

    with facts_path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536 or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("rc2_current_facts_changed")
    value = json.loads(raw, object_pairs_hook=_object)
    if (
        not isinstance(value, dict)
        or set(value)
        != {
            "schema",
            "descriptor",
            "configuration",
            "engine_qualification",
            "egress",
            "provisioning",
        }
        or value["schema"] != "rc2-current-formal/1"
    ):
        raise ValueError("rc2_current_facts_invalid")
    descriptor = Rc2Descriptor.model_validate(value["descriptor"])
    qualification = ExactConfigurationReference.model_validate(value["engine_qualification"])
    egress = ExactConfigurationReference.model_validate(value["egress"])
    configuration = LocalKnowledgeConfiguration.model_validate(value["configuration"])
    if (
        configuration.environment != "TEST"
        or configuration.engine != descriptor.reference()
        or configuration.egress != egress
    ):
        raise ValueError("rc2_current_catalog_mismatch")
    provision = value["provisioning"]
    if not isinstance(provision, dict) or set(provision) != {
        "incarnation_id",
        "tenant_id",
        "provider_id",
        "wire_model",
        "broker_endpoint",
        "max_tokens",
    }:
        raise ValueError("rc2_current_plan_invalid")
    plan = ProvisioningPlan(
        incarnation_id=UUID(provision["incarnation_id"]),
        tenant_id=provision["tenant_id"],
        provider_id=provision["provider_id"],
        wire_model=provision["wire_model"],
        broker_endpoint=provision["broker_endpoint"],
        max_tokens=provision["max_tokens"],
    )
    plan.validate()
    if plan.broker_endpoint != BROKER_ORIGIN + "/v1":
        raise ValueError("rc2_current_plan_invalid")
    target = LocalRc2Target(ENGINE_ORIGIN, descriptor.reference(), qualification, egress)
    target.port()
    context = ssl.create_default_context(cafile=str(ca_bundle))
    context.minimum_version = ssl.TLSVersion.TLSv1_2

    def resolve(material: LiveQualification) -> SecretStr:
        if (
            not isinstance(material, LiveQualification)
            or material.material.profile != descriptor
            or material.material.engine_qualification != qualification
        ):
            raise KnowledgeEngineError("rc2_credential_unavailable")
        return _engine_token_value()

    from agent_platform_api.content.execution_authority import InstalledKnowledgeExecution
    from agent_platform_api.content.execution_runtime import NormalKnowledgeRuntimeConfiguration

    normal_raw = normal_facts_path.read_bytes()
    if hashlib.sha256(normal_raw).hexdigest() != normal_facts_sha256:
        raise ValueError("normal_knowledge_facts_changed")
    normal_facts = json.loads(normal_raw, object_pairs_hook=_object)
    installed = InstalledKnowledgeExecution.model_validate(normal_facts["installed"])
    if (installed.engine, installed.processing, installed.model.model, installed.engine_egress) != (
        configuration.engine,
        configuration.processing,
        configuration.embedding,
        configuration.egress,
    ):
        raise ValueError("normal_knowledge_catalog_changed")
    if (
        normal_facts["existing_catalog_sha256"] != expected_sha256
        or normal_facts["engine_endpoint"] != ENGINE_ORIGIN
    ):
        raise ValueError("normal_knowledge_origin_changed")
    normal_plan = dict(normal_facts["provisioning"])
    normal_plan["incarnation_id"] = UUID(normal_plan["incarnation_id"])
    plan = ProvisioningPlan(**normal_plan)
    plan.validate()
    if plan.broker_endpoint != BROKER_ORIGIN + "/v1" or plan.wire_model != installed.wire_model:
        raise ValueError("normal_knowledge_provisioning_changed")
    normal = NormalKnowledgeRuntimeConfiguration(
        installed, normal_facts["broker_token_sha256"], ENGINE_ORIGIN, _engine_token_value, context
    )

    return (
        ContentLiveRuntimeConfiguration((descriptor,), target, resolve, context, normal=normal),
        ContentLocalNetwork(
            ENGINE_ORIGIN, BROKER_ORIGIN, certificate, private_key, plan, allow_normal_readback=True
        ),
        LocalKnowledgeCatalog((configuration,)),
    )
