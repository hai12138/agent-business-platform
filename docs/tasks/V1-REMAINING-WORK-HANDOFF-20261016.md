# V1 剩余工作评估与执行交接（面向后续 GPT 执行）

Status: **ACTIVE 2026-10-16. 评估与计划文档，不授权任何实现。** 每张任务卡只在 Human owner 明确说
"执行卡 Tx.y" 后才可开始；需要 CR 的卡，CR 批准前只能写 CR，不能改代码。

本文写给两类读者：Human owner（决定顺序、批准 CR、提供真实凭据/系统）和执行模型（按卡逐张执行）。
执行模型必须先读 `AGENTS.md`、本文第 4 节，再读所领任务卡。

## 1. 结论

- V1 **未达到交付**。已经做到的是"本地 TEST 链路"：
  - Human 通过与 Analyst（真实 DeepSeek/DSH）对话生成 Blueprint；
  - 冻结、编译到 Flowable、部署 TEST、发起实例、处理人工任务。
  - 陌生 Business 自主成功率：Wave-1 为 4/5，样本只有 5 个。
- 离 `docs/baseline/V1_DOD.md` 的差距集中在 6 类：
  1. 代码分散在多条分支，没有一条可发布主线；
  2. 产品默认组合（worker、Gateway、Outbox 等）仍靠私有 launcher 开关；
  3. 真实外部系统、企业微信/飞书、知识引擎三项真实集成为零；
  4. S7 发布/PROD/回滚未实现；
  5. 交付编排、备份恢复、升级回滚、内网镜像门未实现；
  6. 采购、工单、第三个陌生 Business 三条真实验收与 Human 视觉验收都未做。
- 剩余工作按风险分三类：
  - **A 类**：执行模型可按卡独立完成；
  - **B 类**：设计/CR 批准后，执行模型按卡实现；
  - **C 类**：需要 Human 的决定、真实凭据/外部系统，或更强模型做设计。后续执行模型不应自行设计 C 类。

## 2. 当前事实（2026-10-16）

### 2.1 代码线（必须先收拢）

| 分支 | HEAD | 内容 |
| --- | --- | --- |
| `main` | `7f53e45` | 2026-09-20，落后很多，不要直接在上面开发 |
| `codex/s6-c5-runtime-20261008` | `3add19e` | 两条主线的共同基点 |
| `codex/analyst-autonomy-20261016` | `2121fe3` | **当前运行代码的来源**：DeepSeek/DSH 线 `247a50f` → 真实意图 `1720029`（0073）→ Analyst 自主 A1–A4b（0074）。相对基点 56 个提交 |
| `codex/backend-closure-20261015` | `b5384f0` | 后端收口记录、launcher 开关、0060/0068 接管、Key reveal `cc3a854`（默认关闭）、BPMN 布局修复 `b7bddfd`。相对基点 21 个提交 |

- 两线同时修改了 21 个文件。主要是两套各自实现的"已保存 Key 显示"（`contracts/model-key-reveal.v1.md`、
  `model_credentials/*`、`SavedModelKey.tsx` 等），另有 `main.py`、`tools/local_acceptance/api.py`、
  `docs/PROJECT_STATUS.md` 和 3 份 baseline 文档。
- 另有旁支未被两线包含：
  - `security-live`（2 个未应用提交）；
  - `business-agent-test-ui`（5 个）；
  - `real-dashboard`（2 个）；
  - `branded-login-theme`、`model-form-usability`、`real-model-form`、`real-requirements`、
    `reveal-ingress-runtime`（各 1 个）。

  需要逐个判断是被替代、需要并入还是放弃（决定 D2）。

### 2.2 受保护的工作（任何卡都不得修改、暂存、提交或清理）

- `.local/deepseek-test-activation-20261012/source` 中 31 个未提交的 W04 文件。
- `tmp/web-release-1b16110` 与 `/private/tmp/abp-web-release-1b16110` 两个 Web 镜像中已有的改动。
- 主仓库 checkout 中已有的未跟踪文件：
  - `apps/web/tsconfig.tsbuildinfo`
  - `docs/reviews/S5-AUDIT-82bdece*`
  - `docs/reviews/core-principles-22d3aec-20261003/`
  - `docs/tasks/PHASE3-SPIKE2-*`、`docs/tasks/PHASE3-SPIKE3-*`
  - `docs/tasks/S6-agent-durable-runtime-20261010.md`
  - `spikes/`
