from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, Self
from uuid import UUID, uuid4

from pydantic import Field, model_validator

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.domain import (
    Blueprint,
    CapabilityDeclaration,
    CapabilityDeclarationV4,
    Definition,
    TaskActionName,
)
from agent_platform_api.business.policy_resolution import policy_references
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.business.resources import ResourceResolver
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.runtime.domain import FieldValue
from agent_platform_api.runtime.query_models import InstanceDetail, InstancePage, TaskInteraction

from .authorization import AgentAuthorization
from .errors import PublicationError
from .runtime_dependencies import FrozenEgressCatalog, RuntimeDependencyValidator

_RESOLUTIONS: ContextVar[dict[tuple[Any, ...], "PublicationCandidate"] | None] = ContextVar(
    "publication_resolutions", default=None
)


@contextmanager
def publication_resolution_cache() -> Iterator[None]:
    """Within one router prepare() call each publication is resolved and validated once.

    Only successful resolutions are kept; the cache ends with the call, so later turns and every
    re-validation resolve afresh. Per-target authorization is never cached.
    """
    if _RESOLUTIONS.get() is not None:
        yield
        return
    token = _RESOLUTIONS.set({})
    try:
        yield
    finally:
        _RESOLUTIONS.reset(token)


class CapabilityMapping(Definition):
    business_id: UUID
    business_version_id: UUID
    capability_id: UUID
    operation: Literal[
        "instances",
        "instance",
        "task",
        "start",
        "task_action",
        "enterprise_query",
        "enterprise_action",
    ]
    node_id: str | None = Field(default=None, min_length=1, max_length=160)
    task_action: TaskActionName | None = None

    @model_validator(mode="after")
    def explicit_target(self) -> Self:
        if (self.operation in ("task", "task_action")) != (self.node_id is not None):
            raise ValueError("task_mapping_requires_exact_node")
        if (self.operation == "task_action") != (self.task_action is not None):
            raise ValueError("task_mapping_requires_exact_action")
        return self


class PublicationCandidate(Definition):
    id: UUID
    mapping: CapabilityMapping
    declaration: CapabilityDeclaration | CapabilityDeclarationV4
    business_hash: str = Field(pattern="^[a-f0-9]{64}$")
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    created_by: UUID
    created_at: datetime


def validate_action_mapping(
    mapping: CapabilityMapping,
    declaration: CapabilityDeclaration | CapabilityDeclarationV4,
    blueprint: Blueprint,
) -> None:
    runtime = blueprint.runtime_definition
    if declaration.kind != "Action" or not any(
        a.declaration_id == declaration.id
        for a in (runtime.capability_actions or () if runtime else ())
    ):
        raise PublicationError("enterprise_action_binding_required")


def validate_query_mapping(
    mapping: CapabilityMapping,
    declaration: CapabilityDeclaration | CapabilityDeclarationV4,
    blueprint: Blueprint,
) -> None:
    """Bound S3 projections only; never silently drop a declared input/output contract."""
    if mapping.operation == "enterprise_query":
        runtime = blueprint.runtime_definition
        if not any(
            q.declaration_id == declaration.id
            for q in (runtime.capability_queries or () if runtime else ())
        ):
            raise PublicationError("enterprise_query_binding_required")
        return
    visible = {
        field.field_id
        for field in blueprint.ui_fields
        if field.visible
        and (mapping.operation != "task" or not field.node_ids or mapping.node_id in field.node_ids)
    }
    if (
        declaration.input_fields
        or (mapping.operation == "instances" and declaration.output_fields)
        or not set(declaration.output_fields) <= visible
    ):
        raise PublicationError("query_field_mapping_required")


class PublicationTest(Definition):
    id: UUID
    candidate_id: UUID
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    state: Literal["passed", "failed"]
    execution_ref: UUID
    actor_id: UUID
    trace_id: UUID
    created_at: datetime
    failure_code: str | None = Field(
        default=None,
        pattern="^[a-z][a-z0-9_]{0,79}$",
        exclude_if=lambda value: value is None,
    )


class QueryInput(Definition):
    target_id: UUID | None = None
    after_id: UUID | None = None
    fields: dict[str, FieldValue] = Field(
        default_factory=dict, max_length=100, exclude_if=lambda value: not value
    )


class EnterpriseField(Definition):
    id: UUID
    label: str = Field(min_length=1, max_length=160)
    value: FieldValue = None


class EnterpriseRow(Definition):
    fields: tuple[EnterpriseField, ...] = Field(max_length=100)


class EnterpriseQueryResult(Definition):
    """One mapped record (`fields`) or a bounded list (`rows`) from an external Query."""

    fields: tuple[EnterpriseField, ...] | None = Field(
        default=None, max_length=100, exclude_if=lambda value: value is None
    )
    rows: tuple[EnterpriseRow, ...] | None = Field(
        default=None, max_length=20, exclude_if=lambda value: value is None
    )
    truncated: bool = False
    invocation_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def one_shape(self) -> Self:
        if (self.fields is None) == (self.rows is None):
            raise ValueError("exactly one of fields or rows is required")
        return self


