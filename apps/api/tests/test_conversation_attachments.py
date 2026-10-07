"""Owned PG attachment boundary; external identity only is synthetic."""

import base64
import json
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_content_http import request
from test_conversation_service import conversation_database as conversation_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.conversation_domain import Conversation, ConversationRequest
from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.attachment_service import AttachmentService
from agent_platform_api.content.attachments import AttachFile, RemoveAttachment
from agent_platform_api.content.domain import ContentError, DisableFile, Upload
from agent_platform_api.content.service import ContentService
from agent_platform_api.main import create_app
from agent_platform_api.persistence.attachment_repository import (
    AttachmentMigrationRunner,
    PostgresAttachmentRepository,
)
from agent_platform_api.persistence.content_migrations import ContentMigrationRunner
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.role.domain import RoleStatus

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class Scenario:
    dsn: str
    authority: EntryAuthorityScenario
    service: AttachmentService
    conversation: Conversation
    file_id: UUID
    role_id: UUID

    @property
    def owner(self):
        return self.authority.assembly.source.subject

    def attach(self, **changes):
        body = AttachFile(
            file_id=self.file_id,
            purpose="Supporting note",
            expected_conversation_revision=1,
            idempotency_key=uuid4(),
        )
        body = body.model_copy(update=changes)
        return self.service.attach(self.conversation.id, body, self.owner, uuid4())


@pytest.fixture
def attachment_scenario(
    conversation_database: str, entry_authority: EntryAuthorityScenario
) -> Iterator[Scenario]:
    content_runner = ContentMigrationRunner(conversation_database)
    content_runner.up()
    runner = AttachmentMigrationRunner(conversation_database)
    runner.up()
    try:
        authority = entry_authority.assembly.service.authority
        access = AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
        owner = entry_authority.assembly.source.subject
        role = entry_authority.platform_roles.create_role(code="attachment-file", name="File grant")
        entry_authority.platform_roles.assign_user(role.id, owner.id)
        access.repository.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(
                PermissionPolicy(
                    uuid4(),
                    role.id,
                    PermissionDomain.PLATFORM,
                    action,
                    "file",
                    DecisionEffect.ALLOW,
                    environment="TEST",
                )
                for action in ("read", "create", "disable")
            ),
            expected_version=access.repository.policy_snapshot().version,
            actor_id=owner.id,
        )
        configuration = entry_authority.configure(
            AgentEntryPolicy(
                access=HumanEntrySelector(user_ids=(owner.id,)),
                test_audience_user_ids=(owner.id,),
                channels=("web", "h5"),
            )
        )
        conversations = ConversationService(
            PostgresConversationRepository(conversation_database), entry_authority.entry
        )
        conversation = conversations.create_test(
            ConversationRequest(
                configuration_id=configuration.id,
                channel="web",
                title="Attachment context",
                idempotency_key="attachment-context",
            ),
            subject=owner,
            trace_id=uuid4(),
        )
        content = ContentService(PostgresContentRepository(conversation_database), access)
        file = content.upload(
            Upload(
                name="note.txt",
                media_type="text/plain",
                environment="TEST",
                content_base64=base64.b64encode(b"original note").decode(),
                idempotency_key=uuid4(),
            ),
            owner,
            uuid4(),
        )
        yield Scenario(
            conversation_database,
            entry_authority,
            AttachmentService(
                PostgresAttachmentRepository(conversation_database), content, conversations
            ),
            conversation,
            file.resource_id,
            role.id,
        )
    finally:
        runner.down()
        content_runner.down()


