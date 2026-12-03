# ruff: noqa: E501, F811
"""Duplicate keys are rejected, never picked; key check; relation validity rules."""

from __future__ import annotations

from types import SimpleNamespace

import psycopg
from test_dataset_sync import config, definition, external, run, syncing, target  # noqa: F401
from test_dataset_sync_rest import (  # noqa: F401
    PARAMS,
    REST_FIELDS,
    Api,
    api,
    rest_config,
    rest_dataset,
)
from test_datasets import stack  # noqa: F401

from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.key_integrity import duplicate_keys
from agent_platform_api.datasets.relations import TargetSync, target_sync, validate_relation

DROP_PK = "ALTER TABLE public.orders DROP CONSTRAINT orders_pkey"


def add_duplicates(s: SimpleNamespace) -> None:
    external(s, DROP_PK)
    external(
        s,
        "INSERT INTO public.orders VALUES (3,'dup',1,'s',now()),(5,'dup',1,'s',now()),(5,'dup2',1,'s',now())",
    )


def test_full_refresh_rejects_every_row_of_a_duplicated_key(syncing: SimpleNamespace) -> None:
    config(syncing)
    add_duplicates(syncing)
    done = run(syncing)
    assert done["state"] == "completed" and done["rows_read"] == 53
    assert (
        done["rows_written"] == 48 and target(syncing) == 48
    )  # keys 3 and 5 are written for no row
    assert done["rows_rejected"] == 5 and done["rejected_reasons"] == {"duplicate_key": 5}
    check = done["schema_check"]
    assert (
        check["duplicate_keys"] == 2
        and check["warnings"] == ["duplicate_keys"]
        and check["key_check"] == {"duplicates": 0}
    )
    assert target(syncing, "count(*)", " WHERE c_id IN (3, 5)") == 0
    assert "dup2" not in repr(done)  # codes and counts only


def test_incremental_keeps_the_stored_row_for_a_duplicated_key(syncing: SimpleNamespace) -> None:
    config(syncing, mode="incremental", cursor_field="created_at", lookback_seconds=3600)
    clean = run(syncing)
    assert clean["rows_written"] == 50 and "warnings" not in clean["schema_check"]
    before = target(syncing, "c_region", " WHERE c_id = 3")
    add_duplicates(syncing)
    again = run(syncing)
    assert again["state"] == "completed" and again["schema_check"]["warnings"] == ["duplicate_keys"]
    assert (
        again["schema_check"]["duplicate_keys"] == 2
        and again["rejected_reasons"]["duplicate_key"] >= 5
    )
    assert target(syncing, "c_region", " WHERE c_id = 3") == before  # unchanged, no silent pick
    assert (
        target(syncing, "count(*)", " WHERE c_id = 5") == 1
        and target(syncing, "c_region", " WHERE c_id = 5") != "dup"
    )
    assert target(syncing) == 50


def test_rest_duplicates_are_rejected(syncing: SimpleNamespace, api: Api) -> None:
    r = rest_dataset(syncing, api)
    rest_config(r)
    api.items = api.items + [{**api.items[0], "name": "again"}]
    done = run(r)
    assert done["rows_rejected"] == 2 and done["rejected_reasons"] == {"duplicate_key": 2}
    assert done["rows_written"] == 6 and target(r, "count(*)", " WHERE c_id = 1") == 0
    assert done["schema_check"]["duplicate_keys"] == 1 and done["schema_check"]["warnings"] == [
        "duplicate_keys"
    ]


def test_key_check_is_zero_normally_and_positive_on_an_unconstrained_table(
    syncing: SimpleNamespace,
) -> None:
    config(syncing)
    clean = run(syncing)
    assert clean["schema_check"]["key_check"] == {"duplicates": 0}
    info = syncing.storage.table(syncing.dataset.id)
    assert info is not None
    with psycopg.connect(syncing.writer) as c:
        assert duplicate_keys(c, info.schema, info.table, ["c_id"]) == 0
        c.execute(f'CREATE TABLE "{info.schema}"."loose" (a int, b text)')
        c.execute(
            f"INSERT INTO \"{info.schema}\".\"loose\" VALUES (1,'x'),(1,'y'),(2,'x'),(2,'x'),(3,'z')"
        )
        assert duplicate_keys(c, info.schema, "loose", ["a"]) == 2
        assert duplicate_keys(c, info.schema, "loose", ["a", "b"]) == 1
        assert duplicate_keys(c, info.schema, "loose", ["a"], limit=1) == 1
        assert duplicate_keys(c, info.schema, "loose", []) == 0
    assert target_sync(syncing.sync, syncing.dataset.id) == TargetSync(0)
    assert target_sync(syncing.sync, syncing.stack.other_source) is None


def test_relation_validity_codes() -> None:
    source = definition()
    target_def = definition()
    good = TargetSync(0)
    assert validate_relation(source, ["id"], target_def, good) == []
    assert validate_relation(source, ["id"], None, good) == ["target_without_primary_key"]
    keyless = DatasetDefinition.model_validate(
        {"fields": target_def.model_dump(mode="json")["fields"]}
    )
    assert validate_relation(source, ["id"], keyless, good) == ["target_without_primary_key"]
    assert validate_relation(source, ["id", "region"], target_def, good) == ["target_key_mismatch"]
    assert validate_relation(source, ["region"], target_def, good) == [
        "target_key_mismatch"
    ]  # text vs integer key
    assert validate_relation(source, ["nope"], target_def, good) == ["target_key_mismatch"]
    assert validate_relation(source, ["id"], target_def, None) == ["target_not_synced"]
    assert validate_relation(source, ["id"], target_def, TargetSync(2)) == [
        "target_keys_not_unique"
    ]
    assert validate_relation(source, ["id"], target_def, TargetSync(None)) == [
        "target_keys_not_unique"
    ]
    enum_key = DatasetDefinition.model_validate(
        {"fields": [{"source_name": "k", "label": "k", "type": "enum"}], "primary_key": ["k"]}
    )
    text_ref = DatasetDefinition.model_validate(
        {"fields": [{"source_name": "r", "label": "r", "type": "text"}]}
    )
    assert (
        validate_relation(text_ref, ["r"], enum_key, good) == []
    )  # enum and text are one category
    both = validate_relation(source, ["region"], target_def, TargetSync(1))
    assert both == ["target_key_mismatch", "target_keys_not_unique"]
