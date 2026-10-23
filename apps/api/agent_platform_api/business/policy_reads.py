"""Management reads inside the original AccessApplication's authenticated transaction."""
from collections.abc import Iterator
from uuid import UUID

from agent_platform_api.agent.authorization import AgentAuthorization
from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import current_event_context
from agent_platform_api.persistence.business_policy_impact import PostgresBusinessPolicyImpact
from agent_platform_api.persistence.business_policy_receipts import PostgresBusinessPolicyReceipts
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_scan import PostgresBusinessPolicyScan

from .policy_application import KIND
from .policy_commands import PolicyReceipt
from .policy_definition import PolicyHead, PolicyVersion
from .policy_impact import PolicyImpactItem
from .policy_pages import (
    ImpactPage,
    PolicyDetail,
    PolicyListItem,
    PolicyPage,
    VersionPage,
    Window,
    visible_page,
)
from .policy_repository import PolicyReadUnavailable
from .policy_write import PolicyWriteError


class BusinessPolicyReads:
    def __init__(self, dsn: str, access: AccessApplication) -> None:
        self.access = access
        self.reader = PostgresBusinessPolicyRepository(dsn)
        self.scan = PostgresBusinessPolicyScan(dsn)
        self.receipts = PostgresBusinessPolicyReceipts(dsn)
        self.impact_reader = PostgresBusinessPolicyImpact(dsn)
        self.publication = AgentAuthorization(
            access.repository, access.directory, access.authorization)

    def require_parent(self, business_id: UUID) -> None:
        # A1 verifies current Human/TEST, actual stored parent and both read grants.
        self.access.require(Operation("read", KIND, business_id))

    def authorized_head(self, business_id: UUID, policy_id: UUID) -> PolicyHead:
        self.require_parent(business_id)
        head = self.reader.head(business_id, policy_id)
        if head is None:
            raise PolicyWriteError("policy_not_found")
        return head

    def _version(self, head: PolicyHead, version: int) -> PolicyVersion:
        selected = self.reader.version(head.business_id, head.id, version)
        if selected is None:
            raise PolicyWriteError("policy_not_found")
        return selected

    def _require_roles(self, selected: PolicyVersion) -> None:
        for role in selected.definition.any_of_roles:
            self.access.require(Operation("read", "business_role", role.resource_id))

    def detail(self, business_id: UUID, policy_id: UUID, version: int | None = None
               ) -> PolicyDetail:
        head = self.authorized_head(business_id, policy_id)
        selected = self._version(head, head.current_version if version is None else version)
        self._require_roles(selected)
        return PolicyDetail(head=head, selected=selected)

    def list(self, business_id: UUID, window: Window, query: str = "") -> PolicyPage:
        self.require_parent(business_id)
        if not isinstance(query, str) or len(query.strip()) > 160:
            raise PolicyWriteError("policy_request_invalid")

        def visible() -> Iterator[PolicyListItem]:
            for identity in self.scan.policies(business_id, query.strip()):
                head = self.reader.head(business_id, identity)
                if head is None:
                    raise PolicyReadUnavailable("policy_store_unavailable")
                selected = self._version(head, head.current_version)
                # Parent management covers all policies; this projection exposes no Role lookup.
                yield PolicyListItem(head=head, name=selected.definition.name)

        return PolicyPage(**visible_page(visible(), window).model_dump())

    def versions(self, business_id: UUID, policy_id: UUID, window: Window) -> VersionPage:
        head = self.authorized_head(business_id, policy_id)

        def visible() -> Iterator[PolicyVersion]:
            for version in self.scan.versions(business_id, policy_id):
                selected = self._version(head, version)
                try:
                    self._require_roles(selected)
                except AccessDeniedError:
                    continue
                yield selected

        return VersionPage(**visible_page(visible(), window).model_dump())

    def receipt(self, business_id: UUID, key: UUID) -> PolicyReceipt:
        self.require_parent(business_id)
        result = self.receipts.find(self.access.current_subject().id, business_id, key)
        if result is None:
            # Absence is not proof that an unknown command failed; no write/retry here.
            raise PolicyWriteError("policy_not_found")
        operation = result.receipt.operation
        self.access.require(Operation(
            "update" if operation == "revise" else operation, KIND, business_id))
        return result.receipt

    def impact(self, business_id: UUID, policy_id: UUID, window: Window) -> ImpactPage:
        head = self.authorized_head(business_id, policy_id)
        attribution = current_event_context()
        if attribution is None:
            raise AccessDeniedError()
        subject = self.access.current_subject()

        def visible() -> Iterator[PolicyImpactItem]:
            # Original ModelingApplication version reads require Business/read (checked by A1).
            # Publication state independently requires read on this actual stored version.
            for identity in self.scan.snapshots(business_id):
                try:
                    self.publication.require_platform(subject, "business_publication", "read",
                                                      identity, attribution.trace_id)
                except AccessDeniedError:
                    continue
                items = self.impact_reader.for_version(business_id, policy_id, identity)
                if items is None:
                    raise PolicyReadUnavailable("policy_store_unavailable")
                yield from items

        return ImpactPage(head=head, **visible_page(visible(), window).model_dump())
