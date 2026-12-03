# ruff: noqa: E501
"""Stage E1a: dataset storage, catalog reads, REST structure parsing, jobs and route mapping."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict
from pydantic import ValidationError
from test_analytics_postgres import ADMIN, with_params

from agent_platform_api.authorization.errors import CrossTenantReferenceError
from agent_platform_api.authorization.tenancy import TenantView, tenant_view
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.datasets import openapi
from agent_platform_api.datasets.domain import DatasetDefinition, DatasetError
from agent_platform_api.datasets.repository import PostgresDatasetRepository
from agent_platform_api.datasets.worker import DatasetWorker, map_pg_type
from agent_platform_api.integrations.configuration import PgBinding
from agent_platform_api.integrations.credentials import CredentialMaterial
from agent_platform_api.integrations.postgres_catalog import PostgresCatalogReader, parse_array_text

ROOT = Path(__file__).resolve().parents[3]
UP = (ROOT / "migrations/platform/0123_datasets.up.sql").read_text()
DOWN = (ROOT / "migrations/platform/0123_datasets.down.sql").read_text()
PREREQUISITES = """
CREATE SCHEMA platform_organization;
CREATE TABLE platform_organization.organizations (id uuid PRIMARY KEY);
CREATE FUNCTION platform_organization.tenant_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id THEN
        RAISE EXCEPTION 'tenant_id is immutable' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE SCHEMA platform_integration;
CREATE TABLE platform_integration.sources (
    id uuid PRIMARY KEY, payload jsonb NOT NULL, tenant_id uuid NOT NULL);
CREATE TABLE platform_integration.bindings (
    id uuid NOT NULL, revision integer NOT NULL,
    source_id uuid NOT NULL REFERENCES platform_integration.sources (id),
    environment text NOT NULL, payload jsonb NOT NULL, PRIMARY KEY (id, revision));
"""
EXTERNAL = """
CREATE TABLE public.orders (id integer PRIMARY KEY, region text, amount numeric(10,2),
    secret text, created_at timestamptz);
COMMENT ON TABLE public.orders IS '订单表';
COMMENT ON COLUMN public.orders.region IS '区域';
INSERT INTO public.orders SELECT i, CASE WHEN i % 2 = 0 THEN 'north' ELSE 'south' END, i * 1.5,
    'token-' || i, now() FROM generate_series(1, 50) i;
