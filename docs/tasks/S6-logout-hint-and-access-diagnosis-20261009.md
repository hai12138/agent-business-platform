# S6 — approved logout hint and actual access diagnosis

Status: **PASS_WITH_LIMITATIONS**. Branch `codex/s6-c5-runtime-20261008`, base `b1f90c2`.
Sources: AGENTS; baseline README/Architecture/Access/UI/Frozen UI/Execution; ADR0003;
CR-S6-AUTH-LOGOUT-001; existing logout and approved-product-TEST task records.
Preserve original protected41/dirty42/archives9/locks5/backups2. No browser, Human
credential inspection, paid provider call, external notification, bootstrap edit or push.
The parallel model-form change remains in its own worktree and is excluded here.

## Approved logout implementation

Human approved the precise volatile ID-token difference at 09:19 UTC on 2026-10-09,
`Sentinel_19d5d6596f848191bcd571e0281566a9`. OidcLogin now retains one opaque hint in
an ECMAScript private field only after the current platform Human verification succeeds.
It binds session generation, epoch, issuer/client/redirect and token-response time; expiry
is the smaller of access lifetime and five minutes. Timer and consumption checks enforce
expiry. Session replacement/clear, cancel, failed/new login and cross-tab exit clear it;
policy recheck does not replace identity. Refresh token remains discarded.

Product Exit consumes before cancel, clears the bearer and broadcasts epoch, then submits
native top-level URL-encoded POST to the validated fixed Keycloak logout endpoint. Hidden
fields are removed/emptied synchronously after native submit, including submit failures.
The hint has no public getter, URL/query, persistent storage or generic transport path.
Missing/stale hints use the existing native confirmation flow. Invalid or cookie-session
mismatched hints remain Keycloak-owned rejection/confirmation; no CSRF setting changed.
Existing state/issuer/PKCE and backend introspection/audience checks remain. There was no
frontend nonce or ID-token claim validation before this change; this opaque logout hint
adds neither identity authority nor a new JWT verification stack.

Pinned source: [Keycloak 26.7.4 LogoutEndpoint](https://github.com/keycloak/keycloak/blob/26.7.4/services/src/main/java/org/keycloak/protocol/oidc/endpoints/LogoutEndpoint.java),
signature/token-type/client verification, cookie session comparison, exact return URI
validation, POST delegation; [RP-Initiated Logout](https://openid.net/specs/openid-connect-rpinitiated-1_0.html).
Rollback is a normal code reversal to native confirmation; no database or identity
configuration reversal is needed.

Validation: **1237 Web tests / 109 files**, 100 targeted auth tests, nonincremental tsc,
scoped ESLint and build passed. ESLint initially identified an unused final local-string
assignment; removed without changing private-field/DOM cleanup. **84 Python authentication
and HTTP/isolated-PostgreSQL logout regressions passed**, with synthetic identities only.
Independent read-only review found no confirmed P0/P1/P2; diff check passed. At 09:29:11
UTC a verified-TLS public probe confirmed three running modules, native anonymous POST
302 to exact `/login` plus matching state, invalid synthetic hint 400 and foreign return
URI 400 without redirect. Evidence remains ignored under `logout-hint-*`.

Real signed-in one-click navigation/account switch still needs Human acceptance. These
synthetic tests and anonymous requests do not prove old real bearer revocation. The login
copy retains same-SSO-client impact and possible confirmation after refresh/state change.

## Priority 403 diagnosis — actual named Human state

At **09:29:56 UTC**, a READ ONLY transaction on the dedicated current platform database
confirmed the original verified named bindings exactly; target is `local-access-admin`,
not the tester. Stable IDs remain in ignored operator evidence. Current policy version is
**1**; the dedicated approved-product role does not exist; target has **zero product
policies**, original **46** management actions; tester has **zero** Platform roles.
All **25** approved product policies are therefore missing, not partially installed.

Actual recent target decision evidence: `business_definition/read` denied four times,
`no_matching_allow`, last 09:20:07 UTC. This corresponds to the existing `/v1/businesses`
read boundary used by Business views and Dashboard reads; audit stores resource/action,
not the originating browser page, so it does not establish every reported 403 route.
At 09:29:52 UTC `platform_role/read/create/update`, `permission_policy/read/update`,
`platform_role_assignment/read/assign`, and `platform_user/read` were allowed. Thus the
existing authenticated role page and helper's required administration actions are not
blocked by missing product grants. No role-create submission is inferred from advisory
ALLOW: no dedicated role actually exists. No new grants, hidden SQL or borrowed session
were used during this diagnosis. No evidence currently supports stale backend cache.

The DEV-only existing role-page query entry is loaded independently of product-directory
reads, validates the configured local origin/realm/client and current exact Human, then
uses existing Role/Policy APIs. Latest serving evidence already confirms these modules.
The Human's exact approved link opens its review. Required single step: click
**提交已批准的 25 项 TEST 权限** once. Success reads **25 项策略与唯一目标成员一致**, plus role,
assignment and policy version and actual decision rows. If an uncertain/error result
appears, retain it for readback; do not repeat blindly. Approval itself is not submission.
Next ready: verify actual policies/assignment/audit after Human submission; finish parallel
model-form UI review. Do not promise every product workflow becomes authorized: SELF_OWNED,
Business gates, key authority and provider execution remain separately enforced.
