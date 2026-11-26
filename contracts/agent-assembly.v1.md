# Agent assembly — v1

Authority: S5 and approved CR-S5-001 A1+A2. This is TEST authoring, not runtime availability,
PROD release or S6 model/knowledge governance. Business definitions and S1 grants are unchanged.

## Content and identity

An Agent has a platform-generated stable ID and a revisioned active configuration. Each accepted
revision is retained. Configuration is closed: name, description, instruction, an exact model
policy reference, individually selected TEST publication IDs, extra knowledge references, Web/H5
channel intent and a bounded authorized-intent router configuration. Ambiguous Business matches
require clarification. Under approved CR-WORKORDER-AGENT-REPLY-001, no-match may instead produce
a bounded ordinary reply or authorized platform-local knowledge quotation with no Business effect.
The retained `no_match: clarify` configuration remains compatible: it cannot nominate a Business
action when none matches, turn off server authorization or introduce a business rule.
Duplicate references reject. Drafts may be incomplete; freezing requires at least one exact
published capability, a model policy reference and nonempty channel intent.

Selected Businesses are a grouping of selected capabilities, not a second authoring source or a
whole-Business wildcard. A builder cannot supply dependency hashes, authoritative snapshots,
Workflow, Rule, Permission, Data/UI Schema, SLA, Trigger, Enterprise Binding or Business Status.
Business-owned capability mappings remain owned by the publication service.

Freeze resolves every selected publication server-side with current availability and authoritative
Business dependency checks. Frozen candidates, unpublished versions and Enterprise Capability IDs
are not publication IDs. The immutable Agent Version includes the configuration and exact
publication/candidate/digest, Business ID/Version/hash and capability ID/version. Repeat freeze of
the current revision returns the same version only after current checks. Editing the active draft
never rewrites an older version. Optimistic revision conflicts reject without partial history.

Model policy and knowledge references pin platform IDs and explicit versions only. Saving or
freezing them does not assert that a registry, provider, RAG result or test adapter is available.
Runtime testing/admission must separately resolve that boundary and deny unresolved references.
This slice creates no model/knowledge resources and supplies no fabricated S6 evidence.

## Authority and separation

All application commands require a current verified Human and independent TEST
`agent_definition/create`, `read`, `update` or `freeze`. Creation has no pre-existing target;
other commands resolve the stable Agent ID. Reads/history/versions use read authority. Listing
filters each row by current read authority without exposing an unfiltered total. Creator status
and bootstrap administrator status confer no implicit grant, entry policy or Business execution.

Channel intent is immutable configuration intent, not an active channel/audience grant. Mutable
TEST availability, access/exposure/audience policy and its own matching execution test evidence
remain separate runtime records. A Frozen Agent Version or a passing Business publication test
cannot enable an Agent. No deployment/enable command is provided by this authoring slice.

## HTTP

Base: `/v1/agents`. All routes use the existing verified Human HTTP boundary and generated OpenAPI.

| Method/path | Closed input | Independent action |
| --- | --- | --- |
| POST base | AgentConfiguration | `agent_definition/create` |
| GET base | bounded limit/offset | per-row `agent_definition/read` |
| GET `/{id}` | None | `agent_definition/read` |
| PUT `/{id}/draft` | expected_revision, configuration | `agent_definition/update` |
| GET `/{id}/revisions` | None | `agent_definition/read` |
| POST `/{id}/versions` | expected_revision, confirmed: true | `agent_definition/freeze` |
| GET `/{id}/versions` | None | `agent_definition/read` |
| GET `/{id}/versions/{version_id}` | None | `agent_definition/read` |
| GET `/knowledge-options` | None | per-asset knowledge read |

`GET /v1/agents/knowledge-options` (2026-11-19, read-only) returns `[{asset_id, name, description,
published_version}]`: enabled TEST knowledge assets the current Human may read that resolve through the same
trusted published-knowledge reader as `knowledge.validate`, so a listed option always passes validation.

Unauthenticated requests return 401; denied authority 403; missing objects 404; closed-input
violations 422; stale revisions or unavailable dependencies 409. Unconfigured services fail 503.
No public route accepts an actor, dependency snapshot, successful test flag or runtime activation.

