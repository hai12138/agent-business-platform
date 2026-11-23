# CR-AGENT-EXTERNAL-QUERY-001（草案，2026-11-20）

状态：**A 部分方向已于 2026-11-20 获用户批准（D1“支持调用者身份参数”、D2“也做外部写入”），分两期实施：A-1 外部只读查询、A-2 外部写入；B 部分（知识运行时按引用跟随当前出口策略）已于 2026-11-20 获用户批准（“批准”）并实施。**

## A. 智能体在对话中查询外部数据

### A1 现状（核实于 2026-11-20 代码）

- 冻结链路（`ARCHITECTURE_BASELINE.md` “Capabilities, plugins and orchestration”）：
  `Enterprise Capability -> Business Definition binding -> Published Business Capability -> Agent`。
  智能体只引用已发布业务能力，不能直接引用企业能力。
- 已发布业务能力的映射 `CapabilityMapping.operation` 只有 `instances / instance / task / start /
  task_action`（`agent/publication.py`），查询只读平台自己的流程实例与待办。
- 企业能力（REST / PostgreSQL 适配器）只在流程的“企业能力节点”中执行：
  `WorkflowCapabilityPlan.command` → `CapabilityRuntime.enqueue/dispatch`。
  执行时检查：精确发布版本与合约摘要、服务身份对 `enterprise_capability / query` 的业务授权、
  出口决策（目标、合约分级、输入字段分级）、仅 TEST 环境。
- `InvocationCommand` 要求 `deployment_id / instance_id / node_id`，即只能在流程实例中调用。
- 业务能力声明已有 `capability_requirement_ids`（指向 CAPABILITY 类需求），目前只做引用校验，不参与执行。
- 查询结果发给智能体模型前已有逐字段出口过滤（`agent/session_egress.py`，不允许的值替换为“已屏蔽”）。

### A2 方案

不改变冻结链路：外部查询仍由**业务**声明和绑定，发布成已发布业务能力，智能体只引用发布物。

1. **业务定义新增“外部查询绑定”**（Blueprint `runtime_definition.capability_queries`，可选）：
   每项包含业务能力声明 ID、企业 Query 能力精确版本与合约、服务身份、
   输入映射（业务字段 → 企业能力输入）、结果映射（企业能力输出 → 业务字段）。
   约束：只允许 `kind=Query`、`side_effect=none`、`intent=sync`；输入/输出字段必须是声明的
   `input_fields / output_fields`；结果字段分级不得低于合约分级（与流程节点结果规则相同）。
2. **发布映射新增 `operation="enterprise_query"`**：发布前要用测试输入实际调用一次并通过（与现有发布证据规则相同）。
3. **对话工具**：智能体会话里对应一个 `query_*` 工具，参数是声明的输入字段（类型、长度来自业务字段定义）。
   平台校验参数后，经 `CapabilityRuntime` 调用；**模型从不接触凭据、地址或企业能力合约本身**。
4. **调用记录**：调用进入现有能力调用账本。`InvocationCommand` 增加一种来源“智能体会话”
   （会话 ID、轮次 ID、工具调用 ID），与现有“流程实例”来源二选一；需要数据库迁移。
   会话工具调用记录引用账本中的调用 ID。这些工具计入能力路由评估（它们是业务能力）。
5. **权限（两层都要通过）**：
   - 使用者：当前用户对该已发布业务能力有 `query` 权限（现有业务权限策略，与平台查询工具相同）；
   - 外部调用：业务绑定的服务身份对该企业能力有 `query` 权限（现有 `require_execution`）。
6. **出口（两个方向）**：
   - 发往外部系统：现有出口决策，分级取合约分级与输入字段分级；
   - 发给模型：结果先按结果映射落到业务字段，再走现有逐字段过滤，不允许的值为“已屏蔽”。
7. **上限**：每轮最多 5 次外部查询；单次结果最多 20 KB（超出截断并告知模型）；
   超时取合约 `timeout_seconds`；只读查询允许合约声明的自动重试次数；无金额额度。
8. **确认**：只读查询不需要用户逐次确认（与现有查询工具一致）。
9. **界面**：业务详情的“能力”里可配置外部查询绑定（选择企业 Query 能力、服务身份、字段映射）；
   一键发布支持用示例输入测试；装配页照常勾选。

### A3 待用户决定

- **D1 数据范围（已决定 2026-11-20：“支持调用者身份参数”）**：输入映射除业务输入字段外，
  还可取平台填入、模型不能修改的调用者身份：`caller.user_id`、`caller.organization_unit_ids`。
  未绑定调用者身份时按能力级权限执行。
