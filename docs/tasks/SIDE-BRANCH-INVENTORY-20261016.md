# SIDE-BRANCH-INVENTORY-20261016 — release/v1 旁支盘点

任务：T0.1。盘点基准为 `release/v1` @ `dab278bc46c78aee84ed3aa1dcbf9af288eea2c8`（2026-10-16）。任务分支：`codex/side-branch-inventory-20261016`。只盘点指定八个旁支的 `git cherry` “+”提交；不执行旁支集成，不变更产品、UI、权限、契约、迁移或任何运行环境。

结论：**已被替代 7 个 / 需要并入 0 个 / 需 Human 决定 7 个**。这是提交级分类；同一提交含尚待决定的部分时，整体归“需 Human 决定”。不存在“+ 即缺失”的推断，也不把修改同一文件的最新提交直接当成替代提交。

## 总表

| 旁支 | 提交 | 日期 | 标题 | 改动文件数 | 结论 | 证据（发布线提交号或代码位置） |
| --- | --- | --- | --- | ---: | --- | --- |
| `codex/security-live-20261010` | `7ee15ef` | 2026-10-10 | test(security): verify metadata through production factory and browser | 6 | 需 Human 决定 | 旁支 tools/security_maintenance_live_fixture.py:277–292；release/v1 infra/local-acceptance/migrations.json:262–274（4180878） |
| `codex/security-live-20261010` | `6b27386` | 2026-10-10 | docs(security): define bounded import authority and transaction proposal | 1 | 需 Human 决定 | 旁支 docs/tasks/CR-S6-SECURITY-IMPORT-001-design-20261010.md:3–9,347–385；发布线 admin.ts:35–36、organization-import.ts:32–33 |
| `codex/business-agent-test-ui-20261010` | `ec3ff0f` | 2026-10-10 | feat(release): persist exact candidates and blocked environment preflights | 14 | 需 Human 决定 | release/v1 docs/tasks/S7-release-channel-design-20261010.md:3,79,130,145,151（f35e693）；发布线无 release_governance/0066 |
| `codex/business-agent-test-ui-20261010` | `f5f21cd` | 2026-10-10 | feat(web): show exact Agent TEST release facts and version evidence | 6 | 需 Human 决定 | apps/web/src/features/RealCapabilityState.tsx:15（d746acf）；apps/web/src/App.tsx:49–50,74（021a0a2） |
| `codex/business-agent-test-ui-20261010` | `675d9cb` | 2026-10-10 | test(release): verify isolated HTTP recovery and strict fixture targeting | 4 | 需 Human 决定 | 发布线无 fixture/HTTP smoke/guard；S7 设计文档仍 f35e693；依赖 ec3ff0f 的未接纳模块 |
| `codex/business-agent-test-ui-20261010` | `6865317` | 2026-10-10 | fix(release): protect private responses and avoid down capture deadlocks | 8 | 需 Human 决定 | apps/api/agent_platform_api/authorization/http.py:104–124；authorization/catalog.py:58–76；发布线无 0066 down |
| `codex/business-agent-test-ui-20261010` | `045eb37` | 2026-10-10 | test(release): verify privacy before and after shared integration | 2 | 需 Human 决定 | 发布线无 test_release_response_privacy.py 与 S7-A-review-fixes 记录；无 release classifier/module/admissions |
| `codex/real-dashboard-20261009` | `3836045` | 2026-10-09 | fix(web): add bounded real dashboard with explicit permission states | 4 | 已被替代：c604008 | c604008；apps/web/src/data/real-dashboard.ts:30–68；apps/web/src/features/RealDashboard.tsx:14–55；后续 d746acf |
| `codex/real-dashboard-20261009` | `0f2308f` | 2026-10-09 | fix(web): align dashboard work items with task participant lifecycle | 2 | 已被替代：c604008 | c604008；apps/web/src/features/RealDashboard.tsx:29–33；RealDashboard.test.tsx:27–44 |
| `codex/branded-login-theme-20261009` | `98b7116` | 2026-10-09 | feat(auth): add native Keycloak product login theme | 8 | 已被替代：c604008 | c604008；infra/keycloak/themes/agent-business-platform/login/theme.properties:1–6；tools/local_acceptance/test_login_theme.py:94–213 |
| `codex/model-form-usability-20261009` | `c951cb8` | 2026-10-09 | fix(web): simplify model setup and separate credential step | 7 | 已被替代：6aef663 | 6aef663（全部 7 文件与旁支相同）；后续 b45bc00；RealModelRegistry.tsx:31–104 |
| `codex/real-model-form-20261009` | `e37bba0` | 2026-10-09 | fix(models): clarify provider setup and credential controls | 6 | 已被替代：c604008 | c604008（5 文件相同，Registry 仅增加权限提示）；model-provider-presets.ts:13–27；RealModelRegistry.tsx:116–124 |
| `codex/real-requirements-20261009` | `11e80e3` | 2026-10-09 | feat(resources): project knowledge requirements from real businesses | 4 | 已被替代：c604008 | c604008；apps/web/src/data/real-requirements.ts:30–101；apps/web/src/features/RealRequirements.tsx:34–120 |
| `codex/reveal-ingress-runtime-20261013` | `469a34c` | 2026-10-13 | fix(credentials): isolated reveal ingress runtime release | 1 | 已被替代：c4106df | c4106df；apps/api/agent_platform_api/authorization/http.py:44–47,470–473 |

