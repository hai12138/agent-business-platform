# Explicit owner-only TEST model Key reveal

Authority: CR-S6-MODEL-REVEAL-001, recorded in
`docs/tasks/S6-model-key-explicit-reveal-20261012.md`. This is the minimum approved
exception to the write-only response rule. All other routes remain non-secret.
Implementation and synthetic tests are approved; actual activation is separate.

## Feature and authority

Trusted composition defaults `reveal_enabled=false`; neither a browser field nor an
environment lookup enables it. An explicitly enabled service still requires a current
verified Human equal to the immutable credential saver, exact TEST Registry/revision/
generation and current `model_registry/read` + `model_registry/update` +
`model_credential/read` + `model_credential/use`, under the existing security latch.
Existing menu and administrator mappings may satisfy these operations only after
owner/domain/environment/scope/DENY invariants. No grants or new actions are created.
A Service, foreign owner, disabled identity/model, stale generation, changed reference,
revoked/expired/unavailable material or missing current permissions fails closed.
Authority/current binding is checked again after resolving material and before return.

GET `/v1/model-registry/{id}/credential/reveal-status` returns only registry_id,
registry_revision, generation, status, feature_enabled and reveal_allowed. It checks
current owner/read permission and computes management eligibility without resolving
or decrypting a Key. `stored` denotes current committed metadata, not Provider proof.
Default editing may read only this projection, never the reveal response.

POST `/v1/model-registry/{id}/credential/reveal` accepts the closed JSON object
`expected_revision`, `generation`, literal `confirmed:true`. Only this explicit route
returns registry_id, registry_revision, generation and secret. It has the existing
HTTPS/authentication, 16 KiB input, no-store/no-cache, nosniff and redacted-error boundary.
Feature-off returns 503 without resolving material. This is a read: no provisioning,
replacement, revocation, command receipt, Provider admission or transport is created.
No idempotency/automatic retry or background prefetch is introduced.

Internal response objects exclude SecretStr from generic dumps/repr; the dedicated
route alone constructs the plaintext JSON response. No secret in reasons, decision
metadata, logs, telemetry, lists, normal reads, exports, traces or exception messages.
Authorized manual display necessarily delivers plaintext to the browser and retains
its normal OS/browser exposure risks. Logical cleanup is not guaranteed memory erasure.

## Existing form only

The editor shows saved status and a fixed mask, with an explicit display/hide control
when the feature and current eligibility permit. Complete text lives only in a separate
read-only display after clicking. The replacement password remains blank; leave it blank
to preserve current valid material. Fixed masks and revealed text never populate it.
No real prefix/suffix, automatic copy, new page, menu, MFA or approval flow is added.
Hide/close/cancel/model/revision/generation/session change or editing invalidates pending
responses, aborts the request and clears plaintext. It is absent from client persistence,
request logs and telemetry. Error text is bounded and never echoes server diagnostics.

Validation is exclusively synthetic, including negative owner/current permission,
feature-off, revoked/stale/session, late response/cancel and no-storage/no-mask-submit
cases. Real activation, account/grant changes, actual Key screenshots and Provider
calls are excluded. Revocation/history/encrypted storage and recovery contracts remain.
