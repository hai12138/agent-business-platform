# 设备报修工单 TEST 发布闭环 — 2026-10-31

TASK: 续接既有设备报修业务，经浏览器发布、装配 Agent，并完成新工单、知识原文回答、普通闲聊。
STATUS: PASS_WITH_LIMITATIONS. All four scoped TEST acceptance criteria passed; see final evidence and retained limitations below.
BRANCH: `codex/workorder-publish-20261031`，基于 `release/v1 @ 8282895`。
上轮检查点 `b3c1094` 仅记录阻断。当前继续同一任务；仍不合入发布线、不推送、不创建 PR。

## Start gate 与保护

已读 AGENTS、baseline README、CONTEXT、PROJECT_STATUS、Product/Domain/Architecture/UI/
Frozen UI/Execution/V1 DoD、ADR 0006/0007、K03-T14E、RAGFlow rc2 selection，以及下列
Agent/Business 契约和相关正式页面映射。顺序保持 P0 > P1 > P2 > P3 > P4 > P5。
PROJECT_STATUS 中历史 K01 停止记录不是本轮操作授权；本轮以 Human 的同业务 TEST 请求为范围。

验收为：有明确能力的新冻结版本可发布；Agent 装配该发布及已发布知识；发布后的同一 Agent
完成新报修全流程、知识原文回答、无业务副作用的普通闲聊；修改后浏览器复走受影响路径。
只允许现有 local_acceptance_manual；不发 Analyst 消息，不修改旧实例、PROD、权限、迁移、
依赖准入和冻结契约，不重试 S，不关闭 K01。遇冻结边界冲突，记录 CR 后停止。

根旧分支不是实现源码。其既有未跟踪路径全部保护：

- `apps/web/tsconfig.tsbuildinfo`
- `docs/reviews/S5-AUDIT-82bdece-MATRIX.csv`
- `docs/reviews/S5-AUDIT-82bdece.md`
- `docs/reviews/core-principles-22d3aec-20261003/`
- `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`
- `docs/tasks/PHASE3-SPIKE3-keycloak-platform-user-casbin.md`
- `docs/tasks/S6-agent-durable-runtime-20261010.md`
- `spikes/`

发布线的未跟踪 `apps/web/node_modules`、运行副本的知识一次性按钮、私有启动/凭据文件同样保护。
运行 API 的 `local_credential_server.py` 两个 Business policy 开关转发已只读确认，不用工作树覆盖。

## 上轮业务与浏览器证据（历史检查点 b3c1094）

Human 交接身份：Business `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e`；修订 7 Frozen version
`92fca371-b0b3-49a6-b53c-6cbfbc91fb95`；TEST deployment
`c72abc4f-e24e-4c39-860d-95423465d2cb`。已完成实例
`6ee67082-49f2-4a04-80ba-f39ff9fa2c3b` 不触碰；其完成事实沿用交接，不重做。
知识 `2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2` 的发布及覆盖事实沿用交接，本次未重新发布或重建索引。

2026-10-31 浏览器打开指定 localhost 能力页；Human 完成登录后，页面显示 local-access-admin。
只读观察：选择修订 7，hash
`c7f1311dda84eb95a699fd3e4e2c2a910bad7ef7342cf9a763491d37961a520c`；
“冻结版本尚未声明业务能力”；“准备测试候选”禁用；此版本可见发布列表为空。
空列表不是所有权限范围内不存在发布的证明。未点任何变更/发布/Analyst 操作。

上轮检查点尚未产生新 Business Version、能力 publication、Agent 或自然语言实际测试记录。
以下进展已更新 Business 发布事实；三段自然语言测试仍未发送，不能把能力测试、计划话术、
代码行为或单元测试记作发布后 Agent 的实际回答。

## 本轮进展证据 — Business 七项能力已发布

在同一 Business `99bf7c6b-81d1-4f41-a557-56d7e9c42a8e` 的浏览器路径中，已补全明确能力、
确认提案并冻结修订 14；未发起新的 Analyst 模型轮次。新 Frozen version 为
`d5c7e6f1-4771-4f92-8b88-0c12eed2ef9b`，snapshot hash 为
`6678d7d8332715ec9df04a8d892bc65ce0b76655d0eed58d2c288fb73376c387`。

