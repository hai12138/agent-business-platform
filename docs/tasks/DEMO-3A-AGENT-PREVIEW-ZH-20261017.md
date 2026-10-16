# DEMO-3A — 预览智能体中心、装配与模型策略中文化

TASK：DEMO-3A。STATUS：PASS_WITH_LIMITATIONS。分支：`codex/demo-agent-preview-zh-20261017`。
基点：`release/v1` 的 `0feb230`（DEMO-3 拆卡已通过闸门合入）。本卡实施完成，待 Human 闸门检查。
本地提交和私有证据位置见本卡交接，不代表已合入或真实验收。

## 依据与边界

遵守 [AGENTS](../../AGENTS.md)、[来源顺序](../baseline/README.md)、
[执行协议](../baseline/EXECUTION_PROTOCOL.md)、[自动执行规则](RELEASE-V1-AUTOPILOT.md)、
[交接规则 §4](V1-REMAINING-WORK-HANDOFF-20261016.md#4-执行模型工作规则每次会话必须遵守)、
[开发经验](DEV-PITFALLS-AND-SOLUTIONS-20261016.md)、
[DEMO-3 拆卡](DEMO-3-AGENT-ZH-SPLIT-20261017.md) 与
[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

启动时核对 CONTEXT、PROJECT_STATUS、Product/Domain/UI/Frozen UI/V1 DoD 基线、
Figma 实现映射 30–32 与 S5 叠加记录、智能体装配及测试契约。
这些来源相对上一轮已读版本没有变化；继续采用 P0 > P1 > P2 > P3 > P4 > P5。
修改前冻结精确 plan/allowed，共 17 路径，符合中文化每卡不超过 30 文件的已批准规则。
主工作区既有未跟踪资料与构建信息、发布工作区依赖链接均受保护；任务工作区依赖链接不暂存。

只处理预览智能体中心、创建/概览/装配/知识/版本、共享 AgentTabs 和智能体模型策略。
真实中心、真实装配、测试入口与通用模型治理继续属于 DEMO-3B/3C/4。
不改变控件结构、布局、路由、动作、CSS、测试 ID、契约、依赖或权限。

## 文件与结果

| 文件 | 本卡变化 |
| --- | --- |
| `apps/web/src/features/AgentWorkspace.tsx` | 固定中文文案；版本快照状态在显示末端复用既有状态映射 |
| `apps/web/src/features/BusinessAgentShared.tsx` | 仅 AgentTabs 的可见标签和无障碍名称 |
| `apps/web/src/features/AgentModelWorkspace.tsx` | 槽位显示列、限制、继承/覆盖、提示及弹窗；部署环境和模型位置末端映射 |
| `apps/web/src/features/agent-display.ts` | 环境/模型位置显示标签；未知值及 prototype 名称原样返回 |
| `apps/web/src/data/agent-workspace.ts` | 固定错误与来源摘要中文化，保留原错误类别与策略键 |
| `apps/web/src/data/service.ts` | 仅 agents 发布分支四条固定拒绝提示 |
| `apps/web/src/data/fixtures.ts` | 指定智能体名称、两个部署名称及 deploy1 版本说明 |
| `apps/web/src/data/business-agent-fixtures.ts`、`shared-fixtures.ts` | 仅指定智能体显示名称 |
| `apps/web/src/features/AgentWorkspace.test.tsx`、`AgentModelWorkspace.test.tsx` | 新增真实组件渲染和原值/命令回归 |
| `apps/web/src/data/agent-workspace.test.ts`、`assembly.test.ts` | 精确同步提示并增强拒绝、不可变与快照断言 |
| `tools/frontend-f9-antidrift.mjs`、`frontend-qa.cjs`、`frontend-f9-user-history.cjs` | 仅同步本卡对应文字断言/定位器，流程与匹配强度保持 |
| 本记录 | 范围、验证和限制 |

保留 `Published/Draft` 等原始状态、版本号及 `-draft`、模型用途
`Chat/Reasoning/Vision/Rerank`、策略字段、`local/cloud`、`true/false` 和 `TEST/PROD`。
五个模型槽位仍传原用途验证、保存原模型 ID；部署仍按原智能体/版本筛选并优先选择 PROD。
保留用户名称、用途、路由指令、契约输入/输出和 JSON 原文；翻译仅在显示边界发生。
智能体装配仍只引用已发布业务能力，必需知识保持锁定，未测试/路由未确认/集成待完成继续阻断发布。

## 验证

- 先写回归再翻译：预览组件旧文案 5 项失败、4 项通过；模型组件 10 项旧文案失败；
  数据层 15 项旧文案失败、5 项通过。完成后四个目标文件分别 9、10、14、6 项通过。
- Web ESLint（零警告）、`tsc --noEmit`、全套 Vitest **144 文件 / 2215 项**通过。
- Vite 构建通过；保留既有大于 500 kB 分块警告。
- 三个变更浏览器脚本 `node --check` 通过。
- 正确 PYTHONPATH 下确认 API 导入当前任务工作区；ruff 既有 9 条、mypy 既有 53 条，
  改动前后完整输出逐字一致，没有新增失败。
- `python3 tools/validate_baseline.py`、差异空白和精确允许清单检查通过。
- 既有断言未删除或放宽；新增回归验证真实控件的原始值、保存命令、发布阻断、引用与快照。

## 冲突、限制与交接

无来源冲突、清单扩张或保护路径重叠。未运行实际浏览器、人工视觉或真实集成；
脚本语法通过与组件静态渲染不代表这些验收完成。`frontend-qa.cjs` 中历史 `Agent Version`
tab 等无当前对应控件的流程保持原样，未借中文化修复或声称浏览器通过。

全量 pytest 依已知沙箱端口/Docker 限制交由 Human 普通终端闸门运行；不尝试绕过限制。
本卡未启动/重启服务、读取凭据、登录或发起真实模型调用。

NEXT READY：Human 检查 DEMO-3A 并按闸门结果决定合入；合入后下一次“开工”才开始 DEMO-3B。
本卡交接后停止，不自动合并或开始下一张卡。
