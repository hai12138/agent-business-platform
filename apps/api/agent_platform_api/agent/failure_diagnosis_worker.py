"""Trusted failure-diagnosis worker; at most one provider call per request, no retry."""

from uuid import UUID

from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .errors import AgentError
from .failure_diagnosis import AgentFailureDiagnoses
from .failure_diagnosis_domain import (
    AgentFailureDiagnosis,
    AgentFailureDiagnosisResult,
    AgentFailureDiagnosisResultBody,
    check_diagnosis,
)
from .output_rules import failure_code, invalid_output

_FAILED = "failure_diagnosis_failed"


class AgentFailureDiagnosisWorker:
    """Operator composition owns the loop; run accepts only a persisted request ID."""

    def __init__(self, diagnoses: AgentFailureDiagnoses) -> None:
        self.diagnoses = diagnoses
        self.repository = diagnoses.repository

    def run(self, identifier: UUID) -> AgentFailureDiagnosisResult:
        require_standalone_dispatch()
        diagnosis = self.repository.diagnosis(identifier)
        previous = self.repository.result(identifier)
        if previous is not None:
            return previous
        try:
            if self.diagnoses.generator is None:
                raise AgentError("failure_diagnosis_model_unavailable")
            diagnosis = self.diagnoses.admit(identifier)
            prompt = self.diagnoses.prompt(diagnosis)
            output = self.diagnoses.generator.generate(diagnosis, prompt)
            data_qa_ids, data_qa_cases = self.diagnoses.data_qa_targets(diagnosis)
            body = check_diagnosis(
                output,
                to_classify=diagnosis.to_classify,
                platform_flow=diagnosis.platform_flow,
                publication_ids=frozenset(item.publication_id for item in diagnosis.capabilities),
                other_utterances=self.diagnoses.other_utterances(diagnosis),
                data_qa_ids=data_qa_ids,
                data_qa_cases=data_qa_cases,
            )
            if isinstance(body, str):
                return self._record(
                    diagnosis, body=None, error=invalid_output("failure_diagnosis", body)
                )
            return self._record(diagnosis, body=body, error=None)
        except Exception as error:  # noqa: BLE001 -- finite code only, never provider text
            code = failure_code(error, _FAILED, AgentError)
            return self._record(diagnosis, body=None, error=code[:120])

    def _record(
        self,
        diagnosis: AgentFailureDiagnosis,
        *,
        body: AgentFailureDiagnosisResultBody | None,
        error: str | None,
    ) -> AgentFailureDiagnosisResult:
        with (
            event_context(
                actor_id=diagnosis.actor_id, actor_kind="human", trace_id=diagnosis.trace_id
            ),
            self.repository.transaction(),
        ):
            return self.diagnoses.record(diagnosis, body=body, error=error)
