# TEST Workflow / Human Task lifecycle composition

Status: PASS_WITH_LIMITATIONS; real engine and V1 acceptance are not claimed.

## Scope and authority

The active full-product continuation and V1 reuse-first plan authorize ordinary implementation
behind the existing S3/S5 contracts. Sources: AGENTS, baseline README, Architecture, Technology,
Dependency and V1 DoD; CONTEXT; S6/S7 plans; runtime-dispatch-admission.v1 and existing Runtime,
Human Task and publication contracts. P0 > Figma > contracts > code > fixtures remains binding.
The current main branch and original dirty/protection snapshots were checked before editing.
No protected path, migration, grant, credential, candidate status or public HTTP DTO changes.

This slice installs an explicit, default-off, single-process TEST worker into the authenticated
production factory. It reuses the existing command dispatchers, security latch, read-only unknown
outcome reconciliation, task observer, workflow observer and diagnostic persistence. Adapter
construction remains in a trusted launcher; no environment credential discovery is added.
Configuration must name the same store and approved-version engine ports. Construction performs
no I/O. Startup requires initialized persistent TEST trust and approved engine health before work.

The bounded queue reads at most 100 commands and 100 active instances per tick, with UUID cursors
advancing across blocked items and reset at page end. Each item uses its stored exact version.
Blueprint v5 commands, including Human Task commands, and v5 observations are skipped until their
independent plugin runtime admission is actually composed. Current S3 schemas enforce TEST-only
Deployment facts. Missing S5 owner admission rejects; unknown authority never falls through.
No model, Gateway, enterprise adapter, Knowledge port or plugin engine is invented here.

Shutdown stops selection between items and waits for the current bounded adapter operation.
Cancellation is not external rollback. Errors retain durable states, expose only fixed local
status codes and do not log upstream payloads or secrets. Existing lifespans are composed.
No new automatic retry of an uncertain write is introduced. Optional capability orchestration
is outside this first lifecycle slice; its observations must remain unverified without the port.

## Acceptance and stopping boundary

Verify default-off/no-constructor-I/O, exact store/auth/environment/worker/port rejection,
persistent trust and engine health gate, lifespan composition/restart/stop, bounded pagination,
v5 filtering for all command kinds and observers, exact S5 admission routing, actual production
factory with isolated PG and synthetic external ports, revoke/unknown outcome behavior and
existing Runtime/security regressions. Preserve engine-effect vs Business-outcome distinction.
Then independent review, baseline/static checks, explicit staged diff and local checkpoint.
Actual Flowable/Gateway qualification and full v5/Knowledge execution remain separately reported.
Rollback is omission of this optional configuration and retained journals; no data deletion.

## Verified checkpoint

Status: PASS_WITH_LIMITATIONS. The optional production factory now composes one serial worker
and the existing lifespan. Its S5 dispatcher routes exact persisted owner admissions to the
same application services; normal S3 commands keep their authorization. Queue and observation
selection validate receipt/instance/deployment associations before accepting v1–v4 and exclude
all v5 paths, including Task commands and reconciliation. Persistent initialized TEST trust is
checked before engine health and on each tick. Engine credentials/endpoints are never discovered.

Independent review found one shutdown P2: cancellation of shielded cleanup could release the
running guard while the old asyncio task still existed. Cleanup now joins that same task fully
before releasing the guard/executor and rethrows cancellation. A double-cancel/in-flight test
verifies refusal to restart early and absence of leaked tasks; independent re-review passed.

All **97 tests pass**: 28 configuration/lifespan/queue unit tests, 9 new real-PG composition and
security-latch cases, and 60 existing Runtime/admission/observation/diagnostic/Action security,
forged evidence and concurrent task regressions. The production factory tests use actual ASGI
HTTP, PostgreSQL and Casbin with synthetic external IdP/Workflow ports. Deploy → start → observed
Human Task → S5 Action → verified finished history runs through the background lifespan without
manual platform state advancement. Lost start/completion responses reconcile with one engine
effect; restart preserves journal/event identity; revoke-before-dispatch creates no effect.
A concurrent revoke blocks until the admitted engine effect commits, then the next HTTP command
denies. Wrong persistent environment/uninitialized trust and ambient transactions reject.
The first test runs exposed test setup errors (wrong publication URL and reused policy revision
IDs); those were corrected to existing contracts without production changes or weaker assertions.

Five new/touched Python sources and tests pass strict mypy; scoped Ruff and baseline validation
pass. Main shared web validation after Unicode normalization integration passes 124 files / 1666
tests, nonincremental TypeScript, full ESLint and Vite (existing chunk warning). This worker changes
no UI. Evidence logs remain ignored under `.local/s6-c5-runtime-20261008/workflow-lifecycle-*`.
All original 41 protected paths, 42 dirty snapshots, 9 archives, 5 locks and 2 backups match.

No real Flowable process, Gateway worker, provider, RAGFlow, external notification or PROD route
was started by this checkpoint. A trusted launcher must explicitly supply the same bounded,
approved TEST adapter to the five structural ports; the default stays off. Health version alone
does not prove endpoint ownership or full Calendar qualification. No plugin runtime admission,
S4 capability orchestration or Agent delivery queue is supplied here. Existing missing ports
remain closed. The active parent coordinates those remaining slices independently.
