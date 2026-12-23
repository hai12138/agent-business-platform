# Architecture Baseline

## Single environment — CR-SINGLE-ENVIRONMENT (approved 2026-12-09)

[CR-SINGLE-ENVIRONMENT](../tasks/CR-SINGLE-ENVIRONMENT-20261209.md) makes the platform single-environment. The only environment value is
`TEST`; it is kept unchanged in stored records, hashes and contracts, and `PROD` can no longer be
created (validation and migration 0149). In this document, "TEST" means that single environment;
statements about PROD, TEST-to-PROD promotion and separately qualified per-environment bindings
are superseded. Pre-release test runs (test entry, test audience, routing evaluation, admin test
instances, candidate tests) are retained and are not an environment. The authorization scope
string `PLATFORM_AUTHORIZATION_ENVIRONMENT` is a separate concept and is unchanged.

## Approved TEST Agent replies — 2026-10-31

Human approved CR-WORKORDER-AGENT-REPLY-001 A–C in
`../tasks/WORKORDER-TEST-PUBLICATION-20261031.md`: an exact published knowledge
reference may resolve to authorized platform-local source text with provenance;
non-business conversation may produce an explicit bounded reply. Both are
non-authoritative responses with no Business effect or Action confirmation.
Knowledge, history and Business facts do not leave the platform in this slice.
Current source/entry permissions, immutable versions, one-call accounting and
unknown/no-retry rules remain. A–C leave schema/migrations unchanged. Separately
approved D permits only additive migration 0078 to replace the knowledge-empty-array
clause in `platform_agent.runtime_test_claim_source_guard()` with bounded exact-reference
validation. All other source guards, retained payloads and hashes remain unchanged;
down refuses retained knowledge TEST claims. RAGFlow admission, grants and PROD remain
unchanged. See `../../contracts/agent-published-knowledge.v1.md`.

## Approved independent Business policy boundary — 2026-10-23

[CR-K01-BPP-001 A–F](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md) assigns independent
Business policy definitions to platform-owned `platform_business_policy` storage: stable heads,
immutable versions, exact Role dependencies, actor-bound command receipts, audit and Outbox.
Future migrations are additive with Business ownership, version uniqueness/reference integrity and
historical update/delete guards; no existing migration, data, grants or snapshot is rewritten.
Mutation, receipt, audit and Outbox commit atomically. Existing explicitly registered local consumers
deduplicate delivery; no external subscription or notification is implied. No new dependency/engine.

Reuse the central authorization and typed scope boundary. Never wrap live S1 grants as frozen
definitions, convert references into inline requirements, or create a second authorization engine.
Draft binding/readiness/freeze require the current eligible definition; frozen runtime reads exact
historical definition/Role dependencies plus current head/identity/assignment/grant and S3/S4 facts.
The new resolver must not make unsupported top-level/node policy consumers executable merely by
resolving an ID. Publication/Agent consumers need explicit compatible readers and guards; missing
components deny new references rather than silently falling back to an old authorization branch.

Policy mutations and all relevant authority mutations use the existing shared security transaction
and fixed lock order. Recheck entry and Query reads, confirmed atomic intent/S3 command/admission/
Outbox enqueue, pending-to-dispatching, and the final effect guard using trusted stored context.
Enqueue grants no later execution guarantee. Preserve durable dispatching before external effects;
no remote request occurs in the enqueue transaction. If revocation commits first, final admission
denies with zero calls. If execution holds the security critical section first, that one call may
finish and revocation waits: effective time is actual commit, not the UI click. Audit this ordering.
Already-sent, timed-out or crashed calls retain dispatching/unknown and correlation for observation/
reconciliation, not automatic redispatch. Later actions always require fresh current authority.
Any uncovered mutation path or unproven lock ordering blocks this guarantee and activation.

Default new authoring/consumption remains off until compatible writer/reader/worker validation.
Retain IDs, exact versions, head etags, authority versions and command/trace in audit without public
policy-body leaks. Actual target migration, account grants and activation require scoped operation
authority. After new references exist, rollback needs a compatible enforcing reader/guard: stop new
authoring and affected admission, retain history/receipts, never restore an old database or downgrade
references. The current K01 pre-policy build is not a compatible executor of these new references.
Only P1–P4 documentation is authorized now; no migration/worker/implementation or deployment is done.

