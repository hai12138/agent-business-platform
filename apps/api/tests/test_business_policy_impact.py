"""Synthetic retained facts on owned PG, not new binding or runtime qualification."""
from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_business_policy_schema import BUSINESS, POLICY, ROLE, USER
from test_business_policy_state import state_access, state_command, state_db  # noqa: F401
from test_business_policy_writes import command

from agent_platform_api.agent.publication import (
    CapabilityMapping,
    PublicationCandidate,
    PublicationTest,
    QueryExecutionEvidence,
)
from agent_platform_api.agent.publication import (
    TestPublication as Publication,
)
from agent_platform_api.business.domain import Blueprint, CapabilityDeclarationV4
from agent_platform_api.business.policy_repository import PolicyReadUnavailable
from agent_platform_api.business.readiness import Readiness, references
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.persistence.business_policy_impact import PostgresBusinessPolicyImpact
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository
from agent_platform_api.runtime.query_models import InstancePage

pytestmark = pytest.mark.integration


def retained(c, dsn, versions=("2", "1", "1"), *, changed=None):
    cap = CapabilityDeclarationV4(id=uuid4(), version="1", name="Synthetic historical query",
        kind="Query", semantics="Retained fixture", side_effects="None", intent="sync",
        authorization_requirement=command(c).definition.model_dump(exclude={"name"}))
    blueprint = Blueprint(schema_version="4", metadata={"name": "Fixture", "purpose": "Storage"},
        runtime_definition={}, capabilities=(cap,), permission_policies=tuple(
            {"resource_id": POLICY, "version": v} for v in versions))
    c.execute("INSERT INTO platform_business.revisions "
        "(business_id,number,blueprint,actor_id,trace_id) VALUES (%s,1,%s,%s,%s)",
        (BUSINESS, Jsonb(blueprint.model_dump(mode="json")), USER, uuid4()))
    source = BusinessVersion(id=uuid4(), business_id=BUSINESS, revision=1, blueprint=blueprint,
        dependencies=references(blueprint), readiness=Readiness(facts=(), design_ready=False,
            test_ready=False, evidence_origin="synthetic"), actor_id=USER, trace_id=uuid4(),
        frozen_at=datetime.now(UTC), integrity_hash="0"*64)
    payload = source.model_dump(mode="json", exclude={"status"})
    if changed:
        payload.update(changed)
    payload["integrity_hash"] = snapshot_hash(payload)
    source = BusinessVersion.model_validate(payload)
    PostgresBusinessRepository(dsn).store_version(source)
    return source, cap


def synthetic_publication(dsn, source, cap):
    repository = PostgresPublicationRepository(dsn)
    now = datetime.now(UTC)
    candidate = PublicationCandidate(id=uuid4(), mapping=CapabilityMapping(business_id=BUSINESS,
        business_version_id=source.id, capability_id=cap.id, operation="instances"),
        declaration=cap,
        business_hash=source.integrity_hash, digest=snapshot_hash({"synthetic": str(uuid4())}),
        created_by=USER, created_at=now)
    repository.add_candidate(candidate, uuid4())
    execution = QueryExecutionEvidence(id=uuid4(), candidate_id=candidate.id,
        digest=candidate.digest, actor_id=USER, trace_id=uuid4(), result=InstancePage(items=()),
        created_at=now)
    test = PublicationTest(id=uuid4(), candidate_id=candidate.id, digest=candidate.digest,
        state="passed", execution_ref=execution.id, actor_id=USER, trace_id=uuid4(), created_at=now)
    repository.record_query_test(execution, test)
    publication = Publication(id=uuid4(), candidate_id=candidate.id, test_id=test.id,
        published_by=USER, published_at=now)
    repository.add_publication(publication, uuid4())
    return publication


def test_old_current_dedup_hash_and_real_publication_state(state_access, state_db):  # noqa: F811
    state, c = state_access
    PostgresBusinessPolicyWrites(state_db.dsn).revise(POLICY, command(c, 1))
    source, cap = retained(c, state_db.dsn)
    reader = PostgresBusinessPolicyImpact(state_db.dsn)
    frozen = reader.for_version(BUSINESS, POLICY, source.id)
    assert [(i.business_version_id, i.policy_version, i.release_state) for i in frozen] == [
        (source.id, 1, "frozen"), (source.id, 2, "frozen")]
    publication = synthetic_publication(state_db.dsn, source, cap)
    published = reader.for_version(BUSINESS, POLICY, source.id)
    assert [i.policy_version for i in published] == [1, 2]
    assert {i.release_state for i in published} == {"published"}
    state.enable(POLICY, state_command(c, 2))
    c.execute("UPDATE platform_role.business_roles SET status='disabled' WHERE id=%s", (ROLE,))
    state.disable(POLICY, state_command(c, 3))
    PostgresPublicationRepository(state_db.dsn).disable(publication.id, USER, uuid4())
    assert reader.for_version(BUSINESS, POLICY, source.id) == published
    assert PostgresBusinessRepository(state_db.dsn).version(BUSINESS, source.id) == source
    assert snapshot_hash(source.model_dump(mode="json")) == source.integrity_hash
    c.execute("SET CONSTRAINTS ALL IMMEDIATE")


@pytest.mark.parametrize("case", ["parent", "policy", "source", "no-reference"])
def test_missing_or_wrong_parent_safe_absence_and_unreferenced_empty(
    state_access, state_db, case  # noqa: F811
):
    _, c = state_access
    source, _ = retained(c, state_db.dsn, () if case == "no-reference" else ("1",))
    result = PostgresBusinessPolicyImpact(state_db.dsn).for_version(
        uuid4() if case == "parent" else BUSINESS, uuid4() if case == "policy" else POLICY,
        uuid4() if case == "source" else source.id)
    assert result == (() if case == "no-reference" else None)


@pytest.mark.parametrize("version", ["01", "0", "missing", "3"])
def test_invalid_or_missing_exact_dependency_fails_closed(state_access, state_db, version):  # noqa: F811
    source, _ = retained(state_access[1], state_db.dsn, (version,))
    with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
        PostgresBusinessPolicyImpact(state_db.dsn).for_version(BUSINESS, POLICY, source.id)


@pytest.mark.parametrize("stage", ["snapshot", "publication"])
def test_required_fact_failure_is_static_and_outer_transaction_survives(
    state_access, state_db, monkeypatch, stage  # noqa: F811
):
    _, c = state_access
    source, _ = retained(c, state_db.dsn, ("1",))
    execute = psycopg.Connection.execute
    needle = "SELECT v.snapshot" if stage == "snapshot" else "SELECT EXISTS(SELECT 1 FROM"

    def fail(connection, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(needle):
            return execute(connection, "SELECT 1/0")
        return execute(connection, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail)
        with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
            PostgresBusinessPolicyImpact(state_db.dsn).for_version(BUSINESS, POLICY, source.id)
    assert c.execute("SELECT 1").fetchone() == (1,)
    assert PostgresBusinessRepository(state_db.dsn).version(BUSINESS, source.id) == source
