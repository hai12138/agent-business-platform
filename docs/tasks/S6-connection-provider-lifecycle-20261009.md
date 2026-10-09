# S6 Provider connection and same-process continuation

Status: **PASS_WITH_LIMITATIONS — bounded synthetic connection/lifecycle closure**. Branch `codex/s6-c5-runtime-20261008`;
entry `43fbb4f`. Sole implementation writer in the main checkout. Authority is the
approved CR-S6-LOCAL-MODEL-001 A1+A2+A3, CR-S5-RMD-001 A3 and the coordinator's explicit
0064/new-path/synthetic-lifecycle continuation and response-read P2 correction request.

Sources: root AGENTS, baseline README/authority order, CONTEXT, protected historical
PROJECT_STATUS, architecture/access/execution/V1 baselines, V1/S6/S7 plans, approved
CR, model-credentials and business-analyst contracts, active Analyst/Provider records.
P0 > P1 > P2 > P3 > P4 > P5; no protected work, old migration or dependency is rewritten.

Scope: exact admitted connection receipts, durable budget before secret resolution,
current permission/binding/selection races, additive 0064 with restrictive downgrade,
and explicitly injected synthetic same-process lifecycle using the API's memory store.
Default composition stays closed. No actual provider selection/spend/content admission,
Human password/API Key read, browser/CUA, trust import, service startup, grant, automatic
migration, external notification, push or PR is included. 0060 drafts stay untouched.
Stop after this bounded loop, evidence, independent review and local checkpoints.

## Delivered result

The three owned drafts are completed. Provider selection pins the internal immutable
admission at connection-test acceptance. The existing unknown/one-attempt fence commits
before the Provider ledger atomically reserves money/attempt capacity; only then can
credentials resolve. Exact current selection, binding, Human permission and workload
are rechecked before resolution/send and result application. Removal/replacement,
revocation, credential rotation, unknown outcomes and restart do not cause another call.
The optional successful completion ID is omitted field-by-field from legacy responses;
old ten-key payloads and null fields are unchanged. Web accepts and displays the actual
real/synthetic evidence discriminator and preserves the original three POST fields.

0064 adds three nullable references, immutable admission pinning, exact claim/completion
association and per-transition revision/Outbox/command completeness. It refuses both
legacy-test adoption and synthetic Provider success without a ledger completion. A
multi-update transaction cannot omit an intermediate revision/event. Down refuses any
Provider connection history, including accepted work. Existing 0061/0062/0063 files
and all unowned 0060 drafts remain unchanged.

An optional TEST `ProviderRuntimeConfiguration` is wired through create_app,
create_production_app and the existing single-process HTTPS launcher factory. It shares
the API credential service/store and exact access/database; worker/reload/environment/
database/real-transport mismatches reject before reading selection. Default creation
starts no background thread. Only an explicitly injected synthetic transport is
accepted by this lifecycle. There is no environment arm switch or HTTP activation API.

The private non-secret snapshot binds project, action, content hash, approval reference,
expiry, exact admissions and registry/Turn mappings. FD-based bounded reads reject
symlinks, hard links, wrong ownership/mode, oversized data, duplicate JSON keys and
invalid/expired records. Every dispatch eligibility check rereads it; atomic replacement
keeps the same memory session. Removal while running blocks secret resolution/send.
The serial background thread leaves HTTP responsive. Each selected Analyst task is
isolated from another's rejection; rejected accepted tasks require an explicitly changed
operator snapshot before reconsideration. Shutdown closes eligibility, stops new claims
and drains the current operation. It cannot recall sent bytes or forcibly terminate a
hung injected transport/DB call; no absolute shutdown-time guarantee is claimed.

## Verification

- **156 PostgreSQL/integration checks PASS** across 32 Analyst Provider, 29 new
  connection/lifecycle, 47 Provider ledger, 30 existing credential and 18 HTTPS ingress
  cases. All content/credentials/transports are synthetic. Six Analyst cases execute
  the real HTTP adapter with only DNS/TLS sockets replaced, cancel during first chunk
  or EOF, and preserve unknown accounting without model failure. The configuration
  gate cases prove TEST/single-worker/no-reload/exact-DSN/synthetic-only composition.
- **459 offline tests PASS** across snapshot, credentials/API/authority/repository,
  launcher, Provider protocol/boundary/destination/egress. Includes actual ASGI
  lifespan startup/shutdown through production security middleware. The launcher
  forwarding test constructs a server object and never starts it.
