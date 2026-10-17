# DEMO-4E — 插件中文化

TASK：DEMO-4E；STATUS：PASS_WITH_LIMITATIONS。
分支：`codex/demo-plugin-zh-20261018`；基点：`release/v1` @ `3975867`。
依据：[连续模式](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md)、
[DEMO-4E 拆卡](DEMO-4-RESOURCES-ZH-SPLIT-20261017.md#demo-4e-插件)、[术语表](../frontend/ZH-CN-GLOSSARY.md)。
Human 授权连续至 DEMO-10 与必要本地 Git 提权。

## 来源、范围与规则

按 AGENTS 来源顺序沿用已读且未变的 baseline README、CONTEXT、PROJECT_STATUS、
Product/Domain/UI/Frozen UI/Execution/V1 DoD、交接与开发经验；补读 generic-plugin-runtime.v1、
CR-S6-C5-001 和 Figma I14/S6 映射。编辑前已冻结 13 条精确路径，未扩大。
保护主 checkout 既有未跟踪、W04、旧 Web 镜像、其他工作树及依赖链接。

真实插件注册页与预览插件段固定显示中文化。插件专用末端映射与通用资源映射分开，
保留原始环境、机制、参数和依赖枚举、版本、权限标识与请求；未知值安全原样回退。
用户名称、notification 名称、参数名、清单字段串、摘要、JSON、URI 和配置快照保持。
状态颜色依据原值；搜索、筛选和分页仍使用原始数据。
目录与精确资源分别授权，身份代次、迟到结果和有限脱敏分支保持。
发布元数据不代表日历、通知或运行资格；不增加安装、执行、授权或真实外发能力。
catalog-config 仅 plugins，fixtures 仅 plugin1 固定说明；两个脚本仅同步 I14 与插件导航负断言。
无契约、基线、迁移、权限、依赖、Figma、CSS、布局、路由、测试 ID 或动作变更。

## 验证与交接

目标回归先红后绿：真实插件两文件 71 项、预览插件 8 项、显示映射与只读关联回归 57 项通过（计数不相加）。
整卡 Web ESLint、tsc、Vitest（157 文件 / 2393 项）、Vite build 全通过；保留既有包体积提示。
两个修改脚本及 S6 插件投影脚本语法、baseline、diff 检查通过。当前 PYTHONPATH 已核实；ruff 9 项与 mypy 53 项完整输出前后相同。
实际浏览器、人工视觉、真实集成未运行；脚本语法与单元测试不替代这些验收。
不启动服务、部署、登录、读取秘密或执行模型/通知调用。历史脚本流程漂移保持并如实记录。
无来源冲突。NEXT READY：整卡验证、显式提交、原闸门 PASS 合入后继续 DEMO-4F。
