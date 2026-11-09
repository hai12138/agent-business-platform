# Access Control v1 — S1-04 / S1-05

## Approved V1 menu and installation admin extension

CR-S6-V1-MENU-ADMIN-001 adds Platform catalog capabilities `menu_models/access`
and `installation_admin/access`. Both require ALL scope with no resource/Business selector;
model menu is TEST-only. The central service maps model menu access to Registry
read/create/update/disable/enable/test_connection, credential read/provision/use/revoke
and supporting policy read. Existing exact action APIs and legacy grants are compatible.
All resource/identity/Owner/state invariants and matching DENY are evaluated before ALLOW.
Installation admin is Human-only and covers finite known actions in its environment,
not unknown resources, fabricated Business facts or execution safety/admission.

Public role/assignment/policy and privileged Human/binding changes require current
installation-admin capability when they can change that capability. Initial operator
promotion has no public HTTP route. 0070 persists activation and setup progress, and
protects the last trusted, enabled administrator transactionally. No automatic migration,
existing-role expansion, password reset or actual default-admin creation occurs on upgrade.
Fresh default-admin initialization is an explicit deployment hook; the built-in
`admin` account uses the documented initial password `admin123`, is sent once to
Keycloak non-temporary with no required actions, and is never stored in the
platform journal (see `contracts/platform-accounts.v1.md`). Existing unrelated
username `admin` is a collision.

Status: implementation contract under approved CR-S1-AC-001 A1+A2; acceptance is recorded
separately in the task. Read `docs/baseline/ACCESS_CONTROL_BASELINE.md` for authority and scope.

## Identity and trust

The production ASGI entry point requires a verified bearer access token for protected APIs.
External issuer/subject are resolved through current platform bindings to a typed stable Human
or Service ID. Browser actor IDs, role lists, ownership and menu flags are never accepted as
authority. A diagnostic decision does not execute a command or prove a target mutation valid.

## Decision target contract

`POST /v1/access/decisions` accepts only `action`, `resource_type` and optional `resource_id`.
Actions are exact catalog values such as `read`/`create`, not client expressions. Environment,
roles, organization, ownership and task facts are resolved server-side. Unknown required facts
deny. No Business Runtime resource is fabricated before its authoritative adapter exists.

The Application distinguishes a command's **authorization target** from its **mutation entity**:

| Authorization resource | Stable target | Mandatory command validation |
| --- | --- | --- |
| `platform_role`, `business_role` | The actual Role ID | Role must exist in the exact catalog; existing create/lifecycle/delete contract still applies. |
| `platform_role_assignment`, `business_role_assignment` collection | Parent Role ID for role-scoped read/assign/revoke authority | Resolve parent in the exact Role catalog. For a concrete revoke, additionally verify the actual assignment ID belongs to that parent before executing the unchanged Role Service command. |
| `permission_policy` role policy set | Parent Role ID plus explicit role domain in the policy-set route | Parent must exist in that catalog. GET returns only current revisions. PUT creates new rule IDs and closes old revisions with an expected-version precondition; an arbitrary historical revision ID is never a writable policy set. |
| `service_role_assignment`, `service_identity_binding` collection | Actual Service Identity ID | Service must exist. Concrete unbind/revoke additionally checks child record belongs to that Service. No Human record or name-based machine inference. |
| Other platform entity resources | Actual entity ID | Resolve the actual record from the owning platform schema; missing is not an allowed object. |

Collection targets are logical scopes, not claims that a child entity exists. Permission for
a collection is never evidence that an arbitrary assignment/binding exists or belongs to it.
The Application constructs the collection context from a separately validated parent fact;
the underlying entity directory retains its actual-entity-ID semantics. The transport adapter
must not replace child IDs or remove the existing parent/child checks. Unknown/cross-catalog
parents and mismatched children fail before mutations. Negative HTTP and PostgreSQL tests
must prove those cases; no UI decision can bypass this check.

Collection queries are filtered server-side using actual resolved records. Scoped permissions
do not become an unscoped list grant. `all` never crosses resource type, domain, environment or
Business/Version. The entire current state is checked inside the Application transaction.
An admitted query records `filtered_query` even when it returns no rows; that receipt means
per-resource checks remain required, not that every row was granted. A matching all-scope DENY
rejects the query. Successful policy writes return only their submitted role's new stored rules
as a write receipt, without requiring or granting an additional policy-read permission.

