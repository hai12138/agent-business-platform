from hashlib import sha256
from uuid import UUID

from psycopg.errors import UniqueViolation

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.plugin_repository import PostgresPluginRepository

from .calendar_adapter import CalendarAdapter, CalendarError
from .domain import (
    Command,
    CreateManifest,
    DisableManifest,
    ManifestPage,
    ManifestReceipt,
    ManifestRecord,
    Operation,
    PluginError,
    PublishedManifest,
    PublishManifest,
    UpdateManifest,
    canonical,
)


class PluginService:
    def __init__(
        self, repository: PostgresPluginRepository, access: AccessApplication,
        calendar: CalendarAdapter | None = None,
    ) -> None:
        self.repository, self.access = repository, access
        self.calendar = calendar

    def require(
        self,
        subject: Subject,
        action: str,
        current: ManifestRecord | None,
        trace: UUID,
    ) -> None:
        snapshot = self.access.repository.policy_snapshot()
        if subject.kind != SubjectKind.HUMAN or not snapshot.initialized:
            raise AccessDeniedError()
        decision = self.access.authorization.authorize(
            AuthorizationContext(
                self.access.directory.principal(subject),
                action,
                ResourceFacts(
                    "plugin_manifest",
                    PermissionDomain.PLATFORM,
                    None if current is None else current.id,
                    environment="TEST",
                    owner=None if current is None else Subject(current.owner_id, SubjectKind.HUMAN),
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def get(
        self, identity: UUID, subject: Subject, trace: UUID, revision: int | None = None
    ) -> ManifestRecord:
        with self.repository.transaction():
            current = self.repository.get(identity)
            self.require(subject, "read", current, trace)
            return current if revision is None else self.repository.get(identity, revision)

    def page(
        self, subject: Subject, trace: UUID, limit: int, offset: int, identity: UUID | None = None
    ) -> ManifestPage:
        with self.repository.transaction():
            current = None if identity is None else self.repository.get(identity)
            self.require(subject, "read", current, trace)
            ids = self.repository.ids(limit + 1, offset, identity)
            rows = []
            for selected in ids[:limit]:
                if isinstance(selected, UUID):
                    rows.append(self.get(selected, subject, trace))
                else:
                    assert identity is not None
                    rows.append(self.get(identity, subject, trace, selected))
            return ManifestPage(
                items=tuple(rows), next_offset=offset + limit if len(ids) > limit else None
            )

    def published(
        self, identity: UUID, version: int, subject: Subject, trace: UUID
    ) -> PublishedManifest:
        with self.repository.transaction():
            self.require(subject, "read", self.repository.get(identity), trace)
            return self.repository.published(identity, version)

    def receipt(
        self, identity: UUID, operation: Operation, key: UUID, subject: Subject, trace: UUID
    ) -> ManifestReceipt:
        with self.repository.transaction():
            current = self.repository.get(identity)
            self.require(subject, operation, None if operation == "create" else current, trace)
            found = self.repository.receipt(subject.id, operation, key)
            if found is None or found[1].manifest_id != identity:
                raise PluginError("manifest_receipt_not_found")
            return found[1]

    def command(
        self,
        operation: Operation,
        body: Command,
        subject: Subject,
        trace: UUID,
        identity: UUID | None = None,
    ) -> ManifestReceipt:
        expected_type = {
            "create": CreateManifest,
            "update": UpdateManifest,
            "publish": PublishManifest,
            "disable": DisableManifest,
        }[operation]
        if type(body) is not expected_type or (operation == "create") != (identity is None):
            raise PluginError("manifest_command_mismatch")
        request_digest = sha256(
            canonical(
                {
                    "operation": operation,
                    "manifest_id": str(identity) if identity else None,
                    "body": body.model_dump(mode="json"),
                }
            ).encode()
        ).hexdigest()
        try:
            with self.repository.transaction():
                current = None if identity is None else self.repository.get(identity)
                self.require(subject, operation, current, trace)
                found = self.repository.receipt(subject.id, operation, body.idempotency_key)
                if found:
                    if found[0] != request_digest:
                        raise PluginError("manifest_idempotency_conflict")
                    return found[1]
                if operation == "create":
                    if (
                        identity is not None
                        or not isinstance(body, CreateManifest)
                        or isinstance(body, UpdateManifest)
                    ):
                        raise PluginError("manifest_command_mismatch")
                    config = body.configuration
                else:
                    if current is None or not isinstance(body, (UpdateManifest, PublishManifest)):
                        raise PluginError("manifest_command_mismatch")
                    if current.disabled:
                        raise PluginError("manifest_disabled")
                    if body.expected_revision != current.revision:
                        raise PluginError("manifest_revision_conflict")
                    if current.revision >= 1000000000:
                        raise PluginError("manifest_revision_exhausted")
                    config = (
                        body.configuration
                        if isinstance(body, UpdateManifest)
                        else current.configuration
                    )
                    if (config.environment, config.mechanism) != (
                        current.configuration.environment,
                        current.configuration.mechanism,
                    ):
                        raise PluginError("manifest_mechanism_immutable")
                if config.calendar is not None and operation != "disable":
                    if self.calendar is None:
                        raise PluginError("calendar_adapter_unavailable")
                    try:
                        self.calendar.validate(config.calendar)
                    except CalendarError as error:
                        raise PluginError(str(error)) from error
                return self.repository.save(
                    operation, body, request_digest, subject.id, trace, config, current
                )
        except UniqueViolation as error:
            raise PluginError("manifest_idempotency_conflict") from error
