from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import Field, ValidationError

from agent_platform_api.tenancy_references import Guard

from .domain import (
    Blueprint,
    Business,
    CapabilityDeclarationV4,
    Definition,
    ModelingEvent,
    ResourceBinding,
    ResourceKind,
    ResourceReference,
    Revision,
)
from .errors import ModelingError, RevisionConflict
from .executable import DeploymentNotReady, draft_problem, require_executable
from .normalization import next_artifact_revision, normalize_interview
from .plugin_qualification import PluginQualificationPort
from .policy_authoring import BusinessPolicyAuthoring
from .problems import ModelingProblem, validation_problems
from .proposals import DeterministicProposalProvider, Interview, Proposal, ProposalProvider, diff
from .readiness import (
    DataQaFacts,
    DependencyImpact,
    Readiness,
    evaluate,
    evaluate_data_qa,
    references,
)
from .repository import BusinessRepository
from .resources import ResourceCatalog, ResourceResolver, UnavailableResourceCatalog
from .tenant_references import check_blueprint
from .version import BusinessVersion, snapshot_hash


class ExecutableCheck(Definition):
    business_id: UUID
    revision: int = Field(ge=1)
    executable: bool = False
    problem: str | None = None


class ModelingService:
    """Accepted modeling facts; proposal providers cannot access the persistence port."""

    def __init__(
        self,
        repository: BusinessRepository,
        provider: ProposalProvider | None = None,
        *,
        catalog: ResourceCatalog | None = None,
        plugin_qualification: PluginQualificationPort | None = None,
        policy_authoring: BusinessPolicyAuthoring | None = None,
        references: Guard | None = None,
        on_frozen: Callable[[UUID, UUID, UUID], None] | None = None,
        data_qa_facts: DataQaFacts | None = None,
    ) -> None:
        self.data_qa_facts = data_qa_facts
        self.references = references
        self.on_frozen = on_frozen
        self.policy_authoring = policy_authoring
        if policy_authoring is not None:
            policy_authoring.require_same_store(repository)
        self.repository = repository
        self.plugin_qualification = plugin_qualification
        self.provider = provider or DeterministicProposalProvider()
        self.resolver = ResourceResolver(catalog or UnavailableResourceCatalog())

    def create(self, blueprint: Blueprint, *, actor_id: UUID, trace_id: UUID) -> Business:
        if self.policy_authoring is not None:
            self.policy_authoring.direct(None, blueprint)
        if blueprint.plugin_runtime and blueprint.plugin_runtime.bindings:
            raise ModelingError("plugin_runtime_needs_confirmation")
        if any(isinstance(c, CapabilityDeclarationV4) for c in blueprint.capabilities):
            raise ModelingError("authorization_requirement_needs_confirmation")
        if blueprint.requirements or blueprint.bindings:
            raise ModelingError("requirements_must_be_generated")
        return self.repository.create(blueprint, actor_id, trace_id)

    def get(self, business_id: UUID) -> Business:
        return self.repository.get(business_id)

    def list_businesses(
        self, limit: int = 100, offset: int = 0, kind: str = "process"
    ) -> tuple[Business, ...]:
        if not 1 <= limit <= 100 or offset < 0:
            raise ModelingError("invalid_page")
        return self.repository.list_businesses(limit, offset, kind)

    def impact(self, kind: ResourceKind, resource_id: UUID) -> tuple[DependencyImpact, ...]:
        return self.repository.impact(kind, resource_id)

    def history(self, business_id: UUID) -> tuple[Revision, ...]:
        return self.repository.history(business_id)

    def events(self, business_id: UUID) -> tuple[ModelingEvent, ...]:
        return self.repository.events(business_id)

    def readiness(self, business_id: UUID) -> Readiness:
        with self.repository.transaction():
            return self._readiness(self.get(business_id).blueprint)

    def _readiness(self, blueprint: Blueprint) -> Readiness:
        if blueprint.kind == "data_qa":
            return evaluate_data_qa(blueprint, self.data_qa_facts)
        if self.policy_authoring is not None:
            return self.policy_authoring.readiness(
                blueprint, self.resolver, self.plugin_qualification
            )
        return evaluate(blueprint, self.resolver, self.plugin_qualification)

    def executable_check(self, business_id: UUID) -> "ExecutableCheck":
        """Deploy-time TEST rules on the current Draft; no deployment or version row."""
        with self.repository.transaction():
            business = self.get(business_id)
            if business.blueprint.kind == "data_qa":
                return ExecutableCheck(
                    business_id=business_id,
                    revision=business.revision,
                    problem="data_qa_has_no_deployment",
                )
            try:
                require_executable(business.blueprint, self.plugin_qualification)
            except DeploymentNotReady as error:
                return ExecutableCheck(
                    business_id=business_id, revision=business.revision, problem=str(error)
                )
            return ExecutableCheck(
                business_id=business_id, revision=business.revision, executable=True
            )

    def freeze(
        self,
        business_id: UUID,
        expected: int,
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> BusinessVersion:
        with self.repository.transaction():
            current = self.get(business_id)
            if current.revision != expected:
                raise RevisionConflict(expected, current.revision)
            self._require_tenant(business_id, current.blueprint)
            readiness = self._readiness(current.blueprint)
            if not readiness.test_ready:
                raise ModelingError("test_ready_required")
            existing = next(
                (v for v in self.repository.versions(business_id) if v.revision == expected),
                None,
            )
            if existing is not None:
                return existing
            version = BusinessVersion(
                id=uuid4(),
                business_id=business_id,
                revision=expected,
                blueprint=current.blueprint,
                dependencies=(
                    self.policy_authoring.dependencies(current.blueprint)
                    if self.policy_authoring is not None
                    and current.blueprint.schema_version in ("4", "5")
                    else references(current.blueprint)
                ),
                readiness=readiness,
                actor_id=actor_id,
                trace_id=trace_id,
                frozen_at=datetime.now(UTC),
                integrity_hash="",
            )
            version = version.model_copy(
                update={
                    "integrity_hash": snapshot_hash(version.model_dump(mode="json")),
                }
            )
            self.repository.store_version(version)
            if self.on_frozen is not None:
                self.on_frozen(business_id, version.id, actor_id)
            return version

    def version(self, business_id: UUID, version_id: UUID) -> BusinessVersion:
        return self.repository.version(business_id, version_id)

    def versions(self, business_id: UUID) -> tuple[BusinessVersion, ...]:
        return self.repository.versions(business_id)

    def propose(
        self,
        business_id: UUID,
        expected: int,
        interview: Interview,
        *,
        actor_id: UUID,
        trace_id: UUID,
        normalize: bool = False,
    ) -> Proposal:
        """`normalize` is the Analyst-only A3 rewrite; direct proposals keep strict revisions."""
        with self.repository.transaction():
            current = self.get(business_id)
            if current.revision != expected:
                raise RevisionConflict(expected, current.revision)
            try:
                # Retain the source Interview for the provider receipt guard. Only the
                # candidate computation consumes the deterministic Analyst rewrites.
                candidate_input = (
                    normalize_interview(interview, current.blueprint, self._role_name)
                    if normalize
                    else interview
                )
                candidate = self.provider.propose(current.blueprint, candidate_input)
                candidate = Blueprint.model_validate(candidate.model_dump())
            except ValidationError as error:
                raise ModelingError(
                    "invalid_proposal", problems=validation_problems(error)
                ) from error
            if normalize:
                candidate = next_artifact_revision(
                    candidate, tuple(r.blueprint for r in self.history(business_id))
                )
            if self.policy_authoring is not None:
                self.policy_authoring.proposal(current.blueprint, candidate, interview)
            self._validate_artifact_revision(business_id, candidate)
            if any(binding not in current.blueprint.bindings for binding in candidate.bindings):
                raise ModelingError("proposal_cannot_confirm_binding")
            problem = draft_problem(candidate)
            if problem is not None:
                raise ModelingError(
                    "proposal_not_executable",
                    problems=(
                        ModelingProblem(path="workflow", type="not_executable", message=problem),
                    ),
                )
            proposal = Proposal(
                id=uuid4(),
                business_id=business_id,
                base_revision=expected,
                interview=interview,
                proposed=candidate,
                diff=diff(current.blueprint, candidate),
                actor_id=actor_id,
                created_at=datetime.now(UTC),
                trace_id=trace_id,
            )
            if not proposal.diff:
                raise ModelingError("proposal_has_no_changes")
            self.repository.store_proposal(proposal)
            return proposal

    def get_proposal(self, business_id: UUID, proposal_id: UUID) -> Proposal:
        return self.repository.get_proposal(business_id, proposal_id)

    def proposals(self, business_id: UUID) -> tuple[Proposal, ...]:
        return self.repository.proposals(business_id)

    def reject(
        self, business_id: UUID, proposal_id: UUID, *, actor_id: UUID, trace_id: UUID
    ) -> Proposal:
        with self.repository.transaction():
            proposal = self.get_proposal(business_id, proposal_id)
            if proposal.status != "pending":
                raise ModelingError("proposal_closed")
            self.repository.reject_proposal(business_id, proposal_id, actor_id, trace_id)
            return self.get_proposal(business_id, proposal_id)

    def confirm(
        self,
        business_id: UUID,
        proposal_id: UUID,
        expected: int,
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Business:
        with self.repository.transaction():
            proposal = self.get_proposal(business_id, proposal_id)
            if proposal.status != "pending":
                raise ModelingError("proposal_closed")
            if expected != proposal.base_revision:
                raise RevisionConflict(expected, proposal.base_revision)
            if self.policy_authoring is not None:
                self.policy_authoring.proposal(
                    self.get(business_id).blueprint, proposal.proposed, proposal.interview
                )
            for capability in proposal.proposed.capabilities:
                if isinstance(capability, CapabilityDeclarationV4):
                    for role in capability.authorization_requirement.any_of_roles:
                        resolved = self.resolver.confirm(
                            ResourceKind.ROLE, role.resource_id, role.version
                        ).resource
                        if resolved is None or resolved.kind != ResourceKind.ROLE:
                            raise ModelingError("authorization_role_missing_dependency")
            self._require_tenant(business_id, proposal.proposed)
            confirmed = proposal.proposed.model_dump()
            confirmed["requirements"] = [
                {**r.model_dump(), "confirmed": True} for r in proposal.proposed.requirements
            ]
            result = self.repository.save(
                business_id,
                expected,
                Blueprint.model_validate(confirmed),
                actor_id,
                trace_id,
                "proposal.confirmed",
            )
            self.repository.confirm_proposal(business_id, proposal_id)
            return result

    def _require_tenant(self, business_id: UUID, blueprint: Blueprint) -> None:
        if self.references is not None:
            check_blueprint(
                self.references, self.repository.business_tenant(business_id), blueprint
            )

    def save(
        self,
        business_id: UUID,
        expected: int,
        blueprint: Blueprint,
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Business:
        with self.repository.transaction():
            current = self.get(business_id)
            self._require_tenant(business_id, blueprint)
            if self.policy_authoring is not None:
                self.policy_authoring.direct(current.blueprint, blueprint)
            if blueprint.plugin_runtime != current.blueprint.plugin_runtime or (
                (blueprint.schema_version == "5" or current.blueprint.schema_version == "5")
                and blueprint.schema_version != current.blueprint.schema_version
            ):
                raise ModelingError("plugin_runtime_needs_confirmation")
            if (
                blueprint.requirements != current.blueprint.requirements
                or blueprint.bindings != current.blueprint.bindings
            ):
                raise ModelingError("requirements_must_be_generated")
            old_requirements = {
                c.id: c.authorization_requirement
                for c in current.blueprint.capabilities
                if isinstance(c, CapabilityDeclarationV4)
            }
            new_requirements = {
                c.id: c.authorization_requirement
                for c in blueprint.capabilities
                if isinstance(c, CapabilityDeclarationV4)
            }
            if old_requirements != new_requirements:
                raise ModelingError("authorization_requirement_needs_confirmation")
            if expected != current.revision:
                raise RevisionConflict(expected, current.revision)
            if blueprint == current.blueprint:
                return current
            self._validate_artifact_revision(business_id, blueprint)
            return self.repository.save(business_id, expected, blueprint, actor_id, trace_id)

    def _role_name(self, role_id: UUID) -> str | None:
        resource = self.resolver.existing(ResourceKind.ROLE, role_id).resource
        return resource.name if resource is not None else None

    def _validate_artifact_revision(self, business_id: UUID, blueprint: Blueprint) -> None:
        workflow = blueprint.workflow
        if workflow is None:
            return
        for revision in self.history(business_id):
            previous = revision.blueprint.workflow
            if previous and (previous.id, previous.revision) == (workflow.id, workflow.revision):
                if (
                    previous != workflow
                    or revision.blueprint.runtime_definition != blueprint.runtime_definition
                ):
                    raise ModelingError("workflow_revision_reused")

    def bind(
        self,
        business_id: UUID,
        expected: int,
        requirement_id: UUID,
        resource_id: UUID,
        version: str,
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> Business:
        with self.repository.transaction():
            current = self.get(business_id)
            if current.revision != expected:
                raise RevisionConflict(expected, current.revision)
            requirement = next(
                (r for r in current.blueprint.requirements if r.id == requirement_id),
                None,
            )
            if requirement is None or not requirement.confirmed:
                raise ModelingError("requirement_needs_confirmation")
            resolver = (
                self.policy_authoring.resolver
                if self.policy_authoring is not None and requirement.kind == ResourceKind.POLICY
                else self.resolver
            )
            result = resolver.confirm(requirement.kind, resource_id, version)
            if result.resource is None:
                raise ModelingError("missing_dependency")
            binding = ResourceBinding(
                requirement_id=requirement_id,
                reference=ResourceReference(resource_id=resource_id, version=version),
                confirmed_by=actor_id,
                confirmed_at=datetime.now(UTC),
            )
            payload = current.blueprint.model_dump()
            payload["bindings"] = [
                b.model_dump()
                for b in current.blueprint.bindings
                if b.requirement_id != requirement_id
            ] + [binding.model_dump()]
            bound = Blueprint.model_validate(payload)
            self._require_tenant(business_id, bound)
            return self.repository.save(
                business_id,
                expected,
                bound,
                actor_id,
                trace_id,
                "resource.bound",
            )