type QueryResult = InstancePage | InstanceDetail | TaskInteraction


class QueryExecutionEvidence(Definition):
    id: UUID
    candidate_id: UUID
    digest: str = Field(pattern="^[a-f0-9]{64}$")
    actor_id: UUID
    trace_id: UUID
    result: QueryResult | EnterpriseQueryResult
    input: QueryInput | None = Field(default=None, exclude_if=lambda value: value is None)
    created_at: datetime


class TestPublication(Definition):
    id: UUID
    candidate_id: UUID
    test_id: UUID
    enabled: bool = True
    revision: int = Field(default=1, ge=1)
    published_by: UUID
    published_at: datetime


class PublicationEvent(Definition):
    id: UUID
    aggregate_id: UUID
    operation: str
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime


class PublicationRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def candidate(self, identifier: UUID) -> PublicationCandidate: ...
    def find_candidate(self, digest: str) -> PublicationCandidate | None: ...
    def add_candidate(self, candidate: PublicationCandidate, trace_id: UUID) -> None: ...
    def passing_test(self, candidate_id: UUID, digest: str) -> PublicationTest | None: ...
    def find_test(self, identifier: UUID) -> PublicationTest | None: ...
    def record_enterprise_action_test(
        self, test: PublicationTest, invocation_state: str
    ) -> None: ...
    def query_execution(self, identifier: UUID) -> QueryExecutionEvidence: ...
    def record_query_test(
        self, evidence: QueryExecutionEvidence, test: PublicationTest
    ) -> None: ...
    def publications(self) -> tuple[TestPublication, ...]: ...
    def publication_page(
        self, limit: int, offset: int, business_id: UUID | None, version_id: UUID | None
    ) -> tuple[TestPublication, ...]: ...
    def publication(self, identifier: UUID) -> TestPublication: ...
    def disable(self, identifier: UUID, actor_id: UUID, trace_id: UUID) -> TestPublication: ...
    def add_publication(self, publication: TestPublication, trace_id: UUID) -> None: ...
    def events(self, aggregate_id: UUID) -> tuple[PublicationEvent, ...]: ...


