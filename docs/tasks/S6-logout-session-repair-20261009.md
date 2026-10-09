# Product logout and account switching — 2026-10-09

Status: **PASS_WITH_LIMITATIONS** for the bounded code/test checkpoint; Human Keycloak
logout and account-switch acceptance are pending. Branch `codex/s6-c5-runtime-20261008`.

## Authority and sources

The coordinator relayed the Human's 08:40 UTC report: exit retained automatic SSO and
prevented switching accounts. Approved scope is existing authentication code repair and
synthetic/isolated validation, not new identity-security settings or redirect authority.
Read AGENTS, baseline README/Access/Architecture/Execution, ADR0003, existing access
contract, F9 login mapping/theme boundaries and the real-product repair record. P0 >
formal Figma > contracts > production code > fixtures applies. Preserve original
protected41/dirty42/archives9/locks5/backups2. No Human credential/session inspection,
browser automation, Provider call, notification, bootstrap change, push or PR.

## Confirmed root cause and configuration

`endPlatformSession` previously only cleared the in-memory bearer and current-tab PKCE
attempt. There was no IdP logout invocation, persistent logout pause or cross-tab signal.
A fresh `/login` automatically started PKCE; a still-active IdP SSO session could complete
it without credential entry. That is a fresh authentication through surviving SSO, not
proof that an old access token was reused. The backend has no separate persisted product
session or revoke route: `KeycloakIntrospectionVerifier` introspects every request with
no cached success. Clearing the frontend cannot invalidate a previously issued bearer.
Refresh/ID tokens returned by login are discarded; no refresh loop exists.

The pinned [Keycloak 26.7.4 LogoutEndpoint](https://github.com/keycloak/keycloak/blob/26.7.4/services/src/main/java/org/keycloak/protocol/oidc/endpoints/LogoutEndpoint.java)
accepts RP-initiated logout with client ID and a validated post-logout redirect. With no
ID-token hint and an existing cookie it retains native logout confirmation and CSRF
session-code checks. This ends the current SSO session, potentially including clients
attached to that same session; it is not a realm/all-device administrator logout.
The [introspection implementation](https://github.com/keycloak/keycloak/blob/26.7.4/services/src/main/java/org/keycloak/protocol/oidc/AccessTokenIntrospectionProvider.java)
checks token/session validity. Neither source inspection nor anonymous HTTP proves a
particular Human bearer was revoked.

Actual anonymous verified-TLS probe at **08:44:25 UTC**:

| post_logout_redirect_uri | Actual response |
| --- | --- |
| `https://localhost:19443/login` | 302 (accepted) |
| `https://localhost:19443/unapproved-logout` | 400 |
| `https://example.invalid/login` | 400 |

Evidence: ignored `logout-redirect-public.json`. No cookies, user tokens or session were
sent. The repository initialization example does not set an explicit post-logout attribute;
its omission does not override the observed acceptance in the current service. No client,
realm, issuer, origin or redirect setting was changed. No new security configuration
approval is currently required for this exact return URL. No wildcard or `+` is added.

## Implemented boundary

- Explicit product exit clears local identity immediately, invalidates login attempts,
  writes only a random non-secret origin logout epoch/pause, then navigates to the fixed
  issuer's native logout endpoint with client ID, exact `/login` return and random state.
  There is no access/refresh/ID token in the logout URL or browser storage.
- Native confirmation remains owned by Keycloak. Its return is single-use, bounded to
  the configured origin/path/client/issuer and a ten-minute pending record. Reject extra
  parameters, repeated state, tampering, stale/future records and replays. Scrub the URL
  before processing; failed/abandoned logout does not claim IdP success.
- A logout pause survives navigation/new tabs. Re-entry waits for explicit Human action;
  every new PKCE request uses `prompt=login` so credentials can be changed. Successful
  current Human verification clears the pause. Existing state/issuer/S256 checks remain.
- Other same-origin tabs clear identity on a storage event. Pending digest/exchange/session
  checks also compare the shared epoch, so delayed event delivery cannot restore an old
  callback's bearer. Replacement-session and policy-refresh safeguards remain intact.

## Validation and actual limits

- **1189 Web tests / 106 files passed**, including 27 new logout/account-switch cases.
- Nonincremental TypeScript, scoped Web ESLint and production build passed; existing large
  chunk advisory remains. **84 Python auth/HTTP/PG tests passed**; Ruff passed.
- New backend test uses real application middleware, current platform bindings and the
  isolated ARM test database, with a synthetic HTTP introspection provider. A bearer that
  previously read session/roles receives **401** for session/read/create after active=false;
  the denied create persists no role. It does not simulate a successful real Keycloak logout.
- Initial Python run was sandbox-blocked from opening loopback sockets; the bounded local
  rerun with approved execution passed. No assertion was weakened.
- Human must complete native IdP confirmation and verify account switching. Actual signed-in
  Keycloak access/refresh invalidation has not been exercised with a disposable IdP identity;
  no claim is made about the Human's current token. No browser/visual acceptance was run.
- Actual public delivery at 08:54:15 UTC confirms all three changed modules return 200;
  anonymous native logout returns exactly `/login` with one matching state and no other
  parameter. Evidence: `logout-public-delivery.json`. This proves delivery/redirect wiring,
  not a signed-in session termination.
- No backend public contract, persistent schema, dependency, permission action or setting changed.

## Approved grants and safe handoff

At **08:41 UTC**, Human message `Sentinel_10a267aa86c08191855ec7bb21493f06` explicitly
approved P1–P4 plus P5: exactly 25 Platform ALLOW TEST policies for `local-access-admin`
in a separate product role. P1 business_definition create/all and read/update/propose/
confirm/bind/freeze/self_owned; P2 agent_definition read/create/update/freeze/all;
P3 model_registry read/create/update/disable and model_policy read/create/update/all;
P4 knowledge_asset read/create/update/ingest and file read/create/all; P5 plugin_manifest
read/all. No tester/bootstrap/PROD/publish/credential/use/Provider execution expansion.

**Not applied.** Current tooling has existing Human-authenticated role/policy APIs, but
no approved non-bootstrap offline grant entry. Do not forge a Human identity or extract
its bearer. A new, uncommitted `local-product-grants.ts` draft prepares a finite existing-API
operation for the Human's own signed-in local product session. It typechecks, but still
needs dedicated tests/review and a verified target ID before delivery or execution. It
retains partial role history on uncertain failure and includes scoped revoke/disable rollback;
import alone has no side effect. No actual allow/deny matrix or grant audit exists yet.
The parent requested this immediate safe handoff before completing that draft.

P2 synchronous-read correction is separately committed as
`1e4bb498e361df637aa4bdfc14dc402dca21d61c`, with 1162 tests and all protected hashes intact.
Next ready: review this logout checkpoint; Human native logout/account-switch acceptance;
finish/test the finite 25-policy helper, then Human submits through their own session and
verify current allow/deny/audit/rollback evidence. Stop here per coordinator's immediate handoff request.
