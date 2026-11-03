# Independent Resource Center configuration

Status: **PASS_WITH_LIMITATIONS**. Branch `codex/ui-copy-cleanup-20261103`; entry `98a3e68`.

## Scope and authority

Human requests independent Resource Center menu entry, creation and modification for database
and API resources, retaining the existing Business-context entry. This explicitly authorizes the
resource submenu and existing-source editor. Reuse I01/I02/I04 structure and components. Use the
existing authenticated S4 source, immutable TEST binding and OpenAPI discovery contracts only.
No new backend contract, schema, permission, dependency, Figma edit or Business command.
Source name/kind have no update endpoint and remain read-only after registration; connection
configuration is revised under the same source/binding identity. Published consumers keep pins.

Sources: AGENTS, baseline README/Source-of-Truth order, CONTEXT, Project Status, active scrolling
record, Product/Domain/Architecture/UI/Frozen UI/Execution/DoD baselines, frontend mapping/routes,
formal Figma I01 (9:13), existing I02/I04 and capability-management.v1 contract. Explicit Human
menu/edit request is the bounded UI extension; P0 > P1 > P2 > P3 > P4 > P5 otherwise applies.

Protect the 20 existing Python/integration edits, node_modules and root untracked work. Private
before hashes and browser evidence stay outside Git. No release merge, push, PR, reset or clean.

## Plan and acceptance

- Resource Center exposes data-source and API entries on desktop/mobile, with correct selection.
- Existing add flows remain usable without a Business; API entry filters the existing catalog.
- Edit reads actual TEST bindings, selects the exact latest revision, preserves noneditable fields,
  validates before write, appends one revision and shows partial/uncertain errors without retry.
- Verify configuration/concurrency/denial behavior, full Web tests, lint/type/build, baseline/diff;
  sync only reviewed Web files into the current service, inspect desktop/narrow browser paths.
- Report actual persistence separately from synthetic transport and Human visual approval.
  Stop after scoped checkpoint and handoff. No external provider probes are needed for this UI task.

## Delivered result

- Resource Center renders its existing secondary destinations and adds an API-specific catalog
  filter. Eight formal primary destinations and the existing routes remain unchanged. Mobile
  navigation closes after selection; source deep links retain the selected resource.
- Existing database/API creation is independently reachable. Real source details now open an editor
  that reads reviewed bindings, selects a current connection when several exist, and saves a new
  immutable revision. REST edits need no repeated document upload; existing API sources without
  a connection can acquire their initial binding. Optional document discovery remains separate.
- Source identity, name and kind remain fixed. Endpoint, authentication reference, database and
  relation/column configuration are editable in TEST. Existing request/response mappings, filters
  and other noneditable binding configuration survive revision. Published consumers keep pins.
- Seven Web product files were backed up and synced to the current local service. No API restart,
  database migration/reset, permission change, external connection test or Business/Agent mutation occurred.
- The F9 observation collector now distinguishes primary links from resource submenu links. The
  exact eight-destination policy and assertions remain unchanged; this fixes its initial false
  primary-count failure after the approved submenu was exposed.

## Files

Product: `ui/navigation.ts`, `ui/AppShell.tsx`, `data/integration-api.ts`,
`data/integration-configuration.ts`, `features/IntegrationWorkspace.tsx`,
`features/IntegrationConfigurationDialogs.tsx`, `features/SourceConfigurationEditor.tsx`
(all under `apps/web/src`). Tests: configuration service/dialog tests, Workspace capture harness,
and AppShell navigation test. Validation: `tools/frontend-f9-antidrift.mjs`. Documentation: this
record and Project Status. No protected files are included in the checkpoint.

## Validation and evidence

| Check | Result |
| --- | --- |
| Full Web tests | 4,060 passed, zero failed/skipped; nine additional cases; no assertions removed/weakened |
| Web lint, TypeScript and production build | Passed; existing bundle-size advisory remains |
| Existing-source edits | PostgreSQL/REST exact source+binding identity, immutable revision, preserved mappings, no source recreation |
| Error and concurrency transport tests | Stale/disabled binding, denied write and lost response retain failure and do not retry |
| Current-service browser API | Created one explicitly named UI test source with one Detected candidate; saved initial binding, edited path to revision 2; full reload and reopened editor match |
| Current-service browser database | Created one explicitly named metadata-only UI test source; changed relation/columns to binding revision 2; full reload and reopened editor match |
| Desktop and 390px browser | Resource menu, API-only filter, return to all sources, selected-source deep link, edit prefill, scrolling/footer, no horizontal overflow passed |
| Scoped F9 DOM observation | Eight primary destinations, zero violations after primary/secondary collector correction |
| Baseline / whitespace / protected hashes | Passed; 20 prior modifications and runtime-only controls retained |

Private evidence includes before hashes, runtime file hashes/backups, complete test logs, actual
browser receipts, persisted field values, desktop/narrow screenshots and the initial failed runs.
Database fixture uses an intentionally unconfigured credential-reference UUID with no secret;
neither fixture is connected to a Business or published. No provider query or model call was made.
Current service was used throughout; no isolated environment or second business was created.

## Limits, conflicts and next ready

No unresolved contract conflict: the Human request authorizes this bounded menu/editor extension,
while existing S4 permissions and immutable bindings govern all writes. Initial test harness
failures were repaired for the new route subscription without changing their assertions.

Not run: whole-repository/backend/independent integration suites, standalone all-route F9 harness,
external database/API connectivity, PROD or a new Human visual sign-off. Backend contracts do not
support renaming/retyping a registered source; these remain read-only. The editor covers existing
TEST REST and read-only PostgreSQL bindings, not event or database insert configuration. Those
bounds are displayed by the editor rather than silently rewriting an unsupported binding.

Ready: use Resource Center directly to create resources and revise their supported connections.
Only a local checkpoint is created; no release merge, push or PR. Stop after this UI handoff.
