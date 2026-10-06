# V1 剩余工作核对与 Windows → Mac 暂停交接

状态：**PASS_WITH_LIMITATIONS**，仅指本次核对和交接整理。
用户于 2026-10-06 09:45 UTC 要求完成当前阶段后暂停，后续换 MacBook。
本轮授权仅为只读核对、必要的新交接记录及精确本地文档提交；不启动新功能或迁移。

## 交接基点与规则

- 分支：`codex/s5-remediation-real-test-delivery`。
- 本轮起始/最后功能 HEAD：`9a934cace0f6afb0d5b809a9c7659524271a43a4`。
  本文所在后续提交只增加交接文档；准确提交号见 Git 日志和本轮最终汇报。
- 起始暂存区为空，工作区有 42 个既有 dirty 文件。没有 upstream；本地现有 remote-tracking
  refs 最新提交为 `7f53e45`，相对这些 refs 有 155 个本地提交。未 fetch，不能据此断言服务器实时状态。
  本轮没有 push、PR、上传或迁移；新文档提交也仅在本机。
- 依据：`AGENTS.md`、`docs/baseline/README.md`、`CONTEXT.md`、受保护的历史
  `docs/PROJECT_STATUS.md`、`docs/baseline/EXECUTION_PROTOCOL.md`、`docs/baseline/V1_DOD.md`；
  [V1 执行计划](V1-reuse-first-execution-plan.md)、[S6 完整计划](S6-complete-delivery-plan.md)、
  [S6/S7 清单](S6-S7-implementation.md)及下列最新归属记录/源码。
- P0 冻结基线/ADR > P1 正式 Figma > P2 契约 > P3 源码 > P4 测试 > P5 假设。
  历史记录中的早期只读/接线阻塞/恢复失败不能覆盖后来已批准并提交的结果。
  `PROJECT_STATUS.md` 是受保护历史文件，不能用其早期“未开始”抹去现有实现，也不在本轮重写。
- 固定通用 UI、动态 Business、无预置业务模板、AI 不创建全局角色资源、精确装配、
  多入口同 Task/Instance、固定历史版本与当前权限、确认/unknown 核实均保留。
  不改 DSH Core、Figma、公共契约、权限、迁移、依赖或验收门槛。

## 已提交的可恢复工作

这些是局部交付，不等于 S6/S7/V1 完成。所有源码及正式记录均可由当前分支历史恢复。

| 提交 | 已提交结果 | 证据边界 |
| --- | --- | --- |
| S5 系列，见 `S5-business-closure.md`、`S5-remediation-real-test-delivery.md`、`S5-CP3-agent-my-work-verification.md` | CP1–CP5 修复、会话恢复、共享 My Work、TEST 装配与当前权限等 | 局部真实 PG/API 与浏览器回归，非完整三业务系统验收 |
| `487259e`、`7b9363c`、`990bb40` | 处理尝试/租约/围栏/恢复、不可变配置捕获、精确引用与现有处理 journal 接线 | 平台治理成立；没有可用真实 parser/index/retrieval 或 live qualification issuer |
| `740e5d0` | 现有模型配置页面安全引用、维度/预算元数据与失败恢复 | 保存元数据不等于秘密解析、有效预算执行或真实模型连通 |
| `0003584`、`62d5f3a` | Conversation/Instance 上下文附件、Web/H5、当前权限、receipt/unknown 恢复 | 已支持的 txt/md 有界原始文件；不是完整 PDF/DOCX Knowledge 生命周期 |
| `f259770` | 原任务 PG/runner 恢复、归档与逻辑指纹核验 | 恢复测试清理后的空库快照；非生产恢复演练 |
| `9a934ca` | B12/B18 六类完整配置、当前/冻结精确依赖、真实错误/空结果/旧响应隔离 | 只读证据展示；不等于 C5 插件执行 |

最新功能检查见 [C5 页面记录](S6-plugin-page-evidence.md)：前端 512 测试/82 文件、lint/
typecheck/build；七组后端 suite 共 68 项真实隔离 PG + ASGI HTTP；9 组浏览器 transport-double；
29 项 anti-drift + 1 负向自检。浏览器没有真实 SSO，ASGI 不是浏览器 TCP 全链路。
此前 [Instance 附件记录](S6-instance-attachments.md)有 1,577 项适用后端回归，明确排除
四组暂停 provider/model 测试；它不是 `9a934ca` 后重新执行的完整后端结果。
本轮文档交接不重跑这些产品测试，也不把已有截图检查称为人工视觉签收。

## 剩余主链：未实现、待真实验证与外部条件分别保留

