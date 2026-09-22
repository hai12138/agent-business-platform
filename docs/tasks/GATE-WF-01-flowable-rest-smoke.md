# GATE-WF-01 — Flowable REST Compose Smoke & Integration Gate

## Task and scope

Final **STATUS: PASS**. **GATE-WF-01: PASS**, based on current real Compose/REST execution,
not the historical Spike. All ten requested gate conditions passed on 2026-09-23.

Started 2026-09-23 from S2 `1c2c458d8385ec954e7a8fac52805d7c68a042d0` on
`codex/gate-wf-01-flowable-rest-smoke`. This is the S3 entry gate, not S3 implementation.
No Business Runtime, S1/S2 Domain, authorization, Blueprint or Figma change is authorized.
No new production dependency, alternate engine version, push or PR.

## Sources and protected work

Read root AGENTS, canonical baselines, ADRs 0001–0007, CONTEXT, Project Status, S0 records,
S2 acceptance, workflow-adapter guidance, infra configuration, manifests/locks/licenses and
Spike 1 RESULTS at `8d1c5f6945bfb4e3da2ff2a097e31bb911a2f1bc`.
The Spike used embedded public Java services and H2, so it cannot close this REST/PostgreSQL gate.
P0 > Figma > Contracts > Code > Fixtures > assumptions remains the authority order.

Protected: Project Status, two existing Phase 3 task documents and `spikes/**`; 32 non-ignored
files SHA-256 recorded at entry. Existing S1 test database/container remains outside this gate's
ownership. Use an isolated Compose project and retained named Flowable database volume.

## Public test seams and checkpoints

The request explicitly specifies Compose and WorkflowEnginePort -> WorkflowEngineAdapter ->
Flowable REST as the test seams. TDD adds tests at these public seams, not private helpers.
Only the engine's own container may connect to its database; no platform SQL/JDBC/table inspection.

1. Acquire the existing digest-pinned REST artifact and verify Compose/runtime identity.
2. Minimal platform-owned HTTP adapter/error contract and tests; no product API/runtime wiring.
3. Real REST deploy/start/query/task completion, actual Timer, V1/V2 isolation and retained-volume
   restart; controlled unavailable/timeout/invalid/not-found/duplicate failures and trace evidence.
4. Boundary scan, baseline/backend regression, reproducible evidence and local checkpoint commits.

An unavailable immutable artifact or failed critical scenario means gate FAIL, never a historical
Spike-based PASS. Runtime tests are pending until the current pinned image actually starts.

## Frozen artifacts

- Flowable `8.0.0`; actual REST engine report `8.0.0` (historical embedded Spike `8.0.0.0`).
  Actual Java: Zulu OpenJDK `21.0.10`, build `21.0.10+7-LTS`.
- REST image `docker.io/flowable/flowable-rest:8.0.0@sha256:85fdcc11ef434cd49a4e5e101054390caa740096c5f75feeeecb26bdcc2f81d6`.
- PostgreSQL `16.15-alpine3.24`, image digest
  `sha256:1a66d744c1b459e13b05a8fca341da84cb63383e99ce262210efee5a319d4551`.
- Formal Compose: `infra/compose.yaml`, linux/amd64, separate Flowable-owned database/volume.
- Public REST reference: https://www.flowable.com/open-source/docs/bpmn/ch14-REST

## Current evidence

Code checkpoint: `fa853fb829bd0658e0507f8f8800fbb44b0486e5`.
Final evidence/documentation checkpoint: this record's enclosing commit.
Final clean-project smoke executed from the code checkpoint:
`.local/workflow-gate/wf-gate-a3f9143b0aee/result.json` (**PASS**).
Previous complete reruns also passed: `wf-gate-a9fda823eeec` and `wf-gate-8464513c9fb6`.
Raw generated evidence and synthetic per-run secrets are ignored and not committed.
The commands, fixtures and adapter required to reproduce them are committed.

## COMPOSE RESULT / FLOWABLE VERSION

Docker Engine `28.5.1`, Compose `2.40.0-desktop.1`, linux/amd64.
The original pinned Flowable image was downloaded without changing its version/digest. The first
pull was slow; a bounded second attempt completed the same cached layers. No alternative image,
embedded engine, source build or hidden local Java was substituted.

Formal `infra/compose.yaml` starts only Flowable and its isolated PostgreSQL service in a fresh
`wf-gate-*` project. Existing Compose/lock files required no modification. PostgreSQL reports
`16.15`; `pg_isready` is healthy. Flowable's own Hikari startup log confirms the PostgreSQL driver
connection and container configuration targets the Compose `flowable-db` hostname, not host services.
This evidence uses configuration/log inspection, not database queries or engine-private operations.

