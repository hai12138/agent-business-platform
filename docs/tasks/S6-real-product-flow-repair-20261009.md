# Real product flow repair — 2026-10-09

Status: **IN PROGRESS**. Diagnosis checkpoint: **PASS_WITH_LIMITATIONS**, not product
acceptance. Base `ce88004`, branch `codex/s6-c5-runtime-20261008`. The Human has now
entered the product and reported concrete failures; this supersedes the previous
pending-Human-login observation, but does not establish broad flow acceptance.

## Authority, sources and ownership

The Human requested actual real-mode repairs for login, Dashboard, Business, Agent,
model configuration/credentials and Knowledge Requirements, plus inspection of similar
pages. Preserve Code+PKCE, current identity/permission boundaries, real data and all
protected work. No Mock substitution, suppressed 403, automatic grants, secret inspection,
paid call or notification. P0 baseline/ADR > formal Figma > contracts > code applies.
Sources: AGENTS, baseline README/Product/Domain/Architecture/Access/UI/Frozen UI/Execution/
V1 DoD, ADR0003, V1 reuse-first plan, S6 complete plan, S6/S7 plan, latest startup record,
formal frontend mapping, and existing Business/Agent/Content/Model contracts.

Only the parent implementation agent writes the main checkout. Independent writers use
fresh ignored worktrees from `ce88004`; their explicitly owned changes are reviewed before
application to the main checkout. Managed-worktree attachment was unavailable for this
execution type, so normal Git worktrees under the ignored task directory are used.

| Writer | Branch | Owned files / responsibility |
| --- | --- | --- |
| Parent | `codex/s6-c5-runtime-20261008` | Route entry wrappers, real Requirements projection/page/tests, HTTP session-race guard/tests, bounded login/launcher integration, task and approval records |
| Model form | `codex/real-model-form-20261009` | RealModelRegistry, RealModelCredentials, model-provider-presets and their focused tests only |
| Dashboard | `codex/real-dashboard-20261009` | New real-dashboard data projection and RealDashboard component/tests only |
| Login theme | `codex/branded-login-theme-20261009` | New `infra/keycloak/themes/agent-business-platform/login/` and static theme test only |
| Reviewers | read-only | API/route matrix, exact permission matrix, independent review |

No worker owns a shared main-checkout file. Protected41/dirty42/archives9/locks5/backups2
matched at entry. `docs/PROJECT_STATUS.md` remains protected historical evidence.

## Observed causes and actual-state evidence

A read-only query on the dedicated platform database, with `default_transaction_read_only=on`,
confirmed current active Platform grants: `local-access-admin` has exactly **46** existing
TEST/all access-administration policies across the 15 existing administration resource
types; `local-model-tester` has **0** active Platform policies. It inspected only authorization
metadata for the two known accounts, not passwords, tokens, cookies or business content.

| Human symptom | Confirmed cause | Repair boundary |
| --- | --- | --- |
| Product login should directly show editable credentials | The product entry is a redirect page; actual credential form belongs to Keycloak | Branded native Keycloak login theme + automatic PKCE navigation, no frontend password forwarding |
| Dashboard `agents` unsupported | `DashboardService.load` calls 9 generic lists; 7 are unsupported by `HttpRepository.list`, despite some existing dedicated clients | Use dedicated Business/Agent/Runtime clients, per-section denied/unavailable/error facts, no invented totals |
| Business center 403 | API requires independent `business_definition/read`; neither account currently has it | Keep rejection; separately approve precise TEST policies |
| Model Provider/protocol text boxes, unclear Key entry | Real registry uses free-text provider with weak help; existing secure credentials UI is hidden under revision history | Preset/compatible-protocol selection within existing provider string contract, clear validation/help and visible existing credential entry |
| Agent create 403 | API requires independent `agent_definition/create`, absent in both accounts | Keep rejection; separately approve precise TEST policies |
| Knowledge Requirements unsupported | Page still uses generic preview `requirements` and `knowledge` lists | Read requirements from authorized Business Blueprint + readiness, preserve generated-only rule; no new global requirement CRUD |

