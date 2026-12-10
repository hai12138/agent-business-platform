# Access Control Baseline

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

## Approved Business policy management boundary — 2026-10-23

[CR-K01-BPP-001 A–F](../tasks/CR-K01-BPP-001-business-permission-policy-20261023.md) adds the
finite Platform resource `business_policy_management` with `read/create/update/disable/enable`.
Its resource ID is the existing parent Business UUID, representing that Business's policy-management
collection; it is neither a not-yet-created policy UUID nor a fabricated Frozen version. First scope
is TEST, current verified Human, and explicit grants with `explicit_resources` containing Business IDs.
Resolve each policy's stored parent server-side and match URL Business/target; wrong parent, unknown
facts, Service and mismatched domain/environment deny. S1 Business-domain exact Business/Version
validation is unchanged. Management covers all policies of that Business, not per-policy delegation.

List/detail/version/impact/receipt reads require independent management `read` and existing
`business_definition/read`. Mutations additionally require their exact management action and existing
`business_definition/update`; current DENY and identity/resource invariants still prevail. Reading
Role dependencies uses existing Role authority; binding/proposal/confirmation retain their original
independent gates. Authorized historical reads may inspect disabled records without enabling them.
Hidden policies/Business references must not leak names, identities, counts or bodies through errors.

For these five new actions only, explicit Business-targeted grants are mandatory even when the
caller has `installation_admin/access`, menu grants or local development Platform access. This is
the narrow approved exception to the 2026-10-11 broad installation-administration rule below and
the 2026-10-13 [development exception](TEMPORARY_PLATFORM_ACCESS.md); other resources keep their rules.
Do not add these actions to ADMIN_ACTIONS/bootstrap, menu aliases or development automatic permits.

Amendment (CR-PLATFORM-SIMPLIFY-001 A7, explicitly approved 2026-11-09): a current verified Human
holding `installation_admin/access` may perform these five actions on any TEST Business without an
explicit Business-targeted grant. Every other rule above stays: TEST only, Human only, parent and
target matching, `business_definition` read/update intersections, explicit DENY prevails, receipts
remain bound to the original actor, menu grants and local development automatic permits still do not
qualify, and the actions are still not added to ADMIN_ACTIONS/bootstrap. Non-administrators still
require explicit grants.
No existing account gains them. Existing authorized security administration may explicitly grant
them; real-account grants are separate operations. Last-administrator preservation is unchanged.

Runtime users need no management `read`; a trusted service reads the exact frozen definition and
current enabled head. Permission remains the intersection of current identity, exact Business/
Version/capability live grant, current required Role assignments, fixed definition scope and original
S3/S4 authority, relationship, lifecycle, machine and egress checks. A policy administrator or Business
creator is not thereby an approver. New live DENY, role/assignment/subject invalidation and policy
disable affect subsequent checks, including already-enqueued commands before final effect admission.
The shared-transaction ordering and unknown-effect boundary are in the Architecture baseline.
P1–P4 record approved rules only: no action registration, grant, schema or runtime change is implemented.

## Approved volatile session renewal — 2026-10-19

[CR-DEMO-15-SILENT-RENEWAL-001](../tasks/CR-DEMO-15-SILENT-RENEWAL-001.md) option A permits one
tab-private memory refresh token for the same configured Keycloak client and verified Human.
No persistent token, offline access, new session backend, permission or IdP setting is added.
Renewed bearers require current platform Human verification before replacement. Credential rotation
does not replace identity; real logout/account/subject changes still invalidate all old drafts/results.
Expired/unusable authentication blocks protected requests and clears credentials and secret fields;
only ordinary unsubmitted input may remain in the current page for explicit Human handling.
Late 401/renewal responses cannot clear or revive a different credential/session. Singleflight,
bounded failures, no business-write replay and the existing cross-tab logout/ID-hint rules apply.
This narrowly supersedes the older refresh-discard/automatic-expiry-navigation rule. Implementation,
gate, local deployment and real acceptance remain separate evidence.

## Approved account-label projection — 2026-10-18

