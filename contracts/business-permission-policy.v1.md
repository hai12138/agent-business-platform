# Business Permission Policy management — v1

Authority: [CR-K01-BPP-001 A–F](../docs/tasks/CR-K01-BPP-001-business-permission-policy-20261023.md),
approved 2026-10-23; P1 Domain/Access/Architecture rules. This is the approved P2 contract,
not an implemented API, generated OpenAPI, migration, permission grant or activation claim.
Only TEST and current verified Human management are covered. P3 owns modeling/publication/runtime
consumer integration; P4 owns the bounded B03 surface. Later implementation has not started.

## Identities and closed values

All objects reject unknown fields. UUIDs are platform UUIDs, never names or provider identities.
Integers are strict JSON integers, not bool/float/string coercions. Timestamps are server UTC RFC3339.
Definition versions and persisted head etags are positive integers; a head etag advances independently
of definition version. Wire references use `{resource_id, version}` with UUID and canonical positive
decimal version string, without whitespace/leading zeros/latest/current/wildcards. This does not
change existing Role reference formats; exact Role versions use the existing authoritative resolver.
Numeric definition versions and their decimal reference strings denote the same version, not aliases.

`PolicyDefinition` contains exactly these fields; name belongs to the immutable definition version:

| Field | Closed value / constraint |
| --- | --- |
| name | Trimmed nonblank string, 1..160 characters; not an identity or globally unique key |
| resource_type | Literal `business_capability` |
| action | `query` or `action` |
| any_of_roles | 1..100 existing exact Business Role references `{resource_id, version}`; unique Role IDs |
| scope | `all`, `organization`, `organization_unit`, `organization_subtree`, `self_owned`, `explicit_resources` |
| resource_ids | Required array of unique UUIDs, 1..200 only for explicit_resources; empty for all other scopes |
| workflow_operation | Absent for query; mandatory for action, from the finite list below; null rejects |

Finite workflow operations: `start`, `complete`, `submit`, `approve`, `reject`, `return`, `claim`,
`release`, `transfer`, `delegate`, `add_participant`, `withdraw`, `cancel`. These are the current S3
typed operations at approval; a future action is not automatically admitted by this contract.
Each capability must independently map to the same operation and a supported stored target/node.
Definition scope intersects the current live grant and authoritative facts; it cannot grant access.
Create/revise/enable and new binding/freeze validate current readable enabled exact Business Roles.
History reads retain old Role references without reinterpreting or upgrading them. No Role creation,
user assignment, allow/deny statement, script, SQL, expression, arbitrary condition or inline secret.

## Read and receipt DTOs

All fields in each object below are required, except where explicitly nullable. Object shapes are
closed; permissions and current facts are server-owned, never accepted from request payloads.

| Object | Exact fields |
| --- | --- |
| PolicyHead | id: UUID; business_id: UUID; current_version: positive integer; enabled: bool; etag: positive integer |
| PolicyVersion | policy_id: UUID; business_id: UUID; version: positive integer; definition: PolicyDefinition; created_by: Human UUID; created_at: UTC timestamp |
| PolicyDetail | head: PolicyHead; selected: PolicyVersion |
| PolicyListItem | head: PolicyHead; name: current definition name |
| PolicyPage | items: PolicyListItem array; limit: integer; offset: integer; next_offset: integer or null |
| VersionPage | items: PolicyVersion array; limit: integer; offset: integer; next_offset: integer or null |
| PolicyImpactItem | business_version_id: UUID; policy_version: positive integer; release_state: frozen or published |
| ImpactPage | head: PolicyHead; items: PolicyImpactItem array; limit: integer; offset: integer; next_offset: integer or null |
| PolicyReceipt | idempotency_key: UUID; business_id: UUID; policy_id: UUID; operation: create/revise/enable/disable; definition_version: positive integer; head_etag: positive integer; enabled: bool; actor_id: Human UUID; applied_at: UTC timestamp |

