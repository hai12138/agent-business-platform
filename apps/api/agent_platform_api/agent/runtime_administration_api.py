"""Additive administration transport; never runs workers or accepts caller success evidence."""

from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.api import get_access

from .api import Actor
from .availability_domain import (
    AgentRuntimeAvailabilityState,
    AgentRuntimeDeployRequest,
    AgentRuntimeDisableRequest,
)
from .entry_discovery import AgentEntryDiscovery, AgentRuntimeEntryItem
from .failure_diagnosis_domain import (
    AgentFailureDiagnosis,
    AgentFailureDiagnosisReadback,
    AgentFailureDiagnosisRequest,
)
from .instruction_repair_domain import (
    AgentInstructionRepair,
    AgentInstructionRepairReadback,
    AgentInstructionRepairRequest,
)
from .my_work import (
    AgentInstancePage,
    AgentMyWorkPage,
    AgentMyWorkQuery,
    AgentMyWorkService,
    AgentTaskPage,
)
from .repair_rollback import AgentRepairRollback, RepairRollbackRequest, RepairRollbackResult
from .routing_case_domain import (
    AgentRoutingCaseGeneration,
    AgentRoutingCaseGenerationReadback,
    AgentRoutingCaseGenerationRequest,
)
from .routing_evaluation_domain import (
    MAX_CASES,
    AgentRoutingEvaluationCaseConversation,
    AgentRoutingEvaluationChatTurn,
    AgentRoutingEvaluationListItem,
    AgentRoutingEvaluationOverride,
    AgentRoutingEvaluationReadback,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationRun,
    CaseMessageRequest,
    CaseOverrideRequest,
    RepairSource,
    RoutingGateReadback,
)
from .runtime_composition import AgentRuntimeServices
from .runtime_evidence_domain import AgentRuntimeTestClaim, AgentRuntimeTestRequest
from .runtime_test_readback import AgentRuntimeTestReadback, AgentRuntimeTestReadbackService

router = APIRouter(tags=["agent-test-runtime"])


def get_services(request: Request) -> AgentRuntimeServices:
    get_access(request)
    services = getattr(request.app.state, "agent_runtime_services", None)
    if not isinstance(services, AgentRuntimeServices):
        raise HTTPException(503, "agent runtime services are not configured")
    return services


Services = Annotated[AgentRuntimeServices, Depends(get_services)]


@router.get(
    "/v1/agent-runtime-configurations/{configuration_id}/my-work",
    response_model=AgentMyWorkPage,
    tags=["agent-my-work"],
)
def my_work(
    configuration_id: UUID,
    query: Annotated[AgentMyWorkQuery, Query()],
    services: Services,
    actor: Actor,
) -> AgentTaskPage | AgentInstancePage:
    queries = services.invocations.queries
    return AgentMyWorkService(services.entry, queries.publications, queries.queries).read(
        configuration_id, query, subject=actor, trace_id=uuid4()
    )


@router.get("/v1/agent-runtime-entries", response_model=tuple[AgentRuntimeEntryItem, ...])
def entries(
    services: Services,
    actor: Actor,
    channel: Literal["web", "h5"] = "web",
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentRuntimeEntryItem, ...]:
    return AgentEntryDiscovery(services.entry, services.invocations.queries.publications).list(
        channel, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/tests",
    response_model=AgentRuntimeTestClaim,
    status_code=202,
)
def request_test(
    identifier: UUID, body: AgentRuntimeTestRequest, services: Services, actor: Actor
) -> AgentRuntimeTestClaim:
    return services.testing.request(identifier, body, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/tests",
    response_model=tuple[AgentRuntimeTestReadback, ...],
)
def list_tests(
    identifier: UUID,
    services: Services,
    actor: Actor,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=20)] = 1,
) -> tuple[AgentRuntimeTestReadback, ...]:
    reader = getattr(request.app.state, "agent_session_reader", None)
    readback = AgentRuntimeTestReadbackService(
        services.testing,
        services.turns,
        services.invocations,
        session_view=reader.repository.view if reader is not None else None,
    )
    trace = uuid4()
    return tuple(
        readback.read(claim.id, subject=actor, trace_id=trace)
        for claim in services.testing.latest(identifier, limit, subject=actor, trace_id=trace)
    )


class DataQaTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_configuration_revision: int = Field(ge=1)
    channel: Literal["web", "h5"]


def _dataqa_testing(request: Request) -> Any:
    testing = getattr(request.app.state, "agent_dataqa_testing", None)
    if testing is None:
        raise HTTPException(503, "dataqa agent testing is not configured")
    return testing


@router.post("/v1/agent-runtime-configurations/{identifier}/dataqa-tests", status_code=201)
def request_dataqa_test(
    identifier: UUID, body: DataQaTestRequest, services: Services, actor: Actor, request: Request
) -> Any:
    evidence = _dataqa_testing(request).run(
        identifier,
        body.expected_configuration_revision,
        body.channel,
        subject=actor,
        trace_id=uuid4(),
    )
    return JSONResponse(status_code=201, content=jsonable_encoder(evidence))


