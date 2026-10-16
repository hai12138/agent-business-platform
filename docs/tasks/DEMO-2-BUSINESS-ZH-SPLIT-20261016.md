# DEMO-2 — 业务中文化拆卡记录

状态：拆卡规划完成，实施待各子卡依次开工与合入。依据：
[自动执行规则 §3](RELEASE-V1-AUTOPILOT.md#3-卡的写法)、
[演示准备 §3](DEMO-PREP-20261020.md#3-任务卡)、[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

## 为什么拆卡

DEMO-1 已以 `merge: DEMO-1 (gate PASS)` 合入；本次盘点基点为 `4b7f507`。
业务范围有 26 个生产文件候选，还需要同步单测和浏览器断言，预计超过中文化卡的 30 文件上限。
例如 BusinessInterview.test.tsx、RealBusinessPublication.test.tsx、business-test-publication.test.ts、
frontend-f9-navigation.cjs、frontend-test-lifecycle-browser.cjs 已使总范围超过 30；任务记录还要计入。
本轮 DEMO-2 仅更新任务文档，不修改产品、测试或依赖。

原 DEMO-2 目标与范围保留，分成以下四张自动卡，全部排在 DEMO-3 之前。
`merge: DEMO-2` 只表示拆卡已合入；四张子卡分别有合入标记后才表示业务中文化实施完成。
不创建提前完成标记，不因规划卡合入跳过子卡。

## 执行顺序与规模

| 子卡 | 内容 | 产品候选 | 关联测试 | 浏览器脚本 | 预计最多文件数 |
| --- | --- | --- | --- | --- | --- |
| DEMO-2A | 列表与分析对话 | 5 | 5 | 7 | 20 |
| DEMO-2B | 设计器、图形与版本组件 | 9 | 4 | 5 | 21 |
| DEMO-2C | 能力详情与测试发布 | 6 | 4 | 3 | 16 |
| DEMO-2D | 业务数据投影与错误说明 | 7 | 8 | 3 | 21 |

预计数包含全部候选路径、每卡一份任务记录和最多两个必要的显示映射测试文件余量。
每卡开始时仍需沿依赖核查，再写自己的 plan / allowed。这些候选表不是冻结的修改清单：
只有确实受文字变更影响的断言才修改，其余测试仅复跑。预计仍超过 30 时先进一步拆卡；
allowed 写定后再发现缺漏则按原规则停止。禁止为凑数省略关联检查。

## DEMO-2A 列表与分析对话

统一列表及分析对话中的智能体、角色、企业能力、当前草稿和修订等措辞；
已有“业务分析师”也统一为“业务分析助手”。分析失败提示配中文说明并保留原码。
HTTP 状态数字与拒绝分支保持，显示说明的精确错误期望同批同步。
发送、继续、未知结果、读取、显式确认及模型调用行为不变。

生产候选（仓库根目录相对路径）：

```text
apps/web/src/features/BusinessWorkspace.tsx
apps/web/src/features/BusinessAnalystResume.tsx
apps/web/src/features/AnalystProposalReview.tsx
apps/web/src/features/useAnalystInterview.ts
apps/web/src/data/analyst-mock.ts
```

关联测试（受影响则同步期望，否则仅复跑）：

`apps/web/src/features/BusinessInterview.test.tsx`、`apps/web/src/features/BusinessAnalystResume.test.tsx`、`apps/web/src/features/AnalystProposalReview.test.tsx`、`apps/web/src/features/useAnalystInterview.test.ts`、`apps/web/src/data/analyst-mock.test.ts`。

浏览器脚本（仅同步本卡影响的段落）：

`tools/frontend-f9-business-filters.cjs`、`tools/frontend-f9-business-conformance.cjs`、`tools/frontend-f9-navigation.cjs`、`tools/frontend-f9-antidrift.mjs`、`tools/frontend-analyst-core.cjs`、`tools/frontend-analyst-read-feedback.cjs`、`tools/frontend-s6-business-dialogue-browser.cjs`。

## DEMO-2B 设计器、图形与版本组件

BusinessDetailWorkspace 的所有自有显示文字归本卡，包括能力页外层说明。
BusinessAgentShared 只处理 BusinessTabs、BlueprintProjection、ReadinessPanel 等业务块；AgentTabs 留 DEMO-3。
graph fixtures 只译标签；business-agent-fixtures 只改 procurement 节点 name/precondition 和
business-ready-validation 等业务图形/示例显示，能力记录留 DEMO-2C。
BpmnEditor 手写控件基本已中文；开工前核实已安装 bpmn-js 的 translate 注入和内建工具提示，
仅通过现有扩展点做显示翻译，不改依赖包、版本、流程内容或新增动作。
版本比较内部 section、筛选与 rowKey 原值保留，仅在 render 译名。

生产候选（仓库根目录相对路径）：

```text
apps/web/src/features/BusinessDetailWorkspace.tsx
apps/web/src/features/BusinessAgentShared.tsx
apps/web/src/features/BusinessResourceGap.tsx
apps/web/src/features/BusinessModelingEvidence.tsx
apps/web/src/features/BusinessVersionComparison.tsx
apps/web/src/features/BusinessDependencyEvidence.tsx
apps/web/src/features/BpmnEditor.tsx
apps/web/src/data/business-graph-fixtures.ts
apps/web/src/data/business-agent-fixtures.ts
```

关联测试（受影响则同步期望，否则仅复跑）：

`apps/web/src/data/business-blueprint-versions.test.ts`、`apps/web/src/data/business-workspace.test.ts`、`apps/web/src/data/business-designer-entry.test.ts`、`apps/web/src/data/bpmn-layout.test.ts`。

浏览器脚本（仅同步本卡影响的段落）：

`tools/business-modeling-browser.mjs`、`tools/frontend-s5-analyst-api.cjs`、`tools/frontend-s6-plugin-page-browser.cjs`、`tools/frontend-f9-business-conformance.cjs`、`tools/frontend-s5-analyst.cjs`。

## DEMO-2C 能力详情与测试发布

翻译能力详情、编辑和真实测试发布，包括查询/操作、测试/生产环境、人员任务、已冻结版本、
测试证据和回执说明；receipt.error_code 加中文说明并保留原码。
局部映射 kind、version.status、evidence.state、receipt.state，原判断和提交值保持。
business-agent-fixtures 仅改能力记录与 orderContract 的显示名称/说明/权限解释；
fixtures.ts 仅改业务能力及业务详情引用的企业能力显示描述，其余模块样例留后续卡。
frontend-test-lifecycle-browser 只同步业务发布段，不得全文件替换 TEST/Action 而误改智能体流程。

生产候选（仓库根目录相对路径）：

```text
apps/web/src/features/BusinessCapabilityEditor.tsx
apps/web/src/features/BusinessCapabilityView.tsx
apps/web/src/features/RealBusinessPublication.tsx
apps/web/src/data/business-test-publication.ts
apps/web/src/data/business-agent-fixtures.ts
apps/web/src/data/fixtures.ts
```

关联测试（受影响则同步期望，否则仅复跑）：

`apps/web/src/features/RealBusinessPublication.test.tsx`、`apps/web/src/data/business-test-publication.test.ts`、`apps/web/src/data/business-read-model.test.ts`、`apps/web/src/data/business-workspace.test.ts`。

浏览器脚本（仅同步本卡影响的段落）：

`tools/frontend-test-lifecycle-browser.cjs`、`tools/frontend-f9-business-conformance.cjs`、`tools/frontend-phase1-business-browser.cjs`。

## DEMO-2D 业务数据投影与错误说明

处理数据层的显示名称、错误说明及 describeDefinition / describeConfiguration 投影，
包括修订名、流程/规则/插件/日历标签、原始类型的显示映射。
business-workspace.ts 的用户消息统一归本卡，含 declareCapability、validateDeclaration、reviseCapability。
同批同步这些文字实际影响的测试与脚本，不改 schema、序列化、解析正则、校验、事实关联、权限、状态或异常类别。

生产候选（仓库根目录相对路径）：

```text
apps/web/src/data/business.ts
apps/web/src/data/business-workspace.ts
apps/web/src/data/business-workspace-real.ts
apps/web/src/data/business-structured-mock.ts
apps/web/src/data/business-api.ts
apps/web/src/data/business-modeling-view.ts
apps/web/src/data/business-configuration-view.ts
```

关联测试（受影响则同步期望，否则仅复跑）：

`apps/web/src/data/business-api.test.ts`、`apps/web/src/data/business-workspace.test.ts`、`apps/web/src/data/business-structured-mock.test.ts`、`apps/web/src/data/business-configuration-view.test.ts`、`apps/web/src/data/business-blueprint-versions.test.ts`、`apps/web/src/data/business.test.ts`、`apps/web/src/data/business-designer-entry.test.ts`、`apps/web/src/features/AnalystProposalReview.test.tsx`。

浏览器脚本（仅同步本卡影响的段落）：

`tools/frontend-s5-analyst-api.cjs`、`tools/frontend-s6-plugin-page-browser.cjs`、`tools/business-modeling-browser.mjs`。

## 共同边界与易漏项

- 遵守 P0 > P1 > P2 > P3 > P4 > P5。领域含义见 [CONTEXT](../../CONTEXT.md)、
  [Domain Model](../baseline/DOMAIN_MODEL.md)；结构与动作见 [UI Baseline](../baseline/UI_BASELINE.md)、
  [Frozen UI Rules](../baseline/FROZEN_UI_RULES.md) 和 [实现映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md) 业务组 20–24。
  [F9 源审计](../frontend/F9-CONFORMANCE-AUDIT.md) 是历史证据，不代表本次视觉验收。
- 仅修改用户可见文字和状态显示映射；品牌、产品名、BPMN、API、ID、版本号、错误码按术语表保留。
  错误显示为“中文说明（错误码：xxx）”；底层错误码字段与异常类别不改。
- BusinessDetailWorkspace 类型 option 当前依靠文字提交原值。翻译标签时显式绑定 `value={type}`，
  保证原枚举仍被提交。状态、Query/Action/Event、路由、CSS、测试 id 保持原值。
- `business-api.ts` 的 `facts.label = f.key` 被 `requirement/<id>` 关联查找使用，不能直接中文化；
  ReadinessPanel 最终显示可译名。版本比较的 `Dependency Snapshot`、`SLA` 等内部 section 同理。
- fixture 的 `requestId: string` 等 input/output 被 business-read-model 解析；code、schema 键、
  input_schema_source、contract_events、事件标识、ID 和版本不是普通文案，保留原值，需要时仅映射展示。
- 不把待确认变成已确认、已冻结变成已发布、测试环境资格变成生产环境资格。
  不改领域逻辑、权限、公共契约、迁移、依赖、Keycloak、布局、入口、动作或 Figma。
- 共享脚本跨卡重复出现时，每卡只同步自己实际影响的显示断言，保留断言数量和匹配强度。
  如 DEMO-2B 与 DEMO-2D 先后改变版本说明，两次提交各自保持相关脚本一致。
- Business.tsx 仅重导出；BusinessBlueprintGraph 的自有文字及 AnalystProposalRevision、analyst-api、
  analyst-preview、analyst-workspace 的固定可见文案本次未发现待译项，不因命名匹配强行修改。
  若实施时发现动态显示遗漏，在冻结清单前纳入所属卡核对。
- frontend-qa.cjs 的“发送并保存 Active Draft”“业务输入 Schema”“Resource Resolution”未找到当前对应控件，
  记录为历史陈旧流程，不顺带改流程或仅换文字声称通过。
  智能体页 Published Business Capability 及用户历史智能体样例属于后续模块。

## 每张实施卡的验证与停止

先读来源和代码，核对新的 release/v1 基点与保护状态，再冻结具体路径。
使用批准术语表逐项核对显示与原值；必要映射验证覆盖原枚举提交、颜色、未知值和原错误码保留，
不增加单纯镜像实现的文字测试。eslint、tsc、全套 Vitest、Vite build 必须通过；
修改的浏览器脚本做语法检查，实际浏览器及视觉验收按环境能力如实列结果。
按执行规则核对 ruff/mypy 存量、运行 baseline validator；全量 pytest 由 Human 普通终端 gate。
不启动或重启服务，不替 Human 登录，不读取凭据或进行真实模型调用。

步骤、提交、交接、范围扩张及连续两次闸门失败的停止规则继续遵守 AUTOPILOT 与
[执行协议](../baseline/EXECUTION_PROTOCOL.md)。每次只完成一张卡；提交交接后停止。
本规划未完成任何产品中文化、浏览器检查、真实集成或 Human 视觉验收。
