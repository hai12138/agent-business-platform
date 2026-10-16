# BASELINE-FAILURES-20261016 — release/v1 存量检查失败

## 1. 范围、运行环境与证据

本记录对应任务 T0.4（返工），代码基点为 `a635d4c5fdee415444ad8ef41ca36715904094bf`（`a635d4c`）。按任务提供的来源信息，评审者在 `release/v1 @ a635d4c` 完成全量 pytest 和单项复跑，与本任务分支 `codex/baseline-failures-20261016` 的起点一致。记录不延伸为对后来发布线提交的验证结论。

pytest 由评审者在不受限环境运行。执行模型的沙箱禁止本地端口和 Docker；在该沙箱运行会多出约 100 条失败，这些沙箱附加失败不计入本基线。本次返工未运行 pytest，也未启动、停止或重启任何服务或容器。

ruff、mypy、Vitest 复用上次任务生成且本次确认可读的临时输出 `t04-ruff.txt`、`t04-mypy.txt`、`t04-vitest.txt`，未重新执行。这三个名称指任务指定的临时证据文件，不是仓库内文件。原始检查命令如下，仅记录执行来源：

| 检查 | 已执行命令 |
| --- | --- |
| ruff（上次任务） | `"$V/ruff" check --output-format concise apps/api tests tools` |
| mypy（上次任务） | `"$V/mypy" apps/api/agent_platform_api apps/api/tests` |
| pytest（评审者） | `env -u S1_TEST_DATABASE_URL "$V/python" -m pytest -q --tb=line -rfE -p no:cacheprovider -m "not integration" apps/api/tests tests tools` |
| pytest 单项复跑（评审者） | `env -u S1_TEST_DATABASE_URL "$V/python" -m pytest -q --tb=short -p no:cacheprovider "<测试ID>"` |
| Vitest（上次任务） | `(cd apps/web && ./node_modules/.bin/vitest run)` |

原任务中 `V` 指仓库根目录相对路径 `.local/model-persistent-key-20261011/venv/bin`，`PYTHONPATH=apps/api:apps/api/tests:services/workflow-adapter:.`。这里仅记录工具位置与导入路径，不读取或记录任何数据库地址、密码、密钥。

本记录使用以下仓库文档及检查证据：

- `AGENTS.md`、`docs/baseline/README.md`、`CONTEXT.md`、`docs/PROJECT_STATUS.md`、`docs/baseline/EXECUTION_PROTOCOL.md`、`docs/baseline/V1_DOD.md`：任务边界、来源优先级和验证要求。
- `docs/tasks/V1-REMAINING-WORK-HANDOFF-20261016.md` 第 2、4 节，`docs/tasks/RELEASE-V1-BRANCH.md` 的 “Validation at bcdd68e”，以及 `docs/tasks/DEV-PITFALLS-AND-SOLUTIONS-20261016.md`：发布线检查口径、既有失败和执行限制。
- `docs/reviews/backend-closure-3add19e-20261015/REPORT.md` 的 B18、B19：历史发现。
- `.local/gpt-handoffs/t04-evidence/pytest-full.txt`、`pytest-ids.txt`、`rerun-index.txt`、`rerun-failed-1.txt` 至 `rerun-failed-5.txt`、`rerun-errgroup-1.txt` 至 `rerun-errgroup-8.txt`。本条中省略目录的文件名均位于同一证据目录，后文表格沿用该约定。
- 任务指定的三份临时输出：`t04-ruff.txt`、`t04-mypy.txt`、`t04-vitest.txt`。

下文仓库代码位置均按 `a635d4c` 核对。报错引用保留原文；为避免提交机器绝对路径，唯一路径转换是将错误中的仓库根目录绝对前缀去掉。

## 2. 检查汇总与计数口径

| 检查 | 实际数量 |
| --- | --- |
| ruff | 9 条；合并前已存在 |
| mypy | 53 条，涉及 17 个文件；检查 738 个源文件；合并前已存在 |
| pytest | 去重 68 个测试 ID：5 FAILED + 63 ERROR |
| Vitest | 136 个测试文件、2123 个测试全部通过 |