def test_fixed_context_duplicate_receipt_removal_and_original_bytes(attachment_scenario: Scenario):
    s = attachment_scenario
    receipt = s.attach()
    duplicate = s.attach()
    assert duplicate.attachment_id == receipt.attachment_id
    assert duplicate.event_id == receipt.event_id
    record = s.service.get(s.conversation.id, receipt.attachment_id, s.owner, uuid4())
    assert record.agent_version_id == s.conversation.agent_version_id
    assert record.agent_hash == s.conversation.agent_hash
    assert s.service.download(s.conversation.id, record.id, s.owner, uuid4()) == b"original note"
    assert (
        s.service.receipt(s.conversation.id, "attach", receipt.idempotency_key, s.owner, uuid4())
        == receipt
    )
    with pytest.raises(ContentError, match="attachment_existing_conflict"):
        s.attach(purpose="different")
    removal = RemoveAttachment(
        expected_revision=1, expected_conversation_revision=1, idempotency_key=uuid4()
    )
    removed = s.service.remove(s.conversation.id, record.id, removal, s.owner, uuid4())
    assert removed.accepted_revision == 2
    assert s.service.remove(s.conversation.id, record.id, removal, s.owner, uuid4()) == removed
    assert s.service.get(s.conversation.id, record.id, s.owner, uuid4()).state == "removed"
    with pytest.raises(ContentError, match="attachment_removed"):
        s.service.download(s.conversation.id, record.id, s.owner, uuid4())
    with pytest.raises(ContentError, match="attachment_existing_conflict"):
        s.attach()
    assert s.service.content.download(s.file_id, s.owner, uuid4())[1] == b"original note"
    with psycopg.connect(s.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_content.attachment_outbox"
        ).fetchone() == (2,)
        assert connection.execute("SELECT count(*) FROM platform_content.asset").fetchone() == (0,)


@pytest.mark.parametrize("boundary", ["file_grant", "entry", "disabled_file", "other_owner"])
def test_current_authority_intersection(attachment_scenario: Scenario, boundary: str):
    s = attachment_scenario
    receipt = s.attach()
    actor = s.owner
    if boundary == "file_grant":
        access = s.service.content.access.repository
        access.replace_role_policies(
            PermissionDomain.PLATFORM,
            s.role_id,
            (),
            expected_version=access.policy_snapshot().version,
            actor_id=s.owner.id,
        )
    elif boundary == "entry":
        s.authority.platform_roles.set_role_status(s.authority.manager_id, RoleStatus.DISABLED)
    elif boundary == "disabled_file":
        s.service.content.disable(
            "file",
            s.file_id,
            DisableFile(reason="Withdraw", idempotency_key=uuid4()),
            actor,
            uuid4(),
        )
    else:
        actor = s.authority.assembly.source.other
    for operation in (
        lambda: s.service.get(s.conversation.id, receipt.attachment_id, actor, uuid4()),
        lambda: s.service.download(s.conversation.id, receipt.attachment_id, actor, uuid4()),
        lambda: s.service.receipt(
            s.conversation.id, "attach", receipt.idempotency_key, actor, uuid4()
        ),
    ):
        with pytest.raises((AccessDeniedError, ContentError)):
            operation()


def test_archive_revision_and_cross_context_fail_closed(attachment_scenario: Scenario):
    s = attachment_scenario
    receipt = s.attach()
    with pytest.raises(ContentError, match="attachment_not_found"):
        s.service.repository.get(uuid4(), receipt.attachment_id)
    with pytest.raises(ContentError, match="attachment_context_conflict"):
        s.attach(expected_conversation_revision=2)
    s.service.conversations.archive(s.conversation.id, 1, subject=s.owner, trace_id=uuid4())
    assert s.service.get(s.conversation.id, receipt.attachment_id, s.owner, uuid4()).revision == 1
    with pytest.raises(ContentError, match="attachment_context_conflict"):
        s.attach()


def test_authenticated_http_closed_input_and_receipt(attachment_scenario: Scenario):
    s = attachment_scenario
    app = create_app(access_application=s.service.content.access)
    app.state.content_service = s.service.content
    app.state.conversation_service = s.service.conversations
    path = f"/v1/conversations/{s.conversation.id}/attachments"
    body = dict(
        file_id=str(s.file_id),
        purpose="HTTP note",
        expected_conversation_revision=1,
        idempotency_key=str(uuid4()),
    )
    assert access_request(app, "POST", path, body)[0] == 401
    assert access_request(
        app, "POST", path, {**body, "provider": "secret-marker"}, bearer("reader-token")
    ) == (422, {"code": "invalid_content_input"})
    status, value = access_request(app, "POST", path, body, bearer("reader-token"))
    assert status == 200, value
    assert isinstance(value, dict)
    assert value["conversation_id"] == str(s.conversation.id)
    assert access_request(app, "GET", path, headers=bearer("reader-token"))[0] == 200
    status, page = access_request(app, "GET", path, headers=bearer("reader-token"))
    assert status == 200
    assert isinstance(page, dict)
    assert len(page["items"]) == 1


