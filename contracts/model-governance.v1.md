# Model governance metadata — v1

The legacy metadata projection below remains non-executing. The approved unified form
adds a separate current owner-specific execution projection and atomic optional-Key
save in [model-configuration.v2](model-configuration.v2.md). Its exact tested eligibility
must not be inferred from these legacy metadata flags.

## V1 menu authorization refinement

Approved CR-S6-V1-MENU-ADMIN-001 lets the central service satisfy the exact TEST model
operations below through `menu_models/access` or `installation_admin/access`. It does
not require a separate ALLOW per new model or ordinary action. Explicit DENY, current
facts, the credential custodian (A9 storage fact, never an authorization input),
exact revision and confirmation requirements are unchanged.
No existing grant or assignment is automatically widened. Other protocols stay unsupported.

Authority: CR-S6-001 A1+A2+A3, approved 2026-10-04 04:51:11 UTC. This is
non-executing metadata: no credential/provider access, verification, activation,
scheduler, quota reservation, metering or paid call. Full approved field/limit and
boundary specification: `docs/tasks/CR-S6-001-model-metadata.md`.

## Identity and closed content

Registry identities have immutable environment and monotonically increasing revision.
Configurations and revision history are immutable. Disable appends a revision and
records current denial without deleting history/exact references. Delete remains forbidden.
Approved CR-S6-MODEL-ENABLE-001 A (2026-10-11) adds explicit TEST-only re-enable:
current read plus independently granted model_registry/enable, exact expected_revision,
nonblank reason and literal confirmed:true are required. Enabled/PROD/stale targets reject.
It appends an unchanged configuration revision and registry.enabled event atomically;
it never restores Keys, changes policy bindings, qualifies a model or calls a supplier.
Ordinary update/credential writes continue to preserve disabled state.
Policy scope/pool/environment/Agent ownership is immutable; one editable identity
per `(scope,pool,environment,agent_id)` including null Agent for platform policies.
Stale expected revisions return 409 without partial writes.

Closed DTOs in `model_governance/domain.py` and `api.py` reject unknown fields.
Invalid-payload responses never echo raw input. Model fields are name, provider,
model_id, endpoint, type, location, environment and nullable credential_reference.
Bounded C6 continuation (`docs/tasks/S6-model-configuration-closure.md`, delegated
technical authority): optional nullable `embedding_dimensions`, strict integer
1..65536, non-null only for Embedding. This is a user-declared dimension, not observed
provider capability. Null/absent serializes as absent; legacy payloads/digests remain
unchanged. The exact processing descriptor must match a supplied declared dimension.
CR-ANALYST-MAX-REASONING (approved 2026-12-11): optional `reasoning` on a Chat model, one of
`deepseek|qwen|openai_effort|glm|vllm_template|ollama_think|none`; absent means `none`. It names the
vendor's highest-reasoning wire switch, which only the business analyst and the connection test send
(`thinking:{type:enabled}`, `enable_thinking:true`, `reasoning_effort:"high"`, `thinking:{type:enabled}`,
`chat_template_kwargs:{enable_thinking:true}`, `think:true`, nothing). Non-Chat models reject it; absent
serializes as absent. A change is a new configuration revision (usage approval follows the revision).
The official DeepSeek route ignores it. Reference replacement uses the existing PUT/revision/reason/current authorization and
retains old revisions; no secret rotation, credential resolution or consumer rebinding.
Endpoints/references are metadata only: no DNS, network, lookup or secret read.
CR-MODEL-PUBLIC-HTTP-20261216 (approved 2026-12-16): optional `allow_plaintext_public_http` (boolean; absent means
false and serializes as absent). Only for an http endpoint of a generic (non-DeepSeek, non-Bailian) provider, else
`plaintext_public_http_not_applicable`; an unacknowledged public numeric http host rejects with
`endpoint_http_requires_private`. When true, a public http destination is a `cloud` destination for approval,
admission and dispatch (still pinned to resolved public addresses). A change is a new configuration revision.
Cloud requires HTTPS; HTTP is limited to a local loopback draft. Embedded userinfo,
query, fragment and secret-value fields reject. A local draft is not local-model admission.