@router.get("/v1/agent-runtime-configurations/{identifier}/dataqa-tests")
def list_dataqa_tests(
    identifier: UUID,
    services: Services,
    actor: Actor,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=20)] = 1,
) -> Any:
    found = _dataqa_testing(request).latest(identifier, limit, subject=actor)
    return JSONResponse(content=jsonable_encoder(found))


@router.get("/v1/agent-runtime-tests/{identifier}", response_model=AgentRuntimeTestReadback)
def read_test(
    identifier: UUID, services: Services, actor: Actor, request: Request
) -> AgentRuntimeTestReadback:
    reader = getattr(request.app.state, "agent_session_reader", None)
    return AgentRuntimeTestReadbackService(
        services.testing,
        services.turns,
        services.invocations,
        session_view=reader.repository.view if reader is not None else None,
    ).read(identifier, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/routing-evaluations",
    response_model=AgentRoutingEvaluationRun,
    status_code=202,
)
def request_routing_evaluation(
    identifier: UUID, body: AgentRoutingEvaluationRequest, services: Services, actor: Actor
) -> AgentRoutingEvaluationRun:
    return services.routing_evaluations.request(identifier, body, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/routing-evaluations",
    response_model=tuple[AgentRoutingEvaluationListItem, ...],
)
def list_routing_evaluations(
    identifier: UUID,
    services: Services,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentRoutingEvaluationListItem, ...]:
    return services.routing_evaluations.list(
        identifier, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/routing-gate",
    response_model=RoutingGateReadback | None,
)
def read_routing_gate(
    identifier: UUID, services: Services, request: Request, actor: Actor
) -> RoutingGateReadback | None:
    assembly = getattr(request.app.state, "agent_assembly", None)
    if assembly is None:
        raise HTTPException(503, "agent assembly is not configured")
    return services.routing_evaluations.release_gate(
        identifier, assembly, subject=actor, trace_id=uuid4()
    )


@router.get("/v1/routing-evaluations/{identifier}", response_model=AgentRoutingEvaluationReadback)
def read_routing_evaluation(
    identifier: UUID, services: Services, actor: Actor
) -> AgentRoutingEvaluationReadback:
    return services.routing_evaluations.read(identifier, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/routing-evaluations/{identifier}/cases/{index}/conversation",
    response_model=AgentRoutingEvaluationCaseConversation,
)
def read_case_conversation(
    identifier: UUID,
    index: Annotated[int, Path(ge=0, lt=MAX_CASES)],
    services: Services,
    actor: Actor,
) -> AgentRoutingEvaluationCaseConversation:
    return services.routing_evaluations.case_conversation(
        identifier, index, subject=actor, trace_id=uuid4()
    )


@router.post(
    "/v1/routing-evaluations/{identifier}/cases/{index}/messages",
    response_model=AgentRoutingEvaluationChatTurn,
    status_code=202,
)
def post_case_message(
    identifier: UUID,
    index: Annotated[int, Path(ge=0, lt=MAX_CASES)],
    body: CaseMessageRequest,
    services: Services,
    actor: Actor,
) -> AgentRoutingEvaluationChatTurn:
    return services.routing_evaluations.post_message(
        identifier, index, body, subject=actor, trace_id=uuid4()
    )


