"""Provider ledger guard branch for routing-failure-diagnosis/1 (migration 0087 tail)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_admission_guard_postgres import (
    Shared,
    admission_for,
    grant_business_egress,
    openai_configuration,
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

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.provider_boundary import (
    FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
    FAILURE_DIAGNOSIS_MAX_INPUT_BYTES,
    FAILURE_DIAGNOSIS_MAX_OUTPUT_BYTES,
)
from agent_platform_api.provider_execution.domain import ProviderAdmission, ProviderClaim

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP84 = (MIGRATION_ROOT / "0084_agent_routing_case_generation.up.sql").read_text(encoding="utf-8")
DOWN84 = (MIGRATION_ROOT / "0084_agent_routing_case_generation.down.sql").read_text(
    encoding="utf-8"
)
UP86 = (MIGRATION_ROOT / "0086_agent_instruction_repair.up.sql").read_text(encoding="utf-8")
DOWN86 = (MIGRATION_ROOT / "0086_agent_instruction_repair.down.sql").read_text(encoding="utf-8")
UP = (MIGRATION_ROOT / "0087_agent_failure_diagnosis.up.sql").read_text(encoding="utf-8")
DOWN = (MIGRATION_ROOT / "0087_agent_failure_diagnosis.down.sql").read_text(encoding="utf-8")
CUT = "ALTER TABLE platform_provider_execution.claim DROP CONSTRAINT"
TAIL84 = UP84[UP84.index(CUT) :]
TAIL86 = UP86[UP86.index(CUT) :]
TAIL = UP[UP.index(CUT) :]
STUBS = (
    "CREATE SCHEMA IF NOT EXISTS platform_agent;"
    "CREATE TABLE IF NOT EXISTS platform_agent.routing_case_generations "
    "(id uuid PRIMARY KEY, actor_id uuid NOT NULL, payload jsonb NOT NULL);"
    "CREATE TABLE IF NOT EXISTS platform_agent.routing_case_results (generation_id uuid NOT NULL);"
    "CREATE TABLE IF NOT EXISTS platform_agent.instruction_repairs "
    "(id uuid PRIMARY KEY, actor_id uuid NOT NULL, payload jsonb NOT NULL);"
    "CREATE TABLE IF NOT EXISTS platform_agent.instruction_repair_results "
    "(repair_id uuid NOT NULL);"
    "CREATE TABLE IF NOT EXISTS platform_agent.failure_diagnoses "
    "(id uuid PRIMARY KEY, actor_id uuid NOT NULL, payload jsonb NOT NULL);"
    "CREATE TABLE IF NOT EXISTS platform_agent.failure_diagnosis_results "
    "(diagnosis_id uuid NOT NULL);"
)
UNSTUB = (
    "DROP TABLE IF EXISTS platform_agent.failure_diagnosis_results;"
    "DROP TABLE IF EXISTS platform_agent.failure_diagnoses;"
    "DROP TABLE IF EXISTS platform_agent.instruction_repair_results;"
    "DROP TABLE IF EXISTS platform_agent.instruction_repairs;"
    "DROP TABLE IF EXISTS platform_agent.routing_case_results;"
    "DROP TABLE IF EXISTS platform_agent.routing_case_generations;"
)


def source_guard_text(dsn: str) -> str:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(
            "SELECT pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure)"
        ).fetchone()
    assert row is not None
    return str(row[0])


@pytest.fixture
def routed(final: Case) -> Iterator[Case]:
    dsn = final.ledger.source.source.dsn
    with psycopg.connect(dsn) as connection:
        for name in ("0080_model_purpose_defaults", "0081_model_usage_approvals"):
            connection.execute((MIGRATION_ROOT / f"{name}.up.sql").read_text(encoding="utf-8"))
        connection.execute(STUBS)
    before = source_guard_text(dsn)
    with psycopg.connect(dsn) as connection:
        connection.execute(TAIL84)
        connection.execute(TAIL86)
    before_diagnosis = source_guard_text(dsn)
    with psycopg.connect(dsn) as connection:
        connection.execute(TAIL)
    try:
        yield final
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute(DOWN.split("ALTER TABLE")[0])
        assert source_guard_text(dsn) == before_diagnosis
        with psycopg.connect(dsn) as connection:
            connection.execute(DOWN86.split("ALTER TABLE")[0])
            connection.execute(DOWN84.split("ALTER TABLE")[0])
            connection.execute(UNSTUB)
            for name in ("0081_model_usage_approvals", "0080_model_purpose_defaults"):
                connection.execute(
                    (MIGRATION_ROOT / f"{name}.down.sql").read_text(encoding="utf-8")
                )
        assert source_guard_text(dsn) == before


def diagnosis_admission(shared: Shared, **changes: Any) -> ProviderAdmission:
    configuration = openai_configuration() | {
        "execution_profile": FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
        "timeout_seconds": 120,
        "max_input_bytes": FAILURE_DIAGNOSIS_MAX_INPUT_BYTES,
        "max_output_bytes": FAILURE_DIAGNOSIS_MAX_OUTPUT_BYTES,
        "allowed_context": "failure-diagnosis-context/1",
    }
    configuration = configuration | changes.pop("configuration", {})
    return admission_for(
        shared,
        business=None,
        configuration=configuration,
        payload={"attempt_limit": 1, "total_minor_units": 10} | changes,
    )


def seed(dsn: str, admission: ProviderAdmission, requester: UUID, approver: UUID) -> UUID:
    repair = uuid4()
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "INSERT INTO platform_agent.failure_diagnoses (id,actor_id,payload) VALUES (%s,%s,%s)",
            (
                repair,
                requester,
                Jsonb(
                    {
                        "model": {
                            "registry_id": str(admission.registry_id),
                            "approved_by": str(approver),
                        }
                    }
                ),
            ),
        )
        default = uuid4()
        connection.execute(
            "INSERT INTO platform_model_governance.purpose_default_revision "
            "(aggregate_id,revision,registry_id,actor_id,trace_id,created_at) "
            "VALUES (%s,1,%s,%s,%s,now())",
            (default, admission.registry_id, approver, uuid4()),
        )
        connection.execute(
            "INSERT INTO platform_model_governance.purpose_default "
            "(purpose,aggregate_id,registry_id,revision,updated_by,updated_at,trace_id) "
            "VALUES ('business_analysis',%s,%s,1,%s,now(),%s) ON CONFLICT (purpose) DO NOTHING",
            (default, admission.registry_id, approver, uuid4()),
        )
        columns = (
            "registry_id,revision,registry_revision,protocol,endpoint,allowed_addresses,currency,"
            "input_minor_units_per_million,output_minor_units_per_million,price_reference,"
            "valid_until,purposes,destination_id,approved_by,approved_at,reason"
        )
        values = (
            admission.registry_id,
            1,
            admission.registry_revision,
            admission.configuration.protocol,
            admission.configuration.endpoint,
            list(admission.allowed_addresses),
            "CNY",
            1,
            1,
            Jsonb({"resource_id": str(uuid4()), "version": "1"}),
            datetime.now(UTC) + timedelta(days=30),
            ["connection_test", "business_analysis"],
            admission.configuration.evidence.destination.resource_id,
            approver,
            datetime.now(UTC),
            "test",
        )
        marks = ",".join(["%s"] * 16)
        connection.execute(
            "INSERT INTO platform_provider_execution.model_approval_revision ("
            + columns
            + ",revoked,actor_id,trace_id,created_at) VALUES ("
            + marks
            + ",false,%s,%s,now()) ON CONFLICT DO NOTHING",
            (*values, approver, uuid4()),
        )
        connection.execute(
            "INSERT INTO platform_provider_execution.model_approval ("
            + columns
            + ",trace_id) VALUES ("
            + marks
            + ",%s) ON CONFLICT (registry_id) DO NOTHING",
            (*values, uuid4()),
        )
    return repair


def platform_egress(dsn: str) -> tuple[tuple[UUID, int], ...]:
    with psycopg.connect(dsn) as connection:
        rows = connection.execute(
            "SELECT id,revision FROM platform_egress.policies "
            "WHERE payload->>'environment'='TEST' AND payload->>'scope'='platform'"
        ).fetchall()
    return tuple((row[0], int(row[1])) for row in rows)


def claim_for(
    admission: ProviderAdmission, identity: UUID, requester: UUID, dsn: str, **changes: Any
) -> ProviderClaim:
    return ProviderClaim.model_validate(
        {
            "id": identity,
            "admission_id": admission.id,
            "owner_id": admission.owner_id,
            "requested_by": requester,
            "source": "routing_failure_diagnosis",
            "source_id": identity,
            "business_id": None,
            "context_hash": "a" * 64,
            "evidence_hash": snapshot_hash(
                admission.configuration.evidence.model_dump(mode="json")
            ),
            "reserved_minor_units": admission.configuration.max_cost_minor_units,
            "egress_revisions": platform_egress(dsn),
            "created_at": datetime.now(UTC),
            "trace_id": uuid4(),
        }
        | changes
    )


def test_guard_text_keeps_existing_branches_and_adds_only_the_diagnosis_branches(
    routed: Case,
) -> None:
    dsn = routed.ledger.source.source.dsn
    after = source_guard_text(dsn)
    assert after.count("routing-failure-diagnosis/1") == 2
    assert after.count("routing_failure_diagnosis") >= 2
    assert after.count("agent-instruction-repair/1") == 2
    assert after.count("agent_instruction_repair") >= 2
    assert after.count("routing-case-generation/1") == 2
    assert after.count("routing_case_generation") >= 3
    assert "ELSIF NEW.source='agent_intent' THEN" in after
    assert "'agent-intent-classification/1'" in after
    assert (
        "'agent-context/1','analyst-context/1','routing-case-context/1',"
        "'instruction-repair-context/1','failure-diagnosis-context/1'" in after
    )
    with psycopg.connect(dsn) as connection:
        with pytest.raises(psycopg.Error):
            connection.execute(
                "INSERT INTO platform_provider_execution.claim (id,source) VALUES (%s,'other')",
                (uuid4(),),
            )


def test_diagnosis_admission_and_claim_require_requester_approver_and_profile(
    routed: Case,
) -> None:
    shared = start_as_requester(routed)
    dsn = routed.ledger.source.source.dsn
    grant_business_egress(shared)
    repository = routed.ledger.repository
    admission = diagnosis_admission(shared)
    repository.admit(admission)
    approver = shared.custodian
    repair = seed(dsn, admission, shared.requester, approver)
    assert repository.reserve(claim_for(admission, repair, shared.requester, dsn))

    other = diagnosis_admission(shared)
    repository.admit(other)
    forged = seed(dsn, other, shared.requester, approver)
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(other, forged, uuid4(), dsn))
    again = diagnosis_admission(shared)
    repository.admit(again)
    wrong_approver = seed(dsn, again, shared.requester, shared.requester)
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(again, wrong_approver, shared.requester, dsn))
    plain = admission_for(shared, business=None)
    repository.admit(plain)
    identity = uuid4()
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(plain, identity, shared.requester, dsn, source_id=identity))
    with pytest.raises(psycopg.Error):
        repository.reserve(
            claim_for(
                admission_for(shared, business=None),
                uuid4(),
                shared.requester,
                dsn,
                source="agent_intent",
            )
        )


def test_existing_analyst_admissions_still_work_with_diagnosis_branch_installed(
    routed: Case,
) -> None:
    shared = start_as_requester(routed)
    grant_business_egress(shared)
    admission = admission_for(shared)
    routed.ledger.repository.admit(admission)
    assert routed.ledger.repository.admission(admission.id) is not None


def test_a_diagnosis_admission_cannot_claim_a_repair_source(routed: Case) -> None:
    shared = start_as_requester(routed)
    dsn = routed.ledger.source.source.dsn
    grant_business_egress(shared)
    repository = routed.ledger.repository
    admission = diagnosis_admission(shared)
    repository.admit(admission)
    identity = seed(dsn, admission, shared.requester, shared.custodian)
    with pytest.raises(psycopg.Error):
        repository.reserve(
            claim_for(admission, identity, shared.requester, dsn, source="agent_instruction_repair")
        )
