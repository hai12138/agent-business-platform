# DEMO-3 — 智能体中文化拆卡记录

状态：拆卡规划完成，实施待各子卡依次开工与合入。依据：
[自动执行规则 §3](RELEASE-V1-AUTOPILOT.md#3-卡的写法)、
[演示准备 §3](DEMO-PREP-20261020.md#3-任务卡)、[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

## 为什么拆卡

DEMO-2D 已以 `merge: DEMO-2D (gate PASS)` 合入；盘点基点为 `b67515e`。
本轮核对了 19 个存在待译显示文字的生产文件候选，另有 4 个确定受影响的现有测试和
7 个浏览器脚本，加一份任务记录已达到 31 文件，超过中文化单卡上限，
显示映射与原值保留回归还需要路径余量，因此先拆卡。不能通过省略关联检查或放宽断言凑入一张卡。

四个确定受影响测试是 `agent-workspace.test.ts`、`assembly.test.ts`、
`RealAgentDetail.test.tsx`、`AgentLifecycle.flow.test.tsx`；七个脚本见各子卡，去重后为
`frontend-qa.cjs`、`frontend-f9-user-history.cjs`、`frontend-f9-antidrift.mjs`、
`frontend-s5-remediation-fixture-browser.cjs`、
`frontend-test-lifecycle-browser.cjs`、`frontend-mixed-conversation-browser.cjs`、`frontend-s5-cp3-browser.cjs`。
其他数据测试多数断言协议原值或错误类别，属于复跑/增强候选，不声称必须修改。

本轮 DEMO-3 仅改任务文档，不修改产品、测试或依赖。原 `Agent*`、`RealAgent*` 及对应
数据层显示文字的范围保留，分为三张自动卡，均排在 DEMO-4 之前。
`merge: DEMO-3` 只表示拆卡合入；3A、3B、3C 各自合入后才表示智能体中文化实施完成。
不创建提前完成标记，不因规划卡合入跳过子卡。

## 顺序与规模

| 子卡 | 内容 | 生产候选 | 关联测试 | 浏览器脚本 | 预计最多文件数 |
| --- | --- | --- | --- | --- | --- |
| DEMO-3A | 预览中心、装配与模型策略 | 8 | 2 | 3 | 16 |
| DEMO-3B | 真实中心、装配与详情 | 6 | 4 | 3 | 16 |
| DEMO-3C | 测试可用性与智能体专属待办 | 5 | 4 | 4 | 16 |

预计数包含候选路径、每卡一份任务记录及两个必要的显示映射/回归文件余量。
跨卡共享测试或脚本在各卡预算中均计入。执行时沿调用链重新核对，只有确实受影响的断言
才修改，其余仅复跑；新增 helper 或测试也必须先列入该卡 plan/allowed。
这些表是候选范围，不是冻结修改清单。若预计仍超过 30 文件，先进一步拆卡；
allowed 冻结后发现缺漏按原规则停止，不临时扩大。

## DEMO-3A 预览中心、装配与模型策略

处理预览智能体列表、创建/概览/装配/知识/版本外层文字、AgentTabs，以及智能体模型策略的
槽位名称、运行限制、继承/部署覆盖说明与错误。保留装配只使用已发布业务能力的门禁。
三个 fixture 文件处理智能体示例名称；fixtures.ts 另处理模型策略页直接显示的
内置 deploy1/2 名称，并同步 deploy1 记录的智能体版本描述；原环境、ID、版本和快照保持。service.ts 只译 `record.module === 'agents'`
发布分支的固定提示，其他模块留后续所属卡。

生产候选（仓库根目录相对路径）：

```text
apps/web/src/features/AgentWorkspace.tsx
apps/web/src/features/AgentModelWorkspace.tsx
apps/web/src/features/BusinessAgentShared.tsx
apps/web/src/data/agent-workspace.ts
apps/web/src/data/service.ts
apps/web/src/data/fixtures.ts
apps/web/src/data/business-agent-fixtures.ts
apps/web/src/data/shared-fixtures.ts
```

关联测试：`apps/web/src/data/agent-workspace.test.ts`、`apps/web/src/data/assembly.test.ts`。
精确同步 `Agent ... / Revision ...` 来源说明和 `Business Capability` 拒绝提示；原依赖、
快照、版本与模型边界断言保留。为实际显示映射补充必要回归，不能只验证词典自身。

浏览器：`tools/frontend-f9-antidrift.mjs` 仅同步装配能力来源及只读契约弹窗文字断言；
`tools/frontend-qa.cjs` 仅同步当前“发布 Agent Version”按钮；
`tools/frontend-f9-user-history.cjs` 仅同步共享智能体示例名称带来的标题变化，不改用户端流程。
`frontend-qa.cjs` 的历史 `Agent Version` tab 等无当前对应控件的流程保持并列为旧脚本限制，
不顺带修复，也不能仅换词后声称浏览器通过。

`AgentModelWorkspace` 的 slots 第一列是字段键、第三列是 `Chat/Reasoning/Vision/Rerank`
用途校验原值，只译显示列。limits 的键、`dataLocation/cloudFallback` option value、
快照结构和模型引用保持。部署环境、能力类型、策略键若直接可见，在末端映射，不能翻译
存储或发送值。`BusinessAgentShared` 只处理 AgentTabs，保持其 key、suffix、路由与动作。

## DEMO-3B 真实中心、装配与详情

处理真实智能体目录、创建、装配、详情/版本/知识说明及交互引用编辑；数据层只改固定错误说明。
已冻结、测试通过、启用与生产发布保持不同含义；固定引用显示与任意用户指令内容保持原值。

生产候选：

```text
apps/web/src/features/RealAgents.tsx
apps/web/src/features/RealAgentBuilder.tsx
apps/web/src/features/RealAgentDetail.tsx
apps/web/src/features/AgentConfigurationEditor.tsx
apps/web/src/data/agent-assembly.ts
apps/web/src/data/real-agent-detail.ts
```

关联测试：`apps/web/src/features/RealAgentDetail.test.tsx`、
`apps/web/src/features/AgentLifecycle.flow.test.tsx`（仅配置编辑段）、
`apps/web/src/data/agent-assembly.test.ts`、`apps/web/src/data/real-agent-detail.test.ts`。
后两项现有协议/类别断言主要复跑；如增强验证，仍保护原载荷、冻结内容和拒绝分支。

浏览器：`tools/frontend-s5-remediation-fixture-browser.cjs`、
`tools/frontend-test-lifecycle-browser.cjs`、`tools/frontend-mixed-conversation-browser.cjs`，
仅同步中心/创建/装配/交互编辑段；智能体测试、入口与启停文字留 3C。

创建未知结果不得重发，编辑冲突仍须读取后明确采用；取消不能保存。精确 publication ID、
修订、身份 generation、权限动作标识（如 `agent_definition/read`）及 HTTP 类别保持。
`latest/current/*` 等原协议禁止值保留为示例并配中文解释，不修改引用校验。
渠道 `web/h5`、配置字段、JSON 和比较输入保持原值，只在标签处翻译。

## DEMO-3C 测试可用性与智能体专属待办

处理智能体测试表单、入口策略、回执和启停说明，及 RealAgentMyWork 的智能体来源选择与错误。
原始错误码必须配中文说明并保留原码；未知码采用通用中文说明，不能删码或改类别。
测试证据和恢复 envelope、访问策略以及智能体/版本/用户切换的守卫不变。

生产候选：

```text
apps/web/src/features/RealAgentRuntimeTest.tsx
apps/web/src/features/RealAgentMyWork.tsx
apps/web/src/data/agent-runtime-test.ts
apps/web/src/data/agent-test-pending.ts
apps/web/src/data/agent-my-work.ts
```

关联测试：`apps/web/src/features/AgentLifecycle.flow.test.tsx`（入口、测试、启停、恢复段）、
`apps/web/src/data/agent-runtime-test.test.ts`、`apps/web/src/data/agent-test-pending.test.ts`、
`apps/web/src/data/agent-my-work.test.ts`。只同步显示期望；请求次数、恢复键和无写入断言保留。

浏览器：`tools/frontend-s5-remediation-fixture-browser.cjs`、
`tools/frontend-test-lifecycle-browser.cjs`、`tools/frontend-mixed-conversation-browser.cjs` 的智能体测试/启停段，
以及 `tools/frontend-s5-cp3-browser.cjs` 的智能体版本选择和来源错误段。

`TEST`、`selected_query`、`users/business_roles`、`web/h5`、
`test_adapter/real_provider`、测试状态和 storage key 都是原值。JSON 展示（如入口 access）
保持原结构，类型标签可在最终显示映射；不改 JSON.stringify、摘要、归一化或比较。
同 key 恢复、unknown 禁重发、输入保留、证据与精确配置匹配、权限重查都继续成立。

RealAgentMyWork 虽由用户端消费，仍按原 RealAgent* 范围归 3C，只改智能体专属文字。
`RealUserRuntime`、共享工作事项和 Conversation/H5 页面属于 DEMO-5；cp3 脚本中的
“本 Agent · My Work”等来自那些组件的文字也留 DEMO-5。不得复制待办数据或改变来源筛选。

## 共同边界与验证

- P0 > P1 > P2 > P3 > P4 > P5；领域来源为 [CONTEXT](../../CONTEXT.md) 与
  [Domain Model](../baseline/DOMAIN_MODEL.md)，结构与动作遵守 [UI Baseline](../baseline/UI_BASELINE.md)、
  [Frozen UI Rules](../baseline/FROZEN_UI_RULES.md) 及 [实现映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md)
  30–32 与 S5 叠加记录；历史审计不能充当本次视觉验收。
- `Agents.tsx` 只是重导出，不因文件名匹配强行修改。AgentModelWorkspace 归 3A；
  通用模型治理/注册组件留 DEMO-4。三个共享 fixture 仅处理上述智能体及部署的显示名称/描述，原记录 ID、版本、
  字段编码、来源标识及其他领域记录保持。新增合成样例标“（虚构）”。
- 只改用户可见文字/显示映射；未知值原样返回，任意用户文本、品牌/产品名、BPMN、API、ID、
  版本与原错误码按术语表保留。不能把任意测试输入中的 Agent 字样当作固定界面文案替换。
- 权限、领域逻辑、公共契约、序列化/解析、路由、CSS、测试 ID、依赖、Keycloak、Figma、
  布局、入口、动作和验收标准不变。智能体不能改写业务规则或将冻结视为发布资格。
- 每卡重新核对最新 release/v1、保护状态和实际路径，再冻结 plan/allowed。共享脚本跨卡只改
  本卡受影响段，保留断言数量和匹配强度；不省略真实操作调用或改成宽松文本搜索。
- 实施卡须运行 eslint、tsc、全套 Vitest、Vite build；改动脚本做语法检查，按能力如实报告
  实际浏览器和视觉验证。显示回归应证明原枚举提交、状态/错误码、引用、请求和差异判断不变。
- 正确 PYTHONPATH 下比较 ruff/mypy 存量并运行 baseline validator；全量 pytest 交给 Human
  普通终端 gate。不启动/重启服务，不读取凭据、不替 Human 登录、不发真实模型调用。
- 清单扩张、冲突、连续两次闸门失败及提交交接后停止，继续遵守 AUTOPILOT 和执行协议。
  本规划未完成任何产品中文化实施、浏览器检查、真实集成或人工视觉验收。

## 本轮规划验证与交接

TASK：DEMO-3；STATUS：PASS_WITH_LIMITATIONS；分支：`codex/demo-agent-zh-split-20261017`。
仅本拆卡记录、AUTOPILOT 队列和 DEMO-PREP 范围指针三份任务文档改动。
候选路径存在、19 个生产路径无重漏、三卡预算各为 16、链接目标与队列顺序核对通过；
`python3 tools/validate_baseline.py` 和差异空白检查通过。正确 PYTHONPATH 下确认当前工作区导入；
ruff 既有 9 条、mypy 既有 53 条的完整输出前后逐字一致。

无来源冲突或保护路径重叠。仅文档改动，未运行 Web 构建/测试、浏览器或真实集成；
全量 pytest 依执行沙箱限制交由 Human 普通终端闸门。提交与私有证据见本卡交接。
NEXT READY：Human 检查并合入 DEMO-3 规划；后续“开工”才开始 DEMO-3A。
