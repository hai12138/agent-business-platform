# DEMO-3C — 智能体测试可用性与专属待办中文化

TASK：DEMO-3C。STATUS：PASS_WITH_LIMITATIONS。分支：`codex/demo-agent-runtime-zh-20261017`。
基点：`release/v1` 的 `4b64b76`（DEMO-3B 已通过闸门合入）。本卡实施完成，待 Human 闸门检查。
本地提交和私有证据位置见本卡交接，不代表已合入或真实验收。

## 依据与边界

遵守 [AGENTS](../../AGENTS.md)、[来源顺序](../baseline/README.md)、
[执行协议](../baseline/EXECUTION_PROTOCOL.md)、[自动执行规则](RELEASE-V1-AUTOPILOT.md)、
[交接规则 §4](V1-REMAINING-WORK-HANDOFF-20261016.md#4-执行模型工作规则每次会话必须遵守)、
[开发经验](DEV-PITFALLS-AND-SOLUTIONS-20261016.md)、
[DEMO-3 拆卡](DEMO-3-AGENT-ZH-SPLIT-20261017.md)、
[演示准备](DEMO-PREP-20261020.md) 与 [已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

启动时核对 CONTEXT、PROJECT_STATUS、Product/Domain/UI/Frozen UI/V1 DoD 基线、
Figma 实现映射 30–32 与 S5 叠加、智能体运行测试 v1/v2、入口及 HTTP 补充契约。
继续采用 P0 > P1 > P2 > P3 > P4 > P5。修改前冻结精确 plan/allowed，共 17 路径，
符合中文化每卡不超过 30 文件的已批准规则。
主工作区既有未跟踪资料与构建信息、发布工作区依赖链接均受保护；任务工作区依赖链接不暂存。

只处理智能体测试入口、申请与证据、测试环境启停、智能体专属待办及对应固定错误说明。
共享运行时交互、共享任务/实例列表及用户端仍留 DEMO-5；四个浏览器脚本只同步本卡文字。
不改变控件结构、布局、路由、动作、CSS、测试 ID、契约、依赖或权限。

## 文件与结果

| 文件 | 本卡变化 |
| --- | --- |
| `apps/web/src/features/RealAgentRuntimeTest.tsx` | 入口编辑、测试申请、执行链路、证据与可用性固定文字；末端渠道、状态、模型证据及错误说明 |
| `apps/web/src/features/RealAgentMyWork.tsx` | 精确版本选择和空态固定标签；末端错误说明 |
| `apps/web/src/features/agent-display.ts` | 安全状态/模型证据映射及纯错误码显示函数 |
| `apps/web/src/features/RealAgentRuntimeTest.test.tsx` | 新增 43 项真实组件与显示函数回归，保留原始请求和恢复规则 |
| `apps/web/src/features/RealAgentMyWork.test.tsx` | 新增 13 项精确选择、渠道、分页、共享读取与身份回归 |
| `apps/web/src/features/AgentLifecycle.flow.test.tsx` | 只同步本卡入口、测试及启停定位文字；既有编辑器段保持 |
| `apps/web/src/data/agent-runtime-test.ts`、`agent-test-pending.ts`、`agent-my-work.ts` | 只翻译共 5 条固定错误 |
| 对应三个数据测试文件 | 增强精确中文错误、原始类别与保留状态断言；新增分页安全上限回归 |
| `tools/frontend-s5-remediation-fixture-browser.cjs`、`frontend-test-lifecycle-browser.cjs`、`frontend-mixed-conversation-browser.cjs`、`frontend-s5-cp3-browser.cjs` | 只同步本卡文字定位器和断言，流程与匹配强度保持 |
| 本记录 | 范围、验证和限制 |

渠道、状态和模型证据只在显示处映射，保留原始 `web/h5`、`users/business_roles`、
`selected_query`、`test_adapter/real_provider`、八种测试状态与所有配置 ID、修订、摘要、权限标识和 JSON。
用户名称、描述、输入与指令保持原文；`constructor`、`__proto__`、`toString` 等未知映射安全原样回退。
纯错误码在显示末端补通用中文说明并保留原码，不猜测含义；四种既有测试恢复后缀逐字保留，
其他中文、HTTP 说明和自由文本不变。错误对象、类别、存储内容及恢复判断不变。

保留当前身份、写入 single-flight、未知配置/启停结果只读回、未知测试申请同一标识核对、
拒绝分类与输入保留、存储失效阻断、证据关联、精确配置门禁和可用性独立核验。
专属待办仍用精确配置与原始网页/移动网页渠道、原有分页及共享事项/实例读取，不能回退全局待办。
测试受理、回复、所选查询通过、启用和生产发布保持区别，不扩大通过证据含义。

## 验证

- 先写回归再实现：运行测试/生命周期 53 项失败、10 项通过（旧显示和缺少新显示函数）；
  专属待办 13 项失败；数据层 18 项失败、47 项通过。完成后分别 63、13、65 项通过。
- Web ESLint（零警告）、`tsc --noEmit`、全套 Vitest **148 文件 / 2306 项**通过。
  类型检查初次发现新测试的可选属性类型问题，补充非空属性类型后复跑类型检查、
  受影响文件 ESLint 与 13 项待办测试通过，运行时实现及断言未变。
- Vite 构建通过；保留既有大于 500 kB 分块警告。
- 四个变更浏览器脚本 `node --check` 通过。
- 正确 PYTHONPATH 下确认 API 导入当前任务工作区；ruff 既有 9 条、mypy 既有 53 条，
  改动前后完整输出逐字一致，没有新增失败。
- `python3 tools/validate_baseline.py`、差异空白和精确允许清单检查通过。
- 三个数据生产文件与四个脚本反向还原指定译文后，与基点全文逐字一致；
  数据校验、序列化、请求、存储及浏览器流程未变，既有断言未删除或放宽。

## 冲突、限制与交接

无来源冲突、清单扩张或保护路径重叠。未运行实际浏览器、人工视觉或真实集成；
脚本语法和组件测试通过不代表这些验收完成。CP3 脚本的共享用户端链接“本 Agent · My Work”
保持，随 DEMO-5 处理。

全量 pytest 依已知沙箱端口/Docker 限制交由 Human 普通终端闸门运行；不尝试绕过限制。
本卡未启动/重启服务、读取凭据、登录或发起真实模型调用。

NEXT READY：Human 检查 DEMO-3C 并按闸门结果决定合入；合入后下一次“开工”才开始 DEMO-4。
本卡交接后停止，不自动合并或开始下一张卡。
