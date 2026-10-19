# CR-S6-AUTH-LOGOUT-001 — volatile ID-token hint for one-click logout

Status: **APPROVED — implemented; real one-click Human acceptance pending**.

2026-10-19 amendment: approved [CR-DEMO-15-SILENT-RENEWAL-001](CR-DEMO-15-SILENT-RENEWAL-001.md)
supersedes only the refresh-discard/no-refresh-loop and natural-expiry navigation boundary below.
The original ID-token hint purpose, lifetime, logout/CSRF/account-switch safeguards remain unchanged.
This historical implementation record does not itself claim the new renewal has been implemented.

Explicit Human approval: `Sentinel_19d5d6596f848191bcd571e0281566a9`, 2026-10-09
09:19 UTC, “批准” in response to this exact volatile-memory/same-Keycloak POST scope.
Implementation and evidence: `S6-logout-hint-and-access-diagnosis-20261009.md`.

Human message `Sentinel_43df4ef732a88191b5d037a941f309b0` confirms full logout works but
requests that one product Exit click complete the ordinary logout. The coordinator permits
code repair but explicitly requires confirmation before adding token storage. Existing
`f9cee97` discards ID/refresh tokens and sends client ID plus exact redirect/state, so
Keycloak correctly requires native confirmation for an authenticated cookie.

## Exact requested difference

Approve retaining **one opaque ID token only in private volatile JavaScript memory** after
successful Code+S256 exchange and current Human platform verification. Bind it to the
accepted identity generation, configured issuer/client, logout epoch and bounded expiry.
Clear it on expiry, failed login, account/session replacement, cross-tab logout, cancellation
or use. No local/session storage, IndexedDB, URL, log, telemetry, copied output or repository
material contains that token. The agent never inspects an actual user's token. Refresh
remains discarded; there is no refresh loop or new backend session/persistence.

On explicit product Exit, consume the matching memory hint and submit a native top-level
form POST to the same trusted issuer's existing `/protocol/openid-connect/logout`, carrying
`id_token_hint`, `client_id`, the already accepted exact post-logout `/login` URI and fresh
single-use state. The hint is in the transient POST form/body, not the query URL. No generic
transport/export accessor exposes it. Keycloak validates its signature, client and session.
No global confirmation/CSRF setting, authentication flow, redirect/origin scope, API contract,
permission, schema or dependency changes. The current exact return URI is already verified.

Normal matching sessions should finish with one product click. Missing, expired or mismatched
hints retain Keycloak's native confirmation/error fallback; never suppress it or force a
logout of a different session. Same-SSO client impact remains clearly stated. Do not revoke
all user/device/realm sessions. Existing local clearing, shared epoch, state expiry/replay
protection and server introspection remain mandatory. Explicit logout re-entry/account
switching retains `prompt=login`; ordinary refresh/new-tab restoration may reuse the existing
SSO session without forcing fresh credentials. The separately requested refresh repair and
its race checks are recorded in `S6-sso-refresh-recovery-20261009.md`.

## Validation and rollback

Use synthetic token strings for lifetime, expiry, session/issuer/client replacement,
late-response, cross-tab, form-target/method and no-URL/storage/logging tests. Run full Web
suite, type/lint/build, backend introspection negatives and protected-hash checks. Verify
actual served code without credentials. The Human performs the final real one-click logout
and account-switch check; no tool extracts their token or cookie. Real IdP old-token rejection
requires a separately controlled disposable identity test or Human evidence, not a claim
from frontend cleanup. Rollback removes the memory hint/POST path and restores the existing
native-confirmation flow, preserving data, grants, issuer and redirect configuration.

Approval covers only this volatile ID-token lifecycle and same-IdP POST hint path.
The already approved 25 TEST policies are independent and require no repeat approval.
