# Blueprint v5 — governed plugin draft authoring

Authority: CR-S6-C5-001 A1+A2+A3, approved 2026-10-08. This independent authoring
checkpoint does not qualify or activate Runtime/Calendar. No old Blueprint is upgraded
automatically; v1-v4 omit and reject `plugin_runtime`, preserving their wire/hashes.

Opt-in `schema_version:"5"` retains v4's RuntimeDefinition/capability constraints and
requires closed `plugin_runtime:{bindings:[...]}` (0..50). Each binding has stable `id`,
exact `manifest:{resource_id,version}` (canonical published revision 1..1000000000),
declared `mechanism` (sla/calendar/trigger/notification), exact `service_identity`,
optional exact `calendar` and `channel`, optional `node_id` (1..160), and up to 50
unique named `parameters:{name,value}`. Names use lowercase ASCII identifiers; values
are strict boolean, bounded integer 0..31536000, text <=2000, or a closed exact resource
reference. Reference parameters additionally require `resource_kind` from the existing
ResourceKind catalog; scalar parameters omit/null it. Mutable latest/current/default/wildcard
versions reject. Text values retain whitespace and count Unicode code points. Secret
parameters use exact resource references; inline secret material rejects. References declare identity, not current availability,
qualification, Worker identity admission, message delivery or an execution grant.

SLA requires an existing Human Task node; other supplied node IDs must exist. Calendar
and channel references are optional declarations, not inferred defaults. Parameters
still need comparison against the exact Manifest schema by the later qualified runtime.
Duplicate binding/parameter identities, unknown fields, coercion and dangling nodes reject.

Initial v5 create may contain only an empty binding set. Existing proposals accept
`set_plugin_runtime` with the closed configuration. This explicitly opts the proposed
Draft into v5 and can be combined with existing runtime/workflow operations. Proposal
does not mutate the Draft or introduce grants; existing current Human propose/confirm
and expected-revision checks apply. Direct Draft save cannot introduce/change/remove
this opt-in or its binding configuration. Explicit confirmation records the new revision;
legacy revisions/Frozen versions remain unchanged. Unresolved references may be retained
in a clearly non-executable draft, never treated as a confirmed resource requirement.

Exact manifest/service/calendar/channel/resource-parameter dependency identities feed
existing draft impact and readiness. Every v5 gets a mandatory MissingDependency fact
`plugin_runtime/qualification` while no qualified adapter/issuer is composed. Freeze
returns the existing `test_ready_required`; the existing compiler rejects unsupported
v5. A successful resource lookup or Human confirmation cannot bypass this gate.
Activation, trusted event/plan, occurrence, SLA and notification intents remain required
under the approved CR and are not implemented by this checkpoint.

Storage reuses existing Blueprint/revision/proposal/dependency JSON and security latch;
no schema migration, new grant, endpoint, dependency or global sidebar. Generated OpenAPI
and typed client readers recognize v5; old readers reject it rather than drop fields.
Rollback stops v5 authoring/admission and retains all draft/history/engine facts.

## Approved policy authoring boundary — K01-BPP P3

The approved [v4 policy reference extension](business-modeling.v4.md) also governs the existing
v5 capability authorization branch: same-Business exact refs, explicit proposal/confirmation,
current eligible selection, exclusive inline/reference representation and no automatic grants.
This is documentation only; no new v5 field, migration or conversion of existing drafts is added.
Resolving a policy does not qualify plugins: mandatory `plugin_runtime/qualification` missing
facts, `test_ready_required` and unsupported-v5 compiler rejection above remain in force until
separately qualified. Neither this CR nor a policy binding admits v5 execution or PROD. The first
procurement acceptance path can use v4 without a plugin; it must not claim v5 runtime coverage.

## Human-approved 2026-11-20 CR-AGENT-EXTERNAL-QUERY-001（A-1 外部只读查询绑定）

`runtime_definition.capability_queries`（可选，为空时不序列化，适用于与 `capability_nodes` 相同的 schema 版本 3–5）：每项 `CapabilityQueryBinding` 含
`declaration_id`（业务能力声明，必须是 Query）、`capability`（精确企业能力版本）、`contract`（必须是 TEST、`kind=Query`、`side_effect=none`、`intent=sync`）、
`service_identity_id`、`input_mapping`，以及二选一的 `result_mapping`（单条记录）或 `rows`（`source` 路径、`item_mapping`、`max_rows` 1–20）。
输入映射来源只能是 `("fields", <声明的输入字段 id>)` 或 `("caller", "user_id" | "organization_unit_ids")`；结果映射目标必须是声明的输出字段，字段分级不得低于合约分级；
声明的 `capability_requirement_ids` 必须含一个绑定到该精确能力版本的 CAPABILITY 需求。就绪检查与运行依赖校验把它当作精确运行依赖。

