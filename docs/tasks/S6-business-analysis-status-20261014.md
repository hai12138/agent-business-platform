# S6 Business analysis terminal observation

Status: **PASS_WITH_LIMITATIONS**. Base `05eab99`; code checkpoint `ba9a2f6`;
branch `codex/deepseek-connection-20261012`.
Codex is the sole implementation/release owner; Cursor is inactive.

## Scope and evidence

The Human reports a continued analysis spinner and looping API reads after clicking.
This task repairs that observable defect without another provider dispatch. Existing
AGENTS, canonical README, CONTEXT, Architecture/UI/Execution/DoD baselines, Analyst v1,
model configuration v2 and the dialogue recovery record apply. Existing local minimal
load/restart permission continues; no quota, window, credentials, account permission,
migration, automatic retry or real Proposal confirmation is authorized.

Finite read-only reconciliation at 11:15 Beijing finds two new independent Turns and
two provider claims/completions. The first completion is blocked and its Turn failed.
The second completion became unknown after about 30 seconds; its Turn remains
generating with no Proposal. Draft remains revision 1. There is no evidence of infinite
provider dispatch. The frontend polls pending Turn and messages every 750 ms forever.
Do not infer the historical provider root cause from the coarse unknown diagnostic.

The existing worker deliberately preserves generating when current authorization or
application of a result cannot be established. A ledger completion and an applied
Business result are different facts. Reading them must not rewrite the Turn or ledger,
invent failure/success, release reservations or permit a second dispatch.

## CR-S6-BUSINESS-STATUS-001 and exact scope

The Human's defect report authorizes a bounded read-only status supplement and finite
polling. GET `/v1/analyst-conversations/{id}/turns/{turn_id}/execution-status` checks
the existing Human/Business-read/exact-owner boundary and exact retained provider
job/admission/claim/completion associations. It returns only finite state, diagnostic
and time fields; it does not read a Key, invoke, confirm, mutate or recover work.
Unknown, blocked and passed-but-not-applied receipts stop the analysis spinner with
honest distinct wording. Old unstarted accepted work retains its explicit continuation.

The browser uses bounded backoff, a 60-second observation budget, and a manual single
read after that budget. React rerender or accepted→generating cannot renew the budget.
Unknown/generating/result-pending cannot submit another message or invoke. Missing
status services, denied reads and association conflicts remain visible; no mock fallback.

Backend writer: Analyst API, new execution_status projection, exact middleware route
and tests. Frontend writer: Analyst adapters/contracts/mock, useAnalystInterview,
BusinessWorkspace and focused tests/fixture. Independent review owns only a new offline
worker-observation regression, and finite private first-cause observations immediately
before current-state/credential callback errors are folded in ProviderExecutionService.
That observation changes no eligibility, exception, Turn, receipt or retry semantics;
it records only validated IDs, finite stage/class and elapsed time. A bounded optional
local sink stores no exception text, URLs, request bodies, credentials or model output.
Root owns public contract, task/status, exact release
helpers and review. All pre-existing 31 W04 and main 66 paths remain protected.

## Validation, rollback and stop

Reproduce >60 seconds of infinite reads and the missing unknown projection before
repair. Cover exact owner/association, all finite ledger states, zero writes/dispatch,
budget exhaustion, manual read without a new loop, terminal completion, route/session
changes and late reads. Run scoped tests/lint/typecheck/build and isolated browser
checks. Minimal candidate overlays the previously verified dialogue release only.
No real model call is part of validation.

Rollback restores exact previous Web bytes and an API containing the corresponding
previous read routes while closing new model dispatch. It does not reset any Turn,
receipt, Draft, quota or protected work. Stop after verified local loading and truthful
display of this existing attempt; do not ask the Human for another blind paid retry.
Real Proposal/confirmation/Draft/restart closure remains unpassed.

## Reviewed result and local loading

Only the 21 explicit code/test/contract/task/status paths in `05eab99..ba9a2f6` were
committed. No W04 candidate was staged. Cross-review found an overly strict completed
diagnostic decoder and cancelled/unknown wording overlap; both were repaired and their
regressions passed before freezing the candidate. No unresolved contract conflict remains.

The original hook red cases demonstrated 83 Turn reads in 60 seconds and no execution
status query. The repaired hook stops on the retained terminal receipt, on read errors,
or at the shared 60-second budget, with at most 12 rounds and 2/4/8-second backoff.
Manual reads never restart that budget or invoke a model. Reload reads retained data;
it is not evidence that an unknown provider request succeeded.

| Validation | Evidence / outcome |
| --- | --- |
| New status boundary | 39 cases: real middleware/owner checks, exact associations, state/time/diagnostic and zero dispatch/writes |
| Callback failure characterization | 24 cases: current-state/credential phases, six finite causes, sink success/failure; original execution outcomes retained |
| Exact candidate DSH/platform | OS deny-network plus blocked database entry points: 448 passed, six existing Pydantic fixture warnings |
| Exact candidate API | Eight focused status/discovery/preflight/qualification/credentials/observer/diagnostic files: 305 passed under OS deny-network |
| Exact candidate frontend | Seven Analyst hook/HTTP/mock/preview/resume/review/UI files: 155 passed |
| Static checks | Scoped Ruff, format, mypy, ESLint, TypeScript, diff check and baseline validator pass |
| Build | Vite passed; existing large-chunk warning remains |
| Isolated Chrome | Natural paragraphs, retained dialogue, visible 403/503, explicit synthetic Proposal confirmation, unknown spinner/query stop and manual GET-only pass; visual screenshot inspected |
| Local switch safety | 11 synthetic failure/rollback cases; two bounded private sink tests pass |

The release overlays only five API and six Web sources on the previously verified
`c0782fd` dialogue release. Its ignored exact manifest includes every candidate byte,
approved existing DSH artifact and helper hashes, unchanged scope/policy hashes and
exact previous Web rollback bytes. No development-tree deployment, dependency install,
migration, account change or quota/window renewal occurred.

At 11:34:40 Asia/Shanghai the approved minimum local switch passed. API health and
Web proxy health are 200; anonymous protected reads remain 401; raw/compiled Web
resources match the reviewed sources. Web process was retained. Non-sending startup
qualification confirms the existing real connection passed and the unchanged scoped
approval expiry at 13:49:46. Startup dispatch count is zero.

Read-only before/after comparison matches all retained facts, including two messages,
two Business Turns, the latest unknown completion plus generating Turn, seven total
admissions/claims/completions, Draft revision 1, zero Proposals and zero confirmations.
Both the 31 W04 and 66 main protected paths are unchanged. Private evidence is retained
under the ignored task directory; no credentials, request text or provider output are
included in the repository or diagnostic sink.

Development: complete for this repair. Automated tests: passed. Local deployment:
loaded. Real Business chain: not passed. Customer delivery: not passed. The authenticated
Human page was not controlled in this task; browser evidence is isolated synthetic UI.
The historical unknown's exact cause is still unproven, and Darwin does not prove Linux
ARM/AMD. Next ready: inspect finite first-cause evidence and reproduce the specific
provider failure offline before deciding on any further Human request. Do not reset or
retry this unknown Turn. This bounded task stops here.
