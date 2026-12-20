import logging
import os
from typing import Any, Literal, TypedDict
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .account_labels.api import router as account_label_router
from .account_labels.configuration import build_account_reader
from .account_labels.service import AccountLabels
from .accounts.api import router as accounts_router
from .accounts.configuration import build_identity_admin
from .accounts.keycloak_admin import KeycloakUserAdmin
from .accounts.service import AccountService
from .accounts.types import AccountTypes
from .agent.action_api import router as conversation_action_router
from .agent.api import agent_error
from .agent.api import catalog_router as agent_catalog_router
from .agent.api import router as agent_router
from .agent.assembly import AgentAssemblyService
from .agent.attachment_bridge import AgentAttachments
from .agent.composition import build_publication_services
from .agent.conversation import ConversationService
from .agent.conversation_api import router as conversation_router
from .agent.entry import AgentEntryService, AgentRuntimeAdministration
from .agent.entry_api import router as agent_entry_router
from .agent.errors import AgentError, PublicationError
from .agent.invocation_api import router as agent_invocation_router
from .agent.knowledge import ConfiguredAgentKnowledge, LocalAgentKnowledge
from .agent.model_policy import AgentTestModelPolicies
from .agent.operations_api import router as conversation_operations_router
from .agent.publication_api import publication_error
from .agent.publication_api import router as publication_router
from .agent.runtime_administration_api import (
    router as agent_runtime_administration_router,
)
from .agent.runtime_composition import AgentRuntimeServices, build_agent_runtime_services
from .agent.runtime_dependencies import RuntimeDependencyValidator
from .agent.runtime_interaction_api import router as conversation_interaction_router
from .agent.session_time import validate_platform_timezone
from .agent.turn import ConversationTurns
from .agent.turn_api import router as conversation_turn_router
from .agent.turn_api import stream_router as turn_stream_router
from .analyst.api import router as analyst_router
from .analyst.application import AnalystApplication
from .analytics.api import router as analytics_router
from .analytics.composition import install_process_analytics
from .analytics.model_api import router as analytics_model_router
from .authorization.api import router as access_router
from .authorization.application import AccessApplication
from .authorization.configuration import (
    build_access_application_from_environment,
    build_development_access_application_from_environment,
    read_bootstrap_configuration_from_environment,
)
from .authorization.default_admin import DefaultAdminInitializer
from .authorization.development import PlatformAccessMode
from .authorization.errors import CrossTenantReferenceError, TenantSelectionRequiredError
from .authorization.http import AccessMiddleware
from .authorization.machine import MachineAdministration
from .authorization.machine_api import router as machine_router
from .browser import site_key
from .browser.accounts_api import router as browser_accounts_router
from .browser.api import router as browser_router
from .browser.grants import TaskGrants
from .browser.grants_api import router as browser_grants_router
from .browser.ledger import PostgresBrowserLedger
from .browser.pending import PendingActions
from .browser.site_accounts import SiteAccountStore
from .browser.takeover import Takeovers
from .browser.takeover_api import router as browser_takeover_router
from .business.api import modeling_error
from .business.api import router as modeling_router
from .business.application import ModelingApplication
from .business.data_access_api import router as data_access_router
from .business.errors import ModelingError
from .business.policy_api import router as business_policy_read_router
from .business.policy_application import BusinessPolicyApplication
from .business.policy_reads import BusinessPolicyReads
from .business.policy_write_api import router as business_policy_write_router
from .business.service import ModelingService
from .capability.api import router as capability_router
from .capability.composition import build_capability_services
from .capability.discovery import CapabilityDiscovery
from .capability.egress_api import router as egress_router
from .capability.egress_modeling_catalog import EgressModelingResourceCatalog
from .capability.errors import CapabilityError
from .capability.runtime_api import router as capability_runtime_router
from .capability.service import CapabilityRegistry
from .channels.wechat_clawbot.api import router as wechat_clawbot_router
from .channels.wechat_clawbot.wiring import install_wechat_clawbot
from .content.admission import KnowledgeProfiles
from .content.api import content_error
from .content.api import router as content_router
from .content.attachment_api import router as attachment_router
from .content.autopilot_api import router as knowledge_autopilot_router
from .content.configuration import LocalKnowledgeConfiguration
from .content.configuration_api import router as content_configuration_router
from .content.configuration_service import build_configured_generation_service
from .content.configured_processing import ConfiguredProcessingService
from .content.document_deletion_api import router as knowledge_document_deletion_router
from .content.domain import ContentError, ContentSettings
from .content.execution_api import router as knowledge_execution_router
from .content.instance_attachment_api import router as instance_attachment_router
from .content.live_http import router as content_live_router
from .content.live_runtime import (
    ContentLiveRuntimeConfiguration,
    install_content_live_runtime,
)
from .content.processing import ProcessingConflict
from .content.processing_api import processing_error
from .content.processing_api import router as content_processing_router
from .content.processing_service import ContentProcessingService
from .content.published_knowledge import PlatformPublishedKnowledge
from .content.reference_resolution import KnowledgeReferenceResolver
from .content.service import ContentService
from .data_spaces.api import data_space_error
from .data_spaces.api import router as data_spaces_router
from .data_spaces.domain import DataSpaceError
from .data_spaces.store import DataSpaceStore
from .dataqa.api import qa_error
from .dataqa.api import router as dataqa_router
from .dataqa.engine import QaError
from .datasets.api import dataset_error
from .datasets.api import router as dataset_router
from .datasets.domain import DatasetError
from .datasets.repository import PostgresDatasetRepository
from .datasets.sync_repository import PostgresSyncRepository
from .identity.api import router as identity_router
from .identity.errors import (
    IdentityConflictError,
    IdentityNotFoundError,
    PrincipalDisabledError,
)
from .identity.service import IdentityService
from .integrations.api import capability_error
from .integrations.api import credential_router as integration_credential_router
from .integrations.api import router as integration_router
from .integrations.registry import IntegrationRegistry
from .integrations.settings import read_integration_settings
from .model_approvals.api import approval_error
from .model_approvals.api import router as model_approval_router
from .model_approvals.domain import ApprovalError
from .model_approvals.service import ModelApprovalService
from .model_credentials.api import router as model_credential_router
from .model_credentials.composition import build_model_credentials
from .model_credentials.service import ModelCredentialService
from .model_governance.api import metadata_error
from .model_governance.api import router as model_governance_router
from .model_governance.direct_model import DirectModelPolicies
from .model_governance.domain import MetadataError
from .model_governance.modeling_catalog import ModelModelingResourceCatalog
from .model_governance.service import ModelGovernanceService
from .notification_channels.api import channel_error
from .notification_channels.api import router as channel_router
from .notification_channels.domain import ChannelError
from .notification_channels.modeling_catalog import ChannelModelingResourceCatalog
from .notification_channels.service import ChannelService
from .operations.api import router as operations_router
from .operations.repository import OperationsRepository
from .organization.api import router as organization_router
from .organization.errors import (
    OrganizationConflictError,
    OrganizationNotFoundError,
)
from .organization.service import OrganizationService
from .persistence.access_machine import PostgresMachineDirectory
from .persistence.account_label_repository import PostgresAccountLabelRepository
from .persistence.agent_entry_repository import PostgresAgentEntryRepository
from .persistence.agent_repository import PostgresAgentRepository
from .persistence.analyst_repository import PostgresAnalystRepository
from .persistence.business_repository import PostgresBusinessRepository
from .persistence.business_resources import PostgresModelingResourceCatalog
from .persistence.capability_repository import PostgresCapabilityRepository
from .persistence.channel_repository import PostgresChannelRepository
from .persistence.connection import platform_connection
from .persistence.content_admission_repository import PostgresConfiguredProcessingRepository
from .persistence.content_processing_repository import PostgresProcessingRepository
from .persistence.content_repository import PostgresContentRepository
from .persistence.conversation_repository import PostgresConversationRepository
from .persistence.discovery_repository import PostgresDiscoveryRepository
from .persistence.egress_repository import PostgresEgressRepository
from .persistence.identity_repository import PostgresIdentityRepository
from .persistence.installation_admin import InstallationAdminRepository
from .persistence.integration_repository import PostgresIntegrationRepository
from .persistence.model_approval_repository import PostgresModelApprovalRepository
from .persistence.model_governance_repository import PostgresModelGovernanceRepository
from .persistence.organization_repository import PostgresOrganizationRepository
from .persistence.person_removal_repository import PostgresPersonRemovalRepository
from .persistence.plugin_repository import PostgresPluginRepository
from .persistence.reference_tenants import PostgresReferenceTenants
from .persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from .persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from .persistence.runtime_people import PostgresRuntimePeople
from .persistence.runtime_repository import PostgresRuntimeRepository
from .persistence.security_directory_repository import PostgresSecurityDirectoryRepository
from .persistence.security_maintenance_repository import PostgresSecurityMaintenanceRepository
from .persistence.task_command_repository import PostgresTaskCommandRepository
from .persistence.task_repository import PostgresTaskRepository
from .persistence.turn_repository import PostgresTurnRepository
from .plugins.api import plugin_error
from .plugins.api import router as plugin_router
from .plugins.calendar_adapter import CalendarAdapter
from .plugins.domain import PluginError
from .plugins.modeling_catalog import PluginModelingResourceCatalog
from .plugins.service import PluginService
from .provider_execution.runtime import ProviderRuntimeConfiguration, install_provider_runtime
from .release_governance.api import release_error
from .release_governance.api import router as release_center_router
from .release_governance.composition import install_release_center
from .release_governance.domain import ReleaseError
from .resource_governance.api import router as resource_governance_router
from .resource_governance.repository import ResourceRepository
from .role.api import role_error
from .role.api import router as role_router
from .role.errors import RoleConflictError, RoleNotFoundError, RoleValidationError
from .role.service import BusinessRoleService, PlatformRoleService
from .runtime.api import RUNTIME_ERRORS, runtime_error
from .runtime.api import router as runtime_router
from .runtime.authorization import RuntimeAuthorization
from .runtime.local_runtime import WorkflowRuntimeConfiguration, install_workflow_runtime
from .runtime.node_notifications_api import router as node_notifications_router
from .runtime.service import RuntimeService
from .runtime.task_action_service import TaskActionService
from .runtime.task_knowledge_api import router as task_knowledge_router
from .runtime.task_service import HumanTaskService
from .schedules.api import router as scheduled_tasks_router
from .schedules.store import ScheduledTasks
from .security_directory.api import router as security_directory_router
from .security_directory.service import SecurityDirectory
from .security_maintenance.api import router as security_maintenance_router
from .security_maintenance.service import SecurityMaintenance
from .tenancy_api import router as tenancy_router
from .tenancy_references import Guard


