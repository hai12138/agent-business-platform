# Unified TEST model configuration

CR-S6-ANALYST-CORE-002 supersedes Analyst use of saved probe/Agent limits: see
`business-analyst-core.v2.md`. Probe defaults and published-Agent policy remain intact;
optional qualification `analyst_execution_profile` reports the effective Analyst profile.
CR-S6-AGENT-INTENT-REAL-001 lets an operator-bound exact Agent policy (scope agent, `fast`
binding, platform agent_runtime parent) use the same model and credential through the
`agent-intent-classification/1` profile; see `agent-runtime-test.v2.md`. The Analyst switch
is not an Agent permission.

Authority: CR-S6-MODEL-FORM-002. This supplements legacy metadata/credential routes;
it does not change historical revisions or automatically migrate an installation.

All routes use existing authenticated Human sessions, bounded 16 KiB closed JSON,
HTTPS, no-store/no-cache, current owner/menu/DENY checks and redacted errors. Secret
values are write-only password inputs and never returned or logged by ordinary routes.
The separately enabled owner-only editor response is specified in `model-key-reveal.v1.md`.

- POST `/v1/model-registry/configuration`: configuration, optional secret. Creates
  metadata, optionally provisions a Key, returns MetadataRecord (201).
- POST `/v1/model-registry/{id}/configuration`: configuration, expected_revision,
  optional secret. Returns MetadataRecord (200). Empty/absent secret retains Key.
  Same-provider/address carry-forward creates a new generation with unchanged expiry;
  different provider/address retains unavailable history and requires explicit re-entry.
  User cannot clear a stored reference with this form. Existing revoke remains separate.
  Save never dispatches. Unknown saves must be resolved by read/history, not retried.
- Existing GET `/connection-tests/offer` automatically supplies exact target and fee
  conditions for the form. Existing POST `/connection-tests/confirm` is the explicit
  single test action, retaining exact quote hash, revision/generation and idempotency.
- GET `/connection-tests/qualification`: registry_id/revision, CredentialState, optional
  latest exact ConnectionTest, runtime_eligible, evidence_kind and optional bounded
  diagnostic_code (`invalid_key`, `timeout`, `provider_rejected`, `unknown`). A safe
  diagnostic does not release an uncertain monetary reservation or authorize a retry.
- POST `/connection-tests/invoke`: conversation_id and turn_id select exactly one
  owner-authorized accepted Analyst turn. Returns those IDs (202) for existing turn
  readback. It rechecks exact qualification and Business authority/egress before work.
  202 is acceptance, not model output; no recovery scanner or automatic retry exists.
  A synchronous invocation rejection may return HTTP 403 with the finite code
  `analyst_scope_denied` when the current local modeling activation does not cover
  the requested scope. It is distinct from `access_denied`; neither grants a retry.
  The client may retain only these allowlisted error codes, never arbitrary error text.
  Only a definite 403 from the invocation POST, followed by a fresh exact legacy
  accepted Turn with no job, can expose an explicit continuation. Status reads never
  invoke. Qualification-read errors must not be classified as invocation refusals;
  their existing pre-dispatch read recovery remains separate. Lost responses, 5xx,
  malformed receipts and provider generating/unknown states cannot use this branch.

Form commands also accept a UUID idempotency_key. The browser generates one per explicit
save and never retries automatically. Server-generated keys preserve compatibility for
older callers; deterministic replay requires the caller's original key. Durable receipts
contain metadata-only request hashes and whether a Key was supplied, never a secret hash.
Replays recheck current authority/revision; secret replays also require the original
store's matching material and reject changed/retired material. Memory mode rejects a
restarted/expired store; explicitly configured encrypted mode may recover exact current
material after restart under [the persistent supplement](model-credentials-persistent.v1.md).

The optional configuration.call_settings object contains timeout_seconds (integer 1..120),
max_output_tokens (integer 1..393216), stream:false, retry_limit:0. New V2 models initialize
30/1024/false/0 even with no Key. Omitted/null settings preserve an existing custom object;
legacy absent settings remain absent on historical metadata reads. Settings are revisioned
with the model, so edits invalidate the prior test. They never create pricing, funds or
egress permission; effective runtime limits are the lower of these and operator ceilings.

