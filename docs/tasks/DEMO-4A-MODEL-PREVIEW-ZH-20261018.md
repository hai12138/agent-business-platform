# DEMO-4A — 模型预览与共享显示中文化

TASK：DEMO-4A。STATUS：PASS_WITH_LIMITATIONS；实施与本地自动验证完成。
分支：`codex/demo-model-preview-zh-20261018`；基点：`release/v1` @ `d72bd1e`。
依据：[连续执行规则 §1A](RELEASE-V1-AUTOPILOT.md#1a-连续模式human-2026-10-18-授权)、
[演示准备](DEMO-PREP-20261020.md)、[DEMO-4A 拆卡范围](DEMO-4-RESOURCES-ZH-SPLIT-20261017.md#demo-4a-模型预览与共享显示)、
[已批准术语表](../frontend/ZH-CN-GLOSSARY.md)。Human 于 2026-10-18 授权连续开工至 DEMO-10，
并补充允许本轮必要的本地 Git 写操作提权；PASS 合入仍只通过原闸门，NEEDS_DECISION 仍停止。

## 来源、范围与保护

已读取 AGENTS、baseline README、CONTEXT、PROJECT_STATUS、Product/Domain/UI/Frozen UI/Execution/V1 DoD，
执行交接 §4、开发问题记录、模型治理/配置/凭据/持久凭据/已存密钥显示契约、拆卡要求的相关 CR/S6 记录，
以及 Figma 实现映射 80–81。遵守 P0 > P1 > P2 > P3 > P4 > P5；无产品来源冲突。
私有计划及 21 个允许路径在实施前冻结。主 checkout 的既有未跟踪文件、W04、旧 Web 镜像、
其他 worktree 与依赖链接保留，均不提交。此前因 Git 元数据只读而停止；补充授权后创建本任务分支。

只改模型预览注册/策略、共享列表、连接与能力检测、网关记录和凭据选择的固定文字及末端显示。
System 登录段、通用治理策略段和其他 catalog 模块保留。
不改公共契约、基线、权限、依赖、Figma、布局、CSS、路由、测试 ID 或动作。
模型类型/环境/能力/状态/任务键、精确模型和凭据引用、URI、JSON、用户名称与输入保留原值。
声明与验证、合成与真实、草稿与生效保持区别；保存、检测和网关预览不授予真实执行资格。

## 验证与限制

- 新显示回归先红后绿：UI 六项修改前全失败、修改后全通过；数据首轮因缺少 helper 和三个旧显示断言失败，最终五文件十二项通过。
- 全套 Web ESLint、TypeScript、Vitest（2316 项）、Vite build 均通过；构建保留既有大分块警告。
- 两个模型浏览器脚本 `node --check` 通过；无实际浏览器运行。
- 显式设置 PYTHONPATH 并确认导入本任务 API；ruff 既有 9 条、mypy 既有 53 条/17 文件，前后完整输出逐字相同。
- `python3 tools/validate_baseline.py` 与差异空白检查通过。
- 全量 pytest 在提交后由提升权限的原闸门执行；闸门及提交结果见本卡私有交接，未预先声称通过。

实现使用 own-property 显示映射；未知显示值安全原样回退，完整纯错误码补中文说明并保留原码，
已有说明及恢复文案原样。已保留状态颜色、原有筛选/分页/精确选择与能力搜索词；
固定凭据名称的关联精确断言同步，所有既有断言保留。登录段和通用治理段未变。
实际浏览器、人工视觉与真实集成未运行；不以组件测试或脚本语法检查代替。
不启动或重启服务，不访问真实凭据，不代登录，不发起模型调用。
NEXT READY：完成验证和本卡提交后运行原闸门；仅 PASS 后合入并进入 DEMO-4B。