## Human-approved 2026-11-21 平台策略按 ID 跟随（用户原话“平台策略按 ID 跟随”）

业务字段 `egress_policy` 引用**平台级**出域策略时按策略 ID 跟随：引用中的版本仅作编写证据，不再要求等于当前修订；出域决定始终使用当前修订，收紧（移除目的地或分级、停用、拒绝策略）立即生效，策略缺失仍然失败关闭。业务级与部署级策略的引用保持精确修订。适用位置：会话结果逐字段过滤（`session_egress`）、运行依赖校验（`FrozenEgressCatalog`）与建模目录（`EgressModelingResourceCatalog`，就绪与可执行检查经此解析）。

## Human-approved 2026-11-23 CR-AGENT-EXTERNAL-QUERY-001（A-2 外部写入）

`runtime_definition.capability_actions`（可选，schema 3/4/5，≤ 100 项，空值不序列化）。每项 `CapabilityActionBinding {declaration_id, capability, contract, service_identity_id, input_mapping}`。
约束：声明 `kind=Action`；合约 `kind=Action`、`side_effect=external_write`、`intent=sync`、`environment=TEST`、`idempotency≠none` 且 `verification.query` 存在；一个声明不可同时绑定外部查询与外部写入；绑定能力须是该声明的精确能力需求（与外部查询规则相同）；输入来源只可是声明的输入字段或调用者身份。第一版不映射写入结果，声明的输出字段被忽略。就绪与可执行检查要求精确且已确认的绑定。

## 节点完成通知（R7）

`runtime_definition.human_tasks[].completion_notification` 可选（缺省不出现、不影响既有蓝图哈希）：
`{enabled, recipients[1..20]}`。收件人类型：`{kind:"applicant"}`、`{kind:"participants"}`（本流程实际经手人加发起人）、
`{kind:"node_handlers", node_ids[]}`（节点必须存在且为人工节点，不得重复）、`{kind:"person", user_ids[]}`、
`{kind:"org_unit", unit_ids[], include_descendants}`。`{kind:"applicant_unit_leader"}`：发起人主归属部门的负责人（`organization_units.leader_user_id`，本级无负责人时取最近的上级部门负责人）；无负责人则无接收人。

## 办理时限（CR-TIME-LIMIT-001，2026-12-02 用户批准）

`runtime_definition.human_tasks[].time_limit` 与 `runtime_definition.process_time_limit` 均可选（缺省不出现、不影响既有蓝图哈希）：
`{amount, unit}`，`amount` 为 1–9999 的整数，`unit ∈ {minute, hour, day, week}`，按自然时间计算。节点从待办生成计时到办结；转交、委托不重新计时，退回后的新待办重新计时；流程整体时限从发起计时到完成。
运行时只显示（待办与实例详情中的 `time_limit {amount, unit, due_at, overdue}`），不提醒、不催办、不自动处理。业务没有任何时限时不提供超时类指标（超时数、超时率、超时未办数、流程超时数）。

## Human-approved 2026-12-02 能力授权要求可为“默认规则”

`CapabilityDeclarationV4.authorization_requirement` 的 `any_of_roles` 与 `any_of_subjects` 可以同时为空（此前校验要求至少有其一），含义是“按默认规则”，已有声明不变：

- 发起（`workflow_operation = "start"`）：同租户全体成员默认可发起（C1 默认规则）；业务在发起能力上设置了人员 / 部门范围则只限该范围（`start_scope` 为空即不限）。
- 办理（任务动作）：跟随该任务的处理人，运行时仍逐项校验任务关系、实例读取规则与动作规则。
- 查询：按平台权限策略决定，租户比较（B7）、范围（`scope`）与环境检查照常生效。
- 智能体侧资格：两个列表都为空时视为符合；任一列表非空时行为与此前完全相同（角色交集或人员 / 部门匹配，不符则 `capability_requirement_denied`）。
- 就绪检查、依赖清单、发布与权限策略解析按列表内容遍历，空列表不产生依赖，也不放宽授予范围。