@router.post(
    "/v1/routing-evaluations/{identifier}/cases/{index}/override",
    response_model=AgentRoutingEvaluationOverride,
    status_code=201,
)
def override_case(
    identifier: UUID,
    index: Annotated[int, Path(ge=0, lt=MAX_CASES)],
    body: CaseOverrideRequest,
    services: Services,
    actor: Actor,
) -> AgentRoutingEvaluationOverride:
    return services.routing_evaluations.override(
        identifier, index, body, subject=actor, trace_id=uuid4()
    )


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/routing-case-generations",
    response_model=AgentRoutingCaseGeneration,
    status_code=202,
)
def request_routing_case_generation(
    identifier: UUID, body: AgentRoutingCaseGenerationRequest, services: Services, actor: Actor
) -> AgentRoutingCaseGeneration:
    return services.routing_case_generations.request(
        identifier, body, subject=actor, trace_id=uuid4()
    )


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/routing-case-generations",
    response_model=tuple[AgentRoutingCaseGenerationReadback, ...],
)
def list_routing_case_generations(
    identifier: UUID,
    services: Services,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentRoutingCaseGenerationReadback, ...]:
    return services.routing_case_generations.list(
        identifier, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.post(
    "/v1/routing-evaluations/{identifier}/repairs",
    response_model=AgentInstructionRepair,
    status_code=202,
)
def request_instruction_repair(
    identifier: UUID, body: AgentInstructionRepairRequest, services: Services, actor: Actor
) -> AgentInstructionRepair:
    return services.instruction_repairs.request(identifier, body, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/routing-evaluations/{identifier}/repairs",
    response_model=tuple[AgentInstructionRepairReadback, ...],
)
def list_instruction_repairs(
    identifier: UUID,
    services: Services,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentInstructionRepairReadback, ...]:
    return services.instruction_repairs.list(
        identifier, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.get(
    "/v1/routing-evaluations/{identifier}/repair-source",
    response_model=RepairSource,
)
def read_repair_source(identifier: UUID, services: Services, actor: Actor) -> RepairSource:
    return services.routing_evaluations.repair_source(identifier, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/routing-evaluations/{identifier}/repair-rollback",
    response_model=RepairRollbackResult,
)
def rollback_repair(
    identifier: UUID,
    body: RepairRollbackRequest,
    services: Services,
    request: Request,
    actor: Actor,
) -> RepairRollbackResult:
    assembly = getattr(request.app.state, "agent_assembly", None)
    if assembly is None:
        raise HTTPException(503, "agent assembly is not configured")
    return AgentRepairRollback(
        services.routing_evaluations, assembly, services.entry.administration
    ).rollback(identifier, body, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/routing-evaluations/{identifier}/diagnoses",
    response_model=AgentFailureDiagnosis,
    status_code=202,
)
def request_failure_diagnosis(
    identifier: UUID, body: AgentFailureDiagnosisRequest, services: Services, actor: Actor
) -> AgentFailureDiagnosis:
    return services.failure_diagnoses.request(identifier, body, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/routing-evaluations/{identifier}/diagnoses",
    response_model=tuple[AgentFailureDiagnosisReadback, ...],
)
def list_failure_diagnoses(
    identifier: UUID,
    services: Services,
    actor: Actor,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> tuple[AgentFailureDiagnosisReadback, ...]:
    return services.failure_diagnoses.list(
        identifier, subject=actor, trace_id=uuid4(), limit=limit, offset=offset
    )


@router.get("/v1/failure-diagnoses/{identifier}", response_model=AgentFailureDiagnosisReadback)
def read_failure_diagnosis(
    identifier: UUID, services: Services, actor: Actor
) -> AgentFailureDiagnosisReadback:
    return services.failure_diagnoses.read(identifier, subject=actor, trace_id=uuid4())


@router.get("/v1/instruction-repairs/{identifier}", response_model=AgentInstructionRepairReadback)
def read_instruction_repair(
    identifier: UUID, services: Services, actor: Actor
) -> AgentInstructionRepairReadback:
    return services.instruction_repairs.read(identifier, subject=actor, trace_id=uuid4())


@router.get(
    "/v1/routing-case-generations/{identifier}",
    response_model=AgentRoutingCaseGenerationReadback,
)
def read_routing_case_generation(
    identifier: UUID, services: Services, actor: Actor
) -> AgentRoutingCaseGenerationReadback:
    return services.routing_case_generations.read(identifier, subject=actor, trace_id=uuid4())


@router.get("/v1/agent-runtime-configurations/{identifier}/routing-auto-cases")
def routing_auto_cases(identifier: UUID, services: Services, actor: Actor, request: Request) -> Any:
    """Positive example questions of the assembled 问数 models (no model call)."""
    trace = uuid4()
    configuration = services.entry.administration.read(identifier, subject=actor, trace_id=trace)
    services.entry.administration.authority.require_platform(
        actor, "agent_test_runtime", "read", configuration.agent_version_id, trace
    )
    version = services.entry.administration.agents.version(
        configuration.agent_id, configuration.agent_version_id
    )
    targets = getattr(request.app.state, "dataqa_routing_targets", None)
    models = tuple(version.configuration.data_qa_models)
    cases = targets.auto_cases(models) if targets is not None and models else []
    return JSONResponse(content=jsonable_encoder(cases))


@router.get(
    "/v1/agent-runtime-configurations/{identifier}/availability",
    response_model=AgentRuntimeAvailabilityState | None,
)
def availability(
    identifier: UUID, services: Services, actor: Actor
) -> AgentRuntimeAvailabilityState | None:
    return services.availability.read(identifier, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/deploy",
    response_model=AgentRuntimeAvailabilityState,
)
def deploy(
    identifier: UUID, body: AgentRuntimeDeployRequest, services: Services, actor: Actor
) -> AgentRuntimeAvailabilityState:
    return services.availability.deploy(identifier, body, subject=actor, trace_id=uuid4())


@router.post(
    "/v1/agent-runtime-configurations/{identifier}/disable",
    response_model=AgentRuntimeAvailabilityState,
)
def disable(
    identifier: UUID, body: AgentRuntimeDisableRequest, services: Services, actor: Actor
) -> AgentRuntimeAvailabilityState:
    return services.availability.disable(identifier, body, subject=actor, trace_id=uuid4())
