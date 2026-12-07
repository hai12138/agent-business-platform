"""Finite failure codes for model output that the platform rejects (never provider text)."""

import re

OUTPUT_RULES = (
    "schema",
    "coverage",
    "class_fix_mismatch",
    "unknown_publication",
    "too_long",
    "duplicate_utterance",
    "data_qa_class",
    "unknown_data_qa_model",
)
_PROVIDER_CODE = re.compile(r"^provider_[a-z0-9_]{1,80}$")


def invalid_output(base: str, rule: str) -> str:
    if rule not in OUTPUT_RULES:
        raise ValueError("output_rule_unknown")
    return f"{base}_output_invalid:{rule}"


def failure_code(error: BaseException, fallback: str, agent_error_type: type) -> str:
    """Stable code of an unexpected failure: agent and provider codes pass through."""
    text = str(error)
    if isinstance(error, agent_error_type) and text:
        return text[:120]
    if _PROVIDER_CODE.fullmatch(text):
        return text
    return fallback
