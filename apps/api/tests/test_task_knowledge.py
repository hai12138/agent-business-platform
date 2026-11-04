"""The task's explicit immutable bindings are the only source of node knowledge reads."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_agent_published_knowledge import CurrentAuthorityContent, MemorySources

from agent_platform_api.agent.knowledge import LocalAgentKnowledge
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceKind, ResourceReference
from agent_platform_api.content.domain import ContentError, digest
from agent_platform_api.content.published_knowledge import PlatformPublishedKnowledge
from agent_platform_api.runtime.task_knowledge import ReadNodeKnowledge, TaskKnowledgeService


class Fixture:
    def __init__(self):
        self.original = MemorySources()
        self.content = CurrentAuthorityContent(self.original)
        self.reader = PlatformPublishedKnowledge(self.content)
        self.actor = Subject(self.original.actor, SubjectKind.HUMAN)
        self.reference = ResourceReference(resource_id=self.original.asset_id, version="2")
        self.requirement = SimpleNamespace(
            id=uuid4(),
            kind=ResourceKind.KNOWLEDGE,
            source_node_id="handle",
            confirmed=True,
            description="报修单提交后由谁处理",
        )
        self.blueprint = SimpleNamespace(
            workflow=SimpleNamespace(nodes=[SimpleNamespace(id="handle", kind="human_task")]),
            requirements=[self.requirement],
            bindings=[
                SimpleNamespace(requirement_id=self.requirement.id, reference=self.reference)
            ],
        )
        self.instance = SimpleNamespace(id=uuid4(), business_id=uuid4(), version_id=uuid4())
        self.task = SimpleNamespace(
            id=uuid4(), revision=4, instance_id=self.instance.id, node_id="handle"
        )
        self.tasks = SimpleNamespace(
            read=Mock(return_value=self.task),
            human=SimpleNamespace(
                runtime=SimpleNamespace(instance=Mock(return_value=self.instance)),
                versions=SimpleNamespace(
                    version=Mock(return_value=SimpleNamespace(blueprint=self.blueprint))
                ),
            ),
        )
        self.saved = []
        self.repository = SimpleNamespace(
            transaction=nullcontext,
            save=Mock(side_effect=self.saved.append),
            existing=lambda task, actor, key: next(
                (
                    r
                    for r in self.saved
                    if (r.configuration.task_id, r.actor_id, r.idempotency_key)
                    == (task, actor, key)
                ),
                None,
            ),
        )
        self.service = TaskKnowledgeService(
            self.tasks, self.reader, self.repository, LocalAgentKnowledge(self.reader)
        )
        self.configuration = self.service.configuration(self.task.id, self.actor, uuid4())
        self.request = ReadNodeKnowledge(
            expected_task_revision=self.task.revision,
            configuration_digest=digest(self.configuration.model_dump(mode="json")),
            idempotency_key=uuid4(),
        )

    def read(self):
        return self.service.read(self.task.id, self.request, self.actor, uuid4())


def test_explicit_node_read_records_original_sources_without_changing_workflow():
    f = Fixture()
    assert f.saved == []
    before = vars(f.task).copy(), vars(f.instance).copy()
    value = f.read()
    assert value.configuration.business_version_id == f.instance.version_id
    assert value.configuration.node_id == "handle"
    assert value.sources[0].document.text == f.original.raw.decode()
    assert value.sources[0].document.source_sha256 == f.original.hash
    assert value.configuration.bindings[0].reference == f.reference
    assert len(f.saved) == 1 and before == (vars(f.task), vars(f.instance))


def test_original_receipt_survives_task_progress_without_new_read_event():
    f = Fixture()
    first = f.read()
    f.task.revision += 1
    assert f.read() == first
    assert f.service.receipt(f.task.id, f.request.idempotency_key, f.actor, uuid4()) == first
    assert len(f.saved) == 1


@pytest.mark.parametrize("change", ["unconfirmed", "unbound", "wrong_node", "uncovered"])
def test_no_invented_node_binding_or_coverage(change):
    f = Fixture()
    if change == "unconfirmed":
        f.requirement.confirmed = False
    elif change == "unbound":
        f.blueprint.bindings = []
    elif change == "wrong_node":
        f.requirement.source_node_id = "another"
    else:
        f.requirement.description = "not confirmed coverage"
    with pytest.raises(ContentError):
        f.read()
    assert f.saved == []


@pytest.mark.parametrize("target", ["task", "knowledge_asset", "file"])
def test_current_revocation_blocks_original_read_evidence(target):
    f = Fixture()
    f.read()
    if target == "task":
        f.tasks.read.side_effect = AccessDeniedError()
    else:
        f.content.denied.add(target)
    with pytest.raises(AccessDeniedError):
        f.service.receipt(f.task.id, f.request.idempotency_key, f.actor, uuid4())
    assert len(f.saved) == 1


def test_changed_task_revision_requires_fresh_configuration_before_new_read():
    f = Fixture()
    f.task.revision += 1
    with pytest.raises(ContentError, match="configuration_changed"):
        f.read()
    assert f.saved == []


def test_same_key_changed_body_is_conflict_and_foreign_reader_has_no_receipt():
    f = Fixture()
    f.read()
    f.request = f.request.model_copy(update={"expected_task_revision": 5})
    with pytest.raises(ContentError, match="idempotency_conflict"):
        f.read()
    f.actor = Subject(uuid4(), SubjectKind.HUMAN)
    with pytest.raises(AccessDeniedError):
        f.service.receipt(f.task.id, f.request.idempotency_key, f.actor, uuid4())
    assert len(f.saved) == 1


def test_service_identity_cannot_record_human_read():
    f = Fixture()
    f.actor = Subject(f.actor.id, SubjectKind.SERVICE)
    with pytest.raises(AccessDeniedError):
        f.read()
    assert f.saved == []


def test_http_routes_use_same_original_receipt_and_reject_undocumented_inputs():
    import json

    from fastapi import FastAPI
    from test_model_credential_ingress import request

    from agent_platform_api.authorization.http import _route
    from agent_platform_api.content.api import get_subject
    from agent_platform_api.runtime.task_knowledge_api import get_service, router

    f = Fixture()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: f.service
    app.dependency_overrides[get_subject] = lambda: f.actor
    base = f"/v1/human-tasks/{f.task.id}/knowledge"
    assert request(app, path=base, method="GET")[0] == 200 and not f.saved
    status, value, headers, _ = request(
        app, path=base + "/reads", chunks=(json.dumps(f.request.model_dump(mode="json")).encode(),)
    )
    assert status == 201 and headers[b"cache-control"] == b"no-store"
    assert (
        request(app, path=base + "/receipts/" + str(f.request.idempotency_key), method="GET")[1]
        == value
    )
    assert len(f.saved) == 1
    assert request(app, path=base, method="GET", query=b"unexpected=1")[0] == 422
    assert request(app, path=base + "/reads", chunks=(b'{"sources":[]}',))[0] == 422
    assert _route("GET", base, b"") is not None
    assert _route("POST", base + "/reads", b"{}") is not None
