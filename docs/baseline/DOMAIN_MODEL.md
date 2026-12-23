# Domain Model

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

This document defines canonical domain boundaries and invariants. The compact glossary used for
day-to-day terminology is `CONTEXT.md`.

## Identity and organization

### Platform User and Human User

Platform User is the platform-owned durable identity. Human User is the human principal represented
by it. Business history stores the stable Platform User identifier rather than an IdP subject,
phone, email, display name or provider-private identifier.

### Identity Provider and Identity Binding

An Identity Provider authenticates an external subject. Identity Binding maps the unique tuple
`(provider, issuer, subject)` to one Platform User. One Platform User may have several controlled
bindings; matching email alone never silently merges identities.

### Service Identity

Service Identity is a separately typed non-human principal for machine execution. It may receive
explicit machine permissions but cannot act as a Human User or complete a Human Task.

### Organization, Unit and Membership

Organization and Organization Unit are platform-owned structural identities. Organization
Membership is a dated association of a Platform User with a Unit; it is not a role or permission.
External organization identifiers are source-qualified bindings, not platform primary keys.

## Authorization

### Platform Role

Platform Role authorizes control-plane administration such as policy administration, publication
or operations support. It grants no Business action by implication.

### Business Role

Business Role is an enterprise-global classification that may be assigned to an eligible Human
User or Service Identity. A dynamic Business may bind an existing role but cannot create one.

### Business Permission Policy

Business Permission Policy is Business-scoped authorization behavior that relates Business Roles,
resources, actions, data scope and current authoritative conditions. It is versioned separately
from Business Role and is never encoded in prompts.

CR-K01-BPP-001 A–F (Human-approved 2026-10-23) fixes the first independent definition slice:
one existing Business owns a stable policy UUID; each positive integer definition version is
immutable. A version constrains one `business_capability/query` or `business_capability/action`,
1..100 unique exact existing Business Role references and one existing V1 Data Scope/resource set.
Action also names `start` or an already-approved typed S3 Human Task action. There is no user
assignment, allow/deny grant, arbitrary expression, new Role or new operation in this definition.
First consumers are the existing v4/v5 capability `authorization` reference branch, exclusive with
the existing inline requirement. Requirement bindings alone are metadata, not capability authorization.
Top-level and WorkflowNode policy references are not executable consumers in this slice; resolving
their IDs cannot qualify them for test/publication. v1–v3 retain their original meaning and eligibility.

The mutable head has current definition version, enabled state and independent concurrency etag.
Create is disabled; explicit enable is separate. Revision creates a new immutable version and keeps
enabled state. New selection, Draft readiness and freeze require the current enabled version and
valid exact Role dependencies; an old Draft must explicitly reselect/confirm, never silently upgrade.
Frozen snapshots pin policy and transitive Role versions/hash. Existing instances keep those fixed
definitions while current identity, Role assignments, live grants and scope still govern execution.
Disable applies to every definition version under that stable ID for subsequent admission. Enable
may allow old frozen references to pass fresh checks again; show impact and confirm explicitly,
without replaying failed/unknown commands. No hard delete or historical content/hash mutation.
First runtime scope is TEST Human Query/Action with existing S3/S4 gates, not generic business rules,
PROD, Service administration or K02. Definition management and binding never grant execution.
See the [approved CR](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md).
This approval currently authorizes P1–P4 documentation only; implementation and activation are pending.

### Runtime Permission and Business Rule

CR-S5-002 A1+A2 defines an opt-in immutable Business Capability Authorization Requirement:
existing exact Business Role references, an explicit operation and existing V1 Data Scope.
It is a Business-owned definition, not a live grant or enterprise-global resource. Human
confirmation applies it to a Draft; freezing pins it without granting execution. Legacy policy
references retain their original meaning and must resolve independently.

Runtime Permission is the current decision for principal, resource, action and context. Business
Rule is a domain condition over authoritative Business Facts. Permission and rule evaluation stay
separate even when both affect an available action.

### Data Scope and Access Control Administrator

Data Scope bounds an explicit permission's resources; membership itself grants no permission.
CR-S1-AC-001 A1+A2 approved the precise V1 scope and administrator semantics in
`ACCESS_CONTROL_BASELINE.md`. An Access Control Administrator is a Human with the complete,
current, installation-wide bounded access-administration authority, not a special role name
or an authorization bypass. Neither concept implies Business approval authority.

## Business design

### Business Definition

Business Definition is the modeled specification of one dynamic Business: confirmed facts,
workflow, rules, roles and policies, data/interaction schemas, resource bindings and operating
configuration. It has revisions while drafting and immutable versions upon freezing. Publication
is a distinct release event, not a mutation of the version payload (CR-S2-001 A1).

### Business AI proposal types

