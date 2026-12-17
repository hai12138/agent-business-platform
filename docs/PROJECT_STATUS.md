# Project Status

## 完整版功能缺口与开发计划 — 2026-12-14

《用户功能手册》《硬件配置建议》（`docs/manual/`）按用户要求以完整版形态编写。下列功能文档已描述、1.2.0 尚未实现，按优先级排列；每项实施前先出变更请求，经用户确认后执行。

**P1：公有云 20 并发与 V1 必需项**

1. **并发可配置与压测**：智能体对话目前固定最多 4 轮并行（`tools/local_runtime/serve.py` 的 `agent-session` 线程池），问数、办理确认、测试、提醒等后台任务在同一进程里依次处理。改为并行数可配置（默认 ≥ 20）、后台任务并行，核对数据库连接上限，按 `docs/manual/hardware.md` 第 6 节模拟 20 人同时提问压测。
2. **企业微信 / 飞书渠道**：新增渠道类型、凭据加密保存并下拉选择（原计划第 5 项）、回调地址、人员「渠道身份」关联、确认卡片 / 回复“确认”、新待办 / 即将超时 / 已超时提醒推送。V1 要求至少一个真实对接（`PRODUCT_BASELINE.md`）。
3. **知识检索调用重排模型**：`content/execution_retrieval.py` 目前发送 `rerank_id: ""`；改为使用知识库或默认的重排模型，并经统一模型网关调用。
4. **页面旧说法修正**：批量导入提示“导入的人员将拥有平台全部管理权限”（实际为普通成员，`PeopleImport.tsx`）；生成测试版本提示“生产发布仍需单独审批”（`BusinessWizardSteps.tsx`）；办理时限窗口称不会提醒（实际会提醒）。

**P2：使用体验**

5. **知识库向量模型可更换**：在模型配置中更换，自动用新模型重建全部知识库索引（目前启用后不能在页面上更换）。
6. **测试数据清理**：“一键发布全部能力”及测试产生的流程、待办和测试数据可在「业务测试」中清理。
7. **微信 ClawBot**：收发图片和文件（附件交给智能体、智能体回传 Word 等文件）；处理期间显示“正在输入”，与原计划第 1 项的回复速度优化合并。
8. **H5 二维码**：发布向导目前提示“H5 二维码需要获准的二维码依赖”；`qrcode 1.5.4` 已用于微信开通码，核对依赖基线后复用。
9. **回归测试真实执行**：「测试评估 → 回归测试」目前为模拟预览；改为对候选版本真实执行查询、业务操作只记录，结果作为发布预检证据。

**P3：主力机版 / 大型机版**

10. **备用模型与繁忙分流**：默认模型各用途与每个智能体可设备用模型，主模型不可用或超时自动切换；本地模型繁忙时按策略分流到云端；均受数据出域与敏感字段规则约束。
11. **更多数据源**：MySQL、SQL Server、Oracle（目前只支持 PostgreSQL）。
12. **知识库文件格式**：Excel、PPT、图片文字识别（目前 TXT / Markdown / PDF / DOCX）；先核实知识引擎实际支持的解析格式。
13. **国产 ARM 服务器实机验证**：ARM64 安装包目前只在 ARM64 Docker 环境冒烟测试。

## CR-BUILD-FROM-CLONE 已实现 — 2026-12-11

预编译文件已提交到 `infra/deploy/artifacts/`，Python wheel 打包时从 PyPI 下载并校验；`tools/release/build.sh`（Windows 经 WSL，`build.ps1`）一条命令打全量包和补丁包；Windows 部署文档并入 `docs/deploy/README.md`，打包文档见 `docs/deploy/BUILD.md`。详见 `docs/tasks/CR-BUILD-FROM-CLONE-20261211.md` 结果一节。

## CR-DEPLOY-WINDOWS 已实现（待 Windows 实机验证）— 2026-12-11

Windows 10/11 离线部署入口 `abp.ps1`（在专用 WSL 发行版 `abp` 里运行同一个 `abp`，默认安装到 `D:\abp`）、`abp` 的 compose 发布目录修正、`docs/deploy/README.md` 的 Windows 一节 已落地；本机只做了 PowerShell 语法和逻辑测试，实机安装待用户在 Windows 上完成并反馈。详见 `docs/tasks/CR-DEPLOY-WINDOWS-20261211.md` 结果一节。

## CR-MODEL-SIMPLIFY-PATCH 已实现 — 2026-12-11

保存模型即自动批准（价格可选、0 = 只统计用量、批准不设到期）、模型删除（撤销并销毁密钥，保留历史标记）、增量补丁包（只含新增镜像层，按层列表校验，第三方镜像按层指纹校验）已落地，并在本机 `--http` 演练（补丁升级 / 回滚 / 缺层与基础版本不符被拒绝；添加模型不再有批准步骤；删除被默认模型拒绝与成功）。详见 `docs/tasks/CR-MODEL-SIMPLIFY-PATCH-20261211.md` 结果一节。x86 补丁升级与真实服务器尚未验证。

## CR-OFFLINE-DEPLOY 已实现 — 2026-12-10

知识库默认启用（安装时准备知识引擎，模型配置页按钮完成启用）、`abp install --http`、内网模型地址策略、七个服务的重启策略已落地并在本机演练（HTTP 安装、浏览器非安全上下文登录、内网假向量模型启用、知识库处理与检索）。详见 `docs/tasks/CR-OFFLINE-DEPLOY-20261210.md` 结果一节。x86 实机与内网 HTTPS 自签证书仍待验证。

## CR-AGENT-OPENAI-COMPATIBLE 已实现 — 2026-12-10

智能体对话（含知识问答与访客对话）支持 OpenAI 兼容的 Chat 模型（vLLM、Ollama、百炼兼容模式等），内网 http 可用；DeepSeek 官方接口行为不变。详见 `docs/tasks/CR-AGENT-OPENAI-COMPATIBLE-20261210.md` 结果一节。

## 后续计划 — 2026-12-08

每项先出设计或变更请求，经用户确认后实施。2026-12-09 用户决定：当前完成 0–4，5、6 暂缓。
并行安排：1（定时实测）、2（部署，主要是 infra 与启动入口）、3（环境简化，应用代码）同时进行；4 先出设计，
实施排在 3 的入口与发布中心部分之后，实测依赖 2 提供的公网 HTTPS。

0. **自动测试与一键修复的可靠性**（[CR-ROUTING-EVAL-RELIABILITY](tasks/CR-ROUTING-EVAL-RELIABILITY-20261209.md)）：已完成（`c7d01806`），修订 14 通过率 95% 并发布。
1. **微信 ClawBot 收尾**（[CR-CHANNEL-CLAWBOT](tasks/CR-CHANNEL-CLAWBOT-20261208.md)）：2026-12-09 运行环境实测通过——门户扫码绑定（新微信）、指令与切换智能体、
   微信里问答与问数（“本月按状态统计”得到真实统计并整理成文字），回复约 8–17 秒。待办：
   - **回复速度**：用户反馈偏慢。方向：收到消息后先发“正在处理”或使用 `sendtyping` 输入状态；缩短轮询间隔（现 1.5 秒）；模型耗时与网页端相同，属主要部分。
   - 超过 24 小时后的推送已实测（12-09 15:50 / 15:52，带令牌与不带令牌均被拒 `ret=-2`，见 CR 第 75 行）；微信里发起业务并回复“确认”、新待办与超时提醒推送、无权限与解绑拒绝的实测。
   - 第 6 步：图片、语音、文件收发（包括把整理好的内容以 Word 等文件发回微信）。
   - 开通码与“微信内直接打开绑定码”待公网部署后实测。
   - 本地站内的测试实例通知（约 344 条“新待办”与 admin_test 的“节点完成”）：用户决定本地环境不处理。
2. **容器化一键部署到服务器（x86_64 与 arm64）**（[CR-DEPLOY-CONTAINER](tasks/CR-DEPLOY-CONTAINER-20261209.md)，2026-12-09 批准，进行中）：
   - 已完成（本机独立项目演练）：D0 演练；D1 平台 / 网页镜像与镜像锁；D2a–D2d 容器启动入口、内部 TLS、Keycloak 内部地址与初始化（领域 `abp`、内置管理员、登录主题）、
     运行时网页配置、可重复执行的迁移、断网 DSH 沙箱、后台任务与网关；D3 `abp` 命令（安装 / 更新 / 失败自动回滚 / 手动回滚 / 备份 / 恢复 / 换证书 / 清理）；
     D4 离线完整包（约 790 MB）与更新包（约 240 MB），x86_64 与 arm64；部署说明 [docs/deploy/README.md](deploy/README.md)。
   - 待做：D2e 知识引擎（RAGFlow 等）与浏览器沙箱进安装包（需把本机 Docker 内存调到 16 GB）；自动申请证书与 x86 镜像需在真实服务器验证；
     用新标签方式重跑一次全新安装。
   - 原计划说明：
   - 现状：PostgreSQL、Keycloak、Flowable 等依赖已有 compose（`infra/compose*.yaml`，另有 arm64 开发用镜像锁）；平台 API、Worker、Web 仍由本机启动器
     （`start-platform.sh`、`tools/local_runtime`）在宿主机运行，部署靠本机构建模式 `apply`。
   - 目标：API / Worker / Web 构建为多架构镜像（x86_64 与 arm64），一份 compose 起全部服务；首次安装、迁移、升级与回滚一条命令完成；
     镜像按架构锁定摘要；密钥与配置在部署时注入、不进镜像；对外地址（含 `PLATFORM_PUBLIC_BASE_URL`）、证书与统一登录可配置。
   - 需确认：知识引擎、浏览器沙箱、模型网关等组件的 arm64 可用性；冻结依赖（Flowable、Keycloak 等）的多架构镜像摘要需按
     `docs/baseline/DEPENDENCY_BASELINE.md` 记录；属于正式环境部署（6B）的一部分。
3. **取消测试环境与生产环境的区分**（[CR-SINGLE-ENVIRONMENT](tasks/CR-SINGLE-ENVIRONMENT-20261209.md)）：**已完成**（S1–S4，`b8833920`、`ecf65734`、`23520da6`、`c1c77256`，已部署）。旧的演示发布页（`ReleaseWorkspace`，仅演示模式可达）留到清理项。原计划说明：
   - 现状：环境值 `TEST` / `PROD` 贯穿发布中心（候选、预检、提升、按环境的渠道绑定）、智能体测试入口与可用性、出域与能力调用、
     多张表的约束（约 35 个迁移含 `TEST` 约束，后端约 130 个模块、前端约 80 个文件涉及）。
   - 目标：平台只有一种运行环境；去掉“测试 / 生产”的选择、提升与重复配置；页面不再区分测试入口与正式入口。
   - 约束：属于冻结的产品与架构规则，须先提交变更请求；已有记录、校验值与历史版本不改写（只读兼容），新数据统一为一种环境；
     分批迁移并保持已发布智能体、对话、问数与知识可用。
4. **对外开放给非企业人员（访客）**：**已完成并在本地实测通过**（迁移 0150–0152；只装配公开知识库的智能体可冻结、启用、发布公开链接；未登录访客在 `/visit/<链接>` 提问得到引用公开知识的回答；停用链接、取消知识库公开后拒绝；系统访客用户不出现在人员列表）。原计划说明：（[设计](tasks/DESIGN-EXTERNAL-VISITOR-20261209.md)、[CR-EXTERNAL-VISITOR](tasks/CR-EXTERNAL-VISITOR-20261209.md)，2026-12-09 批准：不设限额、不做人机验证、保存 30 天、不做留资，其他组织的人按访客处理）：单独的变更请求。平台内其他组织的人只适合不碰业务数据的智能体（如只用知识库问答）；平台外访客需要新增“访客身份”，
   只能使用公开知识、不能办理业务和查数据、不推送提醒，并考虑防刷与频率、模型调用费用与内容出域；做成智能体级的明确开关，而不是渠道勾选项。
5. **企业微信 / 飞书渠道凭证管理**（暂缓）：随 L08 对接一起做，凭证加密保存、发布中心里下拉选择，替代手填引用编号。
6. 其他（暂缓，已在上文列出）：清理无用文件与逻辑（含旧在线知识处理路径）；正式环境部署（6B）；对话接口与企业微信 / 飞书对接（L08 余项）；
   全面回归、全产品评审与人工视觉验收（L09）。
7. **接入视频的岗位智能体**（构想，2026-12-17 用户决定先记录、暂不实施）：多模态模型结合园区监控（海康、大华等），做事件提醒、找物品 / 找人、统计建议，先只通知。见 [DESIGN-VIDEO-AGENT](tasks/DESIGN-VIDEO-AGENT-20261217.md)。

