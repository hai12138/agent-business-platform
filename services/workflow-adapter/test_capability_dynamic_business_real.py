# Pytest requires these fixture imports to remain explicit module re-exports.
# ruff: noqa: PLC0414
"""Post-runtime authored cases: no product template, business provider or business table."""

import json
from collections.abc import Iterator
from urllib.request import urlopen
from uuid import uuid4

import pytest
from agent_platform_api.business.domain import DataField, Metadata, SourceAuthority
from agent_platform_api.persistence.callback_migrations import CallbackMigrationRunner
from agent_platform_api.persistence.discovery_migrations import DiscoveryMigrationRunner
from capability_workflow_fixtures import create_workflow_fixture
from test_capability_platform_workflow_real import (
    action_server as action_server,
)
from test_capability_platform_workflow_real import (
    assert_real_workflow,
)
from test_capability_platform_workflow_real import (
    authority_database as authority_database,
)
from test_capability_platform_workflow_real import (
    bridge_database as bridge_database,
)
from test_capability_platform_workflow_real import (
    capability_runtime_database as capability_runtime_database,
)
from test_capability_platform_workflow_real import (
    contract_test_database as contract_test_database,
)
from test_capability_platform_workflow_real import (
    database as database,
)
from test_capability_platform_workflow_real import (
    external_database as external_database,
)


@pytest.fixture
def dynamic_database(bridge_database: str) -> Iterator[str]:
    runners = (DiscoveryMigrationRunner(bridge_database), CallbackMigrationRunner(bridge_database))
    for runner in runners:
        runner.up()
    try:
        yield bridge_database
    finally:
        for runner in reversed(runners):
            runner.down()


@pytest.mark.parametrize(
    "name,result_name,context_label,mode",
    [
        ("采购", "供应可用数量", "采购说明", "query"),
        ("工单", "外部派单确认", "设备故障描述", "action"),
        ("剧场巡演道具交接", "交接回执数量", "道具清单编号", "event"),
    ],
)
def test_newly_authored_businesses_share_real_capability_runtime(
    dynamic_database: str,
    external_database: tuple[str, str],
    action_server: str,
    name: str,
    result_name: str,
    context_label: str,
    mode: str,
) -> None:
    metadata = Metadata(name=name, purpose=f"Dynamically authored {mode} integration acceptance")
    extra = DataField(
        id=uuid4(),
        name=context_label,
        field_type="text",
        source=SourceAuthority(kind="PlatformOwned"),
    )
    fixture = create_workflow_fixture(
        dynamic_database,
        action_server if mode == "action" else "",
        external_database=external_database if mode == "query" else None,
        action=mode == "action",
        event=mode == "event",
        metadata=metadata,
        additional_fields=(extra,),
        result_name=result_name,
        discover=True,
    )
    blueprint = fixture.version.blueprint
    assert blueprint.metadata == metadata
    assert blueprint.fields[0].name == result_name and blueprint.fields[1] == extra
    assert fixture.capability.state.value == "Published"
    assert_real_workflow(
        dynamic_database,
        fixture,
        "event" if mode == "event" else "verified",
        True if mode == "action" else 7,
    )
    if mode == "action":
        with urlopen(action_server + "/state", timeout=2) as response:
            assert json.load(response) == {"effects": 2}  # Candidate test + one actual invocation.
