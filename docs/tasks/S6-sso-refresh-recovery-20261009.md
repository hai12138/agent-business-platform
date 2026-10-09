# S6 — restore SSO after ordinary page refresh

Status: **PASS_WITH_LIMITATIONS** — implemented and independently reviewed; actual Human
SSO/logout acceptance remains pending.

## Authority and start gate

Human refresh report `Sentinel_fe45c5a0a0e08191bcec76e689517ab4` at 2026-10-09 09:38 UTC
and the coordinator's explicit repair instruction authorize fixing refresh/new-tab recovery
while preserving explicit logout/account switching. This is a bounded authentication bug
repair, without persistent tokens, new identity authority or IdP configuration changes.

Branch: `codex/s6-c5-runtime-20261008`; entry checkpoint: `6aef663` (model form usability),
with approved private logout-hint lifecycle at `489263e`. Sources: `AGENTS.md`, baseline
README, `CONTEXT.md`, protected `PROJECT_STATUS.md`, Architecture/Access/UI/Frozen UI/Execution
baselines, ADR 0003, identity contract and frontend mapping, and
`CR-S6-AUTH-LOGOUT-001-id-token-memory.md`. P0 > P1 > P2 > P3 > P4 > P5 remains controlling.

## Cause and implementation

The bearer is intentionally memory-only, so a fresh document reaches the verified login
gate. Its Code+S256 preparation previously always included `prompt=login`, forcing fresh
authentication despite an existing IdP SSO session. Ordinary restoration now omits `prompt`
and lets the same configured IdP decide whether credentials are required. It still performs
a new authorization round trip, code exchange and current Human verification before entry.
No token is recovered from browser storage, and `prompt=none` is not forced.

The login view captures explicit logout intent before callback URL cleanup. That intent or
the current shared pause still forces `prompt=login`, including after another tab resumes.
An explicit request supersedes an in-flight ordinary preparation instead of losing its
authentication requirement to singleflight. The initial recovery text no longer incorrectly
calls an ordinary document reload a session error.

Independent review identified two storage interleavings, both repaired and regression
tested: logout between epoch/pause reads rejects preparation; logout between Human
verification and pause acknowledgement rejects completion. Successful verification writes
`resumed:<captured epoch>` into the existing nonsecret pause key, then rechecks the current
session. It cannot erase a newer logout marker. Legacy `true` pauses remain supported.
An epoch mismatch fails closed. This initial checkpoint added no storage key, secret or
backend session. The later retry correction below adds only nonsecret tab-local intent.

PKCE/state/issuer/exact redirect, single-use callbacks, time limits, current Human checks,
cross-tab epoch/generation fences, native IdP logout and private bounded ID-hint memory
remain enforced. Rejected/expired SSO callbacks stay signed out with explicit retry.

Changed code/tests: `oidc.ts`, `oidc.test.ts`, new `oidc.sso.test.ts`, `RealLoginView.tsx`,
and `RealLoginView.test.tsx`. The logout CR clause above is clarified, not expanded.

## Validation

- Focused authentication/lifecycle suite: **120 tests / 6 files**, PASS.
- Full Web suite: **1266 tests / 111 files**, PASS; nonincremental TypeScript, scoped ESLint
  and Vite production build PASS (existing chunk-size advisory only).
- Independent read-only review: no confirmed P0/P1/P2; isolated execution of actual current
  source also verified both hostile storage interleavings and explicit-force singleflight.
- Actual isolated Mac Chrome **154.0.8037.99**, using production React auth modules and only
  synthetic loopback IdP/API: **8 groups PASS**. Reload/new-tab reuse the synthetic HttpOnly
  SSO cookie and restore the product path; native logout uses POST body rather than URL;
  real storage events clear other tabs; logout refresh/back/forward stays paused; a previously
  displayed logout page still forces authentication after another tab resumes; expired SSO
  and callback rejection do not loop; delayed token and Human responses cannot revive a
  logged-out session. Zero uncaught page errors, no synthetic tokens in URLs/Web Storage.
- Chrome evidence records **12 authorization, 3 logout and 28 Human-session requests** and
  source hashes matching the tested files. Its synthetic browser and services were closed.
- Anonymous certificate-verified public module reads from the already running local
  acceptance instance at **2026-10-09 09:53:52 UTC** returned HTTP 200 with all new recovery,
  forced-authentication and epoch acknowledgement markers. No cookie or credential was read.

Generated evidence remains ignored: `sso-{focused2,web,types,lint,build}.result.json`,
`sso-public-delivery.json`, browser `browser-result.json`, four screenshots and browser
README. Baseline validation, full diff whitespace checks and protected hash checks complete
the local checkpoint; no generated evidence is staged.

## Boundaries and next ready

No permission/grant, contract, migration, dependency, runtime admission, Provider call or
external notification changed. Existing shared TEST role membership remains as confirmed
by the Human. The requested separate resource-specific model credential/test authority is
not granted by this fix; permission alone would not establish model execution admission.
Original 41 protected paths, 42 dirty snapshots, 9 archives, 5 locks and 2 backups remain
preserved. No push or PR; no real password, cookie, token or API Key was inspected.

Synthetic Chrome proves the product control flow, not actual Keycloak cookie policy or
Human visual acceptance. Next ready: Human verification of ordinary refresh/new-tab return,
one-click logout, explicit account switch and expired actual SSO. No unresolved source
conflict; broader V1/Calendar/model execution gates are unchanged.

