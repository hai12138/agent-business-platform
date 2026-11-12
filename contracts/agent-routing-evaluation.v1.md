# Agent routing evaluation v1

Authority: CR-PLATFORM-SIMPLIFY-001 step 5d-1. Additive; existing agent runtime test contracts are unchanged.

## Purpose

Batch-check whether an agent's intent routing selects the expected capability for sample utterances.
Each case is one real intent-classification model call through the agent's exact resolved binding
(`agent_runtime` / `intent_classification` / TEST). No Query is prepared or executed, no Action is
offered, and nothing is published or enabled.

## HTTP

- `POST /v1/agent-runtime-configurations/{id}/routing-evaluations` -> 202 `AgentRoutingEvaluationRun`.
  Body `{expected_configuration_revision, channel: web|h5, cases[1..50]{utterance (<=2000, canonical
  text), expected_publication_id|null}, idempotency_key}`.
  Admission equals `POST .../tests` (test entry, revision, knowledge, exact model policy, capability
  currency). Rejections: `routing_evaluation_duplicate_utterance`,
  `routing_evaluation_positive_case_required`, `routing_evaluation_expected_capability_invalid`,
  `routing_evaluation_source_mismatch`, `routing_evaluation_idempotency_conflict`.
- `GET /v1/routing-evaluations/{id}` -> `AgentRoutingEvaluationReadback {run, results, summary, state}`;
  requires `agent_test_runtime/read` on the agent version and the requesting Human.
- `GET /v1/agent-runtime-configurations/{id}/routing-evaluations?limit&offset` -> the caller's own runs,
  newest first, `{run, summary, state}`.

## Execution

A trusted worker (never HTTP) runs `AgentRoutingEvaluationWorker.run(run_id)`: per case, replay
admission, create a `candidate_test` conversation and message
(`routing-eval:{run_id}:{index}`), verify the exact model evidence, call `ConversationRouting.run`.
Recorded cases are skipped on resume. An exception becomes an `error` result carrying only a stable
code (`AgentError` code or `routing_failed`), never provider text, and the next case proceeds.

## Verdict (deterministic)

- Expected capability: `passed` iff outcome `single_match` and selected == [expected].
- No expectation (negative): `passed` iff outcome is `no_match` or `clarification_required` and nothing
  is selected.
- Anything else `failed`; exception `error`.

`summary`: total, passed, failed, error, pending, `by_capability[{publication_id,total,passed}]`,
`negatives{total,passed}`. `state`: pending (no results), running, completed (all cases recorded).

## Persistence (migration 0083, schema `platform_agent`)

`routing_evaluation_runs`, `routing_evaluation_results` (unique run+case), `routing_evaluation_outbox`
(`runtime.routing_evaluation_requested|case_recorded|completed`). All immutable (update/delete/truncate
rejected). Guards: run source equals the pinned configuration/agent version/capabilities; result
actor, trace and run hash match the run, `case_index` is inside the run's cases, and conversation,
turn and response belong to the run's actor and agent version.

## Cost and limits

Every case is a billed provider call; at most 50 cases per run. Provider limits (rpm, daily tokens) of
the bound model policy apply per call.

## 5d-2: model-generated cases (CR-PLATFORM-SIMPLIFY-001 step 5d-2)

Generates the case table for a routing evaluation with one call to the business analysis model. It
never runs an evaluation and never invokes a capability.

### HTTP

- `POST /v1/agent-runtime-configurations/{id}/routing-case-generations` -> 202
  `AgentRoutingCaseGeneration`. Body `{expected_configuration_revision, channel: web|h5,
  positives_per_capability (1..5, default 3), negative_count (0..10, default 4), idempotency_key}`.
  Admission equals the 5d-1 admission; additionally the `business_analysis` model default must exist
  with a current usage approval for purpose `business_analysis`, otherwise
  `routing_case_generation_model_unavailable`. `capabilities x positives + negatives <= 50`
  (`routing_case_generation_count_invalid`). Other codes: `routing_case_generation_source_mismatch`,
  `routing_case_generation_idempotency_conflict`.
- `GET /v1/routing-case-generations/{id}` -> `{generation, result|null, state: pending|completed|failed}`;
  requires `agent_test_runtime/read` on the agent version and the requesting Human.
- `GET /v1/agent-runtime-configurations/{id}/routing-case-generations?limit&offset` -> the caller's own
  generations, newest first.

### Execution

A trusted worker runs `AgentRoutingCaseGenerationWorker.run(id)`: replay admission, re-resolve the
model (a change of default model, approval or approver stores
`routing_case_generation_model_changed` and makes no call), build the minimised prompt, make at most
one provider call (no retry), validate, store one immutable result. Execution profile
`routing-case-generation/1` (pool `platform_ai`, task `business_modeling`, binding `business_modeling`,
context `routing-case-context/1`), 4096 output tokens, 120 s, 131072 input / 65536 output bytes.
Provider claim source `routing_case_generation`; claim id = source id = generation id. The usage
approval approver is the execution actor; the requesting Human is the claim requester.

Prompt `routing-case-prompt/1` carries only: business name/description, capability
publication_id/name/kind/description/business_name, `positives_per_capability`, `negative_count`.
Output `{"positives": [{"publication_id": UUID, "utterance": str}], "negatives": [str]}`.

### Platform validation

publication_id must belong to the agent version; utterances are trimmed, 2-200 characters and unique
across the output; each capability is truncated to `positives_per_capability` and negatives to
`negative_count`. Fewer valid positives for any capability or fewer negatives than requested fails the
whole result with `routing_case_generation_output_invalid`. Only stable codes are stored
(`routing_case_generation_failed` for any other failure); provider exception text is never stored.