## 方法、来源与边界

八个旁支均存在。`git cherry release/v1 <旁支>` 共得到 14 个“+”和 10 个“-”；security-live 为 2 个“+”/5 个“-”，business-agent-test-ui 为 5 个“+”/5 个“-”，real-dashboard 为 2 个“+”，其余五支各 1 个“+”。“-”提交依任务卡排除。

每个“+”提交均执行 `git show --stat --format='%h %cs %s' <提交>`；对每个改动文件执行 `git log -1 --format='%h %cs %s' release/v1 -- <文件>`、`git diff <提交>^ <提交> -- <文件>` 与 `git show release/v1:<文件>`。下列文件表保留全部 73 条记录（61 个不同路径）。无该路径历史且发布线对象不存在时，明确标“发布线无此文件”；该预期结果不冒充其他命令失败。替代判断另用发布线历史提交的逐文件内容差异验证。二进制 logo 仅比较 Git 对象字节，不声称视觉验收。

所有代码位置都相对于上述发布线快照；注明“旁支”的位置相对于该小节提交。文件表中的“最近提交”只是历史记录；真正的替代证据见各小节。短提交号用于展示，完整旁支提交号保留在各小节。

必读来源：根 `AGENTS.md`；指定发布线 worktree 中 `docs/tasks/V1-REMAINING-WORK-HANDOFF-20261016.md` 第 2、4 节及 T0.1/交接规则；`docs/tasks/RELEASE-V1-BRANCH.md`。另读发布线 Git 对象 `CONTEXT.md`、`docs/PROJECT_STATUS.md`、`docs/baseline/README.md`、`PRODUCT_BASELINE.md`、`DOMAIN_MODEL.md`、`ARCHITECTURE_BASELINE.md`、`UI_BASELINE.md`、`FROZEN_UI_RULES.md`、`ACCESS_CONTROL_BASELINE.md`、`V1_DOD.md`、`EXECUTION_PROTOCOL.md`（这些文件均位于 `docs/baseline/`）、`docs/adr/README.md`、`docs/frontend/FIGMA_IMPLEMENTATION_MAP.md`、`contracts/agent-runtime-test.v1.md`、`docs/tasks/S7-release-channel-design-20261010.md`。旁支任务文档、patch 和代码证据在对应小节逐一列出；没有读取它们链接的私有历史证据。

遵循 P0 Frozen Baseline/ADR > P1 Figma Formal Boards > P2 Contracts/Schemas > P3 Code > P4 Mock/Test > P5 assumptions。当前 checkout 受保护的既有未跟踪项已在启动时记录；本卡只在新任务 worktree 写指定文档。S7 批准状态的来源差异只记录为待决定，不选择解释或实施。历史通过记录不等于本次验证；本次仅要求 `python3 tools/validate_baseline.py`，结果记入 T0.1 交接，不运行应用、浏览器、数据库、服务或容器检查。

## 逐提交核对

### 7ee15ef — test(security): verify metadata through production factory and browser

- 旁支：`codex/security-live-20261010`
- 提交：`7ee15ef94a245140977461f6eb2db5eda7c15db4`；日期：2026-10-10；改动文件数：6
- 结论：**需 Human 决定**

新增六个安全元数据验收文件：DEV 专用真实 App 入口、浏览器 HTTP/生产工厂/PostgreSQL 验收工具及纯测试、隔离数据库与合成身份 introspection fixture 及其防护测试、历史验收任务记录。覆盖元数据保存、CAS、独立授权、拒绝、审计与 Outbox；六个路径在发布线均不存在。

不能直接归为“需要并入”：旁支 `tools/security_maintenance_live_fixture.py:277–292` 的 `migration_plan()` 硬性要求 64 项迁移，序号为 `0001–0059,0061–0065`；发布线 `infra/local-acceptance/migrations.json` 已有 68 项，`:262,266,270,274` 为新增的 `0069–0072`，最近提交为 `4180878 2026-10-15 fix(local-acceptance): pin approved model migrations and add explicit workflow engine file`。将当前清单直接交给原 fixture 会命中 `complete_registered_manifest_required` 的拒绝条件，这是静态条件推导，本次未运行 fixture。

