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

## Verification, reconciliation and compensation service boundary

The approved S4 implementation now adds explicit read-back mapping to a verification declaration:
`query_input`, `query_output` and `query_correlation_path`. These optional additions are omitted when
absent, preserving older serialized contracts/digests. An old declaration without a complete mapping
is retained but cannot silently invent a runnable verification plan. Query inputs derive only from
the original input and stable invocation ID, never an arbitrary success body submitted by a client.
The declaration must send that ID unchanged and the read result must correlate back to it.

Reconciliation requires an independent current `capability_invocation.reconcile` grant and a
separately authorized exact published Query version for the original Service Identity. The service
derives Business/version/deployment/instance/identity/classifications from the original invocation;
caller-provided replacements are not accepted. Current capability state, permissions and egress
are checked before read-back and before resolving the result. Proof and original are linked by
durable invocation IDs. Wrong version/context/correlation, unfinished proof or stale revision cannot
advance the original. Inconclusive proof leaves it held; an explicit new read attempt is allowed.
Late Action observations alone never resolve a held write and no reconciliation resends the Action.

Only retryable Query failures may retry, within the declared budget (0–3), with durable observation
records and current admission checks before each retry. Each provider attempt retains its timeout
bound. Exhaustion leaves a failed Query and unresolved original effect; Action has no auto-retry.

Explicit compensation requires a verified original effect, `compensatable`, exact target reference
and `compensation_input` mapping. The operator needs the independent compensation grant; the real
Service Identity separately needs the exact target Action grant and current egress admission.
Inputs derive from the original input/output/ID. A stable child idempotency key makes repeated
requests share one compensation invocation. The immutable link preserves the original verified fact;
neither a successful compensation nor its unknown outcome rewrites or deletes that fact.

These are trusted application/service seams, not anonymous routes. Real HTTP effect/read-back and
compensation evidence is separate from governed candidate Test/Publish, HTTP API, Workflow and UI
acceptance, which remain tracked as pending in the S4 task record.

## Governed candidate contract tests

Manual catalog tests use reviewed TEST bindings and fixture inputs, not a fabricated Business or
Deployment. They require an independent platform `enterprise_capability.test` grant for the exact
version and a mandatory current TEST platform egress policy; a Business policy cannot grant catalog
testing authority. Business execution still requires the unchanged three-scope intersection and its
real Service Identity. A platform test actor is retained as a Human/Service subject, never relabelled
as a workflow machine credential. Controlled provider credentials remain server-side references.

Migration 0022 stores an immutable candidate/contract/actor/input snapshot and idempotent test intent,
with separate immutable Outbox observations. Claim and fresh admission commit before provider I/O.
Only schema-valid Query results or Action results satisfying the explicit predicate pass this slice.
Unknown Action effects are retained and never auto-resent. Interrupted runs can be explicitly held
unknown; late responses are appended as evidence without changing that state or enabling publication.

Attaching test evidence rereads the persisted run, current candidate digest, current test authority,
source binding and egress. Changed contracts cannot reuse old success. Publishing separately requires
the publish grant, a matching durable passed run and unchanged contract evidence. Test PASS neither
binds a Business nor promotes an environment. The real Query and direct-predicate Action tests are
implemented; Event/callback testing and verification-Query-based candidate tests remain pending.

## Authenticated callback receipts

An Event provider establishes an inbound wait, never a fabricated successful external response.
An async Action declares its independent `event.callback_provider` source/binding/revision; Event
contracts may use their primary provider. The optional field is absent from older serialized
contracts and hashes. Source/binding disable, environment and current machine permissions remain
live checks. Callback signing material is an operator-controlled reference, not contract content.

The bounded JSON envelope contains schema_version `1`, event_id, invocation_id, exact capability
and provider references, environment, event name and output. No Business ID or permission claims
are accepted. HMAC-SHA256 signs `ASCII timestamp + '.' + raw body`; the timestamp is UTC Unix
seconds and must not be in the future or older than the contract's freshness window. Require a
lowercase 64-hex signature, a maximum 1 MiB body, unique JSON keys and the closed output schema.
The current authenticated Subject must be the binding's Service Identity and independently hold
`capability_invocation.receive_event` for the actual invocation. Human identity never substitutes.

Migration 0023 retains immutable receipts plus an atomic Outbox. Known invocations have restrictive
foreign keys; unknown IDs remain quarantine diagnostics, never fabricated invocation facts. Invalid
signature/association input retains only safe metadata and a hash and cannot reserve an event key.
Valid `(source_id,event_id)` identity deduplicates across concurrent requests; changed payloads
conflict without rewriting the first receipt. Current authority is rechecked before duplicate replies.

Only an awaiting invocation with a schema-valid, correlated event and satisfied declared result
predicate can advance to verified. An Event without a result predicate verifies receipt, not Business
success. Unknown/terminal/inconclusive effects remain held. Valid late/inconclusive observations are
retained separately, linked to their quarantined receipt, without repeating an Action. Invalid or
unauthorized raw payloads, signatures and credentials are never persisted in these diagnostics.
Receipt, invocation observation and Outbox commit together. The local dispatcher explicitly supports
the `callbacks` stream; historical replay still needs an explicit consumer/start policy.

These are Service/Repository/Provider seams. HTTP authentication composition, real Flowable resume,
candidate Event Test/Publish and frontend routes remain separate acceptance gates. Rollback pauses
new intake/dispatch and retains receipts and unresolved effects; destructive down is fixture-only.