- `.local/` 下全部内容：私有 launcher、DSN、密钥、证书和证据。只能按卡读取指定的非秘密文件。

### 2.3 本机运行环境（只读事实，不要重启或停止，除非卡里写明且 Human 批准）

| 服务 | 位置 |
| --- | --- |
| API（`d96c4e7` 候选，私有 launcher 启动） | `https://localhost:19444` |
| Web（来自 `tmp/web-release-1b16110`） | `https://localhost:19443` |
| Keycloak | `19445` |
| Flowable | `127.0.0.1:19446` |
| 运行库（已含 0074） | PG `55434` |
| 一次性测试 PG 容器 `abp-agent-intent-pg-20261015` | `55432` |

- **禁止触碰 `55433`**（`armdev-20261008-s1-platform-db-1`）。
- CI 的 `infra/compose.s1-test.yaml` 也使用 `55432`。本机跑这套测试前必须先确认端口；
  冲突就停，不要停掉现有容器。
- **真实模型准入窗口于 2026-10-16 21:33（北京时间）= 13:33 UTC 到期。** 到期后：
  - 真实 Analyst / Agent 意图调用会被拒绝；
  - 重新准备与重启 API 属于 C 类操作，需要 Human 批准，最好由更强模型或 Human 操作；
  - 执行模型发现到期就停止并报告。
- 服务证书是 2026-10-16 用原 CA 重签的 7 天证书，约 2026-10-23 到期，CA 到 2026-11-08 到期。
  续签属于 C 类。

## 3. DoD 差距总表

状态取值来自 V1_DOD：Implemented / Automated PASS / Human Visual Approval Pending /
Real Integration Pending / Blocked。

| DoD 要求 | 当前状态 | 阻塞与对应工作包 |
| --- | --- | --- |
| Analyst 对话生成 Blueprint、冻结、TEST | Implemented；本地真实链路 4/5 | F9–F11（P1），A5 UI（P1） |
| Web + H5 可用 | Implemented（Web）；H5 未系统验收 | UI 缺陷（P1）；Human 视觉验收（P5） |
| Conversation API | Implemented，未做真实外部渠道 E2E | P3 渠道 |
| Agent 路由/意图 | 真实意图已实现（私有 launcher） | 产品默认组合（P2） |
| Workflow dispatch / Flowable | 本地可跑，launcher 开关 | P2 |
| Outbox 投递 | launcher 开关 | P2 |
| Resource catalog（B04）、worker 公平性（B13） | CR PROPOSED | D5、D6 → P2 |
| v5 插件（B05） | CR-S6-C5-001 已批未完成；日历被 CR-S6-C5-002 阻塞 | P3 |
| 知识引擎/RAG（B06） | 未准入（GATE-DEP-01） | D7 → P3 |
| 真实外部系统读 + 幂等写，含超时/unknown/对账/重复回调/回滚（B07） | Real Integration Pending，零 E2E | D8 → P3 |
| 企业微信或飞书一个真实适配器（B09） | 零代码 | D9 → P3 |
| TEST→PROD 同一不可变版本 + 回滚路由（B10） | 设计 PROPOSED；0066/0067 预留 | D10 → P4 |
| 单客户部署、备份恢复、升级回滚、内网镜像门（B11） | 未实现 | P4 |
| 硬门：Flowable、DSH Gateway、Keycloak、Casbin、PG、模型/RAG 的不可变制品 | 部分；Gateway 仅 win32/linux 包 | P2/P4 |
| Data Egress Policy | 未证明 | P3/P4 |
| 采购、工单、第三个陌生 Business 真实端到端 | 未开始 | P5 |
| 证据 | 全部为合成或本地证据（B17） | P5 |
| 既有测试失败 B18（Web 4 个）/ B19（grant plan） | closure 线存在；autonomy 线 Web 2115/2115 通过 | 收拢后复核（P0） |