下表是工作缺口分类，非以新状态替代 V1 DoD 的正式证据状态。

| 范围 | 尚未完成的功能 | 已有实现但仍待真实验收 | 阻塞条件/归属 |
| --- | --- | --- | --- |
| S6 C1 文档来源处理 | 真实 PDF/DOCX、FAQ/受控网页、格式/容量/来源定位与失败恢复完整链 | File/来源捕获/处理治理已提交 | 合格成熟引擎及全部资源/许可证/安全门禁；网页目的地授权；不能另写本地替代引擎 |
| S6 C2 检索引用 | 真实 Embedding/index/retrieve/cite、质量、旧索引保留、重建与运行 worker | 已有公开适配器、固定 wire codec、配置与拒绝路径 | RAGFlow 未准入；Embedding/模型、费用、凭据引用及数据出域未批准 |
| S6 C3 发布绑定 | Knowledge 测试证据→不可变发布→精确 requirement/Agent 绑定、coverage/validity/access 完整流程 | 通用 Business 绑定/冻结和内容治理存在，不能据此声称 Knowledge 发布完成 | 真实 C1/C2 证据、归属 publication/access 契约；旧冻结哈希不变 |
| S6 C4 附件 | 仍需与完整文档类型和运行 Knowledge 权限串联 | Conversation/Instance 附件已完成局部实现与自动化；真实 SSO/Web/H5/整栈恢复待验 | C1/C2 与身份环境；不把附件自动转为知识或事实 |
| S6 C5 插件 | 泛化 manifest/config 生命周期、权威依赖影响、SLA/Calendar/Notification/Trigger 实际执行 | 配置 DTO/校验、精确引用及 B12/B18 证据展示已实现；既有 duration timer 不是完整 SLA/calendar | 分组归属 CR；先验证冻结 Flowable 公共 timer/calendar 能力；外部发送留给渠道门禁 |
| S6 C6 模型治理 | 安全凭据解析/轮换、有效准入与 tightening policy、预算预留/usage/unknown 对账、协议运行接线 | Registry/Policy、安全页面及资格元数据已有；真实协议/费用/撤销待验 | 四份 provider 草稿保护重叠须明确释放；成熟 gateway 未准入；真实 provider/endpoint/凭据/预算/数据授权 |
| S7 发布与回滚 | 真实 preflight/确认/幂等发布/当前路由/独立回滚授权与恢复；保留旧 Instance/事实/外部效果 | S5 TEST availability 真实存在；`release.ts:21,60` 明确拒绝真实发布，当前仍为 preview | 归属契约与权限/持久化 CR；按既定 S6→模型门禁→S7 顺序；实际 PROD 另行授权 |
| S7 渠道与外部系统 | WeCom/Feishu 真实适配、共享 Interaction 与签名/重放/身份闭环 | Conversation/Task/Instance 共享及受控外部 read/action/callback seam 已有 | 租户/回调 HTTPS/凭据/外部目标与所有者；至少一真实渠道，另一个排除须明确批准，两者仍需共享契约测试 |
| 三业务与 Web/H5 | 完整动态采购、实质不同工单、第三未知 Business 贯通所有必需能力 | S1–S5 局部实现/PG/API/Flowable/Gateway 回归不能替代三条真链 | 先补上述功能；核心冻结后由独立验收人提供第三输入；真实 SSO/外部系统/模型/人工视觉分别验收 |
| 运维与可部署交付 | 统一正式 Web/API/Workers/Gateway/PG/Keycloak/Flowable 镜像、readiness、持久化重启；完整备份恢复/升级回滚/性能容量/安全及镜像留存 | 已有隔离 PG 测试与恢复、版本锁及部分扫描 | Gate A 先通过；合格依赖/完整 SBOM 漏洞处置、内部镜像及运维所有者；首次私有交付前镜像门禁 |

当前总状态保持：**S6 incomplete；S7 NOT_STARTED；Gate A NOT_PASSED；Gate B NOT_STARTED；
GATE-DEP-01 BLOCKED；V1 未完成。** 不汇总完成百分比或给无实测支撑的交付日期。
完整验收须含当前撤权/跨 Business/Service Identity 拒绝、重复与并发命令、丢回执 unknown
先查再重试、故障重启/Outbox 去重恢复、外部副作用对账、旧版本实例和引用不漂移。

## 恢复开发后的优先包建议（未启动）

**优先 C5 通用运行闭环包，不再追加纯 readiness/展示层。** 这直接补工单 DoD 的
SLA/notification/trigger 必需行为，且可在不接 RAGFlow、模型或真实渠道凭据时独立验证。
范围是现有 Business 配置到冻结 Flowable 公共能力、平台 Outbox/Inbox、持久化通知意图的
真实装配；通知意图必须明确为 queued/blocked 等事实，不能冒充外部送达。

