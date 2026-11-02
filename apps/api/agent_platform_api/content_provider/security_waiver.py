"""Explicit retained TEST security acceptance; never substitutes functional or spend facts."""

from datetime import timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference

from .domain import BrokerError, Hash, Value

SecurityCheck = Literal[
    "no_unresolved_security_gate",
    "engine_only_broker",
    "no_secret_or_input_logs",
    "incarnation_isolated",
]


class TestSecurityWaiver(Value):
    schema_version: Literal["content-test-security-waiver/1"] = "content-test-security-waiver/1"
    environment: Literal["TEST"] = "TEST"
    disposition: Literal["accepted_test_only"] = "accepted_test_only"
    finding_status: Literal["OPEN"] = "OPEN"
    open_findings: int = Field(strict=True, ge=1, le=10000)
    decision_digest: Hash
    scan_digest: Hash
    accepted_by: UUID
    engine_instance: UUID
    engine_artifact: Reference
    actor_id: UUID
    asset_id: UUID
    generation_id: UUID
    source_digest: Hash
    configuration_digest: Hash
    waived_checks: tuple[SecurityCheck, ...] = Field(min_length=1, max_length=4)
    issued_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def explicit_acceptance(self) -> Self:
        if (
            "no_unresolved_security_gate" not in self.waived_checks
            or len(set(self.waived_checks)) != len(self.waived_checks)
            or self.decision_digest == self.scan_digest
            or not timedelta(0) < self.expires_at - self.issued_at <= timedelta(hours=24)
        ):
            raise ValueError("invalid_test_security_waiver")
        return self

    def require_scope(
        self,
        *,
        actor_id: UUID,
        asset_id: UUID,
        generation_id: UUID,
        source_digest: str,
        configuration_digest: str,
        engine_instance: UUID,
        engine_artifact: Reference,
    ) -> None:
        expected = (
            actor_id,
            asset_id,
            generation_id,
            source_digest,
            configuration_digest,
            engine_instance,
            engine_artifact,
        )
        actual = (
            self.actor_id,
            self.asset_id,
            self.generation_id,
            self.source_digest,
            self.configuration_digest,
            self.engine_instance,
            self.engine_artifact,
        )
        if actual != expected:
            raise BrokerError("content_provider_denied")