CR-S6-ANALYST-AUTONOMY-001 (approved 2026-10-16) makes one platform executable rule set
(`business.executable`) the shared gate for Analyst propose, readiness `test_ready` and
TEST compile; deploy-time compile remains the authority and adds only plugin/process/engine
checks. The Analyst context carries a non-authoritative Role catalog and versioned rule
guidance; deterministic normalization fixes compile-only shapes without inventing Roles,
users or actions. Completed invalid model text and rejected proposals end the Turn
`failed` with structure-only problems fed back through conversation history; one provider
call per Human message, no automatic retry. Additive migration 0074 (amendment A4-M) admits
only that failure object and one feedback message. See `../../contracts/business-analyst-core.v2.md`
and `../../contracts/business-modeling.v2.md`.

CR-S6-ANALYST-CORE-002 separates Analyst capacity/maximum reasoning from published-Agent
model policy limits. Pinned DSH receives bounded stream progress without synchronous
full database checks per network chunk. Pre-dispatch/application authority, serialized
in-call revocation monitoring, single claims, metering and Human confirmation remain.
See `../../contracts/business-analyst-core.v2.md`; no live activation is authorized.

CR-S6-DSH-BUSINESS-CORE-001 separates retained connection proof from fresh Business
admission. A changed/expired old approval window does not erase a proven connection
for the same custodian/model revision/credential generation. CR-PLATFORM-SIMPLIFY-001
A9: 凭据由登记保管人记录、按操作人角色授权；保管人不构成授权；后台执行以发起人授权；
不提供明文查看. Current authority, model,
credentials, tariff/destination and Business egress still gate every new call. Explicit
private local TEST `analyst_budget_mode=meter_only` may waive the aggregate allowance
for the approved core validation while retaining single-dispatch claims and metering;
the default remains enforced. No migration or ledger history rewrite is required.
Contract and exact task scope: `../tasks/S6-dsh-business-core-20261014.md` and
`../../contracts/model-configuration.v2.md`.

CR-S6-MODEL-REVEAL-001 permits only a separately enabled, owner-authorized response
that reads the exact current encrypted model Key for display when its editor opens.
Normal model and credential routes remain non-secret; no browser persistence, grant,
provider call or credential lifecycle mutation follows from this read. See
`contracts/model-key-reveal.v1.md`.

CR-S6-MODEL-PERSISTENT-KEY-003 adds an explicit encrypted PostgreSQL credential store
using PyCA AES-256-GCM and a separately managed owner-private installation key. Exact
owner/revision/generation and existing authority gates remain. Legacy memory records
are never exported; no startup key generation or fallback is allowed. Activation and
master-key setup require separate approval; persistent history cannot be rolled back
destructively. Contract: `contracts/model-credentials-persistent.v1.md`.

Approved CR-S6-MODEL-FORM-002 adds optional-Key configuration, technical call defaults
and immutable exact bindings behind the existing Provider ledger/Analyst worker. Current
authority, egress, accounting, TLS and dispatch fences remain. Actual deployment and
external admission are separate; see `contracts/model-configuration.v2.md`.

CR-S5-001 A1+A2 (approved 2026-09-24) adds separate TEST publication/evidence and Agent runtime
availability records without rewriting Frozen payloads/hashes. Current platform authorization
still gates DSH Tool -> Platform BusinessCapabilityRuntime -> S3/S4. Conversation start uses a
stored, explicitly confirmed Human intent; no Service impersonation or tool-private business write.
New Gateway artifacts retain wire v1 compatibility and historical artifact provenance/Core pins.

## System shape

V1 is an independently deployed customer installation. The architecture separates a platform
Control Plane from a Runtime Plane and keeps external engines behind platform-owned adapters.

### Control Plane

The Control Plane owns Platform Users and Identity Bindings, organizations, Platform Roles,
Business Roles, Business Permission Policies, Business Definitions and versions, capability and
knowledge registries, Agent assembly, policies, dependency snapshots, release gates and audit.

