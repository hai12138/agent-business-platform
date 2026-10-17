# DEMO-5C — 共享运行与任务中文化

TASK：DEMO-5C；STATUS：PASS_WITH_LIMITATIONS；分支：codex/demo-user-runtime-zh-20261018。
基点 release/v1 @ 08fa93b。依据 [DEMO-5 拆卡记录](DEMO-5-USER-ZH-SPLIT-20261018.md)、
[连续模式 1A](RELEASE-V1-AUTOPILOT.md)、[演示准备](DEMO-PREP-20261020.md) 和
[中文术语表](../frontend/ZH-CN-GLOSSARY.md)。冻结 19 个候选路径，原 18 路径加余量内的
frontend-s5-runtime-browser.cjs，用于同步我的工作页“智能体首页”定位。

沿用 AGENTS、P0 README、CONTEXT、PROJECT_STATUS、Product/Domain/Architecture/Access Control/
UI/Frozen UI/Execution/V1 DoD、交接第 4 节与开发经验；读取 workflow-runtime.v1、
runtime-dispatch-admission.v1、S3-workflow-runtime 当前 CP5/CP6、S5 CR001/002/RMD001/CLOSURE001/CP3、
Figma U01–U19/G06 和当前 DTO、生命周期与事件来源。上述契约、批准边界均不修改。

共享我的工作、运行实例、时间线、任务办理、测试调试的固定标题、说明与提示中文化。
原 13 个运行状态译法保留；仅增强查表的 own-property 未知回退，并按上下文区分平台事件、
节点类型、诊断范围与恢复建议。事件 outcome、参与人 outcome、业务状态标签、节点名、
字段/选项/内容/ID/版本是原业务事实，不使用平台词表改写。
恢复提示中的重新读取与核对已有结果只表示读取，不增加重发、修复或对账写入按钮。
错误码保留原码并配中文；任意原有错误句保留，异常对象与 HTTP 分类分支不变。

原 Status(runtimeLabel(raw)) 状态颜色链保持；命令回执继续按 raw state 使用原颜色。
回执成功、流程结束、任务完成均不推断业务成功。固定测试环境运行不表示生产就绪。
当前主体、generation、修订/版本、原请求、显式确认、单飞、迟到隔离、未知锁和读取恢复保持。
全局/智能体/H5 复用原任务与实例；路由、query/view/business/configuration 参数保持。
workflow-runtime 数据逻辑仅一个固定诊断句中文化，原 TEST/admin_test 字段不变。
两个浏览器脚本同步既有确认框和首页定位，remediation 脚本只读语法回归。

保护主仓库既有未跟踪、W04、旧 Web 镜像、其他工作树与依赖链接；不改 CSS、布局、testid、
权限、公共契约、依赖、迁移、Figma 或执行资格；无服务切换、实际模型调用或登录。
验证、独立审查和原闸门结果见私有交接。实际浏览器、人工视觉与真实集成未运行。
NEXT READY：原闸门 PASS 合入后执行 DEMO-6 拆卡规划；最终 DEMO-10 合入后停止。

验证：首页/数据 6 红后 15 绿；共享运行与标签 8 红后 10 绿；测试入口 2 红后 11 绿；
运行交互含既有读取 4 例最终 19 绿（先红后绿及错误码格式修正红绿证据均保留）。
完整 Web ESLint、TypeScript、Vitest（168 文件 / 2520 项）、Vite build 通过。
三脚本语法、baseline、diff 通过；当前 PYTHONPATH 导入已核实，ruff 9 条、mypy 53 条既有诊断
完整前后逐字一致。独立审查、生产显示归一 AST 与交互属性比对通过。
限制：既有构建体积警告；浏览器、人工视觉、真实集成未运行，不据自动检查宣称已验收。
