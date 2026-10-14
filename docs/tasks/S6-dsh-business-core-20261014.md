# S6 DSH connection evidence and Business core

Status: PASS_WITH_LIMITATIONS for implementation/offline validation/local load;
real Business core acceptance is pending. Base: `e0cea4be3d16d6668fc379adf4738f0102cfe934`.
Branch: `codex/deepseek-connection-20261012`. Coordinating writer: Codex.
Cursor has no task. Parallel file ownership is assigned explicitly below.

## Approved change CR-S6-DSH-BUSINESS-CORE-001

The Human explicitly requested on 2026-10-14: separate connection validation from
Business-call permission, test according to actual needs without the previous call
consumption allowance, and continue Proposal → Human confirmation → durable Draft
and restart readback. This supersedes the earlier single-click/closed-Business window
for this local core task. The earlier local redeployment/restart authorization carries
forward. It does not authorize production, unrelated Businesses, customer data,
account grants, historical quota rewrites, automatic retries or fabricated confirmation.

The old qualification compares the full current operator policy with a historical
connection admission, then requires that old admission to remain unexpired. Changing
Business approval or renewing operator validity therefore invalidates an unchanged
model/Key's proven connectivity. Its UI incorrectly combines this with quota failure.
This approved change separates the historical fact from current admission.

## Minimum contract

- Keep the latest exact owner/registry revision/credential generation ConnectionTest
  and its immutable claim/completion/admission associations. Unknown remains unknown;
  no fallback to an older success and no automatic new connection request.
- A valid passed proof must match the selected transport evidence kind. Synthetic
  proof never qualifies a real-provider runtime. Old approval expiry or full-policy
  hash changes do not erase this fact. No historical record is rewritten.
- Business readiness checks the current model, current credential, owner/use authority,
  current explicit runtime policy, destination and valid tariff. It does not borrow
  connection-test permission. Specific Business ownership/propose authority and its
  mandatory egress are checked again for each actual turn, before and after dispatch.
- Each selected accepted turn receives a fresh exact Business admission. Connection
  offers/limits are not a prerequisite for Business generation. Reads do not persist
  fake admissions, resolve secrets or send provider requests.
- Add optional-compatible `runtime_blocker` to qualification: null iff eligible;
  otherwise one of `not_tested`, `connection_unverified`, `credential_unavailable`,
  `business_disabled`, `runtime_unconfigured`, `configuration_changed`,
  `permission_denied`, `egress_denied`, `budget_exhausted`. The new server always
  returns it. The client accepts old responses without it, without guessing a reason.
- Private local TEST ModelExecutionPolicy adds `analyst_budget_mode`, default
  `enforced`. Explicit `meter_only` bypasses only aggregate Business money/attempt
  limits for this development task. This is not an unlimited production quota:
  per-request input/output/deadline limits, valid usage/tariff accounting and at-most-one
  claim/send remain. Existing allocations are retained. No fake high quota, refund,
  database change, browser setter or environment-derived activation is introduced.
- Reuse existing Analyst UI, structured AnalystResponse, Proposal validation,
  explicit Human confirm and atomic Draft/Outbox persistence. New conversation metadata
  may create an empty Draft; generated proposed content is applied only after Human
  confirmation. No global resource, freeze, publication or Runtime instance is created.

## Sources, scope and ownership

Start gate: AGENTS, baseline README, CONTEXT, PROJECT_STATUS, preceding local deployment
record, Product/Domain/Architecture/UI/Frozen UI/Execution/DoD baselines, ADR 0002/0005,
model-configuration v2, DSH host v1, Business Analyst v1 and temporary development access.
Apply P0 including this explicit Human exception, then Figma, contracts, code and tests.
No Figma/navigation, dependency pin or engine-private boundary change.

Main 66 protected paths and W04 31 candidates matched the recorded hashes at entry;
the Git index was empty. Preserve these exactly and unstaged. In particular App.tsx,
baseline README/UI and access-control contracts are protected and out of scope.

- Backend writer: Codex backend agent, configured_model.py, service.py and a new
  test_model_qualification.py only; coordinate any required expansion first.
- Frontend writer: Codex frontend agent, model-execution.ts and its tests,
  ModelFormConnection.tsx and its tests, BusinessWorkspace.tsx fee wording only,
  and useAnalystInterview.ts plus tests for finite HTTP errors/no resend.
- Root: contracts, unprotected owning baselines, task/status records, integration
  acceptance helpers and exact ignored local release/rollback materials.
- Read-only reviewer: persistence/Business path and independent review.

## Validation and release