## Stage E 问数第二期、本地部署 6c、知识库简化 — 2026-12-08

**PASS_WITH_LIMITATIONS.** 2026-12-02 至 12-08 约 180 个本地提交（未推送），分支 `codex/backend-closure-20261015`。
设计与记录：[Stage E 总体](tasks/STAGE-E-DESIGN-20261202.md)、E1–E5（`tasks/STAGE-E1…E5-DESIGN-*.md`）、
[E6 流程数据](tasks/STAGE-E6-PROCESS-DATA-DESIGN-20261207.md)、[本地部署](tasks/CR-LOCAL-DEPLOY-001-20261202.md)、
[6c 与问数路由](tasks/CR-RUNTIME-ROUTING-20261204.md)、[办理时限](tasks/CR-TIME-LIMIT-001-20261202.md)、
[知识库简化](tasks/CR-KNOWLEDGE-SIMPLIFY-20261207.md)（[在线处理上限授权](tasks/CR-KNOWLEDGE-LIVE-LIMITS-20261207.md) 已被其取代，不实施）。

- 问数（E1–E5）：数据集与 AI 结构分析、同步、问数模型（指标、关系、行级规则、数据权限、示例问答、准确性测试与发布门槛）、
  智能体装配与路由用例、实时取数（数据库下推 / 接口临时表）、探索查询与 AI 辅助探索、结果缓存。
- 流程数据（E6）：问数模型可引用本租户业务的流程数据（实例粒度、节点办理粒度），按查询人的流程权限限定；
  查询记录写明读取的流程业务与版本（迁移 0141）；探索、AI 起草与辅助探索支持流程字段（只给名称、类型与分级）；
  实时数据集与流程数据可在查询和探索中混用（临时表路径）；准确性测试支持流程数据。
- 路由评估：问数用例的失败诊断与一键修复（只归为话术或指令，改写保留问数预期并须可直接回答）；只装配问数模型的智能体可诊断、
  修复与指令修复（迁移 0143、0144）。
- 知识库：建知识库 → 上传文档 / 常见问题 → 自动解析、建索引并生效（迁移 0142）→ 智能体装配，装配后始终使用最新生效修订。
- 本地部署（6c）：仓库自带启动器、构建模式部署、`apply`（构建、迁移、切换、重启检查、失败回滚），启动器路径随构建切换。
- 知识检索测试页：只保留选择知识库、当前生效修订、提问与命中原文，不再有处理、报告、发布与预算。
- 人员名称：一次读取多人名称时，其中一人无权查看不再让所有人都显示“账号不可用”（逐个重读，无权的单独显示占位）。
- 修复：已发布智能体因查询回执校验值变化被判不可打开（旧回执可重新校验）；冻结前保存的数据权限规则被静默丢弃（现拒绝）；
  探索结果缓存未区分查询人的流程权限（现流程模型不缓存）；路由与诊断的若干校验问题。

运行环境实测（2026-12-07、12-08，管理员 / 问数测试员 / 问数无关人员三种身份，结果与直接 SQL 一致）：
流程数据与“实时数据集 + 流程数据”的查询（管理员 5 / 1、发起人只见本人 2 单、无关人员 0 行）；
“设备报修问数”冻结新版本后数据权限规则自动沿用，发布后问数测试员可查（只见本人 2 单）、无规则的人员 403；
两个问数模型准确性测试 100% 并发布；问数用例诊断改写后重跑全部通过；
知识库装配后新增的常见问题自动生效并被智能体引用（修订 4）；终止卡住的测试实例 `d1c95b5b`；
混合模型的探索（管理员 5 / 1，问数测试员紧接着只见 2，未共用缓存）；简化后的检索测试页（选择知识库 → 提问 → 原文）。

验证：相关后端单元与 PostgreSQL 集成测试（一次性测试库，写入 / 只读两种账号）、前端全部 Vitest、类型检查、代码检查、构建；
每次部署经 `apply` 重启检查。此前列为已知失败的 `zh-cn-regression` 与 `business-catalog` 测试现已通过；
失败诊断 / 指令修复的模型上限测试按 R4（880a1cf5，取消输出上限）更新；发布夹具人员补齐租户成员关系。

限制：人工视觉验收仍只有 11-09 的导航；
在线知识处理路径（live-v2）代码未删除、页面已不使用；指令修复尚不处理问数用例；
测试账号“问数测试员”的密码已由管理员重置，新增测试账号“问数无关人员”（均为长期测试数据）；
内置管理员没有人员资料，人员列表中其“登录账号”显示“—”（名称读取正常）；普通用户看他人（如发布人）显示“未知人员”属权限设计。

## Stage B6/B7 tenant isolation — 2026-12-01

**PASS_WITH_LIMITATIONS.** 每个根组织是一个租户。B6：迁移 0110 给 9 类资源根表加不可修改的 `tenant_id`，现有数据归入“测试组织”；
迁移 0111 去掉默认值，新建时必须写明租户。B7：授权在策略判断前比对资源租户与主体的租户集合（一人可属多个根组织；
部署超级管理员跨全部租户）；普通用户除人员与组织结构的增删改外与管理员相同；列表在数据层按 `X-Tenant-Id` 租户视图过滤；
业务、智能体、出域规则、能力、业务权限规则、智能体入口的跨租户引用拒绝（`cross_tenant_reference`）；顶部租户切换与“所属租户”列；
新建人员默认普通成员。设计与决定见 [STAGE-B67 设计](tasks/STAGE-B67-TENANT-DESIGN-20261130.md)。

实测：三轮临时租户越权矩阵（跨租户读、写、引用、智能体间接访问、多租户用户、管理员切换、结构写拒绝）全部按预期，临时数据已删除
（临时业务连同其业务修改记录一并删除，权限决策审计未动），Keycloak 临时账号已删除，外键检查 0 违规。备份在 `.local/stage-b6/`、`.local/stage-b7/`。
限制：租户切换与“所属租户”列人工视觉未确认；页面无真实 DOM 渲染测试（以源码级 hook 顺序测试代替）；出域规则与通知渠道没有列表页，未加“所属租户”列。

## Current-local platform catch-up — 2026-11-19

**PASS_WITH_LIMITATIONS; L08 IN_PROGRESS.** 2026-11-09 至 11-19 的 95 个提交已补记到
[CR-PLATFORM-SIMPLIFY-001 执行记录](tasks/CR-PLATFORM-SIMPLIFY-001-20261106.md)：账号/人员/服务身份、模型页与按模型审批、
业务向导、测试与评估（5a–5m）、DSH 智能体会话（阶段 D）、6A 发布向导与发布页改版、提速与模型并发、
附件通用化（含对话附件衔接流程与读取附件工具）、所有智能体默认知道服务器日期时间（断网可用，`PLATFORM_TIMEZONE`，迁移 0098）。
人工视觉验收只有 11-09 的导航；其余页面均为人工视觉未确认。

开发已移到主工作区 `/Users/dongzhihai/project/agent-business-platform`，分支 `codex/backend-closure-20261015`，
由 `codex/local-system-plan-20261104` 快进而来，当前提交 `fdfa307`。启动全部服务：`./start-platform.sh`
（`status` 只检查；本机配置 `.local/start-profile.json` 不入库，格式见 `infra/local-acceptance/start-profile.example.json`；
需要 Python 3.9+，可用 `ABP_PYTHON` 指定解释器）。
`./start-platform.sh stop`（`--force` 才发送 SIGKILL；Windows 用 `taskkill /T`，`--force` 加 `/F`）先停 Web，再停 API 及其 Gateway 与 Worker：只停启动器能证明属于自己的进程（`.local/run/<服务>.pid` 与配置 argv 核对，或与配置 argv 完全一致的唯一进程及其子进程树），不按端口或名称模式杀进程，不停 Docker 容器。配置里可选的 `container_files`（`container`、`source`、`target`、`after`、`restart`）会在 `start` 时把宿主文件（如 CA）与容器内文件比对，不一致才 `docker cp`、执行 `after` 并按需重启容器；`status` 只报告是否一致。

仍未完成：6B 正式环境；L08 余项（Conversation API、企业微信/飞书适配器与协议回放、完整环境桥接）；L09 回归与全产品评审。
已知失败/缺口：`zh-cn-regression`、2 个 `business-catalog` 测试、因 PG 环境冲突失败的套件、缺少模块的投递测试；
平台写锁仍有其他持有路径；带文件发起、重复执行不重复挂附件、任务动作带对话文件三条路径只有真实运行验证、没有自动化集成测试，智能体读取实例附件只有单元测试；
没有停止命令（停止 API 后网关进程会残留）；加载脚本的 `WT` 仍指向旧 worktree，基线 `baseline.json` 需为主工作区重新生成。

## Current-local L08 Human Task binding increment — 2026-11-06

**PASS_WITH_LIMITATIONS for this increment; L08 IN_PROGRESS.** Task/instance authority now resolves
its exact deployment environment, and assignment, task observation, dispatch and recovery validate
retained target/version/snapshot/request associations. Foreign-environment commands remain untouched.
Ten API files are loaded into the existing manual service; no schema, grant or model cost was added.

Browser verification continued the prior r26 instance `6bfc2f6f…` through applicant submit, handler
claim/dispatch/claim/complete. All five commands succeeded once; Business and workflow are completed.
The original knowledge text was read; independent denied actor gets 403. Prior completed/r38 orders
and protected files are unchanged. 235 selected checks passed (31 new), 146 integration checks excluded;
scoped Ruff/mypy and baseline/diff passed. Full suites, live PROD/external channels and paid Agent
revalidation were not run. Next: Agent/model/capability environment composition, then API and external
channel protocols. Full record: [L08 third increment](tasks/LOCAL-SYSTEM-L08-20261106.md).

## Current-local L08 workflow binding increment — 2026-11-06

**PASS_WITH_LIMITATIONS for this increment; L08 IN_PROGRESS.** Trusted deploy/start services now
bind a specific environment and resolve retained command/instance/deployment/version associations
before dispatch and reconciliation. Authorization uses the target environment; a foreign worker
cannot dispatch or reconcile the command, and queue polling continues with its own commands.

Current manual received eight API files. A browser-created r26 deployment and applicant-started
new instance passed through real Flowable; the new task remains assigned and unsubmitted. Original
completed/r38 pending orders and 20 protected files remain unchanged; no schema, grant or model cost.
102 targeted / 204 broader selected checks passed (overlap); 95 integration checks were excluded,
and nine legacy destructive-fixture checks remain unverified after setup errors. Ruff/mypy and
baseline/diff checks passed. The public API, SQL and full lifecycle still admit TEST only; synthetic
PROD deploy/start contract coverage does not complete production bridging. Next: continue L08
Agent/model/Task/environment composition and channel adapters. See [L08](tasks/LOCAL-SYSTEM-L08-20261106.md).

## Current-local L08 first checkpoint — 2026-11-06

**L08 IN_PROGRESS.** Current release routing now opens ordinary Web/H5 Conversations through the
existing authenticated runtime. Retries recover the original owner/key before new-entry admission;
paused routes retain history but block new opens. The Portal preserves unknown creation requests
across reloads and uses GET recovery. A browser-discovered late directory response that cleared the
404 recovery notice was fixed without replaying the original write.

API 24 / Web 137 targeted checks, scoped lint/mypy, full Web types/build and baseline checks passed.
Current-service Web lost-response recovery added one original Conversation only; H5 still resolves
r6 and Web r9. No model calls, schema or grants were added; protected files and retained orders remain.
The user accepted both recovery-notice screenshots on 2026-11-06: desktop pending and 390px
original-request-not-found, including copy, layout and the recovery action. This documentation-only
update retains product checkpoint `5c2ce76`; baseline/diff checks passed without rerunning product tests.
This is the first L08 increment, not completion of the full environment bridge or external adapters.
Next: complete environment execution binding, API channel and WeCom/Feishu local protocol replay.
See [L08](tasks/LOCAL-SYSTEM-L08-20261106.md); unified full regression remains L09.

## Current-local L07 resource governance — 2026-11-06

**PASS_WITH_LIMITATIONS for current-local L07; whole plan IN_PROGRESS.** Authenticated global
search, the 18-kind resource directory, exact-version direct/reverse/transitive references,
policy aggregation and source audit are connected to current owning records and read authority.
Browser-discovered Agent authority and normal rc2 publication projection gaps were fixed on the
same path; source/role owner links and settings/resource tabs now reach the existing pages.

Current-service browser checks passed for search/pagination, Agent r9's four dependencies,
knowledge r3's eleven visible transitive dependents, bounded 390px impact dialog, audit records,
failed-read recovery, stale-response isolation and applicant/denied visibility. Five actual pages
have Human visual approval. API 37 and Web 73 targeted checks passed; the final link change also
passed six overlapping Web checks, typecheck, lint and build. No new schema or model cost.
Twenty protected paths and 21 runtime hashes match; original completed/r38 pending orders remain.