`HttpRepository.request` also still clears any current token on a delayed 401; apply the
same identity-generation guard already added to AccessService, with replacement-session
and same-session policy-recheck negative tests.

## API / UI matrix (all 31 generic module names inspected)

Only businesses/users/platform-roles/business-roles/data-sources/capabilities have generic
list adapters. An absent generic adapter does not mean its dedicated contract is absent.

| Modules | Existing real boundary and disposition |
| --- | --- |
| users | Human directory/read exists; full overview still depends on missing secondary directories |
| platform-roles, business-roles | Real directory and role actions exist; keep independent authorization |
| businesses | Modeling API exists; 403 requires explicit policy, not Mock fallback |
| agents | `/v1/agents`, AgentAssemblyClient exist; Dashboard/Search need dedicated wiring |
| requirements, proposals, revisions | Business-owned Blueprint/readiness, proposals and history exist; query in authorized parent scope |
| knowledge, documents | Content API and File/source drafts exist; published/indexed/verified semantics cannot be inferred |
| instances, work, interactions | Runtime/Task and parent-scoped interaction API exists; use current Human authority |
| messages | Conversation parent-scoped API exists; no global directory |
| models, policies | Model metadata/credentials/policy contracts exist; generic Entitlement policy is separate and absent |
| data-sources, capabilities, events | Existing Integration API; events are Event-kind Enterprise Capabilities, not a new events API |
| plugins | Manifest API exists; old generic registry page lacks real wiring |
| memberships | Per-user directory exists; no global membership directory |
| units | Parent hierarchy exists; global directory is absent |
| providers, bindings, organizations | Relevant commands exist but required public directory GETs are absent |
| audit | Public audit directory/export contract absent; do not substitute private DB reads |
| assets | Generic Asset/Lineage aggregate contract absent |
| tests | Parent-scoped tests exist; generic cross-resource regression directory absent |
| deployments, channels | Workflow Deployment/Agent Entry and Notification Channel are distinct; neither is the preview PROD/WeCom/Feishu release aggregate |
| traces | Instance timeline/diagnostics exist; global trace/alert aggregate absent |

Related affected surfaces: global Search, security-overview, identity/provider mappings,
Audit, Plugin/Asset Registry, cross-resource impact, Release/Channel, regression center,
global traces and generic Policy/Entitlement. These are explicitly tracked, not declared
usable because the reported six entry points are repaired. Sparse permission-filtered
pages cannot establish global totals or completeness from a short/empty page.

Agent authoring is assembled, but current production factory does not inject complete
`AgentRuntimeServices`; affected TEST runtime routes can return 503. Permission grants
cannot turn this uncomposed runtime into working execution. RAGFlow and real Provider
admission remain separate hard gates.

## Precise proposed authorization — NOT APPLIED

Do not modify the original bootstrap/admin role. All proposed policies below are separate
Platform-domain ALLOW policies, environment exactly TEST, with no Business/version scope.
No Business Role or runtime action is included.

| Optional approval group | Account | Exact resource/actions | Data scope |
| --- | --- | --- | --- |
| P1 Business modeling (7) | local-access-admin | business_definition: create | all (new resource has no ID/owner yet) |
| P1 continued | local-access-admin | business_definition: read/update/propose/confirm/bind/freeze | self_owned; only persisted owned Businesses |
| P2 Agent authoring (4) | local-access-admin | agent_definition: read/create/update/freeze | all within TEST; Agent owner facts are not provided, so SELF cannot be assumed |
| P3 Model metadata (7) | local-access-admin | model_registry: read/create/update/disable; model_policy: read/create/update | all within TEST; metadata is ownerless, no credential/use/test authority |
| P4 Knowledge drafts (6) | local-access-admin | knowledge_asset: read/create/update/ingest; file: read/create | all within TEST; content owner facts are absent; reading an asset also intersects File/read |