## 4. 执行模型工作规则（每次会话必须遵守）

1. **一次会话只做一张卡。** 完成或停止后输出交接，不自动开始下一张。
2. **开始前**：
   - 读 `AGENTS.md`、`docs/baseline/EXECUTION_PROTOCOL.md`、本卡"必读"列出的文件；
   - 运行 `git status --short`、`git branch --show-current`、`git log --oneline -5`；
   - 把已有改动记为受保护。
3. **只改本卡"允许修改"列出的路径。** 需要改别的文件就停止，写 `STOP REPORT`：
   为什么需要、改哪里、可选方案。
4. **遇到以下情况立即停止，不要自己选方案**：
   - 文档与代码冲突（写 `CONFLICT REPORT`）；
   - 需要新增依赖、迁移、权限动作、公共契约字段或 UI 入口，而本卡未写明；
   - 测试失败且原因不在本卡范围；
   - 需要真实凭据、真实外部系统或生产操作；
   - 准入窗口或证书到期。
5. **绝对禁止**：
   - `git push`、`rebase`、`reset`、`clean`、`--force`、`commit --amend`、删除分支；
   - 删除或放宽测试断言；
   - 读取或打印任何密钥、密码、DSN、token，或 provider 请求/响应正文；
   - 改动 `55433`、Keycloak 容器或其他服务；
   - 自动重试真实模型调用；
   - 替 Human 登录或创建账号；
   - 使用真实客户数据。测试数据一律标"（虚构）"。
6. **提交**：
   - 在卡指定的分支上，`git add <明确路径>`；
   - 先看 `git diff --cached --name-only` 和完整 `git diff --cached`，再提交；
   - 不提交 `.local/` 和受保护路径。
7. **验证**（按卡要求运行，结果如实写入交接）：
   - Python：
     - `uv run --project apps/api ruff check apps/api tests tools`
     - `uv run --project apps/api mypy apps/api/agent_platform_api apps/api/tests`
     - `uv run --project apps/api pytest <指定测试>`
   - Web：`pnpm lint && pnpm typecheck && pnpm test && pnpm build`
   - 文档、baseline、契约变更：`python tools/validate_baseline.py`（本机没有 `python` 时用 `python3`）
8. **交接格式**（EXECUTION_PROTOCOL 规定）：TASK / STATUS（只能是 `PASS`、`PASS_WITH_LIMITATIONS`、
   `FAIL`）/ BRANCH / COMMITS / 读过的来源 / 改动文件 / 验证命令与结果 / 冲突 / 限制 / NEXT READY。

## 5. Human 需要先做的决定

执行模型不得代为决定以下事项。

| ID | 决定 | 建议 |
| --- | --- | --- |
| D1 | 两套 Key reveal 实现保留哪套 | 保留 autonomy 线（`a8971ba`/`1b16110`/`c4106df`，即当前运行的版本）。closure 线 `cc3a854` 不再并入；如其有额外安全断言（如 nosniff、OpenAPI 断言），作为测试补到保留版本 |
| D2 | 旁支逐个处理 | 由卡 T0.1 出清单后决定 |
| D3 | 整合分支名与基点 | 以 `codex/analyst-autonomy-20261016` 为基，新建 `codex/integration-20261017`，`--no-ff` 合入 closure 线 |
| D4 | CR-S6-ANALYST-AUTONOMY-002（F9/F10/F11） | 批准 F9-A、F10-A、F11-A；另起 F10-B |
| D5 | CR-BC-B04 catalog | 读 CR 后决定 |
| D6 | CR-BC-B13 worker 公平性 | 读 CR 后决定 |
| D7 | 知识引擎准入（GATE-DEP-01） | 需要 Human 选定制品与来源，执行模型不得编造版本或哈希 |
| D8 | 用哪个真实外部系统做读 + 幂等写 | Human 提供测试租户与凭据交付方式；先批准"秘密传递设计" |
| D9 | 企业微信还是飞书 | 选一个，并提供测试企业与回调可达地址 |
| D10 | S7 发布通道设计（`S7-release-channel-design-20261010.md`） | 批准后才能用 0066/0067 |
| D11 | A5 UI CR（`CR-S6-ANALYST-AUTONOMY-A5-UI`） | 批准部署按钮与业务角色能力编辑 |
| D12 | 3 个验收 Business 的真实业务描述与验收人 | Human 提供，不要由模型编写（避免"自己出题自己考"） |