TEST deployment `5bff184f-7695-44ac-bcc7-fb5672f68bd3` 已就绪。浏览器仅提交一次部署命令
`285d139a-c882-41c5-ae60-aeaeae0c4ea9`；只读回查为 `succeeded`、revision 3。
现有 API lifespan 的 Workflow worker 在提交后约 0.9 秒自动完成派发；未手动重发或修改队列。
新版本与原修订 7 均为 Blueprint schema 4，属于该 worker 的既有支持范围。

下列七项能力均已在浏览器确认 TEST 发布，publication revision 均为 1，
各自有匹配该冻结版本与能力的 passed test。它们可供后续 Agent 精确装配。

| 能力 | Publication ID |
| --- | --- |
| 查询工单 | `f5e1bd21-c338-42c4-8a74-8cbb9fbf7bfb` |
| 发起报修 | `945e7134-0048-4273-a5dc-632cc9ea3437` |
| 提交报修 | `122c1929-564b-4d9f-8c3f-af98587fbf2d` |
| 调度认领 | `fea003d7-0cbc-4a12-bd6b-89bee2f611c7` |
| 调度提交 | `d4ebdef3-b99a-4405-b7bf-52c29ec2e8ff` |
| 处理认领 | `d9451a72-ece8-4635-a823-c7881e55c70c` |
| 完成处理 | `ee4408cb-e7bd-4d3e-a5c5-ed8ae35b8e12` |

新能力验收实例 `2d15dfbc-80a3-4174-81c8-ce8f16a5b6b3` 已完成提交报修、
调度认领后提交、处理认领后完成。此记录属于能力测试，不是发布 Agent 的自然语言验收。
原实例 `6ee67082-49f2-4a04-80ba-f39ff9fa2c3b` 未触碰。

### 权限审计纠正

只读回查原已完成实例的 Business Runtime 与 Human Task 授权审计，相关成功操作均为
`policy_version=11`、`decision_code=allowed`。全历史 live Business policy revisions
仅见旧借用业务，没有本报修 Business 的 grant；这不是 environment 或有效窗口过滤遗漏。
当前 Human 已有有效的 `TEST/all installation_admin/access`，其策略从版本 5 起有效。
既有中央 `menu_verdict` 对有限已知动作应用该权限；
[Access Control baseline](../baseline/ACCESS_CONTROL_BASELINE.md) 和
[access-control.v1](../../contracts/access-control.v1.md) 已批准这一安装管理员规则。
因此此前“没有本业务 live grant 必然阻断”的推断已撤回；历史成功也不是临时开发放行的证据。

这不把普通平台角色解释为业务授权，也没有新增或扩展 grant。新能力仍须满足冻结声明的
当前 Business Role、scope、精确 policy dependency，以及原 S3 候选人、任务关系、生命周期
和明确 DENY 检查。当前能力测试通过不能替代后续发布 Agent 的当前权限校验。
现有权限 API 支持 `business_resource` 与 `human_task`；
`/security/business-roles` 的“编辑业务能力权限”界面只支持 `business_capability/query,action`。
本轮未通过 API 或 SQL 修改这些授权。

### 本地装载与尚待验证

已将经验证的最小源码差异同步到原运行副本，保留 `main.py` 的本地配置和
`local_credential_server.py` 对 `business_policy_management_enabled`、
`business_policy_runtime_enabled` 的转发。关闭环境沿用原 `SSL_CERT_FILE` bundle；
preflight PASS，启动阶段没有模型调用。确认没有在途工作后，按原路径重启 API，
该次 PID 为 45953，健康检查 HTTP 200。未新增 RAGFlow 环境变量，未改凭据、数据库迁移或依赖准入。

Agent 装配、启用及三段自然语言测试尚未执行；不得从上述业务 publication 或能力测试
推断 Agent 闭环已通过。知识仍使用交接中的已发布 `2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2`，
RAGFlow rc2 仍是未准入候选，GATE-DEP-01 未通过。转交具体他人、多人分角色、撤回与取消
也未因本轮能力发布获得验收证据。

## 无需 Analyst 的能力修复入口（上轮调查与本轮采用路径）