The generic Business Operations Center is the administration surface for these capabilities. It
does not create per-Business administrative applications.

### Runtime Plane

The Runtime Plane executes immutable Business/Agent dependency snapshots, evaluates current
authorization and rules, coordinates workflow and capabilities, persists Business Facts and Tasks,
and emits business, technical and audit evidence. It exposes channel-neutral Conversation and
Business Capability interfaces.

## Business Modeling Engine

Business AI operates through a platform-owned Business Modeling Engine. Its output is structured
facts, unresolved questions, requirements, candidates, binding proposals and revisions. Human
confirmation is explicit where required. The engine cannot create enterprise-global roles,
capabilities, data sources, plugins, models, credentials, service identities, Knowledge Assets or
channels.

Dynamic modeling must work for a Business that was unknown before development. Procurement and
work-order examples are fixtures and acceptance evidence, not branching architecture.

## Adapter boundaries

- `WorkflowEngineAdapter` owns interaction with Flowable public interfaces. Flowable owns its
  database; platform code never reads or writes `ACT_*` tables.
- `BusinessCapabilityRuntime` and the DSH Gateway own DSH mapping, structured results, lifecycle,
  timeout and cancellation. Product modules never import DSH session/database/private types.
- `AuthenticationVerifier` and identity adapters use supported Keycloak OIDC/Admin interfaces.
  Keycloak private tables never become a platform integration seam.
- `AuthorizationService` owns platform policy inputs and decisions; Casbin is an adapter, not the
  domain model or source of role/business truth.
- LiteLLM and RAGFlow remain candidate adapters until their integration, version and dependency
  gates pass. The selected RAGFlow qualification snapshot is v1.0.0-rc2; selection is not
  consumption.

Adapters translate external behavior to versioned platform contracts. They must not leak provider
credentials, private DTOs, engine persistence types, policy text or prompts across the domain seam.

## Persistence and consistency

- PostgreSQL is the V1 platform store. Platform, Keycloak and Flowable have isolated databases,
  credentials, migration ownership, backup and restore responsibility.
- State-changing platform transactions persist domain changes and a Transactional Outbox record in
  the same database transaction. Dispatch is asynchronous, idempotent and observable.
- Approved staged exception **CR-S1-03-001 / option A** (2026-09-22): S1-03 adds a
  role-owned Transactional Outbox atomically with role and user-assignment mutations. Dispatch,
  consumer integration and the existing S1-01/S1-02 Outbox retrofit are deferred to the tracked
  follow-up in `docs/tasks/OUTBOX-follow-up.md`. This does not waive the final V1 delivery,
  idempotency, observability or recovery gates, authorize new dependencies, change Identity /
  Organization contracts, or introduce Casbin/permission enforcement in S1-03.
- Cross-system operations are not represented as a distributed database transaction. Use
  idempotent commands/events, receipts, reconciliation and explicit unknown/pending-verification
  states.
- Business Version and Agent Version payloads are immutable. Approved CR-S2-001 A1+A2 freezes an
  exact Business dependency snapshot before testing, with release evidence/lifecycle stored
  separately. Later publication retains that snapshot rather than rebuilding it. Frozen does not
  authorize execution. Existing instances retain creation-time version association.
- Publishing routes one immutable version (single environment, no promotion). Rollback changes routing to a prior approved version
  and never rewrites Business Facts or claims compensation for external effects.

## Events and evidence

CR-S4-001 A1–A4 (2026-09-23) authorizes the governed Enterprise Capability Runtime:
Business Runtime -> Capability Runtime -> Provider Port -> Adapter. Query, Action and Event use
exact published versions, current Service Identity authorization and mandatory data-egress checks.
Result verification is distinct from transport success; unknown external writes require
reconciliation, not blind retries. Compensation is explicit, separately authorized and retains
the original effect. Workflow remains behind the public Flowable adapter with opt-in Blueprint v3.

