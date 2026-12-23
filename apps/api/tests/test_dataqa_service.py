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
                "time_field": "orders.created_at",
            },
            {
                "name": "rows",
                "label": "行数",
                "kind": "count",
                "dataset": "orders",
                "time_field": "orders.created_at",
            },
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
        c.execute("ALTER TABLE platform_dataqa.query_ledger ADD COLUMN conversation_id uuid NULL")
        c.execute((ROOT / "migrations/platform/0132_dataqa_live_ledger.up.sql").read_text())
        c.execute((ROOT / "migrations/platform/0133_dataqa_explore.up.sql").read_text())
        c.execute((ROOT / "migrations/platform/0140_dataqa_process_ledger_path.up.sql").read_text())
        c.execute(
            (ROOT / "migrations/platform/0141_dataqa_ledger_process_sources.up.sql").read_text()
        )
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
    # a classified column: the page still refuses to filter on it, the agent's query does not
    on_secret = QueryInput(
        metrics=["rows"],
        group_by=["orders.secret"],
        filters=[FilterInput(field="orders.secret", op="ne", value="nothing")],
    )
    with pytest.raises(QaError, match="filter_field_restricted"):
        app.query(BUSINESS, on_secret, preview=False)
    asked = app.query(BUSINESS, on_secret, preview=False, for_model=True)
    assert asked["rows"] and all(row[0] for row in asked["rows"])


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
        ("GET", f"/v1/data-qa/models/{one}/process-sources"),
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


# -- E3b: AI draft, accuracy test, publish gate ------------------------------------------------------
UP129 = (ROOT / "migrations/platform/0129_dataqa_model_execution.up.sql").read_text()


class FakePort:
    def __init__(self, proposal: Any = None, chooser: Any = None) -> None:
        self.proposal, self.chooser = proposal, chooser
        self.descriptions: list[dict[str, Any]] = []
        self.tools: list[dict[str, Any]] = []

    def registry(self) -> tuple[uuid.UUID | None, str | None]:
        return uuid.UUID(int=9), "2"

    def draft(
        self, description: dict[str, Any], actor: uuid.UUID, business: uuid.UUID
    ) -> dict[str, Any]:
        self.descriptions.append(description)
        proposal: dict[str, Any] = self.proposal
        return proposal

    def choose(
        self,
        question: str,
        tool: dict[str, Any],
        glossary: dict[str, Any],
        actor: uuid.UUID,
        business: uuid.UUID,
        run: uuid.UUID | None,
    ) -> Any:

        self.tools.append(tool)
        return self.chooser(question)


def qa_world(lab: SimpleNamespace, content_patch: dict[str, Any], port: Any) -> SimpleNamespace:
    from agent_platform_api.dataqa.runs import QaRuns
    from agent_platform_api.dataqa.worker import DataQaWorker

    with psycopg.connect(lab.meta, autocommit=True) as c:
        if c.execute("SELECT to_regclass('platform_dataqa.draft_request')").fetchone() == (None,):
            c.execute(UP129.split("DO $claim$")[0])
    blueprint = Blueprint.model_validate(
        {
            "metadata": {"name": "订单问数", "purpose": "测试"},
            "kind": "data_qa",
            "data_qa": {**lab.body, **content_patch},
        }
    )
    runs = QaRuns(lab.meta)
    user = uuid.uuid4()
    modeling = FakeModeling(blueprint)
    app = DataQaApplication(
        FakeAccess(  # type: ignore[arg-type]
            principal(user), rows=[reader_rule({"kind": "person", "user_ids": [str(user)]})]
        ),
        modeling,  # type: ignore[arg-type]
        lab.publications,
        lab.viewsets,
        lab.facts,
        lab.ledger,
        lab.syncing.reader_dsn,
        runs=runs,
    )
    worker = DataQaWorker(
        runs,
        modeling.service,
        lab.facts,
        lambda _id: "订单",
        lab.viewsets,
        lab.syncing.reader_dsn,
        lambda: port,
    )
    return SimpleNamespace(
        app=app, worker=worker, runs=runs, blueprint=blueprint, modeling=modeling
    )


def positives(count: int) -> list[dict[str, Any]]:
    cases = [
        {
            "question": f"各区域合计 {i}",
            "negative": False,
            "expected": {"metrics": ["total"], "group_by": ["orders.created_at__month"]},
        }
        for i in range(count)
    ]
    cases[1] = {"question": "行数是多少", "negative": False, "expected": {"metrics": ["rows"]}}
    return cases


