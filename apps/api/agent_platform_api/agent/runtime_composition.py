"""Opt-in TEST Runtime graph; construction never migrates, grants, tests or enables anything."""

from dataclasses import dataclass

from agent_platform_api.persistence.action_confirmation_repository import (
    PostgresActionConfirmationRepository,
)
from agent_platform_api.persistence.action_execution_repository import (
    PostgresActionExecutionRepository,
)
from agent_platform_api.persistence.agent_availability_repository import (
    PostgresAgentAvailabilityRepository,
)
from agent_platform_api.persistence.agent_failure_diagnosis_repository import (
    PostgresAgentFailureDiagnosisRepository,
)
from agent_platform_api.persistence.agent_instruction_repair_repository import (
    PostgresAgentInstructionRepairRepository,
)
from agent_platform_api.persistence.agent_invocation_repository import (
    PostgresAgentInvocationRepository,
)
from agent_platform_api.persistence.agent_routing_case_repository import (
    PostgresAgentRoutingCaseRepository,
)
from agent_platform_api.persistence.agent_routing_evaluation_repository import (
    PostgresAgentRoutingEvaluationRepository,
)
from agent_platform_api.persistence.agent_runtime_action_test_repository import (
    PostgresAgentRuntimeActionTestRepository,
)
from agent_platform_api.persistence.agent_runtime_evidence_repository import (
    PostgresAgentRuntimeEvidenceRepository,
)
from agent_platform_api.persistence.agent_session_repository import PostgresAgentSessionRepository
from agent_platform_api.persistence.conversation_operations_repository import (
    PostgresConversationOperationsRepository,
)
from agent_platform_api.persistence.conversation_repository import PostgresConversationRepository
from agent_platform_api.persistence.routing_repository import PostgresRoutingRepository
from agent_platform_api.persistence.turn_repository import PostgresTurnRepository

from .action_confirmations import ConversationActions
from .action_execution import ConversationActionExecution
from .action_projection import BusinessActionProjection
from .availability import AgentRuntimeAvailability
from .capability_queries import BusinessCapabilityQueries
from .composition import PublicationServices
from .context import LayeredContext
from .conversation import ConversationService
from .entry import AgentEntryService, AgentRuntimeAdministration
from .failure_diagnosis import AgentFailureDiagnoses
from .failure_diagnosis_domain import FailureDiagnosisGenerator, FailureDiagnosisModels
from .instruction_repair import AgentInstructionRepairs
from .instruction_repair_domain import InstructionRepairGenerator, InstructionRepairModels
from .invocations import AgentInvocationService
from .knowledge import AgentKnowledge
from .model_policy import AgentTestModelPolicies
from .operations import ConversationOperationRecovery
from .router import AgentRouter, IntentClassification
from .routing import ConversationRouting
from .routing_case_domain import RoutingCaseGenerator, RoutingCaseModels
from .routing_case_generation import AgentRoutingCaseGenerations
from .routing_evaluation import AgentRoutingEvaluations
from .runtime_action_test_admission import AgentRuntimeActionTestAdmission
from .runtime_evidence import AgentRuntimeTesting
from .runtime_interaction import ConversationInteractionService
from .runtime_worker import ConversationRuntimeWorker
from .turn import ConversationTurns


@dataclass(frozen=True)
class AgentRuntimeServices:
    availability: AgentRuntimeAvailability
    entry: AgentEntryService
    conversations: ConversationService
    turns: ConversationTurns
    worker: ConversationRuntimeWorker
    interactions: ConversationInteractionService
    invocations: AgentInvocationService
    confirmations: ConversationActions
    execution: ConversationActionExecution
    testing: AgentRuntimeTesting
    routing_evaluations: AgentRoutingEvaluations
    routing_case_generations: AgentRoutingCaseGenerations
    instruction_repairs: AgentInstructionRepairs
    failure_diagnoses: AgentFailureDiagnoses
    operations: ConversationOperationRecovery


class _ExactPolicyIntent:
    """Resolve the trusted context's exact binding; never pick the first configured model."""

    def __init__(self, policies: AgentTestModelPolicies) -> None:
        self.policies = policies

    def classify(self, context: LayeredContext) -> IntentClassification:
        model = self.policies.resolve(
            context.layers[1].model_policy,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        )
        return model.classify(context)


