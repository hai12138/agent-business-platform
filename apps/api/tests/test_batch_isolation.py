"""A pre-claim rejection does not block the rest of the same worker round."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.batch_isolation import run_round


class _Poll:
    def __init__(self, rows: tuple[SimpleNamespace, ...]) -> None:
        self.rows = rows
        self.calls: list[object] = []

    def fetch(self, limit: int, after: object = None) -> tuple[SimpleNamespace, ...]:
        self.calls.append(after)
        start = 0
        if after is not None:
            start = next(index for index, row in enumerate(self.rows) if row.id == after) + 1
        return self.rows[start:start + 1][:limit]


def test_a_rejected_head_does_not_block_the_next_item() -> None:
    blocked, later = SimpleNamespace(id=uuid4()), SimpleNamespace(id=uuid4())
    poll = _Poll((blocked, later))
    ran: list[object] = []

    def run(item: SimpleNamespace) -> str:
        ran.append(item.id)
        if item.id == blocked.id:
            raise AgentError("unavailable")
        return "done"

    batch = run_round(poll.fetch, run, (AgentError, AccessDeniedError), 2)
    assert tuple(batch) == ("done",)
    assert tuple((item.id, item.status) for item in batch.rejected) == (
        (blocked.id, "rejected"),
    )
    assert ran == [blocked.id, later.id]
    assert poll.calls == [None, blocked.id]


def test_an_infrastructure_error_still_stops_the_round() -> None:
    broken, later = SimpleNamespace(id=uuid4()), SimpleNamespace(id=uuid4())
    poll = _Poll((broken, later))
    ran: list[object] = []

    def run(item: SimpleNamespace) -> str:
        ran.append(item.id)
        raise RuntimeError("database")

    with pytest.raises(RuntimeError, match="database"):
        run_round(poll.fetch, run, (AgentError,), 2)
    assert ran == [broken.id]
