from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from threading import Barrier, Event
from urllib.parse import urlparse
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi import FastAPI
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_access_http import access_request, bearer
from tools.isolated_test_database import OwnedTestDatabase, isolated_test_database

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.errors import LastAdministratorError
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.api import router as identity_router
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.organization.api import router as organization_router
from agent_platform_api.organization.domain import OrganizationStatus
from agent_platform_api.organization.errors import OrganizationHierarchyError
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.fact_migrations import FactOutboxMigrationRunner
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import (
    MIGRATION_ROOT,
    MigrationRunner,
    OrganizationMigrationRunner,
)
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.persistence.security_maintenance_repository import (
    PostgresSecurityMaintenanceRepository,
)
from agent_platform_api.security_maintenance.domain import (
    HumanProfile,
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    MaintenanceValidationError,
    OrganizationMetadata,
    ProfileRecord,
    UnitMetadata,
)

DSN = os.environ.get("SECURITY_MAINTENANCE_TEST_DATABASE_URL")
ISSUER = "https://maintenance.example.test"
CONTAINER = "abp-security-maintenance-20261010"
MIGRATION = "0065_human_profile_metadata_revision"


def validated_maintenance_test_dsn(dsn: str) -> str:
    failure = "maintenance tests require their own disposable database"
    try:
        target = urlparse(dsn)
        if (
            target.scheme not in ("postgres", "postgresql")
            or target.query
            or target.fragment
            or target.password is not None
            or (target.hostname, target.port, target.path, target.username)
            != ("127.0.0.1", 55438, "/security_maintenance_test", "security_maintenance_test")
            or any(name.upper().startswith("PG") and value for name, value in os.environ.items())
        ):
            raise ValueError(failure)
        values = conninfo_to_dict(dsn)
        if values != {
            "host": "127.0.0.1",
            "port": "55438",
            "dbname": "security_maintenance_test",
            "user": "security_maintenance_test",
        }:
            raise ValueError(failure)
        return make_conninfo("", **values, hostaddr="127.0.0.1")
    except (ValueError, psycopg.Error):
        raise ValueError(failure) from None


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://security_maintenance_test@127.0.0.1:55433/security_maintenance_test",
        "postgresql://security_maintenance_test@127.0.0.1:55434/security_maintenance_test",
        "postgresql://security_maintenance_test@localhost:55438/security_maintenance_test",
        "postgresql://security_maintenance_test@127.0.0.1:55438/security_directory_test",
        "postgresql://security_maintenance_test@127.0.0.1:55438/security_maintenance_test?host=other",
        "postgresql://postgres@127.0.0.1:55438/security_maintenance_test",
    ],
)
def test_maintenance_database_target_is_separate(dsn: str) -> None:
    with pytest.raises(ValueError):
        validated_maintenance_test_dsn(dsn)


