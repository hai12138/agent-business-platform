"""Metadata of the exact reviewed table and columns of a MySQL binding (never business rows)."""

from __future__ import annotations

import pymysql  # type: ignore[import-untyped]

from agent_platform_api.capability.contracts import ProviderReference
from agent_platform_api.capability.discovery import DatabaseMetadata, DiscoveredColumn
from agent_platform_api.capability.errors import CapabilityConflict

from .configuration import MysqlBinding
from .credentials import CredentialPort
from .db_errors import mysql_code
from .mysql_conn import open_mysql, read_only_session


class MysqlMetadataReader:
    def __init__(self, binding: MysqlBinding, credentials: CredentialPort) -> None:
        self.binding, self.credentials = binding, credentials

    def read(self) -> DatabaseMetadata:
        binding = MysqlBinding.model_validate(self.binding.model_dump(mode="json"))
        connection = open_mysql(binding, self.credentials, default_code="metadata_unavailable")
        try:
            read_only_session(connection, 5000)
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT column_name, data_type, is_nullable FROM information_schema.columns"
                    " WHERE table_schema = %s AND table_name = %s"
                    f" AND column_name IN ({', '.join(['%s'] * len(binding.columns))})"
                    " ORDER BY ordinal_position",
                    (binding.database, binding.table_name, *binding.columns),
                )
                rows = cursor.fetchall()
        except (pymysql.Error, OSError) as error:
            raise CapabilityConflict(mysql_code(error, "metadata_unavailable")) from None
        finally:
            connection.close()
        if {row[0] for row in rows} != set(binding.columns):
            raise CapabilityConflict("metadata_incomplete")
        return DatabaseMetadata(
            binding=ProviderReference(
                source_id=binding.source_id, binding_id=binding.id, revision=binding.revision
            ),
            schema_name=binding.database,
            table_name=binding.table_name,
            columns=tuple(
                DiscoveredColumn(name=row[0], data_type=row[1], nullable=row[2] == "YES")
                for row in rows
            ),
        )
