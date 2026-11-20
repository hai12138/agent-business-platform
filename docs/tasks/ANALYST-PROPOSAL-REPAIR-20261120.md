# Analyst 提案校验失败自动修复 + modeling-guidance /6（2026-11-20）

## 背景与批准

2026-11-20 业务创建向导中，DeepSeek 分析助手生成的提案被平台校验拒绝
（`invalid_proposal` / `duplicate UI field`：模型的 `ui_fields` 重复引用同一个
field id），用户必须手动回复"按以上问题修正后重新生成"才能继续。

用户批准两项改动（A+B）：

- A：在生成规则中明写 ui_fields 的字段唯一性；
- B：校验失败后自动带错误清单修复一轮，失败两次才提示人工。

## 改动

### A — `analyst-modeling-guidance/6`

- `apps/api/agent_platform_api/analyst/guidance.py`：版本 `/5` → `/6`，规则末尾
  追加一条 `Each field id appears at most once across ui_fields.`（追加在末尾，
  不改动既有规则顺序，/1–/5 历史上下文的重构切片与哈希不变）。
- `apps/api/agent_platform_api/analyst/domain.py`：`ModelingGuidance.version`
  字面量枚举加入 `/6`。
- `contracts/business-analyst-core.v2.md`：按既有版本记录格式补 /6 批准段落
  及自动修复行为说明。

### B — 一次自动修复轮

`apps/api/agent_platform_api/provider_execution/configured_model.py`
`run_analyst`：

- worker 完成后，`_analyst_repair` 检查落地 Turn：仅当状态为 `failed` 且
  `failure.code` 属于平台校验类失败（即 `invalid_proposal` 或 ModelingError
  产生的代码）时，创建一个新的修复轮。
- 修复轮通过 `AnalystService.send` 产生正常 AnalystTurn，请求文本为
  "按以上问题修正后重新生成"（与前端提示的人工回复完全一致），以会话属主
  身份落库，进入正常的消息历史——模型下一轮能看到上一轮完整错误清单。
- 修复轮拥有自己的 trusted admission、计量 claim 与回执，由
  `_analyst_candidate` 独立签发，与人工发送同一条审计链路。
- 边界：
  - 每个用户轮至多一次自动修复（修复轮的幂等键 `analyst-repair:<turn_id>`，
    且跳过 `analyst-repair:` 前缀的轮，杜绝链式重试）；
  - `analyst_output_truncated` 与 `analyst_output_*`（内容拒绝）不触发修复；
    非校验类异常（权限、存储、版本冲突、未知错误）照旧抛出，不触发修复；
  - 修复轮创建失败时静默回落，不掩盖原始失败。

## 测试

更新（行为变化，非放宽断言）：

- `tests/test_analyst_continuation.py`：两处失败断言改为"触发恰好一轮自动修复、
  修复轮同样失败、消息链为 用户→助手(失败)→用户(修复)→助手(失败) 共 4 条、
  计费 claim 数随修复轮递增"；
- `tests/test_analyst_autonomy.py`：版本断言 /5→/6，规则数 22→23，尾部索引
  断言顺延，未知版本测试改用 `/7`；
- `tests/test_analyst_guidance_compatibility.py`：版本断言 /5→/6，受支持版本
  参数化加入 `6`，未知版本参数化改用 `/7`，`retained_rules` 增加 /5 分支
  （返回去掉末条的全部规则）；
- `tests/test_analyst_question_postgres.py`、`tests/test_dsh_prompt_schema_integration.py`：
  版本断言 /5→/6。

验证（本机）：受影响文件 120 项测试通过；ruff 干净；mypy 改动文件无错误
（另有 11 个无关历史错误）；`tools/validate_baseline.py` PASS。

## 提交与部署

- 提交 `c067bed`（分支 `codex/backend-closure-20261015`，工作目录
  `/Users/dongzhihai/project/agent-business-platform`）。
- 三个源文件已同步到运行副本
  `.local/agent-intent-20261015/api-release-ad176c16ebb4-wom/candidate`，
  API/Worker 经 `start-platform.sh` 重启，`/health` 200。

## 限制

- 未用真实 DeepSeek 复现端到端（需真实校验失败触发）；机制以内存测试中的
  合成失败验证。
- 环境依赖的 `test_analyst_question_postgres.py`（owned_postgres 清洁环境）
  与 `test_dsh_prompt_schema_integration.py`（DSH 宿主驱动）未在本机运行，
  与本次改动无关。

---

# 参数化任务动作：一键发布契约失败修复（2026-11-20，同一批准）

## 背景与批准