@pytest.fixture
def attachment_origin(attachment_scenario: Scenario) -> Iterator[str]:
    s = attachment_scenario
    app = create_app(access_application=s.service.content.access)
    app.state.content_service = s.service.content
    app.state.conversation_service = s.service.conversations
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(64)
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()
        assert not thread.is_alive()


def test_tcp_recovery_closed_query_and_concurrent_duplicate(
    attachment_scenario: Scenario, attachment_origin: str
):
    s, origin = attachment_scenario, attachment_origin
    path = f"conversations/{s.conversation.id}/attachments"
    idempotency_key = uuid4()
    body = dict(
        file_id=str(s.file_id),
        purpose="TCP note",
        expected_conversation_revision=1,
        idempotency_key=str(idempotency_key),
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: request(origin, path, "POST", body), range(2)))
    assert replies[0] == replies[1] and replies[0][0] == 200
    receipt = replies[0][1]
    lookup = f"conversations/{s.conversation.id}/attachment-receipts/{body['idempotency_key']}"
    assert request(origin, lookup + "?operation=attach") == (200, receipt)
    assert request(origin, lookup + "?operation=remove")[0] == 404
    assert request(origin, path + "?include_removed=secret")[0] == 422
    assert request(origin, path + "?limit=2&limit=3")[0] == 422
    assert request(origin, path, "POST", {**body, "purpose": "changed"})[0] == 409
    assert len(request(origin, path)[1]["items"]) == 1
    with urlopen(
        Request(
            origin + "/v1/" + path + "/" + receipt["attachment_id"] + "/content",
            headers={"Authorization": "Bearer reader-token"},
        ),
        timeout=5,
    ) as response:
        assert response.read() == b"original note"
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"

    # A fresh application service reads the retained receipt without replaying a write.
    restarted = AttachmentService(
        PostgresAttachmentRepository(s.dsn), s.service.content, s.service.conversations
    )
    assert (
        str(
            restarted.receipt(
                s.conversation.id, "attach", idempotency_key, s.owner, uuid4()
            ).attachment_id
        )
        == receipt["attachment_id"]
    )


def test_atomic_receipt_failure_rolls_back_association_event(
    attachment_scenario: Scenario, monkeypatch
):
    s = attachment_scenario

    def fail(*args):
        raise RuntimeError("receipt store fault")

    monkeypatch.setattr(s.service.repository, "save_receipt", fail)
    with pytest.raises(RuntimeError, match="receipt store fault"):
        s.attach()
    with psycopg.connect(s.dsn) as connection:
        for table in ("conversation_attachment", "attachment_outbox", "attachment_receipt"):
            assert connection.execute(
                "SELECT count(*) FROM platform_content." + table
            ).fetchone() == (0,)
    assert s.service.content.file(s.file_id, s.owner, uuid4()).disabled is False


def test_sql_immutable_and_context_digest_guard(attachment_scenario: Scenario):
    s = attachment_scenario
    receipt = s.attach()
    with pytest.raises(psycopg.Error), psycopg.connect(s.dsn) as connection:
        connection.execute("UPDATE platform_content.conversation_attachment SET purpose='changed'")
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(s.dsn) as connection:
        connection.execute(
            "INSERT INTO platform_content.conversation_attachment "
            "(id,conversation_id,owner_id,agent_version_id,agent_hash,"
            "file_id,file_sha256,purpose,event_id) "
            "SELECT %s,conversation_id,owner_id,agent_version_id,%s,"
            "file_id,file_sha256,purpose,event_id "
            "FROM platform_content.conversation_attachment WHERE id=%s",
            (uuid4(), "0" * 64, receipt.attachment_id),
        )
    assert len(s.service.page(s.conversation.id, s.owner, uuid4(), 100, 0).items) == 1


