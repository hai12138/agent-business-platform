"""Hash-pinned query receipts recorded before `applicant_name` / `current_node_name` existed must
re-serialize byte for byte (a published channel's preflight re-verifies them)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.runtime.query_models import RuntimeSummary


def legacy() -> dict[str, object]:
    return {
        "id": str(uuid.uuid4()), "business_id": str(uuid.uuid4()), "version_id": str(uuid.uuid4()),
        "deployment_id": str(uuid.uuid4()), "business_name": "测试业务",
        "business_status_id": str(uuid.uuid4()), "business_status_label": "草稿",
        "workflow_state": "running", "integration_status": "succeeded",
        "applicant_id": str(uuid.uuid4()), "revision": 1,
        "updated_at": datetime(2026, 11, 17, tzinfo=UTC).isoformat().replace("+00:00", "Z"),
    }  # fmt: skip


def test_a_summary_without_the_newer_fields_round_trips_unchanged() -> None:
    stored = legacy()
    dumped = RuntimeSummary.model_validate(stored).model_dump(mode="json")
    assert "applicant_name" not in dumped and "current_node_name" not in dumped
    assert snapshot_hash(dumped) == snapshot_hash(
        RuntimeSummary.model_validate(stored).model_dump(mode="json")
    )
    assert set(dumped) == set(stored)


def test_known_names_are_still_serialized() -> None:
    dumped = RuntimeSummary.model_validate(
        {**legacy(), "applicant_name": "张三", "current_node_name": "审批"}
    ).model_dump(mode="json")
    assert dumped["applicant_name"] == "张三" and dumped["current_node_name"] == "审批"
