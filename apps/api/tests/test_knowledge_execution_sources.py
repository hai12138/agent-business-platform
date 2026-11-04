from hashlib import sha256
from uuid import uuid4

import pytest

from agent_platform_api.content.execution_sources import SourceMappingError, attribute_chunks
from agent_platform_api.content.extraction import DocumentText, TextLocation


def document(text: str) -> DocumentText:
    raw = text.encode()
    return DocumentText(
        file_id=uuid4(),
        source_sha256=sha256(raw).hexdigest(),
        text=text,
        text_sha256=sha256(raw).hexdigest(),
        byte_length=len(raw),
        original_bytes=True,
        locations=(TextLocation(kind="original", number=1, start=0, end=len(raw)),),
    )


def test_normalization_is_explicit_but_quote_retains_exact_source_whitespace() -> None:
    value = document("问题：\n报修后谁处理？\n\n答案：调度人员。\n")
    result = attribute_chunks(value, ("问题：报修后谁处理？答案：调度人员。",))
    assert result.complete
    assert result.normalization == "whitespace-only/1"
    (citation,) = result.citations
    assert citation.quote == value.text.rstrip("\n")
    assert citation.start == 0 and citation.end == value.byte_length - 1
    assert citation.file_id == value.file_id and citation.original_bytes


def test_unordered_and_overlapping_chunks_cover_the_same_original() -> None:
    value = document("第一句。\n第二句。\n第三句。")
    result = attribute_chunks(value, ("第三句。", "第一句。第二句。", "第二句。第三句。"))
    assert result.complete
    assert result.citations[0].quote == "第三句。"
    assert result.citations[1].quote == "第一句。\n第二句。"


def test_missing_repeated_paragraph_cannot_claim_full_coverage() -> None:
    value = document("重复一句。\n重复一句。")
    first = attribute_chunks(value, ("重复一句。",))
    assert not first.complete
    both = attribute_chunks(value, ("重复一句。", "重复一句。"))
    assert both.complete
    assert both.citations[0].start != both.citations[1].start


@pytest.mark.parametrize(
    "chunk", ["调度人员关闭工单。", "处理完成后取消工单。", "处理完成后关闭工单"]
)
def test_modified_or_missing_text_never_invents_full_source_fidelity(chunk: str) -> None:
    value = document("处理完成后关闭工单。")
    if chunk == "处理完成后关闭工单":
        assert not attribute_chunks(value, (chunk,)).complete
    else:
        with pytest.raises(SourceMappingError, match="not_in_source"):
            attribute_chunks(value, (chunk,))


def test_pdf_citation_offsets_address_the_versioned_projection_and_pages() -> None:
    value = document("第一頁\nSecond page")
    first_end = len("第一頁".encode())
    value = value.model_copy(
        update={
            "original_bytes": False,
            "source_sha256": "a" * 64,
            "locations": (
                TextLocation(kind="page", number=1, start=0, end=first_end),
                TextLocation(kind="page", number=2, start=first_end + 1, end=value.byte_length),
            ),
        }
    )
    result = attribute_chunks(value, ("第一頁", "Secondpage"))
    assert result.complete
    assert not result.citations[1].original_bytes
    assert result.citations[1].start == first_end + 1
    assert result.citations[1].locations[0].number == 2
    assert result.citations[1].quote == "Second page"
    assert result.citations[1].source_sha256 == "a" * 64


def test_corrupt_projection_and_unattributed_range_are_rejected() -> None:
    value = document("设备")
    for changed in (
        value.model_copy(update={"text_sha256": "f" * 64}),
        value.model_copy(update={"byte_length": 1}),
        value.model_copy(update={"locations": ()}),
        value.model_copy(
            update={"locations": (TextLocation(kind="original", number=1, start=0, end=3),)}
        ),
    ):
        with pytest.raises(SourceMappingError):
            attribute_chunks(changed, ("设备",))