Each group requires explicit approval; approving a UI repair does not approve any row.
P1+P2=11 policies; adding P3=18; adding P4=24. ALL is limited to the named resource type,
actions and TEST environment, not installation-wide superuser authority. Existing exact
IDs may instead be approved for non-create actions, with another explicit grant after a
new ownerless resource is created. No grant is implied by this proposal.

`local-model-tester` stays unchanged. Once the intended Registry ID (and optional Policy ID)
is actually known and approved, the separate existing finite plan can assign that Registry's
model_registry read/update/test_connection and model_credential read/provision/use/revoke;
tester must own the credential. Policy read needs its own exact Policy ID. Credential
ownership cannot be transferred or overridden by an ALL administrator. Actual model calls
remain disallowed even if these permissions are later approved.

## Product-brand login proposal — operation not yet applied

Inherit locked Keycloak 26.7.4 `keycloak.v2` login form. Password fields remain native and
submit directly to `url.loginAction`. Theme CSS/messages/static branding use no remote
resource or password-handling JavaScript. Set only the web client's
`attributes.login_theme=agent-business-platform`; realm/master/admin clients are unchanged.
The product `/login` creates PKCE/state automatically and replaces the navigation; callback
validation precedes any new redirect. Error and explicit logout need bounded handling to
avoid auto-login loops through an existing enterprise SSO session.

Exact deployment difference needing bounded operator authorization: add one read-only theme
directory mount to the existing dedicated Keycloak service, extend its strict launcher
validation, and refresh only that service while retaining both existing database volumes.
Do not rerun fresh-environment initialization. An existing authenticated Human admin then
selects the one client's Login theme; no agent credential/session extraction is required.

Unchanged: issuer, realm ID, redirect URI, web origins, TLS/Host/Origin enforcement, PKCE,
password policies, identity bindings and platform grants. The address bar retains the
existing realm path. If the requirement is to keep the address bar on the product origin
as well, that is a distinct BFF/reverse-proxy/issuer review; a theme cannot truthfully promise it.

## Contracts requiring a separate minimal CR

No new contract is needed for the immediate Dashboard/Requirements read projections or
model-form improvement. Identity/organization/binding directories, audit directory,
Asset/Lineage, global Trace/alerts, full release/channel and generalized regression/
Entitlement need separately bounded contract proposals. Do not expand all of them merely
to suppress an error. Protected contracts, permissions and migrations remain unchanged.

## Validation and checkpoint limitations

At diagnosis: source/contract review and the real read-only grant query are complete;
implementation is in progress in the owned checkouts. No real Human credential is available
to automation, and no logged-in browser or token is read. Contract doubles/SSR are tests,
not claims of a working real authenticated flow. Final evidence must identify which actual
API paths, running modules and Human interactions were verified, and retain missing
permissions, contract gaps, runtime composition and engine admission as separate limitations.


## Coordinator-requested safe pause

The coordinator requested this bounded diagnosis/approval handoff before waiting for all
implementation. No new main-branch checkpoint commit has been made. HEAD remains
`ce88004e30867df5431f1e83667861ce5d71d6fa`.

- Model form commit `e37bba06bc16a64647afe2649548c50eecf447cb` was reviewed and applied
  without commit to the main index (six files). The child ran 898 Web tests, scoped
  lint/typecheck/build; independent review found no confirmed P0/P1/P2.
- Dashboard commit `3836045a2ac02d0cfc358539a0f6b46ad1f4039e` was applied without commit
  (four new files). Review found a P2 in Human Task participant state filtering. The
  isolated author fixed it in `0f2308f7f1b1b3424b047ebb90fa9cb5dba18878` with 24 focused
  tests, typecheck and lint. **That increment is not yet applied to main**; do not commit
  or accept the staged Dashboard until it is applied and reviewed.
- Root has unstaged `Dashboard.tsx` real-mode wrapper, `http.ts` delayed-401 identity
  guard and two `http.test.ts` regression cases. Integrated tests have not yet run.
