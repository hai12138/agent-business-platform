"""Read-port qualification: publication reads cannot create schema or select latest."""

from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import pytest

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.content.domain import ContentError
from agent_platform_api.persistence import business_resources, content_repository


class Cursor:
    def __init__(self, result: object) -> None:
        self.result = result

    def fetchone(self) -> Any:
        return self.result


class ReadConnection:
    def __init__(self, results: list[object]) -> None:
        self.results = iter(results)
        self.calls: list[tuple[str, object]] = []

    def execute(self, query: str, parameters: object = ()) -> Cursor:
        assert query.startswith("SELECT ")
        self.calls.append((query, parameters))
        return Cursor(next(self.results))

    @contextmanager
    def cursor(self, **kwargs: object) -> Any:
        connection = self

        class BoundCursor:
            result: Cursor

            def execute(self, query: str, parameters: object = ()) -> None:
                self.result = connection.execute(query, parameters)

            def fetchone(self) -> Any:
                return self.result.fetchone()

        yield BoundCursor()


def install(monkeypatch: pytest.MonkeyPatch, module: Any, results: list[object]) -> ReadConnection:
    connection = ReadConnection(results)

    @contextmanager
    def connect(*args: object, **kwargs: object) -> Any:
        yield connection

    monkeypatch.setattr(module, "platform_connection", connect)
    return connection


def test_publication_read_uses_requested_revision_and_never_creates_missing_table(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asset = uuid4()
    repository = content_repository.PostgresContentRepository("memory-only")
    absent = install(monkeypatch, content_repository, [(None, None, None, None)])
    assert repository.published_coverage(asset, 2) is None
    assert len(absent.calls) == 1
    present = install(
        monkeypatch,
        content_repository,
        [("publication", None, None, None), (["original coverage"], "legacy")],
    )
    assert repository.published_coverage(asset, 2) == ("original coverage",)
    assert present.calls[-1][1] == (asset, 2)


@pytest.mark.parametrize("coverage", [[], "unverified", [None], ["  "]])
def test_malformed_publication_evidence_never_qualifies(
    monkeypatch: pytest.MonkeyPatch,
    coverage: object,
) -> None:
    install(
        monkeypatch, content_repository, [("publication", None, None, None), (coverage, "legacy")]
    )
    with pytest.raises(ContentError, match="knowledge_publication_invalid"):
        content_repository.PostgresContentRepository("memory-only").published_coverage(uuid4(), 2)


def test_business_catalog_exact_published_knowledge_does_not_require_current_draft_revision(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asset = uuid4()
    connection = install(
        monkeypatch,
        business_resources,
        [
            ("publication", None, None, None),
            {
                "id": asset,
                "name": "Pinned old source",
                "revision": 2,
                "coverage": ["prior approved coverage"],
                "usable": True,
            },
        ],
    )
    resource = business_resources.PostgresModelingResourceCatalog("memory-only").get_version(
        ResourceKind.KNOWLEDGE, asset, "2"
    )
    assert resource is not None and resource.version == "2" and resource.published
    assert resource.coverage == ("prior approved coverage",)
    assert connection.calls[-1][1] == (2, asset)
    assert "r.revision=%s" in connection.calls[-1][0]
    assert "a.revision" not in connection.calls[-1][0]


@pytest.mark.parametrize("version", ["latest", "02", "0", "２", "999999999999"])
def test_catalog_rejects_non_exact_knowledge_without_storage_access(
    monkeypatch: pytest.MonkeyPatch,
    version: str,
) -> None:
    connection = install(monkeypatch, business_resources, [])
    assert (
        business_resources.PostgresModelingResourceCatalog("memory-only").get_version(
            ResourceKind.KNOWLEDGE, uuid4(), version
        )
        is None
    )
    assert connection.calls == []


def test_exact_catalog_missing_publication_table_is_unavailable_without_ddl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = install(monkeypatch, business_resources, [(None, None, None, None)])
    assert (
        business_resources.PostgresModelingResourceCatalog("memory-only").get_version(
            ResourceKind.KNOWLEDGE, uuid4(), "2"
        )
        is None
    )
    assert len(connection.calls) == 1
