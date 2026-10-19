# S1 Access Control — frontend integration

## V1 model menu and administrator extension

Approved CR-S6-V1-MENU-ADMIN-001 adds a model-menu checkbox in the existing full policy
editor. It adds/removes only TEST ALL `menu_models/access` ALLOW; other rules, including
DENY, remain in the complete preview and versioned save. Existing members of that role
are affected and must be considered before confirmation. Other module matrices are not
expanded in this slice. Current backend decisions remain authoritative.

Model/Key UI describes the menu grant and retains the existing exact operation checks,
which are resolved centrally. Diagnostics display individual runtime/profile/binding/
egress/budget conditions and Key expiry; repeatedly replacing a Key cannot fix missing
configuration. Only installation admin sees the derived draft preparation entry; backend
also enforces it. The draft is explicitly not applied and cannot authorize a paid call.

## Boundary

The existing login and O10/O14 role-management compositions remain the visual boundary.
Default Mock/Hybrid preview remains synthetic. A module explicitly set to API mode reads
real DTOs and cannot fall back to Mock on denial, expiry, timeout or a missing capability.
Frontend available controls are UX hints, never the authority for a command. The real
Application boundary checks the same current subject again.

## Deployment configuration

- `VITE_DATA_MODE=api` enables API-only mode. For a mixed preview use
  `VITE_DATA_MODE=hybrid`, `VITE_MODE_PLATFORM_ROLES=api` and/or
  `VITE_MODE_BUSINESS_ROLES=api`. Other modules remain behind their existing repositories.
- `VITE_API_BASE_URL` is the trusted API prefix (default `/api`). Serve it with the same
  frontend origin or a deliberately restricted cross-origin deployment; never derive it
  from a query parameter, user profile or browser storage.
- `VITE_OIDC_ISSUER` and `VITE_OIDC_CLIENT_ID` identify the configured Keycloak public client.
  Register the exact frontend origin's `/login` redirect and Web Origin. Require standard
  Authorization Code flow and PKCE S256, not implicit flow, password grant or a client secret.
  The authorization response must include its issuer (`iss`). HTTPS is required; the explicit
  `VITE_OIDC_ALLOW_LOOPBACK=true` development option permits HTTP only on loopback hosts.
- No real user, credential, production bootstrap or identity-provider change is performed
  by this implementation. A deployment operator configures its separately trusted provider.

