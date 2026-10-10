# Security directories — authorized-sequence pagination correction

Status: **PASS_WITH_LIMITATIONS** (dedicated modules; shared production assembly pending). This record replaces the pagination privacy claims attached to
`a617a027d168fa397abc2addb071e76bc255c698` and the corresponding UI in `277bb3a`.
The prior role editing checkpoint is unaffected. Baseline for this correction is
`277bb3ae33996d31484e135954c725676b57277d`, branch `codex/security-granular-20261010`.

## Confirmed problem and authority

Independent review found a P2: with three source rows and only the last one authorized,
limit-one source pages reveal two rejected rows through empty pages and continuation.
Removing totals or making the source cursor opaque does not hide this information.
The Human and main coordinator explicitly required correction before release, keeping
the original privacy rule. Ordinary interface design authority in the V1 reuse-first
plan applies; no permission grant or real security write is authorized.

Sources remain AGENTS, canonical README, Domain/Architecture/Access/UI/V1 DoD/Execution
baselines, access-control v1, CR-S6-UI-READ-001 and the two superseded task records.
The main coordinator owns shared middleware/application/contracts. This task owns only
the dedicated directory service/repository/tests/UI and this correction record.

## Replacement semantics

The four closed `{items,next_offset}` GETs retain their row DTOs and strict query bounds.
`offset` now indexes the current **authorized UUID sequence**, never the source table.
`next_offset=offset+limit` is returned only after finding one additional authorized row.
A complete final page, including one exactly `limit` long, returns null. Empty authorized
results always have null continuation. Non-null continuation requires a full visible page.
The offset-10000 horizon is still bounded and explicitly incomplete if another authorized
record exists; it says nothing about rejected source records. No source counts or offsets
are exposed. Changes to the authorized set between requests can still shift offset pages;
this interface does not promise a retained multi-request snapshot.

## Finite authoritative fact classes

This optimization is limited to the existing `PostgresPrincipalDirectory`, existing
`AuthorizationService` and existing Casbin adapter, for the four exact read types. Custom
directories/engines, new fact fields or scope variants fail closed. No policy-matching
predicate is rewritten in SQL or Python here.

The exception set E is a safe superset of every current policy's resource IDs, including
ALLOW/DENY and before any role/domain/environment filtering, plus all subject membership
organization, unit and ancestor IDs, regardless of active state or effective date.

| Directory | Why all real rows outside E share the same read decision |
| --- | --- |
| Providers | Only resource ID varies; owner and organization facts are absent. |
| One Human's bindings | Owner is the same typed Human; only binding ID varies. |
| Organizations | Organization ID equals resource ID; no E-external ID is in a subject membership. Unit/owner facts are absent. |
| One organization's root units | Organization is fixed; parent is null and ancestor path is exactly the unit itself. E includes every membership unit ID. |

Disabled organization/root history remains equivalent for these administrative reads
under the existing invariant checks. Unknown-scope facts (including a matching ALLOW
with missing required facts) are evaluated by the original authorization service, never
treated as a nonmatching policy. An unavailable engine invalidates the whole page.

The repository selects real IDs in E and at most one real representative outside E,
within the exact parent/root boundary. Missing representatives mean that remainder is
empty; synthetic IDs are never authorized as proxies. Each real candidate uses existing
`AccessApplication.decide`. The resulting projection is either an allowed-ID set or a
default-allowed set excluding denied exception IDs. SQL applies that projection before
`ORDER BY id / LIMIT / OFFSET`. The returned page and its extra lookahead row all undergo
current per-row authorization and exact fact/parent checks. Any disagreement fails the
whole request; filtering a returned page again would recreate the disclosure.

## Transaction, clock and cost boundaries

The existing authentication transaction and security latch cover parent gates, principal
and policy reads, candidates, SQL page, and final verification. No projection is cached
across requests. The complete policy snapshot and principal facts are checked again before
return. All source/role/member mutations retain their existing latch and transaction rules.

The latch does not freeze time. The service records a trusted server UTC interval beginning
before the parent gate and ending after the final lookahead check. Decision timestamps
must lie inside that interval. A backwards/invalid clock or any membership effective_from
or effective_to boundary in `(start,end]` rejects the whole result. This also catches newly
allowed rows excluded by the earlier SQL projection. There is no source-budget retry or
sparse partial response. The next request evaluates current time again.

