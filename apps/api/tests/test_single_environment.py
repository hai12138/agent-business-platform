"""The platform has one environment: TEST stays the stored value, PROD can no longer exist."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.egress import EgressRequest
from agent_platform_api.environment import SINGLE_ENVIRONMENT
from agent_platform_api.release_governance.domain import (
    Capture,
    Channel,
    CreateChannel,
)

STORED_CHANNEL = {
    "id": str(uuid4()),
    "agent_id": str(uuid4()),
    "environment": "TEST",
    "owner_id": str(uuid4()),
    "revision": 3,
    "configuration": {
        "name": "网页端",
        "settings": {"kind": "web"},
        "audience_user_ids": [str(uuid4())],
        "callback_url": None,
    },
    "enabled": True,
    "deployment_id": str(uuid4()),
    "verification_checks": [],
    "verified_configuration_hash": None,
    "created_at": datetime(2026, 12, 1, tzinfo=UTC).isoformat(),
    "changed_at": datetime(2026, 12, 2, tzinfo=UTC).isoformat(),
}


def test_the_single_value_is_test() -> None:
    assert SINGLE_ENVIRONMENT == "TEST"


def test_a_stored_record_hashes_the_same_through_the_model() -> None:
    channel = Channel.model_validate(STORED_CHANNEL)
    dumped = channel.model_dump(mode="json")
    assert dumped["environment"] == "TEST"
    assert snapshot_hash(dumped) == snapshot_hash(
        Channel.model_validate(dumped).model_dump(mode="json")
    )


def test_prod_is_rejected_and_requests_default_to_test() -> None:
    with pytest.raises(ValidationError):
        Channel.model_validate({**STORED_CHANNEL, "environment": "PROD"})
    configuration = STORED_CHANNEL["configuration"]
    assert (
        CreateChannel.model_validate(
            {
                "agent_id": str(uuid4()),
                "configuration": configuration,
                "idempotency_key": str(uuid4()),
                "reason": "r",
                "confirmed": True,
            }
        ).environment
        == "TEST"
    )
    with pytest.raises(ValidationError):
        CreateChannel.model_validate(
            {
                "agent_id": str(uuid4()),
                "environment": "PROD",
                "configuration": configuration,
                "idempotency_key": str(uuid4()),
                "reason": "r",
                "confirmed": True,
            }
        )
    with pytest.raises(ValidationError):
        Capture.model_validate(
            {
                "configuration_id": str(uuid4()),
                "expected_configuration_revision": 1,
                "expected_availability_revision": 1,
                "environment": "PROD",
                "idempotency_key": str(uuid4()),
                "reason": "r",
                "confirmed": True,
            }
        )
    assert (
        "environment" in EgressRequest.model_fields
        and EgressRequest.model_fields["environment"].default == "TEST"
    )
