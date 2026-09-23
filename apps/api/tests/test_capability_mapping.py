import pytest

from agent_platform_api.capability.errors import CapabilityError
from agent_platform_api.capability.mapping import FieldMapping, MappingDefinition, MappingService


def test_explicit_mapping_trims_masks_and_omits_unselected_values() -> None:
    mapping = MappingDefinition(
        fields=(
            FieldMapping(source=("name",), target="fullName", transform="trim"),
            FieldMapping(
                source=("phone",), target="mobile", transform="mask_phone", required=False
            ),
        )
    )
    result = MappingService().apply(
        mapping, {"name": " Example ", "phone": "18812347766", "private": "not selected"}
    )
    assert result == {"fullName": "Example", "mobile": "188****7766"}
    assert MappingService().apply(mapping, {"name": " Example "}) == {"fullName": "Example"}
    with pytest.raises(CapabilityError, match="mapping_required_field"):
        MappingService().apply(mapping, {"phone": "18812347766"})
    with pytest.raises(CapabilityError, match="mapping_type"):
        MappingService().apply(mapping, {"name": 12})


def test_mapping_selects_reviewed_nested_fields_without_expressions_or_default_values() -> None:
    from pydantic import ValidationError

    mapping = MappingDefinition(fields=(FieldMapping(source=("rows", 0, "id"), target="recordId"),))
    assert MappingService().apply(mapping, {"rows": [{"id": "r-1"}]}) == {"recordId": "r-1"}
    with pytest.raises(CapabilityError):
        MappingService().apply(mapping, {"rows": []})
    with pytest.raises(ValidationError):
        MappingDefinition.model_validate(
            {"fields": [{"source": ["id"], "target": "id", "transform": "eval"}]}
        )
    with pytest.raises(ValidationError):
        MappingDefinition(
            fields=(
                FieldMapping(source=("id",), target="same"),
                FieldMapping(source=("other",), target="same"),
            )
        )
