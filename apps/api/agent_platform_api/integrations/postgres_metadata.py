import ipaddress
import socket

import psycopg

from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.capability.discovery import DatabaseMetadata, DiscoveredColumn
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .configuration import PgBinding
from .credentials import CredentialPort, CredentialUnavailable


class PostgresMetadataReader:
    """Read metadata only for the exact reviewed relation/columns; never sample business rows."""

    def __init__(self, binding: PgBinding, credentials: CredentialPort) -> None:
        self.binding, self.credentials = binding, credentials

    def read(self) -> DatabaseMetadata:
        require_standalone_dispatch()
        binding = PgBinding.model_validate(self.binding.model_dump(mode="json"))
        if binding.environment != "TEST" or not binding.enabled:
            raise CapabilityConflict("metadata_environment_unavailable")
        try:
            material = self.credentials.resolve(binding.credential_ref, binding.environment)
            if not material.database_password:
                raise CredentialUnavailable()
            addresses = {
                str(row[4][0])
                for row in socket.getaddrinfo(binding.host, binding.port, type=socket.SOCK_STREAM)
            }
            approved = sorted(addresses.intersection(binding.approved_addresses))
            if not approved:
                raise CapabilityConflict("destination_not_approved")
            with psycopg.connect(
                host=binding.host,
                hostaddr=approved[0],
                port=binding.port,
                dbname=binding.database,
                user=binding.username,
                password=material.database_password,
                connect_timeout=5,
                sslmode="disable"
                if ipaddress.ip_address(approved[0]).is_loopback
                else "verify-full",
                options="-c search_path=pg_catalog",
            ) as connection:
                connection.execute("SET TRANSACTION READ ONLY")
                connection.execute("SELECT set_config(%s,%s,true)", ("statement_timeout", "5000"))
                rows = connection.execute(
                    """SELECT column_name, data_type, is_nullable FROM information_schema.columns
                    WHERE table_schema=%s AND table_name=%s AND column_name=ANY(%s)
                    ORDER BY ordinal_position""",
                    (binding.schema_name, binding.table_name, list(binding.columns)),
                ).fetchall()
            if {row[0] for row in rows} != set(binding.columns):
                raise CapabilityConflict("metadata_incomplete")
            return DatabaseMetadata(
                binding=ProviderReference(
                    source_id=binding.source_id, binding_id=binding.id, revision=binding.revision
                ),
                schema_name=binding.schema_name,
                table_name=binding.table_name,
                columns=tuple(
                    DiscoveredColumn(name=row[0], data_type=row[1], nullable=row[2] == "YES")
                    for row in rows
                ),
            )
        except CredentialUnavailable:
            raise CapabilityConflict("credential_unavailable") from None
        except (psycopg.Error, OSError):
            raise CapabilityConflict("metadata_unavailable") from None
