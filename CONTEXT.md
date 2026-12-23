# Agent业务产出平台

The platform dynamically models, publishes and operates versioned Businesses through governed
capabilities while keeping external engines and identity providers behind platform-owned boundaries.

## Language

### Identity and authorization

**Platform User**:
The platform-owned durable identity for a Human User and business history.
_Avoid_: Keycloak user, OIDC subject, phone number

**Human User**:
A person represented by one Platform User; disjoint from Service Identity.
_Avoid_: Service Identity, login account

**Identity Binding**:
A source-qualified `(provider, issuer, subject)` mapping to exactly one Platform User.
_Avoid_: Platform User ID, email match

**Service Identity**:
A platform-owned non-human principal that cannot satisfy a Human Task.
_Avoid_: Platform User, bot user

**Platform Role**:
A role limited to Control Plane administration.
_Avoid_: Business Role, approver

**Business Role**:
An enterprise-global role used as input to Business authorization.
_Avoid_: Platform Role, Keycloak role, permission policy

**Business Permission Policy**:
A Business-scoped policy that relates Business Roles, resources, actions, scope and current facts.
_Avoid_: Business Role, prompt guardrail

**Runtime Permission**:
The current authorization decision for a principal, resource, action and context.
_Avoid_: Hidden button, prompt instruction

**Business Capability Authorization Requirement**:
An immutable Business-owned constraint on the roles, operation and scope needed to run a capability,
separate from the current execution grants that must also permit it.
_Avoid_: Permission grant, role assignment, Agent entry policy

**Data Scope**:
The set of resources to which an explicit permission applies within its platform or Business boundary.
_Avoid_: Organization membership, frontend filter, superuser

**Access Control Administrator**:
A Human User with current installation-wide authority for the bounded access-administration actions.
_Avoid_: Keycloak administrator, Business approver, role name

### Business modeling

**Business Definition**:
The modeled facts, workflow, rules, policies, schemas, bindings and operating configuration of one
dynamic Business.
_Avoid_: Business Template, fixed business module

**Business Fact**:
Accepted durable domain truth created through an authoritative command or event boundary.
_Avoid_: Conversation summary, model assumption

**Business Rule**:
A domain condition evaluated from authoritative Business Facts, separate from permission.
_Avoid_: Permission, prompt guardrail

**Business Status**:
The lifecycle state of a Business, distinct from workflow, task and integration state.
_Avoid_: Generic enabled flag, Workflow State

**Business Version**:
An immutable snapshot of a Business Definition and exact dependencies, with a separately recorded
Frozen or Published release lifecycle; Frozen alone grants no publication or execution eligibility.
_Avoid_: Editable release, deployment

**Business Draft**:
The single active editable definition of a Business, with an ordered history of accepted revisions.
_Avoid_: Business Template, parallel branch

**Frozen Business Version**:
A Test Ready immutable candidate awaiting subsequent test and publication evidence.
_Avoid_: Published Business Capability, Production Ready

**Requirement**:
A missing need discovered by Business modeling.
_Avoid_: Created global resource

**Candidate**:
An existing enterprise resource proposed as a possible match for a Requirement.
_Avoid_: Confirmed binding

**Binding Proposal**:
A proposed versioned relationship between a Business and an existing resource.
_Avoid_: Applied binding, created resource

**Business Analyst Conversation**:
An owner-bound modeling dialogue tied to one Business Draft, retaining questions and proposals
separately from the Human-confirmed changes to that Draft.
_Avoid_: Runtime Conversation, accepted Business Fact, permission to model

### Capability and Agent

**Data Source**:
A platform-identified external system or data origin, independent of any Business and of the
environment-specific configuration used to reach it.
_Avoid_: Business binding, connection success, credential

**Provider Binding**:
An exact reviewed revision of an environment-specific source configuration; it is not a network
permit, execution grant or proof that a capability has passed verification.
_Avoid_: Business Resource Binding, secret material, Published Capability

**Capability Discovery Run**:
A retained observation of source operations or metadata and the resulting Detected capabilities,
not a confirmed contract or permission to execute them.
_Avoid_: Candidate Test, publication, Business Fact

**Enterprise Capability**:
A governed enterprise integration/resource contract independent of one Business.
_Avoid_: Published Business Capability, raw tool

**Published Business Capability**:
An immutable Query or Action contract derived from a specific Business Version and explicit
enterprise bindings.
_Avoid_: Enterprise Capability, DSH tool, prompt

**Capability Invocation**:
One durable attempt to execute an exact Enterprise Capability version for a Business Instance,
with a distinct machine principal and a verified, pending or unknown external outcome.
_Avoid_: Human Task, HTTP success, Business Status

