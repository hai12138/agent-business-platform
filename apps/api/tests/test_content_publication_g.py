"""Closed G3 declarations and exact source quotation semantics, without external IO."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.domain import digest
from agent_platform_api.content.live_publication_domain import (
    PreparePublication,
    PublishReport,
    QuoteConfirmation,
    SourceQuote,
)


def quote(text="  原文\n\t"):
    payload = {
        "source_id": uuid4(),
        "file_id": uuid4(),
        "sha256": "a" * 64,
        "start_byte": 3,
        "end_byte": 3 + len(text.encode()),
        "text": text,
    }
    return {"id": digest(payload), **payload}


def test_quote_preserves_original_whitespace_and_utf8_byte_offsets():
    value = SourceQuote.model_validate(quote())
    assert value.text == "  原文\n\t"
    assert value.end_byte - value.start_byte == 10
    assert value.end_byte - value.start_byte != len(value.text)


@pytest.mark.parametrize(
    "change",
    [
        {"id": "f" * 64},
        {"end_byte": 10},
        {"start_byte": True},
        {"text": "原文"},
        {"foreign": "value"},
    ],
)
def test_quote_cannot_change_identity_range_or_source_text(change):
    with pytest.raises(ValidationError):
        SourceQuote.model_validate({**quote(), **change})


@pytest.mark.parametrize("confirmed", [False, 1, "true", None])
def test_coverage_confirmation_is_literal_human_true(confirmed):
    with pytest.raises(ValidationError):
        QuoteConfirmation(requirement_id=uuid4(), quote_ids=("a" * 64,), confirmed=confirmed)


def test_duplicate_quotes_and_duplicate_requirements_are_rejected():
    with pytest.raises(ValidationError):
        QuoteConfirmation(requirement_id=uuid4(), quote_ids=("a" * 64, "a" * 64), confirmed=True)
    identity = uuid4()
    with pytest.raises(ValidationError):
        PreparePublication(
            operation="prepare_publication",
            generation_id=uuid4(),
            expected_revision=1,
            business_id=uuid4(),
            business_revision=1,
            requirement_ids=(identity, identity),
            idempotency_key=uuid4(),
        )
    confirmation = QuoteConfirmation(requirement_id=uuid4(), quote_ids=("a" * 64,), confirmed=True)
    with pytest.raises(ValidationError):
        PublishReport(
            operation="publish",
            generation_id=uuid4(),
            expected_revision=1,
            report_id=uuid4(),
            report_digest="b" * 64,
            confirmations=(confirmation, confirmation),
            idempotency_key=uuid4(),
        )


@pytest.mark.parametrize("value", [0, -1, True, "1"])
def test_prepare_revisions_are_strict_positive_integers(value):
    with pytest.raises(ValidationError):
        PreparePublication(
            operation="prepare_publication",
            generation_id=uuid4(),
            expected_revision=value,
            business_id=uuid4(),
            business_revision=1,
            requirement_ids=(uuid4(),),
            idempotency_key=uuid4(),
        )


def test_prepare_cannot_supply_provider_validation_or_requirement_description():
    with pytest.raises(ValidationError):
        PreparePublication.model_validate(
            {
                "operation": "prepare_publication",
                "generation_id": uuid4(),
                "expected_revision": 1,
                "business_id": uuid4(),
                "business_revision": 1,
                "requirement_ids": [uuid4()],
                "idempotency_key": uuid4(),
                "provider_completions": [],
                "description": "invented",
            }
        )


@pytest.mark.parametrize("state,completion", [("pending_verification", "uuid"), ("complete", None)])
def test_processing_receipt_never_claims_unverified_completion(state, completion):
    from agent_platform_api.content.live_publication_domain import ProcessingSummary

    with pytest.raises(ValidationError):
        ProcessingSummary(
            generation_id=uuid4(),
            processing_state=state,
            completion_id=uuid4() if completion else None,
        )


def test_processing_receipt_requires_explicit_null_and_verify_requires_complete():
    from agent_platform_api.content.live_publication_domain import (
        ProcessingSummary,
        PublicationReceipt,
    )

    with pytest.raises(ValidationError):
        ProcessingSummary(generation_id=uuid4(), processing_state="pending_verification")
    generation = uuid4()
    payload = {
        "id": uuid4(),
        "asset_id": uuid4(),
        "generation_id": generation,
        "operation": "process",
        "idempotency_key": uuid4(),
        "status": "completed",
        "result": {
            "processing": {
                "generation_id": generation,
                "processing_state": "pending_verification",
                "completion_id": None,
            }
        },
    }
    assert PublicationReceipt.model_validate(payload).result.processing.completion_id is None
    with pytest.raises(ValidationError, match="processing_operation_state_mismatch"):
        PublicationReceipt.model_validate(payload | {"operation": "verify_process"})
    completed = payload | {
        "result": {
            "processing": {
                "generation_id": generation,
                "processing_state": "complete",
                "completion_id": uuid4(),
            }
        }
    }
    with pytest.raises(ValidationError, match="processing_operation_state_mismatch"):
        PublicationReceipt.model_validate(completed)
    verified = PublicationReceipt.model_validate(completed | {"operation": "verify_process"})
    assert verified.result.processing.completion_id is not None


def test_process_budget_digest_binds_semantic_command_and_excludes_tightening_only():
    from datetime import UTC, datetime, timedelta

    from agent_platform_api.content.live_publication_domain import ProcessLive
    from agent_platform_api.content.live_v2_service import LiveV2Service

    payload = {
        "operation": "process",
        "generation_id": uuid4(),
        "expected_revision": 1,
        "idempotency_key": uuid4(),
        "budget": {
            "offer_digest": "a" * 64,
            "max_requests": 10,
            "max_input_bytes": 1000,
            "max_tokens": 1000,
            "max_cost_minor": 10,
            "request_max_tokens": 100,
            "expires_at": datetime.now(UTC) + timedelta(minutes=1),
        },
    }
    first = ProcessLive.model_validate(payload)
    second = ProcessLive.model_validate(
        payload | {"budget": payload["budget"] | {"max_requests": 5}}
    )
    asset = uuid4()
    assert LiveV2Service.process_digest(asset, first) == LiveV2Service.process_digest(asset, second)
    changed = first.model_copy(update={"idempotency_key": uuid4()})
    assert LiveV2Service.process_digest(asset, first) != LiveV2Service.process_digest(
        asset, changed
    )
    with pytest.raises(ValidationError):
        ProcessLive.model_validate(payload | {"qualification": "forged"})


def fidelity_report(fidelity=None):
    from datetime import UTC, datetime

    from agent_platform_api.content.live_publication_domain import ValidationReport

    original = quote("# Original\n\nParagraph\n")
    original["start_byte"] = 0
    original["end_byte"] = len(original["text"].encode())
    original["id"] = digest({k: v for k, v in original.items() if k != "id"})
    return ValidationReport(
        id=uuid4(),
        digest="a" * 64,
        asset_id=uuid4(),
        generation_id=uuid4(),
        source_revision=1,
        source_digest="b" * 64,
        business_id=uuid4(),
        business_name="Synthetic",
        business_revision=1,
        requirements=({"id": uuid4(), "description": "Original coverage"},),
        quotes=(original,),
        fidelity=({"source_id": original["source_id"], "kind": "exact_bytes"},)
        if fidelity is None
        else fidelity,
        created_at=datetime.now(UTC),
    )


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "approximate"},
        {"policy": "unqualified"},
        {"extra": True},
        {"original_bytes": True},
        {"extracted_bytes": "19"},
        {"original_bytes": 513},
        {"extracted_bytes": 0},
        {"extracted_bytes": 18},
    ],
)
def test_mapped_fidelity_is_closed_and_only_omits_declared_separators(change):
    from agent_platform_api.content.live_publication_domain import MappedSourceFidelity

    value = {
        "source_id": uuid4(),
        "kind": "mapped_markdown",
        "policy": "rc2-md-heading-paragraph-map/1",
        "mapping_digest": "c" * 64,
        "original_bytes": 21,
        "extracted_bytes": 19,
    }
    assert MappedSourceFidelity.model_validate(value).original_bytes == 21
    with pytest.raises(ValidationError):
        MappedSourceFidelity.model_validate(value | change)


@pytest.mark.parametrize("change", ["missing", "empty", "duplicate", "foreign", "exact_extra"])
def test_report_requires_unique_fidelity_for_each_original_source(change):
    from agent_platform_api.content.live_publication_domain import ValidationReport

    value = fidelity_report().model_dump(mode="json")
    if change == "missing":
        del value["fidelity"]
    elif change == "empty":
        value["fidelity"] = []
    elif change == "duplicate":
        value["fidelity"] *= 2
    elif change == "foreign":
        value["fidelity"][0]["source_id"] = str(uuid4())
    else:
        value["fidelity"][0]["policy"] = "rc2-md-heading-paragraph-map/1"
    with pytest.raises(ValidationError):
        ValidationReport.model_validate(value)


def test_report_digest_includes_fidelity_discriminator_and_mapping():
    from agent_platform_api.content.configuration import ExactConfigurationReference
    from agent_platform_api.content.live_publication_domain import ReportRecord, SourceMeasurement

    report = fidelity_report()
    ref = ExactConfigurationReference(id=uuid4(), revision=1, sha256="d" * 64)
    original = report.quotes[0]
    body = {
        "report": report,
        "command_id": uuid4(),
        "actor_id": uuid4(),
        "trace_id": uuid4(),
        "configuration_digest": "c" * 64,
        "mapping_digest": "d" * 64,
        "business_digest": "e" * 64,
        "completion": ref,
        "qualification": ref,
        "measurements": (
            {
                "source_id": original.source_id,
                "file_id": original.file_id,
                "sha256": original.sha256,
                "media_type": "text/markdown",
                "readback_digest": "f" * 64,
                "comparison_digest": "0" * 64,
                "chunk_count": 1,
            },
        ),
        "provider_completions": (ref,),
    }
    body["measurements"] = tuple(SourceMeasurement.model_validate(v) for v in body["measurements"])
    unsigned = ReportRecord.model_construct(**body)
    body["report"] = report.model_copy(update={"digest": unsigned.calculated_digest()})
    signed = ReportRecord.model_validate(body)
    value = signed.model_dump(mode="json")
    value["report"]["fidelity"][0] = {
        "source_id": str(original.source_id),
        "kind": "mapped_markdown",
        "policy": "rc2-md-heading-paragraph-map/1",
        "mapping_digest": "2" * 64,
        "original_bytes": 22,
        "extracted_bytes": 20,
    }
    with pytest.raises(ValidationError, match="invalid_validation_report_digest"):
        ReportRecord.model_validate(value)


@pytest.mark.parametrize("field", ["file_id", "sha256"])
def test_report_cannot_share_one_fidelity_for_conflicting_file_identity(field):
    from agent_platform_api.content.live_publication_domain import ValidationReport

    value = fidelity_report().model_dump(mode="json")
    second = value["quotes"][0].copy()
    second["start_byte"] = second["end_byte"]
    second["end_byte"] += len(second["text"].encode())
    second[field] = str(uuid4()) if field == "file_id" else "9" * 64
    second["id"] = digest({k: v for k, v in second.items() if k != "id"})
    value["quotes"].append(second)
    with pytest.raises(ValidationError, match="publication_source_identity_mismatch"):
        ValidationReport.model_validate(value)
