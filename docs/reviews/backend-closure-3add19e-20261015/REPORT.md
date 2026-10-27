# 产品要求与后端链路贯通审核 — 3add19e

- TASK：核对产品定义/要求与后端逻辑贯通能力，输出问题清单，并在授权范围内修复。
- STATUS：PASS_WITH_LIMITATIONS（审核交付 + 两项有限修复）；V1 整体仍未完成。
- 审核日期：2026-10-15。起始分支 `codex/s6-c5-runtime-20261008`，HEAD `3add19e528ae2b67459988b12071e4657ad0c091`。
- 任务分支：`codex/backend-closure-20261015`。执行记录：[BACKEND-CLOSURE-20261015](../../tasks/BACKEND-CLOSURE-20261015.md)。
- 对照矩阵：[MATRIX.csv](MATRIX.csv)。上一轮审核：[core-principles-22d3aec-20261003](../core-principles-22d3aec-20261003/REPORT.md)。
- 方法：基线/契约/任务记录阅读 + 后端组装与调用链静态追踪 + 关键结论回源码抽查。未连接目标数据库或正在运行的服务。

## 1. 结论

后端领域代码的覆盖面已经很广，安全/不可变/授权边界扎实。但按当前**实际启动配置**，产品主链路——
“描述业务 → AI 生成 → 确认 → 冻结 → TEST → 发布 → Agent → 对话 → 执行 → My Work”——
没有一段能默认跑通。主要问题位于**组装与启动层**以及若干**尚未准入的依赖/门禁**，而不是领域逻辑。

10-03 审核的 F01–F04 已修复；C01 复核后判定为设计闭合，仅缺 PostgreSQL 时序回归证据。

## 2. 问题清单

### P0 — 阻断主链路

**B01 实际启动不运行 Workflow 派发 Worker。**
`tools/local_acceptance/api.py` 调用 `configured_server` 从未传入 `workflow_runtime`；
`main.py:467` 仅在显式注入时安装派发循环。业务实例启动/人工任务命令只入库不派发。
另外 `infra/local-acceptance/compose.yaml` 不含 Flowable，而 ARM Flowable 制品仍为 qualification-only。
独立 `services/workflow-adapter/worker.py` 无 S5 派发准入端口，遇到发布/对话动作命令按设计拒绝
（`runtime/admission.py:24`），不能替代进程内 `WorkflowRuntime`。
**本轮：** 启动器新增显式 `--workflow-engine-file`（默认关闭）。剩余：环境内 Flowable 准入与实际启动。

**B02 普通 Agent 对话无法路由。**
启动器打开 Agent 管理但使用空模型策略 `AgentTestModelPolicies(())`（`main.py:428–436`）；
`agent/model_policy.py:22`、`agent/runtime_composition.py:118` 只有 `test_adapter`，无生产 `IntentProvider`；
启动器不拉起 DSH Gateway；普通 Query/Action 持久投递只有未提交且无人引用的
`migrations/platform/0068_agent_delivery.*` 与 `agent/delivery_domain.py`（受保护路径，ACTIVE 任务所有）。

**B03 Analyst 生成默认不运行。**
默认组装无 Analyst Worker（`analyst/worker.py` 仅测试使用）。真实路径只在
`--model-execution-policy` 启动时打开（`local_credential_server.py:117–145`）。10-12 激活记录显示当前进程
未带该参数、Key 未录入、从未发出真实模型请求。模型生成质量无证据。

**B04 资源目录缺口导致无法 Test Ready。**
`persistence/business_resources.py:11–16` 只解析 Role/Service；Channel/Plugin 由包装目录提供；
Capability 需 `PLATFORM_CAPABILITY_RUNTIME=enabled`，而启动器环境白名单（`api.py:23–38`）无法设置。
Knowledge/Model/Data Source/Credential/Business Permission Policy/Data Egress Policy 永远 `MissingDependency`。

