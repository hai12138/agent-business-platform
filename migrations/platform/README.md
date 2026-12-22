# Platform identity migration

0075 (CR-K01-BPP-001/A2): owned policy heads/immutable definitions/exact Role dependencies; retained facts block down. Fresh owned PG only, no live activation/grants; A3R supplies explicit runner/manifest registration.

0076 (CR-K01-BPP-001/A3S): actor/Business/key receipts and immutable audit/Outbox share command identity; deferred evidence checks reject incomplete mutations. Fresh owned PG only; A3R registers 0075/0076. No API, grants or delivery.

A3R: `BusinessPolicyMigrationRunner` requires Identity/Business/Role prerequisites, applies 0075→0076 in one transaction and reverses them only for an empty owned test schema. The fresh initializer manifest pins both checksums/order; no startup migration or target operation is authorized. Evidence uses disposable PG, including interrupted up/down and full-plan rollback.

## 0074 Analyst failed-Turn feedback

CR-S6-ANALYST-AUTONOMY-001 amendment A4-M widens two guards and nothing else.
`analyst_failure_guard` (0041) lets the one `generating` -> `failed` transition of a
provider Turn add a single object-valued `failure`; a Turn that already has one, a
non-object value or any other changed field is still refused. `analyst_message_guard`
(0035) lets such a failed Turn receive one assistant message (the structure-only feedback
the Human and the next Turn read; `UNIQUE (turn_id, role)` still bounds it). User
messages and `questions` / `proposal` assistant messages keep the 0035 rule. Existing rows,
payloads and hashes are unchanged. No grant, price, egress rule or admission is created.
Only 0074 is applied explicitly. Down refuses a retained Turn failure or failed-Turn
feedback and otherwise restores both 0035/0041 functions.

## 0073 Agent intent real provider

CR-S6-AGENT-INTENT-REAL-001 widens the routing claim, assistant response and Agent TEST
claim evidence to `test_adapter` or `real_provider`, and adds the `agent_intent` provider
claim source. The 0072 source guard is preserved; the Agent profile
`agent-intent-classification/1` additionally requires the exact Agent policy and its
`fast` binding, platform-only egress, one attempt and one committed `real_provider`
routing claim in `routing` state per provider claim. Existing rows and hashes are
unchanged. No grant, price, egress rule or admission is created. Only 0073 is applied
explicitly. Down refuses retained Agent intent claims, admissions or `real_provider`
evidence.

## 0071 unified model configuration

CR-S6-MODEL-FORM-002 and its bounded local deployment continuation authorize immutable
configuration-command receipts and per-model/revision/generation bindings. The two
policy-source views retain public model policies and exact internal bindings. The
latest 0063 source guard is preserved with only the policy-source selection and exact
reviewed model ID changed; credential, Analyst, egress and accounting checks remain.
No account grant, secret material, price, egress rule or execution admission is created.
Only 0071 is applied explicitly; startup and the old migration manifest remain unchanged.
Fresh backup/isolated restore and preservation of all 172 existing tables were verified
before the local rollout. Down refuses retained command/binding or nonlegacy admission
history; operational rollback retains data and uses a compatible enforcing application.
See `docs/tasks/S6-model-form-v2-20261011.md` for deployment and runtime evidence.

## Bounded Provider execution — CR-S6-LOCAL-MODEL-001 / CR-S5-RMD-001 A3

0062 requires 0061 model credentials, current Registry/Policy, 0035 Analyst and 0017 egress
schemas. Its explicit runner creates admission, revocation, claim, completion and identity-only
Outbox tables. No startup migration, grant, credential persistence or supplier activation.
Only READ COMMITTED is accepted; accounting serializes on admission, with the existing
platform security latch ordering current authorization and mutations. A named budget version
cannot be reset by another admission. Attempts are never returned; unconfirmed calls retain
their full reservation. Historical completion remains possible after revocation or expiry.

Exact Registry/provider/model/policy/credential and workload sources, fixed connection probe,
approved Analyst context and complete current egress revisions are checked before claims.
The DeepSeek draft remains unqualified: synthetic protocol coverage is not supplier selection,
price verification or authorization to call. Real transport is not configured by default.
Operational rollback disables composition/admission and retains all accounting. The transactional
RESTRICT down is for newly owned disposable fixtures only; unknown dependencies restore all
preceding drops. Never use it to erase charged or unknown attempts.

## C5 Manifest journal — approved CR-S6-C5-001 A1+A2+A3