`pytest-full.txt` 的短摘要有 5 条 FAILED 和 87 条 ERROR；将摘要的诊断后缀去除，再按状态及完整测试 ID 去重，结果与 `pytest-ids.txt` 的 68 条记录一致。`test_dsh_host_integration.py` 的 22 个 ID 和 `test_dsh_prompt_schema_integration.py` 的 2 个 ID 各同时产生 setup 与 teardown ERROR，因此多出 24 条摘要记录。87 条 ERROR 不能当作 87 个不同测试。

以下分类以唯一测试 ID 计数；每个 FAILED 单列，每个 ERROR 文件组单列。静态检查不混入 pytest 分类：

| 分类 | 测试 ID 数量 | 记录粒度 |
| --- | ---: | --- |
| 环境：缺测试数据库 | 30 | 5 个 ERROR 文件组 |
| 环境：缺隔离运行时 | 33 | 3 个 ERROR 文件组 |
| 环境：worktree 布局 | 3 | 3 个 FAILED |
| 测试期望过期 | 1 | 1 个 FAILED |
| 守卫检查失败（需评审） | 1 | 1 个 FAILED |
| 合计 | 68 | 5 个 FAILED + 8 个 ERROR 文件组 |

## 3. pytest 逐项分类

关键报错来自单项复跑证据，每行最多引用 3 行。ERROR 分组数量来自 `pytest-ids.txt`；复跑样本映射来自 `rerun-index.txt`。

| 测试ID或文件组 | 数量 | 关键报错 | 分类 | 证据文件 |
| --- | ---: | --- | --- | --- |
| `tests/test_offline_bundle_check.py::test_repository_inspection_is_static_and_retains_qualification_and_x64_gaps` | 1 | `assert report["migrations"]["manifest_count"] == 64`<br>`E   assert 68 == 64` | 测试期望过期 | `rerun-failed-1.txt` |
| `tests/test_s0_guardrails.py::test_s0_validator_passes` | 1 | `E     FAIL: production code has no Flowable ACT_* table references`<br>`E     RESULT: FAIL (1 failed checks)`<br>`E   assert 1 == 0` | 守卫检查失败（需评审） | `rerun-failed-2.txt` |
| `tools/test_arm64_dev_config.py::test_unmarked_direct_overlay_fails_before_original_project_is_usable[override0]` | 1 | `with TemporaryDirectory(dir=ROOT / ".local") as folder:`<br>`E   FileNotFoundError: [Errno 2] No such file or directory: '.local/worktrees/release-v1/.local/tmpl7gt87y4'` | 环境：worktree 布局 | `rerun-failed-3.txt` |
| `tools/test_arm64_dev_config.py::test_unmarked_direct_overlay_fails_before_original_project_is_usable[override1]` | 1 | `with TemporaryDirectory(dir=ROOT / ".local") as folder:`<br>`E   FileNotFoundError: [Errno 2] No such file or directory: '.local/worktrees/release-v1/.local/tmpp478jxtj'` | 环境：worktree 布局 | `rerun-failed-4.txt` |
| `tools/test_arm64_dev_config.py::test_validated_launcher_config_has_only_explicit_new_volume_names` | 1 | `with TemporaryDirectory(dir=ROOT / ".local") as folder:`<br>`E   FileNotFoundError: [Errno 2] No such file or directory: '.local/worktrees/release-v1/.local/tmp8t7p5kv5'` | 环境：worktree 布局 | `rerun-failed-5.txt` |
| `apps/api/tests/test_access_application.py` | 5 | `assert DSN is not None`<br>`E   assert None is not None` | 环境：缺测试数据库 | `rerun-errgroup-1.txt` |
| `apps/api/tests/test_access_guard.py` | 13 | `assert DSN is not None`<br>`E   assert None is not None` | 环境：缺测试数据库 | `rerun-errgroup-2.txt` |
| `apps/api/tests/test_access_migration.py` | 3 | `assert DSN is not None`<br>`E   assert None is not None` | 环境：缺测试数据库 | `rerun-errgroup-3.txt` |
| `apps/api/tests/test_dsh_host_integration.py` | 22 | `E   Failed: explicit OS deny-network/DB-blocked driver required; no fallback runtime`<br>`E   AssertionError: the actual stdio adapter did not write a frame`<br>`E   assert []` | 环境：缺隔离运行时 | `rerun-errgroup-4.txt` |
| `apps/api/tests/test_dsh_model_integration.py` | 9 | `E   Failed: explicit OS-isolated dsh_integration_tools required; no implicit runtime` | 环境：缺隔离运行时 | `rerun-errgroup-5.txt` |
| `apps/api/tests/test_dsh_prompt_schema_integration.py` | 2 | `E   Failed: explicit OS deny-network/DB-blocked driver required; no fallback runtime`<br>`E   AssertionError: the actual stdio adapter did not write a frame`<br>`E   assert []` | 环境：缺隔离运行时 | `rerun-errgroup-6.txt` |
| `apps/api/tests/test_runtime_input_safety.py` | 6 | `assert DSN is not None`<br>`E   assert None is not None` | 环境：缺测试数据库 | `rerun-errgroup-7.txt` |
| `apps/api/tests/test_runtime_start_association.py` | 3 | `assert DSN is not None`<br>`E   assert None is not None` | 环境：缺测试数据库 | `rerun-errgroup-8.txt` |

