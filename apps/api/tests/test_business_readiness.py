from datetime import UTC, datetime
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint

from agent_platform_api.business.domain import (
    Blueprint,
    Requirement,
    ResourceBinding,
    ResourceKind,
    ResourceReference,
)
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.business.resources import (
    RegistryResource,
    ResourceResolver,
    StaticResourceCatalog,
)


def knowledge_blueprint(resource_id: object) -> Blueprint:
    requirement_id = uuid4()
    data = structurally_ready_blueprint().model_dump()
    data["requirements"] = (
        Requirement(
            id=requirement_id,
            kind=ResourceKind.KNOWLEDGE,
            description="Current guidance",
            confirmed=True,
            origin="business_interview",
        ),
    )
    data["bindings"] = (
        ResourceBinding(
            requirement_id=requirement_id,
            reference=ResourceReference.model_validate(
                {"resource_id": resource_id, "version": "1"}
            ),
            confirmed_by=uuid4(),
            confirmed_at=datetime.now(UTC),
        ),
    )
    return Blueprint.model_validate(data)


def test_external_execution_intent_requires_a_confirmed_capability_need() -> None:
    data = structurally_ready_blueprint().model_dump()
    data["workflow"]["nodes"][0]["execution_mode"] = "external"
    result = evaluate(Blueprint.model_validate(data), ResourceResolver(StaticResourceCatalog(())))
    assert not result.design_ready
    assert not result.test_ready
    assert any(f.key == "node/start/capability" for f in result.facts)


@pytest.mark.parametrize(
    "missing_fact", ["published", "validity_verified", "access_verified", "coverage"]
)
def test_knowledge_binding_needs_all_authoritative_facts(missing_fact: str) -> None:
    identifier = uuid4()
    resource = RegistryResource(
        id=identifier,
        kind=ResourceKind.KNOWLEDGE,
        name="Guidance",
        version="1",
        published=True,
        validity_verified=True,
        access_verified=True,
        coverage=("Current guidance",),
    )
    invalid = resource.model_copy(
        update={missing_fact: () if missing_fact == "coverage" else False}
    )
    result = evaluate(
        knowledge_blueprint(identifier), ResourceResolver(StaticResourceCatalog((invalid,)))
    )
    assert result.design_ready
    assert not result.test_ready
    assert not result.production_ready
    assert result.evidence_origin == "synthetic"
    assert any(f.requirement_state == "bound" for f in result.facts)


def test_changed_bound_resource_version_reports_conflict_not_ready() -> None:
    identifier = uuid4()
    latest = RegistryResource(
        id=identifier,
        kind=ResourceKind.KNOWLEDGE,
        name="Guidance",
        version="2",
        published=True,
        validity_verified=True,
        access_verified=True,
        coverage=("Current guidance",),
    )
    result = evaluate(
        knowledge_blueprint(identifier), ResourceResolver(StaticResourceCatalog((latest,)))
    )
    assert result.design_ready and not result.test_ready
    assert any(f.state == "Conflict" for f in result.facts)


@pytest.mark.parametrize("kind", list(ResourceKind))
def test_each_resource_kind_is_an_exact_dependency_not_a_name_match(kind: ResourceKind) -> None:
    identifier = uuid4()
    resource = RegistryResource(id=identifier, kind=kind, name="Shared label", version="1")
    resolver = ResourceResolver(StaticResourceCatalog((resource,)))
    assert resolver.search(kind, "Shared").state == "candidate"
    assert resolver.confirm(kind, uuid4(), "1").state == "missing_dependency"
    assert resolver.confirm(kind, identifier, "1").state == "confirmed_binding"


def test_required_file_field_cannot_be_collected_at_start() -> None:
    data = structurally_ready_blueprint().model_dump()
    data["fields"][0]["field_type"] = "file"
    data["fields"][0]["required"] = True
    data["fields"][0]["validation"] = {
        "minimum": None, "maximum": None, "min_length": None, "max_length": None, "choices": [],
    }
    result = evaluate(Blueprint.model_validate(data), ResourceResolver(StaticResourceCatalog(())))
    fact = next(f for f in result.facts if f.key.endswith("/file-start"))
    assert fact.state == "NeedsConfirmation" and not result.design_ready
    assert fact.detail == "File field cannot be required at start; collect it in a human task"
    data["fields"][0]["required"] = False
    optional = evaluate(Blueprint.model_validate(data), ResourceResolver(StaticResourceCatalog(())))
    assert not any(f.key.endswith("/file-start") for f in optional.facts)
