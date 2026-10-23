# UI and Figma Baseline

Approved [CR-DEMO-17-ANALYST-QUESTIONS-001](../tasks/CR-DEMO-17-ANALYST-QUESTIONS-001.md)
permits an inline question card in B02's existing conversation column: provider suggestions,
editable custom answer, previous/next, answer summary/revision and one explicit set submission.
Preserve the three-column composition, ordinary composer, ownership and original submission locks.
No answer is preselected; navigation never calls the model. Same-Human renewal retains local answers,
identity changes clear them, and accepted old sets cannot be submitted again. Answering never confirms
a Business Proposal. No route/menu/Figma-file change. Exact compatibility and input boundaries are
in `contracts/business-analyst-questions.v1.md`; approval is not implementation or visual evidence.

Approved [CR-DEMO-15-SILENT-RENEWAL-001](../tasks/CR-DEMO-15-SILENT-RENEWAL-001.md) keeps the current
page, ordinary inputs, focus/selection and open forms during verified same-Human credential renewal.
Natural expiry without usable renewal shows a bounded in-page Alert/Button notice instead of automatic
navigation. Ordinary unsubmitted input remains available for explicit handling; protected operations
stop and secret fields clear. Explicit logout, account/subject replacement and cross-tab logout still
clear old content. Reauthentication navigation requires Human action after the unsaved-input notice;
there is no cross-document draft persistence. No new route, menu, Business action or Figma-file change.
Approval is not implementation or visual evidence.

Approved [CR-DEMO-14-ACCOUNT-LABEL-001](../tasks/CR-DEMO-14-ACCOUNT-LABEL-001.md) replaces UUID-only
Human labels with the authorized login username in existing user, role and runtime surfaces.
Retain stable IDs as secondary information and every route, selection value and command key;
unavailable labels remain honest, Service identities stay distinct, eligible sets never expand.
No profile/contact read, new page, navigation, CTA or Figma-file change is authorized. Session
changes clear pending/displayed labels. This is approved scope, not implementation or visual evidence.

The approved owner-only saved-Key exception displays the complete current Key when its
configuration editor opens. The read-only display and blank replacement input are separate;
closing the editor clears browser display state without deleting the encrypted server Key.
Current-session, model, revision, generation and dirty-input guards apply. The exception
adds no route or navigation. See `contracts/model-key-reveal.v1.md`.

Approved CR-S6-MODEL-FORM-002 replaces the separate model credential/probe panel with
the existing create/edit form: optional password, save, visible bounded test conditions,
and one explicit test button. Default technical call settings are created automatically
and editable under a collapsed advanced section. No route/sidebar/Figma-file change.
Current exact eligibility and actual Key storage mode/lifetime must remain visible.
CR-S6-MODEL-PERSISTENT-KEY-003 permits a same-form test action that first saves dirty/new
configuration and reads conditions, then requires a distinct explicit click after showing
target and fee. Missing conditions remain actionable with readable blockers. Encrypted
storage has no default expiry; legacy temporary mode stays labeled. Explicit confirmed
Key revocation/deletion remains in the same form, with backup-retention disclosure.

## Formal source

- Figma file key: `P3nNWP4bZcvk4AezStR52E`.
- Formal product scope: groups 10–85, **36 formal page groups / 169 formal product boards**.
- Formal boards are the visual, layout and page-structure source of truth after P0 baseline/ADRs.
- Supporting H01–H18 rules and shared component variants apply where the formal board references
  them. Snapshot/archive pages are not implementation sources.
- A board may be a dialog or state within a route. Board count is not route count.

The maintained implementation evidence is:

- `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`
- `docs/frontend/FIGMA_ROUTE_COVERAGE.md`
- `docs/frontend/F9-CONFORMANCE-AUDIT.md`
- `docs/frontend/F9-FINAL-ACCEPTANCE.md`
- `docs/frontend/FROZEN-UI-RULES.md`

## Authority and drift handling

Use the repository Source-of-Truth order from `docs/baseline/README.md`. Figma does not override a
frozen product/domain invariant. Contracts do not authorize invented UI. Current code and fixtures
do not redefine either.

When a formal board materially conflicts with P0, stop and create a `CONFLICT REPORT`. Do not
silently choose a source or modify Figma. The approved D01 exception is already resolved: replace
undefined Business percentage bars with actual fact/readiness states while preserving the formal
surrounding layout.

