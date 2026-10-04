# S6 processing attempt governance

Status: PASS_WITH_LIMITATIONS for the uncomposed G1/G2 governance slice. Start `d19e0b1c60d1b30fe864177f8dfc6c69df7c65e2`,
branch `codex/s5-remediation-real-test-delivery`. User continuation on
2026-10-04 22:29:07 UTC delegates ordinary technical implementation and local commits.
Apply AGENTS and P0 > P1 > P2 > P3 > P4 > P5; original 41 dirty paths and nine
archived originals hash-match. No protected source, previous rejected API/formatting
patch, installed dependency, Figma, provider/model or production operation is in scope.

## Actual gap and chosen bounded implementation

At d19e0b1, 0052 and the public content service persist only immutable blocked capture,
attempt 0. Source sealing, receipt recovery, current read authority and stale draft
projection already exist. Attempts, fences, lease expiry, cancellation and correlated
observations are design-only. Do not redo existing HTTP/page wiring.

G1 defines a closed, inert processing transition kernel and read-only observation port.
G2 adds an explicit additive 0053 append-only governance journal referencing existing
intent/generation identities, using PostgreSQL, Psycopg, platform_connection/security
latch and the existing content Outbox. No engine queue, scheduler, parser or search
index is implemented. Existing 0050-0052 migration bytes and public blocked DTOs stay
unchanged. The journal is separate lifecycle evidence, never an update to the captured
intent. No default production runner, API or UI dispatch activation is added.

Current content generations remain unconfigured and non-dispatchable. Only explicit
synthetic future-admission contract fixtures may exercise queued/dispatching paths.
Those tests prove governance/persistence, not an admitted configured generation or
real parsing. Future configured-generation/admission integration must reject the old
unconfigured captures, pin actual engine/model/egress evidence and recheck current
Human + asset ingest/read + all File grants at acceptance, dispatch and observable
result. No caller boolean, frontend permission or model output can admit execution.

Reuse the existing ContentService for independently authorized journal reads and
blocked registration/cancellation where feasible. Unknown reconciliation can only
call a read-only observation interface outside database transactions; absent/ambiguous
correlation stays unknown. No write transport exists in this slice.

## Transition invariants and acceptance

- Exact intent/generation/attempt/fence and expected state revision identify every
  operation. Competing claims admit one attempt; a stale revision cannot append.
- Claim persists a finite lease and attempt before any future external send. Expired
  dispatch becomes pending_verification, never queued or proof of no effect.
- Unknown/running observations cannot authorize retry. Only correlated verified
  no-effect may permit a separately authorized retry; it creates a new attempt.
- Pre-dispatch cancellation is locally final. Post-dispatch cancellation is a request,
  keeps ambiguous external effect and forbids retry; never claims external cancellation.
- Foreign observations reject. Correlated late/old attempts retain bounded observations
  without overwriting newer attempt state. Generation isolation never changes a newer
  asset revision or promotes an old completion to published/runtime eligible.
- Append-only state/observation/event commits are atomic; no raw payload/query/provider
  error or credential is stored. Restart reconstruction preserves state and receipts.
- Tests: transition matrix, expired lease, duplicate/competing CAS, foreign/late result,
  unknown read-only behavior, cancellation race, generation isolation, current deny,
  atomic rollback and migration teardown on task-owned PG only. Offline doubles are
  labeled; no real model/engine or full S6 acceptance implied.

## Validation and stopping boundary

Use existing locked pytest/Ruff/mypy and isolated PG fixtures. Revalidate the exact
existing recheck pair and DB ownership before any fixture lifecycle; no shared/old
volume reset or resource-limit change. No new engine installation, pull or startup.
Run focused and affected regression, baseline, workflow boundary and protected hashes.
Use explicit staged paths/full diff and local checkpoints only. Stop on approval
rejection, protected overlap, source conflict or completion of this governed slice.
Evidence goes under ignored `.local/s6-processing-20261004/`; originals are not rewritten.

Real engine/model/SSO/human visual/persistent whole-stack restart and S6/S7/Gate A/B
remain pending. This is not a delivery-date commitment or a substitute RAG engine.

