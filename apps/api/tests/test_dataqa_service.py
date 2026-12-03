# ruff: noqa: E501, F811
"""问数 service: facts port, view sets, who-may-use, row rules, ledger, routes (scratch DBs)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_dataset_sync import UP126, config, definition, run, syncing  # noqa: F401
from test_datasets import stack  # noqa: F401

from agent_platform_api.authorization.domain import (
    MembershipFacts,
    PrincipalFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.dataqa import api as routes
from agent_platform_api.dataqa.api import qa_error
from agent_platform_api.dataqa.domain import DataQaModel
from agent_platform_api.dataqa.engine import QaError
from agent_platform_api.dataqa.facts import PostgresDataQaFacts
from agent_platform_api.dataqa.ledger import QueryLedger
from agent_platform_api.dataqa.publication import DataQaPublications
from agent_platform_api.dataqa.service import DataQaApplication, FilterInput, QueryInput
from agent_platform_api.dataqa.viewsets import ViewSets

ROOT = Path(__file__).resolve().parents[3]
UP127 = (ROOT / "migrations/platform/0127_dataqa_publication.up.sql").read_text()
UP128 = (ROOT / "migrations/platform/0128_dataqa_query_ledger.up.sql").read_text()
TENANT = uuid.uuid4()
BUSINESS = uuid.uuid4()
VERSION = uuid.uuid4()
UNIT, CHILD, LEADER_UNIT = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
ROOT_ORG = uuid.uuid4()


def content(rules: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {
        "datasets": [{"alias": "orders", "dataset_id": "DATASET", "revision": 1}],
        "metrics": [
            {
                "name": "total",
                "label": "合计",
                "kind": "sum",
                "dataset": "orders",
                "field": "orders.amount",
            },
            {"name": "rows", "label": "行数", "kind": "count", "dataset": "orders"},
        ],
        "row_rules": rules or [],
    }


def principal(
    user: uuid.UUID,
    *,
    units: tuple[tuple[uuid.UUID, tuple[uuid.UUID, ...]], ...] = (),
    leads: tuple[uuid.UUID, ...] = (),
    tenants: tuple[uuid.UUID, ...] = (TENANT,),
) -> PrincipalFacts:
    return PrincipalFacts(
        subject=Subject(user, SubjectKind.HUMAN), enabled=True,
        memberships=tuple(MembershipFacts(ROOT_ORG, unit, ancestors) for unit, ancestors in units),
        leader_of=leads, tenant_ids=tenants,
    )  # fmt: skip


class FakeAccess:
    def __init__(
        self,
        who: PrincipalFacts,
        everything: bool = False,
        rows: list[dict[str, Any]] | None = None,
    ) -> None:
        self.who, self.everything = who, everything
        self.repository = SimpleNamespace(subject_policies=lambda business_id: tuple(rows or ()))

    def current_subject(self) -> Subject:
        return self.who.subject

    def tenant_principal(self, subject: Subject) -> tuple[PrincipalFacts, bool]:
        return self.who, self.everything


def reader_rule(subject: dict[str, Any], effect: str = "allow") -> dict[str, Any]:
    return {
        "action": "read",
        "resource_type": "business_resource",
        "effect": effect,
        "business_version_id": None,
        "subject": subject,
        "data_scope": "all",
    }


class FakeModeling:
    def __init__(self, blueprint: Blueprint, tenant: uuid.UUID | None = TENANT) -> None:
        self.blueprint, self.actions = blueprint, []  # type: ignore[var-annotated]
        business = SimpleNamespace(id=BUSINESS, revision=1, blueprint=blueprint)
        version = SimpleNamespace(id=VERSION, blueprint=blueprint)
        self.service = SimpleNamespace(
            repository=SimpleNamespace(business_tenant=lambda b: tenant),
            get=lambda b: business, version=lambda b, v: version,
        )  # fmt: skip

    def perform(self, action: str, business_id: Any, command: Any) -> Any:
        self.actions.append(action)
        return command(uuid.uuid4(), uuid.uuid4())

    def list_businesses(self, limit: int, offset: int, kind: str = "process") -> tuple[Any, ...]:
        return (self.service.get(BUSINESS),) if kind == "data_qa" else ()


@pytest.fixture
def lab(syncing: SimpleNamespace) -> SimpleNamespace:  # noqa: F811
    stack_ns = syncing.stack
    with psycopg.connect(stack_ns.meta, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_business")
        c.execute("CREATE TABLE platform_business.businesses (id uuid PRIMARY KEY)")
        c.execute(
            "CREATE TABLE platform_business.versions (id uuid PRIMARY KEY, business_id uuid, snapshot jsonb)"
        )
        c.execute("INSERT INTO platform_business.businesses VALUES (%s)", (BUSINESS,))
        c.execute(
            "INSERT INTO platform_business.versions VALUES (%s,%s,%s)",
            (VERSION, BUSINESS, '{"blueprint": {"kind": "data_qa"}}'),
        )
        c.execute(UP127)
        c.execute(UP128)
    config(syncing)
    assert run(syncing)["state"] == "completed"
    body = content()
    body["datasets"][0]["dataset_id"] = str(syncing.dataset.id)
    blueprint = Blueprint.model_validate(
        {"metadata": {"name": "订单问数", "purpose": "测试"}, "kind": "data_qa", "data_qa": body}
    )
    facts = PostgresDataQaFacts(stack_ns.repository, syncing.sync)
    viewsets = ViewSets(stack_ns.meta, syncing.writer, syncing.reader_dsn, stack_ns.repository)
    publications = DataQaPublications(stack_ns.meta)
    ledger = QueryLedger(stack_ns.meta)
    return SimpleNamespace(
        syncing=syncing,
        body=body,
        blueprint=blueprint,
        facts=facts,
        viewsets=viewsets,
        publications=publications,
        ledger=ledger,
        meta=stack_ns.meta,
    )


def application(
    lab: SimpleNamespace,
    access: FakeAccess,
    blueprint: Blueprint | None = None,
    tenant: uuid.UUID | None = TENANT,
) -> tuple[DataQaApplication, FakeModeling]:
    modeling = FakeModeling(blueprint or lab.blueprint, tenant)
    app = DataQaApplication(
        access,  # type: ignore[arg-type]
        modeling,  # type: ignore[arg-type]
        lab.publications,
        lab.viewsets,
        lab.facts,
        lab.ledger,
        lab.syncing.reader_dsn,
    )
    return app, modeling


def blueprint_with(lab: SimpleNamespace, rules: list[dict[str, Any]]) -> Blueprint:
    return Blueprint.model_validate(
        {
            "metadata": {"name": "订单问数", "purpose": "测试"},
            "kind": "data_qa",
            "data_qa": {**lab.body, "row_rules": rules},
        }
    )


def source(lab: SimpleNamespace, query: str) -> list[tuple[Any, ...]]:
    with psycopg.connect(lab.syncing.stack.ext) as c:
        return [tuple(r) for r in c.execute(query).fetchall()]


def rows_of(result: dict[str, Any]) -> dict[Any, float]:
    return {r[0]: float(r[1]) for r in result["rows"]}


BY_REGION = QueryInput(metrics=["total"], group_by=["orders.region"])
ADMIN_RULE = {"kind": "person", "user_ids": []}


# -- facts and view sets -----------------------------------------------------------------------
def test_facts_port_reports_pinned_revision_sync_and_data_as_of(lab: SimpleNamespace) -> None:
    state = lab.facts.dataset(lab.syncing.dataset.id, 1)
    assert (
        state is not None
        and state.confirmed
        and state.synced_type
        and state.sync is not None
        and state.sync.duplicates == 0
    )
    assert (
        lab.facts.dataset(lab.syncing.dataset.id, 9) is None
        and lab.facts.dataset(uuid.uuid4(), 1) is None
    )
    stamp = lab.facts.data_as_of([lab.syncing.dataset.id])
    assert isinstance(stamp, datetime) and stamp <= datetime.now(UTC)
    assert (
        lab.facts.data_as_of([lab.syncing.dataset.id, uuid.uuid4()]) is None
        and lab.facts.data_as_of([]) is None
    )


def test_view_sets_are_recorded_reused_and_recreated_when_the_table_evolves(
    lab: SimpleNamespace,
) -> None:
    model = lab.blueprint.data_qa
    schema, kinds = lab.viewsets.ensure(VERSION, model)
    assert schema.startswith("qa_") and "orders_amount" in kinds["orders"]
    first = lab.viewsets.recorded(VERSION)
    assert first is not None and first["schema"] == schema and first["kinds"] == kinds
    with psycopg.connect(lab.meta) as c:
        stamp = c.execute(
            "SELECT created_at FROM platform_dataqa.view_set WHERE version_id = %s", (VERSION,)
        ).fetchone()
    assert lab.viewsets.ensure(VERSION, model) == (schema, kinds)  # unchanged: not re-created
    with psycopg.connect(lab.meta) as c:
        assert (
            c.execute(
                "SELECT created_at FROM platform_dataqa.view_set WHERE version_id = %s", (VERSION,)
            ).fetchone()
            == stamp
        )
    # the stored table gains a column in a newer confirmed revision
    from agent_platform_api.datasets.domain import DatasetDefinition

    base = definition().model_dump(mode="json")
    wider = DatasetDefinition.model_validate(
        {
            **base,
            "fields": [*base["fields"], {"source_name": "note", "label": "备注", "type": "text"}],
        }
    )
    lab.syncing.storage.ensure_table(lab.syncing.stack.source, lab.syncing.dataset.id, 2, wider)
    lab.syncing.stack.repository.save_draft(
        lab.syncing.dataset.id, 1, wider, lab.syncing.stack.actor
    )
    lab.syncing.stack.repository.confirm(lab.syncing.dataset.id, 2)
    assert (
        lab.viewsets.ensure(VERSION, model)[0] == schema
    )  # the stored table changed: views re-created
    renewed = lab.viewsets.recorded(VERSION)
    assert renewed is not None and renewed["signature"] != first["signature"]
    preview_schema, _ = lab.viewsets.ensure(uuid.uuid4(), model, record=False)
    assert preview_schema.startswith("qa_")
    with psycopg.connect(lab.meta) as c:
        assert c.execute("SELECT count(*) FROM platform_dataqa.view_set").fetchone() == (
            1,
        )  # previews are not recorded


# -- authorization, row rules, ledger ----------------------------------------------------------------
def test_who_may_use_tenant_and_publication_gate_the_query(lab: SimpleNamespace) -> None:
    user = uuid.uuid4()
    allowed = reader_rule({"kind": "person", "user_ids": [str(user)]})
    app, _ = application(lab, FakeAccess(principal(user), rows=[allowed]))
    with pytest.raises(QaError, match="not_published"):
        app.query(BUSINESS, BY_REGION, preview=False)
    lab.publications.publish(BUSINESS, VERSION, uuid.uuid4())
    assert rows_of(app.query(BUSINESS, BY_REGION, preview=False)) == {
        r[0]: float(r[1])
        for r in source(lab, "SELECT region, sum(amount) FROM public.orders GROUP BY 1")
    }
    for access in (
        FakeAccess(principal(user), rows=[]),  # not listed in the data permission page
        FakeAccess(
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(uuid.uuid4())]})]
        ),
        FakeAccess(principal(user), rows=[{**allowed, "effect": "deny"}]),
        FakeAccess(principal(user, tenants=(uuid.uuid4(),)), rows=[allowed]),  # another tenant
    ):
        denied, _ = application(lab, access)
        with pytest.raises(AccessDeniedError):
            denied.query(BUSINESS, BY_REGION, preview=False)
    unowned, _ = application(lab, FakeAccess(principal(user), rows=[allowed]), tenant=None)
    with pytest.raises(AccessDeniedError):
        unowned.query(BUSINESS, BY_REGION, preview=False)
    admin, _ = application(lab, FakeAccess(principal(user, tenants=()), everything=True))
    assert admin.query(BUSINESS, BY_REGION, preview=False)["row_count"] == 2
    org_rule = reader_rule(
        {"kind": "org_unit", "unit_ids": [str(UNIT)], "include_descendants": True}
    )
    member, _ = application(
        lab, FakeAccess(principal(user, units=((CHILD, (UNIT,)),)), rows=[org_rule])
    )
    assert (
        member.query(BUSINESS, BY_REGION, preview=False)["row_count"] == 2
    )  # descendant unit member


def rule(kind: str, subject: uuid.UUID, value: str, **extra: Any) -> dict[str, Any]:
    return {
        "subject": {"kind": kind, "id": str(subject), **extra},
        "field": "orders.region",
        "values": [value],
    }


def test_row_rules_match_person_org_unit_descendants_and_leader(lab: SimpleNamespace) -> None:
    lab.publications.publish(BUSINESS, VERSION, uuid.uuid4())
    user, other = uuid.uuid4(), uuid.uuid4()
    anyone = reader_rule(
        {"kind": "org_unit", "unit_ids": [str(ROOT_ORG)], "include_descendants": True}
    )
    everyone = [{**anyone, "subject": {"kind": "person", "user_ids": [str(user), str(other)]}}]
    regions = {r[0] for r in source(lab, "SELECT DISTINCT region FROM public.orders")}
    assert len(regions) == 2
    north, south = sorted(regions)
    truth = {
        r: float(v)
        for r, v in source(lab, "SELECT region, sum(amount) FROM public.orders GROUP BY 1")
    }
    rules = [
        rule("person", user, north),
        rule("org_unit", UNIT, south),
        rule("unit_leader", LEADER_UNIT, north),
    ]

    def ask(who: PrincipalFacts, rule_list: list[dict[str, Any]]) -> dict[str, Any]:
        app, _ = application(lab, FakeAccess(who, rows=everyone), blueprint_with(lab, rule_list))
        return app.query(BUSINESS, BY_REGION, preview=False)

    assert rows_of(ask(principal(user), rules)) == {north: truth[north]}  # person rule
    assert rows_of(ask(principal(other, units=((CHILD, (UNIT,)),)), rules)) == {
        south: truth[south]
    }  # descendant of the unit
    assert rows_of(ask(principal(other, leads=(LEADER_UNIT,)), rules)) == {
        north: truth[north]
    }  # unit leader
    both = principal(user, units=((CHILD, (UNIT,)),))
    assert rows_of(ask(both, rules)) == truth  # union of the matching rules
    nothing = ask(principal(other), rules)  # rules exist, none matches the caller
    assert nothing["rows"] == [] and nothing["row_count"] == 0
    assert rows_of(ask(principal(other), [])) == truth  # no rules configured: all rows
    assert rows_of(
        ask(
            principal(other, units=((UNIT, ()),)),
            [
                {
                    **rule("org_unit", UNIT, south),
                    "subject": {"kind": "org_unit", "id": str(UNIT), "include_descendants": False},
                }
            ],
        )
    ) == {south: truth[south]}
    assert (
        ask(
            principal(other, units=((CHILD, (UNIT,)),)),
            [
                {
                    **rule("org_unit", UNIT, south),
                    "subject": {"kind": "org_unit", "id": str(UNIT), "include_descendants": False},
                }
            ],
        )["rows"]
        == []
    )
    app, _ = application(
        lab, FakeAccess(principal(other), everything=True, rows=[]), blueprint_with(lab, rules)
    )
    assert (
        rows_of(app.query(BUSINESS, BY_REGION, preview=False)) == truth
    )  # all-tenant administrators see everything


def test_query_results_are_marked_and_recorded_in_the_ledger_without_values(
    lab: SimpleNamespace,
) -> None:
    lab.publications.publish(BUSINESS, VERSION, uuid.uuid4())
    user = uuid.uuid4()
    app, modeling = application(
        lab,
        FakeAccess(
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(user)]})]
        ),
    )
    selection = QueryInput(
        metrics=["total", "rows"],
        group_by=["orders.secret"],
        filters=[FilterInput(field="orders.region", op="eq", value="top-secret-value")],
    )
    result = app.query(BUSINESS, selection, preview=False)
    assert (
        result["masked_columns"] == ["qa__orders_secret"]
        and result["caption"]["data_as_of_text"]
        and result["rows"] == []
    )
    with pytest.raises(QaError, match="query_unreachable"):
        app.query(BUSINESS, QueryInput(metrics=["total"], group_by=["orders.ghost"]), preview=False)
    with pytest.raises(QaError, match="metric_unknown"):
        app.query(BUSINESS, QueryInput(metrics=["nope"]), preview=False)
    with pytest.raises(QaError, match="grain_invalid"):
        app.query(
            BUSINESS,
            QueryInput(metrics=["total"], group_by=["orders.created_at__decade"]),
            preview=False,
        )
    by_month = app.query(
        BUSINESS, QueryInput(metrics=["rows"], group_by=["orders.created_at__month"]), preview=False
    )
    assert by_month["row_count"] >= 1
    with psycopg.connect(lab.meta) as c:
        ledger = c.execute(
            "SELECT preview, metrics, group_by, filter_fields, row_count, error_code, version_id, caller_id FROM platform_dataqa.query_ledger ORDER BY created_at"
        ).fetchall()
        assert c.execute(
            "SELECT count(*) FROM platform_dataqa.query_ledger WHERE %s = ANY(filter_fields) OR %s = ANY(metrics)",
            ("top-secret-value", "top-secret-value"),
        ).fetchone() == (0,)
    assert [e[5] for e in ledger] == [
        None,
        "query_unreachable",
        "metric_unknown",
        None,
    ]  # grain errors are refused before any record
    assert (
        ledger[0][1] == ["total", "rows"]
        and ledger[0][2] == ["orders_secret"]
        and ledger[0][3] == ["orders_region"]
        and ledger[0][6] == VERSION
        and ledger[0][7] == user
    )
    with psycopg.connect(lab.meta) as c, pytest.raises(psycopg.Error):
        c.execute("UPDATE platform_dataqa.query_ledger SET row_count = 1")
    preview, _ = application(lab, FakeAccess(principal(user)))
    assert preview.query(BUSINESS, BY_REGION, preview=True)["caption"]["preview"] is True
    assert modeling.actions == []
    with psycopg.connect(lab.meta) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_dataqa.query_ledger WHERE preview"
        ).fetchone() == (1,)


# -- routes ---------------------------------------------------------------------------------------
def test_routes_end_to_end_and_mapping(lab: SimpleNamespace) -> None:
    from agent_platform_api.authorization.http import _route

    user = uuid.uuid4()
    app_obj, modeling = application(
        lab,
        FakeAccess(
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(user)]})]
        ),
    )
    import asyncio
    import json

    def call(function: Any, *args: Any) -> tuple[int, Any]:
        try:
            response = function(*args)
        except QaError as error:
            response = asyncio.run(qa_error(None, error))  # type: ignore[arg-type]
        return response.status_code, json.loads(response.body)

    def selection(**values: Any) -> QueryInput:
        return QueryInput.model_validate(values)

    assert (
        call(routes.query, BUSINESS, selection(metrics=["total"]), app_obj)[1]["code"]
        == "not_published"
    )
    lab.publications.publish(BUSINESS, VERSION, uuid.uuid4())
    status, answer = call(
        routes.query, BUSINESS, selection(metrics=["total"], group_by=["orders.region"]), app_obj
    )
    assert status == 200 and answer["row_count"] == 2 and answer["caption"]["data_as_of_text"]
    with pytest.raises(ValueError):
        selection(metrics=[])
    assert (
        call(routes.query, BUSINESS, selection(metrics=["zzz"]), app_obj)[1]["code"]
        == "metric_unknown"
    )
    assert call(routes.list_models, app_obj, 100, 0)[1][0]["id"] == str(BUSINESS)
    assert call(routes.publication, BUSINESS, app_obj)[1]["version_id"] == str(VERSION)
    bad_body = routes.SaveContent(
        expected_revision=1,
        content={
            "datasets": [{"alias": "BAD ALIAS", "dataset_id": str(uuid.uuid4()), "revision": 1}]
        },
    )
    status, bad = call(routes.save_model, BUSINESS, bad_body, app_obj)
    assert status == 422 and bad["code"] == "model_invalid"
    assert call(routes.suggested_relations, BUSINESS, app_obj)[1] == {
        "suggestions": [],
        "problems": [],
    }
    assert (
        call(routes.draft_query, BUSINESS, selection(metrics=["total"]), app_obj)[1]["caption"][
            "preview"
        ]
        is True
    )
    one = str(uuid.uuid4())
    for method, path in (
        ("GET", "/v1/data-qa/models"), ("POST", "/v1/data-qa/models"), ("GET", f"/v1/data-qa/models/{one}"), ("GET", f"/v1/data-qa/models/{one}/draft"),
        ("PUT", f"/v1/data-qa/models/{one}/draft"), ("GET", f"/v1/data-qa/models/{one}/readiness"), ("GET", f"/v1/data-qa/models/{one}/suggested-relations"),
        ("POST", f"/v1/data-qa/models/{one}/versions"), ("GET", f"/v1/data-qa/models/{one}/versions"), ("POST", f"/v1/data-qa/models/{one}/publish"),
        ("GET", f"/v1/data-qa/models/{one}/publication"), ("POST", f"/v1/data-qa/models/{one}/query"), ("POST", f"/v1/data-qa/models/{one}/draft-query"),
    ):  # fmt: skip
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("DELETE", f"/v1/data-qa/models/{one}"), ("PUT", f"/v1/data-qa/models/{one}/query"), ("GET", f"/v1/data-qa/models/{one}/query"),
        ("POST", f"/v1/data-qa/models/{one}/draft"), ("POST", f"/v1/data-qa/models/{one}/other"), ("GET", f"/v1/data-qa/models/{one}/extra/x"),
    ):  # fmt: skip
        assert _route(method, path, b"").operation is not None, (method, path)
    assert modeling.actions  # management reads went through the business authorization


def test_save_time_validation_rejects_unknown_fields_in_chinese(lab: SimpleNamespace) -> None:
    user = uuid.uuid4()
    app, _ = application(lab, FakeAccess(principal(user)))
    good = DataQaModel.model_validate(lab.body)
    app._check_references(good)  # noqa: SLF001
    metrics = [{**lab.body["metrics"][0], "field": "orders.nothing"}, lab.body["metrics"][1]]
    with pytest.raises(QaError) as raised:
        app._check_references(DataQaModel.model_validate({**lab.body, "metrics": metrics}))  # noqa: SLF001
    assert (
        raised.value.code == "model_invalid"
        and "指标的字段在数据集中不存在（total）" in raised.value.message
    )
    with pytest.raises(ValueError, match="metric_field_invalid"):
        DataQaModel.model_validate(
            {**lab.body, "metrics": [{**lab.body["metrics"][0], "field": "amount"}]}
        )


def test_result_columns_carry_key_label_kind_and_unit(lab: SimpleNamespace) -> None:
    lab.publications.publish(BUSINESS, VERSION, uuid.uuid4())
    user = uuid.uuid4()
    app, _ = application(
        lab,
        FakeAccess(
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(user)]})]
        ),
    )
    result = app.query(
        BUSINESS,
        QueryInput(
            metrics=["total", "rows"], group_by=["orders.region", "orders.created_at__month"]
        ),
        preview=False,
    )
    assert [c["key"] for c in result["columns"]] == [
        "qa__orders_region",
        "qa__orders_created_at__month",
        "total",
        "rows",
    ]
    assert [c["kind"] for c in result["columns"]] == ["dimension", "dimension", "metric", "metric"]
    assert [c["label"] for c in result["columns"]] == [
        "区域",
        "创建时间（按月）",
        "合计",
        "行数",
    ]
    assert all("unit" in c for c in result["columns"]) and len(result["columns"]) == len(
        result["rows"][0]
    )
    empty, _ = application(
        lab,
        FakeAccess(
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(user)]})]
        ),
        blueprint_with(lab, [rule("person", uuid.uuid4(), "x")]),
    )
    assert [c["key"] for c in empty.query(BUSINESS, BY_REGION, preview=False)["columns"]] == [
        "qa__orders_region",
        "total",
    ]
