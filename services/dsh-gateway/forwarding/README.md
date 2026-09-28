# Platform-forwarding DSH Gateway 1.1.0

Independent S5 artifact; accepted Gate 1.0.0 source, build scripts, lock and tests remain unchanged.
Both use `platform-dsh-gateway/1`. Version 1.0.0 remains the conformance tool profile. Version
1.1.0 exposes only `platform_query` and `platform_action`; it is not a generic execution, network,
file, provider, Flowable, business-rule or authorization engine. Frozen DSH Core is untouched.

## Public boundaries

- `PlatformForwardingTransport.execute(storedInvocation, {signal})`: one fixed Platform callback;
  typed, correlated response; no retries or redirect/proxy discovery.
- `PlatformToolExecutor.execute(storedInvocation, {signal, hardSignal, onEvent})`: one isolated
  real DSH public ToolRuntime execution. Fixed tool name derives from server-created mode.
- Gateway: existing signed `POST /v1/executions`, signed context-bound cancellation and health.
  Existing envelope/context fields remain closed. Tool `input` is exactly
  `{"invocation_ref":"UUID"}`. The parent verifies every IPC reference/mode against this stored
  request and permits only one forward. Worker receives no principal, URL, credential or key.

Gateway checks transport context and an exact configured capability/version/mode/tool tuple;
it does not grant end-user authority. Platform must load the persisted Invocation and recheck
owner/current authority/Agent entry/context/confirmation and stored execution/trace/mode binding.
An arbitrary model-provided reference cannot become a Human confirmation or execution grant.

## Callback wire: `platform-agent-invocation/1`

Endpoint is explicitly configured and exactly `http://127.0.0.1:PORT/internal/agent-invocations/execute`.
No hostname alias, other route, credentials in URL, query, fragment, TLS/remote target or redirect.
Method `POST`; UTF-8 JSON body has exactly one key: `{"invocation_ref":"UUID"}`.

Headers:

- `X-Platform-Forward-Timestamp`: ten-digit UTC Unix seconds; receiver must enforce +/- 30 seconds.
- `X-Platform-Execution-Id`: stored execution UUID.
- `X-Platform-Trace-Id`: stored trace UUID.
- `X-Platform-Invocation-Mode`: fixed `query` or `action`.
- `X-Platform-Forward-Signature`: lowercase hex HMAC-SHA256 with independent 32-byte forward key.

Exact canonical UTF-8 text, LF delimiters, **no trailing newline**:

```text
platform-dsh-forward/1
{timestamp}
POST
/internal/agent-invocations/execute
{execution_id}
{trace_id}
{mode}
{sha256(raw_request_body).hexdigest()}
```

Receiver must validate freshness/signature and closed body, then compare stored Invocation mode,
execution and trace before execution. The direction tag and independent key prevent confusing the
old Platform-to-Gateway signature with a Gateway-to-Platform request. This is transport authority,
not a caller token. Root Platform owns durable Invocation idempotency, authorization and receipts.

Response must be HTTP 200, `application/json`, at most 65,536 bytes and exactly:

```json
{
  "contract": "platform-agent-invocation/1",
  "invocation_ref": "UUID",
  "execution_id": "UUID",
  "trace_id": "UUID",
  "mode": "query",
  "result_ref": "UUID",
  "result": {"kind": "query", "data": {}}
}
```

Query `data` is a structured JSON object governed by Platform contracts. Action replaces `mode`
with `action` and `result` with exactly `{kind: "action", command_ref: UUID, state: STATE}`. Allowed
states are `pending`, `dispatching`, `succeeded`, `failed`, `outcome_unknown`. `result_ref` references
a durable query result or associated Action receipt. All correlation IDs/mode must exactly match;
result/command references must be UUIDs. Extra envelope/result fields, mismatches and malformed
output fail closed without exposing raw errors. Query data is not interpreted as instructions.

Gateway `success` means a valid typed response was received, **not Business completion**. The actual
Action state remains in `data.result.state` and is never inferred from prose. An Action callback
timeout, cancellation, protocol/network failure or Gateway interruption is conservatively unknown;
neither Gateway nor transport retries it. Platform must preserve command-level asynchronous and
unknown-outcome semantics when consuming a valid typed receipt.

## Configuration and execution