### 分类依据与边界

- **缺测试数据库（30 个 ID）**：5 个文件组的复跑均在 `apps/api/tests/test_access_postgres.py:58` 的数据库 fixture 处遇到 `assert DSN is not None`。全量证据中同一关键断言出现 30 次。证据只支持缺少测试数据库前置条件，不支持对数据库行为作通过或失败结论。
- **缺隔离运行时（33 个 ID）**：host 与 prompt/schema 两组共 24 个 ID 的 setup 明确要求 OS deny-network/DB-blocked driver；model 组 9 个 ID 明确要求 OS-isolated `dsh_integration_tools`。全量证据分别出现上述 setup 错误 24 次、9 次。host 与 prompt/schema 组还出现 24 次 teardown 的 stdio frame 断言，已在表中保留；每个 ID 只计一次。分类依据是明确的 setup 前置条件缺失，不将未完成的运行时验证记为通过。
- **worktree 布局（3 个 ID）**：`tools/test_arm64_dev_config.py:54` 和 `:81` 在 `ROOT / ".local"` 下创建临时目录时报 `FileNotFoundError`。复跑路径属于评审者的 `.local/worktrees/release-v1/.local/`；尚未进入这些用例后续的 Docker Compose 调用，不能将这 3 项归为 Docker 故障。
- **测试期望过期（1 个 ID）**：`tests/test_offline_bundle_check.py:247` 固定期望迁移清单数量为 **64**，复跑实际值为 **68**。`tools/offline_bundle_check.py:319` 读取 `infra/local-acceptance/migrations.json`，在 `:353` 以列表长度生成 `manifest_count`；`a635d4c` 的清单确有 68 项。只记录本次已执行到的数量断言，不把后续尚未执行的断言列为失败。
- **守卫检查失败（1 个 ID）**：`tests/test_s0_guardrails.py:12` 调用 `tools/validate_s0.py`，在 `:19` 要求返回码为 0，实际为 1。失败检查名称原文是 **`production code has no Flowable ACT_* table references`**，见 `tools/validate_s0.py:162`。复跑输出只支持该检查失败，未给出具体命中文件，不推断根因或放宽守卫。

### ERROR 文件组的复跑样本

每行测试名应接在对应文件组的 `::` 后，即为完整测试 ID：