## 6. 工作包与任务卡

卡片顺序就是建议的执行顺序。标签 A/B/C 见第 1 节。

### P0 收拢到一条可发布主线（最先做；不做的话，后面每张卡都在错误的分支上）

**T0.1 代码线盘点（A，只读 + 写一份文档）**
- 必读：本文 2.1；`git worktree list`。
- 分支：在主仓库当前分支 `codex/backend-closure-20261015` 上只新增文档。
- 允许修改：新建 `docs/tasks/CODE-LINE-CONSOLIDATION-PLAN-20261017.md`。
- 步骤：
  1. 对 2.1 列出的每个旁支，执行 `git cherry codex/analyst-autonomy-20261016 <branch>` 和
     `git log --oneline codex/analyst-autonomy-20261016..<branch>`。逐提交列出改了哪些文件，
     以及 autonomy 线上是否已有同名文件的较新实现（`git log -1 codex/analyst-autonomy-20261016 -- <file>`）。
  2. 列出 `git diff --name-only 3add19e codex/backend-closure-20261015` 与 autonomy 线的交集
     （应为 21 个文件），每个文件写清两边各自改了什么（`git log --oneline 3add19e..<line> -- <file>`）。
  3. 每个文件、每个旁支给出建议：保留 autonomy / 保留 closure / 两边合并 / 需 Human 决定。
     Key reveal 一律标"按 D1"。
  4. 只写文档，运行 `python tools/validate_baseline.py`，提交该文档。
- 停止条件：完成文档即停。不得创建分支、合并或 cherry-pick。

**T0.2 创建整合分支并合并（B，D1–D3 批准后）**
- 允许修改：T0.1 文档中批准的冲突文件；整合记录 `docs/tasks/INTEGRATION-20261017.md`。
- 步骤：
  1. `git worktree add .local/worktrees/integration-20261017 -b codex/integration-20261017 codex/analyst-autonomy-20261016`
  2. 在该 worktree：`git merge --no-ff codex/backend-closure-20261015`。
  3. 冲突文件严格按 T0.1 批准结果处理。遇到计划未覆盖的冲突，执行 `git merge --abort` 并停止报告。
  4. 迁移文件按编号核对 `migrations/` 是否重复编号、是否同号不同内容。有就停止。
  5. 跑全套验证：第 4 节第 7 条全部，加 `python tools/validate_baseline.py`。
     数据库测试需要一次性 PG，端口冲突就停。
  6. 提交合并；在整合记录里写清每个冲突的处理与测试结果。
- 停止条件：合并提交完成且验证结果已记录。不得把整合分支合入 `main`。

**T0.3 旁支并入（B，按 D2 逐个）**
- 每个旁支一张子卡：`git cherry-pick -x <commit>` 到整合分支，跑相关测试，单独提交。
  冲突即 `git cherry-pick --abort` 并停止。

**T0.4 既有失败复核（A）**
- 在整合分支跑全量 Web 和 Python 测试，对照 B18/B19 原始描述
  （`docs/reviews/backend-closure-3add19e-20261015/REPORT.md`）。
- 只记录现状；修复需另开卡并说明根因。

### P1 Analyst 自主闭环（目标：陌生 Business 至少 90%）

**T1.1 实现 CR-002 的 F9-A + F10-A（A，D4 批准后）**
- 分支：整合分支（P0 未完成时，用 `codex/analyst-autonomy-20261016` 的 worktree，并在交接里注明）。
- 允许修改：
  - `apps/api/agent_platform_api/analyst/guidance.py`
  - `apps/api/tests/test_analyst_autonomy.py`
  - `docs/tasks/CR-S6-ANALYST-AUTONOMY-002.md`（状态与实现记录）
  - `docs/PROJECT_STATUS.md`（一段话）
