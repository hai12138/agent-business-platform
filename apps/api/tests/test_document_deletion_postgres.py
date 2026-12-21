# ruff: noqa: E501
"""The deletion fact and the engine delete command: recorded first, engine outcome second, retry explicit."""

from __future__ import annotations

import json
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.document_deletion import (
    DocumentDeletionService,
    delete_request,
    deleted_files,
    documents_in,
    engine_outcome,
)
from agent_platform_api.content.domain import ContentError
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.normal_rc2_transport import normal_request_allowed
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireRequest, Rc2WireResponse
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

ROOT = Path(__file__).resolve().parents[3]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture(scope="module")
def database() -> Iterator[str]:
    assert DSN is not None
    name = "abp_doc_delete_" + uuid4().hex[:8]
    dsn = DSN.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    sys.path.insert(0, str(ROOT))
    try:
        from tools.deploy.migrate import migrate

        migrate(dsn, out=lambda _line: None)
        yield dsn
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def reply(code: int = 0, message: str = "") -> Rc2WireResponse:
    return Rc2WireResponse(200, json.dumps({"code": code, "message": message}).encode())


class Scene:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.actor = Subject(
            IdentityService(PostgresIdentityRepository(dsn)).create_platform_user().id,
            SubjectKind.HUMAN,
        )
        self.asset, self.file, self.other = uuid4(), uuid4(), uuid4()
        self.events: list[tuple[Any, ...]] = []
        self.denied = False
        self.sent: list[Rc2WireRequest] = []
        self.answers: list[Any] = [reply()]
        self.stopped: list[Any] = []
        record = SimpleNamespace(
            environment="TEST",
            sources=(
                SimpleNamespace(file_id=self.file, label="合同.pdf"),
                SimpleNamespace(file_id=self.other, label="附件.md"),
            ),
        )
        scene = self

        class Repository:
            def __init__(self) -> None:
                self.dsn = dsn

            def transaction(self) -> Any:
                from agent_platform_api.persistence.connection import platform_connection

                return platform_connection(dsn)

            def asset(self, _identity: Any) -> Any:
                return record

            def event(self, *args: Any) -> Any:
                scene.events.append(args)
                return uuid4()

        class Content:
            repository = Repository()

            def human(self, _actor: Any) -> None: ...

            def require(self, *_args: Any) -> None:
                if scene.denied:
                    raise AccessDeniedError()

        def send(request: Rc2WireRequest, current: Any) -> Rc2WireResponse:
            current()
            self.sent.append(request)
            answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
            if isinstance(answer, Exception):
                raise answer
            return answer

        self.service = DocumentDeletionService(
            Content(), send, lambda asset, actor: self.stopped.append(asset)
        )  # type: ignore[arg-type]
        self.service.engine_documents = lambda asset, file: (
            [("dataset_1", "document_1")] if file == self.file else []
        )  # type: ignore[method-assign]


@pytest.fixture
def scene(database: str) -> Scene:
    return Scene(database)


def test_the_deletion_is_effective_at_once_and_engine_success_is_recorded(scene: Scene) -> None:
    assert deleted_files(scene.dsn, scene.asset) == frozenset()
    state = scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())
    assert state["engine_state"] == "deleted" and state["engine_code"] is None
    assert deleted_files(scene.dsn, scene.asset) == frozenset({scene.file})
    request = scene.sent[0]
    assert (request.method, request.path) == ("DELETE", "/api/v1/datasets/dataset_1/documents")
    assert json.loads(request.body) == {"ids": ["document_1"]} and normal_request_allowed(request)
    assert scene.stopped == [scene.asset]
    assert [e[0] for e in scene.events] == [
        "knowledge_document.delete",
        "knowledge_document.engine_delete",
    ]
    assert (
        scene.events[0][2:4] == (scene.actor.id, scene.events[0][3])
        and scene.events[1][4]["outcome"] == "deleted"
    )


def test_a_failed_engine_delete_keeps_the_document_excluded_and_a_retry_is_explicit(
    scene: Scene,
) -> None:
    scene.answers = [KnowledgeEngineError("rc2_transport_unverified"), reply()]
    state = scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())
    assert (
        state["engine_state"] == "failed"
        and state["engine_code"] == "knowledge_engine_delete_failed"
    )
    assert deleted_files(scene.dsn, scene.asset) == frozenset({scene.file}) and len(scene.sent) == 1
    assert scene.service.states(scene.asset, scene.actor, uuid4())[0]["engine_state"] == "failed"
    done = scene.service.retry(scene.asset, scene.file, scene.actor, uuid4())
    assert done["engine_state"] == "deleted" and done["attempts"] == 2 and len(scene.sent) == 2
    assert (
        scene.service.retry(scene.asset, scene.file, scene.actor, uuid4())["attempts"] == 2
        and len(scene.sent) == 2
    )


@pytest.mark.parametrize(
    ("answer", "state"),
    [
        (reply(102, "Documents not found: ['document_1']"), "deleted"),
        (reply(102, "You don't own the dataset dataset_1"), "failed"),
        (reply(500, "boom"), "failed"),
    ],
)
def test_not_found_is_already_deleted_and_other_engine_errors_are_failures(
    scene: Scene, answer: Any, state: str
) -> None:
    scene.answers = [answer]
    assert (
        scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())["engine_state"] == state
    )