Explicit JSON configuration (replace operator values; no default configuration or embedded key):

```json
{
  "bindings": [
    {"capability_id":"YOUR_CAPABILITY", "capability_version":"YOUR_VERSION",
     "mode":"query", "tool":"platform_query"}
  ],
  "platform_callback_url":"http://127.0.0.1:YOUR_PORT/internal/agent-invocations/execute",
  "callback_timeout_ms":2000
}
```

Inject `DSH_GATEWAY_CONTEXT_KEY` and independent `DSH_PLATFORM_FORWARD_KEY`: each exactly 64 lowercase
hex characters representing 32 random bytes, distinct, deployment-managed and never committed or
logged. Only parent Gateway has keys. Worker environment is restricted to SystemRoot/TEMP and uses
IPC, not a Platform network client. Loopback is not OS-user isolation; use a dedicated private
account/config/state directory and protect structured receipt data on disk.

```powershell
python services/dsh-gateway/install.py --artifact ARTIFACT.zip --sha256 REVIEWED_HASH --output INSTALL
node INSTALL/gateway.mjs PORT CONFIGURATION_JSON PRIVATE_STATE_DIRECTORY
```

Use a separate state directory from Gate 1.0.0. One process only per state directory; no distributed
or concurrent-process journal claim. Admission/events/completed results are flushed before SSE.
The ordered stream is accepted, running, completed (running can be omitted on early failure).
It is **lifecycle SSE, not token deltas**. Same completed bytes/execution ID replay the stored result;
different bytes fail 409. Action duplicate principal/capability/version/idempotency key fails 409.
Interrupted records recover unknown without execution. At most eight active workers and 1,000
retained receipts; overflow fails closed. Do not delete state to bypass idempotency.

Soft cancellation observes worker AbortSignal. Hard cancellation/deadline terminates only the
owned process and waits for exit before completion. Cancellation cannot roll back an external
effect. HTTP client disconnect does not imply cancellation. The signed cancellation acknowledgement
is a request/terminal receipt, not Business success. Callback and runtime timeout codes remain distinct.

## Reproducible offline build and verification

Validated Windows x64, Node 24.13.0, Python 3.12.7. Supply clean official DSH tag
`dsh-v0.1.6-alpha.2`, commit `ddefc45fbc7f8e46dd73185e68295696d1297887`, and already acquired
upstream-locked esbuild 0.28.1 / @esbuild/win32-x64 0.28.1 archives and installed files. No downloads
or new dependencies are performed. The immutable parent verifier checks archive integrity and
installed bytes. Builder checks source origin/tag/HEAD/clean status, frozen lock membership,
tracked source closure and Node-only external imports. Provenance preserves package/license/source
blob attribution and build-input/script hashes. Sorted ZIP entries have fixed timestamps/modes;
wall-clock build time remains outside artifact bytes. Original installer verifies out-of-band
archive hash, safe entries, content manifest and frozen source provenance before extracting.

```powershell
python services/dsh-gateway/forwarding/build.py --source SOURCE --tools TOOLS --output FRESH_A
python services/dsh-gateway/forwarding/build.py --source SOURCE --tools TOOLS --output FRESH_B
python services/dsh-gateway/forwarding/run_tests.py --source SOURCE --tools TOOLS
```

`artifact.lock.json` records actual archive/payload hashes after two byte-identical builds. Runtime
has no source checkout, node_modules, tsx or global npm dependency. New profile must be explicitly
pinned by the Platform adapter; do not weaken the existing default 1.0.0 pin to accept arbitrary
Gateway versions. Root manifests/license inventory are updated by the parent S5 integration task.

## Evidence and limits

Public tests exercise actual packaged DSH tools, parent IPC/HTTP, ordered correlated SSE, closed
input, HMAC/mode binding, rejection/timeout/cancel/restart recovery, exact replay and capacity limits.
The HTTP Platform callback is a **loopback test stub**. This does not claim a real Platform database,
authorization, query, workflow Command, model provider, Agent session, PROD or browser E2E pass.
Those require the separate S5 Platform callback/Invocation and end-to-end integration checkpoint.
No distributed idempotency, multi-host deployment/TLS, power-loss proof, high concurrency benchmark,
retention lifecycle, exactly-once external effect or DSH SDK remote prompt cancellation is claimed.
