from dataclasses import dataclass

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.action_intent_repository import PostgresActionIntentRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.publication_repository import PostgresPublicationRepository
from agent_platform_api.persistence.runtime_people import PostgresRuntimePeople
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.persistence.task_command_repository import PostgresTaskCommandRepository
from agent_platform_api.persistence.task_repository import PostgresTaskRepository
from agent_platform_api.runtime.authorization import RuntimeAuthorization
from agent_platform_api.runtime.queries import RuntimeQueries
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.task_service import HumanTaskService

from .authorization import AgentAuthorization, BusinessCapabilityAuthorization
from .capability_actions import BusinessCapabilityActions
from .publication import BusinessPublicationService
from .testing import BusinessCapabilityTesting


@dataclass(frozen=True)
class PublicationServices:
    publications: BusinessPublicationService
    testing: BusinessCapabilityTesting
    actions: BusinessCapabilityActions


def build_publication_services(
    dsn: str,
    modeling: ModelingService,
    access: AccessApplication,
) -> PublicationServices:
    """Construction does not migrate, grant, test or publish anything."""
    publications = BusinessPublicationService(
        PostgresPublicationRepository(dsn),
        modeling,
        AgentAuthorization(access.repository, access.directory, access.authorization),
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
        )
    )
    return PublicationServices(
        publications,
        BusinessCapabilityTesting(
            publications,
            queries,
            BusinessCapabilityAuthorization(
                access.repository, access.directory, access.authorization
            ),
        ),
        BusinessCapabilityActions(
            PostgresActionIntentRepository(dsn),
            publications,
            queries.actions,
            BusinessCapabilityAuthorization(
                access.repository, access.directory, access.authorization
            ),
        ),
    )