class HealthResponse(TypedDict):
    status: Literal["ok"]
    phase: Literal["S0"]


_log = logging.getLogger(__name__)


def _initialize_builtin_admin_once(
    access: AccessApplication,
    dsn: str,
    issuer: str | None,
    admin: KeycloakUserAdmin,
) -> None:
    """First-start built-in admin only; failures keep serving with a fixed code."""
    try:
        if issuer is None or access.repository.policy_state() != (0, False):
            return
        realm = urlsplit(issuer).path
        if not realm.startswith("/realms/"):
            return
        realm = realm[len("/realms/") :]
        if not realm or "/" in realm:
            return
        DefaultAdminInitializer(InstallationAdminRepository(dsn), admin).initialize(
            issuer=issuer, realm=realm, environment=access.environment
        )
    except Exception:
        _log.warning("default_admin_setup_not_confirmed_inspect_before_retry")


def _ensure_super_admin(dsn: str) -> None:
    """Every start: record the built-in administrator as super administrator (idempotent)."""
    try:
        outcome = InstallationAdminRepository(dsn).ensure_super_admin()
    except Exception:
        _log.warning("super_admin_backfill_failed")
        return
    if outcome == "unidentified":
        _log.warning("super_admin_unidentified_set_it_explicitly")
    elif outcome == "seeded":
        _log.info("super_admin_recorded")