Every record reports `verification_status=unverified`, `credential_status=unresolved`,
`verified_capabilities=[]`, `runtime_eligible=false`, `effective=false`. Declared
type/provider/name is not verified capability. `revision` is current;
`selected_revision` identifies the returned immutable configuration. Historical
reads show current disable state separately from historical content.

Platform AI and Agent Runtime pools remain separate. Agent policy requires an exact
platform/agent_runtime parent in the same environment and a stored Agent identity.
References use `{resource_id,version}` with canonical positive decimal revision.
Wrong-environment, disabled, unknown/latest/current/wildcard and incompatible declared
model-type references reject. Incomplete/unverified draft references remain non-effective.
No default model is inferred. Saving policy does not update Agent assembly; its
existing exact-reference authoring/freeze contract and historical hashes stay unchanged.

Limits have explicit concurrency/request/Token/seconds units. Optional money uses
a nonnegative decimal string and explicit three-letter currency, without conversion
or spending authorization. Missing is incomplete, not unlimited. Output cannot
exceed context. Comparable child ceilings cannot exceed exact parent ceilings;
currency mismatch rejects. Locality/fallback only tighten. The read-only constraint
projection reports missing/unavailable facts and always remains non-effective.
`money_limits_incomplete` identifies a missing daily or monthly monetary ceiling after
inheritance. This is diagnostic, not a new draft-save prerequisite; no default budget,
cross-period comparison, currency conversion or spending authorization is inferred.
Current mandatory Data Egress restrictions are an additional runtime gate.

## HTTP and current authority

| Method / path | Input | Independent Platform action |
| --- | --- | --- |
| GET `/v1/model-registry` | limit, offset, optional environment | model_registry/read, per row |
| POST `/v1/model-registry` | configuration, reason | model_registry/create |
| GET `/v1/model-registry/{id}` | none | model_registry/read |
| PUT `/v1/model-registry/{id}` | expected_revision, configuration, reason | model_registry/update |
| GET `/v1/model-registry/{id}/revisions` | limit, offset | model_registry/read |
| GET `/v1/model-registry/{id}/revisions/{revision}` | none | model_registry/read |
| POST `/v1/model-registry/{id}/disable` | expected_revision, reason | model_registry/disable |
| POST `/v1/model-registry/{id}/enable` | expected_revision, reason, confirmed:true | model_registry/enable plus read, exact TEST identity |
| GET `/v1/model-policies` | limit, offset, optional pool/agent_id | model_policy/read, per row |
| POST `/v1/model-policies` | configuration, reason | model_policy/create |
| GET `/v1/model-policies/{id}` | none | model_policy/read |
| PUT `/v1/model-policies/{id}` | expected_revision, configuration, reason | model_policy/update |
| GET `/v1/model-policies/{id}/revisions` | limit, offset | model_policy/read |
| GET `/v1/model-policies/{id}/revisions/{revision}` | none | model_policy/read |
| GET `/v1/model-policies/{id}/constraint-projection` | none | model_policy/read |

Existing verified Human sessions, closed middleware routes and the platform
transaction/security latch apply. No request-supplied actor/role/scope/evidence is
trusted. Create needs explicit installation-wide resource/environment authority;
other actions use stored IDs and current grants. No inferred organization scope,
ADMIN_ACTIONS/bootstrap expansion or Business grant. Service/AI cannot administer.
Agent policy additionally requires exact existing TEST `agent_definition/read` or
`update`; referenced models/parents require read access. PROD metadata is not PROD
deployment or execution authority. Revocation applies on the next request.

Pages return `{items,next_offset}`, no global total; raw ordered-ID pages are filtered
by current read authority, so empty pages may have continuation. Limit 1–100,
default 50; offset nonnegative. Unknown/duplicate query keys reject. Errors:
401 authentication, 403 denied, 404 absent identity/revision, 409 conflict, 422
invalid closed input, 503 unavailable protected service. No automatic write retry
or Mock fallback; resolve uncertain writes by reading current/history.

## Persistence, delivery and rollback

