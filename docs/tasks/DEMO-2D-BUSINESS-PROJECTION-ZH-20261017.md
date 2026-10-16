# DEMO-2D：业务数据投影与错误说明中文化

## 任务与依据

- TASK：DEMO-2D，业务数据投影与错误说明。
- STATUS：PASS_WITH_LIMITATIONS。
- 基点：`release/v1@84b4104`，DEMO-2C 已通过闸门合入。
- BRANCH：`codex/demo-business-projection-zh-20261017`。
- 依据：[AUTOPILOT](RELEASE-V1-AUTOPILOT.md) §2/§5、[拆卡记录](DEMO-2-BUSINESS-ZH-SPLIT-20261016.md) DEMO-2D 与共同边界、[DEMO-PREP](DEMO-PREP-20261020.md) §2/§3、[批准术语表](../frontend/ZH-CN-GLOSSARY.md)。
- 开工已核对 AGENTS、基线 README 的来源顺序、CONTEXT、PROJECT_STATUS、Domain Model、UI Baseline、Frozen UI Rules、Execution Protocol、交接 §4 和已知问题记录；领域与 UI 来源未改变。另核对业务实现映射 20–24、F9 历史审计及现有业务建模/插件运行契约和调用方。
- 首先冻结私有计划和 22 条允许路径，再从发布线创建任务工作区；根工作区原有未跟踪资料及发布工作区依赖链接均列为保护对象。

## 改动与不变规则

- 业务服务与适配器：中文化修订/提案名称、只读/依赖/规则/定时器等错误说明及能力描述；原异常类别、状态、权限条件、XML/正则和请求参数保持。
- 定义与配置投影：闭集类型、分类、插件机制、触发类型和聚合方式按中文显示；清单、服务身份、日历等固定标签使用中文。任意规则决定、用户文字、参数名及 JSON 值、ID、版本、事件、计划、时区原样保留；未知值继续原样显示。
- `configurationLabels.sla`、事实 `label=f.key`、`requirement/<id>`、比较分组、去重与原始值比较保持。只在最终标题翻译“服务时限 / 日历”；同译名不能掩盖原值变化。
- `Draft/Frozen · rN` 保留在原始记录；四个业务组件仅在末端显示匹配当前修订的结构化业务标签。已发布/自定义/不匹配版本不变，能力显式版本仍优先。
- 预览依赖 `notification` 的存储值保持，只在准备状态详情显示“通知”；其他依赖原文保持。
- 没有修改公共契约、基线、依赖、布局、入口、业务规则或验收标准。没有服务启动/重启、真实凭据、登录或模型调用。

## 文件

生产文件：`business.ts`、`business-workspace.ts`、`business-workspace-real.ts`、`business-structured-mock.ts`、`business-api.ts`、`business-modeling-view.ts`、`business-configuration-view.ts`、新增 `business-definition-display.ts`；末端显示为 `business-display.ts` 及 `BusinessWorkspace`、`BusinessDetailWorkspace`、`BusinessVersionComparison`、`BusinessCapabilityView`。

检查文件：`business.test.ts`、`business-workspace.test.ts`、`business-api.test.ts`、`business-structured-mock.test.ts`、`business-configuration-view.test.ts`、新增 `business-modeling-view.test.ts`、`AnalystProposalReview.test.tsx`、`BusinessDisplay.test.tsx`，以及本记录。全部位于冻结清单内。

## 验证

- 数据侧先红 8 项、转绿后 4 文件 58 项通过；定义/配置侧先红 4 项、转绿后 38 项通过；末端版本显示先红 1 项，修复后通过。新断言同时检查原对象、序列化、事实关联、差异判断和拒绝时无写入。
- 全套 `eslint . --max-warnings 0`、`tsc --noEmit`、`vitest run`、`vite build` 通过：142 个测试文件、2186 项测试（比基点增加 16 项）。构建仍有既有大于 500 kB 分块提示。
- `PYTHONPATH` 已限定当前任务工作区，并确认 Python 导入位置；`ruff check apps/api tests tools` 保持既有 9 条、`mypy apps/api/agent_platform_api apps/api/tests` 保持既有 53 条，两者编辑前后完整输出逐字一致。
- `python3 tools/validate_baseline.py`、差异空白检查、允许清单和保护状态核对通过。私有证据按本卡保存，不提交生成日志。

## 冲突、限制与后续

无来源冲突，无保护路径重叠。三份候选浏览器脚本中的定位词未受此次投影改变影响；原始参数、事件、版本和状态断言保留，不做无关替换。

全量 pytest 受执行沙箱端口/Docker 限制，交给 Human 普通终端闸门；本卡未运行实际浏览器、真实集成或人工视觉验收。构建与合成测试不能替代这些验收。

NEXT READY：Human 运行 DEMO-2D 闸门并决定合入。本卡交接后停止；下一张队列为 DEMO-3，须后续“开工”才选取执行。
