# DEMO-2C — 能力详情与测试发布中文化

TASK: DEMO-2C
STATUS: PASS_WITH_LIMITATIONS
BRANCH: codex/demo-business-publication-zh-20261017
BASE: release/v1 @ 67aa318（DEMO-2B 已合入）
COMMITS: 包含本文的本地检查点提交；完整哈希见私有交接。

## 依据与范围

Human 2026-10-17“开工”，按 [AUTOPILOT](RELEASE-V1-AUTOPILOT.md) 队列执行下一张 DEMO-2C。
依据 [演示准备 §3](DEMO-PREP-20261020.md#3-任务卡)、
[业务中文化拆卡](DEMO-2-BUSINESS-ZH-SPLIT-20261016.md#demo-2c-能力详情与测试发布) 和
[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)，事前冻结 14 个允许路径。

已读 AGENTS、baseline README、CONTEXT、PROJECT_STATUS、DOMAIN_MODEL、UI_BASELINE、
FROZEN_UI_RULES、EXECUTION_PROTOCOL；AUTOPILOT、演示准备、拆卡、术语表、剩余工作交接 §4、
DEV-PITFALLS；Figma 实现映射业务组及 F9 的 C01/C02/B12/B15 历史审计，
`contracts/business-publication.v1.md`，相关组件、数据层、测试、浏览器脚本及 Web manifest。
历史审计不代表当前浏览器或人工视觉验收。

## 改动文件与结果

| 文件 | 改动 |
| --- | --- |
| `apps/web/src/features/BusinessCapabilityEditor.tsx` | 编辑/创建/保存及执行绑定说明中文化；选项显示查询/操作/事件和生命周期，仍提交原 ID/kind |
| `apps/web/src/features/BusinessCapabilityView.tsx` | 能力契约、输入类型、资源引用、智能体说明中文化；保留字段编码、事件及版本 |
| `apps/web/src/features/RealBusinessPublication.tsx` | 测试环境、已冻结版本、测试证据、命令状态与恢复说明中文化；错误说明保留原始 error_code |
| `apps/web/src/features/business-display.ts` | 复用闭集映射，添加能力类型、测试状态、命令状态及 number/object 显示；未知值原样回退 |
| `apps/web/src/features/BusinessCapabilityDisplay.test.tsx` | 新增真实组件回归，核对原始选择值/保存命令、只读与禁用、原契约及未知映射 |
| `apps/web/src/features/RealBusinessPublication.test.tsx` | 原断言同步中文；新增五种命令状态和两种测试证据的颜色、门槛与数据不变检查 |
| `apps/web/src/data/business-test-publication.ts` | 只译现有错误说明，解析、异常分类、状态码、请求与恢复逻辑不变 |
| `apps/web/src/data/business-test-publication.test.ts` | 人员任务提示的原断言同步 |
| `apps/web/src/data/business-agent-fixtures.ts` | 仅能力名称/说明/权限解释和订单成功条件；角色缺失说明保留 ROLE_MISSING |
| `apps/web/src/data/fixtures.ts` | 仅三条业务及相关企业能力的描述 |
| `apps/web/src/data/business-read-model.test.ts` | 成功条件的精确文案断言同步 |
| `tools/frontend-test-lifecycle-browser.cjs` | 仅业务发布/恢复段显示断言；智能体段、请求枚举和合成字段名保持原样 |
| `tools/frontend-f9-business-conformance.cjs` | 两处成功条件精确匹配同步 |
| 本任务记录 | 证据与限制 |

遵守 P0 > P1 > P2 > P3 > P4 > P5。没有公共契约、schema、权限、迁移、依赖、基线、ADR、
Figma、布局、路由、入口或动作变更。冻结、测试、发布仍是独立事实；测试环境资格不代表生产环境资格。
测试成功仍需显式发布；命令成功仍需另行记录匹配证据；未知结果继续保留原请求并禁止重新执行。
fixture 的 input/output、input_schema_source、schema/code/events、ID、版本、关联与判定值保持原样。
既有根工作区未跟踪文件、发布 worktree 的依赖链接和其他工作区均受保护；私有记录和生成证据不提交。

## 验证

| 检查 | 结果 |
| --- | --- |
| 能力组件先红后绿 | 10 项预期失败；实施后与既有 BusinessDisplay 合计 20 项通过 |
| 发布状态先红后绿 | 新增 7 项预期失败；实施后发布 UI/数据层合计 57 项通过 |
| fixture 先红后绿 | 成功条件断言先失败；实施后 read-model/workspace 合计 25 项通过 |
| `eslint . --max-warnings 0` | PASS |
| `tsc --noEmit` | PASS |
| `vitest run` | 141 文件、2170 测试全部通过；本卡新增 17 项 |
| `vite build` | PASS，保留既有超过 500 kB 的 chunk 提示 |
| 三个浏览器脚本 `node --check` | 两个改动脚本及未改 phase1-business 脚本均 PASS |
| `ruff check apps/api tests tools` | 与同基点输出完全一致，9 条存量错误，无新增 |
| `mypy apps/api/agent_platform_api apps/api/tests` | 与同基点输出完全一致，17 文件中 53 条存量错误，无新增 |
| 当前 Python import | 已确认 PYTHONPATH 指向本任务 worktree |
| `python3 tools/validate_baseline.py` | PASS |
| 差异与结构审计 | 允许范围内；数据层/fixtures/浏览器脚本除字面量外语法结构不变；所有既有测试语句保留，断言未削弱 |

独立复核发现两处合成字段定位器误译，已恢复其原始字段名；测试输入数据也保持原样。
修正后重跑相关 UI 测试及脚本语法检查通过。没有未解决的产品/架构/契约冲突。

## 限制与下一步

- 全量 pytest 由 Human 在普通终端运行 gate，本会话按沙箱规则未运行。
- 实际浏览器、截图及 Human 视觉验收未运行；正在运行的服务不是本任务产物，未启动或切换服务。
- 没有真实集成、数据库操作、凭据读取、登录、模型调用、推送、合并或部署。
- 编辑器来自 business-workspace 的动态错误说明仍归 DEMO-2D；智能体和其它模块按后续卡处理。
  原始字段/事件/来源标识及任意用户文案保持原样，不是待替换的接口值。

NEXT READY: Human 运行 DEMO-2C gate；合入后再次“开工”才开始 DEMO-2D。本次交接后停止。