## Fixed-checkpoint retry review and correction

An independent review of `8f09ef1` subsequently confirmed P2: tab A explicitly leaves
logout with `prompt=login`; tab B successfully resumes and clears the shared pause; A
returns in a new document with `access_denied`; retry loses A's original force intent
and can reuse B's SSO. The coordinator explicitly requested correction without token
persistence or identity-service setting changes. The five-permission helper is already
isolated in `58936ef`; this repair changes only OIDC/tests and this record.

The repair preserves `abp.oidc.login.force=true` in this tab's sessionStorage whenever
forced authentication starts. It contains only a boolean, not an account, token, code or
credential. The pending PKCE record also records the boolean force flag. Error callbacks,
failed token/Human checks, cleanup, refresh and cancellation cannot silently downgrade
the intent. Login entry pauses for it after an error-page refresh. A successful current
Code+S256 exchange and Human verification clears the flag only when that exchange was
forced; ordinary successful restoration cannot clear unrelated intent.

The first repair attempt exposed a second P2 during independent synthetic execution:
another logout could interleave with removal of the flag, then a later tab could resume
the shared epoch. Although the old callback was rejected, its tab intent had been erased.
The final correction restores the original true flag if this completion released it and
then failed its current-attempt/session/epoch fence. A completion that never released the
flag does not restore it: an old failed response arriving after a newer successful login
cannot unnecessarily pause that new login. Neither case changes a newer bearer.

Final production `oidc.ts` SHA256:
`073781b40a587ae65f859c601cf139919369925624f53a52ad1f34788dc6faeb`.
The original fixed-checkpoint reproduction is integrated into `RealLoginView.test.tsx`;
`oidc.sso.test.ts` adds error/token/Human rejection across new documents, marker cleanup
competition followed by another successful tab, successful recovery and old-failure
isolation. Existing assertions remain, with the rejected preparation now explicitly
requiring absent PKCE state and only the nonsecret force flag.

Final validation: **1308 tests / 113 Web files**, including **128 focused authentication
tests / 6 files**, PASS. Nonincremental TypeScript, scoped ESLint, Vite build, baseline
and diff validation PASS. Independent read-only execution of actual source confirms both
P2 cases and the late-old-failure refinement; no remaining confirmed P0/P1/P2. Final
anonymous verified-TLS running-module probe at **2026-10-09 10:14:03 UTC** returned 200
and all marker, pending-intent and `releasedForce` checks.

Actual Chrome at 10:08:51 UTC passed the new-document rejection/retry, error-refresh pause
and success-then-ordinary-SSO chain, with 7 authorization, 1 logout and 15 Human-session
requests. That evidence matches the preceding source `20bcfea8...`, before the final
three-line `releasedForce` narrowing. The attempted final-source browser repeat did not
execute: automatic approval review applied the earlier no-browser constraint and rejected
the launch. No alternate entry was used. The final refinement has unit/independent VM
coverage, not a claimed final-source browser pass. Prior evidence is retained under ignored
`sso-retry-browser-20261009`; final aggregates use ignored `sso-final-*` records.

## Refresh and one-click logout: exact boundary

A new document intentionally has no old ID-token hint. Normal SSO recovery still performs
a fresh code exchange. If its response supplies a well-formed opaque ID token, current
Human verification installs that new private hint for the newly accepted session; a
following product Exit sends it by native same-issuer POST. An added regression constructs
a fresh token store/OIDC instance, obtains a different synthetic ID token through the
ordinary no-prompt exchange, and verifies one click posts that new hint without a GET
fallback, network retry, URL secret or browser-storage secret. Refresh itself therefore
does not inherently require a second logout confirmation after successful recovery.

Fallback remains required when no usable hint exists: logout before verified recovery,
absent/malformed ID token, expiry at the earlier of bearer expiry or the approved five-minute
cap, cancellation/replacement/401/cross-tab logout, or issuer/client/redirect mismatch.
The no-hint path delegates confirmation to Keycloak; whether a page appears also depends
on its current cookie/session. Even a supplied hint may lead to native confirmation/error
if the IdP rejects it or its session differs. Native-submit failure is not blindly retried.
These are retained security boundaries, not a promise that every logout needs one click.

No new token storage, refresh-token use, confirmation/CSRF suppression, Keycloak setting,
permission, API, migration or dependency change is needed for the normal recovery path.
Actual Keycloak new-token issuance and Human one-click behavior still require real-service
acceptance; synthetic responses are not evidence of that service state. Protected work and
all broader release gates remain unchanged.

## Authorized final-source Chrome repeat

After the prior refusal, Human `Sentinel_2df0681211ec8191b2c340877345e0c3` explicitly
approved an isolated Mac Chrome synthetic regression at 2026-10-09 10:21 UTC, without
existing profiles, real credentials/API Keys or Provider traffic. The same formerly blocked
call was retried once and passed at **10:23:21 UTC**, using final checkpoint `8bc55e4`.
All four recorded source hashes were verified unchanged, including the final `oidc.ts` hash
above. Seven authorization, one logout and fifteen Human-session requests, zero browser
exceptions; forced retry, error refresh pause and subsequent ordinary SSO passed. Earlier
evidence was retained, and temporary Chrome/services closed. This closes the final-source
synthetic browser limitation; actual Keycloak/Human acceptance is still separate.