def _local_ragflow_token() -> str | None:
    """Find a gitignored local RAGFlow token without embedding a machine path."""
    current = os.path.abspath(os.getcwd())
    while True:
        candidate = os.path.join(
            current, ".local", "ragflow-v1.0.0-rc2", "docker", ".local-api-token"
        )
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def create_app(
    identity_service: IdentityService | None = None,
    organization_service: OrganizationService | None = None,
    platform_role_service: PlatformRoleService | None = None,
    business_role_service: BusinessRoleService | None = None,
    *,
    access_application: AccessApplication | None = None,
    account_labels: AccountLabels | None = None,
    machine_administration: MachineAdministration | None = None,
    agent_runtime_services: AgentRuntimeServices | None = None,
    agent_runtime_management_enabled: bool = False,
    release_management_enabled: bool = False,
    notification_runtime_enabled: bool = False,
    calendar_runtime: CalendarAdapter | None = None,
    business_policy_management_enabled: bool = False,
    business_policy_runtime_enabled: bool = False,
    knowledge_configurations: tuple[LocalKnowledgeConfiguration, ...] = (),
    knowledge_profiles: KnowledgeProfiles | None = None,
    model_credentials: ModelCredentialService | None = None,
    provider_runtime: ProviderRuntimeConfiguration | None = None,
    content_live_runtime: ContentLiveRuntimeConfiguration | None = None,
    workflow_runtime: WorkflowRuntimeConfiguration | None = None,
) -> FastAPI:
    """Legacy service-contract composition; production always uses create_production_app."""
    if type(business_policy_runtime_enabled) is not bool or (
        business_policy_runtime_enabled and not business_policy_management_enabled
    ):
        raise ValueError("policy_runtime_requires_explicit_management_composition")
    if type(business_policy_management_enabled) is not bool:
        raise ValueError("policy management activation must be explicit boolean")
    if business_policy_management_enabled:
        database_url = os.getenv("PLATFORM_DATABASE_URL")
        if (
            access_application is None
            or access_application.environment != "TEST"
            or not database_url
            or getattr(access_application.repository, "_dsn", None) != database_url
            or getattr(access_application.directory, "_dsn", None) != database_url
        ):
            raise ValueError("Policy management requires one authenticated TEST database graph")
    if agent_runtime_management_enabled:
        database_url = os.getenv("PLATFORM_DATABASE_URL")
        if (
            agent_runtime_services is not None
            or access_application is None
            or access_application.environment != "TEST"
            or not database_url
            or getattr(access_application.repository, "_dsn", None) != database_url
            or getattr(access_application.directory, "_dsn", None) != database_url
        ):
            raise ValueError("Agent management requires one authenticated TEST database graph")
    validate_platform_timezone()
    if agent_runtime_services is not None and access_application is None:
        raise ValueError("Agent Runtime composition requires an authenticated access application")
    if model_credentials is not None and access_application is None:
        raise ValueError("Model credentials require authenticated application composition")
    if account_labels is not None and account_labels.access is not access_application:
        raise ValueError("Account labels require the same authenticated application")
    application = FastAPI(title="Agent业务产出平台", version="0.1.0")
    if business_policy_management_enabled:
        assert access_application is not None and database_url is not None
        application.state.business_policy_reads = BusinessPolicyReads(
            database_url, access_application
        )
        application.state.business_policy_application = BusinessPolicyApplication(
            database_url, access_application
        )
        application.include_router(business_policy_read_router)
        application.include_router(business_policy_write_router)
    if account_labels is not None:
        application.state.account_labels = account_labels
    if model_credentials is not None:
        application.state.model_credentials = model_credentials
    if identity_service is None:
        database_url = os.getenv("PLATFORM_DATABASE_URL")
        if database_url:
            identity_service = IdentityService(PostgresIdentityRepository(database_url))
    if organization_service is None:
        database_url = os.getenv("PLATFORM_DATABASE_URL")
        if database_url:
            organization_service = OrganizationService(PostgresOrganizationRepository(database_url))
    if identity_service is not None:
        application.state.identity_service = identity_service
    if organization_service is not None:
        application.state.organization_service = organization_service
    database_url = os.getenv("PLATFORM_DATABASE_URL")
    if platform_role_service is None and database_url:
        platform_role_service = PlatformRoleService(PostgresPlatformRoleRepository(database_url))
    if business_role_service is None and database_url:
        business_role_service = BusinessRoleService(PostgresBusinessRoleRepository(database_url))
    if platform_role_service is not None:
        application.state.platform_role_service = platform_role_service
    if business_role_service is not None:
        application.state.business_role_service = business_role_service
    application.include_router(identity_router)
    application.include_router(organization_router)
    application.include_router(role_router)
    application.include_router(access_router)
    application.include_router(account_label_router)
    application.include_router(machine_router)
    application.include_router(security_directory_router)
    application.include_router(tenancy_router)
    application.include_router(data_access_router)
    application.include_router(analytics_router)
    application.include_router(analytics_model_router)
    application.include_router(browser_router)
    application.include_router(browser_accounts_router)
    application.include_router(wechat_clawbot_router)
    application.include_router(browser_takeover_router)
    application.include_router(browser_grants_router)
    application.include_router(scheduled_tasks_router)
    application.include_router(data_spaces_router)
    application.add_exception_handler(DataSpaceError, data_space_error)
    if database_url:
        application.state.reference_tenants = PostgresReferenceTenants(database_url)
    application.include_router(security_maintenance_router)
    application.include_router(accounts_router)
    application.include_router(modeling_router)
    application.include_router(runtime_router)
    application.include_router(task_knowledge_router)
    application.include_router(integration_router)
    application.include_router(integration_credential_router)
    application.include_router(dataset_router)
    application.include_router(dataqa_router)
    application.include_router(capability_router)
    application.include_router(capability_runtime_router)
    application.include_router(egress_router)
    application.include_router(publication_router)
    application.include_router(agent_router)
    application.include_router(agent_catalog_router)
    application.include_router(node_notifications_router)
    application.include_router(agent_entry_router)
    application.include_router(agent_runtime_administration_router)
    application.include_router(conversation_router)
    application.include_router(conversation_turn_router)
    application.include_router(turn_stream_router)
    application.include_router(conversation_interaction_router)
    application.include_router(agent_invocation_router)
    application.include_router(conversation_action_router)
    application.include_router(conversation_operations_router)
    application.include_router(analyst_router)
    application.include_router(operations_router)
    application.include_router(resource_governance_router)
    application.include_router(release_center_router)
    application.add_exception_handler(ReleaseError, release_error)
    application.include_router(channel_router)
    application.include_router(plugin_router)
    application.include_router(model_governance_router)
    application.include_router(model_approval_router)
    application.include_router(model_credential_router)
    application.include_router(content_router)
    application.include_router(content_configuration_router)
    application.include_router(knowledge_execution_router)
    application.include_router(knowledge_autopilot_router)
    application.include_router(knowledge_document_deletion_router)
    application.include_router(content_live_router)
    application.include_router(content_processing_router)
    application.include_router(attachment_router)
    application.include_router(instance_attachment_router)
    application.add_exception_handler(ContentError, content_error)
    application.add_exception_handler(ProcessingConflict, processing_error)
    application.add_exception_handler(ChannelError, channel_error)
    application.add_exception_handler(PluginError, plugin_error)
    application.add_exception_handler(MetadataError, metadata_error)
    application.add_exception_handler(ApprovalError, approval_error)
    application.add_exception_handler(AgentError, agent_error)
    application.add_exception_handler(PublicationError, publication_error)
    application.add_exception_handler(CapabilityError, capability_error)
    application.add_exception_handler(DatasetError, dataset_error)
    application.add_exception_handler(QaError, qa_error)

    async def tenant_conflict(_request: Request, error: Exception) -> JSONResponse:
        code = (
            "tenant_selection_required"
            if isinstance(error, TenantSelectionRequiredError)
            else "cross_tenant_reference"
        )
        return JSONResponse({"code": code}, status_code=409)

    application.add_exception_handler(TenantSelectionRequiredError, tenant_conflict)
    application.add_exception_handler(CrossTenantReferenceError, tenant_conflict)
    if database_url:
        application.state.operations_repository = OperationsRepository(database_url)
        application.state.resource_repository = ResourceRepository(database_url)
        application.state.egress_repository = PostgresEgressRepository(database_url)
        application.state.capability_registry = CapabilityRegistry(
            PostgresCapabilityRepository(database_url)
        )
        application.state.integration_registry = IntegrationRegistry(
            PostgresIntegrationRepository(database_url)
        )
        application.state.capability_discovery = CapabilityDiscovery(
            application.state.integration_registry,
            application.state.capability_registry,
            PostgresDiscoveryRepository(database_url),
        )
        application.state.runtime_diagnostics = PostgresRuntimeDiagnostics(database_url)
        application.state.runtime_service = RuntimeService(
            PostgresRuntimeRepository(database_url),
            PostgresBusinessRepository(database_url),
        )
        application.state.modeling_service = ModelingService(
            PostgresBusinessRepository(database_url),
            catalog=PostgresModelingResourceCatalog(database_url),
            references=Guard(PostgresReferenceTenants(database_url)),
            on_frozen=(
                access_application.carry_data_access if access_application is not None else None
            ),
        )
    application.add_exception_handler(ModelingError, modeling_error)
    for runtime_error_type in RUNTIME_ERRORS:
        application.add_exception_handler(runtime_error_type, runtime_error)
    if access_application is not None:
        application.state.access_application = access_application
        if database_url:
            install_process_analytics(application, access_application, database_url)
            application.state.browser_ledger = PostgresBrowserLedger(database_url)
            application.state.browser_pending = PendingActions(database_url, site_key.discover())
            application.state.browser_takeovers = Takeovers(database_url, site_key.discover())
            application.state.browser_grants = TaskGrants(database_url)
            application.state.scheduled_tasks = ScheduledTasks(database_url)
            application.state.data_space_store = DataSpaceStore(database_url)
            from .runtime.fields import set_reference_check

            set_reference_check(application.state.data_space_store.value_exists)
            discovered_key = site_key.discover()
            if discovered_key is not None:
                application.state.site_accounts = SiteAccountStore(database_url, discovered_key)
            install_wechat_clawbot(application, database_url)
        same_database = bool(
            database_url
            and getattr(access_application.repository, "_dsn", None) == database_url
            and getattr(access_application.directory, "_dsn", None) == database_url
        )
        issuer = None
        if same_database:
            configuration = read_bootstrap_configuration_from_environment()
            issuer = (
                configuration.trusted_issuer
                if configuration is not None
                and configuration.dsn == database_url
                and configuration.environment == access_application.environment
                and configuration.trusted_issuer
                == getattr(access_application.verifier, "_issuer", None)
                else None
            )
        if account_labels is None and same_database:
            assert database_url is not None
            application.state.account_labels = AccountLabels(
                access_application,
                PostgresAccountLabelRepository(database_url, access_application),
                build_account_reader(issuer),
            )
        if database_url:
            maintenance_repository = PostgresSecurityMaintenanceRepository(database_url)
            application.state.security_maintenance = SecurityMaintenance(
                access_application, maintenance_repository
            )
            application.state.security_directory = SecurityDirectory(
                access_application, PostgresSecurityDirectoryRepository(database_url)
            )
            identity_admin = build_identity_admin(issuer)
            if issuer is not None and identity_service is not None:
                assert platform_role_service is not None
                application.state.account_service = AccountService(
                    access_application,
                    identity_service,
                    maintenance_repository,
                    PostgresIdentityRepository(database_url),
                    identity_admin,
                    issuer,
                    lambda: platform_connection(database_url, exclusive=True),
                    platform_role_service,
                    PostgresPersonRemovalRepository(database_url),
                    AccountTypes(database_url),
                )
            if identity_admin is not None:
                _initialize_builtin_admin_once(
                    access_application, database_url, issuer, identity_admin
                )
            _ensure_super_admin(database_url)
            content_settings = ContentSettings(
                file_max_bytes=int(os.getenv("CONTENT_FILE_MAX_BYTES", "52428800")),
                request_max_bytes=int(os.getenv("CONTENT_REQUEST_MAX_BYTES", "69970604")),
                stored_bytes_limit=int(os.getenv("CONTENT_STORED_BYTES_LIMIT", "1073741824")),
            )
            application.state.content_service = ContentService(
                PostgresContentRepository(database_url),
                access_application,
                content_settings,
            )
            application.state.agent_knowledge = ConfiguredAgentKnowledge(
                LocalAgentKnowledge(PlatformPublishedKnowledge(application.state.content_service))
            )
            token_file = _local_ragflow_token()
            if token_file is not None and model_credentials is not None:
                from .content.ragflow_index import RagflowIndexService

                application.state.ragflow_index = RagflowIndexService(
                    application.state.content_service,
                    model_credentials,
                    token_file,
                    "http://localhost:19380",
                )
            application.state.content_processing_service = ContentProcessingService(
                application.state.content_service, PostgresProcessingRepository(database_url)
            )
            application.state.configured_generation_service = build_configured_generation_service(
                application.state.content_service, knowledge_configurations
            )
            application.state.channel_service = ChannelService(
                PostgresChannelRepository(database_url), access_application
            )
            application.state.plugin_service = PluginService(
                PostgresPluginRepository(database_url), access_application, calendar_runtime
            )
            application.state.model_governance = ModelGovernanceService(
                PostgresModelGovernanceRepository(database_url), access_application
            )
            application.state.model_approvals = ModelApprovalService(
                PostgresModelApprovalRepository(database_url),
                application.state.model_governance.repository,
                access_application,
                application.state.egress_repository,
            )
            application.state.configured_processing_service = ConfiguredProcessingService(
                application.state.configured_generation_service,
                KnowledgeReferenceResolver(
                    application.state.content_service,
                    application.state.model_governance,
                    application.state.egress_repository,
                    knowledge_profiles,
                ),
                PostgresConfiguredProcessingRepository(database_url),
            )
            runtime_dependencies = None
            try:
                integration_settings = read_integration_settings()
            except ValueError:
                integration_settings = None
            from .integrations.credential_catalog import IntegrationCredentialCatalog

            application.state.dataset_repository = PostgresDatasetRepository(database_url)
            application.state.dataset_sync_repository = PostgresSyncRepository(database_url)
            from .analytics.config import writer_dsn
            from .data_spaces.external import ExternalTables

            application.state.data_space_external = ExternalTables(
                application.state.dataset_repository,
                writer_dsn() or None,
                lambda: getattr(
                    getattr(application.state, "capability_services", None), "providers", None
                ),
                application.state.dataset_sync_repository,
            )

            application.state.integration_credentials = IntegrationCredentialCatalog(
                integration_settings.credentials if integration_settings is not None else ()
            )
            if integration_settings is not None:
                capability_services = build_capability_services(
                    database_url,
                    integration_settings,
                    authorization=access_application.authorization,
                )
                runtime_dependencies = RuntimeDependencyValidator(
                    capability_services.catalog.base,
                    registry=capability_services.registry,
                    tests=capability_services.catalog.tests,
                    providers=capability_services.providers,
                    references=Guard(PostgresReferenceTenants(database_url)),
                )
                application.state.capability_services = capability_services
                application.state.integration_registry = capability_services.sources
                application.state.source_credential_store = capability_services.credential_store
                application.state.network_permit_store = capability_services.permit_store
                application.state.capability_registry = capability_services.registry
                application.state.capability_testing = capability_services.testing
                application.state.capability_runtime = capability_services.runtime
                application.state.capability_operations = capability_services.operations
                application.state.capability_discovery = capability_services.discovery
                application.state.discovery_jobs = capability_services.discovery_jobs
                application.state.capability_callbacks = capability_services.callbacks
                application.state.modeling_service = ModelingService(
                    PostgresBusinessRepository(database_url),
                    catalog=capability_services.catalog,
                    references=Guard(PostgresReferenceTenants(database_url)),
                    on_frozen=(
                        access_application.carry_data_access
                        if access_application is not None
                        else None
                    ),
                )
            application.state.modeling_service.resolver.catalog = PluginModelingResourceCatalog(
                ChannelModelingResourceCatalog(
                    EgressModelingResourceCatalog(
                        ModelModelingResourceCatalog(
                            application.state.modeling_service.resolver.catalog,
                            application.state.model_governance,
                        ),
                        access_application,
                        application.state.egress_repository,
                    ),
                    application.state.channel_service,
                ),
                application.state.plugin_service,
            )
            if business_policy_runtime_enabled:
                from .business.policy_authoring import BusinessPolicyAuthoring
                from .business.policy_catalog import BusinessPolicyModelingCatalog

                previous = application.state.modeling_service
                catalog = BusinessPolicyModelingCatalog(
                    previous.resolver.catalog, database_url, access_application
                )
                application.state.modeling_service = ModelingService(
                    previous.repository,
                    provider=previous.provider,
                    catalog=catalog,
                    plugin_qualification=previous.plugin_qualification,
                    policy_authoring=BusinessPolicyAuthoring(catalog),
                    references=previous.references,
                    on_frozen=previous.on_frozen,
                )
            from .analytics.config import reader_dsn as analytics_reader_dsn
            from .analytics.config import writer_dsn as analytics_writer_dsn
            from .data_spaces.dataqa_bridge import TableCopy, TableDatasets, TableSync
            from .dataqa.facts import PostgresDataQaFacts
            from .dataqa.ledger import QueryLedger
            from .dataqa.publication import DataQaPublications
            from .dataqa.viewsets import ViewSets

            # 问数 sees platform data tables as datasets (CR-DATA-SPACES-20261221).
            space_store = getattr(application.state, "data_space_store", None) or DataSpaceStore(
                database_url
            )
            application.state.data_space_store = space_store
            qa_datasets = TableDatasets(application.state.dataset_repository, space_store)
            application.state.dataqa_dataset_repository = qa_datasets
            dataqa_facts = PostgresDataQaFacts(
                qa_datasets,  # type: ignore[arg-type]
                TableSync(application.state.dataset_sync_repository, space_store),  # type: ignore[arg-type]
            )
            application.state.modeling_service.data_qa_facts = dataqa_facts
            application.state.dataqa_facts = dataqa_facts
            application.state.dataqa_publications = DataQaPublications(database_url)
            application.state.dataqa_ledger = QueryLedger(database_url)
            from .dataqa.runs import QaRuns

            application.state.dataqa_runs = QaRuns(database_url)
            application.state.dataqa_reader_dsn = analytics_reader_dsn()
            if analytics_reader_dsn() and analytics_writer_dsn():
                application.state.dataqa_viewsets = ViewSets(
                    database_url,
                    analytics_writer_dsn(),
                    analytics_reader_dsn(),
                    qa_datasets,  # type: ignore[arg-type]
                )
                application.state.data_space_on_change = TableCopy(
                    space_store, analytics_writer_dsn()
                )
            application.state.task_action_service = TaskActionService(
                HumanTaskService(
                    PostgresTaskRepository(database_url),
                    application.state.runtime_service.repository,
                    PostgresBusinessRepository(database_url),
                    PostgresRuntimePeople(database_url),
                    RuntimeAuthorization(
                        access_application.repository,
                        access_application.directory,
                        access_application.authorization,
                    ),
                ),
                PostgresTaskCommandRepository(database_url),
            )
            application.state.publication_services = build_publication_services(
                database_url,
                application.state.modeling_service,
                access_application,
                runtime_dependencies=runtime_dependencies,
            )
            application.state.agent_assembly = AgentAssemblyService(
                PostgresAgentRepository(database_url),
                application.state.publication_services.publications,
                knowledge=application.state.agent_knowledge,
                direct_models=DirectModelPolicies(PostgresModelGovernanceRepository(database_url)),
                references=Guard(PostgresReferenceTenants(database_url)),
                data_qa_published=lambda model: (
                    getattr(application.state, "dataqa_publications", None) is not None
                    and application.state.dataqa_publications.active(model) is not None
                ),
            )
            application.state.agent_runtime_administration = AgentRuntimeAdministration(
                PostgresAgentEntryRepository(database_url),
                application.state.agent_assembly.repository,
                application.state.publication_services.publications.authority,
                PostgresBusinessRoleRepository(database_url),
                references=Guard(PostgresReferenceTenants(database_url)),
            )
            application.state.agent_entry = AgentEntryService(
                application.state.agent_runtime_administration,
                knowledge=application.state.agent_knowledge,
            )
            application.state.conversation_service = ConversationService(
                PostgresConversationRepository(database_url),
                application.state.agent_entry,
            )
            application.state.conversation_turns = ConversationTurns(
                PostgresTurnRepository(database_url),
                application.state.conversation_service,
            )
            application.state.analyst_application = AnalystApplication(
                ModelingApplication(access_application, application.state.modeling_service),
                PostgresAnalystRepository(database_url),
            )
        application.add_middleware(
            AccessMiddleware,
            access=access_application,
            content_request_limit=(
                application.state.content_service.settings.request_max_bytes
                if database_url
                else 3145728
            ),
        )
        if machine_administration is None and database_url:
            machine_administration = MachineAdministration(
                access_application,
                PostgresMachineDirectory(database_url),
            )
    if agent_runtime_management_enabled:
        # Management can read/close retained state without fabricating model or test admission.
        # Empty policies cannot execute. Constructing the graph starts no worker or transport.
        assert database_url is not None
        agent_runtime_services = build_agent_runtime_services(
            database_url,
            application.state.publication_services,
            application.state.agent_runtime_administration,
            AgentTestModelPolicies(()),
            knowledge=application.state.agent_knowledge,
        )
    capability_runtime = getattr(application.state, "capability_runtime", None)
    if capability_runtime is not None:
        publication_services = getattr(application.state, "publication_services", None)
        if publication_services is not None:
            publication_services.testing.capabilities = capability_runtime
        if agent_runtime_services is not None:
            agent_runtime_services.invocations.queries.attach_capabilities(capability_runtime)
            agent_runtime_services.execution.attach_enterprise(
                agent_runtime_services.invocations.queries
            )
    if agent_runtime_services is not None:
        # Trusted operator injection is one complete graph, not HTTP input or implicit activation.
        # Network dispatcher/verifier credentials remain independently configured and absent here.
        application.state.agent_runtime_services = agent_runtime_services
        _attach_dataqa_agent_testing(application, agent_runtime_services, database_url)
        application.state.agent_entry = agent_runtime_services.entry
        application.state.conversation_service = agent_runtime_services.conversations
        application.state.conversation_turns = agent_runtime_services.turns
        application.state.conversation_interactions = agent_runtime_services.interactions
        application.state.agent_invocations = agent_runtime_services.invocations
        application.state.conversation_actions = agent_runtime_services.confirmations
        application.state.conversation_action_execution = agent_runtime_services.execution
        application.state.conversation_operations = agent_runtime_services.operations
        content_service = getattr(application.state, "content_service", None)
        runtime_service = getattr(application.state, "runtime_service", None)
        if database_url and content_service is not None and runtime_service is not None:
            attachments = AgentAttachments(database_url, content_service, runtime_service)
            agent_runtime_services.confirmations.attachments = attachments
            application.state.agent_attachments = attachments
    if type(release_management_enabled) is not bool:
        raise ValueError("release activation must be explicit boolean")
    if release_management_enabled:
        install_release_center(application, os.environ["PLATFORM_DATABASE_URL"])
        from .visitor.api import install_visitor_access

        install_visitor_access(application, os.environ["PLATFORM_DATABASE_URL"])
    if machine_administration is not None:
        application.state.machine_administration = machine_administration
    application.add_exception_handler(IdentityNotFoundError, identity_not_found)
    application.add_exception_handler(IdentityConflictError, identity_conflict)
    application.add_exception_handler(PrincipalDisabledError, principal_disabled)
    application.add_exception_handler(OrganizationNotFoundError, organization_not_found)
    application.add_exception_handler(OrganizationConflictError, organization_conflict)
    for error_type in (RoleConflictError, RoleNotFoundError, RoleValidationError):
        application.add_exception_handler(error_type, role_error)
    application.add_api_route("/health", health, methods=["GET"], response_model=HealthResponse)
    application.openapi = lambda: secured_openapi(application)  # type: ignore[method-assign]
    if provider_runtime is not None:
        install_provider_runtime(application, provider_runtime, access_application)
    if workflow_runtime is not None:
        install_workflow_runtime(application, workflow_runtime, access_application)
    if content_live_runtime is not None:
        install_content_live_runtime(application, content_live_runtime, access_application)
    if type(notification_runtime_enabled) is not bool:
        raise ValueError("notification activation must be explicit boolean")
    if notification_runtime_enabled:
        from .plugin_runtime.composition import install_notifications

        install_notifications(application, os.environ["PLATFORM_DATABASE_URL"], access_application)
    return application


