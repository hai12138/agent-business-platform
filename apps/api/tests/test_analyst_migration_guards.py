from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.domain import AnalystStart
from agent_platform_api.business.version import snapshot_hash

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.mark.parametrize("source", ["owner", "business", "request"])
def test_migration_rejects_rewriting_unreferenced_conversation_source(
    analyst_database: str, analyst: AnalystScenario, secured: SecuredHttp, source: str
) -> None:
    with secured.access.authenticated("reader-token"):
        original = analyst.app.start(
            AnalystStart(
                name="Immutable source",
                goal="No child turn yet",
                channel="web",
                idempotency_key="source-original",
            )
        )
    changed = original.model_dump(mode="json")
    if source == "owner":
        changed["owner_id"] = str(secured.admin_id)
    elif source == "business":
        changed["business_id"] = str(analyst.conversation.business_id)
    else:
        request = original.request.model_copy(update={"name": "Rewritten source"})
        changed["request"] = request.model_dump(mode="json")
        changed["request_hash"] = snapshot_hash(request.model_dump(mode="json"))
    # Migration-contract attack only; observe accepted facts through the Repository.
    with pytest.raises(psycopg.IntegrityError), psycopg.connect(analyst_database) as connection:
        connection.execute(
            "UPDATE platform_business.analyst_conversations "
            "SET owner_id=%s,business_id=%s,payload=%s WHERE id=%s",
            (changed["owner_id"], changed["business_id"], Jsonb(changed), original.id),
        )
    assert analyst.repository.get(original.id) == original


def test_migration_rejects_forged_outbox_owner_and_source(
    analyst_database: str, analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    before = analyst.repository.events(analyst.conversation.id)
    with pytest.raises(psycopg.IntegrityError), psycopg.connect(analyst_database) as connection:
        connection.execute(
            "INSERT INTO platform_business.analyst_outbox "
            "(id,conversation_id,owner_id,operation,trace_id) VALUES (%s,%s,%s,%s,%s)",
            (uuid4(), analyst.conversation.id, secured.admin_id, "analyst.created", uuid4()),
        )
    assert analyst.repository.events(analyst.conversation.id) == before


@pytest.mark.parametrize(
    "statement",
    [
        "TRUNCATE platform_business.analyst_outbox",
        "TRUNCATE platform_business.analyst_messages",
    ],
)
def test_migration_rejects_truncate_of_retained_analyst_evidence(
    analyst_database: str, analyst: AnalystScenario, statement: str
) -> None:
    messages = analyst.repository.messages(analyst.conversation.id)
    events = analyst.repository.events(analyst.conversation.id)
    with pytest.raises(psycopg.DatabaseError), psycopg.connect(analyst_database) as connection:
        connection.execute(statement)
    assert analyst.repository.messages(analyst.conversation.id) == messages
    assert analyst.repository.events(analyst.conversation.id) == events


def test_migration_refuses_accepted_turn_without_its_retained_user_message(
    analyst_database: str, analyst: AnalystScenario
) -> None:
    request = analyst.turn.request.model_copy(update={"idempotency_key": "missing-user-message"})
    turn = analyst.turn.model_copy(
        update={
            "id": uuid4(),
            "message_id": uuid4(),
            "request": request,
            "input_hash": snapshot_hash(request.model_dump(mode="json")),
        }
    )
    with (
        pytest.raises(psycopg.errors.ForeignKeyViolation),
        psycopg.connect(analyst_database) as connection,
    ):
        connection.execute(
            "INSERT INTO platform_business.analyst_turns "
            "(id,conversation_id,owner_id,business_id,business_revision,key,"
            "revision,status,payload) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                turn.id,
                turn.conversation_id,
                turn.owner_id,
                turn.business_id,
                1,
                request.idempotency_key,
                1,
                "accepted",
                Jsonb(turn.model_dump(mode="json")),
            ),
        )
        connection.execute(
            "INSERT INTO platform_business.analyst_turn_revisions "
            "(turn_id,revision,payload) VALUES (%s,%s,%s)",
            (turn.id, 1, Jsonb(turn.model_dump(mode="json"))),
        )
        connection.execute(
            "INSERT INTO platform_business.analyst_outbox "
            "(id,conversation_id,owner_id,turn_id,revision,operation,trace_id) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (
                uuid4(),
                turn.conversation_id,
                turn.owner_id,
                turn.id,
                1,
                "analyst.accepted",
                turn.trace_id,
            ),
        )
    assert (
        analyst.repository.existing_turn(analyst.conversation.id, request.idempotency_key) is None
    )