旁支文档的通过记录对应历史 source revision `c7737dd5cdbbfff281b04ba0257e396ab573a6d9`，不能移作当前发布线验收。是否只归档历史证据、另卡适配当前迁移与重新验证，或暂不纳入，需要 Human 决定；本卡不修改校验口径。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/tests/security-maintenance-live-entry.tsx` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/S6-security-live-acceptance-and-provider-20261010.md` | 发布线无此文件；`git log -1` 无记录 |
| `tools/security-maintenance-live-browser.cjs` | 发布线无此文件；`git log -1` 无记录 |
| `tools/security-maintenance-live-browser.test.cjs` | 发布线无此文件；`git log -1` 无记录 |
| `tools/security_maintenance_live_fixture.py` | 发布线无此文件；`git log -1` 无记录 |
| `tools/test_security_maintenance_live_fixture.py` | 发布线无此文件；`git log -1` 无记录 |

### 6b27386 — docs(security): define bounded import authority and transaction proposal

- 旁支：`codex/security-live-20261010`
- 提交：`6b273861f8fa526141e6ca58e4274fae9ca6f0a7`；日期：2026-10-10；改动文件数：1
- 结论：**需 Human 决定**

新增 433 行安全导入设计提案：身份源注册、首批 Organization Unit create-only 范围、source/field authority、preview/confirm/result DTO、逐行事务、幂等与 unknown 恢复，以及后续 Human/Membership 范围。发布线无此文件。

提案 `:3–9` 明确为 PROPOSED，不授权产品、契约、迁移、权限或真实身份操作；`:347–354` 留待选择独立 `security_import/security_import_source` 权限目录扩展或经证明的现有权限交集；`:368–385` 列出产品范围、来源策略所有权、Human 映射及留存等决定。发布线 `apps/web/src/data/admin.ts:35–36`、`apps/web/src/data/organization-import.ts:32–33` 仍拒绝 API 模式批量导入，`apps/web/src/features/RealSecurityDirectories.tsx:44–46` 仍保留身份源注册/信任配置的独立复核边界。

当前 `docs/baseline/FROZEN_UI_RULES.md:63–64` 要求先展示来源权威、映射及冲突，`docs/baseline/ACCESS_CONTROL_BASELINE.md:64–67` 要求以服务端事实判权。缺少提案不构成采纳新契约和权限选择的依据；需要 Human 确定是否纳入候选设计及后续范围。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `docs/tasks/CR-S6-SECURITY-IMPORT-001-design-20261010.md` | 发布线无此文件；`git log -1` 无记录 |

### ec3ff0f — feat(release): persist exact candidates and blocked environment preflights

- 旁支：`codex/business-agent-test-ui-20261010`
- 提交：`ec3ff0f702d5beb833a850aa33df09904fc121b2`；日期：2026-10-10；改动文件数：14
- 结论：**需 Human 决定**

新增 S7 release candidate/preflight 的领域、服务、源事实读取、HTTP、PostgreSQL repository、迁移 runner、0066 up/down 及四组测试；捕获精确 TEST 来源，保存不可变候选、预检、actor-bound receipt 与原子 Outbox，默认 qualification 不可用并持久化阻断。旁支 `release_governance/service.py:69,108,158,196,259` 实现独立 Human 权限、capture/preflight 与 blocker；`api.py:41–84` 定义新 release-candidates 路由；`source.py:57–350` 校验 retained TEST graph；0066 up 定义 schema、四表和不可变/完整命令约束。

除设计文档外，13 个文件在发布线均不存在，发布线 `apps/api/agent_platform_api/main.py` 没有该模块装配。设计文档发布线最近提交为 `f35e693`，仍标 PROPOSED，要求先决定 D1–D6、新版本 HTTP/DTO、独立权限和迁移分配；旁支则将状态改为 S7-A implementation authorized，并记载 coordinator 批准和 0066 分配。两份记录的批准状态差异见文末 CONFLICT REPORT。

本提交引入权限、契约和持久化边界，不能仅按缺失文件归为“需要并入”；须 Human 确认历史批准来源、适用版本和发布线接纳范围。本卡只记录差异，不判定哪份批准状态应覆盖另一份。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/api/agent_platform_api/persistence/release_governance_migrations.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/agent_platform_api/persistence/release_governance_repository.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/agent_platform_api/release_governance/api.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/agent_platform_api/release_governance/domain.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/agent_platform_api/release_governance/repository.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/agent_platform_api/release_governance/service.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/agent_platform_api/release_governance/source.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/tests/test_release_governance_api.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/tests/test_release_governance_repository.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/tests/test_release_governance_service.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/tests/test_release_governance_source.py` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/S7-release-channel-design-20261010.md` | f35e693 2026-10-10 docs: define S7 release and channel implementation boundaries |
| `migrations/platform/0066_release_governance.down.sql` | 发布线无此文件；`git log -1` 无记录 |
| `migrations/platform/0066_release_governance.up.sql` | 发布线无此文件；`git log -1` 无记录 |

