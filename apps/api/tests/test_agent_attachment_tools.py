"""6A-5 phase B: attach_for_action, fixed attachment tools and their retained calls."""

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from test_access_http import secured as secured  # noqa: F401 -- fixture
from test_access_postgres import database as database  # noqa: F401 -- fixture
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_instance_attachments import Scenario  # noqa: F401
from test_instance_attachments import scenario as scenario
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.agent import attachment_bridge
from agent_platform_api.agent.agent_session import ATTACHMENT_TOOL_NAMES, ATTACHMENT_TOOLS
from agent_platform_api.agent.attachment_bridge import AgentAttachments, _Withheld
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.instance_attachments import AttachFile


def test_attach_for_action_attaches_the_same_file_with_the_given_id_and_is_idempotent(
    scenario: Scenario,
) -> None:
    s = scenario
    identity = uuid4()
    record = s.service.attach_for_action(
        s.instance, s.file, "support", s.actor, uuid4(), identity=identity
    )
    assert record.id == identity and record.file_id == s.file
    again = s.service.attach_for_action(
        s.instance, s.file, "support", s.actor, uuid4(), identity=uuid4()
    )
    assert again.id == identity
    with pytest.raises(ContentError, match="existing_conflict"):
        s.service.attach_for_action(s.instance, s.file, "other", s.actor, uuid4())
    assert s.service.download(s.instance, identity, s.actor, uuid4()) == b"instance note"


def test_attach_for_action_requires_the_attach_permission(scenario: Scenario) -> None:
    s = scenario
    s.rules(
        p for p in s.policies() if (p.resource_type, p.action) != ("business_attachment", "attach")
    )
    with pytest.raises(AccessDeniedError):
        s.service.attach_for_action(s.instance, s.file, "support", s.actor, uuid4())


def test_fixed_tools_are_declared_without_capabilities() -> None:
    assert ATTACHMENT_TOOL_NAMES == ("list_attachments", "read_attachment")
    for tool in ATTACHMENT_TOOLS:
        assert tool["parameters"]["additionalProperties"] is False  # type: ignore[index]


def bridge(
    record: SimpleNamespace, data: bytes, conversation_file: UUID | None
) -> AgentAttachments:
    value = AgentAttachments.__new__(AgentAttachments)
    value.content = SimpleNamespace(download=lambda *_a: (record, data))  # type: ignore[assignment]
    value.conversation_file = lambda *_a: conversation_file  # type: ignore[method-assign]
    return value


def read(value: AgentAttachments, offset: int = 0, instance=None) -> dict:  # type: ignore[no-untyped-def]
    if instance is not None:
        value._instance_file = instance  # type: ignore[method-assign]
    return value.read(
        uuid4(), SimpleNamespace(id=uuid4()), uuid4(), None, None, str(uuid4()), offset
    )  # type: ignore[arg-type]


def text_file(size: int) -> tuple[SimpleNamespace, bytes]:
    import hashlib

    data = ("字" * size).encode()
    return (
        SimpleNamespace(
            id=uuid4(),
            media_type="text/plain",
            byte_length=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
        ),
        data,
    )


def test_read_attachment_pages_and_truncates_long_text(monkeypatch: pytest.MonkeyPatch) -> None:
    record, data = text_file(25000)
    value = bridge(record, data, uuid4())
    monkeypatch.setattr(
        attachment_bridge, "extract_document", lambda *_a: SimpleNamespace(text="字" * 25000)
    )
    first = read(value)
    assert len(first["text"]) == 20000 and first["next_offset"] == 20000 and first["truncated"]
    second = read(value, 20000)
    assert len(second["text"]) == 5000 and second["next_offset"] is None and not second["truncated"]


def test_images_are_unsupported_and_foreign_ids_not_found() -> None:
    record = SimpleNamespace(media_type="image/png")
    assert read(bridge(record, b"x", uuid4())) == {"unsupported": True, "media_type": "image/png"}

    def missing(*_a):  # type: ignore[no-untyped-def]
        raise ContentError("attachment_not_found", 404)

    with pytest.raises(Exception, match="attachment_not_found"):
        read(bridge(record, b"x", None), instance=missing)


def test_instance_files_are_withheld_when_egress_or_field_reference_denies() -> None:
    def withheld(*_a):  # type: ignore[no-untyped-def]
        raise _Withheld()

    result = read(bridge(SimpleNamespace(media_type="text/plain"), b"x", None), instance=withheld)
    assert result == {"withheld": True, "reason": "已屏蔽"}


def test_attach_for_action_is_not_the_public_attach_signature(scenario: Scenario) -> None:
    s = scenario
    body = AttachFile(
        file_id=s.file, purpose="support", expected_instance_revision=99, idempotency_key=uuid4()
    )
    with pytest.raises(ContentError):
        s.service.attach(s.instance, body, s.actor, uuid4())
    assert s.service.attach_for_action(s.instance, s.file, "support", s.actor, uuid4())


