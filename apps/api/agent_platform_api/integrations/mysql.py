"""Capability provider for one reviewed MySQL table: allowlisted columns, filters, one insert."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pymysql  # type: ignore[import-untyped]
from pydantic import JsonValue, TypeAdapter, ValidationError

from agent_platform_api.capability.contracts import CapabilityContract
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityError
from agent_platform_api.capability.mapping import MappingService
from agent_platform_api.capability.provider import ProviderRequest, ProviderResult
from agent_platform_api.capability.schema import validate_payload

from .configuration import MysqlBinding
from .credentials import CredentialPort
from .mysql_conn import open_mysql, quote


class MysqlProvider:
    def __init__(self, binding: MysqlBinding, credentials: CredentialPort) -> None:
        self.binding = MysqlBinding.model_validate(binding.model_dump(mode="json"))
        self.credentials = credentials

    def execute(self, contract: CapabilityContract, request: ProviderRequest) -> ProviderResult:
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
            connection = open_mysql(
                binding,
                self.credentials,
                connect_timeout=max(2, contract.timeout_seconds),
                read_timeout=max(2, contract.timeout_seconds),
                default_code="provider_unavailable",
            )
        except CapabilityConflict as error:
            code = str(error.args[0]) if error.args else "provider_unavailable"
            if code in ("credential_unavailable", "destination_not_approved"):
                return ProviderResult(outcome="failure", code=code)
            return ProviderResult(
                outcome="result_unknown" if is_action else "retryable_failure",
                code="provider_unavailable",
            )
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET SESSION time_zone = '+00:00'")
                if is_action:
                    cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                    cursor.execute("START TRANSACTION")
                else:
                    cursor.execute("START TRANSACTION READ ONLY")
                    cursor.execute(
                        "SET SESSION MAX_EXECUTION_TIME = %s", (contract.timeout_seconds * 1000,)
                    )
                relation = quote(binding.table_name)
                if is_action:
                    assert binding.idempotency_column is not None
                    columns = (*[w.column for w in binding.writes], binding.idempotency_column)
                    values = (
                        *[request.input[w.input_field] for w in binding.writes],
                        request.idempotency_key,
                    )
                    idem = quote(binding.idempotency_column)
                    cursor.execute(
                        f"INSERT INTO {relation} ({', '.join(quote(c) for c in columns)})"  # noqa: S608
                        f" VALUES ({', '.join(['%s'] * len(columns))})"
                        f" ON DUPLICATE KEY UPDATE {idem} = {idem}",
                        values,
                    )
                    read_columns = tuple(
                        dict.fromkeys((*binding.columns, *[w.column for w in binding.writes]))
                    )
                    cursor.execute(
                        f"SELECT {', '.join(quote(c) for c in read_columns)} FROM {relation}"  # noqa: S608
                        f" WHERE {idem} = %s",
                        (request.idempotency_key,),
                    )
                    readback = cursor.fetchone()
                    if readback is None:
                        raise CapabilityError("idempotency_conflict")
                    got = dict(zip(read_columns, readback, strict=True))
                    if any(
                        self._value(got[w.column]) != request.input[w.input_field]
                        for w in binding.writes
                    ):
                        raise CapabilityError("idempotency_conflict")
                    rows = [{c: got[c] for c in binding.columns}]
                    connection.commit()
                else:
                    condition = (
                        " AND ".join(f"{quote(f.column)} = %s" for f in binding.filters)
                        if binding.filters
                        else "TRUE"
                    )
                    cursor.execute(
                        f"SELECT {', '.join(quote(c) for c in binding.columns)} FROM {relation}"  # noqa: S608
                        f" WHERE {condition} LIMIT %s",
                        (
                            *[request.input[f.input_field] for f in binding.filters],
                            binding.row_limit + 1,
                        ),
                    )
                    rows = [
                        dict(zip(binding.columns, row, strict=True)) for row in cursor.fetchall()
                    ]
            if len(rows) > binding.row_limit:
                return ProviderResult(outcome="failure", code="result_limit_exceeded")
            raw = {
                "rows": [{k: self._value(v) for k, v in row.items()} for row in rows],
                "count": len(rows),
            }
            output = TypeAdapter(dict[str, JsonValue]).validate_python(raw)
            if binding.response_mapping:
                output = MappingService().apply(binding.response_mapping, output)
            validate_payload(contract.output_schema, output)
            return ProviderResult.model_validate(
                {"outcome": "response", "code": "received", "output": output}
            )
        except (pymysql.OperationalError, OSError):
            return ProviderResult(
                outcome="result_unknown" if is_action else "retryable_failure",
                code="provider_unavailable",
            )
        except pymysql.Error:
            return ProviderResult(
                outcome="result_unknown" if is_action else "failure", code="operation_rejected"
            )
        except CapabilityError as error:
            conflict = str(error) == "idempotency_conflict"
            return ProviderResult(
                outcome="failure" if conflict else "result_unknown" if is_action else "failure",
                code="idempotency_conflict" if conflict else "invalid_response",
            )
        except ValueError:
            return ProviderResult(
                outcome="result_unknown" if is_action else "failure", code="invalid_response"
            )
        finally:
            connection.close()

    @staticmethod
    def _value(value: object) -> object:
        if isinstance(value, date | datetime | UUID | timedelta):
            return str(value)
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, bytes):
            return value.decode("utf-8", "replace")
        if isinstance(value, set | frozenset):
            return ",".join(sorted(str(v) for v in value))
        return value
