# TEST model credentials v1 — integration candidate

Approved CR-S6-MODEL-PERSISTENT-KEY-003 supplements storage/lifecycle through
[encrypted credentials](model-credentials-persistent.v1.md). Its explicit encrypted mode
supersedes memory-only/expiry statements below. Actual master/deployment remains gated.

The approved unified form supplement is [model-configuration.v2](model-configuration.v2.md).
Its same-destination Key retention and exact current qualification supersede the older
separate-panel workflow below. Legacy routes/history remain compatible; actual runtime
activation and supplier qualification are still explicit external gates.

## V1 menu authorization and read-only diagnostics

Approved CR-S6-V1-MENU-ADMIN-001 refines the legacy grant requirements below: central
menu/admin capability may satisfy the exact model operations. The credential
custodian (A9: 凭据由登记保管人记录、按操作人角色授权；保管人不构成授权；后台执行以发起人授权；不提供明文查看),
TEST boundaries, matching DENY, TLS and current generation remain mandatory.

Two additional routes share all existing HTTPS, authentication, closed-input, size,
no-store and error-redaction requirements:

- GET `/connection-tests/readiness`: returns `model-probe-readiness/1`, exact registry
  revision, non-secret credential status/expiry and seven separate status/code checks:
  model, credential, permission, runtime, profile, binding, egress. It does not
  expose a Key, reserve money, create an admission, perform DNS or call a supplier.
  Configuration readiness is not supplier connectivity or commercial-model qualification.
  A10 removed the former cumulative fee/attempt check; readiness no longer reports it.
- POST `/connection-tests/setup-preview`: additionally requires current
  `installation_admin/access`. Closed input contains expected_revision, currency,
  per_call_minor_units, total_minor_units, attempt_limit and expires_at. Positive
  money bounds are 1,000,000 per call / 1,000,000,000 total; attempts 1..100;
  per-call cannot exceed total and expiry must be future. Output
  `model-probe-setup-preview/1` derives current revision/generation and fixed supported
  target. Status is always draft_not_applied; writes_model_policy, grants_egress and
  dispatches are false. No shared policy or actual configuration is changed.

Missing runtime, expired/missing profile, missing exact policy binding and mandatory
egress are distinct readiness outcomes; A10 removed the cumulative fee/attempt cap, so
no exhausted-capacity outcome remains. A draft still needs qualified
model/tariff, versioned provider/destination/budget references, public IP pins, egress,
operator approval and explicit runtime loading. This entry never invents these values.

Authority: approved development CR-S6-LOCAL-MODEL-001. This additive contract describes
the integrated TEST boundary. Default composition remains unconfigured; the explicit
single-process HTTPS launcher opts in. Migration 0061, catalog/advisory and real
AccessMiddleware integration have synthetic PostgreSQL evidence. This is not real-provider
or actual TLS/login proof; see `tools/local_acceptance/integration/README.md`.
Existing model governance metadata/draft semantics are unchanged.

## Resource and authorization

The credential is a child of an exact Model Registry ID, restricted to TEST and an
immutable Human owner. There is no list, transfer, export or secret-read endpoint.
Service subjects and another owner are denied independently of policy scope. Every
operation rechecks current Platform policies and enabled identity under the existing
security transaction latch; grants are never inferred from registry access or bootstrap.

All operations require `model_registry/read` and `model_credential/read`. Provision
also requires `model_registry/update`, `model_credential/provision` and
`model_credential/use`. Revoke also requires `model_registry/update` and
`model_credential/revoke`. Test creation and result reads also require
`model_registry/test_connection` and `model_credential/use`. The resource ID used for
all these decisions is the parent registry ID. No permission is created by this package.
The shared ID does not share custodian facts: Registry retains the existing global
metadata resource's ownerless facts. Only the credential child carries its registered
custodian (A9); the custodian cannot satisfy a parent Registry `self_owned` grant and
never authorizes any operation by itself.
Before the first binding, child read/provision/use checks have no owner. Matching ALL
or explicit Registry-ID grants are required; SELF cannot infer the prospective owner.
The internal first-provision use check does not admit generic use of an absent child.
The `test_connection` advisory denotes the required permission intersection for both
new tests and saved-result reads. It can allow on a disabled model; service and Web
new-test guards independently require the current enabled revision/generation.

## HTTP and request handling

All five routes require HTTPS and the existing verified bearer-token session. The
ASGI HTTPS check does not establish trusted proxy configuration or certificate trust;
the deployment must do so. Forwarded headers cannot independently enable a route.
There are no query parameters. GET bodies are rejected. POST accepts only UTF-8
`application/json`, a single closed JSON object, at most 16,384 bytes; duplicate keys,
unknown fields, compression, non-finite numbers and invalid encodings are rejected.
The outer middleware and ingress must enforce the same limit before buffering.

