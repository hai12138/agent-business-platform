"""Candidate read-back mapping, without fabricating Business invocations or authority."""

from uuid import UUID

from pydantic import JsonValue

from .contracts import CapabilityContract
from .errors import CapabilityConflict
from .mapping import MappingService
from .provider import ProviderResult
from .schema import validate_payload


def verification_inputs(
    run_id: UUID,
    inputs: dict[str, JsonValue],
    original: CapabilityContract,
    query: CapabilityContract,
) -> dict[str, JsonValue]:
    predicate = original.verification
    if (
        original.kind != "Action"
        or predicate is None
        or predicate.query is None
        or predicate.query_input is None
        or predicate.query_output is None
        or predicate.query_correlation_path is None
        or query.kind != "Query"
        or query.environment != "TEST"
        or query.intent != "sync"
        or query.verification is not None
        and query.verification.query is not None
        or not any(
            field.source == ("invocation_id",) and field.transform == "identity" and field.required
            for field in predicate.query_input.fields
        )
    ):
        raise CapabilityConflict("candidate_verification_plan_invalid")
    mapped = MappingService().apply(
        predicate.query_input, {"input": inputs, "invocation_id": str(run_id)}
    )
    validate_payload(query.input_schema, mapped)
    return mapped


def verification_output(
    run_id: UUID, original: CapabilityContract, query: CapabilityContract, result: ProviderResult
) -> dict[str, JsonValue] | None:
    if result.outcome != "response":
        return None
    validate_payload(query.output_schema, result.output)
    predicate = original.verification
    assert predicate is not None and predicate.query_output is not None
    current: JsonValue = result.output
    for part in predicate.query_correlation_path or ():
        current = current.get(part) if isinstance(current, dict) else None
    if current != str(run_id):
        return None
    if query.verification is not None:
        current = result.output
        for part in query.verification.field_path:
            current = current.get(part) if isinstance(current, dict) else None
        if (
            type(current) is not type(query.verification.expected)
            or current != query.verification.expected
        ):
            return None
    mapped = MappingService().apply(predicate.query_output, result.output)
    validate_payload(original.output_schema, mapped)
    current = mapped
    for part in predicate.field_path:
        current = current.get(part) if isinstance(current, dict) else None
    return (
        mapped
        if type(current) is type(predicate.expected) and current == predicate.expected
        else None
    )