The exception set is capped at 10000 current policy/fact IDs. A complexity failure depends
on that policy/principal input, not on source-row counts. Authorization calls are bounded
by `O(|E| + limit)`, not a claimed constant total cost. The SQL result size is bounded by
E+one representative and limit+one lookahead, with authorized offset at most 10000.
Database physical work depends on indexes, planner and workload; actual plans and load
evidence must be reported. This is not a constant-time confidentiality claim.

## Validation and handoff

The corrected dedicated modules passed 117 service/HTTP tests (59 + 58), 13 real
PostgreSQL tests plus 6 DSN safety checks, 53 targeted frontend tests and the complete
118-file / 1473-test frontend suite excluding the separate profile batch. Directory
Python modules passed Ruff and strict mypy (7 files); the two service/HTTP test files
and PostgreSQL repository/test also passed their respective checks. Frontend typecheck
and scoped lint passed. The isolated Chrome suite passed all 12 groups; its five source
hashes were rechecked after executor recovery and matched the frozen source, so that
browser run was not needlessly repeated. Screenshots were inspected by automation;
this does not constitute Human visual approval or production API assembly verification.

Tests cover all four resources under default-allow/default-deny with denied records
inserted before/between/after visible records, unknown/missing facts, complete exception
supersets, exact membership start/end boundaries, parent decision clock bounds, future
ALLOW excluded during planning, lookahead inconsistency, snapshot drift, rollback,
custom-engine/directory rejection, the 10000-ID policy-complexity bound, closed queries,
DTO validation and the authorized offset horizon. Two independent reviewers checked
the final projection/service logic; no confirmed P0/P1/P2 remains in that reviewed scope.

Real PostgreSQL used an isolated synthetic database, never the shared acceptance or
manual environment. Its same-connection and concurrent revocation tests passed. Full
response-column EXPLAIN ANALYZE used 20000 target-Human bindings plus 20000 other-Human
bindings, and 20000 child units plus 501 roots. Temporary candidate indexes were tested:
`identity_bindings(platform_user_id,id)` and
`organization_units(organization_id,id) WHERE parent_id IS NULL`. Binding pagination
changed from a primary-key scan with 20000 cross-parent filtered rows (3.263 ms observed)
to the parent/ID index without cross-parent filtering (0.668 ms). Root pagination changed
from Bitmap+Sort (1.907 ms) to the partial index (0.148 ms). These are synthetic observed
plans, not a constant physical-work bound or a timing-channel confidentiality claim.
The index up/down SQL is a separate integration proposal; no shared migration number
was taken and reserved profile migration 0065 was not repurposed.

The contract patch now specifies authorized offsets and limit+one continuation, the
finite-class restriction, whole-request time/snapshot rejection and honest cost bounds.
Both contract and application/middleware patches apply-check against this worktree's
unchanged shared preimages. The main coordinator must integrate them with its other
changes and run real production-composition four-GET/no-store/privacy regression before
claiming final product acceptance. The old directory commits must not be released alone.

The profile/metadata revision feature and reserved migration 0065 remain a separate
uncommitted batch. No shared file, protected path, real identity/grant, production data,
existing browser profile, shared database, push or PR is part of this correction.

Main integration follow-up: the full repaired sequence is integrated before enabling its
production routes. Main's dedicated `test_security_directory_composition.py` now builds
`create_production_app` with real isolated PostgreSQL and synthetic IdP, rather than the
directory shim. Four reads/private errors/root scope/current revoke and denied-row page
invariance pass. Added direct E-superset and same-version policy-content drift tests close
the independent review's evidence gaps. Together 122 directory tests pass; joint Web
124 files / 1616 tests, TypeScript/full lint/build and Python static checks pass. The
shared response wrapper combines credential, processing and directory privacy without
expanding credential body limits or redaction. Invalid parent selectors retain the existing
safe 403; invalid paging query is 422. Browser evidence and actual PG/factory evidence
remain distinct. No index migration, profile grant or real security mutation is included.
