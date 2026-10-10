# S7 release, routing rollback and channel management — implementation design

Status: **PROPOSED / concrete contract and authority decisions pending coordinator review**.
No S7 production code, HTTP contract, permission, migration or PROD state is changed
by this document. This is an implementation packet, not release acceptance.

## Authority, ownership and source order

On 2026-10-10 the user requested completion of the remaining work, explicitly
separating code implementation from actual PROD changes. The integration coordinator
assigned this document exclusively to the Business/Agent TEST window, confirmed no
other S7 owner, and retained shared App, main/composition, contracts and permissions.
This source inventory is pinned to `655c4ac96602f44e8e8099349bc1e1424c5ed515` on
`codex/business-agent-test-ui-20261010` in its independent worktree. Existing protected
work and the main checkout remain untouched. No new dependency is proposed.

Apply AGENTS and P0 > P1 > P2 > code > fixtures > assumptions. Sources are
[Product](../baseline/PRODUCT_BASELINE.md), [Domain](../baseline/DOMAIN_MODEL.md),
[Frozen UI](../baseline/FROZEN_UI_RULES.md), [V1 DoD](../baseline/V1_DOD.md),
[Execution Protocol](../baseline/EXECUTION_PROTOCOL.md),
[S6/S7 record](S6-S7-implementation.md),
[formal page mapping](../frontend/FIGMA_IMPLEMENTATION_MAP.md),
[Agent TEST](../../contracts/agent-runtime-test.v1.md),
[Conversation Action](../../contracts/conversation-action.v1.md), and
[notification Channel](../../contracts/notification-channel.v1.md).
The formal P01/P02/P03/P04/P05/P06/P07/P08/P10/P11/P12/P13/P14/P15/P16/P17 mapping is the
navigation/layout source; its historic Mock screenshots are not API acceptance.
No new Figma board or navigation entry is requested.

The historical model-before-S7 sequence still gates real release acceptance. This
window prepares design and implementation splitting; the document does not activate
S7 code or skip real model readiness, V1 Gate A/B or external integration. Newer
coordinator runtime/knowledge commits must be reconciled before implementation.
Ordinary technical implementation choices remain delegated; new shared contracts,
authority and protected-file boundaries are coordinated explicitly.

## Current facts and exact gaps

| Existing source | Usable fact | Not supplied by it |
| --- | --- | --- |
| Agent assembly/entry/runtime-test contracts | Immutable Agent Version, exact capabilities, revision-bound TEST entry configuration, retained selected Query test, explicit TEST availability | General release Deployment, PROD admission, Action-only passing coverage, promotion or route rollback |
| `release.ts` | Existing UI calls and guarded synthetic preview behavior | Real publish/confirmPromotion/state/route commands; API mode explicitly rejects them |
| `release-snapshot.ts` | Display classification and preview comparison patterns | Authoritative immutable dependency capture; generic `RecordModel`/client-created JSON must not become source of truth |
| `deployment-policy.ts` | Tightening-only preview checks and explicit unknown limits | Production policy override API or enforcement |
| `ReleaseWorkspace`, `ReleaseOverview`, `ReleaseCandidate`, `ReleaseResults`, `ReleasePreflightChecks` | Existing P-series page, comparison, confirmation, blocked and result surfaces | Real persisted command/receipt/routing state, permission projection and crash recovery |
| `notification-channel.v1`, CR-S6-C5-003 | Governed exact TEST `local_intent_only` Channel references and local notification-intent provenance | Conversation channel binding, WeCom/Feishu connectivity, external sending, PROD channel configuration or secrets |
| S3 `WorkflowDeployment`, runtime authorization and current dependency validator | TEST environment and exact TEST dependency qualification | PROD Business/Workflow execution or environment-aware current authority; a release route alone cannot supply these |
| Existing Conversation/Action API | Current Human owner, entry and Business authority; explicit confirmation; original command receipt | Release permission, external channel identity verification or production qualification |

Notification Channel metadata and Conversation Channel Binding are different
aggregates. Reusing their names, IDs or five metadata rights would silently broaden
approved authority. Existing preview `release.publish` entitlement is not a backend
grant. Agent administration, bootstrap, Business Roles and TEST deploy rights also
do not imply release or rollback authority.

## Invariants retained throughout implementation

1. TEST-to-PROD routes the same immutable Agent Version and complete dependency
   snapshot. Promotion cannot rerun assembly, select `latest`, replace a Knowledge
   index/model policy or rebuild an artifact under the old version ID.
2. Frozen payload, qualification evidence, deployment lifecycle and current routing
   are separate facts. New revocation/disable can block a previously valid snapshot.
3. Rollback changes new-Conversation admission routing to a qualified historical deployment.
   Existing Instance/Task identities, creation-time Business Version, confirmations,
   completed effects, audit and Outbox history stay intact; no compensating business
   operation or migration down is implied.