- **D2 范围（已决定 2026-11-20：“也做外部写入”）**：分两期：A-1 只读查询；A-2 外部写入（见 A5）。

### A2 补充（实施细节，2026-11-20 定稿）

- 结果映射两种形态：单条记录（输出路径 → 业务输出字段）；或列表（数组路径 + 每项映射，最多 20 行）。
  工具结果为 `{fields:[{id,label,value}]}` 或 `{rows:[{fields:[…]}], truncated}`，直接复用逐字段出口过滤。
- 调用账本的部署取该业务版本当前就绪的 TEST 流程部署（与智能体发起流程用的部署相同），
  出口策略的部署范围因此照常生效；`InvocationCommand` 的实例/节点改为可选，新增来源
  `agent_session`（会话、轮次、工具调用）或 `publication_test`，旧记录视为 `workflow`，指纹不变。

### A5 外部写入（A-2，A-1 完成后实施）

- 业务声明 `Action` 能力并绑定企业 Action 能力（合约已强制要求幂等与结果核实查询）。
- 对话里是 `offer_*` 工具：只生成待确认操作，卡片显示业务字段与值；用户确认后才调用。
- 确认后经能力运行时执行：`verified` 显示成功；`result_unknown` 显示“结果待核实”，
  平台用合约的核实查询自动核对一次，仍不确定则保留待核实状态，不盲目重试；不做补偿。
- 权限：使用者对该已发布业务能力有 `action` 权限 + 服务身份对企业能力有 `action` 权限；出口同 A2。

### A4 涉及的冻结内容（需本 CR 批准）

Blueprint 新增可选字段（业务建模契约）、发布映射新增操作（`business-publication.v1`）、
能力调用账本新增来源与迁移（`enterprise-capability.v1`）、会话工具（`conversation.v1`）。

## B. 知识运行时按引用跟随当前出口策略

### B1 问题

安装配置固定了出口策略的修订号和摘要；生成记录也固定了修订号。出口策略每改一版，
检索和处理都会因 `knowledge_egress_changed` 或 `knowledge_execution_context_changed` 失败，
只能重新固定并重建知识库（2026-11-19 已发生一次）。

### B2 方案

- 安装配置和生成只按**策略 ID**对应；修订号和摘要保留为“建立时的证据”，不再要求相等。
- 每次确认额度、处理、检索时，读取该策略的**当前修订**，并要求当前决策仍允许
  “引擎目的地 / 嵌入模型目的地 + 知识分级”。收紧策略（移除目的地或分级、停用）立即生效、拒绝执行；
  放宽或无关修改不再需要重建。
- 每次执行把当时使用的策略修订号记入执行记录，便于追溯。
- 其余精确校验（引擎、处理配置、嵌入模型、来源摘要、生成摘要、额度上限）不变。
- 涉及 `contracts/knowledge-execution.v1.md` 修订；不需要数据库迁移（实施时核实）。

### B 实施结果（2026-11-20）

`execution_authority.generation()` 按策略 id 比对出口；`_require()` 不再要求修订/sha 相同，改为按 id 取当前策略并要求当前决定仍允许两个目的地（缺失、停用、deny、目的地或分类被移除均 `knowledge_egress_changed`）；`require()` 返回实际修订，`service.start` 把它记入内容事件 `knowledge_execution.egress_checked`。预算报价/确认经 `authority.require`，同样生效。RC2 启动固定检查比对的是固定事实文件之间的一致性，不受策略修订影响，未改；`reference_resolution`（旧 RC2 内容准入）保持精确固定。测试见 `test_knowledge_execution_authority.py` 新增 3 组。

### A-1 实施进度（2026-11-21，未提交）

已完成：Blueprint `capability_queries` 与校验、就绪/可执行检查、`InvocationCommand` 来源（无迁移）、发布映射 `enterprise_query`、两阶段执行（`begin_enterprise*`/`complete_enterprise`）、会话工具 `query_*`（每轮 5 次、出口过滤、日志）、`CapabilityContext.enterprise_parameters`、候选测试两阶段。后端已加载。
未完成：配置界面与一键发布支持、实机端到端（L06 可用：已发布 Query「Query public.connector_records」与 localConnectorHealth，输入模式为空，不含调用者输入参数）。

### A-1 实施进度更新（2026-11-21，未提交）

