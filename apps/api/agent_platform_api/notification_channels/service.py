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
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository

from .domain import (
    ChannelError,
    ChannelPage,
    ChannelReceipt,
    ChannelRecord,
    Command,
    CreateChannel,
    DisableChannel,
    Operation,
    PublishChannel,
    PublishedChannel,
    UpdateChannel,
    canonical,
)


class ChannelService:
    def __init__(self, repository: PostgresChannelRepository, access: AccessApplication) -> None:
        self.repository, self.access = repository, access

    def require(
        self,
        subject: Subject,
        action: str,
        current: ChannelRecord | None,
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
                    "notification_channel",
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
    ) -> ChannelRecord:
        with self.repository.transaction():
            current = self.repository.get(identity)
            self.require(subject, "read", current, trace)
            return current if revision is None else self.repository.get(identity, revision)

    def page(
        self, subject: Subject, trace: UUID, limit: int, offset: int, identity: UUID | None = None
    ) -> ChannelPage:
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
            return ChannelPage(
                items=tuple(rows), next_offset=offset + limit if len(ids) > limit else None
            )

    def published(
        self, identity: UUID, version: int, subject: Subject, trace: UUID
    ) -> PublishedChannel:
        with self.repository.transaction():
            self.require(subject, "read", self.repository.get(identity), trace)
            return self.repository.published(identity, version)

    def receipt(
        self, identity: UUID, operation: Operation, key: UUID, subject: Subject, trace: UUID
    ) -> ChannelReceipt:
        with self.repository.transaction():
            current = self.repository.get(identity)
            self.require(subject, operation, None if operation == "create" else current, trace)
            found = self.repository.receipt(subject.id, operation, key)
            if found is None or found[1].channel_id != identity:
                raise ChannelError("channel_receipt_not_found")
            return found[1]

    def command(
        self,
        operation: Operation,
        body: Command,
        subject: Subject,
        trace: UUID,
        identity: UUID | None = None,
    ) -> ChannelReceipt:
        expected_type = {
            "create": CreateChannel,
            "update": UpdateChannel,
            "publish": PublishChannel,
            "disable": DisableChannel,
        }[operation]
        if type(body) is not expected_type or (operation == "create") != (identity is None):
            raise ChannelError("channel_command_mismatch")
        request_digest = sha256(
            canonical(
                {
                    "operation": operation,
                    "channel_id": str(identity) if identity else None,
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
                        raise ChannelError("channel_idempotency_conflict")
                    return found[1]
                if operation == "create":
                    if (
                        identity is not None
                        or not isinstance(body, CreateChannel)
                        or isinstance(body, UpdateChannel)
                    ):
                        raise ChannelError("channel_command_mismatch")
                    config = body.configuration
                else:
                    if current is None or not isinstance(body, (UpdateChannel, PublishChannel)):
                        raise ChannelError("channel_command_mismatch")
                    if current.disabled:
                        raise ChannelError("channel_disabled")
                    if body.expected_revision != current.revision:
                        raise ChannelError("channel_revision_conflict")
                    if current.revision >= 1000000000:
                        raise ChannelError("channel_revision_exhausted")
                    config = (
                        body.configuration
                        if isinstance(body, UpdateChannel)
                        else current.configuration
                    )
                return self.repository.save(
                    operation, body, request_digest, subject.id, trace, config, current
                )
        except UniqueViolation as error:
            raise ChannelError("channel_idempotency_conflict") from error