def build_agent_runtime_services(
    dsn: str,
    publications: PublicationServices,
    administration: AgentRuntimeAdministration,
    model_policies: AgentTestModelPolicies,
    *,
    knowledge: AgentKnowledge | None = None,
    routing_case_models: RoutingCaseModels | None = None,
    routing_case_generator: RoutingCaseGenerator | None = None,
    instruction_repair_models: InstructionRepairModels | None = None,
    instruction_repair_generator: InstructionRepairGenerator | None = None,
    failure_diagnosis_models: FailureDiagnosisModels | None = None,
    failure_diagnosis_generator: FailureDiagnosisGenerator | None = None,
) -> AgentRuntimeServices:
    """Compose API/worker services from explicit operator configuration, without any I/O.

    The caller installs this complete graph rather than changing one entry object underneath
    existing Conversation services. Empty bindings stay empty; availability and permissions
    are resolved from current persistent facts on every operation, never manufactured here.
    Gateway dispatch/verifier configuration remains a separate trusted operator composition.
    """
    model_policies = model_policies.with_knowledge(knowledge)
    invocation_repository = PostgresAgentInvocationRepository(dsn)
    evidence_repository = PostgresAgentRuntimeEvidenceRepository(dsn)
    availability = AgentRuntimeAvailability(
        PostgresAgentAvailabilityRepository(dsn),
        administration,
        evidence_repository,
        invocation_repository,
        publications.publications,
        model_policies,
        knowledge=knowledge,
    )
    entry = AgentEntryService(administration, availability, knowledge=knowledge)
    conversations = ConversationService(PostgresConversationRepository(dsn), entry)
    turns = ConversationTurns(PostgresTurnRepository(dsn), conversations)
    queries = BusinessCapabilityQueries(
        publications.publications,
        publications.testing.queries,
        publications.testing.authorization,
    )
    projections = BusinessActionProjection(
        publications.publications, queries.queries, queries.authority
    )
    routing_repository = PostgresRoutingRepository(dsn)
    routing = ConversationRouting(
        routing_repository,
        turns,
        AgentRouter(
            conversations,
            queries,
            _ExactPolicyIntent(model_policies),
            actions=projections,
            knowledge=knowledge,
        ),
        model_evidence="test_adapter",
    )
    invocations = AgentInvocationService(invocation_repository, routing, queries)
    confirmations = ConversationActions(
        PostgresActionConfirmationRepository(dsn), routing, projections
    )
    testing = AgentRuntimeTesting(
        evidence_repository, entry, publications.publications, model_policies, knowledge=knowledge
    )
    routing_evaluations = AgentRoutingEvaluations(
        PostgresAgentRoutingEvaluationRepository(dsn),
        entry,
        publications.publications,
        model_policies,
        knowledge=knowledge,
        routing=routing_repository,
        turns=turns,
        session_view=PostgresAgentSessionRepository(dsn).view,
    )
    routing_case_generations = AgentRoutingCaseGenerations(
        PostgresAgentRoutingCaseRepository(dsn),
        entry,
        publications.publications,
        routing_case_models,
        routing_case_generator,
        knowledge=knowledge,
    )
    instruction_repairs = AgentInstructionRepairs(
        PostgresAgentInstructionRepairRepository(dsn),
        routing_evaluations,
        entry,
        publications.publications,
        instruction_repair_models,
        instruction_repair_generator,
        knowledge=knowledge,
    )
    failure_diagnoses = AgentFailureDiagnoses(
        PostgresAgentFailureDiagnosisRepository(dsn),
        routing_evaluations,
        entry,
        publications.publications,
        failure_diagnosis_models,
        failure_diagnosis_generator,
        knowledge=knowledge,
    )
    execution = ConversationActionExecution(
        PostgresActionExecutionRepository(dsn),
        confirmations,
        test_admission=AgentRuntimeActionTestAdmission(
            testing, PostgresAgentRuntimeActionTestRepository(dsn)
        ),
    )
    return AgentRuntimeServices(
        availability=availability,
        entry=entry,
        conversations=conversations,
        turns=turns,
        worker=ConversationRuntimeWorker(
            routing_repository,
            turns,
            queries,
            model_policies,
            actions=projections,
            knowledge=knowledge,
        ),
        interactions=ConversationInteractionService(
            routing_repository,
            turns,
            queries,
            model_policies,
            actions=projections,
            knowledge=knowledge,
        ),
        invocations=invocations,
        confirmations=confirmations,
        execution=execution,
        testing=testing,
        routing_evaluations=routing_evaluations,
        routing_case_generations=routing_case_generations,
        instruction_repairs=instruction_repairs,
        failure_diagnoses=failure_diagnoses,
        operations=ConversationOperationRecovery(
            PostgresConversationOperationsRepository(dsn), confirmations, execution, invocations
        ),
    )
