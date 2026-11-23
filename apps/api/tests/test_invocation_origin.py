"""InvocationCommand origins: workflow bytes unchanged; agent and test calls have no instance."""

import hashlib
import json
from typing import Any
from uuid import uuid4

import pytest
from capability_fixtures import query_contract
from pydantic import ValidationError

from agent_platform_api.capability.contracts import CapabilityReference
from agent_platform_api.capability.invocation import (
    InvocationCommand,
    InvocationConversationAction,
    InvocationPublicationTest,
    InvocationSession,
)


def base(**changes: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        "capability": CapabilityReference(capability_id=uuid4(), version=1),
        "contract": query_contract(uuid4()),
        "business_id": uuid4(),
        "business_version_id": uuid4(),
        "deployment_id": uuid4(),
        "service_identity_id": uuid4(),
        "initiated_by": uuid4(),
        "trace_id": uuid4(),
        "idempotency_key": "agent-query:abc",
        "input": {"key": "v"},
        "classifications": ("Internal",),
    }
    value.update(changes)
    return value


def action_ref() -> InvocationConversationAction:
    return InvocationConversationAction(
        conversation_id=uuid4(), offer_id=uuid4(), confirmation_id=uuid4()
    )


def ref() -> InvocationPublicationTest:
    return InvocationPublicationTest(candidate_id=uuid4(), request_id=uuid4())


def session() -> InvocationSession:
    return InvocationSession(conversation_id=uuid4(), turn_id=uuid4(), tool_call_id=uuid4())


def test_workflow_command_serializes_exactly_as_before() -> None:
    instance = uuid4()
    command = InvocationCommand(**base(instance_id=instance, node_id="n1"))
    dumped = command.model_dump(mode="json", exclude={"trace_id"})
    assert "origin" not in dumped and "session" not in dumped
    assert dumped["instance_id"] == str(instance) and dumped["node_id"] == "n1"
    legacy = json.dumps(dumped, sort_keys=True, separators=(",", ":")).encode()
    assert command.fingerprint() == hashlib.sha256(legacy).hexdigest()
    assert InvocationCommand.model_validate(command.model_dump()) == command


def test_agent_session_and_publication_test_origins_are_distinct_and_exclusive() -> None:
    agent = InvocationCommand(**base(origin="agent_session", session=session()))
    dumped = agent.model_dump(mode="json")
    assert dumped["origin"] == "agent_session" and "instance_id" not in dumped
    test = InvocationCommand(**base(origin="publication_test", publication_test=ref()))
    assert "session" not in test.model_dump(mode="json")
    assert test.model_dump(mode="json")["publication_test"]["request_id"]
    assert agent.fingerprint() != test.fingerprint()


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"instance_id": uuid4()},
        {"node_id": "n1"},
        {"instance_id": uuid4(), "node_id": "n1", "session": "x"},
        {"origin": "agent_session"},
        {"origin": "agent_session", "instance_id": uuid4(), "node_id": "n1"},
        {"origin": "publication_test", "instance_id": uuid4(), "node_id": "n1"},
        {"origin": "publication_test", "session": "x", "publication_test": "y"},
        {"origin": "publication_test"},
        {"origin": "conversation_action"},
        {
            "origin": "conversation_action",
            "conversation_action": "z",
            "instance_id": uuid4(),
            "node_id": "n1",
        },
        {"origin": "conversation_action", "conversation_action": "z", "session": "x"},
        {"origin": "conversation_action", "conversation_action": "z", "publication_test": "y"},
        {"origin": "publication_test", "publication_test": "y", "conversation_action": "z"},
        {"origin": "agent_session", "session": "x", "conversation_action": "z"},
        {"conversation_action": "z", "instance_id": uuid4(), "node_id": "n1"},
        {"origin": "agent_session", "session": "x", "publication_test": "y"},
        {"instance_id": uuid4(), "node_id": "n1", "publication_test": "y"},
    ],
)
def test_mismatched_origin_and_identity_is_rejected(changes: dict[str, Any]) -> None:
    data = base(**changes)
    if data.get("session") == "x":
        data["session"] = session()
    if data.get("publication_test") == "y":
        data["publication_test"] = ref()
    if data.get("conversation_action") == "z":
        data["conversation_action"] = action_ref()
    with pytest.raises(ValidationError, match="origin does not match"):
        InvocationCommand(**data)


def test_conversation_action_origin_is_distinct_and_leaves_old_payloads_untouched() -> None:
    reference = action_ref()
    command = InvocationCommand(**base(origin="conversation_action", conversation_action=reference))
    dumped = command.model_dump(mode="json")
    assert dumped["origin"] == "conversation_action"
    assert dumped["conversation_action"]["confirmation_id"] == str(reference.confirmation_id)
    assert "instance_id" not in dumped and "session" not in dumped
    assert InvocationCommand.model_validate(command.model_dump()) == command
    workflow = InvocationCommand(**base(instance_id=uuid4(), node_id="n1")).model_dump(mode="json")
    assert "conversation_action" not in workflow and "origin" not in workflow
