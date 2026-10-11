# S6 unified model configuration and execution qualification

Status: PASS_WITH_LIMITATIONS (code, isolated acceptance and local schema/API rollout;
real provider admission remains unavailable).
Branch: codex/s6-c5-runtime-20261008.
Start checkpoint: 114b257be33401ba0e638a174e4b9ce7a0cd687f.
Implementation checkpoint: b45bc003d296b1865968fd06e797629f66c8cf6a.

Human instruction supersedes the separate API Key/probe panel: optional password in
create/edit, save without a call, one explicit connection test, and exact successful
configuration usable by the existing LLM path. Blank edit preserves the credential;
configuration/credential changes invalidate qualification. Preserve current menu,
Owner, DENY, TEST, TLS/SSRF, egress, budget and at-most-once boundaries.

Read AGENTS, canonical README, CONTEXT, protected PROJECT_STATUS, prior active model
task/CR, execution/product/architecture/UI/frozen rules/technology/DoD and credential,
governance/provider contracts. Source order remains P0 > P1 > P2 > P3 > P4 > P5.
All 46 original dirty paths are protected by private fingerprints. No other R&D,
S7/0068, real Key/provider request, account/grant change, push or cleanup.

Code and isolated synthetic validation were the initial scope. The subsequent Human
continuation explicitly includes reviewed 0071 and the matching local API load after
fresh backup/isolated restore, without row/grant changes or provider composition.
External-call profile/fees and persistent secret storage remain outside scope.
The memory store remains bounded to thirty minutes and one API process. Its restart
clearing was disclosed before the authorized load. Shared policies remain unchanged.

Acceptance: optional/blank Key, exact-target inference, safe bad-Key/timeout/unknown
states, no duplicate dispatch, qualification invalidation, disabled/Owner/menu denial,
existing LLM integration and a single form browser flow. Supplier qualification and
Human visual acceptance remain separate evidence.

## Delivered behavior

- Create/edit contains the optional write-only Key and one explicit connection-test
  action. Saving alone never calls a provider. Blank edit retains the existing Key;
  same-provider/address revisions retain its original expiry, not a renewed lifetime.
- Creation without a Key initializes 30 seconds / 1024 output tokens / non-streaming /
  zero automatic retries. Advanced values remain editable and are preserved on later
  saves and tests. Effective limits tighten against the operator's approved ceilings.
- Immutable actor/idempotency receipts prevent concurrent duplicate creation. An
  unchanged save retains the revision. Unknown writes are resolved through readback.
- Exact registry revision, credential generation and approved runtime profile qualify
  the successful test. Revision, Key, expiry, disable, authority or profile changes
  invalidate eligibility. Refresh clears stale browser eligibility before readback.
- The explicit invoke endpoint selects one accepted Analyst turn and uses the existing
  ProviderAnalystWorker with current Business authority/egress and accounting. No queue
  scanner starts. Two separately tested models keep independent bindings; shared
  policies and custom limits are not overwritten or silently ignored.
- Only TEST/cloud/Chat with deepseek-chat/1 and the fixed official DeepSeek endpoint
  has this executable adapter. The request and response model must match the exact
  operator-reviewed ID. The former hardcoded deepseek-flash restriction is removed;
  this does not establish real supplier or arbitrary model compatibility.

Core files: model_credentials/configuration.py (atomic save),
provider_execution/configured_model.py and configuration_binding.py (exact binding,
qualification and selected-turn execution), ModelFormConnection.tsx and
RealModelRegistry.tsx (unified form), model-governance.ts/domain.py (defaults),
0071_model_configuration_binding.*.sql (immutable receipts/bindings and source guard).
Contract and scope: contracts/model-configuration.v2.md and CR-S6-MODEL-FORM-002.

## Validation and evidence

Private evidence directory: `.local/model-form-v2-20261011/` (excluded from commits).

- Targeted Python core: 386 passed, 12 skipped (explicit integration prerequisites).
  Final confirmation/approval tests: 27 passed, including three new nonblank independent
  execution-approval cases. These overlap the core set and are not additive totals.
