# W11-a — minimal Business generation chain

Status: PASS_WITH_LIMITATIONS. Sole writer on `codex/deepseek-connection-20261012`;
start HEAD `1301e3f`. This package is isolated source and synthetic validation,
not a deployed or real-Provider acceptance claim.

## Authority and boundary

Continue the approved minimal Phase 1 Business journey: created Draft, synthetic
Provider Proposal, explicit Human confirmation, durable Revision and refreshed
detail. Preserve AGENTS, frozen baselines, the Business Analyst contract and the
existing Business/Analyst/Provider seams. No new Core, JSON protocol, dependency,
schema, permission or Figma change. No real Key read, Provider call, budget renewal,
target Business database write, service switch, deployment, push or merge.
The root worktree's pre-existing dirty paths remain protected and untouched.

## Observed seams and change

- The existing service chain already created a metadata-only Draft, retained an
  accepted Turn, committed Provider preparation, consumed a receipt-bound typed
  Interview into a pending Proposal, and required an exact Human confirm command.
  The missing evidence was one isolated PostgreSQL test continuing a synthetic
  Provider response through confirmation, a new Revision and fresh repository
  reads. The new test also checks duplicate confirmation, stale revision, terminal
  proposal behavior, and unresolved Role/Enterprise Capability facts. Synthetic
  output remains injected at the test transport; it is absent from customer code.
- `useAnalystInterview` previously checked current login/model around asynchronous
  send but did not check the selected Business URL. A late qualification or
  invoke response after switching Business could update the wrong view or
  continue dispatch. The hook now checks the current Business across awaits,
  clears stale view state on a conversation switch, and retains the original
  accepted Turn without automatic resend. A loopback-only browser test covers
  both late paths and the normal proposal-confirmation path.
- Existing rejection/cancellation and unknown-result tests remain the source of
  evidence for those terminal paths. Their implementations were not rewritten.
  The Business detail and Analyst form continue to read the same canonical
  persisted Blueprint; no frontend-only accepted facts were introduced.

## Validation

- Dedicated disposable PostgreSQL fixture: 27 tests pass across
  `test_business_dynamic_acceptance.py`, `test_business_readiness.py`,
  `test_analyst_rejection.py`, `test_analyst_lifecycle.py`, the new Provider
  closure and the existing unknown/no-retry case. The closure verifies Draft
  revision 1 before confirmation, persisted revision 2 afterward, exact
  history/Blueprint on fresh repository instances, one synthetic send and
  MissingDependency facts for unbound Role and Capability.
- Seven affected Web suites: 140 tests pass. TypeScript, scoped ESLint, Python
  Ruff check/format, browser-runner syntax and Vite build pass. The existing
  large-chunk build warning remains.
- Disposable loopback Vite/Chrome fixture: normal synthetic Proposal confirms
  exactly revision 2; switching before qualification creates zero accepted
  Turns/model invokes; switching after one accepted Turn leaves one invoke and
  ignores its late response without resend. No external page/API request,
  real Provider request, or browser page error. The test server was stopped.
  The runner uses an isolated `VITE_DATA_MODE=api` loopback source plus explicit
  `PLAYWRIGHT_MODULE`, `W11A_CHROME_PATH` and `W11A_SOURCE_ORIGIN` inputs.

## Remaining gate and next ready

Real-Key display/recovery, live qualification, one bounded real generation,
model output quality and Human visual acceptance remain unverified. The live
API/Web services were not switched to this W11-a source.

The current test policy expires at 22:06 on 2026-10-12 and has only one attempt
remaining. Its earlier ceiling of CNY 20 aggregate, one connection test and at
most three Business generations does not provide a usable window or multiple
attempts tomorrow. No policy or budget is automatically renewed. Tomorrow's
Human-led path first requires a newly authorized finite test window and exact
attempt/fee bounds. Then sign in to the existing HTTPS UI, personally verify
the saved-Key state, and perform only the calls admitted by that new window.
For an admitted Business generation: open Create Business, select the model,
send one short description, read the retained Turn and Proposal, review its
typed diff and missing resources, explicitly confirm only if correct, then
open Business detail and refresh to check the same Revision and readiness gaps.
An unknown result requires reading the retained status, never a resend.
