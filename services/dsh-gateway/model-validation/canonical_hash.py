"""Transport adapter for the existing snapshot_hash. It does not format numbers itself."""

import json
import math
import struct
import sys

from agent_platform_api.business.version import snapshot_hash

LIMIT = 1_048_576
SAFE = 2**53 - 1


def revive(value):
    if isinstance(value, dict):
        if set(value) == {"$f"}:
            raw = bytes.fromhex(value["$f"])
            if len(raw) != 8:
                raise ValueError("float-width")
            number = struct.unpack("!d", raw)[0]
            if not math.isfinite(number):
                raise ValueError("non-json-number")
            if math.copysign(1.0, number) < 0 and number == 0.0:
                return -0.0
            if number.is_integer() and abs(number) <= SAFE:
                return int(number)
            return number
        if "$f" in value:
            raise ValueError("float-shape")
        return {key: revive(item) for key, item in value.items()}
    if isinstance(value, list):
        return [revive(item) for item in value]
    if value is None or isinstance(value, (str, bool)):
        return value
    raise ValueError("raw-number" if isinstance(value, (int, float)) else "type")


def main() -> int:
    raw = sys.stdin.buffer.read(LIMIT + 1)
    if len(raw) > LIMIT:
        return 2
    try:
        value = revive(json.loads(raw))
    except (ValueError, json.JSONDecodeError, struct.error, UnicodeError):
        return 2
    if not isinstance(value, dict):
        return 2
    sys.stdout.write(snapshot_hash(value))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
