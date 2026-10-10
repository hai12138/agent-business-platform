# Human profiles and versioned organization metadata

Status: **PASS_WITH_LIMITATIONS**. Independent batch following directory privacy correction
`3d506ca4ad3667669b2619e29c95bf6b4f3c80b6`, branch
`codex/security-granular-20261010`; original verified repository baseline
`6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`.

## Authority, sources and ownership

The Human delegated completion of organization/security features, then specifically
accepted ordinary interface design under the V1 reuse-first plan (lines 30–36). The main
integration owner accepted the separate profile/Organization/Unit metadata GET/PUT with
expected_revision, reserved new migration 0065, and required independent profile actions
without automatic grants. The Human explicitly resumed this batch after the directory
privacy correction. This is code and isolated synthetic-test authority, not authorization
to edit real identities, profiles, security configuration, grants or production data.

Sources: AGENTS; baseline README and its priority order; PRODUCT/DOMAIN/ARCHITECTURE/
ACCESS_CONTROL/UI/FROZEN_UI/V1_DOD/EXECUTION baselines; ADR 0003; O01/O06/O08 and O05/O16
formal UI mapping; public identity/organization/access contracts; and
`CR-S6-HUMAN-PROFILE-001-design-20261010.md`. The proposal's required phone choice is
applied only to an explicitly created optional profile, consistent with the profile
editor scope; no existing profile-less Human is blocked or backfilled. Ordinary design
choices resolve exact case-sensitive alias uniqueness and bounded ASCII phone syntax.
They do not turn display/contact metadata into authentication facts.

This branch owns new security_maintenance modules, dedicated repository/tests/UI/client,
new 0065 pair and this record. Shared main, authorization/catalog/http/fact mapping,
contracts, existing repositories/services and migration runner/manifest remain integration
owner files. Their exact proposed diffs are delivered separately; no double writing.
The two directory query-index proposals remain separate and consume no migration number.

## Implemented contract decisions

Six exact GET/PUT operations cover one Human profile, one Organization metadata record
or one Unit metadata record. Every operation requires an enabled Human actor and current
resource authority. Profile read/update are independent Platform actions outside
ADMIN_ACTIONS/bootstrap/fixed local test grants. Current basic Human read is an additional
parent gate. The new profile resource's stable ID and typed owner are that persisted
Human; it has no invented organization relation or collection permission. Original scope,
explicit_resources, environment and ALLOW/DENY semantics remain authoritative.

Profile absence is `{platform_user_id,revision:0,profile:null,updated_at:null}`. A saved
profile contains only name, username, phone and nullable email. Name/alias are trimmed
1–128-character Unicode strings; controls below ASCII 32 and DEL 127 are forbidden.
Alias uniqueness is exact and case-sensitive with no identity normalization. Phone is
trimmed optional `+` plus 7–15 ASCII digits. Email is null or bounded contact syntax up to
254 characters, with the same control exclusion. There is no delivery, ownership,
verification, login, recovery, provider-account lookup or merge behavior.

Organization/Unit GETs add revision to their existing typed metadata in new endpoint
DTOs. PUT changes name/code and Unit sort_order only. Status, membership, parent, role,
external bindings and existing DTOs are unchanged. Draft revisions are explicit integers;
initial profile creation expects zero, stored metadata starts at one and all matching
updates (including no-ops) advance exactly one. Revision 1000000000 is read-only.
Legacy Organization/Unit updates increment revision through DB triggers and invalidate
older metadata drafts. Legacy lifecycle/move routes remain their original non-CAS APIs.

Clients confirm a stable target/current revision/immutable reviewed draft, send one PUT,
and accept only the verified stored receipt. A conflict retains the draft and offers an
explicit latest read. Lost/invalid responses are unknown outcomes, with GET-only recheck;
no silent retries or rebasing. Session changes fence drafts and late responses. Contact
summaries are masked. Metadata details require the exact independent authorized read.

## Persistence, audit and rollback

0065 adds an optional Human profile table, Organization/Unit revision columns and immutable
safe revision history. No profile or grant is backfilled. History stores stable aggregate,
revision, changed field names, actor and trace/transaction correlation, never profile
contact values. Profile Outbox contains only Human ID, revision and changed fields;
existing Organization/Unit Outbox remains the sole existing producer for those types.
New writes share the authenticated connection and security latch; history/Outbox failure
must roll back the mutation. Existing last-administrator rules remain separate and intact.

The operational rollback is withdrawal of the new routes/UI while retaining accepted
facts/history. Destructive down is guarded for empty isolated installations only. Review
identified that a plain existence check could miss an uncommitted source write before
DROP waited for it. The correction uses source/history ACCESS EXCLUSIVE NOWAIT table locks before checks
through the entire downgrade transaction. An active writer produces migration-busy 55P03
without a waiting lock cycle; retained facts reject subsequent downgrade with 23514.
No database migration is performed by API startup.