Creation commands select existing parents by stable ID. The Application validates fixed
parent-type combinations and loads owner/Organization/path from stored facts, never request
claims. New-entity contexts have no invented resource ID. Unit moves require authority for
both source and target container (owning Organization for a root move). The known-disabled
lifecycle exception is explicit for lifecycle endpoints; ordinary moves/creates cannot use it.

## HTTP additions

- `GET /v1/access/session`: `subject_id`, `subject_type`, `policy_version`; no provider credentials.
  Authentication failures expose only `code`: `authentication_required` or `account_not_provisioned`
  (401), `identity_provider_unavailable` (503) when the trusted provider cannot answer.
- `GET /v1/access/catalog`: `{actions:[{domain,resource_type,action}]}`. Catalog membership is not a grant.
- `POST /v1/access/decisions`: decision/reason/code, stable subject and resource/action,
  policy_version, trace_id, timestamp. No internal policy detail is exposed in denial reasons.
- `GET /v1/access/role-policies/{role_kind}/{role_id}`: `{policy_version,policies}`;
  `role_kind` is exactly `platform` or `business`.
- `PUT` on the same path: `{expected_version,policies}`. Each rule contains action,
  resource_type, effect, scope, resource_ids, environment and optional Business/Version IDs.
  Domain and role come from the validated path. Supplied policy IDs, role IDs, domain, enabled
  flags or unknown fields are rejected. Removed rules remain as closed immutable history.
- `GET /v1/platform-users` and `GET /v1/platform-users/{id}`: protected read-only existing
  stable User DTOs (ID/type/status/timestamps), not a profile-schema extension.
- `GET/POST /v1/service-identities/{id}/identity-bindings`, and `DELETE .../{binding_id}`:
  explicit machine bindings; retained terminal unbind records and cross-kind uniqueness.
- `GET/POST /v1/service-identities/{id}/business-role-assignments`, and
  `DELETE .../{assignment_id}`: separate machine Business Role assignments; no Human
  assignment reuse, no implicit Platform Role or Human Task authority. The stable service
  parent and concrete child ownership are checked before unbind/revoke.

Existing S1-01/02/03 DTOs and child-ownership rules are retained. The production entry point
adds authentication/authorization; the isolated legacy service-contract test composition is
not a production server. No request parameter or environment switch disables enforcement.

## Authorized security directories — S6 A1+A2

This additive read interface implements the existing Identity/Organization directory
scope under the ordinary interface-design authority recorded in
`docs/tasks/V1-reuse-first-execution-plan.md`. Exact implementation and validation are
recorded in `docs/tasks/S6-security-directory-authorized-pagination-20261010.md`. No existing command,
permission action, bootstrap grant, identity trust or schema is changed.

| GET | Existing row DTO | Additional current read gates |
| --- | --- | --- |
| `/v1/identity-providers` | IdentityProviderResponse | filtered `identity_provider/read`, then actual provider ID per row |
| `/v1/platform-users/{user_id}/identity-bindings` | IdentityBindingResponse | real typed Human `platform_user/read`, then filtered `identity_binding/read`, then actual binding ID per row |
| `/v1/organizations` | OrganizationResponse | filtered `organization/read`, then actual Organization ID per row |
| `/v1/organizations/{organization_id}/units` | OrganizationUnitResponse, root Units only | real `organization/read`, then filtered `organization_unit/read`, then actual Unit ID per row |

Every response is the closed page `{items, next_offset}`. `items` contains only existing
DTO fields; no total or aggregate metadata is returned:

- IdentityProviderResponse: `id`, `name`, `issuer`, `status` (`enabled`/`disabled`),
  `created_at`, `updated_at`.
- IdentityBindingResponse: `id`, `platform_user_id`, `identity_provider_id`, `subject`,
  `status` (`enabled`/`unbound`), `created_at`, nullable `unbound_at`. There is no issuer
  field on this row; provider metadata requires its independent directory authority.
- OrganizationResponse: `id`, `name`, `code`, `status`
  (`enabled`/`disabled`/`archived`), `created_at`, `updated_at`.
- OrganizationUnitResponse: `id`, `organization_id`, `parent_id` (null for this root
  query), `name`, `code`, `status` (`enabled`/`disabled`/`archived`), integer
  `sort_order`, `created_at`, `updated_at`.

IDs retain the existing UUID types and timestamps retain their existing DTO formats.
These reads do not add profile attributes, verified enterprise claims or a global Human
Binding directory. Terminal/unbound and disabled history remains subject to current
read decisions; inspection does not reactivate a target or its authority.

