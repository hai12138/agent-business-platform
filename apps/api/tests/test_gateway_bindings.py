"""Gateway binding set from the database and the in-flight predicate."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from agent_platform_api.agent.gateway_bindings import (
    IN_FLIGHT_WINDOW_SECONDS,
    bindings_from_rows,
    dispatch_in_flight,
)


def test_bindings_are_stable_deduplicated_and_mapped_by_declaration_kind() -> None:
    a, b = str(uuid4()), str(uuid4())
    rows = [(b, "1", "action"), (a, "1", "query"), (a, "1", "query"), (b, "2", "action")]
    bindings = bindings_from_rows(rows)
    assert bindings == sorted(
        bindings, key=lambda row: (row["capability_id"], row["capability_version"])
    )
    assert len(bindings) == 3
    assert {x["tool"] for x in bindings if x["mode"] == "query"} == {"platform_query"}
    assert {x["tool"] for x in bindings if x["mode"] == "action"} == {"platform_action"}
    assert bindings_from_rows(list(reversed(rows))) == bindings


def test_unknown_kind_or_conflicting_mode_is_refused() -> None:
    capability = str(uuid4())
    with pytest.raises(ValueError, match="kind_unknown"):
        bindings_from_rows([(capability, "1", "tool")])
    with pytest.raises(ValueError, match="mode_conflict"):
        bindings_from_rows([(capability, "1", "query"), (capability, "1", "action")])


class Connection:
    def __init__(self, count: int) -> None:
        self.count, self.calls = count, []

    def execute(self, sql: str, params: Any = None) -> Any:
        self.calls.append((sql, params))
        return SimpleNamespace(fetchone=lambda: (self.count,))


def test_in_flight_predicate_counts_recent_unfinished_query_and_action_dispatches() -> None:
    quiet, busy = Connection(0), Connection(2)
    assert dispatch_in_flight(quiet) is False and dispatch_in_flight(busy) is True
    sql, params = busy.calls[-1]
    assert (
        "query_receipts" in sql and "action_executions" in sql and "r.invocation_id IS NULL" in sql
    )
    assert params == (IN_FLIGHT_WINDOW_SECONDS, IN_FLIGHT_WINDOW_SECONDS)