### f5f21cd — feat(web): show exact Agent TEST release facts and version evidence

- 旁支：`codex/business-agent-test-ui-20261010`
- 提交：`f5f21cd41d2c6ad51a79d1f9868e1660bbe3cd18`；日期：2026-10-10；改动文件数：6
- 结论：**需 Human 决定**

新增只读 Agent release facts reader、工作台视图/CSS、两组测试和浏览器工具；提供分页、精确版本选择/比较、Business/Knowledge/model 引用、TEST configuration/availability、证据 hash 和独立失败态，不读取他人私有测试，也不提供发布命令。旁支 `apps/web/src/data/agent-release.ts:43–96` 是事实读取与分页；`RealAgentReleaseWorkspace.tsx` 的 `AgentReleaseVersions/AgentReleaseSnapshot/AgentReleaseFacts` 展示这些事实。六个文件在发布线均不存在，本提交本身也未修改共享 App 入口。

发布线 `apps/web/src/features/RealCapabilityState.tsx:15` 仍将 `/releases` 及子路径设为未开放；`apps/web/src/App.tsx:49–50,74` 先应用该状态、再保留旧 `ReleaseWorkspace`；`apps/web/src/data/release.ts:21,60` 仍拒绝真实 API 发布命令。现有 TEST 链路或 Mock 工作台不构成新只读页面已被替代的证据。

是否先接入 TEST 只读概览、如何界定 P01/P17 内容与真实模式入口，属于 UI/产品选择；需 Human 决定独立推进、随 S7 接入或维持当前提示。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/src/data/agent-release.test.ts` | 发布线无此文件；`git log -1` 无记录 |
| `apps/web/src/data/agent-release.ts` | 发布线无此文件；`git log -1` 无记录 |
| `apps/web/src/features/RealAgentRelease.css` | 发布线无此文件；`git log -1` 无记录 |
| `apps/web/src/features/RealAgentReleaseWorkspace.test.tsx` | 发布线无此文件；`git log -1` 无记录 |
| `apps/web/src/features/RealAgentReleaseWorkspace.tsx` | 发布线无此文件；`git log -1` 无记录 |
| `tools/frontend-agent-release-browser.cjs` | 发布线无此文件；`git log -1` 无记录 |

### 675d9cb — test(release): verify isolated HTTP recovery and strict fixture targeting

- 旁支：`codex/business-agent-test-ui-20261010`
- 提交：`675d9cbc79cf5f20069d9b99c1ebfabd98ae3feb`；日期：2026-10-10；改动文件数：4
- 结论：**需 Human 决定**

新增隔离 fixture、HTTP smoke 和 guard tests，校验 synthetic DSN、loopback、端口、PG 环境变量及禁止 libpq 重定向；guard tests 阻止网络/数据库，smoke 覆盖 capture hash、跨 Human 私有读取拒绝、丢失响应后同 key 恢复、revocation 和 blocker；并给 S7 文档增加历史验证记录。

三个工具/测试文件在发布线不存在；设计文档仍是 `f35e693` 的 PROPOSED 版本。工具依赖旁支 S7 模块、fixture 的进程级 catalog/authentication seams 及尚待确认的权限与装配。不能把依赖未接纳代码的历史测试记录视为当前发布线可直接运行或已通过的证据。

本次逐文件阅读补丁与发布线现状，未运行 fixture/smoke，也未访问历史私有报告。需 Human 决定在 S7 接纳后配套适配验证，还是保留旁支待后续复核。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/api/tests/test_release_governance_fixture_guard.py` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/S7-release-channel-design-20261010.md` | f35e693 2026-10-10 docs: define S7 release and channel implementation boundaries |
| `tools/release_governance_fixture.py` | 发布线无此文件；`git log -1` 无记录 |
| `tools/release_governance_http_smoke.py` | 发布线无此文件；`git log -1` 无记录 |

### 6865317 — fix(release): protect private responses and avoid down capture deadlocks

- 旁支：`codex/business-agent-test-ui-20261010`
- 提交：`6865317b9eb874b105326682897c1186d2616b08`；日期：2026-10-10；改动文件数：8
- 结论：**需 Human 决定**

新增 release namespace 隐私分类器（旁支 `release_governance/http.py:4–7`），覆盖 collection/slash suffix 与 malformed path，不授予路由权限；附三份共享 auth/main/privacy 集成 patch，提议独立 `agent_release` read/capture/preflight、五种 closed admissions 与隐私封装；增加 middleware 响应隐私测试及修复记录。0066 down 改用 `ACCESS EXCLUSIVE MODE NOWAIT` 防止 capture 与维护反序锁死，并以实际 ReleaseService.capture 路径补并发测试。

八个路径在发布线均不存在。发布线 `apps/api/agent_platform_api/authorization/http.py:104–124` 的 wrapper 仅覆盖 credential、processing、directory read、maintenance，没有 release namespace；`authorization/catalog.py:58–76` 无 `agent_release`；0066 down 也不存在。因此已有其他私有响应保护不能证明本修复已被替代。

修复依赖尚未接纳的 S7，完整 patch 还带有共享权限/路由选择，不能认定旧 patch 可直接用于当前线。需 Human 决定是否随获批 S7 一并吸收隐私/锁修复意图，再针对当前共享文件核对集成范围；本卡不应用任何 patch。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/api/agent_platform_api/release_governance/http.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/tests/test_release_governance_repository.py` | 发布线无此文件；`git log -1` 无记录 |
| `apps/api/tests/test_release_response_privacy.py` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/S7-A-review-fixes-20261010.md` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/patches/s7-release-auth-integration.patch` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/patches/s7-release-main-integration.patch` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/patches/s7-release-privacy-main.patch` | 发布线无此文件；`git log -1` 无记录 |
| `migrations/platform/0066_release_governance.down.sql` | 发布线无此文件；`git log -1` 无记录 |

