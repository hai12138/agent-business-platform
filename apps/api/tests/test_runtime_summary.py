# ruff: noqa: E501
"""CR-APPROVER-VISIBILITY phase 2: the summary (摘要) of an application and where it appears."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest

from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_projection import _narrowed
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business import domain as business_domain
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.persistence import task_repository
from agent_platform_api.runtime.query_models import RuntimeSummary, TaskInteraction
from agent_platform_api.runtime.reminders import (
    NOTIFICATION_DETAIL_LIMIT,
    ReminderWorker,
    assigned_message,
    detail_text,
    due_soon_message,
    overdue_message,
    return_text,
)
from agent_platform_api.runtime.summary import effective_summary_ids, summary_items
from agent_platform_api.runtime.tasks import HumanTask, SummaryItem

NAME, AMOUNT, NOTE, SECRET, OPTIONAL, FILE, LATE, HIDDEN, RESTRICTED = (uuid4() for _ in range(9))


def field(
    identifier: Any, kind: str = "text", *, required: bool = True, cls: str = "Internal"
) -> Any:
    return SimpleNamespace(
        id=identifier,
        name=str(identifier)[:4],
        field_type=kind,
        required=required,
        classification=cls,
    )


def ui(identifier: Any, order: int, label: str, **kw: Any) -> Any:
    return SimpleNamespace(
        field_id=identifier,
        order=order,
        label=label,
        visible=kw.get("visible", True),
        restricted=kw.get("restricted", False),
        node_ids=(),
    )


def blueprint(configured: tuple[Any, ...] = ()) -> Any:
    fields = (
        field(NAME), field(AMOUNT, "decimal"), field(OPTIONAL, required=False), field(FILE, "file"),
        field(HIDDEN), field(RESTRICTED), field(NOTE), field(LATE), field(SECRET, cls="Sensitive"),
    )  # fmt: skip
    interface = (
        ui(OPTIONAL, 0, "备注"), ui(FILE, 1, "附件"), ui(HIDDEN, 2, "隐藏", visible=False),
        ui(RESTRICTED, 3, "受限", restricted=True), ui(NAME, 4, "事项"), ui(SECRET, 5, "身份证"),
        ui(AMOUNT, 6, "金额"), ui(NOTE, 7, "说明"), ui(LATE, 8, "之后填写"),
    )  # fmt: skip
    task = SimpleNamespace(node_id="approve", editable_field_ids=(LATE,))
    return SimpleNamespace(
        summary_field_ids=configured,
        fields=fields,
        ui_fields=interface,
        runtime_definition=SimpleNamespace(human_tasks=(task,)),
    )


VALUES: dict[str, Any] = {
    str(NAME): "采购笔记本", str(AMOUNT): 12000, str(NOTE): "x" * 300, str(SECRET): "110101",
    str(LATE): "审批意见", str(OPTIONAL): "",
}  # fmt: skip


def test_without_configuration_the_first_required_visible_scalar_fields_are_used() -> None:
    # not optional, not a file, not hidden, not restricted; at most three, in ui order
    assert effective_summary_ids(blueprint()) == (NAME, SECRET, AMOUNT)


def test_a_business_whose_submit_node_edits_every_field_still_has_a_summary() -> None:
    b = blueprint()
    b.runtime_definition.human_tasks = (
        SimpleNamespace(node_id="submit", editable_field_ids=tuple(f.id for f in b.fields)),
        SimpleNamespace(node_id="approve", editable_field_ids=()),
    )
    assert effective_summary_ids(b) == (NAME, SECRET, AMOUNT)
    assert [i.label for i in summary_items(b, VALUES)] == ["事项", "身份证", "金额"]


def test_configured_summary_fields_win_in_their_order() -> None:
    assert effective_summary_ids(blueprint((AMOUNT, NAME))) == (AMOUNT, NAME)


def test_a_reader_only_gets_the_items_of_fields_they_may_see_and_empty_values_are_dropped() -> None:
    b = blueprint((NAME, OPTIONAL, AMOUNT))
    everything = summary_items(b, VALUES)
    assert [(i.label, i.value) for i in everything] == [("事项", "采购笔记本"), ("金额", "12000")]
    assert summary_items(b, VALUES, visible={AMOUNT}) == everything[1:]
    assert summary_items(b, VALUES, visible=frozenset()) == ()


def test_sensitive_values_are_excluded_on_request_and_long_values_are_shortened() -> None:
    b = blueprint()
    assert "身份证" in [i.label for i in summary_items(b, VALUES)]  # shown in the app
    assert "身份证" not in [
        i.label
        for i in summary_items(b, VALUES, exclude_classifications=("Sensitive", "Restricted"))
    ]
    note = summary_items(blueprint((NOTE,)), VALUES, limit=40)[0].value
    assert len(note) == 40 and note.endswith("…")
    assert summary_items(blueprint((NOTE,)), {str(NOTE): True})[0].value == "是"


def test_the_blueprint_accepts_up_to_three_distinct_existing_fields_and_stays_byte_identical() -> (
    None
):
    from business_fixtures import structurally_ready_blueprint

    base = structurally_ready_blueprint()
    dumped = base.model_dump(mode="json")
    assert "summary_field_ids" not in dumped  # stored blueprints and hashes are unchanged
    only = base.fields[0].id
    assert Blueprint.model_validate(
        {**dumped, "summary_field_ids": [str(only)]}
    ).summary_field_ids == (only,)
    for bad in ([str(uuid4())], [str(only), str(only)], [str(only)] * 4):
        with pytest.raises(ValueError):
            Blueprint.model_validate({**dumped, "summary_field_ids": bad})


def test_the_message_names_the_application_and_never_shortens_business_node_or_number() -> None:
    instance = uuid4()
    detail = detail_text("张三", [("事项", "采购笔记本"), ("金额", "12000")])
    assert detail == "｜申请人 张三｜事项：采购笔记本；金额：12000"
    assert assigned_message("采购", "审批", instance, detail) == (
        f"【新待办】采购·审批{detail}（流程编号 {str(instance)[:8]}）"
    )
    assert assigned_message("采购", "审批", instance) == (
        f"【新待办】采购·审批，请及时处理（流程编号 {str(instance)[:8]}）"
    )
    due = datetime(2026, 12, 22, 2, 0, tzinfo=UTC)
    assert due_soon_message("采购", "审批", instance, due, detail).startswith(
        "【即将超时】采购·审批将于 10:00 到期｜申请人 张三"
    )
    assert overdue_message("采购", "审批", instance, detail).endswith(
        f"（流程编号 {str(instance)[:8]}）"
    )
    long = detail_text("张三", [("事项", "字" * 150), ("金额", "字" * 150)])
    assert len(long) == NOTIFICATION_DETAIL_LIMIT and long.endswith("…")
    assert detail_text(None, []) == ""


def test_the_reminder_detail_uses_what_the_handlers_see_and_never_a_sensitive_field(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    b = blueprint()
    task = HumanTask(
        id=uuid4(), instance_id=uuid4(), engine_task_id="t", node_id="approve", state="unclaimed",
        revision=1, created_at=datetime(2026, 12, 22, tzinfo=UTC), updated_at=datetime(2026, 12, 22, tzinfo=UTC),
    )  # fmt: skip
    monkeypatch.setattr(business_domain.Blueprint, "model_validate", staticmethod(lambda _data: b))
    monkeypatch.setattr(
        task_repository.PostgresTaskRepository, "list_tasks", lambda self, **kw: (task,)
    )
    applicant = uuid4()

    class Connection:
        def transaction(self) -> Any:
            return nullcontext()

        def execute(self, sql: str, params: Any = ()) -> Any:
            rows = {
                "FROM platform_runtime.instances": (VALUES, applicant),
                "to_regclass": (True,),
                "human_profiles WHERE": ("李四",),
            }
            row = next(v for k, v in rows.items() if k in sql)
            return SimpleNamespace(fetchone=lambda: row)

    detail = ReminderWorker("memory")._detail(Connection(), {}, task.id, task.instance_id)  # noqa: SLF001
    assert (
        detail == "｜申请人 李四｜事项：采购笔记本；金额：12000"
    )  # the Sensitive field is left out

    def broken(_data: Any) -> Any:
        raise ValueError("unreadable blueprint")

    monkeypatch.setattr(business_domain.Blueprint, "model_validate", staticmethod(broken))
    assert ReminderWorker("memory")._detail(Connection(), {}, task.id, task.instance_id) == ""  # noqa: SLF001


def test_text_leaving_the_app_about_an_offer_never_carries_sensitive_values() -> None:
    """The WeChat confirmation: applicant and summary only, classifications and length capped."""
    b = blueprint((NAME, SECRET, NOTE))
    shown = tuple(
        SimpleNamespace(id=identifier, value=VALUES[str(identifier)])
        for identifier in (NAME, SECRET, NOTE)
    )
    interaction = SimpleNamespace(fields=shown, summary=SimpleNamespace(applicant_name="张三"))
    service = object.__new__(ConversationActions)
    service.projections = cast(
        Any,
        SimpleNamespace(
            queries=SimpleNamespace(
                human=SimpleNamespace(
                    versions=SimpleNamespace(version=lambda *_a: SimpleNamespace(blueprint=b))
                )
            )
        ),
    )
    offer = SimpleNamespace(
        capability=SimpleNamespace(business_id=uuid4(), business_version_id=uuid4())
    )
    service.read_offer = lambda *_a, **_kw: offer  # type: ignore[method-assign,assignment]
    service._offer_interaction = lambda *_a: interaction  # type: ignore[method-assign,assignment]
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    lines = service.offer_egress_summary(uuid4(), subject=subject, trace_id=uuid4())
    assert [label for label, _ in lines] == ["申请人", "事项", "说明"]
    assert dict(lines)["说明"] == "x" * 39 + "…"
    assert "110101" not in str(lines)


def test_an_action_projection_carries_no_summary_values() -> None:
    kept, dropped = uuid4(), uuid4()
    summary = RuntimeSummary.model_construct(
        summary_items=(SummaryItem(id=dropped, label="身份证", value="110101"),)
    )
    interaction = TaskInteraction.model_construct(
        summary=summary,
        fields=(SimpleNamespace(id=kept), SimpleNamespace(id=dropped)),
        returned=SimpleNamespace(items=()),
    )
    narrowed = _narrowed(interaction, frozenset({kept}))
    assert isinstance(narrowed, TaskInteraction)
    assert narrowed.summary.summary_items is None
    assert narrowed.returned is None
    assert [f.id for f in narrowed.fields] == [kept]


def test_a_returned_reminder_keeps_the_whole_reason_and_cuts_the_summary() -> None:
    instance = uuid4()
    number = f"（流程编号 {str(instance)[:8]}）"
    reason = return_text("张三", "利率太少\r\n请  重新谈\n")
    assert reason == "张三 退回：利率太少 请 重新谈"
    assert return_text(None, "x" * 300) == "处理人 退回：" + "x" * 99 + "…"
    detail = detail_text("李四", [("事项", "字" * 150), ("金额", "1")])
    long = return_text("张三", "长" * 100)
    message = assigned_message("采购", "返工", instance, detail, long)
    assert message.startswith(f"【退回待办】采购·返工｜{long}｜申请人 李四｜事项：")
    assert message.endswith("…" + number)
    body = message.removeprefix("【退回待办】采购·返工｜").removesuffix(number)
    assert len(body) == NOTIFICATION_DETAIL_LIMIT
    assert assigned_message("采购", "返工", instance, "", reason) == (
        f"【退回待办】采购·返工｜{reason}{number}"
    )


def test_a_capability_result_carries_only_the_summary_values_it_declares() -> None:
    from agent_platform_api.agent.capability_queries import _declared_summary
    from agent_platform_api.runtime.query_models import RuntimeSummary
    from agent_platform_api.runtime.tasks import SummaryItem

    declared, other = uuid4(), uuid4()
    summary = RuntimeSummary.model_construct(
        summary_items=(
            SummaryItem(id=declared, label="事项", value="a"),
            SummaryItem(id=other, label="金额", value="1"),
        )
    )
    candidate: Any = SimpleNamespace(declaration=SimpleNamespace(output_fields=(declared,)))
    assert [i.id for i in _declared_summary(summary, candidate).summary_items or ()] == [declared]
    nothing: Any = SimpleNamespace(declaration=SimpleNamespace(output_fields=()))
    assert _declared_summary(summary, nothing).summary_items is None
