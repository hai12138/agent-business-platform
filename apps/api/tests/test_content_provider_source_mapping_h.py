"""H authority/manifest invariants; all reviews here are explicitly synthetic."""

from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_content_provider_broker import material
from test_content_provider_workload_g import CHECKS, seed

from agent_platform_api.content_provider.domain import Envelope, SourceFile, canonical, sha
from agent_platform_api.content_provider.g_domain import (
    MAPPED_TRANSFORM_CHECKS,
    MappedSourceDeclaration,
    QualificationReceipt,
    SourceManifest,
)
from agent_platform_api.knowledge_engine.rc2_source_mapping import derive_markdown_mapping

SOURCE = (
    "# 设备报修处理说明\n\n报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。\n".encode()
)


def mapped_manifest():
    f = seed(material("document_embedding"))
    q = f.repository.exact(QualificationReceipt, f.binding.transform_qualification)
    q = QualificationReceipt.model_validate(
        {**q.model_dump(), "checks": (*q.checks, *sorted(MAPPED_TRANSFORM_CHECKS))}
    )
    mapping = derive_markdown_mapping(SOURCE, sha(SOURCE), q.reference())
    declaration = MappedSourceDeclaration(source_id=uuid4(), file_id=uuid4(), mapping=mapping)
    value = SourceManifest(
        **{
            **f.manifest.model_dump(),
            "profile": "rc2-source-manifest/2",
            "transform": q.reference(),
            "sources": (SourceFile(id=declaration.file_id, sha256=sha(SOURCE)),),
            "mapped_sources": (declaration,),
            "envelopes": (
                Envelope(
                    digest=sha(canonical(["source.md"])), input_bytes=9, items=1, max_tokens=9
                ),
            ),
        }
    )
    return q, value


def test_exact_manifest_shape_and_reference_unchanged():
    f = seed()
    value = f.manifest
    assert not value.mapped_sources
    assert "mapped_sources" not in value.model_dump(mode="json")
    assert value.reference().sha256 == sha(canonical(value.model_dump(mode="json")))
    assert SourceManifest.model_validate(value.model_dump()) == value
    old = f.repository.exact(QualificationReceipt, f.binding.transform_qualification)
    assert not old.mapped_markdown_qualified
    assert set(old.checks) == set(CHECKS["transform"])


@pytest.mark.parametrize("removed", sorted(MAPPED_TRANSFORM_CHECKS))
def test_partial_h_measurement_does_not_qualify(removed):
    q, _ = mapped_manifest()
    with pytest.raises(ValidationError, match="incomplete_qualification_review"):
        QualificationReceipt.model_validate(
            {**q.model_dump(), "checks": tuple(x for x in q.checks if x != removed)}
        )


def test_h_declaration_is_hash_bound_to_source_and_transform():
    q, value = mapped_manifest()
    assert q.mapped_markdown_qualified
    assert SourceManifest.model_validate(value.model_dump()) == value
    assert len(value.mapped_sources) == 1
    original = value.reference()
    mapping = value.mapped_sources[0].mapping
    changed = value.model_copy(
        update={
            "mapped_sources": (
                value.mapped_sources[0].model_copy(
                    update={"mapping": mapping.model_copy(update={"extracted_sha256": "0" * 64})}
                ),
            )
        }
    )
    assert changed.reference() != original


@pytest.mark.parametrize("change", ["exact", "query", "empty", "duplicate", "foreign", "transform"])
def test_mapped_manifest_cannot_alias_exact_query_or_other_source(change):
    _, value = mapped_manifest()
    data = value.model_dump()
    if change == "exact":
        data["profile"] = "rc2-exact-text-manifest/1"
    elif change == "query":
        data["purpose"] = "query_embedding"
    elif change == "empty":
        data["mapped_sources"] = ()
    elif change == "duplicate":
        data["mapped_sources"] = (*data["mapped_sources"], *data["mapped_sources"])
    elif change == "foreign":
        data["mapped_sources"][0]["file_id"] = uuid4()
    else:
        data["mapped_sources"][0]["mapping"]["transform"]["id"] = uuid4()
    with pytest.raises(ValidationError):
        SourceManifest.model_validate(data)