`runtime_eligible` belongs to this current, owner-specific projection. Legacy metadata
`runtime_eligible=false` remains the non-executing metadata view, not this execution
decision. Even a qualified configuration requires current Business authority/egress
for each Analyst call. Synthetic transport is identified and is never provider proof.

Private ModelExecutionPolicy extends the existing private probe policy with required
purpose `configured_model_execution`, a distinct execution_approval_reference and
strict allow_analyst. The old probe-only reader rejects these extra fields. Explicit
trusted server composition selects ModelExecutionPolicyReader and ConfiguredModelRuntime;
no browser setter, default runtime, credential discovery or startup migration exists.

## Connection fact and current Business permission

CR-S6-DSH-BUSINESS-CORE-001 is the Human-approved local continuation recorded in
`docs/tasks/S6-dsh-business-core-20261014.md`. A latest exact owner/registry revision/
generation passed test, matching immutable connection claim/admission/completion and
the selected transport evidence kind, remains a connection fact after its old approval
window expires or the Business approval policy changes. It does not itself grant a
Business call. A latest unknown/blocked test does not fall back to an older pass.
Synthetic proof cannot qualify a real-provider runtime.

Qualification adds `runtime_blocker`: null iff eligible, otherwise `not_tested`,
`connection_unverified`, `credential_unavailable`, `business_disabled`,
`runtime_unconfigured`, `configuration_changed`, `permission_denied`, `egress_denied`
or `budget_exhausted`. New servers always include it; new clients accept old responses
without it but must not guess quota failure or require another connection test merely
because a passed model has not received Business permission. Existing strict clients
must be updated in the same bounded load as this additive field.

Readiness performs current requester/custodian-agnostic use/model/credential/runtime/tariff and platform
egress checks without sending, resolving a secret, or persisting a hypothetical
admission. It is model-level readiness, not a grant to any specific Business. Each
selected turn creates its own exact Business admission and rechecks the requester, current
propose authority, Business revision/context and Business egress. Public connection
offer availability and historical probe expiry are not Business prerequisites.

The private ModelExecutionPolicy adds `analyst_budget_mode=enforced|meter_only`,
default enforced. Only the explicitly selected local TEST policy may use meter_only;
it bypasses aggregate Business money/attempt capacity only. No public setter or
automatic activation exists. Connection limits, bounded per-request output/deadline,
usage/tariff integrity, durable at-most-one claims and unknown accounting remain.
Per-call admission amounts represent the existing technical bound, not a fabricated
aggregate quota. All historical reservations remain; no refund/reset/migration occurs.

Proposal generation retains the existing Analyst contract. Only exact Human confirmation
may apply its content to Draft; refresh/restart reads never dispatch or confirm a model
result. Deployment, real-provider evidence and durable Draft acceptance are separate.

CR-S6-BUSINESS-DIALOGUE-001 makes invocation rejection synchronous before 202. A
non-sending preflight checks the exact current Human, active Conversation, latest
accepted Turn with no execution kind/job, current Business revision, qualification,
policy and Business authority/egress. It resolves no credential and creates no provider
admission, job, claim or dispatch. The worker repeats these checks after leaving the
HTTP transaction. A failed preflight or worker-start failure releases the local slot
and returns the existing finite 403/409/503 error; it does not claim generation started.

An explicit Human continuation may invoke that same unstarted accepted Turn only
after fresh GET readback; it does not create another message. Reopening, polling,
network failures and qualification reads never invoke. Generating, failed, cancelled,
completed, unknown or any Turn with execution ownership cannot be continued this way.
A successful 202 locks the action until a current state read; 202 is not output.
This is not replay recovery for an uncertain provider dispatch. Durable claim and
execution-identity protections remain the final at-most-one boundary across processes.

0071 owns immutable configuration_binding and exact policy-source views. It carries
the latest 0063 ledger guard forward, with exact credential and registered model/tariff
validation, current policy/egress checks, durable reservation and completion semantics.
Current supported wire is cloud Chat TEST, deepseek-chat/1, exact official endpoint
https://api.deepseek.com/chat/completions, and an exactly reviewed model ID. Other
protocols/addresses remain metadata only. Supplier compatibility still needs evidence.

The explicit local launcher adds `--model-execution-policy <private-file>` (requires
--local-state and the existing start authorization). It is exclusive with probe-only
and snapshot dispatch modes. It validates the owner-private profile before service state,
never applies 0071 and never starts a queue scanner. Missing 0071 closes V2 form writes.