All responses, including errors, require `Cache-Control: no-store` and `Pragma: no-cache`.
Errors contain only a bounded `code`, never request/validation/adapter details. The
outer authentication/middleware error paths must preserve equivalent redaction and
no-store. Request bodies, Authorization values and raw query strings must not be logged.

| Method/path under `/v1/model-registry/{registry_id}` | Request | Success |
| --- | --- | --- |
| GET `/credential` | none | 200 CredentialState |
| POST `/credential` | expected_revision, secret, reason, idempotency_key | 201 CredentialState |
| POST `/credential/revoke` | expected_revision, generation, reason, idempotency_key | 200 CredentialState |
| POST `/connection-tests` | expected_revision, credential_generation, idempotency_key | 202 ConnectionTest |
| GET `/connection-tests/{test_id}` | none | 200 ConnectionTest |

IDs and idempotency keys are UUIDs. `expected_revision` is a strict integer >= 1.
`secret` is a password-only value of 1–4096 visible ASCII characters (no whitespace).
`reason` is 1–2000 characters, validated in memory and discarded: only fixed server
operation descriptions enter metadata/audit/receipts. The UI must tell users not to
enter keys there. Secret bytes, suffixes, hints and secret-derived hashes never appear
in responses or persistence. In-memory idempotency fingerprints are not persisted.

HTTP errors: 400 HTTPS required; 401 authentication; 403 current authority/owner denied;
404 absent resource/test; 409 revision, generation, idempotency, availability or commit
conflict; 413 oversized input; 415 content type/encoding; 422 invalid input/query;
503 unconfigured/unavailable service. Clients display fixed local text, not server
exception strings. A lost response does not authorize another provider attempt.

## CredentialState

Closed fields: `registry_id`, `registry_revision`, `credential_reference`, `generation`,
`owner_id`, `status`, `expires_at`, `storage`, `test_admission`. Revision is the current
registry revision. Reference/generation/owner/expiry are null if no binding exists.
References use `credential://test-memory/{session_uuid}/{generation_uuid}`. Storage is
always `process_memory`; admission is `unconfigured`, `synthetic`, or `provider`.
`provider` denotes an explicitly selected durable Provider execution admission, not
real connectivity, capability verification, a permission grant or actual evidence kind.

| Status | Meaning |
| --- | --- |
| missing | No credential binding exists |
| unavailable | Binding exists but material/current match/durable commit is not proven |
| available | Exact current committed binding and this process's material are available |
| expired | Binding expiry has passed; material cannot resolve |
| revoked | Generation revoked; history retained and material cannot resolve |

Provision atomically updates registry reference/revision, credential metadata, receipt
and identity-only outbox. The memory write is staged. The POST response can be
`unavailable` because the outer HTTP transaction has not yet committed. A later GET
verifies the exact committed binding through an independent read-only connection before
activating memory. GET never sends a provider request. Unknown commit remains unavailable.

Replacement creates a fresh generation owned by the same Human. Metadata changes make
the earlier revision unusable. Re-provision after a reference change/clear requires the
current revision and creates a fresh generation/reference; it never adopts old material.
The owner may revoke the retained generation after reference drift: revoke preserves
the current registry configuration, including its changed/empty reference and disabled
state, while advancing its revision and retaining credential history.
Stale generation/revision cannot revoke a replacement. Current grants apply to replays.
Same-key provision replay must match the staged in-memory request and current generation;
after expiry/restart it returns re-entry-required, never reconstructs or claims a secret.

A9 storage split: `binding_revision.actor_id` and `command_receipt.actor_id` remain the
registered custodian because composite foreign keys bind them to the credential
generation owner; they are storage facts, not authorization. Each `binding_revision`
and each `connection_test` also records nullable `requested_by`, the actual operating
Human, and Provider `claim.requested_by` records the Human who initiated the workload;
worker execution and completion authorize that requester, never the custodian. The
decision audit (`authorize` records) continues to record the real operator.

Disabled TEST registries remain available for authorized credential reads and revocation;
provision and new connection tests are denied. Revocation cannot re-enable the registry.

Store bounds are one API process, reload disabled, validity TTL at most 30 minutes and
at most 10 entries. Expired keys cannot resolve. Cleanup is lazy on subsequent store
operations: an idle process can retain expired bytes until another operation or process
exit. Thirty minutes is not a maximum memory-retention guarantee. A process restart
requires the user to enter a new key. No cryptographic zeroization or durable vault is claimed.

## ConnectionTest

