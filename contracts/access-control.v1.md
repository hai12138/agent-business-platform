# Access Control v1 — S1-04 / S1-05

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