**B05 v5 插件业务全链路被堵。**
生产 `ModelingService` 未注入 `plugin_qualification`（`main.py:275–278,356–359`），v5 无法 Design Ready；
`WorkflowRuntime` 只派发 schema 1–4（`runtime/local_runtime.py:183–191`）；
`plugin_runtime/qualification.py:47–68` 只放行 `task.completed` 通知；SLA/Calendar/事件/定时触发均拒绝。
相关 0060/`plugin_runtime/domain.py` 草稿未提交、未组装。

### P1 — 对照 V1 DoD 的主要能力缺口

**B06 知识中心只到治理层。** 上传仅 `text/plain`/`text/markdown`（`content/domain.py:53`）；
无 PDF/DOCX 解析；RAGFlow 仅编解码（`knowledge_engine/ragflow.py:1–4`），引擎未准入；
无检索路由；Agent 拒绝知识引用（`agent/model_policy.py:67–71`）；发布字段为 `Literal[False]`。

**B07 外部能力集成默认关闭。** REST/PG 适配、unknown/对账/回调去重代码存在，但受 B04 同一开关限制，
无真实外部系统 E2E。

**B08 Outbox 投递无常驻消费者。** `events/worker.py` 为独立 CLI，需 `PLATFORM_EVENT_DELIVERY=enabled`；
应用和启动器均不启动。

**B09 企业微信/飞书零代码。** DoD 要求至少一个真实 E2E；通知通道 `external_delivery_enabled: Literal[False]`。

**B10 S7 发布/PROD 未实现。** `S7-release-channel-design-20261010.md` 为 PROPOSED；0066/0067 预留未创建；
TEST→PROD 同一不可变版本与回滚路由无法演示。

**B11 无整套交付编排（Gate B）。** `infra/compose.yaml` 仅三库 + Keycloak + Flowable，无 API/Worker/Gateway；
单客户部署、备份恢复、升级回滚无证据。

### P2 — 正确性与健壮性

**B12 C01 复核（降级 LOW）。** `agent/action_confirmations.py:121–130` 先查已有确认；已执行确认走
`authorize_retained`（`action_execution.py:53–63`）。未执行确认重试时重新校验原 offer（`:185–187`），
这是代码明示设计，符合 `contracts/conversation-action.v1.md` “重试先复核当前权限、失败即关闭”。
剩余仅为 F1c 所列 PG 时序回归（预留后/完成后/撤权/改 hash-key）。

**B13 Worker 首错停批。** 2026-10-27 批准 CR-BC-B13 方案 1：领域拒绝隔离该条并继续，
基础设施错误仍停批。修复 Analyst 保存失败记录时吞掉基础设施故障的问题，补齐 16 项真实
Worker 回归及 12 项隔离 PG 回归（含双 Worker 并发认领、SQL 游标和原两项 HTTP 测试正文）。
无持久终态，也不自动重试；拒绝占满本轮限额时，跨轮饥饿仍可能发生。

**B14 全新安装迁移清单不可复现。** `tools/local_acceptance/migrate.py` 固定 64 个文件止于 0065；
目标库另经单独审批应用 0069/0070/0071/0072。**本轮已修复**（见第 4 节）。

### P3 — 工作区与文档

**B15 Key 明文查看工作暂停未验证。** `S6-model-key-explicit-reveal-20261012.md` 为 PAUSED_UNVALIDATED；
其改动涉及 `main.py`、`model_credentials/*`、三份契约、四份基线，均未提交，而 `docs/baseline/README.md`
工作区版本已声明例外。受保护路径，本轮未触碰。

**B16 状态文档漂移。** `docs/PROJECT_STATUS.md`（受保护）仍写“开发未开始”；多份任务记录同时 ACTIVE；
66 个受保护工作区路径、多个 worktree。

**B17 验收证据全为合成。** 真实采购/工单/独立第三业务、真实模型、真实渠道、人工视觉均为
Real Integration Pending 或 Human Visual Approval Pending。

