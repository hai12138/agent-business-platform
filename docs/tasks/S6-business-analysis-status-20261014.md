# S6 Business analysis terminal observation

Status: in progress. Base `05eab99`; branch `codex/deepseek-connection-20261012`.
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
