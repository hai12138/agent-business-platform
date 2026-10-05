# C5 bounded configuration and dependency evidence pages

Status: PASS_WITH_LIMITATIONS for the bounded page package. Branch `codex/s5-remediation-real-test-delivery`, start `f259770013d81b82b9ebd63dd562a4ead8041cf7`.

## Authority and scope

Coordinator continuation on 2026-10-05 authorizes the previously proposed minimal page package,
under the user's continuing delivery instruction. Existing B18 version comparison and B12
readiness surfaces gain complete operating-configuration details, exact typed dependencies and
honest conflict evidence. Reuse shared components/current APIs and permissions. No new global
Plugin management, execution, grant, public contract, dependency, schema, migration, Figma edit,
Docker/WSL change, old-service restart, acquisition/scan, real model call, push or PR.

Sources: AGENTS, baseline README and its P0 > P1 > P2 > code > fixtures > assumptions order;
CONTEXT/protected historical PROJECT_STATUS, Product/Domain/Architecture, UI/Frozen UI,
Execution/V1 DoD, formal B12/B18 implementation map, S6 complete-delivery and V1 reuse-first
plans, business-modeling v1-v4 contracts and current typed Business API/readiness implementation.
The existing GET dependencies returns kind/resource_id/version/path; versions contain the full
configuration and captured dependency/readiness snapshot. Readiness facts expose key/state/detail,
not a one-to-one resource ID. Multiple references may share a path: never infer a per-resource
status from ambiguous keys. A reverse impact graph or plugin runtime is outside this package.

## Acceptance and checks

- B18 compares full plugin reference/settings/credential reference, trigger schedule/timezone,
  SLA/calendar, notification channel/message, metric definition and view membership, including
  same-count edits, additions/removals and false/zero values. Original immutable versions remain.
- Existing B12/Frozen views show typed exact references and server conflict/missing facts;
  empty, loading, rejected, stale and synthetic evidence remain distinct from execution success.
- No mutation is added. Lost GET responses show failure, repeated reads do not write, navigation
  and identity/revision changes discard earlier data and late responses. Version read failure is
  never represented as an initial empty history.
- Relevant existing backend real-PG/HTTP contract regressions, frontend unit/lint/typecheck/build,
  browser transport-double production component flows, screenshots and baseline/anti-drift checks.
  Clearly distinguish synthetic identity/transport/catalog from actual HTTP/database evidence.
- Preserve 41 original dirty paths, nine archived originals and all additional pre-existing dirty
  paths; hashes in ignored `.local/s6-plugin-page-20261005/start.json`. Explicit stage/review/local
  checkpoint only. Stop after this package; Gate A/B and dependency admission remain unpassed.


## Delivered behavior and validation

B18 now displays all six operating-configuration sections and distinguishes equal-count
value/reference changes. Exact credential references are displayed, never resolved to secret
values. The same full projection improves existing proposal and Frozen definition evidence.
Current and captured typed dependency snapshots include kind, resource ID, exact version and
path. Empty Rule/Schema/Permission projections no longer create false differences. B12 shows
current exact references, source-labelled readiness and unmodified server conflict/missing facts;
duplicate fact paths remain separate. Frozen details display their captured dependency list.

Current evidence uses only existing dependencies/readiness/Business GETs. The final Business
read checks identity and revision; multiple GETs are not an atomic policy snapshot and do not
grant execution. Separate commands still check current server permissions. Version errors do
not become empty history. Readiness errors do not leave old success or a permanent loading
label. Business navigation, identity generation and revision changes discard old/late results.
The page selects the greatest returned Frozen revision rather than assuming list order.

Validation on the final source:
- Frontend `npm --prefix apps/web run lint`, `run build` (includes TypeScript), and
  `test -- --reporter=dot`: PASS, 512 tests / 82 files. Twelve new cases cover all configuration
  categories, false/zero vs string values, exact references, stale revision, lost reads and
  malformed dependencies. Existing >500 kB bundle warnings remain; no global refactor.
- Existing backend suites `test_business_blueprint`, `test_business_readiness`,
  `test_business_http`, `test_business_postgres`, `test_business_resources`,
  `test_business_v4_contract`, `test_business_v4_http`: 68 passed in 13.54 seconds using
  `docker exec -w /workspace -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/workspace/apps/api:/workspace/apps/api/tests contentclose-20261004-recheck-runner python -m pytest -o addopts= -q -p no:cacheprovider` plus those seven test file paths.
  These exercise actual backend authorization/domain/persistence with isolated PG and ASGI
  HTTP request handling, not browser TCP/real SSO. No backend production source was changed.
- `S6_PLUGIN_BROWSER_PORT=18914 node tools/frontend-s6-plugin-page-browser.cjs`: nine groups
  passed using installed Edge and production Business components with explicit HTTP transport
  doubles. Covers comparison/Frozen reference details, failed version reads, double-clicked
  read retry, lost dependency response, stale revision, empty result, navigation/late responses,
  identity denial, Escape and bounded viewport/scrollable dialog/footer. Every API call is GET.
- Final browser artifacts: `.local/s6-plugin-page-20261005/browser-1791185625193-46e1b3e9`.
  B12 and B18 screenshots were inspected. No Figma file changes, fresh pixel-identity claim,
  human visual sign-off, real catalog/plugin execution, provider or production acceptance.
- Existing F9 anti-drift at an owned mock preview on 18915: 29 product checks and one negative
  self-test passed. Final reports under `.local/frontend-f9-antidrift/2026-10-05T07-32-31-591Z-34088`
  and `2026-10-05T07-32-39-187Z-22668`. Initial default-address invocation failed to connect;
  the corrected isolated preview passed without gate changes. Early browser selector failures
  were corrected to the existing reload label and visible context; assertions were retained.
- Baseline validator, REST-only workflow boundary (1,003 code files) and whitespace checks PASS.
  No claim of rerunning unrelated full backend/provider/model integration or real SSO.

All 42 files already dirty at start (the 41 inherited protected paths plus existing generated
TypeScript build info) and nine archived originals are byte-identical. Original task PG/runner
remain running with the same identities; old Vite processes were not stopped or replaced.
Owned preview servers were stopped after checks. Generated logs/screenshots/hashes remain ignored.
No unresolved P0/P1/contract conflict; the shared-path readiness limitation is documented rather
than silently assigning a fact to a resource. Gate A NOT_PASSED, Gate B NOT_STARTED and
GATE-DEP-01 BLOCKED remain unchanged. This package completes evidence display, not C5 execution.

## Next bounded proposal (not implemented)

A minimal next contract package can add an explicit exact dependency identity to individual
readiness facts, preserving existing fields and old Frozen payload/hash serialization. The
problem is concrete: two plugin references may currently produce the same fact key. Scope is
read-only disambiguation plus permission/current-version/repeated-path tests and corresponding
UI mapping; no runtime, global registry, new permission or migration is implied. Because this
changes a public closed DTO it needs its owning minimal CR before implementation. Generic
SLA/calendar/notification/trigger execution remains separately scoped by the C5 delivery plan.