@contextmanager
def _disposable_database(
    base: str, owned: OwnedTestDatabase | None = None,
) -> Iterator[str]:
    if owned is not None:
        owned.validate(base)
    name = "security_maintenance_case_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as admin:
        expected_user = (
            conninfo_to_dict(base)["user"] if owned is not None else "security_maintenance_test"
        )
        assert admin.execute("SELECT current_database(), current_user").fetchone() == (
            "security_maintenance_test", expected_user,
        )
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield make_conninfo(base, dbname=name)
    finally:
        # Only the random database created in this context is removed.
        with psycopg.connect(base, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture
def maintenance_target() -> Iterator[OwnedTestDatabase | None]:
    with isolated_test_database("security_maintenance_test", DSN) as target:
        yield target


@pytest.fixture
def base_database(maintenance_target: OwnedTestDatabase | None) -> Iterator[str]:
    if maintenance_target is not None:
        base = maintenance_target.dsn
    else:
        if DSN is None:
            pytest.skip("dedicated maintenance database required")
        base = validated_maintenance_test_dsn(DSN)
    with _disposable_database(base, maintenance_target) as dsn:
        for runner in (
            MigrationRunner(dsn),
            OrganizationMigrationRunner(dsn),
            RoleMigrationRunner(dsn),
            AccessMigrationRunner(dsn),
            FactOutboxMigrationRunner(dsn),
        ):
            runner.up()
        yield dsn


def _migrate(dsn: str, direction: str = "up") -> None:
    assert direction in ("up", "down")
    with psycopg.connect(dsn) as connection:
        connection.execute((MIGRATION_ROOT / f"{MIGRATION}.{direction}.sql").read_text())


@pytest.fixture
def database(base_database: str) -> str:
    _migrate(base_database)
    return base_database


@dataclass
class Fixture:
    dsn: str
    source: PostgresSecurityMaintenanceRepository
    identity: IdentityService
    organization: OrganizationService
    admin_id: UUID
    human_id: UUID


def _fixture(dsn: str) -> Fixture:
    identity = IdentityService(PostgresIdentityRepository(dsn))
    provider = identity.register_identity_provider(name="Synthetic", issuer=ISSUER)
    admin, human = identity.create_platform_user(), identity.create_platform_user()
    identity.bind_identity(platform_user_id=admin.id, issuer=provider.issuer, subject="admin")
    identity.bind_identity(platform_user_id=human.id, issuer=provider.issuer, subject="human")
    PostgresAccessRepository(dsn).bootstrap(admin.id, trusted_issuer=ISSUER, environment="TEST")
    return Fixture(
        dsn,
        PostgresSecurityMaintenanceRepository(dsn),
        identity,
        OrganizationService(PostgresOrganizationRepository(dsn)),
        admin.id,
        human.id,
    )


@pytest.fixture
def fixture(database: str) -> Fixture:
    return _fixture(database)


def _profile(alias: str = "SyntheticAlias") -> HumanProfile:
    return HumanProfile("Synthetic Person", alias, "+15550123456", "person@example.test")


def _snapshot(dsn: str) -> dict[str, object]:
    tables = (
        "platform_identity.platform_users",
        "platform_identity.identity_bindings",
        "platform_identity.human_profiles",
        "platform_organization.organizations",
        "platform_organization.organization_units",
        "platform_security_maintenance.revision_history",
        "platform_fact.outbox",
        "platform_access.state",
        "platform_access.outbox",
    )
    with psycopg.connect(dsn) as connection:
        return {
            table: connection.execute(
                sql.SQL(
                    "SELECT to_jsonb(record) FROM {} record ORDER BY to_jsonb(record)::text"
                ).format(sql.Identifier(*table.split(".")))
            ).fetchall()
            for table in tables
        }


def _schema(dsn: str) -> object:
    with psycopg.connect(dsn) as connection:
        return (
            connection.execute(
                "SELECT table_schema,table_name,column_name,data_type,column_default "
                "FROM information_schema.columns WHERE table_schema LIKE 'platform_%' "
                "ORDER BY table_schema,table_name,ordinal_position"
            ).fetchall(),
            connection.execute(
                "SELECT n.nspname,c.relname,t.tgname,pg_get_triggerdef(t.oid) "
                "FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid "
                "JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname LIKE 'platform_%' ORDER BY 1,2,3"
            ).fetchall(),
            connection.execute(
                "SELECT n.nspname,c.conname,pg_get_constraintdef(c.oid) "
                "FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace "
                "WHERE n.nspname LIKE 'platform_%' ORDER BY 1,2,3"
            ).fetchall(),
        )


@pytest.mark.integration
def test_upgrade_preserves_legacy_rows_without_backfill_and_empty_down_up(
    base_database: str,
) -> None:
    f = _fixture(base_database)
    org = f.organization.create_organization(name="Before upgrade", code="before")
    unit = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Before unit",
        code="before",
        sort_order=4,
    )
    with psycopg.connect(f.dsn) as connection:
        old_events = connection.execute(
            "SELECT * FROM platform_fact.outbox ORDER BY sequence"
        ).fetchall()
    _migrate(f.dsn)
    assert f.source.get_organization(org.id).record == org  # type: ignore[union-attr]
    assert f.source.get_unit(unit.id).record == unit  # type: ignore[union-attr]
    assert f.source.get_profile(f.human_id).profile is None
    assert f.source.get_profile(f.human_id).revision == 0
    with psycopg.connect(f.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_security_maintenance.revision_history"
        ).fetchone() == (0,)
        assert (
            connection.execute("SELECT * FROM platform_fact.outbox ORDER BY sequence").fetchall()
            == old_events
        )
    _migrate(f.dsn, "down")
    _migrate(f.dsn)
    first = _snapshot(f.dsn)
    _migrate(f.dsn)
    assert _snapshot(f.dsn) == first