- Launcher/readiness follow-up: 53 passed initially; one fixture failed to import the
  existing workflow adapter. Adding its existing source directory to PYTHONPATH and
  rerunning only that case passed (launcher-followup.txt). No dependency change.
- Fresh isolated ARM PostgreSQL: one comprehensive scenario passed. It checks concurrent
  empty-Key default creation, TLS/auth/redacted input, blank-Key/no-op retention,
  unchanged expiry, custom 7-second/256-token limits, exact test and independent model
  bindings, existing Analyst completion, version/owner/menu/disable rejection and
  bad-Key/timeout/unknown outcomes without automatic dispatch. Databases are retained;
  fresh-test-target.json identifies the latest disposable database.
- Web unit tests: 146 passed. Browser: nine synthetic groups passed, including no
  separate Key panel, no save-triggered call, double-click suppression, current
  qualification, stale-state clearing and advanced defaults. Zero real API/provider
  requests; no real session or Key. browser.json and unified-form.png hold evidence.
- Scoped Ruff, mypy (11 production files, plus final edited file), TypeScript, ESLint,
  Vite build, baseline validation and diff whitespace checks passed. Vite retains its
  existing large-chunk warning. No full-project test rerun or Human visual approval.
- 0071 up carries the exact latest 0063 source guard with only policy-source views and
  bounded exact model selection changed. Down restores the original guard, but refuses
  to discard any configuration-command/binding or nonlegacy admission history.
- All 46 protected original dirty files retained their initial SHA-256 fingerprints.
  No real Key, paid provider request, account/grant edit, S7/0068 operation, other
  container operation, push or cleanup occurred. The later bounded deployment below
  applied only 0071 and reloaded only this project's API.

## Verified local rollout and next ready

The initial 15:38 UTC inspection found an old API and hot-updated Web; that incompatibility
was resolved by the subsequently authorized minimal deployment, not left as acceptance.
Evidence: `.local/model-form-rollout-20261011/` (excluded from commits).

- New owner-private backup and isolated restore verified all 172 existing tables by
  row counts/content fingerprints plus semantic schema equality. Both are retained.
- Identical reviewed 0071 passed on the restored database, then committed on the local
  installation at 15:48 UTC. Every existing table remained byte-equivalent by row
  fingerprints; only two empty immutable tables were added. No actual authority,
  credential, egress, price or provider admission was created. No other migration ran.
- At 15:49 UTC API PID 69201 loaded implementation b45bc003; Web PID 38903 was retained.
  Live OpenAPI contains both configuration-save routes, qualification and invoke.
  Anonymous requests to three new routes return 401 with no-store. Login, models,
  API health, Web API proxy and Keycloak discovery return 200 with verified TLS.
- At 15:50 UTC live OpenAPI confirms optional Key and 30/1024/false/0 defaults. Public
  Web source contains the explicit missing model/fee/egress explanation stating that
  saving is unaffected. No provider profile/runtime was loaded. Temporary Keys were
  cleared by the disclosed API restart.
- No authenticated writes or fake model/Key were made to the real installation.
  Successful optional-Key creation and persistence are isolated SQL/service/browser
  evidence; live checks verify deployed schema/routes/contracts without altering data.

The unified form can now create and save without a Key or real execution profile.
Real testing and LLM calls remain closed. Loading their execution profile still
requires exact model compatibility, tariff/currency/validity, per-call and aggregate
money/attempt ceilings, expiry, provider/destination/budget versions, public IP pins,
and approved Public probe plus Business-content egress. None is inferred or fabricated.
These are installation-level approvals; ordinary model creation does not repeat them.

The Human can now open model settings, create with an optional Key and save the default
technical strategy. Once real admission is separately ready, the Human supplies a
Key, reviews the displayed target/fee cap, clicks Test once and reads its receipt.
A successful exact configuration may then serve an explicitly selected authorized
Analyst turn via the invoke endpoint. Configuration edits require a new test; unknown
results require reconciliation, never automatic retry. Current Keys expire within
30 minutes or at API restart. Real supplier validation and persistent Key storage
remain outside this completed code checkpoint. Stop here; no next phase is started.
