# Provider unknown — safe diagnostic gap

Historical `a712c7d` checkpoint. Later default-no-op internal implementation is recorded in
[private observer continuation](S6-provider-private-observer-20261012.md); the production sink
remains unconfigured and undeployed. The original assessment below is retained as history.

Status: **PASS_WITH_LIMITATIONS** for offline characterization and this proposal.
Entry: `7397adb2792773b27aca0c64abbfe4dd2df8e41c`, branch
`codex/deepseek-connection-20261012`. No production instrumentation is implemented or deployed.

## Scope, sources and stop

The Human authorized an independent diagnostic package after the manual handoff. Reuse a
safe existing structured logger if present; if absent, report a proposal without expanding
the mechanism. Use only synthetic transport/credentials, preserve public diagnostic codes,
unknown, reserved charges and at-most-once dispatch. No real calls, policy renewal, account
grants, schema/migration, service load/restart, push or protected W04 changes.

Read AGENTS, canonical README, CONTEXT, PROJECT_STATUS, Architecture/Execution baselines,
ADR index, relevant Product/Domain/DoD rules, model configuration/credential and Analyst
contracts, the click-probe execution record, and transport/worker/ledger source. P0 > P1 >
P2 > P3 > P4 > P5 applies. PROJECT_STATUS is historical, not evidence of current deployment.
Repository `.agents/skills` is absent; no applicable local skill/catalog was found.

All 31 pre-existing W04 modified/untracked paths remain protected and unstaged against
`.local/w04b-readonly-evidence/candidate-manifest.json`, fingerprint
`7da3d5160765a5b0d330d5c9b95988fc137186ee614ddbf77ceffc15a8435e89`.
The previously rejected W04 staging operation is not retried. Only this record and
`apps/api/tests/test_provider_diagnostic_gaps.py` belong to the package.

## GAP-DIAG-001 — no reusable Provider stage log sink

Source inspection found no application `logging`/logger/structured stage emitter in this
path. The local credential server configures Uvicorn with `access_log=False` and warning
level; this is not a closed Provider diagnostic sink. Existing worker `last_code` stores
only fixed process state. Manual probe dispatch intentionally swallows raw worker errors.

| Existing seam | Current retained boundary / gap |
| --- | --- |
| [HTTP client](../../apps/api/agent_platform_api/provider_http.py), TLS/request/status/decode/validation | Has internal control-flow points but no stage event sink. After attempting `request()`, JSON, UTF-8, envelope, domain and most HTTP rejection errors collapse to `provider_response_unproven`. Request entry is not proof of bytes written or supplier acceptance. |
| [Admitted transport](../../apps/api/agent_platform_api/provider_execution/transport.py), [destination](../../apps/api/agent_platform_api/provider_execution/destination.py) | Resolves the pinned destination and uses normal TLS/shared deadline; exposes no safe stage observer. No DNS/TLS diagnosis or network request was performed in this task. |
| [Execution service](../../apps/api/agent_platform_api/provider_execution/service.py) | Committed claim precedes transport. Only invalid-key and timeout get their specific existing public diagnostics; other failures remain generic. Completion writes happen in both failure and success branches. |
| [Ledger](../../apps/api/agent_platform_api/provider_execution/repository.py) | Identity-only Outbox `admitted/reserved/completed/revoked` represents durable accounting facts. It is not an HTTP-stage trace; adding network operations to this frozen DB journal is outside scope. |
| [Credential worker](../../apps/api/agent_platform_api/model_credentials/service.py), [manual dispatch](../../apps/api/agent_platform_api/provider_execution/manual_probe.py), [Analyst worker](../../apps/api/agent_platform_api/analyst/provider_worker.py) | Preserve committed unknown/generating fences and redact outward errors. Failure to retain a receipt cannot justify passing, releasing a reservation or sending again. |

Therefore the required stop applies to production log introduction. No public API, DTO,
diagnostic enum, ledger status/operation, migration or current logging configuration is changed.
No deterministic parser defect was established; empty/reasoning-only/truncated responses
are rejected by the existing closed protocol. The historical generic codes cannot identify
which branch was taken. No historical root cause is inferred from synthetic cases.

## Minimal internal proposal — review required, not implemented

Review one explicitly composed, bounded, closed-event sink plus a private observer passed
from the execution service into the admitted transport/client. Correlate using existing
claim/admission/trace UUIDs; do not generate an external identity protocol or expose a new
HTTP endpoint. The transport signature/internal wiring and sink destination/retention must
be reviewed before implementation. Do not repurpose the transactional Outbox for this trace.

Allowed keys only: existing `claim_id`, `admission_id`, `trace_id`; fixed `stage`;
optional integer `http_status` in 100..599; fixed `failure_class`; bounded nonnegative
integer `elapsed_ms` from the monotonic call start. No arbitrary strings or extra fields.

| Proposed fixed stage | Emit only when | Safe classification examples |
| --- | --- | --- |
| `dispatch_entered` | Durable reservation returned successfully, before transport entry | `none` |
| `tls_connected` | Verified connection establishment returned | `none` |
| `http_status_received` | `getresponse()` returned an integer status | `none`, `http_rejected`; numeric status only |
| `response_decoded` | UTF-8 and outer JSON decoding completed | `none` |
| `response_validated` | Envelope, usage and domain output passed | `none` |
| `dispatch_failed` / `tls_failed` / `decode_failed` / `validation_failed` | That observed stage raised | `timeout`, `tls_error`, `decode_error`, `schema_error`, `output_limit`, `internal_error`; never exception text |
| `receipt_committed` | Repository completion returned after transaction exit | `none` |
| `receipt_write_failed` | Completion write raised, including uncertain commit | `storage_error` |

