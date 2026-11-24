# Platform User account labels v1 — DEMO-14

Status: approved contract; implementation and local activation are pending.
Authority: [CR-DEMO-14-ACCOUNT-LABEL-001](../docs/tasks/CR-DEMO-14-ACCOUNT-LABEL-001.md), option A.
This independent read projection displays a trusted login username. It never resolves identity,
grants authority, changes a profile or replaces a durable Platform User ID.

## Request and closed response

`GET /v1/platform-user-account-labels?user_id=<UUID>&user_id=<UUID>` accepts only repeated
`user_id` parameters, containing 1–10 distinct canonical UUID strings. Reject empty, duplicate,
malformed or excess values, unknown parameters and request bodies with bounded 422 errors.
The request supplies no actor, issuer, external subject, username, environment or role.

The 200 response is exactly `{"items":[{"platform_user_id":"<UUID>","username":null,"status":"unavailable"}]}`.
Return one item per requested ID in request order; no count, cursor or extra fields.
`status` is exactly `available`, `unavailable` or `deleted`; `unavailable` always has `username:null`.
For a logically deleted Human (`status=deleted`) the item is `{"username": <profile name or null>, "status": "deleted"}`:
`username` then carries the retained human profile name (never an IdP value, never read from the IdP), and is `null`
unless the caller also holds `read platform_user_profile` on that person. Disabled people stay `unavailable`.
Available usernames contain 1–256 Unicode scalar values, no control characters or surrounding
whitespace. Preserve spelling and case exactly; reject invalid values rather than trimming,
case-folding, normalizing or substituting another account attribute. Duplicate usernames do
not merge identities. Labels are current display observations, never an account lookup key.

## Current identity and authorization

Use the existing production verified-bearer boundary, trust configuration, current typed
resolver, authenticated transaction and security latch. The actor must be an enabled Human.
Unauthenticated callers receive safe 401; Service actors receive safe 403 `human_required`.
Self means exact equality with that authenticated Human ID. Self label access requires no
`platform_user/read` grant and grants no administration or profile access.
Every other target requires current exact `platform_user/read` with existing environment,
scope, missing-fact and explicit-deny semantics. No new Platform action or automatic grant.
Complete all target authorization checks before reading bindings or invoking the account reader.
Any denied, unknown or wrong-kind target rejects the entire batch with safe 403, without
identifying the failing target or returning partial labels. Authorization-service or storage
unavailability returns safe 503, distinct from ordinary DENY/403 and successful unavailable
projections. Do not cache permission decisions or alter the shared authorization engine behavior.

## Trusted source and unavailable states

For each authorized target, require its persisted Human to be enabled. Select enabled Human
bindings to the single configured trusted Keycloak issuer through enabled providers.
Exactly one such binding is required; zero, multiple, unbound or disabled sources are unavailable.
Re-resolve that external key using the existing typed resolver: it must uniquely resolve to
the same enabled Human, never a Service or another Human. Do not choose an arbitrary binding,
use another issuer, accept browser binding metadata or query by username/email/phone.

Use a separately configured, platform-owned account-reader port and the supported exact
single-user Keycloak interface. Its user ID and username must be strings; the ID must exactly
equal the binding subject, `enabled` must be JSON true, and `serviceAccountClientId` must be
absent or null. Reject coercion or truthiness substitutes; any mismatch makes the item unavailable.
Missing/disabled reader configuration, IdP failure/denial, invalid or oversized response and
invalid username are unavailable. No stale-success fallback, directory scan or automatic retry.
Cap the entire external-read phase, including token acquisition and body reading, at five
seconds per batch. Each attempt respects the remaining budget; unfinished items are unavailable.
Limit each upstream JSON response to 65,536 bytes. At most one token exchange per batch,
and at most one exact user lookup per authorized target per batch. Redirects, ambient proxies
and arbitrary hosts are forbidden. Pin the configured trusted issuer/destination, validate TLS and use existing approved
dependencies. Preserve the shared authentication transaction/latch; no lock-bypass redesign.

The dedicated confidential client's service account receives only the verified minimum account
read capability for the intended realm. It receives no user-write, impersonation or realm-admin
authority. Do not reuse or expand the existing introspection client, or use bootstrap credentials
for steady-state API reads. Configuration is opt-in/default-off and owner-private; never expose
credentials to the browser, repository, errors or logs. Exact pinned-version privileges must be
verified before activation; broader authority is a stop condition, not an implicit fallback.

Only username enters the platform response. Standard IdP responses may contain other personal
fields: discard them without display, persistence or logging. No platform profile read, full
claim projection, raw response logging or claim that the upstream response contains no PII.
All success/error responses use `Cache-Control: no-store` and `Pragma: no-cache`; errors expose
bounded codes only. Labels and external responses have no durable cache or Outbox record;
ordinary authorization audit retains identity-only decision evidence without usernames.

## Compatibility, client behavior and validation

Existing session/User/Profile DTOs, directory queries, permissions, grants and historical IDs
are unchanged. No database migration/backfill, Platform User or Human login-account creation,
binding mutation or private IdP SQL.
Clients request only already-needed IDs in bounded batches, discard late session responses and
clear labels on session change. No browser persistence or automatic failure-polling loop.
Display username as the Human label and retain stable ID as secondary information and as every
route, option value, command, association and audit key. Unavailable shows an honest label plus
short ID; it never hides an eligible person or adds candidates. Service labels stay separately typed.

Acceptance covers self/other/Service/deny, disabled actor/target/provider/binding, ambiguous and
cross-kind bindings, exact IdP IDs, username preservation, response closure, total deadlines,
missing configuration, no profile reads, session races, unchanged command IDs and rollback.
Disable the reader or revert to compatible prior UI/API artifacts to roll back; preserve all
identity, permission, profile and history facts. Real activation and visual evidence are separate.