def test_ai_draft_sends_the_dictionary_only_and_validates_each_item(lab: SimpleNamespace) -> None:
    proposal = {
        "metrics": [
            {
                "name": "max_amount",
                "label": "最大金额",
                "kind": "max",
                "dataset": "orders",
                "field": "orders.amount",
                "filters": None,
            },
            {"name": "bad", "label": "x", "kind": "sum", "dataset": "orders", "field": "amount"},
        ],
        "synonyms": [{"term": "金额", "target_kind": "metric", "target": "total"}],
        "examples": [
            {
                "question": "各区域合计",
                "negative": False,
                "expected": {"metrics": ["total"], "group_by": ["orders.created_at__month"]},
            },
            {"question": "天气", "negative": True},
        ],
    }
    port = FakePort(proposal)
    world = qa_world(lab, {}, port)
    request = world.app.request_draft(BUSINESS)
    assert request["state"] == "queued"
    with pytest.raises(Exception, match="job_already_open"):
        world.app.request_draft(BUSINESS)
    assert world.worker.run_once(1) == 1
    done = world.app.latest_draft(BUSINESS)
    assert done is not None and done["state"] == "completed" and done["raw_output"] == proposal
    assert [m["name"] for m in done["result"]["items"]["metrics"]] == ["max_amount"] and len(
        done["result"]["invalid"]
    ) == 1
    assert done["result"]["model"]["revision"] == "2"
    sent = repr(port.descriptions[0])
    for forbidden in (
        "stats",
        "most_common",
        "password",
        "127.0.0.1",
        "host",
        "credential",
        str(lab.syncing.dataset.id),
    ):
        assert forbidden not in sent
    assert port.descriptions[0]["datasets"][0]["fields"][0]["reference"].startswith("orders.")
    bad = FakePort(
        {
            "metrics": [
                {"name": "x", "label": "y", "kind": "sum", "dataset": "orders", "field": "nope"}
            ]
        }
    )
    world2 = qa_world(lab, {}, bad)
    assert (world2.runs.latest_draft(BUSINESS) or {})["state"] == "completed"
    world2.runs.enqueue_draft(BUSINESS, 1, uuid.uuid4())
    world2.worker.run_once(1)
    failed = world2.runs.latest_draft(BUSINESS)
    assert (
        failed is not None
        and failed["state"] == "failed"
        and failed["error_code"] == "proposal_invalid"
        and failed["raw_output"] is not None
    )
    nobody = qa_world(lab, {}, None)
    nobody.app.request_draft(BUSINESS)
    nobody.worker.run_once(1)
    assert (nobody.runs.latest_draft(BUSINESS) or {})["error_code"] == "dataqa_model_unavailable"