async def identity_not_found(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"code": "identity_not_found", "detail": "identity resource not found"},
    )


async def identity_conflict(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "code": "identity_conflict",
            "detail": "identity conflicts with existing state",
        },
    )


async def principal_disabled(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content={"code": "principal_disabled", "detail": "principal is disabled"},
    )


async def organization_not_found(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={
            "code": "organization_not_found",
            "detail": "organization resource not found",
        },
    )


async def organization_conflict(_request: Request, _error: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=409,
        content={
            "code": getattr(_error, "code", "organization_conflict"),
            "detail": "organization change conflicts with existing state",
        },
    )


def create_production_app(
    *,
    knowledge_configurations: tuple[LocalKnowledgeConfiguration, ...] = (),
    knowledge_profiles: KnowledgeProfiles | None = None,
    model_credentials_enabled: bool = False,
    model_credential_reveal_enabled: bool = False,
    agent_runtime_management_enabled: bool = False,
    release_management_enabled: bool = False,
    notification_runtime_enabled: bool = False,
    calendar_runtime: CalendarAdapter | None = None,
    business_policy_management_enabled: bool = False,
    business_policy_runtime_enabled: bool = False,
    provider_runtime: ProviderRuntimeConfiguration | None = None,
    content_live_runtime: ContentLiveRuntimeConfiguration | None = None,
    workflow_runtime: WorkflowRuntimeConfiguration | None = None,
) -> FastAPI:
    """Production always enforces RBAC; it accepts no development-mode parameter."""
    access = build_access_application_from_environment()
    if (
        access is not None
        and access.authorization.platform_access_mode is not PlatformAccessMode.ENFORCED
    ):
        raise ValueError("production_requires_enforced_access")
    return _create_authenticated_app(
        access,
        knowledge_configurations=knowledge_configurations,
        knowledge_profiles=knowledge_profiles,
        model_credentials_enabled=model_credentials_enabled,
        model_credential_reveal_enabled=model_credential_reveal_enabled,
        agent_runtime_management_enabled=agent_runtime_management_enabled,
        release_management_enabled=release_management_enabled,
        notification_runtime_enabled=notification_runtime_enabled,
        calendar_runtime=calendar_runtime,
        business_policy_management_enabled=business_policy_management_enabled,
        business_policy_runtime_enabled=business_policy_runtime_enabled,
        provider_runtime=provider_runtime,
        content_live_runtime=content_live_runtime,
        workflow_runtime=workflow_runtime,
    )


