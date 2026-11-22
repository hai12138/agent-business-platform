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
