from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_security import AnalystScenario
from test_analyst_security import analyst as analyst
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database

from agent_platform_api.analyst.domain import (
    AnalystGenerationContext,
    AnalystMessageRequest,
    AnalystStart,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def test_queued_turn_context_stops_at_its_message_and_has_a_bounded_untrusted_history(
    analyst: AnalystScenario, secured: SecuredHttp
) -> None:
    with secured.access.authenticated("reader-token"):
        conversation = analyst.app.start(
            AnalystStart(
                name="Queued context",
                goal="Keep exact temporal source",
                channel="web",
                idempotency_key="queued-context",
            )
        )
        turns = tuple(
            analyst.app.send(
                conversation.id,
                AnalystMessageRequest(
                    expected_conversation_revision=1,
                    expected_business_revision=1,
                    text=text,
                    idempotency_key=str(index),
                ),
            )
            for index, text in enumerate(("First request", "Future request", "Later request"))
        )
        job = analyst.app.prepare_generation(conversation.id, turns[0].id)
        assert job.context.message.id == turns[0].message_id
        assert tuple(message.text for message in job.context.conversation_history) == (
            "First request",
        )
        assert tuple(message.text for message in analyst.app.messages(conversation.id)) == (
            "First request",
            "Future request",
            "Later request",
        )
    # The public context contract bounds history without altering any retained message text.
    history = tuple(job.context.message.model_copy(update={"id": uuid4()}) for _ in range(100))
    value = {**job.context.model_dump(), "conversation_history": history}
    assert len(AnalystGenerationContext.model_validate(value).conversation_history) == 100
    with pytest.raises(ValidationError):
        AnalystGenerationContext.model_validate(
            {**value, "conversation_history": (*history, job.context.message)}
        )
