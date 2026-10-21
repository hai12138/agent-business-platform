"""Actual receipt and atomicity guards on fresh owned PostgreSQL, never real providers."""

import json
from copy import deepcopy
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_analyst_provider_postgres import Case
from test_analyst_question_postgres import agent_database as agent_database
from test_analyst_question_postgres import analyst_database as analyst_database
from test_analyst_question_postgres import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_question_postgres import database as database
from test_analyst_question_postgres import integrated as integrated
from test_analyst_question_postgres import ledger as ledger
from test_analyst_question_postgres import modeling_database as modeling_database
from test_analyst_question_postgres import provider_case as provider_case
from test_analyst_question_postgres import publication_database as publication_database
from test_analyst_question_postgres import question_case as question_case
from test_analyst_question_postgres import runtime_database as runtime_database
from test_analyst_question_postgres import scenario as scenario
from test_analyst_question_postgres import secured as secured

from agent_platform_api.analyst.domain import AnalystMessage, ProviderAnalystTurn
from agent_platform_api.business.version import snapshot_hash

pytestmark = pytest.mark.integration


def state(v: Case) -> tuple[object, ...]:
    turn = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(turn, ProviderAnalystTurn)
    with psycopg.connect(v.ledger.source.source.dsn) as connection:
        revisions = connection.execute(
            "SELECT revision,payload FROM platform_business.analyst_turn_revisions "
            "WHERE turn_id=%s ORDER BY revision", (v.turn,),
        ).fetchall()
        accounting = connection.execute(
            "SELECT operation,claim_id,owner_id,trace_id FROM platform_provider_execution.outbox "
            "WHERE admission_id=%s ORDER BY sequence", (v.admission.id,),
        ).fetchall()
    modeling = v.service.modeling
    return (
        turn, revisions, v.service.repository.messages(v.conversation),
        v.service.repository.events(v.conversation), v.ledger.repository.claim(turn.job.id),
        v.ledger.repository.completion(turn.job.id), v.ledger.repository.usage(v.admission.id),
        accounting, modeling.get(turn.business_id), modeling.history(turn.business_id),
        modeling.events(turn.business_id), modeling.proposals(turn.business_id),
        modeling.versions(turn.business_id),
    )


@dataclass
class Prepared:
    case: Case
    payload: dict[str, Any]
    message: dict[str, Any]
    before: tuple[object, ...]


class _Rollback(Exception):
    pass


@pytest.fixture
def prepared(question_case: Case, monkeypatch: pytest.MonkeyPatch) -> Prepared:
    v = question_case
    original = v.service.complete
    captured: list[tuple[ProviderAnalystTurn, AnalystMessage]] = []

    def complete(*args: Any, **kwargs: Any) -> ProviderAnalystTurn:
        result = original(*args, **kwargs)
        captured.append((result, v.service.repository.messages(v.conversation)[-1]))
        raise _Rollback()

    with monkeypatch.context() as patch:
        patch.setattr(v.service, "complete", complete)
        with pytest.raises(_Rollback):
            v.worker.run(v.conversation, v.turn)
    assert len(captured) == 1 and v.transport.sent == 1
    completed, assistant = captured[0]
    assert completed.status == "questions" and completed.provider_result is not None
    current = v.service.repository.turn(v.conversation, v.turn)
    assert isinstance(current, ProviderAnalystTurn) and current.status == "generating"
    assert current.revision == 2 and current.job == completed.job
    assert current.provider_result is None and current.questions == ()
    receipt = v.ledger.repository.completion(current.job.id)
    assert receipt is not None and receipt.status == "passed"
    assert receipt.output_hash == snapshot_hash({
        "output": completed.provider_result.response.model_dump(mode="json"),
    })
    assert v.ledger.repository.usage(v.admission.id) == (1, 5)
    assert len(v.service.repository.messages(v.conversation)) == 1
    return Prepared(
        v, completed.model_dump(mode="json"), assistant.model_dump(mode="json"), state(v)
    )


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def write_completed(
    connection: psycopg.Connection[Any], prepared: Prepared, payload: dict[str, Any],
    missing: str | None = None,
) -> None:
    v = prepared.case
    changed = connection.execute(
        "UPDATE platform_business.analyst_turns SET revision=3,status='questions',payload=%s "
        "WHERE id=%s AND revision=2", (Jsonb(payload), v.turn),
    )
    assert changed.rowcount == 1
    if missing != "revision":
        connection.execute(
            "INSERT INTO platform_business.analyst_turn_revisions(turn_id,revision,payload) "
            "VALUES(%s,3,%s)", (v.turn, Jsonb(payload)),
        )
    if missing != "assistant":
        message = prepared.message | (
            {"text": "错误回答（虚构）"} if missing == "assistant_text" else {}
        )
        connection.execute(
            "INSERT INTO platform_business.analyst_messages"
            "(id,conversation_id,turn_id,owner_id,role,payload) VALUES(%s,%s,%s,%s,'assistant',%s)",
            (message["id"], v.conversation, v.turn, message["owner_id"], Jsonb(message)),
        )
    # Outbox's immediate source guard requires its revision; isolate the FK test separately.
    if missing not in ("revision", "outbox"):
        connection.execute(
            "INSERT INTO platform_business.analyst_outbox"
            "(id,conversation_id,owner_id,turn_id,revision,operation,trace_id) "
            "VALUES(%s,%s,%s,%s,3,'analyst.questions',%s)",
            (uuid4(), v.conversation, payload["owner_id"], v.turn, payload["trace_id"]),
        )


