# Repository Working Agreement

This file is the mandatory entry point for every task. The repository, not chat history, is the
working Source of Truth.

## Start gate

Before editing:

1. Read `docs/baseline/README.md` and apply its Source-of-Truth order.
2. Read `CONTEXT.md`, `docs/PROJECT_STATUS.md` and the active record under `docs/tasks/`.
3. Read the task-triggered baseline/ADR/Figma/contract documents listed below.
4. Inspect branch, status and recent log. Record existing modified/untracked paths as protected.
5. Confirm the requested scope, acceptance criteria, forbidden areas, validation and stop condition.

No edit begins until every intended change is authorized and protected work can remain untouched.

## Canonical pointers

- **Product behavior or scope:** read `docs/baseline/PRODUCT_BASELINE.md`.
- **Domain terms, boundaries or facts:** read `docs/baseline/DOMAIN_MODEL.md` and `CONTEXT.md`.
- **Control Plane, Runtime, adapters, events or persistence:** read
  `docs/baseline/ARCHITECTURE_BASELINE.md`.
- **Page structure, navigation, interaction or Figma:** read `docs/baseline/UI_BASELINE.md`,
  `docs/baseline/FROZEN_UI_RULES.md` and the relevant `docs/frontend/` mapping/audit.
- **Framework, engine, model or middleware choice:** read `docs/baseline/TECH_STACK.md`.
- **Package, image, source pin, license, mirror or upgrade:** read
  `docs/baseline/DEPENDENCY_BASELINE.md` and the authoritative manifests/locks.
- **Release scope or acceptance claim:** read `docs/baseline/V1_DOD.md`.
- **Task execution, Change Request, conflict, Git or handoff:** read
  `docs/baseline/EXECUTION_PROTOCOL.md`.
- **Hard-to-reverse accepted decisions:** read `docs/adr/README.md` and the referenced ADR.

## Source-of-Truth order

P0 Frozen Baseline/ADR > P1 Figma Formal Boards > P2 Contracts/Schemas > P3 Current Code > P4
Mock/Test Data > P5 Model assumptions.

Lower-priority evidence cannot silently redefine higher-priority decisions. If sources materially
conflict, create a `CONFLICT REPORT` and stop before choosing or implementing an interpretation.

## Scope guardrails

- Make only changes authorized by the active task. Preserve unrelated and pre-existing work.
- Treat public Backend Contracts, schemas/migrations, Figma, permissions, architecture, dependency
  status and acceptance criteria as frozen unless the task contains an approved Change Request.
- Keep product/domain logic out of prompts, provider-private types, fixtures and frontend-only
  visibility checks.
- Use existing approved dependencies. Candidate dependencies remain non-consumable until their
  named gate passes; never invent a version, commit, hash or digest.
- Keep secrets, real credentials, customer data, machine-specific paths and internal-only material
  out of the repository.
- Never delete tests or weaken assertions to obtain a pass.

## Work and stopping behavior

Within scope, continue through implementation, relevant tests, documentation and local checkpoint
commits. Stop for an unresolved product/architecture/permission/state conflict, new authority,
protected-path overlap, failed hard gate, unapproved destructive/production operation, or completion
of the active task. Do not automatically start the next phase.

Use the Change Request and stop procedures in `docs/baseline/EXECUTION_PROTOCOL.md`; approval is
limited to the described change.

## Git and validation

- Work on a task branch, stage explicit paths and inspect the staged names/full diff before commit.
- Local checkpoint commits are allowed. Never push, force, rebase, reset, clean, delete or open a PR
  without explicit authorization.
- Keep `.local`, external checkouts, generated evidence and protected dirty paths out of commits.
- Run `python tools/validate_baseline.py` for baseline or `AGENTS.md` changes, plus the existing
  task-appropriate lint, typecheck, test, build, integration, browser and visual checks.
- Report unrun checks and limitations honestly. Automation does not imply human visual approval or
  real integration.

## Completion

Handoff uses only `PASS`, `PASS_WITH_LIMITATIONS` or `FAIL` and includes task, branch, commits,
sources, files, rules, validation, conflicts, limitations and next ready. Stop after handoff.
