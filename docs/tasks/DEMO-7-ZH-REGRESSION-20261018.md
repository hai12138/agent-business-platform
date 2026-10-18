# DEMO-7 — 中文界面防回退

TASK: DEMO-7。STATUS: PASS_WITH_LIMITATIONS。
BRANCH: codex/demo-zh-regression-20261018。基点 release/v1 17770da。
COMMITS: 本卡检查点；原闸门及合入另记私有交接。

SOURCES: AGENTS、baseline README、CONTEXT、PROJECT_STATUS、P0/UI/Frozen/执行/V1DoD、AUTOPILOT1A、DEMO-PREP7、ZH-CN-GLOSSARY、私有范围预审及当前代码/已批准TypeScript依赖。
FILES: ui/zh-cn-regression.test.ts 与本记录；无生产源码或依赖改动。
RULES: 从已批准术语表读取英文项；使用现有TypeScript AST检查所有非测试TSX的JSX文本、placeholder/aria-label/title及直接显示字符串、条件分支、逻辑表达式与模板静态段。精确品牌和语法明确的命名空间标识保留；不读取运行时用户内容、不改变协议值，不设整文件豁免。
VALIDATION: 107个生产TSX预扫描零残留；新Vitest四组覆盖全部术语负例、显示位置/分支/模板、品牌与技术标识及真实源码扫描。完整eslint/tsc/179文件2652项Vitest/build、baseline/diff通过；正确后端import，ruff9/mypy53完整前后相同。首次tsc发现项目未启用Node类型，改用现有Vite raw/glob加载，无新增依赖/配置。根执行会话完整审查。
CONFLICTS: 无。
LIMITATIONS: 静态测试不追踪跨变量数据流，不覆盖任意远端/持久化文字，不等于浏览器或Human视觉验收；保留bundle警告。
NEXT READY: 原gatePASS合入；DEMO-8没有截图后置且不标完成；编写私有DEMO-9，再完成DEMO-10后停。