def create_development_app(
    *,
    development_platform_access: bool,
    knowledge_configurations: tuple[LocalKnowledgeConfiguration, ...] = (),
    knowledge_profiles: KnowledgeProfiles | None = None,
    model_credentials_enabled: bool = False,
    model_credential_reveal_enabled: bool = False,
    agent_runtime_management_enabled: bool = False,
    release_management_enabled: bool = False,
    notification_runtime_enabled: bool = False,
    calendar_runtime: CalendarAdapter | None = None,
    business_policy_management_enabled: bool = False,
    business_policy_runtime_enabled: bool = False,
    provider_runtime: ProviderRuntimeConfiguration | None = None,
    workflow_runtime: WorkflowRuntimeConfiguration | None = None,
) -> FastAPI:
    """Explicit local factory; still authenticates and retains resource/execution guards."""
    if development_platform_access is not True:
        raise ValueError("explicit_development_platform_access_required")
    access = build_development_access_application_from_environment()
    if access is None or access.environment.upper() == "PROD":
        raise ValueError("development_access_unavailable")
    if access.authorization.platform_access_mode is not PlatformAccessMode.DEVELOPMENT:
        raise ValueError("development_access_unavailable")
    return _create_authenticated_app(
        access,
        knowledge_configurations=knowledge_configurations,
        knowledge_profiles=knowledge_profiles,
        model_credentials_enabled=model_credentials_enabled,
        model_credential_reveal_enabled=model_credential_reveal_enabled,
        agent_runtime_management_enabled=agent_runtime_management_enabled,
        release_management_enabled=release_management_enabled,
        notification_runtime_enabled=notification_runtime_enabled,
        calendar_runtime=calendar_runtime,
        business_policy_management_enabled=business_policy_management_enabled,
        business_policy_runtime_enabled=business_policy_runtime_enabled,
        provider_runtime=provider_runtime,
        workflow_runtime=workflow_runtime,
    )