Only single-valued `limit` (1–100, default 50) and `offset` (0–10000, default 0) are
accepted. Values are ASCII decimal strings of one to five digits. Unknown/repeated
query keys, blank/signed/fractional/non-ASCII values and out-of-range values reject with
422. No caller-supplied owner, role, Organization, environment or claim is admitted.

`offset` indexes the current authorized UUID sequence, in ascending ID order. Rejected
source records do not affect page length, continuation or end-of-data. The server resolves
the allowed sequence first, fetches at most `limit + 1` rows, and verifies every fetched
row, including lookahead, with the original authorization service. `next_offset` equals
`offset + limit` only when an additional authorized row exists. Otherwise it is null,
including a final page exactly `limit` long. Non-null continuation requires a full visible
page; empty authorized results have null continuation. Changes to the authorized set
between requests can shift pages; no retained multi-request snapshot is promised.

`next_offset` can exceed 10000, up to 10100. This machine-readable value means additional
authorized results exist beyond the supported request horizon. Clients must display the
incomplete authorized directory and disable further paging. They must not issue an offset
above 10000, replace continuation with null or claim complete results. This bound exposes
no rejected-source count or source offset.

The implementation is restricted to the verified PostgreSQL principal-directory facts,
existing AuthorizationService/Casbin adapter and these four read types. It builds an
exception set E from every current policy resource ID, before role/domain/environment/
effect filtering, and every subject membership Organization/Unit/ancestor ID, without
lifecycle or effective-time filtering. Existing authorization decides all actual IDs in E
and one actual representative outside E within the exact parent/root boundary. No
synthetic resource represents a class. The four proved fact shapes determine either an
allowed-ID set or the complement of denied exception IDs; SQL applies that projection
before pagination. New fact fields/scopes or custom engines/directories fail closed until
separately proved. Any returned-row or lookahead disagreement fails the whole request;
postfiltering into a sparse page is forbidden.

E is capped at 10000 unique policy/principal fact IDs. Exceeding that complexity ceiling
returns safe 503 independently of denied-source counts. Authorization calls are
O(|E| + limit), not constant total database cost. No rejected-source scan budget decides
whether a page succeeds. Physical query work depends on indexes and workload.

The authenticated transaction and security latch cover the entire operation. Parent and
row decision timestamps must lie inside the trusted server UTC start/end interval. Any
subject membership effective_from/effective_to boundary in `(start,end]`, invalid or
backwards clock, or changed current policy/principal snapshot rejects the whole request
with safe 503. This includes grants beginning after a SQL projection excluded a row.
There is no sparse partial response or automatic source-budget retry.

Parent-bound reads resolve the real typed parent first. A Service Identity ID is never
a Human parent. Every returned binding must belong to the selected Human; every root
Unit must belong to the selected Organization with null parent. Parent permission is
not a child grant and no parent ID replaces a binding/Unit ID during row decisions.
Malformed, missing, wrong-kind or mismatched parents fail closed under the existing
middleware/application error rules. Current configured environment, policy snapshot,
subject, owner and Organization facts are resolved server-side in the same authenticated
transaction and security latch. Global matching DENY, disabled subjects, revoked roles
and incomplete required facts retain their current denial behavior. Denied records are
excluded before pagination and expose none of their DTO fields.

Successful and error responses for these four GETs carry `Cache-Control: no-store` and
`Pragma: no-cache`, including 401/403/422/503 and ordinary request-size 413 errors.
Directory classification extends only response privacy; the existing general request
limit remains in effect and credential-specific limits/error redaction remain separate.
Missing/invalid authentication returns 401; rejected query admission or required parent
access returns the existing safe 403; unavailable access/storage or a source invariant
failure returns safe 503. Per-row DENY alone is not a whole-page 403. Raw repository or
provider failure details are never returned.

These GETs write ordinary decision audit evidence only. They do not create domain facts,
change policies/assignments, grant execution, bind/unbind identities, register providers
or contact an external provider. Only existing platform-owned tables are queried; no
password, token, credential reference value, raw claim bundle or provider-private data
is selected. Existing mutation routes, last-administrator rules and history are retained.

## Human profile and versioned organization metadata — S6