0048 owns `platform_model_governance`, registry/registry_revision, shared Outbox
and shared guards. 0049 depends on 0048 and 0031 Agent storage; it owns policy,
policy_revision, policy_model_reference and policy_parent_reference. Earlier
migrations are unchanged; construction never migrates or grants permission.

Immutable histories, exact RESTRICT FKs, ownership guards and deferred current-
revision/event/reference-completeness checks protect the write transaction. Changes,
revision content, edges and Outbox commit together. `model-governance.v1` events are
registry.created/revised/disabled/enabled and policy.created/revised. Payloads contain IDs,
revision, operation, actor and trace; no configuration, endpoint or credential values.

The existing EventDispatcher reads the explicit `model_governance` stream. Installed
local consumer `model-metadata-journal` v1 records observations only. Operator
registration is explicit; future_only skips history, replay_existing is explicit.
The existing worker consumes supplied subscriptions and never registers/replays
automatically. Delivery/inbox/attempts remain separate from immutable events;
consumer effect and receipt roll back together. No network effect or model activation.

0069_model_registry_enable is explicit and additive after 0048; 0066/0067/0068 remain
reserved to other work. It changes only Registry transition guards and the closed Outbox
operation set. Missing 0069 returns 503 model_enable_migration_required. Startup never
applies it; actual installation migration and independent grants require separate authority.
Its transactional down refuses retained enable history. Operational rollback retains it.

Apply 0048 then 0049. Down 0049 then 0048 only in newly owned disposable fixtures;
wrong order/unknown dependencies blocks and rolls back the transaction. 0049 leaves
shared Outbox history owned by 0048. Operational rollback retains data/events and
disables new entry or deploys a compatible enforcing build. No shared DB/volume reset.

## Clients and acceptance limits

Existing M01/M03/A02/M13 routes get real branches through VITE_MODE_MODELS=api,
VITE_MODE_POLICIES=api and existing VITE_MODE_AGENTS=api as applicable. Authenticated
transport is reused. No new route/sidebar/Figma edit. Preview stays separate and
is not imported. Real connection tests are separately governed by the credential/probe
contract; gateway controls remain disabled. Explicit row selection persists its exact ID
in the URL, with no first-row fallback on reload or missing selection. Agent policy
saves drafts and shows the existing assembly reference without changing it.

Validation belongs to the task: real PG/TCP HTTP and API-process restart, browser
transport doubles, human visual and external integration are distinct evidence.
This contract does not claim S6 completion, model/SSO integration, Gate A/B, S7,
channel E2E, physical storage restart/backup or V1 acceptance.

## Approved modeling catalog reference — K01

CR-BC-B04 first batch permits a read-only RegistryResource projection for Business modeling:
current TEST registry revision only, selected_revision=current revision, not disabled, current
model_registry/read permitted by the existing central authorization rules. Return only the existing
catalog identity/name/version/metadata usability, never configuration, endpoint or credential reference.
Historical metadata reads remain supported by their original API but are not new modeling candidates.
This projection neither changes legacy non-executing flags nor certifies the separate current
execution qualification. No provider/secret port, policy save or model selection is invoked.

## Purpose defaults — CR-PLATFORM-SIMPLIFY-001 3b-1

Migration 0080 adds `platform_model_governance.purpose_default`, a closed set of
four per-purpose default model references (`business_analysis`, `agent_default`,
`knowledge_embedding`, `knowledge_rerank`) exposed by `GET /v1/model-defaults` and
`PUT /v1/model-defaults/{purpose}`. The wire shape, statuses, optimistic revision,
authorization and non-authority limits are specified in
[model-defaults.v1](model-defaults.v1.md). Defaults store model identity only;
they never pin revisions, select execution models or alter policies, bindings,
knowledge pins, credentials or operator configuration.

## 隐藏的直选模型策略（R4）

名称以 `direct-model:` 开头的策略是服务端为“智能体直接选用模型”物化的无限额策略（平台父策略沿用既有的唯一平台
agent_runtime 策略，不存在则创建隐藏的一个）。它们不出现在 `GET /v1/model-policies` 中。`/v1/model-defaults/{purpose}` 保持不变。