def _create_authenticated_app(
    access: AccessApplication | None,
    *,
    knowledge_configurations: tuple[LocalKnowledgeConfiguration, ...] = (),
    knowledge_profiles: KnowledgeProfiles | None = None,
    model_credentials_enabled: bool = False,
    model_credential_reveal_enabled: bool = False,
    agent_runtime_management_enabled: bool = False,
    release_management_enabled: bool = False,
    notification_runtime_enabled: bool = False,
    calendar_runtime: CalendarAdapter | None = None,
    business_policy_management_enabled: bool = False,
    business_policy_runtime_enabled: bool = False,
    provider_runtime: ProviderRuntimeConfiguration | None = None,
    content_live_runtime: ContentLiveRuntimeConfiguration | None = None,
    workflow_runtime: WorkflowRuntimeConfiguration | None = None,
) -> FastAPI:
    if model_credential_reveal_enabled and not model_credentials_enabled:
        raise ValueError("explicit credential service required for reveal")
    credentials = None
    if model_credentials_enabled:
        if access is None or access.environment != "TEST":
            raise ValueError("TEST authenticated single-process profile required")
        credentials = build_model_credentials(
            os.environ["PLATFORM_DATABASE_URL"],
            access,
            worker_processes=1,
            reload_enabled=False,
            reveal_enabled=model_credential_reveal_enabled,
        )
    application = create_app(
        access_application=access,
        knowledge_configurations=knowledge_configurations,
        knowledge_profiles=knowledge_profiles,
        model_credentials=credentials,
        provider_runtime=provider_runtime,
        content_live_runtime=content_live_runtime,
        workflow_runtime=workflow_runtime,
        agent_runtime_management_enabled=agent_runtime_management_enabled,
        release_management_enabled=release_management_enabled,
        notification_runtime_enabled=notification_runtime_enabled,
        calendar_runtime=calendar_runtime,
        business_policy_management_enabled=business_policy_management_enabled,
        business_policy_runtime_enabled=business_policy_runtime_enabled,
    )
    if access is None:
        application.add_middleware(AccessMiddleware, access=None)
    return application


