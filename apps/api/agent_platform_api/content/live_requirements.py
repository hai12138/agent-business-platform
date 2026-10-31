"""Current readable Business facts for G3; no generated or copied semantic coverage."""

from uuid import UUID

from agent_platform_api.authorization.domain import AuthorizationContext, Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Business, ResourceKind
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository

from .domain import ContentError, digest
from .live_publication_domain import BusinessRequirements, RequirementChoice, RequirementPage
from .service import ContentService


class CurrentBusinessRequirements:
    def __init__(self, content: ContentService) -> None:
        self.content = content
        self.repository = PostgresBusinessRepository(content.repository.dsn)

    def _require(self, identity: UUID, actor: Subject, trace: UUID) -> None:
        self.content.human(actor)
        access = self.content.access
        snapshot = access.repository.policy_snapshot()
        if not snapshot.initialized:
            raise AccessDeniedError()
        # Reuse the same authoritative directory facts as ModelingApplication, including
        # owner/organization scopes. A worker does not borrow an HTTP current-subject context.
        resource = access.directory.resource("business_definition", identity, access.environment)
        decision = access.authorization.authorize(
            AuthorizationContext(access.directory.principal(actor), "read", resource),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    @staticmethod
    def _choices(
        business: Business, selected: tuple[UUID, ...] | None = None
    ) -> BusinessRequirements:
        available = tuple(
            r
            for r in business.blueprint.requirements
            if r.kind is ResourceKind.KNOWLEDGE and r.confirmed
        )
        if selected is not None:
            if not set(selected) <= {r.id for r in available}:
                raise ContentError("live_business_requirements_changed")
            available = tuple(r for r in available if r.id in selected)
        if not available:
            raise ContentError("live_business_requirements_unavailable")
        return BusinessRequirements(
            business_id=business.id,
            business_name=business.blueprint.metadata.name,
            business_revision=business.revision,
            requirements=tuple(
                RequirementChoice(id=r.id, description=r.description) for r in available
            ),
        )

    def read(
        self, identity: UUID, revision: int, selected: tuple[UUID, ...], actor: Subject, trace: UUID
    ) -> tuple[BusinessRequirements, str]:
        self._require(identity, actor, trace)
        business = self.repository.get(identity)
        if business.revision != revision:
            raise ContentError("live_business_requirements_changed")
        return self._choices(business, selected), digest(business.blueprint.model_dump(mode="json"))

    def page(self, actor: Subject, trace: UUID, limit: int, offset: int) -> RequirementPage:
        if not 1 <= limit <= 100 or offset < 0:
            raise ContentError("invalid_live_requirements_page")
        self.content.human(actor)
        businesses = self.repository.list_businesses(limit + 1, offset)
        result = []
        for business in businesses[:limit]:
            try:
                self._require(business.id, actor, trace)
                result.append(self._choices(business))
            except (AccessDeniedError, ContentError):
                continue
        return RequirementPage(
            items=tuple(result), next_offset=offset + limit if len(businesses) > limit else None
        )