[CR-DEMO-14-ACCOUNT-LABEL-001](../tasks/CR-DEMO-14-ACCOUNT-LABEL-001.md) option A permits an
independent, default-off read projection of trusted Human login usernames. Current enabled
Humans may read their own label without receiving administration authority; other targets
require existing exact `platform_user/read`, including current scope and DENY checks.
Only a unique enabled Human binding to the configured trusted issuer may supply a label.
The dedicated opt-in IdP reader has minimum verified read-only authority, no user-write or
impersonation. No platform profile/contact access, grant, identity/role mutation or migration
is implied. Existing session/User/Profile DTOs and original directory behavior stay unchanged.
Labels never replace stable IDs or participate in authorization. Contract, source failure,
five-second batch limit and privacy rules: [account-labels.v1](../../contracts/account-labels.v1.md).
Approval is recorded; implementation and local activation evidence remain separate.

## Approved built-in administrator and platform-managed accounts — CR-PLATFORM-SIMPLIFY-001

Explicitly approved 2026-11-06, superseding the operator-entered password, mandatory first-login
change and “no hard-coded person or password” rules below for exactly one account: first startup
idempotently creates the built-in `admin` (initial password `admin123`, changeable in the platform,
no forced change), its Platform User, Identity Binding and installation-administrator authority,
only while access control is uninitialized. Person login accounts, passwords, enablement and
external/WeCom/Feishu identity bindings are managed in the platform through a dedicated Keycloak
Admin API service account; Keycloak is not operated directly. Platform Role UI is hidden; backend
authorization, audit, Identity Binding semantics and last-administrator preservation are unchanged.

Amendment A6 (explicitly approved 2026-11-09, “新增后赋予所有的权限”): every person created through
the platform's add-person flow is assigned the existing `installation_super_admin` Platform Role in
the same transaction, by an actor who holds platform-role-assignment authority. This supersedes
least-privilege defaults for that flow only. Relationship guards (task participants/candidates,
ownership, DENY, execution safety) still apply; revocation remains possible through the retained
Platform Role routes; existing people are not changed except where the task record names them.

## Approved V1 menu/admin refinement (2026-10-11)

CR-S6-V1-MENU-ADMIN-001 explicitly supersedes the per-action grant requirement below
for its finite V1 mapping. `menu_models/access` is a Platform ALL/TEST capability for
current and future TEST Registry operations, credential read/provision/use/revoke,
and supporting Model Policy read. Services still ask their exact operation; the
central authorization layer resolves this menu grant after invariant checks. Existing
policies and members are never rewritten automatically. Explicit DENY, the immutable
credential custodian (A9: a storage fact that never authorizes), absent facts, unknown
actions and execution admission still deny.

`installation_admin/access` is a reserved Human capability for all known implemented
functions within this installation/environment. It does not create Business facts,
Service identities, provider budgets or egress approval. Existing ADMIN_ACTIONS and
bounded roles remain unchanged. Only an installation administrator may mutate its
privileged role/policies/assignments or privileged Human identity bindings. Operator-only
initial promotion is separately approved and audited. Deferred SQL checks retain a
usable trusted-issuer Human administrator under concurrent revocation.

For a new deployment, explicit operator setup creates username `admin` through the
supported Keycloak interface, using a password entered by the deployer with mandatory
first-login change. A durable non-secret setup journal supports partial-failure inspection
and explicit resumption, never password reset/recreation or reopening completed setup.
Existing deployments require explicit single-account promotion; no upgrade of shared roles.
No actual new admin or password is authorized by this implementation.

CR-S6-LOCAL-MODEL-001 A1+A2+A3 (approved 2026-10-08) adds independent Human
Platform actions `model_credential` read/provision/use/revoke and
`model_registry` test_connection for the bounded TEST credential child. The Registry
remains ownerless; the child uses its persisted immutable Human owner. First provision
checks read/provision/use with no child owner, requiring matching ALL or explicit-ID
grants; it cannot borrow prospective ownership to satisfy SELF. Generic absent-child
use is denied. Registry read/update intersections and the security transaction latch
remain mandatory. ADMIN_ACTIONS/bootstrap and existing grants do not expand.
`test_connection` advisory checks permissions for both new tests and saved-result reads;
new tests separately require an enabled current Registry/generation. Disabled targets
retain authorized read/revoke and historical test reads. See
`contracts/model-credentials.v1.md`. Actual TLS/identity/provider admission is separate.

