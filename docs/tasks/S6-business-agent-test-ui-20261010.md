# Business and Agent TEST lifecycle UI — 2026-10-10

## Authority and start gate

The user delegated completion of the Business and Agent TEST lifecycle through the
existing real pages, with isolated synthetic data/executors and explicit evidence
boundaries. This task owns frontend adaptation to the existing contracts, plus
isolated verification tooling. It does not authorize PROD, real provider calls,
channel delivery, permission changes, contract changes or new knowledge engines.

Baseline: `6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`.
Task branch: `codex/business-agent-test-ui-20261010`.
Work is performed in a separate worktree; the original checkout and branch are not
edited or switched. The integration coordinator retains the historical protected
path/snapshot/archive/lock/backup inventory. Main-checkout dirty and untracked paths
were recorded before work; none is staged or changed here. Both checkouts have no
`.agents` or `.agents/skills` directory.

Sources read: root `AGENTS.md`; baseline README, Product, Domain, Architecture, UI,
Frozen UI Rules, Execution Protocol and V1 DoD; `CONTEXT.md`; historical protected
`docs/PROJECT_STATUS.md`; ADR 0006/0007; S5 Agent/runtime, Business closure and
remediation task records; CR-S5-001; the current real-product-flow repair record;
frontend F9 audit and implementation mapping; Business publication, Agent assembly,
Agent entry, Agent runtime TEST and remediation HTTP v1 contracts. P0 > P1 > P2 >
P3 > P4 > P5 governs every change.

## Ownership and acceptance

- Business: existing capabilities/publication context, exact Frozen source,
  candidate preparation, Query/Action tests, retained evidence, explicit TEST
  publication and disable.
- Agent: existing Builder and TEST contexts, exact published capability assembly,
  Instructions and Extra Knowledge reference editing, freezing, entry policy,
  TEST claim/evidence, explicit availability deployment and disable.
- Validation: permission failures, optimistic revision conflicts, repeat requests,
  lost responses, incomplete prerequisites and non-success states remain visible;
  no response, pending intent or stale evidence can produce a success claim.
- Runtime integration: the coordinator owns `main.py`, `agent/composition.py`,
  local credential composition and `tools/local_acceptance/`. Shared `App.tsx`,
  `http.ts`, `access.ts`, `service.ts`, contracts, migrations and permissions remain
  unchanged in this worktree. New test tools are separately named and isolated.

Local checkpoints are authorized. No push, PR, rebase, reset, clean, production
operation, real credential access or paid request is performed. Stop after this
task's handoff; no automatic next phase.

## Evidence boundaries discovered before implementation

Saving or freezing Extra Knowledge references is supported by Agent assembly v1.
The existing Agent TEST model policy resolver rejects unresolved knowledge with
`agent_knowledge_policy_unresolved`; reference editing does not imply retrieval or
runtime support. Knowledge engine integration remains coordinator-owned.

Agent runtime testing proves only the retained `selected_query` scenario, not all
Actions, real model quality or PROD. Passing TEST does not automatically enable an
entry. Create Agent has no idempotency contract; an unknown create cannot be
silently retried. Query candidate tests also have no idempotency key; Action tests
retain exact intent/key/input and require successful Runtime evidence followed by
separate evidence recording and publication.

## Delivered behavior

The real Business capabilities page now selects an exact Frozen declaration and
prepares its candidate. Query tests record backend evidence. Action tests require
an existing matching TEST deployment or task, explicit Human confirmation, a
retained intent, successful Runtime command readback, and a separate evidence
record. Neither a 202 response nor a successful test automatically publishes.
Publication and disable require explicit actions and canonical readback.

The Agent Builder edits Instructions, exact model/Extra Knowledge references and
channel intent using the existing draft CAS contract. Freeze navigates to the
exact immutable version. The TEST page saves explicit entry selectors, Human
audience and channels, submits a keyed claim, reads retained execution evidence,
and explicitly enables or disables TEST availability. A saved enabled record is
labelled historical persisted state, not proof of current entry admission.

Rejected writes preserve editable input. Uncertain configuration/availability
writes use read-only recovery. Action and Agent TEST recovery store opaque
provenance and input fingerprints in same-tab session storage, never input text or
tokens. Users re-enter original input to recover the original key; a new config
requires an explicit choice retaining the old unknown envelope. Concurrent
revision conflicts preserve input and require explicit comparison/reconfirmation.
Identity changes and unmounted requests cannot update the active session.

## Validation and evidence

