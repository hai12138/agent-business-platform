"""Business Blueprint external Query bindings (agent-visible read-only enterprise reads)."""

from datetime import UTC, datetime
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest
from capability_fixtures import query_contract
from pydantic import ValidationError

from agent_platform_api.business.domain import (
    Blueprint,
    CapabilityDeclaration,
    CapabilityQueryBinding,
    CapabilityQueryRows,
    DataField,
    Metadata,
    Requirement,
    ResourceBinding,
    ResourceKind,
    ResourceReference,
    RuntimeDefinition,
    SourceAuthority,
)
from agent_platform_api.capability.contracts import CapabilityReference
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition


def stable(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, "external-query-test:" + name)


def field(name: str, classification: str = "Internal") -> DataField:
    return DataField(
        id=stable(name),
        name=name,
        field_type="text",
        classification=classification,  # type: ignore[arg-type]
        source=SourceAuthority(kind="PlatformOwned"),
    )


def build(**overrides: Any) -> tuple[Blueprint, dict[str, Any]]:
    entry, result = field("Record key"), field("Record value")
    requirement = Requirement(
        id=stable("requirement"), kind=ResourceKind.CAPABILITY, description="external lookup"
    )
    capability = CapabilityReference(capability_id=stable("capability"), version=3)
    binding = ResourceBinding(
        requirement_id=requirement.id,
        reference=ResourceReference(
            resource_id=capability.capability_id, version=str(capability.version)
        ),
        confirmed_by=uuid4(),
        confirmed_at=datetime.now(UTC),
    )
    declaration = CapabilityDeclaration(
        id=stable("declaration"),
        version="1",
        name="Read record",
        kind="Query",
        input_fields=(entry.id,),
        output_fields=(result.id,),
        semantics="Read an external record",
        side_effects="None",
        authorization=ResourceReference(resource_id=uuid4(), version="1"),
        intent="sync",
        capability_requirement_ids=(requirement.id,),
    )
    query = CapabilityQueryBinding(
        declaration_id=declaration.id,
        capability=capability,
        contract=query_contract(stable("source")),
        service_identity_id=stable("identity"),
        input_mapping=MappingDefinition(
            fields=(
                FieldMapping(source=("fields", str(entry.id)), target="key"),
                FieldMapping(source=("caller", "user_id"), target="user"),
            )
        ),
        result_mapping=MappingDefinition(
            fields=(FieldMapping(source=("value",), target=str(result.id)),)
        ),
    )
    parts: dict[str, Any] = {
        "entry": entry,
        "result": result,
        "requirement": requirement,
        "binding": binding,
        "declaration": declaration,
        "query": query,
    }
    parts.update(overrides)
    blueprint = Blueprint(
        schema_version="3",
        metadata=Metadata(name="External lookup", purpose="Read an external record"),
        requirements=(parts["requirement"],),
        bindings=(parts["binding"],),
        fields=(parts["entry"], parts["result"]),
        capabilities=(parts["declaration"],),
        runtime_definition=RuntimeDefinition(capability_queries=(parts["query"],)),
    )
    return blueprint, parts


def test_a_complete_binding_validates_and_round_trips_without_extra_keys() -> None:
    blueprint, parts = build()
    restored = Blueprint.model_validate_json(blueprint.model_dump_json())
    assert restored == blueprint
    dumped = restored.runtime_definition.model_dump(mode="json")  # type: ignore[union-attr]
    assert "rows" not in dumped["capability_queries"][0]
    old = Blueprint(
        schema_version="3",
        metadata=blueprint.metadata,
        runtime_definition=RuntimeDefinition(),
    )
    assert "capability_queries" not in old.runtime_definition.model_dump(mode="json")  # type: ignore[union-attr]
    assert parts["query"].rows is None


