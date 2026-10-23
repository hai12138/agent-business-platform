"""Retained synthetic sources on owned PG, never runtime/publication admission evidence."""
from dataclasses import replace
from uuid import UUID, uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from psycopg.types.json import Jsonb
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts
from test_business_policy_impact import retained, synthetic_publication
from test_business_policy_reads import read
from test_business_policy_schema import BUSINESS, POLICY, USER

from agent_platform_api.authorization.domain import DecisionEffect
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_commands import RevisePolicy
from agent_platform_api.business.policy_pages import Window
from agent_platform_api.business.policy_repository import PolicyReadUnavailable
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository

pytestmark = pytest.mark.integration


def impact_fixture(f, count=5):
    body = create_request(f)
    f.service.command("writer", BUSINESS, "revise", RevisePolicy(**{
        **body.model_dump(), "expected_etag": 1, "idempotency_key": uuid4()}), POLICY)
    repository = PostgresBusinessRepository(f.pg.dsn)
    with platform_connection(f.pg.dsn) as c:
        source, cap = retained(c, f.pg.dsn, changed={"id": str(UUID(int=101))})
        sources = [source]
        for number in range(2, count + 1):
            c.execute("INSERT INTO platform_business.revisions "
                "(business_id,number,blueprint,actor_id,trace_id) VALUES (%s,%s,%s,%s,%s)",
                (BUSINESS, number, Jsonb(source.blueprint.model_dump(mode="json")), USER, uuid4()))
            payload = source.model_dump(mode="json", exclude={"status"})
            payload.update(id=str(UUID(int=100 + number)), revision=number)
            payload["integrity_hash"] = snapshot_hash(payload)
            item = BusinessVersion.model_validate(payload)
            repository.store_version(item)
            sources.append(item)
        publication = synthetic_publication(f.pg.dsn, sources[3], cap)
    return sources, publication


def publication_grant(f, ids):
    grant = replace(f.grants[0], id=uuid4(), resource_type="business_publication", action="read",
                    resource_ids=tuple(ids))
    replace_grants(f, (*f.grants, grant))
    return grant


def test_hidden_sources_before_offsets_dedup_old_versions_and_publication(secured_policy):  # noqa: F811
    f = secured_policy
    sources, publication = impact_fixture(f)
    visible = (sources[1], sources[3])
    publication_grant(f, [s.id for s in visible])
    before = facts(f)
    page, items = None, []
    for offset in range(4):
        page = read(f, "impact", BUSINESS, POLICY, Window(limit=1, offset=offset))
        assert page.next_offset == (offset + 1 if offset < 3 else None)
        assert not page.head.enabled and set(page.model_dump()) == {
            "head", "items", "limit", "offset", "next_offset"}
        items.extend(page.items)
    assert [(i.business_version_id, i.policy_version, i.release_state) for i in items] == [
        (s.id, v, "frozen" if s == visible[0] else "published") for s in visible for v in (1, 2)]
    assert all(str(sources[i].id) not in str(items) for i in (0, 2, 4))
    PostgresPublicationRepository(f.pg.dsn).disable(publication.id, USER, uuid4())
    assert read(f, "impact", BUSINESS, POLICY, Window()).items == tuple(items)
    assert facts(f) == before
    repo = PostgresBusinessRepository(f.pg.dsn)
    assert all(repo.version(BUSINESS, s.id) == s for s in sources)


def test_visible_scan_crosses_hidden_batch_and_current_revoke(secured_policy):  # noqa: F811
    f = secured_policy
    sources, _ = impact_fixture(f, 66)
    grant = publication_grant(f, [sources[-1].id])
    page = read(f, "impact", BUSINESS, POLICY, Window(limit=1, offset=1))
    assert [(i.business_version_id, i.policy_version) for i in page.items] == [(sources[-1].id, 2)]
    assert page.next_offset is None
    replace_grants(f, (*f.grants, grant, replace(grant, id=uuid4(), effect=DecisionEffect.DENY)))
    page = read(f, "impact", BUSINESS, POLICY, Window())
    assert page.items == () and page.next_offset is None
    replace_grants(f, [p for p in f.grants if p.resource_type != "business_definition"])
    with pytest.raises(AccessDeniedError):
        read(f, "impact", BUSINESS, POLICY, Window())


@pytest.mark.parametrize("stage", ["snapshot", "publication"])
def test_required_fact_failure_is_not_empty_or_partial_success(secured_policy, monkeypatch, stage):  # noqa: F811
    f = secured_policy
    sources, _ = impact_fixture(f)
    publication_grant(f, [s.id for s in sources])
    before, execute = facts(f), psycopg.Connection.execute
    needle = "SELECT v.snapshot" if stage == "snapshot" else "SELECT EXISTS(SELECT 1 FROM"

    def fail(c, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(needle):
            return execute(c, "SELECT 1/0")
        return execute(c, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail)
        with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
            read(f, "impact", BUSINESS, POLICY, Window())
    assert facts(f) == before
    assert len(read(f, "impact", BUSINESS, POLICY, Window()).items) == 10
