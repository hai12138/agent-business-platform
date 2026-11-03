# Resource Center top tabs

Status: **PASS_WITH_LIMITATIONS**. Branch `codex/ui-copy-cleanup-20261103`; entry `7572774`.

Human requests moving the Resource Center destinations from sidebar submenus into the page's
existing top tab row, consistent with other centers. This supersedes the prior submenu placement;
it retains independent source/API creation and editing. Use one shared resource tab row after the
page header, a single Resource Center sidebar entry and the existing routes/query filters. No
backend, permission, source configuration, business-data, dependency or Figma-file change.

Sources: AGENTS, baseline README/Source-of-Truth order, CONTEXT, Project Status, preceding resource
configuration task, Product/UI/Frozen UI/Execution/DoD baselines, existing I01/I02/I04 and K01
mapping/context, shared Tabs and route implementation. The explicit Human placement correction
authorizes this bounded UI revision; P0 > P1 > P2 > P3 > P4 > P5 otherwise applies. Preserve the
20 prior Python/integration modifications, node_modules and all root untracked work.

Acceptance: no resource submenu; common resource destinations in one top tab row; correct active
tab for API filters and resource detail routes; data-source/API add/edit still reachable; desktop
and narrow layouts fit and scroll. Run Web tests, lint/type/build, baseline/diff checks and current
browser navigation/read-only dialog checks. Sync reviewed Web files with private backups/hash
checks. Keep previous persisted configuration acceptance; no need to create more test resources.
Local checkpoint only; no release merge/push/PR/reset/clean. Stop after scoped handoff.


## Implementation

ResourceTabs reuses the existing shared Tabs component and approved resource destinations. It
replaces separate knowledge/integration page navigation and covers discovery detail plus resource
unavailable states, so navigation remains available without claiming the underlying dependency
feature is implemented. The sidebar has eight primary entries and no resource submenu. The F9
observer again counts all primary-navigation anchors. Inner card/detail tabs remain contextual.

The shared Tabs component has opt-in horizontal reveal for ResourceTabs; other tab rows retain
existing behavior. Selection follows route/query, including API filtering and source detail.
Contextual asset routes do not falsely select Knowledge. No CRUD handler, data contract or
permission changes. Existing API/database configuration and saved revisions remain intact.

Files: App, AppShell, shared components, ResourceTabs, KnowledgeWorkspace, IntegrationWorkspace,
RealSchemaDiscovery and RealCapabilityState; navigation tests and F9 collector; this record and
Project Status. Private runtime before backups and hashes are retained. Source files alone are
synced to the existing local Web; API and retained source configurations are unchanged.


## Verification and handoff

- Full Web suite: 4,067 passed, zero failed/skipped. Existing sidebar-placement test now follows
  the Human correction; seven route/selection cases cover the shared tabs. No unrelated assertion
  or business test was removed. Lint, TypeScript and production build passed (existing chunk-size
  advisory only). Baseline, whitespace and protected-file checks passed.
- Current browser: desktop and 390px, exactly eight sidebar links/no submenu; one shared top
  resource tab row; Knowledge → Data Sources → API → Knowledge selection and filtering passed.
  API/database create dialogs and existing API revision-2 editor remain reachable. No save was
  submitted and no new resource was created in this placement-only follow-up.
- Resource unavailable state keeps the tab row and honest unavailable message. At 390px the last
  tab is revealed with internal horizontal scroll (215px), while page width remains 390px. DOM
  Home-key navigation returned to Knowledge; physical keyboard/Human visual approval is not claimed.
- Eight product files are loaded into the current Web, with backups and matching hashes; no API
  restart. Current-browser scoped F9 observation reports zero violations with all eight primary
  navigation anchors counted. Full standalone F9 harness was not rerun.
- Not run: whole-repository/backend/independent integrations, external connectivity, PROD and new
  Human visual sign-off. Prior configuration-persistence evidence and limits remain applicable.
  No unresolved source/contract conflict; no permissions, database, credentials or supplier calls.

Branch remains `codex/ui-copy-cleanup-20261103`, local checkpoint only. No merge into release/v1,
no push or PR. Twenty protected modifications and node_modules remain untouched/unstaged.
Ready: use Resource Center's top tabs directly. Stop after this handoff.