- 步骤：
  1. `ANALYST_GUIDANCE_VERSION` 改为 `"analyst-modeling-guidance/2"`。
  2. 把 `"Fields use stable UUIDs; ui_fields reference existing field ids. If statuses exist, exactly one is initial."`
     改为两条规则：
     - `"Fields use stable UUIDs; ui_fields reference existing field ids."`
     - `"Define the Business statuses: at least one, exactly one initial. TEST readiness requires a status model."`
  3. 新增一条规则：
     `"required: true means the person starting the Business must supply the field at start. A field first filled by a later task stays required: false."`
  4. 测试中断言：版本为 `/2`；两条新规则存在；旧句 `If statuses exist` 不存在。
     已有断言不得删除或放宽；如有断言写死 `/1`，改为 `/2` 并在交接中说明。
  5. 运行 ruff、mypy、`pytest apps/api/tests/test_analyst_autonomy.py`，再跑全量 pytest。
- 停止条件：提交完成即停。重建候选、重启 API、真实重跑属于 T1.2。

**T1.2 重建、重启与 Wave-1 重跑（C）**
- 需要私有 launcher、准入窗口和浏览器内的 Human 登录会话，执行模型不具备这些条件。
- 由 Human 带更强模型执行，或 Human 按 `ANALYST-AUTONOMY-BASELINE-20261015.md` 的 Wave-1 协议手工执行。
- 上限：真实调用 ≤ 15 次，provider 尝试次数 1。

**T1.3 A5 UI（B，D11 批准后）**
- 内容：Designer 部署按钮（B20）与业务角色能力权限编辑。
- 必读：`docs/baseline/UI_BASELINE.md`、`docs/baseline/FROZEN_UI_RULES.md`、`docs/frontend/` 相关映射、A5-UI CR。
- 只实现 CR 批准的入口与 API 调用。视觉布局与 Figma 不一致时停止，不要自创样式。

**T1.4 本地链路 UI 缺陷（A，逐条一张卡）**
- 来源：`LOCAL-CORE-CHAIN-RUN-20261015.md`。每张卡都先写失败测试，再修，Web 全套验证。
  - T1.4a Designer 显示"尚无已发布业务能力"（实际已有）。先查数据来源与过滤条件。
  - T1.4b 角色选择器显示时间戳而非角色名。
  - T1.4c 冻结对话框完成后不关闭、遮挡点击。
  - T1.4d Agent 模型策略绑定只能手工达到。若需要新入口，属于 UI 变更，停止并写 CR。
  - T1.4e Query 映射只接受无输入字段的声明，Action 映射只接受无输出字段的声明。
    先核对契约是否本就如此；与契约一致就记录，不改。
- 任何一条若涉及契约或权限，停止并写 CR。

**T1.5 Wave-2 题库（C：题目由 Human 提供，D12）**
- 执行模型可以准备评分表模板，但不得自己编写会被用于评分的业务描述。
- 建议覆盖：
  - 三路分支路由；
  - 两级审批带退回补充；
  - 审批人填写字段（验证 F10）；
  - Query/Action 能力声明；
  - 短计时器（≤ 10 分钟）。

### P2 产品默认组合（B01/B02/B03/B08/B13/B04）

当前 worker、Agent 意图、Gateway、Outbox 都由 `.local` 私有 launcher 显式打开，产品没有可交付的启动组合。
这是架构工作，按下面拆分：

- **T2.0 设计（C，更强模型或 Human）**：写 `docs/tasks/PRODUCT-COMPOSITION-DESIGN-*.md`，内容包括：
  - 哪些组件默认开启；
  - 配置项与密钥注入方式（不能沿用 `.local`）；
  - 进程模型（API / worker / Gateway / Flowable）；
  - 健康检查；
  - macOS Gateway 包的处理；
  - 与 ARCHITECTURE_BASELINE 的对应。

  需要 Human 批准。
- **T2.1…T2.n（B）**：设计批准后，每个组件一张卡，由执行模型实现。
  每张卡只接一个组件，并配集成测试（一次性 PG + 本地 Flowable）。
- B04、B13 先由 Human 决定 D5/D6，再各开一张实现卡。

