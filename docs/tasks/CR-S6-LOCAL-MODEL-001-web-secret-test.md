# CR-S6-LOCAL-MODEL-001 — local Web credential entry and bounded TEST model use

Status: **DEVELOPMENT APPROVED**, 2026-10-08. The coordinating user explicitly replied
“批准” to the three-item packet covering independent model credential/test permissions,
TEST server-memory-only Web key entry (no persistence/readback; re-entry after restart),
and preservation-based integration of the four protected Provider drafts. Development
continues in the isolated task branch with synthetic secrets/transport only.

This approval does not authorize actual credential setup, permission initialization,
trust changes, service startup, provider selection, paid calls or data egress. Those
operator decisions remain pending. CR-S6-C5-003 Channel authority is not reused.
The following design records the development scope and retained operator gates.

## Approved decision and current delivery

The independent credential package, standalone v1 contract and existing-model-page Web
entry are implemented in the isolated branch. The current connection-test transport is
synthetic-only and the normal factory is unconfigured. Shared permission catalog/facts,
outer HTTP handling, migration registration and main wiring remain integration-owner
work. Real HTTPS deployment/login, monetary admission/egress, preserved Provider adapter
derivation and Analyst real-provider evidence remain unfinished. No real manual-test
readiness or real call is claimed. See `contracts/model-credentials.v1.md` and
`tools/local_acceptance/integration/README.md` for exact implemented boundaries.

## Original decision packet

Recommend approval of A1+A2+A3 for a local TEST slice: real HTTPS/Keycloak login,
the Human entering an API Key in the existing Web model credential dialog, an
ephemeral server secret reference, one connection test, and one existing Business
Analyst question/answer using synthetic input. This is not Agent Runtime or V1
acceptance. Actual external calls remain disabled until a separate concrete operator
record identifies the provider/model/destination, valid tariff, total monetary ceiling,
currency and permitted outbound content. No provider or monetary default is proposed.

The approver can authorize implementation now without supplying any secret to chat.
The Human later supplies the password and API Key directly in the relevant Web UI.
If persistent credentials across restarts are required, choose a mature deployment
secret backend in a subsequent bounded decision; do not silently persist this key.

## Existing authority: do not ask again for ordinary engineering

- `V1-reuse-first-execution-plan.md`, Authority and working rule, already delegates
  ordinary interface/data design, implementation, isolated additive migration tests
  and local checkpoints. It retains stops for new authority, protected work, real
  credentials, spend/egress and system security changes.
- Approved `CR-S5-RMD-001-public-surfaces-target-and-model.md` A3 already allows a
  bounded built-in HTTP adapter for Router/Analyst, additive `real_provider` evidence
  beside unchanged `test_adapter`, and synthetic transport validation. Completing
  that implementation is not a new request to authorize the whole S5/S6 program.
- Approved CR-S6-001 and `S6-model-configuration-closure.md` only allow registry/policy
  metadata and opaque credential references. They explicitly exclude secret input,
  storage, credential permissions and real model tests. Those are the A1 delta.
- M16/M17/M18 already cover model credentials, safe entry and selection in
  `docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`. Reuse their existing model-page
  context. A1 permits the actual entry flow; no new global route/sidebar or Figma
  file modification follows from this request.

## A1 — finite credential and test authority

Create a TEST-only credential metadata child of one exact Model Registry, with stable
Human owner, immutable opaque generation, provider/destination association and separate
current availability. Propose these new independent Human Platform actions:

| Resource | Actions | Current checks |
| --- | --- | --- |
| `model_credential` | `read`, `provision`, `use`, `revoke` | Exact owning registry ID; existing Platform Data Scope plus immutable Human owner restriction; `read` returns metadata only; Service denied |
| `model_registry` | `test_connection` | Exact registry ID/revision, credential `use`, TEST and operator admission; existing registry `read` still required |

Provisioning requires current `model_registry/update` and `model_credential/provision`
for that registry; replacement and use require the stored owner and current scope.
No ownership transfer, cross-registry reuse, credential export, secret readback or
general secret registry is added. Replacement creates a new generation/reference
and uses existing revision-bound registry update semantics; binding also requires
current credential `use`. No unowned credential can be adopted by a registry writer.
The child owner is never copied into parent Registry facts; existing ownerless Registry
authorization remains authoritative. An authorized owner may revoke after reference
drift without restoring the old reference, or explicitly provision a new generation.
Disabled registries permit credential read/revoke only, preserving their disabled state.
ADMIN_ACTIONS, bootstrap grants and existing roles/policies stay unchanged. In-flight
network data cannot be recalled; revocation denies the next dispatch and prevents
late output acceptance where current authorization has been lost.

Approved additive public contract, implemented independently for integrator review:

