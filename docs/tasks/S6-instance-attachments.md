# C4B Instance attachments — approved implementation

Status: PASS_WITH_LIMITATIONS for this bounded implementation checkpoint. Branch `codex/s5-remediation-real-test-delivery`; start `00035848e149f74f920420e8262af9f9df16ffe3`.

## Authority and bounded scope

User 2026-10-05 02:08:18 UTC explicitly approved question 1: independent Instance attachment
read/attach/detach, stored Instance scope intersected with File authority, TEST only, exact
stored Business Version, only association creator may detach, terminal Instance read-only,
removal retains File and history. No default roles/grants or administrator expansion.
This supersedes only the pending Instance decision in `S6-contextual-attachments.md`.
Ordinary API/additive persistence/UI implementation follows the V1 reuse-first delegation.

P0 > P1 > P2 > code > fixtures > assumptions. Sources: AGENTS; baseline README, Product,
Domain, Architecture, Access Control, UI, Frozen UI, Execution, V1 DoD; ADR 0004–0007;
CONTEXT and protected historical PROJECT_STATUS; V1/S6 plans; existing content/attachment
and workflow runtime contracts; U06/G06 mapping and current Web/H5 runtime detail.

`self_owned` means the stored Instance applicant as typed Human, identical to Instance
read scope; it never means File owner or attachment creator. Explicit resource IDs select
stored Instance IDs, not attachment IDs. Organization scopes require authoritative Instance
organization facts; absent facts deny, never inferred from File/creator/current membership.
Creator-only detach is an additional relationship restriction, not a grant or scope alias.
Read, attach and detach remain independently granted for exact Business/version/TEST.
All operations also need current Instance read and enabled TEST File read. Upload separately
needs File/create. Receipts are actor/Instance/operation/key scoped and recheck original
operation permission, while historical receipt reads do not mutate terminal contexts.

Add closed routes under `/v1/business-instances/{instance_id}`: attachments list/create,
attachment detail/content/remove and operation-qualified attachment receipts. Expected
Instance revision and attachment revision prevent stale mutation. Additive 0057 stores
immutable context/version/File pins, terminal removal, receipts and identity-only Outbox.
Existing Runtime/Task/Business snapshots remain unchanged. No model, knowledge conversion,
engine operation, new dependency, Figma edit, Conversation auto-copy or global resource.

Reuse existing Runtime detail and shared Web/H5 attachment presentation/recovery semantics.
Unknown upload/mutation requires receipt lookup; no automatic resend or navigation retarget.

## Validation, rollback and protection

Run isolated owned PG/HTTP permission, exact version, scope, revocation, cross-user,
creator-only detach, terminal state, stale revision, dedup/race, receipt/retry, atomicity,
restart and restrictive migration checks; frontend/unit/browser Web/H5 flow and full applicable
regression, lint/typecheck/build, baseline and workflow gates. Record doubles/SSO/visual limits.
Operational rollback disables new router/UI and retains facts; down only on owned disposable
fixtures with restrictive dependencies. No old DB reset or existing container/volume removal.
Protect the 41 original dirty paths and nine archived originals byte-for-byte; source hash
manifest retained in ignored `.local/s6-instance-attachment-20261005/start.json`.
Explicit stage/full diff/local checkpoint only, no push/PR. Stop at bounded checkpoint.
Gate A NOT_PASSED; Gate B NOT_STARTED; model/real SSO/visual/PROD gates remain separate.

## Separately approved public image inspection

User at the same timestamp approved Scout PURL/layer digest transmission only for the five
locked public candidates, first the four complete local images. No private/source/credential/
runtime data, new login/agreement/subscription/monitoring or RAGFlow scan while incomplete.
User 2026-10-05 02:30:08 UTC approved the concrete temporary WSL memory=8GB plan,
swap unchanged, download then restore. It is a separate operation after tests and the local
checkpoint: verify task PG backup/restore first, recheck other running workloads, monitor
host memory every second (start >=12 GiB; stop <6 GiB) and disk growth (stop >30 GiB),
then restore configuration and task data. No earlier rejected Docker settings read is retried.


## Completed checkpoint evidence (2026-10-05)

Implemented the closed Instance attachment routes, independent Business actions, additive
0057 persistence and shared Web/H5 production Runtime detail attachment entry. Current
Instance/version/environment scope intersects enabled File/read; creator-only detach,
terminal read-only, immutable history, atomic receipt/outbox and unknown-result recovery
are covered. ADMIN/default grants, model/provider and engine dependencies are unchanged.