| 文件组 | 抽样测试名 | 证据文件 |
| --- | --- | --- |
| `apps/api/tests/test_access_application.py` | `test_application_denies_uninitialized_request_before_real_command` | `rerun-errgroup-1.txt` |
| `apps/api/tests/test_access_guard.py` | `test_untrusted_provider_cannot_supply_the_last_recoverable_administrator` | `rerun-errgroup-2.txt` |
| `apps/api/tests/test_access_migration.py` | `test_access_up_down_up_preserves_prior_platform_facts` | `rerun-errgroup-3.txt` |
| `apps/api/tests/test_dsh_host_integration.py` | `test_host_probe_runs_actual_dsh_ipc_https_once_and_keeps_key_in_host` | `rerun-errgroup-4.txt` |
| `apps/api/tests/test_dsh_model_integration.py` | `test_plain_probe_uses_dsh_and_platform_accounting_once[small]` | `rerun-errgroup-5.txt` |
| `apps/api/tests/test_dsh_prompt_schema_integration.py` | `test_native_dsh_wire_requires_all_union_tags_and_accepts_valid_output[questions]` | `rerun-errgroup-6.txt` |
| `apps/api/tests/test_runtime_input_safety.py` | `test_unrepresentable_runtime_input_is_a_controlled_rejection_without_new_facts[nul]` | `rerun-errgroup-7.txt` |
| `apps/api/tests/test_runtime_start_association.py` | `test_start_response_cannot_bind_an_unverified_platform_instance[foreign_key]` | `rerun-errgroup-8.txt` |

## 4. mypy：合并前已存在

`docs/tasks/RELEASE-V1-BRANCH.md` 的 “Validation at bcdd68e” 记载全局 mypy 为 53 条、17 个文件，与合并前 autonomy 线相同。本次临时输出 `t04-mypy.txt` 数量一致，按任务要求统一标注“合并前已存在”。下表为各错误码内的文件分布，括号为该文件在此错误码下的条数。

| 错误码 | 数量 | 涉及文件 |
| --- | ---: | --- |
| `arg-type` | 18 | `apps/api/tests/test_analyst_core_postgres.py`（1）；`apps/api/tests/test_analyst_provider_postgres.py`（1）；`apps/api/tests/test_analyst_security.py`（2）；`apps/api/tests/test_manual_probe_postgres.py`（2）；`apps/api/tests/test_model_credential_grant_plan.py`（3）；`apps/api/tests/test_product_test_grant_plan.py`（1）；`apps/api/tests/test_provider_destination.py`（3）；`apps/api/tests/test_provider_egress.py`（1）；`apps/api/tests/test_provider_execution_postgres.py`（3）；`apps/api/tests/test_security_directory_service.py`（1） |
| `assignment` | 6 | `apps/api/tests/test_analyst_worker_faults.py`（2）；`apps/api/tests/test_product_test_grant_plan.py`（1）；`apps/api/tests/test_provider_egress.py`（2）；`apps/api/tests/test_provider_execution_postgres.py`（1） |
| `attr-defined` | 10 | `apps/api/tests/test_agent_runtime_publication.py`（2）；`apps/api/tests/test_analyst_core_postgres.py`（1）；`apps/api/tests/test_manual_probe_postgres.py`（2）；`apps/api/tests/test_model_credential_grant_plan.py`（1）；`apps/api/tests/test_model_credentials_postgres.py`（4） |
| `call-arg` | 1 | `apps/api/tests/test_model_credential_grant_plan.py`（1） |
| `import-untyped` | 2 | `apps/api/tests/test_workflow_lifecycle_postgres.py`（1）；`apps/api/tests/workflow_lifecycle_fixtures.py`（1） |
| `index` | 3 | `apps/api/tests/test_agent_management_composition.py`（1）；`apps/api/tests/test_analyst_core_postgres.py`（2） |
| `override` | 4 | `apps/api/tests/test_provider_destination.py`（3）；`apps/api/tests/test_provider_diagnostic_gaps.py`（1） |
| `return-value` | 1 | `apps/api/tests/test_analyst_worker_faults.py`（1） |
| `union-attr` | 8 | `apps/api/tests/test_analyst_core_postgres.py`（5）；`apps/api/tests/test_analyst_worker_faults.py`（3） |
| 合计 | 53 | 17 个不同文件；检查 738 个源文件 |

按文件汇总复核如下：

