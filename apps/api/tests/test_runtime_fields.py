from uuid import uuid4

import pytest

from agent_platform_api.business.domain import (
    DataField,
    FieldValidation,
    ResourceReference,
    SourceAuthority,
)
from agent_platform_api.runtime.domain import FieldValue, RuntimeValidationError
from agent_platform_api.runtime.fields import validate_fields


def test_runtime_fields_enforce_version_types_bounds_required_and_source_authority() -> None:
    identifier = uuid4()
    field = DataField(
        id=identifier,
        name="Quantity",
        field_type="integer",
        required=True,
        source=SourceAuthority(kind="PlatformOwned"),
        validation=FieldValidation(minimum=1, maximum=5),
    )
    validate_fields((field,), {str(identifier): 3})
    for invalid in (
        {},
        {str(identifier): None},
        {str(identifier): True},
        {str(identifier): 0},
        {str(identifier): 6},
        {str(identifier): "3"},
        {str(uuid4()): 3},
    ):
        with pytest.raises(RuntimeValidationError):
            validate_fields((field,), invalid)


@pytest.mark.parametrize(
    "kind, valid, invalid",
    [
        ("text", "done", "too long"),
        ("decimal", 2.5, True),
        ("boolean", False, "false"),
        ("date", "2026-09-23", "2026-02-30"),
        ("datetime", "2026-09-23T10:00:00+08:00", "2026-09-23T10:00:00"),
        ("choice", "accepted", "unknown"),
    ],
)
def test_dynamic_values_are_validated_without_business_specific_logic(
    kind: str, valid: FieldValue, invalid: FieldValue
) -> None:
    field = DataField.model_validate(
        {
            "id": str(uuid4()),
            "name": "Generic",
            "field_type": kind,
            "source": {"kind": "PlatformOwned"},
            "validation": {"max_length": 4}
            if kind == "text"
            else ({"choices": ["accepted", "rejected"]} if kind == "choice" else {}),
        }
    )
    validate_fields((field,), {str(field.id): valid})
    with pytest.raises(RuntimeValidationError):
        validate_fields((field,), {str(field.id): invalid})


def test_client_cannot_replace_an_external_authoritative_field() -> None:
    field = DataField(
        id=uuid4(),
        name="External",
        field_type="text",
        source=SourceAuthority(
            kind="Snapshot",
            source=ResourceReference(resource_id=uuid4(), version="1"),
            external_key="value",
        ),
    )
    with pytest.raises(RuntimeValidationError, match="source"):
        validate_fields((field,), {str(field.id): "forged source data"})
