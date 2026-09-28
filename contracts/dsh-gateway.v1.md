# DSH Gateway wire v1

Gate scope: direct ToolRuntime, TEST environment, platform-owned loopback process. This contract
does not change `business-capability.v1.schema.json` or S4 authorization, schemas or semantics.
No DSH session, database, private event or SDK type crosses this boundary.

## Identity and transport

Platform authenticates the caller and checks current authorization before dispatch. The Adapter's
server-owned authorizer supplies Platform principal UUID, request UUID, trace UUID and admission
decision reference UUID. S4 uses its durable invocation reference; it does not fabricate a new
Permission Decision. Caller-supplied context is not forwarded. Gateway checks the signature and
configured exact capability/version/mode/tool tuple; it is not the permission source of truth.
No permission, policy, credential, Business Rule or Business Fact is delegated to a prompt.

Only `http://127.0.0.1:PORT` is supported. No redirects or proxy discovery. Each POST requires:

- `X-Context-Timestamp`: Unix seconds, ten digits, maximum 30 seconds clock skew.
- `X-Context-Signature`: lowercase hex HMAC-SHA256 using a deployment-injected 32-byte key.
- Signed bytes: `timestamp + "\n" + method + "\n" + path + "\n" + sha256(body).hexdigest()`.

The key is platform-to-Gateway transport authority, not an end-user token. Only the trusted
platform process may possess it. Loopback is not an OS-user isolation mechanism. Remote deployment,
TLS, secret distribution/rotation and multi-process admission require separate deployment work.

## Execute

`POST /v1/executions`, maximum 65,536 request bytes, JSON closed top-level object:

| Field | Contract |
|---|---|
| contract_version | `"1"` |
| execution_id | Platform-generated UUID, stable for exact replay |
| capability_id / capability_version | Exact configured binding, bounded identifier strings |
| mode / tool | `query` or `action`; exact registered tool binding |
| principal_ref | Stable platform UUID, never Keycloak subject |
| context | Exactly request_id, trace_id, decision_ref UUIDs and environment `TEST` |
| input | JSON object validated by the registered ToolRuntime tool schema |
| idempotency_key | Nonempty bounded identifier; required on Action; Adapter supplies Query key |
| timeout_ms | Integer 50–30,000; Gateway execution-process deadline |

Artifact v1 registers only `conformance_query` and `conformance_action`. Their required input
`value` is a string. Optional `behavior` is normal/empty/error/delay/noncooperative; `delay_ms`
controls bounded test activity. Query returns `{value: string}`; Action returns `{accepted: true}`.
These exercise real DSH ToolRuntime; they are not real business writes or an Agent-session engine.
Unknown tools/capabilities fail before worker creation. Tool schema errors return `tool_error`.

HTTP errors: 401 invalid signature; 403 unbound capability or cancellation context mismatch;
404 unknown route; 409 conflicting/running execution or duplicate Action idempotency;
413 oversized request; 422 malformed wire; 503 capacity; 500 normalized gateway failure.
Error bodies contain only `contract: "platform-dsh-gateway/1"` and a safe `error` code.

## SSE lifecycle and structured result

Successful admission returns `text/event-stream`: accepted, running, completed. Failure before
worker readiness may omit running. Every event has `contract`, `event`, monotonically increasing
`sequence` starting at 1, `execution_id`, `trace_id`. SSE event names match JSON event fields.
There are no token deltas, synthetic chunks, or natural-language result parsing.

Completed includes `result` with status success/empty/error/timeout/cancelled/unknown, structured
JSON `data`, null or `{code, retryable: false}` error, boolean `outcome_unknown`, and `runtime`:
wire contract, gateway version 1.0.0, DSH version/commit, Node version, streaming=lifecycle and
payload manifest SHA256. Adapter verifies lifecycle order, correlation, pinned runtime metadata,
size bounds and terminal EOF. Malformed results normalize to protocol_error, never success.

S5 adds a separately pinned, explicit `PLATFORM_FORWARDING` profile, Gateway 1.1.0, preserving the
default 1.0.0 profile and its immutable Gate artifact. It registers only `platform_query` and
`platform_action`, with input exactly one stored `invocation_ref`. Independent reverse-direction
authentication and closed correlated Query/Action receipts are defined in
[the forwarding contract](../services/dsh-gateway/forwarding/README.md). The adapter requires the
reviewed payload hash as well as all existing DSH/Node/wire pins; it never accepts an arbitrary
Gateway version. `success` means a valid delivery receipt, not Business or command success. Action
pending/failed/unknown state remains explicit in the receipt. Candidate TEST availability and Human
confirmation remain Platform decisions, not tool registration or transport facts.

`CapabilityResult` exposes platform fields only: status, data, code, outcome_unknown,
execution_id and trace_id. Worker exception text/stack are not returned.

## Timeout, cancellation and recovery

- Adapter request timeout: HTTP wait budget; returns request_timeout. It does not claim the worker
  stopped. A possibly admitted Action has outcome_unknown=true. Never auto-retry the Action.
- Gateway execution timeout: kills the owned child process, waits for exit, returns runtime_timeout.
- `POST /v1/executions/{UUID}/cancel`: signed JSON with original principal_ref, trace_id and
  mode soft/hard. 202 reports requested or already terminal, not proof of cancellation.
- Soft cancel sends AbortSignal to the tool. Only observed abort yields soft_cancelled; a
  noncooperative tool may finish normally or be terminated by the process deadline.
- Hard cancel terminates only the addressed worker and waits for exit before hard_cancelled.
  This is a Gateway execution-unit boundary, NOT a DSH SDK single-prompt remote-cancel claim.
- Interrupted Action/error/timeout/cancel is conservatively outcome_unknown. Cancellation cannot
  undo an external side effect. S4 retains verification/unknown-outcome semantics.

The single Gateway process has maximum 8 active executions and 1,000 retained receipts. It fails
closed when full. One private state directory per Gateway; do not run concurrent processes against
the same directory or delete it to bypass idempotency. Admission/events/results are persisted before
sending. Exact completed request bytes replay the retained result without executing again; changed
bytes with the same execution ID or another Action execution with the same principal/capability/
version/key are rejected. Interrupted receipts recover to unknown, not automatic re-execution.
Receipts are delivery metadata, not platform Business Facts. They include structured test results;
protect their filesystem access. No cross-instance/remote idempotency or power-loss proof is claimed.

## Health

`GET /health` returns status=ok, fixed runtime metadata and active_executions. No secrets, caller
identity, input or state records are exposed. Startup validates packaged content hashes and exact
Node version. Offline installation first verifies the independently recorded archive SHA256.
