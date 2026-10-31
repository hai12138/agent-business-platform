import re
from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest
from capability_fixtures import query_contract
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from test_access_postgres import DSN, validated_test_dsn

from agent_platform_api.capability.contracts import ValueSchema
from agent_platform_api.capability.provider import ProviderRequest
from agent_platform_api.integrations.credentials import CredentialMaterial
from agent_platform_api.integrations.postgres import PgBinding, PgFilter, PostgresProvider

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def external_database_endpoint() -> tuple[str, int]:
    assert DSN is not None
    target = conninfo_to_dict(validated_test_dsn(DSN))
    host, port = target["host"], target["port"]
    assert isinstance(host, str) and isinstance(port, str)
    return host, int(port)


@pytest.fixture
def external_database() -> Iterator[tuple[str, str]]:
    assert DSN is not None
    admin_dsn = validated_test_dsn(DSN)
    database, role = "s4_external_" + uuid4().hex, "s4_provider_" + uuid4().hex
    assert re.fullmatch(r"s4_external_[0-9a-f]{32}", database)
    assert re.fullmatch(r"s4_provider_[0-9a-f]{32}", role)
    created_database = created_role = False
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        try:
            # Targets are newly generated fixtures only; existing objects are never reused/dropped.
            assert (
                admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone()
                is None
            )
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            created_database = True
            admin.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "PASSWORD 's4-provider-test-only'"
                ).format(sql.Identifier(role))
            )
            created_role = True
            with psycopg.connect(admin_dsn, dbname=database) as setup:
                setup.execute(
                    "CREATE TABLE public.inventory "
                    "(sku text PRIMARY KEY, available integer NOT NULL)"
                )
                setup.execute("INSERT INTO public.inventory VALUES (%s, %s)", ("sample-001", 7))
                setup.execute(
                    sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role))
                )
                setup.execute(
                    sql.SQL("GRANT SELECT ON public.inventory TO {}").format(sql.Identifier(role))
                )
            yield database, role
        finally:
            if created_database:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
            if created_role:
                admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


class FixtureDatabaseCredential:
    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial:
        return CredentialMaterial(database_password="s4-provider-test-only")


def test_real_external_query_is_allowlisted_parameterized_and_uses_separate_read_role(
    external_database: tuple[str, str],
) -> None:
    database, role = external_database
    contract = query_contract(uuid4()).model_copy(
        update={
            "input_schema": ValueSchema(
                type="object", properties={"sku": ValueSchema(type="string")}, required=("sku",)
            ),
            "output_schema": ValueSchema(
                type="object",
                properties={
                    "rows": ValueSchema(
                        type="array",
                        items=ValueSchema(
                            type="object",
                            properties={
                                "sku": ValueSchema(type="string"),
                                "available": ValueSchema(type="integer"),
                            },
                            required=("sku", "available"),
                        ),
                    ),
                    "count": ValueSchema(type="integer"),
                },
                required=("rows", "count"),
            ),
        }
    )
    host, port = external_database_endpoint()
    binding = PgBinding(
        id=contract.provider.binding_id,
        revision=1,
        source_id=contract.provider.source_id,
        environment="TEST",
        host=host,
        port=port,
        database=database,
        username=role,
        credential_ref=uuid4(),
        approved_addresses=("127.0.0.1",),
        schema_name="public",
        table_name="inventory",
        columns=("sku", "available"),
        filters=(PgFilter(column="sku", input_field="sku"),),
    )
    provider = PostgresProvider(binding, FixtureDatabaseCredential())
    request = ProviderRequest(
        invocation_id=uuid4(),
        trace_id=uuid4(),
        idempotency_key="query-1",
        input={"sku": "sample-001"},
    )
    result = provider.execute(contract, request)
    assert result.outcome == "response"
    assert result.output == {"rows": [{"sku": "sample-001", "available": 7}], "count": 1}
    attack = request.model_copy(update={"input": {"sku": "sample-001' OR '1'='1"}})
    assert provider.execute(contract, attack).output == {"rows": [], "count": 0}
    assert provider.execute(contract, request).output == result.output


def test_explicit_db_action_inserts_once_and_conflicting_reuse_is_rejected(
    external_database: tuple[str, str],
) -> None:
    from agent_platform_api.capability.contracts import ResultVerification
    from agent_platform_api.integrations.postgres import PgWrite

    database, role = external_database
    assert DSN is not None
    with psycopg.connect(validated_test_dsn(DSN), dbname=database) as setup:
        setup.execute(
            "CREATE TABLE public.effects "
            "(request_key text UNIQUE NOT NULL, reference text NOT NULL)"
        )
        setup.execute(
            sql.SQL("GRANT SELECT, INSERT ON public.effects TO {}").format(sql.Identifier(role))
        )
    base = query_contract(uuid4())
    output_schema = ValueSchema(
        type="object",
        properties={
            "rows": ValueSchema(
                type="array",
                items=ValueSchema(
                    type="object",
                    properties={"reference": ValueSchema(type="string")},
                    required=("reference",),
                ),
            ),
            "count": ValueSchema(type="integer"),
        },
        required=("rows", "count"),
    )
    action = base.model_copy(
        update={
            "kind": "Action",
            "side_effect": "external_write",
            "authorization_action": "action",
            "idempotency": "provider_key",
            "verification": ResultVerification(field_path=("count",), expected=1),
            "input_schema": ValueSchema(
                type="object",
                properties={"reference": ValueSchema(type="string")},
                required=("reference",),
            ),
            "output_schema": output_schema,
        }
    )
    host, port = external_database_endpoint()
    binding = PgBinding(
        id=action.provider.binding_id,
        revision=1,
        source_id=action.provider.source_id,
        environment="TEST",
        host=host,
        port=port,
        database=database,
        username=role,
        credential_ref=uuid4(),
        approved_addresses=("127.0.0.1",),
        schema_name="public",
        table_name="effects",
        columns=("reference",),
        operation="insert",
        writes=(PgWrite(column="reference", input_field="reference"),),
        idempotency_column="request_key",
    )
    provider = PostgresProvider(binding, FixtureDatabaseCredential())
    request = ProviderRequest(
        invocation_id=uuid4(),
        trace_id=uuid4(),
        idempotency_key="create-001",
        input={"reference": "external-001"},
    )
    assert provider.execute(action, request).output == {
        "rows": [{"reference": "external-001"}],
        "count": 1,
    }
    assert provider.execute(action, request).outcome == "response"
    conflict = request.model_copy(update={"input": {"reference": "changed"}})
    assert provider.execute(action, conflict).code == "idempotency_conflict"
    read_binding = binding.model_copy(
        update={"operation": "select", "writes": (), "idempotency_column": None}
    )
    read_contract = base.model_copy(update={"output_schema": output_schema})
    result = PostgresProvider(read_binding, FixtureDatabaseCredential()).execute(
        read_contract, request.model_copy(update={"input": {}})
    )
    assert result.output == {"rows": [{"reference": "external-001"}], "count": 1}