@pytest.mark.parametrize("fault", [
    "label", "description", "remove_set", "outer_canonical", "result_hash", "questions",
])
def test_question_metadata_tampering_cannot_replace_receipt_bound_output(
    prepared: Prepared, fault: str,
) -> None:
    v = prepared.case
    payload = deepcopy(prepared.payload)
    result = payload["provider_result"]
    response = result["response"]
    if fault in ("label", "description"):
        response["question_set"]["items"][0]["options"][0][fault] = "被篡改的建议（虚构）"
    elif fault == "remove_set":
        del response["question_set"]
    elif fault == "questions":
        payload["questions"] = ["被篡改的问题（虚构）"]
    result["output_canonical"] = canonical({"output": response})
    payload["provider_result_canonical"] = canonical(result)
    payload["result_hash"] = snapshot_hash(result)
    if fault == "outer_canonical":
        payload["provider_result_canonical"] = "{}"
    if fault == "result_hash":
        payload["result_hash"] = "0" * 64
    expected = "questions mismatch" if fault == "questions" else "receipt mismatch"
    with (
        pytest.raises(psycopg.errors.CheckViolation, match="provider Analyst " + expected),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        write_completed(connection, prepared, payload)
    assert state(v) == prepared.before
    assert v.transport.sent == 1 and v.worker.run_once() == ()


@pytest.mark.parametrize("missing", ["revision", "outbox", "assistant", "assistant_text"])
def test_question_completion_missing_part_rolls_back_all_rows(
    prepared: Prepared, missing: str,
) -> None:
    v = prepared.case
    error = psycopg.errors.ForeignKeyViolation if missing == "revision" else (
        psycopg.errors.CheckViolation
    )
    reason = {
        "revision": "analyst_current_revision_fk",
        "outbox": "provider Analyst retained revision and Outbox required",
        "assistant": "provider Analyst assistant source required",
        "assistant_text": "provider Analyst assistant source required",
    }[missing]
    with (
        pytest.raises(error, match=reason),
        psycopg.connect(v.ledger.source.source.dsn) as connection,
    ):
        write_completed(connection, prepared, prepared.payload, missing)
    assert state(v) == prepared.before
    assert v.transport.sent == 1 and v.worker.run_once() == ()


def test_same_sql_completion_commits_when_every_bound_part_is_present(prepared: Prepared) -> None:
    v = prepared.case
    with psycopg.connect(v.ledger.source.source.dsn) as connection:
        write_completed(connection, prepared, prepared.payload)
    after = state(v)
    before_revisions = prepared.before[1]
    assert isinstance(before_revisions, list)
    assert after[1] == before_revisions + [(3, prepared.payload)]
    assert v.service.repository.turn(v.conversation, v.turn).model_dump(mode="json") == (
        prepared.payload
    )
    assert len(v.service.repository.messages(v.conversation)) == 2
    assert v.service.repository.messages(v.conversation)[-1].model_dump(mode="json") == (
        prepared.message
    )
    assert [event.operation for event in v.service.repository.events(v.conversation)] == [
        "analyst.created", "analyst.accepted", "analyst.generating", "analyst.questions",
    ]
    # Ledger/accounting and all Business facts are unchanged.
    assert after[4:] == prepared.before[4:]
    with psycopg.connect(v.ledger.source.source.dsn) as connection:
        assert connection.execute(
            "SELECT revision,payload FROM platform_business.analyst_turn_revisions "
            "WHERE turn_id=%s AND revision=3", (v.turn,),
        ).fetchall() == [(3, prepared.payload)]
    assert v.transport.sent == 1 and v.worker.run_once() == ()