| Route | Closed request/result |
| --- | --- |
| POST `/v1/model-registry/{id}/credential` | `expected_revision`, `secret`, `reason`, `idempotency_key`; provider/destination/TEST from authoritative registry; returns new registry revision, opaque reference/generation, owner and expiry/availability metadata only |
| GET `/v1/model-registry/{id}/credential` | Current owner-authorized metadata; no key, hint, suffix, secret-derived digest or cross-owner count |
| POST `/v1/model-registry/{id}/credential/revoke` | `expected_revision`, exact generation, `reason`, `idempotency_key`; retained receipt; no deletion of history |
| POST `/v1/model-registry/{id}/connection-tests` | `expected_revision`, exact credential version, `idempotency_key`; returns accepted test ID, never client-declared success |
| GET `/v1/model-registry/{id}/connection-tests/{test_id}` | Current exact read/test authority; bounded status, evidence and unknown outcome; GET cannot dispatch |

Save the ordinary metadata draft first, then provision in the same model-page dialog.
The provisioning command uses its exact returned revision and atomically records the
credential metadata, registry reference revision, receipt and identity-only event in PG.
The memory/PG boundary is not a distributed transaction: a staged secret is unresolved
until the matching durable commit is known; failure or uncertain commit remains
unavailable, with no implicit retry or claimed successful binding. Expose safe receipt
recovery. Idempotent provision replay compares only an ephemeral in-memory request
fingerprint, not a persisted raw key or secret-derived hash. User free-text reasons are
validated in memory and discarded; persistence receives fixed server operation descriptions
only, including after restart/expiry when old secrets cannot be recognized. Reason changes
do not change idempotent command effects. After a process restart, an old receipt
cannot claim the key is available. Explicit re-entry creates a new generation; no
provider retry follows from request recovery. Exact Platform policy binding is separate.

The proposed store is a private, bounded, process-memory adapter, not an encryption
engine or a durable vault. One local API process and its bounded background worker
share the same instance; disable reload and multi-process workers. No secret IPC or
HTTP worker endpoint is exposed. Restart/expiry removes all resolution ability;
references/history remain and report unavailable. Default proposal: 30-minute local
session expiry and at most 10 entries; these are TEST operational bounds, not grants.
Expiry is an enforced validity boundary, not a deadline for memory removal. The current
adapter prunes expired entries lazily during store operations; an idle process may retain
expired bytes until another operation or exit. There is no timed background cleanup.
Avoid claims of cryptographic zeroization of managed-language memory.

Only the user enters the key over verified HTTPS. Use a password input with no browser
storage, autofill persistence, analytics or request-body logging; clear UI state on
completion/cancel/denial. Backend validation emits bounded codes and redacts request,
exception and upstream bodies. Persist only metadata/receipts/identity-only events;
never key bytes in PG, Outbox, traces, environment, shell arguments, repository or
evidence. The secret is resolved immediately before an admitted request, never while
preparing a denied/unconfigured call. There is no public secret-resolution operation.

Connection success establishes only the exact tested endpoint/protocol/credential
revision observation. It does not verify all model capabilities, activate a policy,
publish an Agent, authorize execution or make the current metadata drafts effective.
Preserve existing v1 draft responses; expose this additional bounded test observation
in a separately versioned DTO. Model/credential/endpoint changes invalidate reuse.

## A2 — local HTTPS identity and minimum question/answer

Use a new owned Compose project, distinct loopback ports, isolated platform and
Keycloak databases/users/volumes and existing qualified ARM pins. Do not reuse current
55432/55433 databases, historical credentials, containers or the integrator's fixtures.
An eventual startup script must check ownership before writes, apply existing migrations
up only, retain data on stop/failure and never run automatic down/cleanup.

Existing Web Code+PKCE and backend introspection are reused. Configure an isolated
realm, public Web client, separate confidential introspection client, exact redirect
URI/origins/audience and issuer. An explicitly nominated Human is linked by exact
Keycloak provider/issuer/subject using existing IdentityService, then the existing
operator-only bootstrap initializes access administration once. Explicit TEST grants
are added through existing policies; no first-login admin or authentication bypass.
The user sets identity passwords themselves; generated service credentials belong
only to newly owned services, outside tracked files and outputs.

Preferred TLS input is an existing user-controlled trusted certificate/development
domain or compliant HTTPS entry. Verify certificate chain, expiry and hostname at
each connection. No `verify=False`, `allow_loopback_http`, browser certificate bypass,
HTTP issuer or system trust change. A dedicated browser/profile trust alternative
requires the Human's explicit action/approval and separate validation; a profile name
alone does not prove macOS trust isolation. Without a valid route, stop at this gate.

For the first real question/answer use the existing **Business Analyst Conversation**
and `platform_ai/business_modeling` pool, not a new generic chatbot. It creates an
owner-bound metadata-only Business Draft and returns bounded questions/proposals.
Give the tester only the needed `business_definition/create`, `read`, `propose` rights;
do not grant confirm/bind/freeze/publish/Business Action. The trusted worker checks
authority before and after a transaction-external model request, retains real-provider
evidence and cannot turn model text into accepted facts or global resources.

This path requires neither Calendar nor Channel nor a complete Agent Runtime graph.
An actual end-user Agent Conversation remains a distinct later acceptance: exact
published capability, Agent version/policy, runtime test/availability and full
AgentRuntimeServices wiring are not waived. Do not label Analyst success Agent success.

## Call admission, budget and egress

