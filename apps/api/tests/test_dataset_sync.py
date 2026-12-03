# ruff: noqa: E501, F811
"""Stage E2a: storage consent, sync config, full/incremental/reconcile runs, retention, storage."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg import sql
from pydantic import ValidationError
from test_analytics_postgres import ADMIN, with_params
from test_datasets import (
    Authority,
    Password,
    Recorder,
    create_dataset,
    new_database,
    recording_connect,
    stack,  # noqa: F401
)

from agent_platform_api.analytics.migrations import AnalyticsMigrationRunner
from agent_platform_api.analytics.roles import apply_roles
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.datasets.domain import DatasetDefinition, DatasetError
from agent_platform_api.datasets.storage import (
    ExternalStorage,
    StorageBlocked,
    schema_name,
    table_name,
)
from agent_platform_api.datasets.sync import SyncEngine, convert, decode_cursor, encode_cursor
from agent_platform_api.datasets.sync_repository import PostgresSyncRepository
from agent_platform_api.datasets.sync_service import ConsentInput, SyncApplication, SyncConfigInput
from agent_platform_api.datasets.sync_worker import SyncWorker
from agent_platform_api.integrations.postgres_rows import PostgresRowReader

ROOT = Path(__file__).resolve().parents[3]
UP125 = (ROOT / "migrations/platform/0125_dataset_sync.up.sql").read_text()
UP126 = (ROOT / "migrations/platform/0126_dataset_sync_rest.up.sql").read_text()
DOWN126 = (ROOT / "migrations/platform/0126_dataset_sync_rest.down.sql").read_text()
DOWN125 = (ROOT / "migrations/platform/0125_dataset_sync.down.sql").read_text()
FIELDS = [
    {"source_name": "id", "label": "编号", "type": "integer"},
    {"source_name": "region", "label": "区域", "type": "text"},
    {"source_name": "amount", "label": "金额", "type": "decimal"},
    {"source_name": "secret", "label": "密级", "type": "text", "classification": "Restricted"},
    {"source_name": "created_at", "label": "创建时间", "type": "datetime"},
]


def definition(**extra: Any) -> DatasetDefinition:
    return DatasetDefinition.model_validate({"fields": FIELDS, "primary_key": ["id"], **extra})


@pytest.fixture
def syncing(stack: SimpleNamespace) -> Iterator[SimpleNamespace]:  # noqa: F811
    assert ADMIN is not None
    with psycopg.connect(stack.meta) as c:
        c.execute(UP125)
        c.execute(UP126)
    name, analytics = new_database("ds_an")
    suffix = uuid.uuid4().hex[:8]
    writer, reader_role = f"ds_w_{suffix}", f"ds_r_{suffix}"
    try:
        AnalyticsMigrationRunner(analytics).up()
        apply_roles(
            ADMIN,
            analytics,
            name,
            writer_password="w" + suffix,
            reader_password="r" + suffix,
            writer=writer,
            reader=reader_role,
        )
        writer_dsn = with_params(analytics, user=writer, password="w" + suffix)
        reader_dsn = with_params(analytics, user=reader_role, password="r" + suffix)
        sync = PostgresSyncRepository(stack.meta)
        storage = ExternalStorage(writer_dsn)
        row_readers: dict[str, Any] = {}

        def make_reader(dataset: Any) -> PostgresRowReader:
            return row_readers.get("override") or PostgresRowReader(
                stack.pg_binding, Password(stack.password)
            )

        dataset = create_dataset(stack)
        stack.repository.save_draft(dataset.id, 0, definition(), stack.actor)
        stack.repository.confirm(dataset.id, 1)
        sync.set_consent(stack.source, True, "测试", stack.actor)
        yield SimpleNamespace(
            stack=stack, dataset=dataset, sync=sync, storage=storage, analytics=analytics, writer=writer_dsn,
            reader_dsn=reader_dsn, readers=row_readers, make_reader=make_reader,
            engine=lambda **kw: SyncEngine(stack.repository, sync, storage, make_reader, **kw),
        )  # fmt: skip
    finally:
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )
            for role in (writer, reader_role):
                admin.execute(
                    sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role))
                ) if False else None
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def config(s: SimpleNamespace, **values: Any) -> dict[str, Any]:
    base = {"dataset_revision": 1, "mode": "full", "cursor_field": None, "lookback_seconds": 0, "interval_seconds": 60,
            "retention_mode": "forever", "retention_days": None, "weekly_reconcile": False}  # fmt: skip
    saved: dict[str, Any] = s.sync.save_config(s.dataset.id, {**base, **values}, s.stack.actor)
    return saved


def run(s: SimpleNamespace, kind: str = "scheduled", **engine: Any) -> dict[str, Any]:
    s.sync.enqueue(s.dataset.id, s.stack.source, kind, None)
    claimed = s.sync.claim()
    assert claimed is not None
    s.engine(**engine).run(claimed)
    finished: dict[str, Any] = s.sync.run(claimed["id"])
    return finished


def external(s: SimpleNamespace, statement: str, *args: Any) -> None:
    with psycopg.connect(s.stack.ext) as c:
        c.execute(statement, args)


def target(s: SimpleNamespace, query: str = "count(*)", where: str = "") -> Any:
    info = s.storage.table(s.dataset.id)
    assert info is not None
    with psycopg.connect(s.writer) as c:
        row = c.execute(
            sql.SQL("SELECT " + query + " FROM {}" + where).format(
                sql.Identifier(info.schema, info.table)
            )
        ).fetchone()
    return row[0] if row else None


# -- migrations and storage security ------------------------------------------------------------
def test_migration_0125_down_refuses_retained_rows_and_consent_history_is_append_only(
    syncing: SimpleNamespace,
) -> None:
    meta = syncing.stack.meta
    with psycopg.connect(meta) as c, pytest.raises(psycopg.Error):
        c.execute(DOWN125)
    syncing.sync.set_consent(syncing.stack.source, False, "撤销", syncing.stack.actor)
    with psycopg.connect(meta) as c:
        history = c.execute(
            "SELECT allowed, note FROM platform_dataset.source_storage_consent_history ORDER BY id"
        ).fetchall()
    assert history == [(True, "测试"), (False, "撤销")]
    for statement in (
        "UPDATE platform_dataset.source_storage_consent_history SET note = 'x'",
        "DELETE FROM platform_dataset.source_storage_consent_history",
    ):
        with psycopg.connect(meta) as c, pytest.raises(psycopg.Error):
            c.execute(statement)
    with psycopg.connect(meta) as c:
        c.execute("DELETE FROM platform_dataset.sync_config")
        c.execute("DELETE FROM platform_dataset.sync_runs")
        c.execute("DELETE FROM platform_dataset.source_storage_consent")
        c.execute(
            "ALTER TABLE platform_dataset.source_storage_consent_history DISABLE TRIGGER consent_history_immutable"
        )
        c.execute("DELETE FROM platform_dataset.source_storage_consent_history")
        c.execute(DOWN125)
        c.execute(UP125)


def test_ext_schema_function_refuses_other_names_and_reader_has_no_access(
    syncing: SimpleNamespace,
) -> None:
    with psycopg.connect(syncing.writer) as c:
        for bad in (
            "public",
            "analytics",
            "analytics_views",
            "ext_",
            "ext_UPPER",
            "ext_a; DROP SCHEMA analytics",
            "ext_" + "a" * 50,
            "pg_catalog",
            "ext-x",
        ):
            with pytest.raises(psycopg.Error):
                c.execute("SELECT analytics.create_ext_schema(%s)", (bad,))
            c.rollback()
        c.execute("SELECT analytics.create_ext_schema('ext_ok1')")
        c.execute("CREATE TABLE ext_ok1.t (a int)")
        c.commit()
    with psycopg.connect(syncing.reader_dsn) as c:
        with pytest.raises(psycopg.Error):
            c.execute("SELECT create_ext_schema FROM analytics.create_ext_schema('ext_hack')")
        c.rollback()
        with pytest.raises(psycopg.Error):
            c.execute("SELECT * FROM ext_ok1.t")
        c.rollback()
        with pytest.raises(psycopg.Error):
            c.execute("SELECT * FROM analytics.ext_tables")
    with psycopg.connect(syncing.writer) as c, pytest.raises(psycopg.Error):
        c.execute("CREATE SCHEMA writer_made")  # no general CREATE on the database
    with psycopg.connect(syncing.analytics) as c, pytest.raises(psycopg.Error):
        c.execute(
            Path(ROOT / "migrations/analytics/0004_external_storage.down.sql").read_text()
        )  # ext_ schema retained
    assert syncing.analytics


# -- config and consent -------------------------------------------------------------------------
def application(s: SimpleNamespace, allowed: bool = True) -> tuple[SyncApplication, Authority]:
    access = SimpleNamespace(current_subject=lambda: SimpleNamespace(id=s.stack.actor))
    app = SyncApplication(access, s.stack.repository, s.sync)  # type: ignore[arg-type]
    authority = Authority(allowed)
    app.authority = authority  # type: ignore[assignment]
    return app, authority


def body(**values: Any) -> SyncConfigInput:
    return SyncConfigInput.model_validate({"mode": "full", "interval_seconds": 60, **values})


def test_config_validation_and_gates(syncing: SimpleNamespace) -> None:
    app, authority = application(syncing)
    saved = app.save_config(syncing.dataset.id, body(retention_mode="days", retention_days=30))
    assert (
        saved["dataset_revision"] == 1
        and saved["retention_days"] == 30
        and saved["state"] == "active"
    )
    assert ("sync", "dataset") in authority.calls
    for bad in (
        {"interval_seconds": 30},
        {"retention_days": 5},
        {"retention_mode": "days"},
        {"mode": "incremental"},
        {"lookback_seconds": 90000},
    ):
        with pytest.raises((ValidationError, DatasetError)):
            app.save_config(syncing.dataset.id, body(**bad))
    for bad, code in (
        ({"mode": "incremental", "cursor_field": "region"}, "cursor_field_invalid"),
        ({"mode": "incremental", "cursor_field": "nope"}, "cursor_field_invalid"),
        ({"cursor_field": "id"}, "cursor_requires_incremental"),
        ({"dataset_revision": 7}, "confirmed_revision_required"),
    ):
        with pytest.raises(DatasetError, match=code):
            app.save_config(syncing.dataset.id, body(**bad))
    assert (
        app.save_config(
            syncing.dataset.id,
            body(
                mode="incremental",
                cursor_field="created_at",
                lookback_seconds=600,
                weekly_reconcile=True,
            ),
        )["cursor_field"]
        == "created_at"
    )
    draft = syncing.stack.repository.save_draft(
        syncing.dataset.id, 1, definition(), syncing.stack.actor
    )
    with pytest.raises(DatasetError, match="confirmed_revision_required"):
        app.save_config(syncing.dataset.id, body(dataset_revision=draft.revision))
    live = create_dataset(syncing.stack)
    syncing.stack.repository.save_draft(
        live.id, 0, definition(fetch_mode="live"), syncing.stack.actor
    )
    syncing.stack.repository.confirm(live.id, 1)
    with pytest.raises(DatasetError, match="dataset_not_synced_type"):
        app.save_config(live.id, body())
    keyless = create_dataset(syncing.stack)
    syncing.stack.repository.save_draft(
        keyless.id, 0, DatasetDefinition.model_validate({"fields": FIELDS}), syncing.stack.actor
    )
    syncing.stack.repository.confirm(keyless.id, 1)
    with pytest.raises(DatasetError, match="primary_key_required"):
        app.save_config(keyless.id, body(mode="incremental", cursor_field="id"))
    rest = create_dataset(syncing.stack, "rest_endpoint")
    with pytest.raises(DatasetError, match="confirmed_revision_required"):
        app.save_config(rest.id, body())
    denied, _ = application(syncing, allowed=False)
    from agent_platform_api.authorization.errors import AccessDeniedError

    with pytest.raises(AccessDeniedError):
        denied.save_config(syncing.dataset.id, body())


def test_consent_gate_revocation_pauses_and_records_who_and_when(syncing: SimpleNamespace) -> None:
    app, authority = application(syncing)
    config(syncing)
    syncing.sync.set_consent(syncing.stack.source, False, "", syncing.stack.actor)
    assert syncing.sync.config(syncing.dataset.id)["state"] == "paused"
    assert syncing.sync.config(syncing.dataset.id)["state_reason"] == "consent_revoked"
    for call in (
        lambda: app.save_config(syncing.dataset.id, body()),
        lambda: app.run_now(syncing.dataset.id),
        lambda: app.resume(syncing.dataset.id),
    ):
        with pytest.raises(DatasetError, match="storage_consent_required"):
            call()  # type: ignore[no-untyped-call]
    assert syncing.sync.due() == []
    consent = app.set_consent(syncing.stack.source, ConsentInput(allowed=True, note="恢复"))
    assert (
        consent["allowed"]
        and consent["set_by"] == syncing.stack.actor
        and consent["set_at"]
        and ("update", "data_source") in authority.calls
    )
    assert app.consent(syncing.stack.source)["note"] == "恢复"
    assert app.consent(syncing.stack.other_source)["allowed"] is False
    assert app.resume(syncing.dataset.id)["config"]["state"] == "active"


# -- runs ---------------------------------------------------------------------------------------
def test_full_refresh_replaces_content_reflects_deletes_and_never_leaves_a_partial_table(
    syncing: SimpleNamespace,
) -> None:
    config(syncing)
    first = run(syncing)
    assert first["state"] == "completed" and (
        first["rows_read"],
        first["rows_written"],
        first["rows_rejected"],
    ) == (50, 50, 0)
    assert first["schema_check"]["new_fields"] == [] and first["data_as_of"] is not None
    info = syncing.storage.table(syncing.dataset.id)
    assert info is not None and (info.schema, info.table) == (
        schema_name(syncing.stack.source),
        table_name(syncing.dataset.id),
    )
    assert (
        target(syncing) == 50
        and target(syncing, "count(*)", " WHERE _deleted_at IS NULL AND _run_id IS NOT NULL") == 50
    )
    external(syncing, "DELETE FROM public.orders WHERE id <= 5")
    assert run(syncing)["rows_written"] == 45 and target(syncing) == 45
    with psycopg.connect(syncing.writer) as c:
        assert c.execute(
            "SELECT to_regclass(%s)", (f"{info.schema}.{info.table}__staging",)
        ).fetchone() == (None,)

    class Failing(PostgresRowReader):
        def read_full(self, *args: Any, **kwargs: Any) -> Iterator[Any]:
            batches = super().read_full(*args, **{**kwargs, "batch": 10} if False else kwargs)
            yield next(batches)
            raise CapabilityConflict("source_read_failed")

    syncing.readers["override"] = Failing(
        syncing.stack.pg_binding, Password(syncing.stack.password)
    )
    failed = run(syncing, batch=10)
    assert failed["state"] == "failed" and failed["error_code"] == "source_read_failed"
    assert target(syncing) == 45  # the old content stays whole
    assert syncing.sync.config(syncing.dataset.id)["consecutive_failures"] == 1


def test_incremental_cursor_advance_idempotent_rerun_and_lookback(syncing: SimpleNamespace) -> None:
    config(syncing, mode="incremental", cursor_field="id")
    first = run(syncing)
    assert first["rows_written"] == 50 and first["cursor_after"] == {
        "type": "integer",
        "value": "50",
    }
    again = run(syncing)
    assert (again["rows_read"], again["rows_written"]) == (0, 0)
    external(
        syncing,
        "INSERT INTO public.orders VALUES (51,'east',9.5,'s',now()),(52,'east',1,'s',now())",
    )
    third = run(syncing)
    assert (third["rows_written"], third["cursor_after"]["value"]) == (2, "52") and target(
        syncing
    ) == 52
    assert run(syncing)["rows_written"] == 0
    assert syncing.sync.config(syncing.dataset.id)["cursor_value"]["value"] == "52"
    config(syncing, mode="incremental", cursor_field="created_at", lookback_seconds=3600)
    assert (
        syncing.sync.config(syncing.dataset.id)["cursor_value"] is None
    )  # a new cursor field starts over
    run(syncing)
    external(syncing, "UPDATE public.orders SET region = 'changed' WHERE id = 7")
    late = run(syncing)
    assert (
        late["rows_read"] > 1 and late["rows_written"] == 1
    )  # lookback re-read, only the change written
    assert target(syncing, "c_region", " WHERE c_id = 7") == "changed"
    assert decode_cursor(encode_cursor(datetime(2026, 12, 3, tzinfo=UTC))) == datetime(
        2026, 12, 3, tzinfo=UTC
    )
    assert decode_cursor(encode_cursor(date(2026, 1, 2))) == date(2026, 1, 2) and decode_cursor(
        encode_cursor(Decimal("1.5"))
    ) == Decimal("1.5")


def test_row_limit_aborts_and_keeps_committed_batches_and_cursor(syncing: SimpleNamespace) -> None:
    config(syncing, mode="incremental", cursor_field="id")
    aborted = run(syncing, max_rows=20, batch=10)
    assert aborted["state"] == "aborted" and aborted["error_code"] == "row_limit"
    assert (
        target(syncing) == 20
        and syncing.sync.config(syncing.dataset.id)["cursor_value"]["value"] == "20"
    )
    assert aborted["cursor_after"]["value"] == "20"
    resumed = run(syncing, batch=10)
    assert resumed["state"] == "completed" and target(syncing) == 50
    external(syncing, "INSERT INTO public.orders VALUES (60,'east',1,'s',now())")
    timed = SyncEngine(
        syncing.stack.repository, syncing.sync, syncing.storage, syncing.make_reader, max_seconds=-1
    )
    syncing.sync.enqueue(syncing.dataset.id, syncing.stack.source, "manual", None)
    claimed = syncing.sync.claim()
    assert claimed is not None
    timed.run(claimed)
    assert syncing.sync.run(claimed["id"])["error_code"] == "time_limit"


def test_rejected_rows_are_counted_by_reason_without_values() -> None:
    from agent_platform_api.datasets.sync import SyncEngine as Engine

    outcome: dict[str, Any] = {"rows_rejected": 0, "rejected_reasons": {}}
    rows = [
        (1, "a", Decimal("1"), "s", datetime(2026, 1, 1, tzinfo=UTC)),
        ("x", "b", 1, "s", None),
        (None, "c", 1, "s", None),
        (3, "d", "zzz", "s", None),
        (4, "e", 1.5, "s", date(2026, 1, 1)),
    ]
    good = Engine._validated(rows, definition(), ("id",), outcome)
    assert [row[0] for row in good] == [1]
    assert outcome["rows_rejected"] == 4 and outcome["rejected_reasons"] == {
        "type_integer": 1,
        "null_primary_key": 1,
        "type_decimal": 1,
        "type_datetime": 1,
    }
    assert "zzz" not in repr(outcome) and "x" not in repr(outcome["rejected_reasons"].values())
    assert (
        convert(True, "integer")[1] == "type_integer"
        and convert(3.0, "integer") == (3, None)
        and convert(5, "text") == ("5", None)
    )
    assert (
        convert(datetime(2026, 1, 1), "datetime")[0].tzinfo is not None
        and convert("2026-01-01", "date")[1] == "type_date"
    )


def test_schema_check_notes_new_fields_and_blocks_missing_or_retyped_fields(
    syncing: SimpleNamespace,
) -> None:
    config(syncing)
    external(syncing, "ALTER TABLE public.orders ADD COLUMN note text")
    noted = run(syncing)
    assert noted["state"] == "completed" and noted["schema_check"]["new_fields"] == ["note"]
    assert target(syncing) == 50
    external(syncing, "ALTER TABLE public.orders ALTER COLUMN amount TYPE text USING amount::text")
    retyped = run(syncing)
    assert retyped["state"] == "failed" and retyped["error_code"] == "schema_type_changed"
    blocked = syncing.sync.config(syncing.dataset.id)
    assert (
        blocked is not None
        and blocked["state"] == "blocked"
        and blocked["state_reason"] == "schema_type_changed"
    )
    syncing.sync.set_state(syncing.dataset.id, "active", None)
    external(
        syncing,
        "ALTER TABLE public.orders ALTER COLUMN amount TYPE numeric(10,2) USING amount::numeric; ALTER TABLE public.orders DROP COLUMN secret",
    )
    missing = run(syncing)
    assert (
        missing["error_code"] == "schema_missing_field"
        and syncing.sync.config(syncing.dataset.id)["state"] == "blocked"
    )
    assert target(syncing) == 50  # nothing was replaced


def test_storage_evolution_adds_columns_keeps_removed_inactive_and_blocks_type_changes(
    syncing: SimpleNamespace,
) -> None:
    info = syncing.storage.ensure_table(syncing.stack.source, syncing.dataset.id, 1, definition())
    assert (
        set(info.columns) == {"id", "region", "amount", "secret", "created_at"}
        and info.columns["id"]["column"] == "c_id"
    )
    assert (
        syncing.storage.ensure_table(syncing.stack.source, syncing.dataset.id, 1, definition())
        == info
    )
    extra = {"source_name": "Net Weight(kg)", "label": "净重", "type": "decimal"}
    fields = [f for f in FIELDS if f["source_name"] != "secret"] + [extra]
    evolved = syncing.storage.ensure_table(
        syncing.stack.source,
        syncing.dataset.id,
        2,
        DatasetDefinition.model_validate({"fields": fields, "primary_key": ["id"]}),
    )
    assert (
        evolved.columns["secret"]["active"] is False
        and evolved.columns["Net Weight(kg)"]["column"] == "c_net_weight_kg_"
    )
    assert set(evolved.active()) == {"id", "region", "amount", "created_at", "Net Weight(kg)"}
    assert target(syncing, "count(*)") == 0
    retyped = [{**f, "type": "text"} if f["source_name"] == "amount" else f for f in fields]
    with pytest.raises(StorageBlocked, match="schema_type_changed"):
        syncing.storage.ensure_table(
            syncing.stack.source,
            syncing.dataset.id,
            3,
            DatasetDefinition.model_validate({"fields": retyped, "primary_key": ["id"]}),
        )
    enum_ok = [{**f, "type": "enum"} if f["source_name"] == "region" else f for f in fields]
    assert (
        syncing.storage.ensure_table(
            syncing.stack.source,
            syncing.dataset.id,
            4,
            DatasetDefinition.model_validate({"fields": enum_ok, "primary_key": ["id"]}),
        ).revision
        == 4
    )


def test_weekly_reconcile_soft_deletes_and_restores(syncing: SimpleNamespace) -> None:
    config(syncing, mode="incremental", cursor_field="id", weekly_reconcile=True)
    run(syncing)
    external(syncing, "DELETE FROM public.orders WHERE id IN (1, 2, 3)")
    assert (
        run(syncing)["rows_written"] == 0 and target(syncing) == 50
    )  # incremental cannot see deletes
    done = run(syncing, "reconcile")
    assert done["state"] == "completed" and done["schema_check"]["reconcile"] == {
        "marked_deleted": 3,
        "restored": 0,
    }
    assert (
        target(syncing) == 50 and target(syncing, "count(*)", " WHERE _deleted_at IS NOT NULL") == 3
    )
    assert syncing.sync.config(syncing.dataset.id)["last_reconcile_at"] is not None
    external(syncing, "INSERT INTO public.orders VALUES (2,'back',1,'s',now())")
    again = run(syncing, "reconcile")
    assert again["schema_check"]["reconcile"] == {"marked_deleted": 0, "restored": 1}
    assert target(syncing, "count(*)", " WHERE _deleted_at IS NOT NULL") == 2


def test_retention_by_time_field_or_stored_at_and_soft_deleted_cleanup(
    syncing: SimpleNamespace,
) -> None:
    config(syncing, retention_mode="days", retention_days=30)
    run(syncing)
    info = syncing.storage.table(syncing.dataset.id)
    assert info is not None
    table = sql.Identifier(info.schema, info.table)
    with psycopg.connect(syncing.writer) as c:
        c.execute(
            sql.SQL(
                "UPDATE {} SET _synced_at = now() - interval '40 days' WHERE c_id <= 10"
            ).format(table)
        )
        c.execute(
            sql.SQL(
                "UPDATE {} SET _deleted_at = now() - interval '40 days' WHERE c_id BETWEEN 11 AND 12"
            ).format(table)
        )
    # no time field: stored-at time applies; soft-deleted rows older than N days are purged too
    expired, purged = syncing.storage.retention(info, 30, None)
    assert (expired, purged) == (10, 2) and target(syncing) == 38
    with psycopg.connect(syncing.writer) as c:
        c.execute(
            sql.SQL(
                "UPDATE {} SET c_created_at = now() - interval '60 days' WHERE c_id <= 20"
            ).format(table)
        )
    assert (
        syncing.storage.retention(info, 30, "created_at") == (8, 0) and target(syncing) == 30
    )  # ids 13..20 by the time field
    assert syncing.storage.retention(info, 30, "created_at") == (0, 0)
    forever = create_dataset(syncing.stack)
    assert forever.id != syncing.dataset.id
    engine = syncing.engine()
    assert (
        engine.retain(syncing.dataset.id) == (0, 0)
        and syncing.sync.config(syncing.dataset.id)["last_retention_at"] is not None
    )
    config(syncing, retention_mode="forever", retention_days=None)
    assert engine.retain(syncing.dataset.id) is None
    assert [row["dataset_id"] for row in syncing.sync.retention_due()] == []


def test_failures_back_off_then_block_and_resume_resets(syncing: SimpleNamespace) -> None:
    config(syncing)

    class Broken(PostgresRowReader):
        def source_columns(self, *args: Any, **kwargs: Any) -> dict[str, str]:
            raise CapabilityConflict("catalog_unavailable")

    syncing.readers["override"] = Broken(syncing.stack.pg_binding, Password(syncing.stack.password))
    delays = []
    for attempt in range(1, 4):
        failed = run(syncing)
        assert failed["state"] == "failed" and failed["error_code"] == "catalog_unavailable"
        current = syncing.sync.config(syncing.dataset.id)
        assert (
            current is not None
            and current["consecutive_failures"] == attempt
            and current["state"] == "active"
        )
        with psycopg.connect(syncing.stack.meta) as c:
            delays.append(
                round(
                    (
                        c.execute(
                            "SELECT extract(epoch FROM next_run_at - now()) FROM platform_dataset.sync_config"
                        ).fetchone()
                        or (0,)
                    )[0]
                    / 60
                )
            )
    assert delays == [1, 5, 15]
    run(syncing)
    blocked = syncing.sync.config(syncing.dataset.id)
    assert (
        blocked is not None
        and blocked["state"] == "blocked"
        and blocked["state_reason"] == "repeated_failure"
    )
    syncing.sync.set_state(syncing.dataset.id, "active", None)
    resumed = syncing.sync.config(syncing.dataset.id)
    assert (
        resumed is not None
        and resumed["state"] == "active"
        and resumed["consecutive_failures"] == 0
        and resumed["state_reason"] is None
    )


def test_one_open_run_per_dataset_and_one_running_per_source(syncing: SimpleNamespace) -> None:
    other = create_dataset(syncing.stack)
    syncing.stack.repository.save_draft(other.id, 0, definition(), syncing.stack.actor)
    syncing.stack.repository.confirm(other.id, 1)
    first = syncing.sync.enqueue(syncing.dataset.id, syncing.stack.source, "manual", None)
    with pytest.raises(DatasetError, match="sync_run_already_open"):
        syncing.sync.enqueue(syncing.dataset.id, syncing.stack.source, "manual", None)
    second = syncing.sync.enqueue(other.id, syncing.stack.source, "manual", None)
    claimed = syncing.sync.claim()
    assert claimed is not None and claimed["id"] == first["id"]
    assert syncing.sync.claim() is None  # the same source already has a running sync
    syncing.sync.finish(first["id"], "completed")
    after = syncing.sync.claim()
    assert after is not None and after["id"] == second["id"]
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute(
            "UPDATE platform_dataset.sync_runs SET heartbeat_at = now() - interval '10 minutes' WHERE id = %s",
            (second["id"],),
        )
    assert syncing.sync.recover_interrupted(60) == [other.id]
    assert syncing.sync.run(second["id"])["error_code"] == "interrupted"


def test_worker_schedules_due_runs_and_executes_them(syncing: SimpleNamespace) -> None:
    config(syncing, mode="incremental", cursor_field="id", weekly_reconcile=True)
    worker = SyncWorker(
        syncing.stack.repository,
        syncing.sync,
        syncing.storage,
        syncing.make_reader,
        heartbeat_seconds=0.2,
    )
    assert worker.run_once(1) == 1
    assert target(syncing) == 50 and syncing.sync.runs(syncing.dataset.id)[0]["kind"] == "scheduled"
    assert worker.run_once(1) == 0  # not due again for 60 s
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute("UPDATE platform_dataset.sync_config SET next_run_at = now()")
    assert worker.run_once(1) == 1
    assert (
        syncing.sync.runs(syncing.dataset.id)[0]["kind"] == "reconcile"
    )  # weekly reconcile is due first
    syncing.sync.set_consent(syncing.stack.source, False, "", syncing.stack.actor)
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute("UPDATE platform_dataset.sync_config SET next_run_at = now(), state = 'active'")
    assert worker.run_once(1) == 0  # no consent, nothing is scheduled


def test_source_sql_uses_only_declared_columns_and_parameters(syncing: SimpleNamespace) -> None:
    config(syncing, mode="incremental", cursor_field="id")
    syncing.readers["override"] = PostgresRowReader(
        syncing.stack.pg_binding, Password(syncing.stack.password), recording_connect
    )
    Recorder.statements.clear()
    run(syncing, batch=20)
    issued = [
        s for s in Recorder.statements if 'FROM "public"."orders"' in s or "FROM public.orders" in s
    ]
    assert issued and all("*" not in s and "LIMIT" in s for s in issued)
    assert all(
        f'"{name}"' in issued[0] for name in ("id", "region", "amount", "secret", "created_at")
    )
    assert (
        len(issued) == 3
        and "WHERE" not in issued[0]
        and 'WHERE ("id") > ' in issued[1].replace('("id")', '("id")')
    )


def test_sync_routes_are_mapped_and_unknown_methods_stay_denied() -> None:
    from agent_platform_api.authorization.catalog import ACTION_CATALOG
    from agent_platform_api.authorization.http import _route

    one, two = str(uuid.uuid4()), str(uuid.uuid4())
    for method, path in (
        ("GET", f"/v1/datasets/{one}/sync"), ("PUT", f"/v1/datasets/{one}/sync"), ("GET", f"/v1/datasets/{one}/sync/runs"),
        ("POST", f"/v1/datasets/{one}/sync/run"), ("POST", f"/v1/datasets/{one}/sync/pause"), ("POST", f"/v1/datasets/{one}/sync/resume"),
        ("GET", f"/v1/data-sources/{two}/storage-consent"), ("PUT", f"/v1/data-sources/{two}/storage-consent"),
    ):  # fmt: skip
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("DELETE", f"/v1/datasets/{one}/sync"), ("POST", f"/v1/datasets/{one}/sync"), ("GET", f"/v1/datasets/{one}/sync/run"),
        ("POST", f"/v1/datasets/{one}/sync/other"), ("POST", f"/v1/data-sources/{two}/storage-consent"), ("DELETE", f"/v1/data-sources/{two}/storage-consent"),
    ):  # fmt: skip
        assert _route(method, path, b"").operation is not None, (method, path)
    assert "sync" in {a.action for a in ACTION_CATALOG if a.resource_type == "dataset"}


def test_tenant_view_and_launcher_wiring() -> None:
    from fastapi import FastAPI

    from agent_platform_api.launcher_extras import _start_sync_worker

    events: list[tuple[Any, ...]] = []
    _start_sync_worker(FastAPI(), "postgresql://x/y", lambda *a, **k: events.append(a), str)
    assert events == [("dataset_sync", "init", "disabled")]
