"""Fresh pinned PG/Flowable and the unmodified product worker module, explicitly opted in.

Only seed authentication is synthetic. The child builds production authorization, workers,
both installed consumers and SQL repositories; no supplier or identity HTTP call is needed.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from inspect import unwrap
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg import sql
from test_access_http import SecuredHttp, secured
from tools.analyst_owned_postgres import OwnedPg, _docker, closed_environment, owned_postgres
from tools.business_policy_owned_workflow import OwnedWorkflow, owned_workflow
from tools.local_acceptance.migrate import migration_plan

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.events.delivery import Stream, Subscription
from agent_platform_api.events.worker import build_installed_delivery
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

ROOT = Path(__file__).resolve().parents[3]
FACT_TABLES = (
    ("platform_fact", "outbox"), ("platform_model_governance", "outbox"),
    ("platform_model_governance", "registry"), ("platform_model_governance", "registry_revision"),
)
DELIVERY_TABLES = (
    ("platform_delivery", "subscriptions"), ("platform_delivery", "deliveries"),
    ("platform_delivery", "inbox"), ("platform_delivery", "attempts"),
    ("platform_event_journal", "entries"),
)


def require_opt_in() -> None:
    if os.environ.get("T23_OWNED_INTEGRATION") != "1":
        pytest.skip("T23_OWNED_INTEGRATION=1 required for owned PG/real local Flowable")


def pg_removed(pg: OwnedPg) -> dict[str, bool]:
    return {
        "container_removed": pg.container_id not in _docker(
            pg.endpoint, "ps", "-aq", "--no-trunc"
        ).splitlines(),
        "volume_removed": pg.volume not in _docker(pg.endpoint, "volume", "ls", "-q").splitlines(),
    }


@pytest.fixture(scope="module")
def delivery_flowable(
    record_testsuite_property: Callable[[str, object], None],
) -> Iterator[OwnedWorkflow]:
    require_opt_in()
    target = None
    try:
        with owned_workflow() as target:
            record_testsuite_property("t23_owned_flowable", json.dumps(asdict(target)))
            yield target
    finally:
        if target is not None:
            removed = {
                **pg_removed(target.database),
                "flowable_removed": target.container not in _docker(
                    target.database.endpoint, "ps", "-aq", "--no-trunc"
                ).splitlines(),
                "network_removed": target.network not in _docker(
                    target.database.endpoint, "network", "ls", "-q", "--no-trunc"
                ).splitlines(),
            }
            record_testsuite_property("t23_owned_flowable_cleanup", json.dumps(removed))
            assert all(removed.values()), "owned Flowable resources were not all removed"


@dataclass
class DeliveryScenario:
    pg: OwnedPg
    dsn: str
    secured: SecuredHttp
    models: ModelGovernanceService
    processes: list[dict[str, object]] = field(default_factory=list)

    def register(
        self, consumer: str, stream: Stream, *, max_attempts: int = 3,
    ) -> Subscription:
        # Factory/dispatcher are the same installed graph used by the product child.
        dispatcher = build_installed_delivery(self.dsn, (uuid4(),)).dispatcher
        return dispatcher.register(
            consumer=consumer, version=1, stream=stream, actor_id=self.secured.reader_id,
            trace_id=uuid4(), max_attempts=max_attempts,
        )

    def model(self) -> UUID:
        subject = self.secured.access.directory.resolve("https://http.example.test", "reader")
        assert subject is not None
        value = self.models.save(ModelConfiguration(
            name="T23 synthetic metadata " + uuid4().hex,
            provider="synthetic", model_id="not-an-executable-model", endpoint="https://model.test",
            type="Chat", location="cloud", environment="TEST",
        ), "Owned delivery evidence; no execution", subject, uuid4())
        return value.id

    def snapshot(self, tables: tuple[tuple[str, str], ...]) -> tuple[tuple[Any, ...], ...]:
        assert all(table in (*FACT_TABLES, *DELIVERY_TABLES) for table in tables)
        with psycopg.connect(self.dsn) as connection:
            return tuple(tuple(row[0] for row in connection.execute(sql.SQL(
                "SELECT to_jsonb(t) FROM {} t ORDER BY to_jsonb(t)::text"
            ).format(sql.Identifier(*table))).fetchall()) for table in tables)

    def subscription_snapshot(self, identity: UUID) -> tuple[Any, ...]:
        # Delivery identities are the scan position; there is no separate high-water cursor.
        repository = build_installed_delivery(self.dsn, (identity,)).dispatcher.repository
        return (
            repository.subscription(identity), repository.deliveries(identity),
            repository.attempts(identity),
        )

    def run(
        self, subscriptions: tuple[UUID, ...], *, enabled: bool = True, limit: int = 100,
    ) -> str:
        self.pg.verify()
        environment = {
            **closed_environment(), "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": str(ROOT / "apps/api"), "PLATFORM_DATABASE_URL": self.dsn,
            "PLATFORM_WORKER": "enabled", "PLATFORM_AUTHORIZATION_ENVIRONMENT": "TEST",
            "KEYCLOAK_ISSUER": "https://http.example.test",
            "KEYCLOAK_AUDIENCE": "t23-synthetic", "KEYCLOAK_INTROSPECTION_CLIENT_ID": "t23-test",
            "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": "synthetic-test-only",
            "PLATFORM_EVENT_SUBSCRIPTIONS": ",".join(map(str, subscriptions)),
        }
        if enabled:
            environment["PLATFORM_EVENT_DELIVERY"] = "enabled"
        command = [sys.executable, "-B", "-m", "agent_platform_api.platform_worker",
                   "--limit", str(limit)]
        result = subprocess.run(
            command, cwd=ROOT, env=environment, capture_output=True, text=True, timeout=30,
        )
        # Never store the child environment or its DSN/credentials in JUnit properties.
        assert self.dsn not in result.stdout + result.stderr
        assert "synthetic-test-only" not in result.stdout + result.stderr
        self.processes.append({"module": command[3], "exit": result.returncode,
                               "stdout": result.stdout, "stderr": result.stderr})
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stderr == ""
        assert result.stdout.startswith(
            "conversation succeeded=0 rejected=0\nanalyst succeeded=0 rejected=0\n"
        )
        self.pg.verify()
        return result.stdout


def setup_delivery(pg: OwnedPg, dsn: str) -> DeliveryScenario:
    source = unwrap(secured)(dsn)
    role = source.roles.create_role(code="t23-metadata", name="Explicit synthetic metadata grant")
    source.roles.assign_user(role.id, source.reader_id)
    source.store.replace_role_policies(
        PermissionDomain.PLATFORM, role.id,
        (PermissionPolicy(uuid4(), role.id, PermissionDomain.PLATFORM, "create", "model_registry",
                          DecisionEffect.ALLOW, environment="TEST"),),
        expected_version=source.store.policy_snapshot().version, actor_id=source.admin_id,
    )
    return DeliveryScenario(pg, dsn, source, ModelGovernanceService(
        PostgresModelGovernanceRepository(dsn), source.access
    ))


@pytest.fixture
def delivery_scenario(request: pytest.FixtureRequest) -> Iterator[DeliveryScenario]:
    require_opt_in()
    statements = migration_plan()
    pg = None
    scenario = None
    try:
        with owned_postgres() as pg:
            request.node.user_properties.append(("t23_owned_platform_pg", json.dumps(asdict(pg))))
            dsn = pg.dsn
            with psycopg.connect(dsn) as connection:
                for _, statement in statements:
                    connection.execute(statement)
                connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
            scenario = setup_delivery(pg, dsn)
            yield scenario
    finally:
        if scenario is not None:
            request.node.user_properties.append(("t23_product_processes",
                                                 json.dumps(scenario.processes)))
        if pg is not None:
            removed = pg_removed(pg)
            request.node.user_properties.append(("t23_owned_platform_cleanup", json.dumps(removed)))
            assert all(removed.values()), "owned platform PG resources were not all removed"