def test_accuracy_test_scores_the_version_and_gates_publishing(lab: SimpleNamespace) -> None:
    from agent_platform_api.dataqa.evaluation import Choice

    cases = [*positives(10), {"question": "明天天气", "negative": True}]
    regions = sorted({r[0] for r in source(lab, "SELECT DISTINCT region FROM public.orders")})
    rule = {
        "subject": {"kind": "person", "id": str(uuid.uuid4())},
        "field": "orders.region",
        "values": [regions[0]],
    }

    def perfect(question: str) -> Choice:
        if "天气" in question:
            return Choice(None, "无法回答")
        if "行数" in question:
            return Choice({"metrics": ["rows"]})
        return Choice({"metrics": ["total"], "group_by": ["orders.created_at__month"]})

    port = FakePort(chooser=perfect)
    world = qa_world(lab, {"examples": cases, "row_rules": [rule]}, port)
    with pytest.raises(QaError, match="gate_not_passed"):
        world.app.publish(BUSINESS, VERSION)  # no evidence yet
    run = world.app.request_evaluation(BUSINESS, VERSION)
    assert run["state"] == "queued"
    world.worker.run_once(1)
    finished = world.app.latest_evaluation(BUSINESS, VERSION)
    assert finished is not None and finished["state"] == "completed"
    assert (
        finished["selection_accuracy"] == 1.0
        and finished["numeric_ok"] is True
        and finished["permission_ok"] is True
    )
    assert (
        len(finished["cases"]) == 11
        and finished["cases"][-1]["negative"]
        and finished["model"]["registry_id"]
    )
    assert (
        port.tools
        and port.tools[0]["name"] == "query_data_qa"
        and "orders.created_at__month"
        in port.tools[0]["parameters"]["properties"]["group_by"]["items"]["enum"]
    )
    gate = world.app.gate(BUSINESS, VERSION)
    assert gate["passed"] is True and [f["ok"] for f in gate["facts"]] == [True] * 7
    assert world.app.publish(BUSINESS, VERSION)["kind"] == "data_qa_capability"
    # a model that picks wrongly fails the gate
    wrong = qa_world(
        lab,
        {"examples": cases, "row_rules": [rule]},
        FakePort(chooser=lambda q: Choice({"metrics": ["rows"]})),
    )
    wrong.app.request_evaluation(BUSINESS, VERSION)
    wrong.worker.run_once(1)
    latest = wrong.runs.latest_evaluation(VERSION)
    assert latest is not None and latest["selection_accuracy"] < 0.9
    assert not wrong.app.gate(BUSINESS, VERSION)["passed"]
    assert (wrong.runs.latest_completed(VERSION) or {})["id"] == latest["id"]

    # a failing model call keeps the run completed with failed cases, a broken run is recorded failed
    def boom(question: str) -> Choice:
        raise RuntimeError("down")

    broken = qa_world(lab, {"examples": cases}, FakePort(chooser=boom))
    broken.app.request_evaluation(BUSINESS, VERSION)
    broken.worker.run_once(1)
    failed_run = broken.runs.latest_evaluation(VERSION)
    assert failed_run is not None and failed_run["selection_accuracy"] == 0.0
    nobody = qa_world(lab, {"examples": cases}, None)
    nobody.app.request_evaluation(BUSINESS, VERSION)
    nobody.worker.run_once(1)
    assert (nobody.runs.latest_evaluation(VERSION) or {})[
        "error_code"
    ] == "dataqa_model_unavailable"


def test_new_routes_are_mapped() -> None:
    from agent_platform_api.authorization.http import _route

    one = str(uuid.uuid4())
    for method, path in (
        ("POST", f"/v1/data-qa/models/{one}/draft-requests"), ("GET", f"/v1/data-qa/models/{one}/draft-requests/latest"),
        ("POST", f"/v1/data-qa/models/{one}/evaluations"), ("GET", f"/v1/data-qa/models/{one}/evaluations/latest"), ("GET", f"/v1/data-qa/models/{one}/gate"),
    ):  # fmt: skip
        assert _route(method, path, b"").operation is None, (method, path)
    for method, path in (
        ("GET", f"/v1/data-qa/models/{one}/draft-requests"), ("POST", f"/v1/data-qa/models/{one}/draft-requests/latest"),
        ("PUT", f"/v1/data-qa/models/{one}/gate"), ("DELETE", f"/v1/data-qa/models/{one}/evaluations"),
    ):  # fmt: skip
        assert _route(method, path, b"").operation is not None, (method, path)


def test_worker_refuses_grain_filters_and_normalises_times(lab: SimpleNamespace) -> None:
    from agent_platform_api.dataqa.evaluation import Choice

    timed = {
        "question": "11 月合计",
        "negative": False,
        "expected": {
            "metrics": ["total"],
            "start": "2026-11-01T00:00:00+08:00",
            "end": "2026-11-30T23:59:59+08:00",
        },
    }
    grained = {"question": "按年过滤", "negative": False, "expected": {"metrics": ["total"]}}

    def chooser(question: str) -> Choice:
        if "11 月" in question:
            return Choice(
                {"metrics": ["total"], "start": "2026-11-01", "end": "2026-11-30"}
            )  # date-only, platform time
        return Choice(
            {
                "metrics": ["total"],
                "filters": [{"field": "orders.created_at__year", "op": "eq", "value": 2026}],
            }
        )

    world = qa_world(lab, {"examples": [timed, grained]}, FakePort(chooser=chooser))
    world.app.request_evaluation(BUSINESS, VERSION)
    world.worker.run_once(1)
    run = world.runs.latest_evaluation(VERSION)
    assert run is not None and run["state"] == "completed"
    first, second = run["cases"]
    print("CASE", first)
    assert first["selection_ok"] is True and first["numeric_ok"] is True and first["detail"] == ""
    assert (
        first["chosen"]["start"] == "2026-11-01T00:00:00+08:00"
        and first["chosen"]["end"] == "2026-11-30T23:59:59+08:00"
    )
    assert second["selection_ok"] is False and second["numeric_ok"] is None
    assert second["detail"] == "选择了无效的过滤字段 orders.created_at__year"
