from typing import Any
from uuid import UUID

from psycopg.errors import UniqueViolation

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.agent_repository import PostgresAgentRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

from .domain import (
    PLATFORM_TASKS,
    PURPOSE_TYPES,
    PURPOSES,
    ConstraintProjection,
    Environment,
    Kind,
    Limits,
    MetadataError,
    MetadataPage,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
    Purpose,
    PurposeDefaultItem,
    PurposeDefaults,
    tightening,
)

DIRECT_MODEL_PREFIX = "direct-model:"  # hidden limit-free policies; never listed


class ModelGovernanceService:
    """Current Human authority and draft metadata only; no provider or secret Port."""

    def __init__(
        self, repository: PostgresModelGovernanceRepository, access: AccessApplication
    ) -> None:
        self.repository, self.access = repository, access
        self.agents = PostgresAgentRepository(repository.dsn)

    def require(
        self,
        subject: Subject,
        kind: Kind,
        action: str,
        identity: UUID | None,
        environment: Environment,
        trace: UUID,
    ) -> None:
        self._require(
            subject,
            "model_registry" if kind == "registry" else "model_policy",
            action,
            identity,
            environment,
            trace,
        )

    def _require(
        self,
        subject: Subject,
        resource: str,
        action: str,
        identity: UUID | None,
        environment: Environment,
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
                    resource, PermissionDomain.PLATFORM, identity, environment=environment
                ),
            ),
            snapshot.policies,
            policy_version=snapshot.version,
            trace_id=str(trace),
        )
        self.access.repository.append_audit(decision)
        if not decision.allowed:
            raise AccessDeniedError(decision)

    def _agent(
        self, config: PolicyConfiguration, subject: Subject, action: str, trace: UUID
    ) -> None:
        if config.agent_id:
            self._require(subject, "agent_definition", action, config.agent_id, "TEST", trace)
            self.agents.get(config.agent_id)

    def get(
        self, kind: Kind, identity: UUID, subject: Subject, trace: UUID, revision: int | None = None
    ) -> MetadataRecord:
        with self.repository.transaction():
            record = self.repository.get(kind, identity, revision)
            self.require(subject, kind, "read", identity, record.configuration.environment, trace)
            if isinstance(record.configuration, PolicyConfiguration):
                self._agent(record.configuration, subject, "read", trace)
            return record

    def page(
        self,
        kind: Kind,
        subject: Subject,
        trace: UUID,
        limit: int,
        offset: int,
        environment: Environment | None = None,
        pool: str | None = None,
        agent_id: UUID | None = None,
    ) -> MetadataPage:
        with self.repository.transaction():
            principal = self.access.directory.principal(subject)
            snapshot = self.access.repository.policy_snapshot()
            if (
                subject.kind != SubjectKind.HUMAN
                or not principal.enabled
                or not principal.facts_complete
                or not snapshot.initialized
            ):
                raise AccessDeniedError()
            resource = "model_registry" if kind == "registry" else "model_policy"
            if any(
                p.enabled
                and p.role_id in principal.platform_roles
                and p.domain == PermissionDomain.PLATFORM
                and p.resource_type == resource
                and p.action == "read"
                and p.effect == DecisionEffect.DENY
                and p.scope == DataScope.ALL
                and (environment is None or p.environment in (environment, "*"))
                for p in snapshot.policies
            ):
                raise AccessDeniedError()
            ids = self.repository.ids(kind, limit + 1, offset)
            rows = []
            for identity in ids[:limit]:
                try:
                    row = self.get(kind, identity, subject, trace)
                except AccessDeniedError:
                    continue
                config = row.configuration
                if environment and config.environment != environment:
                    continue
                if isinstance(config, PolicyConfiguration):
                    if config.name.startswith(DIRECT_MODEL_PREFIX):
                        continue
                    if pool and config.pool != pool or agent_id and config.agent_id != agent_id:
                        continue
                rows.append(row)
            return MetadataPage(
                items=tuple(rows), next_offset=offset + limit if len(ids) > limit else None
            )

    def history(
        self, kind: Kind, identity: UUID, subject: Subject, trace: UUID, limit: int, offset: int
    ) -> MetadataPage:
        with self.repository.transaction():
            self.get(kind, identity, subject, trace)
            revisions = self.repository.history_ids(kind, identity, limit + 1, offset)
            return MetadataPage(
                items=tuple(self.get(kind, identity, subject, trace, r) for r in revisions[:limit]),
                next_offset=offset + limit if len(revisions) > limit else None,
            )

    def save(
        self,
        config: ModelConfiguration | PolicyConfiguration,
        reason: str,
        subject: Subject,
        trace: UUID,
        identity: UUID | None = None,
        expected: int | None = None,
    ) -> MetadataRecord:
        kind: Kind = "registry" if isinstance(config, ModelConfiguration) else "policy"
        try:
            with (
                event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
                self.repository.transaction(),
            ):
                if identity:
                    current = self.repository.get(kind, identity)
                    self.require(
                        subject, kind, "update", identity, current.configuration.environment, trace
                    )
                    if current.revision != expected:
                        raise MetadataError("metadata_revision_conflict")
                    previous = current.configuration
                    if config.environment != previous.environment:
                        raise MetadataError("metadata_environment_immutable")
                    if isinstance(previous, PolicyConfiguration) and isinstance(
                        config, PolicyConfiguration
                    ):
                        if (config.scope, config.pool, config.agent_id) != (
                            previous.scope,
                            previous.pool,
                            previous.agent_id,
                        ):
                            raise MetadataError("policy_ownership_immutable")
                else:
                    self.require(subject, kind, "create", None, config.environment, trace)
                if isinstance(config, PolicyConfiguration):
                    self._agent(config, subject, "update", trace)
                    self._validate_policy(config, subject, trace)
                return self.repository.save(
                    kind, config, subject.id, trace, reason, identity=identity, expected=expected
                )
        except UniqueViolation as error:
            raise MetadataError("metadata_identity_conflict") from error

    def disable(
        self, identity: UUID, expected: int, reason: str, subject: Subject, trace: UUID
    ) -> MetadataRecord:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            current = self.repository.get("registry", identity)
            self.require(
                subject, "registry", "disable", identity, current.configuration.environment, trace
            )
            if current.disabled:
                raise MetadataError("model_already_disabled")
            return self.repository.save(
                "registry",
                current.configuration,
                subject.id,
                trace,
                reason,
                identity=identity,
                expected=expected,
                disable=True,
            )

    def enable(
        self, identity: UUID, expected: int, reason: str, subject: Subject, trace: UUID
    ) -> MetadataRecord:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            current = self.get("registry", identity, subject, trace)
            self.require(
                subject, "registry", "enable", identity, current.configuration.environment, trace
            )
            if current.configuration.environment != "TEST":
                raise MetadataError("model_enable_test_only")
            if current.revision != expected:
                raise MetadataError("metadata_revision_conflict")
            if not current.disabled:
                raise MetadataError("model_already_enabled")
            self.repository.require_enable_migration()
            return self.repository.save(
                "registry",
                current.configuration,
                subject.id,
                trace,
                reason,
                identity=identity,
                expected=expected,
                enable=True,
            )

    def _validate_policy(
        self, config: PolicyConfiguration, subject: Subject, trace: UUID
    ) -> PolicyConfiguration | None:
        for key, ref in config.bindings.items():
            model = self.get("registry", ref.resource_id, subject, trace, int(ref.version))
            source = model.configuration
            assert isinstance(source, ModelConfiguration)
            expected_type = (
                "Vision"
                if key in ("document_vision", "vision")
                else "Reranker"
                if key == "reranker"
                else "Chat"
            )
            if (
                model.disabled
                or source.environment != config.environment
                or source.type != expected_type
                or config.data_location == "local"
                and source.location != "local"
            ):
                raise MetadataError("model_reference_unavailable")
        if config.parent_policy:
            ref = config.parent_policy
            parent = self.get("policy", ref.resource_id, subject, trace, int(ref.version))
            assert isinstance(parent.configuration, PolicyConfiguration)
            tightening(config, parent.configuration)
            return parent.configuration
        return None

    def projection(self, identity: UUID, subject: Subject, trace: UUID) -> ConstraintProjection:
        with self.repository.transaction():
            record = self.get("policy", identity, subject, trace)
            config = record.configuration
            assert isinstance(config, PolicyConfiguration)
            reasons = ["draft_not_effective", "models_unverified", "credentials_unresolved"]
            parent = None
            try:
                parent = self._validate_policy(config, subject, trace)
            except MetadataError:
                reasons.append("current_reference_unavailable")
            effective = config.limits.model_dump()
            if parent:
                effective = {
                    key: value if value is not None else getattr(parent.limits, key)
                    for key, value in effective.items()
                }
            limits = Limits.model_validate(effective)
            required = PLATFORM_TASKS if config.pool == "platform_ai" else frozenset(("fast",))
            if not required <= set(config.bindings):
                reasons.append("bindings_incomplete")
            if limits.timeout_seconds is None or limits.daily_tokens is None:
                reasons.append("limits_incomplete")
            if limits.daily_money is None or limits.monthly_money is None:
                reasons.append("money_limits_incomplete")
            if parent and any(
                getattr(parent.limits, key) is None
                for key in ("concurrency", "timeout_seconds", "daily_tokens")
            ):
                reasons.append("parent_limits_incomplete")
            return ConstraintProjection(
                policy_id=identity,
                revision=record.revision,
                parent_policy=config.parent_policy,
                limits=limits,
                reasons=tuple(reasons),
            )

    @staticmethod
    def _default_item(
        purpose: Purpose, row: dict[str, Any] | None
    ) -> PurposeDefaultItem:
        required = PURPOSE_TYPES[purpose]
        if row is None:
            return PurposeDefaultItem(
                purpose=purpose,
                registry_id=None,
                model_name=None,
                type_required=required,
                status="unset",
                revision=0,
            )
        unavailable = (
            bool(row["disabled"])
            or row["model_environment"] != "TEST"
            or row["model_type"] != required
        )
        return PurposeDefaultItem(
            purpose=purpose,
            registry_id=row["registry_id"],
            model_name=row["model_name"],
            type_required=required,
            status="unavailable" if unavailable else "set",
            revision=int(row["revision"]),
        )

    def defaults(self, subject: Subject, trace: UUID) -> PurposeDefaults:
        with self.repository.transaction():
            self._require(subject, "model_registry", "read", None, "TEST", trace)
            rows = {str(row["purpose"]): row for row in self.repository.purpose_defaults()}
            return PurposeDefaults(
                items=tuple(
                    self._default_item(purpose, rows.get(purpose)) for purpose in PURPOSES
                )
            )

    def save_default(
        self,
        purpose: Purpose,
        registry_id: UUID | None,
        expected_revision: int | None,
        subject: Subject,
        trace: UUID,
    ) -> PurposeDefaultItem:
        expected = expected_revision if expected_revision is not None else 0
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            if registry_id is not None:
                record = self.get("registry", registry_id, subject, trace)
                config = record.configuration
                assert isinstance(config, ModelConfiguration)
                if record.disabled or config.environment != "TEST":
                    raise MetadataError("model_default_unavailable")
                if config.type != PURPOSE_TYPES[purpose]:
                    raise MetadataError("model_default_type_mismatch")
                self._require(
                    subject, "model_registry", "update", registry_id, "TEST", trace
                )
            else:
                self._require(subject, "model_registry", "update", None, "TEST", trace)
            try:
                revision = self.repository.put_purpose_default(
                    purpose, registry_id, subject.id, trace, expected
                )
            except UniqueViolation as error:
                raise MetadataError("metadata_revision_conflict") from error
            if registry_id is None:
                return PurposeDefaultItem(
                    purpose=purpose,
                    registry_id=None,
                    model_name=None,
                    type_required=PURPOSE_TYPES[purpose],
                    status="unset",
                    revision=0,
                )
            assert revision is not None
            return PurposeDefaultItem(
                purpose=purpose,
                registry_id=registry_id,
                model_name=config.name,
                type_required=PURPOSE_TYPES[purpose],
                status="set",
                revision=revision,
            )