启动前将 manifest/config/执行/权限/持久化必要变动合并为一个有边界的 CR，避免逐字段审批。
先做现有 Flowable 公共 API 的可行性确认；若不足，报具体缺口，不私读引擎表、不自造 scheduler、
不顺带引入未准入日历包。此建议既不是现有 CR 的扩权，也不保证所有 calendar 语义已获支持。

该包验收必须一次完成：

1. 两份实质不同、纯配置的 Business 使用同一机制，无业务分支或模板；固定依赖版本，当前权限重新检查。
2. 持久化触发事件/定时 occurrence、SLA 到期与取消、通知意图/失败/重试/收据关联，同一 Task/Instance。
3. 经明确支持的日历/时区规则可确定重放；DST、非工作日、暂停/恢复、旧版本行为都提供断言与真实引擎证据。
4. 隔离 PG + 真实冻结 Flowable、HTTP 和生产 UI Web/H5 路径验证；重启、重复/并发投递、迟到事件、
   当前撤权、跨 Business 拒绝、unknown 回执核实；一个 occurrence 不产生重复 Task/意图。
5. 不调用外部渠道/模型，不虚构送达，不改变 bootstrap；完整相关回归、本地 checkpoint、明确范围退出。
   若只有注册表/页面通过而执行未闭环，不能将此包宣称完成。

其后顺序：成熟引擎/模型安全配置与授权条件落实 → C1/C2/C3 真实链及 C6 →
S7 发布/渠道/外部系统 → Gate A 两条业务 + 核心冻结后的独立第三业务/完整 WebH5 异常矩阵 →
Gate A 通过后 Gate B。可并行准备门禁材料，但本次暂停期间均不启动。

## 最小 CR 草案：CR-S6-READINESS-IDENTITY-001（未批准、未实施）

问题证据：`business/readiness.py:91–99,279–290` 给多个 plugin/credential/channel 引用使用同一
`key` 路径，例如两个插件均为 `configuration/plugins`，一个 Ready、一个 MissingDependency
时当前 API 不能把事实准确归到某个 exact ID/version。`301–303` 仍检查所有 mandatory facts，
**没有证据表明安全 gate 被绕过**。这是可操作诊断正确性缺口，不只是排版；但当前 UI 已诚实
保留原事实和独立引用列表，因此不是立即阻塞交付的安全缺陷，优先级低于 C5 执行主链。

最小建议：只给当前 readiness 中直接来自 exact reference 的 fact 附加可选
`dependency: {kind, resource_id, version, path}`。不改 key/state/detail/mandatory、权限、resolver
或 design/test/production 判定；结构类事实和无已绑定引用的事实不伪造身份。同一路径不同引用
逐项可区分，完全相同的重复引用不伪造新的资源 ID。可与后续归属 C5 CR 合并，不单独先开小包。

建议兼容方案：现有 `GET /v1/businesses/{id}/readiness` 加显式可选
`include_dependency_identity=false`，默认维持旧 wire shape；新页面主动请求才返回附加字段。
旧客户端默认仍读原形状；旧服务器/缺字段时新客户端显示无法逐项定位，不猜测。
`Definition` 为 `extra="forbid"`，旧严格 DTO 客户端对新字段未必兼容，不能声称普遍向后兼容。
必须先验证 opt-in、schema/client 版本和旧调用方矩阵；若不能保持旧响应，改为明确版本化方案再审批。

具体候选文件（均未修改）：

- `apps/api/agent_platform_api/business/readiness.py`：`ReadinessFact` 可选身份/受控序列化和 evaluate 注释；
  `Dependency` 复用。仅 opt-in 当前结果富化。
- `apps/api/agent_platform_api/business/api.py`、`business/service.py`：现有读取路由/服务透传 opt-in；
  freeze 继续旧调用与快照。`contracts/business-modeling.v1.md`：字段、查询参数、授权/兼容说明及 OpenAPI。
- `apps/api/agent_platform_api/business/domain.py` 中 `Definition` 的 closed/frozen 规则保持；
  `persistence/business_repository.py` 是历史快照/哈希验证点，不默认需要修改。
- `apps/web/src/data/business-modeling-contract.ts`：Readiness fact 可选 DTO；
  `business-api.ts`：请求/校验；`business-workspace.ts` 和 `features/BusinessAgentShared.tsx`：
  精确展示映射，必要时复用 `BusinessDependencyEvidence.tsx`。
