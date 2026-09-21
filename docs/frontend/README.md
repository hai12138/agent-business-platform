# Frontend implementation and handoff

Status: **PASS_WITH_LIMITATIONS** — every formal product group has a runnable preview, not every Figma board has pixel-equivalent detail.

## Local preview

Use the existing pinned Node/pnpm toolchain and installed dependencies. No new dependencies were installed.

From the repository root:

~~~powershell
pnpm --dir apps/web dev
~~~

Open http://127.0.0.1:5173/dashboard, /portal or /h5. Mock is the default. Synthetic records persist in this browser origin under localStorage key abp.preview.v1. A new browser profile starts from central fixtures. Do not enter customer data, real documents or secrets. To reset only preview records, remove that single key using browser developer tools and reload; this does not reset PostgreSQL.

Mixed preview:

~~~powershell
$env:VITE_DATA_MODE='hybrid'
pnpm --dir apps/web dev
~~~

Hybrid keeps mock-origin entities in the preview. The “现有 API 操作” panel uses explicit real platform IDs for supported S1 commands. It does not turn local profiles into backend users or silently combine databases.

Explicit API-only:

~~~powershell
$env:VITE_DATA_MODE='api'
pnpm --dir apps/web dev --port 5174
~~~

Missing queries show unsupported in this explicit mode. This is expected for current S1 user/provider/organization collections, not an API outage. Module overrides use VITE_MODE_<MODULE> (uppercase, hyphens become underscores), e.g. VITE_MODE_USERS=api with global mock. Restart Vite after changing environment variables. Unset variables or use a new shell for the default preview.

VITE_API_BASE_URL defaults to /api. Vite proxies to existing FastAPI at http://127.0.0.1:8000 and strips /api; production hosting needs an equivalent route or approved base URL. Never put credentials in VITE variables: they are public browser configuration. Backend setup remains governed by apps/api/README.md and S1 task records. Preview login is not authentication.

## Architecture and future API replacement

UI → application Service → Repository is the only data path. The contracts module defines frontend view models and separate S1 DTOs. Central fixtures and scenario adapters live in data/, never JSX. HttpRepository is the only fetch boundary and only calls existing endpoints.

| Module | Current implementation | Future replacement seam |
| --- | --- | --- |
| Platform User | Real create/lifecycle; mock profile/list/detail | Approved profile/query DTO mapping behind Repository |
| Identity Provider / Binding | Real create/bind/unbind/resolve; mock queries | Approved read contracts; preserve issuer + subject binding |
| Organization / Unit | Real create/lifecycle/move/delete/hierarchy/external binding; mock collections/tree | Approved root/detail/collection queries |
| Membership | Real create/list-by-user; mock unit panels | Approved unit queries and lifecycle commands |
| Role / Audit | Mock preview assignment and event list | Separate approved backend phase; no enforcement now |
| Business / Agent | Drafts, revisions, proposals, readiness, assembly, publication | Repositories/command adapters preserving immutable references |
| Resources | Knowledge files/web/FAQ, retrieval, contract/provider/dependency views | Parsing/retrieval/provider adapters and repositories |
| Test / Release | Deterministic tests, deployment snapshots, promotion, channel rollback | Runtime/test commands; same Agent Version through TEST→PROD |
| Runtime / My Work | Timeline/trace/audit, approve/reject/return/supplement | Task and instance command/query adapters |
| Models / Governance | Reference-only configuration and preview policies | Approved model/credential-reference services |
| Conversation | Messages, stream lifecycle, tool/action cards, schema submission, retry | Transport/session adapter retaining structured UI contracts |

Ordinary missing APIs are in [Backend Contract Gaps](BACKEND_CONTRACT_GAPS.md). These frontend adapters are not new backend domain specifications. New DTOs, server authority and permission semantics require separate approval. S1 DTO whitelists prevent extra frontend profile fields reaching the backend.

Invariants: stable platform IDs; identity binding separate from user IDs; no Keycloak private tables or Group SoT; one primary membership; no organization cycles; disabled nodes reject new membership; published records cannot be edited through save/lifecycle shortcuts; Business needs confirmed references; Agent only selects Published Business Capability; credentials are references; promotion preserves snapshots. Preview policies are not permission decisions.

## Routes, shared system and states

