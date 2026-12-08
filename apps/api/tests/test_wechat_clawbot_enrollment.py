# ruff: noqa: E501, F811
"""开通码: enrollment links (administrator-created, hash-only) and the login that uses one."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from test_wechat_clawbot_postgres import (  # noqa: F401  (fixtures)
    FakeILink,
    confirmed,
    database,
    fake,
    world,
)

from agent_platform_api.channels.wechat_clawbot.client import ILinkClient
from agent_platform_api.channels.wechat_clawbot.domain import ChannelError
from agent_platform_api.channels.wechat_clawbot.service import (
    INVALID_LINK,
    ClawbotService,
    LookupLimiter,
    code_hash,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

UP_0148 = (MIGRATION_ROOT / "0148_wechat_enrollment.up.sql").read_text(encoding="utf-8")
DOWN_0148 = (MIGRATION_ROOT / "0148_wechat_enrollment.down.sql").read_text(encoding="utf-8")
AGENT, TENANT = UUID(int=11), UUID(int=99)


class Clock:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def ew(world: dict[str, Any]) -> Iterator[dict[str, Any]]:
    fake: FakeILink = world["fake"]
    admin, member, outsider = world["users"][0], world["users"][1], uuid4()
    selectable: dict[UUID, list[tuple[UUID, str]]] = {
        admin: [(AGENT, "报修助手")],
        member: [(AGENT, "报修助手")],
        outsider: [],
    }
    state = {"channel_enabled": True}
    clock = Clock()

    def link_admin(user: UUID, agent_id: UUID) -> UUID | None:
        if not state["channel_enabled"]:
            raise ChannelError("clawbot_channel_not_enabled", 409)
        if user != admin or agent_id != AGENT:
            raise ChannelError("access_denied", 403)  # an ordinary user, or another tenant's agent
        return TENANT

    service = ClawbotService(
        world["store"],
        lambda: ILinkClient(fake.origin, test_origin=fake.origin),
        agents=lambda user: selectable.get(user, []),
        link_admin=link_admin,
        clock=clock,
        limiter=LookupLimiter(),
    )
    world.update(
        es=service,
        admin=admin,
        member=member,
        outsider=outsider,
        state=state,
        clock=clock,
        selectable=selectable,
    )
    yield world


def test_links_are_created_listed_and_revoked_by_an_administrator_only(ew: dict[str, Any]) -> None:
    es: ClawbotService = ew["es"]
    created = es.create_link(ew["admin"], AGENT, 7)
    assert created["path"] == f"/wechat-bind?code={created['code']}" and len(created["code"]) >= 32
    listed = es.list_links(ew["admin"], AGENT)
    assert (
        [row["id"] for row in listed] == [created["id"]]
        and "code" not in listed[0]
        and listed[0]["uses"] == 0
        and listed[0]["revoked_at"] is None
    )
    for who in (ew["member"], ew["outsider"]):
        for call in ("create", "list", "revoke"):
            with pytest.raises(ChannelError) as caught:
                if call == "create":
                    es.create_link(who, AGENT, 7)
                elif call == "list":
                    es.list_links(who, AGENT)
                else:
                    es.revoke_link(who, UUID(created["id"]))
            assert caught.value.code == "access_denied" and caught.value.status == 403
    with pytest.raises(ChannelError):
        es.create_link(ew["admin"], uuid4(), 7)  # another agent / tenant
    with pytest.raises(ChannelError):
        es.create_link(ew["admin"], AGENT, 91)
    revoked = es.revoke_link(ew["admin"], UUID(created["id"]))
    assert revoked["revoked_at"] is not None
    assert es.describe_enrollment(ew["member"], created["code"]) == {
        "valid": False,
        "reason": INVALID_LINK,
    }
    with pytest.raises(ChannelError) as missing:
        es.revoke_link(ew["admin"], uuid4())
    assert missing.value.status == 404


def test_creation_needs_an_enabled_bound_wechat_channel(ew: dict[str, Any]) -> None:
    ew["state"]["channel_enabled"] = False
    with pytest.raises(ChannelError) as caught:
        ew["es"].create_link(ew["admin"], AGENT, 7)
    assert caught.value.code == "clawbot_channel_not_enabled" and caught.value.status == 409


def test_only_the_hash_of_the_code_is_stored(ew: dict[str, Any]) -> None:
    created = ew["es"].create_link(ew["admin"], AGENT, 7)
    with psycopg.connect(ew["dsn"]) as c:
        rows = c.execute(
            "SELECT code_hash, tenant_id, created_by FROM platform_channel_wechat.enrollment_links"
        ).fetchall()
        everything = str(
            c.execute("SELECT * FROM platform_channel_wechat.enrollment_links").fetchall()
        )
    assert (
        rows == [(code_hash(created["code"]), TENANT, ew["admin"])]
        and created["code"] not in everything
    )
    with psycopg.connect(ew["dsn"]) as c, pytest.raises(psycopg.errors.CheckViolation):
        c.execute("UPDATE platform_channel_wechat.enrollment_links SET code_hash = 'plain-code'")


def test_every_invalid_code_gets_the_same_answer(ew: dict[str, Any]) -> None:
    es: ClawbotService = ew["es"]
    good = es.create_link(ew["admin"], AGENT, 1)
    assert es.describe_enrollment(ew["member"], good["code"]) == {
        "valid": True,
        "agent_id": str(AGENT),
        "agent_name": "报修助手",
    }
    expected = {"valid": False, "reason": INVALID_LINK}
    assert es.describe_enrollment(ew["member"], "no-such-code-at-all") == expected
    assert (
        es.describe_enrollment(ew["outsider"], good["code"]) == expected
    )  # not in the audience / cannot select the agent
    ew["clock"].now += timedelta(days=2)
    assert es.describe_enrollment(ew["member"], good["code"]) == expected  # expired
    for code in ("no-such-code-at-all", good["code"]):
        with pytest.raises(ChannelError) as caught:
            es.start_login(ew["outsider"], code)
        assert (caught.value.code, caught.value.status) == (INVALID_LINK, 404)


def test_lookups_are_rate_limited_per_person(ew: dict[str, Any]) -> None:
    es: ClawbotService = ew["es"]
    for _ in range(20):
        es.describe_enrollment(ew["member"], "x" * 12)
    with pytest.raises(ChannelError) as caught:
        es.describe_enrollment(ew["member"], "x" * 12)
    assert caught.value.status == 429
    assert (
        es.describe_enrollment(ew["admin"], "x" * 12)["valid"] is False
    )  # another person is not affected


def test_login_with_a_code_binds_the_agent_and_counts_the_use(ew: dict[str, Any]) -> None:
    fake: FakeILink = ew["fake"]
    es: ClawbotService = ew["es"]
    store = ew["store"]
    code = es.create_link(ew["admin"], AGENT, 7)
    started = es.start_login(ew["member"], code["code"])
    attempt = UUID(started["attempt_id"])
    with psycopg.connect(ew["dsn"]) as c:
        assert c.execute(
            "SELECT enrollment_link_id FROM platform_channel_wechat.login_attempts WHERE id = %s",
            (attempt,),
        ).fetchone() == (UUID(code["id"]),)
    fake.statuses += [confirmed(baseurl=fake.origin)]
    done = es.poll_login(ew["member"], attempt)
    assert done["state"] == "confirmed" and done["binding"]["current_agent_id"] == str(AGENT)
    binding = store.binding_of(ew["member"])
    assert binding is not None and binding.current_agent_id == AGENT
    assert es.list_links(ew["admin"], AGENT)[0]["uses"] == 1
    # an ordinary self-service login has no agent and counts nothing
    plain = es.start_login(ew["admin"])
    fake.statuses += [confirmed(bot="other-bot@im.bot", baseurl=fake.origin)]
    assert (
        es.poll_login(ew["admin"], UUID(plain["attempt_id"]))["binding"]["current_agent_id"] is None
    )
    assert es.list_links(ew["admin"], AGENT)[0]["uses"] == 1


def test_migration_0148_down_refuses_while_links_exist(ew: dict[str, Any]) -> None:
    ew["es"].create_link(ew["admin"], AGENT, 7)
    with (
        psycopg.connect(ew["dsn"]) as c,
        pytest.raises(psycopg.Error, match="enrollment links exist"),
    ):
        c.execute(DOWN_0148)
    with psycopg.connect(ew["dsn"], autocommit=True) as c:
        c.execute("DELETE FROM platform_channel_wechat.enrollment_links")
        c.execute(DOWN_0148)
        assert c.execute(
            "SELECT to_regclass('platform_channel_wechat.enrollment_links')"
        ).fetchone() == (None,)