- Theme `98b71169b2d5c15f43011ef3ddb5fa1ac80362c2` remains isolated, not applied/deployed.
  Child: 28 static tests, Ruff, mypy, CSS and baseline checks. Independent review found
  no confirmed P0/P1/P2; suggested P3 correction is `lang="zh"` instead of `lang="zh-CN"`
  in the English brand HTML because the locked sanitizer strips the hyphenated value.
- Requirements worktree `codex/real-requirements-20261009` remains clean at `ce88004`.
  Source/contract investigation completed, implementation and tests not started. Worker
  paused at the coordinator's safe point. Four proposed new files are recorded as
  planned paths, not existing owned evidence.
- Root has not changed automatic PKCE navigation, AppShell logout, Compose, launcher,
  client theme settings, realm locale or running services in this phase.

Next ready: obtain precise Human grant decisions above; apply Dashboard correction,
implement the existing-contract Requirements projection, integrate theme plus bounded
launcher/automatic-login/logout lifecycle changes, run integrated regressions and review,
then explicit-path local checkpoint commits. Human credentials remain private. Real
Human authenticated flow/visual acceptance and engine/provider hard gates are outstanding.


## Core integration checkpoint (continuation after safe pause)

Status: **PASS_WITH_LIMITATIONS** for this bounded integration; broader product repair
continues. Coordinator relayed explicit authority to mount the theme read-only, refresh
only the dedicated Keycloak service, and select only the product client's theme. No new
authentication trust or permission was approved. P1–P4 remain pending and unapplied.

Implemented in the main checkout:

- Model Provider/compatible-protocol selection and endpoint/Model ID guidance, existing
  header API Key entry with independent permission/TEST/30-minute boundaries.
- Dashboard dedicated real clients with independent read failures and bounded window
  counts. Applied `0f2308f` delegate/candidate lifecycle correction; independent P2 closed.
- Requirements `11e80e3`: 20-source Business window, parent Blueprint/readiness/current
  revision reread, per-source failure, authoritative satisfaction and generation fencing.
- Automatic PKCE entry with callback priority, replacement navigation and explicit logout
  pause; no frontend password fields or password-grant substitution. Delayed HTTP 401
  cannot clear a replacement identity. Native theme `98b7116` is integrated, including
  the reviewed `lang="zh"` sanitizer correction.
- Visible capability states before unsupported legacy components mount. This blocks
  simulated regression/release/impact/governance actions without hiding navigation or
  claiming implementation is complete. Existing typed route dispatch has exact-component
  paired tests. Agent detail/versions and Plugin directory have existing public APIs and
  are the next active wiring tasks, not contract-change requests.
- Integration subpanels no longer report configuration reads as connection tests, infer
  unsupported deprecation totals, or run preview discovery/impact for real records.
  Both independent review P2 findings were fixed and confirmed closed.

Actual local operation and evidence:

- `refresh_login_theme` returned `THEME_MOUNTED_NOT_ACCEPTED`: only Keycloak recreated
  with one new read-only theme mount. Existing database IDs, mounts, ports and start times
  matched before/after; no volume deletion/conversion, realm import, grant or image pull.
- Verified-CA HTTPS probe on the running local services: five changed frontend modules
  returned 200 with expected implementation markers. Business, Agent, Model Registry and
  Knowledge Asset public routes rejected anonymous access with 401. These are transport
  and authentication-boundary checks, not an authorized business-flow acceptance claim.
- OIDC discovery returned 200 with unchanged issuer; native editable account/password
  fields returned 200. The new theme CSS asset returned 200. **Client theme is still not
  selected and Chinese login is not yet rendered**, per actual anonymous inspection.
  Human management-session action was requested; no password, cookie, token or code from
  a Human was inspected, entered, logged or reused.
- Browser/CUA, real Human authenticated API flows, visual/keyboard acceptance, real
  Provider calls and notifications were not run. Existing RAGFlow AMD admission and
  Agent Runtime composition limitations remain independent.

