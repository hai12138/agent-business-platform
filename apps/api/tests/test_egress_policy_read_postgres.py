# ruff: noqa: E501
"""Egress decisions read every policy, whichever organization owns it or the viewer belongs to."""

from __future__ import annotations

import os
from collections.abc import Iterator
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import TenantView, tenant_view
from agent_platform_api.capability.egress import (
    AnalystEgressRequest,
    EgressPolicy,
    decide_analyst_egress,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository

DSN = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="S1_TEST_DATABASE_URL is not set"),
]
TENANT_A, TENANT_B = (
    uuid4(),
    uuid4(),
)  # A: where shared platform resources are parked; B: the user's
BUSINESS, DESTINATION = uuid4(), uuid4()


@pytest.fixture
def repository() -> Iterator[PostgresEgressRepository]:
    assert DSN is not None
    with psycopg.connect(DSN, autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS platform_egress CASCADE")
        connection.execute("CREATE SCHEMA platform_egress")
        connection.execute(
            "CREATE TABLE platform_egress.policies (id uuid PRIMARY KEY, revision int, payload jsonb, tenant_id uuid NOT NULL)"
        )
        for tenant, scope, business, classes in (
            (TENANT_A, "platform", None, ["Public", "Internal"]),
            (TENANT_B, "business", BUSINESS, ["Public"]),
        ):
            policy = EgressPolicy(
                id=uuid4(),
                revision=1,
                scope=scope,
                business_id=business,
                environment="TEST",
                destinations=(DESTINATION,),
                classifications=tuple(classes),
            )  # type: ignore[arg-type]
            connection.execute(
                "INSERT INTO platform_egress.policies (id,revision,payload,tenant_id) VALUES (%s,%s,%s,%s)",
                (policy.id, 1, Jsonb(policy.model_dump(mode="json")), tenant),
            )
    try:
        yield PostgresEgressRepository(DSN)
    finally:
        with psycopg.connect(DSN, autocommit=True) as connection:
            connection.execute("DROP SCHEMA IF EXISTS platform_egress CASCADE")


@pytest.mark.parametrize(
    "view",
    [
        TenantView(frozenset({TENANT_B}), TENANT_B),
        TenantView(frozenset({TENANT_B}), None),
        TenantView(None, None),
        TenantView(frozenset({TENANT_A, TENANT_B}), TENANT_B),
    ],
)
def test_a_decision_sees_the_platform_policy_of_another_organization(
    repository: PostgresEgressRepository, view: TenantView
) -> None:
    with tenant_view(view):
        policies = repository.policies()
        decision = decide_analyst_egress(
            AnalystEgressRequest(
                business_id=BUSINESS, destination_id=DESTINATION, classifications=("Public",)
            ),
            policies,
        )
    assert {p.scope for p in policies} == {"platform", "business"}
    assert decision.allowed, decision.code


def test_the_list_view_for_the_page_keeps_platform_rules_visible_too(
    repository: PostgresEgressRepository,
) -> None:
    with tenant_view(TenantView(frozenset({TENANT_B}), TENANT_B)):
        assert {p.scope for p in repository.visible_policies()} == {"platform", "business"}