def test_rows_shape_is_bounded_and_exclusive() -> None:
    _, parts = build()
    rows = CapabilityQueryRows(
        source=("items",),
        item_mapping=parts["query"].result_mapping,
        max_rows=20,
    )
    shaped = parts["query"].model_copy(update={"result_mapping": None, "rows": rows})
    CapabilityQueryBinding.model_validate(shaped.model_dump())
    with pytest.raises(ValidationError):
        CapabilityQueryRows(source=("items",), item_mapping=rows.item_mapping, max_rows=21)
    both = parts["query"].model_copy(update={"rows": rows})
    with pytest.raises(ValidationError, match="exactly one"):
        CapabilityQueryBinding.model_validate(both.model_dump())
    neither = parts["query"].model_copy(update={"result_mapping": None})
    with pytest.raises(ValidationError, match="exactly one"):
        CapabilityQueryBinding.model_validate(neither.model_dump())


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "Action"},
        {"side_effect": "external_write"},
        {"intent": "async"},
        {"environment": "PROD"},
    ],
)
def test_only_a_test_synchronous_read_only_query_contract_is_allowed(
    change: dict[str, str],
) -> None:
    _, parts = build()
    data = parts["query"].model_dump()
    data["contract"].update(change)
    with pytest.raises(ValidationError):
        CapabilityQueryBinding.model_validate(data)


def test_requirement_and_declaration_rules() -> None:
    _, parts = build()
    other = parts["binding"].model_copy(
        update={"reference": ResourceReference(resource_id=uuid4(), version="3")}
    )
    with pytest.raises(ValidationError, match="exact capability requirement"):
        build(binding=other)
    action = parts["declaration"].model_copy(update={"kind": "Action"})
    with pytest.raises(ValidationError, match="Query capability declaration"):
        build(declaration=action)
    missing = parts["declaration"].model_copy(update={"capability_requirement_ids": ()})
    with pytest.raises(ValidationError, match="exact capability requirement"):
        build(declaration=missing)
    duplicate = parts["query"]
    with pytest.raises(ValidationError):
        Blueprint.model_validate(
            {
                **build()[0].model_dump(mode="json"),
                "runtime_definition": {
                    "capability_queries": [
                        duplicate.model_dump(mode="json"),
                        duplicate.model_dump(mode="json"),
                    ]
                },
            }
        )


def test_input_sources_are_declared_inputs_or_caller_identity_only() -> None:
    _, parts = build()
    for source in (("fields", str(uuid4())), ("caller", "email"), ("task", "x"), ("fields",)):
        mapping = MappingDefinition(fields=(FieldMapping(source=source, target="k"),))
        with pytest.raises(ValidationError, match="declared input or caller identity"):
            build(query=parts["query"].model_copy(update={"input_mapping": mapping}))
    caller = MappingDefinition(
        fields=(FieldMapping(source=("caller", "organization_unit_ids"), target="units"),)
    )
    build(query=parts["query"].model_copy(update={"input_mapping": caller}))


def test_result_targets_must_be_declared_outputs_not_below_the_contract_classification() -> None:
    _, parts = build()
    wrong = MappingDefinition(fields=(FieldMapping(source=("v",), target=str(uuid4())),))
    with pytest.raises(ValidationError, match="declared output field"):
        build(query=parts["query"].model_copy(update={"result_mapping": wrong}))
    sensitive = parts["query"].model_dump()
    sensitive["contract"]["classification"] = "Sensitive"
    with pytest.raises(ValidationError, match="classification below the contract"):
        build(query=CapabilityQueryBinding.model_validate(sensitive))
    high = field("High", "Restricted")
    shaped = parts["declaration"].model_copy(update={"output_fields": (high.id,)})
    mapping = MappingDefinition(fields=(FieldMapping(source=("v",), target=str(high.id)),))
    build(
        entry=parts["entry"],
        result=high,
        declaration=shaped,
        query=CapabilityQueryBinding.model_validate(
            {**sensitive, "result_mapping": mapping.model_dump()}
        ),
    )


