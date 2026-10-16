# S6 Analyst autonomy implementation — CR-S6-ANALYST-AUTONOMY-001 (2026-10-16)

Authority: CR-S6-ANALYST-AUTONOMY-001, approved by the Human owner on 2026-10-16 for
A1, A2, A3, A4, A4b and A5. The CR and the Wave-1 baseline are recorded on
`codex/backend-closure-20261015` (`docs/tasks/CR-S6-ANALYST-AUTONOMY-001.md`,
`docs/tasks/ANALYST-AUTONOMY-BASELINE-20261015.md`). Task branch
`codex/analyst-autonomy-20261016` from `codex/agent-intent-real-provider-20261015` @ `1720029`.

Status: **A1–A4b IMPLEMENTED; A5 STOPPED (needs a Frozen UI Rules extension); Wave-1
rerun on `d96c4e7`: 4/5 `PASS`, 1 `PASS_DRAFT` (was 0/5).**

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
  idempotent and never adds a Role, user, field or action. Only Analyst proposals
  (`propose(..., normalize=True)`) are normalized; direct proposals keep the S2 rule
  that a reused workflow revision is refused.
- **A4 / A4b closed-loop failure.** The DSH validator returns completed-but-invalid text as
  structural `content_rejected`; the receipt stays `passed`. Content rejection and every
  non-revision propose `ModelingError` end the Turn `failed` with `failure:{code,problems}`
  and one assistant feedback message, which the next Human Turn carries in
  `conversation_history`. Messages never echo model values or union tags. No automatic
  retry; one provider call per Human message.
- **A4-M persistence (amendment, approved 2026-10-16).** The first real-model rerun stranded
  a U2 Turn in `generating` / `result_pending`: the failed-Turn transaction was refused by
  the database. A disposable-PG test showed two guards in order — `0041`
  `analyst_failure_guard` (failed payload must equal the generating payload, so `failure`
  is refused) and `0035` `analyst_message_guard` (assistant messages only for `questions` /
  `proposal`). Additive migration `0074` widens both to exactly one object-valued
  `failure` on the provider Turn's single `generating` -> `failed` transition plus one
  assistant feedback message; down refuses retained failures. Runner
  `persistence/analyst_feedback_migrations.py`; tests in
  `tests/test_analyst_provider_postgres.py`.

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
- A4-M round, full API suite against the disposable PostgreSQL: 3 failures, none from this
  CR. `test_local_test_admin_grant_plan` fails identically at `1720029`;
  `test_local_acceptance_postgres` needs a private evidence file absent from the worktree.
  The third, `test_workflow_revision_cannot_be_reused_for_different_artifact`, was a
  regression from the A3 revision bump and is fixed by the Analyst-only `normalize` flag.
  The three DSH integration files error without the OS isolation driver. Afterwards the
  business, Analyst and runtime-modeling suites pass in full. The provider-Analyst PG
  fixture admission now allows 16384 input bytes (was the shared ledger's 4096; the A2
  context is about 4.5 KB); no assertion changed.

## Limitations

- Guidance text is maintained next to the shared checker, not generated from it.
- Historical Drafts are not rewritten; normalization applies to new proposals only.
- The real-model Wave-1 rerun result is recorded in the baseline task document. Open
  findings there, not addressed here: readiness requires a status model that the
  guidance does not mention (3/5 cases needed one extra generic round); runtime start
  requires every required field, including fields only a later task edits (U5); a
  7-day TEST timer cannot complete in-session.
