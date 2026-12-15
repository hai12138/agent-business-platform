"""A compact, lossless rendering of an output schema for the prompt.

The only difference from `json.dumps(schema)` is the JSON separators (no spaces after `,` and `:`).
Every key, title, description and constraint is kept, in pydantic's deterministic key order, so the
text is byte-stable across calls and a provider's prefix cache keeps matching. Losslessness is
`json.loads(schema_text(schema)) == schema`."""

from __future__ import annotations

import json
from typing import Any


def schema_text(schema: dict[str, Any], *, compact: bool = True) -> str:
    if compact:
        return json.dumps(schema, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return json.dumps(schema, ensure_ascii=False, allow_nan=False)
