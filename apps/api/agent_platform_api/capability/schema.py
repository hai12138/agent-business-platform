import math

from .contracts import ValueSchema
from .errors import CapabilityError


def validate_payload(schema: ValueSchema, value: object, depth: int = 0) -> None:
    """Closed schema validation shared by provider/runtime services; no coercion or expressions."""
    if depth > 16:
        raise CapabilityError("schema_depth_exceeded")
    kind = schema.type
    if kind == "object":
        if (
            not isinstance(value, dict)
            or len(value) > 100
            or any(not isinstance(k, str) for k in value)
        ):
            raise CapabilityError("schema_mismatch")
        if not set(schema.required) <= set(value) or set(value) - set(schema.properties):
            raise CapabilityError("schema_mismatch")
        for key, item in value.items():
            validate_payload(schema.properties[key], item, depth + 1)
    elif kind == "array":
        if not isinstance(value, list) or len(value) > schema.maxItems or schema.items is None:
            raise CapabilityError("schema_mismatch")
        for item in value:
            validate_payload(schema.items, item, depth + 1)
    elif kind == "string":
        if not isinstance(value, str) or len(value) > schema.maxLength or "\x00" in value:
            raise CapabilityError("schema_mismatch")
    elif kind in ("integer", "number"):
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise CapabilityError("schema_mismatch")
        if kind == "integer" and not isinstance(value, int):
            raise CapabilityError("schema_mismatch")
        if isinstance(value, float) and not math.isfinite(value):
            raise CapabilityError("schema_mismatch")
        if isinstance(value, int) and value.bit_length() > 63:
            raise CapabilityError("schema_mismatch")
    elif kind == "boolean" and not isinstance(value, bool):
        raise CapabilityError("schema_mismatch")
    elif kind == "null" and value is not None:
        raise CapabilityError("schema_mismatch")
