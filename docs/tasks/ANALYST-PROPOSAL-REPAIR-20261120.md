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
