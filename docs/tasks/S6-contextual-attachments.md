# C4 contextual Attachment — bounded implementation

Status: PASS_WITH_LIMITATIONS (C4A only), 2026-10-05. Branch `codex/s5-remediation-real-test-delivery`,
start `740e5d021c3149a29b5b732d372467d32cc370a1`.

## Authority, sources and minimum scope

The coordinator explicitly requested actual C4 implementation after C6, reusing File
storage and existing Conversation/Instance authority. Ordinary interface/additive isolated
persistence work is delegated by `V1-reuse-first-execution-plan.md`; new authority and
protected-path overlap remain stop conditions. AGENTS and P0 > P1 > P2 > P3 > P4 > P5
apply. Sources: Product/Domain/Architecture/Access/UI/Frozen UI/Execution/V1 DoD baselines,
ADR 0004–0007, CONTEXT, protected historical PROJECT_STATUS, the V1 and S6 complete plans,
content-lifecycle/conversation/access/runtime contracts, U06/G06 Figma mapping and code.

Implement **C4A owner-bound Conversation attachments** first. An Attachment references
an existing immutable File, one stored Conversation and its exact Agent Version/hash;
it is not a message, model input, Business Fact, Instance mutation or Knowledge Asset.
Conversation may assemble multiple exact Business versions: never invent one default
Business/Instance or associate a first routing target. Sharing/transferring into a stored
Instance is a separate explicit operation under the decision packet below.

Use the same enabled Human owner/current Agent entry checks as Conversation commands,
plus independent current File read and enabled TEST File. Mutations require active
Conversation and expected Conversation revision; archive/entry narrowing/owner mismatch
deny. No new grants or bootstrap authority for this private interaction metadata. Upload
continues to require existing installation file/create; association does not grant it.
File ownership alone grants no access. Lists omit inaccessible File references without
unfiltered counts; individual read/download/receipt lookup recheck the full intersection.

Reuse original-byte storage, finite UTF-8 TXT/Markdown 2 MiB/aggregate 64 MiB profile,
ContentClient upload and actor-scoped upload receipts. No new parser, blob store, format
claim, dependency, network call, provider or egress. API mode has no preview fallback.

## Reviewed technical change

Add a closed Conversation attachment API with list/associate/read/download/remove and
actor+Conversation+operation+key receipt lookup. Server derives owner, environment, exact
Agent Version/hash and File SHA-256. Caller provides only File ID, purpose, expected
Conversation revision, idempotency key; removal also pins Attachment revision.
No caller-supplied owner, Business/Instance, digest, verification or access scope.

Additive 0056 stores immutable associations, retained removal evidence, receipts and
identity-only events. Same File/context association deduplicates without second content;
same command/key returns the original result after current checks, changed content/key
conflicts. Removed references remain historical; no delete or automatic reattachment.
Writes/event/receipt are atomic under the existing platform security transaction/latch.
Exact Conversation/File/Agent source integrity is constrained in PostgreSQL. Existing
schemas/migrations and snapshots are unchanged; explicit owned fixture up/down only.
Rollback disables the new router/composition and retains all facts; restrictive fixture
down must fail atomically on unknown dependents. No startup migration.

Reuse existing Web/H5 Conversation surface and shared overlay/form components. Per-tab
recovery stores actor/context/revision/command/File IDs only, never bytes, purpose, bearer
or message text. Upload and association are two distinct commands: unknown upload or
association blocks resend until explicit receipt lookup. A known uploaded File remains
available for explicit association to its original context, never a newly navigated one.
Cancel before send makes no write; cancelling/closing after upload leaves the File intact;
unknown commands cannot be discarded as though rolled back. Identity changes clear visible
protected state and stale replies cannot mutate the new session's recovery state.

## Instance authorization decision (unimplemented)

There is no Instance attachment write action in the current catalog. `business_resource`
has read/execute, while each Human Task mutation is independently granted; broadening
read or reusing execute/complete would silently add authority. Proposed minimal extension:
Business-domain `business_attachment` actions **read, attach, detach**, each independently
granted against the stored Instance ID, exact Business/Version, TEST environment and
current principal/scope. Require existing instance read and File read as well. No default
grants, new role, ADMIN_ACTIONS expansion, Conversation-to-Instance auto-copy or model send.
Instance derives its immutable version from stored Runtime facts; Agent entry never
substitutes for Business authority. The same stored Attachment is shared across Web/H5
and My Work only through that permission intersection.

