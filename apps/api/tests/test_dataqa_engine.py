# ruff: noqa: E501
"""问数 model: domain helpers, flattened views, real MetricFlow manifest, scoped execution."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from psycopg import sql
from test_analytics_postgres import ADMIN, with_params
from test_datasets import drop_database, new_database

from agent_platform_api.analytics.migrations import AnalyticsMigrationRunner
from agent_platform_api.analytics.roles import apply_roles
from agent_platform_api.dataqa.domain import (
    DataQaModel,
    RowRule,
    RowRuleSubject,
    dimensions,
    relation_problems,
    row_rule_scopes,
    suggest_relations,
)
from agent_platform_api.dataqa.engine import (
    DatasetFacts,
    QaError,
    QaExecutor,
    QueryFilter,
    QueryRequest,
    build_engine,
    canonical,
    create_views,
    dataqa_schema,
    descendants,
    group_by_name,
    manifest_documents,
)
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.relations import TargetSync
from agent_platform_api.datasets.storage import ExternalStorage


def definition(
    fields: list[tuple[str, str, str]], key: list[str], **extra: Any
) -> DatasetDefinition:
    return DatasetDefinition.model_validate(
        {
            "fields": [
                {"source_name": n, "label": n, "type": t, "role": r, **extra.get(n, {})}
                for n, t, r in fields
            ],
            "primary_key": key,
        }
    )


DEFS = {
    "readings": definition(
        [
            ("reading_id", "integer", "none"),
            ("equipment_id", "text", "none"),
            ("read_at", "datetime", "none"),
            ("temperature", "decimal", "measure"),
        ],
        ["reading_id"],
    ),
    "equipment": definition(
        [
            ("equipment_id", "text", "none"),
            ("category", "text", "dimension"),
            ("location", "text", "dimension"),
            ("department", "text", "dimension"),
            ("purchase_date", "date", "none"),
        ],
        ["equipment_id"],
    ),
    "departments": definition(
        [
            ("department", "text", "none"),
            ("manager", "text", "dimension"),
            ("cost_center", "text", "none"),
        ],
        ["department"],
    ),
    "cost_centers": definition(
        [
            ("cost_center", "text", "none"),
            ("region_name", "text", "dimension"),
            ("region", "text", "none"),
        ],
        ["cost_center"],
    ),
    "regions": definition(
        [("region", "text", "none"), ("director", "text", "dimension")], ["region"]
    ),
}
ALIASES = list(DEFS)
MODEL = DataQaModel.model_validate(
    {
        "datasets": [{"alias": a, "dataset_id": str(uuid.uuid4()), "revision": 1} for a in ALIASES],
        "relations": [
            {"from_alias": "readings", "from_fields": ["equipment_id"], "to_alias": "equipment"},
            {"from_alias": "equipment", "from_fields": ["department"], "to_alias": "departments"},
            {
                "from_alias": "departments",
                "from_fields": ["cost_center"],
                "to_alias": "cost_centers",
            },
            {"from_alias": "cost_centers", "from_fields": ["region"], "to_alias": "regions"},
        ],
        "metrics": [
            {
                "name": "avg_temp",
                "label": "平均温度",
                "kind": "avg",
                "dataset": "readings",
                "field": "readings.temperature",
            },
            {"name": "readings_count", "label": "读数数", "kind": "count", "dataset": "readings"},
            {"name": "equipment_count", "label": "设备数", "kind": "count", "dataset": "equipment"},
            {
                "name": "cold_count",
                "label": "冷库设备数",
                "kind": "count",
                "dataset": "equipment",
                "filters": [{"field": "equipment.category", "op": "eq", "value": "冷库"}],
            },
            {
                "name": "category_kinds",
                "label": "类别数",
                "kind": "count_distinct",
                "dataset": "equipment",
                "field": "equipment.category",
            },
            {
                "name": "cold_share",
                "label": "冷库占比",
                "kind": "ratio",
                "dataset": "equipment",
                "numerator": "cold_count",
                "denominator": "equipment_count",
            },
        ],
    }
)
DATA: dict[str, list[tuple[Any, ...]]] = {
    "regions": [("华东", "张总"), ("华北", "李总")],
    "cost_centers": [("CC1", "华东", "华东"), ("CC2", "华北", "华北")],
    "departments": [
        ("生产部", "王经理", "CC1"),
        ("仓储部", "赵经理", "CC1"),
        ("信息部", "钱经理", "CC2"),
    ],
}


@pytest.fixture
def lab() -> Iterator[SimpleNamespace]:
    assert ADMIN is not None
    name, dsn = new_database("dq")
    suffix = uuid.uuid4().hex[:8]
    writer, reader = f"dq_w_{suffix}", f"dq_r_{suffix}"
    try:
        AnalyticsMigrationRunner(dsn).up()
        apply_roles(
            ADMIN,
            dsn,
            name,
            writer_password="w" + suffix,
            reader_password="r" + suffix,
            writer=writer,
            reader=reader,
        )
        writer_dsn, reader_dsn = (
            with_params(dsn, user=writer, password="w" + suffix),
            with_params(dsn, user=reader, password="r" + suffix),
        )
        storage = ExternalStorage(writer_dsn)
        source = uuid.uuid4()
        facts: dict[str, DatasetFacts] = {}
        for item in MODEL.datasets:
            facts[item.alias] = DatasetFacts(
                item.alias,
                DEFS[item.alias],
                storage.ensure_table(source, item.dataset_id, 1, DEFS[item.alias]),
            )
        with psycopg.connect(writer_dsn, autocommit=True) as c:

            def put(alias: str, rows: list[tuple[Any, ...]]) -> None:
                info = facts[alias].table
                columns = [info.columns[f.source_name]["column"] for f in DEFS[alias].fields]
                statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(info.schema, info.table),
                    sql.SQL(", ").join(map(sql.Identifier, columns)),
                    sql.SQL(", ").join(sql.Placeholder() for _ in columns),
                )
                c.cursor().executemany(statement, rows)

            put("regions", DATA["regions"])
            put("cost_centers", [(a, b, r) for a, b, r in DATA["cost_centers"]])
            put("departments", DATA["departments"])
            equipment = [
                (
                    f"EQ-{i:02d}",
                    ("冷库", "服务器", "空调")[i % 3],
                    ("上海一厂", "苏州仓")[i % 2],
                    ("生产部", "仓储部", "信息部")[i % 3],
                    datetime(2020 + i % 4, 1, 1).date(),
                )
                for i in range(1, 13)
            ]
            put("equipment", equipment)
            readings = [
                (
                    i * 100 + g,
                    f"EQ-{i:02d}",
                    datetime(2026, 11, 10, tzinfo=UTC).replace(day=10 + g % 15),
                    10 + (i * 7 + g) % 9 + 0.5,
                )
                for i in range(1, 13)
                for g in range(30)
            ]
            put("readings", readings)
        schema = dataqa_schema(uuid.uuid4())
        with psycopg.connect(writer_dsn, autocommit=True) as c:
            kinds = create_views(c, schema, reader, MODEL, facts)
        engine = build_engine(manifest_documents(schema, MODEL, facts, kinds))
        yield SimpleNamespace(dsn=dsn, writer=writer_dsn, reader=reader, reader_dsn=reader_dsn, facts=facts, kinds=kinds, engine=engine, schema=schema, storage=storage,
                              executor=QaExecutor(reader_dsn, schema), info={a: facts[a].table for a in ALIASES})  # fmt: skip
    finally:
        drop_database(name)
        with psycopg.connect(ADMIN, autocommit=True) as admin:
            for role in (writer, reader):
                admin.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def truth(lab: SimpleNamespace, query: str) -> list[tuple[Any, ...]]:
    t = {a: sql.Identifier(i.schema, i.table).as_string() for a, i in lab.info.items()}
    with psycopg.connect(lab.writer) as c:
        return [tuple(r) for r in c.execute(query.format(**t)).fetchall()]


def match(a: list[tuple[Any, ...]], b: list[tuple[Any, ...]]) -> bool:
    key = lambda r: str(r[0])  # noqa: E731
    a, b = sorted(a, key=key), sorted(b, key=key)
    return len(a) == len(b) and all(
        all(
            (x == y) or (isinstance(x, int | float | Decimal_) and abs(float(x) - float(y)) < 1e-9)
            for x, y in zip(r, s, strict=True)
        )
        for r, s in zip(a, b, strict=True)
    )


from decimal import Decimal as Decimal_  # noqa: E402

CHAIN = "FROM {readings} r JOIN {equipment} e ON e.c_equipment_id = r.c_equipment_id JOIN {departments} d ON d.c_department = e.c_department JOIN {cost_centers} c ON c.c_cost_center = d.c_cost_center JOIN {regions} g ON g.c_region = c.c_region"


# -- domain ------------------------------------------------------------------------------------
def test_domain_validation_suggestions_and_relation_wiring() -> None:
    with pytest.raises(ValueError):
        DataQaModel.model_validate(
            {"datasets": [{"alias": "a", "dataset_id": str(uuid.uuid4()), "revision": 1}] * 2}
        )
    with pytest.raises(ValueError):
        DataQaModel.model_validate(
            {
                "datasets": [{"alias": "a", "dataset_id": str(uuid.uuid4()), "revision": 1}],
                "metrics": [{"name": "m", "label": "m", "kind": "sum", "dataset": "a"}],
            }
        )
    bare = DataQaModel(datasets=MODEL.datasets)
    suggested = {(r.from_alias, r.to_alias) for r in suggest_relations(bare, DEFS)}
    assert {
        ("readings", "equipment"),
        ("equipment", "departments"),
        ("departments", "cost_centers"),
        ("cost_centers", "regions"),
    } <= suggested
    assert ("equipment", "readings") not in suggested
    assert not {(r.from_alias, r.to_alias) for r in suggest_relations(MODEL, DEFS)} & {
        (r.from_alias, r.to_alias) for r in MODEL.relations
    }
    assert relation_problems(MODEL, DEFS, {a: TargetSync(0) for a in ALIASES}) == {}
    bad = relation_problems(
        MODEL,
        DEFS,
        {
            "equipment": TargetSync(2),
            "departments": None,
            "cost_centers": TargetSync(0),
            "regions": TargetSync(0),
        },
    )
    assert bad == {
        ("readings", "equipment"): ["target_keys_not_unique"],
        ("equipment", "departments"): ["target_not_synced"],
    }
    assert {(a, n, k) for a, n, k in dimensions(MODEL, DEFS)} >= {
        ("equipment", "category", "time" if False else "category"),
        ("readings", "read_at", "time"),
        ("equipment", "purchase_date", "time"),
    }
    rules = [
        RowRule(
            subject=RowRuleSubject(kind="person", id=uuid.uuid4()),
            field="equipment.location",
            values=("上海一厂",),
        ),
        RowRule(
            subject=RowRuleSubject(kind="org_unit", id=uuid.uuid4()),
            field="equipment.location",
            values=("苏州仓", "上海一厂"),
        ),
    ]
    assert row_rule_scopes(MODEL, rules) == {"equipment": {"location": ["上海一厂", "苏州仓"]}}
    assert descendants(MODEL)["readings"] == ["equipment", "departments", "cost_centers", "regions"]
    assert (
        group_by_name("equipment.category", "readings") == "t_readings__equipment_category"
        and canonical("readings.read_at__month") == "qa__readings_read_at__month"
    )
    cyc = DataQaModel.model_validate(
        {
            **MODEL.model_dump(mode="json"),
            "relations": [
                *MODEL.model_dump(mode="json")["relations"],
                {"from_alias": "regions", "from_fields": ["region"], "to_alias": "readings"},
            ],
        }
    )
    with pytest.raises(QaError, match="relation_cycle"):
        descendants(cyc)


# -- views, manifest, queries --------------------------------------------------------------------
def test_views_are_flat_readable_by_the_reader_only_through_the_qa_schema(
    lab: SimpleNamespace,
) -> None:
    assert (
        lab.kinds["readings"]["regions_director"] == "text"
        and "equipment_location" in lab.kinds["readings"]
    )
    assert "readings_temperature" not in lab.kinds["equipment"]  # no one-to-many columns
    with psycopg.connect(lab.reader_dsn) as c:
        assert c.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(lab.schema, "vf_readings"))
        ).fetchone() == (360,)
        info = lab.info["equipment"]
        with pytest.raises(psycopg.Error):
            c.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(info.schema, info.table)))
    with psycopg.connect(lab.writer) as c, pytest.raises(psycopg.Error):
        c.execute("SELECT analytics.create_qa_schema('public', %s)", (lab.reader,))
    with psycopg.connect(lab.writer) as c, pytest.raises(psycopg.Error):
        c.execute("SELECT analytics.create_qa_schema('qa_x', 'postgres')")


@pytest.mark.parametrize(
    ("hops", "reference", "ground"),
    [
        (
            1,
            "equipment.category",
            "SELECT e.c_category, avg(r.c_temperature) " + CHAIN + " GROUP BY 1",
        ),
        (
            2,
            "departments.manager",
            "SELECT d.c_manager, avg(r.c_temperature) " + CHAIN + " GROUP BY 1",
        ),
        (
            3,
            "cost_centers.region_name",
            "SELECT c.c_region_name, avg(r.c_temperature) " + CHAIN + " GROUP BY 1",
        ),
        (
            4,
            "regions.director",
            "SELECT g.c_director, avg(r.c_temperature) " + CHAIN + " GROUP BY 1",
        ),
    ],
)
def test_one_to_four_hops_match_direct_sql(
    lab: SimpleNamespace, hops: int, reference: str, ground: str
) -> None:
    outcome = lab.executor.query(
        lab.engine, MODEL, lab.kinds, QueryRequest(("avg_temp",), (reference,))
    )
    assert outcome.rows and match(outcome.rows, truth(lab, ground)), hops


def test_cross_table_measures_ratio_filters_and_fan_out_refusal(lab: SimpleNamespace) -> None:
    both = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(("equipment_count", "avg_temp"), ("departments.department",)),
    )
    ground = truth(
        lab,
        "SELECT a.c_department, a.n, b.t FROM (SELECT c_department, count(*) n FROM {equipment} GROUP BY 1) a LEFT JOIN (SELECT e.c_department, avg(r.c_temperature) t FROM {readings} r JOIN {equipment} e ON e.c_equipment_id = r.c_equipment_id GROUP BY 1) b USING (c_department)",
    )
    cols = both.columns
    ordered = [
        (
            r[cols.index("qa__departments_department")],
            r[cols.index("equipment_count")],
            r[cols.index("avg_temp")],
        )
        for r in both.rows
    ]
    assert match(ordered, ground) and sorted(r[1] for r in ordered) == [
        4,
        4,
        4,
    ]  # not multiplied by readings
    share = lab.executor.query(
        lab.engine, MODEL, lab.kinds, QueryRequest(("cold_share",), ("departments.manager",))
    )
    expected = truth(
        lab,
        "SELECT d.c_manager, sum(CASE WHEN e.c_category = '冷库' THEN 1 ELSE 0 END)::numeric / count(*) FROM {equipment} e JOIN {departments} d ON d.c_department = e.c_department GROUP BY 1",
    )
    assert match(share.rows, expected)
    filtered = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(
            ("equipment_count",),
            ("equipment.category",),
            (QueryFilter("equipment.location", "eq", "上海一厂"),),
        ),
    )
    assert match(
        filtered.rows,
        truth(
            lab,
            "SELECT c_category, count(*) FROM {equipment} WHERE c_location = '上海一厂' GROUP BY 1",
        ),
    )
    with pytest.raises(QaError, match="query_unreachable"):
        lab.executor.query(
            lab.engine,
            MODEL,
            lab.kinds,
            QueryRequest(("equipment_count",), ("readings.temperature",)),
        )
    with pytest.raises(QaError, match="metric_unknown"):
        lab.executor.query(lab.engine, MODEL, lab.kinds, QueryRequest(("nope",)))
    with pytest.raises(QaError, match="filter_field_unknown"):
        lab.executor.query(
            lab.engine,
            MODEL,
            lab.kinds,
            QueryRequest(("equipment_count",), (), (QueryFilter("equipment.ghost", "eq", "x"),)),
        )


def test_row_rules_match_none_unconfigured_and_union(lab: SimpleNamespace) -> None:
    base = QueryRequest(("avg_temp",), ("regions.director",))
    unscoped = lab.executor.query(lab.engine, MODEL, lab.kinds, base)
    assert len(unscoped.rows) == 2  # no rule configured: all rows
    one = lab.executor.query(
        lab.engine, MODEL, lab.kinds, base, row_values={"equipment": {"location": ["上海一厂"]}}
    )
    ground = truth(
        lab,
        "SELECT g.c_director, avg(r.c_temperature) "
        + CHAIN
        + " WHERE e.c_location = '上海一厂' GROUP BY 1",
    )
    assert match(one.rows, ground) and all(r[0] is not None for r in one.rows)
    both = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        base,
        row_values={"equipment": {"location": ["上海一厂", "苏州仓"]}},
    )
    assert match(both.rows, unscoped.rows)
    via_dimension = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(("equipment_count",), ("equipment.category",)),
        row_values={"departments": {"manager": ["王经理"]}},
    )
    assert match(
        via_dimension.rows,
        truth(
            lab,
            "SELECT e.c_category, count(*) FROM {equipment} e JOIN {departments} d ON d.c_department = e.c_department WHERE d.c_manager = '王经理' GROUP BY 1",
        ),
    )
    empty = lab.executor.query(lab.engine, MODEL, lab.kinds, base, no_rows=True)
    assert empty.rows == []  # rules configured but none matches the caller
    nothing = lab.executor.query(
        lab.engine, MODEL, lab.kinds, base, row_values={"equipment": {"location": ["不存在"]}}
    )
    assert nothing.rows == []
    hostile = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        base,
        row_values={"equipment": {"location": ["上海一厂') OR (1=1"]}},
    )
    assert hostile.rows == []


def test_masking_data_as_of_and_row_cap(lab: SimpleNamespace) -> None:
    stamp = datetime(2026, 12, 3, tzinfo=UTC)
    outcome = lab.executor.query(
        lab.engine,
        MODEL,
        lab.kinds,
        QueryRequest(("equipment_count",), ("equipment.category",)),
        classifications={"qa__equipment_category": "Restricted", "equipment_count": "Public"},
        data_as_of=stamp,
    )
    assert (
        outcome.masked_columns == ["qa__equipment_category"]
        and outcome.data_as_of == stamp
        and outcome.duration_ms >= 0
    )
    with pytest.raises(QaError, match="row_limit"):
        lab.executor.query(
            lab.engine,
            MODEL,
            lab.kinds,
            QueryRequest(("avg_temp",), ("equipment.equipment_id",), limit=3),
        )


def test_a_duplicated_target_key_refuses_the_views(lab: SimpleNamespace) -> None:
    keyless = definition(
        [
            ("department", "text", "none"),
            ("manager", "text", "dimension"),
            ("cost_center", "text", "none"),
        ],
        [],
    )
    info = lab.storage.ensure_table(uuid.uuid4(), uuid.uuid4(), 1, keyless)
    with psycopg.connect(lab.writer, autocommit=True) as c:
        c.execute(
            sql.SQL(
                "INSERT INTO {} (c_department, c_manager, c_cost_center) VALUES ('生产部','a','CC1'),('生产部','b','CC1')"
            ).format(sql.Identifier(info.schema, info.table))
        )
    facts = dict(lab.facts)
    facts["departments"] = DatasetFacts(
        "departments",
        DEFS["departments"],
        type(info)(
            info.schema,
            info.table,
            1,
            {k: {**v} for k, v in lab.facts["departments"].table.columns.items() if True} | {},
        ),
    )  # noqa: SLF001
    swapped = type(info)(info.schema, info.table, 1, lab.facts["departments"].table.columns)
    facts["departments"] = DatasetFacts("departments", DEFS["departments"], swapped)
    with (
        psycopg.connect(lab.writer, autocommit=True) as c,
        pytest.raises(QaError, match="relation_target_not_unique"),
    ):
        create_views(c, dataqa_schema(uuid.uuid4()), lab.reader, MODEL, facts)


# -- regression: the live shape (one-letter aliases, datetime time field, decimal measures) -------------
LIVE_READINGS = definition(
    [("reading_id", "integer", "none"), ("equipment_id", "text", "dimension"), ("read_at", "datetime", "none"), ("temperature", "decimal", "measure"), ("humidity", "decimal", "measure")],
    ["reading_id"],
)  # fmt: skip
LIVE_EQUIPMENT = definition(
    [("equipment_id", "text", "none"), ("name", "text", "dimension"), ("category", "text", "dimension"), ("location", "text", "dimension"), ("department", "text", "dimension"), ("status", "text", "dimension"), ("purchase_date", "date", "none")],
    ["equipment_id"],
)  # fmt: skip
LIVE_MODEL = DataQaModel.model_validate(
    {
        "datasets": [
            {"alias": "r", "dataset_id": str(uuid.uuid4()), "revision": 1},
            {"alias": "e", "dataset_id": str(uuid.uuid4()), "revision": 2},
        ],
        "relations": [{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "e"}],
        "metrics": [
            {
                "name": "avg_temperature",
                "label": "平均温度",
                "kind": "avg",
                "dataset": "r",
                "field": "r.temperature",
                "time_field": "r.read_at",
            },
            {
                "name": "max_temperature",
                "label": "最高温度",
                "kind": "max",
                "dataset": "r",
                "field": "r.temperature",
                "time_field": "r.read_at",
            },
            {"name": "equipment_count", "label": "设备数量", "kind": "count", "dataset": "e"},
        ],
        "synonyms": [{"term": "温度", "target_kind": "metric", "target": "avg_temperature"}],
    }
)


def live_engine() -> tuple[Any, dict[str, dict[str, str]]]:
    from agent_platform_api.dataqa.engine import view_sql
    from agent_platform_api.datasets.storage import TableInfo

    sources = {"r": LIVE_READINGS, "e": LIVE_EQUIPMENT}
    facts = {
        alias: DatasetFacts(
            alias,
            d,
            TableInfo(
                "ext_x",
                "d_" + alias,
                1,
                {
                    f.source_name: {"column": "c_" + f.source_name, "type": f.type, "active": True}
                    for f in d.fields
                },
            ),
        )
        for alias, d in sources.items()
    }
    kinds = {alias: view_sql("qa_x", alias, LIVE_MODEL, facts)[1] for alias in sources}
    return build_engine(
        manifest_documents("qa_x", LIVE_MODEL, facts, kinds), ["avg_temperature"]
    ), kinds


def test_live_shape_builds_a_valid_manifest_and_compiles_every_reported_query() -> None:
    from metricflow.engine.metricflow_engine import MetricFlowQueryRequest

    engine, kinds = live_engine()
    assert kinds["r"]["e_category"] == "text" and kinds["r"]["r_temperature"] == "decimal"
    for metrics, fact, reference in (
        (["avg_temperature", "max_temperature"], "r", "e.category"),
        (["equipment_count"], "e", "e.location"),
        (["avg_temperature"], "r", "e.department"),
    ):
        name = group_by_name(reference, fact)
        sql_text = str(
            engine.explain(
                MetricFlowQueryRequest.create(metric_names=metrics, group_by_names=[name])
            ).sql_statement.sql
        )
        assert "qa_x" in sql_text


def test_a_rejected_manifest_gives_a_short_chinese_reason_without_internals(
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken: list[dict[str, Any]] = [
        {
            "project_configuration": {
                "time_spine_table_configurations": [
                    {"location": "analytics_views.time_spine", "column_name": "ds", "grain": "day"}
                ]
            }
        },
        {
            "semantic_model": {
                "name": "sm_x",
                "node_relation": {"schema_name": "s", "alias": "v"},
                "entities": [{"name": "r", "type": "primary", "expr": "a"}],
                "dimensions": [],
            }
        },
    ]
    with caplog.at_level("WARNING"), pytest.raises(QaError) as raised:
        build_engine(broken, ["avg_temperature", "r"])
    assert raised.value.code == "manifest_invalid"
    assert (
        "名称格式" in raised.value.message
        and "SELECT" not in raised.value.message
        and "dataqa.yaml" not in raised.value.message
    )
    assert (
        "涉及" in raised.value.message and "does not match" in caplog.text
    )  # the raw issue is only logged


def test_save_time_reference_validation_codes() -> None:
    from agent_platform_api.dataqa.validation import MESSAGES, describe, reference_problems

    base = LIVE_MODEL.model_dump(mode="json")
    defs = {"r": LIVE_READINGS, "e": LIVE_EQUIPMENT}
    assert reference_problems(LIVE_MODEL, defs) == []

    def changed(**patch: Any) -> dict[str, Any]:
        return {**base, **patch}

    def metric(**patch: Any) -> list[dict[str, Any]]:
        return [{**base["metrics"][0], **patch}, *base["metrics"][1:]]

    for patch, code in (
        (changed(metrics=metric(field="temperature")), "metric_field_invalid"),
        (changed(metrics=metric(field="x.temperature")), "metric_field_invalid"),
        (changed(metrics=metric(time_field="read_at")), "time_field_invalid"),
        (changed(metrics=metric(filters=[{"field": "category", "op": "eq", "value": "a"}])), "filter_field_invalid"),
        (changed(metrics=metric(dataset="zz")), "metric_dataset_unknown"),
        (changed(row_rules=[{"subject": {"kind": "person", "id": str(uuid.uuid4())}, "field": "location", "values": ["a"]}]), "row_rule_field_invalid"),
        (changed(synonyms=[{"term": "温度", "target_kind": "metric", "target": "nope"}]), "synonym_target_invalid"),
        (changed(synonyms=[{"term": "类别", "target_kind": "dimension", "target": "category"}]), "synonym_target_invalid"),
        (changed(relations=[{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "q"}]), "relation_alias_unknown"),
        (changed(relations=[{"from_alias": "r", "from_fields": ["equipment_id"], "to_alias": "r"}]), "relation_alias_unknown"),
        (changed(metrics=[*base["metrics"], {"name": "share", "label": "比", "kind": "ratio", "dataset": "e", "numerator": "avg_temperature", "denominator": "equipment_count"}]), "ratio_part_invalid"),
        (changed(metrics=metric(name="x")), "String should have at least 2"),
        (changed(datasets=[{**base["datasets"][0], "alias": "r_"}, base["datasets"][1]]), "String should match"),
    ):  # fmt: skip
        with pytest.raises(ValueError) as raised:
            DataQaModel.model_validate(patch)
        assert code in str(raised.value), code
        if code in MESSAGES:
            assert describe([code]) == MESSAGES[code]
    unknown = DataQaModel.model_validate(
        changed(
            metrics=metric(
                field="r.nothing",
                filters=[{"field": "e.ghost", "op": "eq", "value": 1}],
                time_field="e.ghost",
            )
        )
    )
    found = reference_problems(unknown, defs)
    assert found == [
        "metric_field_unknown:avg_temperature",
        "time_field_unknown:avg_temperature",
        "filter_field_unknown:avg_temperature",
    ]
    only_e = DataQaModel.model_validate(changed(relations=[], metrics=metric(field="e.category")))
    assert reference_problems(only_e, defs) == ["metric_field_unreachable:avg_temperature"]
    related = DataQaModel.model_validate(changed(metrics=metric(field="e.category")))
    assert reference_problems(related, defs) == []  # reachable through the relation
    assert (
        describe(["metric_field_unknown:avg_temperature"])
        == "指标的字段在数据集中不存在（avg_temperature）"
    )
    row = DataQaModel.model_validate(
        changed(
            row_rules=[
                {
                    "subject": {"kind": "person", "id": str(uuid.uuid4())},
                    "field": "e.nothing",
                    "values": ["a"],
                }
            ]
        )
    )
    assert reference_problems(row, defs) == ["row_rule_field_unknown:e.nothing"]
    syn = DataQaModel.model_validate(
        changed(synonyms=[{"term": "类别", "target_kind": "dimension", "target": "e.nothing"}])
    )
    assert reference_problems(syn, defs) == ["synonym_field_unknown:类别"]
    rel = DataQaModel.model_validate(
        changed(relations=[{"from_alias": "r", "from_fields": ["nope"], "to_alias": "e"}])
    )
    assert reference_problems(rel, defs) == ["relation_field_unknown:r→e"]
    dotted = DataQaModel.model_validate(
        changed(
            row_rules=[
                {
                    "subject": {"kind": "person", "id": str(uuid.uuid4())},
                    "field": "e.category",
                    "values": ["a"],
                }
            ]
        )
    )
    assert reference_problems(dotted, defs) == []