### P3 真实集成（全部 C 起步）

| 项 | 前置 | 执行模型可做的部分 |
| --- | --- | --- |
| B07 外部系统读 + 幂等写 | D8；秘密传递设计（更强模型写、Human 批） | 设计批准后：适配器代码、超时/unknown/对账/重复回调的合成测试 |
| B09 企业微信/飞书 | D9；测试企业、回调地址 | 消息收发适配与签名校验单元测试；真实联调由 Human 在场 |
| B06 知识引擎 | D7（准入制品） | 准入后接入与合成检索测试 |
| B05 v5 插件 | CR-S6-C5-001 剩余项清单；日历等 CR-S6-C5-002 | 逐插件实现卡 |
| Data Egress | 依附 B06/B07/B09 | 出网策略测试 |

真实凭据由 Human 通过批准的秘密传递方式注入，执行模型不读取、不打印、不提交。

### P4 发布、PROD 与交付（C 设计 + B 实现）

- **T4.0（C）**：Human 批准 S7 设计（D10），由更强模型把它拆成迁移 0066/0067、API、UI、回滚路由的卡。
- **T4.x（B）**：按卡实现。
- 交付编排、备份恢复、升级回滚、内网镜像门、SBOM/许可证/漏洞报告：同样先出设计，再拆卡。
  依赖与制品必须来自 `DEPENDENCY_BASELINE`，不得编造版本或摘要。

### P5 验收（C）

- 采购、工单、第三个陌生 Business：
  - 由 Human 提供业务描述并担任验收人；
  - 在 TEST 跑通后走 S7 发布到 PROD，验证回滚；
  - 每条记录为 V1_DOD 的证据状态。
- Web + H5 Human 视觉验收。自动化通过不等于视觉批准。

## 7. 给 Human 的使用方法

1. **顺序**：
   1. 先做决定 D1–D4；
   2. 依次执行卡 T0.1 → T0.2 → T0.3 → T0.4 → T1.1 → T1.4a…e；
   3. T1.2 / T1.5 / P2 设计等 C 类，等有更强模型额度或 Human 在场时做；
   4. B 类卡等对应设计/CR 批准后再交给执行模型。
2. **每次只给一张卡**，用下面的启动提示词（把 `<卡号>` 换掉）：

```text
你在仓库 /Users/dongzhihai/project/agent-business-platform 工作。
1. 先完整阅读 AGENTS.md，然后阅读 docs/tasks/V1-REMAINING-WORK-HANDOFF-20261016.md 的第 2、4 节和任务卡 <卡号>，再读该卡"必读"列出的文件。
2. 只执行任务卡 <卡号>。不要开始其他卡，不要扩大范围。
3. 动手前先回复：你理解的目标、将修改的文件清单、将运行的验证命令、停止条件。等我回复"继续"后再改文件。
4. 任何不在卡里的改动、文档与代码冲突、测试失败原因不明、需要密钥/真实系统/重启服务时，立即停止并给出 STOP REPORT 或 CONFLICT REPORT，不要自己选方案。
5. 禁止 push / rebase / reset / clean / force / amend / 删除测试或放宽断言 / 读取或打印密钥。
6. 结束时按第 4 节第 8 条格式交接，STATUS 只能是 PASS、PASS_WITH_LIMITATIONS 或 FAIL。
```

3. **每张卡完成后自己检查 4 件事**（1–2 分钟）：
   1. `git log --oneline -3`：提交在卡指定的分支上；
   2. `git show --stat HEAD`：改动文件全部在卡的"允许修改"内；
   3. 交接里的验证命令都有结果，FAIL 没有被说成 PASS；
   4. `git status --short`：第 2.2 节的受保护文件仍在、未被暂存。

   任何一条不符合，就把差异贴回给执行模型，并要求它"只解释，不修改"。
4. **执行模型说"顺便修了别的"时**：要求它列出那部分改动，并拆成单独提交等待你决定。不要直接接受。
5. **出现 CONFLICT/STOP REPORT 时**：这是正常结果，不是失败。你做决定后，在下一次会话里把决定原文贴给它，
   并说明"批准范围仅限于此"。
