"""Real PostgreSQL/public authoring with explicitly synthetic external IdP/Workflow ports."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from runtime_fixtures import freeze_human_workflow
from tenant_fixtures import enroll_in_test_tenant
from test_access_http import SyntheticVerifier

from agent_platform_api.agent.composition import PublicationServices, build_publication_services
from agent_platform_api.agent.publication import CapabilityMapping, PublicationCandidate
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint, CapabilityDeclarationV4
from agent_platform_api.business.proposals import Interview, SetCapabilities
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


@dataclass(frozen=True)
class PublicationScenario:
    subject: Subject
    other: Subject
    services: PublicationServices
    candidate: PublicationCandidate
    version: BusinessVersion
    access: PostgresAccessRepository
    role_id: UUID
    companions: tuple[PublicationCandidate, ...] = ()


def publication_scenario(
    dsn: str,
    *,
    operation: str = "instances",
    environment: str = "default",
    scope: DataScope = DataScope.ALL,
    unmapped_input: bool = False,
    collection_fields: bool = False,
    operations: tuple[str, ...] | None = None,
) -> PublicationScenario:
    identities = IdentityService(PostgresIdentityRepository(dsn))
    user, other = identities.create_platform_user(), identities.create_platform_user()
    enroll_in_test_tenant(dsn, user.id, other.id)
    identities.register_identity_provider(
        name="Synthetic publication", issuer="https://http.example.test"
    )
    identities.bind_identity(
        platform_user_id=user.id, issuer="https://http.example.test", subject="reader"
    )
    access = PostgresAccessRepository(dsn)
    access.bootstrap(user.id, environment, trusted_issuer="https://http.example.test")
    # The designated reviewer stays the publishing subject. A second audience member can
    # start, so forbid_self_approval still separates the starter from the assignee.
    old, role_id = freeze_human_workflow(dsn, user.id, user.id)
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    role = roles.get_role(role_id)
    roles.assign_user(role_id, user.id)
    if operations is not None:
        roles.assign_user(role_id, other.id)
    modeling = ModelingService(
        PostgresBusinessRepository(dsn), catalog=PostgresModelingResourceCatalog(dsn)
    )
    draft = modeling.get(old.business_id)
    hidden_field = uuid4()
    draft = modeling.save(
        draft.id,
        draft.revision,
        Blueprint.model_validate(
            {
                **draft.blueprint.model_dump(mode="json"),
                "schema_version": "4",
                "fields": [
                    *(field.model_dump(mode="json") for field in draft.blueprint.fields),
                    {
                        "id": str(hidden_field),
                        "name": "Not exported by this capability",
                        "field_type": "text",
                        "source": {"kind": "PlatformOwned"},
                    },
                ],
                "ui_fields": [
                    *(field.model_dump(mode="json") for field in draft.blueprint.ui_fields),
                    {"field_id": str(hidden_field), "label": "Not exported"},
                ],
            }
        ),
        actor_id=user.id,
        trace_id=uuid4(),
    )
    selected = (operation,) if operations is None else operations
    names = {
        "instances": "Portal query",
        "start": "Start workflow",
        "task_action": "Complete review",
    }
    caps = []
    for item in selected:
        action = item in ("start", "task_action")
        generic = "Generic action" if action else "Generic query"
        caps.append(
            CapabilityDeclarationV4.model_validate(
                {
                    "id": str(uuid4()),
                    "version": "1",
                    "name": names[item] if operations is not None else generic,
                    "kind": "Action" if action else "Query",
                    "semantics": "Execute one exact-version command"
                    if action
                    else "Read exact-version platform facts",
                    "side_effects": "Changes workflow or task state" if action else "None",
                    "intent": "async" if action else "sync",
                    "input_fields": [str(draft.blueprint.fields[0].id)]
                    if unmapped_input or action
                    else [],
                    "output_fields": [str(draft.blueprint.fields[0].id)]
                    if (not action and item != "instances") or collection_fields
                    else [],
                    "authorization_requirement": {
                        "resource_type": "business_capability",
                        "action": "action" if action else "query",
                        **(
                            {"workflow_operation": "start" if item == "start" else "complete"}
                            if action
                            else {}
                        ),
                        "scope": scope.value,
                        "any_of_roles": [
                            {"resource_id": str(role_id), "version": role.updated_at.isoformat()}
                        ],
                    },
                }
            )
        )
    proposal = modeling.propose(
        draft.id,
        draft.revision,
        Interview(
            statement="Propose exact query", operations=(SetCapabilities(value=tuple(caps)),)
        ),
        actor_id=user.id,
        trace_id=uuid4(),
    )
    draft = modeling.confirm(
        draft.id, proposal.id, draft.revision, actor_id=user.id, trace_id=uuid4()
    )
    version = modeling.freeze(draft.id, draft.revision, actor_id=user.id, trace_id=uuid4())
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    publisher = platform_roles.create_role(code="publisher", name="Explicit publisher")
    platform_roles.assign_user(publisher.id, user.id)
    for domain, identifier, actions in (
        (
            PermissionDomain.PLATFORM,
            publisher.id,
            [("business_publication", action) for action in ("read", "test", "publish", "disable")]
            + [("workflow_deployment", "deploy")],
        ),
        (
            PermissionDomain.BUSINESS,
            role_id,
            [
                *(
                    [("business_capability", "action")]
                    if any(item in ("start", "task_action") for item in selected)
                    else []
                ),
                *(
                    [("business_capability", "query")]
                    if any(item not in ("start", "task_action") for item in selected)
                    else []
                ),
                ("business_resource", "execute"),
                ("business_resource", "read"),
                ("human_task", "read"),
                ("human_task", "complete"),
            ],
        ),
    ):
        access.replace_role_policies(
            domain,
            identifier,
            tuple(
                PermissionPolicy(
                    uuid4(),
                    identifier,
                    domain,
                    action,
                    resource,
                    DecisionEffect.ALLOW,
                    environment="TEST",
                    business_id=version.business_id
                    if domain is PermissionDomain.BUSINESS
                    else None,
                    business_version_id=version.id if domain is PermissionDomain.BUSINESS else None,
                )
                for resource, action in actions
            ),
            expected_version=access.policy_snapshot().version,
            actor_id=user.id,
        )
    app = AccessApplication(
        access,
        PostgresPrincipalDirectory(dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    services = build_publication_services(dsn, modeling, app)
    subject = Subject(user.id, SubjectKind.HUMAN)
    candidates = tuple(
        services.publications.prepare(
            CapabilityMapping.model_validate(
                {
                    "business_id": str(version.business_id),
                    "business_version_id": str(version.id),
                    "capability_id": str(cap.id),
                    "operation": item,
                    **({"node_id": "review"} if item in ("task", "task_action") else {}),
                    **({"task_action": "complete"} if item == "task_action" else {}),
                }
            ),
            subject=subject,
            trace_id=uuid4(),
        )
        for cap, item in zip(caps, selected, strict=True)
    )
    return PublicationScenario(
        subject,
        Subject(other.id, SubjectKind.HUMAN),
        services,
        candidates[0],
        version,
        access,
        role_id,
        candidates[1:],
    )
