# CR-S6-ANALYST-AUTONOMY-002 — Wave-1 rerun findings 9–11

Status: **APPROVED 2026-10-16 by the Human owner: F9-A, F10-A, F11-A.** The Human also asked
for F10-B to be drafted as its own CR; that is a draft only, with no runtime change approved.
F11-B is not requested. Approval is limited to the options named here.
- F11-A is applied to the Wave-1 scoring rules in `ANALYST-AUTONOMY-BASELINE-20261015.md`.
- F9-A and F10-A are implemented by card T1.1 on a task branch from `release/v1`. Follows
[`CR-S6-ANALYST-AUTONOMY-001`](CR-S6-ANALYST-AUTONOMY-001.md) and the Wave-1 rerun recorded in
[`ANALYST-AUTONOMY-BASELINE-20261015`](ANALYST-AUTONOMY-BASELINE-20261015.md) (4/5 PASS,
U5 PASS_DRAFT).

## Current sources

- Guidance restated to the model: `apps/api/agent_platform_api/analyst/guidance.py`
  (`ANALYST_GUIDANCE_VERSION = "analyst-modeling-guidance/1"`). The only status rule is
  "If statuses exist, exactly one is initial."
- TEST readiness: `apps/api/agent_platform_api/business/readiness.py` fact
  `status_model` = `bool(blueprint.statuses)`.
- Runtime required-field check: `apps/api/agent_platform_api/runtime/fields.py`
  `validate_fields` rejects any missing `required` field with `required_business_field`.
  It runs at instance start and again in `runtime/task_action_service.py` on the merged
  fields of every task action.
- Timer nodes compile to `timeDuration` `PT<seconds>S`; TEST has no clock override.

(All paths are on `codex/analyst-autonomy-20261016` @ `2121fe3`.)

## Findings

- **F9 Status model.** Readiness blocks TEST without statuses; the guidance presents statuses
  as optional and propose/executable-check accept a status-less Blueprint. The model only
  discovers it after readiness fails, costing an extra Turn.
- **F10 Required fields filled later.** U5 marked approver-filled fields `required`. Start then
  fails with `required_business_field` because the starter cannot supply them. Every task
  action also re-validates them.
- **F11 Long TEST timers.** A brief with a multi-day wait cannot finish in one acceptance
  session; U5 stopped at the timer.

## Options

### F9

- **F9-A (recommended).** Replace the status rule in the guidance with: "Define the Business
  statuses: at least one, exactly one initial. TEST readiness requires a status model." Bump
  the version to `analyst-modeling-guidance/2`. No contract, runtime or migration change.
- F9-B. Add `status_model` to the shared executable rules so propose rejects status-less
  Blueprints. This changes the A1 contract semantics and is not recommended now.

### F10

- **F10-A (recommended now).** Add a guidance rule: "`required: true` means the person
  starting the Business must supply the field at start. A field first filled by a later task
  stays `required: false`." It ships in the same version bump as F9-A. Runtime is unchanged.
- F10-B (recommended as a separate product CR before V1 acceptance). Make required fields
  phase-aware:
  - at start, require only the required fields that no human task lists in
    `editable_field_ids`;
  - at a completion action on node N, require the required fields in N's
    `editable_field_ids`.

  This changes the runtime contract. It does not affect existing instances, because start
  only becomes more permissive. Real procurement and work-order Businesses need it.

### F11

- **F11-A (recommended).** Acceptance-protocol rule only. A case whose brief requires a wait
  longer than 10 minutes scores `PASS` when all of these hold:
  - the frozen version compiles;
  - deployment and start succeed;
  - the instance reaches the timer wait with the duration the brief asked for.

  Record it as `PASS (timer pending)`. No product change.
- F11-B. A TEST-only "advance timer" administrative command. This needs a new permission
  action, contract and audit entry, so it gets its own CR.

## Impact (F9-A + F10-A + F11-A)

- **Domain/UI/API/schema/dependency:** none.
- **Analyst Turns:** new Turns record guidance version `/2`. Existing Turns keep `/1` and their
  hashes.