### 045eb37 — test(release): verify privacy before and after shared integration

- 旁支：`codex/business-agent-test-ui-20261010`
- 提交：`045eb37441557232676a6b09841de9c52fdffe41`；日期：2026-10-10；改动文件数：2
- 结论：**需 Human 决定**

更新 S7 privacy fixture：共享 middleware 已接入 classifier 时测试实际模块，未接入时测试临时 patch 副本；增加 capture、candidate GET、preflight POST/GET、两类 receipt GET 的完整 no-store/no-cache 断言，并更新修复记录。

发布线既无两个改动文件，也无被测 release classifier/module/admissions，不能证明这些依赖性测试可独立并入或已由通用 privacy 测试等价覆盖。它与 `6865317` 及 S7 接纳决定绑定。需 Human 决定随接纳保留、按当前 middleware 重写等价测试，或随 S7 一并暂缓；本次未执行历史测试。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/api/tests/test_release_response_privacy.py` | 发布线无此文件；`git log -1` 无记录 |
| `docs/tasks/S7-A-review-fixes-20261010.md` | 发布线无此文件；`git log -1` 无记录 |

### 3836045 — fix(web): add bounded real dashboard with explicit permission states

- 旁支：`codex/real-dashboard-20261009`
- 提交：`3836045a2ac02d0cfc358539a0f6b46ad1f4039e`；日期：2026-10-09；改动文件数：4
- 结论：**已被替代：c604008**

新增真实工作台数据服务、视图及两组测试：先验证 Human 会话和平台身份，再分别读取 Business、Agent、任务、实例和部署；拒绝、错误与成功空结果分开；只显示授权窗口，避免把未提供的汇总当成零或健康。

发布线 `c604008` 中四个文件与旁支后继 `0f2308f` 的四个文件内容完全一致（逐文件 `git diff 0f2308f c604008 -- <文件>` 均为空），因此同时包含本提交的新增实现和后继的任务参与者修正。当前 `release/v1` 的数据服务仍在 `apps/web/src/data/real-dashboard.ts:30–68` 保留独立错误/拒绝状态、Human 验证和会话代际检查；视图 `apps/web/src/features/RealDashboard.tsx:14–55` 保留真实分区、分页说明与错误展示。`d746acf` 仅在这些文件上更新客户可读文案及相应断言；现状不是缺少该功能。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/src/data/real-dashboard.test.ts` | d746acf 2026-10-12 fix(ui): clarify dashboard and unavailable customer wording |
| `apps/web/src/data/real-dashboard.ts` | d746acf 2026-10-12 fix(ui): clarify dashboard and unavailable customer wording |
| `apps/web/src/features/RealDashboard.test.tsx` | d746acf 2026-10-12 fix(ui): clarify dashboard and unavailable customer wording |
| `apps/web/src/features/RealDashboard.tsx` | d746acf 2026-10-12 fix(ui): clarify dashboard and unavailable customer wording |

### 0f2308f — fix(web): align dashboard work items with task participant lifecycle

- 旁支：`codex/real-dashboard-20261009`
- 提交：`0f2308f7f1b1b3424b047ebb90fa9cb5dba18878`；日期：2026-10-09；改动文件数：2
- 结论：**已被替代：c604008**

修正“我的待办”参与者生命周期：候选人只在 `unclaimed` 时看到候选任务；原参与者在 `active/awaiting_confirmation` 时可见；受委托人只在 `delegated` 时可见，并增加参数化测试。

