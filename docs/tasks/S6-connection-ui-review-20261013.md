# Connection form — reviewed terminal results and uncertain confirmation

Status: **PASS_WITH_LIMITATIONS** for the frontend checkpoint and isolated synthetic
verification only. No deployment, service restart, real Provider request or customer
acceptance. Branch: `codex/deepseek-connection-20261012`; input:
`10e2cf833eca90401c73089ea728625c06d382a3`.

## Ownership and scope

The Human relayed Cursor's completed two-file handoff with no commands in flight and
assigned subsequent frontend work to Codex. Codex is the sole frontend writer. This
checkpoint changes only `ModelFormConnection.tsx`, its direct test and this record.
Backend implementation remains separately assigned; shared contracts, migrations and
release operations are not changed.

Sources: AGENTS; canonical README, CONTEXT, historical PROJECT_STATUS; Product, Domain,
Architecture, UI/Frozen UI, Execution and V1 DoD baselines; model configuration,
credential, persistent credential and reveal contracts; the October 13 handoff and
ingress/activation records; exact HTTP client, confirm route, transaction and window
guard code. Current Human definitions govern the work; stale delivery records do not
grant deployment or Provider admission. No product definition, permission or dependency
decision changes. Main-tree 66 protected paths and all 31 W04 candidate hashes match
their manifests; W04 remains unstaged and its previous rejection is not bypassed.

## Independent reproduction and correction

The incoming checkpoint fixed historical terminal unknown blocking a current offer, but
real React in an isolated browser exposed additional failures:

- `confirm -> accepted -> same-ID passed/failed/terminal unknown` kept displaying the
  cached accepted receipt. Qualification updated local state without updating the
  retained attempt; polling could stop while the UI still claimed it was reading.
- Closing/reopening before a late accepted response left the new editor without polling.
- HTTP 503 was classified as a definite rejection and a second click sent a new-key POST.
  The actual HTTP boundary does not retain enough error detail to prove no acceptance;
  transaction commit failures can also produce 503. This is a repeated-POST defect, not
  evidence of actual duplicate charging under the one-connection window guard.

The retained attempt now consumes the matching terminal receipt. A reopened editor starts
the read for a late receipt. A stale in-progress read cannot regress a known terminal
result, its eligibility, offer or polling state. Attempts are scoped to the authentication
session as well as model revision and credential generation; stale account data is not
shown as the current qualification. Five-hundred responses, timeouts, malformed JSON and
invalid receipts retain the uncertain lock. Bounded request-rejection statuses retain the
explicit-rejection path. The backend's 409 binding-read failure occurs before dispatch or
causes transaction rollback; it is not conflated with the uncertain outer commit/503 path.

Historical unknown remains visible. Preflight remains a read-only action, and no new offer
is automatically confirmed. A subsequent explicit click after a definite rejection uses a
new key; uncertain outcomes cannot. Internal idempotency UUIDs stay in request association
and are no longer displayed as routine customer instructions. Real errors and unknown are
preserved; no success is invented.

## Validation and provenance

Two independent code reviews identified the lifecycle and HTTP error-boundary gaps. The
initial six-case real React/Chromium run reproduced five failures; the network-loss case
already passed. All requests were synthetic in a fresh browser context: actual API and
external requests were blocked. No actual credential editor or saved Key was opened.

Final validation uses a clean materialization of retained Web `1b16110` plus exactly the
three existing `10b79f2` display files, the reviewed component and its test. Compared with
the running source, only the component and test differ. The dependency lock matches the
development tree; no dependency installation or change occurred.

- `vitest run src/features/ModelFormConnection.test.tsx
  src/features/RealModelRegistry.flow.test.tsx src/features/ManualModelProbe.test.tsx`:
  **38 passed**, exit 0. Includes real HttpRepository with synthetic fetch for 503, 500,
  408, invalid JSON and invalid receipt; second click, preflight and reopen remain locked.
  It also checks same-ID terminal transitions, login isolation and overlapping read order.
- Scoped ESLint: exit 0.
- `tsc --noEmit --incremental false`: exit 0.
- `vite build`: exit 0; existing chunk-size warning retained.
- **8 isolated real React/Chromium cases passed** on the retained release composition:
  passed, failed, terminal unknown, 503, lost response, late confirm after reopening,
  expired offer update and quota-blocked preflight. Zero API requests, external requests
  and browser page errors; all temporary browser/server processes closed afterward.
- Diff checks and protected hashes pass. Full frontend suite, installed authenticated
  browser, actual Provider, real Draft persistence/restart and human Figma visual
  acceptance were not run or claimed.

Evidence lives outside commits under `.local/connection-ui-review-20261013/`. The browser
harness uses public synthetic metadata only. Initial harness setup needed its tracked
cross-package JSON fixture for TypeScript. Its first positive-state assertion expected
runtime eligibility although the synthetic qualification explicitly disabled it; the
assertion was corrected to the existing 'passed, not currently callable' behavior. Neither
issue required weakening product behavior or tests. The sandbox denied the temporary
listener initially; the bounded synthetic browser run was then explicitly approved.

## Retained limitations and exact next boundary

Attempt association is memory-only for the current page/authentication session. Closing
and reopening an editor is covered; full page reload, browser restart and reauthentication
are not a durable uncertain-confirmation recovery solution. No browser persistence of
credentials, new recovery endpoint or automatic replay is added.

The current window guard checks the one-connection cap before the existing same-key receipt
lookup. Therefore complete receipt recovery still needs a separate bounded backend review;
this frontend keeps uncertainty visible and prevents a new confirmation in the held
session, rather than claiming recovery. Neither unknown reservations nor window quotas are
released. The Human still initiates every real paid request inside a freshly checked valid
window; the October 13 window expires at 18:00 Beijing time without automatic renewal.

The proposed load changes only the existing served
`apps/web/src/features/ModelFormConnection.tsx`. Candidate SHA-256:
`1a19c9654b7c1f48792f3fc79a41a4f39afd5a3d799468f557f262e1da429021`.
Expected pre-load/rollback SHA-256:
`4c33b826a4545defabdfaac195eb8cd12a18af11d873543a0a8db72fd5c993b5`
(Git blob `3c24733297e8895a7b1b169da1cfc4783524ebf5`). Tests, this record, W04 and unrelated
development commits are excluded. The existing API, database, policy and saved-Key display
files remain the baseline. Loading is separately gated by Human approval. If the existing
Web server does not serve the new resource after the approved file load, stop and report;
no process restart is included. Rollback restores only those prior component bytes after
checking the expected candidate hash. No database/API rollback is involved.

Next ready: review the exact file load and rollback; after approval, verify served-resource
provenance before inviting the Human to test. Stop at that deployment gate.