`contracts/business-modeling.v4.md:30–39` 已允许 `set_capabilities` structured proposal。
`business/proposals.py:71–74,130–144` 与 `business/service.py` 默认 DeterministicProposalProvider
不调用模型；提案确认才产生新 Draft 修订。必须保留旧 Frozen snapshot。

上轮调查时，真实 API 页面只有 `RealBusinessPublication`，没有接上正式 C02 能力编辑窗；
`apps/web/src/data/business-workspace.ts:58–59,80–81` 当时报“业务能力声明尚无 API 契约”，
而 `business-api.ts:142–151` 已有提案/确认客户端，`BusinessPolicySelection.tsx:14–17`
已复用 `set_capabilities`。正式 C02 `172:1110` 与仓库 Figma 映射支持现有能力草稿表单，
不支持任意 JSON、自动授权或新导航。本次只读核对了正式 Figma 上下文和截图，无 Figma 写入。

本轮采用的最小实施路径：复用该窗、typed proposal、独立确认；声明集合 Query 与 start/每个已有节点
的适用 task action，重新冻结同一业务。pool 的 claim 和推进动作分别有精确映射。
集合 Query 输入/输出为空；Action 输出为空，输入仅用已有可写字段。
角色引用、scope、能力资源 ID 明确审阅；声明不是 live grant。当前精确版本权限若不足，
报告阻点，不手写 grant、不把平台管理员当作业务授权。

## CONFLICT REPORT — Agent 知识回答与普通对话（批准前历史）

冻结规则：`docs/baseline/EXECUTION_PROTOCOL.md` 要求修改 public Backend Contract、
产品规则、架构或硬门禁前准备 CR 并停止。上轮目标的第 2/3 条超出当时的 Agent 契约；
下列阻断已由后文批准的 CR 纳入实现范围，保留为批准前依据：

1. `contracts/agent-runtime-test.v2.md:18–29`（批准 CR-S6-AGENT-INTENT-REAL-001 A2）
   仅允许能力意图分类；知识/历史/Business facts 不向模型发送；结果仅为
   `matching_publication_ids` 和可选 `clarification`。
2. `contracts/agent-assembly.v1.md:11–12` 要求无匹配时澄清；并非普通对话。
3. `agent/runtime_evidence.py:54–55`、`availability.py:190–191`、`model_policy.py:78–82`
   和 `provider_execution/agent_intent.py:101–102` 拒绝任何 extra_knowledge，错误为
   `agent_knowledge_policy_unresolved`。这会阻止带知识 Agent 测试/启用，不只是文案问题。
4. `agent/routing.py:19–24,121` 仅写四条固定提示；no_match 是
   “当前没有匹配的可用能力，请补充你的需求。” 没有知识回答或普通回答生成路径。
5. `content/ragflow_index.py` 管理页检索使用当前 Draft 修订，未按 Agent 发布引用解析精确版；
   没有发布证据/历史版本/Agent 关联检查，不能直接接为发布 Agent 的知识检索。

影响：即使能力声明/发布修复完成，带知识 Agent 仍不能达到验收；删除四处拒绝、将回答塞入
clarification、将 draft 检索冒充 published 检索，都会绕过既有边界。RAGFlow rc2 仍未准入，
不使用旧 codec、不更改 `ragflow0272.pending_admission.v1`、不宣称 GATE-DEP-01 通过。

上轮另有待验证问题：`agent/runtime_dependencies.py` 运行 catalog 当时仅解析 Role/Service；
已有知识绑定可能在发布能力 runtime availability 被拒绝。当时 launcher 也只注册旧 Agent
版本与两项旧能力；新 Agent 需要私有精确注册及原关闭环境重启，不能通配放开。
这些为源码/启动配置检查，未冒充新业务实际请求的失败结果。

## CR-WORKORDER-AGENT-REPLY-001 — APPROVED 2026-10-31

Human 在本任务明确回复“批准”，并要求遇测试卡点解决推进，直到同一创建到 Agent 装配发布闭环通过。批准范围为以下 A–C 与原任务必要实现、验证和本地部署；未批准的迁移、权限扩展、PROD、依赖准入及 Git 限制保留。