4. Each command checks current independently granted Human authority and exact data
   scope. Service Identity never substitutes for Human release confirmation or task
   approval. Current runtime actions keep their separate original checks.
5. Unknown response means read/replay the same scoped command key. No automatic new
   key, false success, regenerated source snapshot or optimistic route switch.
6. Changing Channel never expands audience, Business authority, model/data egress or
   confirmation semantics. Secret references are opaque; forms/readbacks/audit never
   carry raw credentials. Real delivery is separately admitted, never a preflight
   side effect.

## Blocking decisions before implementation

The coordinator-owned concrete CR and contracts must resolve D1–D6 before S7-A.
These are code boundaries, not requests to operate PROD or change real grants.

| Decision | Exact gap and proposed safe boundary | Required contract acceptance |
| --- | --- | --- |
| D1 Environment execution bridge | Current WorkflowDeployment is TEST-only; S3 decisions use TEST resource facts; dependency validation accepts TEST enterprise capability contracts. Business publication and Conversation Action contracts are also TEST-only. | Specify environment-qualified Business capability eligibility, Workflow artifact/deployment mapping, enterprise dependency qualification, Human/machine authorization context and Gateway/S3 admission. A PROD route must neither relabel TEST facts nor reuse TEST-only grants. Preserve original rows/hashes/grants; absent/wrong-environment qualification rejects. |
| D2 Immutable payload and environment overlay | Keep one canonical content/dependency snapshot across TEST and PROD. Candidate intent, deployment lifecycle, audience, Channel configuration and routing have separate identities/digests. | Define byte-equivalence of the canonical payload and the exact binding/policy overlay qualification. Environment/Provider bindings are already exact enterprise contract content: no implicit endpoint, credential, model or index replacement. Agent channel_intent currently permits only Web/H5; external channels require explicit versioned compatibility, never reinterpretation of old Versions. |
| D3 Complete qualification and evidence authority | selected_query proves one Query only, including on a mixed Agent. It does not qualify Actions or a real model/engine/Channel. TEST claim and Conversation reads are owner-scoped. | Define per-capability/operation/input-class coverage, exact dependency/artifact/model/channel evidence producers and current invalidation. A different release operator uses an independently authorized minimal server attestation, not tester grants or private Conversation/messages. Missing coverage blocks release. |
| D4 Routing and in-flight work | Stable binding-head identity and uniqueness scope must outlive configuration revisions. New Conversations use the head; existing Conversations and Instance/Task versions stay pinned. | Specify pending offers, confirmed-but-undispatched invocations and enqueued commands separately for rollback/pause/revoke. Retain current independent admission/dispatch checks, no silent rebind/cancel/compensation; My Work remains independently authorized. |
| D5 Availability lifecycle | Pause, terminal disable and resume are distinct; S5 availability and permanent notification disable cannot define the release lifecycle. P14/P15 already expose pause/resume UI. | Choose finite transitions, independent rights, resume requalification and in-flight work behavior. Broken dependencies must not prevent admission shutdown. Channel config revision must not reset head identity or routing CAS. |
| D6 Deployment policy and identity | P0 requires Platform, Agent and Deployment policy to combine only by tightening. Existing real metadata covers Platform/Agent; preview Deployment checks are not enforcement. API-channel machine authentication does not make a Service Identity a Human owner. | Specify exact environment-qualified Deployment policy reference/inheritance/effective limits and egress. Channel config cannot widen audience/model destinations/budget/Business scope. External channel Human mapping and API machine calling semantics need an explicit shared contract; no Service-to-Human impersonation. |

D2 separates `content_snapshot_hash` from command/intent provenance. Deployment IDs,
environments and routing revisions can differ while the reviewed content snapshot
remains identical. Environment-bound connector/model configuration is a blocking
compatibility decision, not an exemption from immutable snapshot equality.

D3 requires independent qualification rows for every selected Query/Action mapping,
Business/environment admission, Workflow/Gateway artifact, model capability/egress,
Knowledge/index/citation when selected, and each enabled Channel adapter. Unsupported
or untested mappings remain blocked. Synthetic tests support code acceptance only;
they cannot satisfy a real integration row. Attestation must bind exact sources,
recheck current qualification and disclose no other Human's private TEST input.
Qualification must pin an accepted exact TEST availability/deployment and its
configuration/result revisions; an isolated claim/result or Frozen Version is not
a qualified TEST deployment. A0 must name the authoritative source aggregate.

Exact current sources for these gaps: `runtime/domain.py` WorkflowDeployment,
`runtime/authorization.py`, `agent/runtime_dependencies.py` (under
`apps/api/agent_platform_api`); `contracts/enterprise-capability.v1.md`,
`agent-entry.v1.md`, `agent-runtime-test.v1.md`, `conversation.v1.md`,
`conversation-action.v1.md`, `runtime-dispatch-admission.v1.md`,
`model-governance.v1.md`, and ADR 0006. This inventory is not a new contract.

