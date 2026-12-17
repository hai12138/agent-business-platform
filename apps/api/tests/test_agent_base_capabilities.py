from __future__ import annotations

import json
from hashlib import sha256
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.agent.agent_session import (
    CURRENT_TIME_TOOL,
    fixed_tools,
    offered_fixed_tool_names,
    resolve_tool,
)
from agent_platform_api.agent.api import BASE_CAPABILITY_CATALOG, base_capabilities
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.http import _route


def names(*args: object) -> set[str]:
    return {str(tool["name"]) for tool in fixed_tools(*args)}  # type: ignore[arg-type]


def test_legacy_configuration_serializes_and_hashes_exactly_as_before() -> None:
    legacy = AgentConfiguration(name="agent", instruction="x", publication_ids=(uuid4(),))
    dump = legacy.model_dump(mode="json")
    assert "base_capabilities" not in dump
    explicit = AgentConfiguration(
        name="agent", instruction="x", base_capabilities=("current_time",)
    )
    assert explicit.model_dump(mode="json")["base_capabilities"] == ["current_time"]
    canonical = json.dumps(dump, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    assert (
        sha256(canonical.encode()).hexdigest()
        == sha256(
            json.dumps(
                {k: v for k, v in dump.items() if k != "base_capabilities"},
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()
    )
    assert AgentConfiguration.model_validate(dump).base_capabilities is None


def test_base_capabilities_must_be_known_and_unique() -> None:
    with pytest.raises(ValidationError):
        AgentConfiguration(name="a", base_capabilities=("current_time", "current_time"))
    with pytest.raises(ValidationError):
        AgentConfiguration(name="a", base_capabilities=("teleport",))  # type: ignore[arg-type]
    assert AgentConfiguration(name="a", base_capabilities=()).base_capabilities == ()
    assert AgentConfiguration(name="a", base_capabilities=("browser",)).base_capabilities == (
        "browser",
    )


def test_legacy_none_keeps_todays_tool_rules() -> None:
    assert names(False, False, None) == {"current_time"}
    assert names(True, False, None) == {"current_time", "list_attachments", "read_attachment"}
    assert names(True, True, None) == {
        "current_time",
        "list_attachments",
        "read_attachment",
        "search_knowledge",
    }
    assert fixed_tools(True, True) == fixed_tools(True, True, None)


@pytest.mark.parametrize(
    ("listed", "attachments", "knowledge", "expected"),
    [
        ((), True, True, set()),
        (("current_time",), True, True, {"current_time"}),
        (("attachments",), True, True, {"list_attachments", "read_attachment"}),
        (("attachments",), False, True, set()),
        (("knowledge_search",), True, True, {"search_knowledge"}),
        (("knowledge_search",), True, False, set()),
        (
            ("current_time", "attachments", "knowledge_search"),
            True,
            True,
            {"current_time", "list_attachments", "read_attachment", "search_knowledge"},
        ),
    ],
)
def test_explicit_list_offers_a_tool_only_when_listed_and_its_precondition_holds(
    listed: tuple[str, ...], attachments: bool, knowledge: bool, expected: set[str]
) -> None:
    assert names(attachments, knowledge, listed) == expected
    assert set(offered_fixed_tool_names(attachments, knowledge, listed)) == expected


def test_a_call_to_a_tool_that_is_not_offered_is_rejected() -> None:
    assert CURRENT_TIME_TOOL["name"] not in offered_fixed_tool_names(True, True, ("attachments",))
    with pytest.raises(AgentError) as raised:
        resolve_tool((), "current_time", {})
    assert str(raised.value) == "session_tool_not_registered"


def test_catalog_lists_the_base_capabilities_with_chinese_names() -> None:
    items = base_capabilities(None)  # type: ignore[arg-type]
    assert items == BASE_CAPABILITY_CATALOG
    assert [(item.id, item.name, item.requires) for item in items] == [
        ("current_time", "当前时间", None),
        ("attachments", "读取对话附件", None),
        ("knowledge_search", "检索知识库", "knowledge"),
        ("process_analytics", "流程数据分析", "business"),
        ("browser", "浏览器操作", None),
        ("scheduled_tasks", "定时任务", None),
    ]


def test_scheduled_task_tools_are_offered_only_when_listed_and_wired() -> None:
    from agent_platform_api.agent.agent_session import offered_fixed_tool_names
    from agent_platform_api.schedules.tools import SCHEDULE_TOOL_NAMES

    listed = offered_fixed_tool_names(False, False, ("scheduled_tasks",), schedules=True)
    assert set(SCHEDULE_TOOL_NAMES) <= listed
    legacy = offered_fixed_tool_names(False, False, None, schedules=True)
    assert not set(SCHEDULE_TOOL_NAMES) & legacy
    assert not set(SCHEDULE_TOOL_NAMES) & offered_fixed_tool_names(
        False, False, ("scheduled_tasks",), schedules=False
    )
    assert not set(SCHEDULE_TOOL_NAMES) & offered_fixed_tool_names(
        False, False, ("current_time",), schedules=True
    )


def test_catalog_route_needs_only_authentication() -> None:
    route = _route("GET", "/v1/agent-base-capabilities", b"")
    assert route.operation is None and route.extra == ()
