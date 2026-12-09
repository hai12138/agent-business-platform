"""A knowledge-only version (no capabilities, no data-QA) freezes and passes preflight."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_agent_assembly_integrity import AssemblyIntegrityScenario
from test_agent_assembly_integrity import assembled_agent as assembled_agent  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.release_governance.source import PlatformReleaseSource


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_freeze_accepts_knowledge_only_and_still_refuses_an_empty_composition(
    assembled_agent: AssemblyIntegrityScenario,  # noqa: F811
) -> None:
    scenario = assembled_agent
    service, subject = scenario.service, scenario.source.subject
    base = scenario.frozen.configuration.model_copy(update={"publication_ids": ()})
    empty = service.create(base, subject=subject, trace_id=uuid4())
    with pytest.raises(AgentError, match="published_capability_required"):
        service.freeze(empty.id, empty.revision, subject=subject, trace_id=uuid4())
    reference = ResourceReference(resource_id=uuid4(), version="2")
    validated: list[tuple[ResourceReference, ...]] = []
    service.knowledge = SimpleNamespace(  # type: ignore[assignment]
        validate=lambda references, subject, trace_id: validated.append(references)
    )
    knowledge_only = service.create(
        base.model_copy(update={"extra_knowledge": (reference,), "name": "knowledge only"}),
        subject=subject,
        trace_id=uuid4(),
    )
    frozen = service.freeze(
        knowledge_only.id, knowledge_only.revision, subject=subject, trace_id=uuid4()
    )
    assert frozen.capabilities == () and frozen.configuration.extra_knowledge == (reference,)
    assert validated == [(reference,)]  # the knowledge is still validated at freeze
    # an agent with a capability freezes exactly as before
    assert scenario.frozen.capabilities


def source_without_capabilities(model_evidence_hash: str | None) -> SimpleNamespace:
    configuration = SimpleNamespace(
        id=uuid4(),
        extra_knowledge=(),
        data_qa_models=(),
        model=None,
        model_policy=SimpleNamespace(resource_id=uuid4()),
    )
    version = SimpleNamespace(
        id=uuid4(), integrity_hash="d" * 64, capabilities=(), configuration=configuration
    )
    availability = SimpleNamespace(integrity_hash="e" * 64, model_evidence_hash=model_evidence_hash)
    return SimpleNamespace(
        version=version,
        configuration=SimpleNamespace(id=uuid4()),
        availability=availability,
        content_hash="f" * 64,
    )


def reader_for(source: SimpleNamespace, model_valid: bool = True) -> PlatformReleaseSource:
    runtime = Mock(spec=AgentRuntimeServices)
    runtime.routing_evaluations = MagicMock()
    runtime.routing_evaluations.repository.latest_completed.return_value = None
    availability = MagicMock()
    availability.administration.repository.get.return_value = source.configuration
    availability.repository.find.return_value = source.availability
    availability.knowledge = None
    availability.model_policies.resolve.return_value = SimpleNamespace(
        evidence=SimpleNamespace(model_dump=lambda mode: {"model": "x"})
    )
    runtime.availability = availability
    return PlatformReleaseSource(Mock(), runtime)


def test_preflight_treats_routing_as_not_applicable_and_checks_the_model_by_resolution() -> None:
    source = source_without_capabilities(model_evidence_hash=None)
    candidate = SimpleNamespace(source=source, content_hash="f" * 64, environment="TEST")
    checks = {c.code: c for c in reader_for(source).inspect(candidate, Mock(), uuid4())}  # type: ignore[arg-type]
    assert checks["routing_evaluation_passed"].passed
    assert checks["model_binding"].passed
    assert checks["test_availability_current"].passed and checks["immutable_content"].passed
    assert not any(code.startswith("capability_") for code in checks)


def test_a_version_with_capabilities_still_needs_a_routing_run_and_matching_model_evidence() -> (
    None
):
    source = source_without_capabilities(model_evidence_hash=None)
    source.version.capabilities = (SimpleNamespace(publication_id=uuid4(), digest="1" * 64),)
    check = reader_for(source)._routing_check(source)  # type: ignore[arg-type] # noqa: SLF001
    assert check.code == "routing_evaluation_passed" and not check.passed
    candidate = SimpleNamespace(source=source, content_hash="f" * 64, environment="TEST")
    checks = {c.code: c for c in reader_for(source).inspect(candidate, Mock(), uuid4())}  # type: ignore[arg-type]
    assert not checks["model_binding"].passed  # evidence hash missing: no free pass
