# Agent Invocation — v1 (S5 TEST)

Authority: S5 and approved CR-S5-001 A1+A2. An Invocation is a retained request for one exact
Published Business Capability selected from an owner-bound Conversation Turn. It is not an
Enterprise Capability Invocation, Human confirmation, permission grant or Business outcome.

## Query admission and retained result

Collection Query mappings keep their original closed request containing `publication_id` and
`idempotency_key`. Exact `instance` / `task` mappings use the additive closed
`TargetedQueryInvocationRequest`, requiring a platform `target_id` as well. The legacy request
serialization, stored integrity hashes and response wire are unchanged. The application loads the
completed routing response,
original Human owner, exact Agent Version/hash and all exact capability source references.
The selected reference must occur in that response's single/ambiguous choices. Current enabled
Human, active Conversation, entry, runtime dependency, Business Capability and S3 query authority
are checked on prepare, matching retry and execution. A same-conversation key with changed Turn,
response or input conflicts. The durable execution/request/trace IDs never come from the client.

Gateway can forward only the stored Invocation reference. Platform authenticates transport, loads
that reference, compares its execution/trace/mode and repeats current authority checks. Query result
and Outbox commit atomically; exact retries return the same result reference and snapshot. Reads
also recheck current owner/entry/Business permission and every retained row's current visibility.
Revocation denies return of old data without rewriting the retained result. Archive denies new
execution while independently authorized history can remain readable. No Query creates a Business
Instance, Runtime command, task or Business status change.

Exact-target routing enumerates currently visible platform instances or the same My Work tasks,
then applies the selected Query mapping's exact Business Version/node, declared output fields,
capability requirement/live grant and existing S3 visibility checks to each target. It neither
chooses the first target nor accepts an engine ID or model-invented object as authoritative.
The same bounded context limit applies. The selected target is re-resolved at preparation,
dispatch, callback and receipt reads. Retained detail fields/task references that are no longer
visible deny the entire historical receipt rather than rewriting it or leaking a partial old view.

## HTTP

| Method/path | Closed request / admission | Result |
| --- | --- | --- |
| POST /v1/conversations/{id}/turns/{turn_id}/query-invocations | publication_id, idempotency_key; target_id required only for exact instance/task Query; verified current Human | 201 retained Invocation |
| GET /v1/agent-invocations/{id}/receipt | verified owner and current visibility | 200 retained typed receipt |
| POST /internal/agent-invocations/execute | independently signed Gateway transport; only invocation_ref | 200 correlated typed receipt |

The internal route is not a Bearer-user API. It accepts at most 4096 request bytes and authenticates
the exact raw body before loading the Invocation. No uploaded actor, mode, successful result,
confirmation, URL, tool name or permission is accepted. Unconfigured services fail 503; bad signature
is 401, current denial 403 and changed stored correlation 409. No HTTP route exposes an unauthenticated
worker or model completion. User APIs retain the existing authenticated transaction boundary.

The callback uses `platform-agent-invocation/1`, documented in the separately pinned
[Gateway forwarding profile](../services/dsh-gateway/forwarding/README.md). Its independent 32-byte
key, fixed direction/path, execution ID, trace ID, mode, raw-body digest and +/-30-second timestamp
are all covered by HMAC-SHA256. Duplicate fields/transport headers and altered direction reject.
The key proves transport only; it does not grant the stored Human any permission.

Query receipt fields are exactly contract, invocation_ref, execution_id, trace_id, mode,
result_ref and result (`kind=query`, typed existing Runtime query data). Transport success is not
Business success. This slice does not implement Action selection, confirmation or dispatch, and
does not infer them from Query receipt or model text.

## Persistence and rollback

0037 adds only `platform_agent.invocations`, `query_receipts` and `invocation_outbox`. Restrictive
foreign keys/source guards bind retained response/Turn/owner, exact Agent and selected publication,
candidate and Business version. Closed typed reads/writes revalidate request and integrity hashes.
Unique request keys and execution/result IDs, immutable source/receipt/events and atomic Outbox
preserve history. All SQL parameters remain separate from statements. No engine-private DB access.

0043 adds nullable restrictive Runtime target references derived from the retained request and
immutable mapping. Its guards reject unknown/wrong-version/wrong-node targets and mismatched
receipt instance/task references even when a caller recomputes the payload hashes. Earlier 0037
payloads are not rewritten. Targeted writes fail closed unless the additive migration is installed;
legacy collection writes retain compatibility. Populated targeted history rejects 0043 down before
any guard is removed; empty up/down/up and unknown downstream-reference refusal are tested.

Operational rollback stops admission/dispatch and retains all facts. Disposable fixture down owns
only these three new tables/functions, never CASCADE; unknown downstream references block the
entire rollback. Earlier Agent, Conversation, routing, Business and Runtime facts remain unchanged.
Real Gateway/Platform integration evidence and further S5 execution slices are recorded separately
in the active S5 task; this contract alone is not whole-Epic acceptance.

## Approved policy Query checks — K01-BPP P3

The approved [publication policy branch](business-publication.v1.md) adds a constraint source to
existing Query checks, not a new Invocation API or transport trust boundary. No implementation is
claimed here. Preparation, retry, execution/callback and receipt reads resolve the exact stored
publication/Business/policy version plus current enabled head and authority through a trusted Port.
Current owner, entry, Agent availability, identity, exact live grant, required Roles/assignments,
fixed scope and every retained row's S3 visibility remain mandatory. Employees need no policy
management read; managing a policy does not permit Query execution or access to someone else's data.
A new head version never upgrades a retained Invocation. Disable/revocation can deny old result
reads without rewriting their snapshots. No client policy/role facts, wire/HMAC/hash changes,
model calls or automatic retries are introduced. Missing compatible policy composition fails closed.

## Human-approved 2026-11-20 CR-AGENT-EXTERNAL-QUERY-001

外部查询（`enterprise_query`）不经 `AgentInvocation` 分派：会话工具直接走两阶段能力运行时调用（`InvocationCommand.origin=agent_session`），账本调用 ID 记入工具结果；`instances/instance/task` 查询路径不变。

## Human-approved 2026-11-23 CR-AGENT-EXTERNAL-QUERY-001（A-2 外部写入）

回执 `result.kind` 新增 `enterprise_action`：`command_ref` 为能力调用 ID，状态映射为既有五种：`queued→pending`、`dispatching→dispatching`、`verified→succeeded`、`failed/rejected→failed`、`result_unknown/awaiting_event→outcome_unknown`。