Authenticated REST readiness returns the frozen engine version. The service was restarted during
active work and recovered. No database volume was deleted/reinitialized during restart checks.

## REST RESULT / BPMN DEPLOY / START

PASS through `WorkflowEnginePort -> WorkflowEngineAdapter -> Flowable REST` only.
Verified local base: `http://127.0.0.1:18090/flowable-rest/service`.

| REST operation | Observed contract |
| --- | --- |
| GET `/management/engine` | Authenticated readiness and `8.0.0` engine version |
| POST `/repository/deployments` | Multipart BPMN deployment receipt |
| GET `/repository/deployments/{id}` | Retained deployment lookup after restart |
| GET `/repository/process-definitions?deploymentId=...` | Exact definition ID/key/version |
| POST `/runtime/process-instances` | Start using exact `processDefinitionId`, never latest key |
| GET `/runtime/process-instances/{id}` | Current instance and definition association |
| GET `/runtime/tasks?processInstanceId=...` | Actual Human Task IDs/name/instance association |
| POST `/runtime/tasks/{id}` | Complete task, including successful empty response body |
| GET `/history/historic-process-instances/{id}` | Historic terminal state with end time |
| GET `/management/timer-jobs?processInstanceId=...` | Read-only observation of a real Timer job |

No direct engine Java API, JDBC, SQL or private-table query performs any workflow operation.

## HUMAN TASK

PASS: deploy -> start -> query instance -> query created review task -> complete -> no remaining
runtime tasks -> historic instance ended. Both V1 and V2 follow this real REST path.
The adapter does not implement platform Human Task authorization or expose a public product route;
that remains S3 integration scope, not an implicit permission bypass added to S1.

## TIMER

PASS: `PT8S` intermediate Timer creates one real Timer job and initially no downstream task.
The Flowable Async Executor fires it automatically; the job disappears and `After real timer`
Human Task appears. Completing that task ends the historic instance. The harness only polls REST
state with a bounded deadline; it never executes a management job, mocks the Timer or fabricates state.

## VERSION ISOLATION

PASS: V1 `gateHuman` deployment -> Instance A; V2 same-key deployment -> Instance B.
Definitions have versions 1 and 2 and distinct exact IDs. A remains on V1 with `Human Review V1`;
B uses V2 with `Human Review V2`. Both associations remain after engine restart.
Starting B explicitly uses V2's stored definition ID, preserving the frozen no-latest-key boundary.

## RESTART PERSISTENCE

PASS: controlled `docker compose ... restart flowable` while both instances/tasks are active.
Deployments, instance-definition IDs and original task IDs remain retrievable afterward.
The PostgreSQL container ID and named volume identity are unchanged across this restart.
Final retained volume: `wf-gate-a3f9143b0aee_flowable-db-data`.
No volume deletion, schema reset or redeployment is used to manufacture recovery.

## FAILURE BEHAVIOR

| Actual failure | Controlled result |
| --- | --- |
| Invalid BPMN deployment | `engine_http_error`; provider stack discarded; conservative unknown write outcome |
| Unknown deployment / runtime instance | `not_found` |
| Unknown definition start | `invalid_request` |
| Duplicate completion / unknown task | `not_found` |
| Flowable container paused during REST request | `engine_timeout` within the configured timeout |
| Flowable container stopped | `engine_unavailable`; readiness recovers after start |

All receipts retain trace IDs; requests carry `X-Correlation-ID`. No automatic retry is introduced.
Transport/write uncertainty is marked `outcome_unknown`, not represented as a known failed effect.
Unit HTTP fault fixtures additionally verify denial, malformed JSON/status, empty successful
completion, sanitized error output and propagated request correlation. These unit fixtures are
separate from real integration evidence.

The first real task-completion run exposed a 200 response with no body. A failing public HTTP
regression reproduced it; the adapter now permits an empty body only for void operations. A second
negative test exposed malformed HTTP status leakage; it now maps to a controlled error. Assertions
were not removed/weakened and no S1/S2 implementation was changed.

## ADAPTER BOUNDARY

PASS: 316 production/test code files under apps/services/modules/migrations scanned for private
table, JDBC, internal Java and provider-import coupling; negative/false-positive self-tests pass.
Business Domain has no Flowable or adapter imports. The adapter is Python standard-library HTTP;
it has no database driver or Java dependency. Existing static S0 no-private-table guard also passes.
The scanner excludes docs/infra/Spike evidence and the single smoke orchestrator, which inspects
the engine's own configuration/log marker but never connects to its database. This explicit
allowlist is not a general exception for production code. Static scanning is not a security audit.

