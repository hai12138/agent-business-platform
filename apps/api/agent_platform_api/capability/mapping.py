from typing import Literal, Self

from pydantic import Field, JsonValue, model_validator

from .errors import CapabilityError
from .models import ContractModel


class FieldMapping(ContractModel):
    source: tuple[str | int, ...] = Field(min_length=1, max_length=12)
    target: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00]+$")
    transform: Literal["identity", "trim", "mask_phone"] = "identity"
    required: bool = True

    @model_validator(mode="after")
    def bounded_path(self) -> Self:
        for part in self.source:
            if isinstance(part, int):
                if type(part) is not int or not 0 <= part <= 10000:
                    raise ValueError("bounded array index required")
            elif not part or len(part) > 100 or "\x00" in part:
                raise ValueError("bounded field name required")
        return self


class MappingDefinition(ContractModel):
    fields: tuple[FieldMapping, ...] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_targets(self) -> Self:
        if len({item.target for item in self.fields}) != len(self.fields):
            raise ValueError("duplicate mapping target")
        return self


class MappingService:
    """Bounded projection and transformations only; no expressions or invented fallback values."""

    def apply(self, definition: MappingDefinition, value: JsonValue) -> dict[str, JsonValue]:
        definition = MappingDefinition.model_validate(definition.model_dump(mode="json"))
        result: dict[str, JsonValue] = {}
        for mapping in definition.fields:
            current = value
            missing = False
            for part in mapping.source:
                if isinstance(part, str) and isinstance(current, dict):
                    if part not in current:
                        missing = True
                        break
                    current = current[part]
                elif isinstance(part, int) and isinstance(current, list):
                    if part >= len(current):
                        missing = True
                        break
                    current = current[part]
                else:
                    raise CapabilityError("mapping_type")
            if missing:
                if mapping.required:
                    raise CapabilityError("mapping_required_field")
                continue
            if mapping.transform != "identity":
                if not isinstance(current, str):
                    raise CapabilityError("mapping_type")
                if mapping.transform == "trim":
                    current = current.strip()
                else:
                    # Never return an unmasked short/malformed string on a masking path.
                    if not 8 <= len(current) <= 20 or not current.lstrip("+").isdigit():
                        raise CapabilityError("mapping_type")
                    current = current[:3] + "****" + current[-4:]
            result[mapping.target] = current
        return result
