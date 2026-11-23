# Enterprise Capability v1 — S4 foundation

Authority: approved CR-S4-001 A1+A2+A3+A4, 2026-09-23. Separate from the frozen Business
Capability Query/Action seam. The sections below define Registry, governed testing and runtime
service/repository contracts. HTTP/worker/frontend composition remains a separate acceptance gate.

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
The later sections extend these foundation records with Provider testing, dispatch, callbacks and
reconciliation. HTTP/worker composition and UI acceptance remain tracked in the S4 task record.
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

These public Service/Repository contracts are exposed through the authenticated HTTP/worker
composition in `capability-management.v1.md`. Workflow continuation is defined in
`business-modeling.v3.md`; callbacks and explicit recovery are specified below. No PROD promotion
is authorized by these TEST service contracts.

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
acceptance. The S4 final acceptance record distinguishes service/Port, HTTP/worker, real integration
and browser evidence from pending human and release gates.

## Governed candidate contract tests

Manual catalog tests use reviewed TEST bindings and fixture inputs, not a fabricated Business or
Deployment. They require an independent platform `enterprise_capability.test` grant for the exact
version and a mandatory current TEST platform egress policy; a Business policy cannot grant catalog
testing authority. Business execution still requires the unchanged three-scope intersection and its
real Service Identity. A platform test actor is retained as a Human/Service subject, never relabelled
as a workflow machine credential. Controlled provider credentials remain server-side references.

Migration 0022 stores an immutable candidate/contract/actor/input snapshot and idempotent test intent,
with separate immutable Outbox observations. Query/Action claim and fresh admission commit before
provider I/O. Inbound Event specimen verification performs no external I/O and may share the
authenticated HTTP transaction; it does not execute a provider to manufacture an event.
Only schema-valid Query results, Action results satisfying the explicit predicate, or verified
candidate Event specimens described below pass these implemented testing paths.
Unknown Action effects are retained and never auto-resent. Interrupted runs can be explicitly held
unknown; late responses are appended as evidence without changing that state or enabling publication.

Attaching test evidence rereads the persisted run, current candidate digest, current test authority,
source binding and egress. Changed contracts cannot reuse old success. Publishing separately requires
the publish grant, a matching durable passed run and unchanged contract evidence. Test PASS neither
binds a Business nor promotes an environment. The real Query and direct-predicate Action tests are
implemented, as is the signed candidate Event specimen path below. Action candidate tests may also
declare one exact already Published synchronous Query for read-back. The test intent retains its
immutable contract snapshot; absent optional snapshot fields preserve older stored payloads/hashes.
The Query itself must have matching durable passed candidate evidence. No synthetic catalog or
Business Invocation is created for this manual TEST workflow.

The current test actor independently needs the exact Query test grant. Current source/binding,
query publication and platform egress are checked before the Action, before read-back and before
accepting proof. Original Action classification is carried to the Query destination alongside the
Query classification; mapping cannot reduce protection. Mandatory input correlation maps the test
run ID into the Query, and the Query output must echo that same ID before the declared result mapping
and strict typed predicate can pass. This ID is test context, not a fabricated Business invocation.

One read-back Query follows the candidate Action attempt outside the HTTP transaction; the Action
is never automatically resent. The final observation retains schema-valid Query evidence, the test
output contains only verified mapped values, and the intent identifies the exact Query contract.
The Action transport response is not treated as result evidence. Inconclusive/unavailable/foreign
proof or changed authority keeps the test result unknown with empty verified output. It cannot
publish; interrupted runs are not auto-reclaimed. Attach/publish recheck the exact dependency and
current egress. The bounded path rejects recursive Query verification and Event read-back tests;
signed Event candidate specimens remain local inbound verification only.

### Candidate Event specimens are not runtime callbacks

`ContractTesting.test_event` accepts a signed manual specimen under the existing exact-version
Platform test grant. It is a Human-governed TEST operation, not a separately authenticated runtime
sender route. The provider binding must identify a current enabled real Service Identity; that
check grants no Business execution or `receive_event` authority. The current initiating test actor,
current operator, source, binding and mandatory TEST egress are checked before and after verification,
and source identity is checked again before attach/publish. Secrets remain server-side references.

