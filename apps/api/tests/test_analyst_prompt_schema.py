"""The analyst answer schema shown to the model (model-validation/validate_analyst.py)."""

import importlib.util
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from agent_platform_api.analyst.domain import AnalystResponse


def analyst_schema_module() -> Any:
    path = Path(__file__).parents[3] / "services/dsh-gateway/model-validation/validate_analyst.py"
    spec = importlib.util.spec_from_file_location("offline_analyst_schema", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("nested", [False, True])
def test_prompt_requires_union_tags_that_the_real_validator_cannot_default(nested: bool) -> None:
    adapter: TypeAdapter[AnalystResponse] = TypeAdapter(AnalystResponse)
    original = adapter.json_schema()
    value: dict[str, Any] = (
        {
            "kind": "interview",
            "interview": {
                "statement": "Synthetic metadata proposal",
                "operations": [{"value": {"name": "Synthetic demo", "purpose": "Offline only"}}],
            },
        }
        if nested
        else {"questions": ["Synthetic question?"]}
    )
    branch = "SetMetadata" if nested else "Questions"
    assert "kind" not in original["$defs"][branch]["required"]
    with pytest.raises(ValidationError) as rejected:
        adapter.validate_python(value)
    tag_errors = [
        error for error in rejected.value.errors() if error["type"] == "union_tag_not_found"
    ]
    assert len(tag_errors) == 1
    assert tag_errors[0]["loc"] == (("interview", "interview", "operations", 0) if nested else ())
    assert "kind" in analyst_schema_module().prompt_schema(original)["$defs"][branch]["required"]
    if nested:
        value["interview"]["operations"][0]["kind"] = "set_metadata"
    else:
        value["kind"] = "questions"
    assert adapter.validate_python(value).kind == value["kind"]


def test_analyst_schema_reduction_preserves_operations_and_named_fields(
    record_property: Callable[[str, object], None],
) -> None:
    module = analyst_schema_module()
    original = TypeAdapter(AnalystResponse).json_schema()
    reduced = module.prompt_schema(original)
    assert reduced["discriminator"] == original["discriminator"]
    assert reduced["oneOf"] == original["oneOf"]
    assert set(reduced["$defs"]) == set(original["$defs"])
    required_tags: dict[int, set[str]] = {}

    def tagged_branches(schema: Any) -> None:
        if isinstance(schema, dict):
            if "discriminator" in schema:
                tag = schema["discriminator"]["propertyName"]
                for member in schema["oneOf"]:
                    name = member["$ref"].removeprefix("#/$defs/")
                    required_tags.setdefault(id(original["$defs"][name]), set()).add(tag)
            for child in schema.values():
                tagged_branches(child)
        elif isinstance(schema, list):
            for child in schema:
                tagged_branches(child)

    tagged_branches(original)
    assert len(required_tags) >= 12  # questions/interview and all ten operation branches.

    # Every schema's validation constraints and every union member survive;
    # only annotations disappear and actual discriminator requirements become explicit.
    def compare(before: Any, after: Any, named: bool = False) -> None:
        if isinstance(before, dict):
            permitted = set() if named else {"title", "description", "default", "examples"}
            tags = required_tags.get(id(before), set())
            assert set(after) == (set(before) - permitted) | ({"required"} if tags else set())
            for key in after:
                if key == "required" and tags:
                    required = before.get(key, [])
                    assert after[key] == [*required, *sorted(tags - set(required))]
                    continue
                compare(
                    before[key],
                    after[key],
                    not named
                    and key in {"properties", "$defs", "patternProperties", "dependentSchemas"},
                )
        elif isinstance(before, list):
            assert len(before) == len(after)
            for left, right in zip(before, after, strict=True):
                compare(left, right)
        else:
            assert before == after

    compare(original, reduced)
    assert len(json.dumps(reduced)) < len(json.dumps(original))
    record_property(
        "schema_metrics",
        json.dumps(
            {
                "before_bytes": len(
                    json.dumps(original, ensure_ascii=False, separators=(",", ":")).encode()
                ),
                "after_bytes": len(
                    json.dumps(reduced, ensure_ascii=False, separators=(",", ":")).encode()
                ),
                "definitions_before": len(original["$defs"]),
                "definitions_after": len(reduced["$defs"]),
            }
        ),
    )
    assert module.prompt_schema(
        {
            "properties": {
                "title": {"type": "string", "title": "Display label"},
                "default": {"const": "fixed"},
            },
            "required": ["title", "default"],
        }
    ) == {
        "properties": {"title": {"type": "string"}, "default": {"const": "fixed"}},
        "required": ["title", "default"],
    }


def test_prompt_tags_cover_inline_refs_and_nested_arrays_without_changing_optional_defaults() -> (
    None
):
    literal = {
        "discriminator": {"propertyName": "kind"},
        "oneOf": [
            {
                "properties": {"kind": {"const": "literal"}},
            }
        ],
    }
    schema = {
        "$defs": {
            "Choice/with~escape": {
                "properties": {
                    "kind": {"const": "tagged", "default": "tagged"},
                    "optional": {"type": "string", "default": "unchanged"},
                }
            },
            "Alias": {"$ref": "#/$defs/Choice~1with~0escape"},
            "Unused": {"properties": {"kind": {"default": "optional", "type": "string"}}},
        },
        "type": "array",
        "items": {
            "discriminator": {"propertyName": "kind"},
            "oneOf": [
                {"$ref": "#/$defs/Alias"},
                {"type": "object", "properties": {"kind": {"const": "inline"}}},
            ],
        },
        "const": literal,
    }
    before = json.dumps(schema, sort_keys=True)
    reduced = analyst_schema_module().prompt_schema(schema)
    assert reduced["$defs"]["Choice/with~escape"]["required"] == ["kind"]
    assert reduced["items"]["oneOf"][1]["required"] == ["kind"]
    assert "required" not in reduced["$defs"]["Unused"]
    assert reduced["$defs"]["Choice/with~escape"]["properties"]["optional"] == {"type": "string"}
    assert reduced["const"] == literal
    assert json.dumps(schema, sort_keys=True) == before
    assert analyst_schema_module().prompt_schema(reduced) == reduced
