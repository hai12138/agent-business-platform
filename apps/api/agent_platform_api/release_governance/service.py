import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from agent_platform_api.agent.domain import AgentVersion
from agent_platform_api.agent.entry_domain import AgentRuntimeConfiguration
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.visitor.scope import current_grant

from .domain import (
    AuthorityTarget,
    BindChannel,
    Candidate,
    Capture,
    Channel,
    Check,
    Command,
    CreateChannel,
    Deployment,
    Environment,
    Lifecycle,
    Operation,
    Preflight,
    Promote,
    Receipt,
    ReleaseError,
    Source,
    UpdateChannel,
)
from .repository import Kind, Repository

logger = logging.getLogger(__name__)


class Authority(Protocol):
    def require(self, target: AuthorityTarget, subject: Subject, trace: UUID) -> None: ...


class Sources(Protocol):
    def require_agent(self, agent: UUID, subject: Subject, trace: UUID) -> None: ...
    def capture(self, configuration: UUID, subject: Subject, trace: UUID) -> Source: ...
    def inspect(self, candidate: Candidate, subject: Subject, trace: UUID) -> tuple[Check, ...]: ...
    def verify_channel(self, channel: Channel) -> tuple[Check, ...]: ...


class ReleaseService:
    def __init__(self, repository: Repository, authority: Authority, sources: Sources) -> None:
        self.repository, self.authority, self.sources = repository, authority, sources
        # version -> stable code when the version may not be opened to visitors.
        self.visitor_policy: Callable[[AgentVersion], str | None] | None = None

    @staticmethod
    def target(
        resource: Literal["agent_release", "conversation_channel_binding"],
        action: str,
        current: Candidate | Channel | Deployment | None,
        environment: Environment = "TEST",
    ) -> AuthorityTarget:
        return AuthorityTarget(
            resource=resource,
            action=action,
            id=current.id if current else None,
            owner_id=current.owner_id if current else None,
            environment=current.environment if current else environment,
        )

    def read(
        self, kind: Kind, identifier: UUID, subject: Subject, trace: UUID
    ) -> Candidate | Channel | Deployment:
        with self.repository.transaction():
            value: Candidate | Channel | Deployment
            if kind == "candidate":
                value = self.repository.candidate(identifier)
            elif kind == "deployment":
                value = self.repository.deployment(identifier)
            else:
                value = self.repository.channel(identifier)
            resource: Literal["agent_release", "conversation_channel_binding"] = (
                "conversation_channel_binding" if kind == "channel" else "agent_release"
            )
            self.authority.require(self.target(resource, "read", value), subject, trace)
            return value

    def page(
        self,
        kind: Kind,
        environment: Environment,
        limit: int,
        offset: int,
        subject: Subject,
        trace: UUID,
    ) -> tuple[tuple[Candidate | Channel | Deployment, ...], int | None]:
        # Collection scope is independent. No offsets/counts from hidden source rows escape.
        with self.repository.transaction():
            resource: Literal["agent_release", "conversation_channel_binding"] = (
                "conversation_channel_binding" if kind == "channel" else "agent_release"
            )
            self.authority.require(self.target(resource, "read", None, environment), subject, trace)
            rows: list[Candidate | Channel | Deployment] = []
            scanned = 0
            while len(rows) <= offset + limit:
                if scanned >= 10000:
                    raise ReleaseError("release_directory_scan_limit")
                ids = self.repository.ids(kind, environment, 100, scanned)
                scanned += len(ids)
                for identifier in ids:
                    try:
                        rows.append(self.read(kind, identifier, subject, trace))
                    except AccessDeniedError:
                        continue
                if len(ids) < 100:
                    break
            return tuple(rows[offset : offset + limit]), offset + limit if len(
                rows
            ) > offset + limit else None

    def recover(self, operation: Operation, key: UUID, subject: Subject, trace: UUID) -> Receipt:
        with self.repository.transaction():
            found = self.repository.receipt(subject.id, operation, key)
            if found is None:
                raise ReleaseError("release_receipt_not_found")
            for target in found.authority:
                self.authority.require(target, subject, trace)
            return found

    def execute(
        self,
        operation: Operation,
        body: Command,
        subject: Subject,
        trace: UUID,
        identifier: UUID | None = None,
    ) -> Receipt:
        expected = {
            "capture": Capture,
            "preflight": Command,
            "promote": Promote,
            "pause": Lifecycle,
            "resume": Lifecycle,
            "disable": Lifecycle,
            "rollback": BindChannel,
            "channel_create": CreateChannel,
            "channel_update": UpdateChannel,
            "channel_verify": Lifecycle,
            "channel_bind": BindChannel,
        }[operation]
        if type(body) is not expected or (operation in ("capture", "channel_create")) != (
            identifier is None
        ):
            raise ReleaseError("release_command_mismatch")
        body = expected.model_validate(body.model_dump(mode="json"))
        digest = snapshot_hash(
            {
                "operation": operation,
                "id": str(identifier) if identifier else None,
                "body": body.model_dump(mode="json"),
            }
        )
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            old = self.repository.receipt(subject.id, operation, body.idempotency_key)
            if old is not None:
                for target in old.authority:
                    self.authority.require(target, subject, trace)
                if old.request_hash != digest:
                    raise ReleaseError("release_idempotency_conflict")
                return old
            targets: list[AuthorityTarget] = []

            def require(target: AuthorityTarget) -> None:
                self.authority.require(target, subject, trace)
                targets.append(target)

            now = datetime.now(UTC)
            result: Candidate | Preflight | Deployment | Channel
            resource_id: UUID
            revision = 1
            if isinstance(body, Capture):
                require(self.target("agent_release", "capture", None, body.environment))
                source = self.sources.capture(body.configuration_id, subject, trace)
                if (source.configuration.revision, source.availability.revision) != (
                    body.expected_configuration_revision,
                    body.expected_availability_revision,
                ):
                    raise ReleaseError("release_source_revision_conflict")
                result = Candidate(
                    id=uuid4(),
                    owner_id=subject.id,
                    environment=body.environment,
                    source=source,
                    content_hash=source.content_hash,
                    captured_at=now,
                )
                self.repository.add_candidate(result)
                resource_id = result.id
            elif operation in ("preflight", "promote"):
                assert identifier is not None
                candidate = self.repository.candidate(identifier)
                require(self.target("agent_release", operation, candidate))
                if operation == "preflight":
                    result = Preflight(
                        id=uuid4(),
                        candidate_id=candidate.id,
                        content_hash=candidate.content_hash,
                        checks=self.sources.inspect(candidate, subject, trace),
                        checked_at=now,
                    )
                    self.repository.add_preflight(result)
                    resource_id = candidate.id
                else:
                    assert isinstance(body, Promote)
                    preflight = self.repository.preflight(body.preflight_id)
                    if (preflight.candidate_id, preflight.content_hash) != (
                        candidate.id,
                        candidate.content_hash,
                    ):
                        raise ReleaseError("release_preflight_mismatch")
                    current = self.sources.inspect(candidate, subject, trace)
                    if (
                        not preflight.passed
                        or not current
                        or not all(check.passed for check in current)
                    ):
                        raise ReleaseError("release_preflight_blocked")
                    result = Deployment(
                        id=uuid4(),
                        candidate_id=candidate.id,
                        agent_id=candidate.source.version.agent_id,
                        agent_version_id=candidate.source.version.id,
                        content_hash=candidate.content_hash,
                        environment=candidate.environment,
                        owner_id=subject.id,
                        revision=1,
                        state="active",
                        created_at=now,
                        changed_at=now,
                    )
                    self.repository.save_deployment(result, 0)
                    resource_id = result.id
            elif operation in ("pause", "resume", "disable"):
                assert identifier is not None and isinstance(body, Lifecycle)
                deployment = self.repository.deployment(identifier)
                require(self.target("agent_release", operation, deployment))
                if deployment.revision != body.expected_revision or deployment.state == "disabled":
                    raise ReleaseError("release_revision_conflict")
                if operation == "resume":
                    if deployment.state != "paused":
                        raise ReleaseError("release_state_conflict")
                    self.qualified(deployment, subject, trace)
                elif operation == "pause" and deployment.state != "active":
                    raise ReleaseError("release_state_conflict")
                state = {"pause": "paused", "resume": "active", "disable": "disabled"}[operation]
                result = Deployment.model_validate(
                    {
                        **deployment.model_dump(),
                        "state": state,
                        "revision": deployment.revision + 1,
                        "changed_at": now,
                    }
                )
                self.repository.save_deployment(result, deployment.revision)
                resource_id, revision = result.id, result.revision
            elif isinstance(body, CreateChannel):
                require(
                    self.target("conversation_channel_binding", "create", None, body.environment)
                )
                self.sources.require_agent(body.agent_id, subject, trace)
                if self.repository.binding(
                    body.agent_id, body.environment, body.configuration.settings.kind
                ):
                    raise ReleaseError("release_channel_exists")
                result = Channel(
                    id=uuid4(),
                    agent_id=body.agent_id,
                    environment=body.environment,
                    owner_id=subject.id,
                    revision=1,
                    configuration=body.configuration,
                    created_at=now,
                    changed_at=now,
                )
                self.repository.save_channel(result, 0)
                resource_id = result.id
            else:
                assert identifier is not None and isinstance(body, Lifecycle)
                channel = self.repository.channel(identifier)
                action = "verify" if operation == "channel_verify" else "update"
                require(self.target("conversation_channel_binding", action, channel))
                if channel.revision != body.expected_revision:
                    raise ReleaseError("release_revision_conflict")
                changes: dict[str, object] = {"revision": channel.revision + 1, "changed_at": now}
                if isinstance(body, UpdateChannel):
                    if body.configuration.settings.kind != channel.configuration.settings.kind:
                        raise ReleaseError("release_channel_kind_immutable")
                    changes.update(configuration=body.configuration, enabled=body.enabled)
                    if body.configuration != channel.configuration:
                        changes.update(verification_checks=(), verified_configuration_hash=None)
                    result = Channel.model_validate({**channel.model_dump(), **changes})
                    if body.enabled:
                        if result.deployment_id is None:
                            raise ReleaseError("release_channel_unbound")
                        target = self.repository.deployment(result.deployment_id)
                        require(self.target("agent_release", "read", target))
                        self.binding_ready(result, target, subject, trace)
                elif operation == "channel_verify":
                    changes.update(
                        verification_checks=self.sources.verify_channel(channel),
                        verified_configuration_hash=snapshot_hash(
                            channel.configuration.model_dump(mode="json")
                        ),
                    )
                    result = Channel.model_validate({**channel.model_dump(), **changes})
                else:
                    assert isinstance(body, BindChannel)
                    target = self.repository.deployment(body.deployment_id)
                    require(
                        self.target(
                            "agent_release",
                            "rollback" if operation == "rollback" else "read",
                            target,
                        )
                    )
                    if target.revision != body.expected_deployment_revision:
                        raise ReleaseError("release_revision_conflict")
                    if operation == "rollback" and target.id not in {
                        old.deployment_id for old in self.repository.channel_history(channel.id)
                    }:
                        raise ReleaseError("release_rollback_target_not_in_history")
                    self.binding_ready(channel, target, subject, trace)
                    changes.update(deployment_id=target.id, enabled=True)
                    result = Channel.model_validate({**channel.model_dump(), **changes})
                self.repository.save_channel(result, channel.revision)
                resource_id, revision = channel.id, result.revision
            receipt = Receipt(
                id=uuid4(),
                actor_id=subject.id,
                operation=operation,
                key=body.idempotency_key,
                request_hash=digest,
                resource_id=resource_id,
                revision=revision,
                result_id=result.id,
                trace_id=trace,
                recorded_at=now,
                authority=tuple(targets),
            )
            self.repository.record(receipt)
            return receipt

    def qualified(self, deployment: Deployment, subject: Subject, trace: UUID) -> Candidate:
        candidate = self.repository.candidate(deployment.candidate_id)
        if (
            deployment.agent_id,
            deployment.agent_version_id,
            deployment.content_hash,
            deployment.environment,
        ) != (
            candidate.source.version.agent_id,
            candidate.source.version.id,
            candidate.content_hash,
            candidate.environment,
        ):
            raise ReleaseError("release_source_mismatch")
        checks = self.sources.inspect(candidate, subject, trace)
        if not checks or not all(check.passed for check in checks):
            logger.warning(
                "release preflight blocked for deployment %s: %s",
                deployment.id, ",".join(c.code for c in checks if not c.passed) or "no checks",
            )  # fmt: skip
            raise ReleaseError("release_preflight_blocked")
        return candidate

    def binding_ready(
        self, channel: Channel, deployment: Deployment, subject: Subject, trace: UUID
    ) -> Candidate:
        if deployment.state != "active" or (channel.agent_id, channel.environment) != (
            deployment.agent_id,
            deployment.environment,
        ):
            raise ReleaseError("release_channel_target_mismatch")
        digest = snapshot_hash(channel.configuration.model_dump(mode="json"))
        checks = self.sources.verify_channel(channel)
        if (
            channel.verified_configuration_hash != digest
            or not channel.verification_checks
            or not all(check.passed for check in (*checks, *channel.verification_checks))
        ):
            raise ReleaseError("release_channel_unverified")
        candidate = self.qualified(deployment, subject, trace)
        if not set(channel.configuration.audience_user_ids) <= set(
            candidate.source.configuration.policy.test_audience_user_ids
        ):
            raise ReleaseError("release_audience_widening")
        if (
            channel.configuration.settings.kind
            not in candidate.source.configuration.policy.channels
        ):
            raise ReleaseError("release_channel_not_declared")
        if getattr(channel.configuration.settings, "audience", "entry") == "visitor":
            code = (
                self.visitor_policy(candidate.source.version)
                if self.visitor_policy
                else "agent_public_unavailable"
            )
            if not candidate.source.configuration.policy.public_visitor or code is not None:
                raise ReleaseError("release_visitor_ineligible")
        return candidate

    def serves(
        self, configuration: AgentRuntimeConfiguration, channel_kind: str, subject: Subject
    ) -> bool:
        """Whether a live release binding serves exactly this configuration for this person.

        Then the access selector, not the test audience, decides (CR-RELEASED-ACCESS-20261222)."""
        try:
            with self.repository.transaction():
                channel = self.repository.binding(
                    configuration.agent_id, configuration.environment, channel_kind
                )
                if (
                    channel is None
                    or getattr(channel.configuration.settings, "audience", "entry") == "visitor"
                    or current_grant() is not None
                    or not channel.enabled
                    or channel.deployment_id is None
                ):
                    return False
                audience = channel.configuration.audience_user_ids
                if audience and subject.id not in audience:
                    return False
                deployment = self.repository.deployment(channel.deployment_id)
                if deployment.state != "active" or (channel.agent_id, channel.environment) != (
                    deployment.agent_id,
                    deployment.environment,
                ):
                    return False
                source = self.repository.candidate(deployment.candidate_id).source.configuration
                return (source.id, source.revision, source.digest) == (
                    configuration.id,
                    configuration.revision,
                    configuration.digest,
                )
        except (ReleaseError, AccessDeniedError, LookupError):
            return False

    def require_new_entry(
        self,
        configuration: AgentRuntimeConfiguration,
        channel_kind: str,
        subject: Subject,
        trace: UUID,
    ) -> None:
        with self.repository.transaction():
            channel = self.repository.binding(
                configuration.agent_id, configuration.environment, channel_kind
            )
            grant = current_grant()
            visitor_channel = (
                getattr(channel.configuration.settings, "audience", "entry") == ("visitor")
                if channel is not None
                else False
            )
            if grant is not None:
                # A visitor may only use the one enabled public link channel it came through.
                if channel is None or not visitor_channel or channel.id != grant.link:
                    raise AccessDeniedError()
            elif visitor_channel:
                raise AccessDeniedError()  # people use the entry's audience, not a public link
            if channel is None:
                return
            if (
                not channel.enabled
                or channel.deployment_id is None
                or (
                    grant is None
                    and channel.configuration.audience_user_ids
                    and subject.id not in channel.configuration.audience_user_ids
                )
            ):
                raise AccessDeniedError()
            deployment = self.repository.deployment(channel.deployment_id)
            try:
                candidate = self.binding_ready(channel, deployment, subject, trace)
            except ReleaseError as error:
                raise AccessDeniedError() from error
            if candidate.source.configuration.id != configuration.id:
                raise AccessDeniedError()