@pytest.mark.integration
def test_profile_receipts_privacy_enabled_human_and_exact_alias(fixture: Fixture) -> None:
    f, trace = fixture, uuid4()
    legacy_user = f.identity.get_platform_user(f.human_id)
    with event_context(actor_id=f.admin_id, actor_kind="human", trace_id=trace):
        first = f.source.put_profile(f.human_id, 0, _profile())
        second = f.source.put_profile(f.human_id, 1, replace(_profile(), name="Changed name"))
    assert first.revision == 1 and second.revision == 2
    assert second == f.source.get_profile(f.human_id)
    assert f.identity.get_platform_user(f.human_id) == legacy_user
    with psycopg.connect(f.dsn) as connection:
        history = connection.execute(
            "SELECT revision,changed_fields,actor_id,actor_kind,trace_id,transaction_id "
            "FROM platform_security_maintenance.revision_history "
            "WHERE aggregate_id=%s ORDER BY revision",
            (f.human_id,),
        ).fetchall()
        events = connection.execute(
            "SELECT facts,actor_id,trace_id,transaction_id FROM platform_fact.outbox "
            "WHERE aggregate_type='human_profile' ORDER BY sequence"
        ).fetchall()
    assert [row[0] for row in history] == [1, 2]
    assert history[1][1] == ["name"]
    for row, event in zip(history, events, strict=True):
        assert row[2:5] == (f.admin_id, "human", trace)
        assert event[1:] == (f.admin_id, trace, row[5])
        assert set(event[0]) == {"platform_user_id", "revision", "changed_fields"}
    safe = json.dumps((history, events), default=str)
    for private in (
        "Synthetic Person",
        "Changed name",
        "SyntheticAlias",
        "+15550123456",
        "person@example.test",
    ):
        assert private not in safe
    other = f.identity.create_platform_user()
    f.source.put_profile(other.id, 0, _profile("syntheticalias"))  # Case-sensitive alias.
    third = f.identity.create_platform_user()
    before = _snapshot(f.dsn)
    with pytest.raises(MaintenanceConflictError, match="metadata conflict"):
        f.source.put_profile(third.id, 0, _profile())
    assert _snapshot(f.dsn) == before
    f.identity.set_platform_user_status(f.human_id, LifecycleStatus.DISABLED)
    assert f.source.get_profile(f.human_id) == second
    with pytest.raises(MaintenanceConflictError):
        f.source.put_profile(f.human_id, 2, _profile())
    machine = f.identity.create_service_identity(name="Synthetic machine")
    for missing in (machine.id, uuid4()):
        with pytest.raises(MaintenanceNotFoundError):
            f.source.get_profile(missing)
        with pytest.raises(MaintenanceNotFoundError):
            f.source.put_profile(missing, 0, _profile())


@pytest.mark.integration
def test_invalid_profile_rejected_without_domain_history_or_outbox_changes(
    fixture: Fixture,
) -> None:
    f = fixture
    before = _snapshot(f.dsn)
    invalid = (
        replace(_profile(), name="\x00name"),
        replace(_profile(), username="alias\x7f"),
        replace(_profile(), email="a\x00@example.test"),
        replace(_profile(), email="a\x7f@example.test"),
        replace(_profile(), phone="１２３４５６７"),
        replace(_profile(), email="a@b..test"),
        replace(_profile(), name="x" * 129),
        replace(_profile(), phone="123456"),
    )
    for value in invalid:
        with pytest.raises(MaintenanceValidationError):
            f.source.put_profile(f.human_id, 0, value)
        assert _snapshot(f.dsn) == before


@pytest.mark.integration
def test_database_profile_checks_preserve_valid_labels_and_reject_control_bytes(
    fixture: Fixture,
) -> None:
    f = fixture
    original = replace(_profile("dev"), name="Liv")
    first = f.source.put_profile(f.human_id, 0, original)
    assert first.profile == original
    before = _snapshot(f.dsn)
    for column, value in (
        ("name", "Liv\x7f"),
        ("username", "dev\x01"),
        ("email", "a\x7f@example.test"),
        ("email", "a\x01@example.test"),
        ("phone", "１２３４５６７"),
    ):
        with pytest.raises(psycopg.errors.CheckViolation):
            with psycopg.connect(f.dsn) as connection:
                connection.execute(
                    sql.SQL(
                        "UPDATE platform_identity.human_profiles "
                        "SET {}=%s WHERE platform_user_id=%s"
                    ).format(sql.Identifier(column)),
                    (value, f.human_id),
                )
        assert _snapshot(f.dsn) == before