## Proposed persisted boundary for coordinator contract review

The names below describe a concrete proposed slice; they are not callable APIs or
approved new rights. The coordinator owns the final contract/permission decision.

| Proposed fact | Required immutable/current fields and ownership |
| --- | --- |
| Release candidate | Server-generated ID/owner/trace; exact Agent Version/hash; exact source TEST configuration/revision/digest; retained TEST claim/result/evidence hashes; complete authoritative dependency IDs/versions/hashes and runtime artifact pins; content snapshot hash distinct from intended environment/command provenance |
| Preflight evidence | Candidate/hash; authoritative read-set revisions; qualification references and their status; current authority/dependency/egress checks; timestamp and explicit validity rules; structured blocking codes. Missing evidence is blocked, never inferred from green UI |
| Deployment | Exact immutable candidate/snapshot; environment; explicit release command/receipt; lifecycle revisions separate from content. TEST and PROD records refer to identical Agent/snapshot payloads |
| Conversation channel configuration | Typed adapter kind; nonsecret exact configuration revision; governed opaque credential reference when required; qualification evidence and current availability. Schema depends on reviewed adapter contract |
| Channel binding head/history | Stable head ID/uniqueness scope distinct from exact channel/configuration revision and environment; current deployment ID; monotonic routing revision; previous target; original command/actor/trace. Every route change appends immutable history |
| Command receipt and Outbox | Actor + operation + idempotency key + request digest; source/expected revisions; committed result IDs/revisions/hash; audit correlation. Receipt, deployment/routing changes and identity-only Outbox commit atomically |

Prefer the existing platform transaction, security latch, PostgreSQL repositories and
Outbox/Inbox conventions. No second permission engine, arbitrary JSON executor,
distributed transaction, new scheduler or external request inside a database lock.
The migration number must be allocated by the coordinator after reading the current
queue; do not reserve or edit a number from this branch's older baseline.

## Proposed command surface and recovery

| Operation | Closed request and current checks | Canonical result |
| --- | --- | --- |
| Capture candidate | Exact source TEST configuration/result IDs, intended environment, expected source revision, reason, key; server reloads every source | Immutable candidate and actor-scoped receipt; no route mutation |
| Preflight | Candidate ID/hash, key; validate current source/qualification/authorization read-set | Immutable checklist evidence with explicit blocked items; no external send |
| Promote and bind | Candidate/preflight IDs and hashes, exact channel/config revision, expected routing revision, literal confirmation, reason, key | One atomic deployment/routing/receipt transition after repeating current checks |
| Roll back route | Exact prior qualified target deployment, channel/config and expected routing revision, literal confirmation, reason, key | One append-only routing transition; instance facts unchanged |
| Pause/disable admission | Exact deployment/binding head and expected revision, reason, key, independent authority | New admission state and retained history; must remain possible when model/dependencies are broken |
| Read/recover | Exact resource or actor/operation/key; current independent scope before receipt lookup | Canonical persisted receipt separate from the current routing head. 404 does not prove a previous unknown request failed; only identical authorized replay may recover |
| Channel draft/qualification/binding | Closed adapter-specific data and expected revisions; separate metadata/read/configure/qualify/bind decisions | Draft or observed qualification evidence. Structural validation alone is never connectivity or delivered state |

HTTP routes/DTOs must be written as a new versioned release contract by the coordinator;
do not retrofit the current TEST availability endpoints or generic frontend repository.
Suggested stable resource families are release candidates, preflight records, deployments,
channel bindings and command receipts. Exact route strings and finite action names remain
review decisions, preventing accidental implementation against a speculative contract.

Required authority decision: independently scoped read/candidate/preflight/promote,
rollback and disable operations; independently scoped channel configuration/qualification/
binding. Specify owner/resource scope and which collection operations require ALL, using
existing Data Scope semantics. No bootstrap auto-grant or production grant mutation.

Model/knowledge/channel qualification expiry cannot be guessed. Prefer source revision
and current status checks plus authoritative qualification validity; any additional age
limit must be recorded explicitly in the contract. Client clocks cannot approve freshness.
After a lost response, retain the exact key/read-set; display current returned revisions,
compare a 409 without overwriting input, and never report the previous intended target as
the current route. A revoked actor can remain unable to read their historical receipt. Identical replay
of a committed command returns its historical receipt after current authority checks;
it must not reroute again or fail merely because the current head/source advanced.
Read the current head separately, never label the receipt target as the present route.
Changed request digest remains a conflict; configuration updates do not reset route CAS.

## Implementation batches and file ownership

