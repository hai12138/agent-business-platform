# DEMO-1 — 共享框架中文化

TASK: DEMO-1
STATUS: PASS_WITH_LIMITATIONS
BRANCH: codex/demo-shared-zh-20261016
BASE: 4c931c2 (release/v1，DEMO-0 已合入)

## 授权与来源

- [AUTOPILOT](RELEASE-V1-AUTOPILOT.md) §5 DEMO-1 与 Human 的“开工”。
- [DEMO-PREP](DEMO-PREP-20261020.md) §3、已批准的[中文术语表](../frontend/ZH-CN-GLOSSARY.md)。
- Human 于 2026-10-16 回复 `批准 DEMO-1 增补该脚本`，批准将
  `tools/frontend-f9-resource-final.cjs` 补入清单，只同步资产行的显示断言；共 26 个文件。
- `AGENTS.md`、[基线索引](../baseline/README.md)、[CONTEXT](../../CONTEXT.md)、
  [领域模型](../baseline/DOMAIN_MODEL.md)、[UI 基线](../baseline/UI_BASELINE.md)、
  [冻结 UI 规则](../baseline/FROZEN_UI_RULES.md)、[执行协议](../baseline/EXECUTION_PROTOCOL.md)、
  [项目状态](../PROJECT_STATUS.md)、[工作交接](V1-REMAINING-WORK-HANDOFF-20261016.md) §4、
  [已知问题](DEV-PITFALLS-AND-SOLUTIONS-20261016.md)、
  [Figma 实现映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md) 与相关审计。

## 结果与边界

- 共享导航、账户菜单、登录说明、用户框架、路由缺口提示和通用反馈采用中文显示文字。
- `Status` 映射 25 个已知状态字符串，仍以原值计算颜色；未知值、已有中文和版本号原样显示。
  草稿、已冻结、已发布，以及设计/测试/生产就绪保持各自含义。
- `EndUser.tsx` 只改 `EndUserShell`；`fixtures.ts` 只改登录页所用的 `provider1.name`。
- 精确同步两个既有单元测试文件及八个浏览器脚本的显示期望；API 状态、筛选值、断言数量和匹配方式不变。
  资产筛选仍使用 `selectOption('Published')`，行显示断言改为 `/已发布/`。
- `App.tsx` 无待改显示文字。其他模块直接渲染的英文、业务示例名称及后续中文化由对应卡处理；
  `Needs Confirmation` 和测试工作区直接 Badge 的 `Test Ready` 等既有检查保持。
- 按 P0 > P1 > P2 > P3 > P4 > P5 执行；没有改变布局、导航入口、动作、路由、接口字段、枚举、权限、依赖或领域逻辑。
  品牌名保留，Keycloak 主题未改。没有部署、服务操作或真实调用。

## 验证

- 新增 15 项聚焦 Status 用例：原实现 10 项按预期失败、5 项未知值用例通过；实现后全部通过。
  覆盖中文显示、原值/颜色保留及原型属性名等未知输入。
- 聚焦 Status、目录渲染和 App 路由检查：3 文件、61 项通过。
- Web 全套：eslint 零警告、TypeScript 通过、Vitest 137 文件 / 2138 项通过、Vite 生产构建通过。
  构建仍提示部分产物超过 500 kB；未改变打包配置。
- 八个改动浏览器脚本的 `node --check` 通过；语法树对比确认既有代码除 Status 显示映射外仅替换文字，
  原运算、调用和断言结构保留。
- ruff 9 条、mypy 53 条 / 17 文件为存量诊断，与同基点 release/v1 逐条一致，无新增。
- `python3 tools/validate_baseline.py`、暂存差异检查及独立只读复核结果见本卡私有交接。

## 限制与下一步

无待解决的来源冲突。全量 pytest 由 Human 在普通终端运行闸门；浏览器脚本、真实登录及视觉验收未运行。
本记录不代表界面已部署或获得 Human 视觉批准。保护工作不纳入提交。

本卡完成后停止，由 Human 运行 DEMO-1 闸门并按结果合入；收到下一次“开工”再进入下一卡。
