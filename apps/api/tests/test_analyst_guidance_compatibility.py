import io
import json
from hashlib import sha256
from typing import Any

import pytest
from analyst_schema_support import analyst_schema_module
from pydantic import ValidationError
from test_analyst_discovery import no_io as no_io
from test_analyst_question_compatibility import canonical, retained, seal

from agent_platform_api.analyst.domain import ModelingGuidance, ProviderAnalystTurn
from agent_platform_api.analyst.guidance import (
    ANALYST_GUIDANCE_RULES,
    ANALYST_GUIDANCE_RULES_V7,
    ANALYST_GUIDANCE_RULES_V8,
    ANALYST_GUIDANCE_RULES_V9,
    ANALYST_GUIDANCE_VERSION,
)
from agent_platform_api.business.version import snapshot_hash

LEGACY_REQUIRED_RULE = (
    "required: true means the person starting the Business must supply the field at start. "
    "A field first filled by a later task stays required: false."
)
# Exact historical rule-list hashes from 75cdb7c (/1), 824bbe9 (/2) and 27c57f4 (/3).
LEGACY_RULE_HASHES = {
    "1": "fd350faec25a928963b1206cdf62e65a27063c2389d175dcb7cf343d280da401",
    "2": "27551a4057b8bb053a946dd52c33ce54c2c579d69545b3eac256e48a8bc0b408",
    "3": "71cc3d28c9d9a0a13de83b2ce3c1563dc675034dbb131f689c0ee7dbbe4a4fc6",
}


def retained_rules(version: str) -> tuple[str, ...]:
    v7 = ANALYST_GUIDANCE_RULES_V7  # historical /1–/7 lists are slices of the exact /7 rules
    if version == "analyst-modeling-guidance/10":
        return ANALYST_GUIDANCE_RULES
    if version == "analyst-modeling-guidance/9":
        return ANALYST_GUIDANCE_RULES_V9
    if version == "analyst-modeling-guidance/8":
        return ANALYST_GUIDANCE_RULES_V8
    if version == "analyst-modeling-guidance/1":
        return (
            *v7[:13],
            "Fields use stable UUIDs; ui_fields reference existing field ids. "
            "If statuses exist, exactly one is initial.",
            v7[16],
        )
    if version in {"analyst-modeling-guidance/2", "analyst-modeling-guidance/3"}:
        rules = (*v7[:15], LEGACY_REQUIRED_RULE, *v7[16:19])
        return rules[:17] if version.endswith("/2") else rules
    if version == "analyst-modeling-guidance/4":
        return v7[:19]
    if version == "analyst-modeling-guidance/5":
        return v7[:-2]
    if version == "analyst-modeling-guidance/6":
        return v7[:-1]
    if version == "analyst-modeling-guidance/7":
        return v7
    return ANALYST_GUIDANCE_RULES


def with_guidance(version: str | None, *, rich: bool = False) -> dict[str, Any]:
    _, raw = retained(rich=rich)
    job = raw["job"]
    if version is None:
        del job["context"]["modeling_guidance"]
    else:
        job["context"]["modeling_guidance"] = {
            "version": version,
            "rules": list(retained_rules(version)),
        }
    job["context_canonical"] = canonical(job["context"])
    job["context_hash"] = snapshot_hash(job["context"])
    raw["provider_result"]["context_hash"] = job["context_hash"]
    seal(raw)
    return raw


@pytest.mark.parametrize("version", [None, "1", "2", "3", "4"])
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
        assert restored.job.context.modeling_guidance.rules == retained_rules(
            f"analyst-modeling-guidance/{version}"
        )
        if version in LEGACY_RULE_HASHES:
            rules = raw["job"]["context"]["modeling_guidance"]["rules"]
            assert sha256(canonical(rules).encode()).hexdigest() == LEGACY_RULE_HASHES[version]


@pytest.mark.parametrize("version", ["3", "4", "5", "6"])
def test_new_context_and_question_metadata_read_together_without_new_generation(
    version: str,
) -> None:
    raw = with_guidance(f"analyst-modeling-guidance/{version}", rich=True)
    restored = ProviderAnalystTurn.model_validate(raw)
    assert restored.model_dump(mode="json") == raw
    assert restored.provider_result is not None
    assert restored.provider_result.context_hash == restored.job.context_hash


@pytest.mark.parametrize(
    "version", ["analyst-modeling-guidance/0", "analyst-modeling-guidance/11", ""]
)
def test_unknown_context_version_fails_even_with_consistent_hashes(version: str) -> None:
    with pytest.raises(ValidationError, match="version"):
        ProviderAnalystTurn.model_validate(with_guidance(version))


@pytest.mark.parametrize("version", ["3", "4", "5", "6", "7", "8", "9"])
@pytest.mark.parametrize("fault", ["context_hash", "context_canonical", "result_context"])
def test_new_version_does_not_relax_context_evidence(fault: str, version: str) -> None:
    raw = with_guidance(f"analyst-modeling-guidance/{version}")
    if fault == "result_context":
        raw["provider_result"]["context_hash"] = "a" * 64
        seal(raw)
    else:
        raw["job"][fault] = "{}" if fault == "context_canonical" else "a" * 64
    with pytest.raises(ValidationError):
        ProviderAnalystTurn.model_validate(raw)


def test_default_and_current_writer_versions_remain_selected_explicitly() -> None:
    assert ModelingGuidance(rules=ANALYST_GUIDANCE_RULES).version == "analyst-modeling-guidance/1"
    assert ANALYST_GUIDANCE_VERSION == "analyst-modeling-guidance/10"
    _, raw = retained(rich=False)
    assert raw["job"]["context"]["modeling_guidance"] == {
        "version": ANALYST_GUIDANCE_VERSION,
        "rules": list(ANALYST_GUIDANCE_RULES),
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