### Persistence (migration 0084)

`platform_agent.routing_case_generations`, `routing_case_results` (one per generation) and
`routing_case_outbox` (`runtime.routing_case_generation_requested|completed`), immutable. Adds source
`routing_case_generation` to `claim_source_check` and extends `source_guard` at four anchors: admission
profile check, openai-compatible chat context allow-list, source/profile pairing, and the claim branch
(request exists for the requester, has no result, business_analysis default and a current
`business_analysis` approval by the pinned approver on the pinned registry).

## Readback analysis, instruction repair and release gate (5f)

- `GET /v1/routing-evaluations/{id}` results add `presented_publication_ids` (routing claim `allowed` for the
  result's turn; empty without a turn) and `category` (`passed`, `capability_unavailable`, `not_recognized`,
  `clarification`, `wrong_capability`, `negative_matched`, `error`), derived server-side and never stored; no
  model clarification text is returned.
- `POST /v1/routing-evaluations/{run_id}/repairs` (`idempotency_key`; run owner only, run completed, at least
  one failure in `not_recognized/clarification/wrong_capability/negative_matched`), `GET` the same path (list),
  `GET /v1/instruction-repairs/{id}`. One provider call per request under profile `agent-instruction-repair/1`
  (`business_analysis` default model and approval; claim source `agent_instruction_repair`). The result stores only
  `instruction` (1-4000) and `rationale` (<=500) or an error code. Migration 0086 adds the immutable tables and
  the admission guard branch. A repair never changes the agent; the client applies it through the existing agent
  draft, freeze and test-entry APIs.
- Release check `routing_evaluation_passed` (`release_governance/source.py`): the latest completed run for the
  candidate's agent version (same version id and hash, any actor) needs pass rate >= 90% (platform constant),
  every capability of the version with at least one positive case and at least one negative case. The check
  carries `rate_percent`, `observed_at`, `uncovered_publication_ids`, `has_negative`.

## Failure diagnosis (5g)

- `POST /v1/routing-evaluations/{run_id}/diagnoses` `{idempotency_key, preparation:[{case_index, code}]}`;
  `code` is closed: `prepared | action_not_offered | step_unreachable | environment |
  intervention:<runtime error code, <=64 chars>`. `GET` the same path lists, `GET /v1/failure-diagnoses/{id}`
  reads. Run owner only, run completed, at least one non-passed result, one unfinished diagnosis per run
  (`failure_diagnosis_in_progress`, 409).
- Platform pre-classification: `capability_unavailable` with `action_not_offered | step_unreachable |
  intervention:*` is class `flow`; other `capability_unavailable` and every `error` is class `environment`;
  `not_recognized | clarification | wrong_capability | negative_matched` go to one model call under profile
  `routing-failure-diagnosis/1` (claim source `routing_failure_diagnosis`, `business_analysis` default model and
  approval). If nothing needs the model (environment only) no provider admission is made and the result is
  stored immediately.
- Result: per-case `{case_index, class(corpus|instruction|capability|flow|environment), reason}` (platform
  classes included), `corpus_fixes`, `instruction`, `capability_fixes`, `flow_request`, or an error code.
  Migration 0087 adds the immutable tables and the admission guard branch.
- Evaluation cases accept an optional `rewritten_from` (original utterance; absent from stored payloads when
  null). The release gate's "every capability has a positive case" counts only cases without it; the pass rate
  counts all cases.

## Follow-up, conversation view and manual judgement (CR 5m, migration 0088)

- Cases accept an optional `follow_up` (<=2000, trimmed; absent from stored payloads when null, so existing run
  hashes are unchanged). When a positive case's first outcome is `clarification_required` and `follow_up` is
  present, the worker sends it as the next message of the same test conversation (turn key
  `routing-eval:{run}:{index}:follow-up`), routes it in the same evaluation mode and records
  `follow_up_turn_id`, `follow_up_response_id`, `follow_up_response_hash`, `follow_up_outcome`,
  `follow_up_selected_publication_ids`. Verdict `passed_after_follow_up` iff the second turn is a unique
  `single_match` of the expected capability; otherwise `failed` (category stays `clarification`). One extra model
  call at most.
- Readback per result: `verdict_effective` in `passed | passed_after_follow_up | manual_passed | failed | error`
  and the active `override`. Summary adds `passed_after_follow_up` and `manual_passed`; `passed` includes both.
  The release gate uses effective verdicts (the coverage rule is unchanged) and its check payload carries
  `manual_passed` when it is non-zero.
- `GET /v1/routing-evaluations/{id}/cases/{index}/conversation`: initial, follow-up and chat turns in order
  (`kind`, `user_text`, `state`, `response_text`, `outcome`, `selected_names`, `clarification`). Run actor only,
  run completed.
- `POST .../cases/{index}/messages {text, idempotency_key}` (202): creates a turn in the case conversation plus an
  immutable link row (`routing_evaluation_chat_turns`); the worker kind `evaluation_chat` routes it (one model
  call, intent only, shared-latch evaluation mode). A second message while a chat turn of the case is pending is
  rejected (`routing_evaluation_chat_pending`, 409). It never changes a verdict.
- `POST .../cases/{index}/override {action: pass|revoke, reason<=500, idempotency_key}` (201): immutable records in
  `routing_evaluation_overrides`; `pass` only for a case whose automatic verdict is `failed`/`error` and that has no
  active pass, `revoke` only an active pass (`routing_evaluation_override_not_allowed`, 409). A revoke restores
  the automatic verdict. Outbox operations `runtime.routing_evaluation_override_recorded` and
  `runtime.routing_evaluation_chat_turn_added`.