First reproduce policy renewal/Business-flag coupling offline. Cover immutable proof
associations, wrong owner/generation/evidence, no read-side sends, actual Business
revocation/egress and strict-budget default versus explicit meter-only. Preserve
unknown/no-retry/idempotency behavior. Run relevant Python/frontend suites, lint,
typecheck/build and baseline validator. Review actual diff/evidence before loading.

Assemble a minimal candidate from the existing reviewed release plus exact new paths;
never deploy the dirty development tree. Verify artifacts/health/current finite policy
metadata before real testing. Use fictitious task data only. Record actual provider
claim/completion separately from offline results; stop and review two same-root failures.
Present the concrete Proposal for Human approval before its confirm command. Verify
Draft IDs/revisions/hashes from fresh reads, then after a controlled API restart.

Rollback restores the prior verified API and scoped Web files and closes new
admission. It retains Drafts, Proposal/confirmation history, Key ciphertext, usage and
old unknown allocations. No reset/clean/blanket staging, migrations, quota rewrites,
secret output or automatic model requests at startup.

Completion reports development, offline tests, local deployment, real model/Business
closure and customer delivery independently. Stop at the requested core-loop boundary.

## Checkpoint evidence

Development and independent backend/frontend review are complete. Offline evidence:
two policy-renewal/Business-enable counterexamples failed before the fix; the final
existing DSH/platform suite passes 448 checks under the OS deny-network boundary,
with six existing Pydantic fixture warnings. The new qualification suite and existing
probe-confirmation suite pass 58 checks. Frontend DTO/component/hook checks pass 85;
targeted ESLint, Web TypeScript, Python Ruff/mypy, diff and baseline validation pass.
The ignored release guard, exact Public egress and switch/independent rollback helpers
pass 54 pure synthetic checks under OS deny-network. No real request follows from these
results. Clean release build and live startup preflight are the next checks.

The private local activation selects only one newly created fictitious Business and
Conversation by exact owner, creation cutoff and initial name/goal hash; the exclusive
selection survives restart. It does not open existing Businesses. On the first approved
invocation it persists one existing-contract TEST/Public egress policy for that Business
and destination plus its Outbox event, retaining explicit denies and current authority.
This is task data-egress approval, not an account permission grant or a migration.
Meter-only selection has a finite four-hour operator validity and retains per-call
technical ceilings. Expiry is not automatically renewed. Official tariff evidence is
retained privately; a public HTML storage-size failure was corrected without creating
another policy/window or sending a provider request.

Known limitation: if authority is revoked after dispatch, the provider receipt/usage
is retained and application output is refused, but the existing Analyst worker can
leave its turn at generating. The regression makes this limitation explicit; this task
does not claim recovery or retry success. The running hook also predates earlier
committed stale-navigation protection; the exact hook overlay includes that protection
and the tests cover its no-resend/error behavior.

The built-in browser cannot load the local certificate; native Chrome automation is
unavailable without OS Computer Use permission. Manual use of the already logged-in
Chrome needs no extension. Page/real-provider/Proposal/Draft/restart acceptance remains
pending; no Human confirmation has been synthesized. Local deployment is not yet done
at this checkpoint, and customer delivery is not passed.

## Local load evidence — 2026-10-14 10:05 Asia/Shanghai

Code checkpoint: `36cf20002cce0245e6aa814fdd0de1b167961bd6`, 16 explicitly staged
files; all 97 protected paths remained unchanged. The clean candidate starts from the
previous reviewed release (`469a34c` base with the `5afde05` runtime overlay), plus the
two current API files, four Web sources and four validation files. W04 was excluded.
The candidate itself passed 448 DSH/platform checks, 58 qualification/probe checks,
85 frontend checks, TypeScript and Vite build. Vite retains its >500 kB chunk warning;
no dependency was installed or upgraded.

A non-listening preflight used the real database and confirmed revision 10's retained
real-provider passed connection, current runtime eligibility true and no blocker.
The subsequent exact local load and API restart passed API and Web-proxied health
(200), anonymous credential-status rejection (401), raw-source hash and compiled-module
checks for all four Web files. The existing Web process was retained. Ledger admission,
allocation, claim and completion counts were unchanged; startup sent zero provider
requests and started no probe thread. No migration, quota change or rollback occurred.
The current finite private operator approval expires at 2026-10-14 13:49:46 Asia/Shanghai;
it is not automatically renewed. Reuse the existing successful connection rather than
spending another connection test.

Release manifests, source/module hashes, startup/preflight and switch results remain
in ignored owner-private acceptance evidence. Next ready: the Human uses the already
logged-in ordinary Chrome to create the exact fictitious test Business and send its
first description once. The concrete generated Proposal must then receive Human
confirmation before applying its content. Draft refresh and post-confirmation restart
readback are still unexecuted. Real Business generation and customer delivery are not
passed; only the earlier real connection is passed.
