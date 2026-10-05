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