This is a bounded read projection, not global lifecycle approval or full runtime/test-case lineage.
Full suites remain L09; retained dependency findings, paused DSH and old S stay unchanged. See
[L07](tasks/LOCAL-SYSTEM-L07-20261106.md) and [handoff](tasks/LOCAL-SYSTEM-AGENT-HANDOFF-20261105.md).
Next ready: L08 release bridging/channels; no new phase is started by this handoff.

## Current-local L06 functional closeout — 2026-11-06

**PASS_WITH_LIMITATIONS for current-local L06 functionality; whole plan IN_PROGRESS.**
After `479055d`, the two remaining browser checks passed: original Detected Query state/readonly
controls and Applicant A's original r38 assigned task/fields. Read-only SQL confirms the original
completed order, r38's unique unsubmitted task, one accepted/two quarantined callbacks, Published
Event v1 and unused Candidate v2. No repeated command, paid call, restart or product edit occurred.

Four health endpoints and 16 runtime-file hashes match; all 20 protected files remain unchanged.
New screenshot capture was excluded because native window IDs and the automation tab no longer
agree; current readbacks are DOM evidence only. The Human approved the six submitted retained
actual screenshots on 2026-11-06. Full suites/20 fixture-dependent skips and local
connector limits stay explicit. Documentation validation passes; applicable product checks remain
those at `479055d`. See [L06 closeout](tasks/LOCAL-SYSTEM-L06-20261105.md) and the updated
[handoff](tasks/LOCAL-SYSTEM-AGENT-HANDOFF-20261105.md). Next ready: L07 search/resource governance;
its existing preview projections must not be enabled as real dependency evidence.

## Current-local handoff and L06 callback checkpoint — 2026-11-05

**PASS_WITH_LIMITATIONS for handoff preparation; L06 and the whole plan remain IN_PROGRESS.**
The Human requested documentation and Agent instructions before quota exhaustion. No new module
is being started. The [handoff](tasks/LOCAL-SYSTEM-AGENT-HANDOFF-20261105.md) records remaining
L06 closeout, ordered L07–L11, immutable IDs, retained failures, validation and restart pointers.

Same-Business r38 is Frozen and TEST-deployed. Its new instance completed two Query nodes, one
idempotent Action with explicit read-back, and a Service-authenticated signed Event. Invalid and
conflicting callbacks were quarantined; the duplicate returned the original receipt. All four
capability occurrences resumed; exactly one applicant submission task is assigned and unsubmitted.
The existing r36 unknown-response/restart/reconciliation evidence is retained. Event v1 is Published;
an unintended pre-fix v2 Candidate is retained unused. Direct Event navigation/status errors were
fixed and rechecked. Current Agent Web r9/H5 r6 and the original completed order are unchanged.

Selected API 31 pass / 20 fixture-dependent skips; Web 106 pass then final affected 36 pass
(overlapping runs), types/scoped lint/build pass. Current Web, proxy API, direct API and OIDC are
HTTP 200; protected hashes match. L06 new-screen Human visual, applicant r38 readback and actual
Detected-page recheck remain. Full suites are deferred to L09. No new model cost, schema install,
merge/push/PR or change to retained dependency findings/paused DSH. See the
[L06 ledger](tasks/LOCAL-SYSTEM-L06-20261105.md) for exact evidence and limitations.

## Current-local service restoration and L06 start — 2026-11-05

**IN_PROGRESS for L06.** Restored the stopped Web service using its existing HTTPS running copy;
API, gateway, databases, Keycloak and Flowable were already running. Web/proxy/API/OIDC checks and
the authenticated browser workspace passed; original completed work order and L05 records remain.

L06 now has real current-local REST and PostgreSQL Query configuration, test and publication evidence.
Credential reference selection, full contract editing, TEST connection scope and retained source
connection evidence are connected to the resource pages. Lost discovery/test replies recover their
original receipts without duplicate submission; a missing read-route registration was fixed on the
same successful HTTP run. Both local Query capabilities are Published v1. API 24 and selected Web
118 checks, lint/types/build and baseline checks pass; the three actual new pages have Human visual
approval. No platform schema change, model cost or release merge. Same-Business node/Action,
unknown-result/reconciliation/callback paths are still open; full regression remains L09.
See [L06 record](tasks/LOCAL-SYSTEM-L06-20261105.md) for exact IDs, preserved failures and limits.

## Current-local L05 trigger completion — 2026-11-05

**PASS_WITH_LIMITATIONS for current-local L05 functionality.** Calendar, local inbox, SLA and
explicit event/scheduled starts now execute in the current service. Same-Business r30 created three
real instances: normal event, one Flowable deadline, and a retained event after pause/API restart/
resume. Original applicant/fields, one command per occurrence, receipt recovery and denied-user 403
checks passed. A missing public command failure projection was repaired and reverified on the same
records. Trigger SQL adds seven tables; original 258 tables and historical references are preserved.

API 74 / selected Web 51 / current rollback SQL 4 pass (two retained-state cases skip), scoped strict
types and lint pass. Calendar/SLA Human visual is approved; the Human also accepted all three actual
trigger screenshots on 2026-11-05. Full suites remain for L09; real engine network faults, cron, external webhook,
external sends and PROD are not claimed. A schedule pause before its deadline was not reached in
this trigger run; event pause/restart/resume is actual. No model cost or release/v1 merge/push/PR.
See [L05 evidence](tasks/LOCAL-SYSTEM-L05-20261104.md). L06 is next ready; the overall plan continues.


## Current-local L05 SLA continuation — 2026-11-05

**PASS_WITH_LIMITATIONS for the current-local SLA slice; L05 remains in progress.**
The same Business r28 now uses an exact published working calendar and a real Flowable deadline.
Normal expiry, pause across API restart, same-occurrence resume, lost read/control replies,
completed-before-deadline suppression and denied-account 403 checks passed in the current service.
Four occurrences retain two unique notices and one read receipt; the original completed work order
and Agent r9 remain unchanged. Eight additive SLA tables and two source-function repairs preserve
old data, with backup/rollback evidence. API 42 / selected Web 26 / current rollback SQL 3 pass
(two already-activated cases skip), types/lint/build and baseline checks pass. Human visual is
pending; full suites, real engine network injection and scheduled/event starts are not claimed.
See [L05](tasks/LOCAL-SYSTEM-L05-20261104.md). No model cost, release/v1 merge, push or PR.

## Current-local L05 calendar continuation — 2026-11-05

**PASS_WITH_LIMITATIONS for calendar configuration and calculation; L05 remains in progress.**
The current resource-center Calendar tab saves/publishes immutable calendars and previews actual
working time with retained opening-hours-py 2.1.4 and pytz 2026.5 artifacts. Original update receipts
recover after lost responses inside the scrolling modal. Weekends, explicit date overrides and
old-version replay passed in the browser; an adjacent overnight precedence bug was fixed and the
same calculation passed. API 53 / selected Web 96 tests, types/lint/build and baseline checks pass.
No new storage/model call, historical work-order mutation or release/v1 merge occurred. Human
visual is approved; calendar disable/negative-current-user and full suites are not claimed. SLA and
schedule/event execution remain in progress. See [L05](tasks/LOCAL-SYSTEM-L05-20261104.md).

## Current-local L04 published knowledge acceptance — 2026-11-05

**PASS_WITH_LIMITATIONS for the local L04 slice; Human visual approved.** Six normal sources at r7
were processed and verified by real rc2, then published and assembled into the same work-order Agent
r9. The original Web channel now uses r9; H5 remains r6. Published webpage/PDF/DOCX/FAQ answers
retain complete originals and locations; an unrelated question has zero knowledge hits and ordinary
dialogue without a Business effect. Denied C sees no Agent and direct conversation access returns HTTP403.
Original r26 node evidence, historical knowledge and the completed work order remain unchanged.

Actual cost is CNY0.20: 17 embeddings plus three intent-model calls. Same-query recovery reused its
original model/Business receipt; the earlier unproven query is preserved. Processing/model identity,
relevance threshold and bounded callback waits were repaired and reverified in the current service.
Affected API checks, scoped typing/lint and baseline validation pass; 20 protected files unchanged.
Full regression remains for L09; finite query budgets, text-only PDF/DOCX projection, general
retrieval quality and late-turn recovery limits remain. Dependency findings and paused suites are
unchanged. See [L04](tasks/LOCAL-SYSTEM-L04-20261104.md) and the
[actual fee ledger](tasks/LOCAL-SYSTEM-L04-PAID-EXECUTION-20261104.md). Remaining L05 is next ready;
the ordered whole-system plan remains in progress. No release/v1 merge, push or PR.

## Current-local L05 notification execution — 2026-11-05

**PASS_WITH_LIMITATIONS for the local task-completion notification slice; L05 remains in progress.**
The same work-order Business r27 has an explicit published-plugin/channel binding and TEST activation.
Two new applicant/handler work orders completed: normal inbox delivery, lost read-response recovery,
pause while the workflow completes, current API restart retaining pause, resume of the original event,
and lost resume-response recovery. Real-event duplicate consumption produced no duplicate intent.
Existing versions and the original completed work order remain unchanged; no provider cost occurred.

Selected Web 184 tests and API 21 tests pass; current rollback-only PostgreSQL checks pass 5 with one
installed-schema down check skipped. Types/lint/build pass; large bundle warning remains. New-page
Human visual is pending because system window capture is unavailable. Calendar, SLA and triggers,
full regression, external sends and PROD are not claimed. See [L05](tasks/LOCAL-SYSTEM-L05-20261104.md).

## Current-local L04 knowledge sources — 2026-11-04 (historical increment)

**IN_PROGRESS; source-page Human visual approved.** File/FAQ/web originals, PDF/DOCX text preview,
processing configuration and original receipt recovery are loaded in the current service. The normal
multi-source knowledge has six sources at r7. Reusable rc2 processing and Agent online retrieval code
are connected; the separate CNY8.68 paid batch was approved on 2026-11-05 and real processing/Agent
verification is in progress.
Explicit node knowledge reads passed on retained r26 under the handler account. Original published
knowledge r3 remains preserved. See [L04 evidence](tasks/LOCAL-SYSTEM-L04-20261104.md).



## Current-local L03 model execution — 2026-11-04

**PASS_WITH_LIMITATIONS for the configured TEST Agent path; Human visual approved.** Exact policy
revisions, parent/child quotas and call metadata now enter execution. The pinned LiteLLM worker
completed three real calls on the same work-order Agent: query, ordinary dialogue, and original-turn
recovery after a lost response. Total recorded CNY0.03; this three-call batch is exhausted. Web routes
to Agent r8, H5 remains r6, historical versions and the original work order are preserved.

The lost query-result path now has read-only recovery and avoids duplicate current-authority work;
the same original invocation recovered without another paid request. Selected Web 180 tests,
lint/type/build and selected API checks pass. Full repository/integration checks were not rerun;
existing annotation/build warnings, non-fast model composition and dependency findings remain open.
See [L03 evidence and limits](tasks/LOCAL-SYSTEM-L03-20261104.md). L04–L11 remain in progress under
the approved plan. No release/v1 merge, push or PR.

## Current-local L02 operations and audit — 2026-11-04

**PASS_WITH_LIMITATIONS for the current-local L02 slice**, with Human visual approval. Audit and
execution-chain routes now expose actual metadata, correlated Business/Agent/task/instance/command
records, bounded paging/filters and exact-page CSV. Homepage activity/release counts are real.
Current DB and browser checks passed, including 409 export consistency, dropped-read recovery and
normal unprivileged-account 403 with no record/count disclosure. No schema, grant, model or workflow
mutation was needed; original domain fingerprints and protected work remain unchanged.

235 Web files / 4,112 tests, type/lint/build and 50 selected API tests pass. Eighteen attempted
owned-PG cases stopped at missing-DSN fixture setup and remain unrun; full/paused suites are not
claimed. Current mutable observations are not historical MVCC snapshots; no failed current command
was manufactured. See the [L02 record](tasks/LOCAL-SYSTEM-L02-20261104.md) and
[read/export contract](../contracts/operations-observation.v1.md). L03 is next in the approved local
plan; L03–L11 are still open. No release/v1 merge, push or PR.

## Current-local L00 / L01 implementation — 2026-11-04

**PASS for the current-local environment baseline and personnel/role slice**, with Human visual
approval. Existing migration 0065 was missing in manual; it is now installed after backup and
rollback validation, and the real profile page saves/reads revision 2. Both role catalogs expose
member revocation/history and exact read-only recovery. Current/frozen Business role references
and disable impact are live, including the work-order r26. Normal revoke, reassignment, dropped
200 reply, reload/readback and dedicated test-role disable passed in the current service.

