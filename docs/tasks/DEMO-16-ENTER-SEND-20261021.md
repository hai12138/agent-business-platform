# DEMO-16 — 对话输入框回车发送

Human 于 2026-10-21 要求创建业务和成品对话输入框支持回车发送。
TASK: DEMO-16；STATUS: PASS_WITH_LIMITATIONS（实现检查及合入/部署结果见任务交接）。
分支 `codex/demo-enter-send-20261021`，基点 `release/v1` @ `3eaa1b3`。

仅 BusinessWorkspace 的补充说明，以及真实/预览成品对话（含共享 H5）的消息输入框接入
共享键盘处理：Enter 使用原发送按钮提交，Shift+Enter 换行。中文组合输入及兼容的
229 键码不会发送；长按重复不会再次提交，其他修饰键保留原行为。
复用原表单原生校验和现有发送条件；空白、禁用、只读、忙碌、未知结果、模型资格和
会话恢复期不能经快捷键绕过。发送消息仍不等于确认业务动作；不触碰审批或动态业务表单。

依据：AGENTS、canonical README / Product / UI / Frozen UI / Execution / V1 DoD、
AUTOPILOT、交接 §4、开发经验及正式前端映射 B02 / Conversation。来源顺序保持
P0 > P1 > P2 > P3 > P4 > P5。保留主树既有未跟踪路径及各 node_modules 链接；
不改合同、权限、数据、依赖、服务端、会话规则、Figma 或原闸门。

验证：快捷键与阻断条件回归、隔离浏览器原生提交/换行/组合输入/必填校验，
原 gate 的完整 Web lint/typecheck/test/build 与后端既有失败基线比较。
只做必要本地 Web 部署和健康核验；真实模型/业务发送与 Human 视觉确认不冒充已验证。
完成本卡后停止，不追加无关修复。
