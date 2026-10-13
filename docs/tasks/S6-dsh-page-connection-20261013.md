# S6 DSH page connection candidate

Status: PASS_WITH_LIMITATIONS (candidate only, not loaded).
Base: `3b58dbb2b6b6d09f4477c0954daa99ed86b1751f`.
Branch: `codex/deepseek-connection-20261012`. Coordinating writer: Codex.

## Authority and scope

The Human asks to finish the DSH connection path until a page connection test is
ready. This continues the earlier approval to reuse the pinned DSH, with Codex
owning both frontend and backend. Code and offline validation are authorized;
service loading/restart and a renewed paid-test window remain separate approvals.
No deployment, real database/credential/quota access or real supplier request occurs.

Reuse the existing page offer/confirm/test read APIs, Provider claim/completion ledger,
credential store, current-state checks and explicit Human click. Add an explicitly
selected DSH transport to the current configured-model/manual-probe composition.
The legacy snapshot worker stays unchanged. No new listener, queue, ledger or migration.

The locked DSH public adapter always uses `stream:true`. The minimum DSH integration
therefore uses an internal streaming HTTP exchange while retaining the existing
non-streaming page response and saved model configuration. This supersedes only the
earlier synthetic-only internal-wire restriction for this code candidate; it does not
activate a supplier call or confer qualification. DSH still builds and parses the wire;
Python retains existing DNS pinning, TLS validation, credentials and network deadline.
Node stays OS network-denied and receives no real credential. No upstream changes.

## Protection and acceptance

The main 66 protected paths and isolated 31 W04 paths were checked unchanged before
editing; the index was empty. No protected path may be edited or staged.
Read AGENTS, baseline README, CONTEXT, status/current record, architecture, product,
technology, dependency, execution and DoD baselines, DSH ADR and relevant contracts.

Accept only when actual locked DSH code, the stdio host and the selected Python
transport work together under OS deny-network, with synthetic socket responses:
plain-text connection success; schema-constrained Analyst output; exact model/token
wire; one request; current authorization before TLS/send and result consumption;
explicit HTTP/error/timeout/usage failures; no retries or Key/body logging; old default
composition retained; explicit new composition selected; artifact hash verified.
Prepare a minimal release manifest and rollback instructions without loading it.
No offline evidence is real supplier, database persistence/restart or customer acceptance.

Rollback is the previous explicit transport selection and prior release files.
No database, account, quota or historical unknown result is rolled back or rewritten.
Stop after code, checks, review, local checkpoint and concrete loading approval request.

## Delivered candidate

Private host contract: `contracts/dsh-model-host.v1.md`. Existing HTTP, SQL and saved
model configuration are unchanged. Codex now owns all implementation and review;
no Cursor work was dispatched. Independent reviews found no remaining P1/P2 for this
bounded candidate. Node still cannot make a network connection or receive a real Key.

The source checkpoint includes the shared DSH transport, explicit server/CLI selection,
opt-in callback/database deadline, existing diagnostic mapping, one Web component and
its tests, host runner/DSH bridge/schema helper, offline driver/tests and these records.
No dependency pin, migration, role grant, quota or business window file was modified.

Actual runtime candidate: `.local/dsh-page-connection-20261013/candidate`, assembled from
Git `469a34c60304c1d2ef84870e7ec91229b1f154ee` (the current API release), then exactly
22 source/runtime files. It contains no W04 dirty changes. Clean committed/scoped tests
were copied separately into this validation checkout; they are not runtime overlays.
The release manifest lists every overlay path and hash; the Web payload contains only
`ModelFormConnection.tsx`. No current service file was replaced. No process was started
or restarted as a service. The existing window guard must remain installed if later loaded.

The DSH bundle uses unchanged source pin `ddefc45fbc7f8e46dd73185e68295696d1297887`,
locked TypeScript 6.0.3 and Rolldown 1.2.9. New bundle SHA-256:
`61de91b12e2324c8b69973149331ea9cde894828f23988e39384f4c8ef3e9386`.
The recorded dependency closure remains with the ignored candidate. No dependency
installation or mutable upstream import is required at runtime.

## Failure evidence and fixes

- Review identified HTTP errors being overwritten by a slow/non-JSON error body.
  HTTP 400/401/403/413/429/500/503 now retain their known status without reading that
  body. Existing diagnostic enums expose Key rejection, provider refusal or timeout;
  missing usage and uncertain billing still keep the reservation and unknown state.
