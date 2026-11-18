import base64
from hashlib import sha256
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from test_access_http import secured as secured  # noqa: F401 -- fixture
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401 -- fixture
from test_content_persistence import ContentDatabase, content_database  # noqa: F401 -- fixture

from agent_platform_api.content.disposition import attachment_response
from agent_platform_api.content.domain import ContentError, ContentSettings, Upload, decode_file
from agent_platform_api.persistence.content_open_attachment_migrations import (
    ContentOpenAttachmentMigrationRunner,
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
ZIP = b"PK\x05\x06" + b"\x00" * 18


def upload(
    data: bytes, media_type: str, purpose: str = "attachment", name: str = "f.bin"
) -> Upload:
    return Upload(
        name=name,
        media_type=media_type,
        environment="TEST",
        content_base64=base64.b64encode(data).decode(),
        idempotency_key=uuid4(),
        purpose=purpose,  # type: ignore[arg-type]
    )


def test_attachments_accept_any_format_as_opaque_bytes_and_normalize_the_media_type() -> None:
    settings = ContentSettings()
    assert decode_file(upload(PNG, "image/png"), settings) == PNG
    assert decode_file(upload(ZIP, "application/zip"), settings) == ZIP
    assert upload(ZIP, "Application/ZIP; charset=x").media_type == "application/zip"
    assert upload(ZIP, "").media_type == "application/octet-stream"
    assert upload(ZIP, "not a media type").media_type == "application/octet-stream"


def test_declared_pdf_docx_and_text_types_keep_their_checks() -> None:
    settings = ContentSettings()
    with pytest.raises(ContentError):
        decode_file(upload(b"not a pdf", "application/pdf"), settings)
    with pytest.raises(ContentError):
        decode_file(upload(b"\xff\xfe", "text/plain"), settings)
    assert decode_file(upload(b"%PDF-1.4 x", "application/pdf"), settings).startswith(b"%PDF-")


def test_knowledge_uploads_keep_the_parseable_formats() -> None:
    with pytest.raises(ValidationError):
        upload(PNG, "image/png", purpose="knowledge")
    assert upload(b"hello", "text/plain", purpose="knowledge").purpose == "knowledge"


def test_size_boundary_is_exact() -> None:
    settings = ContentSettings(file_max_bytes=1024, request_max_bytes=4096)
    assert len(decode_file(upload(b"a" * 1024, "application/octet-stream"), settings)) == 1024
    with pytest.raises(ContentError):
        decode_file(upload(b"a" * 1025, "application/octet-stream"), settings)
    assert ContentSettings().file_max_bytes == 52428800


def test_download_names_the_original_file_with_a_utf8_fallback_and_no_sniffing() -> None:
    response = attachment_response("发票 2026.pdf", "application/pdf", b"%PDF-")
    disposition = response.headers["content-disposition"]
    assert disposition == (
        "attachment; filename=\"__ 2026.pdf\"; filename*=UTF-8''%E5%8F%91%E7%A5%A8%202026.pdf"
    )
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.media_type == "application/pdf"


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="owned PG required")
def test_migration_up_down_up_and_down_refuses_retained_open_files(
    content_database: "ContentDatabase",  # noqa: F811
) -> None:
    runner = ContentOpenAttachmentMigrationRunner(content_database.dsn)
    runner.up()
    assert runner.is_applied()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    repository = content_database.repository
    repository.store_file(
        uuid4(),
        content_database.actor,
        "TEST",
        "p.png",
        "image/png",
        PNG,
        sha256(PNG).hexdigest(),
        uuid4(),
        repository.event("file.created", uuid4(), content_database.actor, uuid4()),
        1 << 30,
    )
    with pytest.raises(psycopg.Error, match="open attachment formats or sizes retained"):
        runner.down()
    assert runner.is_applied()
