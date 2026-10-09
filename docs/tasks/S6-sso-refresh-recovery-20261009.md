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
An epoch mismatch fails closed. No new storage key, secret or backend session was added.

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
