# Execution Protocol

## Start every task

1. Read root `AGENTS.md`.
2. Read `docs/baseline/README.md`, then the baseline files/ADRs triggered by the task.
3. Read `CONTEXT.md`, `docs/PROJECT_STATUS.md`, the active task record and relevant Figma/contract
   mappings.
4. Inspect `git status --short --branch`, current branch and recent log before changing anything.
5. Record pre-existing modified/untracked files as protected work. Never stage, rewrite or clean
   them unless the active task explicitly owns them.
6. Confirm task scope, acceptance criteria, forbidden areas, validation and stopping condition.

The start check is complete only when every intended edit maps to explicit authorization and every
protected path has a preservation strategy.

## Source-of-Truth order

Apply P0 Frozen Baseline/ADR > P1 Figma Formal Boards > P2 Contracts/Schemas > P3 Current Code > P4
Mock/Test Data > P5 Model assumptions. A lower source never silently overrides a higher one.

## Allowed autonomous work

Within an authorized task, Work may inspect repository evidence, make the smallest changes needed
for the acceptance criteria, add/update relevant tests and documentation, run existing validation,
and create scoped local checkpoint commits. Ordinary missing implementation behind an already
approved contract is work, not permission to redesign the contract.

## Actions requiring a Change Request

Before changing any frozen product rule, domain boundary, architecture choice, permission model,
public Backend Contract, schema/migration, Figma formal board, technology/dependency status, hard
gate, V1 DoD or acceptance criterion, prepare a Change Request and stop for approval.

A Change Request includes:

- requested rule/decision and exact current source;
- reason and user/business outcome;
- affected domain, UI, API/contracts, schemas/data, dependencies, security and operations;
- compatibility/migration and existing-version/instance impact;
- options and recommendation without applying it;
- validation, rollout and rollback plan;
- baseline, ADR, mapping and test evidence to update after approval.

Approval is scoped to the described change. It does not authorize adjacent redesign.

## Standing local deployment authorization — 2026-10-14

The Human explicitly authorized Codex to perform the minimum local deployment and API
restart after each authorized product-code change passes its relevant validation.
Do not ask again for that same local operation. Prepare exact artifacts and rollback,
check for in-flight work, preserve protected changes, and verify loaded hashes, health
and retained data afterward. A documentation-only checkpoint does not require a restart.
This does not authorize production publication, whole-tree loading, migrations,
account/credential changes, automatic supplier requests or renewal of expired manual
test windows. Report development, offline validation, local deployment, real-chain
acceptance and customer delivery separately.

## Mandatory stop conditions

Stop and report before implementation when:

- P0, Figma, contract/schema or existing behavior has a material unresolved conflict;
- scope/acceptance requires a new product decision or expansion;
- a requested operation would touch protected user work;
- a required real credential, external owner action, production operation or destructive action lacks
  explicit authorization;
- a dependency is candidate/unverified or its gate has not passed;
- validation reveals an architecture, authorization, data-loss, migration or security failure;
- work would require inventing a pin, contract, schema, permission, Business Role or product CTA;
- continuing would exceed the active task's completion boundary.

For a source conflict, write a `CONFLICT REPORT` with exact references, affected behavior, risk,
options and decision needed. Preserve all sources and do not pick a winner.

## Git and checkpoints

- Use a task branch. Keep commits local unless the user explicitly authorizes push.
- Never push automatically. Do not open a PR or start the next task automatically.
- Stage explicit paths only. Review `git diff --cached --check`, staged file names and the complete
  staged diff before each commit.
- Keep checkpoints scoped and describe the achieved invariant/evidence, not elapsed activity.
- Do not amend, rebase, reset, clean, force, delete branches or discard changes unless explicitly
  authorized for exact targets.
- Do not include `.local`, generated evidence, credentials, external checkouts or protected dirty
  paths in commits.
- After each checkpoint, verify protected changes remain present and unstaged.

## Validation

Run the narrowest relevant checks during work and the full existing task-appropriate suite before
handoff. Baseline/doc changes run `python tools/validate_baseline.py`; repository validation remains
the existing lint, typecheck, tests and build. Run integration/browser/visual gates when the change
can affect them and record anything not run honestly.

Green automation is not permission to claim product acceptance, visual approval or real integration.
Use the evidence states in `V1_DOD.md`.

## Completion and handoff

Stop when the authorized task is complete. Report TASK / STATUS / BRANCH / COMMITS / source
documents read / files changed / frozen rules captured / Source-of-Truth order / execution protocol
/ validation / conflicts / limitations / next ready. Overall status is exactly `PASS`,
`PASS_WITH_LIMITATIONS` or `FAIL`.

`PASS` means all authorized acceptance and required validation passed. `PASS_WITH_LIMITATIONS` means
the authorized work passed but explicitly bounded evidence or external gates remain. `FAIL` means an
acceptance criterion failed or a blocking conflict prevented completion.