CR-S6-C5-001 A1+A2+A3 (approved 2026-10-08) adds independent Human Platform actions
`plugin_manifest` read/create/update/publish/disable and scoped Business actions
`plugin_runtime` read/activate/suspend/resume/reconcile, `notification_intent` read.
ADMIN_ACTIONS/bootstrap and all existing grants remain unchanged. Exact stored
Business/version/TEST scope, original Task/Instance authority and current qualification
intersect. A separately governed existing Service Identity is required for worker
operations; manifest publication never impersonates a Human or authorizes execution.

CR-S6-001 A1+A2+A3 (approved 2026-10-04) adds independent Platform actions
`model_registry` read/create/update/disable and `model_policy` read/create/update.
They require a current Human and explicit resource/environment grants; installation
creation needs all-scope authority. Agent policy also checks exact existing Agent
read/update authority. ADMIN_ACTIONS/bootstrap/Business grants do not expand.
Saved metadata grants no provider use, credential access or execution. Exact targets
and transactions are in `contracts/model-governance.v1.md`.

Accepted on 2026-09-22 by explicit approval of CR-S1-AC-001 **A1+A2**. The originating report,
alternatives, impact and validation plan remain in `docs/tasks/S1-access-control-closure.md`.
These rules refine the existing identity/authorization boundary; they do not authorize S2,
Workflow integration, new middleware or destructive production operations.

## Decision ownership

AuthenticationVerifier verifies external identity through supported Keycloak interfaces.
Platform-owned bindings resolve a stable typed Human or Service subject. Current subject,
provider, binding, role, assignment, membership and policy state must govern the next request.
Caller-supplied roles, ownership, organization facts, UI flags or raw claims are not authority.

AuthorizationService uses a replaceable Authorization Engine Port with a Casbin Adapter.
Default and unknown states DENY. A decision allows only when a matching allow exists and no
matching explicit deny exists. Platform and Business roles/policies never imply one another.
Each decision carries a public reason/code, policy version, subject, resource/action, trace
and timestamp; internal policy detail is not a public error response.

## A1 — V1 Data Scope

Every scope is subordinate to its exact platform/business domain, resource type, action,
environment and, for Business Permission, Business and Business Version. No scope bypasses
these boundaries. Organization membership alone grants no action.

| Scope | Meaning |
| --- | --- |
| `all` | All matching resources inside those policy boundaries, not all Businesses or both role domains. |
| `organization` | Resource's whole Organization matches an Organization containing at least one effective direct Human membership. This is broader than a single Unit. |
| `organization_unit` | Resource's Unit is a direct effective membership Unit; no descendant expansion. |
| `organization_subtree` | Resource's Unit is a direct membership Unit or its descendant in the same Organization, including the anchor. Every relevant hierarchy node must be enabled; disabled/archived nodes cut off traversal. |
| `self_owned` | Authoritative owner matches both current subject ID and principal type; no implied applicant, assignee or approval permission. |
| `explicit_resources` | Explicit stable platform resource IDs of the declared resource type inside the same boundaries; not external or implicit Unit IDs. |

Effective Human membership is active and within `[effective_from, effective_to)` (open-ended
without an end), with enabled Organization, Unit and ancestor path. All effective memberships
contribute; primary membership is a preference, not a privilege selector. Selected organization
context may narrow this set, never expand it. Allow scopes union per resource; matching deny
subtracts. Missing required current facts deny, including unknown hierarchy/ownership/lifecycle.

Service has no inferred Human membership. Explicit `all`, `self_owned` and
`explicit_resources` grants are possible; membership-based scopes deny until a separately
approved machine-organization relationship exists.

Disabled/archived Organization/Unit used as an access/scope condition cannot be bypassed with
`all` or explicit resource IDs. Separately explicit Control Plane inspection/lifecycle grants
may inspect or re-enable a disabled target, without restoring Business access or bypassing
disabled actors or explicit DENY. Do not fabricate organization requirements for unrelated
resources. Queries and commands enforce scope server-side, not only as UI hints.

## A2 — initial authority and last-administrator preservation

The customer installation operator explicitly nominates an existing enabled Human Platform
User with an active binding to an enabled trusted provider. Keycloak role, first login, email,
username and frontend flags never confer this authority.

