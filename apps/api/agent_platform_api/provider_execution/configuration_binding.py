"""Private exact bindings for the unified form. Public model policies are never rewritten."""

from datetime import UTC, datetime
from uuid import NAMESPACE_URL, UUID, uuid5

from psycopg.types.json import Jsonb

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_credentials.domain import CredentialBinding, CredentialError
from agent_platform_api.model_governance.domain import MetadataRecord, PolicyConfiguration
from agent_platform_api.persistence.connection import platform_connection


class ConfigurationBindings:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def read(self, identity: UUID) -> MetadataRecord | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT b.configuration,b.owner_id,b.trace_id,b.created_at,"
                "(r.disabled OR r.revision<>b.registry_revision),"
                "(SELECT rr.configuration->>'location' "
                "FROM platform_model_governance.registry_revision rr "
                "WHERE rr.aggregate_id=b.registry_id AND rr.revision=b.registry_revision) "
                "FROM platform_provider_execution.configuration_binding b "
                "JOIN platform_model_governance.registry r ON r.id=b.registry_id WHERE b.id=%s",
                (identity,),
            ).fetchone()
        if row is None:
            return None
        stored = PolicyConfiguration.model_validate(row[0])
        # The stored row is always `cloud` (table CHECK); the policy follows the saved model's
        # location so a local model is not judged against a cloud data location.
        configuration = (
            stored.model_copy(update={"data_location": "local"}) if row[5] == "local" else stored
        )
        return MetadataRecord(
            id=identity,
            revision=1,
            selected_revision=1,
            configuration=configuration,
            actor_id=row[1],
            trace_id=row[2],
            created_at=row[3],
            updated_at=row[3],
            disabled=row[4],
            reason="Exact model execution binding",
        )

    def ensure(self, binding: CredentialBinding, trace: UUID) -> MetadataRecord:
        # Caller holds current Human authority and the security transaction latch.
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT id FROM platform_provider_execution.configuration_binding "
                "WHERE registry_id=%s AND registry_revision=%s AND generation=%s",
                (binding.registry_id, binding.registry_revision, binding.generation),
            ).fetchone()
            if row is None:
                identity = uuid5(
                    NAMESPACE_URL,
                    f"model-binding:{binding.registry_id}:{binding.registry_revision}:{binding.generation}",
                )
                config = PolicyConfiguration(
                    name="Exact model configuration",
                    scope="platform",
                    pool="platform_ai",
                    environment="TEST",
                    data_location="cloud",
                    cloud_fallback=False,
                    bindings={
                        "business_modeling": ResourceReference(
                            resource_id=binding.registry_id, version=str(binding.registry_revision)
                        )
                    },
                )
                connection.execute(
                    "INSERT INTO platform_provider_execution.configuration_binding "
                    "(id,registry_id,registry_revision,generation,owner_id,"
                    "configuration,created_at,trace_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (
                        identity,
                        binding.registry_id,
                        binding.registry_revision,
                        binding.generation,
                        binding.owner_id,
                        Jsonb(config.model_dump(mode="json")),
                        datetime.now(UTC),
                        trace,
                    ),
                )
            else:
                identity = row[0]
            result = self.read(identity)
            if result is None or result.disabled:
                raise CredentialError("connection_test_unconfigured")
            return result