@pytest.mark.integration
def test_concurrent_cas_has_one_winner_for_create_and_all_update_kinds(fixture: Fixture) -> None:
    f = fixture
    org = f.organization.create_organization(name="Original", code="original")
    unit = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Original",
        code="original",
        sort_order=0,
    )
    for kind in ("profile-create", "profile-update", "organization", "unit"):
        barrier = Barrier(2)

        def write(index: int, operation: str = kind, gate: Barrier = barrier) -> int:
            gate.wait(timeout=5)
            try:
                record: ProfileRecord | OrganizationMetadata | UnitMetadata
                if operation.startswith("profile"):
                    record = f.source.put_profile(
                        f.human_id,
                        0 if operation == "profile-create" else 1,
                        replace(_profile(), name=f"Winner {index}"),
                    )
                elif operation == "organization":
                    record = f.source.put_organization(org.id, 1, f"Winner {index}", "original")
                else:
                    record = f.source.put_unit(unit.id, 1, f"Winner {index}", "original", index)
                return record.revision
            except MaintenanceConflictError:
                return 0

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(write, index) for index in (1, 2)]
            assert sorted(future.result(timeout=10) for future in futures) == [
                0,
                1 if kind == "profile-create" else 2,
            ]


@pytest.mark.integration
def test_every_legacy_write_advances_revision_and_invalidates_metadata_drafts(
    fixture: Fixture,
) -> None:
    f = fixture
    org = f.organization.create_organization(name="Parent", code="parent")
    root = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Root",
        code="root",
        sort_order=0,
    )
    leaf = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Leaf",
        code="leaf",
        sort_order=0,
    )
    f.organization.set_organization_status(org.id, OrganizationStatus.DISABLED)
    with pytest.raises(MaintenanceConflictError):
        f.source.put_organization(org.id, 1, "Stale", "parent")
    f.organization.set_organization_status(org.id, OrganizationStatus.ENABLED)
    f.organization.set_organization_unit_status(leaf.id, OrganizationStatus.DISABLED)
    with pytest.raises(MaintenanceConflictError):
        f.source.put_unit(leaf.id, 1, "Stale", "leaf", 0)
    f.organization.set_organization_unit_status(leaf.id, OrganizationStatus.ENABLED)
    f.organization.move_organization_unit(leaf.id, root.id)
    with pytest.raises(MaintenanceConflictError):
        f.source.put_unit(leaf.id, 3, "Stale", "leaf", 0)
    actual = f.source.get_unit(leaf.id)
    assert actual is not None and actual.revision == 4 and actual.record.parent_id == root.id
    # Old whole-row repositories remain compatible, including same-value UPDATEs.
    old = PostgresOrganizationRepository(f.dsn)
    old.update_unit(replace(actual.record, name="Legacy name", code="legacy", sort_order=9))
    old.update_organization(org)
    with platform_connection(f.dsn) as connection:
        connection.execute(
            "UPDATE platform_organization.organization_units SET name=name WHERE id=%s", (leaf.id,)
        )
        connection.execute(
            "UPDATE platform_organization.organization_units "
            "SET updated_at=clock_timestamp() WHERE id=%s",
            (leaf.id,),
        )
    actual = f.source.get_unit(leaf.id)
    assert actual is not None and actual.revision == 7
    with psycopg.connect(f.dsn) as connection:
        revisions = connection.execute(
            "SELECT revision,changed_fields,transaction_id "
            "FROM platform_security_maintenance.revision_history "
            "WHERE aggregate_type='organization_unit' AND aggregate_id=%s ORDER BY revision",
            (leaf.id,),
        ).fetchall()
        events = connection.execute(
            "SELECT transaction_id FROM platform_fact.outbox "
            "WHERE aggregate_type='organization_unit' "
            "AND aggregate_id=%s ORDER BY sequence",
            (leaf.id,),
        ).fetchall()
    assert [row[0] for row in revisions] == list(range(1, 8))
    assert revisions[4][1] == ["code", "name", "sort_order"]
    assert revisions[-2][1] == revisions[-1][1] == []
    assert revisions[-2][2] == revisions[-1][2]
    assert [row[2] for row in revisions] == [row[0] for row in events]
    f.organization.delete_organization_unit(leaf.id)
    assert f.source.get_unit(leaf.id) is None
    with psycopg.connect(f.dsn) as connection:
        assert connection.execute(
            "SELECT revision,operation FROM platform_security_maintenance.revision_history "
            "WHERE aggregate_type='organization_unit' AND aggregate_id=%s "
            "ORDER BY revision DESC LIMIT 1",
            (leaf.id,),
        ).fetchone() == (8, "delete")