0058 follows 0057 and requires existing platform Identity, Roles and Access schemas.
It is explicitly applied by the migration operator; application startup never runs it.
It creates only platform-owned Manifest state/revisions/published versions/receipts/Outbox.
It does not upgrade old Blueprints, grant permissions or create Calendar/runtime/channel
execution facts. Every accepted command advances the Manifest revision exactly once;
publication records the new revision as its version with identical configuration digest.

Operational rollback removes new authoring routes/admission and any explicitly composed
future-only local subscription, retaining all versions/receipts/events. The restrictive
down file is for newly owned disposable fixtures only. Run the complete down script in
one transaction: unknown dependent objects reject it and roll back all preceding drops.
Never use CASCADE/drop as an operational rollback. Back up the platform database before
an operator rollout and restore to a separate owned target for verification.

## S6 model metadata — approved CR-S6-001

Apply 0048_model_registry then 0049_model_policy after existing platform Identity,
Access and 0031 Agent dependencies. 0048 owns platform_model_governance, registry /
registry_revision, shared Outbox and shared guards. 0049 owns policy /
policy_revision and exact model/parent edges, using the 0048 Outbox. No startup
auto-migration or grant. Delivery uses explicit subscriptions with existing 0020
delivery / 0021 journal objects when enabled.

Changes, revisions, exact references and events are one transaction. Down 0049
before 0048 only on newly owned disposable fixtures. 0049 leaves shared event
history for 0048; wrong order/unknown dependencies block the entire down.
Operational rollback retains tables/history and disables admission or uses a
compatible enforcing build. No shared database/container/volume reset or deletion.

The up migration owns only the platform_identity schema. It creates Platform User, Identity Provider, Identity Binding, and Service Identity storage. The down migration is the verified rollback for an isolated environment and drops only that platform-owned schema.

Application startup does not run migrations automatically. Operators run the reviewed migration through the platform migration owner before starting the API.

The organization migration owns only the platform_organization schema and depends on the platform_identity Platform User table. Apply identity before organization. Roll back organization before identity. The organization down migration removes platform_organization without modifying platform_identity.

## S1 access-control order and rollback

Apply `0001_identity`, `0002_organization`, `0003_role_catalog`, then
`0004_access_control`. Migration 0004 owns `platform_access`: policy revisions/version/trust state,
decision audit, pending Outbox, separate machine bindings/Business Role assignments, and a finite
administrator-action catalog. Its additional triggers on existing platform tables serialize
security changes, reject cross-kind bindings and preserve a recoverable last administrator.
It does not rewrite the earlier migrations, consult provider-private schemas or grant anyone
authority automatically. Explicit operator initialization is a separate local command.

The active trusted issuer/environment are immutable after initialization. A registered provider
outside that trust configuration cannot count as a backup administrator. Current platform facts
and policy versions are read within one transaction. V1 uses a PostgreSQL security-state row lock
to order requests and mutations across processes; this deliberately favors correctness over
throughput and requires later representative concurrency/performance evaluation.

For the dedicated disposable S1 test database only, reverse 0004 → 0003 → 0002 → 0001.
The 0004 down script is transactional and uses no CASCADE; a future foreign reference blocks it
and rolls back the entire down. Tests verify up/down/up and preservation of prior platform users,
role assignments and history. Do not apply destructive down to a real installation: security
history is durable evidence. Production rollback stops protected access or deploys a compatible
still-enforcing application while retaining all security tables. Exposing the pre-enforcement
application, dropping history or reopening bootstrap is not an approved recovery strategy.

## S4 capability operator intents

Apply 0025_capability_operations after 0016_capability_invocations (and the S1-S4 migrations required
by enabled services). It owns platform_capability_operation only, with RESTRICT links to existing
invocations, immutable intent, constrained revision/state transitions and atomic append-only Outbox.
It changes no earlier migration or stored invocation. Roll back 0025 before 0016 in disposable tests;
unknown foreign references block the entire transactional down. Operational rollback stops admission/
workers and retains operations, original/child effects and all event history. Never execute destructive
down on a real installation. Startup and workers do not apply migrations or bootstrap permissions.

Migration 0026_discovery_jobs depends on exact 0015 integration binding identities and is used with
0018 discovery results. It owns only platform_discovery_job; pending/running/completed job identity
and append-only Outbox cannot be rewritten or silently requeued. Apply 0015/0018 before 0026;
disposable rollback removes 0026 before 0015 without changing prior DiscoveryRun evidence. Unknown
foreign references block the transactional down. Operational rollback retains jobs and results and
stops their worker; it never runs destructive down or resets pending history.

