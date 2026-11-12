"""Provider ledger guard branches for agent-session/1 (migration 0089 tail)."""

from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_admission_guard_postgres import (
    admission_for,
    grant_business_egress,
    start_as_requester,
)
from test_admission_guard_postgres import (
    final as final,
)
from test_analyst_provider_postgres import (
    Case,
)
from test_analyst_provider_postgres import (
    agent_database as agent_database,
)
from test_analyst_provider_postgres import (
    analyst_database as analyst_database,
)
from test_analyst_provider_postgres import (
    analyst_lifecycle_database as analyst_lifecycle_database,
)
from test_analyst_provider_postgres import (
    integrated as integrated,
)
from test_analyst_provider_postgres import (
    ledger as ledger,
)
from test_analyst_provider_postgres import (
    modeling_database as modeling_database,
)
from test_analyst_provider_postgres import (
    provider_case as provider_case,
)
from test_analyst_provider_postgres import (
    publication_database as publication_database,
)
from test_analyst_provider_postgres import (
    runtime_database as runtime_database,
)
from test_analyst_provider_postgres import (
    scenario as scenario,
)
from test_analyst_provider_postgres import (
    secured as secured,
)
from test_failure_diagnosis_guard_postgres import routed as routed  # noqa: E402
from test_failure_diagnosis_guard_postgres import source_guard_text  # noqa: E402

from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP89 = (MIGRATION_ROOT / "0089_agent_session_runs.up.sql").read_text(encoding="utf-8")
DOWN89 = (MIGRATION_ROOT / "0089_agent_session_runs.down.sql").read_text(encoding="utf-8")
TAIL89 = UP89[UP89.index("DO $upgrade$") :]
DOWN_TAIL89 = DOWN89[
    : DOWN89.index("ALTER TABLE platform_agent.invocations DROP CONSTRAINT IF EXISTS")
]


INVOCATION_STUB = """
CREATE SCHEMA IF NOT EXISTS platform_agent;
CREATE OR REPLACE FUNCTION platform_agent.invocation_source_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM platform_conversation.assistant_responses response
        JOIN platform_conversation.turns turn ON turn.id=response.turn_id
        WHERE false) THEN
        RAISE EXCEPTION 'stub';
    END IF;
    RETURN NEW;
END; $$;
"""


@pytest.fixture
def session_routed(routed: Case) -> Iterator[Case]:
    dsn = routed.ledger.source.source.dsn
    before = source_guard_text(dsn)
    with psycopg.connect(dsn) as connection:
        connection.execute(INVOCATION_STUB)
        connection.execute(TAIL89)
    try:
        yield routed
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute(DOWN_TAIL89)
            connection.execute("DROP FUNCTION IF EXISTS platform_agent.invocation_source_guard()")
        assert source_guard_text(dsn) == before


def test_guard_text_adds_only_the_session_branches_and_restores_exactly(
    session_routed: Case,
) -> None:
    after = source_guard_text(session_routed.ledger.source.source.dsn)
    assert after.count("agent-session/1") >= 3
    assert after.count("agent_session_step") >= 2
    assert "ELSIF NEW.source='agent_intent' THEN" in after
    assert "'agent-context/1'" in after and "'failure-diagnosis-context/1'" in after
    assert after.count("'agent-session-context/1'") == 2
    with psycopg.connect(session_routed.ledger.source.source.dsn) as connection:
        with pytest.raises(psycopg.Error):
            connection.execute(
                "INSERT INTO platform_provider_execution.claim (id,source) VALUES (%s,'other')",
                (uuid4(),),
            )


def test_existing_admissions_still_work_with_the_session_branch_installed(
    session_routed: Case,
) -> None:
    shared = start_as_requester(session_routed)
    grant_business_egress(shared)
    session_routed.ledger.repository.admit(admission_for(shared, business=None))


def test_query_result_egress_uses_stored_policies_and_only_tightens(session_routed: Case) -> None:
    from types import SimpleNamespace

    from agent_platform_api.agent.session_egress import WITHHELD, QueryResultEgress
    from agent_platform_api.capability.egress import EgressPolicy
    from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

    shared = start_as_requester(session_routed)
    grant_business_egress(shared)
    ledger = session_routed.ledger
    repository = PostgresEgressRepository(ledger.source.source.dsn)
    repository.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="business",
            business_id=shared.business,
            environment="TEST",
            destinations=ledger.egress.destinations,
            classifications=("Public", "Internal", "Sensitive", "Restricted"),
        ),
        expected=None,
        actor_id=ledger.source.subject.id,
        trace_id=uuid4(),
    )
    public = SimpleNamespace(id=uuid4(), classification="Public", egress_policy=None)
    sensitive = SimpleNamespace(id=uuid4(), classification="Sensitive", egress_policy=None)
    reference = SimpleNamespace(business_id=shared.business, business_version_id=uuid4())
    tool = SimpleNamespace(capability=SimpleNamespace(reference=reference))
    egress = QueryResultEgress(
        lambda _b, _v: (public, sensitive),
        repository.policies,
        lambda _p: ledger.egress.destinations[0],
    )
    data = {
        "fields": [
            {"id": str(public.id), "label": "公开", "value": "a"},
            {"id": str(sensitive.id), "label": "敏感", "value": "b"},
        ]
    }
    out: Any = egress(data, tool, object())  # type: ignore[arg-type]
    platform = {
        c for p in repository.policies() if p.scope == "platform" for c in p.classifications
    }
    kept_sensitive = "Sensitive" in platform
    assert out["fields"][0]["value"] == "a"
    assert (out["fields"][1]["value"] == "b") == kept_sensitive
    assert (WITHHELD in out["fields"][1]["value"]) == (not kept_sensitive)