@pytest.mark.integration
def test_guards_constraints_and_failed_history_roll_back_the_whole_transaction(
    fixture: Fixture,
) -> None:
    f = fixture
    org = f.organization.create_organization(name="Parent", code="parent")
    other = f.organization.create_organization(name="Other", code="other")
    root = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Root",
        code="root",
        sort_order=0,
    )
    child = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=root.id,
        name="Child",
        code="child",
        sort_order=0,
    )
    f.source.put_profile(f.human_id, 0, _profile())
    before = _snapshot(f.dsn)
    for value in (None, 0, 2, 999999999):
        with pytest.raises(psycopg.Error):
            with psycopg.connect(f.dsn) as connection:
                connection.execute(
                    "UPDATE platform_organization.organizations SET revision=%s WHERE id=%s",
                    (value, org.id),
                )
        assert _snapshot(f.dsn) == before
    with pytest.raises(MaintenanceConflictError):
        f.source.put_organization(org.id, 1, "Duplicate", other.code)
    with pytest.raises(OrganizationHierarchyError):
        f.organization.move_organization_unit(root.id, child.id)
    with pytest.raises(RuntimeError, match="synthetic rollback"):
        with platform_connection(f.dsn):
            f.source.put_profile(f.human_id, 1, replace(_profile(), name="Rollback"))
            f.source.put_organization(org.id, 1, "Rollback", "parent")
            raise RuntimeError("synthetic rollback")
    assert _snapshot(f.dsn) == before
    with pytest.raises(LastAdministratorError):
        f.identity.set_platform_user_status(f.admin_id, LifecycleStatus.DISABLED)
    assert _snapshot(f.dsn) == before
    with psycopg.connect(f.dsn) as connection:
        connection.execute("""CREATE FUNCTION public.synthetic_reject_history() RETURNS trigger
            LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic history failure'; END; $$""")
        connection.execute("""CREATE TRIGGER synthetic_reject_history BEFORE INSERT
            ON platform_security_maintenance.revision_history FOR EACH ROW
            EXECUTE FUNCTION public.synthetic_reject_history()""")
    try:
        with pytest.raises(psycopg.Error, match="synthetic history failure"):
            f.source.put_profile(f.human_id, 1, replace(_profile(), name="Failed history"))
        assert _snapshot(f.dsn) == before
    finally:
        with psycopg.connect(f.dsn) as connection:
            connection.execute(
                "DROP TRIGGER synthetic_reject_history "
                "ON platform_security_maintenance.revision_history"
            )
            connection.execute("DROP FUNCTION public.synthetic_reject_history()")