[routes.json](routes.json) lists 58 patterns / 50 screen keys, including gallery/search. [Figma coverage](FIGMA_ROUTE_COVERAGE.md) maps 36 formal groups / 169 boards to features/states. There are not 169 independent routes.

Shared primitives cover tokens, typography, spacing, radii, colors/shadows, AppShell/Sidebar/Topbar, Button/Input/Textarea/Select/Checkbox/Radio/Switch, Tabs/Badge/Status/Avatar/Card/Table/Pagination, Dropdown/Menu, Modal/Drawer/Tooltip, Alert/Empty/Skeleton/Error/Permission, headers and form/detail/content layouts. Native dialogs supply focus containment and Escape handling; fields have associated labels.

States include loading, empty/search-no-results, error/retry, disabled, permission preview, invalid fields, busy, stale revision, dependency-blocked and immutable versions. Feature states include parsing failure, retrieval miss, failed/pass tests, promotion, pending/returned/supplemented approval, streaming/stopped/failed/retried conversation and schema confirmation.

## Verification — 2026-09-21

| Check | Result |
| --- | --- |
| pnpm run ci | PASS: lint, typecheck, 12 files / 28 tests, build |
| Backend Ruff | PASS |
| Backend mypy | PASS, 29 files |
| Backend pytest with isolated PostgreSQL | PASS, 25 tests including 4 integration/migration tests |
| tools/validate_s0.py | PASS_WITH_LIMITATIONS, same 4 recorded S0 limitations |
| Browser routes | PASS, 52 concrete URLs |
| Browser critical suites | PASS, 11 including real S1/API-only |
| Page script errors | 0 |
| Viewports | 1448×1086 desktop, 1280×900 laptop, 390×844 end-user mobile; no horizontal document overflow |

Backend tests were unchanged. The database was the dedicated S1 test compose service with synthetic temporary data, not Keycloak or an operational database. One recheck initially used an incorrect mypy directory/test variable; it was corrected to CI entries before the result above. Skipped integration runs were not counted as PASS.

Browser QA uses existing Playwright and Edge, without package/browser installation:

~~~powershell
$env:PLAYWRIGHT_MODULE='<absolute path to existing playwright module>'
node tools/frontend-qa.cjs
~~~

Set QA_REAL_API=1 only with the disposable S1 API/database running; QA_API_ONLY=1 needs a second API-only preview on port 5174. The real suite creates synthetic users/providers/organizations in that test database. Never target production. Screenshots/JSON remain ignored under .local/frontend-qa/; no screenshots, browser state or temporary artifacts are committed.

Suites cover profile validation/create/refresh; primary membership conflict; Business workflow/schema/dependencies/publication; Agent assembly; test failure/retry/promotion; FAQ/web sources; knowledge upload/retrieval/publication; conversation actions/return/supplement/approval; real S1 and disabled-user 403; responsive layout; API-only unsupported without fallback.

## Visual QA and remaining differences

Figma contexts/screenshots were read for representative pages in every main module. Browser comparison corrected layout, density, table/card columns, header/sidebar alignment, dialogs and mobile widths. Refinements include three-column testing/release, portal master/detail, governance domains, split login, runtime timeline and centered BPMN nodes clear of the palette. The bpmn.io watermark remains visible.

- Noto Sans SC is declared but not bundled; fallback fonts alter metrics. Brand blue follows user-requested #0066CC, not older #0066FF boards.
- Native selectors and bpmn-js palette/node styling are not custom pixel replicas. Counts are synthetic.
- Node-specific workflow forms/execution modes and rich field-map editors use shared Business editors/BPMN tools rather than every specialized board.
- Vision/reranker overrides, reindex orchestration, provider discovery/callback recovery need deeper preview states.
- CSV import is implemented; XLSX and bulk role import are not.
- Web knowledge uses supplied content, not crawling. PDF parsing, retrieval scoring, model tests, tools and streaming are preview adapters, not external AI services.
- No production authentication/session, permission engine, external business effects, actual LLM or Keycloak browser-login rerun is claimed.
- Mock localStorage is single-browser preview persistence, not transactional/multi-user storage; no cross-tab reconciliation.
- The lazy bpmn-js bundle is approximately 573.8 kB minified and emits the retained >500 kB Vite warning.
- Routing/interaction checks do not certify every Figma state, full accessibility or all browsers.

Ready for product acceptance and separately scoped detailed fidelity work. S1-03 and backend gap implementation are **not started**.