Implementation and initial validation use an injected synthetic transport only. The
operator's eventual real-call record must bind exact provider/model/version, HTTPS
host/path/port and permitted resolved addresses, credential version, Platform policy,
approval expiry and tariff identity/expiry, currency and money ceiling. No `.env` key
substitutes for the Web entry flow. Provider selection, prices and capability claims
must be verified against primary sources after selection; the paused `deepseek-flash`
literal does not prove that model exists or is authorized.

Recommended initial limits, subject to that record: one fixed connection probe plus
one Analyst response, at most two attempted upstream requests total, concurrency one,
at most 4096 serialized input bytes, 256 output tokens and 20 seconds per attempt.
No retries, fallback, tools, attachments, retrieval, customer data or external business
actions. Reserve the worst-case monetary amount and attempt slot atomically in PG
before resolving the secret; retain reservation on timeout/unknown/cancel after send.
Reconcile verified usage without exceeding the reserved ceiling. Missing/expired price,
budget, permitted content or admission denies; token limits alone are not a money cap.

Only a separately reviewed synthetic question and synthetic platform context from
the fresh test database are eligible initially. Enforce exact context source/hash,
field and byte limits server-side. A UI disclaimer or prompt is not egress control.
Analyst has no Deployment; implement its actual Platform/Business/classification
intersection rather than fabricating a deployment ID. Reject private/link-local or
unapproved DNS resolutions, rebinding, redirects, userinfo and proxy fallback; connect
only to admitted addresses while preserving TLS hostname verification. A stored URL
or successful credential creation never grants egress.

The final UI must distinguish saving a key from explicitly requesting a test that may
cost money. Until the concrete operator admission exists the latter remains disabled.
Approval of A1+A2+A3 alone does not authorize any supplier access or spend.

## A3 — protected-file release and integrator ownership

The four paused files remain protected in the main checkout. Development approval permits
derivation only from their preserved snapshots in the isolated task checkout. The integrator
has archived them and this task independently verified all four SHA-256 values. No Provider
file is copied or modified in this checkpoint; snapshot release is no longer a blocker.
Do not replace those drafts with the older clean-worktree versions.

| Protected source | Exact intended integration delta after release |
| --- | --- |
| `apps/api/agent_platform_api/provider_boundary.py` | Retain exact references and real evidence; join trusted current credential/session, operator admission, budget reservation and destination guards; replace no supplier/model/tariff defaults by assumption |
| `apps/api/agent_platform_api/provider_http.py` | Inject the admitted secret resolver and synthetic transport seam; enforce destination/TLS, pre-dispatch budget claim, actual attempt/usage receipt, bounded errors/cancel/unknown with no retry; never transport secret into evidence |
| `apps/api/agent_platform_api/deepseek_protocol.py` | Preserve bounded pure wire/parser draft; qualify only a subsequently selected actual provider protocol, validate usage/structured Analyst response and price bounds; do not equate HTTP 200 with capability or aggregate-budget proof |
| `apps/api/tests/test_deepseek_protocol.py` | Preserve existing tests; add synthetic deny/no-network/no-secret-access, usage/price/ceiling/unknown and regression cases; no live vendor test or weakened assertion |

Shared authorization catalog/middleware, contracts/OpenAPI, main/worker composition,
registry projection and additive migrations are integration-owner writes only. Allocate
migration numbers after reconciling CR003; none is reserved in this packet. The existing
0035 Analyst constraint permits only `test_adapter`: implement an additive, narrowly
validated `real_provider` discriminator and pinned evidence, preserving old rows/hashes
and source/immutability guards. Do not edit 0035 or use synthetic evidence for real calls.
Append secret metadata, call admission/reservation/receipts and atomic identity-only
Outbox storage; no plaintext column. These ordinary technical designs remain subject
to the new A1 authority and reviewed compatibility/rollback record.

## Validation, rollout, rollback and stop

Before real configuration: pure domain/transport tests; public HTTP with explicit
synthetic provider; owned PG CAS/idempotency/current-revoke/atomicity and restart tests;
owner/Service/cross-scope denials; no-bootstrap-inheritance; secret redaction; TLS/SSRF
negatives; concurrent budget claim and unknown consumption; old evidence/hash regressions;
targeted lint/types/build; additive up/restrictive-down only in disposable fixtures.
Then the Human tests real TLS/login and Web forms. Browser/CUA automation is not
authorized in the current task. Required screenshots/keyboard/visual approval remain
pending until allowed and performed; automated checks cannot stand in for that evidence.

Rollout is opt-in local TEST and initially synthetic, with no implicit defaults.
Rollback disables new admission and stops only owned workers/services, retaining DB
metadata, audit and money reservations. Revoking/expiring volatile references prevents
new calls. Do not delete history, reuse old volumes, broaden grants or auto-run down.
Update owning contracts, baseline/ADR notes where required, Figma mapping and task
evidence together through the integrator after approval; no current baseline is changed.

Stop before any secret setup, initial Human binding/grants, trust action, main protected-file
change or actual paid/egress request without its explicit bounded authorization. Stop on
TLS/identity/permission/data-loss/ownership failures. Complete only this manual-test slice;
no automatic next phase, dependency promotion, PROD, push, PR or external message.