The same approval assigns the deferred S1-01/S1-02 Outbox retrofit and dispatcher/consumer closure
to S4. Future Identity/Organization writes gain atomic events without fabricating past events or
changing public identities/contracts. Delivery/attempt/receipt/inbox state is separate from immutable
event facts. Existing pending events require explicit versioned consumer/replay policy, never
automatic dispatch to new destinations. Completion evidence remains in the S4 task record.

- Business Facts and domain events drive Business Timeline.
- Execution spans, adapter lifecycle, callbacks and integration diagnostics drive Technical Trace.
- identity, authorization, policy, export and administration actions drive Audit Log.
- Correlation IDs may connect all three, but visibility and export are independently authorized.
- External callbacks require trusted source/signature evidence, event identity, version and instance
  association, deduplication and out-of-order isolation.

## Runtime authorization

CR-S5-002 A1+A2 separates immutable v4 authoring requirements from live S1 grants. Runtime
intersects the pinned requirement, current authoritative roles/scope and exact-version S1 policy,
then current S3/S4 rules. Reuse the existing authorization boundary; do not build a second policy
engine, preallocate a fake Frozen version, or resolve legacy policy references with test fixtures.

Authorization is checked before capability dispatch and again on public command execution using
current platform state. Platform Role and Business Role are separate. Business Permission Policy,
data scope, task relationship and Business Rules contribute separately. Unknown state denies.

Security revocation affects the next request even for an existing immutable Business Version.
Revocation does not delete prior business or audit history. Service Identity cannot satisfy Human
Task invariants.

Approved CR-S1-AC-001 A1+A2 (2026-09-22) adds the exact rules in
`ACCESS_CONTROL_BASELINE.md`: typed server-side Data Scope, one-time operator-only local
initialization and transactional last-administrator preservation. Initialization creates
ordinary explicit Platform Role policies, not a permanent AuthorizationService bypass.
No public bootstrap endpoint or automatic first-login administrator is permitted.

## Capabilities, plugins and orchestration

The capability chain is:

`Enterprise Capability -> Business Definition binding -> Published Business Capability -> Agent`

Agent Builder references exact published contracts. Workflow, rules, permissions, schemas, SLA,
triggers and enterprise bindings remain owned by the Business Definition. Generic Plugin provides
mechanism only; SLA, Calendar, Notification and Trigger behavior is expressed by typed generic
configuration and Business bindings.

CR-S6-C5-001 A1+A2+A3 (approved 2026-10-08) adds independently authorized TEST
Manifest governance. Platform-owned 0058 stores stable Manifest ownership/current
availability, immutable revisions/published schema versions, actor-bound command
receipts and atomic identity-only Outbox. The existing security latch orders current
authorization with revocation; the existing Outbox/Inbox supports explicitly registered
local consumers. Neither metadata publication nor local event delivery qualifies runtime
execution. Blueprint v5, execution envelopes/occurrences/notification intents and public
engine dispatch remain deferred to the qualified runtime slice. Full Calendar qualification
is blocked; no positive qualification issuer, execution grant, scheduler or channel sender
is created. Existing Blueprint v1-v4, instances and ADMIN_ACTIONS/bootstrap remain unchanged.

## Knowledge and content

File storage, context-bound Attachment and governed Knowledge Asset are separate layers.
Knowledge ingestion has explicit parsing, segmentation/indexing, retrieval verification and
publication evidence. New asset versions never silently migrate existing dependencies.

Conversation Context is non-authoritative. A user confirmation becomes a Business Fact only through
the versioned command boundary, current authorization, validation and an atomic receipt.

## Models and data egress

CR-S6-001 A1+A2+A3 (approved 2026-10-04) places Model Registry and policy drafts
in platform-owned PostgreSQL, with immutable revisions, exact dependency edges,
current independent Human authority and atomic Outbox. 0048 owns the shared metadata
Outbox; 0049 adds policy producers. Explicitly registered local delivery records
receipts without model activation or external effects. This metadata boundary has
no credential/provider port and cannot certify capability or runtime eligibility.
No LiteLLM/RAGFlow consumption is authorized.

Platform AI/modeling and Agent Runtime use separately governed model pools. Cloud models are the V1
default. Local models enter only after independent compatibility, capacity, security, observability
and operations validation.