**B18 前端 4 项既有测试失败（起始 HEAD 即失败）。**
`ManualModelProbe.test.tsx` 期望 `supportsManualProbe` 拒绝非审核型号 ID，而 `b45bc00` 已改为只做语法预检，
精确型号由服务端审核（`contracts/model-configuration.v2.md:62–63`）。改测试会削弱断言，在前端写死型号违反
“产品逻辑不进前端”，需决定。`RealModelCredentials.test.ts` 3 项在 node 环境渲染 `RegistrySession`，
`RealModelRegistry.tsx:36` 直接读 `window`（`740e5d0`/`6aef663`），属测试环境或守卫缺口。

**B19 固定 TEST 管理员授权计划与权限目录不一致（起始 HEAD 即失败）。**
`test_local_test_admin_grant_plan.py:136`：目录新增 `model_registry/enable`、`menu_models/access`、
`installation_admin/access`（`a5c5cd1`），固定计划未覆盖也未声明排除。是否授予属权限决策，未修改。

## 3. 上一轮发现的当前状态

| ID | 状态 | 证据 |
| --- | --- | --- |
| F01 H5 My Work | 已修复 | `/my-work?channel=h5`，`App.tsx` 移动组合 |
| F02 Agent My Work | 已修复 | `runtime_administration_api.py:43–52`、`my_work.py:55–110` |
| F03 会话刷新恢复 | 已修复 | `RealOrdinaryConversation.tsx:127–171` |
| F04 Builder 测试入口 | 已修复 | `App.tsx:72` → `RealAgentRuntimeTest` |
| C01 确认重试 | 设计闭合，缺 PG 回归 | 见 B12 |
| R01 Worker 饥饿 | 方案 1 处理批内隔离；跨轮饥饿仍可能发生 | 见 B13 与 CR 的限额边界 |
| F05 / Gate B | 仍存在 | 见 B01、B02、B11 |

## 4. 本轮修复

1. **B14：** `infra/local-acceptance/migrations.json` 增加 0069–0072（校验和与已部署字节一致，
   0072 与激活记录 `85ad1fc0…` 相同）；`source_commit` 更新为 `3add19e`；`migrate.py` 固定列表改为
   68 项。0060/0068 草稿仍被排除，并新增 0068 注入拒绝用例。0069–0072 仅引用既有 schema。
2. **B01（启动器部分）：** 新增 `tools/local_acceptance/workflow_engine.py`，读取仓库外、0700 目录下
   0600 的 `local-workflow-engine/1` 文件；地址仅允许 `127.0.0.1` 显式端口，拒绝 userinfo/query/`..`。
   `api.py` 新增 `--workflow-engine-file`，仅限 `--local-state`；父进程只转发路径；子进程先验证再读取服务
   状态；一个 `WorkflowEngineAdapter` 供五个引擎端口。默认启动不构造运行时。未改 `main.py`、契约、迁移或权限。
3. **B12：** 一次性 PostgreSQL 16.15（tmpfs、仅本机端口）全新安装 68 个迁移成功；C01 F1c 时序矩阵 12 项通过。
4. **B15：** 经授权接管 CR-S6-MODEL-REVEAL-001，补齐契约要求的 `nosniff` 响应头与 OpenAPI 路由清单断言，
   合成验证后提交 `cc3a854`；默认仍关闭，未实际启用。
5. **B16：** `docs/PROJECT_STATUS.md` 按当前代码与本报告重写。
6. **B07/B08（启动器部分，`87bbb9c`）：** `--capability-runtime-file` 与 `local-acceptance-event-worker`，
   均默认关闭、需显式操作记录，环境继承值一律拒绝。
7. **B01（准备未启动，`8048755`）：** `local-acceptance-workflow` 生成独立锁定 Flowable 项目，仅
   `127.0.0.1:19446`；`--action up` 需用户操作记录。