Proposed Instance routes follow the existing `/v1/business-instances/{instance_id}` prefix:
GET/POST `/attachments`, GET `/attachments/{id}`, GET `/attachments/{id}/content`,
POST `/attachments/{id}/remove`, and GET `/attachment-receipts/{key}?operation=attach|remove`.
Map list/detail/download/receipt to `business_attachment/read`, association to `attach`,
and removal to `detach`; all intersect current instance read and File read. Upload remains
independent `file/create`. Receipt lookup additionally rechecks its original operation.
Exact known existing paths: `apps/api/agent_platform_api/authorization/catalog.py`,
`authorization/http.py`, `main.py`, and shared Runtime detail/interaction UI; new service,
repository, DTO, tests and next additive migration. None requires a known protected-path
edit; recheck the manifest before implementation. `docs/PROJECT_STATUS.md` remains protected.
The delegated ordinary interface/migration scope permits technical designs but does not
approve a new Business action catalog or broaden read/execute/complete. That is the exact
remaining authority difference. No role grants, ADMIN_ACTIONS or new global resource creation.

This new authority needs explicit approval. Alternative: complete only C4A now and leave
Instance attachment writes unavailable. Do not implement the three catalog actions or
Instance persistence/UI before the decision. A future approved slice must test exact
historical Business Version, independent grants/deny overrides, cross-user visibility,
revocation/disabled sources and unchanged Runtime Task/Instance facts.

## Acceptance and protection

Test real owned PG/HTTP: immutable byte/hash/source association; duplicate/racing commands;
atomic rollback; current owner/entry/File authority; disabled source and archived context;
cross-user/context receipt and download denial; retained removal/history; restart and
restrictive migration. Frontend/browser: upload unknown and accepted recovery, explicit
association, duplicate/remove/cancel/navigation/token changes, Web/H5 same identities and
no auto Knowledge/model operation. Run applicable full regression, lint/typecheck/build,
baseline/workflow checks; report synthetic identity/transport and human-visual limitations.

Protect all 41 dirty paths and nine archived originals byte-for-byte. Four paused
provider files, DSH Core, formal Figma, dependencies, security settings and existing
services/volumes stay outside scope. Evidence is ignored `.local/s6-attachment-20261005/`.
Explicit staging/full diff review/local checkpoints only; no push/PR. Stop at the bounded
checkpoint or a specific unresolved authority conflict; independent work may continue.

## Independent external blockers

Four dependency images are acquired; RAGFlow stopped at the host-memory bound twice.
No automatic retry, cleanup, resource/limit/security change or engine startup. Scout's
PURL/layer-digest transmission is unapproved; do not scan. Docker automatic-analysis
state is unknown. The earlier settings-file read was rejected by automatic approval
review; no workaround. Its async narrowed-read question returned only `accepted: true`
and **no request id**, and received no approval. Do not repeat or execute it.
Minimum decisions remain: an explicitly approved resource/acquisition plan for RAGFlow,
and separate permission for public-image PURL/digest transmission or an approved offline
scanner/DB. Real model credentials/provider/spend/data, SSO, human visual and PROD remain
separate. Gate A NOT_PASSED; Gate B NOT_STARTED.


## Implemented checkpoint and validation evidence

The implementation consists of 24 explicit owned paths: the closed DTO/service/router and
repository; additive 0056 up/down; current authentication route wiring and app composition;
one PG/TCP/process test module; shared attachment client/recovery tests and Web/H5 panel;
small backwards-compatible upload-key/binary transport seams; three browser fixture files
and harness; this record, contract, implementation map and V1 plan pointer. No permission
catalog or Instance implementation is present. The existing four paused provider groups
remain excluded and untouched. All source/evidence hashes are retained under
`.local/s6-attachment-20261005/`; no generated evidence is committed.

- Applicable backend: **1546 passed in 694.68 s**. Command: `docker exec` the previously
  owned `contentclose-20261004-recheck-runner`, `PYTHONDONTWRITEBYTECODE=1`, API/tests
  in `PYTHONPATH`, `python -m pytest -o addopts= -q -p no:cacheprovider`, with explicit
  ignores for `test_provider_boundary.py`, `test_provider_http.py`,
  `test_deepseek_protocol.py`, `test_agent_model_policy.py`. This run collected the initial
  ten attachment cases; five final additional cases are covered in the focused result
  below. Production backend source did not change after the full run began.