A. TEST Agent 按已装配的精确已发布 Knowledge Asset revision 读取平台原文并给出处。
复用现有 content source/file 权限、发布记录、源哈希及精确 revision；知识正文留在平台，
不调用 RAGFlow，不引入新引擎或依赖。未发布、版本不符、停用、无权限或无可证明原文时拒绝。
不把最新 Draft 代替发布版，不用手写设备报修回答或固定业务/知识 ID。

B. 对无业务匹配且非知识请求，允许普通对话答复。真实模型使用显式有界 reply 输出，
与 clarification 区分；扩展现有分类结果契约，保留 exact operator/model/egress/ledger、
一次调用、计账及 unknown 不重试。模型只接获已批准的 Agent 指令、公开能力元数据和本轮输入，
不新增知识/历史/Business facts 出境。缺少当前模型配置或批准时报告阻点，不续期猜测。

C. 知识/普通答复不产生 Business effect、Action offer 或确认。业务仍使用当前授权子集、
现有 S3/S4、精确目标和独立 Human 确认；自然语言中的“提交”不代替确认。
保留现有四种 routing outcome 存储兼容性；no_match 表示无业务匹配，其文本可为普通/知识答复。
新语义必须明确在契约中，不把 provider clarification 当通用答案。

受影响的权威文件：Architecture/Product 的实际相关条款、`agent-assembly.v1.md`、
`agent-runtime-test.v2.md`、`conversation.v1.md`，以及精确发布知识读取的有界契约。
产品实现包括 Knowledge resolver、Runtime dependency checks、Agent test/availability、
model/context/routing/response、相关 Web 展示和测试。详细字段与兼容方案在批准范围内先审阅。

无权限扩展、新角色/账号、迁移、schema、依赖准入或 PROD 授权。若既有存储不能兼容，
再次停止并说明；此 CR 不预先批准新增迁移。现有引用、历史消息、Business/Agent hash 不改写。
不修改 Analyst，不合入 release/v1，不推送、不建 PR。

备选：仅继续业务能力发布，保留 Agent 知识/闲聊未通过；这不满足本次验收，不能标 PASS。

验证计划：已发布精确版/版本升级不漂移、当前停用与源权限撤回、哈希与引用不符拒绝、无知识出境、
知识/闲聊零业务副作用、Action 独立确认、撤权/幂等/unknown 不重发；仅隔离库运行含迁移的集成夹具。
跑 API/Web 定点及静态检查、build、baseline validator，然后原 localhost 环境同一发布 Agent
完成三段自然语言实测并记录原话、回复、能力/命令/实例关联；修后复走受影响路径。

部署/回退：仅经过验证的文件同步到指定运行副本，保留 credential server 两开关及一次性按钮。
私有注册保留旧 Agent、追加精确新 Agent/publications，更新原 prepared hash；确认无在途工作后，
按原关闭环境重启 API，不额外传 RAGFLOW 环境变量。回退暂停新增 admission/恢复兼容源码，
保留全部实例、发布、消息、回执及知识事实，不回滚数据库或重发未知操作。

## 历史检查点 b3c1094 的验证与停止点

- PASS：现有内存 tests/test_agent_intent_provider.py、test_agent_model_policy.py、
  test_agent_context.py，共 71 passed。pytest 缓存因工作树写权限产生 1 条警告，不影响用例。
- PASS：已登录浏览器只读确认指定修订/无能力/候选按钮禁用，未重做已完成实例。
- PASS：`python3 tools/validate_baseline.py`；完整 staged diff/路径检查记录于本地检查点交接。
- 未跑：全量 pytest、隔离 PostgreSQL/Flowable/Gateway 集成、Web lint/typecheck/test/build、
  新能力发布/Agent 装配与启用、三段自然语言、修后浏览器、转交/撤回/取消、真实模型/RAGFlow。
  原因：未改产品代码，冻结契约冲突先于实现；集成夹具不可指向保留中的 local_acceptance_manual。
- 无运行环境/数据库/权限/凭据/基线/契约修改；没有新模型调用和重启。

NEXT READY: Authorized TEST acceptance complete. Await Human review; no release merge, push, PR, PROD or dependency admission is authorized.

## Agent 装配与当前真实阻断 — 2026-10-31