Validation: full Web suite **1047 passed**; all local-acceptance Python tests passed;
TypeScript (nonincremental), scoped ESLint, Ruff, strict scoped mypy and production build
passed; baseline validator passed. Production build retains the existing >500 kB chunk
warning. New frontend guards/queries and theme operation underwent independent review;
no remaining confirmed P0/P1/P2 in this checkpoint. Generated evidence stays under the
ignored task directory. Protected41/dirty42/archive9/locks5/backups2 are rechecked before
commit. No protected contract, migration or permission catalogue changed.

Next ready: finish real Agent detail/version and Plugin Manifest menu wiring in the same
isolated worker checkouts; collect the Human's client theme selection and exact P1–P4
permission decision. Missing public contracts for global audit/dependencies/trace and
production release remain explicit future CRs. The temporary status pages are not their
completion or V1 acceptance.

## Agent and Plugin menu continuation — 2026-10-09 08:12–08:19 UTC

Status: **PASS_WITH_LIMITATIONS** for the bounded read-only menu wiring. Entry is
`c6040083f9af2d6756b1581800d6393e8f71027d`; branch remains
`codex/s6-c5-runtime-20261008`. The coordinator requested resuming the original work
after the local execution connection recovered, preserving model selection and all
unfinished checkouts. No workers were restarted or newly delegated in this continuation.

The main writer recovered the four staged Agent files from `codex/real-model-form-20261009`
and the two untracked Plugin files from `codex/real-dashboard-20261009`. Their source
checkouts and dependency symlinks remain untouched. Agent's four-file independent review
reported no confirmed P0/P1/P2; it did not independently rerun tests or review main-route
wiring. The root reviewed Plugin reads against `contracts/generic-plugin-runtime.v1.md`,
`plugins/domain.py`, `plugins/api.py`, `plugins/service.py` and the repository; Agent uses
`contracts/agent-assembly.v1.md` and the existing typed Assembly client. There is no new
contract, schema, migration, dependency, permission or Figma change and no source conflict.

Implemented:

- Real Agent overview, capability references, knowledge references and Frozen versions
  now mount the typed reader before legacy hooks. Both existing GETs require a verified
  Human; identity/policy generations and Agent/view keys discard stale results. Current
  provenance requires an exact Agent/revision/configuration match. Frozen remains
  separate from publication, runtime availability and PROD. TEST links pin the actual
  draft revision or immutable version ID. Required Knowledge detail remains explicitly
  unknown where the assembly response does not supply it.
- Real Plugin list/detail/history/exact-publication reads use the existing closed
  `/plugin-manifests` paths, bounded server pagination, validated IDs/configuration and
  current Human session. An exact resource can be read independently of directory denial.
  Revision history is not publication evidence; the publication decoder retains blocked
  Calendar/Runtime qualification and current disabled availability. No install, mutation,
  grant or execution control is added.
- Removed the temporary Agent/Plugin status guards, replacing their tests with paired
  exact route/component assertions. Unsupported global audit/assets/release/trace and
  other contract gaps retain visible status pages. Root added Plugin transport/render/
  lifecycle tests and fixed an empty-directory version-tab case that could otherwise
  attempt to read an undefined target. Loading/refusal never displays old data as current
  or a failed count as zero.

Validation and evidence:

- Before any recovery edits, the clean owned `c604008` sources were retested: **1047 tests
  in 99 files passed**, matching the earlier count. Fresh evidence is
  `real-product-c604008-recheck.*`; the old log alone did not record a commit hash.
- Integrated focused suite: **175 passed**. Final full Web suite: **1150 tests in 104
  files passed**. Nonincremental TypeScript, scoped ESLint, production build, baseline
  validator and diff checks passed. The build retains the existing large-chunk advisory.
  The first TypeScript run found a union-discrimination error in Plugin read presentation;
  splitting idle/loading variants fixed it before the final suite/typecheck/build.
- The first public probe failed because the previously running Web/API processes had
  stopped; only Keycloak's port was listening. The still-current, existing `start_local_api`
  operator record and unchanged closed launch entries restored API/Web only. The API
  process consumes its existing private service configuration internally; the agent did
  not read, print or transfer its contents. Provider runtime remains off. No service
  initialization, Keycloak restart, database/volume change, migration or grant occurred.
  Process evidence uses fresh `real-details-restored-*-persistent-process.json` files.