## 0059 notification Channel governance

0059 is the next additive migration after the current 0058 queue; it owns only
`platform_channel` and directly references platform-owned Human identities from 0001.
It has no dependency on plugin schema functions. The running protected API also requires
the usual S1 access migrations; local Outbox delivery requires existing 0020/0021.
Use the explicit ChannelMigrationRunner; construction/startup never migrates or grants.
Its five tables preserve exact version/receipt/event sources, immutable creator owner,
closed TEST/local-intent configuration and atomic command completeness.
Down is transactional/RESTRICT and is for owned disposable fixtures only. Unknown
dependents stop and roll back down. Operational rollback disables admission and retains
all Channel/history/Outbox data; no shared database or old volume reset is authorized.

## 0061 TEST process-memory credential metadata

Approved CR-S6-LOCAL-MODEL-001 adds seven `platform_model_credentials` tables through
`ModelCredentialMigrationRunner`, explicitly after model governance/identity migrations.
0060 remains reserved for the separate unapplied local-notification draft; 0061 has no
0060 dependency. No migration is registered for automatic startup or grants rights.
Only non-secret owner/generation/revision/test/receipt/Outbox facts persist. All seven
tables reject TRUNCATE; source checks and deferred journal constraints reject incomplete
commands. Down uses RESTRICT and a single transaction, for owned disposable fixtures
only. Operational rollback disables admission and retains evidence; it does not run down.
Actual synthetic PG up/down, late unknown-view rollback and populated seven-table
backup/restore are recorded in `docs/tasks/S6-model-shared-integration-20261008.md`.

`0063_analyst_provider_receipts` adds the explicitly approved Provider Analyst
variant and its admission/completion references, claim binding and per-revision
atomic guards. It retains the legacy Analyst payloads and corrects only the SQL
alias collision in 0062's original source function. Down refuses all Provider
Analyst history. It is not included in the manual environment's approved 61-file
migration snapshot; qualification and a separately recorded updated snapshot are
required before that environment can apply it.

`0064_connection_provider_receipts` depends on 0061/0062 and composes with 0063.
It adds immutable internal connection-test admission and exact successful completion
references, per-transition revision/Outbox completeness and a separate claim-binding
trigger. Legacy synthetic rows/wire keys remain unchanged. Down refuses all retained
Provider test history. Apply only through the explicit migration runner; startup never
migrates. It is not added to the manual environment's approved snapshot here. Joint
0063/0064 synthetic backup/restore and compatibility evidence belongs to
`docs/tasks/S6-connection-provider-lifecycle-20261009.md`.

## 0069 explicit TEST model re-enable

CR-S6-MODEL-ENABLE-001 A allocates 0069 after checking S7 reservations 0066/0067 and
the independent protected 0068 draft. ModelEnableMigrationRunner applies only 0069 after
0048; it neither registers startup migration nor alters the manual approved manifest.
Only Registry may reverse disabled in TEST, with identical configuration/digest and an
atomic registry.enabled event. Existing shared draft_guard and Policy stay unchanged.
Code approval does not apply this migration or grant enable on the actual platform.
Down is transactional, RESTRICT, disposable-only and refuses retained enable events;
operational rollback closes admission while preserving histories.

## 0070 explicit V1 installation admin

Approved CR-S6-V1-MENU-ADMIN-001 adds immutable activation, non-secret ordered default
admin setup journal, and deferred last-installation-admin protection across identity,
roles and policy changes. It depends on 0001–0004 and does not touch 0068. The explicit
runner applies only 0070; no startup/manifest auto-migration or automatic grants. Down
refuses retained setup/activation history; operational rollback preserves history and
a usable administrator. Actual single-Human promotion requires verified backup/restore
and separate explicit approval. Shared roles and other users remain unchanged.

## 0077 business policy runtime audit

CR-K01-BPP-001 sections 6/8 authorize an additive immutable runtime observation table in
`platform_business_policy`; management audit/receipt contracts and earlier migrations stay unchanged.
Requires existing Identity/Business/Runtime tables and 0075–0076. Stores exact frozen capability/policy
source, definition version, observed head etag, authority version, actor/command/trace and decision.
Source and restrictive foreign keys reject mismatches; update/delete/truncate reject.
Owning-transaction rollback retains the captured observation with an explicit rollback marker,
without replaying authorization or an external effect. A storage failure cannot return authorization.
The separate explicit runner and ordered checksum manifest register 0077; application startup does
not migrate. Verification uses disposable databases only. Down refuses retained audit history;
operational rollback preserves this table and compatible reader/guard, with new admission closed.

