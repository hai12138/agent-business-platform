# Human profile and organization metadata UI — isolated delivery

Status: **PASS_WITH_LIMITATIONS**. Frontend implementation and synthetic browser verification
are complete in the security worktree. The integration owner owns local commits and shared
API/application assembly. No real identity, grant, contact data or production operation was used.

## Scope, baseline and sources

- Branch: `codex/security-granular-20261010`; implementation base:
  `3d506ca4ad3667669b2619e29c95bf6b4f3c80b6` (authorized-result directory pagination).
- The integration owner approved continuing the optional-profile and metadata CAS scope with
  migration 0065 after the earlier separate design proposal. This UI introduces no grant,
  bootstrap privilege, identity binding, login semantic or external identity write.
- Sources: baseline README/Domain/Access/Architecture/UI/Frozen UI/Execution/V1 DoD;
  V1-reuse-first execution plan ordinary technical-design authorization; formal O01/O06/O08/O15
  and O05/O16 implementation map; `CR-S6-HUMAN-PROFILE-001-design-20261010.md`; the owning
  `security_maintenance` API/domain/service and the existing identity/organization APIs.
- No App, generic HTTP/access/service adapter, public contract, main assembly, old migration,
  Business/Agent page, Runtime service or protected main-checkout file was edited by this slice.

## Delivered behavior

`security-metadata.ts` is a dedicated typed client with strict closed response parsing,
stable-target checks, bounded revisions, copied request fields, exact applied-field and +1
receipt checks, current-session/expiry guards, per-target in-flight locks and successful-only
access invalidation. It issues no automatic retry or reconciliation read.

The independent profile GET/PUT uses the stable Human ID. An absent profile is exactly
`profile:null, revision:0, updated_at:null`; it is not a nonexistent or disabled identity.
Name and local username are trimmed 1–128 Unicode code points; aliases remain exact and
case-sensitive. Phone is an optional leading plus followed by 7–15 ASCII digits. Email is
nullable, bounded to 254 code points and conservatively syntax-validated. Labels/email reject
ASCII controls and DEL. These attributes do not authenticate, merge or bind identities.

`RealSecurityMetadataEditors.tsx` supplies an independent profile panel/editor and organization
metadata editor. The profile panel appears only on the selected Human detail, after the basic
identity card and before membership/binding facts. It requires readable basic identity plus
the independent profile-read decision; the directory does not perform an N+1 personal-data
scan. Phone/email are masked in the detail projection. The editor also requires independent
profile update. Disabled Humans remain readable but cannot enter the editor; the backend
rechecks enabled status and current authority on PUT.

Organization and unit metadata actions are contextual to the explicitly selected records and
use their existing read/update authority. Editors GET the actual revision before editing and
PUT only `expected_revision,name,code`, plus `sort_order` for a unit. Sort order is int32.
Lifecycle and hierarchy are shown as facts and are never smuggled into these commands.

Both editors preserve base and draft on 409. Latest data is read only after an explicit click;
the comparison does not replace the draft. Adopting the latest revision as a new base requires
an explicit reviewed choice, retains the draft and clears save confirmation. No merge or
retry is automatic. A lost/malformed/expired response locks the submitted draft and permits
only current-fact reads and dismissal. Matching current facts are not presented as proof of
that request succeeding. Replaced sessions discard previous callbacks. Natural expiry during
an outstanding write clears the spinner once the request ends and leaves the modal dismissible.

The Human panel/modal and the organization metadata modal live outside their parent read
projections, so synchronous successful access invalidation cannot unmount the editor before
its checked receipt is delivered. Receipts retain stable ID and revision. Existing Human
creation/lifecycle, last-administrator handling, organization lifecycle and move UI remain
their prior commands and are covered by regression tests.

## Files owned by this delivery

- `apps/web/src/data/security-metadata.ts` and `.test.ts`
- `apps/web/src/features/RealSecurityMetadataEditors.tsx` and `.test.tsx`
- `apps/web/src/features/RealSecurityDirectories.tsx` and `.test.tsx`
- `apps/web/tests/security-metadata-fixture.tsx`
- `tools/security-metadata-browser.cjs`
- `tools/security-directory-browser.cjs` (synthetic absent-profile response for the new detail panel)
- This record.

## Verification

- Four targeted frontend files: **185 tests PASS** (115 metadata client, 15 metadata editor,
  36 directory client and 19 directory component tests).
- Full workspace frontend TypeScript check: **PASS**. Scoped ESLint and `git diff --check`: **PASS**.
- Isolated Chrome 154.0.8037.99 metadata run: **12 groups PASS**;
  `.local/security-metadata-browser/1791600347071-ff2eb00c/result.json`.
  Covers no list PII scan, masked detail, independent permissions, disabled Human read,
  absent profile revision-zero creation and single-flight, receipt survival after invalidation,
  explicit 409/latest/review, latest-read denial, committed-but-lost response readback,
  naturally expired success/failure, session replacement, exact org/unit payloads and 760×600
  modal focus/reachable controls/Escape.
- Existing directory/organization/Human browser regression: **12 groups PASS**;
  `.local/security-directory-browser/1791600438237-26cf6c01/result.json`.
- Both final runs have zero reported page errors, unexpected API requests or external origins.
  Each run launches an isolated browser context with synthetic loopback HTTP, blocks other
  origins and service workers, and uses neither an existing browser profile nor a database.
- The agent actually inspected all four metadata screenshots: masked profile detail, retained
  conflict draft versus latest, pending-verification comparison and narrow editor controls.
  Text and actions are legible; the longer conflict dialog uses vertical scrolling. This is
  agent inspection, not additional human/Figma approval.
- A first metadata harness run stopped on a strict locator that matched the identical draft
  and current-fact cells. The assertion now verifies both cells explicitly; the entire final
  run passed. No product assertion was removed or weakened.

## Limits and next ready

These browser tests use production page components and real frontend clients with synthetic
HTTP. They do not establish browser-to-PostgreSQL integration, shared production App routing,
main API assembly, deployment, real permissions or real personal-data operations. Backend
transaction/CAS/audit/migration validation and shared assembly belong to the integration owner.

The existing lifecycle/move UI still uses its old non-CAS request shape. Database-trigger
revision advancement can invalidate new metadata drafts; this frontend does not claim to add
optimistic versions to the old lifecycle/move forms. Likewise, optional profile maintenance
does not turn bodyless Human creation into an atomic full O06 profile/department/role workflow.
O16 import/source-authority mapping, membership maintenance and role/binding commands remain
separate from this editor.

Next ready: integration owner reviews explicit staged paths, fixes the frontend checkpoint
commit(s), mounts the separately owned backend module and applies the previously coordinated
application routes, then verifies the combined stack with isolated synthetic database data.
No automatic real security operation or permission grant is authorized by this record.