def test_offer_display_names_files_and_fixed_tool_calls_stay_out_of_capability_calls() -> None:
    from agent_platform_api.agent.agent_session_worker import DshAgentSessionWorker

    calls: list[dict] = []
    capability_calls: list[object] = []
    worker = DshAgentSessionWorker.__new__(DshAgentSessionWorker)
    worker.attachments = SimpleNamespace(  # type: ignore[assignment]
        listing=lambda *_a: [
            {
                "attachment_id": "a",
                "name": "简历.pdf",
                "media_type": "application/pdf",
                "byte_length": 3,
            }
        ]
    )
    worker.repository = SimpleNamespace(  # type: ignore[assignment]
        add_attachment_call=calls.append, add_tool_call=capability_calls.append
    )
    outcome = worker._attachment_tool(
        {"name": "list_attachments", "args": {}, "id": "1"},
        uuid4(),
        uuid4(),
        uuid4(),
        SimpleNamespace(id=uuid4()),
        uuid4(),
        {},  # type: ignore[arg-type]
    )
    assert outcome["result"]["attachments"][0]["name"] == "简历.pdf"
    assert len(calls) == 1 and calls[0]["status"] == "ok" and capability_calls == []
    bad = worker._attachment_tool(
        {"name": "list_attachments", "args": {"x": 1}, "id": "2"},
        uuid4(),
        uuid4(),
        uuid4(),
        SimpleNamespace(id=uuid4()),
        uuid4(),
        {},  # type: ignore[arg-type]
    )
    assert bad == {"error": "session_tool_input_invalid"} and calls[1]["status"] == "error"


def test_file_plan_reuses_the_conversation_attachment_id_for_the_instance_attachment() -> None:
    from agent_platform_api.agent.action_execution import ConversationActionExecution

    field = SimpleNamespace(id=uuid4(), field_type="file", name="简历附件")
    other = SimpleNamespace(id=uuid4(), field_type="text", name="备注")
    conversation_attachment, instance_attachment, file_id = uuid4(), uuid4(), uuid4()
    execution = ConversationActionExecution.__new__(ConversationActionExecution)
    execution.confirmations = SimpleNamespace(  # type: ignore[assignment]
        attachments=SimpleNamespace(
            conversation_file=lambda _c, _o, value: (
                file_id if value == conversation_attachment else None
            )
        )
    )
    versions = SimpleNamespace(
        version=lambda *_a: SimpleNamespace(blueprint=SimpleNamespace(fields=(field, other)))
    )
    execution.projections = SimpleNamespace(  # type: ignore[assignment]
        queries=SimpleNamespace(human=SimpleNamespace(versions=versions))
    )
    invocation = SimpleNamespace(id=uuid4(), conversation_id=uuid4(), owner_id=uuid4())
    fields = {str(field.id): str(conversation_attachment), str(other.id): "x"}
    result, jobs = execution._file_plan(uuid4(), uuid4(), fields, invocation)  # type: ignore[arg-type]
    assert result == fields
    assert jobs == [(file_id, "简历附件", conversation_attachment)]
    kept, none = execution._file_plan(
        uuid4(),
        uuid4(),
        {str(field.id): str(instance_attachment)},
        invocation,  # type: ignore[arg-type]
    )
    assert kept == {str(field.id): str(instance_attachment)} and none == []


def test_migration_0097_up_down_up_and_down_refuses_retained_calls(database: str) -> None:  # noqa: F811
    import psycopg

    from agent_platform_api.persistence.agent_session_attachment_migrations import (
        AgentSessionAttachmentCallMigrationRunner,
    )

    with psycopg.connect(database) as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        connection.execute(
            "CREATE TABLE platform_conversation.session_runs (id uuid, turn_id uuid, "
            "conversation_id uuid, owner_id uuid, UNIQUE (id, turn_id, conversation_id, owner_id))"
        )
    runner = AgentSessionAttachmentCallMigrationRunner(database)
    try:
        runner.up()
        assert runner.is_applied()
        runner.down()
        assert not runner.is_applied()
        runner.up()
        ids = [uuid4() for _ in range(4)]
        with psycopg.connect(database) as connection:
            connection.execute(
                "INSERT INTO platform_conversation.session_runs VALUES (%s,%s,%s,%s)", ids
            )
            connection.execute(
                "INSERT INTO platform_conversation.session_attachment_calls (id,run_id,turn_id,"
                "conversation_id,owner_id,tool_name,input,status,created_at,integrity_hash) "
                "VALUES (%s,%s,%s,%s,%s,'list_attachments','{}','ok',now(),%s)",
                [uuid4(), *ids, "a" * 64],
            )
        with pytest.raises(psycopg.Error, match="session attachment calls retained"):
            runner.down()
        assert runner.is_applied()
    finally:
        with psycopg.connect(database) as connection:
            connection.execute("DROP SCHEMA platform_conversation CASCADE")
