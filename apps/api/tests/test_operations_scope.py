from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

from agent_platform_api.agent import publication
from agent_platform_api.agent.operations import ConversationOperationRecovery
from agent_platform_api.authorization.domain import Subject, SubjectKind


def test_operations_listing_scopes_publication_resolution_to_one_request() -> None:
    seen: list[bool] = []

    def get(*_a: object, **_k: object) -> None:
        seen.append(publication._RESOLUTIONS.get() is not None)  # noqa: SLF001

    repository = SimpleNamespace(transaction=nullcontext, references=lambda *_a: ())
    actions = SimpleNamespace(routing=SimpleNamespace(turns=SimpleNamespace(get=get)))
    service = ConversationOperationRecovery(
        repository, actions, SimpleNamespace(), SimpleNamespace()
    )  # type: ignore[arg-type]
    subject = Subject(uuid4(), SubjectKind.HUMAN)
    assert publication._RESOLUTIONS.get() is None  # noqa: SLF001
    result = service.list(uuid4(), uuid4(), subject=subject, trace_id=uuid4())
    assert result.items == () and seen == [True]
    assert publication._RESOLUTIONS.get() is None  # noqa: SLF001
    service.list(uuid4(), uuid4(), subject=subject, trace_id=uuid4())
    assert seen == [True, True]
