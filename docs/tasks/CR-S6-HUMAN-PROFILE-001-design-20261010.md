# Human profile and organization command revisions — separate design proposal

**Implementation follow-up:** the later Human/coordinator authorization and the narrowed
profile/Organization/Unit metadata revision implementation are recorded in
`S6-security-metadata-revisions-20261010.md`. The proposal below is preserved as its
historical design basis; it is not a grant or a claim that legacy lifecycle APIs gained CAS.

Historical proposal status: **PROPOSED / NOT IMPLEMENTED**. This record is not a grant or a database change.
The integration owner requested a precise follow-up proposal, explicitly excluding profile
fields and CRUD revision changes from the current directory/role delivery.

## Existing evidence and exact gap

O01/O06/O08 and `UserProfileEditor` show name, username, phone, email, department and role
choices in the historical preview. Current `PlatformUser`, `PlatformUserResponse` and the
platform identity table retain only stable ID, Human kind, lifecycle and timestamps.
`saveUserProfile` explicitly rejects API mode; its name-based department matching and
preview role flags cannot become production authority.

Current public POST `/v1/platform-users` creates only a stable Human identity; PATCH
`/v1/platform-users/{id}` changes its enabled/disabled lifecycle. Both retain existing
authorization, last-administrator protection, history and Outbox. Neither writes profile
attributes. Existing Organization/Unit lifecycle and move commands also have no revision
precondition. The security transaction latch serializes current authorization and effects;
it does not turn these DTOs into optimistic draft-version contracts.

P0 sources: Domain/Access/Frozen UI/Architecture/Execution baselines, ADR 0003 and V1 DoD.
P1 sources: O01/O06/O08 and O05/O16 in the formal implementation map. P2 sources:
the identity/organization APIs and access-control v1. P3/P4 preview code does not settle
field source, uniqueness, privacy or import conflict policy.

## Proposed P1 — platform-owned Human profile, independently authorized

Recommend a separate optional profile, leaving the stable Human DTO and all existing
identities unchanged. Profile data never authenticates, resolves, binds or merges a user.

Proposed routes:

- `GET /v1/platform-users/{user_id}/profile`: resolve the typed Human first; require current
  `platform_user/read` plus independently granted `platform_user_profile/read` targeting
  that same stable Human. Return a closed `{platform_user_id, revision, profile, updated_at}`.
  An absent profile is explicit `profile:null`, `revision:0`, `updated_at:null`.
- `PUT` on that path: closed `{expected_revision, profile}`. Require the same Human parent
  and independently granted `platform_user_profile/update`. Increment the exact profile
  revision atomically and return its stored receipt. No role, membership, lifecycle,
  identity-provider claim or binding field is accepted in this command.

Proposed closed profile fields for explicit owner review:

| Field | Proposed storage and validation | Authority boundary |
| --- | --- | --- |
| `name` | Required trimmed text, 1–128 characters | Display attribute, never subject ID |
| `username` | Required trimmed local alias, 1–128 characters; exact-value uniqueness among Human profiles | Not an IdP username or login identifier; no external account write |
| `phone` | Required contact string; optional leading `+` and 7–15 digits | No phone-based matching, login, recovery or identity merge |
| `email` | Optional contact string, null when absent, maximum 254 characters and bounded syntax validation | No ownership/verification claim or email-based merge |

The exact username case-sensitivity/normalization policy and international phone validation
must be accepted with this proposal; there is no implicit migration from preview fixtures.
Department is read from authoritative membership IDs and separately managed. Roles remain
separate additive assignment commands with independent permissions and per-item receipts.

Additive persistence would be a platform-owned profile table keyed by existing Human ID,
with revision, bounded fields, actor and timestamps; a separate immutable revision history
or equivalent existing journal evidence records changes. Allocate a migration number only
after the integration owner checks the then-current migration sequence. Do not edit old
migrations or import preview/real contact data. Existing users require no backfill.

Two new catalog actions are a deliberate proposed authority change. Recommendation: add
`platform_user_profile/read` and `platform_user_profile/update` without changing
ADMIN_ACTIONS, bootstrap or existing grants. Alternative: reuse `platform_user/read/update`,
but that would silently expose new personal attributes to old basic-identity readers and
requires an explicit decision. No action or grant is added by this record.

Profile-list display requires its own authorized projection: masked phone/email and no
unfiltered counts, search or alias uniqueness leaks to callers lacking profile authority.
Do not join private profiles into the currently minimal User DTO. Audit/Outbox should retain
stable target, actor, revision, changed field names and correlation, not raw phone/email or
external claims. Import/source-authority conflicts remain outside this single-profile PUT.

## Proposed P2 — versioned organization maintenance, separately selectable

Before claiming optimistic conflict handling for Organization/Unit/user lifecycle, define
an additive revision on the owning mutable entity and a compatible versioned command.
Recommend new v2 command DTOs rather than making v1 callers suddenly require a new field:
`expected_revision` plus the existing lifecycle/parent fields, returning the new revision.
For Unit moves, retain current source and destination authorization, same-Organization and
cycle checks inside the security transaction. No stale `updated_at` comparison is presented
as CAS. Metadata name/code editing and membership revoke/primary changes need their own
exact command contracts and are not inferred from directory reads.

## Acceptance, compatibility and rollback

Before implementation, record accepted field semantics, privacy/actions and migration owner.
Test typed Human/Service separation, missing/disabled parent, scoped ALLOW and DENY,
uninitialized versus existing profiles, duplicate alias, invalid fields, stale revisions,
concurrent edits, atomic audit/Outbox, session changes and data-mask enforcement. Existing
last-administrator lifecycle tests remain mandatory; profile edits cannot affect grants.
Use only synthetic contact data in an isolated named database and new browser profile.

Web acceptance must demonstrate retained conflicting drafts, accurate stored receipt,
partial read/denied states and response-loss readback without blind repeated writes.
Real profile/account changes require separate explicit Human authorization.

Rollout keeps old DTOs and identities valid and exposes the new editor only after its
contract is installed. Operational rollback withdraws new routing/UI while retaining
profile/history rows, audit and old identity/organization behavior; no destructive down,
provider edit, automatic role assignment, profile deletion or old-volume operation.

Next ready: integration owner resolves P1 field/privacy choices and P2 compatibility scope.
Until then, the implemented user page honestly offers stable-ID reads and existing
create/lifecycle commands only. The current security delivery does not claim complete
profile editing, a complete organization import workflow or V1 acceptance.
