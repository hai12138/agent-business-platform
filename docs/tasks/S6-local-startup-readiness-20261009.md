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