def test_external_queries_require_schema_three_or_later() -> None:
    blueprint, _ = build()
    data = blueprint.model_dump(mode="json")
    data["schema_version"] = "2"
    with pytest.raises(ValidationError, match="schema version 3"):
        Blueprint.model_validate(data)


def test_an_unbound_requirement_is_allowed_until_readiness_but_a_wrong_binding_is_not() -> None:
    blueprint, _ = build()
    data = blueprint.model_dump(mode="json")
    data["bindings"] = []
    Blueprint.model_validate(data)


# ---- A-2: external action bindings -------------------------------------------------------


def action_parts(**overrides: Any) -> tuple[Blueprint, dict[str, Any]]:
    from agent_platform_api.business.domain import CapabilityActionBinding

    parts: dict[str, Any] = {}
    entry = field("Action input")
    requirement = Requirement(
        id=stable("action-requirement"), kind=ResourceKind.CAPABILITY, description="external write"
    )
    capability = CapabilityReference(capability_id=stable("action-capability"), version=2)
    binding = ResourceBinding(
        requirement_id=requirement.id,
        reference=ResourceReference(
            resource_id=capability.capability_id, version=str(capability.version)
        ),
        confirmed_by=uuid4(),
        confirmed_at=datetime.now(UTC),
    )
    declaration = CapabilityDeclaration(
        id=stable("action-declaration"),
        version="1",
        name="Write record",
        kind="Action",
        input_fields=(entry.id,),
        output_fields=(),
        semantics="Write an external record",
        side_effects="External write",
        authorization=ResourceReference(resource_id=uuid4(), version="1"),
        intent="sync",
        capability_requirement_ids=(requirement.id,),
    )
    contract = action_contract()
    action = CapabilityActionBinding(
        declaration_id=declaration.id,
        capability=capability,
        contract=contract,
        service_identity_id=stable("identity"),
        input_mapping=MappingDefinition(
            fields=(
                FieldMapping(source=("fields", str(entry.id)), target="key"),
                FieldMapping(source=("caller", "user_id"), target="user"),
            )
        ),
    )
    parts.update(
        entry=entry,
        requirement=requirement,
        binding=binding,
        declaration=declaration,
        action=action,
    )
    parts.update(overrides)
    blueprint = Blueprint(
        schema_version="3",
        metadata=Metadata(name="External write", purpose="Write an external record"),
        requirements=(parts["requirement"],),
        bindings=(parts["binding"],),
        fields=(parts["entry"],),
        capabilities=(parts["declaration"],),
        runtime_definition=RuntimeDefinition(
            capability_actions=(parts["action"],),
            **({"capability_queries": parts["queries"]} if "queries" in parts else {}),
        ),
    )
    return blueprint, parts


def action_contract(**changes: Any) -> Any:
    from agent_platform_api.capability.contracts import (
        CapabilityContract,
        ProviderReference,
        ResultVerification,
        ValueSchema,
    )

    values: dict[str, Any] = {
        "kind": "Action",
        "semantics": "Write a controlled record",
        "side_effect": "external_write",
        "risk": "low",
        "classification": "Internal",
        "authorization_action": "action",
        "provider": ProviderReference(source_id=stable("source"), binding_id=uuid4(), revision=1),
        "environment": "TEST",
        "input_schema": ValueSchema(type="object"),
        "output_schema": ValueSchema(type="object"),
        "intent": "sync",
        "idempotency": "provider_key",
        "timeout_seconds": 5,
        "verification": ResultVerification(
            field_path=("status",),
            expected="created",
            query=CapabilityReference(capability_id=stable("verify"), version=1),
            query_input=MappingDefinition(
                fields=(FieldMapping(source=("request_key",), target="request_key"),)
            ),
            query_output=MappingDefinition(
                fields=(FieldMapping(source=("status",), target="status"),)
            ),
            query_correlation_path=("request_key",),
        ),
    }
    values.update(changes)
    return CapabilityContract(**values)


