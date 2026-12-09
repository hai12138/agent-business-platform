"""New optional visitor fields leave every existing stored form (and its hash) unchanged."""

from datetime import UTC, datetime
from uuid import uuid4

from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.content.domain import AssetRecord
from agent_platform_api.release_governance.domain import BrowserSettings, ChannelConfiguration


def test_entry_policy_without_public_visitor_dumps_exactly_as_before() -> None:
    user = uuid4()
    legacy = {
        "access": {"kind": "users", "user_ids": [str(user)]},
        "test_audience_user_ids": [str(user)],
        "channels": ["web", "h5"],
    }
    policy = AgentEntryPolicy.model_validate(legacy)
    assert policy.public_visitor is False
    dumped = policy.model_dump(mode="json")
    assert "public_visitor" not in dumped
    assert snapshot_hash(dumped) == snapshot_hash(
        AgentEntryPolicy.model_validate(dumped).model_dump(mode="json")
    )
    assert set(dumped) == set(legacy)
    public = AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=(user,)),
        test_audience_user_ids=(user,),
        channels=("web",),
        public_visitor=True,
    )
    assert public.model_dump(mode="json")["public_visitor"] is True


def test_browser_channel_settings_hash_is_unchanged_for_entry_audience() -> None:
    legacy = {
        "name": "网页端",
        "settings": {"kind": "web"},
        "audience_user_ids": [],
        "callback_url": None,
    }
    configuration = ChannelConfiguration.model_validate(legacy)
    assert configuration.model_dump(mode="json") == legacy
    assert snapshot_hash(configuration.model_dump(mode="json")) == snapshot_hash(legacy)
    visitor = BrowserSettings(kind="h5", audience="visitor").model_dump(mode="json")
    assert visitor == {"kind": "h5", "audience": "visitor"}


def test_asset_record_public_is_omitted_until_set() -> None:
    now = datetime.now(UTC)
    record = AssetRecord(
        id=uuid4(), environment="TEST", owner_id=uuid4(), revision=1, selected_revision=1,
        name="k", description="", sources=(), disabled=False, created_at=now,
        actor_id=uuid4(), trace_id=uuid4(), reason="r",
    )  # fmt: skip
    assert "public" not in record.model_dump(mode="json", exclude_none=True)
    assert record.model_copy(update={"public": True}).model_dump(mode="json")["public"] is True