- 现有 `test_business_readiness.py`、`test_business_http.py`、`test_business_postgres.py` 与相关前端/浏览器测试。

历史兼容硬要求：不扩展 Blueprint，不新增权限/表/迁移，不回填 Frozen，不重算旧 integrity_hash；
当前 freeze 用旧投影。可选字段即使默认 None，也可能被 `model_dump()` 序列化并改变哈希，
所以不能仅靠“字段可选”证明兼容；须以旧快照往返 wire/哈希一致和新 freeze 未受影响的测试证明。
验证两引用同路径一成功一失败、重复/缺身份、当前撤权、旧/新客户端、旧 Frozen 完整性与所有 gate
结果不变。回退关闭新页面 opt-in/移除当前读富化即可，不修改历史资料。

审批依据：[Execution Protocol](../baseline/EXECUTION_PROTOCOL.md) 的
“Before changing any … public Backend Contract … prepare a Change Request and stop for approval.”
以及 AGENTS 冻结公共契约规则。审批对象仅为上述公共 DTO/读取参数兼容变更，不是再次审批整个 S6。
本轮不请求立即批准、不改契约、不实施。

## 三组保护集合：分别核验，不能用新数字替代旧核验

2026-10-06 本轮读取各清单并重新计算 SHA-256：

| 集合 | 权威本地清单/位置 | 结果与意义 |
| --- | --- | --- |
| 原 41 条受保护 dirty 路径 | `.local/s6-instance-attachment-20261005/start.json` 的 `protected`，保留更早来源链 | 41/41 字节一致；包括两份 provider 修改、两份未跟踪协议稿、历史状态/审核/Spike |
| 9 份归档原稿 | 同清单 `archived_originals`；实际在 `.local/s6-generation-20261004/paused-originals/` 下按原相对路径保存 | 9/9 字节一致；这是旧 C0 原稿副本，不能与已接续实现的当前同名源文件混淆 |
| 本轮既有 42 条 dirty | `.local/s6-plugin-page-20261005/start.json` 的 `protected` | 42/42 字节一致；精确集合差仅 `apps/web/tsconfig.tsbuildinfo`，原 41 无缺失 |

新增本文是本轮拥有的唯一文档，不属于上述既有 42 条；提交后这 42 条仍不暂存。
`tsconfig.tsbuildinfo` 是既有生成物，不是新增业务源码、不得为了交接清理它。
9 份归档路径为 `content/__init__.py`、`content/domain.py`、`persistence/content_migrations.py`
（均以 `apps/api/agent_platform_api/` 为前缀）及 `migrations/platform/0050_content_files`、
`0051_knowledge_drafts`、`0052_knowledge_processing` 各自的 `.up.sql`/`.down.sql`。
更早 C0 暂停不意味着当前已批准接续的治理实现需要退回原稿。

既有未提交清单按归属列明；精确逐文件名单及哈希仍以以上 41/42 manifest 为准：

| 未提交组 | 路径 | 数量 |
| --- | --- | --- |
| 暂停模型草稿 | 修改 `apps/api/agent_platform_api/provider_boundary.py`、`provider_http.py`；未跟踪 `deepseek_protocol.py`、`apps/api/tests/test_deepseek_protocol.py` | 4 |
| 历史状态 | 修改 `docs/PROJECT_STATUS.md` | 1 |
| 审核原件 | `docs/reviews/S5-AUDIT-82bdece.md`、`S5-AUDIT-82bdece-MATRIX.csv`；`core-principles-22d3aec-20261003/{REPORT.md,MATRIX.csv,SNAPSHOT.json}` | 5 |
| Spike 任务原件 | `docs/tasks/PHASE3-SPIKE2-dsh-runtime-adapter.md`、`PHASE3-SPIKE3-keycloak-platform-user-casbin.md` | 2 |
| DSH Spike | `spikes/business-capability-dsh-runtime-adapter/` 下现有未跟踪文件 | 9 |
| 身份 Spike | `spikes/identity-access-keycloak-casbin/` 下现有未跟踪文件 | 20 |
| 生成物 | `apps/web/tsconfig.tsbuildinfo` | 1 |

合计 42；未提交内容不随普通 checkout/clone 恢复。后续若迁移须单独获准、逐文件保留并验哈希，
不得 blanket add、覆盖或将含敏感可能性的历史 Spike/本地配置未经检查打包上传。

## 本地证据、备份和机器迁移边界