Final full web validation passed: 119 Vitest files / 1,454 tests, ESLint with zero
warnings, nonincremental TypeScript, and Vite build. The build retains the existing
large-chunk advisory. The 122 focused lifecycle tests are included in that total.
The fixture has 14 passing isolation tests; Ruff, scoped mypy and the baseline
validator pass. The F9 anti-drift self-test passes as a guard self-test only.
Independent code review found no remaining P1/P2 findings. Screenshot inspection
confirmed the private three-column layout and long-hash wrapping; this is not
human Figma sign-off or complete responsive acceptance.
All generated logs, browser screenshots and source/artifact hashes remain ignored
under `.local/test-lifecycle/`, `.local/test-lifecycle-browser/` and
`.local/frontend-f9-antidrift/`; they are not repository deliverables.

The separately named fixture runs real PostgreSQL, platform HTTP services and the
locked Linux Gateway payload
`e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672`.
It uses synthetic identity, model and Workflow execution ports; it never loads a
real credential file. It rejects inherited operational configuration and only
creates uniquely named, loopback-bound ephemeral containers using approved pinned
images with `--pull=never`. No shared database or existing profile is used.

Real HTTP smoke covers 401/403, missing evidence, candidate/publication/freeze
idempotency, concurrent draft 200/409, stale configuration, changed-input key
conflict, missing deployment result, and actual response-body loss followed by
same-key Action/Agent recovery. Actual App Chrome covers Query publication,
Agent create/assembly/configure/freeze/test/enable/disable, a fresh synthetic login
reading retained evidence, Action start/command/evidence/publication, publication
disable and a separate ungranted Human's 403. A separate transport-fault browser
suite exercises UI denial, lost response, conflict and unproven/pending outcomes;
that suite is labelled as transport-double evidence, not backend integration.

The final full App browser artifact is
`real-api-20261010015613609-756ec9ca`; the transport-fault artifact is
`transport-20261010015600064-8da39d1c`. Both record zero page errors/external
requests and unchanged sources during their run; the real run records 44 stable
build hashes. A later narrow Business Action rejection/storage-exception guard
was verified with two regression tests and the full web suite/build; the browser
suite was not repeated for that exception-only change. The real HTTP report is
`http-concurrency-loss.result.json`. All owned fixture services exited normally;
the final cleanup record confirms zero remaining owned containers and no
persistent test volumes.

Reproduction uses existing approved Node/Python dependencies. From `apps/web`,
run `vitest run`, `eslint . --max-warnings 0`, `tsc --noEmit --incremental false`
and `vite build`. For the real App fixture, build to a dedicated output directory
with `VITE_DATA_MODE=api`, then run `tools/test_lifecycle_fixture.py --frontend
<api-dist> --gateway-install <verified-install> --port <free-loopback-port>` with
`PYTHONPATH=.:apps/api:apps/api/tests:services/workflow-adapter`. Run
`tools/test_lifecycle_http_smoke.py --origin <origin>` against that fixture. The browser
runner is `tools/frontend-test-lifecycle-browser.cjs`; provide explicit
`PLAYWRIGHT_MODULE`, `CHROME_EXECUTABLE`, and either
`TEST_LIFECYCLE_API_ORIGIN`/`TEST_LIFECYCLE_FRONTEND_DIST` or a dedicated
`TEST_LIFECYCLE_FIXTURE_PORT`. Use a clean environment and fresh isolated Chrome.
The fixture must be stopped normally to release its owned resources.

## Remaining gates and handoff

- Extra Knowledge supports reference editing and freezing only. Retrieval and
  knowledge policy execution remain an explicit runtime blocker.
- Agent passed evidence covers only `selected_query`; an Action-only Agent has
  no supported pass path in the current contract. Business Action start is
  independently exercised; all task-action combinations are not browser-proven.
- Business authoring/declaration/freeze and Workflow deployment use their
  existing owning flows. This task does not add a Workflow deployment UI.
- Same-tab storage recovery is not a cross-device or cross-tab recovery service.
  Query tests have no keyed request or independent evidence GET contract.
- Real IdP/model quality/Flowable/knowledge retrieval/channel delivery, PROD,
  third-business acceptance and human visual approval are not claimed.
- The coordinator's production runtime composition patch is separate. This
  fixture uses the existing explicit runtime-service injection point; integrating
  both commits still needs coordinator-owned combined validation.

No frozen contract, migration, permission rule, shared runtime composition or
protected path changed. No unresolved Source-of-Truth conflict was found. The
next ready action is coordinator review/cherry-pick and combined validation; this
window stops after its local checkpoint handoff.