后端两阶段执行、会话工具、配置界面（`ExternalQueryEditor`：业务详情“配置外部数据来源”）、发布映射与一键发布（`enterprise_query` 行）均已实现并加载。Blueprint 层只要求需求存在且（若已绑定）绑定到精确能力版本；未绑定的需求在就绪检查与可执行检查中拒绝，使“提案→确认→绑定”流程可行。
实机验证受阻（需决定）：测试业务 `7df3a7e3…`（schema 4）已绑定 `Query public.connector_records` 并冻结（版本 `5b322445…`）、部署就绪、候选 `308e1b64…` 已准备；候选测试在能力运行时准入处被拒：服务身份 `634ae01f…` 没有该业务版本对该企业能力（资源 `capability_resource_id`）的 `query` 授权策略（现有授权只授予 `99bf7c6b…` 的各版本）。设备报修工单 `99bf7c6b…` 当前为 schema 5，运行依赖校验器未接入插件运行时资源与资格，任何能力都无法发布（与本功能无关，既有限制）。

### A-1 实测记录（2026-11-21，未提交）

- 授权（用户决定“补授权并继续实测”）：经正常策略写入路径 `PUT /access/role-policies/business/e57d1fd4-…`（策略版本 151→152，原 18 条保持不变，另存前态 `role-policies-business-e57d1fd4-before.json`）新增策略 `a5b257d5-705b-4a34-82db-9a315a01e189`：`enterprise_capability / query / allow / explicit_resources`，资源 `e609a420-1c64-55bc-9e9e-44b84846ac1b`（`Query public.connector_records` v1），业务 `7df3a7e3-…`、版本 `5b322445-…`。
- 出口策略（用户决定“保留”）：为让测试业务 `7df3a7e3-…` 访问本地连接器目的地 `64a9ab82-…`，新增业务策略 `7df3a7e3-0000-4000-8000-00000000e601`（rev 1）、部署策略 `7df3a7e3-0000-4000-8000-00000000e602`（rev 1，部署 `f09940a6-…`），并把该业务既有策略 `e162d2c3-…` 升到 rev 2（增加该目的地）。
- 已知限制（既有缺陷，另行修复）：schema 5 的业务无法发布任何能力——`RuntimeDependencyValidator` 未接入插件目录与资格，插件运行时事实一律 MissingDependency；已发布能力的业务版本均为 schema 4。
- 清理：设备报修工单 `99bf7c6b-…` 草稿由 rev 40 经提案移除误加的外部查询声明、三个输出字段与 `capability_queries`（rev 41，流程修订加 1）；未能移除的只有需求 `e54cc67f-…` 及其绑定（访谈需求无删除操作），已无引用。备份见 `ext-backup-draft-rev40.json`。
- 阻塞（需设计决定）：候选测试路由 `POST /v1/business-capability-publications/candidates/{id}/tests` 在访问中间件的安全事务内执行，而第二阶段外部调用要求独立事务边界（`require_standalone_dispatch`），因此一键发布与界面中的 enterprise_query 测试无法在 HTTP 请求内完成；会话工具路径在 Worker 进程内不受影响。

### A-1 候选测试排队实施（2026-11-21，未提交）

候选测试改为排队：`POST …/candidates/{id}/tests`（`enterprise_query` 候选）返回 202 回执；`GET …/test-requests/{request_id}` 轮询；`InvocationCommand.publication_test {candidate_id, request_id}`；`PublicationQueryTestWorker` 接入 Worker 循环（`serve_agent.py`，备份 `.before-pubtest`，已更新 `prepared.json` 哈希）。实测：请求 `c93df3d7-…` → 调用 `925241d4-915f-4494-b43b-6d4222a05054`（origin `publication_test`）由 Worker 执行并记录通过 → 发布 `10942ab8-6dad-440d-a003-79cb41060c17`。
阻塞：智能体 `d0c73ca9` 冻结返回 `authoritative_dependencies_required`。原因：许多既有业务版本的字段固定了出口策略 `c218cfd7-…` 的第 9/10 版，而第 B 部分的实机验证把该策略升到第 11 版，运行依赖校验（`FrozenEgressCatalog` 要求精确修订）因此对这些版本的发布全部失败（32 个发布受影响；运行时 `resolve_available` 同样会失败）。需要决定：让业务字段对平台级出口策略也按 id 跟随当前修订（与第 B 部分一致，但会改变既有“字段引用必须指向当前修订”的设计），或重新冻结受影响的业务版本。

### 平台策略按 ID 跟随与 A-1 实测完成（2026-11-21，未提交）

