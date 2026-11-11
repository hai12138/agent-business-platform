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
