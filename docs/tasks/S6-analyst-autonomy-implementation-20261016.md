# S6 Analyst autonomy implementation — CR-S6-ANALYST-AUTONOMY-001 (2026-10-16)

Authority: CR-S6-ANALYST-AUTONOMY-001, approved by the Human owner on 2026-10-16 for
A1, A2, A3, A4, A4b and A5. The CR and the Wave-1 baseline are recorded on
`codex/backend-closure-20261015` (`docs/tasks/CR-S6-ANALYST-AUTONOMY-001.md`,
`docs/tasks/ANALYST-AUTONOMY-BASELINE-20261015.md`). Task branch
`codex/analyst-autonomy-20261016` from `codex/agent-intent-real-provider-20261015` @ `1720029`.

Status: **A1–A4b IMPLEMENTED; A5 STOPPED (needs a Frozen UI Rules extension); Wave-1
rerun pending.**

## Implemented

- **A1 shared executable rules.** `business/executable.py` holds the TEST compile rules
  formerly inside `runtime/graph.py` / `runtime/compiler.py` (graph and BPMN subset,
  capability-node bindings, Human Task actions/assignment). `compile_workflow` calls
  `require_executable`; `ModelingService.propose` rejects a candidate with
  `proposal_not_executable` plus `problems`; readiness adds `workflow/executable`, so
  `test_ready` implies the same rules. Read-only `GET /v1/businesses/{id}/executable-check`
  (modeling `read`) runs the deploy rules, including plugin qualification, without a
  deployment row.
- **A2 context.** Provider Analyst context /1 gains optional `role_catalog` (≤100 Roles from
  the same Role search the conversation already uses: id, version, name) and
  `modeling_guidance` (`analyst-modeling-guidance/1`, 15 platform rules). Both are
  excluded when absent, so old context hashes are unchanged. The JSON schema sent to the
  model is unchanged; the guidance travels as the structured object the CR allows instead
  of restored schema descriptions. The optional Capability catalog was not added because
  Capability runtime is not enabled for this TEST path.
- **A3 normalization.** `analyst/normalization.py` (Human Task assignment/action shapes
  before typed validation) and `business/normalization.py` (owned BPMN subset, flow
  conditions stripped, timer literal pinned, `role_need` derived from referenced Roles,
  workflow revision bumped when reused with different content). Every rewrite is
  idempotent and never adds a Role, user, field or action.
- **A4 / A4b closed-loop failure.** The DSH validator returns completed-but-invalid text as
  structural `content_rejected`; the receipt stays `passed`. Content rejection and every
  non-revision propose `ModelingError` end the Turn `failed` with `failure:{code,problems}`
  and one assistant feedback message, which the next Human Turn carries in
  `conversation_history`. Messages never echo model values or union tags. No automatic
  retry; one provider call per Human message.

Contracts: `contracts/business-analyst-core.v2.md`, `contracts/business-modeling.v2.md`,
`contracts/dsh-model-host.v1.md`; baseline: `docs/baseline/ARCHITECTURE_BASELINE.md`.

## A5 stop

`docs/baseline/FROZEN_UI_RULES.md` (Formal action discipline) requires a formal board/spec
or P0 rule for every primary CTA. No board defines a Designer TEST workflow-deploy action or
a Business Role `business_capability` policy editor, and the CR itself says to stop if A5
needs a CR against Frozen UI Rules. A5 therefore needs a separate P0 rule extension (like
CR-S2-001) before implementation. The Wave-1 protocol deploys through the API, so the rerun
does not depend on A5. A4 needs no Web change: the existing decoder ignores the additive
fields, a failed Turn with a completed receipt does not block sending, and the feedback is
rendered as an ordinary assistant message.

## Validation

- `ruff check` / `ruff format --check` clean for every changed Python file (the validator's
  E402/I001 findings are identical to the pre-change file).
- `mypy` (strict, package and tests): no new errors versus `1720029` (539 pre-existing
  errors in 35 unrelated test files).
- `pytest -m "not integration"` over `apps/api/tests`: no failures; only the three DSH
  integration files error because the OS-isolated `dsh_integration_tools` driver is not
  available locally (same as the baseline). The new host integration test
  `test_host_completed_invalid_content_fails_turn_with_structure_only_feedback` therefore
  did not run locally.
- New `tests/test_analyst_autonomy.py` (12 test functions) and the updated continuation tests pass.

## Limitations

- Guidance text is maintained next to the shared checker, not generated from it.
- Historical Drafts are not rewritten; normalization applies to new proposals only.
- The real-model Wave-1 rerun result is recorded in the baseline task document.