@pytest.mark.integration
def test_history_is_immutable_source_bound_and_old_outbox_replay_does_not_overwrite_it(
    fixture: Fixture,
) -> None:
    f = fixture
    f.source.put_profile(f.human_id, 0, _profile())
    org = f.organization.create_organization(name="Parent", code="parent")
    before = _snapshot(f.dsn)
    for statement in (
        "UPDATE platform_security_maintenance.revision_history SET revision=revision",
        "DELETE FROM platform_security_maintenance.revision_history",
        "TRUNCATE platform_security_maintenance.revision_history",
        "TRUNCATE platform_identity.human_profiles",
        "INSERT INTO platform_security_maintenance.revision_history "
        "(aggregate_type,aggregate_id,revision,operation,changed_fields,"
        "actor_kind,trace_id,transaction_id) "
        "VALUES ('human_profile',gen_random_uuid(),1,'insert',ARRAY['name'],"
        "'unattributed',gen_random_uuid(),txid_current()::text)",
    ):
        with pytest.raises(psycopg.Error):
            with psycopg.connect(f.dsn) as connection:
                connection.execute(statement)
        assert _snapshot(f.dsn) == before
    FactOutboxMigrationRunner(f.dsn).up()
    assert f.source.put_organization(org.id, 1, "After replay", "parent").revision == 2
    assert f.source.put_profile(f.human_id, 1, _profile()).revision == 2
    with psycopg.connect(f.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_security_maintenance.revision_history"
        ).fetchone() == (4,)
        assert connection.execute(
            "SELECT count(*) FROM platform_fact.outbox WHERE aggregate_type='human_profile'"
        ).fetchone() == (2,)


@pytest.mark.integration
def test_restrictive_down_retains_data_and_late_unknown_dependencies(database: str) -> None:
    before_data = _snapshot(database)
    for statement, cleanup in (
        (
            "CREATE TABLE public.synthetic_history_dependency(id uuid "
            "REFERENCES platform_security_maintenance.revision_history(id))",
            "DROP TABLE public.synthetic_history_dependency",
        ),
        (
            "CREATE VIEW public.synthetic_revision_dependency "
            "AS SELECT revision FROM platform_organization.organizations",
            "DROP VIEW public.synthetic_revision_dependency",
        ),
    ):
        with psycopg.connect(database) as connection:
            connection.execute(statement)
        before_schema = _schema(database)
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            _migrate(database, "down")
        assert _schema(database) == before_schema
        assert _snapshot(database) == before_data
        with psycopg.connect(database) as connection:
            connection.execute(cleanup)
    f = _fixture(database)
    org = f.organization.create_organization(name="Guard survived", code="guard-survived")
    assert (
        f.source.put_organization(org.id, 1, "Guard survived twice", "guard-survived").revision == 2
    )
    retained = _snapshot(database)
    with pytest.raises(
        psycopg.errors.CheckViolation, match="retained security maintenance history"
    ):
        _migrate(database, "down")
    assert _snapshot(database) == retained


@pytest.mark.integration
def test_down_rejects_inflight_cross_source_writer_without_waiting_or_erasing(
    base_database: str,
) -> None:
    f = _fixture(base_database)
    org = f.organization.create_organization(name="Before upgrade", code="before")
    _migrate(f.dsn)
    original_schema = _schema(f.dsn)
    with platform_connection(f.dsn), ThreadPoolExecutor(max_workers=1) as pool:
        # This source order would deadlock with a downgrade waiting profile -> org.
        f.source.put_organization(org.id, 1, "Committed writer", "before")
        down = pool.submit(_migrate, f.dsn, "down")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            down.result(timeout=5)
        assert _schema(f.dsn) == original_schema
        f.source.put_profile(f.human_id, 0, _profile())
    committed = _snapshot(f.dsn)
    assert f.source.get_profile(f.human_id).revision == 1
    with pytest.raises(
        psycopg.errors.CheckViolation, match="retained security maintenance history"
    ):
        _migrate(f.dsn, "down")
    assert _schema(f.dsn) == original_schema
    assert _snapshot(f.dsn) == committed