- **94 Web tests PASS**, exact-key compatibility and Provider receipt negatives;
  application TypeScript with incremental writes disabled, scoped ESLint and Vite
  production build PASS. Existing large-chunk warnings remain. No browser/visual or
  actual model acceptance was run or inferred.
- Scoped Ruff and strict mypy PASS; baseline validator PASS. Independent read-only
  reviews found and closed response-read cancellation semantics, live mapping revoke,
  per-transition SQL completeness and rejected-task starvation. A test-isolation
  comment was fixed: snapshot removal is now proved while the runtime is still active,
  independently of the separate in-flight shutdown test. No unresolved source conflict.

Exact execution logs are retained in the ignored task evidence directory, including
`connection-pg-expanded.log`, `provider-connection-final-pg.log`,
`provider-runtime-config-gates.log`, `provider-connection-offline2.log`,
`provider-credential-boundary-regression.log`, `provider-launcher-final.log`,
`connection-web.log`, `provider-web-static.log`, `provider-web-lint.log` and
`provider-web-build.log`. Overlapping test runs are not added to the above totals.

## Joint 0063/0064 backup and recovery

A complete custom-format dump of the synthetic prerequisite fixture plus 0062/0063/0064
was restored transactionally into a new retained database on the existing qualified
ARM PostgreSQL. **82 platform tables / 342 rows** compared equal; **543 constraints,
198 triggers, 71 functions and 170 indexes** compared equal. Both receipt chains decode
identically, pending/unknown and budgets survive, actual immutable updates fail with
their exact existing SQLSTATE, and both operational down attempts refuse retained
history and roll back without changing data or guards. A new lawful revocation advances
the restored sequence; all old rows remain, including append-only authorization audits.
A new memory store reports the restored credential unavailable. Original resource
StartedAt/image/running state and protected hashes remain unchanged.

Backup SHA-256: `4170cdcd12c974ab6a5ee0736c5e2623f5530ff5cab853ff121a334f01200071`.
New retained database: `provider_joint_restore_47bcd05f79a7`.
Evidence: ignored `provider_joint_restore_47bcd05f79a7-evidence.json`, dump and
`provider_joint_backup_restore.py` under the task's local evidence directory. Earlier
harness attempts and their new recovery databases/dumps are preserved; no old artifact
was overwritten. The initial harness corrections used the real Analyst revision field,
its existing P1005 immutable error, and the actual decision_audit table for lawful new
read audits; no guard or assertion was removed to obtain PASS.

This proves application-database content/structure recovery for the synthetic joint
fixture. It does not prove cluster roles/ACL backup or deployment of the complete manual
63-file sequence. The manual environment's approved 61-file snapshot remains unchanged;
0063/0064 need a separately recorded operator snapshot/application step there.

Migration SHA-256 (UTF-8/LF):

- 0063 up: `c66ebf47baa93e30d5f12272e7cc10bf327adddcc215de823aa8c093343bcfb5`
- 0063 down: `6ccc11569e65154d840eff8e4a07e7976402a630d542196342c98df5d362398d`
- 0064 up: `e93b27f26ef62d93aaf90034f27bee328b7d8b82d701f95c2389a277e9f43ffc`
- 0064 down: `df10c2d60275b5f26b223abf3ffc975d0c200edff3da25c7f12ce9fa482fbecf`

## Handoff boundary

The response-read P2 correction is checkpoint `a9b35a4b3d80d57d247084b53ba2cfd24e8f40af`.
The following connection/lifecycle checkpoint contains credential domain/service/storage,
0064/runner, private snapshot/worker factories, Web decoder/UI, directed tests and this
contract/migration record. Explicit staging excludes all protected historical work and
all generated evidence. Protected41 / original dirty42 / archives9 / locks5 / historical
backups2 remain intact. No push or PR.

Next ready: independent fixed-commit review and the separate manual environment work
once Human password and browser trust completion are reported; introspection service
credential configuration remains to finish there. Real supplier/model/tariff/budget/
content admission and actual calls remain unapproved. The memory store, migration
snapshot and runtime injection need concrete operator composition for that environment;
this checkpoint intentionally does not silently enable a real transport. Calendar,
Agent runtime acceptance, external notifications and full S6/V1 remain separate gates.
Stop after this bounded handoff; do not start another phase automatically.
