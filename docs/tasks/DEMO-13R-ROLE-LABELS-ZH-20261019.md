# DEMO-13R — 补齐两条已核实角色中文显示

TASK: DEMO-13R；STATUS: PASS_WITH_LIMITATIONS（实现与定向检查完成，原闸门及本地部署结果记入私有交接）。
Human 2026-10-19 明确要求修复 DEMO-14R 验收时发现的两条英文残留；沿用已授权的检查、PASS 合入和最小本地 Web 部署。
BRANCH: `codex/demo-role-labels-remaining-zh-20261019`，基点 `release/v1` @ `aafcc9d`。

## 来源与范围

遵守 AGENTS、canonical README、CONTEXT、PROJECT_STATUS、Execution/UI/Frozen UI/Access Control/V1 DoD、
AUTOPILOT、交接 §4、DEV-PITFALLS、DEMO-13、Figma O10/O14 映射、角色目录契约和中文术语表。
来源顺序 P0 > P1 > P2 > P3 > P4 > P5；原有未跟踪路径、其他工作树、依赖链接和私有服务配置均受保护。
实施前冻结私有计划和五路径 allowed；本卡不扩大 DEMO-14 账号权限或人工验收范围。

真实页面只读核对的两条角色与创建来源一致：

- 指定模型密钥与测试角色：来源为 `S6-model-key-scope-20261011.md` 记载的已批准有限操作及其私有创建证据。
  按通用 `local-model-key-<八位小写十六进制>-admin` 完整编码、完整英文名称与说明共同匹配；不提交真实目标后缀或角色/用户标识。
  中文说明保留一名人员、一个测试环境模型、四项操作及供应商运行/预算/数据出站/其他凭据权限排除项。
- 部署超级管理员：来源为 `apps/api/agent_platform_api/persistence/installation_admin.py` 的固定创建文案。
  精确匹配 `installation_super_admin`、原中文名称和完整英文说明，只翻译说明，保留明确拒绝、所有者约束和执行安全含义。

只扩展已有显示映射；仍限定 API 来源的平台角色。目录、详情、搜索、只读表单及精细策略标题沿用现有调用。
其他编码、不同名称/说明、业务角色、预览数据保持原文；角色对象、编码、请求载荷、生命周期及授权均不改变。
无后端、合同、权限、迁移、依赖、布局、路由或 Figma 变更；真实角色记录不回写。

## 验证与交接

在旧实现上先添加失败回归：新增两条合成预设、另一合法虚构后缀、错误长度/非十六进制/大小写/前后缀/尾换行负例；
保留全部旧断言，复用自定义文案/目录/source 拒绝矩阵。真实组件覆盖目录与详情中文、中英文及编码搜索、
只读表单、精细策略标题和原始生命周期请求；不触发真实写入。
原闸门承担完整 Web lint/typecheck/test/build、baseline 及后端既有失败精确对照；真实服务、源码来源及页面结果另记私有交接。
自动检查或模型浏览器观察不代替 Human 视觉确认。仅原 gate PASS 才合入；NEEDS_DECISION 按原流程停止。
旧实现复现 5 项目标失败、22 项原有通过；修复后定向三文件 34 项通过，baseline 和 diff 检查通过。
新增精细策略显示断言按现有组件的“名称、原 ID、策略版本”完整结构校正；原断言均保留。
NEXT READY：完成本卡检查、合入和已授权最小 Web 部署后停止，不自动推进其他卡。