- 用户决定“平台策略按 ID 跟随”：业务字段对平台级出域策略的引用按 ID 跟随当前修订（见上述契约修订）。起因：第 B 部分实机验证中我把平台策略 `c218cfd7-…` 从第 10 版升到第 11 版，字段固定第 9/10 版的既有业务版本（32 个发布）因此全部无法通过运行依赖校验，导致智能体冻结被拒。
- 实测：智能体 `d0c73ca9-…` 冻结为版本 `09cee5d3-2260-450f-9760-40373f908ffd`；对话“查一下本地连接器的测试记录”调用 `query_10`（参数 `{}`），账本调用 `23482d5a-efa4-4652-af4f-e65c7fb71fe7`（origin `agent_session`，verified，部署 `f09940a6-…`）；逐字段出口过滤把三个字段全部屏蔽（`withheld`：记录名称、记录标识、记录状态），因为该测试业务的业务级出域策略不允许向模型目的地发送；智能体如实说明内容被屏蔽。回归：同一冻结版本上的知识问题仍正确回答并注明出处。
- 修复：会话工具结果的 `invocation_id` 列受数据库守卫限制（只能引用 `platform_agent.invocations`），能力账本调用 ID 改放在结果 JSON 内。

- 候选测试 Worker 补充（2026-11-21）：记录步骤的三种提前退出（`test_authority_lost`、`business_changed`、`version_not_frozen`）现在写入终态 `failed` 的 `PublicationTest`（id 与 execution_ref 均为调用 ID，证据为空结果；`PublicationTest.failure_code` 为可选字段，仅存于载荷，无需数据库迁移），不会被反复选取；回执的 `error_code` 取自该字段。数据库守卫要求失败测试也有匹配的执行证据行，已满足。


### A-2 实施设计（2026-11-23 定稿，用户指示“开始吧”）

在 A5 已批准方向内的实施决定：

1. **Blueprint**：`runtime_definition.capability_actions`（可选，schema ≥ 3，≤ 100 项）。每项
   `CapabilityActionBinding`：`declaration_id`、精确 `capability` 与 `contract`、`service_identity_id`、
   `input_mapping`（来源同外部查询：声明的输入字段或调用者身份）。约束：声明 `kind=Action`；合约
   `kind=Action`、`side_effect=external_write`、`intent=sync`、`environment=TEST`、`idempotency≠none`、
   `verification.query` 必须存在；绑定的能力必须是该声明的精确能力需求。第一版**不映射写入结果**
   （声明的输出字段被忽略），用户只看到执行状态。
2. **发布映射** `operation="enterprise_action"`。候选测试与外部查询相同：HTTP 只排队（202 回执、轮询），
   Worker 在事务外执行。**测试会对 TEST 环境的外部系统真实写入一次**（与企业能力测试相同）。
   `result_unknown` 时自动核对一次；核对为成功才记为通过，否则记失败（`enterprise_action_result_unknown`
   / `enterprise_action_rejected`）。测试证据存于新表（迁移 0101），不复用查询证据或流程命令证据。
3. **对话**：`offer_*` 工具参数为 `{fields}`（声明的、来自业务字段的输入）；只生成待确认操作，
   沿用现有提议/确认/网关转发链路；提议目标新增 `enterprise_action`，仅支持 DSH 会话来源。
   确认后的执行在事务内只登记能力调用（来源 `conversation_action`：会话、提议、确认 ID；
   幂等键 `conversation-action:<确认ID>`）与执行关联（新表，迁移 0101），由 Worker 在事务外调用。
4. **结果**：回执沿用 `platform-agent-invocation/1`，`result.kind="enterprise_action"`，状态映射为现有五种：
   queued→pending、dispatching→dispatching、verified→succeeded、failed/rejected→failed、
   result_unknown/awaiting_event→outcome_unknown（界面“结果待核实”）。
5. **自动核对一次**：Worker 对 `result_unknown` 用合约核实查询核对一次（尝试 ID 由调用 ID 确定，
   不会重复）。这是平台动作，不要求用户持有 `capability_invocation/reconcile`；仍要求两条命令当前都能
   准入（服务身份对核实查询的 `enterprise_capability/query` 授权、出口、发布合约一致）。
   仍不确定就保持待核实，不重试、不补偿；人工核对沿用现有能力操作。
6. **权限**：使用者对该已发布业务能力有 `action` 权限；服务身份对企业能力有 `action` 权限（`require_execution`）。
7. 旧的单轮路由路径和智能体运行时动作测试不支持 `enterprise_action`（明确拒绝，不静默通过）。
8. **实测授权（用户 2026-11-23 决定“同意，补授权并实测”）**：在测试业务“虚构设备借用审批”上加 Action 声明并绑定
   “本地幂等设备登记”（核实查询“本地写入结果核对”），产生的新业务版本需要：服务身份对写入能力的
   `enterprise_capability/action` 授权、对核实查询的 `enterprise_capability/query` 授权、按新版本重建外部查询授权、
   为新部署建同内容的部署级出口策略；发布前测试与对话实测各向本地测试表真实写入一次。经正常策略写入接口执行。

