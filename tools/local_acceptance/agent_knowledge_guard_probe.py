"""Render rollback-only SQL for the approved 0078 shape guard; never connects to a database."""

from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
UP = ROOT / "migrations/platform/0078_agent_published_knowledge_guard.up.sql"


def reference_guard_expression(sql: str) -> str:
    match = re.search(
        r"\n        OR (\(CASE\n.*?\n            END\)) THEN\n"
        r"        RAISE EXCEPTION 'runtime test claim source mismatch'",
        sql,
        flags=re.DOTALL,
    )
    if match is None or sql.count("AS knowledge_refs(reference)") != 2:
        raise ValueError("knowledge_reference_guard_shape_changed")
    return match.group(1)


def reference_cases() -> tuple[tuple[str, object, bool], ...]:
    """Expected reject decisions; no emulation of the SQL predicate."""
    reference = {"resource_id": "12345678-abcd-4321-9876-123456789abc", "version": "1"}

    def version(references: object) -> dict[str, object]:
        return {"configuration": {"extra_knowledge": references}}

    cases: list[tuple[str, object, bool]] = [
        ("empty_legacy", version([]), False),
        ("exact_reference", version([reference]), False),
        ("same_asset_distinct_revision", version([reference, reference | {"version": "2"}]), False),
        ("maximum_revision", version([reference | {"version": "999999999"}]), False),
        ("missing_configuration", {}, True),
        ("missing_references", {"configuration": {}}, True),
        ("null_references", version(None), True),
        ("object_references", version({}), True),
        ("string_references", version("[]"), True),
        ("number_references", version(1), True),
        ("null_item", version([None]), True),
        ("string_item", version(["reference"]), True),
        ("array_item", version([[]]), True),
        ("number_item", version([1]), True),
        ("empty_object", version([{}]), True),
        ("missing_id", version([{"version": "1"}]), True),
        ("missing_revision", version([{"resource_id": reference["resource_id"]}]), True),
        ("extra_field", version([reference | {"extra": None}]), True),
        ("numeric_id", version([reference | {"resource_id": 1}]), True),
        ("null_id", version([reference | {"resource_id": None}]), True),
        (
            "uppercase_id",
            version([reference | {"resource_id": reference["resource_id"].upper()}]),
            True,
        ),
        ("unhyphenated_id", version([reference | {"resource_id": "a" * 32}]), True),
        ("invalid_id", version([reference | {"resource_id": "g" * 36}]), True),
        ("duplicate", version([reference, reference]), True),
    ]
    for label, value in (
        ("numeric", 1),
        ("null", None),
        ("zero", "0"),
        ("negative", "-1"),
        ("leading_zero", "01"),
        ("plus", "+1"),
        ("space", " 1"),
        ("decimal", "1.0"),
        ("unicode", "１"),
        ("too_large", "1000000000"),
        ("empty", ""),
        ("sql_text", "1' OR true --"),
    ):
        invalid_reference: dict[str, object] = dict(reference)
        invalid_reference["version"] = value
        cases.append((f"{label}_revision", version([invalid_reference]), True))
    for size in (100, 101):
        refs = [{"resource_id": str(UUID(int=index + 1)), "version": "1"} for index in range(size)]
        cases.append((f"count_{size}", version(refs), size > 100))
    return tuple(cases)


def render_reference_probe_sql(sql: str | None = None) -> str:
    expression = reference_guard_expression(UP.read_text() if sql is None else sql)
    values = []
    for label, value, rejected in reference_cases():
        literal = json.dumps(value, ensure_ascii=False).replace("'", "''")
        values.append(f"('{label}', '{literal}'::jsonb, {'true' if rejected else 'false'})")
    rows = ",\n            ".join(values)
    return f"""-- Expression probe only: no platform facts are inserted or changed.
BEGIN;
DO $probe$
DECLARE version jsonb; rejected boolean; sample record; checked integer := 0;
BEGIN
    FOR sample IN SELECT * FROM (VALUES
            {rows}
        ) AS cases(label, value, expected_rejection)
    LOOP
        version := sample.value;
        rejected := {expression};
        IF rejected IS DISTINCT FROM sample.expected_rejection THEN
            RAISE EXCEPTION 'knowledge reference shape mismatch: %', sample.label
                USING ERRCODE='23514';
        END IF;
        checked := checked + 1;
    END LOOP;
    RAISE NOTICE 'knowledge reference shape cases passed: %', checked;
END; $probe$;
ROLLBACK;
"""


if __name__ == "__main__":
    print(render_reference_probe_sql(), end="")
