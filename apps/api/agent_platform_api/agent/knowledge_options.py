"""Published knowledge the current Human may select for an Agent; every option passes `validate`."""

from uuid import UUID

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Definition, ResourceReference
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.published_knowledge import PublishedKnowledgeReader
from agent_platform_api.content.service import ContentService

PAGE = 100
MAX_PAGES = 5


class KnowledgeOption(Definition):
    asset_id: UUID
    name: str
    description: str
    published_version: str


def knowledge_options(
    content: ContentService,
    reader: PublishedKnowledgeReader,
    subject: Subject,
    trace_id: UUID,
) -> tuple[KnowledgeOption, ...]:
    options: list[KnowledgeOption] = []
    offset: int | None = 0
    for _ in range(MAX_PAGES):
        if offset is None:
            break
        page = content.page(subject, trace_id, PAGE, offset)
        for asset in page.items:
            if asset.disabled or asset.environment != "TEST" or not asset.sources:
                continue
            reference = ResourceReference(
                resource_id=asset.id, version=str(asset.selected_revision)
            )
            try:
                with reader.transaction():
                    reader.read(reference, subject=subject, trace_id=trace_id)
            except (ContentError, AccessDeniedError):
                continue
            options.append(
                KnowledgeOption(
                    asset_id=asset.id,
                    name=asset.name,
                    description=asset.description,
                    published_version=reference.version,
                )
            )
        offset = page.next_offset
    return tuple(options)
