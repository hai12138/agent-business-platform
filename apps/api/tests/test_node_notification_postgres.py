# ruff: noqa: E501
from __future__ import annotations

import json
import os
from uuid import UUID, uuid4

import psycopg
import pytest

from agent_platform_api.identity.service import IdentityService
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

PREREQUISITES = """
CREATE SCHEMA IF NOT EXISTS platform_runtime;
CREATE SCHEMA IF NOT EXISTS platform_business;
CREATE TABLE IF NOT EXISTS platform_identity.human_profiles (platform_user_id uuid PRIMARY KEY, name text, username text);
CREATE TABLE platform_business.versions (id uuid PRIMARY KEY, snapshot jsonb NOT NULL);
CREATE TABLE platform_runtime.instances (id uuid PRIMARY KEY, applicant_id uuid, version_id uuid);
CREATE TABLE platform_runtime.human_tasks (id uuid PRIMARY KEY, instance_id uuid NOT NULL,
  node_id text NOT NULL, state text NOT NULL, revision int NOT NULL, updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE platform_runtime.task_participants (id uuid PRIMARY KEY, task_id uuid NOT NULL,
  user_id uuid, delegate_id uuid, state text NOT NULL, outcome text, "order" int NOT NULL DEFAULT 0);
CREATE TABLE platform_runtime.commands (id uuid PRIMARY KEY, actor_id uuid, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE platform_runtime.task_commands (id uuid PRIMARY KEY, task_id uuid NOT NULL);
"""


def teardown(connection: psycopg.Connection) -> None:
    connection.execute("DROP SCHEMA IF EXISTS platform_runtime CASCADE")
    connection.execute("DROP SCHEMA IF EXISTS platform_business CASCADE")


def test_migration_0104_up_down_up_and_down_refuses_retained_notifications() -> None:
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
    try:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            teardown(connection)
            connection.execute(PREREQUISITES)
        runner.up_node_notifications()
        runner.down_node_notifications()
        runner.up_node_notifications()
        user = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL)).create_platform_user()
        task, instance = uuid4(), uuid4()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            connection.execute(
                "INSERT INTO platform_runtime.instances (id) VALUES (%s)", (instance,)
            )
            connection.execute(
                "INSERT INTO platform_runtime.human_tasks (id, instance_id, node_id, state, revision) VALUES (%s,%s,'n','completed',1)",
                (task, instance),
            )
            connection.execute(
                "INSERT INTO platform_runtime.node_notifications (id, task_id, terminal_revision, recipient_id, instance_id, business_name, node_name, message, created_at) VALUES (%s,%s,1,%s,%s,'b','n','m',now())",
                (uuid4(), task, user.id, instance),
            )
        with pytest.raises(psycopg.Error, match="retain node notifications"):
            runner.down_node_notifications()
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            teardown(connection)
        organization.down()
        identity.down()