@pytest.mark.parametrize("boundary", ["entry_audience", "human_disabled"])
def test_live_entry_and_human_lifecycle(attachment_scenario: Scenario, boundary: str):
    s = attachment_scenario
    receipt = s.attach()
    if boundary == "entry_audience":
        configuration = s.authority.administration.repository.get(s.conversation.configuration_id)
        s.authority.administration.configure(
            configuration.agent_id,
            configuration.agent_version_id,
            configuration.revision,
            configuration.policy.model_copy(
                update={"test_audience_user_ids": (s.authority.assembly.source.other.id,)}
            ),
            subject=s.owner,
            trace_id=uuid4(),
        )
    else:
        from agent_platform_api.identity.domain import LifecycleStatus

        # Preserve the real administrator hard gate; this owner is the fixture bootstrap user.
        backup = s.authority.assembly.source.other
        s.authority.identities.bind_identity(
            platform_user_id=backup.id,
            issuer="https://http.example.test",
            subject="attachment-backup-admin",
        )
        administrator_role = next(
            policy.role_id
            for policy in s.service.content.access.repository.policy_snapshot().policies
            if policy.resource_type == "permission_policy" and policy.action == "update"
        )
        s.authority.platform_roles.assign_user(administrator_role, backup.id)
        s.authority.identities.set_platform_user_status(s.owner.id, LifecycleStatus.DISABLED)
    with pytest.raises(AccessDeniedError):
        s.service.get(s.conversation.id, receipt.attachment_id, s.owner, uuid4())
    with pytest.raises(AccessDeniedError):
        s.service.page(s.conversation.id, s.owner, uuid4(), 100, 0)


def test_restrictive_down_preserves_all_tables_atomically(attachment_scenario: Scenario):
    s = attachment_scenario
    receipt = s.attach()
    with psycopg.connect(s.dsn) as connection:
        connection.execute(
            "CREATE VIEW platform_content.attachment_test_dependency AS "
            "SELECT id FROM platform_content.conversation_attachment"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            AttachmentMigrationRunner(s.dsn).down()
        assert (
            s.service.receipt(
                s.conversation.id, "attach", receipt.idempotency_key, s.owner, uuid4()
            )
            == receipt
        )
    finally:
        with psycopg.connect(s.dsn) as connection:
            connection.execute("DROP VIEW platform_content.attachment_test_dependency")


def test_fresh_process_uses_current_application_composition(attachment_scenario: Scenario):
    s = attachment_scenario
    receipt = s.attach()
    probe = """
import json, sys
from test_access_http import access_request, bearer
from test_model_governance_http import restart_app
app = restart_app()
status, result = access_request(app, 'GET', sys.argv[1], headers=bearer('reader-token'))
print(json.dumps({'status': status, 'result': result}))
"""
    path = f"/v1/conversations/{s.conversation.id}/attachments/{receipt.attachment_id}"
    result = subprocess.run(
        [sys.executable, "-c", probe, path], capture_output=True, text=True, check=True, timeout=20
    )
    record = json.loads(result.stdout)
    assert record["status"] == 200
    assert record["result"]["id"] == str(receipt.attachment_id)
    assert record["result"]["file_id"] == str(s.file_id)
    assert record["result"]["agent_version_id"] == str(s.conversation.agent_version_id)


def test_same_file_separate_contexts_never_share_association_or_receipt(
    attachment_scenario: Scenario,
):
    s = attachment_scenario
    receipt = s.attach()
    other = s.service.conversations.create_test(
        ConversationRequest(
            configuration_id=s.conversation.configuration_id,
            channel="h5",
            title="Separate context",
            idempotency_key="second-attachment-context",
        ),
        subject=s.owner,
        trace_id=uuid4(),
    )
    with pytest.raises(ContentError, match="attachment_receipt_not_found"):
        s.service.receipt(other.id, "attach", receipt.idempotency_key, s.owner, uuid4())
    with pytest.raises(ContentError, match="attachment_not_found"):
        s.service.get(other.id, receipt.attachment_id, s.owner, uuid4())
    second = s.service.attach(
        other.id,
        AttachFile(
            file_id=s.file_id,
            purpose="Separate context",
            expected_conversation_revision=1,
            idempotency_key=receipt.idempotency_key,
        ),
        s.owner,
        uuid4(),
    )
    assert second.attachment_id != receipt.attachment_id
    assert s.service.download(other.id, second.attachment_id, s.owner, uuid4()) == b"original note"
    assert (
        s.service.receipt(s.conversation.id, "attach", receipt.idempotency_key, s.owner, uuid4())
        == receipt
    )
