# Product Baseline

## External visitors — CR-EXTERNAL-VISITOR (approved 2026-12-09)

[CR-EXTERNAL-VISITOR](../tasks/CR-EXTERNAL-VISITOR-20261209.md) lets an Agent be opened to visitors without a platform login through a
public link (web/H5). A visitor is identified only by a signed cookie and owns only the conversations
mapped to that cookie; visitor conversations are owned by the tenant's system visitor platform user,
which cannot log in, holds no grants and is excluded from people lists and pickers. Only an Agent whose
frozen version assembles public knowledge bases, instructions, FAQ and the `current_time` /
`knowledge_search` base capabilities is eligible; Business capabilities, data QA, plugins and browser
capabilities are refused at entry save, channel binding and every visitor call. Platform users of other
tenants are treated as visitors; there is no cross-tenant access. No visitor quotas, no human
verification, no lead capture; visitor data is deleted after 30 days. Visitors cannot act on Business
data, query data, upload files or receive reminders.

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

CR-S6-ANALYST-CORE-002 (Human-approved 2026-10-14) separates Business Analyst from
model strategies/consumption limits for published Agent applications. Analyst uses
the selected model's highest supported reasoning without invocation/financial quota.
Ownership, credentials, data egress, metering, revisions and Human confirmation remain.
An explicitly ended unknown Turn may precede a new Human-initiated Turn in the same
Business without replay. See `../../contracts/business-analyst-core.v2.md`; this task
is offline implementation/validation, not deployment or real-request authorization.

CR-S6-COMPOSER-SCOPE-001 (Human continuation 2026-10-14) clarifies local fictitious
Business core testing: within the same current Human/model and unchanged finite
operator approval, newly created owned Conversations and Drafts are not restricted
to a single Business ID or exact prompt. TEST is the governed modeling channel, not
an invented Draft environment field. Existing owner/current-state/egress checks,
explicit clicks, usage accounting and unknown/no-retry semantics remain. Unsent text
may be edited independently of permission to submit. See the task record
`../tasks/S6-business-composer-scope-20261014.md`; no other owner, old Business, PROD,
customer data, permission grant or automatic approval renewal is authorized.

CR-S6-DSH-BUSINESS-CORE-001 (Human-approved 2026-10-14) separates immutable exact
connection evidence from current Business-call permission. The local development
core-loop task may explicitly meter Business usage without enforcing the earlier
aggregate money/attempt allowance; default enforcement, per-call bounds, usage,
ownership, egress and Human Proposal confirmation remain. See
`../tasks/S6-dsh-business-core-20261014.md`. Existing historical facts/allocations
are not rewritten. This exception includes the requested local validation/restart,
not production or unrelated Business execution.

The Human's 2026-10-13 temporary development exception defers Platform page/function
RBAC allocation until the core platform works. Explicit local development composition
may suspend those role/menu checks; strict production behavior remains the default.
Identity, resource ownership and model execution/financial constraints remain separate.
See `TEMPORARY_PLATFORM_ACCESS.md` and
`../tasks/S6-dsh-platform-offline-integration-20261013.md`. This approval covers code
and offline validation only, not loading services or changing real account grants.

## Product identity

Agent业务产出平台 is a general platform for discovering, modeling, publishing and operating
businesses through AI-assisted configuration and versioned Business Capabilities. It is not a
procurement product, ticketing product, contract product, template marketplace or collection of
fixed vertical applications.

Procurement and work-order scenarios are acceptance cases. They must not become hard-coded core
modules, privileged templates or the assumptions used to shape every future Business.

## Dynamic Business creation

- A user describes a real business goal and evidence; Business AI builds a Business Definition
  dynamically. No fixed Business list or Business Template is the creation source.
- Business AI elicits facts, identifies missing or conflicting facts, proposes workflow, rules,
  roles, permissions, data, knowledge, capabilities, SLA, calendar, notification and trigger
  requirements, and records confirmations.
- Business AI may create Business-owned drafts and proposals. It does not create or mutate
  enterprise-global resources.
- For global resources it produces a requirement, candidate or binding proposal and waits for an
  authorized human to confirm an existing prepared resource.
- A dynamic Business cannot create a new Business Role. It searches existing Business Roles and
  may recommend a binding; role creation remains a separately authorized enterprise operation.
- Readiness is derived from confirmed facts, missing dependencies and conflicts. Undefined
  completion percentages are not product truth.

## Roles, permissions and capabilities

- Platform Role controls platform control-plane administration. Business Role participates in
  business authorization. One never implies the other.
- Business Role is an enterprise resource. Business Permission Policy is Business-scoped and
  binds roles to allowed actions, scope and current business conditions.
- Enterprise Capability is a reusable enterprise integration/resource contract. A Business binds
  it inside a Business Definition and publishes a versioned Published Business Capability.
- Agent Builder composes exact versions of Published Business Capabilities. It cannot edit the
  Business Workflow, Business Rule, Business Permission Policy, schema, SLA, trigger or enterprise
  binding.
