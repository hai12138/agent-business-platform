import base64
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.content.domain import (
    ContentError,
    ContentSettings,
    Source,
    UpdateAsset,
    Upload,
    decode_file,
)


@pytest.mark.parametrize("name", ["..", "a/b.txt", "a\\b.txt", "a:b", "\x00bad", "a\u202eb.txt"])
def test_file_names_never_become_paths(name: str) -> None:
    with pytest.raises(ValidationError):
        Upload(
            name=name,
            media_type="text/plain",
            environment="TEST",
            content_base64="eA==",
            idempotency_key=uuid4(),
        )


@pytest.mark.parametrize(
    "data",
    [b"", b"\xff", b"abc\x00", b"\x01", b"a" * 52428801],
    ids=["empty", "invalid_utf8", "nul", "control", "oversize"],
)
def test_invalid_original_bytes_are_rejected(data: bytes) -> None:
    value = Upload(
        name="sample.txt",
        media_type="text/plain",
        environment="TEST",
        content_base64=base64.b64encode(data).decode(),
        idempotency_key=uuid4(),
    )
    with pytest.raises(ContentError):
        decode_file(value, ContentSettings())


def test_original_bytes_not_normalized_or_segmented() -> None:
    data = "e\u0301\r\n \t中文\n".encode()
    value = Upload(
        name="test.md",
        media_type="text/markdown",
        environment="TEST",
        content_base64=base64.b64encode(data).decode(),
        idempotency_key=uuid4(),
    )
    assert decode_file(value, ContentSettings()) == data
    assert value.content_base64 not in repr(value)


def test_duplicate_sources_and_caller_facts_rejected() -> None:
    identity = uuid4()
    with pytest.raises(ValidationError):
        UpdateAsset(
            expected_revision=1,
            name="draft",
            reason="test",
            idempotency_key=uuid4(),
            sources=(Source(file_id=identity, label="a"), Source(file_id=identity, label="b")),
        )
    with pytest.raises(ValidationError):
        Upload.model_validate(
            dict(
                name="file",
                environment="TEST",
                media_type="text/plain",
                content_base64="eA==",
                idempotency_key=uuid4(),
                actor_id=uuid4(),
            )
        )


@pytest.mark.parametrize(
    "settings",
    [
        {"file_max_bytes": 52428801},
        {"stored_bytes_limit": 1073741825},
        {"file_max_bytes": True},
        {"request_max_bytes": 10},
    ],
)
def test_capacity_cannot_exceed_tested_profile(settings: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        ContentSettings(**settings)