CR-S6-AGENT-INTENT-REAL-001 A1+A2 (approved 2026-10-15) makes TEST Agent intent classification
a second, separately profiled Provider ledger consumer (`agent-intent-classification/1`). An
operator binds one exact Agent policy; one committed `real_provider` routing claim admits at most
one direct-HTTPS call with a minimised prompt, closed JSON subset result and no automatic retry.
The DSH model host stays Analyst-only (amended below by CR-PLATFORM-SIMPLIFY-001 phase D). Additive migration 0073; contract
`../../contracts/agent-runtime-test.v2.md`.

CR-PLATFORM-SIMPLIFY-001 phase D (Human-approved 2026-11-12) moves published-Agent conversation
turns onto a DSH agent session host: a network-denied DSH child with a custom composition (agent
loop and platform-defined tools only; no shell, filesystem or MCP; DSH Core unmodified). Every model
step is a separate Provider ledger claim (`agent-session/1`) under the Agent's model policy and
approval; Query tools execute through the existing invocation path with current Human authority,
Action tools only create offers that still require explicit Human confirmation. The platform keeps
the authoritative transcript (messages, tool calls, results) and seeds each turn from it; no DSH
session type is persisted. Conversation history becomes model input for Agent sessions; field
egress policies still filter every value sent to the model (amended below by
CR-MODEL-FIELD-UNMASK-20261223). Knowledge quotes from the Agent's selected
exact published knowledge become model input through the session tool `search_knowledge` (Human decision
2026-11-19: selecting a knowledge base in the Agent is the consent; each search re-checks current read
authority and returns whole verified citations only). There is no per-turn step cap; a turn
can be cancelled.

Data Egress Policy combines platform, Business/Agent and deployment constraints. Lower scopes may
tighten but cannot loosen mandatory classification, locality, provider or destination restrictions.

CR-MODEL-FIELD-UNMASK-20261223 (Human-approved 2026-12-23) ends per-field masking of values sent to
models by Agent sessions, process analytics and data QA: every field value and attachment the asking
person may see goes to the Agent's model, whatever its classification and whatever field or Business
egress rule exists. Which models and destinations may be called at all is unchanged.

## Registries and governance

Asset Registry owns resource identity and lifecycle; Dependency Graph owns exact versioned edges;
Policy Center owns platform policy revisions; Entitlement controls access to control-plane/product
surfaces. None substitutes for Business Permission Policy or Business Facts.

## V1 excluded startup dependencies

OPA, Apache Camel, SeaweedFS, OpenBao, Kafka, Neo4j and APISIX are not required to start V1. Do not
add them speculatively; a future addition requires a demonstrated gap, approved Change Request,
owned adapter/boundary and dependency/operations evidence.

## Approved local Channel metadata boundary

CR-S6-C5-003 (2026-10-08) adds platform-owned `platform_channel` persistence in additive
0059: immutable owner, revisions, published versions, actor-bound command receipts and
identity-only Outbox. Current Human rights serialize with mutations/revocation through
the existing platform security latch. The exact Channel catalog resolves only published
metadata with current read/disable checks. Explicit local Outbox delivery records
observations only; there is no sender, destination, secret or automatic subscription.
Calendar qualification and notification Runtime/occurrence/intent admission remain
separate. No engine-private tables or existing snapshots/migrations are rewritten.

## Approved modeling resource catalog — 2026-10-23

Human approved [CR-BC-B04 first batch](../tasks/CR-BC-B04-modeling-resource-catalog-20261015.md):
read-only current TEST Model Registry and enabled platform/current-Business Egress metadata through
existing modeling search/bind/readiness/freeze seams. Trusted request-bound Business context and
current target read authority apply at every use; no singleton actor/Business state or permission cache.
Reuse central authorization, including separately approved modes; default enforced tests remain required.
Catalog usability is metadata eligibility, never model/egress execution permission. Existing DTOs,
immutable Frozen content, live authorization and runtime egress checks remain. No new table/migration,
secret port, provider IO or dependency. Other resource kinds retain their separate gates; Business
Permission Policy versioning is design-only and awaits separate implementation approval.