**Capability Verification**:
Contract-defined evidence establishing an invocation's external outcome independently of transport
success; an unknown result is not permission to repeat an external write.
_Avoid_: HTTP 200, successful dispatch, inferred Business success

**Workflow Capability Occurrence**:
One visit to a capability node in a Business Instance, retaining the associated Capability Invocation
and its workflow continuation evidence separately from later visits to the same node.
_Avoid_: Node definition, engine execution identity, Human Task

**Capability Compensation**:
A separately authorized invocation of a declared capability to counter a verified prior effect,
without erasing that effect or promising every Action can be reversed.
_Avoid_: Database rollback, automatic cancellation, deletion of history

**Capability Operation**:
A separately authorized request to reconcile or compensate an existing Capability Invocation;
its processing state is distinct from the external effect and the Business outcome.
_Avoid_: Capability Invocation, Business Status, automatic retry

**Callback Receipt**:
A retained decision about an external event's source, correlation and admissibility for one
Capability Invocation; acceptance does not itself establish Business success or workflow authority.
_Avoid_: Business Fact, permission grant, HTTP acknowledgement

**Candidate Event Specimen**:
A source-attested sample associated only with one candidate contract test, providing governance
evidence without asserting an event occurred for a Business Instance.
_Avoid_: Callback Receipt, Capability Invocation, Business Fact

**Candidate Test Read-back**:
An independently authorized Query observation correlated to a candidate Action test's external
effect, providing publication evidence without creating a Business Invocation or Business Fact.
_Avoid_: Action retry, Runtime reconciliation, HTTP success

**Agent**:
A governed composition of Published Business Capabilities, interaction settings, knowledge and
model policy.
_Avoid_: Business Definition, workflow editor

**Visitor**:
A person using a public Agent link without a platform login, identified only by a signed cookie
(CR-EXTERNAL-VISITOR). Visitor conversations belong to the tenant's system visitor user.
_Avoid_: guest user account, anonymous Platform User

**Environment**:
The platform has one environment, stored as `TEST` in records and contracts (CR-SINGLE-ENVIRONMENT).
Pre-release test runs (test entry, routing evaluation, admin test instances) are not an environment.
_Avoid_: PROD, promotion, 测试环境 / 生产环境

**TEST Publication**:
An explicit evidence-backed eligibility record for an immutable Business Capability in TEST,
separate from its Frozen source and from any future PROD release approval.
Its current availability is separate from immutable publication content and execution evidence;
disabling availability preserves the source version and historical facts.
_Avoid_: Freeze, test success alone, Production Ready

**Business Capability TEST Action Intent**:
An immutable, explicitly confirmed Human request for one exact candidate Action mapping,
atomically linked to an existing S3 command and its additional current-authority dispatch gate.
It references Runtime facts and receipts; enqueue or command success alone is not publication
evidence. Candidate TEST authority is separate from Conversation entry and normal Agent use.
_Avoid_: Conversation confirmation, passing test receipt, copied Business Instance

**Business Capability Action Evidence**:
An immutable observation of a successful Runtime command matching one confirmed candidate TEST
Action intent, distinct from the command itself and from explicit TEST publication.
_Avoid_: Client success flag, enqueue receipt, automatic publication

**Agent Version**:
An immutable snapshot of an Agent configuration and its exact Published Business Capability
and knowledge/model policy references, separate from environment-specific availability.
_Avoid_: Editable Agent Draft, latest dependency

**Agent Draft**:
The revisioned editable composition of selected Published Business Capabilities and interaction
configuration; it does not redefine any selected Business or grant runtime availability.
_Avoid_: Business Draft, deployed Agent, whole-Business capability

**Agent Entry Policy**:
The current audience, access and channel conditions for entering an Agent, never a grant to
execute its Business Capabilities.
_Avoid_: Business Permission, administrator ownership

**Agent Runtime Configuration**:
The revisioned environment-specific entry policy for one exact Agent Version, distinct from
evidence-backed runtime availability and from the immutable Agent content.
_Avoid_: Agent Version, successful test, deployment, Business authorization

**Conversation**:
An owner-bound interaction history referencing one Agent Version and shared Runtime facts.
_Avoid_: Business Instance, copied task, authoritative Business Fact

**Conversation Message**:
A retained interaction contribution with explicit provenance in an owner-bound Conversation;
its text is not an authorization decision, Human confirmation or Business Fact.
_Avoid_: Business command, system policy, approval receipt

**Conversation Turn**:
One version-bound response attempt for an accepted Human message, with its own lifecycle and
correlation separate from the Business operations it may later reference.
_Avoid_: Workflow Instance, Human Task, Business Status

