# CR-S6-001 — Model Registry and policy metadata

Status: APPROVED A1+A2+A3 on 2026-10-04 at 04:51:11 UTC. The user replied
“同意” to the explicit A1+A2+A3 proposal relayed by the coordinating thread.
Implementation and validation status are separate in `S6-S7-implementation.md`.

Migration ownership clarification within this approval: 0048 owns the schema,
registry/revisions, shared append-only Outbox and shared guard functions. 0049
depends on 0048 and existing Agent storage and owns policy/revisions/reference
edges only. Apply 0048 then 0049; disposable down reverses that order. Shared Outbox
history remains until 0048 down; operational rollback retains it.

## Decision requested

Approve **A1 + A2 + A3** together for the first S6 implementation batch described
below. This is a bounded metadata batch, not a claim that all S6 is complete.

- **A1:** authoritative Model Registry metadata, immutable revisions and existing
  M01 pages connected to real HTTP/PostgreSQL.
- **A2:** Platform/Agent policy drafts with exact model references, explicit units,
  revision history and a non-executing constraint projection on existing M03/A02/M13.
- **A3:** the finite independent permissions, additive storage, atomic events and
  compatibility/validation/rollback rules below.

Recommendation: approve A1+A2+A3. Alternative: keep preview-only pages until a wider
S6 contract is approved; this delays useful persistent configuration. Do not use
existing Business/Agent grants as model-administration grants or generic preview
CRUD as an implicit public contract. Approval of only A1 requires the corresponding
A3 registry subset and leaves policy work blocked; A2 depends on A1 and all of A3.

The reason for approval is concrete: `EXECUTION_PROTOCOL.md`, Actions requiring a
Change Request, requires preparation and approval before changing public Backend
Contracts, permission models or schemas/migrations. None of these proposed S6
contracts/actions/tables exists at start HEAD `7240b02`.

## Current authoritative sources and gap

P0: Product/Domain/Architecture/Access Control/UI/Frozen UI/Tech Stack/Dependency
baselines, ADRs 0004–0006 and V1 DoD. Platform AI and Agent Runtime pools are separate;
lower scopes only tighten mandatory policy. AI cannot create global resources.
Exact immutable references, current authority and no implicit grants remain required.

P1 mapping: `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md` and route coverage identify
M01 (`9:11`), M03 (`28:1001`), A02 (`9:15`) and M13 (`110:1363`). Reuse
`/settings/models`, `/settings/models/:id`, `/settings/model-policy` and
`/agents/:id/model-policy`; no Figma edit, new sidebar, route or scheduling CTA.

P2/P3: `contracts/agent-assembly.v1.md`, `access-control.v1.md`;
`agent/domain.py` already has exact `ResourceReference` model-policy references.
`authorization/catalog.py` has no model registry/policy actions. `System.tsx`,
`system-admin.ts` and `AgentModelWorkspace.tsx` have the relevant preview forms.
Registry/verification API mode explicitly rejects unsupported operations. Policy
revisions use browser preview records. Those P4 defaults do not define server policy.

## A1: registry contract proposed for approval

Owning new contract: `contracts/model-governance.v1.md` (create only after approval).
Closed DTOs reject unknown fields. Existing authentication, error envelope, trace and
current Platform User resolution apply. No caller-supplied actor, authority, health,
capability evidence or effective-state fields are accepted.

