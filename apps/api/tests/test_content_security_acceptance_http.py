"""Finite TEST security display: source authority, exact history and legacy shape."""

from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_content_live_rc2 import synthetic_material

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.live_contracts import LiveCapabilities, PublicationSummary
from agent_platform_api.content.live_domain import LiveQualification
from agent_platform_api.content.live_publication import LivePublicationService
from agent_platform_api.content.live_v2_http import SecurityAcceptance, capabilities
from agent_platform_api.content_provider.security_waiver import TestSecurityWaiver as Waiver
from agent_platform_api.persistence import content_live_repository as persistence


def qualification(accepted: bool = True) -> LiveQualification:
    material = synthetic_material()
    actor = uuid4()
    past = datetime(2025, 1, 1, tzinfo=UTC)
    material = material.model_copy(
        update={"issued_at": past, "expires_at": past + timedelta(hours=1)}
    )
    if accepted:
        waiver = Waiver(
            open_findings=68,
            decision_digest="a" * 64,
            scan_digest="b" * 64,
            accepted_by=uuid4(),
            engine_instance=uuid4(),
            engine_artifact=material.profile.reference(),
            actor_id=actor,
            asset_id=material.asset_id,
            generation_id=material.generation_id,
            source_digest=material.source_digest,
            configuration_digest=material.configuration_digest,
            waived_checks=("no_unresolved_security_gate", "engine_only_broker"),
            issued_at=past,
            expires_at=past + timedelta(hours=1),
        )
        material = material.model_copy(update={"security_waiver": waiver})
    return LiveQualification(
        id=uuid4(), material=material, actor_id=actor, trace_id=uuid4(), created_at=past
    )


def surface(
    q: LiveQualification, *, published: bool = False, prepare: bool = False
) -> tuple[Any, Callable[[], dict[str, Any]]]:
    material = q.material
    summary = PublicationSummary(
        id=uuid4(),
        asset_id=material.asset_id,
        source_revision=1,
        generation_id=material.generation_id,
        source_digest=material.source_digest,
    )
    base = LiveCapabilities(
        asset_id=material.asset_id,
        generation_id=material.generation_id,
        source_revision=1,
        processing_state="complete",
        retrieve_allowed=False,
        publish_allowed=prepare,
        blockers=(),
        current_publication=summary if published else None,
    )
    publication = SimpleNamespace(**summary.model_dump(), qualification=q.reference())
    record = SimpleNamespace(
        id=material.generation_id, source_revision=1, source_digest=material.source_digest
    )
    service: Any = object.__new__(LivePublicationService)
    service.commands = SimpleNamespace(
        capabilities=Mock(return_value=base), _publication_scope=Mock(return_value=record)
    )
    service.repository = SimpleNamespace(
        publication_report=Mock(return_value=None),
        current_publication=Mock(return_value=publication),
        qualification_history=Mock(return_value=q),
        qualification=Mock(return_value=q),
        completion=Mock(
            return_value=SimpleNamespace(material=SimpleNamespace(qualification=q.reference()))
        ),
        require_no_pending=Mock(),
    )
    service.validation = SimpleNamespace(completed_validation=Mock())
    content = SimpleNamespace(
        repository=SimpleNamespace(transaction=nullcontext),
        asset=Mock(return_value=SimpleNamespace(environment="TEST", disabled=False, revision=1)),
    )
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(content_live_v2_service=service))
    )
    actor = Subject(id=uuid4(), kind=SubjectKind.HUMAN)

    def read() -> dict[str, Any]:
        return capabilities(
            material.asset_id, cast(Any, request), cast(Any, content), actor
        ).model_dump(mode="json")

    return service, read


def test_legacy_capabilities_omit_acceptance_and_preserve_closed_shape() -> None:
    service, read = surface(qualification(False), prepare=True)
    result = read()
    assert "security_acceptance" not in result
    assert len(result) == 13 and result["prepare_publication_allowed"] is True
    service.repository.qualification_history.assert_not_called()


def test_successful_completed_validation_exposes_only_finite_summary() -> None:
    service, read = surface(qualification(), prepare=True)
    result = read()["security_acceptance"]
    assert result == {
        "environment": "TEST",
        "disposition": "accepted_test_only",
        "finding_status": "OPEN",
        "open_findings": 68,
        "decision_digest": "a" * 64,
        "scan_digest": "b" * 64,
        "waived_checks": ["no_unresolved_security_gate", "engine_only_broker"],
    }
    service.validation.completed_validation.assert_called_once()
    assert not {"actor_id", "accepted_by", "engine_instance", "generation_id"}.intersection(result)


def test_failed_validation_never_projects_pre_dispatch_acceptance() -> None:
    service, read = surface(qualification(), prepare=True)
    service.validation.completed_validation.side_effect = ContentError(
        "live_validation_unavailable"
    )
    result = read()
    assert "security_acceptance" not in result and result["prepare_publication_allowed"] is False