Web 4,102 tests, typecheck, lint and build pass; 272 related Python tests pass, four owned-PG
composition cases remain skipped. All 20 protected files, original role memberships and 123
Business/runtime/Agent/content/release table fingerprints are unchanged. Seven reviewed Web files
are loaded; no API code/restart or new migration was required. See the
[implementation record](tasks/LOCAL-SYSTEM-L00-L01-20261104.md). L02–L11 remain open under the
approved ordered plan; no release/v1 merge, push or PR.

## Current-local system completion plan — 2026-11-04

The Human requested an ordered plan for all remaining system work in the existing local service,
without security/admission gates blocking local progress. The
[current-local completion plan](tasks/LOCAL-SYSTEM-COMPLETION-PLAN-20261104.md) records this scoped
execution amendment and stages L00–L11: runtime baseline, identity/role UI, operations/audit,
effective model policy, live knowledge, generic automation, integrations, resource governance,
release/channel bridges, regression/UX, unified business acceptance and repeatable local delivery.
Current-service implementation and verification are the default; no new isolated stack is planned.
Functional correctness and retained data remain part of the work. Historical gate results are
not relabeled, and unavailable real external apps remain distinct from local protocol verification.

This checkpoint contains planning documents only, starting at `a790643` on
`codex/local-system-plan-20261104`. No product code, runtime, grant, schema, provider call or
release/v1 merge changes. The existing 20 protected modifications and untracked work remain.
Implementation starts with L00 then L01; the previous Web/H5 acceptance below remains valid in
its original scope. Product tests and browser journeys were not rerun for this plan.

## Release Center local Web/H5 completion — 2026-11-04

**PASS_WITH_LIMITATIONS for the Human-selected local portion.** The Human approved the exact
H5 plan and earlier three actual release screenshots, and deferred external channels because
no test application is available. Same-Agent r6 is now enabled, deployed and bound to H5; Web
stays on r5. A's one real H5 Query passed (four owned completed work orders, CNY0.01). The
ordinary H5 conversation returned the complete published knowledge r3 original, without another
provider call. Pause/old-history/Web-independence/resume and C's no-entry/private-403 checks pass.

Browser failures exposed queued portal reads and a squeezed H5 composer hint. The shared portal
now starts current-authority reads sequentially and stops abandoned continuations; the H5 hint
occupies a full-width second row. Both fixes are loaded and retested on the current service.
All 4,084 Web tests, typecheck, lint and build pass. Six historical fingerprints and 20 protected
files remain unchanged (only the approved r6 availability is excluded from the old-state hash).
No API restart, new migration or additional permission was required for these fixes.

Human explicitly approved both actual H5 screenshots on 2026-11-04: r6/Web r5 binding and the
repaired 390px original-answer/composer layout. The local visual pending item is closed.
Full A–D/V1 is not complete: PROD bridge and external adapters are unfinished. Full backend/independent suites,
paused DSH, full backup restore, live grant/CAS races and H5 action/chat flows were not rerun.
Dependency gates and Chrome's insecure indicator remain. See the
[H5 execution](tasks/RELEASE-CENTER-H5-EXECUTION-20261104.md) and
[acceptance record](tasks/RELEASE-CENTER-LOCAL-ACCEPTANCE-20261104.md). Local checkpoint only;
no release/v1 merge, push or PR. Stop after local handoff.

## Release Center Web checkpoint — 2026-11-04 (historical, superseded locally above)

**FAIL for the full A–D request (unfinished implementation), with the local Web release slice
passing its recorded checks.** The normal-UI 12 TEST/all permissions and sole local administrator
membership are saved. Real r5/r4 candidates/preflights/deployments, Web binding, pause/resume,
r5→r4→r5 routing rollback and terminal r4 disable passed in the existing manual service. New
conversations follow the route, old conversations keep their version, and denied-user/private-read
negatives pass. Three lost-response/first-receipt-404/reload recoveries created no duplicate write.
Six historical data fingerprints are unchanged; provider calls are zero.

The same Agent's r5 deployment is active and its Web channel points to r5. H5 binding is correctly
rejected because the immutable Agent versions only declare Web; its success path remains pending.
PROD runtime bridging and external provider adapters are unfinished code. Current visual approval,
external test-app availability and additional H5 test execution remain separate open items.

Checkpoints `4cee0a7` and `3891707` contain the persisted implementation and current dependency
checks. The follow-up fixes version labels, pending-state copy, bounded dialog sizing and finite
release-conflict explanations. All 4,081 Web tests, lint/type/build pass; existing large-chunk warning
remains. Ten relevant Python tests and focused strict checks passed earlier; paused/full suites,
full backup restore and real PROD/external delivery remain unrun. Existing unrelated Python errors
and missing-owned-DSN fixture limitations are retained. Local SSL trust installation completed after
Human system confirmation and curl validation passes; the existing Chrome insecure indicator remains.
Checkpoint `2295423` retains the actual Web fixes. Same-Agent r6 is now frozen with only H5
added to channel intent; all old versions and capability/knowledge/model references remain intact.
Its A/B entry and exact tester-rule drafts plus one real Query execution await the
[concrete H5 execution decision](tasks/RELEASE-CENTER-H5-EXECUTION-20261104.md). Twelve release
regressions, including Web/H5 independence and old-conversation revocation behavior, now pass;
focused strict typing and lint pass. r6 is not configured, tested, enabled or deployed yet.
See the [current-service record](tasks/RELEASE-CENTER-LOCAL-ACCEPTANCE-20261104.md) for exact
versions, files, preserved facts, failed attempts and unrun checks. No release/v1 merge, push or PR.

## Release Center completion request — 2026-11-03 (superseded preparation)

Implementation awaits the concrete [A–D decision](tasks/CR-RELEASE-CENTER-COMPLETION-20261103.md).
Current real-mode release routes are unavailable; preview commands are not persisted release
operations, and TEST publication/local-notification contracts do not supply PROD or conversation
channel management. The later release-line D2 decision retained old S7 commits as reference only.
This checkpoint prepares real overview, promotion/routing rollback, channel and compatibility
scope; it changes no product code, grants, schema or running service. The user's no-PROD boundary
remains. Existing UI and work-order validation below retains its original scope.

## Resource Center top tabs — 2026-11-03

**PASS_WITH_LIMITATIONS**: Human placement correction replaces the resource sidebar submenu
with one shared top tab row, including Data Sources/API and unavailable resource states. The
sidebar again has only eight primary entries. Current-service desktop/390px navigation, active-tab
scrolling and retained add/edit entry checks passed; 4,067 Web tests, lint/type/build and scoped F9
passed. No data mutation or API change. Human visual and backend suites were not rerun. See the
[top-tabs record](tasks/RESOURCE-CENTER-TABS-20261103.md); the prior placement is superseded.

## Independent resource configuration — 2026-11-03

**PASS_WITH_LIMITATIONS**: Resource Center now exposes data-source/API menu entries and an
existing-source TEST connection editor. Current-service browser creation, revision 2 persistence,
reload, API filtering, selected-source links and desktop/390px layouts passed. Full Web tests:
4,060 passed; lint/typecheck/build and scoped F9 observation passed. No backend/schema/permission
change. Source name/kind remain immutable; external connectivity and Human visual acceptance are
not claimed. See the [resource configuration record](tasks/RESOURCE-CENTER-CONFIG-20261103.md).

## Designer history scrolling — 2026-11-03

**PASS_WITH_LIMITATIONS**: left-side change history is bounded at 320px with internal scrolling;
related change/proposal/version dialogs use a viewport-bounded 680px frame with fixed header/footer.
All 26 current revisions remain readable. Current-service desktop/narrow/short-window checks passed;
the 1440px page height fell from 9,877px to 1,350px. Existing Web tests: 4,051 passed; lint,
typecheck and build passed. No backend/business-data changes or release merge. Human visual and
physical keyboard acceptance are not claimed. See the [scrolling record](tasks/DESIGNER-HISTORY-SCROLL-20261103.md).

## UI copy cleanup — 2026-11-03

**PASS_WITH_LIMITATIONS**: 86 Web/H5 components now use concise page/dialog copy, following 11
representative formal Figma boards. Removed redundant development explanations and empty
explanation cards; preserved actionable errors, unknown receipts and required consent/scope facts.
The current local Web is updated, including preservation of its runtime-only binding control.
Full Web tests: 4,051 passed; typecheck, lint and production build passed. Desktop/390px browser
samples and unchanged interaction/guard checks passed. No backend or business-data changes.

Human whole-product visual acceptance, all 169 board comparisons and backend/integration suites
were not rerun for this copy-only task. Branch `codex/ui-copy-cleanup-20261103`; local checkpoint
only, no release merge/push/PR. See the [cleanup record](tasks/UI-COPY-CLEANUP-20261103.md) for
sources, files, evidence and limitations. The work-order sections below retain their earlier scope.

## Current same-path TEST closure — 2026-11-03

**PASS_WITH_LIMITATIONS** for the approved retained-window continuation. Human confirmed the
actual report's two requirement mappings and visual presentation; knowledge r3 is formally
published as `2c224c85-ec32-4488-b5fb-84ec834f2a53`. The same Agent's r5
`91575eb5-8861-4f10-b3e3-2588b9e0b18c` retains all seven Business r26 publications and changes
only the explicit knowledge reference 2→3. A fresh real-model Query test passed and M enabled
the exact A/B web entry from that result. A's ordinary conversation returned the complete
116-byte r3 original with citation, zero provider calls and zero Business actions. C has no
portal entry and received 403 for that known conversation. Original completed instances remain.

Checkpoint `9253871` fixes the Query consumer's too-short three-second default with an existing
contract-bounded 15-second runtime / 20-second HTTP wait. It passed 98 focused tests, Ruff/mypy,
minimum current-service loading and browser retest. The earlier TLS-before-send failure and
Gateway timeout/late receipt remain as failed evidence. No old actions were replayed.

This is not an aggregate GATE-DEP-01 or full-repository PASS: 68 findings/four accepted TEST
conditions, paused localhost suites, historical S FAIL, broader suite failures/skips and
the distinct-person transfer limitation remain. Original r4 six-action/knowledge/chat acceptance
is retained; r5 reruns only the affected knowledge/entry/query paths, as explicitly approved.
RAG totals remain three succeeded calls, 41 tokens, CNY0.03. No remaining embedding budget,
PROD approval, release merge, push or PR. See the [active record](tasks/WORKORDER-EXTENDED-QUALIFICATION-20261031.md)
for exact evidence, unrun checks and next-ready scope. The entries below are historical.

## Earlier retained rc2 evidence — 2026-11-03

The current-service continuation has installed and loaded approved retained-window checkpoint
`dd33efa`, preserving all 219 original table projections and adding one unregistered table.
Original document processing is now verified through the same recovered request; the real
RAGFlow query “报修单提交后由谁处理” succeeded. The retained ledger has three successful calls,
41 tokens and CNY0.03 total, with no further query/document budget. The actual 116-byte source
report preserves the original text and explicitly records the 114-byte Markdown extraction.

The exact two-requirement report is ready for Human coverage/visual confirmation. Knowledge r3
publication and the same Agent's successor are pending that decision; original r26 seven-capability
publication and Agent r4 three-part acceptance remain intact. This does not mark the original
GATE-DEP-01 passed: 68 findings remain OPEN under the approved scoped TEST acceptance. K01 current
close/restore passed; paused localhost suites, historical S FAIL and earlier whole-suite limitations
remain separately recorded. See the [active record](tasks/WORKORDER-EXTENDED-QUALIFICATION-20261031.md)
for exact identities, hashes, failed attempts and test counts. Older entries below describe their
own observation times and do not supersede this current evidence.

## Active local TEST continuation — 2026-10-31

The Human resumed the same work-order Business and Agent through creation, TEST publication,
assembly and natural-language acceptance, then requested repository/independent suites, fault
injection, withdrawal/cancellation, Human visual checks, K01 and selected rc2 qualification.
The [active execution record](tasks/WORKORDER-EXTENDED-QUALIFICATION-20261031.md) owns exact
scope, checkpoints, evidence and outstanding decisions. This is local task-branch work; no new
merge into release/v1, push or PR is authorized. All stop records below are historical within
their earlier scopes. The historical failed S remains failed and must not be retried.