- **Security:** none. The guidance carries no Business facts, Roles or users.
- **Rollback:** revert the guidance commit and rebuild. Turns already recorded with `/2` remain
  valid history.

## Validation

1. Unit tests in `apps/api/tests/test_analyst_autonomy.py` assert:
   - version `/2`;
   - the new status rule and the required-field rule are present;
   - the old optional-status sentence is absent.
2. Full Python lint, mypy and pytest; Web suite unchanged.
3. Human-authorized operations:
   - candidate rebuild;
   - API restart via the private launcher (admission window, see the handoff);
   - Wave-1 rerun U1–U5, with real calls capped at 15 and provider attempt limit 1.
4. Record the results in `ANALYST-AUTONOMY-BASELINE-20261015.md`.

## Decision needed

Approve or reject each of F9-A, F10-A and F11-A. Say whether F10-B and F11-B should be
drafted as their own CRs.

## Implementation (T1.1)

- Branch: `codex/analyst-guidance-v2-20261016`, based on `release/v1 @ eeab664`.
- Commit: the single commit containing this record, titled
  `feat(analyst): modeling guidance v2 with required status model and start-only required fields`.
  Its generated commit hash is recorded in the local T1.1 handoff after commit creation.
- Changed files:
  - `apps/api/agent_platform_api/analyst/guidance.py`: version `/2`, 17 rules; split
    the field/status rule and add the approved status and start-only required-field guidance.
    Every other rule retains its exact text and order. `Final` preserves the version constant's
    literal type for mypy.
  - `apps/api/agent_platform_api/analyst/domain.py`: `ModelingGuidance.version` accepts
    both `/1` and `/2`, while its default remains `/1`. Persisted old Turn contexts are
    revalidated when read, so `/1` must remain valid without rewriting their content or hashes.
  - `apps/api/agent_platform_api/analyst/provider_service.py`: new contexts explicitly use
    `ANALYST_GUIDANCE_VERSION` and therefore record `/2`.
  - `apps/api/tests/test_analyst_autonomy.py`: six added tests cover the version, exact
    new rules and count, `/2` serialization round-trip, historical `/1` dictionaries,
    rejection of `/3`, and the actual ProviderAnalystService context through the existing
    in-memory IntegrationCase. Existing test bodies and the default-`/1` assertion are unchanged.
  - `contracts/business-analyst-core.v2.md`: only the modeling-guidance sentence is updated;
    accepted version values become `/1` or `/2`, with new/old Turn behavior stated explicitly.
    The field structure is unchanged.
  - `docs/tasks/CR-S6-ANALYST-AUTONOMY-002.md`: this implementation record.
  - `docs/PROJECT_STATUS.md`: one implementation-summary paragraph.
- Validation: confirmed imports resolve inside this task worktree with the required
  `PYTHONPATH`. Full ruff remains the same 9 diagnostics; full mypy remains the same
  53 diagnostics in 17 files (738 source files checked), compared with a pre-edit run
  at `eeab664`. The specified autonomy test file passes all 20 cases, including the
  six new tests and the existing default-`/1` assertion. `validate_baseline.py`: PASS.
- No full pytest run in the restricted execution sandbox; the reviewer owns that run.
  No rebuild, API restart or real model invocation occurred; those operations belong to T1.2.
  F10-B runtime semantics, migrations, permissions, dependencies and UI are unchanged.
- Reviewer validation: commit `824bbe9`, merged to `release/v1` as `5c3bfb5`. Full pytest
  outside the sandbox (`-m "not integration"`, no test database): 2674 passed, 26 skipped,
  87 E, 5 F. The 68 unique failing IDs equal the `a635d4c` baseline in
  [`BASELINE-FAILURES-20261016`](BASELINE-FAILURES-20261016.md); +6 passes are the new tests.
- Not yet effective in the running API: needs T1.2 (candidate rebuild, restart, Wave-1 rerun).
