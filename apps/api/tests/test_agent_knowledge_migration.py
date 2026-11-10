"""Offline migration boundary proofs; no DSN, fixtures, engine, provider or database calls."""

import hashlib
import json
from pathlib import Path

import pytest
from tools.local_acceptance.agent_knowledge_guard_probe import (
    reference_cases,
    reference_guard_expression,
    render_reference_probe_sql,
)

ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = ROOT / "migrations/platform"
FUNCTION = "CREATE OR REPLACE FUNCTION platform_agent.runtime_test_claim_source_guard()"
OLD_CLAUSE = "version->'configuration'->'extra_knowledge' IS DISTINCT FROM '[]'::jsonb"
LEGACY_MANIFEST_HASH = "29658d991c641dd6056e739a56e81b344772c36b30078164f53205e7cc96f5da"


def function(text: str) -> str:
    start = text.index(FUNCTION)
    return text[start : text.index("END; $$;", start) + len("END; $$;")]


def test_only_knowledge_clause_changes_and_old_source_constraints_are_byte_exact() -> None:
    old = function((MIGRATIONS / "0040_agent_runtime_evidence.up.sql").read_text())
    up = (MIGRATIONS / "0078_agent_published_knowledge_guard.up.sql").read_text()
    assert function(up).replace(reference_guard_expression(up), OLD_CLAUSE) == old
    assert up.count("CREATE OR REPLACE FUNCTION") == 1
    assert "CREATE TABLE" not in up and "ALTER TABLE" not in up and "GRANT " not in up
    assert "platform_content" not in up


def test_down_restores_original_function_and_blocks_retained_knowledge_with_write_lock() -> None:
    old = function((MIGRATIONS / "0040_agent_runtime_evidence.up.sql").read_text())
    down = (MIGRATIONS / "0078_agent_published_knowledge_guard.down.sql").read_text()
    assert function(down) == old
    lock = "LOCK TABLE platform_agent.runtime_test_claims IN SHARE ROW EXCLUSIVE MODE;"
    refusal = "RAISE EXCEPTION 'retained knowledge runtime claim blocks down'"
    assert down.index(lock) < down.index(refusal) < down.index(FUNCTION)
    assert "JOIN platform_agent.versions agent ON agent.id=claim.agent_version_id" in down
    assert (
        "WHERE agent.payload->'configuration'->'extra_knowledge' IS DISTINCT FROM '[]'::jsonb"
        in down
    )
    assert "DELETE " not in down and "DROP " not in down and "TRUNCATE " not in down


def test_manifest_adds_only_0078_and_0079_and_retains_all_73_original_pins() -> None:
    manifest = json.loads((ROOT / "infra/local-acceptance/migrations.json").read_text())
    rows = manifest["migrations"]
    assert len(rows) == 75
    legacy = json.dumps(rows[:73], sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(legacy).hexdigest() == LEGACY_MANIFEST_HASH
    assert (
        rows[73]["path"]
        == "migrations/platform/0078_agent_published_knowledge_guard.up.sql"
    )
    assert (
        rows[74]["path"]
        == "migrations/platform/0079_credential_test_requester.up.sql"
    )
    for row in rows:
        assert (
            hashlib.sha256((ROOT / row["path"]).read_text().encode()).hexdigest() == row["sha256"]
        )


def test_probe_uses_exact_guard_and_rolls_back_without_touching_platform_facts() -> None:
    up = (MIGRATIONS / "0078_agent_published_knowledge_guard.up.sql").read_text()
    sql = render_reference_probe_sql(up)
    assert reference_guard_expression(up) in sql
    assert sql.endswith("ROLLBACK;\n") and "BEGIN;\n" in sql
    assert "INSERT " not in sql and "UPDATE " not in sql and "DELETE " not in sql
    assert "platform_agent." not in sql and "CREATE " not in sql and "COMMIT" not in sql
    assert "RAISE EXCEPTION 'knowledge reference shape mismatch: %'" in sql
    cases = reference_cases()
    assert len({label for label, _, _ in cases}) == len(cases)
    assert {label for label, _, denied in cases if not denied} == {
        "empty_legacy",
        "exact_reference",
        "same_asset_distinct_revision",
        "maximum_revision",
        "count_100",
    }


def test_probe_refuses_a_migration_without_the_exact_reference_guard() -> None:
    with pytest.raises(ValueError, match="knowledge_reference_guard_shape_changed"):
        reference_guard_expression("SELECT true;")
