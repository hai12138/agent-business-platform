"""Derive machine commands and bounded result patches from the pinned platform definition."""

import hashlib
from uuid import UUID

from pydantic import JsonValue, TypeAdapter, ValidationError

from agent_platform_api.business.domain import Blueprint, CapabilityNodeDefinition, SourceAuthority
from agent_platform_api.runtime.domain import BusinessInstance, FieldValue, RuntimeValidationError
from agent_platform_api.runtime.fields import validate_fields

from .errors import CapabilityConflict
from .invocation import InvocationCommand
from .mapping import MappingService


class WorkflowCapabilityPlan:
    def declaration(self, blueprint: Blueprint, node_id: str) -> CapabilityNodeDefinition:
        runtime = blueprint.runtime_definition
        if blueprint.schema_version not in ("3", "4", "5") or runtime is None:
            raise CapabilityConflict("workflow_capability_definition_required")
        node = next((n for n in runtime.capability_nodes or () if n.node_id == node_id), None)
        if node is None:
            raise CapabilityConflict("workflow_capability_node_unknown")
        return node

    def command(
        self,
        blueprint: Blueprint,
        instance: BusinessInstance,
        *,
        node_id: str,
        occurrence_id: str,
        trace_id: UUID,
    ) -> InvocationCommand:
        node = self.declaration(blueprint, node_id)
        if not occurrence_id or len(occurrence_id) > 200 or instance.workflow_state != "running":
            raise CapabilityConflict("workflow_occurrence_invalid")
        input_value = (
            MappingService().apply(node.input_mapping, {"fields": dict(instance.fields)})
            if node.input_mapping
            else {}
        )
        input_ids = (
            {str(m.source[1]) for m in node.input_mapping.fields} if node.input_mapping else set()
        )
        classifications = tuple(
            sorted(
                {
                    node.contract.classification,
                    *(
                        field.classification
                        for field in blueprint.fields
                        if str(field.id) in input_ids
                    ),
                }
            )
        )
        return InvocationCommand(
            capability=node.capability,
            contract=node.contract,
            business_id=instance.business_id,
            business_version_id=instance.version_id,
            deployment_id=instance.deployment_id,
            instance_id=instance.id,
            node_id=node_id,
            service_identity_id=node.service_identity_id,
            initiated_by=instance.applicant_id,
            trace_id=trace_id,
            idempotency_key="workflow:"
            + str(instance.id)
            + ":"
            + hashlib.sha256(occurrence_id.encode()).hexdigest(),
            input=input_value,
            classifications=classifications,
        )

    def results(
        self, blueprint: Blueprint, node_id: str, output: dict[str, JsonValue]
    ) -> dict[str, FieldValue]:
        node = self.declaration(blueprint, node_id)
        if node.result_mapping is None:
            return {}
        projected = MappingService().apply(node.result_mapping, output)
        fields = tuple(field for field in blueprint.fields if str(field.id) in projected)
        rank = {"Public": 0, "Internal": 1, "Sensitive": 2, "Restricted": 3}
        for field in fields:
            source = field.source
            if source.kind != "PlatformOwned":
                raise CapabilityConflict("workflow_result_source")
            if rank[field.classification] < rank[node.contract.classification]:
                raise CapabilityConflict("workflow_result_classification")
        try:
            values = TypeAdapter(dict[str, FieldValue]).validate_python(projected)
            # Source was checked above; reuse the existing scalar/bounds validator only.
            validate_fields(
                tuple(
                    field.model_copy(update={"source": SourceAuthority(kind="PlatformOwned")})
                    for field in fields
                ),
                values,
            )
        except (ValidationError, RuntimeValidationError) as error:
            raise CapabilityConflict("workflow_result_invalid") from error
        return values