- Generic Plugin is infrastructure with no business meaning. Business meaning lives in the
  Business Definition, Published Business Capability and bindings.
- SLA, Calendar, Notification and Trigger are generic plugin/configuration surfaces whose
  Business-specific values are bound by a Business rather than embedded in plugin code.

## Knowledge and information objects

- Knowledge Requirement is detected by Business modeling or Business change analysis. Knowledge
  Center has no manual “新增知识需求” action.
- Knowledge Assets are independently governed enterprise resources. Uploading or finding a
  document, matching a name, indexing content or returning a retrieval hit does not prove that a
  Knowledge Requirement is satisfied.
- File, Attachment and Knowledge Asset are different objects. A File is stored content; an
  Attachment is a context-bound reference supplied in an interaction; a Knowledge Asset is a
  governed, processed and versioned resource. Conversion between them is explicit and authorized.
- Conversation Context helps interaction and model reasoning but is not a Business Fact. Only an
  accepted command/event through the authoritative business boundary can create a Business Fact.

## Version and runtime truth

Approved CR-S5-002 A1+A2 permits opt-in Blueprint v4 capability authorization requirements as
Business-owned constraints confirmed through existing modeling proposals. Existing Business Roles
must resolve before freezing. Actual grants remain a separate authorized operation for the exact
Frozen version. Agent Builder cannot edit either; no old snapshot or legacy reference is rewritten.

Approved CR-S5-001 A1+A2 adds explicit TEST publication with persisted passing evidence for the
exact immutable Business Capability mapping/dependencies. Freeze, deploy or test alone never
publishes. Exact Published capabilities may be assembled into an immutable Agent Version and
separately admitted to TEST after matching tests. Neither step grants PROD readiness or S7 release.

- Frozen and Published Business Version payloads are immutable. Editing creates new draft revisions
  and candidates. Approved CR-S2-001 A1+A2 separates pre-test freezing from later publication.
- Freezing requires Design Ready plus all mandatory test dependencies resolved, version-pinned and
  validated, without unresolved confirmations or conflicts. Test PASS is later evidence. Unknown
  authoritative dependencies cannot be replaced by Mock records to claim real Test Ready.
- S2 creates Frozen candidates only. Publication, Published Business Capability, production approval,
  Agent assembly eligibility and runtime remain outside S2; lifecycle evidence never rewrites payload.
- Publishing routes the same immutable version that passed pre-release test and preflight; it never
  rebuilds or silently changes its content or dependencies (single environment, CR-SINGLE-ENVIRONMENT).
- Rollback changes routing to an approved immutable version. It does not erase or reverse Business
  Facts, completed external effects, audit evidence or existing-instance version association.
- Business Status, Workflow State, Human Task Status and Integration Status are separate typed
  facts. A generic enabled/disabled flag cannot replace them.
- Business Rule, Business Status, Human Task and Service Identity are first-class domain concepts,
  not prompt text or implementation annotations.

## Identity, security and data movement

- Platform User is the durable human subject used by business history. Keycloak authenticates and
  supplies external identity; `(provider, issuer, subject)` is an Identity Binding, not the user ID.
- Human User and Service Identity are disjoint principal kinds. Service Identity cannot satisfy a
  Human Task.
- Data Egress Policy constrains what data can leave a boundary, which model/provider/capability may
  receive it and under what deployment rules. Agent or deployment configuration may tighten but
  never loosen mandatory platform policy. Field values the asking person may see are not masked from
  the model (CR-MODEL-FIELD-UNMASK-20261223).
- Unknown identity, authorization, policy, result or callback state fails closed. Security
  revocation affects the next action without deleting historical facts.

## Product surfaces

- User side: Agent Portal, Conversation, Global My Work and Agent-scoped My Work over shared
  Runtime Task and Business Instance facts.
- Web and H5 are complete reference clients of the same interaction semantics and Conversation
  API. WeCom and Feishu are channel adapters; they do not define separate business behavior.
- At least one of WeCom or Feishu must be proven by a real V1 end-to-end integration.
- WeChat ClawBot (approved 2026-12-08, [CR-CHANNEL-CLAWBOT](../tasks/CR-CHANNEL-CLAWBOT-20261208.md)) is an
  additional channel adapter of the same Conversation semantics; it does not satisfy the WeCom/Feishu
  requirement above.
- Administration uses one generic Business Operations Center. It does not generate a bespoke
  frontend application for each Business.
- V1 is deployed independently per customer. Cross-customer shared-tenancy behavior is not a V1
  assumption.
- Cloud models are the preferred V1 path. Local models require separate compatibility, capacity,
  security and operations validation before they are admitted.

## Product non-goals for V1 startup

V1 startup does not depend on OPA, Apache Camel, SeaweedFS, OpenBao, Kafka, Neo4j or APISIX. A
future approved Change Request may add one only for a demonstrated requirement and after its
architecture, dependency and operational gates are defined.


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
