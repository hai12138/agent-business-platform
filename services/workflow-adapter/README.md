# Workflow Engine Adapter

This module contains the minimal platform-owned `WorkflowEnginePort` / `WorkflowEngineAdapter`
REST boundary validated by GATE-WF-01. It is not wired to Business Runtime or public product routes.
Only this adapter calls Flowable; callers receive immutable platform records and controlled errors,
not Flowable DTOs, Java types, credentials or exception stacks.

Flowable alone owns its database, credentials, schema migrations, and `ACT_*` tables. Direct JDBC access, private-table reads/writes, and starting a release by an unqualified “latest” process key are forbidden.

## Contract and failure boundary

Operations: health, deploy BPMN, read deployment/definitions, start by exact definition ID,
read runtime/history instance, list tasks, complete task, inspect Timer jobs. Timer inspection is
read-only; there is no execute-job shortcut. Collections are bounded to 100 records in this gate
adapter; comprehensive paging/product operations remain future integration work.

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

See [GATE-WF-01 record](../../docs/tasks/GATE-WF-01-flowable-rest-smoke.md). Unit HTTP fixtures
verify error mapping only; they never count as real Flowable acceptance. Actual Compose smoke
must pass after artifact/configuration changes. No S3, UI, publication, Business authorization,
production deployment, backup/restore, clustering or load acceptance is implied.
Public reference: [Flowable REST documentation](https://www.flowable.com/open-source/docs/bpmn/ch14-REST).
