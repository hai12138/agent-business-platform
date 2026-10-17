# DEMO-5A — 预览用户端与 H5 中文化

TASK：DEMO-5A；STATUS：PASS_WITH_LIMITATIONS。分支：codex/demo-user-preview-zh-20261018。
基点：release/v1 @ 07fcaff。依据：[连续模式](RELEASE-V1-AUTOPILOT.md)、
[拆卡范围](DEMO-5-USER-ZH-SPLIT-20261018.md#demo-5a-预览用户端h5-与首页)、
[演示准备](DEMO-PREP-20261020.md)、[术语表](../frontend/ZH-CN-GLOSSARY.md)。

## 来源与范围

沿用已读未变 AGENTS、baseline README/CONTEXT/PROJECT_STATUS、Product/Domain/UI/Frozen UI/
Access Control/Execution/V1 DoD，执行交接第 4 节、开发经验。读取 conversation.v1、
CR-S5-001/002/RMD-001/CLOSURE-001、CP3 记录，Figma U01–U19/G06 与当前
conversation/InteractionSchema/user-workspace/EndUser/Portal 调用链。12 路径先冻结再实施。
保护 main 既有未跟踪路径、W04、旧 Web 镜像、其他工作树和 node_modules 链接。

只改固定显示、末端状态/错误映射与相应回归。人员和自定义名称、消息、schema、版本、
原状态、请求、权限、路由和上下文保持；品牌名保持。已知审计标识只映射显示，不改原事实。
步骤 active 继续表示当前步骤；验证结果与 actor 分开，未知值安全原样回退。
不改公共契约、基线、迁移、依赖、权限、Figma、CSS、布局、测试 ID、入口或动作。
全局与智能体我的工作共享原任务/实例，预览不替代真实执行；身份、版本、计算字段、
显式确认、同一附件重试与原子提交守卫保持。

## 验证与交接

数据目标回归先 6 失败/9 通过，实施后 15 通过；EndUser/helper 11 项与门户 12 项先红后绿。
全套 Web ESLint、tsc、Vitest（161 文件、2445 测试）、Vite build 通过；
变更脚本及只读历史脚本语法、baseline validator、diff 通过。现有大包构建提示保留。
实际修改 11 个允许路径，user-workspace.test.ts 仅回归。完整差异与独立审查见私有证据。
正确 PYTHONPATH 导入当前工作树；ruff 既有 9 条、mypy 既有 53 条，前后完整输出逐字一致。
无来源冲突或保护重叠；未运行真实浏览器、人工视觉、真实集成、服务/部署/登录/秘密读取或模型调用。
NEXT READY：原闸门 PASS 合入后继续 DEMO-5B，最终 DEMO-10 合入后停止。
