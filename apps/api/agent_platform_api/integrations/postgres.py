import ipaddress
import socket
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from pydantic import JsonValue, TypeAdapter, ValidationError

from agent_platform_api.capability.contracts import CapabilityContract
from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.mapping import MappingService
from agent_platform_api.capability.provider import ProviderRequest, ProviderResult
from agent_platform_api.capability.schema import validate_payload
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .configuration import PgBinding as PgBinding
from .configuration import PgFilter as PgFilter
from .configuration import PgWrite as PgWrite
from .credentials import CredentialPort, CredentialUnavailable


class PostgresProvider:
    def __init__(self, binding: PgBinding, credentials: CredentialPort) -> None:
        self.binding = PgBinding.model_validate(binding.model_dump(mode="json"))
        self.credentials = credentials

    def execute(self, contract: CapabilityContract, request: ProviderRequest) -> ProviderResult:
        require_standalone_dispatch()
        binding = self.binding
        if (
            not binding.enabled
            or contract.environment != "TEST"
            or (
                contract.provider.source_id,
                contract.provider.binding_id,
                contract.provider.revision,
                contract.environment,
            )
            != (binding.source_id, binding.id, binding.revision, binding.environment)
        ):
            return ProviderResult(outcome="failure", code="binding_mismatch")
        if contract.kind == "Event" or (contract.kind == "Query") != (
            binding.operation == "select"
        ):
            return ProviderResult(outcome="failure", code="unsupported_operation")
        is_action = contract.kind == "Action"
        if is_action and contract.idempotency != "provider_key":
            return ProviderResult(outcome="failure", code="provider_idempotency_required")
        try:
            contract = CapabilityContract.model_validate(contract.model_dump(mode="json"))
            request = ProviderRequest.model_validate(request.model_dump(mode="json"))
            validate_payload(contract.input_schema, request.input)
            if set(request.input) != {
                f.input_field for f in (binding.writes if is_action else binding.filters)
            } or any(isinstance(value, dict | list) for value in request.input.values()):
                raise CapabilityError("invalid_filter_mapping")
        except (CapabilityError, ValidationError):
            return ProviderResult(outcome="failure", code="invalid_input")
        try:
            material = self.credentials.resolve(binding.credential_ref, binding.environment)
            if not material.database_password:
                raise CredentialUnavailable()
        except CredentialUnavailable:
            return ProviderResult(outcome="failure", code="credential_unavailable")
        try:
            addresses = {
                str(record[4][0])
                for record in socket.getaddrinfo(
                    binding.host, binding.port, type=socket.SOCK_STREAM
                )
            }
            approved = addresses.intersection(binding.approved_addresses)
            if not approved:
                return ProviderResult(outcome="failure", code="destination_not_approved")
            address = sorted(approved)[0]
            with psycopg.connect(
                host=binding.host,
                hostaddr=address,
                port=binding.port,
                dbname=binding.database,
                user=binding.username,
                password=material.database_password,
                sslmode="disable" if ipaddress.ip_address(address).is_loopback else "verify-full",
                connect_timeout=max(2, contract.timeout_seconds),
                row_factory=dict_row,
                options="-c search_path=pg_catalog",
            ) as connection:
                if not is_action:
                    connection.execute("SET TRANSACTION READ ONLY")
                else:
                    connection.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                connection.execute(
                    "SELECT set_config(%s, %s, true)",
                    ("statement_timeout", str(contract.timeout_seconds * 1000)),
                )
                connection.execute(
                    "SELECT set_config(%s, %s, true)",
                    ("lock_timeout", str(contract.timeout_seconds * 1000)),
                )
                relation = sql.Identifier(binding.schema_name, binding.table_name)
                if is_action:
                    assert binding.idempotency_column is not None
                    columns = (*[w.column for w in binding.writes], binding.idempotency_column)
                    values = (
                        *[request.input[w.input_field] for w in binding.writes],
                        request.idempotency_key,
                    )
                    statement = sql.SQL(
                        "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) DO NOTHING"
                    ).format(
                        relation,
                        sql.SQL(", ").join(sql.Identifier(c) for c in columns),
                        sql.SQL(", ").join(sql.Placeholder() for _ in columns),
                        sql.Identifier(binding.idempotency_column),
                    )
                    connection.execute(statement, values)
                    read_columns = tuple(
                        dict.fromkeys((*binding.columns, *[w.column for w in binding.writes]))
                    )
                    readback = connection.execute(
                        sql.SQL("SELECT {} FROM {} WHERE {}=%s").format(
                            sql.SQL(", ").join(sql.Identifier(c) for c in read_columns),
                            relation,
                            sql.Identifier(binding.idempotency_column),
                        ),
                        (request.idempotency_key,),
                    ).fetchone()
                    if readback is None or any(
                        self._value(readback[w.column]) != request.input[w.input_field]
                        for w in binding.writes
                    ):
                        # Raising rolls back a just-inserted row changed by an unexpected trigger.
                        raise CapabilityError("idempotency_conflict")
                    rows = [{c: readback[c] for c in binding.columns}]
                else:
                    condition = (
                        sql.SQL(" AND ").join(
                            sql.SQL("{} = %s").format(sql.Identifier(f.column))
                            for f in binding.filters
                        )
                        if binding.filters
                        else sql.SQL("TRUE")
                    )
                    statement = sql.SQL("SELECT {} FROM {} WHERE {} LIMIT %s").format(
                        sql.SQL(", ").join(sql.Identifier(c) for c in binding.columns),
                        relation,
                        condition,
                    )
                    rows = connection.execute(
                        statement,
                        (
                            *[request.input[f.input_field] for f in binding.filters],
                            binding.row_limit + 1,
                        ),
                    ).fetchall()
            if len(rows) > binding.row_limit:
                return ProviderResult(outcome="failure", code="result_limit_exceeded")
            raw_output = {
                "rows": [{key: self._value(value) for key, value in row.items()} for row in rows],
                "count": len(rows),
            }
            output = TypeAdapter(dict[str, JsonValue]).validate_python(raw_output)
            if binding.response_mapping:
                output = MappingService().apply(binding.response_mapping, output)
            validate_payload(contract.output_schema, output)
            return ProviderResult.model_validate(
                {"outcome": "response", "code": "received", "output": output}
            )
        except (psycopg.OperationalError, OSError):
            return ProviderResult(
                outcome="result_unknown" if is_action else "retryable_failure",
                code="provider_unavailable",
            )
        except psycopg.Error:
            return ProviderResult(
                outcome="result_unknown" if is_action else "failure", code="operation_rejected"
            )
        except CapabilityError as error:
            return ProviderResult(
                outcome="failure"
                if str(error) == "idempotency_conflict"
                else "result_unknown"
                if is_action
                else "failure",
                code="idempotency_conflict"
                if str(error) == "idempotency_conflict"
                else "invalid_response",
            )
        except ValueError:
            return ProviderResult(
                outcome="result_unknown" if is_action else "failure", code="invalid_response"
            )

    @staticmethod
    def _value(value: object) -> object:
        if isinstance(value, date | datetime | UUID):
            return str(value)
        if isinstance(value, Decimal):
            return float(value)
        return value