| 涉及文件 | 错误数量 |
| --- | ---: |
| `apps/api/tests/test_agent_management_composition.py` | 1 |
| `apps/api/tests/test_agent_runtime_publication.py` | 2 |
| `apps/api/tests/test_analyst_core_postgres.py` | 9 |
| `apps/api/tests/test_analyst_provider_postgres.py` | 1 |
| `apps/api/tests/test_analyst_security.py` | 2 |
| `apps/api/tests/test_analyst_worker_faults.py` | 6 |
| `apps/api/tests/test_manual_probe_postgres.py` | 4 |
| `apps/api/tests/test_model_credential_grant_plan.py` | 5 |
| `apps/api/tests/test_model_credentials_postgres.py` | 4 |
| `apps/api/tests/test_product_test_grant_plan.py` | 2 |
| `apps/api/tests/test_provider_destination.py` | 6 |
| `apps/api/tests/test_provider_diagnostic_gaps.py` | 1 |
| `apps/api/tests/test_provider_egress.py` | 3 |
| `apps/api/tests/test_provider_execution_postgres.py` | 4 |
| `apps/api/tests/test_security_directory_service.py` | 1 |
| `apps/api/tests/test_workflow_lifecycle_postgres.py` | 1 |
| `apps/api/tests/workflow_lifecycle_fixtures.py` | 1 |
| 合计 | 53 |

## 5. ruff：合并前已存在

`docs/tasks/RELEASE-V1-BRANCH.md` 的 “Validation at bcdd68e” 已记载 9 条 ruff 问题并说明在父线存在。本次 `t04-ruff.txt` 同为 9 条；以下全部标注“合并前已存在”，未执行自动修复或格式化。

| 文件:行 | 规则 | 说明 |
| --- | --- | --- |
| `apps/api/tests/test_model_key_reveal_ingress.py:3:1` | `I001` | Import block is un-sorted or un-formatted |
| `apps/api/tests/test_security_directory_postgres.py:641:101` | `E501` | Line too long (103 > 100) |
| `apps/api/tests/test_security_directory_postgres.py:648:101` | `E501` | Line too long (104 > 100) |
| `tools/local_acceptance/capability_runtime.py:36:12` | `BLE001` | Do not catch blind exception: `Exception` |
| `tools/local_acceptance/test_workflow_services.py:181:9` | `PYI034` | `__enter__` methods in classes like `Probe` usually return `self` at runtime |
| `tools/local_acceptance/test_workflow_services.py:303:76` | `FURB167` | Use of regular expression alias `re.M` |
| `tools/local_acceptance/test_workflow_services.py:330:83` | `FURB167` | Use of regular expression alias `re.M` |
| `tools/local_acceptance/workflow_engine.py:122:12` | `BLE001` | Do not catch blind exception: `Exception` |
| `tools/local_acceptance/workflow_services.py:3:1` | `I001` | Import block is un-sorted or un-formatted |

## 6. B18、B19 现状

| 历史项 | 本次是否仍出现 | 依据与限制 |
| --- | --- | --- |
| B18：ManualModelProbe 断言失败与 RealModelCredentials 的 `window` 错误 | 本次未再出现 | `t04-vitest.txt` 显示 136 个文件、2123 个测试全部通过。`apps/web/src/features/ManualModelProbe.test.tsx:22` 的用例说明将型号审核交给服务端，`:25` 对 `other-model` 的期望为 `true`；`apps/web/src/features/RealModelRegistry.tsx:36` 在读取浏览器状态前检查 `typeof window !== 'undefined'`。只说明本次自动化检查未复现该项。 |
| B19：local TEST administrator 固定权限计划与目录新增权限不一致 | 本次未执行，不能判断已修复 | `apps/api/tests/test_local_test_admin_grant_plan.py:33` 至 `:36` 设置模块级 `pytest.mark.integration`，被本次 `-m "not integration"` 排除；`pytest-ids.txt` 不含该文件。`:135` 仍有固定 111 个动作、30 个组的断言，`:136` 仍比较 `catalog == expected \| _PROFILE_ACTIONS`。历史 B19 的权限选择需要独立评审与验证，不计入本次 68 个失败 ID。 |

## 7. 建议的后续修复卡

