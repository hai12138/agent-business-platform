# CR-S5-RMD-001 — public surfaces, isolated target and minimal real model seam

Status: APPROVED A1+A2+A3 — explicit user decision 2026-10-03 on this CP0 packet.
Supplier/endpoint/key use, paid calls/budget and data egress remain externally gated as below.
Existing approved CR-S5-001/002 stay intact.

## A1 — missing S5 HTTP surfaces (no new business/permission meaning)

Existing contracts already expose Agent authoring, configuration, owner Conversation/messages/Turn,
interaction, Query preparation/receipt, Action prepare/confirm/receipt. They lack the following
bounded ordinary-user/administration surfaces needed by formal U07/U01/A03/A05.

Proposed additive routes/closed DTOs (route names are proposals, not existing implemented APIs):

| Route | Closed input/output and current admission |
| --- | --- |
| GET /v1/agent-runtime-entries?channel=web-or-h5&limit=1..100&offset>=0 | Enabled current Human; current entry/audience/channel/availability per row. Entry item contains configuration_id/revision, agent_id/name/description, exact agent_version_id/hash and selected capability public labels. No private instructions, grants, tester model input or unauthorized totals. Stable bounded ordering; foreign/ineligible rows omitted; execution rechecks independently. |
| GET /v1/conversations/{id}/turns/{turn}/operations | Owner/current entry plus per-operation current capability/target authority; bounded limit/offset. Immutable offer ID/hash/revision and exact prepared input, retained confirmation ID/request key and Query invocation reference/current lifecycle. No owner override, cross-owner total or provider context. Durable recovery only; GET never starts worker/confirms/executes. |
| POST /v1/agent-runtime-configurations/{id}/tests | Existing AgentRuntimeTestRequest; current independent agent_test_runtime/test plus existing candidate entry checks; returns retained claim 202, no worker HTTP execution, no caller passed/result. |
| GET /v1/agent-runtime-tests/{id} | Existing independently authorized testing.read plus current read scope; claim/current attempt/dispatch/result summary, safe failed/unknown state, no private context/provider diagnostics. Exact result/hash/pinned model evidence for administration. |
| GET /v1/agent-runtime-configurations/{id}/availability | Current agent_test_runtime/read; existing state or explicit not-configured; no enable inferred. |
| POST /v1/agent-runtime-configurations/{id}/deploy | Existing AgentRuntimeDeployRequest, current deploy permission, expected config/availability revisions and matching persisted result; no passed/enabled flag or automatic grants. |
| POST /v1/agent-runtime-configurations/{id}/disable | Existing AgentRuntimeDisableRequest + current disable permission; history retained. |

Implement owner recovery using existing offer/confirmation/invocation repositories, additive bounded
read methods only, no tables or edits to old migrations. Current live grants are rechecked for
retained records, using original S3 before-state where the contract requires it; completed Task is
not required to remain executable. Preserve exact source/hash/revision. Missing configured services
503; revoked 403; unknown/not-found/changed source fail closed; historical facts are never erased.

Compatibility: existing routes/DTOs/payloads/hashes unchanged. No new finite permissions/bootstrap,
all-action testing mandate, PROD or schema. A1 only transports existing trusted Service capabilities
and minimum owner projections. Update owning versioned S5 contracts/OpenAPI/task mapping after
approval. Tests: allowed/denied/disabled/wrong owner/channel, pagination and no disclosure, precise
source/revision, GET has no effects, no fake result fields, no automatic activation.

Rollback: remove/disable new routes/admission while retaining all existing facts.

## A2 — isolated Linux/amd64 validation and loopback-compatible delivery

Recommend a common API/Gateway network namespace with separate processes and separate credentials.
Forwarding stays exact http://127.0.0.1:<port>/internal/agent-invocations/execute and Gateway stays
loopback. Compose port exposure belongs to the namespace owner; no Gateway host/public publish.
Workers may use the same namespace. DB/Keycloak/Flowable remain isolated services with internal
DNS and approved DB ownership. This is not an endpoint allowlist/TLS relaxation. Independent DNS/
TLS Gateway design is an alternative requiring a separate network boundary CR, not selected.

Disposable Gate A test runner shares a private namespace with test PG, which is configured to
listen at internal55432. Host55432 is not used/published; fixture guard stays unchanged. Before
writes, verify run-id/labels/container namespace, DB identity and unique task-owned volumes.