The existing enterprise-login action initiates PKCE through the browser's Web Crypto API.
State and one-use verifier are kept in sessionStorage, valid for ten minutes, and removed
before exchange; callback origin/path, issuer, state, age and duplicate parameters are checked.
Code/state leave the URL immediately. Access tokens remain in memory only. The approved
[DEMO-15 CR](../tasks/CR-DEMO-15-SILENT-RENEWAL-001.md) additionally permits one tab-private memory
refresh token, with bounded singleflight renewal and same-Human platform verification before replacement.
No credential enters persistent browser storage. ID tokens remain limited to the separately approved
private, bounded logout hint; neither ID/refresh claims nor account labels establish platform authority.
The backend's verified session determines the stable Platform User and rejects Service identities.
Same-Human renewal retains identity generation and mounted inputs. Failed natural expiry stops protected
operations, clears credentials/secrets and retains only ordinary current-page input for explicit handling;
it does not automatically navigate. Explicit logout/account/subject changes clear all old content.
Reload still requires authentication; no credential or ordinary draft is recovered from persistent storage.
These are approved target rules; DEMO-15 implementation/deployment evidence is tracked separately.
References: [Keycloak browser guidance](https://www.keycloak.org/securing-apps/javascript-adapter)
and [PKCE S256](https://www.rfc-editor.org/info/rfc7636/).

## Contracts and controls

`AccessService` owns typed session, decision, finite catalog and versioned role-policy calls.
`HttpRepository` attaches the same in-memory bearer to existing S1 contracts. A current-credential 401
invalidates authentication; a late old-credential 401 cannot clear a verified replacement. Both 401/403
still propagate as permission failures and never trigger write replay. The preview actor in browser storage is never
sent as a trusted subject. Command decisions are not cached; hints refresh on focus and every
ten seconds and successful real mutations invalidate hints immediately. Actual commands
always recheck, regardless of a temporarily stale enabled button.

`RoleAdministrationService` adapts S1 roles (`active` → display `enabled`) and separately typed
Human assignment histories. It accepts real records and UUIDs only. The role picker loads
the protected minimal Human User directory; absent names/phone/profile attributes remain
absent and are never filled from matching Mock records. Additive assignment returns per-item
results; revoked assignment history is retained. Lifecycle commands preserve role metadata.

The real platform-role matrix enables only its existing `组织与安全` view/edit cells. The
impact dialog enumerates the exact finite platform read/write actions before confirmation.
No synthetic menu ID, `role.manage`, future catalog action, Business action, publication or
audit-export permission becomes a grant. New roles have no default policy or members.
Existing rules in one explicit environment (including TEST) retain that environment in both
the impact review and submitted rules; empty roles retain the existing visible `default`.
Explicit DENY rules and untouched policies survive replacement. Optimistic `expected_version`
rejects concurrent changes and preserves the draft. Policies with narrower scope, explicit
resource IDs, multiple environments or Business context make this simplified matrix read-only;
it cannot flatten those rules. Current-set responses contain only active revisions; historical
disabled revisions are not submitted again. Last-administrator retention is server-enforced,
not a frontend flag. Business policies require their Business/version context and are not
authored in the global Business Role catalog.

## Remaining contract boundaries

- User list/detail now support stable ID/lifecycle facts; profile name/phone editing remains
  a separate Backend gap. Identity-provider/binding list and Organization/root list gaps
  remain in their existing Mock/Hybrid repositories.
- Role name/description updates, bulk-import transactions, Business runtime references and
  the complete menu/permission catalog outside S1 are not fabricated. Explicit API mode
  keeps those operations read-only/unsupported; default preview retains its full experience.
- Policy audit/version is real API evidence; the existing Audit Center preview is not relabeled
  as a complete real Audit Center implementation.

## Validation seams

Public Access Service, HTTP Repository, Role Administration Service and PKCE login operations
exercise expiry, no fallback, stable Human IDs, allow→deny revocation, malformed responses,
exact DTO mapping, policy version conflict, explicit DENY preservation, scope preservation,
unknown future-action exclusion and state/issuer/origin/replay rejection.

The existing unsupported-endpoint regression now uses the still-missing provider list rather
than the newly approved Human User list. Its no-request and no-fallback assertions are retained;
a new test verifies the real minimal Human directory and rejects Service Identity DTOs. No
backend S1-01/02/03 test is changed. Browser-visible/direct-API acceptance and final command
results belong in the owning S1 task evidence, not an assumed pass from these unit tests.

### Verified frontend checkpoint

- 57 test files / 240 tests PASS; lint, typecheck and production build PASS.
- Existing Mock production-preview browser guard: 29 PASS; negative guard self-test: 1 PASS.
  The isolated loopback preview was stopped after the run. Reports and 19 page screenshots
  remain ignored under `.local/frontend-f9-antidrift/` (2026-09-22 09:00–09:01 UTC runs).
- Platform-role and Business-role Mock screenshots were visually inspected after the run;
  the existing page hierarchy, matrix, action placement and shared shell remain intact.
  This is not new human visual approval. Real-role browser evidence is recorded below.
- Existing large-chunk warning remains: main 890.47 kB / gzip 253.40 kB, BPMN 575.08 kB /
  gzip 165.69 kB. No dependency, font, asset or animation library was added.

### Real browser acceptance procedure for the owning Epic

Build an isolated API/Hybrid frontend variant, using a trusted synthetic OIDC issuer and the
disposable S1 PostgreSQL-backed API. Enter through the existing login button, follow the real
PKCE redirect and callback, and let `/access/session` resolve the seeded Platform User. Do not
inject internal React state, window tokens or a production test bypass. The synthetic issuer
must validate the verifier and provide the same externally verified token facts to the backend.

Verify an authorized Human can create a real role and read it back; denied Humans see disabled
create/assignment/policy controls, and direct HTTP attempts using the same bearer are denied.
Revoke/disable through the real public backend boundary, then recheck the next UI command and
direct request. Confirm no Mock data changed and no 401/403 became success. Inspect restricted
and allowed role screenshots plus keyboard/dialog behavior; record exact policy versions and
safe trace metadata, not real credentials. Leave generated browser evidence ignored.

### Executed real browser acceptance — 2026-09-22

`tools/access-control-browser.mjs --initialize-disposable-db` and its test-only Python server
exercise that procedure using the same public PKCE/session, Role API, Casbin adapter and
PostgreSQL repositories. The external IdP is synthetic; there is no production authentication
bypass, real Keycloak browser acceptance or persisted real credential. Supply the dedicated
`S1_TEST_DATABASE_URL` and existing `PLAYWRIGHT_MODULE` path; the local harness uses installed
Microsoft Edge. It rejects non-disposable targets, URL/ambient libpq overrides and occupied
loopback ports. The ignored frontend build has isolated configuration; its server/browser
processes close after each run. Run serially with other S1 database tests.

Result: **7/7 PASS**, four one-use PKCE exchanges, 82 real verifier introspections, no page
errors. Visible role creation persists in PostgreSQL; read-only controls and direct HTTP
agree on denial; revocation blocks the next submission in an already open form; Service
Identity fails Human UI login and platform management. Five screenshots were visually
inspected with no white screen or text overlap. Generated report/screenshots remain ignored
under `.local/access-control-browser/2026-09-22T10-03-24-074Z/`.

The first browser run exposed a role-page first-render null dereference. Two public rendering
regressions reproduced it before the explicit existence guard was added. Both now pass; no
layout, authority rule or test assertion was weakened to obtain the browser result.
