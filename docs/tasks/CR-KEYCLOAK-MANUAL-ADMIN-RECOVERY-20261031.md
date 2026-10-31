# CR — recover retained manual Keycloak administration

STATUS: APPROVED on 2026-11-01: “批准恢复，保留现有数据”.
The described retained recovery is authorized; execution evidence is recorded separately.
BRANCH: `codex/workorder-publish-20261031`.
The Human reports that the `local-bootstrap` password is unavailable; ordinary Business
accounts still work. This record prepares recovery of the existing manual identity server,
not a new realm, platform bootstrap or permission bypass. The Human has approved the concrete interruption and temporary-admin creation.
Password entry remains exclusively in the Human’s private local terminal.

## Verified scope and source

Read AGENTS, baseline README/Execution/Architecture/Access/Dependency, current task record,
and the existing local acceptance launch/configuration source. The Access baseline explicitly
requires a separately authorized operator procedure for external IdP access loss. Keycloak
private tables do not become a platform integration interface.

Read-only inventory found one Keycloak node for `local_acceptance_manual`, using 26.7.4 at
`sha256:1f91ac24e8d68b8189d5d53a8381464c1db0fcff479348d5de973a86b63d621c`, command `start`,
user `501:0`. Its existing compose source is `infra/local-acceptance/compose.yaml`; its opaque
runtime file is `.local/local-acceptance/local_acceptance_manual/services.env`. The file was
not opened, parsed, copied or printed. Public metadata confirmed only the expected TLS/theme
mounts. The dedicated identity DB is `local_acceptance_identity`, user `local_identity`,
volume `local_acceptance_identity_data`, on `local_acceptance_manual-keycloak-db-1`.
Platform DB, Flowable, RAGFlow, Web/API and their volumes are outside the stop/change scope.
Exact full container IDs and machine paths remain in the ignored local review manifest.

