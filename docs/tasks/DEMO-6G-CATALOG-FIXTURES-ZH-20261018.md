# DEMO-6G — 通用目录与剩余种子中文显示

TASK: DEMO-6G。STATUS: PASS_WITH_LIMITATIONS。
BRANCH: codex/demo-catalog-fixtures-zh-20261018。基点 release/v1 fafd121。
COMMITS: 本卡检查点；原闸门/合入提交另记私有交接。

SOURCES: AGENTS/README/CONTEXT/PROJECT_STATUS及P0产品、领域、架构、权限、UI/Frozen、执行、V1DoD；AUTOPILOT1A、DEMO6拆卡G、DEMO-PREP、术语、交接4与开发经验；business-modeling v1/v2及既有发布服务边界；F9 G/O/L与当前映射。

FILES: Catalog/config、System登录段、admin-display、publication/service、五个fixture、六个测试、共享浏览器脚本及本记录，19实际路径/21冻结路径。mock-publication.test.ts与frontend-qa.cjs仅复跑。

RULES: 目录模块/字段有限末端映射；下拉原value、只读字段属性、任意输入、状态比较、发布/新修订保护不改，徽标沿用原值色调。目录配置的所有键、选项、必填、只读、路由和初始状态逐项一致。System模型段逐字保持。服务只译固定诊断，不改code或执行路径。种子只改明确显示文字，原ID/授权/Schema/契约/凭据引用/数值/状态保持；既有存储不迁移，不改快照捕获逻辑。新增种子生成的快照包含其自身新文字，不改已保存快照。

VALIDATION: 9项目标失败回归及1项只读主体失败回归转绿；全量eslint、tsc、178文件2648项Vitest、构建通过。两浏览器脚本node语法、baseline、diff通过。后端当前模块导入正确，ruff9/mypy53完整前后输出相同。AST核对274条件、151关键属性及3调用一致；显式原option value、两个Status末端Badge、只读value与反馈onSubmit固定文字另逐项审查。完整源码/新增测试/脚本diff已由根执行会话审查。

CONFLICTS: 无。
LIMITATIONS: 未运行浏览器/Human视觉、登录、服务、真实发布、模型/企业调用；既有bundle警告保留。没有独立评审完成声明。
NEXT READY: 原gate PASS合入后DEMO-7；8待截图后置；私有9及10按连续授权完成后停。