- **Requirement** states a missing need discovered during modeling.
- **Candidate** identifies an existing enterprise resource that may satisfy a requirement.
- **Binding Proposal** recommends a versioned relationship between the Business and an existing
  resource.

These are proposals until authorized confirmation. They do not create global resources.
CR-PLATFORM-SIMPLIFY-001 step 5g (Human-approved 2026-11-11): in TEST only, a Human's explicit
"一键修复" on a completed routing evaluation authorizes confirmation of the proposals that repair
produces; confirmation is still recorded per proposal under that Human, and revisions, freezing,
publication evidence and the release gate are unchanged.

### Business Fact and Conversation Context

Business Fact is accepted, durable domain truth produced through a defined command/event boundary.
Conversation Context is transient interaction context and model input; it never becomes a Business
Fact merely because it appears in a message or summary.

### Business Status, Workflow State and Task Status

Business Status describes the Business lifecycle. Workflow State describes an instance's workflow
position. Human Task Status describes a task lifecycle. Integration Status describes an external
exchange. They remain separately typed and visible.

## Capabilities and agents

### Enterprise Capability

Enterprise Capability is a governed enterprise resource contract that describes an available
integration or operation independently of one Business.

CR-S4-001 A1+A2 (2026-09-23) defines Enterprise Query/Action/Event governance separately from
the Business Capability seam below. Detected -> Candidate -> Review -> Test -> Published is an
explicit sequence; editing invalidates review/test evidence. Published payloads are immutable.
Disabled blocks dispatch; Deprecated blocks new bindings, while existing exact bindings remain
subject to current authority and restrictions. Neither discovery nor publication grants execution.
Opt-in Blueprint v3 declares capability node mappings and machine identity without rewriting v1/v2
or existing frozen instances. Integration outcomes do not implicitly become Business Status.

### Published Business Capability

Published Business Capability is an immutable, invocable Query or Action contract derived from a
specific Business Version and its explicit Enterprise Capability bindings. Its provenance,
permissions, input/output and dependencies remain visible.

### Agent and Agent Version

Approved CR-S5-001 distinguishes an evidence-backed TEST publication from both a Frozen candidate
and future PROD eligibility. TEST publication pins immutable Business Capability mappings and
dependencies; separate TEST Agent runtime availability pins an immutable Agent Version. Disable
blocks new dispatch without erasing history, cancelling workflows or removing independent My Work.

Agent composes Published Business Capabilities with interaction instructions, Extra Knowledge,
model policy and channel/access configuration. An immutable Agent Version references exact
capability and dependency versions; it does not own or redefine the underlying Business.

### Generic Plugin

Generic Plugin is reusable infrastructure without Business semantics. SLA, Calendar, Notification
and Trigger are generic plugin/configuration categories whose meaning comes from explicit Business
bindings and values.

## Knowledge and interaction

### Knowledge Requirement

Knowledge Requirement is a generated Business modeling result that identifies information needed
for a Business to operate. It is supplemented, matched, bound and verified; it is not manually
created in Knowledge Center.

### Knowledge Asset and Knowledge Binding

Knowledge Asset is an enterprise-governed processed resource. Knowledge Binding connects an exact
asset version to a Business or Agent with coverage, validity and access evidence.

### File and Attachment

File is stored binary/text content with storage metadata. Attachment is a context-bound reference
used in an interaction or Business Instance. Neither is a Knowledge Asset unless an explicit
governed ingestion process creates one.

### Conversation and Interaction Schema

Conversation is the channel-neutral interaction stream. Interaction Schema defines structured
summary, fields, attachments, confirmations, actions, tasks, result and error states used by Web,
H5 and channel adapters.

## Versioning and operations

### Business Version

Business Version is an immutable candidate/publication snapshot containing exact dependencies.
CR-S2-001 A1+A2, approved on 2026-09-22, distinguishes Frozen from Published. Freeze requires
deterministic Test Ready facts, not an already completed test. Publication evidence and lifecycle
are recorded separately; later publication retains the same immutable ID, content and dependency
hash. Frozen is neither Published Business Capability nor Production Ready and grants no execution
or Agent assembly eligibility. Existing instances keep the version recorded at creation.

### Deployment, Promotion and Rollback

Deployment makes an immutable Agent/Business dependency set available in the platform's single
environment after pre-release test and preflight; there is no promotion step. Rollback changes routing; it does not
rewrite history or compensate external facts.

### Runtime Task and Business Instance

Business Instance is one execution of a Business Version. Runtime Task is an actionable unit within
that instance. Global My Work and Agent-scoped My Work are projections over the same tasks, not
independent task stores.

### Human Task

Human Task requires an authorized Human User and current permission/rule checks. Assignment,
ownership, approval constraints and self-approval restrictions are authoritative facts.