8. **B02（接管 0068）：** 在一次性库中隔离每个守卫子句后发现草稿的两处真实缺陷并修复：
   `atomic_guard` 在 intents/attempts 上读取不存在的 `NEW.status`，使所有登记在提交时失败（`fdaeec6`）；
   Action 分支读取 `action_confirmations` 不存在的 `trace_id`/`created_at` 列（改为完整性哈希覆盖的
   payload，`8245064`）。新增默认关闭、仅 runtime 会话、与来源同事务的 Query 登记钩子（`7686832`）。
   共 25 项新测试；9 个迁移变异与 4 个钩子变异均被检出。0068 仍不进入本地验收清单。
9. **B05（接管 0060，`c261920`）：** 守卫列解析、目标/全新两种顺序、空库往返均通过；down 原先仅靠
   RESTRICT（不阻止有数据时删除），改为拒绝已有历史。9 项新测试，3 个变异均被检出。

## 5. 需要决策或审批的事项

- **B01 剩余：** 用户提供 `start_local_workflow_engine` 操作记录后执行 `local-acceptance-workflow --action up`。
- **B02 剩余：** 真实路由模型/费用/出域准入（已批准的 CNY 20 只覆盖 Analyst/连接测试）；S6 任务卡要求的
  Linux 同网络命名空间 Gateway 拓扑（本机 ARM Mac 无法满足）；Action 登记（缺 runtime 模式确认夹具）、
  attempt/observation Worker、重启未知处理、`AgentRuntimeConfiguration` 生产组合。
- **B05 剩余：** 激活服务、`task.completed` 消费、occurrence/通知意图写入、当前授权投影、HTTP/契约，
  以及真实 Flowable 双配置验收；日历/SLA 仍受 CR-S6-C5-002 阻塞。
- **B03：** 用户本人录入 Key，按已批准 CNY 20 边界以 `--model-execution-policy` 启动。
- **B04：** 提案 [CR-BC-B04](../../tasks/CR-BC-B04-modeling-resource-catalog-20261015.md)（PROPOSED）；
  Business Permission Policy 的资源模型须先决定。
- **B05：** 无需新 CR。v5 插件执行已由 [CR-S6-C5-001](../../tasks/CR-S6-C5-001-generic-runtime-closure.md)
  A1+A2+A3 批准，实施未完成；完整工作日历受 CR-S6-C5-002 资格阻塞，非日历子集可按既有批准实施。
- **B06：** 知识引擎准入（GATE-DEP-01）。
- **B07/B08 剩余：** 带凭据外部源的密钥传递设计；事件投递订阅范围由操作者确认后启动。
- **B13：** [CR-BC-B13](../../tasks/CR-BC-B13-worker-fairness-20261015.md) 方案 1 已于 2026-10-27 批准。
  占用前的领域拒绝不再停住同批后续请求；持久终态仍留待后续 CR。
- **B15/B16：** 已经授权接管完成；Key 明文查看实际启用另需决定。
- **B18/B19：** 型号预检语义与 node 测试环境；固定 TEST 管理员计划是否授予 3 个新增动作。
- **B09–B11：** S7/渠道/交付编排为独立阶段。

## 6. 验证与限制

- 受影响测试：本地验收工具全部、`test_local_credential_server.py`、`test_workflow_lifecycle.py`、
  `test_workflow_adapter.py` 通过，无跳过；新增 26 项启动器/文件读取测试；URL 守卫做了变异检查。
- Ruff、格式检查、新模块 mypy strict 通过。
- 后续经授权使用一次性 PostgreSQL 16.15（锁定 digest、tmpfs、仅 127.0.0.1）：68 个迁移全新安装成功；
  API 全量 3022 通过、33 跳过、1 失败（B19，起始 HEAD 相同）。全新库 177 张表与目标记录“174 + 1”的差异
  需读取目标元数据才能核对，未获授权，未核对。
- 未运行：真实 Flowable 启动；浏览器；真实模型/SSO/渠道。
- 子代理静态结论已对关键项回源码抽查；未做全量逐行安全审核。
