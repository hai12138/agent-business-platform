from __future__ import annotations

import os
from uuid import uuid4

import psycopg
import pytest

from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.errors import OrganizationHierarchyError
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.enterprise_action_migrations import (
    EnterpriseActionMigrationRunner,
)
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.runtime.node_notifications import NodeNotificationWorker

TEST_DATABASE_URL = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(TEST_DATABASE_URL is None, reason="S1_TEST_DATABASE_URL is not set"),
]


def test_0106_leader_rules_auto_clear_and_applicant_unit_leader_resolution() -> None:
    assert TEST_DATABASE_URL is not None
    identity, organization = (
        MigrationRunner(TEST_DATABASE_URL),
        OrganizationMigrationRunner(TEST_DATABASE_URL),
    )
    runner = EnterpriseActionMigrationRunner(TEST_DATABASE_URL)
    organization.down()
    identity.down()
    identity.up()
    organization.up()
    runner.up_unit_leader()
    try:
        users = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
        orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
        boss, staff, leaver = (users.create_platform_user().id for _ in range(3))
        company = orgs.create_organization(name="Co", code="CO")
        top = orgs.create_organization_unit(
            organization_id=company.id, parent_id=None, name="top", code="TOP", sort_order=0
        )
        child = orgs.create_organization_unit(
            organization_id=company.id, parent_id=top.id, name="child", code="CH", sort_order=0
        )
        orgs.add_membership(
            platform_user_id=staff,
            organization_unit_id=child.id,
            membership_type="employee",
            is_primary=True,
        )
        assert orgs.set_unit_leader(top.id, boss).leader_user_id == boss
        assert orgs.get_unit_path(top.id)[-1].leader_user_id == boss
        with pytest.raises(OrganizationHierarchyError):
            orgs.set_unit_leader(top.id, uuid4())
        users.set_platform_user_status(leaver, LifecycleStatus.DISABLED)
        with pytest.raises(OrganizationHierarchyError):
            orgs.set_unit_leader(child.id, leaver)

        def resolved() -> set[object]:
            with psycopg.connect(TEST_DATABASE_URL) as connection:
                return NodeNotificationWorker._resolve(  # noqa: SLF001
                    connection, uuid4(), staff, [{"kind": "applicant_unit_leader"}]
                )

        assert resolved() == {boss}  # nearest ancestor leader when the unit has none
        own = users.create_platform_user().id
        orgs.set_unit_leader(child.id, own)
        assert resolved() == {own}
        users.set_platform_user_status(own, LifecycleStatus.DISABLED)
        unit = PostgresOrganizationRepository(TEST_DATABASE_URL).get_unit(child.id)
        assert unit is not None and unit.leader_user_id is None
        assert resolved() == {boss}
        assert orgs.set_unit_leader(top.id, None).leader_user_id is None
        assert resolved() == set()
        runner.down_unit_leader()
        runner.up_unit_leader()
    finally:
        try:
            runner.down_unit_leader()
        finally:
            organization.down()
            identity.down()
