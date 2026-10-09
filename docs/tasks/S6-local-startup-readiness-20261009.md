# Local manual environment: startup preparation continuation

Status: **PASS_WITH_LIMITATIONS**. Branch `codex/s6-c5-runtime-20261008`, entry
`070e825794ebab6113046f405644b9ba93f1e414`. The coordinator explicitly requested
the 0063/0064 snapshot refresh, introspection configuration and initialization
preparation after the fixed Provider checkpoints passed independent review.
This is engineering preparation, not real model or V1 acceptance.

Sources: AGENTS; canonical README/P0 > P1 > P2 > P3 > P4 > P5; CONTEXT and protected
historical PROJECT_STATUS; architecture/access/execution/DoD baselines; identity,
authorization and PostgreSQL ADRs; V1 reuse-first and S6/S7 plans; approved
CR-S6-LOCAL-MODEL-001 and the local operator/HTTPS/Provider task records.
The existing 2026-10-09 01:59 UTC bounded setup approval remains authoritative.
No dependency, permission catalog, bootstrap, old SQL or public API contract changes.

## Implemented preparation

- The exact migration manifest now contains **63 files: 0001–0059, 0061–0064**.
  The old 61 path/hash pairs are unchanged; 0060 remains excluded and protected.
  Source commit is the entry above. Canonical JSON (sorted keys, compact separators,
  UTF-8) SHA-256: `978f632bfdd4ee76938279dd01fa1b0945136a5bcb789fa37056afc793b1ad16`.
  Added 0063 up: `c66ebf47baa93e30d5f12272e7cc10bf327adddcc215de823aa8c093343bcfb5`;
  0064 up: `e93b27f26ef62d93aaf90034f27bee328b7d8b82d701f95c2389a277e9f43ffc`.
  All hashes are checked before connecting, installation is one transaction and
  requires a fresh platform schema. No migration ran on manual ports 55434/55435.
