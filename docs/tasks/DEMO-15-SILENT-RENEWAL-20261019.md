# DEMO-15 — 无感续期执行记录

TASK: DEMO-15P；STATUS: PASS_WITH_LIMITATIONS（批准范围与拆卡已记录，实现、闸门及部署待完成）。
Human 2026-10-19 批准方案 A，授权实现、对应 check、通过后合入及最小本地部署。
精确边界见 [批准 CR](CR-DEMO-15-SILENT-RENEWAL-001.md)。
P 卡分支 `codex/demo-silent-renewal-contract-20261019`，基点 `release/v1` @ `070c859`。

## 来源与受保护状态

遵守 AGENTS、canonical README、CONTEXT、PROJECT_STATUS、AUTOPILOT、交接 §4、DEV-PITFALLS、
Access/Architecture/UI/Frozen UI/Execution/V1 DoD、ADR 0003/0004、access contract、前端认证约定及旧 SSO/logout 记录。
顺序 P0 > P1 > P2 > P3 > P4 > P5。主 checkout 原未跟踪路径、其他工作树、依赖链接、私有 gate/demo、
既有部署凭据和不可改写的历史证据均受保护。P 卡实施前冻结私有计划及七路径 allowed。

## 执行卡与停止条件

| 卡 | 范围 | 主要证据 |
| --- | --- | --- |
| DEMO-15P | 记录批准 CR、owning 基线、前端约定及队列 | 文档审查、baseline、原 gate |
| DEMO-15A | 区分凭证轮换与身份变化，隔离旧 401 | 原失败复现、同/异会话竞态、现有断言 |
| DEMO-15B | 私有内存续期、单飞、期限、同 Human 核验 | 合成 transport/假时钟、失败与 logout 隔离 |
| DEMO-15C | OIDC/Gate 接入及失败停留、普通输入/秘密清理 | 页面状态、后台恢复、无写入、实际身份切换 |
| DEMO-15D | 跨多个周期的合成浏览器回归及整体验证 | 输入/光标/弹窗保留、失效提示、URL/存储检查 |
| DEMO-15R | 最小本地 Web 部署及真实观察 | 来源/健康/回退、两次有效期、无凭证提取 |

每卡开始前独立冻结 allowed；预计超过约 8 文件或 300 行先细分并登记，不扩大已开始卡的清单。
连续按依赖顺序执行，前卡未合入不开始后卡。原 gate PASS 才按已授权流程合入；
NEEDS_DECISION 立即停止，不能凭本 CR 自行 --confirm。保留所有失败与基线证据，不修改闸门。
新存储、IdP 设置、依赖、权限、受保护重叠或无法遵守秘密清理要求时停止。

## P 卡内容与后续验收

本卡只更新七份文档，未改产品实现或运行配置。旧 logout CR 的内存 ID-token hint 限制保留；
新例外仅是获批准的内存 refresh 与自然到期提示。真正身份变化继续清旧草稿，普通续期不代表身份变化。
未运行实现测试不得声称无感续期已工作；未本地部署不得声称当前页面已修复。
P 卡检查、提交与原 gate 结果留在私有交接；完整验收矩阵、兼容性及回滚见批准 CR。
NEXT READY：P 卡原闸门及合入；随后依序实现 A/B/C/D/R。当前真实浏览器不自动刷新或导航。
