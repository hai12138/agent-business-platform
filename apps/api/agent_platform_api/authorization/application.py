from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from threading import Lock
from typing import Any, Literal
from uuid import UUID, uuid4

from agent_platform_api.authentication import (
    AccountNotProvisionedError,
    AuthenticationError,
    AuthenticationVerifier,
)
from agent_platform_api.events.context import current_event_context, event_context
from agent_platform_api.identity.domain import PlatformUser
from agent_platform_api.tenancy_references import Guard

from .data_access import collapse, expand, is_data_access_row, writable
from .domain import (
    AuthorizationContext,
    AuthorizationDecision,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from .engine import policy_boundaries_match
from .errors import AccessDeniedError, TenantNotAllowedError
from .model_advisory import intersections as model_intersections
from .model_advisory import restrict as model_restrict
from .repository import AccessRepository, PolicySnapshot, PrincipalDirectory
from .service import AuthorizationService, validate_policy, validate_subject_rows
from .tenancy import TenantView, current_view, tenant_view


@dataclass(frozen=True, slots=True)
class Operation:
    action: str
    resource_type: str
    resource_id: UUID | None = None
    child_id: UUID | None = None
    target_resource_type: Literal["platform_user", "organization", "organization_unit"] | None = (
        None
    )
    target_resource_id: UUID | None = None
    context_organization_id: UUID | None = None
    administrative_lifecycle: bool = False
    role_domain: PermissionDomain | None = None


_subject: ContextVar[tuple[object, Subject] | None] = ContextVar(
    "verified_platform_actor", default=None
)
_decisions: ContextVar[list[AuthorizationDecision] | None] = ContextVar(
    "access_decisions", default=None
)


class AccessApplication:
    """Common command/query enforcement, independent of HTTP and persistence implementation."""

    def __init__(
        self,
        repository: AccessRepository,
        directory: PrincipalDirectory,
        verifier: AuthenticationVerifier,
        authorization: AuthorizationService,
        environment: str = "default",
        references: Guard | None = None,
    ) -> None:
        self.references = references
        self.repository, self.directory = repository, directory
        self.verifier, self.authorization, self.environment = verifier, authorization, environment
        self._cache: PolicySnapshot | None = None
        self._cache_lock = Lock()

    @contextmanager
    def authenticated(self, token: str, tenant: str | None = None) -> Iterator[Subject]:
        identity = self.verifier.verify(token)
        decisions: list[AuthorizationDecision] = []
        try:
            with self.repository.transaction():
                environment, trusted_issuer = self.repository.trust_configuration()
                if trusted_issuer is not None and (
                    identity.issuer != trusted_issuer or self.environment != environment
                ):
                    raise AuthenticationError()
                subject = self.directory.resolve(identity.issuer, identity.subject)
                if subject is None:
                    raise AccountNotProvisionedError()
                view = self._tenant_view(subject, tenant)
                handle = _subject.set((self, subject))
                journal = _decisions.set(decisions)
                try:
                    with (
                        tenant_view(view),
                        event_context(
                            actor_id=subject.id, actor_kind=subject.kind.value, trace_id=uuid4()
                        ),
                    ):
                        yield subject
                finally:
                    _subject.reset(handle)
                    _decisions.reset(journal)
        except Exception as error:
            self._audit_failure(error, decisions)
            raise

    def _audit_failure(self, error: Exception, decisions: list[AuthorizationDecision]) -> None:
        """Append the denial of a failed request or channel call: the access denial itself, or a
        `request_failed` DENY derived from the first recorded decision. Includes deferred commit
        guards: a rolled-back command has no success audit."""
        denied = error.decision if isinstance(error, AccessDeniedError) else None
        if denied is None and decisions:
            denied = replace(
                decisions[0],
                decision=DecisionEffect.DENY,
                decision_code="request_failed",
                reason="Access denied.",
            )
        if denied is not None:
            self.repository.append_audit(denied)

    @contextmanager
    def acting_as(self, subject: Subject) -> Iterator[Subject]:
        """A background adapter (no HTTP token) acting as one enabled human for a short call: the
        same subject, tenant view and event context a request has. Not for long waits."""
        decisions: list[AuthorizationDecision] = []
        try:
            with self.repository.transaction():
                principal = self.directory.principal(subject)
                if (
                    subject.kind is not SubjectKind.HUMAN
                    or not principal.enabled
                    or not principal.facts_complete
                ):
                    raise AccessDeniedError()
                view = self._tenant_view(subject, None)
                handle = _subject.set((self, subject))
                journal = _decisions.set(decisions)
                try:
                    with (
                        tenant_view(view),
                        event_context(actor_id=subject.id, actor_kind="human", trace_id=uuid4()),
                    ):
                        yield subject
                finally:
                    _subject.reset(handle)
                    _decisions.reset(journal)
        except Exception as error:
            self._audit_failure(error, decisions)
            raise

    def execute[T](self, token: str, operation: Operation, command: Callable[[], T]) -> T:
        with self.authenticated(token):
            self.require(operation)
            return command()

    def _tenant_principal(self, subject: Subject) -> tuple[PrincipalFacts, bool]:
        principal = self.directory.principal(subject)
        everything = self.authorization.holds_all_tenants(
            principal, self._snapshot().policies, self.environment
        )
        return principal, everything

    def tenant_principal(self, subject: Subject) -> tuple[PrincipalFacts, bool]:
        """The caller's facts and whether they hold every tenant (all-tenant administrator)."""
        return self._tenant_principal(subject)

    def _tenant_view(self, subject: Subject, tenant: str | None) -> TenantView | None:
        """Resolve the request's tenant view; None when tenants are not enforced."""
        if not self.authorization.tenants_enforced:
            return None
        principal, everything = self._tenant_principal(subject)
        allowed = None if everything else frozenset(principal.tenant_ids)
        selected: UUID | None = None
        if tenant:
            try:
                selected = UUID(tenant)
            except ValueError:
                raise TenantNotAllowedError() from None
            if allowed is not None and selected not in allowed:
                raise TenantNotAllowedError()
        sole: UUID | None = None
        if allowed is None:
            enabled = self.directory.tenant_names(None)
            sole = enabled[0][0] if len(enabled) == 1 else None
        return TenantView(allowed, selected, sole)

    def current_subject(self) -> Subject:
        current = _subject.get()
        if current is None or current[0] is not self:
            raise AuthenticationError()
        return current[1]

    def reload(self) -> None:
        with self._cache_lock:
            self._cache = None

    def _snapshot(self) -> PolicySnapshot:
        version, initialized = self.repository.policy_state()
        with self._cache_lock:
            if self._cache is None or (self._cache.version, self._cache.initialized) != (
                version,
                initialized,
            ):
                self._cache = self.repository.policy_snapshot()
            return self._cache

    def session(self) -> dict[str, object]:
        subject = self.current_subject()
        result: dict[str, object] = {
            "subject_id": str(subject.id),
            "subject_type": subject.kind.value,
            "policy_version": self._snapshot().version,
        }
        view = current_view()
        if view is not None:
            ids = None if view.allowed is None else tuple(sorted(view.allowed))
            result["tenants"] = [
                {"id": str(identity), "name": name}
                for identity, name in self.directory.tenant_names(ids)
            ]
            result["all_tenants"] = view.allowed is None
            result["selected_tenant_id"] = None if view.selected is None else str(view.selected)
        return result

    def _resource(self, operation: Operation) -> ResourceFacts:
        kind, target = operation.resource_type, operation.resource_id
        if operation.target_resource_type is not None or operation.target_resource_id is not None:
            return self._selected_resource(operation)
        if kind == "business_policy_management":
            parent = self.directory.resource("business_definition", target, self.environment)
            return replace(
                parent, resource_type=kind,
                facts_complete=parent.facts_complete and operation.child_id is None,
            )
        if kind in ("platform_role_assignment", "business_role_assignment") and target is not None:
            domain = (
                PermissionDomain.PLATFORM
                if kind == "platform_role_assignment"
                else PermissionDomain.BUSINESS
            )
            parent = self.directory.resource(
                "platform_role" if domain is PermissionDomain.PLATFORM else "business_role",
                target,
                self.environment,
            )
            if operation.child_id is not None and not self.repository.assignment_belongs(
                domain, target, operation.child_id
            ):
                parent = replace(parent, facts_complete=False)
            return replace(parent, resource_type=kind)
        if kind == "permission_policy" and target is not None:
            if operation.role_domain is not None:
                parent = self.directory.resource(
                    "platform_role"
                    if operation.role_domain is PermissionDomain.PLATFORM
                    else "business_role",
                    target,
                    self.environment,
                )
                return replace(parent, resource_type=kind)
            parent = self.directory.resource("platform_role", target, self.environment)
            if not parent.facts_complete:
                parent = self.directory.resource("business_role", target, self.environment)
            return replace(parent, resource_type=kind)
        if kind in ("service_identity_binding", "service_role_assignment") and target is not None:
            return replace(
                self.directory.resource("service_identity", target, self.environment),
                resource_type=kind,
            )
        return self.directory.resource(
            kind,
            target,
            self.environment,
            administrative=operation.action == "read" or operation.administrative_lifecycle,
        )

    def _selected_resource(self, operation: Operation) -> ResourceFacts:
        """Selectors name stored parents, never supply owner, membership or permission facts."""
        resource = self.directory.resource(
            operation.resource_type, operation.resource_id, self.environment
        )
        selector = operation.target_resource_type
        if selector is None or operation.target_resource_id is None:
            return replace(resource, facts_complete=False)
        parent = self.directory.resource(selector, operation.target_resource_id, self.environment)
        if (
            operation.action == "update"
            and operation.resource_type == "organization"
            and selector == "organization_unit"
        ):
            if not parent.facts_complete or parent.organization_id is None:
                return replace(resource, facts_complete=False)
            return self.directory.resource("organization", parent.organization_id, self.environment)
        creations = {
            "identity_binding": ("platform_user",),
            "organization_unit": ("organization", "organization_unit"),
            "organization_membership": ("organization_unit",),
            "external_organization_binding": ("organization", "organization_unit"),
        }
        if operation.action == "create" and selector in creations.get(operation.resource_type, ()):
            valid = parent.facts_complete and operation.resource_id is None
            if operation.context_organization_id is not None:
                valid = valid and parent.organization_id == operation.context_organization_id
            return replace(
                parent,
                resource_type=operation.resource_type,
                id=None,
                administrative_lifecycle=False,
                facts_complete=valid,
            )
        user_queries = (
            "platform_role",
            "business_role",
            "platform_role_assignment",
            "business_role_assignment",
            "organization_membership",
        )
        if (
            operation.action == "read"
            and selector == "platform_user"
            and operation.resource_type in user_queries
            and operation.resource_id is None
        ):
            return replace(
                resource, facts_complete=resource.facts_complete and parent.facts_complete
            )
        return replace(resource, facts_complete=False)

    def decide(
        self, action: str, resource_type: str, resource_id: UUID | None = None
    ) -> AuthorizationDecision:
        return self._decide(
            Operation(
                action, resource_type, resource_id, administrative_lifecycle=action == "update"
            )
        )

    def decide_operation(self, operation: Operation) -> AuthorizationDecision:
        """Evaluate an explicit operation without raising, for per-row filtering."""
        return self._decide(operation)

    def _decide(self, operation: Operation) -> AuthorizationDecision:
        subject = self.current_subject()
        snapshot = self._snapshot()
        principal = self.directory.principal(subject)
        if not snapshot.initialized:
            principal = replace(principal, facts_complete=False)
        resource = model_restrict(self._resource(operation), operation.action, subject)
        context = AuthorizationContext(principal, operation.action, resource)
        attribution = current_event_context()
        trace_id = str(attribution.trace_id) if attribution is not None else str(uuid4())
        try:
            decision = self.authorization.authorize(
                context, snapshot.policies, policy_version=snapshot.version, trace_id=trace_id
            )
            if decision.allowed:
                checks = model_intersections(resource, operation.action)
                if resource.resource_type == "business_policy_management":
                    parent = replace(resource, resource_type="business_definition")
                    checks += (("read", parent),)
                    if operation.action != "read":
                        checks += (("read", resource), ("update", parent))
                for action, related in checks:
                    additional = self.authorization.authorize(
                        AuthorizationContext(principal, action, related),
                        snapshot.policies,
                        policy_version=snapshot.version,
                        trace_id=trace_id,
                    )
                    if not additional.allowed:
                        decision = replace(
                            decision,
                            decision=DecisionEffect.DENY,
                            decision_code=additional.decision_code,
                            reason="Access denied.",
                        )
                        break
        except Exception:
            # An unavailable engine never turns into ALLOW or an unaudited successful command.
            decision = AuthorizationDecision(
                subject.id,
                subject.kind,
                operation.action,
                operation.resource_type,
                operation.resource_id,
                DecisionEffect.DENY,
                "engine_unavailable",
                "Access denied.",
                snapshot.version,
                trace_id,
                datetime.now(UTC),
            )
        if decision.allowed and self._protects_installation_admin(operation, resource, snapshot):
            protected = self._decide(Operation("access", "installation_admin"))
            if not protected.allowed:
                decision = replace(
                    decision,
                    decision=DecisionEffect.DENY,
                    decision_code="installation_admin_required",
                    reason="Access denied.",
                )
        self.repository.append_audit(decision)
        journal = _decisions.get()
        if journal is not None:
            journal.append(decision)
        return decision

    def _protects_installation_admin(
        self, operation: Operation, resource: ResourceFacts, snapshot: PolicySnapshot
    ) -> bool:
        if operation.resource_type == "business_policy_management":
            return False
        if operation.action in ("read", "access"):
            return False
        admin_roles = {
            p.role_id
            for p in snapshot.policies
            if p.resource_type == "installation_admin"
            and p.effect is DecisionEffect.ALLOW
            and p.enabled
            and p.environment == self.environment
        }
        if (
            operation.resource_type
            in ("platform_role", "platform_role_assignment", "permission_policy")
            and operation.resource_id in admin_roles
        ):
            return True
        human = resource.owner
        if operation.resource_type == "platform_user" and operation.resource_id:
            human = Subject(operation.resource_id, SubjectKind.HUMAN)
        if (
            operation.resource_type == "identity_binding"
            and operation.target_resource_type == "platform_user"
            and operation.target_resource_id
        ):
            human = Subject(operation.target_resource_id, SubjectKind.HUMAN)
        return bool(
            human
            and human.kind is SubjectKind.HUMAN
            and admin_roles.intersection(self.directory.principal(human).platform_roles)
        )

    def require(self, operation: Operation) -> AuthorizationDecision:
        decision = self._decide(operation)
        if not decision.allowed:
            raise AccessDeniedError(decision)
        return decision

    def require_query(self, operation: Operation) -> None:
        """Admit a scoped query only with a candidate grant; each returned row is still checked."""
        if operation.resource_type == "business_policy_management":
            self.require(operation)
            return
        snapshot = self._snapshot()
        principal = self.directory.principal(self.current_subject())
        resource = self._resource(operation)
        context = AuthorizationContext(principal, operation.action, resource)
        # A menu/admin capability admits the same filtered query; every row still checks
        # current facts and explicit DENY. Legacy scoped-query admission remains below.
        if self.authorization.authorize(
            context, snapshot.policies, policy_version=snapshot.version
        ).allowed:
            self.require(operation)
            return
        try:
            for policy in snapshot.policies:
                validate_policy(policy)
        except ValueError:
            self.require(operation)
        if (
            not snapshot.initialized
            or not principal.enabled
            or not principal.facts_complete
            or not resource.facts_complete
        ):
            self.require(operation)
        if not any(
            policy.effect is DecisionEffect.ALLOW and policy_boundaries_match(context, policy)
            for policy in snapshot.policies
        ):
            self.require(operation)
        if any(
            policy.effect is DecisionEffect.DENY
            and policy.scope is DataScope.ALL
            and policy_boundaries_match(context, policy)
            for policy in snapshot.policies
        ):
            self.require(operation)
        # This permits a filtered query, not access to its rows. Even an empty query is audited.
        decision = AuthorizationDecision(
            principal.subject.id,
            principal.subject.kind,
            operation.action,
            resource.resource_type,
            resource.id,
            DecisionEffect.ALLOW,
            "filtered_query",
            "Per-resource checks required.",
            snapshot.version,
            str(uuid4()),
            datetime.now(UTC),
        )
        self.repository.append_audit(decision)
        journal = _decisions.get()
        if journal is not None:
            journal.append(decision)

    def policies_for_role(self, domain: PermissionDomain, role_id: UUID) -> PolicySnapshot:
        self.require(Operation("read", "permission_policy", role_id, role_domain=domain))
        snapshot = self._snapshot()
        return replace(
            snapshot,
            policies=tuple(
                p for p in snapshot.policies if p.role_id == role_id and p.domain is domain
            ),
        )

    def replace_role_policies(
        self,
        domain: PermissionDomain,
        role_id: UUID,
        policies: tuple[PermissionPolicy, ...],
        expected_version: int,
    ) -> PolicySnapshot:
        self.require(Operation("update", "permission_policy", role_id, role_domain=domain))
        if any(p.resource_type == "installation_admin" for p in policies):
            self.require(Operation("access", "installation_admin"))
        snapshot = self.repository.replace_role_policies(
            domain,
            role_id,
            policies,
            expected_version=expected_version,
            actor_id=self.current_subject().id,
        )
        self.reload()
        # A write receipt contains only the submitted role's new rules, not an extra read grant.
        return replace(
            snapshot,
            policies=tuple(
                p for p in snapshot.policies if p.role_id == role_id and p.domain is domain
            ),
        )

    def _require_subject_tenant(self, business_id: UUID, rows: tuple[dict[str, Any], ...]) -> None:
        """Every person / department of a business permission rule is in the business's tenant."""
        if self.references is None:
            return
        owner = self.references.tenants.tenants_of("business", (business_id,)).get(business_id)
        persons: set[UUID] = set()
        units: set[UUID] = set()
        for row in rows:
            subject = row.get("subject") or {}
            if subject.get("kind") == "person":
                persons.update(UUID(str(i)) for i in subject.get("user_ids", []))
            elif subject.get("kind") == "org_unit":
                units.update(UUID(str(i)) for i in subject.get("unit_ids", []))
        self.references.check(owner, "organization_unit", units)
        self.references.persons(owner, persons)

    def replace_subject_policies(
        self, business_id: UUID, rows: tuple[dict[str, Any], ...], expected_version: int
    ) -> tuple[int, tuple[dict[str, Any], ...]]:
        self.require(Operation("update", "permission_policy"))
        validate_subject_rows(business_id, rows)
        self._require_subject_tenant(business_id, rows)
        version = self.repository.replace_subject_policies(
            business_id,
            rows,
            expected_version=expected_version,
            actor_id=self.current_subject().id,
        )
        self.reload()
        return version, self.repository.subject_policies(business_id)

    def data_access(self, business_id: UUID) -> tuple[int, list[dict[str, Any]]]:
        rows = self.subject_policies(business_id)
        return self.policy_snapshot_version(), collapse(rows)

    def replace_data_access(
        self,
        business_id: UUID,
        rules: tuple[dict[str, Any], ...],
        expected_version: int,
        version_ids: tuple[UUID, ...],
    ) -> tuple[int, list[dict[str, Any]]]:
        expanded = expand(rules, version_ids)
        kept = tuple(
            writable(row)
            for row in self.repository.subject_policies(business_id)
            if not is_data_access_row(row)
        )
        version, rows = self.replace_subject_policies(
            business_id, kept + expanded, expected_version
        )
        return version, collapse(rows)

    def carry_data_access(self, business_id: UUID, version_id: UUID, actor_id: UUID) -> None:
        """A newly frozen version inherits the business's current data-access rules."""
        rows = self.repository.subject_policies(business_id)
        rules = collapse(rows)
        if not rules:
            return
        state = self.repository.policy_snapshot().version
        self.repository.replace_subject_policies(
            business_id,
            tuple(writable(row) for row in rows) + expand(tuple(rules), (version_id,)),
            expected_version=state,
            actor_id=actor_id,
        )
        self.reload()

    def policy_snapshot_version(self) -> int:
        return self.repository.policy_snapshot().version

    def subject_policies(self, business_id: UUID) -> tuple[dict[str, Any], ...]:
        self.require(Operation("read", "permission_policy"))
        return self.repository.subject_policies(business_id)

    def list_users(self) -> tuple[PlatformUser, ...]:
        self.require_query(Operation("read", "platform_user"))
        return tuple(
            user
            for user in self.repository.users()
            if self.decide("read", "platform_user", user.id).allowed
        )

    def get_user(self, user_id: UUID) -> PlatformUser:
        self.require(Operation("read", "platform_user", user_id))
        user = self.repository.user(user_id)
        if user is None:
            raise ValueError("platform user not found")
        return user
