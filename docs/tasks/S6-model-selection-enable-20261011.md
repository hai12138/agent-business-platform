# S6 model selection and explicit TEST re-enable — 2026-10-11

Status: PASS_WITH_LIMITATIONS (bounded code/disposable verification; real enable rollout excluded).
Branch: `codex/s6-c5-runtime-20261008`. Parent checkpoint: `5641bab729226c5bb59b2f0e1200119cf6267a5e`.
Local checkpoint identifies this task; no push or PR. Stop after this bounded handoff.

## Authority, sources and protected work

The Human authorized the list/detail/Key/test target fix and explicitly approved
CR-S6-MODEL-ENABLE-001 option A: independent enable permission and confirmation.
Read AGENTS, baseline README/Execution/Access/Product/Domain/Architecture/UI/Frozen UI/
Tech/DoD, CONTEXT, existing protected PROJECT_STATUS, model-governance and credential/
connection contracts, ADR 0004/0005 and active S6 task records. P0 > P1 > P2 > P3 applies.
The prior No enable/delete contract / 0048 reversal prohibition was an actual conflict;
it is resolved only by this approved CR. Delete remains forbidden.

All 46 pre-existing unrelated dirty files are protected by SHA-256 inventory. No
reset/clean/stash, protected-path change, actual account/role grant, real Key access,
paid call, automatic queue/Analyst consumption, S7/0068 integration or container start.
PROJECT_STATUS remains untouched. No .agents directory exists in this checkout.
0066/0067 belong to S7, 0068 to the protected delivery draft; 0069 is newly allocated.

## Root cause and behavior

Controlled reproduction with two synthetic rows (first disabled, second active) showed
that only the name button selected a row; clicking other cells left the first detail.
Name selection worked, but reload lost local selection and fell back to the first row.
This is a source behavior defect; it does not prove the user's browser had a cache defect.

Whole-row click and keyboard-accessible name selection now use one exact ID in the URL.
No selection/missing ID never silently chooses the first record. Detail/history/credential/
connection actions share the exact target; late history and credential responses cannot
replace the new selection. Detail has a usable API Key/connection entry for active TEST.

Disabled-model detail exposes Enable with independent current read/enable advisory and
clear denial text. Confirmation names the exact ID/revision and requires a reason plus
checkbox. Backend rereads current Human/environment/scope/deny facts under the security
latch, rejects enabled/PROD/stale targets, then appends unchanged config and registry.enabled
Outbox atomically. It never restores old credential generations or policy bindings.
Ordinary edit and credential writes preserve disabled state. Unknown writes do not retry.
0069 and its explicit runner are not added to the manual approved migration manifest.
Missing migration returns 503 model_enable_migration_required; startup never migrates.

## Validation and deliverables

- Scoped Python: 217 passed, 20 shared-DB HTTP cases skipped; one additional existing-Key
  generation regression passed (218 total). New enable tests cover read/enable intersection,
  exact scope, deny/revoke/disabled Human/Service, PROD/stale/no-op, strict confirmation,
  missing migration and non-restoration of a prior synthetic credential generation.
- Scoped Web: 3 files, 144 tests passed, including exact enable target/response and no retry.
- Dedicated fresh database on the already-running ARM PostgreSQL: 0001/0048/0069,
  up/down/up, valid enable, ordinary disabled edit, bad/missing event, changed config,
  PROD, stale CAS, no-op, immutable history and retained-history down rejection passed.
  SQL fixture is committed at apps/api/tests/fixtures/model_enable_transitions.sql.
  This is SQL persistence evidence plus service/Casbin/socketless HTTP tests; the new
  service command was not exercised end-to-end against actual platform data.
- Browser fixture tests cover exact selection/reload, stale history and credential
  replies, second-row credential/offer/single POST target, enable permission denial,
  first-row confirmation/single POST/reload, invalid-ID no-fallback, 390px overflow and
  new-model save from a detail URL opening its own Key step, and browser Back closing
  the previous credential dialog (10 groups). All external
  requests are blocked; no logged-in user session or real Key is used.
- TypeScript, explicit ESLint, Ruff, mypy for six changed implementations, production
  Web build and baseline validator pass. Existing bundle-size warning remains.
  Scope is targeted; no full-project rerun, actual supplier qualification or Human
  visual acceptance is claimed. The initial test harness dependency/selector failures
  are retained in ignored evidence and were repaired without installing dependencies.

Owned production files: model governance API/service/repository, independent explicit
migration runner, catalog/advisory/middleware; Web metadata client, ModelEnableAction,
RealModelRegistry, ModelRegistryView, shared optional Table selection and model CSS.
Owned tests/docs: enable unit/SQL/browser fixtures, client tests, 0069 up/down, contract,
Access baseline/README, Figma implementation mapping, migration README and approved CR.

Local evidence is ignored under `.local/model-selection-resume-20261011/`: reproduction,
protection inventory, raw tests, SQL target/log, browser screenshots/results, staged diff,
checkpoint and post-load runtime/health. No machine-specific evidence enters the commit.

## Actual rollout limits and next ready

Actual platform still has the user's first model disabled and second model active.
0069 has not been applied there and no model_registry/enable grant was created.
The enabled second model can be selected now; real re-enable remains pending separately
approved migration and independent grants, followed by the Human's own confirmation.
API loading uses the existing strict launcher only; restart clears temporary memory Keys.
Web stays on the existing service with current source/build checked. Post-checkpoint
loading, exact runtime commit and verified TLS health belong to local runtime evidence.

Connection support stays TEST/cloud/Chat/DeepSeek, deepseek-chat/1, deepseek-flash and
https://api.deepseek.com/chat/completions only. Other protocols/models are disabled.
Real supplier use remains unqualified: exact policy/revision/price/currency/expense ceiling,
attempt count, approved destination IP/egress and approval expiry must be supplied and
admitted. The operator probe policy/provider runtime remain unconfigured. User enters
Key and clicks one confirmed call; no test or enable action grants execution authority.