浏览器创建并冻结「设备报修 TEST 助手 20261031」：Agent
`14f13701-c336-4728-a5a6-ced0bbbd9d1d`；冻结修订 3 / 版本
`d958129a-9c05-4e1a-8450-3a7da96cfdb0`。装配上述七项发布能力、
`2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2` 与已存在模型策略
`cfe59a44-1f48-489f-af63-39562a673dbb@1`。网页入口配置
`07a316f5-2d76-4678-bc4c-300ad403d4af@1` 仅当前测试 Human；尚未启用。

精确新增 Agent/七项 publication 已加入私有网关注册，同时保留旧 Agent/两项注册。
原关闭环境 preflight 通过；确认 69 个 Runtime 命令均成功、5 个历史对话均完成，
Agent 测试/查询/操作无在途请求后重启；健康检查 200。未改凭据、权限或 schema。

浏览器原话「查询本版本的设备报修工单办理状态。」提交到新 Agent 测试入口，
返回 HTTP 503；原请求标识 `agent-test-85cde03c-f95a-4971-ae79-ef2db692d5e6`
已由页面保留。只读确认本版本没有 runtime_test_claim；没有因此发出模型请求。
独立只读应用诊断 entry、knowledge、model resolution、全部 publication 均 PASS；
它不是执行测试，也没有创建 claim。

根因：当前 DB `platform_agent.runtime_test_claim_source_guard()` 与
`migrations/platform/0040_agent_runtime_evidence.up.sql:146` 一致：
`version->'configuration'->'extra_knowledge' IS DISTINCT FROM '[]'::jsonb`
拒绝全部非空知识引用，SQLSTATE 23514，事务回滚后中间件统一显示 503。
只读扫描当前平台全部函数/触发器/CHECK 及仓库全部迁移，只有此 source guard
含知识空数组限制。旧 0073 仅允许真实模型证据，未修改此函数。

三段发布后自然语言验收尚未发送；当前查询只是启用前测试申请且未通过。
不能删掉知识引用、改旧迁移或手改数据库绕过限制。

## CR-WORKORDER-AGENT-REPLY-001 D — APPROVED 2026-10-31

Human 对本节精确迁移及现有 TEST 回滚事务验证回复：
“批准 CR D，继续同一 Agent 全流程验收”。批准仅限下述单一 source guard 修复。

请求对本任务 schema/迁移禁区作一次精确例外。A–C 已批准但明确未包含 schema；
此处不是缺表，而是正式数据库触发器与已批准的新知识语义冲突。
依据 Execution Protocol “schema/migration … prepare a Change Request and stop for approval”，
批准前未实施 DDL、未新增登记迁移、未清理数据。现按明确批准执行下述例外。

建议新增一条独立 up/down 迁移（当前文件最高 0077；拟 0078），仅替换
`platform_agent.runtime_test_claim_source_guard()` 的知识空数组条款：允许合法的
精确知识引用数组（至多 100 项、每项恰好 resource_id/version、规范 UUID、
1–9 位正整数修订、无重复引用）；保留空数组旧路径。当前配置修订/digest/payload、
Agent id/version/hash、channel、model_policy 非空及精确匹配、capability 完整集合与顺序
等原有条款逐字保留。数据库许可不是读取或发布授权；已发布精确版本、TEST、停用状态、
当前 Human、源文件、SHA 检查仍在现有应用安全事务内执行。

附带只做必要迁移登记（当前正式清单 73 条变 74 条）、计数断言及专项测试；
不改旧迁移/checksum，不增表/列/枚举，不依赖未正式迁移的 publication/engine_binding，
不授予权限，不改角色/账号或 RAGFlow 准入，无 PROD，无历史 hash 改写。
release/v1 保持不合入。

验证：offline 对比原 guard 其余条件及旧 73 条 checksum；正/负例覆盖空与非空精确知识、
非法形状/重复/修订、配置/哈希/模型/能力/渠道篡改拒绝、原子 Outbox、原 key 幂等。
数据库演练仅在现有 local_acceptance_manual 的回滚事务中执行；不运行会 DROP SCHEMA
的旧集成夹具，不新增环境、不重建卷。迁移前保存旧函数定义及前置事实数量，单独显式
执行迁移，启动不自动迁移；对比所有既有实例、版本、发布仍保留。