- Review caught the Analyst JSON-mode field at the host validation seam; the exact
  response_format is accepted only for business claims, never for the plain probe.
- The previous callback path could wait indefinitely for the security latch. Current
  checks/credential resolution now run in one bounded callback slot, with finite
  opt-in SQL lock/statement timeout. Late callback values cannot initiate network I/O.
  This does not guarantee completion persistence during a database outage.
- The first host integration run failed before any subprocess/network dispatch.
  After the repeated same failure, implementation changes stopped and finite code/type/
  frame diagnostics isolated a TypeError in the test's Popen observer: monkeypatching
  Popen made its runtime generic cast invalid. Quoting that type fixed only the test
  observer. No authority, transport assertion or production check was loosened.

## Verification

All model runs used the system deny-network profile and a DB-blocked test driver.
Actual locked DSH, stdio, host request validation, response parsing, platform services
and ledger handling ran; socket and database storage were synthetic. Provider labels
in in-memory fixtures are mapping assertions, not actual supplier qualification.

| Check | Evidence |
| --- | --- |
| Full Python integration/regression | 448 passed, six existing malformed-fixture warnings |
| Minimum candidate from current API base | Same 448 passed; W04 excluded |
| DSH host protocol/stdio | 10 cases passed under OS deny-network |
| Original DSH isolated regression | 96 pass rows plus summary; no failed row |
| Frontend guards and connection flows | Six files, 53 tests passed |
| Scoped Ruff and Mypy | Passed; 13 Python files |
| Web component ESLint / full Web TypeScript | Passed |
| Web Vite build | Passed; existing chunk-size warning above 500 kB |
| Node syntax, baseline validation and diff whitespace | Passed |

Host tests assert one real code-path HTTP handoff over synthetic sockets, no Key in
child frames/argv/env/stderr/observations, plain probe success, Analyst schema→Proposal→
explicit confirmation, 401/429/500/timeout/missing-usage diagnostics, and no resend.
Boundary tests also cover TLS-before-Key ordering, revocation during TLS/Key resolution,
redirect denial, byte limits, manifest ownership/closed fields/hash, callback timeouts,
identity context, SQL timeout-before-latch and default transaction compatibility.

Ignored evidence: `services/dsh-gateway/model-validation/.cache/page-integration-final.txt`,
`host-regressions.jsonl`, `page-offline-regression.jsonl`, and candidate directory
`candidate-integration.txt`, `frontend-tests.txt`, `release-manifest.json`.
The prepared launcher has only been parsed/reviewed, never executed; the previous
Web component is retained as a hashed rollback payload outside the runtime checkout.
Evidence SHA-256 values, in the same named ignored locations:

| Evidence | SHA-256 |
| --- | --- |
| candidate-integration.txt | `b82caf76fcbb0bc81d6f1080a8583f59766189881a70d2fff8b9f564aef69747` |
| frontend-tests.txt | `47e1c10f58d7c8af5df1c06e0e176c8c342389b18dfaaa2ee21e7fca309f59b1` |
| host-regressions.jsonl | `18b42000f3a085642b67332715cbddf03a34453c1c70afab6b3567b49b8b5a83` |
| page-offline-regression.jsonl | `cfcd692b52f638dea2d00d767fb73e05e736f8b4d05a9ed4119675d60cbc0062` |

Real PostgreSQL lock contention, durable recovery, browser interaction, Linux ARM/AMD,
real supplier and customer delivery have not been accepted by these checks.

## Loading and click gate

The previous real-test window ended at 2026-10-13 18:00 Asia/Shanghai. Its actual used
amount/count has not been reread; no balance is inferred from mocks or old reports.
Historical unknown reservations remain intact. The Business entry remains closed.

Loading approval must cover this exact API candidate (one API restart), the one Web
component, and explicit DSH/development-mode startup selection. No worker launch,
database migration or account change is part of loading. Preserve the old private
launch settings and window scope; never read/export their secrets into task evidence.
Require a newly authorized window, current price and read-only remaining amount/count
check before publishing a fresh usable offer. Until those checks pass, do not invite
the Human to click. A paid request is still only the Human's explicit page action.

Rollback routes the API to the unchanged prior release and restores the saved Web
component. It does not delete claims, unknown tests, data or quota history.

Development: candidate implemented. Offline tests: passed. Deployment: not executed.
Real chain: not executed/not passed. Customer deliverable: not passed.
