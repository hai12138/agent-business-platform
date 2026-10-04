# S6 processing attempt governance

Status: IN_PROGRESS. Start `d19e0b1c60d1b30fe864177f8dfc6c69df7c65e2`,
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

Exact internal semantics and compatibility: [content-processing.v1](../../contracts/content-processing.v1.md). G1/G2 focused run: 128 PASS in 30.52 seconds, including 29 new cases (16 offline + 13 real PG), overlapping the existing 99 content cases. Ruff and strict mypy (5 files) PASS. First PG run retained 115 PASS / 11 fixture setup errors: reversed Subject arguments, corrected using explicit id/kind; no grant or assertion weakened. Full applicable backend regression is in progress.