## REPRODUCIBILITY

See [adapter runbook](../../services/workflow-adapter/README.md) for exact pull, startup, test and
cleanup commands. Main command from the repository root:

```powershell
apps/api/.venv/Scripts/python services/workflow-adapter/smoke.py --start-isolated-compose
```

The run creates local synthetic credentials and a unique project, requires cached immutable images
and free loopback port 18090, and fails if a mandatory check fails. It records normalized receipts,
image identity, Java/PostgreSQL/REST versions, Docker/Compose versions, fixture hashes and input hashes.
Stable checked input SHA-256 values:

| Input | SHA-256 |
| --- | --- |
| `infra/compose.yaml` | `b45a95e59b13600a572aea28b2f3458e81b3744ede5861e0685b24cd718505ef` |
| `infra/images.lock` | `37531de5c4de4db98676f09a4f124f1d0308bdfa1647074666512bc008d97027` |
| `services/workflow-adapter/smoke.py` | `12fdde1b555829d8e853894501c60b70a5a27d3e9843ea775d8ebb3da0801b18` |
| `services/workflow-adapter/workflow_adapter.py` | `8be0d338b7be6ed40c39549c4a90232a7a63d6671f40cc32d21b7e8513572f22` |

All gate-owned services are stopped after each run; containers and named volumes remain available
for inspection. Existing S1 services/data are untouched. No global Docker cleanup is performed.

## TEST RESULT

| Gate | Result |
| --- | --- |
| Final committed-code Compose + real REST smoke | PASS, six runtime groups; boundary/reproducibility checks also pass |
| Adapter public-contract tests | 10 PASS |
| Boundary scanner and negative self-test | PASS, 316 files |
| Full backend / unchanged S1/S2 / PostgreSQL regression | 493 PASS, 96.21 seconds |
| Existing backend lint/typecheck | PASS; mypy 108 files |
| Adapter/scanner lint and strict typecheck | PASS; mypy 4 files |
| Canonical baseline validator | PASS |
| S0 validator / guardrail regression | PASS_WITH_LIMITATIONS for three unrelated inherited gates |
| Frontend / visual QA | Not rerun: no frontend/Figma changes, as authorized |

S0's obsolete unconditional image-pull limitation is replaced by a pointer to this runtime record;
the static validator explicitly does not claim to rerun Compose. The existing organization-mirror,
LiteLLM/RAGFlow and DSH artifact limitations remain. No existing regression test is edited.

## FILES / COMMITS

- `services/workflow-adapter/workflow_adapter.py`: minimal platform-owned REST port/adapter.
- `services/workflow-adapter/test_workflow_adapter.py`: public HTTP/error regression tests.
- `services/workflow-adapter/fixtures/`: Human V1/V2 and real Timer BPMN fixtures.
- `services/workflow-adapter/smoke.py` and `README.md`: reproducible isolated real gate/runbook.
- `tools/validate_workflow_boundary.py`: source guard and negative self-test.
- `tools/validate_s0.py`: remove stale acquisition blocker, preserve unrelated limitations.
- This task record: exact current evidence and acceptance boundaries.

No changes to S1/S2 Domain, Business Blueprint, authorization semantics, Figma, dependency locks,
third-party manifests or frozen image references. Protected 32-file hashes remain unchanged.
Only explicit owned paths are staged; full staged diffs are reviewed before local commits.

## LIMITATIONS / BLOCKERS

No remaining blocker for **GATE-WF-01**. This is a single-node local Compose gate, not production
certification: no cluster/load, backup/restore, TLS deployment, runtime authorization, event delivery,
full paging, retry/compensation, process migration or S3 Business Runtime acceptance is claimed.
Gate adapter collections are explicitly bounded to 100; runtime integration must address production
query requirements. Upstream mirror/private delivery and other engine gates remain independent.
Downloads can still be slow; the verified exact image is now cached locally. Failed intermediate
runs and stopped test volumes are retained, not silently removed.

TDD supplied public-seam red/green tests; diagnosing-bugs isolated and corrected the empty-success
response issue, followed by repeated real Compose regression. No subagent, remote push or PR used.

## NEXT READY

**S3 Workflow Runtime Epic**, only after explicit user authorization. This task does not start S3,
publish any Business, push a branch or open a PR.