Authority: the ordinary technical/interface design authorization recorded in the V1
reuse-first plan and the coordinated acceptance in
`docs/tasks/S6-security-metadata-revisions-20261010.md`. These additive endpoints operate
only on platform-owned metadata. They never authenticate, bind, merge, activate, assign
roles or change organization membership. Existing identity and organization DTOs remain
unchanged. No existing grant, ADMIN_ACTIONS, bootstrap or fixed test-admin plan is extended.

All six endpoints require a current enabled Human actor. A Service Identity is denied
with `human_required` even if a supplied policy would otherwise allow its action.

| Path | GET gates and closed response | PUT gates and closed body |
| --- | --- | --- |
| `/v1/platform-users/{user_id}/profile` | Exact typed Human `platform_user/read` plus independent `platform_user_profile/read`; `{platform_user_id,revision,profile,updated_at}` | Same Human parent read plus independent `platform_user_profile/update`; `{expected_revision,profile}` |
| `/v1/organizations/{organization_id}/metadata` | Current exact `organization/read`; existing Organization DTO plus `revision` | Current exact organization read and update; `{expected_revision,name,code}` |
| `/v1/organization-units/{unit_id}/metadata` | Current exact `organization_unit/read`; existing Unit DTO plus `revision` | Current exact Unit read and update; `{expected_revision,name,code,sort_order}` |

The new profile resource has two Platform catalog actions, read and update. Its resource
ID and typed owner are the persisted Human ID even before profile creation. It has no
organization scope facts and no collection action. SELF requires the same typed Human;
explicit_resources uses exact Human IDs; environment is the trusted server environment;
matching DENY and missing required facts keep their existing precedence. Basic-user read
alone does not expose contact attributes. The main User DTO/list does not join profiles.

An absent profile has `profile:null, revision:0, updated_at:null`. A present profile is the
closed `{name,username,phone,email}` object. Name and username are trimmed Unicode text,
1–128 characters; ASCII controls (below 32 and DEL 127) are forbidden. Username uniqueness
is exact and case-sensitive, with no normalization, identity lookup or login meaning.
Phone is required only when explicitly creating/updating this optional profile: a trimmed
string of 7–15 ASCII digits with optional leading `+`. Existing profile-less users remain
valid with no backfill. Email is null or trimmed text up to 254 characters, no ASCII
controls, with bounded `local@host.suffix` syntax. There is no ownership, verification,
DNS, delivery or recovery claim. No department, role, lifecycle, external claim or
identity binding field is accepted. Raw input caps before normalization are 256 characters
for name/username/code, 64 for phone and 512 for email. PII values are not echoed by input
validation errors.

Organization/Unit name and code use the same trimmed 1–128-character label rule. Unit
sort_order is a strict signed 32-bit integer. Metadata PUT never changes status, parent,
organization, membership or permissions. Existing authorized administrative inspection
and metadata editing of disabled/archived organizations retain current lifecycle rules;
a disabled Human profile is readable with permission but cannot be edited.

Revisions are exact integers, not timestamps: profile initial expected_revision is 0;
existing profile/Organization/Unit expected_revision is at least 1 and below 1000000000.
The stored revision starts at 1 and each matching update, including a no-op, increments
by exactly one. A stale revision returns 409 without effects. Stored revision 1000000000
is readable but cannot be edited. DB-managed revision fields cannot be supplied as a
write assignment. Organization/Unit legacy lifecycle and move routes also increment this
revision by trigger, so their updates invalidate old metadata drafts. Those legacy routes
still have their original non-CAS command contracts; this extension does not retrofit an
expected_revision requirement or claim their draft conflict protection.

All new reads and writes use the current authenticated transaction and security latch.
Successful writes return the stored DTO/revision receipt; confirmation is never inferred
from a submitted draft. Metadata history is immutable and retains aggregate ID/type,
revision, operation, changed field names, actor, trace and transaction, without contact
values. The profile Outbox uses only Human ID, revision and changed field names; existing
Organization/Unit Outbox behavior remains. History/Outbox failure rolls back the mutation.
Existing last-administrator and identity lifecycle enforcement are unchanged.

Queries are forbidden. Bodies reject unknown fields and type coercion. Malformed input
returns bounded 422; current revision/unique-alias-or-code/disabled-Human conflict returns
bounded 409; a missing target after authority resolution returns 404. Authentication,
authorization and unavailable storage retain safe 401/403/503 behavior. Profile and metadata
paths, including failed methods and suffixes, carry `Cache-Control: no-store` and
`Pragma: no-cache` on success and errors. Privacy classification changes response headers
only; general request-size limits remain separate from credential-specific limits.