| 标题 | 涉及文件 | 建议的分类处理 |
| --- | --- | --- |
| 测试数据库前置条件与复验 | `apps/api/tests/test_access_application.py`、`apps/api/tests/test_access_guard.py`、`apps/api/tests/test_access_migration.py`、`apps/api/tests/test_runtime_input_safety.py`、`apps/api/tests/test_runtime_start_association.py`、`apps/api/tests/test_access_postgres.py` | 环境：缺测试数据库；作为环境准备与独立复验卡，不据本次证据修改业务逻辑 |
| DSH 隔离运行时前置条件与复验 | `apps/api/tests/test_dsh_host_integration.py`、`apps/api/tests/test_dsh_model_integration.py`、`apps/api/tests/test_dsh_prompt_schema_integration.py` | 环境：缺隔离运行时；同时保留 setup 要求与 teardown 无 frame 证据 |
| ARM64 配置测试的 worktree 临时目录前置条件 | `tools/test_arm64_dev_config.py` | 环境：worktree 布局 |
| 离线包迁移清单固定期望校准 | `tests/test_offline_bundle_check.py`、`tools/offline_bundle_check.py`、`infra/local-acceptance/migrations.json` | 测试期望过期；评审期望 64 与实际 68 |
| S0 Flowable ACT_* 引用守卫失败评审 | `tests/test_s0_guardrails.py`、`tools/validate_s0.py` | 守卫检查失败（需评审）；尚无具体命中文件证据 |
| 合并前 ruff 9 条问题处理 | `apps/api/tests/test_model_key_reveal_ingress.py`、`apps/api/tests/test_security_directory_postgres.py`、`tools/local_acceptance/capability_runtime.py`、`tools/local_acceptance/test_workflow_services.py`、`tools/local_acceptance/workflow_engine.py`、`tools/local_acceptance/workflow_services.py` | 合并前已存在；按第 5 节逐项评审 |
| 合并前 mypy 类型问题处理 | `apps/api/tests/test_agent_management_composition.py`、`apps/api/tests/test_agent_runtime_publication.py`、`apps/api/tests/test_analyst_core_postgres.py`、`apps/api/tests/test_analyst_provider_postgres.py`、`apps/api/tests/test_analyst_security.py`、`apps/api/tests/test_analyst_worker_faults.py`、`apps/api/tests/test_manual_probe_postgres.py`、`apps/api/tests/test_model_credential_grant_plan.py`、`apps/api/tests/test_model_credentials_postgres.py`、`apps/api/tests/test_product_test_grant_plan.py`、`apps/api/tests/test_provider_destination.py`、`apps/api/tests/test_provider_diagnostic_gaps.py`、`apps/api/tests/test_provider_egress.py`、`apps/api/tests/test_provider_execution_postgres.py`、`apps/api/tests/test_security_directory_service.py`、`apps/api/tests/test_workflow_lifecycle_postgres.py`、`apps/api/tests/workflow_lifecycle_fixtures.py` | 合并前已存在；按第 4 节错误码与文件分组处理 |
| B19 固定 TEST 管理员权限计划评审与集成复验 | `apps/api/tests/test_local_test_admin_grant_plan.py` | 本次未执行；权限计划选择交由独立评审，不从当前排除结果推断修复方案 |

本卡只记录证据与分类，未修复代码、测试、配置或上述问题。

## 8. 评审补充：S0 守卫失败的根因

评审者按 `tools/validate_s0.py` 的扫描范围复现检查，在 `release/v1 @ fc80205` 只有一个命中：
`apps/api/tests/test_dsh_composition.py:197` 的环境变量名 `DSH_ARTIFACT_MANIFEST`。
`ARTIFACT_` 含子串 `ACT_`，守卫用的是子串匹配。没有任何文件引用 Flowable 的 `ACT_*` 表，
因此这不是架构违规，而是守卫误报。修复方向是收紧匹配（只匹配独立出现的 Flowable 表名前缀），
并为误报与真实命中各补一个测试；不得改名产品环境变量，也不得删除或放宽该检查。

已修复：分支 codex/s0-act-guard-20261016，守卫改为只匹配独立出现的 ACT_，并补充命中/不命中测试。