The closed signed envelope uses `purpose: contract_test` and `test_run_id` instead of `invocation_id`,
with the same bounded schema version, event ID, exact capability/provider, environment, event name
and output. It permits TEST only. HMAC and freshness rules match runtime transport, but the two
envelopes are deliberately non-interchangeable. The run ID is assigned before the source signs it;
request-body clock or authority is never used by an HTTP facade. A source signature alone is not
enough: the output schema and any direct result predicate must pass. A declared verification Query
is not bypassed by an Event specimen.

The existing queued/dispatching/passed-or-failed test states and immutable test Outbox store the
result and raw-body SHA-256, not signatures, signing material or raw specimen bodies. Invalid
specimens cannot become publication evidence. Recovered/late evidence does not overwrite a held
test. This creates no Business Invocation, Callback Receipt, Business fact or workflow continuation.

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

Real Flowable resume is exercised with actual tested Query/Action/Event publications. Authenticated
HTTP routes and explicitly configured worker composition are specified in
`capability-management.v1.md`; frontend and full Epic acceptance remain separate gates. Rollback pauses
new intake/dispatch and retains receipts and unresolved effects; destructive down is fixture-only.

### Approved current-local L06 operator projection

The ordered local-system completion plan adds read-only
`GET /v1/capability-invocations/by-instance/{instance_id}`. Existing instance-read authority is
required first; each retained invocation also requires current independent invocation/read.
Unauthorized rows are omitted. The projection checks instance, Business, version, deployment and
node association and exposes exact capability/version, invocation state/output, continuation state
and separately evaluated reconcile eligibility. It performs no provider or engine dispatch.

`GET /v1/capability-invocations/{invocation_id}/operation-requests/{request_id}` returns only an
existing operation owned by the current actor for that invocation, after current invocation read.
Missing, foreign-actor or foreign-target records return not-found. This read never prepares work.
The local worker consumes only queued explicit operations linked to its supported active workflow;
claimed/unknown operations are not automatically retried. Existing reconciliation current-authority,
version, verification query and external-effect constraints are unchanged.

For capability-enabled versions, the existing instance summary's integration status is a read-only
aggregate of the retained start exchange and associated workflow capability occurrences/invocations.
Unknown effects or continuation take precedence over failure, then pending, then success. A prior
successful start/Query cannot hide an unresolved Action. Every association is checked against the
instance's Business/version/deployment/node; failed reads fail the projection instead of reporting
success. This exposes no provider output and requires the existing instance-read authority; detailed
invocation output still requires its independent read grant. No Business/workflow/command fact or
stored instance revision is rewritten. Both the runtime HTTP query composition and capability-enabled
Business publication query composition use this projection; versions without capability nodes retain
their existing summary behavior.

## Human-approved 2026-11-20 CR-AGENT-EXTERNAL-QUERY-001

`InvocationCommand` 的 `instance_id`/`node_id` 改为可选，新增 `origin`（`workflow` 默认且不序列化；`agent_session`；`publication_test`）与 `session {conversation_id, turn_id, tool_call_id}`。
校验：`workflow` 要求实例与节点；`agent_session` 要求会话且无实例/节点；`publication_test` 两者都没有。`workflow` 命令的载荷与指纹不变，因此无需数据库迁移（`0016` 只约束 `command.deployment_id` 与 `idempotency_key`）。
智能体来源的幂等键为 `agent-query:<会话/轮次/工具调用的 sha256>`，候选测试为 `query-test:<id>`；部署取该业务版本当前就绪的 TEST 流程部署。

## Human-approved 2026-11-21 CR-AGENT-EXTERNAL-QUERY-001（候选测试来源数据）

`InvocationCommand.origin="publication_test"` 必须携带 `publication_test {candidate_id, request_id}`，其他来源禁止携带；幂等键为 `query-test:<request_id>`。`workflow` 与 `agent_session` 命令的载荷不变。

## Human-approved 2026-11-23 CR-AGENT-EXTERNAL-QUERY-001（A-2 外部写入）

`InvocationCommand.origin` 新增 `conversation_action`，须携带 `conversation_action {conversation_id, offer_id, confirmation_id}`（其他来源禁止携带，且无实例/节点/会话/候选测试）；既有载荷与指纹不变。幂等键 `conversation-action:<确认ID>`。
运行时新增平台自动单次核对 `verify_once`：仅对 `result_unknown`，使用合约核实查询、确定性尝试 ID，不要求用户持有 `capability_invocation/reconcile`，但原命令与核实命令都必须重新准入（服务身份授权、出口、已发布合约）；不重试、不补偿；人工核对沿用现有能力操作。
