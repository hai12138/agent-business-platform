"""Consumer-side ProviderAnalystResponse check. Prints only ok/code or the dumped object.

Completed model text that fails the platform validator is returned as a structural
`content_rejected` outcome (paths, error types, platform rule text; never model text),
so a metered, finished call is recorded as such instead of an unknown provider outcome.
"""

import json
import os
import sys
from typing import Any

site = os.environ.get("OFFLINE_PYTHON_SITE")
if site:
    sys.path.append(site)

from agent_platform_api.analyst.domain import (
    ProviderAnalystResponse,
    parse_provider_analyst_output,
)
from agent_platform_api.business.version import snapshot_hash
from pydantic import TypeAdapter

_SCHEMA_MAPS = {"properties", "$defs", "patternProperties", "dependentSchemas"}
_SCHEMA_LISTS = {"oneOf", "anyOf", "allOf", "prefixItems"}
_SCHEMA_SINGLE = {
    "items",
    "additionalProperties",
    "contains",
    "not",
    "if",
    "then",
    "else",
    "propertyNames",
}


def _without_annotations(value: Any) -> Any:
    if not isinstance(value, dict):
        return value
    result: dict[str, Any] = {}
    for key, item in value.items():
        if key in {"title", "description", "default", "examples"}:
            continue
        if key in _SCHEMA_MAPS:
            result[key] = {name: _without_annotations(schema) for name, schema in item.items()}
        elif key in _SCHEMA_LISTS:
            result[key] = [_without_annotations(schema) for schema in item]
        elif key in _SCHEMA_SINGLE:
            result[key] = _without_annotations(item)
        else:
            result[key] = item
    return result


def prompt_schema(value: Any) -> Any:
    """Expose union tags required by Python, while omitting display annotations.

    Pydantic field defaults do not select a discriminated-union branch. Its JSON
    Schema can nevertheless omit those tags from required, misleading a producer.
    Change only those branch requirements, never the authoritative DTO or validator.
    Property names and literal const/enum values are not schema keywords.
    """
    result = _without_annotations(value)

    def resolve(branch: Any) -> Any:
        seen: set[str] = set()
        while isinstance(branch, dict) and "$ref" in branch:
            ref = branch["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/$defs/") or ref in seen:
                return None
            seen.add(ref)
            branch = result
            for part in ref[2:].split("/"):
                if not isinstance(branch, dict):
                    return None
                branch = branch.get(part.replace("~1", "/").replace("~0", "~"))
        return branch

    def require_tags(schema: Any) -> None:
        if not isinstance(schema, dict):
            return
        discriminator = schema.get("discriminator")
        tag = discriminator.get("propertyName") if isinstance(discriminator, dict) else None
        if isinstance(tag, str):
            for choice in schema.get("oneOf", []):
                branch = resolve(choice)
                if isinstance(branch, dict) and tag in branch.get("properties", {}):
                    required = branch.get("required", [])
                    if tag not in required:
                        branch["required"] = [*required, tag]
        for key, item in schema.items():
            if key in _SCHEMA_MAPS:
                for child in item.values():
                    require_tags(child)
            elif key in _SCHEMA_LISTS:
                for child in item:
                    require_tags(child)
            elif key in _SCHEMA_SINGLE:
                require_tags(item)

    require_tags(result)
    return result


def main() -> int:
    mode = sys.argv[1]
    if mode == "schema":
        print(
            json.dumps(
                prompt_schema(TypeAdapter(ProviderAnalystResponse).json_schema()),
                allow_nan=False,
            )
        )
        return 0
    raw = sys.stdin.read()
    if mode == "hash":
        print(snapshot_hash(json.loads(raw)))
        return 0
    value = parse_provider_analyst_output(raw)
    print(json.dumps({"ok": True, "output": value.model_dump(mode="json")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
