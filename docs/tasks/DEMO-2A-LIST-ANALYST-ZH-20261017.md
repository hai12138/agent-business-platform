# DEMO-2A — 业务列表与分析对话中文化

状态：**PASS_WITH_LIMITATIONS**。本卡实现与本地验证完成，合入仍以 Human 闸门结果为准。

## 依据与范围

Human 2026-10-17“开工”；release/v1 基点 `62ab4e2` 已合入 DEMO-2 拆卡记录。
执行依据为 [AUTOPILOT](RELEASE-V1-AUTOPILOT.md)、
[DEMO-2A 范围](DEMO-2-BUSINESS-ZH-SPLIT-20261016.md#demo-2a-列表与分析对话)、
[DEMO-PREP §3](DEMO-PREP-20261020.md#3-任务卡) 和 [已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

事前允许清单固定为 17 文件：五个产品文件、四个既有单测、七个浏览器脚本和本记录。
没有扩大到 DEMO-2B、2C、2D 或其他模块。

## 改动与边界

- BusinessWorkspace 的列表、分析对话及 AnalystProposalReview 的来源说明统一使用
  “业务分析助手、智能体、企业能力、当前草稿、修订”，包括已有的中文称谓“业务分析师”。
- BusinessAnalystResume 和 useAnalystInterview 将可见 HTTP 提示改为“状态码：”，
  保留实际状态数字、401/403 等分支及读取、拒绝、未知结果和不自动重试语义。
- analyst-mock 翻译提供方/人员确认提示和 11 条就绪详情；分析生成失败显示
  “业务分析生成失败（错误码：analyst_generation_failed）”，保留原码及 `DataError` 的 `network` 类别。
- 四个单测和七个脚本仅同步受影响的显示期望，保留断言数量与匹配强度。
  测试控制标识 `fault === 'HTTP 503'` 与 HTTP 诊断说明保持，不与界面期望混改。
- 状态输入、事实键、权限判断、接口字段、请求/载荷、ID、版本、路由、布局、CSS 和调用流程保持。
  任意用户/模型内容以及业务、角色、模型名称不作翻译。Mock 内部记录名和说明保持。
- 其他数据层动态错误与版本显示仍归 DEMO-2D，共享结构化差异组件归 DEMO-2B。
  关联脚本的历史旧控件定位只记录为限制，不借此修改既有流程。

遵循 P0 > P1 > P2 > P3 > P4 > P5；领域含义见 [CONTEXT](../../CONTEXT.md) 与
[Domain Model](../baseline/DOMAIN_MODEL.md)，结构/动作遵守 [UI Baseline](../baseline/UI_BASELINE.md)、
[Frozen UI Rules](../baseline/FROZEN_UI_RULES.md) 和 [Figma 实现映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md)
业务组 20/21 及提案 B05。未修改契约、基线、ADR、权限、依赖、Keycloak 或 Figma。

## 验证

- 界面测试先修改精确期望：4 项预期失败、22 项通过；实现后相关四文件 43 项通过。
- 分析 hook / Mock 测试先修改精确期望：5 项预期失败、99 项通过；实现后两文件 104 项通过。
- Web 全套 eslint 零警告、TypeScript 通过、Vitest 137 文件 / 2138 项通过、Vite 生产构建通过。
  保留已有超过 500 kB 产物提示，未改打包设置。
- 七个改动浏览器脚本的 `node --check` 通过。
- 16 个代码/检查文件的语法树差异均只有字符串、JSX 文本或正则文字，共 62 处；
  调用、运算、分支和断言结构保持，正则标志保持。
- ruff 9 条、mypy 53 条 / 17 文件（检查 738 文件）均与同基点逐条一致，无新增诊断。
- `python3 tools/validate_baseline.py`、完整差异复核、独立只读审查及提交检查见本卡私有交接。

## 限制与下一步

全量 pytest 由 Human 在普通终端运行闸门。浏览器脚本未执行，真实登录及 Web/H5 视觉验收未运行；
语法、单测与构建不代表 Human 视觉批准。没有部署、服务操作或真实模型调用。

无未解决的来源冲突；保护工作不纳入提交。本卡提交交接后停止，合入后再由后续“开工”进入 DEMO-2B。