- `real-details-public-20261009.json`: verified CA/hostname/exact public certificate;
  **10 served source modules returned 200** with expected code markers; the Agent versions
  and Plugin routes returned 200 app shells; **7 anonymous API requests returned 401**.
  These prove current served code and authentication rejection, not logged-in business
  operations, rendering or visual acceptance. No browser/CUA or Human bearer was used.
- Public OIDC discovery and native editable account/password form returned 200 with the
  unchanged issuer. Theme CSS is available, but `theme_selected=false` and
  `chinese_login=false`. Theme mounting alone is not branded-login acceptance.
- Protected41/dirty42/archive9/locks5/backups2 matched before edits. Generated test/probe
  evidence remains ignored; only explicit owned source/tests/task paths may be committed.

### Minimal Human theme step and safe recovery

Use the existing authorized management session at the normal trusted
`https://localhost:19445/admin/master/console/`. Select realm `local-acceptance-manual`,
then Clients → `local-acceptance-web`, set **Login theme** to
`agent-business-platform`, and save. In that realm's internationalization settings,
enable/support `zh-CN` and `en` and set the default locale to `zh-CN`. Record the prior
values before changing these presentation settings. Return to
`https://localhost:19443/login` for a fresh PKCE attempt; do not reuse an old callback URL.

The master/admin theme is unaffected. If the product theme fails, return through that
same admin entry and restore this client's previous Login theme and prior locale values.
Do not re-import the seed realm, recreate users, reset credentials or bypass TLS warnings.
The Human keeps all passwords/session material private and reports only visible outcome.

P1–P4's **24 proposed TEST policies remain unapproved and unapplied**; Plugin read is a
separate existing permission and is not included in that proposal. Authenticated flow
acceptance therefore remains pending, as do Human visual/keyboard checks. Agent's two
GETs are not an atomic snapshot: concurrent freeze may temporarily omit a newest version;
refresh is required, and an older version is never substituted for current provenance.
No real Provider call or external notification ran. Full Calendar/C5, Agent Runtime
composition and RAGFlow AMD qualification are not completed by this frontend checkpoint.

Next ready: Human theme selection and exact authorization decision, then authenticated
acceptance through the existing APIs. Existing-contract Agent/Plugin menu wiring is now
implemented; the remaining absent-contract features require their separate bounded CRs.


## Review correction and prioritized locale diagnosis — 2026-10-09 08:34 UTC

Coordinator relayed one P2 on `5aad414`: Plugin `run()` could throw during synchronous
ID validation before returning a Promise. The working tree now catches synchronous and
asynchronous failures using Promise resolution; equivalent shared Runtime read handling
and the login callback wrapper were inspected and corrected. Login still invokes callback
URL scrubbing immediately, before its first await. Component negatives cover all four
Plugin reads, actual malformed-ID validation, cleanup/session replacement and retry.
Focused validation: **45 tests in four files passed**; baseline/diff checks passed.
Full suite, final type/lint/build, staging and commit remain pending because the coordinator
requested an immediate locale diagnosis handoff. These edits are NOT a new committed
checkpoint; HEAD remains `5aad414`. The proposed, unapproved security directory CR is
`CR-S6-UI-READ-001-security-directories.md`; no proposed API was implemented.

The actual running Keycloak container's public custom `theme.properties` reads
`parent=keycloak.v2` and `locales=en,zh-CN`, matching the repository; the custom
`messages/messages_zh_CN.properties` exists in the mounted source. Official 26.7.4
[base locale declaration](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/themes/src/main/resources-community/theme/base/login/theme.properties)
also lists `zh-CN`; its Chinese message filename uses `messages_zh_Hans.properties`.
The filename is not evidence that the Supported locales value should be changed to
`zh-Hans`. The admin [display-name function](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/js/apps/admin-ui/src/util.ts)
maps `zh-CN` to the display language `zh-HANS`: in English the current ICU label is
**Simplified Chinese**, in Chinese **简体中文**.

