# DEMO-4 — 模型、集成、插件与知识中文化拆卡记录

状态：拆卡规划完成，实施待各子卡依次开工与合入。依据：
[自动执行规则 §3](RELEASE-V1-AUTOPILOT.md#3-卡的写法)、
[演示准备 §3](DEMO-PREP-20261020.md#3-任务卡)、[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。

## 为什么拆卡

DEMO-3C 已以 merge: DEMO-3C (gate PASS) 合入，盘点基点为 release/v1 的 708713b。
模型范围本身已涉及多个页面、凭据/测试/治理数据源及关联检查，后接集成、插件和知识。
下列 A–C 候选去重共 59 路径（包括建议新增文件和三份任务记录），已超过中文化单卡 30 文件上限。
不能只按文件名前缀处理，或省略关联测试与脚本来凑入一张卡。

本轮 DEMO-4 只改三份任务文档，保留原产品范围，拆为 A→B→C→D→E→F 六张自动卡，
全部排在 DEMO-5 之前。DEMO-4 合入只代表拆卡规划完成；六张子卡各自合入后才表示本模块实施完成。
不提前创建完成标记，本轮不实施产品翻译或开始任何子卡。

## 顺序与规模

候选含对应数据层和共享宿主的本模块段。生产/测试列均包含建议新增文件；
每卡另计一份任务记录及两个新增 helper/回归文件的余量，跨卡共享路径在各卡分别计数。

| 子卡 | 内容 | 生产候选 | 测试候选 | 脚本 | 记录与余量 | 预算合计 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| DEMO-4A | 模型预览与共享显示 | 12 | 6 | 2 | 1 + 2 | 23 |
| DEMO-4B | 真实模型注册、策略与独立启用 | 6 | 7 | 1 | 1 + 2 | 17 |
| DEMO-4C | 模型密钥、连接测试与专属授权 | 12 | 12 | 2 | 1 + 2 | 29 |
| DEMO-4D | 集成与资产 | 14 | 8 | 5 | 1 + 2 | 30 |
| DEMO-4E | 插件 | 6 | 3 | 2 | 1 + 2 | 14 |
| DEMO-4F | 知识与内容 | 7 | 6 | 4 | 1 + 2 | 20 |

这些是候选范围，不是冻结的 allowed。每张卡开工时重新读最新发布线、核对实际调用链，
只修改受影响文字和检查，其余仅复跑；再冻结精确 plan/allowed。建议新增文件不表示已存在。
若重新盘点仍超过 30，先继续拆卡；冻结后不得临时扩张。两份余量也必须先落为精确路径才可编辑。
本次未扩大任何实现、权限或依赖准入。

## DEMO-4A 模型预览与共享显示

只译预览注册/策略、共享列表与检测/网关/凭据选择的固定文字。System 仅模型段，登录段保护；
catalog-config 仅 models/policies 标签与说明；shared-fixtures 仅模型凭据示例名称。
model-display.ts、ModelPreviewDisplay.test.tsx、model-display.test.ts 为建议新增，其余按实际受影响处处理。
modelTasks 的任务键/能力原值、JSON、模型引用、声明能力与验证能力的区别保持。
ModelRegistryView 的 capabilityText 同时参与搜索，提取映射不能改变正常值的搜索、筛选、分页、
指标及精确选择。资源池/类型/能力/环境/位置只在显示处映射，未知值安全原样回退。

候选路径（仓库根目录相对；测试和脚本每行最多两项）：
```text
# 生产
apps/web/src/features/System.tsx
apps/web/src/features/ModelRegistryView.tsx
apps/web/src/features/ModelVerification.tsx
apps/web/src/features/ModelDraftVerification.tsx
apps/web/src/features/ModelBatchVerification.tsx
apps/web/src/features/ModelGatewayStatus.tsx
apps/web/src/features/ModelCredentialPicker.tsx
apps/web/src/features/catalog-config.ts
apps/web/src/data/system-admin.ts
apps/web/src/data/credential-references.ts
apps/web/src/data/shared-fixtures.ts
apps/web/src/data/model-display.ts
# 测试
apps/web/src/features/ModelPreviewDisplay.test.tsx  apps/web/src/data/model-display.test.ts
apps/web/src/data/model-draft-preview.test.ts  apps/web/src/data/credential-references.test.ts
apps/web/src/data/f9-system.test.ts  apps/web/src/data/model-registry-query.test.ts
# 浏览器脚本
tools/frontend-f9-model-registry.cjs  tools/frontend-f9-model-drafts.cjs
```

任务记录候选：docs/tasks/DEMO-4A-MODEL-PREVIEW-ZH-20261017.md（新建，开工时可按实际日期命名）。

## DEMO-4B 真实模型注册、策略与独立启用

只译真实注册、配置、策略和独立启用固定文字；复用 A 的纯显示 helper。
RealModelPolicy.test.tsx、ModelEnableAction.test.tsx 为建议新增；保留已有流程与 API 参数断言。
环境/模型类型等 option 当前可能没有显式 value，翻译时须补上原始 value，不能改变提交枚举。
策略约束键、资源池、resource_id@version、JSON、hash、修订、身份代次及报价保持。
启用仍是独立元数据动作，不恢复密钥、不改策略绑定、不发起供应商请求；保存不代表生效。

候选路径（仓库根目录相对；测试和脚本每行最多两项）：
```text
# 生产
apps/web/src/features/RealModelRegistry.tsx
apps/web/src/features/RealModelPolicy.tsx
apps/web/src/features/ModelEnableAction.tsx
apps/web/src/features/model-provider-presets.ts
apps/web/src/data/model-governance.ts
apps/web/src/data/model-display.ts
# 测试
apps/web/src/features/RealModelRegistry.test.tsx  apps/web/src/features/RealModelRegistry.flow.test.tsx
apps/web/src/features/model-provider-presets.test.ts  apps/web/src/features/RealModelPolicy.test.tsx
apps/web/src/features/ModelEnableAction.test.tsx  apps/web/src/data/model-governance.test.ts
apps/web/src/data/model-display.test.ts
# 浏览器脚本
tools/frontend-s6-model-metadata-browser.cjs
```

任务记录候选：docs/tasks/DEMO-4B-MODEL-CONFIGURATION-ZH-20261017.md（新建，开工时可按实际日期命名）。

## DEMO-4C 模型密钥、连接测试与专属授权

只译模型密钥、只读测试条件、连接确认/结果与专属授权界面。SavedModelKey.test.tsx、
ModelProbeReadiness.test.tsx 为建议新增。保留 credentialError 的有界说明，不为了显示原码而
透传任意服务端正文或凭据；只显示契约允许的非敏感码。显示与替换输入分离，密码清空、
关闭/身份/修订/dirty-input 隔离、当前 Key 只读显示、未知结果不重发及只读轮询保持。
probe-readiness 的说明表键参与闭集解析，只改显示值，不增删键、不接受新响应状态。
ManualModelProbe 的 Synthetic connection check 是实际发送内容和报价校验值，保持原文；
可加中文说明，不能声称将发送另一段翻译文本。端点、型号、deepseek-chat/1、计费单位、
报价、次数、截止期、幂等键和 ModelFormConnection 的 Explicit credential removal 请求原因保持。
local-model-credential-grants 的固定角色名称/说明属于创建载荷，说明还参与精确比较；保留角色代码、
五项权限和 allow/explicit_resources/TEST；只译本地诊断和界面末端。
model-form-repair 脚本需核对已保存密钥相关定位器；model-click-probe 可能只需语法验证。

候选路径（仓库根目录相对；测试和脚本每行最多两项）：
```text
# 生产
apps/web/src/features/RealModelCredentials.tsx
apps/web/src/features/SavedModelKey.tsx
apps/web/src/features/ModelFormConnection.tsx
apps/web/src/features/ManualModelProbe.tsx
apps/web/src/features/ModelProbeReadiness.tsx
apps/web/src/features/LocalModelCredentialAccessReview.tsx
apps/web/src/data/model-credentials.ts
apps/web/src/data/model-key-reveal.ts
apps/web/src/data/model-execution.ts
apps/web/src/data/probe-readiness.ts
apps/web/src/data/local-model-credential-grants.ts
apps/web/src/data/model-display.ts
# 测试
apps/web/src/features/RealModelCredentials.test.ts  apps/web/src/features/ModelFormConnection.test.tsx
apps/web/src/features/ManualModelProbe.test.tsx  apps/web/src/features/LocalModelCredentialAccessReview.test.tsx
apps/web/src/features/SavedModelKey.test.tsx  apps/web/src/features/ModelProbeReadiness.test.tsx
apps/web/src/data/model-credentials.test.ts  apps/web/src/data/model-key-reveal.test.ts
apps/web/src/data/model-execution.test.ts  apps/web/src/data/probe-readiness.test.ts
apps/web/src/data/local-model-credential-grants.test.ts  apps/web/src/data/model-display.test.ts
# 浏览器脚本
tools/model-form-repair-browser.cjs  tools/model-click-probe-browser.cjs
```

任务记录候选：docs/tasks/DEMO-4C-MODEL-CREDENTIAL-ZH-20261017.md（新建，开工时可按实际日期命名）。

## DEMO-4D 集成与资产

处理集成目录、配置/发现、字段映射、能力测试与资产依赖显示。IntegrationWorkspace 的共享资源
标题/导航和集成/资产段归 D，插件独占段留 E；catalog-config 仅 data-sources/capabilities/events/assets。
resources.ts 仅 validateResource 的集成说明，service.ts 仅 capabilities 发布分支提示。
resource-display.ts、IntegrationWorkspace.test.tsx、IntegrationConfigurationDialogs.test.tsx 为建议新增；
新组件回归须覆盖 RealSchemaDiscovery、CapabilityTestDialog 和真实配置表单。
IntegrationWorkspace.real-boundary.test.tsx 已有中文断言，仅复跑，不列为必改。
API/数据库名、方法、字段路径、Schema、JSON、$ref、导入语法 token、匹配强度和用户输入保持。
动态 option/类型/环境/生命周期翻译须保持原 value；解析与候选发现不等于确认、审核、测试或发布，
保存配置不提供网络许可。未知写入不重发，部分回执、映射与精确修订的恢复守卫保持。
五个脚本只同步对应 I/资产段；navigation 的资产入口负断言也要同步中文且保持禁止入口含义。

候选路径（仓库根目录相对；测试和脚本每行最多两项）：
```text
# 生产
apps/web/src/features/IntegrationWorkspace.tsx
apps/web/src/features/IntegrationConfigurationDialogs.tsx
apps/web/src/features/RealSchemaDiscovery.tsx
apps/web/src/features/CapabilityTestDialog.tsx
apps/web/src/features/resource-display.ts
apps/web/src/features/catalog-config.ts
apps/web/src/data/integration-api.ts
apps/web/src/data/integration-configuration.ts
apps/web/src/data/integration-discovery.ts
apps/web/src/data/integration-workspace.ts
apps/web/src/data/resource-registry.ts
apps/web/src/data/openapi-document.ts
apps/web/src/data/resources.ts
apps/web/src/data/service.ts
# 测试
apps/web/src/data/integration-api.test.ts  apps/web/src/data/integration-configuration.test.ts
apps/web/src/data/integration-discovery.test.ts  apps/web/src/data/resource-registry.test.ts
apps/web/src/data/openapi-import.test.ts  apps/web/src/data/service.test.ts
apps/web/src/features/IntegrationWorkspace.test.tsx  apps/web/src/features/IntegrationConfigurationDialogs.test.tsx
# 浏览器脚本
tools/frontend-f9-resource-boards.cjs  tools/frontend-f9-resources.cjs
tools/frontend-f9-resource-final.cjs  tools/frontend-f9-openapi.cjs
tools/frontend-f9-navigation.cjs
```

任务记录候选：docs/tasks/DEMO-4D-INTEGRATION-ZH-20261017.md（新建，开工时可按实际日期命名）。

## DEMO-4E 插件

处理真实插件注册以及 IntegrationWorkspace 的预览 plugins 条件段，复用 D 的 helper/组件回归。
catalog-config 仅 plugins；fixtures.ts 仅 plugin1 的固定 Generic Plugin 说明，不能全局翻译样例字段。
机制、参数/依赖类型和预览生命周期只在末端映射；manifest 字段、插件 kind、版本、协议与 JSON 保持。
notification 等名称可能参与依赖关联，任意名称保持。pluginReadMessage 继续屏蔽任意错误正文，
保留 plugin_manifest/read 权限标识，不改成宽泛 message 透传。
frontend-f9-resource-boards 只改 I14；navigation 只同步插件禁止导航入口负断言。
frontend-s6-plugin-page-browser 实际验证业务版本插件配置投影，本卡仅复跑/核对，不当成注册页脚本。
plugin-runtime-contract.ts 及其测试只读回归；发布插件元数据不代表日历、通知投递或运行资格。

候选路径（仓库根目录相对；测试和脚本每行最多两项）：
```text
# 生产
apps/web/src/features/RealPluginRegistry.tsx
apps/web/src/features/IntegrationWorkspace.tsx
apps/web/src/features/resource-display.ts
apps/web/src/features/catalog-config.ts
apps/web/src/data/real-plugin-manifests.ts
apps/web/src/data/fixtures.ts
# 测试
apps/web/src/features/RealPluginRegistry.test.tsx  apps/web/src/features/IntegrationWorkspace.test.tsx
apps/web/src/data/real-plugin-manifests.test.ts
# 浏览器脚本
tools/frontend-f9-resource-boards.cjs  tools/frontend-f9-navigation.cjs
```

任务记录候选：docs/tasks/DEMO-4E-PLUGIN-ZH-20261017.md（新建，开工时可按实际日期命名）。

## DEMO-4F 知识与内容

处理 KnowledgeWorkspace 内真实内容页及预览知识/需求/检索页、KnowledgeSources 和对应数据说明。
catalog-config 仅 knowledge/requirements，resources.ts 仅知识分支；KnowledgeWorkspace.test.tsx 建议新增。
不存在独立 RealContentWorkspace 或 ContentProcessingPanel 文件；ContentProcessingStatus 固定标签已中文，
但需核对末端错误码说明并以既有测试保护恢复守卫。RealRequirements 现有固定界面/诊断已中文，沿用业务投影，仅复跑。
FAQ 选项如原先省略 value，翻译时显式保留 value="FAQ"；六种 receipt.operation 只映射显示，
所有命令、幂等键、文件摘要、修订、来源身份与 storage/查询参数保持。
s6-content 脚本的“已核实 knowledge_asset.create”和 frontend-qa 的常见问题来源定位文字同步，
原操作值与请求次数断言保持；frontend-qa 的历史流程问题不能顺带修复或冒充实际浏览器通过。
知识需求只能由业务分析生成；上传/来源关联/索引/检索命中不等于需求验证或知识发布。
RAGFlow 未准入、真实解析/向量化/检索/发布受阻的说明和禁用状态保持，不编造能力或升级依赖。

候选路径（仓库根目录相对；测试和脚本每行最多两项）：
```text
# 生产
apps/web/src/features/KnowledgeWorkspace.tsx
apps/web/src/features/KnowledgeSources.tsx
apps/web/src/features/ContentProcessingStatus.tsx
apps/web/src/features/catalog-config.ts
apps/web/src/data/resources.ts
apps/web/src/data/content.ts
apps/web/src/data/content-processing.ts
# 测试
apps/web/src/data/knowledge-sources.test.ts  apps/web/src/data/resource-contracts.test.ts
apps/web/src/data/content.test.ts  apps/web/src/data/content-processing.test.ts
apps/web/src/features/KnowledgeWorkspace.test.tsx  apps/web/src/features/ContentProcessingStatus.test.tsx
# 浏览器脚本
tools/frontend-f9-resources.cjs  tools/frontend-f9-resource-boards.cjs
tools/frontend-s6-content-browser.cjs  tools/frontend-qa.cjs
```

任务记录候选：docs/tasks/DEMO-4F-KNOWLEDGE-ZH-20261017.md（新建，开工时可按实际日期命名）。

## 共同来源、边界与验证

- 继续采用 P0 > P1 > P2 > P3 > P4 > P5；领域以 [CONTEXT](../../CONTEXT.md)、
  [Domain Model](../baseline/DOMAIN_MODEL.md) 和 [Product Baseline](../baseline/PRODUCT_BASELINE.md) 为准。
  [UI Baseline](../baseline/UI_BASELINE.md)、[Frozen UI Rules](../baseline/FROZEN_UI_RULES.md)、
  [实现映射](../frontend/FIGMA_IMPLEMENTATION_MAP.md) 40–46、80–81 及 S4/S6 叠加约束结构和动作。
- A/B/C 开工必读 contracts/model-governance.v1.md、model-configuration.v2.md、
  model-credentials.v1.md、model-credentials-persistent.v1.md、model-key-reveal.v1.md；
  以及 CR-S6-001-model-metadata、CR-S6-MODEL-FORM-002、CR-S6-MODEL-ENABLE-001、
  CR-S6-LOCAL-MODEL-001-web-secret-test、CR-S6-MODEL-PERSISTENT-KEY-003、
  S6-model-key-explicit-reveal-20261012、S6-model-menu-admin-20261011、S6-model-key-scope-20261011。
- D 必读 contracts/enterprise-capability.v1.md、capability-management.v1.md、
  S4-capability-integration-runtime 和 CR-S4-002-integration-configuration-ui；
  E 必读 contracts/generic-plugin-runtime.v1.md 和 CR-S6-C5-001-generic-runtime-closure。
- F 必读 contracts/content-lifecycle.v1.md、content-processing.v1.md、content-processing-http.v1.md、
  knowledge-engine.v1.md，以及 CR-S6-002-content-lifecycle 顶部 override、
  S6-content-platform-wiring、S6-content-processing-http-20261010。
  上述无路径前缀的任务记录均位于 docs/tasks/，以对应 .md 文件为准。
  [Dependency Baseline](../baseline/DEPENDENCY_BASELINE.md) 的准入门保持；这些引用不是新的调用或部署批准。
- Governance.tsx 跨领域策略/许可和通用 Catalog.tsx 留 DEMO-6；不得改 governanceDomains.options 的
  提交/校验值。AgentModelWorkspace 已由 DEMO-3A 处理；model-admission/model-feedback-examples
  仅回归。Resources.tsx 只是重导出，不因名字命中强行修改。
- catalog-config 在 A/D/E/F 只修改上述各自模块的显示标签/说明，所有 options、module、path、
  initialStatus、field key、createHref 保持；其他模块留 DEMO-6。通用选项显示处理也留 DEMO-6，
  不能直接翻译兼作存储值的 options。共享 fixtures 与 resources/service 同样按上述段落限界。
- 纯显示错误码有中文说明并保留原码，未知码采用通用说明；但不突破密钥/插件已有脱敏边界。
  原始枚举、请求、URI、字段路径、JSON、版本、品牌/厂商产品名、用户输入和自定义名称不翻译。
  新增或调整的显示映射用 own-property 安全回退，不能借此放宽 DTO 闭集校验。
- 不改公共契约、schema、基线、权限、依赖、Figma、CSS、布局、路由、测试 ID、入口或动作。
  不改变验证/证据/批准的状态含义；不把合成证据当作真实资格。
- 实施卡须先补目标显示与原值守卫回归，保持既有断言强度；跑 ESLint、tsc、全套 Vitest、
  Vite build，改动脚本做语法检查。实际浏览器/视觉/真实集成按证据如实报告，不能用语法通过代替。
- 显式 PYTHONPATH 确认当前任务导入，比较 ruff/mypy 完整输出，运行 baseline validator；
  全量 pytest 依执行沙箱限制交 Human 普通终端闸门。不启动服务、读真实凭据、登录或发真实模型请求。
- 清单扩张、来源冲突、保护路径重叠、越界失败、两次闸门失败及本卡交接后停止。
  遵守 [执行协议](../baseline/EXECUTION_PROTOCOL.md) 和 AUTOPILOT，一次只执行一张卡。

## 本轮规划验证与交接

TASK：DEMO-4；STATUS：PASS_WITH_LIMITATIONS；分支：codex/demo-resource-zh-split-20261017。
仅本拆卡记录、AUTOPILOT 队列和 DEMO-PREP 范围指针三份任务文档修改。
候选路径存在/建议新增、每卡预算、共享段归属、链接与队列顺序核对；
baseline validator、差异空白和独立审查结果随本卡私有交接记录。
正确 PYTHONPATH 下确认当前工作区导入，ruff 既有 9 条、mypy 既有 53 条前后完整输出逐字一致。

无来源冲突或保护路径重叠。仅文档规划，不声称产品中文化、Web 测试、浏览器、真实集成或人工视觉通过。
本轮未跑 Web 编译测试；全量 pytest 交 Human 普通终端闸门。提交及验证证据见本卡私有交接。
NEXT READY：Human 检查并合入 DEMO-4；后续“开工”才执行 DEMO-4A。