Clients retain drafts on 409 and offer an explicit read of the latest record. They do not
automatically rebase or retry writes. After a missing/invalid response, the outcome remains
unknown until a current authorized GET is checked; recheck itself performs no write.
Session changes invalidate pending drafts and late responses. Users confirm an immutable
target/revision/field snapshot before each PUT. Phone/email summaries are masked; full
editable data requires the independently authorized exact-profile read.

Migration 0065 is additive, with no contacts/grants/identity backfill. Its guarded down
is only for an empty isolated installation: it acquires all affected source/history
tables with ACCESS EXCLUSIVE NOWAIT before checking and holds those locks through DDL.
An in-flight writer causes migration-busy failure; accepted profiles, revision history or
advanced revisions prohibit destructive downgrade. Operational rollback withdraws the
new routes/UI while retaining profile/history/version facts. No migration is executed
at API startup, and no real security write is authorized by this contract.

## Writes, version and rollback

Approved CR-S5-001 A1+A2 adds finite Platform catalog entries `business_publication`
read/test/publish/disable, `agent_definition` read/create/update/freeze and `agent_test_runtime`
read/test/deploy/disable; Business `business_capability` query/action remains exact
Business/Version-scoped. None is a bootstrap grant or alias of an old action. Current S1 policy
administration may explicitly grant them; catalog membership does not implement a target endpoint.
The initial S5 AgentAuthorization Service is a trusted application seam for already-resolved
Platform targets in TEST, not an authentication API or proof that an arbitrary target exists.
No Agent/publication/Conversation HTTP operation is added in that checkpoint. Full entry and
runtime composition/evidence remain tracked in `docs/tasks/S5-agent-runtime.md`.

Approved CR-S3-001 A2 adds Business-domain `human_task` actions `submit`, `release`, `transfer`,
`delegate`, `add_participant`, `withdraw`, `cancel` alongside read/claim/complete/approve/reject/
return. An old complete/execute grant authorizes none of these new actions. They are independently
administered scoped permissions, not new bootstrap grants. S3 must supply authoritative task
relationships/state and enforce the node's versioned action configuration before effects; catalog
availability is not proof that a runtime endpoint or lifecycle transition is implemented.

CR-S3-001 A1 and CR-S3-002 A additionally permit authoritative task relationship facts for
`candidate_user`, `participant`, `delegate` and `applicant`. Their typed stable Human IDs come
only from current Runtime assignment facts; they are not request claims or new grants. Each
relationship must be explicitly selected by the node/action before the S1 invariant may match it.
Existing assignee/candidate-role/owner relations and deny rules are unchanged. Service principals,
disabled users, revoked Business roles, missing independent action grants and forbidden self-approval
still deny. Delegation does not turn the delegate into the original owner/applicant. Runtime must
also validate current pool/target scope, node/state/revision and versioned action configuration.

Policy replacement is atomic with version change and Outbox. Every request checks current
PostgreSQL version and subject/role/membership facts; cached policy material is reusable only
for that exact version. No cached ALLOW decision survives a request. Bootstrap is local-only,
one-time, explicit and audited; no bootstrap HTTP endpoint exists. Last administrator removal
is rejected transactionally, including concurrent changes.
Initialization persists the exact trusted issuer and environment used by the production
authentication configuration. Only that issuer's enabled bindings count as recoverable
administrator access; merely registering another provider cannot bypass the last-admin guard.
The request's verified issuer/environment must match the durable initialized configuration.
There is no automatic trust migration on configuration changes.

Migration 0004 adds isolated platform security objects and enforcement constraints without
rewriting old migrations or deleting Identity/Organization/Role history. Down is test-only;
production rollback retains facts and either maintains enforcement or stops protected access.
Current implementation/test evidence and any limitations belong in the task handoff.

## TEST model credential extension — CR-S6-LOCAL-MODEL-001

The five independent actions and exact service intersections are defined in
`model-credentials.v1.md`. Decisions resolve the stored Registry environment/lifecycle,
ownerless Registry facts and immutable credential Human owner; Service/foreign-owner
requests fail regardless of policy scope. Missing child use/revoke denies. First provision
checks prospective use only within that command with owner=None (ALL or explicit Registry
ID), never SELF inferred from the caller. No bootstrap or automatic grants are added.
The test_connection hint is permission-only and also supports saved results on disabled
models; the new-test command separately checks current enabled revision/generation.
