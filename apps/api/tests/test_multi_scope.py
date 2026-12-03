# ruff: noqa: E501
"""Multi-table row scopes: push-down along relations, refusals, structured filters, null-group guard."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Any

import psycopg
import pytest
from test_datasets import drop_database, new_database

from agent_platform_api.analytics.multi_scope import (
    Condition,
    Relation,
    Scope,
    ScopeError,
    ScopeGuard,
    ScopeInjector,
    condition_expression,
)

SETUP = """
CREATE SCHEMA demo;
CREATE TABLE demo.regions(region text PRIMARY KEY, director text);
CREATE TABLE demo.cost_centers(cost_center text PRIMARY KEY, region text NOT NULL REFERENCES demo.regions);
CREATE TABLE demo.departments(department text PRIMARY KEY, manager text NOT NULL, cost_center text NOT NULL REFERENCES demo.cost_centers);
CREATE TABLE demo.equipment(equipment_id text PRIMARY KEY, location text NOT NULL, department text NOT NULL REFERENCES demo.departments);
CREATE TABLE demo.sensor_readings(reading_id int PRIMARY KEY, equipment_id text NOT NULL REFERENCES demo.equipment, read_at timestamptz NOT NULL, temperature numeric NOT NULL);
INSERT INTO demo.regions VALUES ('华东','张总'),('华北','李总');
INSERT INTO demo.cost_centers VALUES ('CC1','华东'),('CC2','华北');
INSERT INTO demo.departments VALUES ('生产部','王经理','CC1'),('仓储部','赵经理','CC1'),('信息部','钱经理','CC2');
INSERT INTO demo.equipment SELECT 'EQ-' || lpad(i::text, 2, '0'), (ARRAY['上海一厂','苏州仓'])[i % 2 + 1], (ARRAY['生产部','仓储部','信息部'])[i % 3 + 1] FROM generate_series(1, 12) i;
INSERT INTO demo.sensor_readings SELECT row_number() OVER (), e.equipment_id, timestamptz '2026-11-10 00:00+08' + g * interval '12 hours', 10 + (ascii(right(e.equipment_id, 1)) % 7) + g % 5 FROM demo.equipment e, generate_series(0, 39) g;
CREATE VIEW demo.equipment_enriched AS
  SELECT e.equipment_id, e.location, e.department, d.manager, d.cost_center, c.region, g.director
  FROM demo.equipment e JOIN demo.departments d USING (department) JOIN demo.cost_centers c USING (cost_center) JOIN demo.regions g USING (region);
