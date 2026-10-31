"""Pure candidate derivation; these tests never qualify an actual selected engine."""

from dataclasses import replace
from hashlib import sha256
from typing import Literal
from uuid import uuid4

import pytest

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_manifest import (
    CandidateManifest,
    derive_query_manifest,
    derive_source_manifest,
    qualified_inputs,
)


@pytest.mark.parametrize("media", ["text/plain", "text/markdown"])
def test_exact_short_source_keeps_title_and_order_without_qualification(
    media: Literal["text/plain", "text/markdown"],
) -> None:
    raw = "关闭风扇后由值班人员检查电源".encode()
    candidate = derive_source_manifest(raw, media, sha256(raw).hexdigest())
    assert candidate.inputs == (
        ("source.txt" if media == "text/plain" else "source.md",),
        (raw.decode(),),
    )
    assert candidate.source_bytes == len(raw)
    assert not hasattr(candidate, "qualification")
    with pytest.raises(KnowledgeEngineError, match="unqualified"):
        qualified_inputs(candidate)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b" x",
        b"x ",
        b"x\r\ny",
        b"x\ty",
        b"\xef\xbb\xbfx",
        b"\xff",
        b"# heading",
        b"a **bold**",
        b"[x](https://localhost)",
        b"![x](a)",
        b"<html>",
        b"a &amp; b",
        b"a_b",
        b"a\\b",
        b"a  b",
        b"x" * 513,
        b"@@1##",
    ],
)
def test_unknown_transform_rejects_without_normalizing(raw: bytes) -> None:
    with pytest.raises(KnowledgeEngineError, match="unsupported"):
        derive_source_manifest(raw, "text/markdown", sha256(raw).hexdigest())


def test_source_hash_change_rejects_and_query_keeps_exact_question() -> None:
    with pytest.raises(KnowledgeEngineError):
        derive_source_manifest(b"different", "text/plain", sha256(b"original").hexdigest())
    candidate = derive_query_manifest("报修由谁处理？")
    assert candidate.inputs == (("报修由谁处理？",),) and candidate.filename is None
    assert candidate.source_digest == sha256("报修由谁处理？".encode()).hexdigest()
    for query in ("", "?", " x", "x\n", "https://localhost", "x" * 513):
        with pytest.raises(KnowledgeEngineError):
            derive_query_manifest(query)


def test_exact_candidate_and_current_receipt_are_both_required() -> None:
    candidate = derive_source_manifest(b"repair", "text/plain", sha256(b"repair").hexdigest())
    reference = ExactConfigurationReference(id=uuid4(), revision=1, sha256="a" * 64)
    seen: list[tuple[CandidateManifest, ExactConfigurationReference]] = []

    def synthetic_current(value: CandidateManifest, ref: ExactConfigurationReference) -> None:
        seen.append((value, ref))

    assert qualified_inputs(candidate, reference, synthetic_current) == candidate.inputs
    assert seen == [(candidate, reference)]
    with pytest.raises(KnowledgeEngineError):
        qualified_inputs(
            replace(candidate, inputs=(("renamed.txt",), ("repair",))), reference, synthetic_current
        )
    assert len(seen) == 1

    def revoked(value: CandidateManifest, ref: ExactConfigurationReference) -> None:
        raise KnowledgeEngineError("revoked")

    with pytest.raises(KnowledgeEngineError, match="revoked"):
        qualified_inputs(candidate, reference, revoked)


def test_identical_title_collision_is_preserved_not_silently_deduplicated() -> None:
    first = derive_source_manifest(b"repair", "text/plain", sha256(b"repair").hexdigest())
    second = derive_source_manifest(b"dispatch", "text/plain", sha256(b"dispatch").hexdigest())
    assert first.inputs[0] == second.inputs[0] == ("source.txt",)
    assert first.digest() != second.digest()


def test_selected_heading_transform_preserves_original_and_does_not_claim_fidelity() -> None:
    raw = "# 风扇维护说明\n\n关闭风扇后，由值班人员检查电源。确认正常后恢复运行。\n".encode()
    assert (
        sha256(raw).hexdigest()
        == "e0bd1875b2295e0b67ef85a0d0eef2d347858662066356315dc454cf69cef70b"
    )
    predicted = "# 风扇维护说明\n关闭风扇后，由值班人员检查电源。确认正常后恢复运行。"
    candidate = derive_source_manifest(raw, "text/markdown", sha256(raw).hexdigest())
    assert candidate.original == raw and candidate.source_bytes == len(raw)
    assert candidate.inputs == (("source.md",), (predicted,))
    assert candidate.predicted_readback == (predicted,)
    assert not candidate.predicted_original_fidelity
    with pytest.raises(KnowledgeEngineError, match="unqualified"):
        qualified_inputs(candidate)


@pytest.mark.parametrize("separator", ["\n", "\n\n", "\r\n\r\n"])
def test_bounded_heading_changes_are_explicit_predictions(separator: str) -> None:
    raw = ("## Heading" + separator + "设备报修，由管理员处理。\n").encode()
    markdown = derive_source_manifest(raw, "text/markdown", sha256(raw).hexdigest())
    plain = derive_source_manifest(raw, "text/plain", sha256(raw).hexdigest())
    assert markdown.predicted_readback == ("## Heading\n设备报修，由管理员处理。",)
    assert plain.predicted_readback == (raw.decode().replace("\r\n", "\n"),)
    assert plain.inputs[1] == (plain.predicted_readback[0].strip(),)
    assert plain.original == markdown.original == raw


def test_unknown_heading_and_additional_blocks_still_reject() -> None:
    for text in (
        "#Heading\nbody",
        "# title #\nbody",
        "# title \nbody",
        "# title\n\n\nbody",
        "# title\n**bold**",
        "# title\npara\n\nsecond",
        "# title\n[x](url)",
    ):
        raw = text.encode()
        with pytest.raises(KnowledgeEngineError):
            derive_source_manifest(raw, "text/markdown", sha256(raw).hexdigest())
