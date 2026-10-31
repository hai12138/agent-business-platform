"""Approved H pure comparison; synthetic readbacks never qualify an actual engine."""

import json
from dataclasses import replace
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.content.live_domain import EngineMapping
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireResponse
from agent_platform_api.knowledge_engine.rc2_readback import (
    ExactTextFidelity,
    Rc2ReadbackCodec,
    Rc2TextReadback,
    validate_exact_text,
)
from agent_platform_api.knowledge_engine.rc2_source_mapping import (
    MAPPING_POLICY,
    MarkdownSourceMapping,
    derive_markdown_mapping,
    link_original_quote,
    mapped_extraction,
    validate_mapped_markdown,
)

SOURCE = "# 风扇维护说明\n\n关闭风扇后，由值班人员检查电源。确认正常后恢复运行。\n".encode()
EXTRACTED = "# 风扇维护说明\n关闭风扇后，由值班人员检查电源。确认正常后恢复运行。"
TRANSFORM = ExactConfigurationReference(
    id=UUID("f48a72ea-38e1-4850-a99e-c35cc85ce56b"), revision=1, sha256="a" * 64
)


def declare(source: bytes = SOURCE) -> MarkdownSourceMapping:
    return derive_markdown_mapping(source, sha256(source).hexdigest(), TRANSFORM)


def wire(
    source: bytes = SOURCE, chunks: tuple[str, ...] = (EXTRACTED,)
) -> tuple[EngineMapping, dict[str, Any]]:
    identity = EngineMapping(
        generation_id=uuid4(),
        source_id=uuid4(),
        file_id=uuid4(),
        sha256=sha256(source).hexdigest(),
        operation_id=uuid4(),
        dataset_id="synthetic-dataset",
        document_id="synthetic-document",
    )
    return identity, {
        "total": len(chunks),
        "doc": {
            "id": identity.document_id,
            "dataset_id": identity.dataset_id,
            "chunk_method": "general",
            "pipeline_id": "",
            "ingestion_status": "COMPLETED",
            "status": "1",
            "chunk_count": len(chunks),
        },
        "chunks": [
            {"chunk_id": f"synthetic-{i}", "content_with_weight": text, "available": True}
            for i, text in enumerate(chunks)
        ],
    }


def observed(source: bytes = SOURCE, chunks: tuple[str, ...] = (EXTRACTED,)) -> Rc2TextReadback:
    identity, value = wire(source, chunks)
    return Rc2ReadbackCodec().decode(
        identity, Rc2WireResponse(200, json.dumps({"code": 0, "data": value}).encode())
    )


@pytest.mark.parametrize("final_lf", [False, True])
@pytest.mark.parametrize("level", range(1, 7))
def test_exact_allowed_grammar_partition_and_measurement(level: int, final_lf: bool) -> None:
    heading = "#" * level + " 维护说明"
    source = (heading + "\n\n风扇关闭后，检查电源。" + ("\n" if final_lf else "")).encode()
    expected = heading + "\n风扇关闭后，检查电源。"
    declared = declare(source)
    source_cursor = output_cursor = 0
    copied = []
    for segment in declared.segments:
        assert segment.source_start == source_cursor
        assert segment.extracted_start == output_cursor
        assert segment.source_end > segment.source_start
        part = source[segment.source_start : segment.source_end]
        part.decode("utf-8", errors="strict")
        if segment.kind == "copy":
            assert segment.extracted_end - segment.extracted_start == len(part)
            copied.append(part)
        else:
            assert part == b"\n" and segment.extracted_end == output_cursor
        source_cursor, output_cursor = segment.source_end, segment.extracted_end
    assert source_cursor == len(source) and output_cursor == len(expected.encode())
    assert b"".join(copied) == expected.encode()
    assert len(source) - output_cursor == 1 + final_lf
    result = validate_mapped_markdown(source, declared, observed(source, (expected,)))
    assert result.source_bytes == len(source) and result.extracted_bytes == output_cursor
    assert result.kind == "mapped_markdown" and result.policy == MAPPING_POLICY
    assert result.mapping_digest == declared.digest() and result.mapping == declared
    assert result.chunk_count == 1 and not isinstance(result, ExactTextFidelity)
    assert not hasattr(result, "qualification") and not hasattr(result, "runtime_eligible")
    with pytest.raises(KnowledgeEngineError, match="fidelity_mismatch"):
        validate_exact_text(source, "text/markdown", observed(source, (expected,)))


def test_bound_is_complete_utf8_source_and_does_not_replace_upload_or_token_qualification() -> None:
    source = b"# A\n\n" + b"x" * 507
    result = declare(source)
    assert result.source_bytes == 512 and result.extracted_bytes == 511
    with pytest.raises(KnowledgeEngineError, match="unsupported"):
        declare(source + b"x")
    with pytest.raises(KnowledgeEngineError, match="unsupported"):
        declare(b"# A\n\n" + "中".encode() * 170)


