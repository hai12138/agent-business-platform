# GAP-DIAG-001 — private observer implementation

Status: **PASS_WITH_LIMITATIONS**. Entry `a712c7dc0ac945cbac26dbf93ef471982dba75f8`,
branch `codex/deepseek-connection-20261012`. Local source and synthetic capture only;
default no-op, no process logging sink, no activation or deployment.

## Authority and scope

The continuation permits a private injectable observer, fixed closed events and synthetic
capture, preserving public API/diagnostic enums, accounting, migrations and permissions.
It permits a process-log adapter only if a safe existing configuration can be reused.
The [previous gap](S6-provider-diagnostic-gap-20261012.md) found no such application
configuration. Therefore this package implements the interface and hooks; production
sink integration remains unconfigured. No external sink/file, retention, background queue,
logger handler or runtime/CLI/environment opt-in is introduced.

Sources: AGENTS, canonical README, CONTEXT, historical PROJECT_STATUS, Architecture and
Execution baselines, ADR index, current model configuration/credential and Analyst
contracts, the gap card, HTTP/admitted transport, worker and ledger implementations.
P0 > P1 > P2 > P3 > P4 > P5 and the scoped checkpoint/stop protocol apply. No applicable
repository `.agents/skills` catalog exists. No frozen rule or unresolved W04 interpretation
is redefined. The 31 W04 hashes retain fingerprint
`7da3d5160765a5b0d330d5c9b95988fc137186ee614ddbf77ceffc15a8435e89`;
their rejected staging is not retried.

## Implemented private capability

- [Observer](../../apps/api/agent_platform_api/provider_execution/observer.py): immutable
  slotted event, exact UUID objects, fixed stage/failure enums, strict integer HTTP status
  100..599 and elapsed milliseconds 0..86,400,000. Boolean, float, NaN, arbitrary strings
  and extra fields reject. Invalid observation construction or clock samples drop safely.
- [Execution](../../apps/api/agent_platform_api/provider_execution/service.py): optional
  `observer=None` constructor injection. Emit `dispatch_entered` only after successful
  reservation transaction exit. A private ContextVar carries the call through the unchanged
  transport interface, resets in `finally`, and retains only sink, IDs, clock and flags.
- [HTTP client](../../apps/api/agent_platform_api/provider_http.py) and
  [admitted transport](../../apps/api/agent_platform_api/provider_execution/transport.py):
  observe TLS, request entry, HTTP status, decoding, validation and fixed failure points.
  First specific failure is retained once; transport/service wrappers do not duplicate it.
  Normal HTTP and service validation likewise yield one validation event.
- Receipt helper invokes the same repository method, without a new transaction, query,
  state or retry. `receipt_committed` follows successful repository return, including an
  already matching durable receipt; it is not a claim of a new row. `receipt_write_failed`
  follows an exception/uncertain commit, even after an earlier transport failure.
- Callback faults, including terminating callback exceptions, are discarded without text,
  traceback, secondary logging or a changed result. This guard applies to the observer
  callback, not the application's other termination paths. Observer callbacks must be
  trusted, nonblocking and must not introspect frames, open transactions or perform I/O
  beyond a separately reviewed existing process-log channel. No such adapter is supplied.

Default composition is unchanged: all existing service constructors omit `observer`, no
factory injects a sink, and no observer clock is sampled in no-op mode. No public transport
signature, request/response DTO, diagnostic code or saved claim/completion is extended.
The capture implementation exists only in tests. Production source has no new logging I/O.

## Facts represented by each stage

| Stage | Observation and limit |
| --- | --- |
| `dispatch_entered` | Claim reservation completed; transport has not yet been called. |
| `tls_connected` | Connection establishment returned / existing connection is present in the trusted seam. Synthetic tests simulate this; they do not prove actual TLS. |
| `request_entered` | About to enter the HTTP request method. **No bytes-written or supplier acceptance assertion.** |
| `http_status_received` | Response method returned a numeric HTTP status; no header/body is attached. |
| `response_decoded` | Outer UTF-8/JSON decoding returned; domain validity remains unproved. |
| `response_validated` | Envelope/usage/domain output passed; receipt commit remains separate. |
| `dispatch_failed`, `tls_failed`, `request_failed`, `http_status_failed`, `http_rejected`, `response_read_failed`, `decode_failed`, `validation_failed` | Fixed local stage and exception class, without raw exception text, validation details or provider content. |
| `receipt_committed`, `receipt_write_failed` | Repository return / failure; neither authorizes applying late output or reusing an uncertain reservation. |

