# 设备报修工单 TEST 发布闭环 — 2026-10-31

TASK: 续接既有设备报修业务，经浏览器发布、装配 Agent，并完成新工单、知识原文回答、普通闲聊。
STATUS: FAIL — 验收尚未完成；发现冻结契约阻断，停止于待批准 Change Request。
BRANCH: `codex/workorder-publish-20261031`，基于 `release/v1 @ 8282895`。
本任务只形成此文档检查点；未修改产品代码，未合入发布线，未推送或创建 PR。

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

## 当前业务与浏览器证据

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

本次没有新 Business Version、能力 publication、Agent 或自然语言实际测试记录。
三段自然语言测试均未发送；不能把计划话术、代码行为或单元测试记作实际回答。

## 已确认、无需 Analyst 的能力修复入口

`contracts/business-modeling.v4.md:30–39` 已允许 `set_capabilities` structured proposal。
`business/proposals.py:71–74,130–144` 与 `business/service.py` 默认 DeterministicProposalProvider
不调用模型；提案确认才产生新 Draft 修订。必须保留旧 Frozen snapshot。

真实 API 页面只有 `RealBusinessPublication`，没有接上正式 C02 能力编辑窗；
`apps/web/src/data/business-workspace.ts:58–59,80–81` 仍报“业务能力声明尚无 API 契约”，
而 `business-api.ts:142–151` 已有提案/确认客户端，`BusinessPolicySelection.tsx:14–17`
已复用 `set_capabilities`。正式 C02 `172:1110` 与仓库 Figma 映射支持现有能力草稿表单，
不支持任意 JSON、自动授权或新导航。本次只读核对了正式 Figma 上下文和截图，无 Figma 写入。

后续最小实施：复用该窗、typed proposal、独立确认；声明集合 Query 与 start/每个已有节点
的适用 task action，重新冻结同一业务。pool 的 claim 和推进动作分别有精确映射。
集合 Query 输入/输出为空；Action 输出为空，输入仅用已有可写字段。
角色引用、scope、能力资源 ID 明确审阅；声明不是 live grant。当前精确版本权限若不足，
报告阻点，不手写 grant、不把平台管理员当作业务授权。

## CONFLICT REPORT — Agent 知识回答与普通对话

冻结规则：`docs/baseline/EXECUTION_PROTOCOL.md` 要求修改 public Backend Contract、
产品规则、架构或硬门禁前准备 CR 并停止。当前目标的第 2/3 条超出现有 Agent 契约：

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

额外待验证问题：`agent/runtime_dependencies.py` 运行 catalog 目前仅解析 Role/Service；
已有知识绑定可能在发布能力 runtime availability 被拒绝。当前 launcher 也只注册旧 Agent
版本与两项旧能力；新 Agent 需要私有精确注册及原关闭环境重启，不能通配放开。
这些为源码/启动配置检查，未冒充新业务实际请求的失败结果。

## CR-WORKORDER-AGENT-REPLY-001 — PROPOSED，尚未批准

推荐批准以下有界产品/契约扩展，再继续同一业务原路径；本文件不构成批准。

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

## 本次验证与停止点

- PASS：现有内存 tests/test_agent_intent_provider.py、test_agent_model_policy.py、
  test_agent_context.py，共 71 passed。pytest 缓存因工作树写权限产生 1 条警告，不影响用例。
- PASS：已登录浏览器只读确认指定修订/无能力/候选按钮禁用，未重做已完成实例。
- PASS：`python3 tools/validate_baseline.py`；完整 staged diff/路径检查记录于本地检查点交接。
- 未跑：全量 pytest、隔离 PostgreSQL/Flowable/Gateway 集成、Web lint/typecheck/test/build、
  新能力发布/Agent 装配与启用、三段自然语言、修后浏览器、转交/撤回/取消、真实模型/RAGFlow。
  原因：未改产品代码，冻结契约冲突先于实现；集成夹具不可指向保留中的 local_acceptance_manual。
- 无运行环境/数据库/权限/凭据/基线/契约修改；没有新模型调用和重启。

NEXT READY: Human 审阅 CR-WORKORDER-AGENT-REPLY-001 A–C；批准后续接同一业务，不重做已通过步骤。