The original same-path Business/Agent acceptance is retained at c700a41. Repaired Runtime
withdraw/cancel, uncertain model confirmation and independent knowledge drafts have browser
and Human visual evidence. Current isolated API and Web extensions are checkpointed locally,
including 9e54a4f for rc2/D1/provider accounting, 1a85f1e for source processing/report UI,
c8c1e25 for governed workloads and confirmed publication, and 10a1cab for bounded Markdown
mapping with complete original quotes. Exact scoped test counts, the failed broad fixture
grouping and its node-level reconciliation are retained in the active execution record.
Proposal migrations remain unregistered; these extensions have not been activated in manual
TEST. Existing knowledge publication, completed instances, profiles and dependency facts remain.

K01 A–D and the exact three-account/role supplement are approved; new accounts and test grants
are to be retained for retesting. The applicant, handler and denied accounts now have
non-temporary credentials, are enabled and have exact active platform Human bindings. All three
completed real browser PKCE login on 2026-11-02. Their explicitly authorized password setup used
the official Keycloak Admin REST interface, not browser credential entry; no password/token was
written to evidence or the repository. First-login required profiles use fictional TEST values.
Pre-grant browsing exposed the running development Platform-access bypass; current-service
ENFORCED-mode repair is complete: A/B/C were denied on the same r26 candidate before grants,
while M retained real administration. The exact 23 policy rows and five memberships are prepared,
awaiting the browser-required save confirmation. Original local-bootstrap independent login
has succeeded. The [Keycloak recovery proposal](tasks/CR-KEYCLOAK-MANUAL-ADMIN-RECOVERY-20261031.md)
was approved on 2026-11-01; v2 completed once with backup/isolated restore and retained-node health.
Do not repeat recovery. Recovery-account cleanup is not asserted by this checkpoint.

The same Business is frozen at r26 and its TEST deployment is ready. Seven exact candidates are
prepared, with zero tests and zero publications at the last bounded database observation.
P/P1 candidate read/test and Business-definition read permissions are approved but unapplied;
pre-grant negatives passed after removing the development bypass; exact grants, candidate tests
and the same Agent successor remain pending. Prior r14 publication/Agent acceptance is retained unchanged.
Publication recovery repair 41ce9a8 passed 3978 full Web tests, static/build checks and the three
Human-approved synthetic views; only its three production files were synced into the running Web.
The actual r26 no-evidence publication request was rejected and created no test/publication record.
Access transaction threadpool repair 821e96a passed its focused/owned integration checks and is
loaded in the established API copy. K03 checkpoint 07dd624 adds a separate owned CUA fixture:
14 observations, four fault injections, real PG/worker/Flowable associations and exact cleanup
passed with limitations. Its original pytest browser node and complete focus assertion were not
executed. Human approved the three exact K03 screenshots on 2026-11-02; that visual approval
does not close those execution limitations or manual/r26/RAGFlow acceptance. See the active record
for exact hashes.
rc2 A–E/D1/F passed their recorded isolated checks. The Human also approved
[workload/coverage G1–G3](tasks/CR-RAGFLOW-RC2-WORKLOAD-MATCHING-G-20261031.md)
implementation and owned isolated validation on 2026-11-01. Actual issuer/network/engine and
retained activation evidence are pending. H bounded Markdown mapping passed implementation and
isolated validation; actual qualification remains pending. A whole-proposal fresh-PG transaction/
reverse-down rehearsal passed; it does not prove retained restore or activation. A read-only manual metadata observation completed and exposed two unlisted
relations and two absent historical inventory names. The former are confirmed existing 0071
views omitted by the table-only inventory; 0065 schema/objects remain absent. No 0065 installation
was performed in this continuation.
The opt-in rc2 runtime wiring now passes 169 related pure tests, Ruff and strict typing of its two
new files; it neither starts a listener nor issues admission. Current-service schema inspection
still finds 184 original tables and none of the 35 proposal tables. An attempted reviewed install
was rejected by automatic approval before its process started; no backup, intent or SQL ran.
The original ENFORCED API was restored and all three TLS health checks passed. The Human has
been asked for the precise current-database installation approval. Existing embedding model,
credential ownership and real-provider connection-test metadata were independently confirmed;
knowledge-purpose budget, live network/engine evidence and formal qualification remain missing.
K01 and aggregate GATE-DEP-01 remain incomplete.

The Human allowed the bounded exact-candidate LiteLLM synthetic experiment without the proposed
static-before-execution gate. Both architecture runs passed the defined synthetic checks; the
[qualification record](tasks/CR-LITELLM-QUALIFICATION-20261031.md) preserves unresolved findings
and unrun live/operations checks. The Human separately required localhost and paused affected
DSH suites. No old failure, skipped suite or candidate status is relabeled as admitted or passed.


## Current retained TEST installation — 2026-11-02

This later observation supersedes the pre-installation stop above without rewriting its failure.
Human explicitly approved the four exact proposal scripts on the existing platform database,
current opaque backup verification and preservation of the original facts. The unchanged reviewed
installer ran once: 184 tables became 219, all 35 additions were empty, all 4,713 original canonical
entries and their multiplicities remained, and the 17-category added-object delta matched review.
The 74-entry formal migration manifest is unchanged; historical missing 0065 was not filled and
legacy engine_binding/publication remain. No new container/database, down, restore or model call.

Both fresh archives are private and opaque; the roles export excludes passwords. This current
backup has not been restore-tested. Original API/Gateway stopped with TERM only and the original
ENFORCED service returned with three verified TLS health checks at 200. All 984 running Python
files and credential-server BPP forwarding remained unchanged; seven in-flight counts were zero
and provider claims stayed at 79. No new rc2 runtime graph, engine/broker activation or admission
was enabled by this schema installation. The prior automatic rejection and later identity-wait
stop remain separately recorded in the active task.

M subsequently saved the exact six source-reader rules through the normal UI at policy version 13.
A narrow read-only observation confirms all six current rows match the approved request and were
introduced at version 13; the global version had advanced to 20 during later UI work. This observation
does not verify completion of the other 17 Business rules or five memberships. Those explicit grants
are now approved; current execution positives/negatives, r26 testing/publication, the same Agent
successor and actual rc2 qualification remain incomplete. K01 and GATE-DEP-01 stay open. Exact
approval, hashes, observed limits and preserved original acceptance are in the active task record.

A subsequent read-only observation at 08:16:14 UTC confirms the completed UI batch: exactly
23 current rules (6/7/5/5), introduced at policy versions 13/20/25/30, and exactly five active
memberships for A/B. The four dedicated roles contain neither M nor C; C has zero active Platform
or Business Role assignments. Their role references remain unchanged. Server-side digest comparison
against the current pre-installation snapshot confirms all other rows in the two role-assignment
tables are unchanged, without exposing other users' rows. This closes grant/member persistence
verification only; ENFORCED execution and publication acceptance remain pending.

## r26 multi-Human TEST publication — 2026-11-02

The same r26 now has seven passed candidate tests and seven enabled revision 1 TEST publications.
A actually started/submitted/queried the new work order; B claimed/submitted dispatch and claimed/
completed handling. M published each exact persisted result through the normal UI. A bounded
read-only observation at 08:27:46 UTC confirms all candidate/test/execution/publication associations,
six succeeded commands and the new instance completed in both Business and workflow state.
All three tasks are completed with no pending command. This is candidate testing (`admin_test`),
not post-publication Agent conversation evidence; B still performs both dispatch and handling.

C's authenticated candidate and instance pages show 403; matching current audit records deny those
read operations. No C execution/command exists for this scope. Excluding this new instance and its
tasks/participants, the three original runtime table projections match the pre-installation snapshot;
the legacy knowledge-publication projection also matches. Both old completed orders and K@2 remain.
Exact seven publication IDs, actors, commands and receipt hashes are in the active task. Same-Agent
successor assembly/testing/deployment, post-publication natural-language tests and actual rc2
qualification remain pending; original r14 evidence, K01's other checks and GATE-DEP-01 are not relabeled.

## Same Agent successor enabled in TEST — 2026-11-02

Later evidence confirms the same Agent version `027a585c-d1bb-40b3-ae94-c2f2d6370b53@4`
contains all seven r26 publications and the unchanged K@2 publication. Its exact A/B web entry
configuration and two shared TEST read/test rules were explicitly approved and saved. The first
query retained one real-provider completion but no dispatch receipt/result because the private
launcher lacked this version's registration. Its outcome remains unproven and was not replayed.

A bounded authorized API maintenance loaded the reviewed 46-file overlay, precise credential-server
forwarding and the new seven-capability registration, preserving old registrations, BPP flags and
ENFORCED access. Normal TERM only; three TLS health checks passed after restart. All 976 unlisted
Python hashes and the retained unknown request were unchanged; provider claims stayed at 80 during
maintenance. The live rc2 graph remains None and no new engine/broker listener was activated.

A new browser query then passed with its exact query receipt and one real-provider completion.
M consumed that persisted result through the cross-actor entry and enabled availability revision 1
for configuration `a7f7f274-3460-4d09-8a2d-1a56981c9a42@1`. Read-only evidence confirms the exact
version/configuration/result, M actor, seven enabled publications and original K@2. Post-publication
A/B ordinary-conversation acceptance is in progress and is not claimed complete here. Original r14
acceptance, earlier failures, K01's remaining matrix and GATE-DEP-01 limitations remain preserved.
Exact IDs, observed times and receipt hashes are in the active execution record.

Historical stop checkpoint (2026-10-27): Human requested that the current situation be merged into the task cards and work end. The separately approved additional S run remains `FAIL`, with zero public GETs. The corrected read-only diagnostic identified the Flowable empty port-list representation. The authorized failure close then stopped Flowable and PG once each, retained both containers/network/volume, and independently verified all 62 tables/328 rows, schema and other SQL against the original backup; target/R checks were unchanged at that checkpoint. Closeout is `PASS_WITH_LIMITATIONS` for failure handling only. Original failures, source artifacts, gates and acceptance criteria remain intact. Finish this documentation-only gated merge, then stop: no further implementation, diagnostics, runtime operations, S retries or K02. Target migration, real-account/grant changes, feature activation and Human acceptance remain outstanding; K01 is not complete. See the [latest task-card stop record](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md). All checkpoints below are historical.

Historical checkpoint (2026-10-26): K01-BPP-CLOSE-1 and CLOSE-2 are merged at `f360c58` and `2ec6f59`; the reviewed four-file consumer repair `04de7e2` is merged at implementation checkpoint `d43c929`. The original gate, exact failure baseline, independent review and isolated production-App/API/Flowable/worker/retention evidence remain valid within their recorded limits. Human-approved A database backups and R retained-environment recovery are complete; the two isolated environments remain reserved for Human acceptance. S engine-clone REST inspection is `FAIL`: the final continuation started only the clone PG and sent zero GETs, then completed the separately verified authorized failure close. Both clone containers are stopped, their data is retained, and the original target/R state is unchanged at that checkpoint. Target migration, real-account/grant changes and feature activation remain unauthorized and unperformed; Human acceptance and K01 closure are pending. No K02 or whole-platform V1 completion is implied. See the [current acceptance and authorization checklist](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md). This update consolidates completed work only; it does not authorize another S attempt or target operations.

Historical checkpoint (2026-10-25): K01-BPP-CLOSE-1 merged at `f360c58` after independent re-review, the original gate and Human confirmation of exact task head `41d19bd`. Its real owned PostgreSQL/Flowable freeze, publication, execution, revocation and observe-only recovery evidence is retained. Human then authorized CLOSE-2, the existing B03 policy management and explicit capability-selection surface. The isolated task adds a closed typed client, immutable history, default-disabled creation, revisions, all-version impact confirmation, metadata-only requirement binding and separate proposal/confirmation. It preserves current server authority, unknown request identity, input across same-Human renewal, and existing dirty work. Isolated UI/API validation is complete; the exact-head original gate, independent review and merge outcome are recorded in the task handoff and Git; see the [task index](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md). No running DB, migration, real-account grant, deployment, CLOSE-3 or K02. Merge is not activation; stop after this batch.

All execution scopes and stop points below are historical checkpoints, not current authorization or statements that completed cards must be repeated.

Historical B1 (closed at `0dae46b`): K01-BPP-B0 closed at `df1755b` after independent review and original gate. B1 adds an optional authoring guard to existing proposal/confirmation transactions: explicit exact capability-policy changes, current selection/authority rechecks, metadata-only requirement binding, cancellation without Draft/grant mutation and explicit stale-version reselection. Saved-proposal rejection retains its original audit/Outbox. The general readiness resolver and formal factories remain unchanged/default-off pending B2 and downstream compatibility. Owned-PG HTTP qualification and original exact-HEAD review/gate are required; final evidence is in the B1 handoff. No running DB, permission/SQL/DTO changes, deployment, B2 onward or K02. Stop after B1.

