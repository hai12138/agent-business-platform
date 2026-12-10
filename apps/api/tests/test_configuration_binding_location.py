"""A binding read follows the saved model's location (the stored row is always cloud)."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from agent_platform_api.provider_execution import configuration_binding as module

STORED = {
    "name": "Exact model configuration",
    "scope": "platform",
    "pool": "platform_ai",
    "environment": "TEST",
    "agent_id": None,
    "parent_policy": None,
    "bindings": {},
    "limits": {},
    "data_location": "cloud",
    "cloud_fallback": False,
}


@pytest.mark.parametrize(
    ("saved", "expected"), [("local", "local"), ("cloud", "cloud"), (None, "cloud")]
)
def test_read_follows_the_saved_model_location(
    monkeypatch: pytest.MonkeyPatch, saved: str | None, expected: str
) -> None:
    now = datetime.now(UTC)
    row = (STORED, uuid4(), uuid4(), now, False, saved)

    class Connection:
        def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
            return SimpleNamespace(fetchone=lambda: row)

    @contextmanager
    def fake(dsn: str):  # type: ignore[no-untyped-def]
        yield Connection()

    monkeypatch.setattr(module, "platform_connection", fake)
    record = module.ConfigurationBindings("postgresql://unused").read(uuid4())
    assert record is not None
    assert record.configuration.data_location == expected  # type: ignore[union-attr]
