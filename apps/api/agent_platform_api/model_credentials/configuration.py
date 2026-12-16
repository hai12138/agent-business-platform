"""Atomic form save; never calls a supplier or grants execution eligibility."""

from uuid import UUID, uuid4

from pydantic import ConfigDict, Field, SecretStr, field_validator, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_approvals.domain import ModelPricing
from agent_platform_api.model_governance.domain import (
    MetadataRecord,
    ModelCallSettings,
    ModelConfiguration,
)
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.provider_execution.location import location_for_save

from .domain import CredentialError, ProvisionCredential
from .service import ModelCredentialService


class SaveConfiguration(Definition):
    model_config = ConfigDict(hide_input_in_errors=True)
    configuration: ModelConfiguration
    idempotency_key: UUID = Field(default_factory=uuid4)
    expected_revision: int | None = Field(default=None, strict=True, ge=1)
    secret: SecretStr | None = Field(default=None, repr=False, exclude=True)
    pricing: ModelPricing | None = None

    @field_validator("secret")
    @classmethod
    def optional_secret(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or value.get_secret_value() == "":
            return None
        return ProvisionCredential.bounded_secret(value)

    @model_validator(mode="after")
    def secret_is_not_metadata(self) -> "SaveConfiguration":
        if self.secret and self.secret.get_secret_value() in self.configuration.model_dump_json():
            raise ValueError("credential_invalid_secret")
        return self


class ModelConfigurationService:
    def __init__(self, metadata: ModelGovernanceService, credentials: ModelCredentialService):
        self.metadata, self.credentials = metadata, credentials

    def save(
        self, identity: UUID | None, command: SaveConfiguration, actor: Subject, trace: UUID
    ) -> MetadataRecord:
        credentials = self.credentials
        with credentials.repository.transaction():
            digest = snapshot_hash(
                {
                    "registry_id": str(identity) if identity else None,
                    "expected_revision": command.expected_revision,
                    "configuration": command.configuration.model_dump(mode="json"),
                }
            )
            with platform_connection(self.metadata.repository.dsn) as connection:
                if connection.execute(
                    "SELECT to_regclass('platform_provider_execution.configuration_command')"
                ).fetchone() == (None,):
                    raise CredentialError("model_configuration_unconfigured")
                receipt = connection.execute(
                    "SELECT registry_id,registry_revision,request_digest,secret_supplied "
                    "FROM platform_provider_execution.configuration_command "
                    "WHERE actor_id=%s AND idempotency_key=%s",
                    (actor.id, command.idempotency_key),
                ).fetchone()
            if receipt is not None:
                if receipt[2] != digest or receipt[3] != (command.secret is not None):
                    raise CredentialError("credential_idempotency_conflict")
                saved = self.metadata.get("registry", receipt[0], actor, trace)
                self.metadata.require(
                    actor,
                    "registry",
                    "update" if identity else "create",
                    identity,
                    saved.configuration.environment,
                    trace,
                )
                if saved.revision != receipt[1]:
                    raise CredentialError("credential_revision_conflict")
                if command.secret is not None:
                    prior_binding = credentials.repository.credential(saved.id)
                    custodian = prior_binding.owner_id if prior_binding else actor.id
                    old = credentials.repository.command(custodian, command.idempotency_key)
                    if old is None:
                        raise CredentialError("credential_commit_unknown")
                    request = ProvisionCredential(
                        expected_revision=old.expected_revision,
                        secret=command.secret,
                        reason="Model configuration credential",
                        idempotency_key=command.idempotency_key,
                    )
                    credentials.provision(saved.id, request, actor, trace)
                return saved
            previous = None
            retained = None
            expires = None
            config = command.configuration
            config = config.model_copy(
                update={
                    "location": location_for_save(
                        config.endpoint,
                        config.provider,
                        config.location,
                        config.allow_plaintext_public_http,
                    )
                }
            )
            if identity is not None:
                previous = self.metadata.get("registry", identity, actor, trace)
                assert isinstance(previous.configuration, ModelConfiguration)
                if config.call_settings is None:
                    config = config.model_copy(
                        update={
                            "call_settings": previous.configuration.call_settings
                            or ModelCallSettings()
                        }
                    )
                if previous.revision != command.expected_revision:
                    raise CredentialError("credential_revision_conflict")
                credentials.store.reject_secret_in_text(identity, config.model_dump_json())
                binding = credentials.repository.credential(identity)
                if binding is not None:
                    credentials._require(actor, identity, binding.owner_id, trace, operation="read")
                    # A blank field never clears or transfers a credential to another host/provider.
                    config = config.model_copy(
                        update={"credential_reference": previous.configuration.credential_reference}
                    )
                    if (
                        command.secret is None
                        and config != previous.configuration
                        and not previous.disabled
                        and (config.provider, config.endpoint)
                        == (binding.provider, binding.endpoint)
                        and credentials._state(previous, binding).status == "available"
                    ):
                        credentials._require(
                            actor, identity, binding.owner_id, trace, operation="provision"
                        )
                        retained = credentials.store.resolve(binding)
                        expires = binding.expires_at
            elif command.expected_revision is not None:
                raise CredentialError("credential_revision_conflict")
            if config.call_settings is None:
                config = config.model_copy(
                    update={
                        "call_settings": (
                            previous.configuration.call_settings
                            if previous is not None
                            and isinstance(previous.configuration, ModelConfiguration)
                            and previous.configuration.call_settings is not None
                            else ModelCallSettings()
                        )
                    }
                )
            if previous is not None and config == previous.configuration:
                # No revision churn, credential detachment or test invalidation for a no-op save.
                self.metadata.require(
                    actor, "registry", "update", identity, config.environment, trace
                )
                result = previous
            else:
                result = self.metadata.save(
                    config,
                    "Model configuration saved",
                    actor,
                    trace,
                    identity,
                    command.expected_revision,
                )
            secret = command.secret or retained
            if secret is not None:
                credentials.provision(
                    result.id,
                    ProvisionCredential(
                        expected_revision=result.revision,
                        secret=secret,
                        reason="Model configuration credential",
                        idempotency_key=command.idempotency_key,
                    ),
                    actor,
                    trace,
                    retained_expiry=expires,
                )
                result = self.metadata.get("registry", result.id, actor, trace)
            with platform_connection(self.metadata.repository.dsn) as connection:
                connection.execute(
                    "INSERT INTO platform_provider_execution.configuration_command "
                    "(actor_id,idempotency_key,registry_id,registry_revision,expected_revision,"
                    "request_digest,secret_supplied,trace_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        actor.id,
                        command.idempotency_key,
                        result.id,
                        result.revision,
                        command.expected_revision,
                        digest,
                        command.secret is not None,
                        trace,
                    ),
                )
            return result