Approved CR-S3-001 A1+A2 (2026-09-23) permits a versioned typed Business Definition extension
for node assignment, applicable actions and explicit outcome/status mapping. Existing Blueprint
v1 remains readable with unchanged immutable content and hashes. New executable configuration
requires an explicit Draft revision and Frozen version; absent or ambiguous configuration cannot
be inferred from UI fixtures, prompts, generic settings or engine-private state. Freezing alone
does not grant TEST deployment or action authority. Major undefined lifecycle decisions still
require explicit approval before implementation.

Approved CR-S3-002 A (2026-09-23) fixes bounded Human Task lifecycle rules:
designated selection is one Human; rule selection must have exactly one matching candidate;
pool handling requires an atomic claim. Multi-person acceptance is explicitly all-required or
any-one, with durable participant facts and serialized rejection/acceptance. Transfer replaces
handling, while delegation retains an owner and returns the delegated result for that owner's
confirmation without advancing the workflow. Added required participants have explicit
before/after/parallel placement. Return follows only a declared supplement path. Withdraw by
the original applicant and explicitly authorized Cancel terminate only still-running execution;
neither deletes history, reopens terminal work nor compensates external effects. Every effect
requires explicit immutable configuration and current permission, relationship and state checks.
Missing configuration fails readiness; no eligible Human requires intervention, not fallback.
The full approved matrix is in `docs/tasks/CR-S3-002-human-task-lifecycle.md`.

## Governance and evidence

### Asset Registry and Dependency Graph

Asset Registry records governed resources and immutable identities. Dependency Graph records exact
versioned relationships among Businesses, capabilities, Agents, knowledge, plugins and deployment
artifacts, supporting impact analysis without redefining those resources.

### Policy Center and Entitlement

Policy Center governs versioned platform policies including model/data-egress constraints.
Entitlement grants access to a control-plane or product surface and remains distinct from Business
Permission Policy.

### Business Timeline, Technical Trace and Audit Log

Business Timeline presents domain-relevant facts for a Business Instance. Technical Trace presents
execution and integration diagnostics. Audit Log records security/governance actions and evidence.
They may correlate by IDs but have different audiences, retention and authorization.

### Data Egress Policy

Data Egress Policy is the mandatory boundary governing which classified data may reach a model,
provider, plugin, capability or external destination. Lower-level policies can only narrow it.
CR-MODEL-FIELD-UNMASK-20261223 (Human-approved 2026-12-23): for the field values and attachments an
Agent session, process analytics or data QA hands a model, classification is a label only; the asking
person's own access is the boundary.

## Approved content provider accounting — 2026-10-31

F1–F3 adds independent content BudgetPolicy, exact Workload Admission, opaque per-command Broker
Lease, Request Reservation, single Dispatch Claim and measured Completion. They account for
child document/query embedding effects; they do not replace Knowledge Processing, publication or
Business truth. BudgetPolicy is current eligibility, not an executed reservation. Unknown usage
is not zero cost or permission to retry. Current enabled Human credential authorization
(the registered custodian under A9 is not an authorization subject) and source
access remain required for every use/read, including zero-hit and cached retrieval. The
[approved CR](../tasks/CR-RAGFLOW-RC2-PROVIDER-BROKER-F-20261031.md) covers isolated implementation
only, with a separate unregistered schema proposal and default-unavailable live composition.


## Approved workload ownership and knowledge coverage — 2026-11-01

[Approved G1–G3](../tasks/CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md) distinguishes
engine incarnation identity from Human authority and provider spend. Each exact embedding
envelope has immutable command ownership within its incarnation; a later identical command
cannot consume an earlier request or an unknown effect. The operator budget ceiling and
current owner’s exact-command tightening consent are distinct immutable facts.

A knowledge Validation Report proves source fidelity and actual processing evidence, not
semantic requirement coverage. Coverage Acceptance records the current Human’s explicit
per-requirement confirmation of exact source quotations against one report digest and
Business revision. Only accepted immutable coverage projects into Business readiness. Old
knowledge releases, bindings and completed instances remain unchanged. These are approved
isolated implementation boundaries; no actual budget, release or engine admission is implied.


## Approved bounded Markdown fidelity — 2026-11-01

[Approved H](../tasks/CR-RAGFLOW-RC2-MARKDOWN-SOURCE-MAPPING-H-20261101.md) distinguishes
unchanged exact-byte fidelity from the explicitly named bounded Markdown mapping. Both refer
to the original immutable File. Mapped fidelity accounts for the only permitted structural
LF omissions and never claims extraction bytes equal the original. Every source has its own
closed fidelity value in the unpublished v2 report; one source's mapping cannot qualify another.
Quotes retain original hashes and UTF-8 byte ranges. Fidelity and Human requirement coverage
remain independent, and source-derived predictions do not constitute measured engine qualification.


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
