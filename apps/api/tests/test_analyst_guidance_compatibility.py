import io
import json
from typing import Any

import pytest
from pydantic import ValidationError
from test_analyst_discovery import no_io as no_io
from test_analyst_question_compatibility import canonical, retained, seal
from test_dsh_host_boundary import analyst_schema_module

from agent_platform_api.analyst.domain import ModelingGuidance, ProviderAnalystTurn
from agent_platform_api.analyst.guidance import ANALYST_GUIDANCE_RULES, ANALYST_GUIDANCE_VERSION
from agent_platform_api.business.version import snapshot_hash


def with_guidance(version: str | None, *, rich: bool = False) -> dict[str, Any]:
    _, raw = retained(rich=rich)
    job = raw["job"]
    if version is None:
        del job["context"]["modeling_guidance"]
    else:
        job["context"]["modeling_guidance"]["version"] = version
    job["context_canonical"] = canonical(job["context"])
    job["context_hash"] = snapshot_hash(job["context"])
    raw["provider_result"]["context_hash"] = job["context_hash"]
    seal(raw)
    return raw


@pytest.mark.parametrize("version", [None, "1", "2", "3"])
def test_supported_context_versions_preserve_canonical_bytes_and_hashes(
    version: str | None,
) -> None:
    raw = with_guidance(None if version is None else f"analyst-modeling-guidance/{version}")
    encoded = canonical(raw)
    restored = ProviderAnalystTurn.model_validate_json(encoded)
    assert canonical(restored.model_dump(mode="json")) == encoded
    assert restored.job.context_canonical == raw["job"]["context_canonical"]
    assert restored.job.context_hash == raw["job"]["context_hash"]
    assert restored.provider_result_canonical == raw["provider_result_canonical"]
    assert restored.result_hash == raw["result_hash"]
    if version is None:
        assert "modeling_guidance" not in restored.job.context.model_dump(mode="json")
    else:
        assert restored.job.context.modeling_guidance is not None
        assert restored.job.context.modeling_guidance.version.endswith(f"/{version}")


def test_new_context_and_question_metadata_read_together_without_new_generation() -> None:
    raw = with_guidance("analyst-modeling-guidance/3", rich=True)
    restored = ProviderAnalystTurn.model_validate(raw)
    assert restored.model_dump(mode="json") == raw
    assert restored.provider_result is not None
    assert restored.provider_result.context_hash == restored.job.context_hash


@pytest.mark.parametrize(
    "version", ["analyst-modeling-guidance/0", "analyst-modeling-guidance/4", ""]
)
def test_unknown_context_version_fails_even_with_consistent_hashes(version: str) -> None:
    with pytest.raises(ValidationError, match="version"):
        ProviderAnalystTurn.model_validate(with_guidance(version))


@pytest.mark.parametrize("fault", ["context_hash", "context_canonical", "result_context"])
def test_new_version_does_not_relax_context_evidence(fault: str) -> None:
    raw = with_guidance("analyst-modeling-guidance/3")
    if fault == "result_context":
        raw["provider_result"]["context_hash"] = "a" * 64
        seal(raw)
    else:
        raw["job"][fault] = "{}" if fault == "context_canonical" else "a" * 64
    with pytest.raises(ValidationError):
        ProviderAnalystTurn.model_validate(raw)


def test_default_and_current_writer_versions_remain_selected_explicitly() -> None:
    assert ModelingGuidance(rules=ANALYST_GUIDANCE_RULES).version == "analyst-modeling-guidance/1"
    assert ANALYST_GUIDANCE_VERSION == "analyst-modeling-guidance/3"
    _, raw = retained(rich=False)
    assert raw["job"]["context"]["modeling_guidance"] == {
        "version": ANALYST_GUIDANCE_VERSION, "rules": list(ANALYST_GUIDANCE_RULES),
    }


def test_current_dsh_schema_and_parser_preserve_selected_generation_contract(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    module = analyst_schema_module()
    monkeypatch.setattr(module.sys, "argv", ["validate_analyst.py", "schema"])
    assert module.main() == 0
    schema = json.loads(capsys.readouterr().out)
    assert "question_set" in schema["$defs"]["ProviderQuestions"]["properties"]
    assert "AnalystContentRejection" not in schema["$defs"]
    _, raw = retained(rich=True)
    monkeypatch.setattr(module.sys, "argv", ["validate_analyst.py", "parse"])
    response = io.StringIO(canonical(raw["provider_result"]["response"]))
    monkeypatch.setattr(module.sys, "stdin", response)
    assert module.main() == 0
    output = json.loads(capsys.readouterr().out)["output"]
    assert output == raw["provider_result"]["response"]