同日"一键发布全部能力"中，`办理「接单」-转交`、`办理「处理」-转交` 等转交类
能力反复失败（HTTP 422 通用文案"提交字段不符合既有契约"），重试无效，且流程
蓝图里没有转交节点。用户确认转交无独立节点属正确建模后，要求按平台缺陷根治
（构建校验 + 就绪解析 + 测试构造 + 诊断透传），一次性完成。

## 根因（三层缺陷）

1. **提交契约：**`TaskActionRequest`（runtime/tasks.py）对
   transfer/delegate/add_participant 强制要求 `target_user_id` 非空，否则
   pydantic `action_target_mismatch` → FastAPI 裸 422（无 reasonCode）。测试
   驱动固定提交 `target_user_id: null`。
2. **必填字段语义：**`phase_required_ids`（runtime/fields.py）对
   transfer/delegate/add_participant/withdraw/cancel/release 返回 `None` →
   要求提交**全部**必填业务字段。生命周期动作本无业务字段语义，真实用户转交
   同样必挂——迁移期潜伏缺陷，一键发布测试首次暴露。
3. **无执行路径：**`runPublishAll` 只在主实例上执行 claim/前进动作、驳回有
   专属实例；return/withdraw/cancel/transfer/delegate/add_participant 从未被
   执行（等待匹配的动作永远不会发生）。

## 改动

### 运行时（后端）

- `runtime/fields.py`：新增 `LIFECYCLE_ONLY`（claim/release/transfer/delegate/
  add_participant/withdraw/cancel）→ 必填集 `frozenset()`；随附字段仍做类型
  校验。`phase_required_ids` 不再对已知动作返回 `None`。
- `agent/capability_actions.py`：`enqueue_test` 中
  `TaskActionRequest.model_validate` 的 `ValueError` 转为
  `RuntimeValidationError(code)`（`action_target_mismatch`/`reason_required`/
  `invalid_comment_encoding`/`invalid_action_request`）→ 带 reasonCode 的
  422，前端可逐条展示。

### 蓝图校验（构建层）

- `business/domain.py`：transfer/delegate/add_participant 必须声明
  `target_scope`（与 executable 检查同义，将部署期失败提前为提案校验失败，
  可被自动修复轮覆盖）。
- `analyst/guidance.py`：`analyst-modeling-guidance/7`，规则末尾追加该约束；
  `analyst/domain.py` 版本枚举加 `/7`；`contracts/business-analyst-core.v2.md`
  补 /7 记录。

### 前端

- `data/test-runtime-driver.ts`：TaskOption 透出服务端
  `eligible_target_ids`；`taskBody` 支持 `targetUserId`。
- `data/publish-all.ts`：`SIDE_ACTIONS`（reject/return/withdraw/cancel/
  transfer/delegate/add_participant）统一走独立测试实例；目标类动作取
  `eligible_target_ids[0]`（服务端已排除本人，自我转交本被禁止）；目标不可
  解析时如实报"目标范围内没有合格的接收人"而非契约失败。
- `data/contracts.ts`+`http.ts`：`runtimeReasonCodes` 补新码；`denialReason`
  同时读取响应 `detail`（runtime 422 的具体码在 detail 而非 code）。
- `data/business-test-publication.ts`：9 条新失败码的中文文案。
- `features/PublishAllCapabilities.tsx`：taskTest 透传目标；汇总文案
  "驳回流程"改为"独立实例"。

## 测试

- `tests/test_phase_required_fields.py`：旧的"transfer→None"断言改写为
  参数化断言生命周期动作返回 `frozenset()`。
- `apps/web/src/data/publish-all.test.ts`：fakeServer 支持 extraActions；新增
  两条用例（转交经独立实例带目标发布成功；目标不可解析报可读原因）。
- `features/PublishAllCapabilities.test.tsx`：新增目标透传用例；汇总文案断言
  同步。
- 分析师版本断言 /6→/7，规则数 23→24，未知版本改 `/8`，retained 加 /6 分支。

验证（本机）：前端 42+114 项相关测试通过；tsc、eslint 干净；ruff 干净；
后端 fields/analyst/domain 相关测试全部通过（trigger/input-safety 的 postgres
依赖用例为既有环境限制，stash 后同样失败）；`tools/validate_baseline.py` PASS。

## 限制

- 副作用动作测试会留下测试实例（与驳回一致），沿用既有"遗留测试实例"清理工具。
- 目标范围内仅有本人时如实报"不可测"（服务端禁止自我转交），不静默跳过。
- `return/withdraw/cancel` 的执行路径按动作语义通用处理，本机未对每个动作
  单独实测端到端。