The final exact finite vocabulary remains part of review. A failure code must come from
fixed local control flow / type checks, never `str(error)`, `repr`, validation details,
provider response strings or a header. Never include request/response body, header,
endpoint/query/IP, Key/token, user input, prompts, raw exceptions or stack/local variables.
The emitter must create its closed projection directly, not sanitize a broad LogRecord later.
It must not retain a callback closure containing secret-bearing frames or objects.

No event is authorization or durable accounting evidence. A failed sink must not replace a
verified outcome, alter unknown, retry, or release money; uncertain receipt commit remains
uncertain even if a local event was emitted. Missing events do not prove no send. TLS success
does not prove POST write; status received does not prove valid output; validation does not
prove receipt commit. Historic calls cannot be reconstructed by deploying this later.

**Proposed synthetic example only — not emitted by current code:**

```json
{"claim_id":"00000000-0000-0000-0000-000000000071","admission_id":"00000000-0000-0000-0000-000000000072","trace_id":"00000000-0000-0000-0000-000000000073","stage":"http_status_received","http_status":429,"failure_class":"http_rejected","elapsed_ms":25}
```

Next implementation validation must cover exact event order/last observed stage, every fault
below, sink failure, rejected extra keys/types and markers in Key/input/body/header/exception.
That event validation is **not completed** by the characterization tests in this checkpoint.

## Offline fault evidence

Reused `OfflineWire`, `OfflineConnection`, the DeepSeek response/config fixtures and the
existing memory credential fixture. All DNS/socket entry points are replaced by test failures.
Database environment inputs are removed; no DSN, real credential file or receipt is read.

| Injected fault | Existing HTTP error | Unknown flag / dispatch count |
| --- | --- | --- |
| Connect timeout | `provider_timeout` | false / 0 request entries |
| TLS certificate failure | `provider_configuration_unavailable` | false / 0 request entries |
| Timeout after request entry | `provider_timeout` | true / 1 request entry |
| 401 / 403 | `provider_invalid_key` | true / 1 request entry |
| 429 / 500 / 503 | `provider_response_unproven` | true / 1 request entry |
| Invalid outer JSON / UTF-8 | `provider_response_unproven` | true / 1 request entry |
| Empty content / reasoning-only / finish_reason=length | `provider_response_unproven` | true / 1 request entry |
| Response byte ceiling exceeded | `provider_output_limit_exceeded` | true / 1 request entry |
| Receipt write failure after valid output or timeout | Worker `connection_test_unknown` | committed unknown fence, 1 transport call; second run returns retained state, 0 further dispatch |

The 16 new cases assert synthetic markers absent from outward error, standard exception
rendering (without locals), stdout/stderr and captured logs; no captured exception/stack
records. Cleanup closes once. Receipt tests call the actual execution orchestration and
credential worker with a **test-only** memory ledger and overridden current-authority seam.
They prove orchestration/privacy/replay behavior, not PostgreSQL atomicity, real security
admission or the supplier's effect. Reservation remains represented by the unchanged claim.

Final targeted regression: **245 passed / six files**, zero skips. Existing six warnings
come from deliberately malformed configuration fixtures in the reused DeepSeek suite.
Scoped Ruff and formatting pass. Strict mypy passes for the owned file with imported-module
diagnostics silent. An ordinary transitive run reports the pre-existing optional DeepSeek
options dereference in `test_deepseek_protocol.py:149`; that file remains unchanged.
Initial regression was 244 passed / one failure because this venv lacks the workflow adapter
module on its default path. Adding the existing `services/workflow-adapter` Python path
made the same 245 assertions pass; no dependency, fixture assertion or product code changed.
Initial new-test failures were harness assumptions about exception context suppression and
the fixture's Analyst context; corrected to assert actual safe rendering and exact context.

Evidence: ignored `.local/provider-diagnostic-gaps-20261013/pytest-final.txt`, `pytest-final.xml`,
`pytest-initial.txt`, `pytest-initial.xml`. Baseline validator, diff check and document links
pass. Web lint/type/build/browser and DB integration are not run: Web/production code/schema
are unchanged, and this package adds no production sink. Real integration is untested.

## Remaining boundary / handoff

Historical facts supplied in the delegation: rev8 passed, 3 minor units; rev9/rev10 unknown
with generic diagnostics. No live DB/Key/Provider read was used to re-attest these facts.
The old window expired **2026-10-12 14:06 UTC / 22:06 +08:00**; the task clock check at
14:40:36 UTC is after expiry. No requests, retries, renewal or additional quota were made.
Unknown reservations remain unavailable for reuse. Any later real call needs new finite
authorization independently of this logging proposal.

This checkpoint improves repeatable fault/privacy coverage and makes the missing diagnostic
mechanism concrete. **It does not yet improve live stage visibility**, is undeployed and cannot
resolve the two historical unknowns. Next ready is review of GAP-DIAG-001's closed sink,
private observer, retention/access and failure semantics. Stop after this two-file local
checkpoint; no W19/W22 implementation is started.
