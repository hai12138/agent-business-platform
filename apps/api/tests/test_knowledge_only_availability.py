# ruff: noqa: E501, F811
"""Migration 0152 and the state model: a knowledge-only version enables with no test evidence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from test_dataqa_agent_evidence import (
    UP131,
    H,
    availability_row,
    build_legacy_schema,
    insert,
    seed,
)
from test_datasets import stack  # noqa: F401

from agent_platform_api.agent.availability_domain import AgentRuntimeAvailabilityState

ROOT = Path(__file__).resolve().parents[3]
UP152 = (ROOT / "migrations/platform/0152_knowledge_only_availability.up.sql").read_text()
DOWN152 = (ROOT / "migrations/platform/0152_knowledge_only_availability.down.sql").read_text()


def knowledge_row(seed_row: dict, **payload: object) -> tuple:
    base, changed, evidence = availability_row(seed_row, evidence=False)
    base.update(payload)
    return (base, changed, evidence)


def test_state_model_accepts_knowledge_only_but_keeps_requiring_evidence_otherwise() -> None:
    base = {
        "configuration_id": str(uuid.uuid4()), "configuration_revision": 1, "configuration_digest": H,
        "agent_id": str(uuid.uuid4()), "agent_version_id": str(uuid.uuid4()), "agent_hash": H,
        "capabilities": [], "revision": 1, "actor_id": str(uuid.uuid4()), "trace_id": str(uuid.uuid4()),
        "changed_at": datetime.now(UTC).isoformat(), "integrity_hash": H,
    }  # fmt: skip
    with pytest.raises(ValueError, match="agent_availability_evidence_required"):
        AgentRuntimeAvailabilityState.model_validate(base)
    state = AgentRuntimeAvailabilityState.model_validate({**base, "knowledge_only": True})
    assert state.knowledge_only and state.model_dump(mode="json")["knowledge_only"] is True
    assert "knowledge_only" not in AgentRuntimeAvailabilityState.model_validate(
        {**base, "dataqa_evidence_id": str(uuid.uuid4()), "dataqa_evidence_hash": H}
    ).model_dump(mode="json")
    with pytest.raises(ValueError, match="agent_availability_evidence_incomplete"):
        AgentRuntimeAvailabilityState.model_validate(
            {
                **base,
                "knowledge_only": True,
                "dataqa_evidence_id": str(uuid.uuid4()),
                "dataqa_evidence_hash": H,
            }
        )


def test_migration_0152_allows_only_the_marked_evidence_free_row_and_reverses(
    stack: SimpleNamespace,
) -> None:
    with psycopg.connect(stack.meta, autocommit=True) as c:
        build_legacy_schema(c)
        c.execute(UP131)
        c.execute(UP152)
        good = seed(c)
        insert(c, knowledge_row(good, knowledge_only=True))
        assert c.execute(
            "SELECT claim_id IS NULL AND dataqa_evidence_id IS NULL FROM platform_agent.runtime_availability"
        ).fetchone() == (True,)
        c.execute("DELETE FROM platform_agent.runtime_availability")
        with pytest.raises(psycopg.errors.CheckViolation):  # unmarked: still refused
            insert(c, knowledge_row(seed(c)))
        with pytest.raises(psycopg.errors.CheckViolation):  # marked but with a capability
            insert(
                c,
                knowledge_row(
                    seed(c),
                    knowledge_only=True,
                    capabilities=[{"publication_id": str(uuid.uuid4())}],
                ),
            )
        insert(c, knowledge_row(seed(c), knowledge_only=True))
        with pytest.raises(psycopg.Error, match="knowledge-only availability exists"):
            c.execute(DOWN152)
        c.execute("DELETE FROM platform_agent.runtime_availability")
        c.execute(DOWN152)
        with pytest.raises(psycopg.errors.CheckViolation):
            insert(c, knowledge_row(seed(c), knowledge_only=True))


def test_deploy_marks_a_knowledge_only_version_and_leaves_other_versions_alone() -> None:
    from test_dataqa_agent_evidence import deploy_service, fixtures, request

    from agent_platform_api.authorization.domain import Subject, SubjectKind

    subject = Subject(id=uuid.uuid4(), kind=SubjectKind.HUMAN)
    config, version, _ = fixtures([])
    version.configuration.extra_knowledge = (
        SimpleNamespace(resource_id=uuid.uuid4(), version="2"),
    )
    service, saved = deploy_service(None, version, config)
    service.knowledge = SimpleNamespace(validate=lambda *a, **k: None)
    state = service.deploy(config.id, request(), subject=subject, trace_id=uuid.uuid4())
    assert state.knowledge_only and state.claim_id is None and state.capabilities == ()
    assert saved == [state]
    nothing, empty, _ = fixtures([])  # no knowledge either: still no evidence-free enable
    with pytest.raises(ValueError, match="agent_availability_evidence_required"):
        deploy_service(None, empty, nothing)[0].deploy(
            nothing.id, request(), subject=subject, trace_id=uuid.uuid4()
        )