def test_hidden_publication_never_reads_its_history_even_if_present() -> None:
    service, read = surface(qualification())
    assert "security_acceptance" not in read()
    service.repository.current_publication.assert_not_called()
    service.repository.qualification_history.assert_not_called()
    service.repository.qualification.assert_not_called()


def test_authorized_published_history_stays_visible_when_original_qualification_expired() -> None:
    service, read = surface(qualification(), published=True)
    result = read()
    assert (
        result["current_publication"] and result["security_acceptance"]["finding_status"] == "OPEN"
    )
    assert result["publish_allowed"] is False
    service.repository.qualification.assert_not_called()
    service.repository.qualification_history.assert_called_once()


def test_independent_publisher_retains_producer_acceptance_in_publication_history() -> None:
    producer = qualification()
    publisher = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    service, read = surface(producer, published=True)
    retained = producer.material
    service.live = SimpleNamespace(
        evidence=SimpleNamespace(read_qualified=Mock(return_value=retained)),
        _validate_material=Mock(return_value=retained),
    )
    service.repository.clock = Mock(return_value=producer.created_at)
    service.repository.save_qualification = Mock(side_effect=lambda value: value)
    record = SimpleNamespace(id=retained.generation_id)
    published = service._issue_publication(record, publisher, uuid4())
    assert published.actor_id == publisher.id != producer.actor_id
    assert published.material == retained
    service.repository.qualification_history.return_value = published
    service.repository.current_publication.return_value.qualification = published.reference()
    service.repository.qualification.reset_mock()
    result = read()
    assert result["current_publication"] is not None
    assert result["security_acceptance"]["decision_digest"] == "a" * 64
    assert result["security_acceptance"]["finding_status"] == "OPEN"
    service.repository.qualification.assert_not_called()
    service.repository.qualification_history.assert_called_once_with(published.reference())


@pytest.mark.parametrize(
    "field,value",
    [
        ("asset_id", uuid4()),
        ("generation_id", uuid4()),
        ("source_revision", 2),
        ("source_digest", "c" * 64),
    ],
)
def test_published_qualification_from_different_scope_is_rejected(field: str, value: Any) -> None:
    service, read = surface(qualification(), published=True)
    q = service.repository.qualification_history.return_value
    service.repository.qualification_history.return_value = q.model_copy(
        update={"material": q.material.model_copy(update={field: value})}
    )
    with pytest.raises(ContentError, match="live_qualification_unavailable"):
        read()


def test_different_validated_and_published_acceptance_cannot_be_combined() -> None:
    service, read = surface(qualification(), published=True, prepare=True)
    q = service.repository.qualification.return_value
    service.repository.qualification.return_value = q.model_copy(
        update={"material": q.material.model_copy(update={"security_waiver": None})}
    )
    with pytest.raises(ContentError, match="live_security_acceptance_mismatch"):
        read()


def test_history_reads_exact_digest_reference_without_weakening_current_guard(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    q = qualification()
    payload = q.model_dump(mode="json")
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = (digest(payload), payload)
    monkeypatch.setattr(persistence, "platform_connection", lambda _: nullcontext(connection))
    repository = object.__new__(persistence.PostgresLiveContentRepository)
    repository.dsn = "synthetic-no-network"
    assert repository.qualification_history(q.reference()) == q
    sql, args = connection.execute.call_args.args
    assert args == (q.id,) and "clock_timestamp" not in sql and "revocation" not in sql
    connection.execute.return_value.fetchone.return_value = None
    with pytest.raises(ContentError):
        repository.qualification(q.id)
    sql = connection.execute.call_args.args[0]
    assert "expires_at>clock_timestamp()" in sql and "live_qualification_revocation" in sql


@pytest.mark.parametrize("mode", ["missing", "wrong_digest", "wrong_reference"])
def test_history_rejects_unverifiable_reference(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    q = qualification()
    payload = q.model_dump(mode="json")
    row = (
        None
        if mode == "missing"
        else ("c" * 64 if mode == "wrong_digest" else digest(payload), payload)
    )
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = row
    monkeypatch.setattr(persistence, "platform_connection", lambda _: nullcontext(connection))
    repository = object.__new__(persistence.PostgresLiveContentRepository)
    repository.dsn = "synthetic-no-network"
    ref = (
        q.reference().model_copy(update={"sha256": "d" * 64})
        if mode == "wrong_reference"
        else q.reference()
    )
    with pytest.raises(ContentError):
        repository.qualification_history(ref)


@pytest.mark.parametrize("value", [0, True, 1.5, "68", 10001])
def test_summary_count_is_a_positive_strict_bounded_integer(value: Any) -> None:
    with pytest.raises(ValidationError):
        SecurityAcceptance.model_validate(
            dict(
                open_findings=value,
                decision_digest="a" * 64,
                scan_digest="b" * 64,
                waived_checks=("no_unresolved_security_gate",),
            )
        )
