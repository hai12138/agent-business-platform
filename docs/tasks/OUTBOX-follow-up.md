# Transactional Outbox follow-up — S4 implementation in progress

Update 2026-09-23: CR-S4-001 A4 explicitly assigns/approves the Identity/Organization retrofit
and immutable-fact/separate-delivery-state closure to S4. Original deferral below is historical.
Implementation and gate evidence are tracked in `S4-capability-integration-runtime.md`; approval
alone does not mean dispatcher, replay or recovery acceptance has passed.

Current S4 slice: migrations 0019–0021 capture future Identity/Organization facts and introduce
separate delivery/attempt/inbox plus an installed local journal consumer. Public PostgreSQL tests
cover atomic capture, verified attribution, explicit legacy replay without fact changes, concurrent
deduplication, bounded retry, dead-state ordering, explicit recovery and restrictive rollback.
This is foundation evidence, not the complete V1 gate: operational worker/API integration,
callback consumers, workflow continuation and final end-to-end acceptance remain in S4.
Historical events are not rewritten/backfilled. Production rollback pauses admission/dispatch
and retains pending facts, receipts and attempts; destructive down is disposable-test-only.

CR-S1-03-001 option A was approved on 2026-09-22. This record tracks deferred work; it does not
authorize implementation or start another phase.

- S1-03 owns atomic persistence of role/assignment changes and their pending Outbox records.
- A later explicitly scoped task must define asynchronous delivery, consumer contracts,
  retry/idempotency, ordering, observability, recovery and retention before enabling dispatch.
- A separate approved retrofit must address existing S1-01 Identity and S1-02 Organization writes
  without losing durable identities, memberships or history. No retrofit is part of S1-03.
- No destination, consumer, Casbin synchronization, production permission or broker is implied.
- PostgreSQL remains authoritative. Pending Outbox records are not proof of delivery, Audit Log
  completion or authorization enforcement. Outbox readback in S1-03 is diagnostic, not a committed
  consumer protocol.
- The V1 DoD Outbox delivery/retry/deduplication/recovery gate remains mandatory. Owner: the
  platform persistence/integration task to be explicitly assigned before that gate.

Future approval must include event compatibility, pending-record preservation/replay, idempotent
consumer tests, operational failure/recovery evidence, rollout and rollback. It must not use a
test-only destructive down migration as a production rollback strategy.