Failure classes are only `none`, `timeout`, `tls_error`, `http_rejected`, `decode_error`,
`schema_error`, `output_limit`, `boundary_rejected`, `internal_error`, `storage_error`.
Correlation keys are only `claim_id`, `admission_id`, `trace_id`; other allowed keys are
`stage`, `failure_class`, `elapsed_ms`, optional `http_status`. No endpoint/IP/query,
headers, bodies, Keys/tokens, input, prompts, exception objects/text or stack locals enter
the event. The sink receives the closed event, not a broad object to redact later.

Synthetic test projection example (not a live log):

```json
{"claim_id":"00000000-0000-0000-0000-000000000071","admission_id":"00000000-0000-0000-0000-000000000072","trace_id":"00000000-0000-0000-0000-000000000073","stage":"http_status_received","failure_class":"none","elapsed_ms":0,"http_status":200}
```

Missing/dropped events cannot prove no send. An observed failure class is not a historical
root-cause conclusion. Unknown and its full reservation remain authoritative; an event
does not release funds, count a successful generation or justify retry.

## Validation and files

Eight targeted offline suites: **332 passed, zero skips**, including 73 observer cases.
All network entry points in the relevant fixtures fail on actual DNS/socket access;
the admitted end-to-end seam uses synthetic destination/connection replacements.
Database environment inputs were removed. No real credentials, receipt DB, Key page,
Provider or network diagnostic was read/called.

Coverage: valid flow; TLS/connect/request/status/read timeout; HTTP 401/403/429/500/503;
outer JSON/UTF-8 and inner JSON errors; empty content, reasoning-only, truncation and byte
ceiling; receipt write failure after valid output or timeout; each HTTP fault with a
throwing sink; marker privacy for input/Key/body/header/exception; retained unknown/no
resend; immutable/closed fields and numeric bounds; invalid IDs/clock; default no-op;
callback termination faults; parallel correlation isolation; transaction exit before
dispatch/receipt events. Transaction-spy violations are checked outside the callback,
so callback exception isolation cannot hide a failed assertion.

Ruff, formatting and ordinary strict mypy pass for all seven owned Python files, including
transitive imports. The actually reused DeepSeek fixture now has the minimal `deepseek is
not None` assertion before line-149 access; no type suppression or assertion weakening.
Existing six malformed-fixture serialization warnings remain. Earlier new-test import
sorting and accessing a non-exported module `time` name were corrected in the harness;
the tests now patch the existing standard-library clock directly.

Baseline validator, diff/links and 31 protected hashes pass. Evidence remains ignored:
`.local/provider-private-observer-20261012/pytest.txt`, `pytest.xml` and `evidence.json`.

Owned paths only: new observer, HTTP client, admitted transport, execution service,
new observer tests, prior diagnostic tests (no-op fixture and second synthetic Key marker),
DeepSeek test assertion, this record and the historical gap pointer. No migration,
manifest/lock, contract/baseline body, auth/permissions, Web or protected path changes.

Limitations: synthetic memory ledger/current-authority seam, not PostgreSQL atomicity or
real identity/supplier proof. Web build/browser and DB integration are unrun because this
package changes no Web/schema and its new observations have no configured production sink.
No running process was restarted or loaded. Logs/retention/export remain unconfigured;
existing process-log policy would require review before a future adapter. No retention is added.

## Completion boundary

The two historical unknowns remain unexplained; no parsing root cause is guessed or real call
retried. Original authorization expired 2026-10-12 14:06 UTC / 22:06 +08:00. No renewal,
budget/grant change, deploy/restart, push/merge or new task is authorized by this package.

Actual capability: when explicitly injected in an isolated composition, the observer can
distinguish future observed HTTP/parse/receipt stages while preserving outcomes. Current
running API/Web gain **no stage visibility** because this source is undeployed and no sink
is enabled. Next ready is review/configuration of a safe existing process-log channel plus
separate load/enable approval; actual supplier calls also require a new finite window/budget.
Stop after the scoped local checkpoint.
