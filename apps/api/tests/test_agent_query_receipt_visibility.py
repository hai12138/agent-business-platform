"""Retained summary reads reuse current authority without loading unrelated tasks."""

from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries
from agent_platform_api.agent.invocation_domain import AgentInvocationReceipt, QueryReceiptData
from agent_platform_api.agent.invocations import AgentInvocationService
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.query_models import InstancePage, RuntimeSummary


def test_retained_page_reuses_authorized_summaries_and_checks_missing_rows() -> None:
    queries = Mock(spec=BusinessCapabilityQueries)
    queries.queries = Mock(spec=RuntimeQueries)
    service = AgentInvocationService(Mock(), Mock(), queries)
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    summary = RuntimeSummary(
        id=uuid4(),
        business_id=uuid4(),
        version_id=uuid4(),
        deployment_id=uuid4(),
        business_name="Synthetic business",
        business_status_id=uuid4(),
        business_status_label="Complete",
        workflow_state="completed",
        integration_status="succeeded",
        applicant_id=subject.id,
        revision=1,
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    page = InstancePage(items=(summary,))
    receipt = AgentInvocationReceipt(
        invocation_ref=uuid4(),
        execution_id=uuid4(),
        trace_id=uuid4(),
        result_ref=uuid4(),
        result=QueryReceiptData(data=page),
    )
    original = receipt.model_dump(mode="json")
    service._visible(receipt, page, subject)
    queries.queries.instance_detail.assert_not_called()
    service._visible(receipt, InstancePage(items=(), next_cursor=uuid4()), subject)
    queries.queries.instance_detail.assert_called_once_with(summary.id, subject)
    queries.queries.instance_detail.reset_mock()
    queries.queries.instance_detail.side_effect = AccessDeniedError()
    for current in (
        InstancePage(items=()),
        InstancePage(items=(summary.model_copy(update={"version_id": uuid4()}),)),
    ):
        with pytest.raises(AccessDeniedError):
            service._visible(receipt, current, subject)
    assert queries.queries.instance_detail.call_count == 2
    assert receipt.model_dump(mode="json") == original


@pytest.mark.parametrize("completed", [True, False])
def test_combined_recovery_checks_current_authority_once(completed: bool) -> None:
    from contextlib import nullcontext

    repository = Mock()
    repository.transaction.side_effect = nullcontext
    invocation, receipt, current = Mock(), Mock() if completed else None, Mock()
    repository.get.return_value = invocation
    repository.receipt.return_value = receipt
    service = AgentInvocationService(repository, Mock(), Mock())
    service._current = Mock(return_value=current)  # type: ignore[method-assign]
    service._visible = Mock()  # type: ignore[method-assign]
    identifier, trace = uuid4(), uuid4()
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    assert service.read_retained(identifier, subject=subject, trace_id=trace) == (
        invocation,
        receipt,
    )
    service._current.assert_called_once_with(invocation, subject, trace, active=False)
    if completed:
        service._visible.assert_called_once_with(receipt, current, subject)
    else:
        service._visible.assert_not_called()
    repository.save.assert_not_called()
    repository.save_receipt.assert_not_called()
    repository.receipt.reset_mock()
    service._current.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        service.read_retained(identifier, subject=subject, trace_id=trace)
    repository.receipt.assert_not_called()