**Routing Decision**:
A non-authoritative interpretation of a Conversation input against currently eligible selected
capabilities, distinct from Human confirmation and permission to execute.
_Avoid_: Authorization decision, Business command, confirmed intent

**Agent Invocation**:
A retained request to use one exact selected Business Capability for an owner-bound Conversation
Turn; its transport receipt is distinct from the referenced Runtime result and Business outcome.
_Avoid_: Enterprise Capability Invocation, model tool call, Business success

**Conversation Action Offer**:
An exact, current-state proposal for a selected Business Action and its target/input, awaiting
the Conversation owner's explicit confirmation.
_Avoid_: Routing Decision, confirmed command, Business effect

**Confirmed Action Invocation**:
A retained Human confirmation of one exact Conversation Action Offer, distinct from its later
execution admission, Runtime command and Business outcome.
_Avoid_: Model-inferred consent, candidate TEST intent, successful execution

**Generic Plugin**:
Reusable infrastructure with no embedded Business semantics.
_Avoid_: Business module, Business Capability

### Knowledge and interaction

**Knowledge Requirement**:
A Business modeling result identifying information needed by a Business.
_Avoid_: Manually created Knowledge Center record

**Knowledge Asset**:
A governed, processed and versioned enterprise knowledge resource.
_Avoid_: File, Attachment, retrieval hit

**File**:
Stored content with storage metadata, before any governed knowledge meaning is assigned.
_Avoid_: Knowledge Asset, Attachment

**Attachment**:
A context-bound reference to a File used in an interaction or Business Instance.
_Avoid_: Knowledge Asset, global file

**Conversation Context**:
Transient interaction context used for continuity and reasoning but not authoritative Business truth.
_Avoid_: Business Fact, audit record

**Human Task**:
A workflow task that requires an authorized Human User.
_Avoid_: Automated Action, Service Identity task

### Operations and evidence

**Business Instance**:
One execution of an immutable Business Version.
_Avoid_: Conversation, Agent Version

**Runtime Task**:
An actionable unit within a Business Instance shared by My Work projections.
_Avoid_: Separate channel task, notification

**Workflow Deployment**:
A controlled environment-specific mapping from an immutable Business Version to an exact executable
workflow definition; it is neither the Business Version nor a Business Instance.
_Avoid_: Latest process key, production publication

**Task Action Definition**:
A versioned node declaration of a possible Human Task operation, distinct from the current
permission and state checks that decide whether a person may perform it.
_Avoid_: Permission grant, visible button, completed action

**Runtime Interaction**:
A current, person-specific projection of a pinned Business Instance, declared fields and Human
Task actions; it describes available interaction without granting permission or creating a task.
_Avoid_: Frontend policy, copied Agent task, action execution receipt

**Task Participant**:
A durable Human work record within one Human Task occurrence, retaining its identity and result
when assignment, delegation or the enclosing task changes.
_Avoid_: Permission grant, engine task ID, replaceable history

**Applicant Selection**:
An explicit versioned assignment selector for the original Human who started the Business Instance;
it does not grant permission or replace current eligibility checks.
_Avoid_: Current viewer, current conversation user, fixed external identity

**Workflow Timer**:
A declared workflow wait scheduled and executed by the workflow engine. The bounded S3 duration
is not a Business Status, application sleep, Calendar policy or Generic SLA Plugin.
_Avoid_: Frontend countdown, polling delay, automatic Business completion

**Business Timeline**:
A domain-facing chronology of Business Facts for a Business Instance.
_Avoid_: Technical Trace, Audit Log

**Business Status Mapping**:
A versioned rule relating an observed Runtime Event and the current Business Status to an explicit
Business conclusion; task or workflow completion alone is not that conclusion.
_Avoid_: Engine state alias, inferred success, default approval

**Engine Occurrence**:
One observed execution of a configured workflow element, distinct from the element definition;
repeated visits retain separate occurrences while repeated observations describe the same fact.
_Avoid_: Platform Instance ID, node definition ID, permission grant

**Technical Trace**:
Execution and integration diagnostics for operators and engineers.
_Avoid_: Business Timeline, Audit Log

**Runtime Diagnostic**:
Retained, scope-specific evidence of an observation or execution problem and its verified recovery;
it does not change Business Status or grant authority to retry an engine write.
_Avoid_: Business failure, automatic compensation, missing job means repaired

**Audit Log**:
Security and governance evidence of identity, policy, export and administration actions.
_Avoid_: Technical Trace, Business Timeline

**Data Egress Policy**:
The mandatory policy governing which classified data may reach a model, provider, capability or
external destination. It does not mask the field values an Agent session, process analytics or data QA
hands a model for a person who may see them (CR-MODEL-FIELD-UNMASK-20261223).
_Avoid_: Model preference, prompt instruction