The official [admin recovery guide](https://www.keycloak.org/server/bootstrap-admin-recovery)
requires stopping every node sharing the database and using the dedicated `bootstrap-admin user`
command with the same database/runtime options. Without password parameters it prompts locally.
Startup bootstrap variables only initialize a missing master realm; they do not recover an
existing one. Temporary administrator removal is a separate manual step after recovery.
The `--optimized` switch is appropriate only for a previously built matching server image.

A new uniquely owned container using that exact existing image, `--network=none`, no mounts,
no credentials and read-only root ran only `bootstrap-admin user --help`. It confirmed the
interactive default and `--username`, `--password:env`, `--no-prompt`, `--optimized` options.
The new help container exited and was removed by its verified full ID. No command was run
inside the original server, no retained DB connection occurred, and no original node stopped.
This checks CLI availability, not a real or synthetic recovery transaction.

## Approved operation and interruption

1. **Human terminal and ownership preflight.** Use an external local Human TTY with no transcript,
   session recording, `set -x`, `tee`, agent terminal capture or password argument/environment.
   Generate a unique non-secret temporary username, distinct from every original account.
   Revalidate the exact original server/DB IDs, image digests, compose labels, network and mounts;
   resolve and pin the local Docker Unix socket under a clean environment. Reject unexpected
   nodes, configuration drift, remote Docker, competing work or unknown ownership. Verify only
   metadata of the opaque env file: regular, not a symlink, owned by the operator, mode 0600.
   Do not inspect Docker `Config.Env` or resolve/render `compose config`.
2. **Pause only the identity server.** After Human readiness, gracefully stop the single verified
   original Keycloak container by full ID with explicit `SIGTERM` and `--timeout -1` (no timed
   SIGKILL), and confirm stopped. The client wait is bounded; timeout is unknown, not proof of
   stopping. A still-running node after an unknown stop cannot count as successfully restored
   merely because it temporarily answers health checks. Recheck all nodes sharing this
   retained DB are stopped. Do not use compose down, force recreation, volume operations or
   database shutdown. Login and token refresh are temporarily unavailable; API requests that
   require fresh authentication may also fail. Existing business data is retained. Duration
   includes backup verification, one interactive command and restart; it depends on Human input.
3. **Quiescent backup, then actual isolated restore.** With Keycloak stopped, run `pg_dump` via the
   verified identity DB container's local socket, database `local_acceptance_identity`, user
   `local_identity`, custom format, `--no-owner --no-acl`. The process writes binary output directly
   to an exclusively created 0600 file in a new 0700 ignored directory. Never display, inspect,
   export to chat, commit or use the dump as product data. Diagnostics are machine-only 0600;
   record only exit status, byte count and SHA-256. No password is read or placed in arguments.
   Restore the complete dump using `pg_restore --exit-on-error --single-transaction --no-owner
   --no-acl` into a new uniquely owned PostgreSQL container with the exact existing PostgreSQL
   image, `network=none`, no ports/host mounts, only tmpfs data and a synthetic local trust socket.
   No Keycloak server or other consumer starts against this copy. Require restore exit 0 and
   bounded database readiness; no private user/credential queries. Remove only that verified
   stopped clone. Backup or restore failure prevents the recovery command and restarts the
   original node; retained restoration is never automatic.
4. **Verify a single one-off, then run one interactive recovery command.** Start a uniquely
   named compose one-off of the existing `keycloak` service with `--no-deps --pull=never`,
   unchanged compose/env paths and no published ports. Its initial command is an inert shell
   keeper: it does not start Keycloak or connect to the DB, and has no expiry that could kill a
   later recovery command. Verify the resulting full ID, exact image, mount, user and network
   metadata before execution. A delayed create after a CLI timeout can therefore only create an
   inert keeper. The runner passes the env file opaquely to Compose and never reads its values.
   Before stopping the original node, verify Compose availability under the clean CLI config
   and `stty` availability in the exact original image. Before dispatch, persist and fsync a
   global `O_EXCL` attempt marker that prevents automatic repeat across script runs.

   Human uses `docker exec -it` on that exact one-off ID. The fixed shell wrapper disables the
   inner TTY echo, unsets the old startup bootstrap username/password/client-secret variables,
   and runs `kc.sh bootstrap-admin user --username <exact-temporary-name>` once. Outer TTY echo
   is also disabled and restored on exit. No password argument, password environment value,
   `--password:env`, `--no-prompt`, `start`, import or old password is used. Human enters the new
   temporary password directly into Keycloak's local prompt; Python never reads or captures
   the input or terminal output. The wrapper records only its finite numeric return code in
   the disposable one-off after Keycloak exits. No log, SQL or password is used as a receipt.
   Original DB/TLS/runtime options remain unchanged. No `--optimized` is used without proof of
   a matching built image; any build affects only this one-off.
5. **Resume the same node when no recovery writer remains.** A nonzero/timeout is an unknown
   result, never permission to retry. If the one-off is running and has no verified completion
   receipt, keep both it and the original stopped-node state for explicit diagnosis: do not
   terminate a possibly active bootstrap or restart the original concurrently. If completion
   is verified, stop the keeper with explicit `SIGTERM --timeout -1`, then confirm its exact
   ID is stopped before restoring the original node. An already stopped one-off also proves
   no writer remains, without implying bootstrap success. Removal failure after confirmed stop
   is a cleanup limitation and does not prevent the original authentication service restarting.
   Clone cleanup failure similarly must not unnecessarily keep the original server offline.

   The `finally` path restarts only the same original full ID after observing its stopped state;
   there is no recreation, target restore, force removal, second bootstrap or unbounded retry.
   TLS verification uses the existing public CA, without proxies, redirects or a bypass; public
   discovery at `https://localhost:19445/realms/local-acceptance-manual/`
   `.well-known/openid-configuration` must report the exact localhost issuer. The parent task
   separately verifies Web/API readiness and normal Business login. Status contains only phase
   and return code. SIGKILL, process/host failure and unresolved active-writer state cannot carry
   a guarantee that `finally` restores service; those states require explicit operator handling.
6. **Human administration and cleanup.** Human logs in to the master admin console using the
   temporary account, sets a usable password for the original admin account through the normal
   supported console, and verifies that original admin in a separate login. Password entry and
   storage remain exclusively Human-controlled. Preserve original users, IDs, realm/client
   configuration, platform bindings and all ordinary Business passwords. Only after the usable
   original management login is verified, delete the exact newly created temporary account
   through the normal admin UI. If original-account recovery is not possible, stop for a precise
   alternate management-account decision; do not invent a permanent administrator. Confirm an
   existing Business account can still log in normally and the temporary account is absent.

The temporary recovery account is an IdP administrator, not a new platform Human grant. This
procedure does not re-run platform initialization or weaken installation-administrator guards.
All temporary secrets and the backup remain off Git. Backup retention/deletion must be an
explicit operator decision; no cleanup script removes the retained backup or old resources.

## Review artifact, checks and approval boundary

The ignored folder `.local/keycloak-admin-recovery-20261031/` contains:

- `recover_manual.py`: the bounded, fixed-manual Human-TTY runner. It is prepared but has not
  been used for target operations. An explicit execution flag and foreground TTY are required;
  the parent task must first record Human approval. Docker is pinned to the verified local
  Unix socket under a clean environment and empty CLI config; no remote context is inherited.
- `test_recover_manual.py`: fifteen pure synthetic test methods, including file/identity drift
  rejection, exact restore isolation, durable attempt marker, unknown-stop and unknown-bootstrap
  handling, cleanup-failure recovery, and restoration of terminal echo on timeout.
- `review-plan.json`: the synchronized exact command/identity review manifest. `review_plan.py`
  is retained as the initial historical non-executing generator and does not supersede it.
- `expected-metadata.json`: whitelisted original container metadata, with no `Config.Env`.
- `keycloak-26.7.4-bootstrap-admin-user-help.txt`: exact-image help output without credentials.

Fifteen synthetic test methods pass; the bootstrap shell wrapper passes syntax-only `sh -n`.
No tests invoke Docker, a target, a supplier, a real TTY password or a real backup. Earlier exact-image
CLI-help qualification remains separately bounded as above. Actual backup, isolated restore of
retained bytes, bootstrap and resumed login remain unrun. The runner's status file is safe for
phase/return-code observation; backup data is never displayed or committed. Approval does not
remove the one-attempt rule or make an unknown result eligible for replay.

Requested approval is limited to the stated identity-server interruption, machine-only backup
and isolated restore, one temporary admin using Human local TTY, original-node restart, Human
recovery of the original administrator and deletion of the exact temporary account afterward.
It does not authorize a DB/realm/volume reset, ordinary account password change, broad grant,
platform bootstrap, dependency upgrade or unrelated service restart.


## Recovery preflight correction — 2026-11-01

The Human ran the first reviewed runner. It stopped at `compose_available` with return 125,
before any retained stop, backup, restore or bootstrap. Its original failure artifacts remain.
The clean Docker CLI config could not discover the installed Compose plugin. The v2 runner
links only the exact verified installed plugin into its private empty config; its SHA-256 is
`86fb969e772ef5082195224d143cdbd3cf36e7d6fc95f0c2db47be0f9d64fe04` (Compose 5.5.1).
It reads no user Docker configuration or credentials. A second read-only check exposed an
optional `HostConfig.Tmpfs` lookup failure; safe `index` lookup now admits null only on the
original node. The newly owned restore clone still requires its exact tmpfs configuration.

The v2 runner SHA-256 is
`f478bb0c50509274c303f2fdbc5dbc7597a66e897d0a8b761585b39ddb86b3a7`.
Independent review and **22 pure synthetic tests** pass. The parent executed the entire
read-only preflight in a separate fresh directory: exact container metadata, Compose,
terminal masking availability, network/project membership and owned-resource absence all pass.
No target operation or global bootstrap attempt occurred. Web/API/realm discovery returned
HTTP 200 with the exact localhost issuer. This is readiness, not successful recovery.

The Human has broadly authorized terminal execution. Computer Use nevertheless rejected
opening macOS Terminal; no alternative tool was used to bypass that restriction. The corrected
v2 command was handed to the Human's private terminal under the already approved password
entry boundary. Actual backup, restore, recovery and resumed management login remain pending.


## Actual retained recovery evidence — 2026-11-01

The Human completed v2 in the private terminal. Safe phase evidence records successful
original graceful stop, opaque backup, isolated clone restore, clone removal, exactly one
bootstrap with verified completion, temporary keeper removal, original full-ID restart and
public health; final return code is 0. The first clone readiness poll returned 2 and its
bounded readiness check then returned 0; restore followed readiness. The durable bootstrap
attempt marker now exists and must not be removed or retried. The retained backup stays private.
Parent TLS checks returned Web 200, API health 200, realm discovery 200 and exact localhost
issuer. No retained DB/realm/volume reset or ordinary-account password change occurred.

Browser reached a fresh master login after one transient third-party-iframe timeout and
visible Try again. The exact temporary username is prepared and password entry handed to
the Human. Temporary management login, original-admin password recovery/login verification,
temporary-account deletion and normal Business login are not yet verified. The three ordinary
test accounts and platform grants have not yet been created.


## Browser recovery continuation — 2026-11-01

The controlled browser now shows the temporary administrator and working Users/Realms navigation.
The existing master `local-bootstrap` ID was read from the normal UI. Human completed its password
reset with Temporary Off; the password dialog closed and the existing credential row showed the
new creation time. No password or credential details were read. The agent signed out the temporary
session and prepared a fresh original-admin login; Human independent login verification remains
pending. Temporary-account deletion has not occurred. No bootstrap command was repeated.


## Login-spinner observation — 2026-11-01

Human reported both login pages spinning after submission. Public TLS-verified Web HTML,
API health, both realm discoveries and the master console returned HTTP 200 with bounded low
latency; the original Keycloak and database containers were running without observed OOM or
restart. This proves endpoint availability, not authentication success. The business theme
showed its combined invalid-credentials/account-lockout message; it cannot distinguish an
incorrect password from a temporary or permanent lockout. The master page showed a fresh empty
challenge. No credentials, cookie, token, login POST body or private identity-table row was read.

Old browser pages timed out in full DOM snapshot capture, while the visible body-text read and
a newly opened master challenge responded. This is not proof of a server root cause. One fresh
original-admin page was prepared for Human password entry; the separate manual-realm business
account was not retried automatically. No service restart, password reset, bootstrap replay,
account creation or temporary-admin deletion followed this observation. Independent original
administrator and normal business login remain pending.