## Approved content provider child ledger — 2026-10-31

Human approved F1–F3 in [the bounded broker CR](../tasks/CR-RAGFLOW-RC2-PROVIDER-BROKER-F-20261031.md)
for code, an unregistered schema proposal and owned isolated validation. A separate
`content-embedding-broker/1` accepts only document/query embedding under exact current Human
credential ownership, source/File authority, classified egress, network proof, finite budget and
per-command engine lease. Its committed child claim precedes secret resolution and at most one
send; unknown retains allocation and cannot retry. Original provider profiles/source guards and
content processing journal remain unchanged. Preliminary budget-policy eligibility is not spend
or completion. Target SQL, real credentials, engine configuration and provider spend require the
separate concrete activation plan. See `../../contracts/content-provider-broker.v1.md`.


## Approved rc2 workload and publication evidence — 2026-11-01

[CR-RAGFLOW-RC2 G1–G3](../tasks/CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md)
authorizes isolated implementation of additive `content-embedding-broker/2` and
`content-live/2`. A qualified engine incarnation has a fixed workload identity and distinct
tenant-model reference, provider instance and wire model. Complete exact source-derived
embedding envelopes must be persisted against the claimed Human command before engine I/O.
A match belongs permanently to that command even after success, unknown, cancellation or
expiry; ambiguous/unmatched requests deny. Reuse F current authority, budget, reservation,
one-dispatch and accounting invariants. No shared-handle credential rotation is approved.

Concrete source/model/credential/egress readers and a stable, finite approved operator ceiling
precede one exact owner-Human command consent that can only tighten it. Source transforms,
public provisioning/readback, network and logging behavior require selected-engine evidence.
Durable validation reports bind exact source bytes, processing fence/completion, current
Business requirements and source quotes; Human per-requirement acceptance and publication
commit together after current rechecks. Existing Agent answers continue reading published
local source; independent engine retrieval is separate evidence. Old protocols/publications
remain readable. Proposal SQL is unregistered; retained activation and real spend remain
separately reviewable. This decision is not dependency admission or validation evidence.


## Approved source mapping extension — 2026-11-01

[H](../tasks/CR-RAGFLOW-RC2-MARKDOWN-SOURCE-MAPPING-H-20261101.md) adds only the bounded
`rc2-md-heading-paragraph-map/1` format alongside the unchanged exact comparator. Before
engine I/O, derive a complete ordered copy/omit-separator partition and expected single chunk
from the unchanged original under the exact reviewed transform. Public readback must equal
that declaration; no observed request can authorize a new transform. Full original/expected
hashes, byte ranges, policy and exact qualification bind the mapping digest and completion
proof. Reports carry one strict fidelity value per configured/measured source, included in the
report digest. H may revise only the unactivated v2 DTO and unregistered proposal SQL. Old
v1 histories, registered migrations, current Agent original-source answers and actual dependency
admission are unchanged. Retained activation and real model spend still need their concrete plan.

## Retained TEST content workload window — 2026-11-03

Human approved [CR A–D](../tasks/CR-RAGFLOW-RC2-RETAINED-WINDOW-20261103.md): one additive
`WorkloadRevalidation` fact/table and optional exact evidence references allow current qualification
of original successful document metadata and one remaining query. No original identity, token,
source, model, credential, dispatch, completion or spend fact changes. Seven fresh bounded proofs
retain original semantics/provenance; current authority and revocation still apply. Aggregate spend
and unknown allocations are checked across the generation under the original identity lock. No
implicit renewal, new public signer, permission, additional document dispatch or budget reset.
The contract is `contracts/content-provider-workload.v2.md`. Current-service backup, rollback
validation, the one unregistered increment and minimal restart are approved; implementation evidence
is recorded separately and does not imply original dependency-gate completion.


## Approved release center completion — 2026-11-04

