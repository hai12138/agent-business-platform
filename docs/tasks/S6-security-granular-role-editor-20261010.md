# S6 — exact Platform Role policy editing

Status: **PASS_WITH_LIMITATIONS**. Baseline `6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`;
branch `codex/security-granular-20261010`. Work is isolated from the protected primary
checkout; no existing dirty path, archive, lock, backup or real security record is modified.

## Authority and boundary

The coordinating task explicitly assigned the remaining Organization/Security work,
prioritizing complete scoped Platform Role editing and existing organization commands.
It owns this isolated feature's files; shared App, HTTP clients, public contracts and
server composition remain with the integration owner. No push, PR, production data,
credentials, real identity binding or real permission grant is authorized here.

Sources read: AGENTS, canonical README and P0 Source-of-Truth order; CONTEXT and protected
PROJECT_STATUS; Product, Domain, Architecture, Access Control, UI, Frozen UI, Execution
and V1 DoD; ADR 0003/0004; O10/O14 mapping and ACCESS_CONTROL_INTEGRATION;
`contracts/access-control.v1.md`; the S6 role-environment repair and security-directory CR.
The remaining V1 execution plan's ordinary-design authority is applicable to the separately
recorded directory increment; this role increment uses unchanged public contracts.
No repository `.agents/skills` directory exists in the verified baseline.

## Delivered behavior

The existing Platform Role page opens an exact policy editor alongside the bounded menu
matrix. Its resource/action choices come from the current server Platform catalog. Each
rule independently retains ALLOW/DENY, environment, all six approved Data Scopes and exact
resource UUIDs. SELF uses authoritative ownership; membership is never permission.
No Business policy is authored outside a Business/version context. No synthetic menu
identifier, inferred TEST environment or catalog-wide grant is generated.

Users can add, change or explicitly remove a rule, inspect the complete before/after sets,
and confirm the exact scope before one atomic replacement. Removing a DENY is visible and
warned about in the review; untouched DENYs and rules are preserved. New rows have no
selected resource/action or environment and cannot be submitted until valid. New roles
retain no default policy or assignments.

Before PUT, the service rechecks current Human update authority, exact role/domain, full
policy snapshot/version and action catalog under the original session generation. The
submission is copied synchronously so later UI edits cannot alter it. A per-role service
lock and immediate UI lock prevent duplicate submission. The unchanged backend retains
its transaction/security latch, expected-version check, closed history, audit/Outbox and
last-administrator protection.

The response must contain an advancing version and the exact submitted semantic rules
before success is displayed. A conflict exposes the latest readable policy set and
retains the draft; a failed/unknown response never automatically retries. An explicit
discard-and-read action is required before another submission. Session replacement
isolates the editor. Refreshing the same directory role object does not silently replace
an already reviewed base or retain consent across a new base. Errors receive focus and
scroll into view even when validation was requested at the bottom of a long dialog.

The unchanged simplified matrix continues refusing narrower/mixed-environment policies;
this protects its existing behavior while the exact editor handles those policy sets.
Audit UI completeness and a user-entered reason are not fabricated: the existing policy
PUT has no reason field, and the server owns the existing audit record.

## Validation

- New service: 61 meaningful validation/HTTP tests. Adjacent access, role administration
  and role API suites: 89 tests PASS. Cases include every scope, mixed environments,
  explicit-resource uniqueness, effect/untouched-rule preservation, catalog and snapshot
  drift, revocation, Human/Service separation, session races, one PUT, uncertain writes,
  malformed receipts and 409/last-administrator rejection without claimed success.
- Full Web suite: 116 files / 1420 tests PASS at this checkpoint. TypeScript with
  incremental output disabled, full ESLint and production Vite build PASS. Existing
  large-chunk warning remains; no dependency or lock change.
- Existing backend access contract, HTTP, final-acceptance and authorization decision
  suites have no failures. PostgreSQL-dependent cases skip without a nominated isolated
  test database; this is not a new live last-administrator/concurrency acceptance claim.
- Actual isolated Mac Chrome exercises production React/service modules through synthetic
  loopback HTTP. It covers exact policy preservation, all six scopes, DENY removal review,
  validation, revocation, conflicts, session replacement, duplicate clicks and keyboard
  behavior at 760×600. The final run passes twelve groups, including repeated error focus/scroll and a
  same-ID role object refresh followed by server rule/version drift: the original base
  and draft remain intact and saving produces a conflict with zero PUT. Six screenshots
  were inspected. Evidence remains under ignored `.local/security-granular-browser/`.
- Baseline validator and diff whitespace check PASS. Generated reports/screenshots and
  dependency symlinks remain uncommitted local evidence.

## Limitations and next ready

This is production UI/client implementation with synthetic browser HTTP evidence, not real
permission mutation, Keycloak/PG end-to-end acceptance, Human visual approval or V1 PASS.
The unchanged backend's current authorization/audit/last-administrator tests are supporting
evidence only. Directory GET/organization UI and profile-version design are separate
increments. Integrate the fixed checkpoint, then run the assembled application against
the integration owner's isolated database. Stop at the assigned Organization/Security
boundary; do not start Business/Agent publication or Runtime work.