def test_a_file_the_engine_never_indexed_is_deleted_without_an_engine_call(scene: Scene) -> None:
    state = scene.service.delete(scene.asset, scene.other, scene.actor, uuid4())
    assert state["engine_state"] == "deleted" and scene.sent == []


def test_deleting_twice_records_one_fact_and_unknown_documents_and_missing_authority_are_refused(
    scene: Scene,
) -> None:
    scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())
    scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())
    with psycopg.connect(scene.dsn) as connection:
        count = connection.execute(
            "SELECT count(*) FROM platform_content.document_deletion WHERE asset_id=%s",
            (scene.asset,),
        ).fetchone()
    assert count == (1,)
    with pytest.raises(ContentError, match="knowledge_document_not_found"):
        scene.service.delete(scene.asset, uuid4(), scene.actor, uuid4())
    scene.denied = True
    with pytest.raises(AccessDeniedError):
        scene.service.delete(scene.asset, scene.other, scene.actor, uuid4())
    with pytest.raises(AccessDeniedError):
        scene.service.retry(scene.asset, scene.file, scene.actor, uuid4())
    assert deleted_files(scene.dsn, scene.asset) == frozenset({scene.file})


def test_the_deletion_fact_cannot_be_rewritten_or_removed(scene: Scene) -> None:
    scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())
    for statement in (
        "DELETE FROM platform_content.document_deletion WHERE asset_id=%s",
        "UPDATE platform_content.document_deletion SET label='x' WHERE asset_id=%s",
        "UPDATE platform_content.document_deletion SET engine_state='pending' WHERE asset_id=%s",
    ):
        with psycopg.connect(scene.dsn) as connection, pytest.raises(psycopg.errors.CheckViolation):
            connection.execute(statement, (scene.asset,))


def test_the_engine_document_query_runs_on_the_real_schema(scene: Scene) -> None:
    from agent_platform_api.content.document_deletion import DocumentDeletionService as Real

    assert Real.engine_documents(scene.service, scene.asset, uuid4()) == []


def test_engine_documents_are_read_from_every_completed_report() -> None:
    file = uuid4()
    reports = [
        {
            "dataset_id": "d1",
            "sources": [
                {"file_id": str(file), "document_id": "a"},
                {"file_id": str(uuid4()), "document_id": "z"},
            ],
        },
        {"dataset_id": "d2", "sources": [{"file_id": str(file), "document_id": "b"}]},
        {"dataset_id": "d2", "sources": [{"file_id": str(file), "document_id": "b"}]},
        None,
    ]
    assert documents_in(reports, file) == [("d1", "a"), ("d2", "b")]


def test_the_transport_allows_exactly_one_delete_shape() -> None:
    ok = Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b'{"ids":["doc-1"]}')
    assert normal_request_allowed(ok) and delete_request("ds_1", "doc-1") == ok
    refused = [
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b'{"ids":["a","b"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b'{"ids":[]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b'{"ids":["a"],"x":1}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b""),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1", b'{"ids":["a"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/chunks", b'{"ids":["a"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets", b'{"ids":["ds_1"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents?x=1", b'{"ids":["a"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents/doc-1", b'{"ids":["a"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b'{"ids":["a/../b"]}'),
        Rc2WireRequest("DELETE", "/api/v1/datasets/ds_1/documents", b'{"ids":["a"]}', "text/plain"),
    ]
    assert not any(normal_request_allowed(request) for request in refused)
    with pytest.raises(KnowledgeEngineError):
        delete_request("ds/1", "doc")


def test_the_original_finite_qualification_transport_has_no_delete() -> None:
    from agent_platform_api.knowledge_engine import rc2_transport

    source = Path(rc2_transport.__file__).read_text()
    assert "DELETE" not in source


def test_engine_outcome_reads_only_a_well_formed_reply() -> None:
    assert engine_outcome(reply()) == "deleted"
    assert engine_outcome(Rc2WireResponse(200, b"not json")) == "knowledge_engine_delete_failed"
    assert engine_outcome(Rc2WireResponse(200, b'{"code":"0"}')) == "knowledge_engine_delete_failed"


def test_the_engine_call_leaves_the_request_transaction_of_a_protected_request(
    scene: Scene,
) -> None:
    """In an HTTP request the security layer holds an ambient platform connection, and the
    transport refuses to dispatch inside it; the delete must still reach the engine."""
    from agent_platform_api.persistence.connection import (
        platform_connection,
        require_standalone_dispatch,
    )

    original = scene.service.send

    def guarded(request: Rc2WireRequest, current: Any) -> Rc2WireResponse:
        require_standalone_dispatch()
        return original(request, current)

    scene.service.send = guarded  # type: ignore[method-assign]
    with platform_connection(scene.dsn):  # the request's ambient transaction
        state = scene.service.delete(scene.asset, scene.file, scene.actor, uuid4())
    assert state["engine_state"] == "deleted" and len(scene.sent) == 1