CR-S4-002 A1+A2 (approved 2026-09-23) permits a compact governed-configuration section in existing
I02/I04/I07 dialogs: explicit reviewed REST addresses/endpoint/method, PostgreSQL username and exact
relation/column allowlist, and existing callback Service Identity/signing-credential references.
Reuse the existing layout/components and Save/Cancel actions; no page/navigation/Figma-file change.
Fixed platform callback/protocol values remain read-only. No raw secret, inferred admission, grant,
automatic Review/Test/Publish or Business Binding. Operator network permits remain server-owned.
Exact scope, partial-receipt, test and rollback rules: `docs/tasks/CR-S4-002-integration-configuration-ui.md`.

## Navigation and actions

- Every visible primary CTA, tab, menu item and submenu maps to a formal board/spec or an approved
  P0 rule.
- Do not add a CTA, menu, route or Business entry because it seems useful or because a generic CRUD
  pattern exists elsewhere.
- Resource inspection boards may remain contextual; they do not automatically become global
  sidebar sections.
- State variants, dialogs and pattern sheets do not automatically become routes.
- Unknown routes and unknown detail tabs fail explicitly; a catch-all record editor is not formal
  coverage.

## Product surfaces

### Administration

One generic Business Operations Center covers dashboard, Business modeling, Agent assembly,
resources, test/evaluation, release/runtime, organization/security and system policy. Dynamic
Businesses use schemas and projections rather than generated per-Business applications.

### User side

Agent Portal, Conversation, Global My Work and Agent-scoped My Work share Business Instance and
Runtime Task facts. Web and H5 implement the same Interaction Schema and Conversation semantics;
H5 uses its formal mobile composition rather than a scaled desktop administration page.

WeCom and Feishu are adapters to the same channel-neutral interaction contract. A channel cannot
widen permission, bypass confirmation or invent actions.

## Visual and interaction rules

- Preserve formal per-board information architecture and hierarchy before polishing local detail.
- Reference viewports 1586×992, 1448×1086 and H5 430×932 are composition targets, not whole-page
  scale factors.
- Reference shell dimensions are a 194px global sidebar, 56px top bar and 20px content margins
  where specified by the formal boards; detail navigation uses formal top tabs.
- Brand color `#0066CC` is the approved product override. Other tokens follow verified Figma values
  unless accessibility requires a recorded narrow adjustment.
- Loading, empty, error, disabled, read-only, denied, stale revision, pending verification and
  terminal states remain distinct.
- H5 primary touch controls target 44px. Do not invent a mobile bottom bar from desktop navigation.
- Dialogs contain focus, avoid dangerous initial focus, apply risk-appropriate Escape behavior and
  restore focus to the trigger.
- Reduced-motion behavior is preserved. Figma motion is inspected before implementation; no new
  animation dependency is inferred.
- Browser screenshots plus keyboard/interaction checks are required for visual acceptance. Source
  inspection alone is not evidence of implemented conformance.

## Current acceptance boundary

F9 completed the authorized frontend Mock/Hybrid correction at commit `7f119af` with
`PASS_WITH_LIMITATIONS`: all 36 groups / 169 boards are mapped, 17 required representative surfaces
are `PASS_WITH_MINOR_DIFFERENCE`, and no known HIGH/MEDIUM residual remains. This does not claim 169
pixel-identical screens, production authorization, real external integration or completed Backend
contracts.

F9 anti-drift tests and the detailed board map remain supporting evidence. P0 consolidates their
rules; it does not change frontend behavior or Figma.

## Approved K01 resource binding — 2026-10-23

[CR-BC-B04 first batch](../tasks/CR-BC-B04-modeling-resource-catalog-20261015.md) permits a bounded
existing-resource chooser in B03 Designer's dependency area for confirmed Model/Egress requirements.
Show current binding ID/revision and authorized candidates; search, unselected radio choices and an
explicit confirm use existing resource/binding routes. No creation, default choice or automatic binding.
Preserve layout, routes, navigation and other resource flows. Current authority/revision, denied/empty/
stale states, unknown-write locks and identity/Business late-response isolation remain; same-Human
renewal preserves local selection. This is an approved UI exception, not Figma edit or visual acceptance.