Historical B0 scope after A9 closed at `e24653b`: composable current policy catalog/exact selection and qualification, reusing A1/A4/A8 current authority and separate historical reads. Same authenticated TEST graph, parent management/Business read and readable eligible exact Roles are required; disabled/stale/hidden policies never fall back to another source. Model/Egress delegation remains unchanged. Formal factories keep the new catalog disconnected until compatible B1/B2 authoring/readiness guards; no early binding/freeze eligibility. Owned-PG validation, independent review and exact gated merge are recorded in the handoff. No running DB, permissions/SQL weakening, deployment, B1 onward or K02. Stop after B0.

K01-BPP-A9 write HTTP and explicit default-off TEST application composition are implemented. Q/C/E/H/M reviewed/gated merges: `d665243` / `51061e3` / `4f576c9` / `fd9b333` / `20a9e19`. Four strict commands use server attribution, current explicit authority, actor-bound replay and the original commit-before-response transaction. M's test-only environment lifetime issue was corrected without changing isolation guards; 12 composition checks pass. V adds 38 real owned-PG HTTP qualification passes, including SQL/deferred-commit zero-half-write and unknown-result readback; 364 related regressions pass. Final cumulative A2–A9, independent aggregate review and exact gated merge are in the handoff. No running DB, SQL/permission weakening, actual grants or deployment; the composition switch stays off by default. Stop after A9; no B0 onward or K02. See [cards](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md).

Historical A8 read HTTP implementation and scoped qualification are complete: Q/D/S/I/H reviewed/gated merges `7dc093c` / `6ec7d87` / `7895fab` / `0791bc8` / `f48d460`. Six GETs use current parent authority, actor-bound receipts, filtered pagination and safe errors through the original authentication transaction. H's independently found 401 challenge-header regression was reproduced, fixed and re-reviewed. A8 scoped owned-PG checks total 41, including V's 18 HTTP qualification cases; 342 related regressions pass. Cumulative A2–A8 results and exact final review/merge are recorded in the handoff. No running DB, SQL/permission weakening, actual grants or deployment; A9 retains write HTTP/production composition. Stop after A8; no later cards or K02. See [cards](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md).

Historical A7 completion: Q/R/C/O reviewed/gated merges `44de472` / `3aecc09` / `f9b274f` / `e1e9adc`; V adds 44 current-authority/replay/unknown/concurrency checks. Cumulative 249 real owned-PG tests and 321 regressions pass. Each subcard retains original gate and independent review; exact final merge/evidence in handoff. Reuses A1/A5/A6 and original local Outbox/Inbox/journal, including durable denial audits. No running DB, SQL/permission weakening, actual grants, automatic subscription, runtime worker activation, public HTTP/pages, A8+ or K02. Stop after A7. See [cards](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md).

## K01-BPP A1 independent management authority — 2026-10-23

A0 merged at `cf99b25`; Human authorizes only A1 and independent review before original gated merge.
Five finite management actions require current Human/TEST and explicit parent-Business grants plus
existing Business read/update authority. No admin/menu/development inheritance for the new actions,
bootstrap expansion or database change. Application/Casbin tests use synthetic trusted ports; this
is not policy API/storage, PostgreSQL acceptance or target activation. Exact gate/review evidence
remains required. Stop after A1; A2+ and K02 are excluded. See the [cards](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md).

## K01-BPP A0 domain values — 2026-10-23

P1–P4 completed at `688e4e0`; Human now authorizes only A0 implementation/validation and independent
review before original gated integration. Minimal immutable policy definition/reference/head/version
values reuse existing constraints; contract tests cover finite actions/scopes, closed fields, bounds,
strict revisions, UTC and immutability. This is structural validation, not Role/actor resolution,
a permission grant, API, database or runtime activation. Exact gate/review/merge evidence remains
required. A1 onward and K02 have not started. See [A0 record](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md).

## K01 Business policy P1–P4 documentation checkpoint — 2026-10-23

Human approved [CR-K01-BPP-001 A–F](tasks/CR-K01-BPP-001-business-permission-policy-20261023.md)
and authorized documentation, validation and independent review before original gated integration.
P0 merged at `4f03ec3`; independently reviewed P1/P2/P3 merged at `080ac7c` / `1df915b` / `7b642a0`.
P1 fixes Domain/Access/Architecture and independent management permissions; P2 closes the management
contract; P3 fixes exact-reference modeling/publication/Agent/revocation boundaries. P4 records the
bounded B03 UI exception and documentation handoff. Its integration requires the original gate and
independent approval on the exact commit; actual completion is the P4 merge record, not this text.
All four are documentation only: no policy API, schema, permission action, page, account grant or
running service has changed. Runtime remains the prior K01 checkpoint. A0 onward and K02 have not
started; stop after P4. See the [cards](tasks/K01-BPP-IMPLEMENTATION-CARDS-20261023.md).
New policy PG/concurrency/Flowable/browser acceptance and any target activation remain pending.

## K01 first-batch activation checkpoint — 2026-10-23

K01 Model/Egress catalogs and explicit binding in the existing Designer are `PASS_WITH_LIMITATIONS`.
API/Web now run exact source `eed082e`; current reads remain subject to Business and resource permissions.
Disposable PostgreSQL integration/restart and production-App isolated browser checks passed; Web lint,
typecheck, all 3467 tests and build passed. Original gate has no added failures: 3146 pass, 63 known
failure/error IDs, ruff 9 and mypy 53. Archived candidate/fallback passed 70/37 focused checks.
Minimum local activation retained all 91 measured table counts/hashes and protected files, including
old uncommitted D1/B5 work. K00 questions and 65536 compatibility remain; no supplier call was made.
At this earlier checkpoint Business permission policy was PROPOSED; the approved documentation above
supersedes that design status, without implementing it. Human visual approval, real-model performance,
other catalog kinds and whole V1 acceptance remain separate. K02 has not started.
See [K01 scope and evidence](tasks/K01-RESOURCE-CATALOG-20261023.md) and
[permission design](tasks/K01-BUSINESS-PERMISSION-DESIGN-20261023.md).

## K00 activation checkpoint — 2026-10-23 (historical)

K00 is `PASS_WITH_LIMITATIONS`: card-based Analyst questions and the existing 65536-token
creation-Business fix are enabled in the authorized local target, with API/Web source `806174c`.
The minimal Proposal fix preserves the original interview; database guards were not relaxed.
The real disposable PostgreSQL restart chain passed. Production-App isolated browser checks
and all 3418 Web tests passed; candidate and compatible rollback archives each passed 37
profile/truncation checks, actual validator and history compatibility probes.
Both live services passed source and health checks; 61 related table counts/hashes and all
protected files were unchanged. Startup and this verification made no real supplier calls.
Human visual approval and explicitly budgeted real-model performance remain separate; this
is not V1 acceptance or standard full-platform composition. K01 had not started at that checkpoint.
See [K00 scope and archive](tasks/RELEASE-V1-QUEUE-20261023.md) and the DEMO-17/19 records.
The earlier dated scheduling and implementation statements below remain historical.

## Analyst priority update — 2026-10-23

Human explicitly moved card-based Analyst questions (former H01) and activation verification of
Business Analyst output-limit fixes into priority package K00, ahead of K01–K07.
The 65536-token implementation is already merged; activation evidence and question-card UI remain open.
K00 retains the original compatibility, PostgreSQL restart, browser, rollback and real-call gates;
it does not wait for all of K05. Pure old-demo maintenance stays cancelled. This is scheduling only:
no implementation, deployment or supplier call has started. See the current queue for internal dependencies.

## Task queue reconciliation — 2026-10-23

Human requested documentation-only archiving, deduplication and prioritization at `release/v1 @ 39a765d`.
The current queue is [core business closure / later work](tasks/RELEASE-V1-QUEUE-20261023.md);
AUTOPILOT section 5A retains the historical rows. Completed scope is archived; no new implementation starts.
Unfinished operations solely for the old local demo are cancelled. Product compatibility, real integration,
release/rollback and Human acceptance gates remain. Earlier dated progress paragraphs below are historical,
not the current queue. Account-label implementation and activation are recorded complete in DEMO-14R;
its remaining Human visual confirmation is consolidated into H05. No V1 completion is claimed.

Release line: `release/v1` (created 2026-10-16) is the single line for the final release. It
is `codex/analyst-autonomy-20261016` merged with `codex/backend-closure-20261015`; see
[`RELEASE-V1-BRANCH`](tasks/RELEASE-V1-BRANCH.md). It does not yet meet the release conditions.
Work proceeds per [`RELEASE-V1-AUTOPILOT`](tasks/RELEASE-V1-AUTOPILOT.md): an ordered card queue,
executor self-planning and an objective merge gate.

Last reconciled: 2026-10-15 (backend closure review); dated records below are newer. V1 is in development and is not
complete. Release scope and acceptance remain governed by `docs/baseline/V1_DOD.md`.

## Account labels — 2026-10-18

Human approved [DEMO-14 option A](tasks/CR-DEMO-14-ACCOUNT-LABEL-001.md): a separate read-only
login-account label projection and dedicated minimum-read Keycloak client. DEMO-14P records
the contract, owning baseline and [execution cards](tasks/DEMO-14-ACCOUNT-LABEL-SPLIT-20261018.md).
Implementation, account-reader activation and username visual acceptance are pending; this
record does not claim the UUID display issue is fixed. Existing identity/profile/grants stay intact.
The preceding role-label fix DEMO-13 is merged at `7226a9c`; its local Web deployment and health
passed, with Human visual approval still separate.

## Analyst autonomy — 2026-10-16

[CR-S6-ANALYST-AUTONOMY-001](tasks/S6-analyst-autonomy-implementation-20261016.md) A1–A4b
are implemented on `codex/analyst-autonomy-20261016`: shared executable rules for propose,
readiness and TEST compile, Role catalog and rule guidance in the Analyst context,
deterministic normalization, and structured failed Turns with feedback (persisted by
additive migration 0074, amendment A4-M). A5 (Designer deploy
and Business Role policy editor) is stopped pending a Frozen UI Rules extension. The
uncoached Wave-1 rerun on `d96c4e7` scored 4/5 `PASS` and 1 `PASS_DRAFT` (baseline 0/5);
open findings: status model required by readiness but absent from the guidance,
start-time validation of task-only required fields, and long TEST timers.

