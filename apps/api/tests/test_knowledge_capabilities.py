"""Content capabilities report the real knowledge state, the same marker 模型配置 shows as 已启用."""

from pathlib import Path

import pytest

from agent_platform_api.content.domain import Capabilities
from agent_platform_api.knowledge_setup import api as setup


def test_the_marker_decides_whether_processing_is_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(setup, "SECRETS_DIR", tmp_path)
    assert setup.knowledge_enabled() is False
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "enabled.json").write_text("{}")
    assert setup.knowledge_enabled() is True
    assert setup.knowledge_enabled(tmp_path / "elsewhere") is False


def test_capabilities_carry_a_real_boolean_and_keep_retrieval_and_publication_off() -> None:
    base = {"file_max_bytes": 1, "request_max_bytes": 2, "stored_bytes_limit": 3}
    assert Capabilities(**base).processing_available is False
    enabled = Capabilities(**base, processing_available=True).model_dump(mode="json")
    assert enabled["processing_available"] is True
    assert enabled["retrieval_available"] is False and enabled["publication_available"] is False
