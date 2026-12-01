# ruff: noqa: E501
"""Analytics store: migrations, projection, typed views and role permissions (scratch databases)."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from agent_platform_api.analytics.config import build_projection_loop
from agent_platform_api.analytics.migrations import AnalyticsMigrationRunner
from agent_platform_api.analytics.projection import Projection, ProjectionLoop
from agent_platform_api.analytics.roles import apply_roles
from agent_platform_api.analytics.views import AnalyticsViews, cast_expression, view_name

MANAGES_TENANCY = True
ADMIN = os.getenv("S1_TEST_DATABASE_URL")
pytestmark = [pytest.mark.integration, pytest.mark.skipif(ADMIN is None, reason="test DB required")]

SOURCE_DDL = """
CREATE SCHEMA platform_business; CREATE SCHEMA platform_runtime; CREATE SCHEMA platform_organization;
CREATE TABLE platform_business.businesses (id uuid PRIMARY KEY, tenant_id uuid NOT NULL);
CREATE TABLE platform_business.versions (id uuid PRIMARY KEY, business_id uuid NOT NULL, revision int NOT NULL, snapshot jsonb NOT NULL);
CREATE TABLE platform_runtime.instances (id uuid PRIMARY KEY, business_id uuid NOT NULL, version_id uuid NOT NULL, applicant_id uuid NOT NULL, source text NOT NULL, fields jsonb NOT NULL, business_status_id uuid NOT NULL, workflow_state text NOT NULL, created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL);
CREATE TABLE platform_runtime.human_tasks (id uuid PRIMARY KEY, instance_id uuid NOT NULL, node_id text NOT NULL, state text NOT NULL, candidate_ids uuid[] NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL, updated_at timestamptz NOT NULL);
CREATE TABLE platform_runtime.task_participants (id uuid PRIMARY KEY, task_id uuid NOT NULL, user_id uuid NOT NULL, delegate_id uuid, state text NOT NULL, "order" int NOT NULL DEFAULT 0);
CREATE TABLE platform_runtime.events (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), aggregate_id uuid NOT NULL, instance_id uuid, event_type text NOT NULL, occurred_at timestamptz NOT NULL);
CREATE TABLE platform_runtime.task_commands (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), instance_id uuid NOT NULL, task_id uuid NOT NULL, payload jsonb NOT NULL);
CREATE TABLE platform_organization.organization_units (id uuid PRIMARY KEY, name text NOT NULL);
CREATE TABLE platform_organization.organization_memberships (id uuid PRIMARY KEY DEFAULT gen_random_uuid(), platform_user_id uuid NOT NULL, organization_unit_id uuid NOT NULL, status text NOT NULL, is_primary boolean NOT NULL, effective_from timestamptz NOT NULL DEFAULT now() - interval '1 day', effective_to timestamptz, created_at timestamptz NOT NULL DEFAULT now());
"""

T0 = datetime(2026, 11, 1, 8, 0, tzinfo=UTC)
TENANT, BUSINESS, V1, V2 = (uuid.uuid4() for _ in range(4))
STATUS_OPEN, STATUS_DONE = uuid.uuid4(), uuid.uuid4()
F_NAME, F_AMOUNT, F_DAY, F_FLAG, F_NOTE, F_OLD = (str(uuid.uuid4()) for _ in range(6))
APPLICANT, CLAIMER, CANDIDATE, DELEGATE, OTHER = (uuid.uuid4() for _ in range(5))
UNIT = uuid.uuid4()


def with_params(dsn: str, **params: Any) -> str:
    merged: dict[str, Any] = {**conninfo_to_dict(dsn), **params}
    return make_conninfo("", **merged)


def dsn_for(database: str) -> str:
    assert ADMIN is not None
    return with_params(ADMIN, dbname=database)


@pytest.fixture
def databases() -> Iterator[tuple[str, str]]:
    names = [f"analytics_{kind}_{uuid.uuid4().hex[:10]}" for kind in ("src", "dst")]
    assert ADMIN is not None
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        for name in names:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield dsn_for(names[0]), dsn_for(names[1])
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            for name in names:
                admin.execute(
                    sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
                )


def blueprint(*, with_old: bool, version: str) -> dict[str, object]:
    fields = [
        {"id": F_NAME, "code": "applicant_name", "name": "姓名", "field_type": "text"},
        {"id": F_AMOUNT, "code": "amount", "name": "金额", "field_type": "decimal"},
        {"id": F_DAY, "code": "start_day", "name": "日期", "field_type": "date"},
        {"id": F_FLAG, "code": "urgent", "name": "加急", "field_type": "boolean"},
        {"id": F_NOTE, "code": "note", "name": "备注", "field_type": "text"},
    ] + (
        [{"id": F_OLD, "code": "legacy", "name": "旧字段", "field_type": "integer"}]
        if with_old
        else []
    )
    return {
        "fields": fields,
        "statuses": [
            {"id": str(STATUS_OPEN), "label": "处理中"},
            {"id": str(STATUS_DONE), "label": "已完成"},
        ],
        "workflow": {"nodes": [{"id": "submit", "name": "提交"}, {"id": "review", "name": "审核"}]},
        "runtime_definition": {
            "human_tasks": [
                {"node_id": "submit", "editable_field_ids": [F_NAME, F_AMOUNT, F_DAY]},
                {"node_id": "review", "editable_field_ids": [F_NOTE]},
            ]
        },
        "version": version,
    }


def seed_source(dsn: str) -> dict[str, uuid.UUID]:
    task_submit, task_review, task_pool = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    instance, other_instance = uuid.uuid4(), uuid.uuid4()
    with psycopg.connect(dsn) as c:
        c.execute(SOURCE_DDL)
        c.execute("INSERT INTO platform_business.businesses VALUES (%s,%s)", (BUSINESS, TENANT))
        c.execute(
            "INSERT INTO platform_business.versions VALUES (%s,%s,1,%s)",
            (V1, BUSINESS, json.dumps({"blueprint": blueprint(with_old=True, version="v1")})),
        )
        c.execute(
            "INSERT INTO platform_organization.organization_units VALUES (%s,'销售部')", (UNIT,)
        )
        c.execute(
            "INSERT INTO platform_organization.organization_memberships (platform_user_id, organization_unit_id, status, is_primary) VALUES (%s,%s,'active',true)",
            (APPLICANT, UNIT),
        )
        c.execute(
            "INSERT INTO platform_runtime.instances VALUES (%s,%s,%s,%s,'api',%s,%s,'running',%s,%s)",
            (
                instance,
                BUSINESS,
                V1,
                APPLICANT,
                json.dumps(
                    {
                        F_NAME: "张三",
                        F_AMOUNT: "12.5",
                        F_DAY: "2026-11-02",
                        F_FLAG: "true",
                        F_NOTE: "ok",
                        F_OLD: "oops",
                    }
                ),
                STATUS_OPEN,
                T0,
                T0 + timedelta(hours=3),
            ),
        )
        c.execute(
            "INSERT INTO platform_runtime.instances VALUES (%s,%s,%s,%s,'api','{}',%s,'running',%s,%s)",
            (other_instance, BUSINESS, V1, OTHER, STATUS_OPEN, T0, T0 + timedelta(minutes=1)),
        )
        # submit: completed by the applicant; review: delegated to DELEGATE and returned once; pool: candidate only
        c.execute(
            "INSERT INTO platform_runtime.human_tasks VALUES (%s,%s,'submit','completed','{}',%s,%s)",
            (task_submit, instance, T0, T0 + timedelta(hours=1)),
        )
        c.execute(
            "INSERT INTO platform_runtime.human_tasks VALUES (%s,%s,'review','assigned','{}',%s,%s)",
            (task_review, instance, T0 + timedelta(hours=1), T0 + timedelta(hours=2)),
        )
        c.execute(
            "INSERT INTO platform_runtime.human_tasks VALUES (%s,%s,'review','assigned',%s,%s,%s)",
            (task_pool, other_instance, [CANDIDATE], T0, T0 + timedelta(minutes=1)),
        )
        c.execute(
            "INSERT INTO platform_runtime.task_participants VALUES (gen_random_uuid(),%s,%s,NULL,'completed',0)",
            (task_submit, APPLICANT),
        )
        c.execute(
            "INSERT INTO platform_runtime.task_participants VALUES (gen_random_uuid(),%s,%s,%s,'active',0)",
            (task_review, CLAIMER, DELEGATE),
        )
        c.execute(
            "INSERT INTO platform_runtime.events (aggregate_id, instance_id, event_type, occurred_at) VALUES (%s,%s,'task.completed',%s)",
            (task_submit, instance, T0 + timedelta(minutes=30)),
        )
        c.execute(
            "INSERT INTO platform_runtime.task_commands (instance_id, task_id, payload) VALUES (%s,%s,%s), (%s,%s,%s), (%s,%s,%s)",
            (
                instance,
                task_review,
                json.dumps({"request": {"action": "return"}}),
                instance,
                task_review,
                json.dumps({"request": {"action": "transfer"}}),
                instance,
                task_review,
                json.dumps({"request": {"action": "delegate"}}),
            ),
        )
    return {
        "instance": instance,
        "other": other_instance,
        "submit": task_submit,
        "review": task_review,
        "pool": task_pool,
    }


def migrated(dst: str) -> None:
    AnalyticsMigrationRunner(dst).up()


def scalar(dsn: str, query: str, *args: object) -> object:
    with psycopg.connect(dsn) as c:
        row = c.execute(query, args).fetchone()
    return row[0] if row else None


def test_migration_up_down_up_checksum_and_retained_rows_guard(databases: tuple[str, str]) -> None:
    _, dst = databases
    runner = AnalyticsMigrationRunner(dst)
    runner.up()
    assert scalar(dst, "SELECT count(*) FROM analytics.time_spine") == 7671
    assert scalar(dst, "SELECT count(*) FROM analytics.projection_state") == 2
    runner.down()
    assert scalar(dst, "SELECT to_regclass('analytics.process_instance')") is None
    runner.up()
    with psycopg.connect(dst) as c:
        c.execute(
            "INSERT INTO analytics.process_instance (instance_id, tenant_id, business_id, version_id, applicant_id, status_id, workflow_state, source, started_at, source_updated_at) VALUES (gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), gen_random_uuid(), 'running', 'api', now(), now())"
        )
    with pytest.raises(psycopg.Error):
        runner.down()
    assert scalar(dst, "SELECT count(*) FROM analytics.process_instance") == 1


def test_migration_checksum_is_pinned(databases: tuple[str, str], tmp_path: Path) -> None:
    _, dst = databases
    root = tmp_path / "migrations"
    root.mkdir()
    source = (
        Path(__file__).resolve().parents[3] / "migrations/analytics/0001_process_analytics.up.sql"
    )
    shutil.copy(source, root / source.name)
    (root / source.name).write_text((root / source.name).read_text() + "\n-- tampered\n")
    with pytest.raises(ValueError, match="analytics_migration_checksum_mismatch"):
        AnalyticsMigrationRunner(dst, migration_root=root).up()
    assert scalar(dst, "SELECT to_regnamespace('analytics')") is None


def test_projection_facts_participants_idempotency_and_cursor_resume(
    databases: tuple[str, str],
) -> None:
    src, dst = databases
    ids = seed_source(src)
    migrated(dst)
    projection = Projection(src, dst, batch=1)
    projection.run_until_idle()
    assert scalar(dst, "SELECT count(*) FROM analytics.process_instance") == 2
    with psycopg.connect(dst) as c:
        row = c.execute(
            "SELECT tenant_id, business_id, applicant_unit_name, status_label, current_node_name, workflow_state, fields->>%s FROM analytics.process_instance WHERE instance_id = %s",
            (F_NAME, ids["instance"]),
        ).fetchone()
        assert row == (TENANT, BUSINESS, "销售部", "处理中", "审核", "running", "张三")
        facts = {
            r[0]: r[1:]
            for r in c.execute(
                "SELECT node_id, state, handler_id, duration_seconds, return_count, transfer_count FROM analytics.node_fact WHERE instance_id = %s",
                (ids["instance"],),
            )
        }
        assert (
            facts["submit"][0] == "completed"
            and facts["submit"][1] == APPLICANT
            and float(facts["submit"][2]) == 1800.0
        )
        assert facts["review"] == ("assigned", CLAIMER, None, 1, 2)
        people = {
            r[0]: (r[1], r[2])
            for r in c.execute(
                "SELECT user_id, is_applicant, handled_nodes FROM analytics.participant WHERE instance_id = %s",
                (ids["instance"],),
            )
        }
        assert set(people) == {APPLICANT, CLAIMER, DELEGATE}
        assert people[APPLICANT] == (True, ["submit"]) and people[DELEGATE] == (False, ["review"])
        assert CANDIDATE not in {
            r[0] for r in c.execute("SELECT user_id FROM analytics.participant")
        }  # candidates are not participants
        assert c.execute(
            "SELECT data_as_of IS NOT NULL FROM analytics.projection_state WHERE stream = 'instances'"
        ).fetchone() == (True,)
        before = c.execute(
            "SELECT (SELECT count(*) FROM analytics.process_instance), (SELECT count(*) FROM analytics.node_fact), (SELECT count(*) FROM analytics.participant)"
        ).fetchone()
    assert projection.run_once().instances == 0
    Projection(src, dst).run_until_idle()  # a fresh worker resumes from the stored cursor
    with psycopg.connect(dst) as c:
        assert (
            c.execute(
                "SELECT (SELECT count(*) FROM analytics.process_instance), (SELECT count(*) FROM analytics.node_fact), (SELECT count(*) FROM analytics.participant)"
            ).fetchone()
            == before
        )
    # a runtime change is picked up incrementally
    with psycopg.connect(src) as c:
        c.execute(
            "UPDATE platform_runtime.human_tasks SET state='completed', updated_at=%s WHERE id=%s",
            (T0 + timedelta(hours=5), ids["review"]),
        )
        c.execute(
            "UPDATE platform_runtime.instances SET workflow_state='completed', business_status_id=%s, updated_at=%s WHERE id=%s",
            (STATUS_DONE, T0 + timedelta(hours=5), ids["instance"]),
        )
        c.execute(
            "INSERT INTO platform_runtime.events (aggregate_id, instance_id, event_type, occurred_at) VALUES (%s,%s,'instance.completed',%s)",
            (ids["instance"], ids["instance"], T0 + timedelta(hours=5)),
        )
    assert Projection(src, dst).run_until_idle() == 1
    with psycopg.connect(dst) as c:
        assert c.execute(
            "SELECT workflow_state, status_label, current_node_id, duration_seconds FROM analytics.process_instance WHERE instance_id = %s",
            (ids["instance"],),
        ).fetchone() == ("completed", "已完成", None, 18000)
    with psycopg.connect(src) as c:
        assert c.execute("SELECT count(*) FROM platform_runtime.instances").fetchone() == (2,)


def test_source_is_read_only_for_the_projection(databases: tuple[str, str]) -> None:
    src, dst = databases
    seed_source(src)
    migrated(dst)
    with psycopg.connect(src) as c:
        before = c.execute(
            "SELECT (SELECT count(*) FROM platform_runtime.events), (SELECT max(updated_at) FROM platform_runtime.instances)"
        ).fetchone()
    Projection(src, dst).run_until_idle()
    with psycopg.connect(src) as c:
        assert (
            c.execute(
                "SELECT (SELECT count(*) FROM platform_runtime.events), (SELECT max(updated_at) FROM platform_runtime.instances)"
            ).fetchone()
            == before
        )


def test_typed_and_node_views_are_generated_and_regenerated_with_versions(
    databases: tuple[str, str],
) -> None:
    src, dst = databases
    ids = seed_source(src)
    migrated(dst)
    Projection(src, dst).run_until_idle()
    views = AnalyticsViews(src, dst)
    assert views.refresh() == 1
    assert views.refresh() == 0  # unchanged versions are not regenerated
    process, review = view_name(BUSINESS), view_name(BUSINESS, "review")
    with psycopg.connect(dst) as c:
        row = c.execute(
            sql.SQL(
                "SELECT f_applicant_name, f_amount, f_start_day, f_urgent, f_legacy, status_label FROM analytics_views.{} WHERE instance_id = %s"
            ).format(sql.Identifier(process)),
            (ids["instance"],),
        ).fetchone()
        assert row is not None
        assert (
            row[0] == "张三"
            and float(row[1]) == 12.5
            and str(row[2]) == "2026-11-02"
            and row[3] is True
            and row[4] is None
            and row[5] == "处理中"
        )  # malformed integer -> NULL
        columns = [
            r[0]
            for r in c.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='analytics_views' AND table_name=%s ORDER BY ordinal_position",
                (review,),
            )
        ]
        assert (
            "f_note" in columns
            and "f_amount" not in columns
            and "instance_id" in columns
            and "tenant_id" in columns
        )
        assert scalar_count(c, review) == 2  # both instances reached the review node
        catalog = c.execute(
            "SELECT columns FROM analytics.view_catalog WHERE view_name = %s", (process,)
        ).fetchone()
        assert (
            catalog is not None
            and {x["column"]: x["deprecated"] for x in catalog[0]}["f_legacy"] is False
        )
    with psycopg.connect(src) as c:
        c.execute(
            "INSERT INTO platform_business.versions VALUES (%s,%s,2,%s)",
            (V2, BUSINESS, json.dumps({"blueprint": blueprint(with_old=False, version="v2")})),
        )
    assert views.refresh() == 1  # a new version regenerates; the removed field stays, flagged
    with psycopg.connect(dst) as c:
        catalog = c.execute(
            "SELECT columns, version_ids FROM analytics.view_catalog WHERE view_name = %s",
            (process,),
        ).fetchone()
        assert (
            catalog is not None
            and {x["column"]: x["deprecated"] for x in catalog[0]}["f_legacy"] is True
            and len(catalog[1]) == 2
        )


def scalar_count(connection: psycopg.Connection[tuple[object, ...]], view: str) -> int:
    row = connection.execute(
        sql.SQL("SELECT count(*) FROM analytics_views.{}").format(sql.Identifier(view))
    ).fetchone()
    assert row is not None
    return int(str(row[0]))


def test_reader_sees_only_views_and_cannot_write(databases: tuple[str, str]) -> None:
    src, dst = databases
    seed_source(src)
    migrated(dst)
    suffix = uuid.uuid4().hex[:8]
    writer, reader = f"an_writer_{suffix}", f"an_reader_{suffix}"
    database = str(conninfo_to_dict(dst)["dbname"])
    assert ADMIN is not None and database is not None
    apply_roles(
        ADMIN,
        dst,
        database,
        writer_password="w-pass-" + suffix,
        reader_password="r-pass-" + suffix,
        writer=writer,
        reader=reader,
        reader_statement_timeout="3s",
    )
    try:
        writer_dsn = with_params(dst, user=writer, password="w-pass-" + suffix)
        reader_dsn = with_params(dst, user=reader, password="r-pass-" + suffix)
        Projection(src, writer_dsn).run_until_idle()
        AnalyticsViews(src, writer_dsn).refresh()
        process = view_name(BUSINESS)
        with psycopg.connect(reader_dsn) as c:
            assert scalar_count(c, process) == 2
            assert c.execute("SHOW statement_timeout").fetchone() == ("3s",)
            for statement in (
                "SELECT * FROM analytics.process_instance",
                "SELECT * FROM analytics.view_catalog",
                "SELECT * FROM public.pg_class_nonexistent",
                "INSERT INTO analytics_views."
                + process
                + " (instance_id) VALUES (gen_random_uuid())",
                "CREATE TABLE analytics_views.hack (x int)",
                "CREATE TABLE public.hack (x int)",
                "UPDATE analytics.process_instance SET fields = '{}'",
            ):
                with pytest.raises(psycopg.Error):
                    c.execute(statement)
                c.rollback()
            with pytest.raises(psycopg.Error):
                c.execute("SELECT pg_sleep(5)")
        with psycopg.connect(writer_dsn) as c:
            assert c.execute("SELECT count(*) FROM analytics.process_instance").fetchone() == (2,)
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                    sql.Identifier(str(database))
                )
            )
            for role in (writer, reader):
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def test_cast_expressions_never_raise_on_malformed_values(databases: tuple[str, str]) -> None:
    _, dst = databases
    with psycopg.connect(dst) as c:
        for field_type, good, bad in (
            ("integer", "42", "4x"),
            ("decimal", "1.5", "x"),
            ("date", "2026-01-02", "2026/01/02"),
            ("datetime", "2026-01-02T03:04:05+08:00", "tomorrow"),
            ("boolean", "false", "maybe"),
        ):
            expression = cast_expression("k", field_type)
            query = sql.SQL("SELECT {} FROM (SELECT %s::jsonb AS fields) s").format(expression)
            assert c.execute(query, (json.dumps({"k": good}),)).fetchone()[0] is not None  # type: ignore[index]
            assert c.execute(query, (json.dumps({"k": bad}),)).fetchone() == (None,)


def test_loop_backs_off_isolates_failures_and_is_disabled_without_dsns(
    databases: tuple[str, str],
) -> None:
    src, dst = databases
    assert build_projection_loop({}) is None
    assert build_projection_loop({"PLATFORM_ANALYTICS_WRITER_DSN": dst}) is None  # no source
    loop = build_projection_loop(
        {"PLATFORM_ANALYTICS_WRITER_DSN": dst, "PLATFORM_DATABASE_URL": src}
    )
    assert isinstance(loop, ProjectionLoop)
    assert loop.run_once() == 0  # the analytics schema does not exist yet: failure is contained
    assert loop._failures == 1 and loop.run_once() == 0 and loop._failures == 1  # backing off
    seed_source(src)
    migrated(dst)
    loop._next_attempt = 0.0
    assert loop.run_once() == 2 and loop._failures == 0
    assert (
        scalar(dst, "SELECT last_error FROM analytics.projection_state WHERE stream='instances'")
        is None
    )
