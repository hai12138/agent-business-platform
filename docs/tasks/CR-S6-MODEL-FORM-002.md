# CR-S6-MODEL-FORM-002 — unified configuration and exact execution qualification

Status: approved bounded code and isolated validation by the Human's 2026-10-11
instruction to remove the separate Key/testing flow, make Key optional in create/edit,
and make a successfully tested configuration usable by the existing LLM chain.
Initial approval excluded actual migration, external execution approval and persistent
secrets. The Human's subsequent deployment continuation authorizes reviewed 0071 plus
the matching local API load after fresh backup/isolated restore. It authorizes no other
migration, row/grant change or provider composition. External execution and persistent
secrets remain excluded. The thirty-minute process-memory limitation remains visible.

The Human subsequently requested automatic default invocation policy at model creation,
with optional advanced edits and preservation of existing custom policy. V2 stores
technical call_settings directly in each immutable model configuration: 30-second
timeout, 1024 output tokens, non-streaming and zero automatic retries. Empty-Key
creation gets these defaults. Existing custom values are retained when omitted and
never overwritten by tests. Values apply by tightening against operator ceilings.
An actor-bound idempotency receipt in 0071 makes repeated/concurrent form commands
return the same model/version without additional policy/configuration creation.

The explicit instruction refines the metadata-only rules in CR-S6-001 and the
separate manual probe UI in model-credentials.v1. It does not qualify arbitrary
providers, create new permissions or widen actual grants. No dependency/Figma change.

One HTTPS closed form command atomically saves metadata and an optional write-only
Key. A blank edit retains the existing Key; same-provider/address revisions may carry
it into a fresh generation without extending its original expiry. A changed provider
or address never receives the previous Key automatically. Every changed configuration
or generation invalidates old qualification. A no-op save retains its exact revision.

The existing TEST DeepSeek Chat wire adapter accepts the exact operator-reviewed
model ID, and verifies the returned model matches it. This removes the unreviewed
deepseek-flash literal restriction; it is not supplier/model commercial qualification.
Other protocols and custom addresses remain unavailable for execution.

The private configured-model profile explicitly distinguishes execution approval
from probe-only approval. A test creates an immutable per-model/revision/generation
binding, not a replacement for shared model policy. Additive 0071 extends the existing
ledger's policy source guard while retaining the 0063 Analyst checks, exact credential
FKs, immutable history, egress, accounting, commit fences and late authority checks.
Existing platform quota/locality restrictions still close unsupported execution.
No startup migration or inferred price, egress, destination, budget or IP is permitted.

Current qualification is a separate projection over an exact successful ledger-backed
test, available owned Key, unchanged approved runtime profile and remaining allocation.
Legacy metadata responses keep their non-executing draft meaning. The explicit invoke
entry selects one owner-authorized Analyst conversation/accepted turn and runs its
existing ProviderAnalystWorker. It never discovers, scans or retries a queue.

Validation: optional and blank Key, expiry retention, two independent models, exact
model wire/receipt, HTTP no-store/TLS/closed/redacted input, existing Analyst completion,
revision/owner/menu/disable invalidation, bad Key/timeout/unknown and no duplicate call.
Use synthetic transport and a fresh isolated database; retain all evidence.

The subsequently authorized local 0071/API rollout has verified fresh backup/restore
and unchanged existing rows. It permits empty-Key creation/defaults without runtime
admission. Enabling real calls still requires a private server profile with exact
model/tariff/currency validity, per-call and total
money/attempt ceilings, expiry, provider/destination/budget versions, public IP pins,
and approved probe/Business content egress. Human supplies real Key and clicks test.
Rollback closes this runtime/form entry and keeps histories; 0071 down refuses retained
configuration bindings or nonlegacy admissions. No forced down, reset, push or cleanup.
