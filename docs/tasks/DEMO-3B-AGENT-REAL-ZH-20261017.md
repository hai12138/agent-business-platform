# DEMO-3B — 真实智能体中心、装配与详情中文化

TASK：DEMO-3B。STATUS：PASS_WITH_LIMITATIONS。分支：`codex/demo-agent-real-zh-20261017`。
基点：`release/v1` 的 `783856d`（DEMO-3A 已通过闸门合入）。本卡实施完成，待 Human 闸门检查。
本地提交和私有证据位置见本卡交接，不代表已合入或真实验收。

## 依据与边界

遵守 [AGENTS](../../AGENTS.md)、[来源顺序](../baseline/README.md)、
[执行协议](../baseline/EXECUTION_PROTOCOL.md)、[自动执行规则](RELEASE-V1-AUTOPILOT.md)、
[交接规则 §4](V1-REMAINING-WORK-HANDOFF-20261016.md#4-执行模型工作规则每次会话必须遵守)、
[开发经验](DEV-PITFALLS-AND-SOLUTIONS-20261016.md)、
[DEMO-3 拆卡](DEMO-3-AGENT-ZH-SPLIT-20261017.md)、
[演示准备](DEMO-PREP-20261020.md) 与 [已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

启动时核对 CONTEXT、PROJECT_STATUS、Product/Domain/UI/Frozen UI/V1 DoD 基线、
Figma 实现映射 30–32 与 S5 叠加记录、智能体装配契约及已批准的 A04 呈现例外。
继续采用 P0 > P1 > P2 > P3 > P4 > P5。修改前冻结精确 plan/allowed，共 17 路径，
符合中文化每卡不超过 30 文件的已批准规则。
主工作区既有未跟踪资料与构建信息、发布工作区依赖链接均受保护；任务工作区依赖链接不暂存。

只处理真实智能体中心、创建、装配、详情和交互配置/知识引用编辑，以及相应固定错误说明。
测试入口、运行测试、启停与智能体专属待办属于 DEMO-3C；共享流程测试和浏览器脚本只同步本卡段落。
不改变控件结构、布局、路由、动作、CSS、测试 ID、契约、依赖或权限。

## 文件与结果

| 文件 | 本卡变化 |
| --- | --- |
| `apps/web/src/features/RealAgents.tsx` | 中心、创建弹窗、固定摘要和空态文案 |
| `apps/web/src/features/RealAgentBuilder.tsx` | 装配、发布项、冻结提示；能力类型复用既有末端显示映射 |
| `apps/web/src/features/RealAgentDetail.tsx` | 详情、版本、引用、空态与错误文案；渠道末端显示映射 |
| `apps/web/src/features/AgentConfigurationEditor.tsx` | 交互指令、补充知识、冲突说明及渠道标签 |
| `apps/web/src/features/agent-display.ts` | 网页端/移动网页端显示映射，未知值安全原样回退 |
| `apps/web/src/features/RealAgents.test.tsx`、`RealAgentBuilder.test.tsx` | 新增真实组件显示、原始命令、身份与未知结果守卫回归 |
| `apps/web/src/features/RealAgentDetail.test.tsx`、`AgentLifecycle.flow.test.tsx` | 同步本卡文案；增强渠道原值、最新版本采纳及保存未知结果回归 |
| `apps/web/src/data/agent-assembly.ts`、`real-agent-detail.ts` | 只翻译固定错误和前置提示，保留错误类别和契约标识 |
| `apps/web/src/data/agent-assembly.test.ts`、`real-agent-detail.test.ts` | 增强精确中文错误、版本别名拒绝、分页上限与输入不可变断言 |
| `tools/frontend-s5-remediation-fixture-browser.cjs`、`frontend-test-lifecycle-browser.cjs`、`frontend-mixed-conversation-browser.cjs` | 只同步本卡文字定位器和断言，流程与匹配强度保持 |
| 本记录 | 范围、验证和限制 |

保留原始 `web/h5`、`Query/Action`、版本号及 `-draft`、发布项 ID、资源 ID、哈希、权限标识和 JSON。
`latest/current/*` 作为禁止的动态版本示例保留并配中文解释；用户名称、描述和交互指令不翻译。
渠道/能力映射只用于显示，选择器键、选中集合、保存值、校验和请求保持原值；
`constructor`、`__proto__`、`toString` 和其他未知显示值原样回退。
保留创建与冻结 single-flight、当前身份、创建未知结果禁重发、已选发布项精确引用、
目录未知引用阻断、修订冲突显式采纳与保存未知结果守卫。
已冻结、测试通过、启用与生产发布仍是不同状态，不新增可用性推断。

## 验证

- 先写回归再翻译：中心/装配旧文案 15 项失败、6 项通过；数据层旧文案 22 项失败、17 项通过。
  完成后中心/装配 21 项、详情/配置流程 35 项、数据层 39 项定向测试通过。
- Web ESLint（零警告）、`tsc --noEmit`、全套 Vitest **146 文件 / 2249 项**通过。
- Vite 构建通过；保留既有大于 500 kB 分块警告。
- 三个变更浏览器脚本 `node --check` 通过。
- 正确 PYTHONPATH 下确认 API 导入当前任务工作区；ruff 既有 9 条、mypy 既有 53 条，
  改动前后完整输出逐字一致，没有新增失败。
- `python3 tools/validate_baseline.py`、差异空白和精确允许清单检查通过。
- 独立代码审查未发现阻断问题：生产文件规范化结构一致，差异限于固定文字和末端显示映射；
  两个数据文件及三个脚本反向还原指定译文后与基点逐字一致，既有断言未删除或放宽。

## 冲突、限制与交接

无来源冲突、清单扩张或保护路径重叠。未运行实际浏览器、人工视觉或真实集成；
脚本语法与组件测试通过不代表这些验收完成。浏览器脚本的测试入口、运行测试及启停文案保持，
随 DEMO-3C 再处理。

全量 pytest 依已知沙箱端口/Docker 限制交由 Human 普通终端闸门运行；不尝试绕过限制。
本卡未启动/重启服务、读取凭据、登录或发起真实模型调用。

NEXT READY：Human 检查 DEMO-3B 并按闸门结果决定合入；合入后下一次“开工”才开始 DEMO-3C。
本卡交接后停止，不自动合并或开始下一张卡。
