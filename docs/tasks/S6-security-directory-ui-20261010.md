# S6 — Security directory UI and existing Human/organization commands

**Pagination correction:** the original source-window behavior recorded below is
superseded by `S6-security-directory-authorized-pagination-20261010.md`. Its sparse
continuation exposed rejected-row positions. Corrected pages operate on the authorized
sequence and reject partial pages that claim continuation; do not release the old design.

Status: **PASS_WITH_LIMITATIONS** — dedicated UI/client slice; production composition,
shared routing and final checkpoint are owned by the integration coordinator.

## Authority, baseline and ownership

Entry baseline: `6ec23b3fc7ab6891a8c041ae9b1ddcf8e7b23470`.
Task branch: `codex/security-granular-20261010`, independent security worktree.
The coordinator owns commits; this delegated slice does not stage or commit sibling files.

Sources: `AGENTS.md`, canonical baseline README, CONTEXT and historical PROJECT_STATUS;
Product, Architecture, UI, Frozen UI, Access Control, V1 DoD and Execution baselines;
ADR0003/0004; S1 identity/organization records; `V1-reuse-first-execution-plan.md`
ordinary-design authority; CR-S6-UI-READ-001; S6 role/environment record; O01/O05/O11/O17
and user-edit mappings; existing identity/organization public DTOs and authorization routes.
Source priority remains P0 > P1 > P2 > P3 > P4 > P5.

The main coordinator explicitly selected the four bounded directory GETs under the
recorded ordinary-design authorization. A later explicit coordination instruction also
selected the existing bodyless `POST /v1/platform-users` and status-only
`PATCH /v1/platform-users/{id}`. This authorizes implementation and synthetic testing,
not changes to real security data, identity bindings, permissions or account configuration.

Owned files:

- `apps/web/src/data/security-directory.ts` and its test.
- `apps/web/src/features/RealSecurityDirectories.tsx`, its test and scoped CSS.
- `apps/web/tests/security-directory-fixture.tsx`.
- `tools/security-directory-browser.cjs` and this task record.

Existing dirty/untracked backend directory work, role editor work, dependency symlinks
and all main-worktree protection sets remain outside this slice. No shared App, HTTP,
access, service, contract, migration, backend or runtime file was edited here.

## Implemented behavior

The typed client checks closed page/row DTOs, stable IDs, exact Human/organization parent,
typed lifecycle, duplicate IDs and timestamp shape. Four GET pages keep the server source
window semantics: empty authorized rows plus a non-null cursor is still incomplete;
`next_offset > 10000` remains visible and disables forward paging. No total or full-tree
claim is fabricated. The client never constructs a request above the allowed read horizon.

Existing security navigation and components now have production-mode directory views for
Human users, individual Human facts/memberships, providers, per-Human bindings,
organizations and readable hierarchy. Binding inspection requires explicit Human selection;
there is no eager global binding scan, provider join, guessed profile or identity write.
Missing/denied hierarchy nodes are explicitly partial. Cross-root moves offer already-read
roots and an explicit selected-target-branch read, retaining per-node filtering.

Seven existing mutation methods are available only through explicit Human confirmation:
Human creation/status, organization creation/status, unit creation/status and parent move.
Payloads contain only the existing public fields. Human creation sends no body, profile,
external binding or grant. Responses must match target ID/status/parent and creation
name/code/sort order before success is shown. The server remains authoritative for
permissions, current hierarchy, same-organization/cycle constraints and last administrator.

Successful validated responses invalidate current permission/read hints. Human detail
dialogs hold an immutable target snapshot outside the loading projection, so invalidation
does not discard a successful receipt or reopen an old editor. Synchronous locks prevent
duplicate writes. Unknown/malformed/lost responses are marked pending verification and
cannot be resubmitted from that dialog; the available action returns to directory readback.
Session replacement discards stale reads/drafts/receipts. Natural bearer expiry while a
write is pending preserves a dismissible pending-verification result after completion.

## Validation and evidence boundary

- Dedicated Vitest suites: **51 tests PASS** (client contracts and component flows).
- Nonincremental TypeScript and scoped ESLint: **PASS**.
- Coordinator final regression: **118 Web test files / 1471 tests PASS**, full Web
  ESLint, nonincremental TypeScript, Vite production build and baseline validator PASS.
  The existing large-chunk warning remains. Shared route wiring is still an unapplied
  patch, so this build does not claim production page composition coverage.
- A separate reviewer rechecked the final client, dialogs and tests, finding no
  confirmed P0–P2 issues; its independent focused run also passed all 51 tests.
- Isolated actual Chrome 154.0.8037.99: **12 groups PASS**, completed
  `2026-10-10T01:55:09Z`, production React/client modules against synthetic loopback HTTP.
  Zero unexpected requests, external origins or browser page errors.
- Browser checks include sparse page continuation, explicit read horizon, denied reads,
  parent-switch stale binding response, cross-root child move, root creation/lifecycle,
  synchronous duplicate suppression, bodyless Human create, Human status receipt after
  invalidation, last-admin/current-permission 409, natural expiry during both 200 and
  transport failure, session replacement, and 760x600 modal reachability/focus/Escape.
- Screenshots of 1448x1086 directory/branch/user views and 760x600 confirmation were
  inspected. They are synthetic component evidence, not Human visual acceptance or a
  claim that all Figma boards have passed. Existing formal shared styles are reused.
- Reproducible script emits source hashes and result JSON into ignored
  `.local/security-directory-browser/`; no generated evidence is committed.

The first sandbox browser attempt could not bind loopback. The authorized isolated rerun
passed. During visual QA, a fixture incorrectly returned another Human's binding to the
new-user route; the production parent check rejected it. The fixture was corrected to
return an empty new-user binding page and the full browser run passed again.

## Shared integration handoff

Prepared (not applied here): `.local/security-directory-ui-integration.patch`.
`git apply --check` passed against these baseline blobs:

| Shared file | Preimage blob |
| --- | --- |
| `apps/web/src/App.tsx` | `696df292e255c9f0b42daca6802c0ef3b09b4215` |
| `apps/web/src/features/RealCapabilityState.tsx` | `8280af96e9a82dafcc9312f0dfe5ef985f9bc72f` |
| `apps/web/src/features/RealCapabilityState.test.tsx` | `7b1f6b7c63a7e1b2d20e337f46446eb4306fa60a` |

The patch imports `RealSecurityDirectories`, maps the existing real-mode routes to its
`view` and optional stable `id` props, removes their obsolete unavailable-state intercepts,
and moves those route assertions into typed-route coverage. Preview routing is unchanged.
The coordinator applies the shared patch together with the separately delivered backend
composition/contract patch and records the fixed cherry-pick checkpoint.

## Limitations and stop boundary

No real security mutation, paid/model call, external IdP administration, existing browser
profile or shared acceptance database was accessed. This evidence does not prove the live
production composition or replace backend isolated authorization/transaction tests.

Existing Human/organization mutations do not have `expected_version`; no fictitious CAS
or snapshot guarantee was added. Profile fields, versioned CRUD, imports, directory sync,
global audit/export and identity binding/trust commands remain separate scope. Actual
profile/versioning design is tracked by the coordinator's separate proposal.

Only the current authorized source window and explicitly selected branches are offered as
move targets. Unread roots beyond the window and filtered nodes are not inferred. The
scope remains a bounded operational directory, not a complete organization graph claim.

No unresolved source conflict was found. Next ready: coordinator's serial routing/backend
integration, full Web regression/build, fixed local commit and authorized synthetic
composition checks. This slice stops here; no next product phase or real writes begin.
