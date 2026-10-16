# DEMO-2B — 设计器、图形与版本组件中文化

状态：**PASS_WITH_LIMITATIONS**。实现及本地验证完成；合入仍以 Human 闸门结果为准。

## 依据与范围

Human 2026-10-17“开工”；基点 `557228e merge: DEMO-2A (gate PASS)`。
依据 [AUTOPILOT](RELEASE-V1-AUTOPILOT.md)、
[DEMO-2B 拆卡范围](DEMO-2-BUSINESS-ZH-SPLIT-20261016.md#demo-2b-设计器图形与版本组件)、
[DEMO-PREP §3](DEMO-PREP-20261020.md#3-任务卡) 和 [已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

事前允许清单固定 19 文件：九个既有产品文件、两个显示翻译模块、三个必要回归测试、
四个关联浏览器脚本和本记录。没有扩大至 DEMO-2C、2D 或智能体模块。

## 改动与保留规则

- 业务设计器及业务页签、资源缺口、提案/冻结证据、版本比较采用中文自有显示文字。
- `business-display.ts` 仅在显示时映射字段类型、资源类型、事实标题、比较范围、证据来源和状态。
  未知值保留原文；已知事实键中的 ID 保留，原始事实对象与 `requirement/<id>` 关联不改。
- 字段选项显式指定原始 `value`，保存仍提交原枚举；状态组件继续接收原值，颜色和就绪判断保持。
  版本比较仍用原始 section、字段类型和资源类型，筛选、去重、rowKey 与 changed 判断保持。
  即使两个原值显示同一中文，差异仍可识别。
- `BpmnEditor` 通过已有 `additionalModules` 的 `translate` 注入翻译，覆盖本地已安装
  bpmn-js 18.28.0 / diagram-js 15.26.0 的 129 个菜单标签或模板。
  未知模板原文回退，插值沿用原规则，不递归翻译用户名称、ID 或 XML。
  编辑/只读模式均保留原构造器、文字边界补偿、布局、选择、保存与销毁行为。
- 两个 fixture 只改采购图形标签、节点名称/前置说明及业务发布候选验证的显示文字。
  图形坐标、连线、ID、kind、原始 schema、事件标识和合成证据属性保持。
- 四个浏览器脚本精确同步受影响显示期望；冻结结果检查正文“已冻结 · 修订”，
  字段脚本补充八项 option.value 精确断言，既有断言不删除或放宽。

遵守 P0 > P1 > P2 > P3 > P4 > P5；领域含义见 [CONTEXT](../../CONTEXT.md) 与
[Domain Model](../baseline/DOMAIN_MODEL.md)，结构与动作遵守 [UI Baseline](../baseline/UI_BASELINE.md)、
[Frozen UI Rules](../baseline/FROZEN_UI_RULES.md) 和 [Figma 实现映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md)
业务组20–24。不改权限、路由、布局、操作、契约、基线、ADR、依赖或 Figma。
AgentTabs、能力记录/orderContract、数据层 describeDefinition/describeConfiguration 保持在后续卡范围。

## 验证

- 显示保护测试先红：5项预期失败、5项通过；实现后相关7文件115项通过。
- BPMN 测试先红：4项预期失败、1项通过；实现后相关4文件36项通过。
- 三个新增测试文件共15项，覆盖实际字段保存、原事实和颜色、未知值回退、版本差异、
  已安装菜单目录覆盖、插值、编辑/只读构造注入及原 XML/回调行为。
- Web eslint 零警告、TypeScript、Vitest 140文件 / 2153项、Vite 生产构建通过。
  构建保留原有超过500kB产物提示，没有调整打包配置。
- 四个修改脚本 `node --check` 通过；两个fixture及三个脚本语法树只有文字变化。
- ruff 9条、mypy 53条 / 17文件（检查738文件）与同基点逐条一致，无新增诊断。
- baseline validator、独立只读审查、完整暂存差异与提交后保护核对见私有交接。

## 限制与下一步

diagram-js 15.26.0 有部分硬编码文字未经过 translate：
`PopupMenuComponent.js` 的搜索结果数量、无标题时的 Search/Results、文档链接提示，
以及 `PopupMenuBreadcrumbs.js` 的 Back。保留依赖和行为，不能声称全部内建文字已中文化。
当前替换菜单已传入中文标题，其 Search/Results 回退通常不触发。

数据层动态详情与定义/配置投影归 DEMO-2D；任意用户文案保持原样。
实际浏览器、真实登录、Web/H5 视觉验收和全量 pytest 未运行；pytest 由 Human 普通终端 gate。
单测、语法与构建不代表 Human 视觉批准。没有服务操作、真实调用或部署。

无未解决的来源冲突。交接后停止；Human 按闸门结果合入，再由后续“开工”进入 DEMO-2C。
