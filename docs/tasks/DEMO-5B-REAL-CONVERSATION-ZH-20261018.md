# DEMO-5B — 真实对话与附件中文化

TASK：DEMO-5B；STATUS：PASS_WITH_LIMITATIONS；分支：codex/demo-user-conversation-zh-20261018。
基点：release/v1 @ 8ad33af。范围冻结 21 个候选路径，见 [DEMO-5 拆卡记录](DEMO-5-USER-ZH-SPLIT-20261018.md)。
依据：[连续模式 1A](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md)、
[中文术语表](../frontend/ZH-CN-GLOSSARY.md)，沿用 AGENTS/P0、CONTEXT、PROJECT_STATUS、
Product/Domain/UI/Frozen UI/Access Control/Execution/V1 DoD、交接第 4 节与开发经验。
契约：conversation.v1、conversation-action.v1、agent-remediation-http.v1、contextual-attachments.v1、
content-lifecycle.v1；S6 contextual/instance 附件记录、S5 CR001/002/RMD001/CLOSURE001/CP3、
Figma U01–U19/G06。上述均为边界来源，本卡不修改。

真实门户、普通会话、操作确认、只读查询和附件的固定说明中文化。
有限命令回执状态另用 userCommandDisplay：等待处理、正在核实、已确认、失败、结果待核实；
未知值及原型名原样回退。completedActionReceipt 仍只接受原始 succeeded，回执成功不表示业务完成。
conversation-runtime 仅固定诊断与拒绝消息显示；主体、入口、轮次、原请求、响应校验、查询投影闭集保持。
纯错误码使用现有 userError 增加中文并保留原码，任意错误正文保持原边界。

保留 owner/entry/generation/offer hash/revision/幂等键、单飞、迟到隔离及当前主体守卫。
准备与确认分离；查询恢复只读取同一回执，未知结果不自动重发。
文件上传与关联仍为两条命令；文件名、字节数、原上下文、actor、修订与恢复键保持。
取消关联保留已保存文件；终态只读，解除关联仍要求创建者关系与独立授权。
业务名称、状态标签、节点名、字段、内容、路由和版本不翻译。

三个 S5 脚本只同步对话的中文定位及回执文字，两个附件脚本只读语法复验。
我的工作页“智能体首页”定位归后续 5C，本卡未提前修改。
conversation-interaction/recovery/attachments 生产逻辑及其已有测试只读回归。
不改布局、CSS、testid、契约、依赖、权限、迁移或执行资格；不启动服务、登录或调用模型。

验证结果、独立审查及原闸门证据记于私有交接；不以脚本语法代替实际浏览器。
NEXT READY：原闸门 PASS 合入后执行 DEMO-5C；连续授权最终到 DEMO-10 合入后停止。

验证：数据诊断 10 红后 99 绿；对话/确认组件 5 红后 8 绿；附件组件 6 红后 11 绿，
连同既有附件 13 项为 24 绿；只读查询 3 红后 6 绿。完整 Web ESLint、TypeScript、
Vitest（163 文件 / 2476 项）、Vite build 通过；五脚本语法、baseline、diff 检查通过。
正确 PYTHONPATH 导入当前工作树，ruff 既有 9 条、mypy 既有 53 条完整前后输出一致。
交叉独立审查与生产 AST 对照确认显示之外的条件、回调、路由和数据边界保持。
限制：未运行实际浏览器、人工视觉、真实集成、服务切换或模型调用；保留既有构建体积警告。
原闸门结果以私有交接和 release/v1 合入标记为准。