Validation:
- Isolated PostgreSQL Instance attachment tests: 26 passed, 26.36 seconds.
- Applicable API regression: 1,577 passed, 729.46 seconds. Exact command:
  `docker exec -w /workspace -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/workspace/apps/api:/workspace/apps/api/tests contentclose-20261004-recheck-runner python -m pytest -o addopts= -q -p no:cacheprovider apps/api/tests --ignore=apps/api/tests/test_provider_boundary.py --ignore=apps/api/tests/test_provider_http.py --ignore=apps/api/tests/test_deepseek_protocol.py --ignore=apps/api/tests/test_agent_model_policy.py`.
  The four provider/model-policy files are outside this bounded regression; protected
  provider work was not changed or certified. An initial invocation omitted `/workspace`
  and produced nine child-worker import failures / 1,568 passes. The corrected full rerun
  passed without changes to existing tests/assertions; both logs are retained.
- Frontend: 500 tests / 81 files passed; lint, TypeScript and production build passed.
  Existing >500 kB bundle warning remains; no global splitting/refactor was added.
- Browser production-component checks with explicit HTTP transport doubles: Instance nine
  groups passed on Web/H5; Conversation seven groups passed. Unknown upload/association/
  removal receipt recovery, navigation, original download, creator restriction, terminal
  read-only and identity revocation were exercised. No real SSO or human visual approval.
- Scoped Ruff (nine files), mypy (eight source files), baseline validator, workflow validator
  and whitespace checks passed. Protected 41 paths and nine archived originals are unchanged.

Evidence is ignored under `.local/s6-instance-attachment-20261005` (focused/full backend,
frontend tests/build/lint, Ruff/mypy/baseline/workflow, browser JSON/screenshots) and the
Conversation browser run under `.local/s6-attachment-20261005`. Database tests use real
owned PG with synthetic Runtime deployment fixtures; they do not certify real Flowable,
model, real SSO or production integration. Gate A remains NOT_PASSED; Gate B NOT_STARTED.
No unresolved source conflict. Next ready is the separately approved resource operation,
then an explicit dependency admission decision; no engine startup or next feature implied.


## Approved resource operation: stopped on restore blocker

After checkpoint `62d5f3a`, the two owned task databases were backed up with custom
`pg_dump` archives and password-free globals. Independent restores into newly created
verification databases matched normalized full logical dump SHA-256. Both original
non-template databases were empty after test fixture cleanup. Archive hashes and verification
manifest remain in ignored `pg-backup/`; this proves that snapshot, not production recovery.
Immediately before stopping, only Docker Desktop WSL and the two labeled task containers
were running; the runner had no active test process. Original container/image/volume
identities and commands were captured without credentials.

The approved temporary file contained only `[wsl2] memory=8GB`; original `.wslconfig` was
absent. Docker reported 8,325,353,472 bytes RAM, but WSL's automatic default swap changed
from 4 GiB to 2 GiB. The explicit unchanged-swap precondition failed. **No pull was started**;
no new engine scan, engine startup, dependency promotion or settings-store read occurred.
The task-created config was hash-checked and removed to restore its original absence.

At 2026-10-05 03:17:58 UTC, normal Docker Desktop restart failed: initializing Inference
manager could not access its local dockerInference listener; the backend reported a startup
error. Docker remains unavailable, both original task containers remain stopped, and the
verified PG backup has **not yet been restored to the original container**. Effective original
RAM/swap and command readiness therefore remain unverified. No Docker backend force kill,
listener/cache/volume deletion, ACL/security change, factory reset or forced cleanup was used.
Only this task's waiting start/status CLI clients were cancelled after recording the failure.

This is an operational FAIL/stop condition, separate from the passed implementation
checkpoint. First restore normal Docker Desktop readiness through an authorized recovery;
then start the original PG container, run the retained `pg-preserve.py restore`, verify both
logical hashes and original resource identities, and start the original runner. Do not rerun
backup over the retained snapshot or continue the download before that restoration.
A further download attempt requires resolving the swap decision: explicitly set temporary
`swap=4GB` alongside `memory=8GB` to preserve the prior effective capacity, or approve a
changed swap capacity. Neither additional choice has been authorized or implemented here.

Evidence: `pg-backup/manifest.json`, `containers-before.json`, resource inventory JSONL,
`wsl-config-operation.json`, `memory8-preflight-stop.json` and `restore-blocker.json` under
`.local/s6-instance-attachment-20261005`. Gate A NOT_PASSED; Gate B NOT_STARTED;
GATE-DEP-01 BLOCKED. Stop for Docker recovery and the explicit swap decision.


### Safe recovery follow-up, 2026-10-05 03:30 UTC

