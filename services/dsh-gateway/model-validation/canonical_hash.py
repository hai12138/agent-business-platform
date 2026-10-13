"""Hash bounded UTF-8 JSON with the existing platform canonical implementation."""

import json
import math
import sys

from agent_platform_api.business.version import snapshot_hash

LIMIT = 1_048_576


def finite_float(raw: str) -> float:
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("non-json-number")
    return value


def reject_constant(_raw: str):
    raise ValueError("non-json-number")


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate-key")
        value[key] = item
    return value


def main() -> int:
    raw = sys.stdin.buffer.read(LIMIT + 1)
    if len(raw) > LIMIT:
        return 2
    try:
        value = json.loads(
            raw.decode("utf-8"),
            parse_float=finite_float,
            parse_constant=reject_constant,
            object_pairs_hook=unique_object,
        )
        if not isinstance(value, dict):
            return 2
        digest = snapshot_hash(value)
    except (ValueError, UnicodeError, RecursionError):
        return 2
    sys.stdout.write(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
