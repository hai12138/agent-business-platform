from uuid import UUID, uuid5

from pydantic import JsonValue

from .contracts import CapabilityContract
from .errors import CapabilityConflict
from .invocation import Invocation, InvocationCommand
from .mapping import MappingService
from .schema import validate_payload


class VerificationPlan:
    """Derive read-back solely from the held invocation and its exact published declaration."""

    def command(
        self, original: Invocation, query: CapabilityContract, *, attempt_id: UUID | None = None
    ) -> InvocationCommand:
        predicate = original.command.contract.verification
        if (
            original.state not in ("result_unknown", "awaiting_event")
            or predicate is None
            or predicate.query is None
            or predicate.query_input is None
            or predicate.query_output is None
            or predicate.query_correlation_path is None
            or query.kind != "Query"
            or query.environment != original.command.contract.environment
        ):
            raise CapabilityConflict("verification_query_unavailable")
        if not any(
            field.source == ("invocation_id",) and field.transform == "identity" and field.required
            for field in predicate.query_input.fields
        ):
            raise CapabilityConflict("verification_correlation_required")
        inputs = MappingService().apply(
            predicate.query_input,
            {
                "input": original.command.input,
                "invocation_id": str(original.id),
            },
        )
        validate_payload(query.input_schema, inputs)
        data = original.command.model_dump(mode="json")
        data.update(
            capability=predicate.query.model_dump(mode="json"),
            contract=query.model_dump(mode="json"),
            idempotency_key=f"verify.{original.id}.{original.revision}."
            + str(attempt_id or uuid5(original.id, str(original.revision))),
            input=inputs,
            classifications=sorted(
                set((*original.command.classifications, original.command.contract.classification))
            ),
        )
        return InvocationCommand.model_validate(data)

    def output(self, original: Invocation, proof: Invocation) -> dict[str, JsonValue] | None:
        prefix = f"verify.{original.id}.{original.revision}."
        try:
            if not proof.command.idempotency_key.startswith(prefix):
                raise ValueError()
            attempt_id = UUID(proof.command.idempotency_key.removeprefix(prefix))
        except ValueError:
            raise CapabilityConflict("verification_query_mismatch") from None
        expected = self.command(original, proof.command.contract, attempt_id=attempt_id)
        if proof.command.fingerprint() != expected.fingerprint():
            raise CapabilityConflict("verification_query_mismatch")
        if proof.state in ("queued", "dispatching", "awaiting_event"):
            raise CapabilityConflict("verification_query_incomplete")
        if proof.state != "verified" or proof.created_at < original.updated_at:
            return None
        predicate = original.command.contract.verification
        assert predicate is not None and predicate.query_output is not None
        current: JsonValue = proof.output
        for part in predicate.query_correlation_path or ():
            if not isinstance(current, dict) or part not in current:
                raise CapabilityConflict("verification_correlation_mismatch")
            current = current[part]
        if current != str(original.id):
            raise CapabilityConflict("verification_correlation_mismatch")
        output = MappingService().apply(predicate.query_output, proof.output)
        validate_payload(original.command.contract.output_schema, output)
        current = output
        for part in predicate.field_path:
            if not isinstance(current, dict) or part not in current:
                return None
            current = current[part]
        if type(current) is not type(predicate.expected) or current != predicate.expected:
            return None
        return output
