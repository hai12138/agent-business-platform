"""Bounded authoring discovery, not Enterprise catalog or a runtime execution grant."""

from functools import partial
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.authorization.domain import SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.request_scope import memoized, request_read_memo

from .errors import PublicationError
from .publication import (
    BusinessPublicationService,
    PublicationCandidate,
    TestPublication,
    publication_resolution_cache,
)


class PublicationCatalogueItem(Definition):
    publication: TestPublication
    candidate: PublicationCandidate
    business_name: str = Field(min_length=1, max_length=160)
    business_purpose: str = Field(min_length=1, max_length=4000)
    business_revision: int = Field(ge=1)
    selectable: bool


class BusinessPublicationCatalogue:
    def __init__(
        self, publications: BusinessPublicationService, modeling: ModelingApplication
    ) -> None:
        self.publications, self.modeling = publications, modeling

    def list(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
        business_id: UUID | None = None,
        version_id: UUID | None = None,
    ) -> tuple[PublicationCatalogueItem, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise PublicationError("invalid_page")
        subject = self.modeling.access.current_subject()
        principal = self.publications.authority.directory.principal(subject)
        if (
            subject.kind is not SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
        ):
            raise AccessDeniedError()
        items: list[PublicationCatalogueItem] = []
        with (
            self.publications.repository.transaction(),
            request_read_memo(),
            publication_resolution_cache(),
        ):
            for publication in self.publications.repository.publication_page(
                limit, offset, business_id, version_id
            ):
                try:
                    current = self.publications.read(
                        publication.id, subject=subject, trace_id=uuid4()
                    )
                    candidate = self.publications.read_candidate(
                        current.candidate_id, subject=subject, trace_id=uuid4()
                    )
                    mapping = candidate.mapping
                    version = self.modeling.perform(
                        "read",
                        mapping.business_id,
                        partial(self._version, mapping.business_id, mapping.business_version_id),
                    )
                except AccessDeniedError:
                    continue
                if version.integrity_hash != candidate.business_hash:
                    raise PublicationError("authoritative_dependencies_required")
                selectable = current.enabled
                if selectable:
                    try:
                        selectable = self.publications.resolve_available(current.id) == candidate
                    except PublicationError:
                        selectable = False
                items.append(
                    PublicationCatalogueItem(
                        publication=current,
                        candidate=candidate,
                        business_name=version.blueprint.metadata.name,
                        business_purpose=version.blueprint.metadata.purpose,
                        business_revision=version.revision,
                        selectable=selectable,
                    )
                )
        return tuple(items)

    def _version(
        self, business_id: UUID, version_id: UUID, _actor: UUID, _trace: UUID
    ) -> BusinessVersion:
        return memoized(
            ("publication_catalogue_business_version", business_id, version_id),
            lambda: self.modeling.service.version(business_id, version_id),
        )
