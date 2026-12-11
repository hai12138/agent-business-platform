"""Deleting a model: the credential is revoked and its encrypted material destroyed.

The registry row stays as a deleted tombstone, so ledgers and audit still resolve the name."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.events.context import event_context
from agent_platform_api.model_credentials.domain import RevokeCredential
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.persistence.connection import platform_connection

from .domain import MetadataError, MetadataRecord
from .service import ModelGovernanceService

SECRETS_DIR = Path("/run/abp/secrets")
DEFAULT_REASON = "删除模型"

_AGENT_REFERENCES = """
WITH via_policy AS (
    SELECT DISTINCT policy_id::text AS id FROM platform_model_governance.policy_model_reference
    WHERE model_id=%(model)s
)
SELECT 'model_delete_in_use_agent' WHERE EXISTS (
    SELECT 1 FROM platform_agent.agents a
    WHERE a.payload#>>'{configuration,model,resource_id}'=%(text)s
       OR a.payload#>>'{configuration,model_policy,resource_id}' IN (SELECT id FROM via_policy)
) OR EXISTS (
    SELECT 1 FROM platform_agent.versions v
    JOIN platform_agent.runtime_configurations c ON c.agent_version_id=v.id
    WHERE v.payload#>>'{configuration,model,resource_id}'=%(text)s
       OR v.payload#>>'{configuration,model_policy,resource_id}' IN (SELECT id FROM via_policy)
)
"""


class DeleteModel(Definition):
    expected_revision: int = Field(ge=1, strict=True)
    reason: str | None = Field(default=None, max_length=500)


class ModelDeletionService:
    def __init__(
        self,
        metadata: ModelGovernanceService,
        credentials: ModelCredentialService,
        secrets_dir: Path = SECRETS_DIR,
    ) -> None:
        self.metadata, self.credentials, self.secrets_dir = metadata, credentials, secrets_dir

    def _knowledge_embedding(self) -> str | None:
        marker = self.secrets_dir / "content" / "enabled.json"
        try:
            return str(json.loads(marker.read_text()).get("model_id", "")) or None
        except (OSError, ValueError, AttributeError):
            return None

    def _refusal(self, identity: UUID) -> str | None:
        if self._knowledge_embedding() == str(identity):
            return "model_delete_knowledge_embedding"
        with platform_connection(self.metadata.repository.dsn) as connection:
            if connection.execute(
                "SELECT 1 FROM platform_model_governance.purpose_default WHERE registry_id=%s",
                (identity,),
            ).fetchone():
                return "model_delete_purpose_default"
            row = connection.execute(
                _AGENT_REFERENCES, {"model": identity, "text": str(identity)}
            ).fetchone()
        return str(row[0]) if row else None

    def delete(
        self, identity: UUID, body: DeleteModel, subject: Subject, trace: UUID
    ) -> MetadataRecord:
        reason = (body.reason or "").strip() or DEFAULT_REASON
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.metadata.repository.transaction(),
        ):
            current = self.metadata.repository.get("registry", identity)
            self.metadata.require(
                subject, "registry", "disable", identity, current.configuration.environment, trace
            )
            if current.revision != body.expected_revision:
                raise MetadataError("metadata_revision_conflict")
            refusal = self._refusal(identity)
            if refusal:
                raise MetadataError(refusal)
            revision = current.revision
            binding = self.credentials.repository.credential(identity)
            if binding is not None and not binding.revoked:
                self.credentials.revoke(
                    identity,
                    RevokeCredential(
                        expected_revision=revision,
                        generation=binding.generation,
                        reason=reason,
                        idempotency_key=uuid4(),
                    ),
                    subject,
                    trace,
                )
                revision += 1
            with platform_connection(self.metadata.repository.dsn) as connection:
                connection.execute(
                    "DELETE FROM platform_model_credentials.encrypted_material "
                    "WHERE registry_id=%s",
                    (identity,),
                )
            return self.metadata.repository.save(
                "registry",
                current.configuration,
                subject.id,
                trace,
                reason,
                identity=identity,
                expected=revision,
                delete=True,
            )