两个改动文件在发布线 `c604008` 与本提交完全一致。当前 `release/v1` 的 `apps/web/src/features/RealDashboard.tsx:29–33` 保留同一筛选表达式，`apps/web/src/features/RealDashboard.test.tsx:27–44` 保留候选状态和委托状态矩阵。最近提交 `d746acf` 更新文案，未删除这些逻辑或测试。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/src/features/RealDashboard.test.tsx` | d746acf 2026-10-12 fix(ui): clarify dashboard and unavailable customer wording |
| `apps/web/src/features/RealDashboard.tsx` | d746acf 2026-10-12 fix(ui): clarify dashboard and unavailable customer wording |

### 98b7116 — feat(auth): add native Keycloak product login theme

- 旁支：`codex/branded-login-theme-20261009`
- 提交：`98b71169b2d5c15f43011ef3ddb5fa1ac80362c2`；日期：2026-10-09；改动文件数：8
- 结论：**已被替代：c604008**

新增继承 Keycloak 原生认证模板的品牌主题：静态本地化页脚、中英文消息、响应式 CSS、既有 logo、主题配置，以及静态安全检查；不覆盖认证表单或认证 JavaScript。

发布线八个文件的最近提交均为 `c604008`。`footer.ftl`、中文消息、CSS、logo（按 Git 对象字节比较）与 `theme.properties` 五个文件与本提交完全相同。其余三处差异已逐项核对：英文品牌 `lang` 从 `zh-CN` 改为 `zh`，对应安全测试同步；README 补充默认主题仍可完成安全 PKCE 登录、品牌验收另行要求主题选择，以及受限环境刷新说明。主题实现和安全检查均已存在，不能据原提交仍为“+”推断缺失。代码位置包括主题 `theme.properties:1–6`、`footer.ftl:1–6`、`resources/css/platform.css:1–224`、两个消息文件 `:1–54` 和 `tools/local_acceptance/test_login_theme.py:94–213`。本次不运行主题部署或浏览器验收。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `infra/keycloak/themes/agent-business-platform/login/README.md` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `infra/keycloak/themes/agent-business-platform/login/footer.ftl` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `infra/keycloak/themes/agent-business-platform/login/messages/messages_en.properties` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `infra/keycloak/themes/agent-business-platform/login/messages/messages_zh_CN.properties` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `infra/keycloak/themes/agent-business-platform/login/resources/css/platform.css` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `infra/keycloak/themes/agent-business-platform/login/resources/img/logo.jpg` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `infra/keycloak/themes/agent-business-platform/login/theme.properties` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `tools/local_acceptance/test_login_theme.py` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |

### c951cb8 — fix(web): simplify model setup and separate credential step

- 旁支：`codex/model-form-usability-20261009`
- 提交：`c951cb8747417bc3f015f5c58756349f2ff5c233`；日期：2026-10-09；改动文件数：7
- 结论：**已被替代：6aef663**

简化模型设置：DeepSeek TEST 默认值、失焦/提交校验、保存防重入、会话切换忽略迟到响应、403 清理与冲突保留草稿、独立凭据步骤、折叠高级配置，另补流程测试和样式。

全部七个改动文件在发布线历史提交 `6aef663 2026-10-09 fix(web): simplify model setup and verify grant provenance` 中与本提交逐字相同（七个路径的 `git diff c951cb8 6aef663 -- <文件>` 均为空）。之后 `b45bc00 2026-10-11 feat(models): unify optional-key configuration and exact execution` 等提交继续更新为同一表单配置可选 Key、保存和测试；旧两步流程已由该后续实现替代。

当前 `apps/web/src/features/RealModelRegistry.tsx:31–67` 保留默认值、校验和保存锁，`:79–104` 是更新后的统一表单，`:116–124` 为字段组件；`RealModelRegistry.flow.test.tsx:28–66` 保留防重入、取消、会话切换、403 和冲突矩阵；`model-provider-presets.ts:31–47` 保留初始值、用户自定义值和错误映射；`real-model-form.css:1–35` 保留样式并新增已保存 Key 展示样式。旧凭据组件 `RealModelCredentials.tsx:73–99` 与相关测试也已保留/演进。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/src/features/RealModelCredentials.test.ts` | a8971ba 2026-10-12 fix(models): reveal saved key to owner and reconcile test results |
| `apps/web/src/features/RealModelCredentials.tsx` | a5c5cd1 2026-10-11 feat(access): add model menu authority and safe deployment admin |
| `apps/web/src/features/RealModelRegistry.flow.test.tsx` | 10b79f2 2026-10-12 fix(models): keep saved key status visible in editor |
| `apps/web/src/features/RealModelRegistry.test.tsx` | 6aef663 2026-10-09 fix(web): simplify model setup and verify grant provenance |
| `apps/web/src/features/RealModelRegistry.tsx` | 10b79f2 2026-10-12 fix(models): keep saved key status visible in editor |
| `apps/web/src/features/model-provider-presets.ts` | 6aef663 2026-10-09 fix(web): simplify model setup and verify grant provenance |
| `apps/web/src/features/real-model-form.css` | 10b79f2 2026-10-12 fix(models): keep saved key status visible in editor |

