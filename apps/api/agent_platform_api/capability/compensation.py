from .contracts import CapabilityContract
from .errors import CapabilityConflict
from .invocation import Invocation, InvocationCommand
from .mapping import MappingService
from .schema import validate_payload


class CompensationPlan:
    def command(self, original: Invocation, target: CapabilityContract) -> InvocationCommand:
        contract = original.command.contract
        if (
            original.state != "verified"
            or contract.kind != "Action"
            or not contract.compensatable
            or contract.compensation is None
            or contract.compensation_input is None
            or target.kind != "Action"
            or target.environment != contract.environment
            or contract.compensation == original.command.capability
        ):
            raise CapabilityConflict("compensation_unavailable")
        inputs = MappingService().apply(
            contract.compensation_input,
            {
                "input": original.command.input,
                "output": original.output,
                "invocation_id": str(original.id),
            },
        )
        validate_payload(target.input_schema, inputs)
        data = original.command.model_dump(mode="json")
        data.update(
            capability=contract.compensation.model_dump(mode="json"),
            contract=target.model_dump(mode="json"),
            input=inputs,
            idempotency_key=f"compensate.{original.id}",
            classifications=sorted(
                set((*original.command.classifications, contract.classification))
            ),
        )
        return InvocationCommand.model_validate(data)