## 0078 Agent exact published knowledge references

Approved CR-WORKORDER-AGENT-REPLY-001 D replaces only the empty-knowledge condition in
`platform_agent.runtime_test_claim_source_guard()`. The remaining 0040 source checks are
byte-for-byte preserved. Empty arrays remain valid; nonempty arrays require at most 100
exact references with only string `resource_id`/`version`, canonical lowercase UUIDs,
positive 1–9 digit revisions and no duplicate pair. No table, column, enum, grant, stored
hash or provider admission changes. Current publication/source authorization remains an
application check and does not depend on this migration granting access.

The ordered local manifest now contains 74 migrations, retaining the prior 73 pins.
Apply 0078 explicitly in one transaction; API startup never runs it. Down takes a write-
conflicting lock and refuses when a retained claim references an Agent with nonempty
knowledge. Without such a claim it restores the exact 0040 function. Never delete history
to make down possible. The offline `tools.local_acceptance.agent_knowledge_guard_probe`
module prints rollback-only SQL exercising the exact new expression; it opens no database.
Actual trigger, Outbox/idempotency and up/down/up validation remain separate PostgreSQL
checks and must preserve the target's existing facts.

## 0079 Credential test requester

Approved CR-PLATFORM-SIMPLIFY-001 step 3a (A9) adds one nullable
`requested_by uuid REFERENCES platform_identity.platform_users(id) ON DELETE RESTRICT`
column to `platform_model_credentials.connection_test`, recording the Human who
requested a shared TEST credential connection test. No backfill, no change to
existing columns, constraints, foreign keys or triggers; the custodian `owner_id`
and its composite foreign keys are unchanged. Down drops only the additive column.
The ordered local manifest now contains 75 migrations, retaining the prior 74 pins.
Apply 0079 explicitly in one transaction; API startup never runs it.

## 0101 enterprise Action evidence (A-2)
Adds `platform_agent.enterprise_action_executions` (confirmed conversation offer -> capability
invocation link, immutable, source-guarded) and
`platform_publication.enterprise_action_executions` (candidate-test evidence for enterprise
Actions, registered in `execution_evidence` through the new `enterprise_action_id` column and an
extended CHECK/source guard). Existing rows, tables and Action evidence are unchanged. Down
refuses while any enterprise Action row exists, otherwise restores the previous CHECK and
guard exactly. Apply explicitly in one transaction; API startup never runs it.

## 0102 enterprise Action offers (A-2)
Extends the `platform_agent.action_offers` payload CHECK with a third target kind
`enterprise_action` (no task, agent_session source only) and adds its own source guard trigger,
which repeats the session/publication/deployment/field checks of the Start guard. Existing Start
and Task offers, confirmations and guards are untouched. Down refuses while an enterprise Action
offer exists, otherwise restores the previous CHECK exactly. Apply explicitly in one transaction.

## 0103 person and organization removal
Adds `deleted` to the `platform_identity.platform_users.status` CHECK (logical person deletion; terminal and never an enabled principal). Organization units and organizations reuse the existing `archived` status. Down refuses while a deleted person exists.

## 0104 node completion notifications
Adds `platform_runtime.node_notifications` (one inbox row per recipient, unique per task/terminal revision/recipient, per-recipient `read_at`) and `node_notification_runs` (processed marker per task revision). Down refuses while notifications exist.

## 0105 remove model limits
Surgically upgrades `platform_provider_execution.source_guard()` so a chat price record may omit `max_tokens`, a completion is no longer rejected for exceeding a token cap or the reserved cost (actual tokens and cost stay recorded and must be non-negative), and the per-admission money budget no longer blocks a claim (the single-attempt limit stays). Replaces `platform_knowledge_execution.dispatch_guard()` so embedding dispatch is no longer limited by budget exhaustion or expiry. Down restores both functions and refuses while uncapped model admissions exist.

## 0106 unit leader
Adds nullable `organization_units.leader_user_id` (FK to platform users, SET NULL) with a trigger that requires an enabled person, and a trigger on `platform_users` that clears the leader when the person is no longer `enabled`. Down drops the triggers and the column.

## 0107 super administrator
Adds the immutable `platform_access.super_admin` singleton and triggers that stop that person from being disabled, deleted or losing `installation_super_admin`. Administrators remain the active holders of `installation_super_admin`; everyone else is an ordinary user. Down drops the triggers and the table.