Closed fields: `id`, `registry_id`, `registry_revision`, `credential_generation`, `status`,
`evidence_kind`, `code`, `attempt_count`, `created_at`, `completed_at`. Timestamps are
timezone-aware. Legacy responses retain exactly these ten fields and existing nulls.
A successful Provider-ledger result adds only `provider_completion_id`, equal to the
test ID and exact claim/completion ID. It is absent (not null) from all other results.
Evidence is null, `synthetic_transport`, or `real_provider`; real evidence requires
that successful completion association. Attempt count is 0 or 1.
The attempt count records a consumed dispatch slot; 1 does not prove bytes were sent.
Code is null or one of `connection_test_denied`, `connection_test_failed`,
`connection_test_unknown`. Registry revision and generation always identify the original
test target; historical results do not establish current connectivity.

POST only records an accepted test. A separately invoked, in-process worker method
`run_once(test_id, trace)` rechecks current grants, owner, exact binding and availability.
Before secret resolution it commits a one-attempt `unknown` fence in a standalone
transaction. It refuses dispatch from an ambient transaction. A legacy synthetic test
cannot be adopted into Provider execution. An explicitly admitted Provider test pins
its internal admission at acceptance; the ledger reserves aggregate attempts and money
before any credential resolution, and uses only the fixed synthetic-content probe.
The trusted worker rechecks exact current selection, authority, binding and workload
before resolution/send and result consumption. Post-send loss cannot recall bytes or
release an uncertain monetary reservation. A failed current check blocks application;
HTTP response-read cancellation remains unknown in accounting, not a model failure.

| Status | Evidence and retry semantics |
| --- | --- |
| accepted | No attempted call; pending worker execution |
| unknown | Durable dispatch fence or uncertain result; never automatically dispatched again |
| passed | Exact successful observation, attempt_count=1; actual evidence kind is retained. Synthetic is not provider connectivity |
| failed | Synthetic transport returned failure, attempt_count=1 |
| blocked | Current authority/binding/admission failed before dispatch or before accepting output |

`completed_at` may be null for a durable unknown fence; later unknown outcomes can have
a completion timestamp. A blocked result can have attempt count 1 when a consumed fence
is followed by a failed current check before sending, or when post-call authority no
longer permits output. GET only reads; refresh cannot enqueue, dispatch,
retry or turn a synthetic result into real evidence. The normal factory injects no
transport, so it reports unconfigured and cannot create a test or call a supplier.

## Explicit local lifecycle and deferred real use

The optional `ProviderRuntimeConfiguration` composes one serial lifespan worker with
the API's exact credential service/store, access application and database. It requires
TEST, one worker and no reload. Its default mode is `synthetic_transport`; real mode
requires explicit configuration, the exact existing `AdmittedHTTPStransport` type,
a real-mode reader and a valid private v2 snapshot. A transport's evidence label alone
cannot opt in. TLS key logging is refused. Default API creation injects no runtime,
creates no worker and performs no snapshot read, SQL migration, grant or dispatch.
No environment variable, HTTP setter or database-wide admission discovery activates it.

A fixed private non-secret file uses `provider-dispatch/1`: project, TEST, synthetic
transport, at most 100 explicit admissions and exact registry/Turn mappings. A local
operator record binds action, project, content hash, approval reference and expiry.
This is an operator-controlled local record, not cryptographic proof or new permission.
The unchanged v1 serialization/hash excludes the absent admission-hash field.
Private `provider-dispatch/2` requires explicit `real_provider`, the distinct action
`run_real_provider_dispatch`, at least one selected admission, and the full canonical
SHA-256 of each decoded immutable admission, keyed by its exact ID. Missing/extra hashes,
wrong versions/actions and cross-mode selection reject. All selected admissions are
checked before activation; current ID/hash, revocation, admission expiry, supported
protocol and price validity are rechecked during execution. The digest binds existing
model/policy/credential/destination/content/money references; it creates none of them.
Missing, invalid, expired or removed snapshots close new dispatch; every eligibility
check rereads the file. Atomic rename may update it without replacing the API's memory
store. A read check and later socket write cannot make revocation atomic with a request.

Selected Analyst tasks are processed independently; one rejection cannot block later
valid tasks. The same snapshot does not repeatedly reconsider rejected accepted Turns;
an explicitly changed operator snapshot is required. Generating/unknown/terminal work
never automatically retries. Shutdown closes eligibility, stops new claims and drains
the current operation. Drain completion still depends on the injected transport and
DB calls returning; no hard cancellation or recovery of an already sent request is claimed.

0064 adds exact internal admission/successful completion references and per-transition
revision/Outbox guards, preserving old synthetic rows and response keys. Down refuses
retained Provider connection history. 0061/0062/0063 are not rewritten. Neither API
startup nor lifespan applies this migration. The later startup-preparation checkpoint
`2d26334` pins the separate 63-file manifest (0001–0059, 0061–0064); no manual migration
or service startup follows from importing or configuring this runtime.