The coordinator explicitly requested a minimal read-only diagnosis and one normal recovery
retry. Process ancestry showed one Docker backend supervisor/worker and its error UI, no
separate Inference/model process. Logs confirmed engines shutdown completed; the failed
instance was waiting at its error dialog, not still shutting down. The official
`docker desktop stop --timeout 30` did not complete successfully. A normal close request
to the identity-checked Docker error window invoked its logged `Quit` action at 03:27:18;
all prior Docker processes exited without force termination.

Exactly one official `docker desktop start --timeout 30` retry, with original config absence,
failed at 03:28:06 with the same Inference manager/dockerInference access error. Read-only
`fsutil reparsepoint query` of that exact zero-byte endpoint returned Win32 error 1920
(system cannot access the file); its ReparsePoint attribute does not establish the tag or
root cause. No competing process was demonstrated. The new error window was normally
closed too; no second restart or listener mutation was attempted.

Docker/PG/runner recovery is still incomplete. Backup archive hashes and all protected
41+9 hashes match; no secret/settings read, socket deletion/rename, ACL/security change,
forced kill, reset, reinstall, memory adjustment or image download occurred. Evidence:
`recovery-minimal-log.txt`, `recovery-normal-close.json`,
`recovery-final-normal-close.json`, `recovery-followup-result.json` in the ignored evidence
folder. The safe retry is exhausted; exact local endpoint repair requires a separately
reviewed action or user/admin repair before the preserved PG restoration can continue.
The coordinator clarified that preserving effective swap=4GB is already the user's intent;
no new 8GB/4GB attempt is to occur before complete restoration and a consolidated report.

Official CLI references: [normal stop](https://docs.docker.com/reference/cli/docker/desktop/stop/)
and [normal start](https://docs.docker.com/reference/cli/docker/desktop/start/).


### Original task services restored, 2026-10-05 07:09 UTC

Status: PASS_WITH_LIMITATIONS for the bounded recovery. The user reported manually restored
Docker at 07:04 UTC and the coordinator authorized completion of the original restoration.
The manual repair method was not supplied; no endpoint rename, Docker configuration change
or other manual action is inferred or repeated. This completion supersedes the operational
blocker above while preserving its original evidence.

Read-only preflight confirmed Docker Desktop 4.48.0 / Engine 28.5.1 / linux amd64;
`.wslconfig` remained absent. Both exact original task containers were exited. Their IDs,
image IDs, commands, labels, network modes, tmpfs and read-only workspace mount matched the
preserved snapshot. Both archive hashes, the reviewed original `pg-preserve.py` and all
41 protected paths plus nine archived originals were checked before mutation. The older
`checkpoint-status.json` was read and retained as historical evidence; it predates the
completed implementation commits and is not the current task verdict.

Only `contentclose-20261004-recheck-pg` was started first. It contained exactly the expected
`postgres` and `s1_identity_test` databases, both owned by `s1_identity_test`, with zero
non-system relations and no other client sessions. No new data conflict was found. Running
`python .local/s6-instance-attachment-20261005/pg-preserve.py restore` restored both retained
custom archives without clean/drop/reset. Each normalized full logical dump matched its
original SHA-256 `72a27c4312bb8103bb92ff7d884024a720c9d4c21da969133b36d36678299a29`.

The exact original `contentclose-20261004-recheck-runner` was then started. `pg_isready`
passed on 55432 and the runner's existing DSN established a read-only psycopg connection to
the expected database/user/port. Both original containers are running; logical fingerprints
were checked again afterward. All original 19 container IDs, eight image IDs and one volume
name remain present, with unchanged counts. Effective Docker RAM is 16,657,330,176 bytes
(approximately the original 15.51 GiB) and swap is the original 4 GiB, unused. No other
historical container was started. No memory/swap/config/security/endpoint operation,
image download, engine candidate startup or new feature implementation occurred this turn.

Evidence in the ignored task folder: `recovery-resume-preflight.json`,
`pg-before-original-restore.json`, `pg-backup/restored.json`, `recovery-completed.json` and
`*-after-recovery.jsonl`. Backups and earlier failure evidence are retained. This restores
an empty post-test snapshot; it does not certify populated production recovery, real SSO,
model calls or Gate A/B. Existing implementation regression results are unchanged; only
necessary resource/connection/fingerprint checks and document validation were rerun.
No unresolved recovery conflict remains. Gate A NOT_PASSED; Gate B NOT_STARTED;
GATE-DEP-01 BLOCKED. Stop after the recovery handoff; next plugin-page scope is a proposal,
not an automatic new implementation.