@pytest.mark.integration
def test_existing_http_lifecycle_and_move_keep_dtos_and_invalidate_new_cas(
    fixture: Fixture,
) -> None:
    f = fixture

    class Verifier:
        def verify(self, token: str) -> AuthenticatedExternalIdentity:
            if token != "synthetic-admin":
                raise AuthenticationError()
            return AuthenticatedExternalIdentity(ISSUER, "admin")

    access = AccessApplication(
        PostgresAccessRepository(f.dsn),
        PostgresPrincipalDirectory(f.dsn),
        Verifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
        environment="TEST",
    )
    app = FastAPI()
    app.state.identity_service, app.state.organization_service = f.identity, f.organization
    app.include_router(identity_router)
    app.include_router(organization_router)
    app.add_middleware(AccessMiddleware, access=access)
    org = f.organization.create_organization(name="Parent", code="parent")
    root = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Root",
        code="root",
        sort_order=0,
    )
    leaf = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Leaf",
        code="leaf",
        sort_order=0,
    )
    for path, body in (
        (f"/v1/organizations/{org.id}", {"status": "disabled"}),
        (f"/v1/organizations/{org.id}", {"status": "enabled"}),
        (f"/v1/organization-units/{leaf.id}/lifecycle", {"status": "disabled"}),
        (f"/v1/organization-units/{leaf.id}/lifecycle", {"status": "enabled"}),
        (f"/v1/organization-units/{leaf.id}/parent", {"parent_id": str(root.id)}),
    ):
        status, payload = access_request(app, "PATCH", path, body, bearer("synthetic-admin"))
        assert status == 200 and isinstance(payload, dict) and "revision" not in payload
    assert f.source.get_organization(org.id).revision == 3  # type: ignore[union-attr]
    assert f.source.get_unit(leaf.id).revision == 4  # type: ignore[union-attr]
    with pytest.raises(MaintenanceConflictError):
        f.source.put_organization(org.id, 1, "Stale", "parent")
    with pytest.raises(MaintenanceConflictError):
        f.source.put_unit(leaf.id, 1, "Stale", "leaf", 0)
    assert (
        access_request(
            app,
            "PATCH",
            f"/v1/platform-users/{f.admin_id}",
            {"status": "disabled"},
            bearer("synthetic-admin"),
        )[0]
        == 409
    )
    assert f.identity.get_platform_user(f.admin_id).status is LifecycleStatus.ENABLED


@pytest.mark.integration
def test_full_backup_restore_preserves_profiles_revisions_deleted_history_and_guards(
    fixture: Fixture,
    maintenance_target: OwnedTestDatabase | None,
) -> None:
    f = fixture
    f.source.put_profile(f.human_id, 0, _profile())
    f.source.put_profile(f.human_id, 1, replace(_profile(), email=None))
    org = f.organization.create_organization(name="Backup", code="backup")
    f.source.put_organization(org.id, 1, "Backup renamed", "backup")
    f.organization.set_organization_status(org.id, OrganizationStatus.DISABLED)
    f.organization.set_organization_status(org.id, OrganizationStatus.ENABLED)
    leaf = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Deleted",
        code="deleted",
        sort_order=0,
    )
    f.organization.delete_organization_unit(leaf.id)
    before = _snapshot(f.dsn)
    source_name = conninfo_to_dict(f.dsn)["dbname"]
    assert isinstance(source_name, str)
    if maintenance_target is not None:
        base = maintenance_target.dsn
        prefix = maintenance_target.docker_exec()
        database_user = conninfo_to_dict(base)["user"]
    else:
        assert DSN is not None
        base = validated_maintenance_test_dsn(DSN)
        prefix = ["docker", "exec", CONTAINER]
        database_user = "security_maintenance_test"
    assert isinstance(database_user, str)
    dump = subprocess.run(
        prefix + [
            "pg_dump",
            "-U",
            database_user,
            "--format=custom",
            "--no-owner",
            "--no-privileges",
            source_name,
        ],
        capture_output=True,
        check=True,
        timeout=60,
    ).stdout
    assert dump.startswith(b"PGDMP")
    with _disposable_database(base, maintenance_target) as restored:
        restore_name = conninfo_to_dict(restored)["dbname"]
        assert isinstance(restore_name, str)
        prefix = (
            maintenance_target.docker_exec(interactive=True) if maintenance_target is not None
            else ["docker", "exec", "-i", CONTAINER]
        )
        subprocess.run(
            prefix + [
                "pg_restore",
                "-U",
                database_user,
                "--no-owner",
                "--no-privileges",
                "--exit-on-error",
                "--dbname",
                restore_name,
            ],
            input=dump,
            capture_output=True,
            check=True,
            timeout=60,
        )
        assert _snapshot(restored) == before
        restored_source = PostgresSecurityMaintenanceRepository(restored)
        assert restored_source.get_profile(f.human_id).revision == 2
        assert restored_source.get_profile(f.admin_id).profile is None
        assert restored_source.get_unit(leaf.id) is None
        with psycopg.connect(restored) as connection:
            previous_sequence = connection.execute(
                "SELECT max(sequence) FROM platform_fact.outbox"
            ).fetchone()
            assert connection.execute(
                "SELECT revision,operation FROM platform_security_maintenance.revision_history "
                "WHERE aggregate_id=%s ORDER BY revision",
                (leaf.id,),
            ).fetchall() == [(1, "insert"), (2, "delete")]
        with pytest.raises(psycopg.Error):
            with psycopg.connect(restored) as connection:
                connection.execute("DELETE FROM platform_security_maintenance.revision_history")
        with pytest.raises(MaintenanceConflictError):
            restored_source.put_organization(org.id, 1, "Stale restore", "backup")
        assert restored_source.put_organization(org.id, 4, "After restore", "backup").revision == 5
        OrganizationService(PostgresOrganizationRepository(restored)).set_organization_status(
            org.id,
            OrganizationStatus.DISABLED,
        )
        assert restored_source.get_organization(org.id).revision == 6  # type: ignore[union-attr]
        with psycopg.connect(restored) as connection:
            sequence = connection.execute(
                "SELECT max(sequence) FROM platform_fact.outbox"
            ).fetchone()
            assert sequence is not None and previous_sequence is not None
            assert sequence[0] > previous_sequence[0]


