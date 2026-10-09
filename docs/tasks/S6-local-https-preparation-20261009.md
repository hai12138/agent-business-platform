# Local HTTPS and identity preparation

Status: **engineering preparation PASS_WITH_LIMITATIONS; bounded initialization approved**.
Branch: `codex/s6-c5-runtime-20261008`; starting checkpoint `fb54904`.
Authority: CR-S6-LOCAL-MODEL-001 A1+A2+A3 and CR-S5-RMD-001 A3. The
operator decision packet records actual resource/trust/identity/grant gates.

Sources: AGENTS, canonical README/Source-of-Truth order, CONTEXT and protected
historical PROJECT_STATUS; V1 reuse-first/S6/S7 plans, active Provider/credential
records and approved CRs; architecture/access/dependency/execution baselines;
existing Keycloak/OIDC, identity/bootstrap, role/policy, Analyst and model contracts.
The current task owns these preparation files. All earlier protection exceptions
and preserved files remain governed by the retained checksum manifest.

The explicit `tools/arm64_dev.py` entry has separate local-acceptance plan/start,
API, Web, migrate and initialize operations. Default preparation plans never read
new service secrets, contact Keycloak, create resources or grant permission. Actual
start/migrate/realm/binding operations require a distinct project-bound, unexpired
operator record. The record fields are `action`, `project`, `approved_by`,
`approval_reference`, `expires_at`; action names are printed by the plan or named
in the corresponding source. No service start has been executed here.
On 2026-10-09 at 01:59 UTC the Human approved the five loopback ports, new
volumes, process-local CA, named accounts and exact TEST authority described in
the operator packet. At 02:04 UTC the Human retained the HTTPS/trust route.
Browser CA import and Human passwords/API Keys remain Human actions. Chrome
trust isolation is being verified before selecting the browser; neither macOS
system nor user Keychain trust changes are authorized. Paid Provider calls remain
separately gated. This approval does not enlarge the engineering scope.

Implemented boundaries:

- Fixed loopback origins/ports and fresh project/network/volume checks. Only existing
  ARM image pins, no pull or automatic cleanup. Keycloak uses the launcher's non-root
  host UID with image GID 0; private-key ownership/mode remains unchanged. Actual
  Docker Desktop UID mapping and TLS readability are still unverified.
- Python rejects `SSLKEYLOGFILE`, even empty, before TLS/private-key access. API
  uses an actual isolated Python child with a closed environment; inherited libpq
  overrides are rejected, optional integration/worker/debug/proxy settings excluded.
  Node starts with a closed environment before importing Vite. No TLS bypass.
- Selected TLS files must be distinct regular non-symlink files outside the Web
  tree; private key must be owned by the current user with no group/world bits.
  Vite has no general public directory, only the 23 existing asset names; symlink,
  traversal and unlisted requests are rejected. Proxy uses verified localhost TLS,
  loopback IPv4, no redirects, fixed errors and private/no-store headers.
- A fixed manifest verifies 61 existing migration texts before connecting, then
  installs all in one transaction only into a fresh platform schema. No 0060 or
  wildcard migration. Hashes cover normalized UTF-8/LF without rewriting old SQL.
- Keycloak preparation uses fixed loopback TLS and supported Admin endpoints.
  It creates only the reviewed fresh realm and two named accounts, collects no
  Human passwords, and resolves exact enabled non-service usernames to distinct
  generated subjects. Existing/ambiguous state stops rather than adopting it.
- Platform initialization atomically binds both Humans and invokes the existing
  one-time bootstrap for `local-access-admin` only. The tester remains ungranted.
  The 11-action tester plan uses exact Registry/Policy IDs and existing scopes.
  Applying later model/configuration grants is an explicitly approved existing
  policy operation, not an extension of bootstrap.

Evidence so far: **93 Python tests + 43 subtests PASS**, **4 Web configuration
tests PASS**, strict mypy on **11 source files PASS**, scoped Ruff, application
TypeScript and Web configuration ESLint PASS. Actual
PostgreSQL testing created a new synthetic database on the already authorized
55433 ARM test server: injected mid-migration failure rolled back, the full 61-file
snapshot installed atomically, repeat installation refused, two synthetic Humans
bound and exactly 46 administrator actions granted to only one Human; repeat
binding refused with state unchanged. The new test database is retained in ignored
evidence. No manual 55434/55435 database or Keycloak was started or contacted.

The dedicated Vite configuration uses normal Node ESM (`.mjs`). The approved lock
does not contain Node TypeScript declarations; no dependency or handwritten stub
was added. Its syntax/runtime behavior is checked directly, while application
TypeScript validation remains unchanged. This is not a claim of static typechecking
for that JavaScript configuration. Full browser/TLS/login/visual acceptance is pending.

Independent review identified an outer API CLI path-check bypass: resolving a
symlink before dispatch hid its original kind. The parent now validates the input
before creating the isolated child; the child validates again. Direct non-isolated
`--serve` is rejected. Three outer-entry tests cover normal dispatch, symlink
rejection before subprocess creation and direct non-isolated rejection. The
`SSLKEYLOGFILE` P1 is closed in code and negative tests, including an empty value;
no TLS context or private-key read occurs on rejection.

