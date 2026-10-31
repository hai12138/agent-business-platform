"""Public D1 DTOs reject ambiguous effects and foreign projections without any I/O."""

from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from agent_platform_api.content.live_contracts import LiveCommandBody, LiveCommandReceipt


def receipt():
    generation = str(uuid4())
    return {
        "id": str(uuid4()),
        "asset_id": str(uuid4()),
        "generation_id": generation,
        "operation": "retrieve",
        "idempotency_key": str(uuid4()),
        "status": "completed",
        "result": {
            "retrieval": {
                "generation_id": generation,
                "passages": [],
                "published": False,
                "runtime_eligible": False,
            }
        },
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "accepted"},
        {"status": "pending_verification"},
        {"status": "blocked"},
        {"diagnostic_code": "live_dispatch_unknown"},
        {"operation": "publish"},
        {"result": None},
        {"generation_id": str(uuid4())},
        {"engine_id": "private"},
    ],
)
def test_incoherent_result_is_rejected(changes):
    with pytest.raises(ValidationError):
        LiveCommandReceipt.model_validate(receipt() | changes)


@pytest.mark.parametrize("confirmed", [1, "true", False, None])
def test_publish_needs_literal_confirmation(confirmed):
    with pytest.raises(ValidationError):
        TypeAdapter(LiveCommandBody).validate_python(
            {
                "operation": "publish",
                "generation_id": str(uuid4()),
                "expected_revision": 1,
                "idempotency_key": str(uuid4()),
                "confirmed": confirmed,
            }
        )


def test_unknown_with_no_result_is_not_terminal_no_effect():
    value = LiveCommandReceipt.model_validate(
        receipt()
        | {
            "status": "pending_verification",
            "result": None,
            "diagnostic_code": "live_dispatch_unknown",
        }
    )
    assert value.status == "pending_verification" and value.result is None