Exact internal semantics and compatibility: [content-processing.v1](../../contracts/content-processing.v1.md). G1/G2 focused run: 128 PASS in 30.52 seconds, including 29 new cases (16 offline + 13 real PG), overlapping the existing 99 content cases. Ruff and strict mypy (5 files) PASS. First PG run retained 115 PASS / 11 fixture setup errors: reversed Subject arguments, corrected using explicit id/kind; no grant or assertion weakened. Full applicable backend regression subsequently passed: 1458 tests in 633.84 seconds (exit 0).


## Local handoff and evidence

Plan/contract checkpoint: `9dc83ac78a65b536c018d106e35a3c0d1fcff19f`.
Implementation checkpoint follows this record on the same task branch; its exact ID
is in Git and the final handoff. Seven new implementation/test/migration files plus
this task record form that checkpoint. No push or PR is authorized or performed.

The full backend command inside the existing recheck runner was:

```text
python -m pytest -o addopts= -q -p no:cacheprovider
  --ignore=tests/test_provider_boundary.py
  --ignore=tests/test_provider_http.py
  --ignore=tests/test_deepseek_protocol.py
  --ignore=tests/test_agent_model_policy.py
```

These four paused provider/model groups are excluded, not counted as passes. The
128 focused cases overlap the 1458 total and must not be added to it. New coverage
is 16 offline transition cases plus 13 real PostgreSQL cases. Ruff, strict mypy
(5 files), baseline validator, workflow-boundary checker (963 code files), offline
uv lock check (31 packages) and whitespace checks passed. Existing frontend,
browser and old whole-stack evidence was not rerun or relabeled: no UI, public API
composition, existing content migrations/runner or dependency lock changed.

Current ignored evidence root: `.local/s6-processing-20261004/`. Key files:
`backend-full.txt` / `backend-full.exit.txt`, `pg-focused-second.txt` / its exit
file, `pg-focused-first.txt` (retained setup failure), `ruff-final.txt`,
`mypy-final.txt`, `baseline-final.txt`, `workflow-boundary.txt`, `lock-check.txt`,
`isolation.json`, `resource-recheck.json`, `capacity-monitor.txt`,
`implementation-snapshot.json` and protection/commit verification records.

The existing `contentclose-20261004-recheck-pg` and matching recheck runner retain
owner `content-wiring-closure`, task `contentclose-20261004`; the runner source bind
is read-only. The PostgreSQL test database is `s1_identity_test`, loopback port
55432 in the shared container namespace, with no host PostgreSQL publication.
Only its existing guarded fixtures applied/removed 0053. Its task-owned tmpfs is
2 GiB; sampled usage reached 853.9 MiB (not a measured peak), without observed
OOM/restart. No old container, volume, Vite, Docker setting, ACL or limit changed.
Original 41 protected paths and nine archived originals remain byte-identical.

Read-only resource evidence confirms Docker data placement on drive D, roughly
212.03 GiB free on D, 13.39 GiB host memory free and 15.51 GiB Docker total at the
recorded sample. The existing persistent generation volume and stopped container
were inspected without mutation. This is not proof of sufficient full engine-stack
capacity and grants no installation/startup authority.

Sources: repository AGENTS; baseline README, product/domain/architecture, access,
tech/dependency, execution and V1 DoD; ADR 0005/0006; existing content contracts;
[V1 reuse-first execution plan](V1-reuse-first-execution-plan.md) and
[S6 complete delivery plan](S6-complete-delivery-plan.md). No unresolved source
conflict or approval rejection occurred in this slice. Earlier rejected API/full-file
formatting changes and protected provider/model work were not retried or bypassed.

Next ready: separately scoped configured-generation/admission integration and
current-authority dispatch/observation composition after the required dependency,
resource and external model/egress evidence is admitted. The present service exposes
no queue/claim or write transport; synthetic future-admission tests do not promote
blocked captures. Repository reconstruction is tested, but persistent worker/stack
restart is not. Real RAGFlow parsing/retrieval, live provider/Embedding, SSO, human
visual approval and S6/S7/Gate A/B acceptance remain unproven. No blind third-business
input, delivery date or completion percentage is invented. Stop at this checkpoint.