Human approved [A–D](../tasks/CR-RELEASE-CENTER-COMPLETION-20261103.md) for a real release overview,
immutable candidate/preflight/deployment/receipt and routing lifecycle, separately governed
conversation channel configuration and shared runtime admission. Independent `agent_release`
read/capture/preflight/promote/rollback/pause/resume/disable and `conversation_channel_binding`
read/create/update/verify use current Human authority and target environment; no automatic grants.
One environment: the released immutable content is routed directly after pre-release test and preflight (CR-SINGLE-ENVIRONMENT).
Rollback changes future entry routing only; old conversations, tasks and facts remain pinned.
Reuse formal P01–P17 and existing top tabs; do not change Figma or substitute preview facts.
This supersedes the prior S7 reference-only implementation hold. Current-database SQL installation
and actual grants require their concrete review; actual PROD, external delivery and paid calls
remain excluded. Approval is not implementation, dependency admission or real integration evidence.

CR-MODEL-SIMPLIFY-PATCH-20261211 (Human-approved 2026-12-11) amends the model usage approval and the container
upgrade clauses: (1) saving a model (create or revise) by an administrator who holds the approval permission
records the usage approval in the same operation: resolved pinned addresses (address policy unchanged), all
three purposes, no expiry, prices optional (absent = 0, metering only); a revised model's old approval goes
`stale` and is re-recorded, an unresolved address or missing permission records nothing and the save still
succeeds (the connection-test start retries). (2) A model can be deleted: the credential is revoked and its
encrypted material destroyed, the registry row remains as a disabled tombstone (history, ledgers and audit
keep resolving its name), and deletion is refused while an agent (current or released), a purpose default or
the knowledge embedding setup references it. (3) Container upgrades may use patch bundles that carry only
layers absent from the installed release; images are assembled inside the installed platform image and
verified by their rootfs layer list, and third-party images are compared by layer fingerprint, never by
`docker image inspect .Id`. Model destinations: a local (private/loopback) model stays pinned to its approved addresses; a cloud model
is pinned to the dispatch-time resolution, which must be entirely public (https), so CDN address rotation
does not block calls; connections try IPv4 before IPv6 and fall back only before any request byte, and a
pre-send refusal is reported as `provider_destination_denied` or `provider_connect_failed`. Contract text: `docs/tasks/CR-MODEL-SIMPLIFY-PATCH-20261211.md`.

CR-ANALYST-MAX-REASONING-20261211 (Human-approved 2026-12-11): the official DeepSeek route always runs in the
isolated DSH child, on Linux inside the network-less `dsh-sandbox` container; the child's start-up proof
there is read-only (only `lo`, no routes, no non-loopback IPv6) and a failed proof is
`provider_sandbox_unavailable`, never a direct fallback. The business analyst and the connection test use the
model's highest reasoning: an optional Chat `reasoning` mode in the model configuration is carried into the
admitted configuration (a change is a new revision), sent as the vendor's switch over a streamed call, and
reasoning output is neither stored nor shown. Other workloads send no reasoning parameters. Contract text:
`docs/tasks/CR-ANALYST-MAX-REASONING-20261211.md`.

CR-OFFLINE-DEPLOY-20261210 (Human-approved 2026-12-10) amends transport and model-egress clauses
for container installations: (1) browser access is HTTPS by default; `abp install --http` is an
opt-in plain-HTTP mode for trusted private networks (Keycloak `sslRequired=none`, visitor cookie
without `Secure`, `config.js` `transport: "http"`, same-origin http login only); HTTPS-mode checks
are unchanged. (2) One model address policy (`provider_boundary.model_address_allowed`) serves every
model and embedding check: `cloud` = https to public addresses; `local` = http or https to loopback
or private ranges (10/8, 172.16/12, 192.168/16, 100.64/10, fc00::/7); both refuse link-local,
multicast, unspecified, reserved, mixed public/private resolutions and the platform container's own
Docker networks; connections stay pinned to the approved resolved addresses. (3) The knowledge
engine is prepared at install/upgrade; the model-dependent half is enabled by a platform
administrator in 模型配置 (`/v1/knowledge-setup`), attributed to that administrator, once; the
platform then restarts itself under the restart policy. Contract text: `docs/tasks/CR-OFFLINE-DEPLOY-20261210.md`.

