# DEMO-4D — 集成与资产中文化

TASK：DEMO-4D；STATUS：PASS_WITH_LIMITATIONS，实施与整卡验证完成。
分支：`codex/demo-integration-zh-20261018`；基点：`release/v1` @ `3823e1e`。
依据：[AUTOPILOT 连续模式](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md)、
[DEMO-4D 拆卡](DEMO-4-RESOURCES-ZH-SPLIT-20261017.md#demo-4d-集成与资产)、[术语表](../frontend/ZH-CN-GLOSSARY.md)。
Human 已授权连续至 DEMO-10 和必要本地 Git 提权。

## 来源与范围

已按 AGENTS 来源顺序读取 baseline README、CONTEXT、PROJECT_STATUS、Product/Domain/UI/Frozen UI/
Execution/V1 DoD、执行交接与 DEV-PITFALLS；本卡补读 enterprise-capability.v1、capability-management.v1、
CR-S4-002、S4 当前交接和 Figma 实现映射 40–46/S4。沿用批准的既有表单及治理边界。
编辑前私有 plan/allowed 冻结 29 路径；发现 publication.test.ts 关联断言遗漏后按规则停止。
Human 2026-10-18 明确批准仅补入该文件同步中文断言，首次闸门前清单补为 30 路径；保护主 checkout 既有未跟踪、W04、旧 Web 镜像、其他工作树和依赖链接。

只处理集成目录、配置/发现、字段映射、契约测试和资产依赖的固定显示。
IntegrationWorkspace 只含共享导航及集成/资产段，插件独占段留 DEMO-4E。
catalog-config 仅 data-sources/capabilities/events/assets；resources 仅 validateResource 集成；service 仅能力发布提示。
动态选项显式保留原 value；显示映射用自有属性检查，未知值原样回退；状态颜色依据原值保持。
API/数据库名、方法、字段路径、Schema、JSON、引用语法、原始返回/存储值和用户名称保持。
发现不等于审查、测试或发布；保存不提供网络许可。精确修订、部分回执、未知写入不重发、只读刷新均保持。
不改契约、基线、迁移、依赖、Figma、权限、CSS、布局、路由、测试 ID 或动作。

## 验证与限制

Web ESLint、tsc、全量 Vitest（157 文件 / 2385 项）、Vite build 全通过；构建保留既有包体积提示。
publication.test.ts 仅将旧英文匹配改为完整中文提示，发布拒绝与状态不变断言均保持。
独立复审发现的来源类型、结构提示和非法 JSON 提示已修复；23 项真实组件回归先红后绿。
JSON 本地解析失败与 API 错误分开，未知意图不重发；数据库字段类型和用户名称保持原值。
数据层 6 文件 63 项、工作区 3 文件 18 项和显示 helper 4 项目标回归通过。
5 个浏览器脚本语法、baseline、diff 检查通过；当前 PYTHONPATH 已核对，ruff 9 项、mypy 53 项完整输出与编辑前一致。
原闸门在本地提交后执行；仅 PASS 可合入。
浏览器脚本只同步本卡中文定位，不修历史流程问题。
未运行实际浏览器、人工视觉或真实集成；无部署、重启、登录、秘密读取或真实外部调用。
无产品/契约来源冲突；先前允许清单阻断已获精确批准并解除。
NEXT READY：本卡提交后执行原闸门，PASS 合入后继续 DEMO-4E，连续至 DEMO-10。
