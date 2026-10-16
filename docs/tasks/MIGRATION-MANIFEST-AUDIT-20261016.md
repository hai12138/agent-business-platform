# T0.8 — 本地安装迁移清单登记调查

TASK: T0.8。STATUS: **PASS_WITH_LIMITATIONS**。
分支：`codex/migration-manifest-sync-20261016`；调查基点：`release/v1 @ 73ab52a`。

## 1. 结论与授权

**0073、0074 属于后续迁移未同步到旧安装清单的遗漏，本卡补登记；0060、0068 有接管修复后仍明确排除的决定，继续保留两项精确差集。**

Human 2026-10-16 在 [AUTOPILOT 队列 T0.8](RELEASE-V1-AUTOPILOT.md#5-队列按顺序执行)
授权先查原因：遗漏补登记并同步测试，有意排除写明依据；全部登记后才断言无未登记项。
本卡据此更新敏感路径 `infra/local-acceptance/migrations.json`，仍须走 `NEEDS_DECISION` 审查。
这次批准不改变迁移 SQL、权限、真实操作准入或 V1 验收标准。

## 2. 逐项证据

| 迁移 | 判定 | 当前有效依据 |
| --- | --- | --- |
| 0060 local notification runtime | 有意排除 | 接管提交 `c2619209d7b153b8eaacc7f4b602897727bc91fc` 在守卫和 down 修复、两种安装顺序测试后，仍明确写 `Still excluded from local acceptance; no activation, consumer or projection.`；[Backend closure Continuation / B05](BACKEND-CLOSURE-20261015.md#continuation--authorized-takeover) 记录已接管及剩余激活、消费者、写入、投影工作。 |
| 0068 Agent delivery | 有意排除 | 接管 `fdaeec6` 明确排除；后续 Action 修复 `8245064`、Query hook `7686832` 后，[Backend closure Continuation / B02](BACKEND-CLOSURE-20261015.md#continuation--authorized-takeover) 与 [review §4 B02](../reviews/backend-closure-3add19e-20261015/REPORT.md#4-本轮修复) 再次写仍不进入本地验收清单；该后续记录由 `3eaf110` 引入。 |
| 0073 Agent intent real provider | 清单同步遗漏 | [CR-S6-AGENT-INTENT-REAL-001](CR-S6-AGENT-INTENT-REAL-001.md) 明确批准 A1–A4；A1/A2、Implementation 和 Local evidence 记录 `86dbf50` 的迁移、隔离 up/down/up 和本地 TEST 应用。Architecture Baseline 的模型章节已纳入该批准。最后一次清单更新早于此迁移，未找到继续排除决定。 |
| 0074 Analyst failed-Turn feedback | 清单同步遗漏 | [CR-S6-ANALYST-AUTONOMY-001](CR-S6-ANALYST-AUTONOMY-001.md) 的 A4-M 及扩展明确批准两道守卫修复；[实现记录](S6-analyst-autonomy-implementation-20261016.md) 记录 `d96c4e7`；[Analyst core 契约](../../contracts/business-analyst-core.v2.md) 明确持久化需要 0074。最后一次清单更新早于此迁移，未找到继续排除决定。 |

0060/0068 现在是**已提交并测试过但明确留在安装清单外**，不能继续称为未提交草稿。
它们的功能实施批准不等于纳入这一安装快照的决定。历史草稿描述保留为历史证据，本卡不改写它们。

0073/0074 的遗漏判定是对批准记录、提交顺序和当前功能依赖的综合判断，
不是由测试固定数反推产品规则，也不把“已在运行库应用”单独当作 fresh-install 准入。
本卡的清单同步由 Human 的 T0.8 条件授权覆盖。

## 3. 历史为何形成差集

1. `4180878`（2026-10-15）最后一次更新清单：将已有 0069–0072 纳入，固定 68 项，
   来源为 `3add19e`；当时明确排除 0060/0068。
2. 后来的 `86dbf50`（2026-10-15）新增 0073，`d96c4e7`（2026-10-16）新增 0074，
   二者没有同步更新清单或安装器固定序列。
3. `bcdd68e` 合并代码线后，迁移目录拥有这些 SQL，清单仍为上述 68 项。
   [发布分支记录](RELEASE-V1-BRANCH.md#composition) 记录了两条线及迁移的合并。
4. `migrations/platform/README.md` 的 “Only 0073/0074 is applied explicitly” 描述专用 runner
   每次只执行该单项的操作范围，没有规定它们不得进入后续显式全新安装清单。
   `AgentIntentProviderMigrationRunner` 与 `AnalystFeedbackMigrationRunner` 也不定义清单排除策略。

## 4. 本次修改

- 清单从 68 增为 **70**，精确编号为 `0001–0059、0061–0065、0069–0074`。
  保留旧 68 项的路径、hash 和相对顺序，只追加 0073、0074。
- `source_commit` 指向已存在的 `73ab52a890ec024cd7ca9155eef16369e64f2173`，
  已逐项验证 70 个登记文件的字节存在于该提交。此字段标识迁移来源，不伪造实现提交。
- `tools/local_acceptance/migrate.py` 同步固定 70 项与精确顺序；重复、路径、hash、显式操作记录、
  全新 schema 拒绝及单事务应用规则不变。不是自动发现并应用所有 SQL。
- `test_initialization.py` 校准正向序列，并新增三个拒绝用例：缺 0073、缺 0074、二者均缺的旧 68 项快照。
  原 missing/extra/0060/0068/hash 拒绝用例保留。
- 离线检查测试校准为 70 项登记，仍断言目录 72 个 up.sql、最大编号 74、无重复与无校验和差异。
  `not_registered` 精确保留 0060/0068，未改成空集或放宽为任意集合。
- PROJECT_STATUS 同步登记数量，并明确新组合的数据库验证尚待完成。

新增 hash 来自实际文件计算，且文件与各自批准实现提交完全相同：

| 文件 | SHA-256 |
| --- | --- |
| `0073_agent_intent_real_provider.up.sql` | `4cc5f8b4823a81b3f0b376da4bc25af43ea5020732d33d028497813245e20d54` |
| `0074_analyst_failed_turn_feedback.up.sql` | `458e26cd2d1d5a271847b9821e65275ea36d244601763096f0fe924e18b9b06a` |

## 5. 验证与限制

每次运行设置 `PYTHONPATH=apps/api:apps/api/tests:services/workflow-adapter:.`，并确认导入本任务 worktree。
使用仓库已有 Python 环境，不安装依赖；V 表示既有 venv 的 bin 目录。

- 基点两份静态测试文件：35 项通过。先更新测试、未更新清单/安装器时：5 项如预期失败，
  包括精确清单数量/差集与三种遗漏未被拒绝。
- 修复后 `env -u S1_TEST_DATABASE_URL "$V/python" -m pytest -q --tb=short -p no:cacheprovider tests/test_offline_bundle_check.py tools/local_acceptance/test_initialization.py`：**38 项通过**。
- `"$V/ruff" check --output-format concise apps/api tests tools`：9 条存量；
  `"$V/mypy" apps/api/agent_platform_api apps/api/tests`：53 条/17 文件，738 个源文件。
  两者完整输出均与同基点运行相同，无新增诊断。
- 静态逐项核对：旧 68 行不变，70 个 hash 与来源提交字节全部匹配；两项保留差集精确匹配。
- baseline、暂存差异及独立复核结果记录在 T0.8 交接。

**未运行新 70 项序列的完整 PostgreSQL 安装、原子失败回滚、重跑拒绝与运行时行为验证。**
执行会话不启动数据库或读取 DSN；这些结果不能由全量非 integration 闸门替代。
原 0073 专用 PG fixture 加载所有 `<0073` SQL，包含 0060/0068；其历史 up/down/up 通过不能证明
本卡继续排除 0060/0068 的 70 项组合已通过。0074 专用反馈测试也不替代全新安装。
`test_full_snapshot_is_atomic_and_two_humans_do_not_share_bootstrap` 是已有新装集成入口，
另有本地证据目录和隔离测试库前置条件，需由 Human 在合适环境补验并如实记录。

本卡没有实际应用迁移、修改 SQL、启动/重启服务、调用模型或改写既有数据库。
需要回退本清单实现时，仅撤回清单/安装器/测试的登记变化；已经应用的数据库不得据此自动 down 或删除历史。
未发现需选择解释的 Source-of-Truth 冲突。完成交接后停止；合入由 Human 的闸门流程决定。