### A-2 实施记录（2026-11-23，未提交，待评审）

- 后端：`CapabilityActionBinding`/`capability_actions`；`conversation_action` 来源；`CapabilityRuntime.verify_once`；`enterprise_action` 发布映射与排队测试（`publication_action_tests.py`）；会话 `offer_*` 企业形态；确认后执行与 `EnterpriseActionWorker`（`enterprise_actions.py`）；迁移 0101（含 `execution_evidence.enterprise_action_id`）。
- 设计偏差/需评审：(1) Worker 调度的 `context_guard` 检查确认的当前权限与会话 active，但不要求会话修订号仍等于提议时的修订号（用户确认后继续对话不应使已确认的写入被拒绝）；确认当下的 `execute` 仍按严格修订检查。(2) `Action` 声明的授权要求必须带 `workflow_operation`（冻结模型），外部写入声明编辑器使用中性值 `start`；发布映射对 `enterprise_action` 不比较该值。(3) 平台常驻 Worker 的接线在 `.local/…/serve_agent.py`（本次不得修改），需另行加入 `PublicationActionTestWorker` 与 `EnterpriseActionWorker`；`main.py` 仅附加能力运行时。

9. **补业务能力权限（用户 2026-11-23 决定“同意补这一条”）**：新业务版本 `d658bbd3-…` 上的 Action 声明使用 V4 授权要求，
   需要该版本的 `business_capability/action` 角色策略；按已有版本做法为业务角色 `13144cb4-…` 补一条（allow、范围 all），
   经正常策略写入接口执行并保存前态。
10. **出口策略放宽（用户 2026-11-23 决定“A 放宽到内部”）**：测试业务的业务级出口策略 `e162d2c3-…` 由第 2 版升到第 3 版，
    只增加 `Internal` 分级（新输入字段“设备说明”为 Internal），目的地与效果不变；发给模型的规则不变。
11. **更正与决定（2026-11-23）**：第 10 项中“发给模型的规则不变”的说法有误——`e162d2c3` 同时覆盖模型目的地 `43daed2e-…`
    与本地连接器 `64a9ab82-…`，一条策略只有一组分级，放宽后该测试业务的 Internal 字段也可发给模型（外部查询结果不再屏蔽）。
    已向用户说明，用户决定“允许所有字段发给模型”。该业务全部字段均为 Internal，现状（rev 3：Public、Internal）已满足，未再改动。
    当前策略结构无法按目的地区分分级，记为限制。

### A-2 实测结果（2026-11-23）

- 授权与策略：服务身份写入授权 `19cf594d-…`、核实查询授权 `7ddc0bf8-…`、外部查询授权（新版本）`48a6cd26-…`（角色 `e57d1fd4-…` 策略版本 152→153）；
  业务能力 action 授权 `c0e135b4-…`（角色 `13144cb4-…` 153→154）；部署出口策略 `7df3a7e3-…-00000000e603` rev 1；`e162d2c3-…` rev 2→3。前态均已保存。
- 业务版本 `d658bbd3-85fa-4269-b870-3e055946e7ec`，部署 `95598206-e014-46be-be49-f4b75249a00f`；候选 `7db09039-…` 测试调用 `1cf2636e-…`
  首次结果待核实，自动核对（证明 `4097c180-…`）后 verified，测试通过；发布 `4c4a0b1d-3666-46cc-9dde-03bf379fa9ea`；智能体版本 `013c5dab-f98c-441f-b4ea-8792c23d0c8d`。
- 对话写入：提议 `7450fd0d-…` → 确认 `8f71b863-…` → 能力调用 `2bef6680-…`（origin conversation_action，verified，核对证明 `a5518931-…`）
  → 关联 `a9666a6c-…`；本地测试表 `connector_effects` 中 `request_key=2bef6680-…`、title“投影仪 A-01”、状态 created。卡片显示“已完成”。
- 实测中修复：核实证明被误当作候选测试/待调度写入（排除 `verify.*` 幂等键）；提议字段改由声明的数据字段生成；
  提议表 CHECK 与来源守卫增加 enterprise_action（迁移 0102）。
- 回归：同一智能体知识问答带出处；外部查询返回 1 条记录（因第 11 项不再屏蔽）。
- 未验证：候选测试页面实时显示“通过”（首次因上述缺陷一直轮询，未重复写入，发布经 API 完成）；失败尝试的模型费用未统计。
