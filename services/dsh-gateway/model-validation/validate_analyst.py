"""Consumer-side AnalystResponse check. Prints only ok/code or the dumped object."""

import json
import os
import sys

site = os.environ.get("OFFLINE_PYTHON_SITE")
if site:
    sys.path.append(site)

from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.business.version import snapshot_hash
from pydantic import TypeAdapter, ValidationError


def main() -> int:
    mode = sys.argv[1]
    if mode == "schema":
        print(json.dumps(TypeAdapter(AnalystResponse).json_schema(), allow_nan=False))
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
    print(json.dumps({"ok": True, "output": value.model_dump(mode="json")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
