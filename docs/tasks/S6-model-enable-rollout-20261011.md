# S6 bounded enable rollout and credential diagnosis — 2026-10-11

Status: PASS_WITH_LIMITATIONS. Branch: `codex/s6-c5-runtime-20261008`.
Subsequent Human approval and the completed four-action credential/test grant for only
the second model are recorded in [the next scoped task](S6-model-key-scope-20261011.md).
The credential-grant blocker below describes the state at this earlier checkpoint.
Parent checkpoint: `39380f908bb21b310e8e6eb7cfebd5ed85eee511`.
Running implementation: `c404455e7723b96e3f887372641ee271c44cb9e5`.
No production source change or service restart was needed in this continuation.

## Authority, sources and preserved boundaries

After CR-S6-MODEL-ENABLE-001 option A implementation, the Human explicitly approved
the concrete proposal: verify a restorable backup, apply only the enable migration,
and give the named existing local administrator an exact enable grant on the first
disabled TEST model. The Human also reported that enable and Key input remained
unavailable. This rollout approval does not grant credential rights, activate the
model, admit egress or authorize a real supplier call.

Sources: AGENTS, baseline README/Execution/Access/Product/Domain/Architecture/UI/Frozen
UI/Tech/DoD, CONTEXT and protected PROJECT_STATUS; model governance, credential and
connection contracts; ADR 0004/0005; the approved CR and model-selection task record.
P0 > P1 > P2 > P3 remains the decision order. The earlier state/contract conflict was
resolved by that CR; this continuation does not introduce another contract exception.
The 46 original dirty paths are unchanged by SHA-256 and remain unstaged. No .agents
directory exists. No S7/0068, other container, old AMD database, account state, existing
grant, persistent credential or network policy was changed. No push/PR/reset/clean/stash.

## Backup and actual deployment evidence

- Retained a restricted custom-format full platform backup, schema and table hashes
  from one exported read-only snapshot. Restored to a newly owned isolated database;
  all 170 table counts and row hashes matched. Schema comparison found only PostgreSQL
  normalization of four equivalent associative AND groupings, with zero other changes.
  The initial strict textual schema comparison failed on those parentheses; that
  evidence and the first backup were retained. A fresh backup/restore with explicit
  normalization verification passed. Backup files are mode 0600 inside a 0700 directory.
- Applied only reviewed `0069_model_registry_enable` in an explicit operator transaction,
  together with the exact grant under the existing governance/security latch and
  atomic transaction. Identity, current administrative authority, resource/environment,
  migration hash and policy version were checked before mutation; lock and statement
  timeouts bounded the operation. No startup migration manifest was expanded.
- A separate role contains only TEST `model_registry/enable`, EXPLICIT_RESOURCES for
  the approved first model, assigned only to the verified existing Human. Existing
  policies are preserved; policy version advanced from 2 to 3. The other 163 tables
  retained their pre-transaction counts and hashes. Tester authority is unchanged.
- Postflight confirms the intended read+enable decision is allowed. The first model
  remains revision 2, disabled; the second remains revision 1, active. No registry.enabled
  event, Key, provider dispatch, historical queue consumption or automatic retry occurred.

Ignored evidence: `.local/model-enable-rollout-20261011/` contains the approval target,
identity/permission checks, restricted backups, restore hashes/schema comparison,
deployment identifiers and trace, postflight and runtime health. Exact local identities
and connection material do not enter this commit. Keep both backups and restore targets.

## Why API Key input is still unavailable

Actual current authorization has registry read/update but no credential grants on either
model. The active second model denies credential read/provision with no_matching_allow.
The first additionally remains disabled until the Human confirms enable. UI and backend
correctly enforce these boundaries; absence of provider admission is not a prerequisite
for saving a temporary Key. No source workaround or implicit grant is warranted.

The smallest next permission proposal for initial Key entry is the same existing Human,
one selected active TEST model ID, EXPLICIT_RESOURCES, and only model_credential/read,
provision and use. Registry read/update already exist. Local evidence supplies exact
UUIDs for a reviewable proposal. If the Human chooses the first model, they must enable
it first and the credential grant must target that model instead. This next grant has
not been approved or applied. Revoke and test_connection are independent, not bundled.

Actual connection testing additionally requires model_registry/test_connection and
admitted exact provider policy/model revision, price/currency/cost ceiling/attempt count,
destination IP/egress and approval expiry. Provider runtime and operator probe policy
remain unconfigured. Supported code is still only TEST/cloud/Chat/DeepSeek,
deepseek-chat/1, deepseek-flash and https://api.deepseek.com/chat/completions. Other
protocols/models are disabled; no actual supplier qualification is claimed.

## Verification and Human next steps

- Current focused checks: 22 enable Python tests, 2 credential service tests and 94 Web
  credential tests pass. The service tests prove synthetic provision succeeds without
  configured test transport, and credential reads do not resolve or dispatch a provider.
  Earlier implementation validation remains in the preceding task; no full-project rerun.
- Verified-CA TLS health: login/models/API/proxy/OIDC 200, anonymous offer 401; OpenAPI
  contains enable. Current transformed Web source and production source hashes match the
  loaded implementation; no-cache headers are present. API and Web processes are retained,
  so this continuation clears no temporary Keys.
- A new isolated browser attempt could not navigate because its profile does not trust
  the local CA (ERR_CERT_AUTHORITY_INVALID). It entered no Key and sent no provider request.
  No TLS bypass or trust-store change was used. This does not diagnose the Human's browser
  trust state, establish a browser pass, or replace Human visual acceptance.

Refresh the already trusted local HTTPS models page as the authorized Human, select the
first disabled model and inspect Enable confirmation. Only the Human may submit it.
The second model is already active. Key entry remains blocked until the separately
bounded credential grant is approved; after that the Human enters their Key, reads the
test conditions and confirms one test only when all independent admission gates pass.

Rollback remains the prior documented bounded grant revocation and compatible enforcing
build, preserving migration/history/events; never force down or restore over the source.
No new permission changes or further development follow this handoff automatically.
