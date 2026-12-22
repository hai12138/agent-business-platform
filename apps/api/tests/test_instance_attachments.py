"""Owned PostgreSQL with synthetic IdP and explicit TEST runtime fixture."""

import base64
import json
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from business_fixtures import structurally_ready_blueprint
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_content_http import request
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.service import ModelingService
from agent_platform_api.content.domain import ContentError, DisableFile, Upload
from agent_platform_api.content.instance_attachment_service import InstanceAttachmentService
from agent_platform_api.content.instance_attachments import AttachFile, RemoveAttachment
from agent_platform_api.content.service import ContentService
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.content_migrations import ContentMigrationRunner
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.instance_attachment_repository import (
    InstanceAttachmentMigrationRunner,
    PostgresInstanceAttachmentRepository,
)
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.role.service import BusinessRoleService
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class Scenario:
    dsn: str
    secured: SecuredHttp
    service: InstanceAttachmentService
    instance: UUID
    file: UUID
    role: UUID
    file_role: UUID

    @property
    def actor(self):
        return Subject(self.secured.reader_id, SubjectKind.HUMAN)

    @property
    def other(self):
        return Subject(self.secured.admin_id, SubjectKind.HUMAN)

    def body(self):
        return AttachFile(
            file_id=self.file,
            purpose="support",
            expected_instance_revision=1,
            idempotency_key=uuid4(),
        )

    def attach(self, body=None, actor=None):
        return self.service.attach(self.instance, body or self.body(), actor or self.actor, uuid4())

    def rules(self, policies):
        self.secured.store.replace_role_policies(
            PermissionDomain.BUSINESS,
            self.role,
            tuple(replace(p, id=uuid4()) for p in policies),
            expected_version=self.secured.store.policy_state()[0],
            actor_id=self.other.id,
        )

    def policies(self):
        return tuple(
            p for p in self.secured.store.policy_snapshot().policies if p.role_id == self.role
        )

    def http(self, method, suffix="", body=None, token="reader-token"):
        return access_request(
            self.secured.app,
            method,
            f"/v1/business-instances/{self.instance}/attachments" + suffix,
            body,
            bearer(token),
        )


@pytest.fixture
def scenario(runtime_database, secured):
    content_migration = ContentMigrationRunner(runtime_database)
    content_migration.up()
    migration = InstanceAttachmentMigrationRunner(runtime_database)
    migration.up()
    try:
        versions = PostgresBusinessRepository(runtime_database)
        modeling = ModelingService(versions)
        data = structurally_ready_blueprint().model_dump(mode="json")
        data.update(
            schema_version="2", runtime_definition={"human_tasks": [], "status_mappings": []}
        )
        business = modeling.create(
            Blueprint.model_validate(data), actor_id=secured.reader_id, trace_id=uuid4()
        )
        version = modeling.freeze(business.id, 1, actor_id=secured.reader_id, trace_id=uuid4())
        repo = PostgresRuntimeRepository(runtime_database)
        runtime = RuntimeService(repo, versions)
        command = runtime.deploy(
            business.id,
            version.id,
            actor_id=secured.reader_id,
            key="fixture-deploy",
            trace_id=uuid4(),
        )
        repo.advance(
            repo.advance(command, "dispatching"),
            "succeeded",
            deployment_id="synthetic-deployment",
            definition_id="synthetic-definition",
        )
        start = runtime.start(
            BusinessStart(
                deployment_id=command.target_id, source="api", idempotency_key="fixture-start"
            ),
            actor_id=secured.reader_id,
            trace_id=uuid4(),
        )
        roles = BusinessRoleService(PostgresBusinessRoleRepository(runtime_database))
        role = roles.create_role(code="attachment-reader", name="Explicit attachment grants")
        roles.assign_user(role.id, secured.reader_id)
        roles.assign_user(role.id, secured.admin_id)
        rules = tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.BUSINESS,
                action,
                resource,
                DecisionEffect.ALLOW,
                environment="TEST",
                business_id=business.id,
                business_version_id=version.id,
            )
            for resource, actions in [
                ("business_resource", ["read"]),
                ("business_attachment", ["read", "attach", "detach"]),
            ]
            for action in actions
        )
        secured.store.replace_role_policies(
            PermissionDomain.BUSINESS,
            role.id,
            rules,
            expected_version=secured.store.policy_state()[0],
            actor_id=secured.admin_id,
        )
        file_role = secured.roles.create_role(code="attachment-file", name="Explicit File grants")
        secured.roles.assign_user(file_role.id, secured.reader_id)
        secured.roles.assign_user(file_role.id, secured.admin_id)
        secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            file_role.id,
            tuple(
                PermissionPolicy(
                    uuid4(),
                    file_role.id,
                    PermissionDomain.PLATFORM,
                    a,
                    "file",
                    DecisionEffect.ALLOW,
                    environment="TEST",
                )
                for a in ("read", "create", "disable")
            ),
            expected_version=secured.store.policy_state()[0],
            actor_id=secured.admin_id,
        )
        content = ContentService(PostgresContentRepository(runtime_database), secured.access)
        actor = Subject(secured.reader_id, SubjectKind.HUMAN)
        file = content.upload(
            Upload(
                name="note.txt",
                media_type="text/plain",
                environment="TEST",
                content_base64=base64.b64encode(b"instance note").decode(),
                idempotency_key=uuid4(),
            ),
            actor,
            uuid4(),
        )
        secured.app.state.runtime_service = runtime
        secured.app.state.content_service = content
        yield Scenario(
            runtime_database,
            secured,
            InstanceAttachmentService(
                PostgresInstanceAttachmentRepository(runtime_database), content, runtime
            ),
            start.target_id,
            file.resource_id,
            role.id,
            file_role.id,
        )
    finally:
        migration.down()
        content_migration.down()


