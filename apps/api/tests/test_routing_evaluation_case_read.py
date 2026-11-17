from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_evaluation import AgentRoutingEvaluations


def service(finished: set[int], cases: int = 3) -> AgentRoutingEvaluations:
    built = AgentRoutingEvaluations.__new__(AgentRoutingEvaluations)
    run = SimpleNamespace(id=uuid4(), cases=tuple(range(cases)))
    built._owned = lambda *_a, **_k: run  # type: ignore[method-assign]
    built.repository = SimpleNamespace(  # type: ignore[assignment]
        transaction=nullcontext,
        results=lambda _id: tuple(SimpleNamespace(case_index=i) for i in sorted(finished)),
    )
    return built


def test_a_finished_case_of_a_running_evaluation_can_be_read() -> None:
    built = service({0, 2})
    run, result = built._finished_case(uuid4(), 2, subject=object(), trace_id=uuid4())  # type: ignore[arg-type]
    assert result.case_index == 2 and len(run.cases) == 3
    with pytest.raises(AgentError, match="routing_evaluation_run_incomplete"):
        built._finished_case(uuid4(), 1, subject=object(), trace_id=uuid4())  # type: ignore[arg-type]
    with pytest.raises(AgentError, match="routing_evaluation_case_not_found"):
        built._finished_case(uuid4(), 9, subject=object(), trace_id=uuid4())  # type: ignore[arg-type]


def test_continuing_a_case_still_needs_the_whole_run_to_be_complete() -> None:
    built = service({0})
    with pytest.raises(AgentError, match="routing_evaluation_run_incomplete"):
        built._completed_case(uuid4(), 0, subject=object(), trace_id=uuid4())  # type: ignore[arg-type]