One operator-only local initialization creates a bounded access-administrator Platform Role,
explicit policies and user assignment atomically with durable audit/Outbox evidence. There is
no public bootstrap endpoint, reusable bypass token, hard-coded person or permanent bypass.
The action set is finite: Identity, Service Identity binding, Organization, Role/Assignment
and Permission Policy administration. No wildcard future action, Business action, Human Task
approval, publication or audit export is implied. New ordinary roles have no default grants.

Initialization requires uninitialized access-control state and rejects existing formal policies
or reserved-role collision, without overwriting facts. Concurrent/repeated runs cannot grant
additional users. Completion is durable; losing access never automatically reopens initialization.

At least one enabled Human with a usable platform binding and effective installation-wide
authority for the complete bounded action set must remain. A sole recovery path cannot depend
on expiring membership or organization-scoped grants. Count effective permission, not names
or flags. Any platform mutation that would remove this last administrator fails atomically,
including user/provider/binding changes, role disable/revoke and policy changes. Serialize
concurrent removal checks. Unknown state fails closed; no exemption from DENY/current state.

The guard covers platform-controlled facts, not external IdP reachability or external account
state. Emergency external-loss recovery needs a separately authorized operator procedure,
not a hidden bypass in S1. This approval authorizes implementing/testing the mechanism using
synthetic data, not nominating a real person or executing production initialization.

## Compatibility and rollout

Approved CR-S5-002 A1+A2 adds no actions or grants. A v4 capability's pinned authorization
requirement and current exact-version S1 grant must both permit runtime dispatch; current S3/S4
checks remain independent. Requirements may narrow but never expand authority. Confirmation,
freeze, testing and publication do not install grants. Missing scope facts and current revocation
deny; no new scope, administrator exception or automatic role creation is permitted.

CR-S5-001 A1+A2 (2026-09-24) adds finite Platform actions: `business_publication`
read/test/publish/disable; `agent_definition` read/create/update/freeze; `agent_test_runtime`
read/test/deploy/disable. Business `business_capability` query/action uses exact Business/version
and capability identity. No ADMIN_ACTIONS/bootstrap expansion; these are additional gates, not
aliases for old permissions. S3 Human actions and S4 machine/egress checks remain independent.
Agent entry intersects explicit current Human/Business Role selectors, TEST audience and Web/H5
channel. It grants no Business action. Conversation is owner-only with current entry checks;
no administrator read-all, shared conversation or Service-as-Human access. Explicit confirmation
binds actor/object/action/revision/versions/idempotency; a model cannot manufacture consent.

CR-S4-001 A2 (2026-09-23) adds independently granted, finite capability permissions:
Platform `data_source` read/create/update/disable/discover; `enterprise_capability`
read/create/update/review/test/publish/disable/deprecate; `data_egress_policy` read/update.
Business `enterprise_capability` query/action/subscribe and `capability_invocation`
read/reconcile/compensate/receive_event are independently scoped. Catalog membership is not a
grant. ADMIN_ACTIONS/bootstrap remain unchanged; generic Business execute cannot imply these actions.
Trusted runtime entry points require current Service Identity for machine operations and retain
Human causation separately. Capability/version, Business/version boundaries apply (single environment).

Access permission does not authorize data egress. Current platform, Business and deployment
constraints intersect for the classified payload and exact provider destination; a matching denial
wins, missing/unknown mandatory facts deny, and lower scopes never loosen restrictions. Existing
immutable versions cannot bypass revocation or tighter current policy. Callback authentication,
signature/freshness, exact correlation and current state are additional checks, not permission grants.

CR-S3-001 A2, approved on 2026-09-23, extends the finite Business-domain Human Task action
catalog with submit, release, transfer, delegate, add_participant, withdraw and cancel. They
are not aliases of complete or execute. Each needs its own explicit Business/Version-scoped
grant plus current task/actor/state checks. Catalog membership alone grants nothing, and
ADMIN_ACTIONS/bootstrap, Platform-to-Business isolation and Service-as-Human denial are unchanged.
Lifecycle effects are a separate versioned runtime contract, not inferred from action names.

S3's TEST deployment resource mapping uses the independently granted Platform action
`workflow_deployment / deploy`, scoped to the stored Business selector and environment `TEST`.
It is not a modeling freeze, Business execute, Human action or automatic bootstrap grant. Both
enqueue and external dispatch require current authorization. No existing permission broadens.