def test_exact_context_original_bytes_duplicate_removal_and_unchanged_runtime(scenario):
    s = scenario
    before = s.service.runtime.repository.instance(s.instance)
    body = s.body()
    first = s.attach(body)
    assert s.attach(body) == first
    second = s.attach()
    assert second.attachment_id == first.attachment_id
    record = s.service.get(s.instance, first.attachment_id, s.actor, uuid4())
    assert (record.business_id, record.business_version_id) == (
        before.business_id,
        before.version_id,
    )
    assert (
        record.business_hash
        == s.service.runtime.repository.deployment(before.deployment_id).snapshot_hash
    )
    assert s.service.download(s.instance, record.id, s.actor, uuid4()) == b"instance note"
    removal = RemoveAttachment(
        expected_revision=1, expected_instance_revision=1, idempotency_key=uuid4()
    )
    accepted = s.service.remove(s.instance, record.id, removal, s.actor, uuid4())
    assert s.service.remove(s.instance, record.id, removal, s.actor, uuid4()) == accepted
    assert s.service.get(s.instance, record.id, s.actor, uuid4()).state == "removed"
    assert s.service.content.download(s.file, s.actor, uuid4())[1] == b"instance note"
    assert s.service.runtime.repository.instance(s.instance) == before
    with pytest.raises(ContentError, match="removed"):
        s.service.download(s.instance, record.id, s.actor, uuid4())
    with pytest.raises(ContentError, match="existing_conflict"):
        s.attach()


def test_cross_user_shared_read_creator_only_detach_and_private_receipts(scenario, monkeypatch):
    s = scenario
    monkeypatch.setattr(
        PostgresRuntimePeople, "field_scope", lambda self, business, user, version=None: "all_nodes"
    )
    r = s.attach()
    record = s.service.get(s.instance, r.attachment_id, s.other, uuid4())
    assert record.creator_id == s.actor.id
    duplicate = s.attach(actor=s.other)
    assert duplicate.attachment_id == record.id
    assert (
        s.service.receipt(s.instance, "attach", duplicate.idempotency_key, s.other, uuid4())
        == duplicate
    )
    with pytest.raises(ContentError, match="receipt_not_found"):
        s.service.receipt(s.instance, "attach", r.idempotency_key, s.other, uuid4())
    with pytest.raises(AccessDeniedError):
        s.service.remove(
            s.instance,
            record.id,
            RemoveAttachment(
                expected_revision=1, expected_instance_revision=1, idempotency_key=uuid4()
            ),
            s.other,
            uuid4(),
        )
    assert s.service.get(s.instance, record.id, s.actor, uuid4()).state == "attached"