@pytest.mark.parametrize(
    "source",
    [
        b"",
        b"# Heading\nparagraph",
        b"# Heading\n\n\nparagraph",
        b"# Heading\n\nbody\n\n",
        b"#Heading\n\nbody",
        b"####### Heading\n\nbody",
        b"# Heading #\n\nbody",
        b"# Heading \n\nbody",
        b"#  Heading\n\nbody",
        b"# Head  ing\n\nbody",
        b"# Heading\n\n body",
        b"# Heading\n\nbody ",
        b"# Heading\n\nbo  dy",
        b"# Heading\n\nbody\nsecond",
        b"# Heading\r\n\r\nbody",
        b"# Heading\n\nbody\r",
        b"# Heading\n\nbo\tdy",
        b"\xef\xbb\xbf# Heading\n\nbody",
        b"# Heading\n\n**bold**",
        b"# Heading\n\ntext_emphasis",
        b"# Heading\n\n[x](url)",
        b"# Heading\n\n![x](url)",
        b"# Heading\n\n<html>",
        b"# Heading\n\na &amp; b",
        b"# Heading\n\n`code`",
        b"# Heading\n\n|table|",
        b"# Heading\n\n- item",
        b"# Heading\n\n1. item",
        b"# Heading\n\nbody\\",
        b"# Heading\n\n\xff",
        "# Heading\n\nCafe\u0301".encode(),
        "# Heading\n\n文本\u00a0内容".encode(),
    ],
)
def test_outside_policy_rejects_without_normalization(source: bytes) -> None:
    with pytest.raises(KnowledgeEngineError, match="unsupported"):
        declare(source)


def test_predeclared_digest_binds_exact_source_transform_and_omitted_bytes() -> None:
    value = declare()
    assert MarkdownSourceMapping.model_validate_json(value.model_dump_json()) == value
    assert declare().digest() == value.digest()
    changed_ref = TRANSFORM.model_copy(update={"revision": 2})
    assert (
        derive_markdown_mapping(SOURCE, value.source_sha256, changed_ref).digest() != value.digest()
    )
    assert declare(SOURCE[:-1]).digest() != value.digest()
    with pytest.raises(KnowledgeEngineError, match="unsupported"):
        derive_markdown_mapping(SOURCE, "0" * 64, TRANSFORM)
    with pytest.raises(KnowledgeEngineError, match="unsupported"):
        validate_mapped_markdown(SOURCE + b"x", value, observed())


