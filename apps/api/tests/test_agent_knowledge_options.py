"""Only enabled TEST assets that the Human can read and that resolve as published are options."""

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

from agent_platform_api.agent.knowledge_options import knowledge_options
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.domain import ContentError


class _Transaction:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_exc: object) -> None:
        return None


def record(
    name: str, *, disabled: bool = False, environment: str = "TEST", sources: int = 1
) -> Any:
    return SimpleNamespace(
        id=uuid4(),
        name=name,
        description=name + "说明",
        disabled=disabled,
        environment=environment,
        sources=tuple(range(sources)),
        selected_revision=4,
    )


def test_only_published_readable_enabled_test_assets_are_listed() -> None:
    published = record("已发布")
    unpublished = record("未发布")
    forbidden = record("无权读取")
    rows = [
        published,
        unpublished,
        forbidden,
        record("已停用", disabled=True),
        record("生产", environment="PROD"),
        record("无来源", sources=0),
    ]
    content = SimpleNamespace(page=lambda *_a: SimpleNamespace(items=tuple(rows), next_offset=None))

    class Reader:
        def transaction(self) -> _Transaction:
            return _Transaction()

        def read(self, reference: Any, **_kw: Any) -> None:
            if reference.resource_id == unpublished.id:
                raise ContentError("knowledge_exact_publication_required")
            if reference.resource_id == forbidden.id:
                raise AccessDeniedError()

    options = knowledge_options(content, Reader(), SimpleNamespace(id=uuid4()), uuid4())  # type: ignore[arg-type]
    assert [(o.name, o.published_version) for o in options] == [("已发布", "4")]
    assert options[0].asset_id == published.id and options[0].description == "已发布说明"