@pytest.mark.parametrize(
    "resource,action",
    [
        ("business_resource", "read"),
        ("business_attachment", "read"),
        ("business_attachment", "attach"),
        ("business_attachment", "detach"),
    ],
)
def test_each_independent_current_permission_is_required(scenario, resource, action):
    s = scenario
    r = s.attach()
    rules = s.policies()
    s.rules(p for p in rules if (p.resource_type, p.action) != (resource, action))
    with pytest.raises(AccessDeniedError):
        if action == "detach":
            s.service.remove(
                s.instance,
                r.attachment_id,
                RemoveAttachment(
                    expected_revision=1, expected_instance_revision=1, idempotency_key=uuid4()
                ),
                s.actor,
                uuid4(),
            )
        else:
            s.attach()
    if action == "attach":
        assert s.service.get(s.instance, r.attachment_id, s.actor, uuid4())
        with pytest.raises(AccessDeniedError):
            s.service.receipt(s.instance, "attach", r.idempotency_key, s.actor, uuid4())


@pytest.mark.parametrize(
    "field,value", [("environment", "PROD"), ("business_id", None), ("business_version_id", None)]
)
def test_exact_business_version_and_environment_never_follow_other_grants(scenario, field, value):
    s = scenario
    s.rules(
        replace(p, **{field: value or uuid4()}) if p.resource_type == "business_attachment" else p
        for p in s.policies()
    )
    with pytest.raises(AccessDeniedError):
        s.attach()


def test_owned_scope_is_instance_applicant_not_creator_or_file_owner(scenario, monkeypatch):
    s = scenario
    monkeypatch.setattr(
        PostgresRuntimePeople, "field_scope", lambda self, business, user, version=None: "all_nodes"
    )
    s.attach(actor=s.other)
    s.rules(
        replace(p, scope=DataScope.SELF_OWNED) if p.resource_type == "business_attachment" else p
        for p in s.policies()
    )
    assert len(s.service.page(s.instance, s.actor, uuid4(), 100, 0).items) == 1
    with pytest.raises(AccessDeniedError):
        s.service.page(s.instance, s.other, uuid4(), 100, 0)


@pytest.mark.parametrize("state", ["completed", "cancelled"])
def test_terminal_context_reads_receipts_but_denies_all_mutations(scenario, state):
    s = scenario
    body = s.body()
    r = s.attach(body)
    with psycopg.connect(s.dsn) as c:
        c.execute(
            "UPDATE platform_runtime.instances SET workflow_state=%s,"
            "revision=revision+1 WHERE id=%s",
            (state, s.instance),
        )
    assert s.service.download(s.instance, r.attachment_id, s.actor, uuid4()) == b"instance note"
    assert s.service.receipt(s.instance, "attach", r.idempotency_key, s.actor, uuid4()) == r
    for revision in (1, 2):
        with pytest.raises(ContentError, match="context_conflict"):
            s.attach(body.model_copy(update={"expected_instance_revision": revision}))
        with pytest.raises(ContentError, match="context_conflict"):
            s.service.remove(
                s.instance,
                r.attachment_id,
                RemoveAttachment(
                    expected_revision=1,
                    expected_instance_revision=revision,
                    idempotency_key=uuid4(),
                ),
                s.actor,
                uuid4(),
            )


def test_file_revocation_hides_list_and_denies_receipt_download(scenario):
    s = scenario
    r = s.attach()
    s.service.content.disable(
        "file",
        s.file,
        DisableFile(idempotency_key=uuid4(), reason="fixture revocation"),
        s.actor,
        uuid4(),
    )
    assert s.service.page(s.instance, s.actor, uuid4(), 100, 0).items == ()
    with pytest.raises(ContentError):
        s.service.download(s.instance, r.attachment_id, s.actor, uuid4())
    with pytest.raises(ContentError):
        s.service.receipt(s.instance, "attach", r.idempotency_key, s.actor, uuid4())


def test_racing_retry_and_changed_key_payload(scenario):
    s = scenario
    body = s.body()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: s.attach(body), range(2)))
    assert results[0] == results[1]
    with pytest.raises(ContentError, match="idempotency_conflict"):
        s.attach(body.model_copy(update={"purpose": "changed"}))
    assert len(s.service.page(s.instance, s.actor, uuid4(), 100, 0).items) == 1