- `local-acceptance-initialize --action introspection` requires its own unexpired,
  project-bound `configure_local_api_introspection` record. It validates the enabled
  exact realm, unique client UUID and full confidential-client configuration before
  reading the existing secret. It never enables a flow/service account or rotates
  a secret. These are the fixed version's supported
  [Keycloak 26.7.4 Admin REST interfaces](https://www.keycloak.org/docs-api/26.7.4/rest-api/index.html).
- The fixed ignored `api-runtime.json` stores only the new local client's bounded
  configuration. Owner-private 0700 directory/0600 regular file, no symlink
  ancestors/hard links, bounded FD reads and stable metadata are required. Exclusive
  creation refuses old/uncertain state; errors never print material. Existing
  `services.env` reads use the same guard. Failed files remain for explicit recovery.
- `local-acceptance-api --local-state` requires a distinct `start_local_api` record.
  The parent launches an isolated child with no DB password or client secret in its
  arguments or initial environment. Only after the child confirms isolation and
  the closed environment does it load private state and compose existing API config.
  Secrets then live in that process environment/memory for the existing adapters;
  this is not a vault or protection from a privileged local process inspector.
  PG overrides, TLS key logging and conflicting environment config reject first.
- `local-acceptance-migrate --execute --local-state` assembles the fixed new DB DSN
  internally after approval, avoiding manual credential export/copying. Default
  migration and initialization plans still read no private service material.

## Validation and observed inputs

138 offline tests and 43 subtests PASS, including the added private-file, exact
client, no-secret-on-denial, parent/child and default-plan cases. Scoped Ruff and
strict mypy on eight changed Python files PASS. The full 63-file snapshot installed
in new named synthetic ARM databases; a failure after all 63 statements rolled the
entire transaction back. Success retained the 0064 references/source guard and
exact two-Human binding/46-action administrator bootstrap; repeat installation or
binding refused without additional grants. Reports now use the new database name
so future reports do not overwrite prior evidence. The first two runs still used
the historical fixed report filename and replaced its summary; the latest summary
was preserved under its database name, and prior execution logs/databases remain.
The earlier summary file itself was not recovered. Protected archives/backups were
unaffected. No manual Keycloak or secret was read.

Logs: ignored task evidence `manual-prep-cli-tests.log`, `manual-prep-pg-unique.log`,
`manual-prep-types-final.log` and scoped static logs. Independent read-only review
found no confirmed P0/P1/P2. Actual TLS/Admin responses/client-secret generation,
Docker UID mapping, login, browser and visual acceptance remain unverified.

Only `stat` was used on actual input paths. Bootstrap input exists, regular,
current owner, 0600; its directory is 0700. Public CA, server certificate/private
key and process CA bundle exist with the expected ownership/private modes. New
service state and API state do not exist. This does not prove password content,
CA import, certificate freshness or successful service configuration. No actual
password/API Key/private-key content was inspected or output. Human confirmation
of password entry and dedicated-profile CA import is still pending.

## Prepared operator command sequence

These commands are ready for the operator after Human prerequisites and current
records are confirmed. They have **not** been executed against the manual environment.
Run from the repository root with its approved Python/Node runtime on PATH.
The public CA bundle affects these processes only; do not import into macOS Keychain.

```sh
local_python=apps/api/.venv/bin/python
local_profile=infra/local-acceptance/profile.example.json
local_tls=.local/local-acceptance-tls/local_acceptance_manual
local_records=.local/local-acceptance-operations
export SSL_CERT_FILE="$PWD/$local_tls/python-ca-bundle.pem"

# Safe plans: no service secret reads or effects.
"$local_python" -I -B tools/arm64_dev.py local-acceptance --profile "$local_profile"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-migrate --profile "$local_profile"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-initialize --profile "$local_profile"

# Only after approval/inputs: each step must report confirmed success before the next.
"$local_python" -I -B tools/arm64_dev.py local-acceptance --profile "$local_profile" --action up --operator-record "$local_records/start_isolated_local_services.json" --certificate "$local_tls/server.pem" --private-key "$local_tls/server-key.pem"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-migrate --profile "$local_profile" --execute --local-state --operator-record "$local_records/initialize_local_platform_schema.json"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-initialize --profile "$local_profile" --action realm --operator-record "$local_records/create_local_realm_and_named_humans.json"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-initialize --profile "$local_profile" --action introspection --operator-record "$local_records/configure_local_api_introspection.json"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-initialize --profile "$local_profile" --action bindings --operator-record "$local_records/bind_local_humans_and_bootstrap_admin.json"

# Foreground API and Web in separate terminals; retain data when stopping processes.
"$local_python" -I -B tools/arm64_dev.py local-acceptance-api --profile "$local_profile" --local-state --operator-record "$local_records/start_local_api.json" --certificate "$local_tls/server.pem" --private-key "$local_tls/server-key.pem"
"$local_python" -I -B tools/arm64_dev.py local-acceptance-web --certificate "$local_tls/server.pem" --private-key "$local_tls/server-key.pem" --ca-file "$local_tls/ca.pem"
```

Operator records have exactly `action`, `project`, `approved_by`,
`approval_reference`, `expires_at`; the project is `local_acceptance_manual`,
expiry must be timezone-aware and still current, and action equals each filename
stem above. Record the existing bounded approval accurately; do not reuse a start
record for another action or invent a Human confirmation. The new introspection
and API-start records are not created by this checkpoint. A runtime record cannot
grant extra product authority or Supplier spending.

The introspection command is the specific future sensitive operation: it reads the
new bootstrap service state, authenticates to the fixed local Keycloak over verified
TLS, reads its API client secret, and writes new private local API configuration.
The implementation has been tested with doubles only. It requires operator execution
under the bounded setup approval; no such transfer occurred in this continuation.

The Human must confirm the saved bootstrap input and CA import in the dedicated
browser profile. Once the realm is created, the Human uses `local-bootstrap` in the
master administration console at `https://localhost:19445/admin/master/console/`
to set passwords for exactly `local-access-admin` and `local-model-tester` in the
new realm. Those accounts cannot self-set a first password via login: reset-password
and registration are disabled. No script resets their passwords. Then verify normal
TLS/login at `https://localhost:19443/login`. Never bypass certificate warnings.

Any command with an uncertain result stops the sequence. Inspect retained owned
state through an authorized procedure; do not rerun initialization, rotate a secret,
adopt an existing realm/project, delete a volume or automatically run down.

## Real-model path and remaining gates

This sequence yields a login-capable environment only after actual checks. Its default
API command injects no Provider worker. The later approved continuation in
[real HTTP runtime wiring](S6-real-http-runtime-wiring-20261009.md) adds an explicit
private-v2/CLI composition using the existing admitted HTTPS adapter and shared store.
It is validated with synthetic DNS/TLS sockets, without actual supplier access.
Importing a CA or using the base profile cannot activate it.

The shortest remaining path is:

1. Qualify the new actual HTTPS/Keycloak/platform installation and Human login.
2. Nominate the supplier/model/destination, current tariff/currency and total budget,
   permitted synthetic content and expiry. Create exact metadata/grants/egress and
   admissions through the existing governed boundaries; no default model or price.
3. The explicit real-transport wiring is now implemented and reviewed separately.
   Prepare its private v2 selection only after concrete admission: partition the total
   approved budget across the exact connection/Analyst admissions (counters are per
   admission, not a shared cross-admission pool), pin full canonical admission hashes,
   and use the distinct `run_real_provider_dispatch` action and expiry. The existing
   `deepseek-chat/1` / `deepseek-flash` code literals are not actual model qualification;
   verify selected supplier compatibility before creating executable configuration.
4. After concrete spending/egress approval, the Human enters the real API Key in Web,
   explicitly requests the one admitted fixed connection probe, then the bounded
   Business Analyst question using approved synthetic context. Prove actual evidence,
   budget and unknown/revoke semantics; this is still not Agent Runtime acceptance.

No model/tester/Business grants, actual provider admission, paid call, external
notification, browser/CUA, new real services, trust change, push or PR occurred.
Protected41/dirty42, nine archives, five locks and two historical backups remain
governed by the unchanged checksum protections. There is no unresolved source
conflict. Next ready is fixed-commit review and the Human/operator setup steps;
stop at this bounded handoff, without silently starting another phase.

## Public preflight continuation — 2026-10-09 04:09 UTC

Status: **PASS_WITH_LIMITATIONS**; entry `b3fceea`, same task branch. The coordinator
relayed Human confirmation that the dedicated Chrome launcher and profile-local CA
import were completed (CA completion at 04:06 UTC). Those Human actions are no longer
pending. Actual browser trust, TLS and OIDC login still require normal verification;
no certificate warning may be bypassed. Bootstrap password-script completion remains
awaiting the Human's confirmation through the coordinating task. Its contents were
not read, compared, hashed, printed or transferred.

Using the existing launch functions and plan entries, without starting services:

- The fixed new project/network/two volume names are absent, all five loopback ports
  are available and Docker uses a local Unix socket. Both locked image references
  are cached with ARM64 architecture; no image was pulled or changed.
- The effective Compose configuration passes the existing exact service/image/port/
  volume/network/non-root-user/read-only-TLS checks using synthetic password placeholders.
  No service environment file or actual credential is consumed by that check.
  The first actual check found Compose 5.5.1 emits an empty default `ipam: {}`, which
  the earlier exact comparator rejected. The launcher now accepts only the two complete
  equivalent default-network encodings (absent IPAM or empty object). Nonempty/custom
  IPAM, other options, external networks and wrong names still reject. The actual
  configuration then passed; no failed startup or partial resource creation occurred.
- Only public certificates were read. The CA DER fingerprint still matches the recorded
  `87f8e507d72e3d22bf82e49581d8a5b3847cd60f749ec4c35f02d7587e980221`;
  the server chain and server purpose pass, its exact SAN is `localhost`, and it is
  currently valid through 2026-10-16 02:09:36 UTC. The process bundle contains that CA.
  This public chain/SAN check is not a TLS handshake, key-pair match or browser proof.
- Private paths were inspected only with metadata checks. Bootstrap input remains
  owned/regular/0600 with a private parent; server private-key metadata passes the
  existing guard. New service state and API state remain absent.
- All three default commands return `PLAN_ONLY`. The 63 existing migration texts still
  match the exact manifest; no migration, identity mutation or grant ran.
- Four existing action records remain current. Two new owner-private non-secret records,
  `configure_local_api_introspection` and `start_local_api`, preserve the approver,
  reference and expiry of the existing bounded setup approval. They record already
  authorized operations, not a new approval or Human password confirmation. Nothing
  has executed them, and they cannot authorize Provider activation.

Evidence is retained under fresh ignored filenames
`manual-public-preflight-20261009-0411.json` (timestamp inside records the actual check)
and `manual-compose-public-preflight-20261009.json`. Independent read-only review also
confirmed the public certificate, manifest and default-plan checks; no secret, private
key, browser or network access was used by that reviewer. Protected41/dirty42, archives9,
locks5 and backups2 still match the existing checksum records. No new source conflict.
The scoped launcher suite passes 159 tests and 43 subtests, including 12 normalization
cases (two accepted encodings and ten denials). Scoped Ruff/strict types and baseline
validation are included in the checkpoint evidence. No dependency or network-isolation
policy was changed; this corrects a serializer compatibility failure before startup.

The verified startup order requires an explicit readiness step: Keycloak has no Compose
healthcheck, so `STARTED_NOT_ACCEPTED` / `--wait` alone does not establish HTTPS/OIDC
readiness. After password completion is confirmed and the existing approved launcher
succeeds, first verify normal TLS to `localhost:19445` and the public master discovery.
Only then run migration and realm initialization. Verify the dedicated realm's public
discovery before introspection configuration and exact Human binding/bootstrap.

A prepared ignored read-only helper, `manual_public_readiness_20261009.py`, accepts only
`master` or `local-acceptance-manual`, uses the existing fixed loopback TLS connection,
normal process CA/hostname verification, exact server certificate and exact issuer/
authorization/token/introspection/JWKS endpoints, and checks Code/S256 support. It reads
no private key or password, never requests a token, follows no redirect and performs
no mutation. Only its syntax has been checked; it has not contacted a service yet.
Run it with the repository Python `-I -B` and `--realm <one-of-those-two-realms>` after
the corresponding service/realm exists. Failure leaves all state for diagnosis; do
not blindly rerun `up` or initialization. Public discovery is still not a Human login.

After those checks, the Human sets both named account passwords in Keycloak. Start
default API/Web without either Provider activation flag, then verify normal HTTPS,
Human OIDC Code+PKCE login, exact identity binding and allowed/denied permissions.
Human/browser acceptance and actual runtime TLS remain unrun; actual Provider calls
remain unapproved. Next ready is receipt of the pending bootstrap completion and the
already prepared startup sequence, with no repeated request for general setup approval.

## Actual startup continuation — 2026-10-09 04:52–05:10 UTC

Status: **PASS_WITH_LIMITATIONS**; entry `fd770d05`, same task branch. The coordinator
relayed the Human's confirmation at 04:52 UTC that both the bootstrap-password helper
and dedicated Chrome profile CA import were complete. Under the existing bounded
setup approval, the prepared sequence now executed against only the new named local
resources. This section supersedes the earlier statements that actual startup,
initialization and process TLS were unrun; Human browser/login acceptance remains open.

- At 04:54 UTC, the existing launcher created the exact `local_acceptance_manual`
  project, three named services and two new volumes with the cached ARM image pins.
  The initial discovery request preceded Keycloak readiness; the subsequent read-only
  check passed before any initialization continued. No second `up` or replacement ran.
- Master and then dedicated-realm discovery passed normal TLS 1.3 verification to
  loopback, the exact public server certificate, exact issuer and all five endpoints,
  authorization Code support and S256. No certificate-warning bypass was used.
- The exact **63-file migration snapshot (0001–0059, 0061–0064)** installed successfully
  through the approved entry. The dedicated `local-acceptance-manual` realm and two
  enabled Human accounts were created. The existing introspection entry internally
  retrieved the new local API client secret and saved owner-private configuration;
  no secret was printed, copied into a report, manually inspected or rotated.
- Binding/bootstrap completed once. A subsequent read-only query confirmed exactly
  two enabled Platform Users and exact identity bindings, **46** existing TEST
  access-administration actions for `local-access-admin`, and **zero** platform roles
  for `local-model-tester` or Business-role assignments. It also confirmed the 0064
  source trigger and both receipt-shape constraints. Provider admissions, claims,
  completions and credential generations are all **zero**.

The first normal API launch failed before private configuration loading because macOS
automatically injects `__CF_USER_TEXT_ENCODING` into a new Python process, even when
the caller supplies only the closed environment. A minimal fresh-process experiment
reproduced the injection. Diagnostics emitted only fixed status/type/location metadata,
never exception values, locals or credentials. Diagnostic listeners were stopped;
the standard launcher then succeeded after the bounded compatibility fix below.

`tools/local_acceptance/api.py` now discards exactly that OS-injected key only after
the parent-launch branch has returned, and only in an isolated Darwin `--serve`
process. The original closed-environment gate still runs before any private state or
Provider snapshot read. Neither allowlist changed; other unknown keys, PG overrides,
TLS key logging, conflicting runtime settings, approvals and Provider opt-in gates
retain their original behavior. This is a startup compatibility fix, not broader
configuration authority.

The standard API and Web entries now remain running at their existing fixed loopback
ports. At 05:10 UTC, public HTTP probes over normally verified TLS 1.3 confirmed:

| Target | Result |
| --- | --- |
| API `/health` | 200; exact server certificate |
| API `/v1/access/session` without authentication | 401 |
| Web `/login`, `/src/main.tsx`, `/@vite/client` | 200; HTML/JavaScript served |
| Web `/api/health` | 200; verified TLS proxy path; private/no-store |
| Web `/api/v1/access/session` without authentication | 401; private/no-store |

These are HTTP/TLS/entry-module checks, not JavaScript execution, a rendered page,
OIDC token exchange or Human login. Direct API public/unauthenticated responses have
no Cache-Control header; the stated no-store checks apply to the Web API proxy.

Validation: **169 local-acceptance tests and 43 subtests PASS**, scoped Ruff/format
and strict mypy PASS. The added matrix covers isolated Darwin success, Linux and
non-isolated denial, unknown/PG/TLS/conflicting-runtime denial before private reads,
and unchanged parent environment. Two actual `-I -B` subprocess cases preserve the
fresh child's native environment, confirm Darwin's automatic injection, then prove
success or unknown-key denial with synthetic loader/server substitutes. No test
clears the child environment to mask the injection. Independent read-only review
found no confirmed P0/P1/P2 in the bounded change.

Fresh ignored evidence: `manual-confirmed-*-discovery*.result.json`,
`manual-confirmed-{start,migrate,realm,introspection,bindings}.result.json`,
`manual-confirmed-frontend-module-final.json`,
`manual-confirmed-initialized-facts-final.json`, and `manual-mac-child-final-*` logs.
The original 25 containers retain their exact ID/name/image/status/start-time metadata.
Protected41/dirty42, archives9, locks5 and historical backups2 still match their
checksum records. Old volumes were not deleted, converted or adopted. No dependency,
public DTO, SQL, permission/bootstrap scope, browser/CUA, paid model call, external
notification, push or PR changed. No unresolved source conflict.

Next ready requires the Human's credential submission, so the automated sequence
stops at this bounded handoff:

1. In the dedicated Chrome profile, open
   `https://localhost:19445/admin/master/console/`. Sign in as `local-bootstrap`
   with the password already chosen in the helper; do not send it to chat.
2. Select realm `local-acceptance-manual`. For exactly `local-access-admin` and
   `local-model-tester`, open the user's Credentials area and set a Human-chosen
   password (Temporary off if offered). No script has set/reset these passwords.
3. Open `https://localhost:19443/login`, first sign in as `local-access-admin`, then
   sign out and check `local-model-tester`. The tester has no automatic model/Business
   grants. If a certificate warning appears, stop without bypassing it.

Human OIDC Code+PKCE login, authenticated allowed/denied flows and visual acceptance
remain pending. Real Provider transport is not selected in either running entry;
supplier/model/egress/content/tariff/budget admission remains a separate gate, and
no API Key is needed for the login steps. The prepared source and test changes are
ready for a scoped local checkpoint after final baseline/protection checks.

## Login navigation origin correction — 2026-10-09 05:38–05:42 UTC

Status: **PASS_WITH_LIMITATIONS**; entry `7a15a84`, same branch. The Human found both
accounts but reported `local_origin_denied` on the product login page. The coordinator
explicitly authorized a bounded origin/host/navigation repair, regression checks and
restart of only the affected current test service. No new trust, network scope,
account/password operation or Provider activation is included.

The actual HTTPS matrix reproduced a specific implementation defect: the Web guard
applied its same-origin rule equally to document navigation and API/write requests.
An ordinary `/login` GET without Origin returned 200, but a top-level GET carrying
opaque `Origin: null` or the exact Keycloak origin returned 403 before React/OIDC ran.
An external Referer alone did not cause rejection. The user's actual request headers
were not captured, so neither candidate Origin is claimed as the confirmed header
of that individual failure. Wrong Host was also correctly rejected in the matrix;
the browser URL must continue to use `localhost:19443`, not `127.0.0.1` or another port.

The dedicated Vite guard now permits those two Origin values only for GET/HEAD,
exact `/login` (optional query), exact Host, `Sec-Fetch-Mode: navigate`,
`Sec-Fetch-Dest: document` and a recognized Fetch-Site value. They were not added
to the general origin allowlist. Missing Origin remains valid for safe ordinary
reads and document navigation; it is no longer accepted for a write. Writes require
the exact Web Origin and no contradictory Fetch Metadata. Cross-site API navigation
and non-navigation reads, including another local port's same-site fetch, reject.
Referer does not grant access, and automatic OIDC redirects need no Sec-Fetch-User.
The existing OIDC state/issuer/PKCE checks, fixed verified API proxy, loopback binding,
no-store denial response and Provider-off composition are unchanged.

Only the positively identified dedicated Vite listener was stopped and restarted
through the existing Web launch entry after tests. API listener identity stayed
unchanged; no Docker, database, realm, password, grant or private configuration
mutation ran. No browser/CUA, user request logs, cookies, tokens, actual authorization
codes or secret material were read. All probe header/query values were synthetic.

Validation: **86 tests PASS** across Web profile and OIDC suites, including 78 added
navigation/denial cases; scoped ESLint and application TypeScript (`--incremental false`
to preserve the protected build cache) PASS. Independent read-only review found no
confirmed P0/P1/P2. The actual 12-case verified-HTTPS matrix after restart confirmed:

- Ordinary login, external-Referer/no-Origin navigation, exact Keycloak-origin
  navigation and opaque-origin navigation: 200.
- Same-origin unauthenticated API session: 401 with private/no-store.
- Other-origin navigation/fetch, cross-origin writes, missing-Origin cross-site
  writes, wrong Host and cross-site API reads/navigation: 403 with fixed
  `local_origin_denied` and private/no-store.

Evidence remains ignored under `manual-origin-before.json`, `manual-origin-after.json`,
`manual-origin-web-tests.log`, `manual-origin-eslint.log`, `manual-origin-typecheck.log`
and `manual-origin-fixed-web-persistent-process.json`. Sources remain the startup/operator
records, identity ADR, architecture/access/UI/execution baselines and existing OIDC
contract/code; no frozen product, UI route or permission expansion occurred. No source
conflict, push or PR. Protected checks and baseline validation accompany this checkpoint.
Production build and browser/visual/login acceptance were not rerun for this dedicated
dev-server middleware change; HTTP evidence is not Human login acceptance.

Next ready: in the same dedicated Chrome profile, retry the exact address
`https://localhost:19443/login` (enter it in the address bar if a previous link remains
blocked). Human login and its authenticated permission checks remain pending. If the
same fixed denial persists, inspect only bounded host/origin/Fetch Metadata categories
under the existing authority; do not collect full URLs, callback parameters, cookies,
tokens or request logs, and do not broaden the allowlist speculatively.

## Actual-request diagnostic pending — 2026-10-09 05:53–05:57 UTC

The Human reported that the denial persisted after `1588c45`. The synthetic matrix
therefore did not establish a fix for their actual request. Port 19443 still belonged
to the expected post-fix Web process; the fixed denial text exists only in its Web
middleware, not the API. One bounded attempt to observe the exact Chrome login tab
returned `Browser is not available: chrome`; no further CUA loop or credential access
was attempted.

Under the explicit diagnostic authorization, the owned Web config/test files now
temporarily expose fixed revision `origin-diagnostic-20261009-1` on responses and a
closed rejection reason in the denial page. At most ten rejections per process log
only closed method/path/Host/Origin/Fetch Metadata categories; raw values, queries,
Referer, cookies, authorization headers and bodies are never logged. The single
decision helper preserves the existing admission policy. Two extra synthetic tests
prove secret-sentinel exclusion and the diagnostic cap; **88 tests and scoped ESLint
PASS**. This diagnostic is not a claimed resolution or an origin-policy expansion.

Only Web was restarted. An ordinary verified-TLS GET returned 200 with the exact new
revision header, proving this instrumented instance is live. It did not capture the
Human's request. The next required fact is one refresh of the original failing tab,
then its fixed final diagnostic line (or confirmation that the page opened). No
password, screenshot, complete callback URL or network log is needed. Actual cause
and remediation remain pending this observation; preserve these owned diagnostic
changes until the follow-up and remove temporary logging after the real fix is proven.

## Confirmed HTTP/2 authority repair — 2026-10-09 06:18–06:28 UTC

Status: **PASS_WITH_LIMITATIONS**; entry `1588c45`, same branch. The Human returned
the actual `HOST` diagnostic at 06:18 UTC. The retained bounded diagnostic from their
request showed GET /login classification, missing Host and Origin, Fetch-Site `none`,
mode `navigate` and destination `document`. No raw URL/header, cookie, token or code
was captured. This provides actual-request evidence beyond the earlier synthetic
Origin hypothesis, which did not solve the reported failure.

The installed Vite **8.3.0** HTTPS implementation calls Node's HTTP/2 secure server
with `allowHTTP1: true`, including when the fixed proxy is configured. Node's HTTP/2
compatibility request exposes `:authority` separately; reading `headers.host` alone
does not perform the supported authority fallback. See the pinned runtime's
[HTTP/2 authority and Host documentation](https://nodejs.org/download/release/v24.13.0/docs/api/http2.html#note-on-authority-and-host).
The old guard consequently rejected normal HTTP/2 requests and also ignored a
conflicting `:authority` when a valid Host was supplied.

Actual normally verified TLS/ALPN probes on the running pre-fix instance confirmed:
HTTP/1.1 Host-only login returned 200; HTTP/2 authority-only login returned 403;
HTTP/2 with both exact fields returned 200. A good Host plus bad authority also
returned 200, confirming the second defect rather than assuming it from source.

The Web guard now validates the actual protocol and both representations before
Origin processing. HTTP/1 requires one exact Host and no pseudo-authority. HTTP/2
requires HTTPS scheme and at least one exact authority/Host; if both are present,
both must equal `localhost:19443`. Raw header pairs are checked for structure,
case-insensitive duplicates, exact values and agreement with Node's normalized
mapping, so a discarded duplicate cannot be hidden by the first Host. Unknown
protocols, ambiguous/array/missing values, IP/IPv6 aliases, different ports, suffixes
and conflicts reject. No wildcard, additional address, header mutation, CSRF bypass,
TLS bypass or network/trust expansion was added. Existing Origin/Fetch Metadata and
write checks remain in force.

Temporary diagnostic logging, response details and revision headers are removed.
The two privacy tests remain and now require zero logging/reflection and no diagnostic
marker. There are **131 passing Web-profile/OIDC tests**, including 43 authority
cases; scoped ESLint, application TypeScript and independent read-only review pass
with no confirmed P0/P1/P2. Baseline/protection checks accompany the local checkpoint.

Only the dedicated Web was restarted through its existing launch entry. The first
restart helper's preliminary bind check encountered the stopped listener's retained
TCP state; no new process started. After confirming there was no listener, its local
probe used normal address reuse and the unchanged strict-port launcher started.
API, Docker, databases, realm, accounts, passwords, grants and Provider configuration
were not restarted or changed. The new instance passed these actual protocol checks:

| Case | HTTP/1.1 | HTTP/2 |
| --- | --- | --- |
| Exact normal login request | 200 | 200 with authority only |
| Unauthenticated API session through TLS proxy | 401 / no-store | 401 / no-store |
| Cross-origin POST to non-mutating health path | 403 / no-store | 403 / no-store |
| Matching Host and authority | Not applicable | 200 |
| Conflicting Host or authority, either direction | Not applicable | 403 / no-store |
| Raw duplicated Host, equal or conflicting values | 403 | Duplicate pseudo-header handling covered by negative unit tests |

All nine ALPN matrix responses lack the removed diagnostic marker. Two additional
raw HTTP/1.1 TLS requests proved duplicate Host rejection on the real server; the
HTTP/2 conflicting-authority checks also ran against the actual server. Evidence:
`manual-authority-protocol-before.json`, `manual-authority-protocol-after.json`,
`manual-authority-duplicate-after.json`, `manual-authority-tests.log`, scoped static
logs and `manual-authority-fixed-web-persistent-process.json`, all ignored.

Sources and P0 precedence remain the same startup/operator/identity/architecture/
access/execution records plus the locked Vite/Node implementation. No source conflict,
dependency change, public-contract change, push or PR. The user's browser is not
accessible to automation; actual Human rendering/OIDC login and business acceptance
remain pending, and no production build acceptance is inferred from these checks.
Next ready: refresh the original dedicated Chrome tab at exactly
`https://localhost:19443/login`; the previously failing HTTP/2 request form is now
demonstrably served by the current instance. Keep real Provider execution closed.

### Real login experience correction — 2026-10-09

Status: **PASS_WITH_LIMITATIONS** for this bounded correction, with actual Human login
and the existing realm's display-name update still pending. The Human reported that
account/password boxes could not be edited and that the next page showed
`local-acceptance-manual`. The immediate authorized scope is the real product login
flow, preserving Code + PKCE and the trusted identity provider; it does not authorize
password collection, password grant, credential inspection, identity rebinding or
permission changes. Work continues from local checkpoint `8c8343a` on
`codex/s6-c5-runtime-20261008`.

Sources: P0 UI/Frozen UI, Architecture, Access Control, Execution Protocol and V1 DoD;
ADR 0003 identity decisions; `FIGMA_IMPLEMENTATION_MAP.md` formal group 82 L01–L04 and
`F9-CONFORMANCE-AUDIT.md` login reference; current public Access/OIDC implementation;
the approved local startup profile and Keycloak 26.7.4. The old F9 examples explicitly
use preview/synthetic authentication. This Human-directed correction applies only to
the real identity flow: existing two-column branding/Card layout stays, while the
misleading read-only credential inputs and duplicate redirect buttons are removed.
The preview login, Figma file, routes, styles and backend permission contract are not
changed. There is no unresolved source conflict.

Changes and rules:

- `RealLoginView` offers one **前往登录** action, explains that credentials are entered
  on the enterprise identity page, and distinguishes redirecting, verification,
  retryable failure and missing configuration. A synchronous latch blocks repeated
  submits; only a verified callback navigates back, replacing the login history entry.
- `OidcLogin` single-flights pending PKCE creation, consumes attempts once, and fences
  asynchronous digest/token/session completion against cancellation or replacement.
  New login and platform logout clear pending PKCE and the StrictMode completion
  cache. Provider/session failures remain generic. Bearers remain memory-only;
  backend session verification still requires Human identity.
- `App` gates real and Hybrid product routes before mounting their children. Login
  and the existing development design sandbox remain exempt; preview mode is
  unchanged. A zero-policy Human may pass identity verification but still receives
  backend denials for unauthorized resources. Service, unknown, expired and failed
  sessions cannot open the product. Idle expiry is checked once per second.
- Identity generations are separate from policy rechecks, preserving current page
  drafts during authorization refreshes. A delayed old 401 cannot clear a replacement
  session; a 401 for the same session still clears it even after a policy recheck.
  Independent review found this latter distinction and it was fixed with paired tests.
- The profile menu accurately calls real logout **退出平台会话**. It clears local
  authentication without claiming to terminate Keycloak's existing SSO session.
- The fresh-realm seed now sets plain-text `displayName` to **Agent业务产出平台**.
  Realm ID, issuer, clients, redirect, PKCE, subjects, grants and data are unchanged.

Validation: **860 Web tests across 90 files**, including 54 new tests for login
presentation/actions, route wiring, API/Hybrid/preview selection, callback rejection,
StrictMode, safe return paths, cancellation, old/new-session races and expiry;
**48 local startup/profile tests**; scoped ESLint; application TypeScript with
`--incremental false`; baseline validation; standard and real-mode production builds.
Builds retain the existing large-chunk advisory (no new dependency or chunk-policy
change). Hook/SSR tests exercise the actual component handlers and render output,
but do not claim browser or Human visual approval. The final read-only review confirms
the same-session 401 finding is closed and no further confirmed P0/P1/P2 remains.
The final OIDC-only rerun additionally checks that a repeated cached callback still
scrubs its URL before reusing completion (`manual-login-ux-callback-final-tests.*`
and scoped ESLint). Draft preservation is limited to same-session policy refresh,
not automatic persistence across logout or expiry.

Actual running service evidence uses normally verified public local TLS and exact
server certificate matching: login returns 200 over HTTP/1.1 and HTTP/2; unauthenticated
session returns 401/no-store; conflicting authority and external-origin writes return
403/no-store. Four public source modules served over HTTP/2 confirm the running Web
has the single login action, Human gate, PKCE/cancellation and login-route exemption.
The initial sandbox network probe failed before connecting; the authorized local
read-only probe succeeded after normal sandbox escalation. No browser automation,
real login, password, cookie, token or authorization code was inspected. No API,
Keycloak, database, volume or Provider restart/change was needed.

Ignored evidence: `manual-login-ux-reviewed-web-tests.*`, `manual-login-ux-realm-tests.*`,
`manual-login-ux-final-typecheck.*`, `manual-login-ux-final-eslint.*`,
`manual-login-ux-build.*`, `manual-login-ux-real-build.*`,
`manual-login-ux-protocol.json`, `manual-login-ux-delivery.json` and protected-state
verification records under the existing task evidence directory. Protected41,
original dirty42, archives9, locks5 and backups2 remain intact; no push or PR.

Remaining Human steps, without sharing credentials:

1. In the existing authorized admin session, open
   `https://localhost:19445/admin/master/console/#/local-acceptance-manual/realm-settings/general`.
   Set only **Display name** to **Agent业务产出平台** and save. Keep Realm name,
   HTML display name and Frontend URL unchanged. The existing realm is not reseeded.
   This supported field and route are confirmed by the pinned
   [GeneralTab](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/js/apps/admin-ui/src/realm-settings/GeneralTab.tsx),
   [RealmSettings route](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/js/apps/admin-ui/src/realm-settings/routes/RealmSettings.tsx)
   and [RealmBean](https://raw.githubusercontent.com/keycloak/keycloak/26.7.4/services/src/main/java/org/keycloak/forms/login/freemarker/model/RealmBean.java).
2. Refresh `https://localhost:19443/login`, choose **前往登录**, and enter the Human
   credentials only on the trusted `https://localhost:19445` identity page. The
   technical realm identifier in the URL is expected; display branding is separate.
3. Confirm return to the product only after successful login; test failure/retry and
   **退出平台会话**. Existing enterprise SSO may sign the same Human back in without
   requesting the password again. Report only visible success/failure, never callback
   URLs, passwords, codes or tokens.

Next ready: Human login/visual confirmation and the existing realm display-name save.
Provider execution, external notification delivery and broader business acceptance
remain outside this correction and are not inferred from these checks.
