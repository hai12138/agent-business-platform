# DEMO-5 — 用户端与 H5 中文化拆卡记录

TASK：DEMO-5；STATUS：PASS_WITH_LIMITATIONS；分支：codex/demo-user-zh-split-20261018。
盘点基点：release/v1 @ 8d8343a（DEMO-4F 已合入）。
依据：[连续模式与粒度规则](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md#3-任务卡)、
[中文术语表](../frontend/ZH-CN-GLOSSARY.md)。仅本记录、队列和演示准备指针三份文档；
母卡合入只表示规划完成，实施按 5A → 5B → 5C 逐卡提交、检查和合入，不提前标记完成。

## 范围与预算

用户端同时覆盖预览、真实对话、附件和共享运行视图，候选去重超过 30 个路径，须拆卡。
下列候选包含生产、关联测试、浏览器脚本、新 helper 和每卡一份任务记录。
每卡另预留两条路径；余量在开工时必须先落为精确 allowed，冻结后不得扩大。
建议新增不表示已经存在，已中文化的路径仅回归，不为了凑清单改文件。
新增候选：5A 的 user-display.ts/.test.ts、EndUser.test.tsx、PortalWorkspace.test.tsx；
5B 的 ConversationQueryResult.test.tsx、ConversationAttachments.test.tsx；
5C 的 RealUserRuntime.test.tsx、RealRuntime.test.tsx、RealRuntimeTest.test.tsx、
RuntimeInteraction.test.tsx、runtime-labels.test.ts，以及三卡各自的任务记录。
5B/5C 的 user-display 路径复用 5A 成果，不重复新建。

| 子卡 | 范围 | 候选数（含记录） | 余量 | 上限预算 |
| --- | --- | ---: | ---: | ---: |
| DEMO-5A | 预览用户端、H5 与首页 | 12 | 2 | 14 |
| DEMO-5B | 真实对话、操作/查询与附件 | 21 | 2 | 23 |
| DEMO-5C | 共享运行、任务与诊断 | 18 | 2 | 20 |

## DEMO-5A 预览用户端、H5 与首页

EndUser、PortalWorkspace 固定标题、说明、字段与流程/集成状态、时间线事件在末端映射。
新增 data/user-display.ts 及测试供后卡复用，映射有限原值，未知值按 own-property 安全回退。
事件名称只映射已知审计标识，用户自定义名称、版本、消息、字段和来源保持。
conversation.ts 只改固定诊断与提交前确认说明，scenario/tool/status/字段值与版本判断保持。
保留品牌“Agent业务产出平台”；原 schema 选项是用户/业务内容，不通用翻译。
全局与智能体内我的工作共享原任务/实例；预览不宣称真实执行。
user-workspace、预览 fixtures、operations/runtime 现有中文诊断只读回归，不修改。
新 EndUser/PortalWorkspace 测试保护原状态、查询、路由、事件、姓名和显式确认。

```text
apps/web/src/features/EndUser.tsx
apps/web/src/features/PortalWorkspace.tsx
apps/web/src/data/conversation.ts
apps/web/src/data/user-display.ts
apps/web/src/features/EndUser.test.tsx
apps/web/src/features/PortalWorkspace.test.tsx
apps/web/src/data/conversation.test.ts
apps/web/src/data/interaction-contract.test.ts
apps/web/src/data/user-workspace.test.ts
apps/web/src/data/user-display.test.ts
tools/frontend-f9-user.cjs
docs/tasks/DEMO-5A-PREVIEW-USER-ZH-20261018.md
```

## DEMO-5B 真实对话、操作/查询与附件

固定 Human/TEST/Portal/Turn/Action/Query/Start 与字节说明、受支持状态及纯错误码只在显示处翻译。
保留普通运行与候选测试的独立入口、原 owner/entry/generation/offer hash/请求键、单飞和未知恢复。
操作回执成功不表示业务完成，Query GET 不执行写入，不增加模型调用或重试。
文件上传与来源关联是两条命令；原上下文、actor、修订、bytes、恢复键和请求计数保持。
取消关联不删除 File，终态只读，解除关联仍要求创建者和独立授权。InstanceAttachments 包装层仅回归。
conversation-interaction/recovery/attachments 生产诊断已中文，只读复跑测试，不改契约。
S5 runtime/CP3 脚本同步“我的工作”“人工任务”和回执状态；remediation 脚本既有 My Work 定位
也明确归本卡同步（RuntimeEndUserFrame 现有正文已中文），保留原流程和断言强度。
两个附件脚本只改对应固定显示定位，不能改变上传/关联/解绑次数与恢复步骤。

```text
apps/web/src/features/RealOrdinaryConversation.tsx
apps/web/src/features/ConversationActionPanel.tsx
apps/web/src/features/ConversationQueryResult.tsx
apps/web/src/features/ConversationAttachments.tsx
apps/web/src/data/conversation-runtime.ts
apps/web/src/data/user-display.ts
apps/web/src/features/RealOrdinaryConversation.test.ts
apps/web/src/features/ConversationActionPanel.test.ts
apps/web/src/features/ConversationQueryResult.test.tsx
apps/web/src/features/ConversationAttachments.test.tsx
apps/web/src/data/conversation-runtime.test.ts
apps/web/src/data/conversation-interaction.test.ts
apps/web/src/data/conversation-recovery.test.ts
apps/web/src/data/attachments.test.ts
apps/web/src/data/user-display.test.ts
tools/frontend-s5-runtime-browser.cjs
tools/frontend-s5-cp3-browser.cjs
tools/frontend-s5-remediation-fixture-browser.cjs
tools/frontend-s6-attachment-browser.cjs
tools/frontend-s6-instance-attachment-browser.cjs
docs/tasks/DEMO-5B-REAL-CONVERSATION-ZH-20261018.md
```

## DEMO-5C 共享运行、任务与诊断

RealUserRuntime、RealRuntime、RealRuntimeTest、RuntimeInteraction 处理剩余固定文字、事件结果、
诊断范围、failure recovery 与原始错误码说明。runtime-labels 只增加末端显示，不扩大 DTO 闭集。
workflow-runtime 仅固定 TEST 部署说明。状态和颜色仍基于原值，确认/拒绝/等待/对账语义不变。
已中文化的 RuntimeEndUserFrame、RealAgentMyWork、RealAgentRuntimeTest 仅回归。
未知结果不得自动重发；回执 accepted/succeeded 不替代实例终态，TEST 不代表 PROD。
RuntimeInteraction.read.test 的任意英文注入错误句子保留；只对纯码增加中文说明，不改变脱敏边界。
workflow-runtime-browser 的测试确认弹窗定位同步；remediation 脚本只同步本卡受影响段。
RuntimeDetail/RuntimeTracePanel/RuntimeCallback 和管理预览 fixtures 留 DEMO-6。

```text
apps/web/src/features/RealUserRuntime.tsx
apps/web/src/features/RealRuntime.tsx
apps/web/src/features/RealRuntimeTest.tsx
apps/web/src/features/RuntimeInteraction.tsx
apps/web/src/features/runtime-labels.ts
apps/web/src/data/workflow-runtime.ts
apps/web/src/data/user-display.ts
apps/web/src/features/RealUserRuntime.test.tsx
apps/web/src/features/RealRuntime.test.tsx
apps/web/src/features/RealRuntimeTest.test.tsx
apps/web/src/features/RuntimeInteraction.test.tsx
apps/web/src/features/RuntimeInteraction.read.test.tsx
apps/web/src/features/runtime-labels.test.ts
apps/web/src/data/workflow-runtime.test.ts
apps/web/src/data/user-display.test.ts
tools/workflow-runtime-browser.mjs
tools/frontend-s5-remediation-fixture-browser.cjs
docs/tasks/DEMO-5C-SHARED-RUNTIME-ZH-20261018.md
```

## 来源、共同规则与验证

遵循 AGENTS 的 P0 > P1 > P2 > P3 > P4 > P5。每卡沿用未变的 baseline README、CONTEXT、
PROJECT_STATUS、Product/Domain/UI/Frozen UI/Access Control/Execution/V1 DoD，执行交接第 4 节、
开发经验和术语表；Figma 映射 U01–U19/G06 及 S3/S5/S6 叠加范围保持。
5A 必读 conversation.v1、当前 conversation/InteractionSchema 和 user-workspace 事实；
5B 必读 conversation.v1、conversation-action.v1、agent-remediation-http.v1、contextual-attachments.v1、
content-lifecycle.v1，以及 S6-contextual-attachments、S6-instance-attachments；
5C 必读 workflow-runtime.v1、runtime-dispatch-admission.v1 和 S3-workflow-runtime。
三卡共同核对 CR-S5-001-test-publication-and-authority、CR-S5-002-capability-authorization-requirement、
CR-S5-RMD-001-public-surfaces-target-and-model、CR-S5-CLOSURE-001-agent-my-work-read、S5-CP3-agent-my-work-verification。
契约位于 contracts/，任务记录位于 docs/tasks/；这些历史批准不授权本轮服务、凭据或实际外部调用。

只改固定可见文字/末端映射；原 API 枚举、URI、schema 字段、版本/hash、用户输入和自定义名称保持。
纯错误码保留原码并加通用中文，任意服务端正文遵循原脱敏边界，不扩大错误透传。
不改公共契约/基线/迁移/依赖/权限/Figma/CSS/布局/路由/testid/入口/动作；不修改既有事实或扩大运行资格。
实施先写必要回归并观察失败，既有断言不删除、不放宽；全套 ESLint/tsc/Vitest/Vite build、
受影响脚本语法、baseline/diff、正确 PYTHONPATH 及 ruff/mypy 完整前后对比。原闸门按 1A 提权跑全量 pytest。
实际浏览器、人工视觉和真实集成未跑须如实报告，不以语法检查代替。
保护 main 既有未跟踪路径、W04、旧 Web 镜像、其他工作树和 node_modules 链接，不提交私有证据。

本规划卡候选路径/新增标记/计数与链接已核对；baseline validator、diff 通过。
正确 PYTHONPATH 导入当前工作树；ruff 既有 9 条、mypy 既有 53 条，前后完整输出逐字一致。
独立审查、提交与原闸门结果见私有交接。
本卡不实施中文化、不声称浏览器/视觉/真实集成通过；Web 全套由原闸门复验。
范围扩张/来源冲突/保护重叠/越界失败立即停；第三次 gate FAIL 或 NEEDS_DECISION 停止，不自批。
NEXT READY：本卡原闸门 PASS 合入后按连续授权执行 DEMO-5A，最终 DEMO-10 合入后停止。