## Persistence and rollback

Migration `0031_agent_assembly` owns `platform_agent`: current drafts, immutable revisions,
versions and exact dependency references, plus atomic Outbox events. All SQL uses bound parameters
and the existing shared platform transaction/security latch. Source guards prevent arbitrary
version/configuration/publication substitutions; restrictive references retain Human and source
Business/publication history. No provider-private database or new dependency is accessed.

Operational rollback stops Agent admission and retains history. Down is disposable-fixture-only,
transactional and restrictive, with no CASCADE; future downstream references must block it.
Application construction does not migrate, grant permissions, create an Agent or activate runtime.

## Checkpoint limitation

This contract initially covers authoring and exact assembly only. Agent execution test evidence,
TEST runtime configuration, entry policy, Conversation/Router and Gateway execution belong to
following S5 slices; their absence is not represented as a successful runtime deployment.

## Approved A04 API presentation exception — CR-S5-RMD-003 A

User approved the bounded readonly presentation on 2026-10-03. This section changes no backend DTO,
schema, permission or version semantics. Formal A04 keeps name/purpose, cancel, close and explicit
creation. In API mode its unsupported semantic slots instead show truthful readonly facts:
platform-generated stable ID (assigned after create), current verified creator (not administrator
assignment), existing Conversation/schema interaction, unconfigured/exact model-policy reference
(not inheritance), and initial draft revision (not a caller-chosen semantic or Published version).
Creation submits only the existing AgentConfiguration, with no implicit publication/knowledge/model
reference. It does not freeze, TEST, enable, deploy or grant. The returned Agent ID opens the formal
Builder's explicit Business chooser. Cancel/rejection preserves input. An uncertain create response
is not automatically replayed: no create idempotency contract exists, so the UI blocks another POST
and offers directory inspection without fabricating a recovered ID. Mock/Hybrid is unchanged.

## Approved policy dependency consumption — K01-BPP P3

[CR-K01-BPP-001 A–F](../docs/tasks/CR-K01-BPP-001-business-permission-policy-20261023.md)
authorizes the [publication policy branch](business-publication.v1.md); this is documentation only.
Agent selection/freeze still consumes exact published capabilities, never Draft/Frozen-only sources
or a policy ID as a capability. The owning publication service checks fixed policy/Role dependencies
and current head availability; missing compatible readers deny. Advancing a policy head does not
replace the selected Business/policy version. Existing Agent/Business hashes remain immutable.

Builder cannot create/edit policy definitions, substitute inline constraints or grant execution.
Original Agent authoring authority remains; trusted dependency resolution does not grant builders
management access or require employees to manage policies. Agent freeze, independent TEST evidence,
entry/availability and current runtime authorization stay separate. Policy enable cannot enable
an Agent, qualify v5 plugins or replay a command. No Agent DTO, new page or implementation is added.

## 基础能力（R8）

`AgentConfiguration.base_capabilities` 是可选的有序唯一列表，元素取自 `current_time | attachments | knowledge_search`；
缺省（字段不出现、不参与哈希）表示旧行为，已有草稿与版本的序列化与完整性哈希不变。列表出现时，
会话只提供“已列出且前置条件满足”的基础工具（附件需会话已配置附件桥接，知识检索需已选知识库）。
目录 `GET /v1/agent-base-capabilities`（需登录）返回 `[{id, name, description, requires}]`，`requires` 为 `null` 或 `"knowledge"`。
保存经现有草稿更新路径产生新草稿修订，需重新冻结后测试。

## 直接选用模型（R4）

`AgentConfiguration.model`（精确的注册模型引用，缺省不出现、不影响既有哈希）表示智能体直接选用已注册的对话模型。
保存草稿时服务端为该模型物化一个隐藏的、无任何限额的智能体策略修订并写入 `model_policy`（名称前缀 `direct-model:`，
不出现在 `/v1/model-policies` 列表中，幂等创建），因此冻结版本、准入记录与数据库守卫仍记录一个策略修订。
冻结要求存在 `model` 或旧版 `model_policy`。旧版本不改写，其策略只作为模型选择器。
