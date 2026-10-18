# DEMO-12 — 模型连接状态回显

TASK: DEMO-12；STATUS: PASS_WITH_LIMITATIONS（实现与自动检查完成；浏览器及真实部署/人工验收待执行）。
BRANCH: `codex/demo-model-connection-status-20261018`，基点 `release/v1` @ `ebc1612`。
依据：Human 2026-10-18 反馈测试连接通过仍显示未测试；[AUTOPILOT](RELEASE-V1-AUTOPILOT.md) 的彩排问题自动卡流程；[CR-S6-MODEL-FORM-002](CR-S6-MODEL-FORM-002.md)、[模型配置契约](../../contracts/model-configuration.v2.md)。

## 来源与边界

已读 AGENTS、canonical README、CONTEXT、PROJECT_STATUS、执行协议/交接、UI/Frozen UI/Architecture 及相关 Product/Domain/DoD、模型配置 CR/实现/契约、Figma 实施映射 80–81、DEV-PITFALLS、DEMO-4B。遵守 P0 > P1 > P2 > P3 > P4 > P5。
原 checkout 未跟踪路径、其他工作树、依赖链接、私有运行镜像与服务均保护；实施前私有计划和八路径 allowed 已冻结。

根因：真实注册表适配器按元数据草稿写入固定 unverified，而表单独立读取 qualification。元数据契约要求保持未验证草稿含义；列表不能据此推断未曾连接测试，刷新元数据也不能纠正显示。

只给既有列表/详情接入现有 qualification GET。复用严格模型 ID/修订/凭据代次解析，最多四路只读并发，取消会话结果丢弃。逐项失败显示读取失败，不退回未测试或旧通过。表单有效回读通知父级重读；保存/撤销沿用修订刷新。同会话中的新确认开始即撤下旧通过；响应丢失/损坏保持结果未知，页面内导航离开再进入仍复用精确尝试记录。关闭表单后的列表读取也须匹配新测试；重新加载可解除纯读取失败，不解除未知确认锁。
真实连接通过、模拟通过、未测试、进行中、失败、受阻和未知分别显示；列表、详情、筛选、统计及最近检测同源。统计不把模拟证据当真实通过；读取不全时不报告完整数量。连接事实与当前业务资格分开，详情保留服务端限制说明。
能力标签仍无未取得的能力证据，metadata/disabled 语义保持；不改协议、后端、权限、契约、迁移、依赖、Figma、CSS、路由或入口。测试确认/单飞/未知结果锁及只读轮询保持，没有真实模型调用。

## 验证与交接

- 红绿回归：先复现父级没有回读通知、未知确认仍旧通过和覆盖缺失，再验证修复。两份相关测试共 77 项通过（原 52 项保留，新增 25 项）。覆盖真实/模拟、业务受阻、精确修订/代次、读取失败、有限并发、晚到会话、重进页面、单次确认与无隐式重试。
- Web 全量 ESLint、TypeScript、Vitest（179 文件 / 2680 项）、Vite build 通过；既有中文/导航/基线回归包含在全量 Vitest 内。build 仍提示既有大分块警告。
- `python3 tools/validate_baseline.py`、`git diff --check` 通过。ruff 9 条、mypy 53 条存量错误与同基点发布线输出逐字一致，无新增失败。
- 私有单文件合成页面构建通过；浏览器安全策略拒绝 `file://` 打开，未绕过，故无浏览器交互/视觉通过声明。既有需要运行服务的浏览器脚本、全量 pytest/数据库集成、真实模型调用均未运行；保留给闸门评审和 Human。
- 本卡八个路径；后端、公开契约、CSS、依赖及现有服务均未改。私有计划、红绿证据和完整交接另存，不提交。冲突：无。
NEXT READY: 本卡本地提交后按原闸门 check；合入和本地 Web 切换后由 Human 核对真实模型记录。本卡不自动切换服务或开始下一张卡。