## Validation and final boundary

Verified:

- A fresh temporary source copy applied the exact catalog/facts and main/middleware
  patches before running tests; no catalog, route or header shim was installed. Authority
  25 + service 53 + real main factory/HTTP 77 = 155 tests passed. With existing authority,
  access HTTP, mounted-route, credential-ingress and fixed-grant-plan regressions, 254
  passed and 35 PostgreSQL tests were explicitly skipped in that no-DB run. Those skips
  do not count as database evidence. Three test files passed Ruff/format and strict mypy.
- A real PostgreSQL deferred last-administrator rejection exposed a pre-existing shared
  connection leak: the installed driver's __exit__ could fail at commit before close.
  The separate minimal connection patch adds an owning contextlib.closing around that
  unchanged driver transaction; borrowed lifetimes, latch, ContextVar and P1002 mapping
  remain unchanged. Seventeen new tests execute the actual installed driver __exit__
  over synthetic I/O. Without the patch, three deferred-commit regressions fail with zero
  closes; with all three source patches applied, maintenance tests total 172 passed and
  the combined existing regression set totals 271 passed / 35 explicit PG skips. Four
  dedicated test files pass Ruff/format and strict mypy. Real-PG cleanup is checked below.
- Seven new Python service/repository modules passed Ruff and strict mypy.
- Final isolated PostgreSQL run: **20 passed in 43.70s** (14 real PostgreSQL cases
  and 6 DSN safety cases), with no skips or teardown errors. A fresh source copy applied
  the actual connection cleanup patch; the same Python process verified that imported
  module's path and code before invoking pytest with its pythonpath explicitly set to
  the copy. This avoids the repository pytest configuration selecting the original
  shared module. An earlier run without that override leaked a deferred-commit
  connection at teardown and is not counted as a passing run.
- Database evidence covers existing-data upgrade without profile backfill, empty
  up/down/up and reapply, exact alias uniqueness and validation, disabled Human writes,
  safe history/Outbox, concurrent profile creation/update and Organization/Unit CAS,
  old lifecycle/move/no-op revision advancement, history and last-administrator rollback,
  immutable history, old Outbox migration replay, restrictive unknown-dependency down,
  concurrent writer versus NOWAIT down, old HTTP DTOs and sole-admin 409, actual backup
  and restore into a second isolated database, and legacy writers invalidating CAS.
  Final task sessions and temporary case databases both numbered zero. Both owned
  database containers were stopped and retained. Shared acceptance and manual databases
  were untouched. The two dedicated persistence/test files passed Ruff/format/mypy.
- The precise migration registration patch was applied to a fresh tracked-source copy
  containing the tested 0065 pair. All 14 initialization/manifest tests passed. It adds
  only 0065 to this branch's migration sequence, retains the deliberate 0060 exclusion
  and introduces no startup migration or grants. The main owner will merge subsequent
  migration allocations serially.
- Full frontend: 120 files / 1605 tests, TypeScript and production build passed. The build
  retained the existing large-chunk warning; no dependency or shared chunking change was
  made. Dedicated client/components: 185 tests passed. The metadata and directory Chrome
  suites each passed 12 groups using synthetic HTTP data with zero page errors/unexpected
  requests/external requests. Four metadata screenshots were inspected, including the
  760x600 dialog. Browser evidence and source hashes are indexed by the UI task record.
- Independent read reviews checked the six Human gates, profile catalog isolation,
  scoped permissions, CAS predicates, revision triggers, safe history/Outbox and final
  NOWAIT downgrade logic; no remaining confirmed P0/P1/P2 was found in that static scope.

The shared main/HTTP/catalog/facts/connection/manifest/contract changes are delivered
as exact patches, not edited here. The connection cleanup patch is a required dependency
for the passing deferred-commit cleanup evidence. Its preimage Git blob is
`d902d7fc58328e5ac6286df5e00cb8e4f4a3ec57`, and its SHA256 is
`57c85e9d1e50ed2b426bfa8be0e4a0465bb05c6d0c3831bb347b57cc41fb2b35`.
The tested migration SHA256 values are
`605457a5e42b6e29afcfbda1d012467339fe9872ca811f540515b0d767dfa4c9` (up) and
`14dbd56084cf4dc949b0ddb58c05c796cb1b98d9874b740823a139d380d5306a` (down).
The production-factory HTTP evidence above uses a synthetic persistence boundary and
is not a live browser-to-PostgreSQL end-to-end run.

No real external identity, account, permission, secret, paid call or shared database is
part of validation. Automated synthetic browser checks are not Human visual approval.
Final shared production assembly remains the integration owner's gate. Do not infer V1
completion from an independently passing metadata batch.

Next ready: cherry-pick the fixed isolated batch, review and serially merge its shared
patches, then verify the integrated production factory and browser against a separately
owned synthetic database. Retain independent profile permissions without automatic
granting. No import, membership, identity binding or other phase begins from this handoff.