- Frontend: `pnpm --dir apps/web test`: **497 passed, 81 files**; lint and build (including
  TypeScript) passed. Existing >500 kB chunk warning remains; no bundler/dependency change.
- Ruff: eight scoped source/test paths passed. Strict mypy `--follow-imports=silent`:
  seven touched backend source files passed. `git diff --check` passed.
- `python tools/validate_baseline.py`: PASS. `python tools/validate_workflow_boundary.py`:
  PASS, 990 files, REST-only Workflow boundary. No baseline/DSH/dependency edit.
- Browser: final `tools/frontend-s6-attachment-browser.cjs`, **seven groups passed** at
  `.local/s6-attachment-20261005/browser-1791165627159-815c69e9/`: lost upload + reload;
  lost association + original-context navigation; contextual original-byte download;
  H5 same association + bounded viewport; removal cancel/lost-receipt recovery; cancel
  ready association while retaining File and refreshed Conversation revision on reopen;
  identity generation/current denial clears UI.
  Real production Conversation/components/HttpRepository, explicit HTTP transport doubles;
  synthetic server state is fixture-only. No knowledge/model/provider endpoint was called.
  The agent inspected screenshots; formal/human visual approval is not inferred.

The owned PG/runner IDs, labels, read-only workspace mount, network namespace and
`s1_identity_test` database/user were checked before migrations/tests. No shared database
was used. Existing 19 container identities and single named volume remain present.
The task's temporary Vite listener is closed; prior services were not stopped. No engine,
scanner, image pull, Docker settings/ACL change or new credential access occurred.


Final focused command: the same owned runner and flags, selecting
`tests/test_conversation_attachments.py`: **15 passed in 23.08 s**. This includes the initial
ten cases plus live entry audience/user lifecycle, restrictive migration rollback, fresh
independent Python process using application composition, and distinct associations/receipts
for the same File across Web/H5 Conversation contexts. TCP binary download bytes and
no-store/nosniff headers also pass. Counts overlap the full suite and must not be summed.
The user-disable fixture preserves a second trusted administrator through existing role
services; the last-administrator guard was never disabled or weakened.

## Handoff and next ready

C4A is PASS_WITH_LIMITATIONS; all 41 protected dirty paths and nine archived originals
remain byte-identical. Explicit 24-path staged names/full diff reviewed before local
checkpoint; actual commit identity is reported in the coordinator handoff and ignored
completion evidence. No push/PR. Sources and P0 priority are listed above; no unresolved
product/source conflict or protected overlap was found for this bounded slice.

Limits: real PG/HTTP with synthetic external identity and candidate-test Conversation
fixtures does not prove ordinary runtime model integration. Browser uses transport doubles,
not real browser-to-backend/SSO. TXT/Markdown only, per-tab local recovery, terminal removal,
100 retained references per Conversation; no cross-device lost-correlation recovery. Human
visual, real SSO/model/engine/PROD remain open. Instance-specific current Business authority
and exact Business Version behavior are unimplemented pending the explicit decision packet.
Gate A NOT_PASSED; Gate B NOT_STARTED. RAGFlow resource/acquisition and scanner metadata
permissions remain separate; Docker settings limited read is unapproved with no public
request id, and automatic-analysis state remains unknown. No further settings attempt.

Next ready: coordinator obtains a decision on the precise Instance action/route/data-scope
packet above. On approval, scope that separate slice against the protected manifest; do not
automatically alter the catalog or start engines. Stop after this C4A checkpoint.


## C4B approval superseding the pending decision above

User explicitly approved the Instance authority package on 2026-10-05 02:08:18 UTC,
including creator-only detach and terminal read-only. The implementation and precise
Instance `self_owned` scope are owned by `S6-instance-attachments.md`; historical C4A
results above remain unchanged. Public Scout PURL/layer-digest transmission was approved
separately at the same time; current scan results are in `S6-public-image-scout-triage.md`.
The temporary WSL 8 GiB acquisition plan was approved at 02:30:08 UTC and is a separate
resource operation, to follow completed tests and verified task-PG backup/recovery.
