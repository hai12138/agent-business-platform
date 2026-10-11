# S6 persistent model credentials and usable test preflight

Status: PASS_WITH_LIMITATIONS (code and synthetic validation; activation pending).
Branch: codex/s6-c5-runtime-20261008.
Start: baff5a4c5766c690e71120d493bdc84bda541ec4.
Scope and approval boundary: CR-S6-MODEL-PERSISTENT-KEY-003.

Read AGENTS, canonical baseline/source order, CONTEXT, protected PROJECT_STATUS,
prior model form task/CR/contracts, execution, architecture, UI, technology and dependency
baselines. No local .agents/.codex skills are present. Original 46 dirty files retain
private fingerprints. Current API PID 69201 uses b45bc003 with memory-only credentials;
no master key/backend exists. No current service restart or real Key access is allowed.

Button root cause: new-form button is always disabled, and the saved form disables
on dirty/new Key or absent quote. Explicit same-form save/preflight will report blockers,
then require visible fee/target confirmation before dispatch. No fake success or retry.

Private evidence: .local/model-persistent-key-20261011 (excluded from commits).

## Delivered

- Explicit encrypted PostgreSQL store using pinned PyCA cryptography 50.0.2 AES-256-GCM,
  authenticated exact metadata and a separately managed master file. No default expiry;
  blank same-target edits retain, replacement/revoke retire ciphertext and qualification.
- Additive 0072 code preserves current authority/ledger guards. Startup never generates a
  key, migrates existing Keys or falls back when encrypted mode fails. Activation is opt-in.
- New/dirty form test buttons save and preflight, then require explicit target/fee confirmation.
  Missing profile/egress/budget is explained. Same-form explicit revoke is confirmed.
  Configured runtime readiness correctly derives its private exact binding at confirmation.
- Contracts/baselines, direct dependency register and license notices record the approved scope.

## Validation

All model Keys/master files/transports used for tests are synthetic. No user Key was read,
filled, migrated or sent; no paid provider request or real queue/Analyst dispatch occurred.

- Targeted Python: 333 passed / 12 skipped (`python-final.txt`). The skips require separate
  pre-existing PostgreSQL fixtures; the relevant current chain ran in the dedicated database.
  A first launcher test lacked its workflow fixture import path; corrected PYTHONPATH and
  complete targeted rerun passed. No assertion was weakened.
- `pg-test.txt`: 11 passed cases (seven master-file fail-closed cases, three startup selection /
  no-fallback cases, plus one comprehensive
  dedicated PostgreSQL scenario). Covers up/down/up while empty, persistent-history down
  refusal, independent Python-process recovery of the same Key, >30-minute availability,
  changed nonce/ciphertext/AAD/owner denial, wrong/missing master, encryption-failure rollback,
  exact restart idempotency and changed-Key conflict, replace/revoke, legacy incompatibility,
  database backup/restore and existing menu/DENY/TLS/egress/ledger/Analyst synthetic chain.
- Web: 129 tests across credential/governance/readiness; build, TypeScript and changed-file
  ESLint passed. Build retains its existing large-chunk warning.
- Browser: 10 groups passed; all API responses intercepted on an isolated fixture origin,
  local source fetched through verified CA. New/dirty Key remains actionable; save never
  confirms; double-click confirms once; missing runtime reports blockers; revoke refreshes;
  bad Key/timeout/unknown are distinct; no browser storage or secret echo; no real API call.
- Ruff and mypy (15 production files), baseline validator and diff whitespace passed.
- All 46 protected dirty files retain their initial SHA-256, including PROJECT_STATUS,
  generated type info, unverified0068 and S7 drafts; none staged.

## Dependency evidence and platform bounds

Official provenance: `https://pypi.org/project/cryptography/50.0.2/` and
`https://cryptography.io/en/latest/hazmat/primitives/aead/`. Existing package versions
remain unchanged. Only cryptography50.0.2, cffi2.1.1 (MIT-0), pycparser3.11 (BSD-3-Clause)
were added to the lock and installed in a task-private test venv. Actual API venv unchanged.
The exact Mac ARM/Linux ARM/Linux x86 wheels and source hashes are locked; Mac ARM is the
executed platform. Installed five license files have retained copies/hashes, 31-package
CycloneDX inventory is saved, and public OSV batch query for the three added packages returned
no known vulnerability records at check time. This is not a complete release/image audit or
Linux runtime acceptance. Native dependency notices remain required for redistribution.

## Runtime and pending conditions

Final read-only health: API, Web login and models route 200; anonymous credential route401
with no-store. Original API69201 and Web38903 still run. API remains b45bc003 with actual0071
and process-memory credentials; it has not loaded this encrypted backend. Web serves current
compatible code. Actual0072, installation key, dependency install and API restart have NOT
occurred. Provider/tariff/egress/budget configuration remains absent.

The exact machine-specific activation package was delivered early to the parent in
`.local/model-persistent-key-20261011/activation-approval.md`. It specifies two external
owner-private key/backup directories, non-overwrite creation, permission checks, database
backup/restore before0072, locked installation and one API restart, without old Key export.
Restart clears temporary Keys; the Human re-enters them. No actual activation until the
Human expressly approves that package. Operational rollback preserves ciphertext/history;
lost master cannot be recovered and historical backups require revocation reconciliation.

One early failed isolated-test traceback included local database connection parameters.
The saved diagnostic was redacted and later runs use short tracebacks with password redaction.
No user model Key was involved and no existing credential was rotated without approval.

Protocol scope stays `deepseek-chat/1`, exact operator-qualified DeepSeek model and fixed
HTTPS endpoint; no proof of arbitrary supplier/model support. Other protocols cannot execute.
Real qualification still needs verified model/tariff validity, public destination IPs,
egress approval, fee/attempt ceilings and approval expiry, then the Human's explicit call.

User flow after activation: open existing model form, enter Key, click test to save/preflight,
read target/fee/blockers, explicitly click once when an offer is available, read outcome.
Blank edit keeps Key; new Key invalidates prior qualification; confirmed removal deletes
stored material but not historical backups or the supplier's original account Key.

Sources: root AGENTS, canonical README/P0 baselines, CONTEXT/status, form and credential
contracts/CR, predecessor task evidence and existing migrations. No unresolved source conflict.
Next ready: bounded activation only after the pending configuration approval. No next R&D phase.
