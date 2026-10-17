# DEMO-4C — 模型密钥、连接测试与专属授权中文化

TASK：DEMO-4C；STATUS：PASS_WITH_LIMITATIONS（本地验证通过，闸门结果见私有交接）。
分支：`codex/demo-model-credential-zh-20261018`；基点：`release/v1` @ `c2666f1`。
依据：[连续模式](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)、
[演示准备](DEMO-PREP-20261020.md)、[拆卡 C](DEMO-4-RESOURCES-ZH-SPLIT-20261017.md#demo-4c-模型密钥连接测试与专属授权)、
[术语表](../frontend/ZH-CN-GLOSSARY.md)。Human 已授权连续至 DEMO-10 及必要本地 Git 提权。

## 来源与范围

遵守 AGENTS、baseline README 的来源顺序；已读 CONTEXT、PROJECT_STATUS、Product/Domain/UI/Frozen UI/
Execution/V1 DoD、执行交接 §4、DEV-PITFALLS、拆卡列出的模型治理、配置、凭据、持久密钥、密钥显示契约及
相关 CR/S6 记录和 Figma 实现映射。私有 plan/allowed 在编辑前冻结 27 路径。
主 checkout 既有未跟踪文件、W04、旧 Web 镜像、其他工作树、依赖链接均保护。

只译凭据、已保存密钥、就绪检查、连接确认结果和专属授权的固定显示。
原始枚举、字段、账号标识、模型/供应商产品名、URI、ID、代次、修订、幂等键、报价、币种和期限保持。
`Synthetic connection check` 为实际发送内容及报价校验值；`Explicit credential removal` 为请求原因，均保持。
角色 name/description/code 和五项权限载荷保持；授权表仅在末端映射显示。
凭据错误继续有界脱敏；readiness 说明表键和闭集解析保持，不接受新状态。
密钥显示与替换输入分离、清空、关闭/身份/修订/dirty 隔离、未知结果不重发、只读轮询守卫保持。
不改契约、基线、迁移、依赖、Figma、权限、CSS、布局、路由或动作。

## 验证与限制

目标显示及原值守卫回归均先红后绿；覆盖密钥只读/输入隔离、迟回执、脱敏、原始撤销原因、报价、权限载荷与闭集。
Web ESLint、tsc、全套 Vitest、Vite build 通过；两浏览器脚本 node --check、baseline validator、diff --check 通过。
正确 PYTHONPATH 导入当前工作区；ruff 既有 9 条、mypy 既有 53 条前后完整输出逐字一致。
凭据错误函数、角色载荷和说明表键逐项核对保持；生产差异为固定文字和自有属性显示映射。
浏览器脚本只同步中文定位，不修其历史流程漂移，不以语法检查冒充浏览器通过。
未运行真实浏览器、人工视觉或真实集成；不启动服务、部署、重启、登录、读取秘密或发起模型请求。
无来源冲突。NEXT READY：提交后原闸门；仅 PASS 合入并继续 DEMO-4D。
