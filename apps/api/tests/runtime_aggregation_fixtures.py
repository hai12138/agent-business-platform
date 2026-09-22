"""Synthetic aggregation scenarios authored through public platform boundaries."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

from runtime_fixtures import freeze_human_workflow

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import TaskActionName
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.domain import CommandReceipt, FieldValue
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_service import HumanTaskService
from agent_platform_api.runtime.tasks import TaskActionRequest


@dataclass(frozen=True)
class AggregationScenario:
    applicant: UUID
    humans: tuple[UUID, ...]
    version: BusinessVersion
    actions: TaskActionService
    runtime: RuntimeService
    authorization: RuntimeAuthorization

    def submit(
        self,
        task_id: UUID,
        actor: UUID,
        action: TaskActionName = "complete",
        target: UUID | None = None,
        *,
        revision: int | None = None,
        fields: dict[str, FieldValue] | None = None,
    ) -> CommandReceipt:
        task = self.actions.human.tasks.task(task_id)
        return self.actions.submit(
            task_id,
            TaskActionRequest(
                action=action,
                expected_revision=task.revision if revision is None else revision,
                target_user_id=target,
                idempotency_key=str(uuid4()),
                confirmed=True,
                comment="Explicit synthetic outcome" if action in ("reject", "return") else "",
                fields=fields or {},
            ),
            subject=Subject(actor, SubjectKind.HUMAN),
            trace_id=uuid4(),
        )


def aggregation_scenario(
    dsn: str,
    mode: str,
    placement: str | None = None,
    *,
    configure_extra: Callable[[dict[str, Any], UUID], None] | None = None,
) -> AggregationScenario:
    identities = IdentityService(PostgresIdentityRepository(dsn))
    applicant = identities.create_platform_user().id
    humans = tuple(identities.create_platform_user().id for _ in range(3))

    def configure(data: dict[str, Any], role: UUID) -> None:
        node = data["runtime_definition"]["human_tasks"][0]
        multiple = mode in ("multi_person", "any_one")
        actor = "participant" if multiple else "assignee"
        node["assignment"] = {
            "mode": mode,
            "user_ids": [str(h) for h in (humans[:2] if multiple else humans[:1])],
        }
        node["actions"] = [
            {
                "action": action,
                "actor": actor,
                "outcome": outcome,
                "additional_actors": [] if multiple else ["participant"],
            }
            for action, outcome in (("complete", "accepted"), ("reject", "rejected"))
        ]
        if placement is not None:
            node["actions"].append(
                {
                    "action": "add_participant",
                    "actor": actor,
                    "target_scope": {"role_ids": [str(role)]},
                    "placement": placement,
                }
            )

        if configure_extra is not None:
            configure_extra(data, role)

    version, reviewer = freeze_human_workflow(dsn, applicant, humans[0], configure=configure)
    issuer = "https://aggregation.example.test"
    identities.register_identity_provider(name="Synthetic", issuer=issuer)
    identities.bind_identity(platform_user_id=applicant, issuer=issuer, subject="admin")
    access = PostgresAccessRepository(dsn)
    access.bootstrap(applicant, trusted_issuer=issuer)
    roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    for human in humans:
        roles.assign_user(reviewer, human)
    assert version.blueprint.runtime_definition is not None
    if any(t.assignment.applicant for t in version.blueprint.runtime_definition.human_tasks):
        roles.assign_user(reviewer, applicant)
    starter = roles.create_role(code="starter", name="Synthetic starter")
    roles.assign_user(starter.id, applicant)
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    deployer = platform_roles.create_role(code="deployer", name="Synthetic TEST deployer")
    platform_roles.assign_user(deployer.id, applicant)
    for domain, role_id, resource, actions in (
        (
            PermissionDomain.BUSINESS,
            reviewer,
            "human_task",
            (
                "complete",
                "reject",
                "add_participant",
                "claim",
                "transfer",
                "delegate",
                "approve",
                "return",
                "submit",
            ),
        ),
        (PermissionDomain.BUSINESS, starter.id, "business_resource", ("execute",)),
        (PermissionDomain.PLATFORM, deployer.id, "workflow_deployment", ("deploy",)),
    ):
        access.replace_role_policies(
            domain,
            role_id,
            tuple(
                PermissionPolicy(
                    uuid4(),
                    role_id,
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
                for action in actions
            ),
            expected_version=access.policy_state()[0],
            actor_id=applicant,
        )
    repository, versions = PostgresRuntimeRepository(dsn), PostgresBusinessRepository(dsn)
    authorization = RuntimeAuthorization(
        access,
        PostgresPrincipalDirectory(dsn),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    human_service = HumanTaskService(
        PostgresTaskRepository(dsn),
        repository,
        versions,
        PostgresRuntimePeople(dsn),
        authorization,
    )
    return AggregationScenario(
        applicant,
        humans,
        version,
        TaskActionService(human_service, PostgresTaskCommandRepository(dsn)),
        RuntimeService(repository, versions),
        authorization,
    )