Approve acquisition/build use of the exact candidates below only:
- docker.io/library/node:24.13.0-bookworm-slim@sha256:46feb5752989c05b8606e6323fbbc3db667d14ade1c24f5d0d44d9ca9909d607
  linux/amd64, 79,059,306 compressed layer bytes. MIT/bundled notices. Used for Web build/runtime
  and Gateway target; no new Nginx/middleware.
- docker.io/library/python:3.12.7-slim-bookworm@sha256:1c44018d7eb40488f29e7c6ad4991d3200507e14dca71b94fe61011815e98155
  linux/amd64, 45,174,585 bytes. PSF-2.0/bundled notices. API/Workers and isolated test runner.
  Locked Python packages/dev packages only from existing uv.lock; no ORM/SQLAlchemy/Alembic/pool.
- @esbuild/linux-x64 0.28.1, MIT, unpacked11,407,985 bytes, published integrity:
  sha512-u/anNYF2mmVOEDwLtnQ1wOr3EZ9sTNGLWrsYGYwHWzGA3Si84IOkHXlbWTD1NB+9/1lcnweYKO54uhxZydNzfA==.
  https://registry.npmjs.org/@esbuild/linux-x64/-/linux-x64-0.28.1.tgz.
  Build-only target counterpart of approved esbuild0.28.1. Verify published integrity then record
  actual archive SHA256 and license inventory; no downloading before approval.
- Existing platform locked packages and target-specific optional binaries already in the approved
  pnpm/uv locks may be restored with frozen/hashed install; no version additions or upgrades.
  Any target dependency not present/approved stays pending.
- Existing PG/Keycloak/Flowable digest pins remain unchanged.

Registry metadata sources:
[Node official image](https://hub.docker.com/_/node),
[Python official target](https://hub.docker.com/layers/library/python/3.12.7-slim-bookworm/images/sha256-1c44018d7eb40488f29e7c6ad4991d3200507e14dca71b94fe61011815e98155),
[npm target metadata](https://registry.npmjs.org/@esbuild%2Flinux-x64/0.28.1).
No pull/build/install executed. OS packages/licenses and image security report remain mandatory
verification; no automatic apt upgrades or version replacement under this approval.

Keep Windows Gateway1.0/1.1 pins. Build/verify separately labelled Linux target from the exact frozen
DSH source, same wire/tools/current source behavior. Record actual target ZIP/payload SHA256,
provenance/licenses, reproducibility, installation and HTTP/SSE/signature/unknown/restart regression.
Target admission must recognize the reviewed target without forging Windows payload identity.
Any bytes/protocol/Core/dependency change beyond this target work needs an additional bounded CR.

Gate B application images/system deployment begins only after Gate A. Gate A may use task-owned
test containers after isolation verification and A2 approval; they are not the normal delivery.
Do not change Docker global config/mode, installWSL/VM, stop shared services or reuse shared DB.
Current Docker Linux engine is unavailable; operator must make the existing engine available
before the isolated runner can execute.

## A3 — smallest real Provider/evidence boundary (no fees/config approval)

Propose evidence_kind real_provider in addition to the existing unchanged test_adapter, with exact
provider/model/policy reference, TEST destination/egress classification and non-secret credential
reference. Preserve old test evidence/hashes and separate pools/tasks. Implement one bounded
operator-configured adapter for the existing Router and Analyst Ports, using approved built-in HTTP
facilities and closed structured-response validation. No general S6 model registry, LiteLLM/RAG,
provider SDK, prompt authorization or model default/fallback.

Implementation may define/provider-test the seam after approval. Actual protocol/provider endpoint
selection, credential reference, cost ceiling/usage and allowed outbound data require an explicit
operator configuration decision before any real call. Malformed output, destination mismatch,
unknown identity/policy or missing config deny. Redacted diagnostics, timeout/cancel/unknown and
no automatic potentially billed replay remain. Real calls are never labelled test_adapter.

A3 does not approve a commercial supplier, endpoint, key use, budget or customer data egress.
Normal Gate B has no test_adapter/MarkerIntent/synthetic default. Without external model config,
model-dependent Agent/Analyst routes show the defined unavailable gate; base services can be
healthy but REAL_SYSTEM complete Agent readiness cannot be reportedPASS.

Compatibility/validation: additive evidence discrimination, current source/hash validation, old
test_adapter regressions unchanged; mocked public Provider contract tests are labelled as such.
Real model quality is a separate gate. Approval records and owning contract/baseline updates
must retain the S5 TEST/S6/PROD distinction.

## Decision requested

User approved A1+A2+A3 together. Approval authorizes only this packet; paid model calls and
new target items outside its exact inventory remain separate. Linux engine availability is
still an environmental gate, not permission to change Docker/WSL global configuration.