def test_real_delivery_sql_resolves_recipients_idempotently() -> None:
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
    try:
        users = IdentityService(PostgresIdentityRepository(TEST_DATABASE_URL))
        orgs = OrganizationService(PostgresOrganizationRepository(TEST_DATABASE_URL))
        (
            applicant,
            actor,
            delegate,
            added,
            candidate,
            extra,
            member,
            sub_member,
            inactive,
            disabled,
        ) = (users.create_platform_user().id for _ in range(10))
        from agent_platform_api.identity.domain import LifecycleStatus

        users.set_platform_user_status(disabled, LifecycleStatus.DISABLED)
        company = orgs.create_organization(name="Co", code="CO")
        parent = orgs.create_organization_unit(
            organization_id=company.id, parent_id=None, name="p", code="P", sort_order=0
        )
        child = orgs.create_organization_unit(
            organization_id=company.id, parent_id=parent.id, name="c", code="C", sort_order=0
        )
        for person, unit in ((member, parent), (sub_member, child), (inactive, parent)):
            orgs.add_membership(
                platform_user_id=person,
                organization_unit_id=unit.id,
                membership_type="employee",
                is_primary=False,
            )
        ended = orgs.list_memberships(inactive)[0]
        orgs.end_membership(ended.id)
        instance, version = uuid4(), uuid4()
        tasks = {name: uuid4() for name in ("submit", "approve", "review")}

        def notification(recipients: list[dict[str, object]]) -> dict[str, object]:
            return {"enabled": True, "recipients": recipients}

        blueprint = {
            "metadata": {"name": "借用"},
            "workflow": {"nodes": [{"id": "approve", "name": "审批"}]},
            "runtime_definition": {
                "human_tasks": [
                    {
                        "node_id": "approve",
                        "completion_notification": notification(
                            [
                                {"kind": "applicant"},
                                {"kind": "node_handlers", "node_ids": ["submit"]},
                                {
                                    "kind": "person",
                                    "user_ids": [str(extra), str(actor), str(disabled)],
                                },
                                {
                                    "kind": "org_unit",
                                    "unit_ids": [str(parent.id)],
                                    "include_descendants": False,
                                },
                            ]
                        ),
                    },
                    {
                        "node_id": "review",
                        "completion_notification": notification(
                            [
                                {"kind": "participants"},
                                {
                                    "kind": "org_unit",
                                    "unit_ids": [str(parent.id)],
                                    "include_descendants": True,
                                },
                            ]
                        ),
                    },
                ]
            },
        }
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            teardown(connection)
            connection.execute(PREREQUISITES)
        runner.up_node_notifications()
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            connection.execute(
                "INSERT INTO platform_business.versions VALUES (%s, %s)",
                (version, json.dumps({"blueprint": blueprint})),
            )
            connection.execute(
                "INSERT INTO platform_runtime.instances VALUES (%s,%s,%s)",
                (instance, applicant, version),
            )
            for name, task in tasks.items():
                connection.execute(
                    "INSERT INTO platform_runtime.human_tasks (id, instance_id, node_id, state, revision) VALUES (%s,%s,%s,'completed',2)",
                    (task, instance, name),
                )
            rows = [
                (tasks["submit"], applicant, None, "completed"),
                (tasks["submit"], delegate, None, "completed"),
                (tasks["approve"], actor, added, "completed"),
                (tasks["review"], candidate, None, "pending"),
            ]
            for task, user, other, state in rows:
                connection.execute(
                    "INSERT INTO platform_runtime.task_participants (id, task_id, user_id, delegate_id, state, outcome) VALUES (%s,%s,%s,%s,%s,'approved')",
                    (uuid4(), task, user, other, state),
                )
            command = uuid4()
            connection.execute(
                "INSERT INTO platform_runtime.commands (id, actor_id) VALUES (%s,%s)",
                (command, actor),
            )
            connection.execute(
                "INSERT INTO platform_runtime.task_commands VALUES (%s,%s)",
                (command, tasks["approve"]),
            )
            connection.execute(
                "INSERT INTO platform_identity.human_profiles (platform_user_id, name) VALUES (%s,'张三')", (actor,)
            )
        worker = NodeNotificationWorker(TEST_DATABASE_URL)

        def recipients(task: UUID) -> set[UUID]:
            with psycopg.connect(TEST_DATABASE_URL) as connection:
                return {
                    r[0]
                    for r in connection.execute(
                        "SELECT recipient_id FROM platform_runtime.node_notifications WHERE task_id = %s",
                        (task,),
                    )
                }

        assert worker.deliver(tasks["approve"], 2) == 4
        # applicant, submit handlers (applicant, delegate), extra, org members of parent only; actor, disabled and inactive excluded
        assert recipients(tasks["approve"]) == {applicant, delegate, extra, member}
        assert worker.deliver(tasks["approve"], 2) == 0
        assert len(recipients(tasks["approve"])) == 4
        assert worker.deliver(tasks["review"], 2) == 6
        # participants = applicant, delegate, actor, added (state completed/active; the pending candidate is excluded) + org subtree
        review = recipients(tasks["review"])
        assert (
            candidate not in review
            and inactive not in review
            and {applicant, delegate, actor, added, member, sub_member} == review
        )
        assert worker.deliver(tasks["submit"], 2) == 0
        with psycopg.connect(TEST_DATABASE_URL) as connection:
            message = connection.execute(
                "SELECT message FROM platform_runtime.node_notifications WHERE task_id = %s LIMIT 1",
                (tasks["approve"],),
            ).fetchone()[0]
            marked = connection.execute(
                "SELECT count(*) FROM platform_runtime.node_notification_runs"
            ).fetchone()[0]
        assert "节点「审批」已由张三通过" in message and marked == 3
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as connection:
            teardown(connection)
        organization.down()
        identity.down()
