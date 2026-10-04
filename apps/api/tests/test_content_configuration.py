"""Offline local-reference negatives; no genuine model/engine configuration."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.configuration import (
    ConfigurationAdmission,
    ExactConfigurationReference,
    LocalKnowledgeCatalog,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.domain import ContentError, digest


def configuration_fixture() -> LocalKnowledgeConfiguration:
    # Synthetic unresolved reference identities, never artifact/model qualification evidence.
    return LocalKnowledgeConfiguration(
        id=uuid4(),
        revision=1,
        environment="TEST",
        **{
            key: ExactConfigurationReference(
                id=uuid4(), revision=1, sha256=digest({"fixture": key})
            )
            for key in ("engine", "processing", "embedding", "egress")
        },
    )


def test_configuration_reference_binds_every_nested_revision() -> None:
    original = configuration_fixture()
    payload = original.model_dump(mode="json")
    payload["embedding"]["revision"] = 2
    updated = LocalKnowledgeConfiguration.model_validate(payload)
    assert original.reference().sha256 != updated.reference().sha256
    with pytest.raises(ContentError, match="digest_conflict"):
        LocalKnowledgeCatalog((updated,)).resolve(original.reference())


@pytest.mark.parametrize(
    "field,value",
    [
        ("endpoint", "https://not-admitted.invalid"),
        ("credential", "do-not-reflect"),
        ("ready", True),
        ("engine_admitted", True),
        ("revision", True),
        ("revision", 0),
    ],
)
def test_local_configuration_has_no_authority_or_transport_fields(
    field: str, value: object
) -> None:
    payload = {**configuration_fixture().model_dump(), field: value}
    with pytest.raises(ValidationError):
        LocalKnowledgeConfiguration.model_validate(payload)


def test_configuration_catalog_never_resolves_latest_or_duplicate_revision() -> None:
    profile = configuration_fixture()
    with pytest.raises(ValueError, match="duplicate_local_configuration"):
        LocalKnowledgeCatalog((profile, profile))
    with pytest.raises(ContentError, match="unavailable"):
        LocalKnowledgeCatalog().resolve(profile.reference())
    changed = profile.reference().model_copy(update={"revision": 2})
    with pytest.raises(ContentError, match="unavailable"):
        LocalKnowledgeCatalog((profile,)).resolve(changed)


@pytest.mark.parametrize("value", ["latest", "sha256:123", "https://model.invalid", "A" * 64])
def test_configuration_references_reject_unpinned_or_url_values(value: str) -> None:
    with pytest.raises(ValidationError):
        ExactConfigurationReference(id=uuid4(), revision=1, sha256=value)


def test_reference_presence_cannot_make_admission_true() -> None:
    configuration_fixture()
    admission = ConfigurationAdmission(generation_id=uuid4())
    assert not admission.allowed and "embedding_not_admitted" in admission.blockers
    with pytest.raises(ValidationError):
        ConfigurationAdmission.model_validate({**admission.model_dump(), "allowed": True})


def test_local_catalog_and_nested_configuration_are_immutable() -> None:
    profile = configuration_fixture()
    catalog = LocalKnowledgeCatalog((profile,))
    resolved = catalog.resolve(profile.reference())
    with pytest.raises(ValidationError):
        resolved.embedding.revision = 2
    assert catalog.resolve(profile.reference()) == profile
