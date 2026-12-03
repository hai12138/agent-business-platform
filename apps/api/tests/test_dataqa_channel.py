# ruff: noqa: E501, F811
"""dataqa-model/1 channel: provider guard branches and claim source of migration 0129."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import psycopg
from test_datasets import (
    CONSTRAINT,
    GUARD,
    STUB_GUARD,
    UP124,
    anchors_of_0114,
    stack,  # noqa: F401
)

ROOT = Path(__file__).resolve().parents[3]
UP129 = (ROOT / "migrations/platform/0129_dataqa_model_execution.up.sql").read_text()
DOWN129 = (ROOT / "migrations/platform/0129_dataqa_model_execution.down.sql").read_text()


def test_migration_0129_extends_the_guard_and_claim_sources_and_reverses(
    stack: SimpleNamespace,
) -> None:  # noqa: F811
    first = "DO $claim$" + UP124.split("DO $claim$", 1)[1]
    second = "DO $claim$" + UP129.split("DO $claim$", 1)[1]
    reverse = DOWN129.split("END $downgrade$;", 1)[1].split("DROP TABLE", 1)[0]
    with psycopg.connect(stack.meta, autocommit=True) as c:
        c.execute(STUB_GUARD.format(anchors=anchors_of_0114()))
        c.execute(first)
        before = c.execute(GUARD).fetchone()[0]  # type: ignore[index]
        c.execute(second)
        source = c.execute(GUARD).fetchone()[0]  # type: ignore[index]
        for needle in (
            "'dataqa-model/1'",
            "NEW.source='dataqa_model'",
            "'dataqa-model-context/1'",
            "platform_dataqa.model_call g",
            "platform_dataqa.model_call_result x",
        ):
            assert needle in source, needle
        assert source.count("NEW.source='dataqa_model' THEN") == 1
        assert (
            "'dataset-analysis/1'" in source and "NEW.source='dataset_analysis'" in source
        )  # 0124 stays
        constraint = c.execute(CONSTRAINT).fetchone()[0]  # type: ignore[index]
        assert all(
            f"'{name}'" in constraint
            for name in ("dataqa_model", "dataset_analysis", "process_analytics_model")
        )
        c.execute(second)  # re-running the guard patch is a no-op
        assert c.execute(GUARD).fetchone()[0] == source  # type: ignore[index]
        c.execute(reverse)
        after = c.execute(GUARD).fetchone()[0]  # type: ignore[index]
        assert "dataqa" not in after and after == before
        assert "dataqa_model" not in c.execute(CONSTRAINT).fetchone()[0]  # type: ignore[index]