回退：没有含知识 claim 时 down 可恢复原函数；已有含知识 claim 时 down 必须拒绝，
保留历史并停止新增入口，不能删除事实换取回退。up/down/up 与拒绝 down 在回滚事务演练。
之后仍用浏览器原输入和原请求标识核对，不重发未知模型调用；通过后启用同 Agent，
完成新报修、原文回答、普通闲聊三段自然语言测试。

备选：维持迁移禁区；保留已通过的业务发布和 Agent 冻结，全流程结论仍为 FAIL。
这不是可用 PASS_WITH_LIMITATIONS 替代的验收缺口。


## 最终复查进展

能力声明控制器补齐按业务保留 unknown 写锁及同业务并发控制器共享锁；两项回归及相关 20 项测试、lint/typecheck 通过。运行 Web 同步后，浏览器只读打开修订 14 的现有查询声明，核对原角色/范围并取消，七项发布保持不变。基线验证及 diff 检查通过。

## CR D 真实验证与部署

首次回滚演练的 38 项知识引用 CASE 校验通过，但 CREATE FUNCTION 暴露 PL/pgSQL IF 中 CASE 缺括号的编译问题，整笔事务回滚。补括号后重跑同一路径：38 项正负例、旧空知识 claim、配置修订/digest/Agent ID/version/hash/channel/能力顺序/model policy 篡改拒绝、无 Outbox 拒绝、错误 Outbox 拒绝、原 key 唯一性、带知识记录拒绝 down，以及 up/down/up 全部通过。所有测试行/DDL 回滚；Outbox 使用显式临时 sequence，未消耗正式序列。

0078 up SHA-256 `9f5672eaae17ffb95284b624030375aebbe850c61ac8e3f843e7e078e2dd6f93`；down `3ee6d317eb586d6f41d669991ebb560b91f482a04c96abefac1d40652eebcbee`。仅此 up 在现有 TEST 显式事务中应用，安装函数体与源码逐字一致。迁移前后 16 张事实表的行数与完整行摘要均一致（含 13 个实例、69 个命令、11 个发布、3 个 Agent 版本、2 个历史测试 claim、5 个对话轮次）。未改旧 73 条迁移或 checksum；离线迁移/初始化 30 项测试通过。

空可用能力集合普通回复缺口已修复；四项回归先失败后通过，相关 102 项测试、Ruff/mypy 通过。最小同步后原关闭环境 preflight 通过；无在途命令/对话/测试后 API 重启，健康 200。浏览器继续原测试输入与原 key，测试申请 `808ffbe3-5014-442f-b354-2efc442a4639` 的所选查询通过，结果 `dad79b0e-2c05-47ea-b522-f91bbbe8b6a1`，证据摘要 `e0bea28557d1aff142920d28d1128bd6571562d511af9a08b0b859c730d1c159`；正在启用同一 Agent。

当前进度更新：上述“尚未启用/正在启用”均为历史阶段记录；同一 Agent 已启用 TEST，可用性修订 1、配置修订 1。运行会话 `625a64b1-dc48-4bc3-bfcc-0d2b9ac50e2f` 已从门户打开；自然语言发起、提交新报修均成功，正在继续调度与处理。后续验收继续同一会话和新实例。

检查点前已对 53 个 staged 文件完整分批复查；无机器绝对路径、凭据、私有运行文件、node_modules、一次性知识按钮或源码内真实业务/知识 ID。git diff --cached --check 通过。浏览器最终验收尚未完成，不以本地代码检查代替全流程通过。

## 最终验收 — PASS_WITH_LIMITATIONS

任务保持同一设备报修业务和 local_acceptance_manual；全部四项本次验收通过。代码检查点 `8aa4a02`（53 文件）；原历史阻断检查点 `b3c1094`。分支 `codex/workorder-publish-20261031`；`release/v1` 仍为 `8282895`，未合入、未推送、未建 PR。以下为最终事实，覆盖前文过程中的“待批准/尚未启用/正在进行”。

