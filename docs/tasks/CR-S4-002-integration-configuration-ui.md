# CR-S4-002 — explicit governed configuration in existing Integration dialogs

## Status

APPROVED — user explicitly approved option A (A1+A2) on 2026-09-23.
The exact proposal and original conflict below are retained as decision history. Implementation
may proceed within A1+A2; alternative B is not selected. Approval is not final S4 acceptance.
Date: 2026-09-23. Active Epic: Phase 4 / S4. Pre-decision implemented checkpoint: `ef912f6`.
Approved implementation: `9772d0c`. S4 final status is **PASS_WITH_LIMITATIONS**; see
[final acceptance](S4-capability-integration-acceptance.md). Original incomplete/stop evidence
below is historical, not a rejection of the implemented runtime gates.

## Exact source conflict

S4 section 16 requires real Data Source / Integration / Enterprise Capability / Contract and
Test / Publish state integration through the existing Figma pages, without redesign. Approved
CR-S4-001 authorizes independently governed configuration and TEST execution, not invented
security defaults or a new secret-management UI.

`docs/baseline/UI_BASELINE.md` (Authority and drift handling / Visual and interaction rules)
states that contracts do not authorize invented UI and preserves formal information architecture.
`docs/baseline/EXECUTION_PROTOCOL.md` requires stopping for unresolved source conflict or a new
product decision. Existing code/fixtures cannot decide a missing configuration input.

| Formal source | Existing visible inputs | Existing real contract requirement |
| --- | --- | --- |
| I02 API import, Figma `P3nNWP4bZcvk4AezStR52E`, node `36:180`; existing ConnectionModal | Uploaded API document, source/connection information and credential reference | RestBinding needs explicitly reviewed destination addresses and exact endpoint/method/mapping; imported document is not network admission or a tested CapabilityContract |
| I04 Add database, node `52:246`, live design context rechecked | Name, type, host/port, database, credential reference, environment, discovery scope (relation examples) | `integrations/configuration.py` PgBinding lines 69–85 additionally requires database username, reviewed addresses and an explicit nonempty column allowlist; a relation name is not approval of every column |
| I07 Event callback, node `109:540`, live design context rechecked | Name, source, callback address, credential reference, event ID, instance correlation, ordering/timeout | CallbackBinding lines 134–141 additionally requires an explicit Service Identity. Existing Event contract and platform callback endpoint define accepted correlation/protocol; free-text examples cannot redefine them |

The operator-only `integrations/settings.py` controls credentials and network permits. An HTTP
Binding and its reviewed addresses do **not** grant an operator network permit. Credential references
resolve secrets only, not a hidden database username/allowlist/Service Identity profile. There is
no approved configuration-profile selection contract from which the missing inputs can be derived.

This is not an ordinary missing endpoint: typed backend APIs already support reviewed bindings,
discovery, contract governance and lifecycle. The unresolved choice is how the frozen product forms
collect or reference their mandatory safety configuration. Silently adding fields, selecting a
machine principal, assuming public addresses, or treating discovery scope as unrestricted column
approval would choose that product/security interaction without authority.

## Recommended option A — bounded extension of existing dialogs

### A1: explicit reviewed Binding fields, no new page

Permit a compact governed-configuration section inside the existing I02/I04/I07 dialogs, using
existing Field/Input/Select/Alert components and the existing Save/Cancel actions. No new route,
sidebar, generic API console, resource type, permission action or middleware.

- I02: explicit endpoint/method and reviewed IP addresses for a REST Binding where supplied;
  document import can separately retain Detected candidates without pretending a connection is ready.
- I04: explicit database username, reviewed IP addresses and exact relation/column allowlist.
  Preserve separate TEST binding and least privilege; never infer columns from table names or samples.
- I07: explicit existing Service Identity stable ID and signing-credential reference; display
  platform-owned callback/correlation protocol as read-only when the existing contract fixes it.
  Unsupported free-text protocol/ordering choices fail explicitly rather than being ignored.

Only already-defined binding/contract DTO fields may be collected. No raw secret, arbitrary SQL,
policy expression, runtime-grant creation or automatic Review/Test/Publish/Business Binding.
Exact network permits and credential material remain operator-controlled server configuration;
the form cannot provision them or claim execution readiness from a successful save.

### A2: evidence and compatibility discipline

Keep creation, reviewed Binding, discovery, Candidate Contract, Test evidence and publication distinct.
Show the actual saved IDs/revisions and partial-command receipt; never roll back facts or blindly
repeat an uncertain write. Detailed immutable contract authoring/governance continues through the
already approved typed APIs where the existing boards do not define an editor/action.

This is a narrow P0 implementation exception to the frozen form inputs, not permission to edit the
Figma file or redesign the pages. Keep default Mock/Hybrid preview and all unrelated modules intact.
Record the approved exception in the owning UI baseline and per-board mapping before implementation.

## Alternative B — keep the formal dialogs unchanged

Explicitly accept operator provisioning through the existing typed APIs as the S4 configuration
entry point. Existing pages read/run/test/edit already-configured bindings, with contextual API-mode
configuration limitations. Do not claim the frozen create-source/event forms are fully real-backed.
This requires explicit acceptance of the narrower frontend configuration scope; it is not selected
automatically and does not waive the S4 real Runtime or A/B/C integration gates.

## Impact and validation if A is approved

- Frontend Contract/Repository/Service and existing dialogs only, plus scoped tests/docs/baseline
  exception. Existing server DTOs, migrations, dependencies, authorization and network settings stay
  unchanged. No secret values in forms, persistence, logs or committed evidence.
- User-confirmed public Repository/Service and browser seams: missing/invalid fields, stable identity,
  exact Binding revision, denied/revoked operation, no automatic network admission/publication,
  interrupted/partial save and no duplicate writes. Keep all existing S1–S3 regressions unchanged.
- Real isolated PostgreSQL/HTTP/callback fixture flows, frontend lint/typecheck/test/build, Figma
  anti-drift and visual/keyboard checks. No claim of human visual approval or actual external IdP
  login from synthetic OIDC evidence.
- No data migration. Roll back the new frontend adapter/fields without deleting sources, bindings,
  candidates, invocation/test evidence or Outbox. Existing backend safety gates remain fail-closed.

## Preserved checkpoint and stopping state

CP6a `ef912f6`: real source/capability catalog, exact mapping, explicit TEST receipt; frontend
276 tests PASS, real browser 5 checks PASS; no backend-contract/migration/dependency change.
Fresh post-CP6a anti-drift: 29 PASS, `.local/frontend-f9-antidrift/2026-09-23T09-18-01-628Z-55568`.
All 32 protected paths unchanged and unstaged. No push, PR, PROD or S5.

S4 source/discovery/event frontend completion, fresh full S1–S3 regression and final acceptance
reconciliation remain pending. Existing real backend/Flowable evidence is preserved, not relabeled
as whole-Epic acceptance. The original stop is resolved by the explicit approval above.

Recorded decision: `批准 CR-S4-002 A（A1+A2）`.