- 计划入口：本文件 → `V1-reuse-first-execution-plan.md` → `S6-complete-delivery-plan.md` /
  `S6-S7-implementation.md` → 各最新归属 task。模型见 `S6-model-configuration-closure.md`；
  内容见 `S6-content-wiring-closure.md`、`S6-processing-governance.md`、`S6-configured-generation.md`、
  `S6-admission-processing.md`；依赖见 `S6-engine-admission-preflight.md`、`S6-public-image-scout-triage.md`。
- `.local/` 全部为忽略的本机证据，未入 Git；本次没有复制或上传。
  C5：`.local/s6-plugin-page-20261005/` 的 `start.json`、`checkpoint.json`、
  `browser-1791185625193-46e1b3e9/`；anti-drift 见 `.local/frontend-f9-antidrift/` 的
  `2026-10-05T07-32-31-591Z-34088/` 和 `2026-10-05T07-32-39-187Z-22668/`。
- 附件/恢复：`.local/s6-instance-attachment-20261005/`；`pg-backup/manifest.json`、
  `pg-backup/restored.json`、`recovery-completed.json`、`recovery-resume-preflight.json` 和 `pg-preserve.py`。
  `postgres.dump`、`s1_identity_test.dump` 本轮重新 SHA-256 校验均匹配 manifest；两库历史 normalized
  logical hash 均为 `72a27c4312bb8103bb92ff7d884024a720c9d4c21da969133b36d36678299a29`。
  这是空的 post-test 快照，不是当前 live 数据备份；本轮未再次 dump/restore。
- 最后运行证据：2026-10-05 原 `contentclose-20261004-recheck-pg` 与 `…-runner` 已恢复；
  精确 ID/所有权在 `S6-content-wiring-closure.md` 和恢复证据中。PG 使用 tmpfs，不能当作持久卷；
  后续任何关机/迁移前如需要 live 数据，须单独授权并重新核对/备份。
  本轮没有查询 Docker 当前状态、停止旧 Vite、容器或卷，也没有修改 Docker/WSL。
- RAGFlow 下载未完成、未启动、未准入；四个完整公共候选 Valkey/Silo/MySQL/Elasticsearch
  仅有 linux/amd64 获取/Scout 分析。存在待处置 Critical/High；扫描不代表准入。LiteLLM 亦未准入。
  依赖/镜像以 `THIRD_PARTY_MANIFEST.yaml`、`infra/images.lock` 与上述精确资格记录为准，不猜 digest。
- MacBook 的型号/芯片/OS/资源尚未知。Apple Silicon 上现有 linux/amd64 镜像的模拟执行、
  instruction set、性能/内存/持久化兼容性均未验证；不能宣称现有 digest 为原生 arm64。
  arm64 artifact 若不同，须重新核验 provenance/锁/许可/契约与性能，不静默换 tag。
  DSH Gateway 及其余 Linux 工件也须逐项核对，不因 PG 可运行就推断整栈兼容。
- 工具版本只从现有 manifest/locks 读取：根 `package.json` Node 24.13.0、pnpm 10.28.2，
  `apps/api/pyproject.toml` Python 3.12.7；包锁/镜像锁一并保留。此次不安装或升级。
  Windows `.venv`、`node_modules`、浏览器二进制/缓存不是已验证 Mac 工件。
  C5 browser harness 明确使用 `msedge`；Mac 对浏览器路径/安装、PowerShell 工具、端口与挂载的适配待验证。
- 不复制 `.env`、Token、凭据、Docker 登录/系统配置；不复制整份 `.local` 或整个用户目录。
  未来只按授权的安全迁移方案选择源码历史、逐项未提交工作、非敏感证据及必要备份，另行配置秘密引用。
  本轮没有 bundle/archive、迁移通道、目标机器操作或上传；GitHub 不能被假定持有这些本地提交与文件。

## 本轮验证、限制及停止点

本轮范围只有这一份新文档；核对 Git 状态/提交、源码与正式计划、41+9+42 哈希、两份归档哈希。
文档执行 baseline validator、相对链接/清单检查及 staged whitespace/full diff 检查；最终结果见提交汇报。
未重跑产品测试、浏览器、真实引擎/SSO/模型/渠道或 Docker 健康检查。没有改变任何 gate/依赖状态。
没有发现需要本轮实施的 P0 冲突；旧历史记录按后续归属记录解释，原件未改。

**到此暂停。** 等用户安排 Mac 环境并明确迁移范围/方式后，先做目标机只读能力核验和保护清单对账，
确认源码提交、未提交 42 路径及 9 原稿均有安全保留，再提出既定 C5 主链包的具体 CR/执行边界。
本文件不授权迁移、安装、拉镜像、真实调用或自动启动下一阶段。
