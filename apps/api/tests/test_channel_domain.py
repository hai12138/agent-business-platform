import pytest
from pydantic import ValidationError

from agent_platform_api.authorization.catalog import ACTION_CATALOG, ADMIN_ACTIONS
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.notification_channels.domain import ChannelConfiguration, digest


def configuration() -> ChannelConfiguration:
    return ChannelConfiguration(
        name="Local notification record", environment="TEST", mode="local_intent_only"
    )


@pytest.mark.parametrize(
    "change",
    [
        {"name": " "},
        {"name": "x" * 161},
        {"environment": "PROD"},
        {"mode": "webhook"},
        {"mode": "feishu"},
        {"url": "https://example.test"},
        {"credential_reference": "credential://synthetic"},
        {"template": "arbitrary"},
        {"owner_id": "synthetic"},
        {"sender": "synthetic"},
        {"retry": True},
    ],
)
def test_only_finite_local_intent_metadata(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ChannelConfiguration.model_validate({**configuration().model_dump(mode="json"), **change})


def test_digest_and_five_rights_are_independent_from_bootstrap() -> None:
    value = configuration()
    assert digest(value) == digest(
        ChannelConfiguration.model_validate_json(value.model_dump_json())
    )
    actions = [a for a in ACTION_CATALOG if a.resource_type == "notification_channel"]
    assert {a.action for a in actions} == {"read", "create", "update", "publish", "disable"}
    assert all(a.domain == PermissionDomain.PLATFORM for a in actions)
    assert not any(a.resource_type == "notification_channel" for a in ADMIN_ACTIONS)