Real supplier/model/destination/tariff/budget/permitted-content approval, actual TLS/login
and Human credential entry remain separate gates. The local API launcher opts in only
with `--local-state --provider-transport real_provider --provider-snapshot <private-file>`
and the separate current `start_local_api` record. Its isolated child validates the
snapshot before loading service credentials. The base launch profile's synthetic
setting describes the default; it does not grant or override real dispatch eligibility.
The existing adapter currently supports only `deepseek-chat/1`; the embedded
`deepseek-flash` literal remains commercially unqualified and is not a selected model.
Budget/attempt counters aggregate per admission ID, not across a shared budget reference.
A10 removed the cumulative connection-test cap: stored `attempt_limit`/`total_minor_units`
fields and per-admission one-attempt/money invariants remain as accounting records only
and never block a later confirmed test. There is no shared cross-admission money pool,
cap reset or automatic retry. Synthetic socket tests of the
real adapter can produce its `real_provider` discriminator but never constitute actual
supplier evidence, activate policy, publish an Agent or satisfy V1. See the historical
connection record and `docs/tasks/S6-real-http-runtime-wiring-20261009.md` for current
composition, test provenance and retained gates. Public HTTP DTOs are unchanged.

## Explicitly confirmed connection-only profile (2026-10-10)

Authority: the Human's bounded continuation recorded in
`docs/tasks/S6-click-model-probe-20261010.md`. This additive path removes the need
to pre-author a dispatch snapshot containing a future credential generation. It does
not approve real use or change legacy routes, grants, default composition or migrations.

- GET `/v1/model-registry/{id}/connection-tests/offer` returns closed
  `{offer, offer_hash}` after current owner/test/use/read, exact model-policy and egress
  checks. GET never resolves a secret or dispatches.
- POST `/v1/model-registry/{id}/connection-tests/confirm` accepts only
  `expected_revision`, `credential_generation`, `idempotency_key`, `offer_hash`, and
  literal Boolean `confirmed: true`. It returns the existing ConnectionTest DTO (202).
  The server regenerates the quote, compares its canonical hash, and durably allocates
  one attempt before dispatching only this newly accepted ID after commit.
- The offer fields are `registry_id`, `registry_revision`, `credential_generation`,
  `policy_id`, `policy_revision`, `operator_policy_hash`, `protocol`, `endpoint`,
  `model_id`, `currency`, `max_cost_minor_units`, `attempts` (1), `expires_at`,
  and `probe` (`Synthetic connection check`). Expiry is the earliest policy, tariff
  or credential expiry. No client-supplied price, destination, prompt or secret is accepted.

The routes retain bounded private errors, HTTPS, verified Human identity, no-store
responses and current owner checks. Missing explicit composition is unconfigured.
Replays only read an existing receipt. Unknown responses, refresh, page reload, process
restart and historical accepted requests cannot trigger automatic dispatch. A process
exit between commit and dispatch can leave an accepted test without execution; no
automatic recovery or release of its allocation is claimed.

The launcher option `--connection-probe-policy <absolute-private-file>` requires
`--local-state` and the current separate `start_local_api` record. It is mutually
exclusive with legacy `--provider-transport` / `--provider-snapshot`. The isolated child
validates this policy before reading service state. The owner-private JSON must match
`ConnectionProbePolicy` (connection-probe-policy/1), have a 0700 containing directory
and 0600 single-link regular file, and no symlink path components. Its provider,
destination, tariff and budget references, current public IP pins and operator approval
are explicit inputs, not values selected by the browser. No actual policy is shipped.

Each confirmed probe stores a one-attempt child allocation under the operator's stable
budget ID. The child version is its admission UUID; optional `probe_policy_hash` and
`probe_budget_parent_version` preserve the approved source. These fields are omitted
from legacy serialization. A10 removed the cumulative cap: admissions sharing this
budget ID no longer count their reserved ceilings against shared total money or attempt
caps, and changing a credential generation or idempotency key cannot be blocked by
prior allocations. Per-admission attempt/money accounting is unchanged; the legacy
runtime has no new shared budget accounting, and operators must not reuse this budget
ID for other workflows.

Only the existing exact DeepSeek endpoint, `deepseek-chat/1` and `deepseek-flash`
literal are implemented. Supplier qualification remains pending. Unsupported models,
protocols and custom endpoints stay saveable metadata but cannot use this test UI.
After provisioning/replacement changes the registry revision, a separately authorized
Human must update the existing TEST platform_ai/business_modeling policy to that exact
revision; this flow never rewrites or grants it. Exactly one matching platform policy,
cloud data location and no unsupported quota dimensions are required. Egress must
currently permit Public synthetic content to the exact destination.
