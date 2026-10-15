# Unified TEST model configuration

Authority: CR-S6-MODEL-FORM-002. This supplements legacy metadata/credential routes;
it does not change historical revisions or automatically migrate an installation.

All routes use existing authenticated Human sessions, bounded 16 KiB closed JSON,
HTTPS, no-store/no-cache, current owner/menu/DENY checks and redacted errors. Secret
values are write-only password inputs; ordinary routes never return or log them.
Encrypted storage follows its persistent supplement. The separately enabled owner-only
response exception is `model-key-reveal.v1.md`; default editing never reveals a Key.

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
