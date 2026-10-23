from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_repository import record
from test_business_policy_schema import BUSINESS, OTHER, POLICY
from test_business_policy_write_failures import snapshot
from tools.analyst_owned_postgres import owned_postgres

from agent_platform_api.business.policy_commands import RevisePolicy
from agent_platform_api.business.policy_pages import PolicyDetail
from agent_platform_api.business.policy_repository import PolicyReadUnavailable
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_scan import PostgresBusinessPolicyScan

pytestmark = pytest.mark.integration


def test_parent_search_stable_batches_history_and_read_only(secured_policy):  # noqa: F811
    f = secured_policy
    ids = [POLICY]
    body = create_request(f)
    # Cross the actual fixed SQL batch boundary using existing authorized transactions.
    for _ in range(65):
        request = body.model_copy(update={"idempotency_key": uuid4()})
        ids.append(f.service.command("writer", BUSINESS, "create", request).receipt.policy_id)
    for etag in (1, 2):
        f.service.command("writer", BUSINESS, "revise", RevisePolicy(**{
            **body.model_dump(), "expected_etag": etag, "idempotency_key": uuid4()}), ids[-1])
    scan, reader = PostgresBusinessPolicyScan(f.pg.dsn), PostgresBusinessPolicyRepository(f.pg.dsn)
    with psycopg.connect(f.pg.dsn) as c:
        before = snapshot(c)
    assert list(scan.policies(BUSINESS)) == sorted(ids)
    assert list(scan.policies(BUSINESS, str(ids[-1]))) == [ids[-1]]
    assert set(scan.policies(BUSINESS, body.definition.name)) >= set(ids[1:])
    assert list(scan.policies(BUSINESS, "%' OR true --")) == []
    assert list(scan.policies(OTHER)) == []
    assert list(scan.versions(BUSINESS, ids[-1])) == [3, 2, 1]
    assert list(scan.versions(OTHER, ids[-1])) == []
    assert list(scan.snapshots(OTHER)) == []
    old = reader.version(BUSINESS, ids[-1], 1)
    head = reader.head(BUSINESS, ids[-1])
    assert PolicyDetail(head=head, selected=old).selected == old
    with pytest.raises(ValueError):
        PolicyDetail(head=head.model_copy(update={"business_id": OTHER}), selected=old)
    with psycopg.connect(f.pg.dsn) as c:
        assert snapshot(c) == before


def test_missing_store_is_never_empty_success(request):
    with owned_postgres() as pg:
        record(request, pg)
        scan = PostgresBusinessPolicyScan(pg.dsn)
        for rows in (scan.policies(BUSINESS), scan.versions(BUSINESS, POLICY),
                     scan.snapshots(BUSINESS)):
            with pytest.raises(PolicyReadUnavailable, match="^policy_store_unavailable$"):
                list(rows)
