# ruff: noqa: E501
"""Short-lived 问数 result cache: model version + normalised selection + caller scope."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from typing import Any
from uuid import UUID


def cache_key(
    version: UUID | str,
    selection: Mapping[str, Any],
    tenant: UUID | str | None,
    row_values: Mapping[str, Mapping[str, list[Any]]] | None,
    no_rows: bool,
) -> str:
    """Never shared across scopes: the tenant and the matched row rules' allowed values are keyed."""
    scope = {
        "tenant": str(tenant),
        "no_rows": no_rows,
        "rules": {
            a: {f: sorted(map(str, v)) for f, v in sorted(fs.items())}
            for a, fs in sorted((row_values or {}).items())
        },
    }
    body = {"version": str(version), "selection": _normal(selection), "scope": scope}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()
    ).hexdigest()


def _normal(selection: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "metrics": sorted(selection.get("metrics") or ()),
        "group_by": sorted(selection.get("group_by") or ()),
        "filters": sorted(
            json.dumps(f, sort_keys=True, default=str) for f in selection.get("filters") or ()
        ),
        "start": str(selection.get("start")) if selection.get("start") else None,
        "end": str(selection.get("end")) if selection.get("end") else None,
        "limit": selection.get("limit"),
        "explore": selection.get("explore"),
    }


class ResultCache:
    def __init__(self, capacity: int = 200, clock: Callable[[], float] = time.monotonic) -> None:
        self._items: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._capacity, self._clock, self._lock = capacity, clock, threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            hit = self._items.get(key)
            if hit is None:
                return None
            if hit[0] < self._clock():
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return hit[1]

    def put(self, key: str, value: Any, seconds: int) -> None:
        if seconds <= 0:
            return
        with self._lock:
            self._items[key] = (self._clock() + seconds, value)
            while len(self._items) > self._capacity:
                self._items.popitem(last=False)
