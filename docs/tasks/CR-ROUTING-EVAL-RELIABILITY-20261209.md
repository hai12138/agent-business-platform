# CR-ROUTING-EVAL-RELIABILITY：自动测试（路由评估）与一键修复的可靠性（已批准 2026-12-09）

## 1. 问题（运行环境证据）
智能体“测试业务”修订 14（cdde5bc5），同一版本连续三轮自动测试：89%（失败 6、9）→ 68%（失败 0、1、2、5、6、9）→ 一键修复后 63%（失败 6、7、9、12、13、15、16）。
- 结果波动：同一配置下，第 2 轮失败的 0、1、2、5 在第 1、3 轮通过；第 3 轮失败的 7、12、13、15、16（话术未改）在前两轮通过。
- 平台转发给模型的智能体请求只允许 model / messages / stream / stream_options / thinking / max_tokens / tools（`provider_execution/dsh_session.py` `_KEYS`），
  不带温度，即用模型服务默认值（DeepSeek 默认 1.0）；思考模式关闭，温度设置有效。
- 判定只看第一个工具调用（`routing_evaluation_worker._session_outcome` + `routing_verdict` / `follow_up_verdict`）：办理类用例里智能体先调用“查询进度”找待办即判失败，且不再追问。
- 一键修复：诊断只依据一轮失败，6 条全部判为话术问题；其中 4 条只是偶发失败；改写编造了测试数据里不存在的人名（“张三”）和指向旧单据的具体时间，修复后仍失败；修复后只重跑一轮整体比较。

## 2. 决定（用户批准五条全部实施）
1. **测试用低温度**：测试对话（智能体测试、多轮对话测试、路由评估，即 `candidate_test` 模式的对话）的模型请求由平台加上 `temperature: 0`；正式运行对话不变（是否降低以后再定）。
2. **判定允许“先查再办”**：预期为办理 / 发起类能力时，业务查询类能力调用视为前置步骤：跳过它们，以第一个非查询能力调用判定；本轮只有查询调用时按“未选中”处理，继续追问流程。
   预期为查询能力、问数模型和反例的判定不变。
3. **修复前先复测**：一键修复先把失败用例各复测 2 次（新的复测运行，不计入发布门槛）；三次都失败的为“稳定失败”，只诊断这些；
   其余标为“结果不稳定”，不诊断、不改写，并在页面说明。
4. **改写不得编造数据**：诊断提示词新增规则（见第 3 节）；诊断仍不发送测试数据的字段值（出域最小化不变）。
5. **修复后只比较目标用例**：修复后的全量重跑照常（发布门槛需要），结果页单独给出“修复目标用例：修复前 → 修复后”的对比，其余用例的变化单列为“结果波动”。

## 3. 诊断提示词新增文字（PROMPT_SCHEMA 升为 `routing-failure-diagnosis-prompt/2`）
- 在 “Cases in platform_flow_cases are already classified as flow by the platform.” 之后加入：
  “Every case in cases_to_classify failed again on each platform retest, so it is a stable failure, not chance.”
- 在 “never weaken a case just to make it pass.” 之后加入：
  “A rewritten utterance must not add people, record names, identifiers, dates, numbers or field values that are not in the input; when the user means their own open task, say so generically (for example 我当前这条待办) instead of naming a record.”
- 外发字段不变。

## 4. 验证
- 单元：判定（查询后办理通过、只有查询时继续追问、预期查询 / 问数 / 反例不变）、温度只加在测试对话、复测分类（稳定 / 不稳定）、复测运行不计入门槛、提示词文本。
- 运行环境：修订 14 重跑自动测试；一键修复走一遍复测 → 诊断 → 重跑，页面显示目标用例对比。