### e37bba0 — fix(models): clarify provider setup and credential controls

- 旁支：`codex/real-model-form-20261009`
- 提交：`e37bba06bc16a64647afe2649548c50eecf447cb`；日期：2026-10-09；改动文件数：6
- 结论：**已被替代：c604008**

加入 Provider 预设和自定义配置、型号/地址/安全格式说明与 URL 校验，将凭据入口移至页首，解释平台密码与 API Key 区别，避免把未配置准入误标为合成测试，并增加测试。

六个文件与发布线历史 `c604008` 比较，五个完全相同；唯一差异是 `RealModelRegistry.tsx` 在原提示后补充目录 403 及 Key 查看/录入/使用/撤销需分别授权的说明，原功能完整存在。后续统一表单由 `b45bc00` 等继续演进。

当前 `apps/web/src/features/model-provider-presets.ts:13–27` 保留连接字段校验，`model-provider-presets.test.ts:6–30` 保留 URL、长度、本地回环、自定义 Provider 检查；`RealModelRegistry.tsx:38–42,116–124` 仍调用校验并呈现 Provider/型号/地址；`RealModelCredentials.tsx:76–96` 保留 Key/平台密码区分、权限和准入说明。`RealModelRegistry.test.tsx:11–35` 及 `RealModelCredentials.test.ts:24–35,53–59` 保留相应测试与新统一入口验证。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/src/features/RealModelCredentials.test.ts` | a8971ba 2026-10-12 fix(models): reveal saved key to owner and reconcile test results |
| `apps/web/src/features/RealModelCredentials.tsx` | a5c5cd1 2026-10-11 feat(access): add model menu authority and safe deployment admin |
| `apps/web/src/features/RealModelRegistry.test.tsx` | 6aef663 2026-10-09 fix(web): simplify model setup and verify grant provenance |
| `apps/web/src/features/RealModelRegistry.tsx` | 10b79f2 2026-10-12 fix(models): keep saved key status visible in editor |
| `apps/web/src/features/model-provider-presets.test.ts` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `apps/web/src/features/model-provider-presets.ts` | 6aef663 2026-10-09 fix(web): simplify model setup and verify grant provenance |

### 11e80e3 — feat(resources): project knowledge requirements from real businesses

- 旁支：`codex/real-requirements-20261009`
- 提交：`11e80e34dda548783b67b093c02ae48dacf860e7`；日期：2026-10-09；改动文件数：4
- 结论：**已被替代：c604008**

从现有父业务 API 投影知识需求，支持 20 行授权来源窗口或指定 Business 读取；readiness 后复读修订，区分确认、绑定与权威 Ready 证据，保留 403、错误、过期和会话切换隔离，并增加列表/指标/详情与测试。

发布线四个文件的最近提交均为 `c604008`。逐文件对比本提交与当前发布线：两个 data 文件完全相同；UI 仅在 `RealRequirements.tsx:94` 把内部候选名称改成“知识解析、检索与版本验证尚未开放”等面向用户的边界说明，`RealRequirements.test.tsx:46` 同步断言；其余功能、结构和测试相同。

当前 `apps/web/src/data/real-requirements.ts:30–34` 区分错误，`:37–62` 投影需求及满足条件，`:68–101` 处理授权窗口、会话检查和修订复读；`apps/web/src/features/RealRequirements.tsx:34–95,99–120` 保留视图及响应隔离。对应 data 测试 `:33–149`、视图测试 `:44–123` 仍在。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/web/src/data/real-requirements.test.ts` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `apps/web/src/data/real-requirements.ts` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `apps/web/src/features/RealRequirements.test.tsx` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |
| `apps/web/src/features/RealRequirements.tsx` | c604008 2026-10-09 fix(web): connect real product flows and native branded login |

### 469a34c — fix(credentials): isolated reveal ingress runtime release

- 旁支：`codex/reveal-ingress-runtime-20261013`
- 提交：`469a34c60304c1d2ef84870e7ec91229b1f154ee`；日期：2026-10-13；改动文件数：1
- 结论：**已被替代：c4106df**

为 `_credential_route()` 补上精确的 `GET /credential/reveal-status` 与 `POST /credential/reveal` 认证入口，并更新入口注释。

发布线历史提交 `c4106df3e6b38b60a360b6be0403698e92ac7ead`（fix(credentials): admit existing reveal routes through authentication ingress）对此文件的补丁与本提交完全一致，blob 变化均为 `9b0968e..581072d`，均为 16 行新增、9 行删除。当前发布线 `apps/api/agent_platform_api/authorization/http.py:44–47` 保留两条路由，`:470–473` 保留入口注释与调用。`RELEASE-V1-BRANCH.md` 的 D1 也明确保留 `a8971ba / 1b16110 / c4106df` 运行线实现。最近提交 `1e724ad` 是后续 Business read route 修正；实际替代证据为 `c4106df`，不把“最后改过同一文件”等同于“替代此功能”。