Follow-up independent read-only review found no confirmed P0/P1/P2. The browser
check found no Firefox dependency and verified official Chromium profile-local
user certificate storage; the operator packet now explains its exact boundary.
No browser was opened and local menu/import/chain validation remains pending.

Execution checkpoint 2026-10-09: approved new CA/server certificates were generated
under ignored local state (RSA 3072, CA 30 days, server 7 days, localhost SAN).
A process-only bundle preserves the Python runtime's 128 ordinary roots plus the
new public CA. Socketless ordinary TLS chain/hostname/expiry verification passed.
Public CA SHA-256: `87f8e507d72e3d22bf82e49581d8a5b3847cd60f749ec4c35f02d7587e980221`.
Neither browser nor system/user Keychain trust was changed.

The bootstrap account password is now explicitly Human-entered through
`local-acceptance-password`, a non-echoing terminal prompt with confirmation and
a new owner-private input file. No CLI/environment password input or password
output is provided. Start requires this input before creating its state directory;
only the two new database service passwords are generated. This respects the
Human-password clause of the approved setup. Synthetic full entry and fake-Compose
start tests also caught and fixed an invalid `Path.open(opener=...)` call before
actual startup; exclusive `open(..., opener=...)` now enforces file mode 0600.
Independent review also caught getpass's echoed-input fallback and an ancestor
symlink write path. Both are rejected before receiving/writing material, with
explicit negative coverage; the full path is checked again after directory creation.
The password/launcher/security subset passed 66 tests. Two existing Analyst PG
regressions and the broader local offline suite also passed; the first attempt
was sandbox socket-denied, then passed on the authorized isolated ARM fixture.

Current limitations: no CA installed in a browser, no actual new services,
realm/account/password/grant, no real API Key or model call. The exact
supplier/model/tariff/budget/content approval remains separate. API introspection
secret configuration must use the new realm's generated service credential after
approval; this task has not fetched or persisted it. Startup success alone will not
establish a usable manual test. The additive Analyst receipt and same-process
worker are the next engineering work, independent of Calendar qualification.

No baseline, dependency pin, public route, existing migration or bootstrap catalog
has been changed in this preparation. No push/PR or production operation. Continue
within the approved manual-test task after the scoped local checkpoint.

Human entry helpers are now available as executable `.command` files under
`tools/local_acceptance/`. `set-bootstrap-password.command` opens only the hidden
terminal entry flow. The password belongs only to temporary `local-bootstrap`,
not either named Human account; enter the same password twice with no visible
characters. It is stored as plaintext in the owner-private 0600 input file and is
later copied into the new owner-private service environment file. That command
neither creates accounts nor starts services. After replacement administrative
access is verified and the temporary administrator disabled, remove the input
copy and the bootstrap entry from service state only under a separate explicit
cleanup instruction; retain the database service values and historical volumes.
No cleanup has been performed.

`open-dedicated-chrome.command` is for the Human to invoke. It opens the installed
Chrome with a fixed independent `.local/chrome-local-acceptance-manual` profile,
sync disabled and a closed environment excluding `SSLKEYLOGFILE`, loaders and
proxy/debug settings. Existing profile ownership/canonical path/0700 checks apply.
Any Chrome Singleton lock/socket/cookie, including a dangling symlink, blocks the
entry rather than reusing an already running process. It never terminates an old
process or removes a stale lock. The default CLI without `--open-by-human` is a
plan only. No browser has been started by this implementation.

In that dedicated profile only: open `chrome://certificate-manager`, choose Local
certificates → Installed by you / Custom → Trusted certificates, and import only
`.local/local-acceptance-tls/local_acceptance_manual/ca.pem`. Check the public
SHA-256 printed above. Do not import a private key or use the macOS certificate
management link. If this profile-local UI is absent or opens Keychain, stop and
use the already approved isolated Firefox fallback after its separate preparation.
This profile retains ordinary OS/enterprise trust; the new CA is the isolated
addition. Actual menu, trust import, service startup, login and browser acceptance
remain pendingHuman. Human may use a different label translation in Chrome 154.

These steps follow Chromium's certificate manager FAQ and profile-keyed user
certificate database implementation, linked in the operator packet. Synthetic
launcher tests cover no-op default, fixed arguments/private profile/closed env,
foreign/public/symlink profiles and occupied profiles. They do not establish an
actual browser session or TLS visual acceptance.

## Startup preparation continuation

The approved 0063/0064 snapshot refresh, private introspection configuration entry,
exact startup commands and remaining Human/real-transport gates are now recorded in
[S6 local startup readiness](S6-local-startup-readiness-20261009.md). The 61-file
statements above describe the earlier checkpoint; current preparation pins 63 files.
No actual manual-environment migration, secret transfer or startup follows from it.
