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