| 改动文件 | 发布线该文件最近提交（提交号 / 日期 / 标题） |
| --- | --- |
| `apps/api/agent_platform_api/authorization/http.py` | 1e724ad 2026-10-16 fix(authorization): admit GET executable-check as a Business read route |

## 需 Human 决定

### CONFLICT REPORT — S7 批准状态来源差异

- 来源 A：发布线 `docs/tasks/S7-release-channel-design-20261010.md:3`（`f35e693`）仍为 `PROPOSED / concrete contract and authority decisions pending coordinator review`；`:79` 要求 D1–D6 在 S7-A 前解决，`:130` 要求协调迁移号，`:145` 要求新版本 HTTP/DTO 契约，`:151` 要求独立权限决定，`:183–185` 保留共享文件所有权。
- 来源 B：旁支 `ec3ff0f` 对同文档的差异改为 `S7-A implementation authorized`，新增 `Authorized S7-A continuation` 并声称 D1–D6 获批、0066 已分配。
- 影响：S7 新权限、HTTP 契约、0066 迁移、生产装配及相关 UI/验证资产能否接纳；风险是误把旁支历史自述当作当前发布线完整批准，或反过来无证据否定历史批准。
- 本卡处理：只保留两份证据和以下选项，不改任一来源，不决定哪份状态覆盖另一份，不开始实施。Human 需确认批准来源、适用版本与接纳范围后再给下一卡。

### 1. 7ee15ef：历史安全验收资产如何处理

问题：原 fixture 的 64 项迁移门与当前 68 项清单不匹配；是否保留并适配这套验收资产？

- 选项 A：只归档针对历史 source revision 的证据，明确不作为当前发布验收。
- 选项 B：另卡适配当前发布线，保持完整迁移校验、隔离与安全边界，重新验证后再决定并入。
- 选项 C：暂不纳入，保留旁支。

### 2. 6b27386：导入设计是否进入候选评审及其范围

问题：该 PROPOSED 提案涉及产品范围、来源权威、公共契约和独立权限，是否成为后续工作的候选设计？

- 选项 A：纳入仍待审批的候选设计；先选 Unit create-only 或同时覆盖 Human，再决定新权限目录/经证明的权限交集、source authority、Human 映射和留存。
- 选项 B：保留旁支归档，后续导入任务按当前发布线重新设计与审批。

### 3. ec3ff0f：确认 S7 批准来源与接纳范围

问题：如何解决上述两份批准状态记录的差异，并明确契约、权限、迁移与装配的当前授权？

- 选项 A：确认旁支所记 D1–D6 批准的有效来源、适用版本及发布线接纳范围，另卡实现集成与验证。
- 选项 B：保持发布线 PROPOSED，补齐或重新审阅批准证据后再决定。

### 4. f5f21cd：真实模式的 TEST 只读 UI 入口

问题：当前 `/releases` 显示未开放，是否先接入只读 Agent TEST 概览和版本对比？

- 选项 A：独立批准只读概览/对比入口和 P01/P17 页面边界，再另卡接入。
- 选项 B：等 S7 治理后端集成后一并评审。
- 选项 C：维持当前未开放提示，暂不引入此 UI。

### 5. 675d9cb：S7 验证工具接纳时机

问题：这些工具依赖未接纳的 S7 模块及共享鉴权装配，何时适配当前线？

- 选项 A：随获批 S7 基础实现接纳，针对当前线重新验证隔离、隐私、恢复和撤权行为。
- 选项 B：暂留旁支，先确认能否复用当前验证机制；不将历史通过记录迁作当前 PASS。

### 6. 6865317：S7 隐私与迁移锁修复的集成策略

问题：是否随 S7 接纳吸收隐私响应、closed admissions 和维护锁修复？旧共享文件 patch 未被证明适用于当前线。

- 选项 A：S7 获批后同时吸收修复意图，对当前共享代码重新核对权限/路由和 patch，另卡验证。
- 选项 B：S7 暂缓时一并暂缓，不单独接入缺少目标模块的修复。

### 7. 045eb37：集成前后隐私回归测试策略

问题：在决定 S7/privacy 接纳后，如何保留真实模块与未集成状态的覆盖？

- 选项 A：随 S7/privacy 集成保留并运行这组测试。
- 选项 B：按当前 middleware 基线重新编写等价回归测试，再以明确证据决定是否采用旧提交。
- 选项 C：S7 暂缓时不引入依赖缺失的测试。

以上均未代 Human 选择。本卡止于文档验证及本地提交；后续接纳、适配或放弃需要对应决定和新任务卡，不自动启动。