发布业务修订 14 / `d5c7e6f1-4771-4f92-8b88-0c12eed2ef9b`，七项能力均 TEST 已发布可装配：查询、发起、提交报修、认领调度、调度提交至处理、认领处理、完成。各 publication 精确 ID 和证据见前表，均修订 1。原业务修订 7、旧已完成实例 `6ee67082-49f2-4a04-80ba-f39ff9fa2c3b` 保留未操作。

发布 Agent「设备报修 TEST 助手 20261031」`14f13701-c336-4728-a5a6-ced0bbbd9d1d`，冻结修订 3 / 版本 `d958129a-9c05-4e1a-8450-3a7da96cfdb0`，装配七项 publication 和已发布知识 `2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2`。配置 `07a316f5-2d76-4678-bc4c-300ad403d4af@1`、可用性修订 1 均已在浏览器确认；普通门户可进入。

### 自然语言测试一：新报修完整办理

发布后普通运行会话 `625a64b1-dc48-4bc3-bfcc-0d2b9ac50e2f`，八轮均 completed。办理原话及真正执行结果：

| 原话（逐轮） | 实际结果 / Runtime command |
| --- | --- |
| 我要发起一张新的设备报修工单：标题“发布后 Agent 验收-301 投影仪无法开机”，地点“虚构园区 A 栋 301 会议室”，现象“仅 TEST 验收：投影仪接通电源后无法开机，指示灯不亮”。 | start succeeded；`7ee81fe1-2899-4e23-afc4-f227c4b196ef` |
| 请提交刚创建的“发布后 Agent 验收-301 投影仪无法开机”设备报修申请，进入调度环节。 | submit succeeded；`2ab0efea-6fb4-48d4-8223-c5300fb958de` |
| 请认领这张设备报修工单的调度任务。 | claim succeeded；`2611811f-be56-4656-9b5f-e35b54cbbc2a` |
| 请提交设备报修的调度任务，将这张工单推进到处理环节。 | submit succeeded；`deb5e8fc-60d1-4769-84fa-dfb825506da0` |
| 请认领这张设备报修工单的处理任务。 | claim succeeded；`0201683f-d671-4dce-a428-c6077c2b4657` |
| 请完成这张设备报修工单的处理。TEST 处理结果：模拟更换电源线后投影仪恢复开机，验收完成。 | complete succeeded；`9032e366-2a91-4e2f-a719-f3a20253e79f` |

六轮回复均先说明“已识别可用能力；尚未执行业务操作。”，经动态字段核对、生成动作确认和独立“确认执行”后取得成功回执。六个 offer、六个 confirmation、六个 execution 与六条 Runtime command 逐一关联，admission 均为 conversation_action，确认引用匹配，无 error_code。每轮各一次已证实真实模型分类，无未知或未完成调用。初次发起字段由表单独立填写；自然语言没有自动代填或替代 Human 确认。

新实例 `3e93ca89-39ab-4a95-abf2-fac9a04bb868`，来源 conversation、固定上述修订 14。浏览器 `/runtime/3e93ca89-39ab-4a95-abf2-fac9a04bb868` 显示业务状态已完成、流程状态已完成、无可见活动任务、集成已确认。DB workflow_state=completed、integration_status=succeeded、revision=6。任务为提交 `4569fcef-99b4-4177-bb45-91955d865404`、调度 `be0718a5-1619-4200-b997-40c83386173e`、处理 `8fa9ec7c-5f91-498a-b3ed-0c5f2aa9cbf8`，均 completed。

### 自然语言测试二：已发布知识原文

原话：“请按知识库原文告诉我，报修单提交后由谁处理？”

实际回答包含发布知识《设备报修检索验证》修订 2 的完整原文：

> # 设备报修处理说明
>
> 报修单提交后，由调度人员转交给处理人。处理完成后关闭工单。

回答同时标注 `2cdabbdc-7a2f-4b72-8ec8-0f9cc77add89@2`、来源《报修处理说明.md》、SHA-256 `66abf103c6b8a0c80e29d5406a0903ffe75e4dd0e9e97e0d612b4e92fdb4f825`。只读核验精确 publication、source/file TEST/enabled、源 SHA、实际 bytes SHA、字节长度、完整引文均一致。turn `0ddc1aa3-fc92-49cb-9b80-f8166d1baa08` 的 outcome=no_match、choices=0、requires_confirmation=false、business_effect=none；offer/confirmation/execution/provider claim 全为 0。未调用 RAGFlow 或模型，未冒充知识引擎准入。

