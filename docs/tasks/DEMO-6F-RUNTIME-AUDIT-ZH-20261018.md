# DEMO-6F — 运行诊断与审计中文显示

TASK: DEMO-6F。STATUS: PASS_WITH_LIMITATIONS。
BRANCH: codex/demo-runtime-audit-zh-20261018。基点：release/v1 a2d4c4c。
COMMITS: 本卡检查点提交；原闸门与合入记录见私有交接。

SOURCES: AGENTS、baseline README、CONTEXT、PROJECT_STATUS、P0产品/领域/架构/权限/UI/Frozen/执行/V1DoD；AUTOPILOT1A、DEMO-PREP、DEMO6拆卡F、术语及开发经验；workflow-runtime、runtime-dispatch-admission、enterprise-capability、capability-management、platform-events、business-modeling.v3；S3/S4批准与验收、F9 R/S及当前映射。

FILES: 五个预览运行/任务/回调/审计组件，admin-display、runtime、三个测试及本记录，共11条实际路径，12条冻结清单；f9-runtime.test.ts只复跑。角色与成员段、真实Runtime组件、其他工作树、依赖及私有证据保护。

RULES: 固定中文文字和有限末端标签；流程/集成状态与业务状态分离；审计结果/环境选项显式保留原value，导出字段键、任意事件/用户/JSON、ID/版本与持久化阶段证据不改。凭据仍隐藏，权限/确认/顺序/签名/原子提交/隔离和重复回传保持；合成预览不声明真实回调。runtime仅替换新证据的一句固定detail。

VALIDATION: 7个目标失败回归转绿；4文件42项定向测试通过；全量eslint、tsc、176文件2640项Vitest、构建通过；baseline与diff检查通过。后端当前模块正确导入；ruff9条、mypy53条既有问题完整前后输出相同。AST比较191个条件、249个关键属性、15个服务调用保持；两组新增原value已审查。角色/成员段及runtime除固定文字外逐字一致。根执行会话已完整审查修改及新增测试。

CONFLICTS: 无。
LIMITATIONS: 未运行浏览器、Human视觉确认、服务、登录、真实回调、导出、生产部署或模型调用；保留既有bundle警告。无独立评审完成声明。
NEXT READY: 原闸门PASS合入后DEMO-6G，按连续授权继续至DEMO-10。