CREATE VIEW public.v_orders AS SELECT id, region FROM public.orders;
ANALYZE public.orders;
CREATE SCHEMA platform_hidden; CREATE TABLE platform_hidden.t (a integer);
CREATE SCHEMA keycloak; CREATE TABLE keycloak.t (a integer);
CREATE SCHEMA other; CREATE TABLE other.items (code text);
"""


class Password:
    def __init__(self, value: str) -> None:
        self.value = value

    def resolve(self, credential_id: uuid.UUID, environment: str) -> CredentialMaterial:
        return CredentialMaterial(database_password=self.value)


class Recorder(psycopg.Cursor[Any]):
    statements: list[str] = []

    def execute(self, query: Any, params: Any = None, **kwargs: Any) -> Any:
        Recorder.statements.append(query if isinstance(query, str) else query.as_string())
        return super().execute(query, params, **kwargs)


def recording_connect(**kwargs: Any) -> psycopg.Connection[Any]:
    return psycopg.connect(**kwargs, cursor_factory=Recorder)


def new_database(prefix: str) -> tuple[str, str]:
    assert ADMIN is not None
    name = f"{prefix}_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    return name, with_params(ADMIN, dbname=name)


def drop_database(name: str) -> None:
    assert ADMIN is not None
    with psycopg.connect(ADMIN, autocommit=True) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


@pytest.fixture
def stack() -> Iterator[SimpleNamespace]:
    meta_name, meta = new_database("ds_meta")
    ext_name, ext = new_database("ds_ext")
    try:
        tenant, other_tenant = uuid.uuid4(), uuid.uuid4()
        source, other_source = uuid.uuid4(), uuid.uuid4()
        binding, rest_binding = uuid.uuid4(), uuid.uuid4()
        with psycopg.connect(meta) as c:
            c.execute(PREREQUISITES)
            c.execute(UP)
            for t in (tenant, other_tenant):
                c.execute("INSERT INTO platform_organization.organizations VALUES (%s)", (t,))
            for s, t, kind in (
                (source, tenant, "postgresql"),
                (other_source, other_tenant, "rest"),
            ):
                c.execute(
                    "INSERT INTO platform_integration.sources VALUES (%s,%s,%s)",
                    (s, psycopg.types.json.Jsonb({"kind": kind}), t),
                )
            for b, s, kind in ((binding, source, "postgresql"), (rest_binding, source, "rest")):
                c.execute(
                    "INSERT INTO platform_integration.bindings VALUES (%s,1,%s,'TEST',%s)",
                    (b, s, psycopg.types.json.Jsonb({"kind": kind, "environment": "TEST"})),
                )
        with psycopg.connect(ext) as c:
            c.execute(EXTERNAL)
        info = conninfo_to_dict(ext)
        pg_binding = PgBinding(
            id=binding,
            revision=1,
            source_id=source,
            environment="TEST",
            host="127.0.0.1",
            port=int(str(info["port"])),
            database=str(info["dbname"]),
            username=str(info["user"]),
            credential_ref=uuid.uuid4(),
            approved_addresses=("127.0.0.1",),
            schema_name="public",
            table_name="orders",
            columns=("id",),
        )
        yield SimpleNamespace(
            meta=meta,
            ext=ext,
            tenant=tenant,
            other_tenant=other_tenant,
            source=source,
            other_source=other_source,
            binding=binding,
            rest_binding=rest_binding,
            pg_binding=pg_binding,
            password=str(info.get("password", "")),
            repository=PostgresDatasetRepository(meta),
            actor=uuid.uuid4(),
        )
    finally:
        drop_database(meta_name)
        drop_database(ext_name)


def reader(stack: SimpleNamespace, connect: Any = None) -> PostgresCatalogReader:
    return PostgresCatalogReader(stack.pg_binding, Password(stack.password), connect)


def create_dataset(
    stack: SimpleNamespace, kind: str = "postgresql_relation", tenant: uuid.UUID | None = None
) -> Any:
    view = TenantView(allowed=frozenset({tenant or stack.tenant}), selected=tenant or stack.tenant)
    with tenant_view(view):
        return stack.repository.create(
            name="订单",
            description="",
            source_id=stack.source,
            binding_id=stack.binding if kind == "postgresql_relation" else stack.rest_binding,
            binding_revision=1,
            kind=kind,
            locator={"schema": "public", "relation": "orders"}
            if kind == "postgresql_relation"
            else {"method": "GET", "path": "/orders"},
            actor=stack.actor,
        )


FIELDS = [
    {"source_name": "id", "label": "编号", "type": "integer"},
    {"source_name": "region", "label": "区域", "type": "text"},
]


# -- migration ----------------------------------------------------------------------------------
def test_migration_up_down_up_guards_tenant_and_confirmed_revisions(stack: SimpleNamespace) -> None:
    dataset = create_dataset(stack)
    with psycopg.connect(stack.meta) as c:
        with pytest.raises(psycopg.Error):
            c.execute("UPDATE platform_dataset.datasets SET tenant_id = %s", (stack.other_tenant,))
    stack.repository.save_draft(
        dataset.id, 0, DatasetDefinition.model_validate({"fields": FIELDS}), stack.actor
    )
    stack.repository.confirm(dataset.id, 1)
    for statement in (
        "UPDATE platform_dataset.dataset_revisions SET definition = '{}'::jsonb",
        "DELETE FROM platform_dataset.dataset_revisions",
    ):
        with psycopg.connect(stack.meta) as c, pytest.raises(psycopg.Error):
            c.execute(statement)
    with psycopg.connect(stack.meta) as c, pytest.raises(psycopg.Error):
        c.execute(DOWN)  # retained rows block the down
    with psycopg.connect(stack.meta) as c:
        c.execute("DELETE FROM platform_dataset.structure_snapshots")
        c.execute(
            "ALTER TABLE platform_dataset.dataset_revisions DISABLE TRIGGER confirmed_immutable"
        )
        c.execute("DELETE FROM platform_dataset.dataset_revisions")
        c.execute("DELETE FROM platform_dataset.datasets")
        c.execute(DOWN)
        assert c.execute("SELECT to_regnamespace('platform_dataset')").fetchone() == (None,)
        c.execute(UP)
        assert (
            c.execute("SELECT to_regclass('platform_dataset.dataset_jobs')").fetchone() is not None
        )


# -- definition ---------------------------------------------------------------------------------
def test_definition_validation_and_default_classification() -> None:
    definition = DatasetDefinition.model_validate({"fields": FIELDS})
    assert {f.classification for f in definition.fields} == {"Public"} and all(
        f.role == "none" and not f.row_permission for f in definition.fields
    )
    bad = [
        {"fields": []},
        {"fields": [FIELDS[0], FIELDS[0]]},
        {"fields": FIELDS, "primary_key": ["missing"]},
        {"fields": FIELDS, "time_field": "region"},
        {"fields": FIELDS, "grain": "day"},
        {"fields": [{**FIELDS[0], "enum_values": ["a"]}]},
        {"fields": [{**FIELDS[0], "classification": "Secret"}]},
        {"fields": [{**FIELDS[0], "extra": 1}]},
        {"fields": FIELDS, "rest": {"list_path": "a b"}},
        {"fields": [{**FIELDS[0], "label": ""}]},
    ]
    for payload in bad:
        with pytest.raises(ValidationError):
            DatasetDefinition.model_validate(payload)
    good = DatasetDefinition.model_validate(
        {
            "fields": [FIELDS[0], {"source_name": "d", "label": "日", "type": "date"}],
            "primary_key": ["id"],
            "time_field": "d",
            "grain": "day",
            "time_semantics": "event",
        }
    )
    assert good.time_field == "d"


# -- tenants ------------------------------------------------------------------------------------
def test_tenant_isolation_cross_tenant_source_and_list_filter(stack: SimpleNamespace) -> None:
    mine = create_dataset(stack)
    assert mine.tenant_id == stack.tenant
    with tenant_view(
        TenantView(allowed=frozenset({stack.other_tenant}), selected=stack.other_tenant)
    ):
        with pytest.raises(CrossTenantReferenceError):
            stack.repository.create(
                name="x",
                description="",
                source_id=stack.source,
                binding_id=stack.binding,
                binding_revision=1,
                kind="postgresql_relation",
                locator={"schema": "public", "relation": "o"},
                actor=stack.actor,
            )
        assert stack.repository.list_all() == ()
    with tenant_view(TenantView(allowed=frozenset({stack.tenant}), selected=stack.tenant)):
        assert [d.id for d in stack.repository.list_all()] == [mine.id]
    with tenant_view(TenantView(allowed=None)):
        assert [d.id for d in stack.repository.list_all()] == [mine.id]
    with pytest.raises(DatasetError, match="binding_kind_mismatch"):
        with tenant_view(TenantView(allowed=frozenset({stack.tenant}), selected=stack.tenant)):
            stack.repository.create(
                name="x",
                description="",
                source_id=stack.source,
                binding_id=stack.rest_binding,
                binding_revision=1,
                kind="postgresql_relation",
                locator={"schema": "public", "relation": "o"},
                actor=stack.actor,
            )


def test_tenant_resolver_maps_datasets_to_their_tenant(stack: SimpleNamespace) -> None:
    from agent_platform_api.persistence.tenant_resolver import _BY_ID

    dataset = create_dataset(stack)
    with psycopg.connect(stack.meta) as c:
        assert c.execute(_BY_ID["dataset"], (dataset.id,)).fetchone() == (stack.tenant,)


# -- drafts -------------------------------------------------------------------------------------
def test_draft_confirm_and_expected_revision_conflicts(stack: SimpleNamespace) -> None:
    dataset = create_dataset(stack)
    definition = DatasetDefinition.model_validate({"fields": FIELDS})
    with pytest.raises(DatasetError, match="revision_conflict"):
        stack.repository.save_draft(dataset.id, 3, definition, stack.actor)
    first = stack.repository.save_draft(dataset.id, 0, definition, stack.actor)
    assert (first.revision, first.state) == (1, "draft")
    edited = DatasetDefinition.model_validate(
        {"fields": [*FIELDS, {"source_name": "n", "label": "n", "type": "text"}]}
    )
    assert stack.repository.save_draft(dataset.id, 1, edited, stack.actor).revision == 1
    with pytest.raises(DatasetError, match="revision_conflict"):
        stack.repository.confirm(dataset.id, 2)
    confirmed = stack.repository.confirm(dataset.id, 1)
    assert confirmed.state == "confirmed" and stack.repository.get(dataset.id).current_revision == 1
    with pytest.raises(DatasetError, match="no_draft_to_confirm"):
        stack.repository.confirm(dataset.id, 1)
    with pytest.raises(DatasetError, match="revision_conflict"):
        stack.repository.save_draft(dataset.id, 0, definition, stack.actor)
    second = stack.repository.save_draft(dataset.id, 1, definition, stack.actor)
    assert (second.revision, second.state) == (2, "draft")
    assert [r.state for r in stack.repository.revisions(dataset.id)] == ["confirmed", "draft"]
    assert len(stack.repository.revision(dataset.id, 1).definition.fields) == 3
    with pytest.raises(DatasetError, match="revision_not_found"):
        stack.repository.revision(dataset.id, 9)


# -- catalog ------------------------------------------------------------------------------------
def test_list_relations_excludes_protected_schemas(stack: SimpleNamespace) -> None:
    relations = {(r["schema"], r["name"]): r for r in reader(stack).list_relations()}
    assert (
        ("public", "orders") in relations
        and ("public", "v_orders") in relations
        and ("other", "items") in relations
    )
    assert (
        relations[("public", "orders")]["comment"] == "订单表"
        and relations[("public", "v_orders")]["kind"] == "view"
    )
    assert not any(
        schema.startswith(("pg_", "platform_")) or schema in ("information_schema", "keycloak")
        for schema, _ in relations
    )


def test_read_structure_returns_comments_key_rows_and_stats_only_for_public_columns(
    stack: SimpleNamespace,
) -> None:
    Recorder.statements.clear()
    structure = reader(stack, recording_connect).read_structure(
        "public", "orders", withheld_columns=["secret"]
    )
    columns = {c["name"]: c for c in structure["columns"]}
    assert (
        structure["comment"] == "订单表"
        and structure["primary_key"] == ["id"]
        and structure["estimated_rows"] == 50
    )
    assert columns["region"]["comment"] == "区域" and columns["amount"]["type"] == "numeric(10,2)"
    assert set(columns["region"]["stats"]["common_values"]) == {"north", "south"}
    assert columns["id"]["stats"]["distinct"] == -1.0 and "stats" not in columns["secret"]
    everything = reader(stack).read_structure("public", "orders")
    assert "stats" in {c["name"]: c for c in everything["columns"]}["secret"]
    assert all(
        len(v) <= 50
        for c in everything["columns"]
        for v in c.get("stats", {}).get("common_values", [])
    )
    issued = " ".join(Recorder.statements).lower()
    assert (
        "pg_stats" in issued and "from public.orders" not in issued and "from orders" not in issued
    )
    assert "secret" not in issued.replace("attname = any", "")  # column values are never requested


def test_catalog_works_without_select_on_the_table_and_refuses_protected_relations(
    stack: SimpleNamespace,
) -> None:
    role = f"ds_reader_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(stack.ext, autocommit=True) as c:
        c.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD 'pw'").format(sql.Identifier(role)))
        c.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
    try:
        info = conninfo_to_dict(stack.ext)
        binding = stack.pg_binding.model_copy(
            update={"username": role, "database": str(info["dbname"])}
        )
        structure = PostgresCatalogReader(binding, Password("pw")).read_structure(
            "public", "orders"
        )
        assert structure["primary_key"] == ["id"] and len(structure["columns"]) == 5
        assert all(
            "stats" not in c for c in structure["columns"]
        )  # pg_stats hides unreadable tables
    finally:
        with psycopg.connect(stack.ext, autocommit=True) as c:
            c.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            c.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
    for schema, relation in (
        ("platform_hidden", "t"),
        ("keycloak", "t"),
        ("pg_catalog", "pg_class"),
        ("public", "missing"),
    ):
        with pytest.raises(CapabilityConflict, match="relation_not_found"):
            reader(stack).read_structure(schema, relation)


def test_unapproved_destination_is_refused(stack: SimpleNamespace) -> None:
    binding = stack.pg_binding.model_copy(update={"approved_addresses": ("127.0.0.2",)})
    with pytest.raises(CapabilityConflict, match="destination_not_approved"):
        PostgresCatalogReader(binding, Password(stack.password)).list_relations()


def test_array_text_parser_and_type_mapping() -> None:
    assert parse_array_text('{a,"b c","d\\"e",NULL}') == ["a", "b c", 'd"e']
    assert (
        parse_array_text(None) == []
        and parse_array_text("nope") == []
        and parse_array_text('{"unterminated}') == []
    )
    assert [
        map_pg_type(t)
        for t in (
            "integer",
            "bigint",
            "numeric(10,2)",
            "double precision",
            "boolean",
            "date",
            "timestamp with time zone",
            "character varying(20)",
            "integer[]",
        )
    ] == ["integer", "integer", "decimal", "decimal", "boolean", "date", "datetime", "text", "text"]


# -- jobs ---------------------------------------------------------------------------------------
def worker(stack: SimpleNamespace) -> DatasetWorker:
    return DatasetWorker(
        stack.repository, None, heartbeat_seconds=0.2, reader=lambda reference: reader(stack)
    )


def queue(stack: SimpleNamespace, kind: str, dataset: Any = None) -> Any:
    return stack.repository.enqueue(
        kind=kind,
        tenant_id=stack.tenant,
        dataset_id=dataset.id if dataset else None,
        source_id=stack.source,
        binding_id=stack.binding,
        binding_revision=1,
        request={},
        actor=stack.actor,
    )


def test_list_relations_job_lifecycle_and_single_open_job(stack: SimpleNamespace) -> None:
    job = queue(stack, "list_relations")
    with pytest.raises(DatasetError, match="job_already_open"):
        queue(stack, "list_relations")
    assert worker(stack).run_once(1) == 1
    done = stack.repository.job(job.id)
    assert done.state == "completed" and done.result is not None
    assert {"public.orders"} <= {f"{r['schema']}.{r['name']}" for r in done.result["relations"]}
    queue(stack, "list_relations")  # a finished job no longer blocks a new one
    assert worker(stack).run_once(5) == 1


def test_read_structure_job_creates_the_first_draft_and_applies_classification(
    stack: SimpleNamespace,
) -> None:
    dataset = create_dataset(stack)
    queue(stack, "read_structure", dataset)
    worker(stack).run_once(1)
    draft = stack.repository.draft_definition(dataset.id)
    assert draft is not None and [f.source_name for f in draft.fields] == [
        "id",
        "region",
        "amount",
        "secret",
        "created_at",
    ]
    assert draft.primary_key == ("id",) and {f.classification for f in draft.fields} == {"Public"}
    by_name = {f.source_name: f for f in draft.fields}
    assert (
        by_name["region"].label == "区域"
        and by_name["amount"].type == "decimal"
        and by_name["created_at"].type == "datetime"
    )
    snapshot = stack.repository.latest_snapshot(dataset.id)
    assert snapshot is not None and snapshot.source == "catalog"
    assert (
        "stats" in {c["name"]: c for c in snapshot.content["columns"]}["secret"]
    )  # Public by default
    restricted = DatasetDefinition.model_validate(
        {
            **draft.model_dump(mode="json"),
            "fields": [
                {
                    **f.model_dump(mode="json"),
                    "classification": "Restricted" if f.source_name == "secret" else "Public",
                }
                for f in draft.fields
            ],
        }
    )
    stack.repository.save_draft(dataset.id, 1, restricted, stack.actor)
    queue(stack, "read_structure", dataset)
    worker(stack).run_once(1)
    latest = stack.repository.latest_snapshot(dataset.id)
    assert (
        latest is not None
        and "stats" not in {c["name"]: c for c in latest.content["columns"]}["secret"]
    )
    assert "stats" in {c["name"]: c for c in latest.content["columns"]}["region"]


def test_a_confirmed_dataset_keeps_its_revision_when_structure_is_read_again(
    stack: SimpleNamespace,
) -> None:
    dataset = create_dataset(stack)
    stack.repository.save_draft(
        dataset.id, 0, DatasetDefinition.model_validate({"fields": FIELDS}), stack.actor
    )
    stack.repository.confirm(dataset.id, 1)
    queue(stack, "read_structure", dataset)
    worker(stack).run_once(1)
    assert [r.state for r in stack.repository.revisions(dataset.id)] == ["confirmed"]


def test_job_failure_codes_and_interrupted_recovery(stack: SimpleNamespace) -> None:
    dataset = create_dataset(stack)
    broken = stack.pg_binding.model_copy(update={"approved_addresses": ("127.0.0.2",)})
    failing = DatasetWorker(
        stack.repository,
        None,
        reader=lambda reference: PostgresCatalogReader(broken, Password(stack.password)),
    )
    job = queue(stack, "read_structure", dataset)
    failing.run_once(1)
    failed = stack.repository.job(job.id)
    assert failed.state == "failed" and failed.error_code == "destination_not_approved"
    stale = queue(stack, "read_structure", dataset)
    claimed = stack.repository.claim(("read_structure",))
    assert claimed is not None and claimed.id == stale.id and claimed.state == "running"
    assert stack.repository.recover_interrupted(60) == 0
    with psycopg.connect(stack.meta) as c:
        c.execute(
            "UPDATE platform_dataset.dataset_jobs SET heartbeat_at = now() - interval '5 minutes' WHERE id = %s",
            (stale.id,),
        )
    assert stack.repository.recover_interrupted(60) == 1
    interrupted = stack.repository.job(stale.id)
    assert interrupted.state == "failed" and interrupted.error_code == "interrupted"
    analyze = queue(stack, "analyze", dataset)
    assert (
        worker(stack).run_once(1) == 0 and stack.repository.job(analyze.id).state == "queued"
    )  # reserved for E1b


# -- REST ---------------------------------------------------------------------------------------
DOCUMENT: dict[str, Any] = {
    "openapi": "3.0.3",
    "paths": {
        "/orders": {
            "get": {
                "summary": "订单",
                "parameters": [
                    {"name": "from_date", "in": "query", "required": True},
                    {"name": "limit", "in": "query"},
                    {"$ref": "#/components/parameters/Region"},
                    {"name": "x-trace", "in": "header"},
                ],
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {"schema": {"$ref": "#/components/schemas/Page"}}
                        }
                    }
                },
            }
        },
        "/health": {
            "get": {
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "properties": {"ok": {"type": "boolean"}},
                                }
                            }
                        }
                    }
                }
            }
        },
        "/orders/{id}": {"post": {"responses": {}}},
    },
    "components": {
        "parameters": {"Region": {"name": "region", "in": "query"}},
        "schemas": {
            "Page": {
                "type": "object",
                "properties": {
                    "total": {"type": "integer"},
                    "data": {"type": "array", "items": {"$ref": "#/components/schemas/Order"}},
                },
            },
            "Order": {
                "allOf": [
                    {"$ref": "#/components/schemas/Base"},
                    {
                        "type": "object",
                        "properties": {
                            "status": {"type": "string", "enum": ["open", "closed"]},
                            "customer": {"$ref": "#/components/schemas/Customer"},
                            "amount": {"type": "number"},
                            "paid_at": {"type": "string", "format": "date-time"},
                            "day": {"type": "string", "format": "date"},
                            "tags": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                ]
            },
            "Base": {
                "type": "object",
                "properties": {"id": {"type": "integer", "description": "订单编号"}},
            },
            "Customer": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "parent": {"$ref": "#/components/schemas/Customer"},
                },
            },
        },
    },
}


def test_openapi_resolves_internal_refs_cycles_and_finds_the_list() -> None:
    assert [e["path"] for e in openapi.list_get_endpoints(DOCUMENT)] == ["/health", "/orders"]
    content = openapi.describe_endpoint(DOCUMENT, "/orders")
    assert {p["name"]: p["purpose"] for p in content["params"]} == {
        "from_date": "time_from",
        "limit": "page_size",
        "region": "filter",
    }
    assert content["params"][0]["required"] is True
    [candidate] = content["list_candidates"]
    assert candidate["list_path"] == "data"
    fields = {f["source_name"]: f for f in candidate["fields"]}
    assert set(fields) == {
        "id",
        "status",
        "customer.name",
        "amount",
        "paid_at",
        "day",
    }  # cycle and arrays skipped
    assert (
        fields["status"]["enum_values"] == ["open", "closed"] and fields["status"]["type"] == "enum"
    )
    assert [fields[n]["type"] for n in ("id", "amount", "paid_at", "day")] == [
        "integer",
        "decimal",
        "datetime",
        "date",
    ]
    assert fields["id"]["description"] == "订单编号"


def test_openapi_refuses_external_refs_bad_documents_and_non_get() -> None:
    external = {
        **DOCUMENT,
        "paths": {
            "/a": {
                "get": {
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "http://evil.example/x.json"}
                                }
                            }
                        }
                    }
                }
            }
        },
    }
    with pytest.raises(DatasetError, match="unsupported_api_document"):
        openapi.describe_endpoint(external, "/a")
    file_ref = {
        **DOCUMENT,
        "paths": {"/a": {"get": {"responses": {"200": {"$ref": "other.json#/x"}}}}},
    }
    with pytest.raises(DatasetError, match="unsupported_api_document"):
        openapi.describe_endpoint(file_ref, "/a")
    for document in (
        {"swagger": "2.0", "paths": {"/a": {}}},
        {"openapi": "3.0.0", "paths": {}},
        {"openapi": "3.0.0", "paths": {"/a": {"get": {"data": "x" * 2_100_000}}}},
    ):
        with pytest.raises(DatasetError):
            openapi.describe_endpoint(document, "/a")
    with pytest.raises(DatasetError, match="endpoint_not_found"):
        openapi.describe_endpoint(DOCUMENT, "/orders/{id}")
    with pytest.raises(DatasetError, match="no_json_response"):
        openapi.describe_endpoint(
            {
                "openapi": "3.0.0",
                "paths": {"/a": {"get": {"responses": {"200": {"description": "none"}}}}},
            },
            "/a",
        )


def test_openapi_ref_depth_is_bounded() -> None:
    schemas: dict[str, Any] = {
        f"S{i}": {"$ref": f"#/components/schemas/S{i + 1}"} for i in range(40)
    }
    schemas["S40"] = {"type": "object", "properties": {"a": {"type": "string"}}}
    document = {
        "openapi": "3.0.0",
        "components": {"schemas": schemas},
        "paths": {
            "/a": {
                "get": {
                    "responses": {
                        "200": {
                            "content": {
                                "application/json": {"schema": {"$ref": "#/components/schemas/S0"}}
                            }
                        }
                    }
                }
            }
        },
    }
    with pytest.raises(DatasetError, match="unsupported_api_document"):
        openapi.describe_endpoint(document, "/a")


def test_sample_inference_and_limits() -> None:
    sample = {
        "code": 0,
        "result": {
            "rows": [
                {
                    "id": 1,
                    "name": "a",
                    "price": 1.5,
                    "when": "2026-12-01T10:00:00Z",
                    "day": "2026-12-01",
                    "ok": True,
                    "nested": {"k": 2},
                },
                {
                    "id": 2,
                    "name": "b",
                    "price": 2,
                    "when": "2026-12-02T10:00:00Z",
                    "day": "2026-12-02",
                    "ok": False,
                    "nested": {"k": 3},
                },
            ]
        },
    }
    [candidate] = openapi.infer_sample(sample)["list_candidates"]
    assert candidate["list_path"] == "result.rows"
    assert {f["source_name"]: f["type"] for f in candidate["fields"]} == {
        "id": "integer",
        "name": "text",
        "price": "decimal",
        "when": "datetime",
        "day": "date",
        "ok": "boolean",
        "nested.k": "integer",
    }
    assert openapi.infer_sample([{"a": 1}])["list_candidates"][0]["list_path"] == ""
    assert all("value" not in f for f in candidate["fields"])
    for bad in ({"just": "scalars"}, "text", {"rows": ["x"]}, {"big": [{"a": "x" * 1_100_000}]}):
        with pytest.raises(DatasetError):
            openapi.infer_sample(bad)


def test_rest_structure_merges_into_the_draft_without_overwriting_edits(
    stack: SimpleNamespace,
) -> None:
    from agent_platform_api.datasets.service import rest_fields

    dataset = create_dataset(stack, "rest_endpoint")
    content = openapi.describe_endpoint(DOCUMENT, "/orders")
    chosen = content["list_candidates"][0]
    rest = {
        "rest": {
            "params": [{"name": "limit", "in": "query", "required": False, "purpose": "page_size"}],
            "list_path": "data",
        }
    }
    assert stack.repository.merge_draft(dataset.id, rest_fields(chosen), stack.actor, rest)
    draft = stack.repository.draft_definition(dataset.id)
    assert draft is not None and draft.rest is not None and draft.rest.list_path == "data"
    edited = DatasetDefinition.model_validate(
        {
            **draft.model_dump(mode="json", by_alias=True),
            "fields": [
                {**f.model_dump(mode="json"), "label": "改过", "classification": "Restricted"}
                for f in draft.fields
            ][:3],
        }
    )
    stack.repository.save_draft(dataset.id, 1, edited, stack.actor)
    assert stack.repository.merge_draft(dataset.id, rest_fields(chosen), stack.actor)
    merged = stack.repository.draft_definition(dataset.id)
    assert merged is not None and len(merged.fields) == len(chosen["fields"])
    assert [f.label for f in merged.fields[:3]] == ["改过"] * 3 and merged.fields[
        0
    ].classification == "Restricted"
    assert not stack.repository.merge_draft(dataset.id, rest_fields(chosen), stack.actor)


# -- route mapping ------------------------------------------------------------------------------
def test_dataset_routes_are_mapped_and_unknown_dataset_routes_stay_denied() -> None:
    from agent_platform_api.authorization.http import _route

    one, other = str(uuid.uuid4()), str(uuid.uuid4())
    mapped = [
        ("GET", "/v1/datasets"),
        ("POST", "/v1/datasets"),
        ("GET", f"/v1/datasets/{one}"),
        ("GET", f"/v1/datasets/{one}/revisions"),
        ("GET", f"/v1/datasets/{one}/revisions/3"),
        ("PUT", f"/v1/datasets/{one}/draft"),
        ("POST", f"/v1/datasets/{one}/confirm"),
        ("POST", f"/v1/datasets/{one}/structure"),
        ("GET", f"/v1/datasets/{one}/snapshots/latest"),
        ("POST", f"/v1/data-sources/{other}/relations"),
        ("GET", f"/v1/dataset-jobs/{other}"),
    ]
    for method, path in mapped:
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("DELETE", f"/v1/datasets/{one}"),
        ("PUT", f"/v1/datasets/{one}"),
        ("GET", f"/v1/datasets/{one}/confirm"),
        ("POST", f"/v1/datasets/{one}/revisions"),
        ("GET", f"/v1/datasets/{one}/revisions/0"),
        ("POST", f"/v1/dataset-jobs/{other}"),
        ("GET", f"/v1/data-sources/{other}/relations"),
    ):
        assert _route(method, path, b"").operation is not None, (method, path)


def test_the_dataset_resource_type_is_in_the_permission_catalog() -> None:
    from agent_platform_api.authorization.catalog import ACTION_CATALOG

    actions = {a.action for a in ACTION_CATALOG if a.resource_type == "dataset"}
    assert actions == {"read", "create", "update", "confirm", "analyze"}


def test_the_launcher_wires_the_dataset_worker_and_reports_disabled_without_services() -> None:
    from fastapi import FastAPI

    from agent_platform_api.launcher_extras import _start_dataset_worker

    events: list[tuple[Any, ...]] = []
    _start_dataset_worker(FastAPI(), "postgresql://x/y", lambda *a, **k: events.append(a), str)
    assert events == [("dataset_worker", "init", "disabled")]


# -- application authority ----------------------------------------------------------------------
class Authority:
    def __init__(self, allowed: bool = True) -> None:
        self.allowed = allowed
        self.calls: list[tuple[str, str]] = []

    def require(self, action: str, resource: str, identifier: uuid.UUID | None) -> None:
        self.calls.append((action, resource))
        if not self.allowed:
            from agent_platform_api.authorization.errors import AccessDeniedError

            raise AccessDeniedError()

    def require_query(self, resource: str) -> None:
        self.calls.append(("query", resource))

    def decision(self, action: str, resource: str, identifier: uuid.UUID | None) -> Any:
        return SimpleNamespace(allowed=self.allowed)


def application(stack: SimpleNamespace, allowed: bool = True) -> tuple[Any, Authority]:
    from agent_platform_api.datasets.service import DatasetApplication

    access = SimpleNamespace(current_subject=lambda: SimpleNamespace(id=stack.actor))
    app = DatasetApplication(access, stack.repository)  # type: ignore[arg-type]
    authority = Authority(allowed)
    app.authority = authority  # type: ignore[assignment]
    return app, authority


def test_application_checks_the_dataset_action_for_every_operation(stack: SimpleNamespace) -> None:
    app, authority = application(stack)
    with tenant_view(TenantView(allowed=frozenset({stack.tenant}), selected=stack.tenant)):
        dataset = app.create(
            name="订单",
            description="",
            source_id=stack.source,
            binding_id=stack.binding,
            binding_revision=1,
            kind="postgresql_relation",
            locator={"schema": "public", "relation": "orders"},
        )
        assert [d.id for d in app.datasets()] == [dataset.id]
    definition = DatasetDefinition.model_validate({"fields": FIELDS})
    app.save_draft(dataset.id, 0, definition)
    app.confirm(dataset.id, 1)
    app.revisions(dataset.id)
    app.revision(dataset.id, 1)
    job = app.read_structure(dataset.id)
    app.job(job.id)
    relations = app.list_relations(stack.source, stack.binding, 1)
    app.job(relations.id)
    with pytest.raises(DatasetError, match="snapshot_not_found"):
        app.latest_snapshot(dataset.id)
    assert authority.calls == [
        ("create", "dataset"),
        ("read", "data_source"),
        ("query", "dataset"),
        ("update", "dataset"),
        ("confirm", "dataset"),
        ("read", "dataset"),
        ("read", "dataset"),
        ("update", "dataset"),
        ("read", "dataset"),
        ("create", "dataset"),
        ("read", "data_source"),
        ("read", "data_source"),
        ("read", "dataset"),
    ]
    with pytest.raises(DatasetError, match="database_binding_required"):
        app.list_relations(stack.source, stack.rest_binding, 1)
    with pytest.raises(DatasetError, match="rest_dataset_required"):
        app.describe_rest(
            dataset.id, openapi_document=DOCUMENT, sample=None, endpoint=None, list_path=None
        )


def test_application_denial_changes_nothing_and_rest_structure_is_local(
    stack: SimpleNamespace,
) -> None:
    denied, _ = application(stack, allowed=False)
    from agent_platform_api.authorization.errors import AccessDeniedError

    with (
        tenant_view(TenantView(allowed=frozenset({stack.tenant}), selected=stack.tenant)),
        pytest.raises(AccessDeniedError),
    ):
        denied.create(
            name="x",
            description="",
            source_id=stack.source,
            binding_id=stack.binding,
            binding_revision=1,
            kind="postgresql_relation",
            locator={"schema": "public", "relation": "orders"},
        )
    assert stack.repository.list_all() == ()
    app, _ = application(stack)
    with tenant_view(TenantView(allowed=frozenset({stack.tenant}), selected=stack.tenant)):
        dataset = app.create(
            name="订单接口",
            description="",
            source_id=stack.source,
            binding_id=stack.rest_binding,
            binding_revision=1,
            kind="rest_endpoint",
            locator={"method": "GET", "path": "/orders"},
        )
        with pytest.raises(ValidationError):
            app.create(
                name="x",
                description="",
                source_id=stack.source,
                binding_id=stack.rest_binding,
                binding_revision=1,
                kind="rest_endpoint",
                locator={"method": "GET", "path": "//evil"},
            )
    snapshot = app.describe_rest(
        dataset.id, openapi_document=DOCUMENT, sample=None, endpoint=None, list_path=None
    )
    assert snapshot.source == "openapi" and snapshot.content["selected_list_path"] == "data"
    assert (
        "paths" not in snapshot.content and "components" not in snapshot.content
    )  # the document is not kept
    draft = stack.repository.draft_definition(dataset.id)
    assert (
        draft is not None and draft.rest is not None and draft.rest.params[0].purpose == "time_from"
    )
    with pytest.raises(DatasetError, match="exactly_one_of_openapi_or_sample"):
        app.describe_rest(
            dataset.id, openapi_document=DOCUMENT, sample={"a": []}, endpoint=None, list_path=None
        )
    with pytest.raises(DatasetError, match="list_path_not_found"):
        app.describe_rest(
            dataset.id, openapi_document=DOCUMENT, sample=None, endpoint=None, list_path="nope"
        )
    assert app.latest_snapshot(dataset.id).id == snapshot.id
    with pytest.raises(DatasetError, match="definition_kind_mismatch"):
        app.save_draft(dataset.id, 1, DatasetDefinition.model_validate({"fields": FIELDS}))
    with pytest.raises(DatasetError, match="structure_job_requires_postgresql"):
        app.read_structure(dataset.id)
