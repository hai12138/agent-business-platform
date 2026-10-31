"""Owned PG: real source/current issuer with synthetic operator-reviewed H measurements."""

from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_content_provider_source_mapping_h import SOURCE
from test_content_provider_workload_issuer_postgres import (  # noqa: F401
    Prepared,
    admission,
    configured,
    database,
    live,
    scenario,
    secured,
)
from test_content_provider_workload_issuer_postgres import prepared as prepared

from agent_platform_api.content_provider.domain import BrokerError, canonical, sha
from agent_platform_api.content_provider.g_domain import (
    OwnerBudgetConfirmation,
    QualificationReceipt,
    SourceManifest,
    WorkloadIncarnation,
)
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.rc2_source_mapping import mapped_extraction
from agent_platform_api.persistence.connection import platform_connection

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


def derive(prepared: Prepared) -> SourceManifest:
    f = prepared
    f.add_ceiling("document_embedding")
    actor = f.live.actor
    offer = f.issuer.offer(
        f.generation,
        actor,
        uuid4(),
        purpose="document_embedding",
        command_key=uuid4(),
        request_digest="5" * 64,
    )
    consent = f.issuer.confirm(
        offer,
        OwnerBudgetConfirmation(**offer.bounds.model_dump(), offer_digest=offer.digest()),
        actor,
        uuid4(),
    )
    repository = f.issuer.repository
    incarnation = repository.exact(WorkloadIncarnation, f.binding.incarnation)
    files = tuple(
        f.issuer.content.download(source.file_id, actor, uuid4()) for source in f.generation.sources
    )
    return f.issuer._manifest(f.generation, consent, f.binding, incarnation, files)


@pytest.mark.parametrize(
    "prepared", [{"source": SOURCE, "media_type": "text/markdown", "mapped": True}], indirect=True
)
def test_h_manifest_is_immutable_before_dispatch_and_model_plan_is_exact(prepared):
    f = prepared
    manifest = derive(f)
    assert manifest.profile == "rc2-source-manifest/2"
    assert len(manifest.mapped_sources) == 1
    declaration = manifest.mapped_sources[0]
    assert (declaration.source_id, declaration.file_id) == (
        f.generation.sources[0].id,
        f.generation.sources[0].file_id,
    )
    extracted = mapped_extraction(SOURCE, declaration.mapping)
    assert (len(SOURCE), len(extracted)) == (116, 114)
    assert tuple(e.digest for e in manifest.envelopes) == (
        sha(canonical(["source.md"])),
        sha(canonical([extracted.decode()])),
    )
    with (
        event_context(actor_id=f.live.actor.id, actor_kind="human", trace_id=uuid4()),
        f.issuer.repository.transaction(),
    ):
        f.issuer.repository.retain(manifest, f.live.actor.id, uuid4())
    assert f.issuer.repository.exact(SourceManifest, manifest.reference()) == manifest
    with psycopg.connect(f.issuer.repository.dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_content_provider.admission").fetchone() == (
            0,
        )
        assert c.execute(
            "SELECT count(*) FROM platform_content_provider.reservation"
        ).fetchone() == (0,)
        with pytest.raises(psycopg.Error, match="immutable"):
            c.execute(
                "UPDATE platform_content_provider.g_manifest SET payload=payload WHERE id=%s",
                (manifest.id,),
            )


@pytest.mark.parametrize(
    "prepared", [{"source": SOURCE, "media_type": "text/markdown"}], indirect=True
)
def test_markdown_media_and_old_transform_do_not_enable_h(prepared):
    value = derive(prepared)
    assert value.profile == "rc2-exact-text-manifest/1" and not value.mapped_sources
    assert "mapped_sources" not in value.model_dump(mode="json")


@pytest.mark.parametrize(
    "prepared", [{"source": SOURCE, "media_type": "text/markdown", "mapped": True}], indirect=True
)
@pytest.mark.parametrize(
    "change",
    [
        "source",
        "file",
        "source_hash",
        "transform",
        "hash",
        "offset",
        "duplicate",
        "unknown",
        "envelope",
        "old_review",
    ],
)
def test_direct_sql_cannot_forge_mapped_manifest(prepared, change):
    f = prepared
    manifest = derive(f)
    data = manifest.model_dump(mode="json")
    item = data["mapped_sources"][0]
    if change == "source":
        item["source_id"] = str(uuid4())
    elif change == "file":
        item["file_id"] = str(uuid4())
    elif change == "source_hash":
        item["mapping"]["source_sha256"] = "0" * 64
    elif change == "transform":
        item["mapping"]["transform"]["id"] = str(uuid4())
    elif change == "hash":
        item["mapping"]["extracted_sha256"] = "0" * 64
    elif change == "offset":
        item["mapping"]["segments"][0]["source_end"] -= 1
    elif change == "duplicate":
        data["mapped_sources"].append(dict(item))
    elif change == "unknown":
        item["mapping"]["policy"] = "unknown"
    elif change == "envelope":
        data["envelopes"][1]["digest"] = "0" * 64
    else:
        proof = f.issuer.repository.exact(QualificationReceipt, f.binding.transform_qualification)
        proof = proof.model_copy(
            update={
                "id": uuid4(),
                "checks": tuple(
                    c
                    for c in proof.checks
                    if c
                    in (
                        "exact_source_batches",
                        "no_trimming",
                        "no_cache_omission",
                        "fixed_parser_configuration",
                    )
                ),
            }
        )
        with (
            event_context(actor_id=f.live.actor.id, actor_kind="human", trace_id=uuid4()),
            f.issuer.repository.transaction(),
        ):
            f.issuer.repository.retain(proof, f.live.actor.id, uuid4())
        data["transform"] = proof.reference().model_dump(mode="json")
        item["mapping"]["transform"] = data["transform"]
    with pytest.raises(psycopg.Error):
        with (
            event_context(actor_id=f.live.actor.id, actor_kind="human", trace_id=uuid4()),
            f.issuer.repository.transaction(),
        ):
            event = f.issuer.repository.content.event(
                "content_provider.g_manifest", manifest.id, f.live.actor.id, uuid4()
            )
            with platform_connection(f.issuer.repository.dsn) as c:
                # Direct SQL deliberately bypasses SourceManifest validation.
                c.execute(
                    "INSERT INTO platform_content_provider.g_manifest(id,payload,event_id) "
                    "VALUES(%s,%s,%s)",
                    (manifest.id, Jsonb(data), event),
                )


@pytest.mark.parametrize(
    "prepared", [{"source": SOURCE, "media_type": "text/markdown", "mapped": True}], indirect=True
)
def test_revoked_h_receipt_cannot_derive_a_new_manifest(prepared):
    f = prepared
    with (
        event_context(actor_id=f.live.actor.id, actor_kind="human", trace_id=uuid4()),
        f.issuer.repository.transaction(),
    ):
        f.issuer.repository.disable(f.binding.transform_qualification.id, f.live.actor.id, uuid4())
    with pytest.raises(BrokerError):
        derive(f)
    with psycopg.connect(f.issuer.repository.dsn) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_content_provider.g_manifest"
        ).fetchone() == (0,)
        assert c.execute(
            "SELECT count(*) FROM platform_content_provider.reservation"
        ).fetchone() == (0,)