| Method/path | Request and result |
| --- | --- |
| GET `/v1/model-registry` | `limit` 1–100 (default 50), `offset` >= 0; server-authorized rows, deterministic ID order, bounded page. Optional exact environment filter (TEST or PROD); no caller-supplied owner/scope. |
| POST `/v1/model-registry` | `{configuration, reason}` creates stable registry ID, revision 1 and immutable metadata revision; returns 201. |
| GET `/v1/model-registry/{id}` | Current metadata revision and separate current disabled flag, verification/credential status and runtime eligibility. |
| PUT `/v1/model-registry/{id}` | `{expected_revision, configuration, reason}` appends a revision; stale revision returns 409 and makes no write. |
| GET `/v1/model-registry/{id}/revisions` | Same bounded paging; immutable historical payloads, actor/trace/time. |
| GET `/v1/model-registry/{id}/revisions/{revision}` | Exact historical revision, with current availability reported separately. |
| POST `/v1/model-registry/{id}/disable` | `{expected_revision, reason}` records current denial and an event; retains all revisions and references. Repeated request at the same old revision conflicts; no silent retry. |

`configuration` has exactly: `name` (1–160), `provider` (1–80), `model_id`
(1–200), `endpoint` (1–2048), `type` (Chat/Embedding/Vision/Reranker), `location`
(local/cloud), `environment` (TEST/PROD), nullable `credential_reference` (max 200).
The reference is opaque `credential://` metadata with an identifier-only suffix;
it cannot contain userinfo, query, fragment or secret bytes. Missing/unresolved
references are allowed in a draft and are always unavailable for execution.
There is no credential lookup, secret input or credential-store mutation in A1.

Endpoint validation rejects userinfo, query, fragment and non-HTTP(S) schemes;
cloud requires HTTPS; HTTP is permitted only for a local loopback draft. Storing
an endpoint never resolves DNS, tests a connection, creates an egress permit or
admits local models. Model/provider names are user metadata, not verification.

Each response includes stable `id`, current `revision`, selected immutable revision,
`configuration`, `disabled`, `verification_status=unverified`,
`credential_status=unresolved`, `verified_capabilities=[]`, `runtime_eligible=false`,
and audit timestamps. Historical metadata remains unchanged on disable. Revisions
do not inherit synthetic or prior-model verification. Reasons are required, 1–2000
characters, with secret-free validation messages.

No activate/enable/test/delete endpoint is introduced. M01 test/gateway actions in
real API mode explain the pending integration boundary; synthetic preview success
cannot update the real registry. New metadata revisions preserve old exact refs.

## A2: policy contract proposed for approval

| Method/path | Request and result |
| --- | --- |
| GET `/v1/model-policies` | Authorized bounded list, same paging rules; optional exact pool and Agent filters only narrow authorized results. |
| POST `/v1/model-policies` | `{configuration, reason}` creates a policy identity and immutable draft revision 1. |
| GET `/v1/model-policies/{id}` | Current draft and independent non-effective status. |
| PUT `/v1/model-policies/{id}` | `{expected_revision, configuration, reason}` appends a draft revision with atomic conflict detection. |
| GET `/v1/model-policies/{id}/revisions` | Bounded immutable revision history. |
| GET `/v1/model-policies/{id}/revisions/{revision}` | Exact revision. |
| GET `/v1/model-policies/{id}/constraint-projection` | Non-executing projection of exact parent and draft constraints with missing/denied/unverified reasons; never reports an active runtime policy. |

Policy configuration is closed and contains `name`, `scope` (platform/agent),
`pool` (platform_ai/agent_runtime), `environment`, nullable `agent_id`, nullable
exact `parent_policy` reference, `bindings`, `limits`, `data_location`
(local/cloud), and `cloud_fallback` boolean. Scope/pool/environment/Agent ownership
are immutable after creation. Agent scope requires the stored Agent identity,
agent_runtime pool and an exact platform/agent_runtime parent. Platform scope has
no Agent or parent. Platform AI and Runtime parents cannot substitute for each other.
One editable policy identity per `(scope, pool, environment, agent_id)` is proposed;
its draft history is linear. No process-local default becomes an active policy.

Bindings use existing exact `ResourceReference {resource_id, version}` shape, where
version is the positive decimal registry revision. Unknown/latest/current/wildcard,
wrong-environment and currently disabled references fail save. Unverified existing
references can be retained only in a clearly non-effective draft. No draft can
satisfy TEST availability or provider execution readiness through A2. Existing
Agent freeze may retain an exact reference under its current authoring contract;
that still makes no assertion that the referenced model/provider is available.