def test_http_closed_input_authentication_and_instance_navigation(scenario):
    s = scenario
    body = s.body().model_dump(mode="json")
    assert s.http("POST", body=body, token="invalid")[0] == 401
    assert s.http("POST", body={**body, "creator_id": str(s.other.id)})[0] == 422
    status, r = s.http("POST", body=body)
    assert status == 200, r
    assert s.http("GET", "/" + r["attachment_id"])[0] == 200
    with pytest.raises(ContentError, match="context_not_found"):
        s.service.get(uuid4(), UUID(r["attachment_id"]), s.actor, uuid4())
    with pytest.raises(AccessDeniedError):
        s.service.page(s.instance, Subject(s.actor.id, SubjectKind.SERVICE), uuid4(), 100, 0)


def test_atomic_failure_keeps_no_association_event_or_receipt(scenario, monkeypatch):
    s = scenario

    def fail(*args, **kwargs):
        raise RuntimeError("receipt write failed")

    monkeypatch.setattr(s.service.repository, "save_receipt", fail)
    with pytest.raises(RuntimeError, match="receipt write failed"):
        s.attach()
    with psycopg.connect(s.dsn) as c:
        for table in [
            "instance_attachment",
            "instance_attachment_outbox",
            "instance_attachment_receipt",
        ]:
            assert c.execute("SELECT count(*) FROM platform_content." + table).fetchone()[0] == 0


