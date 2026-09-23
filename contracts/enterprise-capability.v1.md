# Enterprise Capability v1 — S4 foundation

Authority: approved CR-S4-001 A1+A2+A3+A4, 2026-09-23. Separate from the frozen Business
Capability Query/Action seam. This checkpoint defines Registry service/repository contracts;
it does not yet expose HTTP execution, real Provider testing or workflow continuation.

## Identity and immutable governance

`CapabilityRegistry` creates a stable UUID and positive integer version in Detected. Configure
produces Candidate; review produces Review; the injected Provider Test Port produces stored
Test evidence; publish requires passing evidence for the exact current contract SHA-256.
Clients cannot submit a success boolean as a substitute for that test operation. A missing
test provider fails closed. Test provenance/compatibility evidence is retained with the version.

Configure clears evidence and returns to Candidate. Published content cannot be edited; revise
creates the next Candidate version with the same capability identity and without publication/test
authority. Only one unpublished candidate per identity may exist. Publication is not Business
binding or an execution grant. Disabled blocks invocation, preserving the published payload.
Deprecated refuses new binding but allows an existing exact binding only with fresh runtime checks.

Each Registry change and its immutable Outbox event commit atomically. Optimistic revision
conflicts do not overwrite another writer. Platform PostgreSQL schema `platform_capability` owns
catalog and events; migration 0014 never accesses engine/provider-private schemas.

## Contract payload

- schema_version, kind Query/Action/Event, business semantics, side effect, risk and classification;
- explicit independent query/action/subscribe authorization action;
- exact source/provider-binding revision and TEST/PROD environment;
- closed input/output JSON Schema subset: object/array/string/integer/number/boolean/null,
  properties/required/items, bounded length/items and no additional properties;
- sync/async intent, timeout, idempotency strategy, bounded Query retry policy;
- result-verification predicate and optional exact Query reference;
- Event name, required signature/freshness and invocation-ID correlation;
- explicit compensatable flag and exact compensation capability reference.

Unknown fields reject. No SQL, password, access/refresh token or credential material is a contract
field. Source binding is an opaque reference; provider configuration and controlled credentials stay
behind adapters. Action requires idempotency and verification; automatic retries are Query-only.
Event/async waits require an Event contract. Only Action can declare compensation.

## Authorization and egress

New actions are finite additions to S1, never additions to the bootstrap action set. The same
Casbin-backed AuthorizationService evaluates explicit current grants and denies unknown/revoked
state. Data egress is a separate decision over authoritative current policies, not client claims.
`EgressService` requires platform, Business and exact deployment scopes for TEST/PROD and the
destination binding identity. Every applicable mandatory allow constraint must match; applicable
deny takes precedence. Unknown/disabled/ambiguous facts fail closed. Classifications are the
existing Public/Internal/Sensitive/Restricted values, not an implicit ordinal permission ladder.

## Rollout and evidence boundary

Schema 0014 is additive. Operational rollback pauses new work while retaining catalog/history;
test-only down uses a single RESTRICT transaction and refuses unknown downstream references.
Published immutability and fact/event rollback are verified through the public PostgreSQL repository.
Real provider validation, dispatch, callbacks, reconciliation and UI remain subsequent S4 slices.
No new dependency, PROD execution, DSH or S5 is authorized by this contract.

## Durable runtime foundation (CR-S4-001)

Integration source IDs and exact binding revisions are platform-owned. Binding payloads are
immutable; disabling the latest binding revision blocks new resolution of old exact references,
without rewriting their history. Operator-owned network permits separately constrain endpoint and
resolved address admission. Source administration alone cannot approve a network destination.

Invocation admission records the exact capability contract, machine identity, human causation,
Business/version/deployment/instance/node, declared input classifications and trace. Idempotency is
unique within deployment; the fingerprint includes all command facts except the trace, so reusing a
key with different facts conflicts. The provider idempotency key is the stable platform invocation ID,
not the unqualified client key. Claiming dispatch and current authorization commit before external I/O.

States: queued → dispatching → verified / awaiting_event / result_unknown / failed; admission may
reject queued work. Unknown writes are not automatically resent. HTTP success alone is insufficient:
closed output schema and explicit contract verification must pass. A separately declared verification
Query is not satisfied by the original Action response. Late observations are retained without
automatically changing held or terminal outcomes.

Exact-version S1 resource IDs are UUIDv5(capability ID, `enterprise-capability-version:<version>`).
Finite S4 actions remain independent grants. Current machine facts and policy are rechecked at
admission and dispatch; data egress independently intersects all mandatory policy scopes. Current
runtime execution is TEST-only; PROD references do not cause PROD execution.

These public Service/Repository contracts are not yet an exposed HTTP API or completed Workflow,
callback, reconciliation, compensation or promotion contract.
