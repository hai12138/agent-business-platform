# Workflow Engine Adapter

This module contains the minimal platform-owned `WorkflowEnginePort` / `WorkflowEngineAdapter`
REST boundary validated by GATE-WF-01 and the explicit S3 Runtime worker integration.
Only this adapter calls Flowable; callers receive immutable platform records and controlled errors,
not Flowable DTOs, Java types, credentials or exception stacks.

Flowable alone owns its database, credentials, schema migrations, and `ACT_*` tables. Direct JDBC access, private-table reads/writes, and starting a release by an unqualified “latest” process key are forbidden.

## Contract and failure boundary

S3 task completion sends its declared outcome and a task-specific platform command marker in
the same public complete request. Recovery requires an exact ended historic task association and
that command marker in the same process's historic variables. The worker never treats absence
from a runtime task page as completion and never replays an uncertain completion. The public
[Flowable REST task actions and history reference](https://www.flowable.com/open-source/docs/bpmn/ch14-REST)
defines the transport; pinned 8.0.0 Compose evidence validates this implementation separately.

Operations: health, deploy BPMN, read deployment/definitions, start by exact definition ID,
read runtime/history instance, list/read tasks, complete/claim/release/transfer/delegate/resolve,
cancel an owning process while retaining history, and inspect Timer jobs. Timer inspection is
read-only; there is no execute-job shortcut. Task reads expose bounded 100-record pages and total;
the worker validates associations and observes all pages before persisting new occurrences. Other
gate collection operations remain bounded to 100 records. Missing task observations never imply
completion. Association URLs in older REST response shapes are parsed for IDs only, never followed.

Delegation uses one public task update to set original owner, delegate assignee and pending state;
the public resolve action returns it to the owner. It never completes the workflow node itself.
Assignment markers occupy the adapter-owned engine task description, not a product business field.
Cancellation uses a unique platform command delete reason and never cascade-deletes history.

Every result carries the caller's trace ID, also sent as `X-Correlation-ID`. HTTP authentication is
server-side Basic authentication; HTTPS/internal isolation is required outside local loopback tests.
The HTTP client has an explicit timeout, response bound, no environment proxy and no redirects.
No operation automatically retries. Write transport failures/5xx/invalid responses mark
`outcome_unknown=true`: reconcile before deciding whether a future write may be retried.
Unknown resources, denial, invalid requests, conflict, unavailable engine and timeout are controlled
codes. A successful empty task-completion response is valid; an empty health response is not.
Error bodies are discarded rather than propagated. No production retry/compensation claim.

## Reproduce GATE-WF-01

Use the existing repository Python environment, Docker and Compose. No new package installation.

```powershell
docker pull --platform linux/amd64 docker.io/flowable/flowable-rest:8.0.0@sha256:85fdcc11ef434cd49a4e5e101054390caa740096c5f75feeeecb26bdcc2f81d6
docker pull --platform linux/amd64 docker.io/library/postgres:16-alpine@sha256:1a66d744c1b459e13b05a8fca341da84cb63383e99ce262210efee5a319d4551
apps/api/.venv/Scripts/python -m pytest services/workflow-adapter/test_workflow_adapter.py -q
apps/api/.venv/Scripts/python tools/validate_workflow_boundary.py --self-test
apps/api/.venv/Scripts/python tools/validate_workflow_boundary.py
apps/api/.venv/Scripts/python services/workflow-adapter/smoke.py --start-isolated-compose
```

Linux uses the same commands with `.venv/bin/python`. The smoke requires free loopback port 18090
and cached exact images; it refuses implicit pulls, creates a unique `wf-gate-*` Compose project,
and starts only `flowable-db` and `flowable` from the formal `infra/compose.yaml`.
The underlying invocation is:

```text
docker compose --env-file .local/workflow-gate/<run>/compose.env -p <run> -f infra/compose.yaml up --detach --pull never --wait --wait-timeout 180 flowable-db flowable
```

Generated credentials stay in the ignored per-run directory; never commit or share `compose.env`.
The authenticated endpoint is `http://127.0.0.1:18090/flowable-rest/service`.
Readiness polls `GET /management/engine`. Runtime reports `8.0.0`; the older embedded Spike's
`8.0.0.0` spelling is not used to replace the image pin. Java and PostgreSQL versions are read inside
their containers. The engine's own startup log confirms a PostgreSQL driver connection; no SQL is run.

Fixtures exercise start -> human review -> end and start -> PT8S timer -> human task -> end.
The Timer assertion observes an actual Timer job before automatic execution and a real downstream
task afterward. Polling merely observes engine state; no mock, job-execute API or fabricated result.
The same process key is deployed twice; both instances start using exact stored definition IDs.
Restart runs while both instances/tasks exist and preserves the same database container and volume.
Real timeout uses a controlled pause of this run's Flowable container; unpause occurs before cleanup.

`result.json` records normalized trace receipts, pins, runtime versions, checks and input hashes.
On success or failure the harness stops its own services and retains containers/database volumes
for inspection. It never deletes volumes or touches the existing S1 database. Retained failed-run
fixtures are evidence, not production data. Repeated runs use fresh isolated volumes.

## Evidence and exclusions

S3 adds an explicit optional `--platform-runtime` flag to the same isolated smoke. With the
guarded `S1_TEST_DATABASE_URL` fixture configured, it additionally exercises platform Frozen
version -> durable deployment -> exact process instance through RuntimeDispatcher and the
public adapter. It resets only the dedicated disposable platform test schemas through their
existing guarded fixtures. This tracer bullet does not replace full S3 Human Task/UI acceptance.

The optional test also discards successful write responses at the adapter boundary, then verifies
read-only exact correlation recovers the real deployment/start without duplicate engine records.
This is injected response loss, not a claim of a real network timeout during those writes; the
original gate separately checks actual health timeout using a controlled container pause.
The platform fixture now also freezes a Human workflow through public authoring and real Role
binding, starts it, and verifies the actual worker persists its real task with a stable platform ID
and currently authorized participant. The evolving S3 gate additionally verifies durable task
completion/reconciliation, task management, required-work aggregation and a declared applicant
return/supplement loop followed by a real engine Timer. It records actual test counts and rejects
skipped/empty acceptance. Full S3 UI/status/recovery acceptance remains separately tracked.

CP6 adds three dynamically authored Businesses with random field/node IDs: two-step designated
procurement, three-step claimed work orders, and all-required sample borrowing. All use the same
Core, tables and generic Interaction projection. Each deploys a newer Frozen TEST version while
the original instance remains pinned; the procurement case restarts only the explicitly named
owned test engine and verifies its original task survives before continuing to completion.
The harness passes guarded project/environment-file identities for this operation. The bounded
platform suite timeout is 180 seconds, accommodating the added real restart (latest 18-case run:
85.917 seconds); no test or assertion is skipped. Repeated runs can exhaust local Docker address
pools because evidence volumes/containers are intentionally retained. Do not prune unrelated
resources: explicitly reuse an inspected owned test project or obtain cleanup approval.

Finished activity records expose only the public taskId needed to correlate Human history.
Unknown/unreconciled Human occurrences and inconsistent history-page totals prevent completion.
The final S3 acceptance matrix distinguishes real engine evidence, public fault injection and
visible browser evidence; this is not complete V1 or PROD acceptance.

Owned conditional paths consume `platform_route`, the lowercase SHA-256 digest of the UTF-8
completion outcome, written atomically with the original outcome and unique completion marker.
Source XML cannot supply executable expressions. The compiler generates namespace-qualified BPMN
formal expressions and literal duration Timers; no application scheduler or graph traversal is added.
Public semantics: [Flowable BPMN constructs](https://www.flowable.com/open-source/docs/bpmn/ch07b-BPMN-Constructs).

## Explicit TEST Runtime worker

Configure `PLATFORM_DATABASE_URL`, `FLOWABLE_REST_URL`, `FLOWABLE_ADMIN_USER` and
`FLOWABLE_ADMIN_PASSWORD` in the server environment; never check credentials into source. Apply
platform migrations through the existing controlled deployment process before starting the worker.
Using the existing API environment, run `python services/workflow-adapter/worker.py` for one bounded
pass, or add `--poll` for continuous queue observation. Each pass processes at most 100 durable
commands. The continuous worker pages through unresolved commands fairly and performs no blind
write retries. Its one-second polling observes commands; Flowable alone executes workflow Timers.
Stopping the worker preserves command receipts and running engine instances. No migration, schema
bootstrap, implicit grant, dependency installation or engine database access occurs in this entrypoint.
Logs contain only receipt IDs, kinds and states; failures withhold credentials/provider payloads.

After task reconciliation, the worker also reads exact historic process/activity facts. It validates
configured nodes and sequence flows, deduplicates Timer occurrences, and synchronizes terminal
workflow state only after platform task facts are reconciled. Explicit pinned status mappings and
their causal evidence commit atomically with Outbox; absent mappings never infer Business success.
Observation diagnostics use controlled error codes without dumping provider bodies. This is read-only
reconciliation, not engine retry/compensation administration. Unknown history leaves facts intact.

See [GATE-WF-01 record](../../docs/tasks/GATE-WF-01-flowable-rest-smoke.md). Unit HTTP fixtures
verify error mapping only; they never count as real Flowable acceptance. Actual Compose smoke
must pass after artifact/configuration changes. No S3, UI, publication, Business authorization,
production deployment, backup/restore, clustering or load acceptance is implied.
Public reference: [Flowable REST documentation](https://www.flowable.com/open-source/docs/bpmn/ch14-REST).

## S4 capability waits (incremental service integration)

The public port adds bounded unfinished receive-task history, exact execution reads and one-shot
execution signaling with an atomic platform command marker. Historic activity occurrence IDs,
not reusable execution IDs, distinguish return visits. Finished history plus the exact marker
supports read-only recovery; neither absence from a wait page nor HTTP success alone proves it.
No engine private tables, credentials in Blueprint, process-key start or automatic signal retry.

Explicit owned TEST suites `test_capability_workflow_real.py` and
`test_capability_platform_workflow_real.py` use the existing `S3_FLOWABLE_*` environment settings.
The latter also requires the guarded disposable `S1_TEST_DATABASE_URL` and API/test python paths.
It uses real candidate testing/publication, platform authoring and independent current machine
grants. The ordinary unit transport fixtures remain distinct from real engine acceptance.
Do not run resetting PostgreSQL suites concurrently or print the gate credential environment file.
The worker now opts into the governed S4 bridge/history reader with
`PLATFORM_CAPABILITY_RUNTIME=enabled` and bounded operator-only `PLATFORM_INTEGRATION_SETTINGS`.
Use the same exact TEST credential references and network permits as the API. See
`contracts/capability-management.v1.md` for the configuration/HTTP contract and separate candidate-test
worker. No auto-migration, implicit grants or external I/O in HTTP transactions is introduced.
Valid pending Event waits remain nonterminal without an error; terminal completion still requires
all exact capability occurrences to have reconciled resumes. Current real tests invoke the actual
worker process for Query and signed HTTP callback/Event, including a repeated no-op pass.
UI composition and full A/B/C/three-business S4 acceptance remain tracked in the active S4 task.