"""
ALLOWED = {
    "sensor_readings",
    "equipment",
    "departments",
    "cost_centers",
    "regions",
    "equipment_enriched",
}
RELATIONS = (
    Relation("sensor_readings", ("equipment_id",), "equipment", ("equipment_id",)),
    Relation("equipment", ("department",), "departments", ("department",)),
    Relation("departments", ("cost_center",), "cost_centers", ("cost_center",)),
    Relation("cost_centers", ("region",), "regions", ("region",)),
)
# MetricFlow-shaped SQL: the fact table joins outward with LEFT JOIN
S2 = (
    'SELECT d.manager AS "equipment__department__manager", AVG(r.temperature) AS "avg_temperature" '
    "FROM demo.sensor_readings AS r LEFT OUTER JOIN demo.equipment AS e ON r.equipment_id = e.equipment_id "
    "LEFT OUTER JOIN demo.departments AS d ON e.department = d.department GROUP BY d.manager"
)
S5 = (
    "WITH cte AS (SELECT e.department AS department, e.equipment_id AS equipment_id FROM demo.equipment AS e), "
    "a AS (SELECT department, COUNT(*) AS equipment_count FROM cte GROUP BY department), "
    "b AS (SELECT e.department AS department, AVG(r.temperature) AS avg_temperature FROM demo.sensor_readings AS r "
    "LEFT OUTER JOIN demo.equipment AS e ON r.equipment_id = e.equipment_id GROUP BY e.department) "
    "SELECT COALESCE(a.department, b.department) AS department, a.equipment_count, b.avg_temperature FROM a FULL OUTER JOIN b ON a.department = b.department"
)
SCOPE = {
    "equipment": Scope((Condition("location", "eq", "上海一厂"),)),
    "sensor_readings": Scope((Condition("read_at", "gte", date(2026, 11, 20)),)),
}


@pytest.fixture
def conn() -> Iterator[psycopg.Connection[Any]]:
    name, dsn = new_database("ms")
    try:
        with psycopg.connect(dsn, autocommit=True) as c:
            c.execute(SETUP)
            yield c
    finally:
        drop_database(name)


def rows(c: psycopg.Connection[Any], query: str) -> tuple[list[str], list[tuple[Any, ...]]]:
    cur = c.execute(query)
    return [d.name for d in cur.description or []], sorted(cur.fetchall(), key=lambda r: str(r))


def same(a: list[tuple[Any, ...]], b: list[tuple[Any, ...]]) -> bool:
    return len(a) == len(b) and all(
        all(
            (x is None and y is None)
            or (x is not None and y is not None and (x == y or abs(float(x) - float(y)) < 1e-9))
            for x, y in zip(r, s, strict=True)
        )
        for r, s in zip(a, b, strict=True)
    )


GT_S2 = (
    "SELECT d.manager, AVG(r.temperature) FROM (SELECT * FROM demo.sensor_readings WHERE read_at >= '2026-11-20') r "
    "JOIN (SELECT * FROM demo.equipment WHERE location = '上海一厂') e USING (equipment_id) "
    "JOIN demo.departments d ON d.department = e.department GROUP BY d.manager"
)


def test_without_push_down_the_dimension_scope_leaks_into_a_null_group_and_the_guard_refuses(
    conn: psycopg.Connection[Any],
) -> None:
    control = ScopeInjector("demo", ALLOWED, SCOPE, relations=())  # no relation graph: the control
    columns, leaked = rows(conn, control.rewrite(S2))
    assert any(r[0] is None for r in leaked)  # out-of-scope readings aggregate under NULL
    _, truth = rows(conn, GT_S2)
    assert not same(leaked, truth)
    with pytest.raises(ScopeError, match="scope_violation"):
        ScopeGuard.from_nullable({"equipment__department__manager": False}).check(columns, leaked)
    ScopeGuard.from_nullable({"equipment__department__manager": True}).check(
        columns, leaked
    )  # nullable column: allowed


def test_push_down_equals_ground_truth_with_no_null_group(conn: psycopg.Connection[Any]) -> None:
    injector = ScopeInjector("demo", ALLOWED, SCOPE, RELATIONS)
    columns, scoped = rows(conn, injector.rewrite(S2))
    _, truth = rows(conn, GT_S2)
    assert same(scoped, truth) and all(r[0] is not None for r in scoped)
    ScopeGuard.from_nullable({"equipment__department__manager": False}).check(columns, scoped)
    gt5 = (
        "WITH a AS (SELECT department, count(*) c FROM demo.equipment WHERE location='上海一厂' GROUP BY 1), "
        "b AS (SELECT e.department, avg(r.temperature) t FROM (SELECT * FROM demo.sensor_readings WHERE read_at >= '2026-11-20') r "
        "JOIN (SELECT * FROM demo.equipment WHERE location='上海一厂') e USING (equipment_id) GROUP BY 1) "
        "SELECT a.department, a.c, b.t FROM a FULL JOIN b USING (department)"
    )
    _, two = rows(conn, injector.rewrite(S5))
    _, truth5 = rows(conn, gt5)
    assert same(two, truth5) and all(r[0] is not None for r in two)  # shared-CTE SQL stays safe


def test_scope_on_a_far_dimension_is_pushed_down_transitively(
    conn: psycopg.Connection[Any],
) -> None:
    far = {"regions": Scope((Condition("director", "eq", "张总"),))}
    injector = ScopeInjector("demo", ALLOWED, far, RELATIONS)
    _, scoped = rows(conn, injector.rewrite(S2))
    gt = (
        "SELECT d.manager, AVG(r.temperature) FROM demo.sensor_readings r JOIN demo.equipment e USING (equipment_id) "
        "JOIN demo.departments d ON d.department = e.department JOIN demo.cost_centers c ON c.cost_center = d.cost_center "
        "JOIN demo.regions g ON g.region = c.region WHERE g.director = '张总' GROUP BY d.manager"
    )
    _, truth = rows(conn, gt)
    assert same(scoped, truth) and {r[0] for r in scoped} == {"王经理", "赵经理"}


def test_push_down_through_a_prejoined_view(conn: psycopg.Connection[Any]) -> None:
    graph = (
        Relation("sensor_readings", ("equipment_id",), "equipment_enriched", ("equipment_id",)),
        Relation("equipment_enriched", ("department",), "departments", ("department",)),
    )
    scopes = {
        "departments": Scope((Condition("manager", "in", ["王经理", "钱经理"]),)),
        "equipment_enriched": Scope((Condition("location", "eq", "上海一厂"),)),
    }
    query = (
        'SELECT v.director AS "equipment__director", AVG(r.temperature) AS "avg_temperature" FROM demo.sensor_readings AS r '
        "LEFT OUTER JOIN demo.equipment_enriched AS v ON r.equipment_id = v.equipment_id GROUP BY v.director"
    )
    columns, scoped = rows(conn, ScopeInjector("demo", ALLOWED, scopes, graph).rewrite(query))
    gt = (
        "SELECT g.director, AVG(r.temperature) FROM demo.sensor_readings r JOIN demo.equipment e USING (equipment_id) "
        "JOIN demo.departments d ON d.department = e.department JOIN demo.cost_centers c ON c.cost_center = d.cost_center "
        "JOIN demo.regions g ON g.region = c.region WHERE e.location = '上海一厂' AND d.manager IN ('王经理','钱经理') GROUP BY g.director"
    )
    _, truth = rows(conn, gt)
    assert same(scoped, truth) and all(r[0] is not None for r in scoped)
    ScopeGuard(["equipment__director"]).check(columns, scoped)


def test_refusals_match_the_process_rewrite(conn: psycopg.Connection[Any]) -> None:
    injector = ScopeInjector("demo", ALLOWED, SCOPE, RELATIONS)
    for bad in (
        "SELECT * FROM demo.secrets",
        "SELECT * FROM public.equipment",
        "SELECT * FROM equipment",
        "DELETE FROM demo.equipment",
        "SELECT 1; SELECT 2",
        "SELECT * FROM pg_catalog.pg_class",
        "SELECT pg_sleep(1) FROM demo.equipment",
        "WITH x AS (SELECT * FROM demo.secrets) SELECT * FROM x",
        "SELECT * FROM information_schema.tables",
        "not sql at all (",
    ):
        with pytest.raises(ScopeError, match="query_invalid"):
            injector.rewrite(bad)
    assert "pg_sleep" not in ScopeInjector(
        "demo", ALLOWED, {}, allowed_functions={"pg_sleep"}
    ).rewrite("SELECT pg_sleep(0) FROM demo.equipment")
    with pytest.raises(ScopeError, match="scope_table_not_allowed"):
        ScopeInjector("demo", ALLOWED, {"secrets": Scope()})
    with pytest.raises(ScopeError, match="relation_cycle"):
        ScopeInjector(
            "demo",
            ALLOWED,
            {"equipment": Scope((Condition("location", "eq", "x"),))},
            (
                Relation("equipment", ("a",), "departments", ("a",)),
                Relation("departments", ("a",), "equipment", ("a",)),
            ),
        ).rewrite("SELECT 1 FROM demo.equipment")
    with pytest.raises(ScopeError, match="relation_table_not_allowed"):
        ScopeInjector(
            "demo", ALLOWED, {}, (Relation("equipment", ("a",), "secrets", ("a",)),)
        ).rewrite("SELECT 1 FROM demo.equipment")


def test_structured_filters_make_injection_attempts_safe_literals(
    conn: psycopg.Connection[Any],
) -> None:
    for attack in (
        "上海一厂') OR (1=1",
        "x'; DROP TABLE demo.equipment; --",
        "a\\' OR \\'1\\'=\\'1",
        '"; DELETE FROM demo.equipment; --',
    ):
        injector = ScopeInjector(
            "demo", ALLOWED, {"equipment": Scope((Condition("location", "eq", attack),))}, RELATIONS
        )
        rewritten = injector.rewrite("SELECT e.equipment_id FROM demo.equipment AS e")
        _, found = rows(conn, rewritten)
        assert found == []  # nothing matches the literal; the filter never widens
        assert "DROP" not in rewritten.split("WHERE", 1)[0]
    assert rows(conn, "SELECT count(*) FROM demo.equipment")[1] == [(12,)]
    odd = {"equipment": Scope((Condition('loc") OR (1=1', "eq", "x"),))}
    hostile = ScopeInjector("demo", ALLOWED, odd, RELATIONS).rewrite(
        "SELECT 1 FROM demo.equipment AS e"
    )
    with pytest.raises(psycopg.errors.UndefinedColumn):  # a quoted identifier, never SQL
        conn.execute(hostile)
    assert rows(conn, "SELECT count(*) FROM demo.equipment")[1] == [(12,)]
    for bad in (
        Condition("location", "like", "x"),  # type: ignore[arg-type]
        Condition("location", "eq", object()),
        Condition("location", "in", []),
        Condition("", "eq", "x"),
        Condition("location", "in", "abc"),
    ):
        with pytest.raises(ScopeError):
            condition_expression(bad)
    assert condition_expression(Condition("location", "is_null")).sql() == '"location" IS NULL'
    assert condition_expression(Condition("location", "not_null")).sql() == 'NOT "location" IS NULL'
    assert condition_expression(Condition("n", "gt", 5)).sql() == '"n" > 5'
    assert condition_expression(Condition("flag", "eq", True)).sql() == '"flag" = TRUE'
    assert "'it''s'" in condition_expression(Condition("c", "eq", "it's")).sql()
    assert (
        condition_expression(Condition("d", "gte", date(2026, 1, 2)))
        .sql()
        .startswith("\"d\" >= CAST('2026-01-02' AS DATE)")
    )


def test_guard_is_configurable_per_column() -> None:
    columns = ["manager", "region", "avg"]
    data = [("a", None, 1.0), (None, "x", 2.0)]
    ScopeGuard([]).check(columns, data)
    with pytest.raises(ScopeError, match="scope_violation"):
        ScopeGuard(["region"]).check(columns, data)
    with pytest.raises(ScopeError, match="scope_violation"):
        ScopeGuard.from_nullable({"manager": False, "region": True}).check(columns, data)
    ScopeGuard.from_nullable({"manager": True, "region": True, "avg": True}).check(columns, data)
    ScopeGuard(["manager"]).check(["manager"], [("a",), ("b",)])