Existing stable identity, organization, role and historical facts remain intact. Add typed
contracts and isolated platform authorization objects without rewriting old migrations or
using provider-private tables. Policy changes and their events commit together; asynchronous
Outbox delivery follows the existing tracked gate. No additional broker/cache is introduced.

Current PostgreSQL facts and version checks control each process; process-local caches never
cache permission decisions or conceal revocation. Scope and Human Task relationships are
authoritative typed inputs, not a new Workflow or Business state machine. Service cannot
act as Human Task actor. Business Rules remain separate.

Rollback retains history and returns to a compatible still-enforcing application or disables
protected access. Never publicly expose a pre-enforcement build as a rollback shortcut.
Destructive down is validated only in the isolated disposable S1 test database; restrictive
future references block and roll back the down operation.

## Approved C4B Instance attachment authority (2026-10-05)

Explicit approval recorded in `docs/tasks/S6-instance-attachments.md` adds only independent
Business `business_attachment` read/attach/detach for stored Instance IDs, exact Business/version
and TEST. Current Instance read intersects current enabled File/read. `self_owned` resolves to
the stored Instance applicant (typed Human), not File owner or attachment creator; explicit
resource IDs are Instance IDs. Missing organization facts deny organization scopes. Detach also
requires association creator identity; no relationship grants authority. Completed/cancelled
instances are read-only, removed references and original files/history are retained. No default
grants, new role, ADMIN_ACTIONS/bootstrap expansion, Agent-entry substitution or Service exception.
Receipts additionally recheck original action authority. See the contextual attachment contract.

## CR-S6-C5-003 — local notification Channel governance

Explicitly approved 2026-10-08. `notification_channel` has independent Human Platform
`read/create/update/publish/disable` actions in TEST. Collection search/create require
installation-wide authority; exact commands/read use the stored Channel ID and immutable
Human creator owner. Revision actor changes do not transfer ownership. Reuse current
Data Scope and security-latch semantics. Service identities cannot administer Channels.
ADMIN_ACTIONS, bootstrap, existing grants, Business/Task authority and model permissions
remain unchanged. Publication validates local-intent metadata, not external delivery.

## Approved TEST model re-enable — CR-S6-MODEL-ENABLE-001 A

Explicit Human approval on 2026-10-11 adds `model_registry/enable` as an independent
Platform action on an existing disabled TEST Registry. Current read authority must also
pass under the security latch. Explicit-resource/environment/scope/deny rules apply;
Service/AI, PROD, stale revisions and enabled targets reject. Neither update/disable nor
administrator bootstrap implies enable; ADMIN_ACTIONS and actual grants are unchanged.
The closed command requires literal confirmed:true and a reason, writes identical config
as a new immutable revision with registry.enabled Outbox, and grants no secret, network,
budget or model-execution authority. Ordinary edits never reverse disabled state.
Contract: `contracts/model-governance.v1.md`; rollout/grants require separate authority.


## Approved isolated TEST role objects and finite editors — 2026-11-02

[CR-K01 R/U/N](../tasks/CR-K01-ISOLATED-ROLES-AND-RUNTIME-UI-20261102.md) replaces this acceptance
run's reuse of existing enterprise-global roles with three dedicated empty roles and the exact
approved applicant/handler assignments. Existing members/policies remain intact; the denied actor
receives no Business Role. No new permission action, per-member scope, automatic grant or schema
is introduced. U exposes existing exact-version capability/task/instance rules in the same dialog;
N declares explicit existing runtime role scopes independently from requirement bindings. Runtime
current authority, candidate eligibility and immutable capability requirements still intersect.
All actual grants require the reviewed exact target version/instance and retain audit/history.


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

CR-OFFLINE-DEPLOY-20261210: `GET/POST /v1/knowledge-setup` are admin-only and reuse the model-registry
authorization (`model_registry` create to read, update to enable); enabling is recorded against the
clicking administrator. In an `--http` installation the visitor cookie is not `Secure` and model
secret entry is allowed in the page with a cleartext warning; HTTPS installations keep HTTPS-only
secret entry. The system visitor user's knowledge read rule is unchanged.