@pytest.mark.integration
@pytest.mark.parametrize("kind", ["organization", "unit"])
def test_committing_legacy_writer_rejects_blocked_concurrent_metadata_cas(
    fixture: Fixture,
    kind: str,
) -> None:
    f = fixture
    org = f.organization.create_organization(name="Original", code="original")
    root = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Root",
        code="root",
        sort_order=0,
    )
    leaf = f.organization.create_organization_unit(
        organization_id=org.id,
        parent_id=None,
        name="Leaf",
        code="leaf",
        sort_order=0,
    )
    started = Event()

    def cas() -> None:
        started.set()
        if kind == "organization":
            f.source.put_organization(org.id, 1, "Stale draft", "original")
        else:
            f.source.put_unit(leaf.id, 1, "Stale draft", "leaf", 0)

    with ThreadPoolExecutor(max_workers=1) as pool:
        with platform_connection(f.dsn):
            if kind == "organization":
                f.organization.set_organization_status(org.id, OrganizationStatus.DISABLED)
            else:
                f.organization.move_organization_unit(leaf.id, root.id)
            updating = pool.submit(cas)
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                updating.result(timeout=0.15)
        with pytest.raises(MaintenanceConflictError):
            updating.result(timeout=5)
    actual_org, actual_unit = f.source.get_organization(org.id), f.source.get_unit(leaf.id)
    assert actual_org is not None and actual_unit is not None
    if kind == "organization":
        assert actual_org.revision == 2 and actual_org.record.status is OrganizationStatus.DISABLED
        assert actual_org.record.name == "Original"
    else:
        assert actual_unit.revision == 2 and actual_unit.record.parent_id == root.id
        assert actual_unit.record.name == "Leaf"


@pytest.mark.integration
def test_people_organizations_active_primary_first(fixture: Fixture) -> None:
    f = fixture
    org = f.organization.create_organization(name="People Org", code="people-org")
    unit_b = f.organization.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Beta Unit", code="beta", sort_order=0
    )
    unit_a = f.organization.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Alpha Unit", code="alpha", sort_order=1
    )
    f.organization.add_membership(
        platform_user_id=f.human_id,
        organization_unit_id=unit_b.id,
        membership_type="employee",
        is_primary=False,
    )
    f.organization.add_membership(
        platform_user_id=f.human_id,
        organization_unit_id=unit_a.id,
        membership_type="employee",
        is_primary=True,
    )
    stale = f.organization.add_membership(
        platform_user_id=f.admin_id,
        organization_unit_id=unit_a.id,
        membership_type="employee",
        is_primary=True,
    )
    with psycopg.connect(f.dsn) as connection:
        connection.execute(
            "UPDATE platform_organization.organization_memberships "
            "SET status='inactive' WHERE id=%s",
            (stale.id,),
        )
    result = f.source.list_people_organizations((f.human_id, f.admin_id, uuid4()))
    assert set(result) == {f.human_id}
    rows = result[f.human_id]
    assert [(row.unit_name, row.organization_name, row.is_primary) for row in rows] == [
        ("Alpha Unit", "People Org", True),
        ("Beta Unit", "People Org", False),
    ]
    assert f.source.list_people_organizations(()) == {}