def health() -> HealthResponse:
    """Return process health without exposing dependency or secret details."""
    return {"status": "ok", "phase": "S0"}


def secured_openapi(application: FastAPI) -> dict[str, object]:
    from fastapi.openapi.utils import get_openapi

    schema = get_openapi(
        title=application.title, version=application.version, routes=application.routes
    )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})["PlatformBearer"] = {
        "type": "http",
        "scheme": "bearer",
    }
    for path, operations in schema["paths"].items():
        if path.startswith("/v1/"):
            for operation in operations.values():
                operation["security"] = [{"PlatformBearer": []}]
    return schema


app = create_production_app()


def _attach_dataqa_agent_testing(
    application: FastAPI, services: AgentRuntimeServices, database_url: str | None
) -> None:
    """TEST evidence of agents that assemble 问数 models (when the 问数 services are composed)."""
    state = application.state
    access = getattr(state, "access_application", None)
    modeling = getattr(state, "modeling_service", None)
    parts = [
        getattr(state, name, None)
        for name in ("dataqa_publications", "dataqa_facts", "dataqa_ledger", "dataqa_runs")
    ]
    if database_url is None or access is None or modeling is None or None in parts:
        return
    from .business.application import ModelingApplication
    from .dataqa.agent_testing import AgentDataQaTesting, AgentTestEvidence
    from .dataqa.live_wiring import live_kwargs
    from .dataqa.service import DataQaApplication

    publications: Any = parts[0]
    facts: Any = parts[1]
    ledger: Any = parts[2]
    runs: Any = parts[3]
    evidence = AgentTestEvidence(database_url)

    def application_factory() -> DataQaApplication:
        return DataQaApplication(
            access,
            ModelingApplication(access, modeling),
            publications,
            getattr(state, "dataqa_viewsets", None),
            facts,
            ledger,
            str(getattr(state, "dataqa_reader_dsn", "")),
            runs=runs,
            **live_kwargs(state),
        )

    state.agent_dataqa_testing = AgentDataQaTesting(
        services.entry,
        application_factory,
        evidence,
        lambda model: str(modeling.get(model).blueprint.metadata.name),
    )
    services.availability.dataqa_evidence = evidence
    from .dataqa.routing_targets import RoutingTargets

    targets = RoutingTargets(modeling, publications, facts)
    state.dataqa_routing_targets = targets
    services.routing_case_generations.data_qa_targets = targets.describe
    services.failure_diagnoses.data_qa_describe = targets.describe
