from dataclasses import dataclass

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.capability.modeling_catalog import EnterpriseResourceCatalog
from agent_platform_api.capability.runtime_projection import WorkflowIntegrationStatus
from agent_platform_api.persistence.action_evidence_repository import (
    PostgresActionEvidenceRepository,
)
from agent_platform_api.persistence.action_intent_repository import PostgresActionIntentRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.capability_workflow_repository import (
    PostgresCapabilityWorkflowRepository,
)
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.invocation_repository import PostgresInvocationRepository
from agent_platform_api.persistence.plugin_repository import PostgresPluginRepository
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository
from agent_platform_api.persistence.reference_tenants import PostgresReferenceTenants
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_service import HumanTaskService
from agent_platform_api.tenancy_references import Guard

from .action_evidence import BusinessCapabilityActionTesting
from .authorization import AgentAuthorization, BusinessCapabilityAuthorization
from .capability_actions import BusinessCapabilityActions
from .publication import BusinessPublicationService
from .runtime_dependencies import PublishedResources, RuntimeDependencyValidator
from .testing import BusinessCapabilityTesting


@dataclass(frozen=True)
class PublicationServices:
    publications: BusinessPublicationService
    testing: BusinessCapabilityTesting
    actions: BusinessCapabilityActions
    action_testing: BusinessCapabilityActionTesting


def build_publication_services(
    dsn: str,
    modeling: ModelingService,
    access: AccessApplication,
    *,
    runtime_dependencies: RuntimeDependencyValidator | None = None,
) -> PublicationServices:
    """Construction does not migrate, grant, test or publish anything."""
    catalog = modeling.resolver.catalog
    policies = modeling.policy_authoring.policies if modeling.policy_authoring else None
    runtime_dependencies = runtime_dependencies or (
        RuntimeDependencyValidator(
            catalog.base,
            registry=catalog.registry,
            tests=catalog.tests,
            providers=catalog.providers,
        )
        if isinstance(catalog, EnterpriseResourceCatalog)
        else RuntimeDependencyValidator(catalog)
    )
    runtime_dependencies.policies = policies
    if runtime_dependencies.references is None:
        runtime_dependencies.references = Guard(PostgresReferenceTenants(dsn))
    if runtime_dependencies.egress is None:
        runtime_dependencies.egress = PostgresEgressRepository(dsn)
    if runtime_dependencies.published is None:
        runtime_dependencies.published = PublishedResources(
            PostgresPluginRepository(dsn), PostgresChannelRepository(dsn)
        )
    publications = BusinessPublicationService(
        PostgresPublicationRepository(dsn),
        modeling,
        AgentAuthorization(access.repository, access.directory, access.authorization),
        runtime_dependencies=runtime_dependencies,
    )
    queries = RuntimeQueries(
        TaskActionService(
            HumanTaskService(
                PostgresTaskRepository(dsn),
                PostgresRuntimeRepository(dsn),
                PostgresBusinessRepository(dsn),
                PostgresRuntimePeople(dsn),
                RuntimeAuthorization(access.repository, access.directory, access.authorization),
            ),
            PostgresTaskCommandRepository(dsn),
        ),
        integration_status=WorkflowIntegrationStatus(
            PostgresCapabilityWorkflowRepository(dsn), PostgresInvocationRepository(dsn)
        )
        if isinstance(catalog, EnterpriseResourceCatalog)
        else None,
    )
    actions = BusinessCapabilityActions(
        PostgresActionIntentRepository(dsn),
        publications,
        queries.actions,
        BusinessCapabilityAuthorization(
            access.repository, access.directory, access.authorization, policies
        ),
    )
    return PublicationServices(
        publications,
        BusinessCapabilityTesting(
            publications,
            queries,
            BusinessCapabilityAuthorization(
                access.repository, access.directory, access.authorization, policies
            ),
        ),
        actions,
        BusinessCapabilityActionTesting(actions, PostgresActionEvidenceRepository(dsn)),
    )