A receipt describes one committed management mutation, not the current state and not runtime success.
PolicyDetail's head is current at read time; selected is the requested immutable version. Head/selected
must belong to the same policy and Business. A disabled head does not erase authorized history reads.
Collections are bounded offset pages: limit defaults to 20, allowed 1..100; offset defaults to 0,
nonnegative. Stable ordering is policy UUID ascending, definition version descending, or impact
(Business Version UUID, policy version) ascending respectively. Authorize/filter before applying
offset/limit: offsets count only currently authorized rows, never hidden raw-store rows. When another
authorized row exists, next_offset is offset + len(items); otherwise it is null. A non-null next_offset
must advance; a non-final page contains limit rows. An empty or short page is final with null next_offset.
Clients follow next_offset until null, never probe hidden offsets. Concurrent data/permission changes
may change later pages; each request reauthorizes, and a fresh browse starts at offset 0. This is not
a retained multi-request snapshot or a promise to return rows whose access has since been revoked.
No total, hidden resource count, hidden names, implicit fallback page or unbounded history response.
List query is an optional trimmed string of at most 160 characters matching visible current names
or exact IDs; it does not change authorization. Management lists include disabled policies.

Impact lists frozen/published Business snapshots referencing any version of this policy, deduplicated
per Business Version/definition version. Read original Business/version authority and independently
authorized publication state; omit references whose required source read is denied. Do not expose
hidden identities/counts or claim this visible page is a complete frozen impact snapshot. The UI
always explains that enable/disable applies to every version, including references not displayed.
Impact is a current read, not an activation entitlement, a dependency lock or a runtime guarantee.

## HTTP surface and commands

Prefix: `/v1/businesses/{business_id}/permission-policies`. All path IDs are UUIDs except positive
integer `{version}`. Unknown query parameters reject. Responses are application/json; errors below.

| Method / relative path | Input | Success body / status |
| --- | --- | --- |
| GET collection | query?, limit?, offset? | PolicyPage / 200 |
| GET /{policy_id} | none | PolicyDetail selecting current version / 200 |
| GET /{policy_id}/versions | limit?, offset? | VersionPage / 200 |
| GET /{policy_id}/versions/{version} | none | PolicyDetail selecting exact version / 200 |
| GET /{policy_id}/impact | limit?, offset? | ImpactPage / 200 |
| GET /commands/{idempotency_key} | none | Original actor's PolicyReceipt / 200 |
| POST collection | CreatePolicy | PolicyReceipt / 201 |
| POST /{policy_id}/revisions | RevisePolicy | PolicyReceipt / 200 |
| POST /{policy_id}/enable | SetPolicyState | PolicyReceipt / 200 |
| POST /{policy_id}/disable | SetPolicyState | PolicyReceipt / 200 |

The literal `/commands/` route is distinct from a policy UUID. No PUT/PATCH/DELETE, bulk command,
global policy search, permission-grant endpoint, Service administration or automatic import exists.
GET has no domain mutation, activation, binding, grant or provider/engine effect.

| Request | Exact fields |
| --- | --- |
| CreatePolicy | expected_etag: literal integer 0; idempotency_key: UUID; definition: PolicyDefinition |
| RevisePolicy | expected_etag: positive integer; idempotency_key: UUID; definition: PolicyDefinition |
| SetPolicyState | expected_etag: positive integer; idempotency_key: UUID; confirmed: literal true |

Creation uses 0 only as the request precondition for a nonexistent head. The server allocates a new
policy UUID and atomically creates disabled version 1/head etag 1. Persisted etag 0 is forbidden;
this creates no Frozen Business Version or temporary authorization identity. Parent ownership is immutable.
Revise appends the complete definition at current_version+1 and advances etag once, preserving enabled.
An explicitly submitted identical definition still creates a new version; only same-key replay is deduped.
Enable/disable changes only the head state and increments etag, without creating a definition version.
An already-enabled enable or already-disabled disable rejects as state conflict, except replay of the
same committed command. Explicit confirmation acknowledges all-version impact; no toggle by revision.
Disable is allowed even when a Role dependency is no longer valid; it must still permit closing access.
Enable revalidates current definition dependencies; historic execution continues its own current checks.

## Current authority and privacy

Every route first verifies current enabled Human identity, trusted binding and TEST context. Resolve
the actual stored parent Business; client actor/role/owner/current-fact/environment fields are forbidden.
Management resource is Platform `business_policy_management` on the parent Business UUID. Independent
read/create/update/enable/disable grants use explicit_resources containing that UUID. Per
CR-PLATFORM-SIMPLIFY-001 A7, a current verified Human holding `installation_admin/access` inherits
these five actions on any TEST Business without an explicit Business-targeted grant; menu grants,
ADMIN_ACTIONS/bootstrap entries and development automatic permits still do not qualify, explicit
DENY still prevails, and non-administrators still require explicit grants.
Every read requires management/read and business_definition/read. Every write also requires its exact
management action (revise maps to update) plus business_definition/update. Existing DENY wins.
Role lookups require existing Role read authority; management actions do not create or assign Roles.
All URL children are parent-qualified. Missing/mismatched child identity has the same safe not-found
response after parent authorization; failures never include hidden names, bodies or counts.
Receipt lookup is bound to the current original actor, parent Business and original command; it
rechecks read plus that command's current mutation authority. It is not an administrator read-all API.
Revoked authority denies lookup/replay without erasing the committed receipt or implying write failure.
Binding and proposal/confirmation use their original separate grants; management does not bind a Draft.
Runtime trusted readers have a separate internal read seam, not an employee management/read requirement.

