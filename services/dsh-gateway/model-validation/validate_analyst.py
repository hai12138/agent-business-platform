"""Consumer-side AnalystResponse check. Prints only ok/code or the dumped object."""

import json
import os
import sys
from typing import Any

site = os.environ.get("OFFLINE_PYTHON_SITE")
if site:
    sys.path.append(site)

from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.business.version import snapshot_hash
from pydantic import TypeAdapter, ValidationError


def prompt_schema(value: Any) -> Any:
    """Remove display annotations only; preserve every validator and operation.

    Property/definition names are not schema keywords: a business field named
    `title` or `default` must survive. Full Python validation remains authoritative.
    """
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in {"title", "description", "default", "examples"}:
            continue
        if key in {"properties", "$defs", "patternProperties", "dependentSchemas"}:
            result[key] = {name: prompt_schema(schema) for name, schema in item.items()}
        elif key in {"oneOf", "anyOf", "allOf", "prefixItems"}:
            result[key] = [prompt_schema(schema) for schema in item]
        elif key in {
            "items",
            "additionalProperties",
            "contains",
            "not",
            "if",
            "then",
            "else",
            "propertyNames",
        }:
            result[key] = prompt_schema(item)
        else:
            result[key] = item
    return result


def main() -> int:
    mode = sys.argv[1]
    if mode == "schema":
        print(
            json.dumps(prompt_schema(TypeAdapter(AnalystResponse).json_schema()), allow_nan=False)
        )
        return 0
    raw = sys.stdin.read()
    if mode == "hash":
        print(snapshot_hash(json.loads(raw)))
        return 0
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        print(json.dumps({"ok": False, "code": "invalid_json"}))
        return 0
    try:
        value: AnalystResponse = TypeAdapter(AnalystResponse).validate_python(payload)
    except ValidationError:
        print(json.dumps({"ok": False, "code": "schema"}))
        return 0
    print(json.dumps({"ok": True, "output": value.model_dump(mode="json")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