@pytest.mark.parametrize(
    "change",
    [
        {"policy": "unknown"},
        {"policy": " rc2-md-heading-paragraph-map/1"},
        {"unknown": True},
        {"source_bytes": True},
        {"extracted_bytes": 12.0},
    ],
)
def test_public_or_persisted_mapping_shape_is_closed(change: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        MarkdownSourceMapping.model_validate({**declare().model_dump(), **change})


@pytest.mark.parametrize(
    "change",
    [
        {"source_bytes": 111},
        {"extracted_sha256": "0" * 64},
        {"extracted_bytes": 5},
        {"policy": "forged"},
    ],
)
def test_forged_constructed_mapping_is_not_trusted(change: dict[str, Any]) -> None:
    with pytest.raises(KnowledgeEngineError, match="mapping_mismatch"):
        validate_mapped_markdown(SOURCE, declare().model_copy(update=change), observed())


@pytest.mark.parametrize("mode", ["reorder", "gap", "content_omission", "output_gap", "duplicate"])
def test_mapping_cannot_omit_content_insert_reorder_or_leave_unaccounted_bytes(mode: str) -> None:
    value = declare()
    segments = list(value.segments)
    if mode == "reorder":
        segments.reverse()
    elif mode == "gap":
        segments[0] = segments[0].model_copy(update={"source_end": segments[0].source_end - 1})
    elif mode == "content_omission":
        segments[2] = segments[2].model_copy(update={"kind": "omit_separator"})
    elif mode == "output_gap":
        segments[2] = segments[2].model_copy(update={"extracted_start": 0})
    else:
        segments.append(segments[2])
    forged = value.model_copy(update={"segments": tuple(segments)})
    with pytest.raises(KnowledgeEngineError, match="mapping_mismatch"):
        validate_mapped_markdown(SOURCE, forged, observed())


@pytest.mark.parametrize(
    "chunks",
    [
        (EXTRACTED + "\n",),
        (EXTRACTED[:-1],),
        (EXTRACTED.replace("# ", ""),),
        (EXTRACTED.replace("检查", "替换"),),
        ("insert " + EXTRACTED,),
        tuple(EXTRACTED.split("\n")),
        (EXTRACTED, EXTRACTED),
        tuple(reversed(EXTRACTED.split("\n"))),
    ],
)
def test_readback_is_one_predeclared_exact_extraction(chunks: tuple[str, ...]) -> None:
    with pytest.raises(KnowledgeEngineError, match="mapping_mismatch"):
        validate_mapped_markdown(SOURCE, declare(), observed(chunks=chunks))


def test_wrong_source_and_invalid_readback_identity_cannot_satisfy_mapping() -> None:
    value, readback = declare(), observed()
    for changed in (
        replace(readback, mapping=readback.mapping.model_copy(update={"sha256": "b" * 64})),
        replace(readback, chunk_ids=()),
        replace(readback, chunk_ids=("../escape",)),
        replace(readback, response_digest="not-a-hash"),
    ):
        with pytest.raises(KnowledgeEngineError):
            validate_mapped_markdown(SOURCE, value, changed)


@pytest.mark.parametrize(
    "field,value",
    [
        ("available", False),
        ("image_id", "image"),
        ("question_kwd", ["invented"]),
    ],
)
def test_mapping_does_not_relax_public_readback_availability_or_enrichment(
    field: str, value: Any
) -> None:
    identity, body = wire()
    body["chunks"][0][field] = value
    with pytest.raises(KnowledgeEngineError):
        Rc2ReadbackCodec().decode(
            identity, Rc2WireResponse(200, json.dumps({"code": 0, "data": body}).encode())
        )


def test_quotes_keep_original_multibyte_offsets_and_account_for_omitted_structure() -> None:
    value = declare()
    quote = "由值班人员检查电源。"
    start = SOURCE.index(quote.encode())
    end = start + len(quote.encode())
    linked = link_original_quote(SOURCE, value, start, end, quote)
    assert len(linked) == 1 and linked[0].kind == "copy"
    assert linked[0].extracted_start == start - 1 and linked[0].extracted_end == end - 1
    assert SOURCE[start:end] == quote.encode()
    all_ranges = link_original_quote(SOURCE, value, 0, len(SOURCE), SOURCE.decode())
    assert all_ranges == value.segments
    assert [
        SOURCE[s.source_start : s.source_end] for s in all_ranges if s.kind == "omit_separator"
    ] == [b"\n", b"\n"]
    for bad_start, bad_end, bad_text in (
        (start + 1, end, quote),
        (start, end - 1, quote),
        (start, end, "替换原文"),
        (True, end, quote),
        (-1, end, quote),
        (start, len(SOURCE) + 1, quote),
    ):
        with pytest.raises(KnowledgeEngineError, match="quote_mismatch"):
            link_original_quote(SOURCE, value, bad_start, bad_end, bad_text)


def test_explicit_canonical_mapping_and_digest_cover_every_byte_and_reference() -> None:
    source = b"# A\n\nBody\n"
    value = declare(source)
    expected = {
        "policy": MAPPING_POLICY,
        "source_sha256": sha256(source).hexdigest(),
        "source_bytes": 10,
        "extracted_sha256": sha256(b"# A\nBody").hexdigest(),
        "extracted_bytes": 8,
        "segments": [
            {
                "kind": "copy",
                "source_start": 0,
                "source_end": 4,
                "extracted_start": 0,
                "extracted_end": 4,
            },
            {
                "kind": "omit_separator",
                "source_start": 4,
                "source_end": 5,
                "extracted_start": 4,
                "extracted_end": 4,
            },
            {
                "kind": "copy",
                "source_start": 5,
                "source_end": 9,
                "extracted_start": 4,
                "extracted_end": 8,
            },
            {
                "kind": "omit_separator",
                "source_start": 9,
                "source_end": 10,
                "extracted_start": 8,
                "extracted_end": 8,
            },
        ],
        "transform": TRANSFORM.model_dump(mode="json"),
    }
    assert value.model_dump(mode="json") == expected
    assert mapped_extraction(source, value) == b"# A\nBody"
    assert (
        value.digest()
        == sha256(
            json.dumps(expected, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
    )


def test_runtime_forgery_cannot_smuggle_boolean_or_float_offsets() -> None:
    value = declare()
    for change in (
        {"source_bytes": float(value.source_bytes)},
        {
            "segments": (
                value.segments[0].model_copy(update={"source_start": False}),
                *value.segments[1:],
            )
        },
    ):
        with pytest.raises(KnowledgeEngineError, match="mapping_mismatch"):
            validate_mapped_markdown(SOURCE, value.model_copy(update=change), observed())


@pytest.mark.parametrize("level", range(1, 7))
@pytest.mark.parametrize("final_lf", [False, True])
def test_h_declaration_matches_predeclared_g_title_and_content_batches(
    level: int, final_lf: bool
) -> None:
    from agent_platform_api.knowledge_engine.rc2_manifest import derive_source_manifest

    source = ("#" * level + " 标题\n\n原文内容，保持不变。" + ("\n" if final_lf else "")).encode()
    declaration = declare(source)
    candidate = derive_source_manifest(source, "text/markdown", declaration.source_sha256)
    assert candidate.original == source and candidate.inputs[0] == ("source.md",)
    assert len(candidate.inputs) == 2 and len(candidate.inputs[1]) == 1
    expected = candidate.inputs[1][0]
    assert sha256(expected.encode()).hexdigest() == declaration.extracted_sha256
    assert candidate.predicted_readback == (expected,)
    assert (
        validate_mapped_markdown(source, declaration, observed(source, (expected,))).mapping
        == declaration
    )