## Concurrency, unknown results and durability

Idempotency identity is `(actor_id, business_id, idempotency_key)` across all management operations.
It binds operation, target and the entire normalized closed request, including expected_etag and
definition/confirmation. Same key with any changed bound value returns idempotency conflict.
First authorize the current request, then find the actor-bound receipt, then check etag/state for a
new command. A valid same-key replay returns the identical stored receipt and original success status,
even when the head has since advanced; it creates no version, head update, audit or Outbox duplicate.
New concurrent commands serialize with the same security transaction and compare the stored etag.
The winning mutation, receipt, immutable definition/dependencies, audit and Outbox commit atomically;
a losing precondition or failed transaction leaves none of those mutation effects partially committed.
Audit records fixed actor/Business/policy/version/etag, current authority version and trace/command.
No provider or engine request occurs in these management transactions.

If transport/commit outcome is unknown, retain the exact request/key and block further writes for that
pending operation. Read its receipt and current head/exact version; never automatically issue another
POST, change key, infer failure from a timeout, or infer ownership of a result from a matching name.
A missing receipt is not proof of failure while the original request may still commit. If current
rights prevent readback, remain unresolved for authorized handling, without broadening permissions.
Domain etag is independent of HTTP caching: no stale browser cache can authorize mutation or binding.
Server failures do not return an applied receipt unless the mutation is durably committed.

## Errors, compatibility and required evidence

Error body is the closed object `{detail: {code: string, message: string}}`; message is a safe static
description, never raw input, policy JSON, roles or database exceptions. Codes below are finite for
this API; they do not change existing endpoint errors. No success-shaped fallback on unsupported routes.

| Status | Code | Meaning |
| --- | --- | --- |
| 401 | authentication_required | No usable verified authentication |
| 401 | account_not_provisioned | Verified token but no unique enabled human binding |
| 403 | policy_access_denied | Current identity/scope/authority/context denies; no child-existence detail |
| 404 | policy_not_found | Authorized parent but unavailable/mismatched policy/version or actor-bound receipt |
| 409 | policy_etag_conflict | New command expected_etag differs; reread, preserve edits |
| 409 | policy_idempotency_conflict | Existing actor-bound key has different bound request |
| 409 | policy_state_conflict | Already requested state; no new mutation |
| 409 | policy_dependency_unavailable | New definition/enable dependency is invalid or unavailable; no hidden detail |
| 422 | policy_request_invalid | Invalid closed DTO/path/query; includes no raw validation input |
| 503 | policy_store_unavailable | Required authority/store unavailable; result may need readback, never retry automatically |
| 503 | identity_provider_unavailable | Trusted identity provider cannot answer introspection; retry may succeed |

Storage belongs to new platform-owned platform_business_policy, with unique immutable versions and
Business/Role reference integrity. Head updates never mutate retained definitions or frozen hashes.
Migration numbers/DDL and generated OpenAPI are implementation work, not delivered by this document.
No old data backfill, role/grant rewrite, v1–v3 reinterpretation, automatic Draft upgrade or new engine.
New bindings use the current enabled version; old frozen versions retain exact reads and current
all-version disable/live-authority checks. The policy's name is never a compatibility alias.
After references exist, rollback requires compatible readers/guards; stop new writing/admission while
retaining definitions, receipts and facts. Do not restore old DB snapshots or replace refs with inline rules.

Implementation acceptance must cover every route/action/parent/actor boundary, closed DTO and exact
version; disabled/historical reads; create/revise/enable/disable state and concurrent etags; key reuse,
unknown readback and revoked readback; role dependency revocation; real owned PG constraints, atomic
audit/Outbox, restart/hash retention and no new known-baseline failures. P3 adds runtime/revocation
effects and the full CR procurement path; P4 adds page interaction evidence. No such implementation
or real integration acceptance is claimed by P2 documentation or its objective repository gate.