class BusinessPublicationService:
    def __init__(
        self,
        repository: PublicationRepository,
        modeling: ModelingService,
        authority: AgentAuthorization,
        *,
        runtime_dependencies: RuntimeDependencyValidator | None = None,
    ) -> None:
        self.repository, self.modeling, self.authority = repository, modeling, authority
        self.runtime_dependencies = runtime_dependencies or RuntimeDependencyValidator(
            modeling.resolver.catalog
        )

    def require_frozen(self, version) -> None:
        # Preserve original inline/legacy eligibility. The approved reference branch
        # always uses frozen trusted reads, not the current author's catalog view.
        qualification = self.modeling.plugin_qualification
        if policy_references(version.blueprint):
            self.runtime_dependencies.require(version, qualification)
        else:
            resolver = self.modeling.resolver
            if self.runtime_dependencies.egress is not None:
                resolver = ResourceResolver(
                    FrozenEgressCatalog(
                        resolver.catalog, self.runtime_dependencies.egress, version.business_id
                    )
                )
            readiness = evaluate(version.blueprint, resolver, qualification)
            if not readiness.test_ready or readiness.evidence_origin != "authoritative":
                raise PublicationError("authoritative_dependencies_required")

    def prepare(
        self, mapping: CapabilityMapping, *, subject: Subject, trace_id: UUID
    ) -> PublicationCandidate:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(
                subject, "business_publication", "test", mapping.business_version_id, trace_id
            )
            version = self.modeling.version(mapping.business_id, mapping.business_version_id)
            self.require_frozen(version)
            declaration = next(
                (c for c in version.blueprint.capabilities if c.id == mapping.capability_id), None
            )
            if isinstance(declaration, CapabilityDeclaration):
                policies = self.runtime_dependencies.policies
                if policies is None:
                    raise PublicationError("resolved_capability_requirement_required")
                requirement = policies.requirement(version, declaration)
            elif isinstance(declaration, CapabilityDeclarationV4):
                requirement = declaration.authorization_requirement
            else:
                raise PublicationError("resolved_capability_requirement_required")
            query = mapping.operation in ("instances", "instance", "task", "enterprise_query")
            if query != (declaration.kind == "Query"):
                raise PublicationError("mapping_kind_mismatch")
            if query:
                validate_query_mapping(mapping, declaration, version.blueprint)
            if mapping.operation == "enterprise_action":
                validate_action_mapping(mapping, declaration, version.blueprint)
            elif not query and requirement.workflow_operation != (
                mapping.task_action or mapping.operation
            ):
                raise PublicationError("mapping_action_mismatch")
            if mapping.node_id:
                runtime = version.blueprint.runtime_definition
                node = (
                    next((t for t in runtime.human_tasks if t.node_id == mapping.node_id), None)
                    if runtime
                    else None
                )
                if node is None or (
                    mapping.task_action
                    and not any(a.action == mapping.task_action for a in node.actions)
                ):
                    raise PublicationError("mapping_task_not_declared")
            digest = snapshot_hash(
                {
                    "mapping": mapping.model_dump(mode="json"),
                    "business_hash": version.integrity_hash,
                    "declaration": declaration.model_dump(mode="json"),
                }
            )
            previous = self.repository.find_candidate(digest)
            if previous:
                return previous
            candidate = PublicationCandidate(
                id=uuid4(),
                mapping=mapping,
                declaration=declaration,
                business_hash=version.integrity_hash,
                digest=digest,
                created_by=subject.id,
                created_at=datetime.now(UTC),
            )
            self.repository.add_candidate(candidate, trace_id)
            return candidate

    def publish(self, candidate_id: UUID, *, subject: Subject, trace_id: UUID) -> TestPublication:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            candidate = self.repository.candidate(candidate_id)
            self.authority.require_platform(
                subject,
                "business_publication",
                "publish",
                candidate.mapping.business_version_id,
                trace_id,
            )
            version = self.modeling.version(
                candidate.mapping.business_id, candidate.mapping.business_version_id
            )
            self.require_frozen(version)
            if version.integrity_hash != candidate.business_hash:
                raise PublicationError("authoritative_dependencies_required")
            if candidate.declaration.kind == "Query":
                validate_query_mapping(candidate.mapping, candidate.declaration, version.blueprint)
            if (
                candidate.declaration.kind == "Action"
                and candidate.mapping.operation == "enterprise_action"
            ):
                validate_action_mapping(candidate.mapping, candidate.declaration, version.blueprint)
            evidence = self.repository.passing_test(candidate.id, candidate.digest)
            if evidence is None:
                raise PublicationError("passing_execution_evidence_required")
            existing = next(
                (p for p in self.repository.publications() if p.candidate_id == candidate.id), None
            )
            if existing:
                return existing
            publication = TestPublication(
                id=uuid4(),
                candidate_id=candidate.id,
                test_id=evidence.id,
                published_by=subject.id,
                published_at=datetime.now(UTC),
            )
            self.repository.add_publication(publication, trace_id)
            return publication

    def resolve_available(self, publication_id: UUID) -> PublicationCandidate:
        """Trusted runtime lookup; callers must independently authorize the Human and action."""
        cache = _RESOLUTIONS.get()
        if cache is not None and (id(self), publication_id) in cache:
            return cache[(id(self), publication_id)]
        with self.repository.transaction():
            publication = self.repository.publication(publication_id)
            if not publication.enabled:
                raise PublicationError("publication_disabled")
            candidate = self.repository.candidate(publication.candidate_id)
            version = self.modeling.version(
                candidate.mapping.business_id, candidate.mapping.business_version_id
            )
            if version.integrity_hash != candidate.business_hash:
                raise PublicationError("authoritative_dependencies_required")
            # Within one resolution scope the same frozen version is dependency-checked once.
            checked = (id(self), "dependencies", version.integrity_hash)
            if cache is None or checked not in cache:
                self.runtime_dependencies.require(version, self.modeling.plugin_qualification)
                if cache is not None:
                    cache[checked] = candidate
            if candidate.declaration.kind == "Query":
                validate_query_mapping(candidate.mapping, candidate.declaration, version.blueprint)
            if cache is not None:
                cache[(id(self), publication_id)] = candidate
            return candidate

    def disable(self, publication_id: UUID, *, subject: Subject, trace_id: UUID) -> TestPublication:
        with self.repository.transaction():
            publication = self.repository.publication(publication_id)
            candidate = self.repository.candidate(publication.candidate_id)
            self.authority.require_platform(
                subject,
                "business_publication",
                "disable",
                candidate.mapping.business_version_id,
                trace_id,
            )
            return self.repository.disable(publication_id, subject.id, trace_id)

    def read_candidate(
        self, candidate_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> PublicationCandidate:
        with self.repository.transaction():
            candidate = self.repository.candidate(candidate_id)
            self.authority.require_platform(
                subject,
                "business_publication",
                "read",
                candidate.mapping.business_version_id,
                trace_id,
            )
            return candidate

    def read(self, publication_id: UUID, *, subject: Subject, trace_id: UUID) -> TestPublication:
        with self.repository.transaction():
            publication = self.repository.publication(publication_id)
            self.read_candidate(publication.candidate_id, subject=subject, trace_id=trace_id)
            return publication
