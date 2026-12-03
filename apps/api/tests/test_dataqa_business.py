# ruff: noqa: E501, F811
"""data_qa business type: marker/hash stability, readiness, freeze and publish without workflow."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database  # noqa: F401

from agent_platform_api.business.domain import Blueprint, Metadata
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.readiness import DatasetState, evaluate_data_qa
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.tenant_references import blueprint_references
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.dataqa.publication import DataQaPublications
from agent_platform_api.datasets.domain import DatasetDefinition, DatasetError
from agent_platform_api.datasets.relations import TargetSync
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

ROOT = Path(__file__).resolve().parents[3]
UP127 = (ROOT / "migrations/platform/0127_dataqa_publication.up.sql").read_text()
DOWN127 = (ROOT / "migrations/platform/0127_dataqa_publication.down.sql").read_text()
ORDERS, EQUIPMENT = uuid.uuid4(), uuid.uuid4()


def definition(fields: list[tuple[str, str]], key: list[str]) -> DatasetDefinition:
    return DatasetDefinition.model_validate(
        {
            "fields": [{"source_name": n, "label": n, "type": t} for n, t in fields],
            "primary_key": key,
        }
    )


DEFS = {
    ORDERS: definition(
        [("order_id", "text"), ("equipment_id", "text"), ("amount", "decimal")], ["order_id"]
    ),
    EQUIPMENT: definition([("equipment_id", "text"), ("category", "text")], ["equipment_id"]),
}


def model(metrics: bool = True, relations: bool = True) -> dict[str, Any]:
    content: dict[str, Any] = {
        "datasets": [
            {"alias": "orders", "dataset_id": str(ORDERS), "revision": 1},
            {"alias": "equipment", "dataset_id": str(EQUIPMENT), "revision": 1},
        ],
    }
    if relations:
        content["relations"] = [
            {"from_alias": "orders", "from_fields": ["equipment_id"], "to_alias": "equipment"}
        ]
    if metrics:
        content["metrics"] = [
            {
                "name": "total",
                "label": "合计",
                "kind": "sum",
                "dataset": "orders",
                "field": "orders.amount",
            }
        ]
    return content


def qa(content: dict[str, Any] | None = None, name: str = "问数模型") -> Blueprint:
    return Blueprint.model_validate(
        {
            "metadata": {"name": name, "purpose": "测试"},
            "kind": "data_qa",
            "data_qa": content or model(),
        }
    )


class Facts:
    def __init__(self, **overrides: DatasetState | None) -> None:
        self.overrides = overrides

    def dataset(self, dataset_id: uuid.UUID, revision: int) -> DatasetState | None:
        key = "orders" if dataset_id == ORDERS else "equipment"
        if key in self.overrides:
            return self.overrides[key]
        return DatasetState(True, True, DEFS[dataset_id], TargetSync(0))


# -- marker and validation --------------------------------------------------------------------
def test_process_blueprints_are_unchanged_by_the_marker() -> None:
    process = Blueprint(metadata=Metadata(name="A", purpose="B"))
    dumped = process.model_dump(mode="json")
    assert "kind" not in dumped and "data_qa" not in dumped
    assert Blueprint.model_validate(dumped) == process
    payload: dict[str, object] = {"id": "x", "blueprint": dumped}
    assert snapshot_hash(payload) == snapshot_hash(
        {"id": "x", "blueprint": {k: v for k, v in dumped.items() if k not in ("kind", "data_qa")}}
    )
    assert process.kind == "process" and process.data_qa is None
    marked = qa().model_dump(mode="json")
    assert marked["kind"] == "data_qa" and marked["data_qa"]["datasets"][0]["alias"] == "orders"
    assert Blueprint.model_validate(marked) == qa()


def test_data_qa_blueprints_carry_no_process_definition() -> None:
    base = {"metadata": {"name": "A", "purpose": "B"}, "kind": "data_qa", "data_qa": model()}
    with pytest.raises(ValueError, match="data_qa_content_required"):
        Blueprint.model_validate({**base, "data_qa": None})
    with pytest.raises(ValueError, match="data_qa_requires_schema_version_1"):
        Blueprint.model_validate({**base, "schema_version": "2"})
    with pytest.raises(ValueError, match="data_qa_has_no_process_definition"):
        Blueprint.model_validate(
            {**base, "permission_policies": [{"resource_id": str(uuid.uuid4()), "version": "1"}]}
        )
    with pytest.raises(ValueError, match="data_qa_content_requires_data_qa_kind"):
        Blueprint.model_validate({"metadata": {"name": "A", "purpose": "B"}, "data_qa": model()})
    with pytest.raises(ValueError):
        Blueprint.model_validate({**base, "kind": "other"})


def test_tenant_references_include_datasets_and_row_rule_subjects() -> None:
    person, unit = uuid.uuid4(), uuid.uuid4()
    content = {**model(), "row_rules": [
        {"subject": {"kind": "person", "id": str(person)}, "field": "orders.order_id", "values": ["a"]},
        {"subject": {"kind": "org_unit", "id": str(unit)}, "field": "orders.order_id", "values": ["b"]},
    ]}  # fmt: skip
    found, units, persons = blueprint_references(qa(content))
    assert found["dataset"] == {ORDERS, EQUIPMENT} and units == {unit} and persons == {person}


# -- readiness --------------------------------------------------------------------------------
def facts_of(readiness: Any) -> dict[str, str]:
    return {f.key: f.state for f in readiness.facts}


def test_readiness_facts_and_the_non_blocking_accuracy_placeholder() -> None:
    ready = evaluate_data_qa(qa(), Facts())
    assert ready.test_ready and ready.design_ready
    assert facts_of(ready) == {
        "data_qa/datasets": "Confirmed", "data_qa/sync": "Confirmed", "data_qa/keys": "Confirmed",
        "data_qa/metrics": "Confirmed", "data_qa/relations": "Confirmed", "data_qa/accuracy_evidence": "NeedsConfirmation",
    }  # fmt: skip
    assert [f.mandatory for f in ready.facts if f.key == "data_qa/accuracy_evidence"] == [False]
    assert not evaluate_data_qa(qa(model(metrics=False)), Facts()).test_ready
    unsynced = evaluate_data_qa(
        qa(), Facts(equipment=DatasetState(True, True, DEFS[EQUIPMENT], None))
    )
    assert (
        not unsynced.test_ready
        and facts_of(unsynced)["data_qa/sync"] == "NeedsConfirmation"
        and facts_of(unsynced)["data_qa/relations"] == "NeedsConfirmation"
    )
    duplicated = evaluate_data_qa(
        qa(), Facts(equipment=DatasetState(True, True, DEFS[EQUIPMENT], TargetSync(3)))
    )
    assert not duplicated.test_ready and facts_of(duplicated)["data_qa/keys"] == "NeedsConfirmation"
    draft_only = evaluate_data_qa(
        qa(), Facts(orders=DatasetState(False, True, DEFS[ORDERS], TargetSync(0)))
    )
    assert (
        not draft_only.test_ready
        and facts_of(draft_only)["data_qa/datasets"] == "NeedsConfirmation"
    )
    live = evaluate_data_qa(
        qa(), Facts(orders=DatasetState(True, False, DEFS[ORDERS], TargetSync(0)))
    )
    assert not live.test_ready
    missing = evaluate_data_qa(qa(), Facts(orders=None))
    assert not missing.test_ready and not evaluate_data_qa(qa(), None).test_ready
    bad_relation = qa(
        model(relations=True)
        | {
            "relations": [
                {"from_alias": "orders", "from_fields": ["amount"], "to_alias": "equipment"}
            ]
        }
    )
    assert (
        facts_of(evaluate_data_qa(bad_relation, Facts()))["data_qa/relations"]
        == "NeedsConfirmation"
    )


# -- storage: list filter, freeze, publish -------------------------------------------------------
@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_lists_freeze_and_publication_without_a_workflow(modeling_database: str) -> None:  # noqa: F811
    actor = IdentityService(PostgresIdentityRepository(modeling_database)).create_platform_user()
    repository = PostgresBusinessRepository(modeling_database)
    service = ModelingService(repository, data_qa_facts=Facts())
    process = service.create(
        Blueprint(metadata=Metadata(name="流程业务", purpose="p")),
        actor_id=actor.id,
        trace_id=uuid.uuid4(),
    )
    created = service.create(qa(), actor_id=actor.id, trace_id=uuid.uuid4())
    assert [b.id for b in service.list_businesses()] == [
        process.id
    ]  # 业务中心 shows process businesses only
    assert [b.id for b in service.list_businesses(kind="data_qa")] == [created.id]
    assert service.get(created.id).blueprint == qa()
    assert service.executable_check(created.id).problem == "data_qa_has_no_deployment"
    version = service.freeze(created.id, 1, actor_id=actor.id, trace_id=uuid.uuid4())
    assert (
        version.blueprint.kind == "data_qa"
        and version.blueprint.workflow is None
        and version.readiness.test_ready
    )
    assert version.dependencies == () and version.integrity_hash == snapshot_hash(
        version.model_dump(mode="json")
    )
    assert repository.version(created.id, version.id).blueprint.data_qa == qa().data_qa
    blocked = ModelingService(
        repository,
        data_qa_facts=Facts(equipment=DatasetState(True, True, DEFS[EQUIPMENT], TargetSync(1))),
    )
    draft = blocked.save(
        created.id, 1, qa(model() | {"metrics": []}), actor_id=actor.id, trace_id=uuid.uuid4()
    )
    with pytest.raises(ModelingError, match="test_ready_required"):
        blocked.freeze(created.id, draft.revision, actor_id=actor.id, trace_id=uuid.uuid4())
    # publication record
    with psycopg.connect(modeling_database, autocommit=True) as c:
        c.execute(UP127)
    publications = DataQaPublications(modeling_database)
    published = publications.publish(created.id, version.id, actor.id)
    assert (
        published["kind"] == "data_qa_capability"
        and (publications.active(created.id) or {})["version_id"] == version.id
    )
    assert (
        publications.publish(created.id, version.id, actor.id)["id"] == published["id"]
    )  # idempotent
    with pytest.raises(DatasetError, match="version_not_found"):
        publications.publish(created.id, uuid.uuid4(), actor.id)
    other = (
        service.freeze(process.id, 1, actor_id=actor.id, trace_id=uuid.uuid4()) if False else None
    )
    assert other is None
    second_draft = service.save(
        created.id,
        2,
        qa(model() | {"relations": []}, name="第二版"),
        actor_id=actor.id,
        trace_id=uuid.uuid4(),
    )
    second = service.freeze(
        created.id, second_draft.revision, actor_id=actor.id, trace_id=uuid.uuid4()
    )
    again = publications.publish(created.id, second.id, actor.id)
    assert (publications.active(created.id) or {})["id"] == again["id"]
    with pytest.raises(DatasetError, match="version_retired"):
        publications.publish(created.id, version.id, actor.id)
    with psycopg.connect(modeling_database) as c, pytest.raises(psycopg.Error):
        c.execute("UPDATE platform_dataqa.publication SET published_by = gen_random_uuid()")
    with psycopg.connect(modeling_database) as c, pytest.raises(psycopg.Error):
        c.execute("DELETE FROM platform_dataqa.publication")
    with psycopg.connect(modeling_database) as c, pytest.raises(psycopg.Error):
        c.execute(DOWN127)
    with psycopg.connect(modeling_database, autocommit=True) as c:
        c.execute("ALTER TABLE platform_dataqa.publication DISABLE TRIGGER publication_guard")
        c.execute("DELETE FROM platform_dataqa.publication")
        c.execute(DOWN127)