T1.1 implements approved CR-002 F9-A and F10-A on
`codex/analyst-guidance-v2-20261016` from `eeab664`, in the single commit containing this
paragraph (`feat(analyst): modeling guidance v2 with required status model and start-only required fields`;
generated hash in the local T1.1 handoff). The Analyst guidance, domain and provider service now
record `analyst-modeling-guidance/2` with 17 rules for new Turns; the version field still accepts
`/1` and defaults to it because old saved Turn contexts are revalidated on read.
`test_analyst_autonomy.py` adds six tests, including a real service context constructed entirely
in memory; all 20 cases pass and existing assertions remain unchanged. The core contract changes
only the version values, with no field-structure change. The
[CR-002 implementation record](tasks/CR-S6-ANALYST-AUTONOMY-002.md#implementation-t11) lists
all changed files and validation: unchanged ruff 9, mypy 53/17 files, baseline PASS.
Full pytest remains for reviewer validation. No rebuild, restart or real call occurred; those
belong to T1.2.

## Current record — 2026-10-14

The Human reported silent manual status reads and explicitly authorized real-interface
debugging. [Read feedback](tasks/S6-analyst-read-feedback-20261014.md) is committed at
`4dd8cf9`: visible manual-read loading/acknowledgements and 600-second bounded
observation for the maximum-reasoning profile pass isolated browser/offline checks.
[Finite DSH diagnostics](tasks/S6-dsh-finite-diagnostics-20261014.md) preserves only
closed private receipt classifications before broad error mapping. Both recent real
calls are complete unknown; counts are 12 admissions/claims/completions, no unfinished
claim and no Proposal. Historical exact causes are not recoverable from existing
observations. At 16:34:02 the exact two Web/two API combined load completed; API PID
8795, retained Web PID 23072. Resources, health, anonymous authentication boundary,
all 97 protected paths and finite before/after state pass. Authenticated Chrome
manual reads now visibly acknowledge each read while preserving unknown and blocking
replay; database reconciliation is unchanged. Native Chrome access works without the
unavailable extension. No agent real call has occurred. The original 16:38:59 cutoff
remains unchanged; a separate new debugging-window decision is pending because the
remaining time cannot cover the 600-second reasoning deadline. Do not auto-renew.

## Previous Analyst core local load — 2026-10-14

The Human approved the exact 19-artifact Analyst core load and API restart, and future
minimum local deployments/API restarts after validated product changes. At 15:39
Asia/Shanghai [S6-ANALYST-CORE-LOAD-01](tasks/S6-analyst-core-local-load-20261014.md)
completed **PASS_WITH_LIMITATIONS** at source `1a1ccc6`: API PID 99723, retained Web
PID 23072. Changed artifacts, served modules and health pass; all 97 protected paths
and finite Draft/turn/ledger state are unchanged. Ledger counts remain 10/10/10 and
there is no unfinished claim. No agent-issued real request occurred. The explicitly
approved manual window runs **2026-10-14 15:38:59–16:38:59 Asia/Shanghai** and does not
auto-renew. Existing real connection evidence is passed; runtime eligibility is true
with `business-analyst-max/1`, no Agent strategy or Analyst consumption quota. Real
multi-turn/Proposal/confirmation/Draft/restart acceptance still awaits Human testing;
customer delivery is not passed. See the local record for constructor-policy expiry
and rollback limitations. Do not restart into an in-flight request.

## Previous offline core record — 2026-10-14

The Human approved [Analyst core offline closure](tasks/S6-analyst-core-offline-20261014.md)
and CR-S6-ANALYST-CORE-002: published-Agent strategy/consumption limits do not restrict
Business Analyst; it requests the selected model's highest supported reasoning. Codex
owns both frontend and backend. Base is `bbb394f`; implementation and isolated offline
verification are **PASS_WITH_LIMITATIONS**. The final pinned-DSH/synthetic-SSE/real-PG
chain passed questions → full workflow/form Proposal → explicit confirmation → Draft
revision 2. After disposable PostgreSQL restart a fresh application process read the
same Draft hash, confirmed Proposal and unchanged three ledger records. Exact invalid
Proposal domain rejection now ends failed without an endless generating state; it
does not hide authority/storage/version failures. No live load/restart, real request,
quota/account change or activation renewal occurred. The previous activation is expired.
The [minimum load plan](tasks/S6-analyst-core-minimal-load-plan-20261014.md) is a future
review item only. Preserve W04 and main-repository changes. Real Proposal/confirmation/
Draft/restart acceptance remains unproven until explicitly tested with the supplier.

## Previous stream-terminal record — 2026-10-14

The [DSH stream terminal investigation](tasks/S6-dsh-stream-terminal-20261014.md)
follows the Human's next explicit saved-Turn invocation. It received HTTP 200 after
4.3 seconds, then a current-state TimeoutError near the unchanged 30-second total
deadline; completion is unknown, with no Proposal. There are now eight retained
claims/completions. Finite trace aggregation found 1,219 allowed audit entries and
no permission rejection for that trace. Header success does not prove complete output.
Checkpoint `376d57e` repairs reproduced post-terminal EOF waiting, adjacent duplicate
current-state checks and masked timeout diagnosis. Independent review found no P1/P2;
the exact candidate passed 495 DSH/platform and 306 API tests under OS network denial,
plus static checks and 11 switch/rollback tests. It was locally loaded at 12:59:48
Beijing with only four production API overlays, retaining Web. API PID is 88437;
health and finite before/after state checks passed. All 97 protected paths are intact.
No real request, quota/window adjustment or old-receipt rewrite occurred; the existing
window still expires at 13:49:46 Beijing. Status is **PASS_WITH_LIMITATIONS** for this
repair; historical complete root cause and real core closure remain unpassed. Do not
request another blind paid attempt or turn old unknown into a successful result.

## Previous composer repair — 2026-10-14

The [Business composer and scope repair](tasks/S6-business-composer-scope-20261014.md)
addresses an input incorrectly disabled during pending/unknown analysis and a new
self-owned test Business rejected by the local single-Business activation. The new
Business has one saved accepted Turn and no job/admission/claim. Editing is separated
from sending; definite POST 403 recovery requires a fresh read plus explicit Human
continuation. The approved local scope covers the current Human's newly created test
modeling Businesses within the unchanged cutoff/window, with owner, TEST model,
current authority, exact egress, accounting and unknown protections retained. Existing
selection and account grants are unchanged. Code checkpoint `081fd8d`, independent
review, clean-candidate 2,048 frontend / 282 backend / 448 DSH checks, 85 local guard/
egress and 11 switch checks pass, as do TypeScript/build and isolated Chrome. At
12:00:37 Asia/Shanghai the exact one API/five Web overlay and local guard were loaded;
API restarted and Web process was retained. Health and served hashes pass. Read-only
before/after facts match, including seven claims/completions and no new provider work;
the new accepted Turn remains unstarted, old unknown remains unknown, and the original
selection is unchanged. The new Business satisfies the read-only scope predicate.
Approval still expires at 13:49:46; no quota/window, account or credential change
occurred. Status is PASS_WITH_LIMITATIONS. Human page verification and real Business
closure remain pending; authenticated UI was not automated and unknown was not retried.

## Previous terminal observation repair — 2026-10-14

The [Business terminal observation repair](tasks/S6-business-analysis-status-20261014.md)
addresses the Human's endless analysis spinner and GET loop. Finite read-only
reconciliation found two independent provider attempts: one blocked, one unknown;
the second Turn still generating while its completion had already closed. No Proposal
exists and Draft is still revision 1. This does not establish the historical unknown's
root cause. The candidate adds an owner-authorized, read-only receipt projection and
a 60-second bounded browser observation period, with explicit single reads afterward.
Unknown remains unknown, blocks another send and never releases or retries accounting.
Private finite diagnostic observations retain callback error classes without changing
execution semantics. Code checkpoint `ba9a2f6` passes clean-candidate 448 DSH/platform,
305 backend and 155 frontend checks, TypeScript, build and isolated Chrome checks.
At 11:34 Asia/Shanghai, exactly five API and six Web source overlays were locally
loaded; API restarted and the Web process was retained. Health, served module hashes
and non-sending qualification pass. Before/after read-only reconciliation matches all
retained facts: seven claims/completions, two Business attempts, Draft revision 1 and
zero Proposals/confirmations. No new provider request, quota/window change or migration
occurred; 97 protected paths are unchanged. The existing approval expiry is preserved.
Human verification of the authenticated page is pending; do not infer real Business
success or recommend another blind retry. The next ready investigation is the finite
cause of the retained unknown; Proposal/confirmation/Draft/restart closure is unpassed.

## Previous dialogue recovery — 2026-10-14

The [Business dialogue recovery task](tasks/S6-business-dialogue-recovery-20261014.md)
repairs natural conversation, truthful ongoing/error states, role-action eligibility and
owner-scoped recovery from Business context. A read-only reconciliation found the Human's
saved first Turn accepted without a job, admission, claim or Proposal; its fictitious goal
matches the approved scope, but an unnecessarily exact Business-name guard blocked work.
The guard is corrected without changing the saved input, window, quota or existing ledger.
Invocation preflight now returns finite rejection before 202; explicit continuation
requires a fresh unstarted Turn and never runs on reopening or polling. Code checkpoint
`c0782fd` passed clean-candidate 448 DSH, 181 API and 165 frontend checks, TypeScript,
build and isolated Chrome interaction/visual checks. At 10:59 Asia/Shanghai its exact
seven API and ten Web sources were locally loaded; the Web process was retained.
Live health, served resource hashes and non-sending qualification pass. Read-only
reconciliation still finds the same accepted Turn with no provider job or new ledger
rows. No agent-triggered real request occurred. The Human may explicitly continue this
saved turn within the unchanged approval expiry, 13:49:46. Real Proposal, Human
confirmation, durable Draft and restart readback remain pending.

## Previous Business core load — 2026-10-14

The approved [Business core continuation](tasks/S6-dsh-business-core-20261014.md)
separates retained connection proof from current Business-call approval. The Human
waived aggregate consumption limits for this local fictitious-data test; the default
policy stays enforced, and explicit meter-only retains per-call ceilings and accounting.
Code checkpoint `36cf200`, independent review, 448 existing DSH/platform checks,
58 qualification/probe checks and 85 frontend checks pass, including on the clean
candidate. TypeScript and Vite build pass with the existing chunk-size warning.
At 10:05 Asia/Shanghai the minimum API and four Web files were loaded; API restart,
live health/resource checks and real-database non-sending qualification passed.
The retained connection is real-provider passed; runtime eligibility is true, without
a blocker. Provider ledger counts are unchanged and no real model request occurred
in this continuation. Finite task validity ends at 13:49:46 and is not auto-renewed.
The local activation selects one new fictitious Business/Conversation and its exact
Public-data egress, preserving old quotas, records and the 31 W04 candidates.
Proposal → Human confirmation → durable Draft → restart readback remains pending.

## Previous live record — 2026-10-14

The Human-approved [local DSH deployment](tasks/S6-dsh-local-deployment-20261014.md)
is loaded: the minimum API candidate based on `5afde05` and the single connection
component passed live health/resource checks. The API explicitly selects DSH and
temporary development access; Business generation remains closed. No migration,
quota replenishment, real role grant or agent-triggered model request occurred.

The Human's one real connection test completed at 2026-10-14 09:18:05 Asia/Shanghai.
Read-only PostgreSQL reconciliation confirms `passed / real_provider`, one attempt,
matching claim/completion/current-policy associations, eight input tokens and one
output token. Platform accounting recorded one minor unit; this is not a supplier
invoice. The one-click allowance is consumed. Do not repeat the connection test.

Platform allocatable balance is now CNY 15.78 with two aggregate attempts remaining;
both CNY 2.11 allocations remain reserved by the existing aggregate policy. Business
generation remains explicitly closed (`allow_analyst=false`, no allowed Business).
The page's generic "runtime configuration or quota" message does not mean quota was
exhausted. Real connection is passed; Proposal/confirmation/Draft persistence and
restart acceptance remain pending. The next bounded code task must separate reusable
connection evidence from new Business-call approval without changing historical
admissions, retrying unknowns or opening a paid window implicitly.

## Previous candidate record — 2026-10-13

The newest candidate is [DSH page connection](tasks/S6-dsh-page-connection-20261013.md).
The real DSH/host transport is now explicitly selectable in the existing page backend;
448 offline Python checks and 53 frontend checks pass. A candidate built from the
currently running `469a34c` base plus the exact runtime overlay also passes the same
448 checks, excluding W04. It is **not loaded**. The earlier paid window expired at
18:00 Beijing; no renewal, quota mutation or real request occurred. Loading the API
requires a separately approved restart, and a new valid window/balance check precedes
any user click. PostgreSQL persistence/restart and live supplier acceptance remain unproven.

Codex owns product direction, contracts, frontend, backend and review. The preceding
bounded task is [DSH platform offline integration](tasks/S6-dsh-platform-offline-integration-20261013.md),
status **PASS_WITH_LIMITATIONS**. It continues the pinned DSH integration and introduces
the Human-approved [temporary development permission mode](baseline/TEMPORARY_PLATFORM_ACCESS.md).
The old Cursor writer assignment and isolated-only phase boundary are superseded within
that task's explicit scope.

At that preceding checkpoint, the platform service composition passed offline: connection probe, credential/current
checks, claim accounting, Analyst Proposal, explicit confirmation and Draft readback
over retained in-memory test state. The combined suite has 372 passes, also reproduced
without the 31 protected W04 candidate files; relevant frontend tests have 44 passes.
No PostgreSQL persistence/restart, real provider call or customer-delivery claim follows
from these results. The task record contains exact scope, evidence, limits and rollback.

No service, worker, quota, real grant or database has been changed by this task. The
development permission mode is implemented and tested but not loaded in the running
system. The newest candidate above completes real-transport composition offline;
isolated PostgreSQL persistence remains a separate acceptance gap. Deployment and
paid testing still require their bounded loading/window approval.
The earlier real-test window is not automatically renewed.

## Completed foundations

- The Windows host and development tools have completed a read-only preflight.
- The empty public GitHub repository was created manually and rechecked before local initialization.
- The local repository has been initialized on `main` for the S0-00B2 baseline.
- Phase 3 Technical Spike 2, Business Capability to DSH Runtime Adapter, completed on its isolated spike branch with verdict `PASS_WITH_LIMITATIONS`.
- The Spike used a fresh repository-local checkout of official DSH `dsh-v0.1.6-alpha.2` at commit `ddefc45fbc7f8e46dd73185e68295696d1297887`; DSH Core remained unchanged.
- The result validates an out-of-process, platform-owned adapter boundary only. It is not formal product implementation.
- Phase 3 Technical Spike 3, Keycloak + Platform User + Casbin, completed in an independent experiment directory with verdict `PASS_WITH_LIMITATIONS`.
- Keycloak `26.7.4` is pinned by immutable image digest; PyCasbin `1.43.0` is pinned by package hash and upstream commit. All 15 automated tests passed.
- The result freezes the V1 authentication/identity/authorization responsibility boundary only. It is not formal product implementation.

## In development

- Stages S1 to S5 and the S6 reuse-first V1 work are implemented in `apps/api`, `apps/web`,
  `services/workflow-adapter` and `migrations/platform`. The fresh-install manifest registers
  70 migrations after [T0.8](tasks/MIGRATION-MANIFEST-AUDIT-20261016.md); database validation of
  that combined sequence remains pending. Per-slice status lives in `docs/tasks/`.
- Domain, authorization, immutability and audit boundaries are broad and test-covered. Evidence
  is synthetic: real model, real channel, real external business systems and human visual
  approval remain pending.
- The model configuration, encrypted TEST credential and default-off owner-only Key reveal
  paths are implemented. Real Provider execution remains gated by its separate admission.

## Known gaps

The current end-to-end gap list is
`docs/reviews/backend-closure-3add19e-20261015/REPORT.md` (items B01 to B19). In summary, with
the default launch configuration the main product chain does not run end to end:

- Workflow dispatch requires an explicit engine file and an admitted local Flowable.
- Ordinary Agent routing, Analyst generation, capability runtime and event delivery are not
  composed by default.
- The resource catalog cannot satisfy every Test Ready dependency (CR proposed). v5 plugin
  execution is approved but not implemented beyond its migration; Calendar remains blocked.
- Migrations 0060 (local notification journal) and 0068 (Agent delivery) are committed and
  tested on a disposable database but are not part of the fresh-install manifest yet. Agent
  delivery has a default-off Query registration hook; no delivery worker or Gateway runs.
- The knowledge engine, WeCom/Feishu channels, S7 release/PROD and full delivery orchestration
  are not implemented or not admitted.

### Not started at that time

- S7 release channel and PROD promotion implementation
- Real enterprise channel integration
- Single-customer delivery orchestration, backup/restore and upgrade/rollback evidence

This status file intentionally excludes computer names, personal filesystem paths, private email addresses, internal network details, credentials, and internal design material.


### 2026-11-01 retained identity recovery and G/H verification

The approved data-preserving Keycloak recovery executed through the Human's private terminal:
backup, isolated restore, one bootstrap and same-node restart passed. Web/API/realm discovery
returned 200 and the localhost issuer matched. The first runner's preflight-only failure remains
recorded; v2 passed independent 22-case synthetic review before execution. Temporary-admin login
is verified and Human saved the original administrator password. The temporary session was signed
out; independent original-admin login, temporary-account removal and the three ordinary TEST
accounts remain pending. The Human approved immediate post-create disable for each credential-free
test user because the fixed console creates users enabled; no account has yet been created.

G v2 source-processing/report UI passed 221 Web files / 3734 tests and its Human visual review.
G API and owned PostgreSQL validation are checkpointed at c8c1e25; exact split-run counts and the
failed broad fixture grouping remain in the active execution record. Approved H adds an explicit
bounded Markdown mapping while retaining original File quotes and unchanged exact-byte validation.
The final H Web snapshot passed 221 files / 3773 tests, typecheck, lint and build. Its full-original
desktop and 390px synthetic reports passed browser checks and Human visual review. H isolated
mapping/provider/publication checks also passed with exact source manifests; the active execution
record owns their scoped counts. No G/H code or proposal SQL has been loaded into retained TEST,
and no actual engine/model call is evidenced by these synthetic checks. K01 and GATE-DEP-01 remain
open; original passed Agent/Business and withdrawal/cancellation evidence remains preserved.


### 2026-11-01 captured snapshot and supplemental recovery

The approved platform backup/owned restore now passes its bounded comparison: all 17 canonical
categories across the actual 184 tables match the captured source, with only three standard
PostgreSQL initdb grantor labels normalized. The successful restore-only retry reused the opaque
archives and did not contact retained TEST; the exact clone was removed. Earlier comparator and
cleanup-classification failures remain recorded. This does not install the four proposal SQL
files, prove password/external-key recovery or authorize retained activation.

A separate LiteLLM ARM64 container-deletion/recreation case passes explicit synthetic journal
export/import: old command replays made zero upstream requests and one new command made one.
Both exact containers were removed. Original 48-case architecture runs were not repeated.
No real provider, formal accounting composition or dependency admission follows.

Original-admin and business login remain unverified after the reported spinning attempts; no
three-account K01 identity/grant has been created. Concrete F4 isolated-engine and bounded manual
binding-UI proposals are pending. The active extended task owns evidence hashes and limitations;
K01, actual rc2 integration and aggregate GATE-DEP-01 remain open.


### 2026-11-01 captured-snapshot proposal upgrade and rollback

A separate owned clone now passes the four-proposal transaction rehearsal against the captured
actual platform snapshot: 184 original tables become 219, all 35 additions are empty, and all
4,713 original canonical projection entries remain. Reverse-order down commits restore all
17 original fingerprints. The exact clone was removed; no retained source connection, new dump,
fresh installer, retained DDL or activation occurred. This closes the bounded empty-proposal
rehearsal evidence, not nonempty-history rollback or current TEST deployment. The active task
records the exact inputs, result hashes and preserved limitations.


### 2026-11-01 approved isolated execution and identity entry

F4 isolated execution with same-path repair and the bounded manual Human binding UI are now
explicitly approved; owning baselines and the active task record the scope. V4 refused before
any resource creation for insufficient nominal memory margin. V5 reduced only the selected
Elasticsearch memory/heap caps and passed its fresh capacity check, then failed MySQL readiness
before any rc2 execution. Both newly created support resources were removed and both failures
remain recorded. Diagnosis continues; no provider call, dependency admission or target SQL
installation occurred. Manual-binding code/review is in progress; browser/Human acceptance is
pending. Business-platform admin reading is restored, while the Keycloak Users action requested
fresh authentication. No three-account K01 identity/binding/grant has been created.


### 2026-11-02 identity preparation and F4 startup limits

Manual-binding checkpoint1fbe981 passed119 focused tests, synthetic browser verification and
Human approval of five screenshots. Its four production Web files are synchronized and read back
in TEST without an API restart or binding write. The existing original-admin management session
is usable again. The three approved Keycloak accounts now exist and were immediately disabled;
their three Platform Humans and exact manual identity bindings subsequently returned matching
success receipts and unique enabled GET rows after normal business-admin login. No assignment,
grant or new credential has been added. Keycloak accounts remain disabled; Human password setup,
normal three-user login, independent original-admin login and temporary-admin cleanup remain
pending. Recovery is not repeated. Exact IDs and evidence are in the active task.

F4 v6 and v7 bounded diagnostics confirmed MySQL OOM before rc2 started, with all exact new support
resources removed. Reviewed v8 adds only two supported MySQL capacity options;34 pure preparation
tests pass, but its fresh capacity check refused before creation at1013.55 MiB nominal margin,
below the unchanged1024 MiB threshold. No actual rc2 execution, provider call, retained SQL or
dependency admission follows. Earlier failures remain recorded. K01 and GATE-DEP-01 remain open.


### 2026-11-02 R/U/N approval

Human approved the isolated-role and bounded runtime/policy editor supplement. It resolves the
observed old-role cross-business scope conflict; implementation continues on the task branch.
No new role assignment/grant, three-user login, backend/schema change or K01 closure is implied.
A read-only capacity review confirmed six historical test containers are auto-remove, including
four anonymous PG volumes. Whole-VM memory enlargement therefore needs a concrete preservation
plan and is not executed; F4's pre-create failure remains unchanged.


### 2026-11-02 — published r26 Agent ordinary acceptance

The same enabled Agent Version `027a585c-d1bb-40b3-ae94-c2f2d6370b53@4` now passes all three
requested ordinary-language paths in current ENFORCED TEST: A/B complete a new repair, A receives
the exact published K@2 source, and unrelated music chat produces ordinary conversation without a
Business effect. Eight browser turns are completed. One final read-only observation and offline
comparison verify six one-to-one confirmed Action/Runtime-command chains, all succeeded; twelve
current Business Policy audits allow the pending/dispatch stages. The seven real-provider
completions are the six Actions plus chat; the knowledge turn has zero provider calls and zero
Business effects. Exact utterances, actors, commands, source hash and evidence are in the active record.

New instance `a78dc309-52cd-4e7b-a215-14f91d2ee0e5` is fixed to r26, source Conversation,
Business completed/workflow completed, with no active task; A also verified its terminal browser
page. C sees no entry and receives 403 on A's Conversation, with send/confirm disabled and no C
write. B performs both dispatch and handling; different-human transfer was not exercised.
The two original completed-instance projections and original knowledge publication metadata remain
unchanged. Earlier a394 outcome-unproven evidence remains retained without replay. This closes only
the three r26 Agent acceptance paths; the remaining K01 matrix, actual rc2 qualification and
GATE-DEP-01 remain open. No new environment, grant, dependency admission or Human visual approval
is inferred from this record.

## 2026-11-03 — remaining validation continuation

Human retained the DSH/security exclusions. A fresh Web regression exposed two untranslated TEST
labels; their scoped repair passes all **4047 Web tests**, lint, typecheck and build. The running
Web's nine stale-test/private-callback type errors are resolved without committing private buttons;
its typecheck/build and **175 focused tests** pass, and the actual K@3 page was revisited read-only.
Current CI Python mypy passes **957 files**; two helper lint findings were fixed, with CI Ruff and
**65 pure helper tests** passing.

A current platform backup was actually restored in a dedicated database on the existing PostgreSQL
service: **220 tables / 168658 rows**, sequences and schema matched, with only five exact equivalent
AND-parenthesis forms normalized. The source database is unchanged; the retained verification
DB has connections disabled. Same-cluster proof does not cover global-role/credential/engine-volume
or new-host disaster recovery. BPP's historical 404 green nodes are combined evidence, not a clean
full-suite rerun. Different-person transfer awaits the explicit identity/permission supplement
[CR-K01-DISTINCT-TRANSFER](tasks/CR-K01-DISTINCT-TRANSFER-20261103.md). No admission or overall V1
completion claim follows; details and preserved failures are in the active work-order record.

## 2026-11-03 — same-r26 distinct-person transfer continuation

Additional transfer acceptance is **FAIL / awaiting two concrete scope decisions**; previously passed
Business r26, knowledge r3 and Agent r5 evidence is preserved. The approved normal-browser setup
created D and exactly two memberships, one role and three TEST/r26 policies; all174 prior rules
are retained. Web transfer permission entry was repaired and loaded: 4051 full tests,91 focused,
typecheck/lint/build and current-Web typecheck/build all pass. Other505 running source files and
20 protected tracked paths remain unchanged; no API restart, schema or paid call.

New instance816f112f completed A start/submit and B claim. B's no-grant transfer denial was recorded;
after the approved grant, target eligibility still rejects D because the frozen current-node Role
is also required. D's password passes authentication but VERIFY_PROFILE requires an email excluded
by this supplement. Neither condition was bypassed. The original approved plan missed the node-role
requirement; the [concrete CR supplement](tasks/CR-K01-DISTINCT-TRANSFER-20261103.md) requests only
fictional profile values and temporary dispatcher membership, removed after this test. Neither is
applied. C sees403/no fields; no transfer command has been sent. Continue this exact task after the
Human decision. Details, preserved operational failures, limitations and unrun checks are in the
[active record](tasks/WORKORDER-EXTENDED-QUALIFICATION-20261031.md).

## 2026-11-03 — same-instance transfer and temporary membership cleanup

The Human approved D's required fictional profile and temporary dispatcher membership, with removal
on completion. The same instance816f112f now completes B transfer → D dispatch submit → D handle
claim → D completion through normal browser actions; all seven retained commands succeed and all
three tasks, Business and workflow are completed. The original dispatch task is preserved, with B's
participant closed and D's participant taking over. No passed precondition was replayed.

Temporary assignment44d7db37 is now revoked, with retained disabled/Outbox facts. The existing UI
has no revoke control; normal administrator PKCE authentication and the existing formal role API
performed this exact authorized cleanup once. Browser readback shows only B in the dispatcher role;
D keeps exactly the two originally approved memberships. All174 original policies plus the three
approved additions remain, C has no Business membership, and four original completed instances,
knowledge publication, provider ledger and Agent versions/availability are unchanged.

Scoped result: **PASS_WITH_LIMITATIONS**. No new product-code change or service restart in this
continuation; previous87a6f74 validation remains. Fresh browser/receipt/audit/Outbox/preservation/TLS
checks pass. There is no separately captured public Flowable assignee GET or new Human visual
approval. Original paused suites, dependency security exclusions, old S FAIL and broader unclosed
K01/GATE-DEP-01/V1 claims remain. The active record distinguishes this Runtime test from the earlier
same-Agent natural-language acceptance; it does not claim a new r5 six-action replay.