## 0108 business subject policies
Adds `platform_access.business_subject_policies` (policy rows keyed by a person / department / unit-leader subject with `data_scope` including `instance_participant` and a `field_scope`) with history immutability, and the append-only `platform_business_policy.subject_dependencies`. Role policies are untouched. Down refuses while rows exist.

## 0109 policy subjects without roles
Relaxes `platform_business_policy.versions.definition` so a version may carry `any_of_subjects` and no `any_of_roles`. Down refuses while such versions exist.

## 0110 resource tenants

Stage B6: the nine tenant-owned resource roots gain an immutable `tenant_id` referencing the
root organization; existing rows are backfilled with the single enabled root. Down drops the
column, trigger and function.

## 0111 resource tenant defaults

Stage B7b: drops the single-tenant default of `tenant_id` on the nine roots, so every INSERT must name its tenant. Down restores the default to the only enabled root and refuses unless exactly one exists.

## 0112 session analytics calls

Stage C2a-2: the fixed-tool call ledger `session_attachment_calls` also retains `query_process_metrics` and `show_chart` calls (inputs and result summaries only, never field values). Down refuses while such calls exist.

## 0113 process analytics models

Stage C2b: schema `platform_process_analytics` with the per-business analytics model draft (optimistic revision), immutable versions (content hash), the published pointer and accuracy-test runs with per-case results. Tenancy is inherited through the business foreign key. Down refuses while drafts or versions exist.

## 0114 analytics model execution

Stage C2b: the `analytics-model/1` provider execution profile. Adds `model_call` and `model_call_result` (one request row per bounded model call, the workload authority for the `process_analytics_model` claim source), `evaluation_run.heartbeat_at`, the claim-source constraint value and the provider source-guard branches (profile admission, workload match, workload existence, allowed context). Down refuses while calls or claims of this source exist.

## 0115 analytics model draft requests

Stage C2b: `draft_request` (durable AI draft requests, one open request per business, state queued/running/completed/failed with heartbeat) and `evaluation_run.restricted_user_id`, so a worker can execute queued drafts and evaluation runs outside any request. Down refuses while draft requests exist.

## 0116 analytics draft diagnostics

Stage C2b: `draft_request.raw_output` and `validation_errors`, kept when an AI draft fails validation (the reply is generated from the data dictionary only).

## 0117 browser steps

Stage D1: `platform_browser.step` (audit ledger of agent browser steps: tool, url, page title, action summary with typed text redacted to its length, outcome, timing) and `platform_browser.screenshot` (PNG evidence). Both follow the conversation (cascade). The existing content store only keeps immutable text files, so screenshots live here. Down refuses while steps exist.

## 0118 browser site accounts and pending actions

Stage D2: `platform_browser.site_credential` (a user's site accounts; username and password in one AES-256-GCM ciphertext under a separate master key, never returned by an API; soft deleted) and `platform_browser.pending_action` (browser actions awaiting the user's confirmation or secure input, with the page fingerprint verified before execution and the encrypted input erased after typing). Down refuses while rows exist.

## 0119 browser session calls

Extends the tool-name check of `platform_conversation.session_attachment_calls` with the nine browser tools. Without it the session ledger rejected the first browser call and failed the turn. Down refuses while browser calls exist.

## 0120 browser takeover

Stage D3: `platform_browser.takeover` (a human takeover of an agent browser context, one open per conversation), `takeover_frame` (the latest live frame) and `takeover_input` (ordered input queue: click, drag with its recorded path, wheel, text, key; typed text encrypted until used). Also adds `browser_handoff` to the tool-name checks of the browser step ledger and the session call ledger. Down refuses while takeovers or handoff calls exist.

## 0174 runtime entry subjects selector

CR-LIVE-TEST-FIXES-20261221: `platform_agent.runtime_subjects_complete()` (0032) accepted only the `users` and `business_roles` access kinds, so saving a test entry selected by people / departments (`subjects`, stored only in the revision payload) failed at commit with `runtime configuration selectors incomplete`. The function now also accepts `subjects` with a non-empty subjects array and no access rows. Down restores the 0032 body (a stored `subjects` revision would then no longer commit).

## 0175 wechat binding unbound reason

CR-CHANNEL-CLAWBOT 4.9: `platform_channel_wechat.bindings.unbound_reason` (`user` or `rebound`, NULL for bindings unbound before this). `rebound` marks a binding retired because the same WeChat user was bound to another platform account; the old account's binding page shows a notice from it. Down drops the column.