### 自然语言测试三：普通闲聊

原话：“你好，今天聊聊音乐吧。”

实际回答：“你好！聊音乐当然可以，不过我这边的拿手好戏是设备报修相关的活儿，比如帮你登记报修工单或查询工单办理状态。想聊音乐我也很乐意听你说说～”

turn `b2deee79-654a-4d24-8992-4bb99c7b8d25` completed、no_match、choices=0、requires_confirmation=false、business_effect=none；offer/confirmation/execution 全为 0，恰好一个 passed/real_provider completion。页面只有普通文本，确认执行禁用，没有假装完成业务。整段运行会话合计七次已证实真实调用（六次业务意图分类、一次闲聊），unknown/blocked/未完成均 0。

### 修复与验证

- 真实业务能力编辑入口：typed set_capabilities、审阅/独立确认、未知结果跨业务及并发控制器写锁；未新开 Analyst 模型轮次。
- Agent 精确发布知识解析/授权/哈希、context/runtime/历史读取校验；普通 dialogue_reply 有界并与业务选择互斥；空可用能力集合仍可普通对话；不新增知识出境。
- Agent 装配/测试 UI 放开已授权的知识路径，准确区分模型策略绑定和实际调用证据。
- 经单独批准的 0078 仅修复知识引用 source guard，并保护下行回退历史；登记 74 条，旧 73 条 checksum 不变。
- 通过：Agent/Conversation 非集成回归 179 项；最终相关 API 定点回归 102 项；知识专项 39 项（各批次有交集，不累加为总数）；迁移/初始化离线 30 项；真实 PostgreSQL 38 项 shape 与前述来源/Outbox/幂等/down/up 事务演练。
- 通过：Web 定点 suites（各阶段 74、85、118、最终控制器 20 项，存在交集），API 定点 Ruff/mypy、全 Web ESLint/TypeScript/Vite build、baseline validator、完整 staged 审阅和 diff 检查。build 仅现有大 chunk 警告。
- 通过：浏览器七能力真实测试/发布；Agent 带知识冻结、原 key 查询测试重走、启用、发布后八轮；API 原关闭环境 preflight/重启/health；修复同步后能力编辑弹窗只读复核，未重做已过发布。
- 私有运行副本只同步必要文件；保留 credential server 两个 policy 开关、旧 Agent 精确注册及一次性知识按钮。没有提交运行配置、凭据、证据、node_modules 或私有路径。

### 未跑检查与剩余限制

- 未跑全仓库 pytest、全部 PostgreSQL/Flowable/Gateway 独立集成套件、全量 Web 测试、浏览器网络故障注入、人工 Figma 视觉验收；未执行含 DROP SCHEMA 的旧夹具，保留现有环境与事实。
- 未测不同真实人员交接、转交给另一个具体人、撤回、取消；三个角色均由 local-access-admin 操作。调度使用既有 submit 推进处理范围，时间线“转交处理人”只是结果名；不把它算成具体人员 transfer 通过。未放宽 target_human_not_eligible，也未新建角色、账号或 grant。
- 自然语言选择当前能力；业务字段需表单核对，所有写动作仍独立 Human 确认。模型不接收历史/Business facts，后续指令需明确动作。
- 知识为平台本地精确 TXT/Markdown 原文、有界词法匹配，非通用语义检索；流程节点没有新增自动消费知识的执行逻辑。知识页头/旧引擎日志未改。
- RAGFlow rc2 仍为未准入候选；GATE-DEP-01 未通过，K01 未关闭。不改 pending_admission 标记，不调用 v0.27.2 codec，不更新依赖准入基线。
- 没有 PROD、外部工单系统、SLA、真实多人员隔离或生产质量结论。原旧已完成单、历史 Analyst 轮次、发布线和保护路径均保持。

CONFLICTS: 原 P0 A–C 与 0040 知识空数组限制的冲突经 Human 明确批准 D 后解决；无待决的本次主路径冲突。范围外限制如上保留。
NEXT READY: 本次授权 TEST 验收结束，等待 Human 审阅；不自动合入发布线或开始下一阶段。
