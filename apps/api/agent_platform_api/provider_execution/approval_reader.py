"""Registry-scoped ModelExecutionPolicy source backed by page approvals (3b-3a).

Returns the same policy shape the retired operator file produced, so offer
hashing, admission building and expiry gates are unchanged. An approval
revision change alters the derived policy and revokes in-flight eligibility.
"""

import logging
from datetime import UTC, datetime
from math import ceil
from uuid import NAMESPACE_URL, UUID, uuid5

from psycopg.rows import dict_row
from pydantic import ValidationError

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.provider_boundary import (
    DeepSeekChatOptions,
    OpenAICompatibleOptions,
)

from . import approval_issue
from .configured_model import ModelExecutionPolicy
from .readiness import approval_protocol

logger = logging.getLogger(__name__)


def _reference(kind: str, registry_id: UUID, revision: int) -> ResourceReference:
    return ResourceReference(
        resource_id=uuid5(NAMESPACE_URL, f"model-approval/{registry_id}/{kind}"),
        version=str(revision),
    )


class ModelApprovalReader:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    def read(self, registry_id: UUID) -> ModelExecutionPolicy | None:
        approval_issue.clear(registry_id)
        try:
            return self._read(registry_id)
        except ValidationError as error:
            # Never a silent "no approval": readiness reports which kind of content is unsupported.
            field = error.errors()[0]["loc"][-1] if error.errors() else "configuration"
            code = approval_issue.code_for(field)
            approval_issue.note(registry_id, code)
            logger.warning("model_approval_unusable code=%s field=%s", code, field)
            return None

    def _read(self, registry_id: UUID) -> ModelExecutionPolicy | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT a.*, r.revision AS live_revision, r.disabled,"
                " v.configuration, g.expires_at AS credential_expires_at"
                " FROM platform_provider_execution.model_approval a"
                " JOIN platform_model_governance.registry r ON r.id=a.registry_id"
                " JOIN platform_model_governance.registry_revision v"
                " ON v.aggregate_id=r.id AND v.revision=r.revision"
                " JOIN platform_model_credentials.owner o ON o.registry_id=r.id"
                " JOIN platform_model_credentials.binding_revision b"
                " ON b.registry_id=o.registry_id"
                " AND b.registry_revision=o.current_revision"
                " JOIN platform_model_credentials.generation g"
                " ON g.registry_id=b.registry_id AND g.generation=b.generation"
                " WHERE a.registry_id=%s AND b.registry_revision=r.revision"
                " AND to_jsonb(r)->>'deleted_at' IS NULL"
                " AND NOT b.revoked",
                (registry_id,),
            ).fetchone()
        if row is None:
            return None
        now = datetime.now(UTC)
        if (
            row["revoked"]
            or int(row["registry_revision"]) != int(row["live_revision"])
            or row["disabled"]
            or row["valid_until"] <= now
            or (row["credential_expires_at"] is not None and row["credential_expires_at"] <= now)
        ):
            return None
        try:
            config = ModelConfiguration.model_validate(row["configuration"])
        except ValueError:
            approval_issue.note(registry_id, approval_issue.code_for("configuration"))
            logger.warning("model_approval_unusable code=model_configuration_unsupported")
            return None
        if config.environment != "TEST" or approval_protocol(config) != row["protocol"]:
            return None
        revision = int(row["revision"])
        price_reference = ResourceReference.model_validate(row["price_reference"])
        # The model's own maximum applies; no stored or default output cap is sent.
        chat_tokens = None
        input_price = int(row["input_minor_units_per_million"])
        output_price = (
            int(row["output_minor_units_per_million"])
            if row["output_minor_units_per_million"] is not None
            else 0
        )
        worst_case = ceil((65536 * input_price + (chat_tokens or 0) * output_price) / 1_000_000)
        max_cost = max(500, worst_case)
        deepseek = openai = embedding = None
        if row["protocol"] == "deepseek-chat/1":
            deepseek = DeepSeekChatOptions(
                model=config.model_id,
                max_tokens=chat_tokens,
                input_minor_units_per_million=input_price,
                output_minor_units_per_million=int(row["output_minor_units_per_million"]),
                price_reference=price_reference,
                price_valid_until=row["valid_until"],
            )
        elif row["protocol"] == "openai-compatible/1":
            if config.type not in ("Chat", "Vision", "Embedding", "Reranker"):
                return None
            # A Vision model is called like a Chat model: its admission carries Chat options.
            wire_type = "Chat" if config.type == "Vision" else config.type
            openai = OpenAICompatibleOptions(
                model_type=wire_type,
                model=config.model_id,
                max_tokens=chat_tokens if wire_type == "Chat" else None,
                input_minor_units_per_million=input_price,
                output_minor_units_per_million=(
                    int(row["output_minor_units_per_million"]) if wire_type == "Chat" else None
                ),
                price_reference=price_reference,
                price_valid_until=row["valid_until"],
                json_mode=True,
                reasoning=config.reasoning if config.type == "Chat" else None,
                dimensions=config.embedding_dimensions if wire_type == "Embedding" else None,
                allow_plaintext_public_http=config.allow_plaintext_public_http,
            )
        else:
            return None
        return ModelExecutionPolicy(
            id=uuid5(NAMESPACE_URL, f"model-execution-policy/{registry_id}"),
            provider_name=config.provider,
            protocol=row["protocol"],
            endpoint=row["endpoint"],
            provider=_reference("provider", registry_id, revision),
            destination=ResourceReference(
                resource_id=UUID(str(row["destination_id"])), version=str(revision)
            ),
            budget=_reference("budget", registry_id, revision),
            currency=row["currency"],
            max_cost_minor_units=max_cost,
            total_minor_units=max_cost * 40,
            attempt_limit=100,
            deepseek=deepseek,
            openai_compatible=openai,
            embedding=embedding,
            allowed_addresses=tuple(row["allowed_addresses"]),
            expires_at=row["valid_until"],
            approved_by=str(row["approved_by"]),
            approval_reference=f"model-usage-approval/{registry_id}@{revision}",
            purpose="configured_model_execution",
            registry_id=registry_id,
            execution_approval_reference=(f"model-usage-approval/{registry_id}@{revision}"),
            allow_analyst="business_analysis" in row["purposes"],
            allow_agent="agent" in row["purposes"],
            analyst_budget_mode="meter_only",
        )