def test_migration_restrictive_rollback_and_immutable_sources(scenario):
    s = scenario
    r = s.attach()
    migration = InstanceAttachmentMigrationRunner(s.dsn)
    with psycopg.connect(s.dsn) as c:
        c.execute(
            "CREATE TABLE platform_content.instance_guard "
            "(id uuid REFERENCES platform_content.instance_attachment(id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            migration.down()
        assert s.service.get(s.instance, r.attachment_id, s.actor, uuid4())
    finally:
        with psycopg.connect(s.dsn) as c:
            c.execute("DROP TABLE platform_content.instance_guard")
    with pytest.raises(psycopg.errors.RaiseException, match="immutable content evidence"):
        with psycopg.connect(s.dsn) as c:
            c.execute(
                "UPDATE platform_content.instance_attachment SET purpose='rewrite' WHERE id=%s",
                (r.attachment_id,),
            )


def test_explicit_deny_wins_and_no_administrator_default(scenario):
    s = scenario
    rules = s.policies()
    attach = next(
        p for p in rules if p.resource_type == "business_attachment" and p.action == "attach"
    )
    s.rules([*rules, replace(attach, id=uuid4(), effect=DecisionEffect.DENY)])
    for actor in (s.actor, s.other):
        with pytest.raises(AccessDeniedError):
            s.attach(actor=actor)
    s.rules(p for p in rules if p.resource_type != "business_attachment")
    assert s.http("GET", token="admin-token")[0] == 403


@pytest.mark.parametrize(
    "scope", [DataScope.ORGANIZATION, DataScope.ORGANIZATION_UNIT, DataScope.ORGANIZATION_SUBTREE]
)
def test_missing_instance_organization_facts_deny(scenario, scope):
    s = scenario
    s.rules(
        replace(p, scope=scope) if p.resource_type == "business_attachment" else p
        for p in s.policies()
    )
    with pytest.raises(AccessDeniedError):
        s.attach()


def test_explicit_resources_select_instance_and_not_attachment(scenario):
    s = scenario
    rules = s.policies()
    s.rules(
        replace(p, scope=DataScope.EXPLICIT_RESOURCES, resource_ids=(s.instance,))
        if p.resource_type == "business_attachment"
        else p
        for p in rules
    )
    r = s.attach()
    assert s.service.get(s.instance, r.attachment_id, s.actor, uuid4())
    s.rules(
        replace(p, scope=DataScope.EXPLICIT_RESOURCES, resource_ids=(r.attachment_id,))
        if p.resource_type == "business_attachment"
        else p
        for p in rules
    )
    with pytest.raises(AccessDeniedError):
        s.service.get(s.instance, r.attachment_id, s.actor, uuid4())


def test_file_read_grant_and_enabled_human_remain_live(scenario):
    s = scenario
    r = s.attach()
    store = s.secured.store
    policies = tuple(
        replace(p, id=uuid4())
        for p in store.policy_snapshot().policies
        if p.role_id == s.file_role and p.action != "read"
    )
    store.replace_role_policies(
        PermissionDomain.PLATFORM,
        s.file_role,
        policies,
        expected_version=store.policy_state()[0],
        actor_id=s.other.id,
    )
    assert s.service.page(s.instance, s.actor, uuid4(), 100, 0).items == ()
    with pytest.raises(AccessDeniedError):
        s.service.receipt(s.instance, "attach", r.idempotency_key, s.actor, uuid4())
    s.secured.identities.set_platform_user_status(s.actor.id, LifecycleStatus.DISABLED)
    assert s.http("GET")[0] == 401


def test_stale_instance_and_attachment_revision_never_write(scenario):
    s = scenario
    with pytest.raises(ContentError, match="context_conflict"):
        s.attach(s.body().model_copy(update={"expected_instance_revision": 2}))
    r = s.attach()
    with pytest.raises(ContentError, match="revision_conflict"):
        s.service.remove(
            s.instance,
            r.attachment_id,
            RemoveAttachment(
                expected_revision=2, expected_instance_revision=1, idempotency_key=uuid4()
            ),
            s.actor,
            uuid4(),
        )
    assert s.service.get(s.instance, r.attachment_id, s.actor, uuid4()).state == "attached"


def test_independent_process_uses_persisted_facts_and_composition(scenario):
    s = scenario
    r = s.attach()
    probe = """
import json, sys
from test_access_http import access_request, bearer
from test_model_governance_http import restart_app
status, value = access_request(restart_app(), 'GET', sys.argv[1], headers=bearer('reader-token'))
print(json.dumps({'status':status,'value':value}))
"""
    path = f"/v1/business-instances/{s.instance}/attachments/{r.attachment_id}"
    result = subprocess.run(
        [sys.executable, "-c", probe, path], capture_output=True, text=True, check=True, timeout=20
    )
    result = json.loads(result.stdout)
    assert result["status"] == 200, result
    assert result["value"]["business_version_id"] == str(
        s.service.runtime.repository.instance(s.instance).version_id
    )
    assert result["value"]["id"] == str(r.attachment_id)


def test_real_tcp_receipt_queries_closed_inputs_and_original_binary(scenario):
    s = scenario
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(s.secured.app, host="127.0.0.1", port=port, log_level="error")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.02)
        assert server.started
        origin = f"http://127.0.0.1:{port}"
        base = f"business-instances/{s.instance}"
        status, r = request(origin, base + "/attachments", "POST", s.body().model_dump(mode="json"))
        assert status == 200, r
        receipt = base + "/attachment-receipts/" + r["idempotency_key"] + "?operation=attach"
        assert request(origin, receipt) == (200, r)
        assert request(origin, receipt + "&operation=remove")[0] == 422
        assert request(origin, base + "/attachments?owner_id=" + str(s.other.id))[0] == 422
        with urlopen(
            Request(
                origin + "/v1/" + base + "/attachments/" + r["attachment_id"] + "/content",
                headers={"Authorization": "Bearer reader-token"},
            ),
            timeout=5,
        ) as response:
            assert response.read() == b"instance note"
            assert response.headers["Cache-Control"] == "no-store"
            assert response.headers["X-Content-Type-Options"] == "nosniff"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        assert not thread.is_alive()


def test_an_open_task_candidate_counts_as_a_participant_for_reading_attachments_only(
    scenario, monkeypatch
):
    s = scenario
    monkeypatch.setattr(
        PostgresRuntimePeople, "field_scope", lambda self, business, user, version=None: "all_nodes"
    )
    monkeypatch.setattr(
        PostgresRuntimeRepository, "instance_open_candidates", lambda self, instance: (s.other.id,)
    )
    seen = []
    authorization = s.secured.access.authorization
    real = authorization.authorize

    def spy(context, *args, **kwargs):
        if context.resource.resource_type == "business_attachment":
            seen.append((context.action, s.other.id in context.resource.participant_ids))
        return real(context, *args, **kwargs)

    monkeypatch.setattr(authorization, "authorize", spy)
    s.service.context(s.instance, s.other, uuid4(), action="attach")
    assert seen == [("read", True), ("attach", False)]  # candidates read; only handlers write
    seen.clear()
    s.service.context(s.instance, s.other, uuid4(), action="read")
    assert seen == [("read", True)]