[LocalizationTab](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/js/apps/admin-ui/src/realm-settings/localization/LocalizationTab.tsx)
collects locales from all server-reported themes, not only the selected client theme.
It uses a multiple-select and validates membership in that list; it does not enable free
creation of arbitrary locale codes. [ServerInfoProvider](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/js/apps/admin-ui/src/context/server-info/ServerInfoProvider.tsx)
loads server info once on mount. A whole-console reload can refresh an older theme list;
this is an evidence-backed recovery step, not a confirmed diagnosis of the Human's tab.
Do not repeatedly search menus or force a guessed code if the option remains absent.

Fresh anonymous verified-TLS probe `real-details-locale-public-20261009.json` at 08:34:29
now shows **theme_selected=true**, **theme_asset_available=true**, editable account and
password fields, unchanged issuer, but **chinese_login=false**. This supersedes the
earlier unselected-theme state. No realm write, restart, credential/session inspection or
permission grant was performed during diagnosis; actual authenticated server-info content
was not inspected. Continue from this bounded status after the Human's single console
reload, retaining locale/messaging/runtime uncertainty explicitly.

## Synchronous-read correction completion — 2026-10-09 08:38 UTC

Status: **PASS_WITH_LIMITATIONS**. The coordinator resumed the approved P2 correction
after the locale diagnosis. The Plugin reader and shared `useRuntimeRead` now contain
synchronous invocation errors as Promise failures. The login callback uses an immediate
async try/catch to preserve callback URL scrubbing before the first await. Component tests
exercise synchronous failures from page/detail/history/publication, the real invalid-ID
validator, discarded stale errors, retry and callback failure. No raw Plugin/login error is
rendered. Dashboard/Requirements loaders are declared async; model credential reads already
catch inside async callbacks. Those inspected paths did not need unrelated changes.

Final evidence: **1162 Web tests in 105 files passed** (4.67 seconds), nonincremental
TypeScript (7.00 seconds), scoped ESLint (2.14 seconds), production build (0.42 seconds),
baseline validator and diff checks passed. Build retains the existing large-chunk advisory.
`plugin-sync-public-delivery.json` verifies normal TLS and actual served code for all three
changed components (200 and matching guard markers), without authentication/session access.
The reported P2 is addressed by implementation and negative tests; independent follow-up
review remains the coordinator's next ready step, not a claimed completed review.

At 08:37 UTC the coordinator relayed Human confirmation that **Simplified Chinese was
saved**. A fresh anonymous public login probe at 08:37:54 now reports
`theme_selected=true`, `theme_asset_available=true`, **`chinese_login=true`**, editable
native username/password fields and unchanged issuer over verified TLS. Evidence:
`real-details-locale-saved-20261009.json`. This supersedes the earlier language-pending
observations. No locale/backend/theme file change, issuer change or service restart was
needed by the agent. Actual Human login/return, keyboard and visual acceptance remain
separate; no Human credentials, cookies, authorization code or bearer were inspected.

`CR-S6-UI-READ-001-security-directories.md` is a **proposal only**. Recommended A1 adds
two bounded readonly provider/Human-binding GETs, reusing `identity_provider/read`,
`platform_user/read` and `identity_binding/read`; A2 independently adds Organization/root
Unit queries using `organization/read` and `organization_unit/read`. No catalog addition,
automatic grant or migration is proposed. Future audit read/export, cross-resource lineage,
global trace and PROD release require separate precise contracts and authority decisions.
The capability status pages remain unfinished work, not completion of those product flows.

P1–P4's **24 TEST policies** remain unapproved/unapplied. The coordinator will separately
request **P5: one Platform / plugin_manifest / read / TEST / all policy**, needed for the
Plugin directory; exact-resource read alone does not admit the directory. This record
does not approve or create it. Provider calls, external notifications and push/PR remain
absent. Protected41/dirty42/archive9/locks5/backups2 are verified before and after commit.

Next ready: independent correction review, Human authenticated acceptance after precise
grant decisions, and explicit A1/A2 CR selection before any new public route implementation.