| Batch | Concrete code deliverable after its contract decision | Acceptance and coordination |
| --- | --- | --- |
| S7-A0 shared contract and environment bridge | Coordinator-owned D1–D6 CR/DTO/authority/state-machine decisions, version compatibility and narrowly assigned runtime environment adapters | Isolated checks prove TEST grants cannot authorize the proposed other environment; original TEST/version/history hashes stay fixed. No actual PROD admission. This precedes A/C; unresolved decisions remain blocked |
| S7-A authority/domain/persistence | New owned release domain/service/repository/migration; canonical source capture and receipt guards; no frontend or startup activation | Isolated PG: independent grants, CAS, source forgery, immutable history, atomic receipt/route/outbox, lost response, restart/backup/restore and restrictive disposable down. Shared contract/auth/main/migration registration belongs coordinator |
| S7-B existing P01/P02/P03/P17 pages | Dedicated typed release client and real-page adapter, existing candidate/preflight/confirmation surfaces; exact evidence comparison and retry/readback | Component and real HTTP Chrome denial/conflict/unknown cases. Product file ownership assigned before edits; App/service.ts minimal coordinator patch only |
| S7-C promotion/rollback results | Existing P04/P10/P11/P12/P13/P14/P15/P16 surfaces consume persisted receipt/head/history; no preview audit fabrication | Competing route changes, revoked grants, stale preflight, missing source, rollback to disabled target; verify original Instance/Task/effect hashes and old Business Version remain |
| S7-D channel management | Existing P05–P08 forms backed by a reviewed adapter-specific configuration/binding contract; Web/H5 share Conversation semantics | Secret-reference handling, signature/identity/anti-replay adapter tests, narrowing audience/egress. TEST local notification metadata remains separate. External sender stays disabled without explicit admitted destination/credentials |
| S7-E combined qualification | Build/artifact manifest, release/readiness matrix, operational diagnostics and exact-source Web/H5 checks | Promoted same artifact + dependency snapshot, one required real external adapter and full V1 gates. Synthetic acceptance remains labelled; real PROD operation requires separate execution authorization |

Batch A/B can be implemented and tested with fictional environments once A0 and the concrete
new contract/rights are coordinated. They must not depend on having paid credentials.
Real model/Flowable/channel qualifications can remain named blockers for C/E admission;
absence cannot be patched with a Mock success or relabelled TEST evidence.

No product files are claimed by this design window yet. In particular, ReleaseWorkspace,
shared App/data service, authentication rights, migration runners and runtime composition
remain unmodified pending explicit integration assignment. This document alone is owned
here, preventing competing implementation in the current parallel windows.

## Validation and release decision record

Required negative matrix: no independent right; Service caller; wrong owner/scope;
revocation in both transaction-lock orders; wrong Agent/hash/config/result; Action-only
test evidence and mixed Query-plus-untested-Action evidence; cross-tester private
Conversation access; environment mismatch and TEST-only grants; changed dependency/model/channel; stale preflight/route; identical and
changed-input replay; dropped committed response; concurrent promote/rollback; failed
transaction after proposed route update; timeout/unknown external qualification; no
automatic retry/send; read failures never displayed as empty ready state; response loss followed by another
route/source change then same-key receipt recovery without changing the current head.

Required preservation proof: capture exact existing Instance/Task/version/command/audit
and external-effect references, apply routing rollback in an isolated environment, then
show only future admission routing changed. Backup/restore and restart must preserve
the immutable candidate, route history, original actor receipts and Outbox dedup state.

Evidence uses V1 DoD labels separately: Implemented; Automated PASS; Human Visual
Approval Pending; Real Integration Pending; Blocked. This design has no new runtime
PASS evidence. Real user PROD migration/promotion/rollback, credentials, paid model
calls, external sends, old volumes and existing browser profiles are outside this task.

Next ready: coordinator resolves D1–D6 in the concrete contract/authority packet,
reconciles the newer main baseline and assigns nonoverlapping ownership, then begins
A0 with a small isolated commit. Actual PROD changes remain prohibited. No frozen-source conflict was silently
resolved; the new authority/contract gaps are explicit review items.


## Design checkpoint validation

Independent read-only review completed against the pinned source inventory. D1–D6
make the current implementation gaps explicit, including per-capability coverage and
cross-tester evidence privacy. No new endpoint, grant or migration is presented as
already implemented. Baseline validation, document link checks and diff checks are
the applicable checks; this document does not add runtime or browser PASS evidence.

Handoff status: `PASS_WITH_LIMITATIONS` for the reviewable design/split only. The
coordinator owns A0's concrete shared contract/authority decisions and reconciles the
newer main runtime/knowledge graph before assigning code paths. No product ownership
is transferred by this document, and real PROD/external sending/paid calls stay out
of this window's scope.