Platform AI binding keys are the existing six tasks: business_modeling,
structured_extraction, workflow_analysis, document_vision, test_generation and
background_evaluation. Agent Runtime keys are fast, reasoning, vision, reranker and
fallback. Missing optional/draft bindings are represented as missing; no substitute
model is inferred. Declared type can reject an incompatible draft choice but cannot
assert verified capability.

`limits` accepts only optional explicit fields: `concurrency`,
`modeling_concurrency`, `evaluation_concurrency`, `requests_per_minute`,
`tokens_per_minute`, `timeout_seconds`, `max_output_tokens`, `context_tokens`,
`retry_limit`, `daily_tokens`, `daily_money`, `monthly_money`.
Integer ceilings must be positive, except retry_limit may be zero. Monetary values
are `{amount: decimal-string, currency: three-uppercase-letter-code}` with amount
nonnegative and at most six fractional digits; no conversion/exchange rate is implied.
Missing units/currency are incomplete, not zero/unlimited or a guessed token budget.
Output cannot exceed context. Drafts may be incomplete; the projection explains why
they are not ready. Save requires a reason and a current exact read of referenced data.

Where both parent and child define a comparable ceiling, child must be no greater.
Currency must match for money comparisons; mismatches/missing mandatory parent facts
cannot produce an eligible projection. Locality/fallback only tighten. Current
mandatory Data Egress restrictions remain an additional runtime gate, never replaced
by this draft projection. No scheduler, priority, quota reservation, metering,
credential authority or runtime activation is added. Saved monetary metadata is
**not approval of paid calls**, including the later DeepSeek experiment.

Reuse existing forms, with explicit units/missing-unit messages and Draft / not
effective / unverified states. Preserve dirty input on 409, clear unauthorized data
on identity/permission changes, and reload server data after success. Do not add a
second configuration page. Existing real Agent Draft update may retain an exact
policy reference through its approved contract. Incomplete/unverified policy must
fail runtime admission; this batch does not change Agent freeze requirements or
rewrite an old Agent snapshot.

## A3: authority, storage and transactions

New finite Platform-domain actions only:

| Resource | Actions | Authoritative target |
| --- | --- | --- |
| model_registry | read, create, update, disable | Stored registry ID and immutable environment; create uses installation resource plus requested environment. |
| model_policy | read, create, update | Stored policy ID/environment; Agent policy additionally requires current agent_definition read for reads and update for writes on that exact Agent. |

Human principals only. Existing S1 `all` or `explicit` scopes must match authoritative
IDs; no organization scope is inferred for installation resources. List filtering
uses current per-row decisions. Create requires installation-wide authority because
the target does not yet exist. All actions require explicit current grants;
ADMIN_ACTIONS, bootstrap and Business grants remain unchanged. Permission audit
uses the existing decision service. Revocation applies on the next read/write and
cannot be cached away. No AI or Service principal gains registry creation authority.

Proposed next additive files, subject to rechecking numbering immediately before
approved implementation: `0048_model_registry.{up,down}.sql` and
`0049_model_policy.{up,down}.sql`, after the observed final migration 0047.
They own only new `platform_model_governance` objects:

| Table | Required columns and invariants |
| --- | --- |
| registry | UUID PK; positive current revision; immutable environment; disabled boolean; created_by/created_at/updated_at. |
| registry_revision | `(registry_id, revision)` PK; closed validated configuration JSONB, SHA-256 content digest, actor_id, trace_id, reason, created_at; append-only; RESTRICT FK to registry. |
| policy | UUID PK; positive current revision; immutable scope/pool/environment/nullable Agent ID; unique editable identity above; Agent identity RESTRICT FK where applicable. |
| policy_revision | `(policy_id, revision)` PK; closed validated configuration JSONB, content digest, actor/trace/reason/time; append-only; RESTRICT policy FK. |
| policy_model_reference | Exact policy revision + binding key PK; exact registry ID/revision RESTRICT composite FK; derived only from validated bindings in the same transaction. |
| policy_parent_reference | Exact child policy revision PK; exact parent policy/revision RESTRICT FK, same environment and pool, platform parent only. |
| outbox | UUID event PK; aggregate type/ID/revision, operation, actor/trace/time and closed secret-free metadata; append-only. |

Required DB checks cover positive revisions, enum values, scope/Agent consistency,
valid JSON object/digest and the disabled flag. Content rows/events are immutable;
optimistic revision and row locking serialize updates. Public validation enforces
closed configurations and units; database constraints protect structural invariants.
No secret column, provider evidence, callback, network permit or active-policy pointer.
Registry environment is immutable; moving environment requires a new draft identity.

Persist mutation, revision, reference edges and outbox in one platform transaction;
failure rolls all back. Reuse existing outbox delivery infrastructure with an explicit
versioned internal consumer registration, no inferred external destination or historic
replay. Delivery receipt/retry/deduplication is separate from immutable event content.
Events are versioned `model-governance.v1`: registry.created, registry.revised,
registry.disabled, policy.created and policy.revised. The internal metadata-change
consumer records processing receipts only; it never activates or invokes a model.
No installation startup auto-migration or auto-grant. No new dependency is required.

## Compatibility, rollout and rollback

- Existing contracts, S5 test_adapter evidence and frozen hashes remain byte-stable.
  Preview records are never automatically imported into authoritative storage.
- Opt-in real module adapters use the existing authenticated transport. Errors cannot
  fall back to localStorage success. Unsupported provider/testing features stay explicit.
- Existing modeling/Agent resolvers may read exact S6 metadata but return unusable
  until separate admission evidence exists. No missing reference becomes a default.
- Migrations are explicit, additive and exercised only in task-owned isolated PG.
  Down 0049 then 0048 is tested on newly owned disposable fixtures; RESTRICT blocks
  unknown dependent objects. Never delete/reset the existing task/shared database.
- Operational rollback disables the new adapter/routes or deploys a compatible
  enforcing build, retaining tables, drafts, events and audit. No destructive down
  on real installation; no rollback to permission bypass or synthetic availability.

## Validation and implementation boundary after approval

Real PostgreSQL/public HTTP: create/read/revise/history, restart retention, immutable
old revisions, concurrent writers/409, transaction rollback, event delivery/retry/
deduplication, unauthorized/Service/cross-environment requests, revocation, exact
Agent ownership, disabled refs, unit/currency/tightening failures and unknown fields.
Assert no provider call, DNS/credential resolution, permission grant or active policy.

Browser: the actual existing pages in API mode; save/reload, draft recovery, conflict
input preservation, no stale data after identity/revocation, existing exact Agent
navigation, disabled verification/gateway controls and error-without-preview-fallback.
Record real-API tests separately from transport doubles; inspect representative
screenshots without claiming human visual approval. Run relevant API lint/typecheck/
non-model regressions, full Web lint/typecheck/test/build, baseline and boundary checks.

After approval update the owning contract, Access Control/Architecture baseline
addenda, migration ownership README and frontend gap/mapping records with actual
implemented scope. No new ADR decision is assumed; if implementation requires a
different storage/boundary, stop with a narrower follow-up CR.

Protected provider_boundary.py/provider_http.py/deepseek_protocol.py and its test,
plus the other 37 paths remain untouched. No real credential, paid model call,
external egress, new dependency, Figma/DSH Core change, PROD action or push/PR.
Knowledge/plugin contracts and S7 release/channel contracts are separate unresolved
decisions recorded in the task; this packet does not approve them or waive S5 gates.