def test_a_complete_action_binding_validates_and_round_trips() -> None:
    blueprint, _ = action_parts()
    restored = Blueprint.model_validate_json(blueprint.model_dump_json())
    assert restored == blueprint
    dumped = restored.runtime_definition.model_dump(mode="json")  # type: ignore[union-attr]
    assert "capability_queries" not in dumped and len(dumped["capability_actions"]) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {
            "side_effect": "none",
            "kind": "Query",
            "authorization_action": "query",
            "idempotency": "none",
            "verification": None,
        },
        {"idempotency": "none", "verification": None},
        {"verification": None},
        {"environment": "PROD"},
        {"intent": "async"},
    ],
)
def test_action_contract_must_be_a_verified_idempotent_synchronous_test_write(
    changes: dict[str, Any],
) -> None:
    from agent_platform_api.business.domain import CapabilityActionBinding

    _, parts = action_parts()
    data = parts["action"].model_dump()
    with pytest.raises((ValidationError, ValueError)):
        data["contract"] = action_contract(**changes) if "kind" not in changes else data["contract"]
        if "kind" in changes:
            data["contract"] = {**data["contract"], **changes}
        CapabilityActionBinding.model_validate(data)


def test_action_contract_without_a_verification_query_is_rejected() -> None:
    from agent_platform_api.business.domain import CapabilityActionBinding
    from agent_platform_api.capability.contracts import ResultVerification

    _, parts = action_parts()
    data = parts["action"].model_dump()
    data["contract"] = action_contract(
        verification=ResultVerification(field_path=("status",), expected="created")
    ).model_dump()
    with pytest.raises(ValidationError, match="verification Query"):
        CapabilityActionBinding.model_validate(data)


def test_action_declaration_rules() -> None:
    _, parts = action_parts()
    query_kind = parts["declaration"].model_copy(update={"kind": "Query"})
    with pytest.raises(ValidationError, match="Action capability declaration"):
        action_parts(declaration=query_kind)
    wrong = parts["binding"].model_copy(
        update={"reference": ResourceReference(resource_id=uuid4(), version="2")}
    )
    with pytest.raises(ValidationError, match="exact capability requirement"):
        action_parts(binding=wrong)
    duplicate = parts["action"]
    data = action_parts()[0].model_dump(mode="json")
    data["runtime_definition"]["capability_actions"] = [
        duplicate.model_dump(mode="json"),
        duplicate.model_dump(mode="json"),
    ]
    with pytest.raises(ValidationError, match="more than once"):
        Blueprint.model_validate(data)


def test_one_declaration_cannot_be_both_an_external_query_and_an_external_action() -> None:
    blueprint, parts = build()
    action_blueprint, action = action_parts()
    data = action_blueprint.model_dump(mode="json")
    query = parts["query"].model_dump(mode="json")
    query["declaration_id"] = str(action["declaration"].id)
    data["runtime_definition"]["capability_queries"] = [query]
    with pytest.raises(ValidationError):
        Blueprint.model_validate(data)


def test_action_input_sources_are_declared_inputs_or_caller_identity_only() -> None:
    _, parts = action_parts()
    for source in (("fields", str(uuid4())), ("caller", "email"), ("task", "x")):
        mapping = MappingDefinition(fields=(FieldMapping(source=source, target="k"),))
        with pytest.raises(ValidationError, match="declared input or caller identity"):
            action_parts(action=parts["action"].model_copy(update={"input_mapping": mapping}))
    caller = MappingDefinition(
        fields=(FieldMapping(source=("caller", "organization_unit_ids"), target="units"),)
    )
    action_parts(action=parts["action"].model_copy(update={"input_mapping": caller}))


def test_external_actions_require_schema_three_or_later() -> None:
    blueprint, _ = action_parts()
    data = blueprint.model_dump(mode="json")
    data["schema_version"] = "2"
    with pytest.raises(ValidationError, match="schema version 3"):
        Blueprint.model_validate(data)
