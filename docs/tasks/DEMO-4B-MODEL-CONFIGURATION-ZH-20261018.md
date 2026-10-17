# DEMO-4B — 真实模型配置、策略与启用中文化

TASK：DEMO-4B；STATUS：PASS_WITH_LIMITATIONS（本地检查通过，原闸门结果见私有交接）。
分支：`codex/demo-model-configuration-zh-20261018`；基点：`release/v1` @ `df5f4aa`。
依据：[AUTOPILOT §1A](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)、
[演示准备](DEMO-PREP-20261020.md)、[DEMO-4B 拆卡](DEMO-4-RESOURCES-ZH-SPLIT-20261017.md#demo-4b-真实模型注册策略与独立启用)、
[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。沿用 Human 连续至 DEMO-10 与本轮必要本地 Git 提权授权。

## 来源与边界

遵守 AGENTS、baseline README 的 P0 > P1 > P2 > P3 > P4 > P5，已读 CONTEXT、PROJECT_STATUS、
Product/Domain/UI/Frozen UI/Execution/V1 DoD、执行交接 §4、DEV-PITFALLS、模型治理/配置/凭据/持久密钥/显示契约，
拆卡要求的相关 CR/S6 记录和 Figma 实现映射 80–81/S6。私有计划与 15 个允许路径在实施前冻结。
无来源冲突；主 checkout 既有未跟踪、W04、旧 Web 镜像、其他 worktree、依赖链接均保护。

本卡只处理真实注册表表单、策略和独立启用的固定文案、诊断说明及末端显示。
翻译隐式选项前补显式原值，所有类型、环境、资源池、任务键、权限动作、请求与精确引用保持。
用户已存名称、模型 ID、地址、协议版本、JSON、修订、身份代次、报价与货币保持原值。
不改闭集校验、当前授权、禁用状态、密钥清空、未知结果恢复与显式确认流程。
启用只追加元数据修订，不恢复密钥、改策略或发起供应商请求；保存不代表生效。
不改公共契约、基线、迁移、依赖、Figma、CSS、布局、路由或动作。

## 验证与限制

新增注册/供应商 4 项、策略/诊断 4 项及启用 10 项回归，均先红后绿；覆盖原值、精确载荷、权限与未知写锁。
Web ESLint、tsc、全套 Vitest、Vite build 全通过；脚本 node --check、baseline validator、diff --check 通过。
正确 PYTHONPATH 导入当前工作区；ruff 既有 9 条、mypy 既有 53 条前后完整输出逐字一致。
独立审查未发现阻塞问题。纯显示约束原因使用自有属性查表，未知码保留且不放宽响应闭集。
浏览器脚本只同步中文定位；其历史表单流程不作为本卡修复范围。
未运行真实浏览器、人工视觉或真实集成；不把脚本语法检查当作浏览器通过。
不部署、重启、登录、读取秘密或发起真实模型请求。
NEXT READY：本卡提交后运行原闸门；仅 PASS 后合入并继续 DEMO-4C。
