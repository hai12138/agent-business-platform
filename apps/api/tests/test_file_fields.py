from uuid import uuid4

import pytest

from agent_platform_api.business.domain import DataField
from agent_platform_api.runtime.domain import RuntimeValidationError
from agent_platform_api.runtime.fields import validate_fields


def file_field(required: bool = False) -> DataField:
    return DataField.model_validate(
        {
            "id": str(uuid4()),
            "name": "简历附件",
            "code": None,
            "field_type": "file",
            "required": required,
            "classification": "Internal",
            "validation": {
                "minimum": None,
                "maximum": None,
                "min_length": None,
                "max_length": None,
                "choices": [],
            },
            "source": {
                "kind": "PlatformOwned",
                "source": None,
                "external_key": None,
                "sync_direction": None,
            },
            "egress_policy": None,
        }
    )


def test_file_value_must_be_an_attachment_of_this_instance() -> None:
    field, attachment = file_field(), str(uuid4())
    values = {str(field.id): attachment}
    validate_fields((field,), values, attachments=lambda value: value == attachment)
    with pytest.raises(RuntimeValidationError, match="attachment_not_on_instance"):
        validate_fields((field,), values, attachments=lambda _value: False)


def test_file_value_without_instance_context_is_rejected() -> None:
    field = file_field()
    with pytest.raises(RuntimeValidationError, match="file_field_requires_instance"):
        validate_fields((field,), {str(field.id): str(uuid4())})


@pytest.mark.parametrize("value", ["not-a-uuid", 7, True])
def test_file_value_must_be_a_uuid_string(value: object) -> None:
    field = file_field()
    with pytest.raises(RuntimeValidationError, match="invalid_field_type"):
        validate_fields((field,), {str(field.id): value}, attachments=lambda _v: True)  # type: ignore[dict-item]


def test_required_and_optional_file_fields_keep_the_missing_value_rules() -> None:
    required, optional = file_field(True), file_field(False)
    validate_fields((optional,), {}, attachments=lambda _v: True)
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        validate_fields((required,), {})
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        validate_fields((required,), {str(required.id): None}, attachments=lambda _v: True)
