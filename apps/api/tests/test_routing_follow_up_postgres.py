from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_agent_assembly_integrity import assembled_agent as assembled_agent  # noqa: F401
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority  # noqa: F401
from test_agent_entry_configuration import entry_database as entry_database  # noqa: F401
from test_agent_invocation_integrity import stored_invocation as stored_invocation  # noqa: F401
from test_agent_invocations import (
    agent_invocation_database as agent_invocation_database,  # noqa: F401
)
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_conversation_routing import routing_database as routing_database  # noqa: F401
from test_conversation_service import conversation_database as conversation_database  # noqa: F401
from test_conversation_turns import turn_database as turn_database  # noqa: F401
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationCase,
)
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.agent_routing_evaluation_migrations import (
    AgentRoutingEvaluationMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_evidence_migrations import (
    AgentRuntimeEvidenceMigrationRunner,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def routing_evaluation_database(agent_invocation_database: str) -> Iterator[str]:
    evidence = AgentRuntimeEvidenceMigrationRunner(agent_invocation_database)
    evaluation = AgentRoutingEvaluationMigrationRunner(agent_invocation_database)
    evidence.up()
    evaluation.up()
    try:
        yield agent_invocation_database
    finally:
        evaluation.down()
        evidence.down()


from test_routing_evaluation_postgres import (  # noqa: E402
    Setup,
    build,
    count,
    request_for,
)

from agent_platform_api.agent.router import IntentClassification as _IC  # noqa: E402
from agent_platform_api.agent.routing_evaluation_domain import (  # noqa: E402
    CaseMessageRequest,
    CaseOverrideRequest,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


class FollowUpModel:
    """First message asks for details; the complete follow-up selects the capability."""

    def __init__(self, selected: UUID) -> None:
        self.selected, self.seen = selected, []  # type: ignore[var-annotated]

    def classify(self, context: object) -> _IC:
        text = context.layers[5].text  # type: ignore[attr-defined]
        self.seen.append(text)
        if text.startswith("完整"):
            return _IC(matching_publication_ids=(self.selected,))
        if text == "boom":
            raise RuntimeError("secret")
        return _IC(clarification="请补充")


def with_cases(setup: Setup, cases: list[tuple[str, UUID | None, str | None]], key: str):  # type: ignore[no-untyped-def]
    request = request_for(setup, [(u, e) for u, e, _ in cases], key)
    return request.model_copy(
        update={
            "cases": tuple(
                case.model_copy(update={"follow_up": f})
                for case, (_, _, f) in zip(request.cases, cases, strict=True)
            )
        }
    )


def test_follow_up_runs_one_extra_call_passes_after_follow_up_and_overrides_work(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    from test_routing_evaluation_postgres import ScriptedIntentModel  # noqa: F401

    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    other = entry_authority.assembly.source.other
    first = setup.publications[0]
    model = FollowUpModel(first)
    # swap the scripted model for the follow-up model
    binding = setup.services.routing_evaluations.model_policies
    original = binding.resolve

    def resolve(*args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        resolved = original(*args, **kwargs)
        return resolved.model_copy(update={}) if False else _Wrapped(resolved, model)

    class _Wrapped:
        def __init__(self, inner: object, scripted: FollowUpModel) -> None:
            self.inner, self.scripted = inner, scripted

        def __getattr__(self, name: str) -> object:
            return getattr(self.inner, name)

        def classify(self, context: object) -> _IC:
            return self.scripted.classify(context)

    binding.resolve = resolve  # type: ignore[method-assign,assignment]
    cases = [
        ("要办理", first, "完整：我要办理这一步"),
        ("要办理2", first, None),
        ("天气", None, "完整：不会用到"),
    ]
    run = setup.services.routing_evaluations.request(
        setup.configuration_id, with_cases(setup, cases, "fu-1"), subject=owner, trace_id=uuid4()
    )
    assert run.cases[2].follow_up == "完整：不会用到"
    worker = AgentRoutingEvaluationWorker(
        setup.services.routing_evaluations, setup.services.invocations.routing
    )
    results = worker.run(run.id)
    assert [item.verdict for item in results] == ["passed_after_follow_up", "failed", "passed"]
    assert model.seen == ["要办理", "完整：我要办理这一步", "要办理2", "天气"]
    assert results[0].follow_up_outcome == "single_match"
    assert results[0].follow_up_selected_publication_ids == (first,)
    assert results[0].follow_up_turn_id is not None and results[1].follow_up_turn_id is None
    service = setup.services.routing_evaluations
    view = service.read(run.id, subject=owner, trace_id=uuid4())
    assert [item.verdict_effective for item in view.results] == [
        "passed_after_follow_up",
        "failed",
        "passed",
    ]
    assert view.summary.passed == 2 and view.summary.passed_after_follow_up == 1
    assert view.summary.manual_passed == 0 and view.results[0].category == "passed"

    # conversation view: initial then follow-up turn, in order, with the clarification text
    conversation = service.case_conversation(run.id, 0, subject=owner, trace_id=uuid4())
    assert [item.kind for item in conversation.items] == ["initial", "follow_up"]
    assert conversation.items[0].outcome == "clarification_required"
    assert conversation.items[0].clarification == "请补充"
    assert conversation.items[1].outcome == "single_match" and conversation.items[1].selected_names
    with pytest.raises(AccessDeniedError):
        service.case_conversation(run.id, 0, subject=other, trace_id=uuid4())

    # manual override: only failed/error, immutable, revokable
    with pytest.raises(AgentError, match="routing_evaluation_override_not_allowed"):
        service.override(
            run.id,
            0,
            CaseOverrideRequest(action="pass", reason="x", idempotency_key="o0"),
            subject=owner,
            trace_id=uuid4(),
        )
    with pytest.raises(AgentError, match="routing_evaluation_override_not_allowed"):
        service.override(
            run.id,
            1,
            CaseOverrideRequest(action="revoke", reason="x", idempotency_key="o1"),
            subject=owner,
            trace_id=uuid4(),
        )
    with pytest.raises(AccessDeniedError):
        service.override(
            run.id,
            1,
            CaseOverrideRequest(action="pass", reason="x", idempotency_key="o2"),
            subject=other,
            trace_id=uuid4(),
        )
    done = service.override(
        run.id,
        1,
        CaseOverrideRequest(action="pass", reason="人工确认可用", idempotency_key="o3"),
        subject=owner,
        trace_id=uuid4(),
    )
    assert (
        service.override(
            run.id,
            1,
            CaseOverrideRequest(action="pass", reason="人工确认可用", idempotency_key="o3"),
            subject=owner,
            trace_id=uuid4(),
        )
        == done
    )
    with pytest.raises(AgentError, match="routing_evaluation_override_idempotency_conflict"):
        service.override(
            run.id,
            1,
            CaseOverrideRequest(action="pass", reason="另一个理由", idempotency_key="o3"),
            subject=owner,
            trace_id=uuid4(),
        )
    with pytest.raises(AgentError, match="routing_evaluation_override_not_allowed"):
        service.override(
            run.id,
            1,
            CaseOverrideRequest(action="pass", reason="again", idempotency_key="o4"),
            subject=owner,
            trace_id=uuid4(),
        )
    view = service.read(run.id, subject=owner, trace_id=uuid4())
    assert view.results[1].verdict_effective == "manual_passed" and view.results[1].override == done
    assert view.summary.manual_passed == 1 and view.summary.passed == 3 and view.summary.failed == 0
    assert view.results[1].verdict == "failed"
    service.override(
        run.id,
        1,
        CaseOverrideRequest(action="revoke", reason="撤销", idempotency_key="o5"),
        subject=owner,
        trace_id=uuid4(),
    )
    view = service.read(run.id, subject=owner, trace_id=uuid4())
    assert view.results[1].verdict_effective == "failed" and view.summary.manual_passed == 0
    assert count(routing_evaluation_database, "platform_agent.routing_evaluation_overrides") == 2
    with psycopg.connect(routing_evaluation_database) as connection:
        for table in ("routing_evaluation_overrides",):
            with pytest.raises(psycopg.Error):
                connection.execute(f"DELETE FROM platform_agent.{table}")  # noqa: S608
            connection.rollback()
            with pytest.raises(psycopg.Error):
                connection.execute(f"UPDATE platform_agent.{table} SET reason='x'")  # noqa: S608
            connection.rollback()

    # chat: owner only, one pending turn per case, routed by the worker, linked
    link = service.post_message(
        run.id,
        1,
        CaseMessageRequest(text="完整：继续", idempotency_key="c1"),
        subject=owner,
        trace_id=uuid4(),
    )
    assert (
        service.post_message(
            run.id,
            1,
            CaseMessageRequest(text="完整：继续", idempotency_key="c1"),
            subject=owner,
            trace_id=uuid4(),
        )
        == link
    )
    with pytest.raises(AgentError, match="routing_evaluation_chat_pending"):
        service.post_message(
            run.id,
            1,
            CaseMessageRequest(text="再来", idempotency_key="c2"),
            subject=owner,
            trace_id=uuid4(),
        )
    with pytest.raises(AccessDeniedError):
        service.post_message(
            run.id,
            1,
            CaseMessageRequest(text="x", idempotency_key="c3"),
            subject=other,
            trace_id=uuid4(),
        )
    before = len(model.seen)
    worker.run_chat(link.id)
    assert model.seen[before:] == ["完整：继续"]
    worker.run_chat(link.id)
    assert len(model.seen) == before + 1
    pending = service.case_conversation(run.id, 1, subject=owner, trace_id=uuid4())
    assert [item.kind for item in pending.items] == ["initial", "chat"]
    assert pending.items[1].state == "completed" and pending.items[1].outcome == "single_match"
    assert service.read(run.id, subject=owner, trace_id=uuid4()).results[1].verdict == "failed"
    service.post_message(
        run.id,
        1,
        CaseMessageRequest(text="再来", idempotency_key="c2"),
        subject=owner,
        trace_id=uuid4(),
    )
    assert count(routing_evaluation_database, "platform_agent.routing_evaluation_chat_turns") == 2


def test_cases_without_follow_up_keep_their_stored_shape_and_hash() -> None:

    plain = AgentRoutingEvaluationCase(utterance="查进度", expected_publication_id=UUID(int=1))
    assert plain.model_dump(mode="json") == {
        "utterance": "查进度",
        "expected_publication_id": str(UUID(int=1)),
    }
    assert snapshot_hash(plain.model_dump(mode="json")) == snapshot_hash(
        {"utterance": "查进度", "expected_publication_id": str(UUID(int=1))}
    )
    marked = AgentRoutingEvaluationCase(utterance="查进度", follow_up="完整的一句")
    assert AgentRoutingEvaluationCase.model_validate(marked.model_dump(mode="json")) == marked
    assert marked.model_dump(mode="json")["follow_up"] == "完整的一句"


def test_migration_0088_goes_down_and_up_again(routing_evaluation_database: str) -> None:
    runner = AgentRoutingEvaluationMigrationRunner(routing_evaluation_database)
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()
    assert count(routing_evaluation_database, "platform_agent.routing_evaluation_overrides") == 0


def test_case_endpoints_are_owner_bound_and_return_the_documented_shapes(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    from test_access_http import access_request, bearer

    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    first = setup.publications[0]
    setup.model.choices = {"查询": (first,)}
    run = setup.services.routing_evaluations.request(
        setup.configuration_id,
        request_for(setup, [("查询", first), ("天气", None)], "http-5m"),
        subject=owner,
        trace_id=uuid4(),
    )
    base = f"/v1/routing-evaluations/{run.id}/cases/0"
    status, early = access_request(
        setup.app, "GET", base + "/conversation", headers=bearer("reader-token")
    )  # type: ignore[arg-type]
    assert status == 409 and isinstance(early, dict)
    assert early["code"] == "routing_evaluation_run_incomplete"
    AgentRoutingEvaluationWorker(
        setup.services.routing_evaluations, setup.services.invocations.routing
    ).run(run.id)
    status, shown = access_request(
        setup.app, "GET", base + "/conversation", headers=bearer("reader-token")
    )  # type: ignore[arg-type]
    assert status == 200 and isinstance(shown, dict)
    assert [item["kind"] for item in shown["items"]] == ["initial"]
    assert shown["items"][0]["outcome"] == "single_match" and shown["items"][0]["selected_names"]
    status, sent = access_request(
        setup.app,
        "POST",
        base + "/messages",
        {"text": "再查一次", "idempotency_key": "m1"},
        headers=bearer("reader-token"),  # type: ignore[arg-type]
    )
    assert status == 202 and isinstance(sent, dict) and sent["case_index"] == 0
    status, busy = access_request(
        setup.app,
        "POST",
        base + "/messages",
        {"text": "又一条", "idempotency_key": "m2"},
        headers=bearer("reader-token"),  # type: ignore[arg-type]
    )
    assert (
        status == 409
        and isinstance(busy, dict)
        and busy["code"] == "routing_evaluation_chat_pending"
    )
    status, refused = access_request(
        setup.app,
        "POST",
        base + "/override",
        {"action": "pass", "reason": "x", "idempotency_key": "o1"},
        headers=bearer("reader-token"),  # type: ignore[arg-type]
    )
    assert status == 409 and isinstance(refused, dict)
    assert refused["code"] == "routing_evaluation_override_not_allowed"
    status, manual = access_request(
        setup.app,
        "POST",
        f"/v1/routing-evaluations/{run.id}/cases/1/override",
        {"action": "pass", "reason": "x", "idempotency_key": "o2"},
        headers=bearer("reader-token"),  # type: ignore[arg-type]
    )
    assert status == 409  # the negative case passed automatically, so it cannot be overridden
    for method, suffix, body in (
        ("GET", "/conversation", None),
        ("POST", "/messages", {"text": "x", "idempotency_key": "z"}),
        ("POST", "/override", {"action": "pass", "reason": "x", "idempotency_key": "z"}),
    ):
        assert access_request(setup.app, method, base + suffix, body)[0] == 401  # type: ignore[arg-type]
        assert (
            access_request(setup.app, method, base + suffix, body, headers=bearer("admin-token"))[0]
            == 403
        )  # type: ignore[arg-type]
    # an index beyond the 1000-case limit is malformed; one inside it but past this run is not found
    for index, status in ((1000, 422), (99, 404)):
        assert (
            access_request(
                setup.app,
                "GET",
                f"/v1/routing-evaluations/{run.id}/cases/{index}/conversation",
                headers=bearer("reader-token"),
            )[0]
            == status
        )  # type: ignore[arg-type]
