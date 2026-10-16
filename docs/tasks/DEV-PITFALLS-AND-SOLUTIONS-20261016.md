# DEV-PITFALLS-AND-SOLUTIONS-20261016 — 开发中遇到的问题与解决办法

Status: **ACTIVE 2026-10-16，参考资料。** 给后续执行模型的经验汇总，来自 2026-10-08 至 2026-10-16
的实际开发。本文不授权任何操作。任务边界以 `AGENTS.md`、
[`V1-REMAINING-WORK-HANDOFF-20261016`](V1-REMAINING-WORK-HANDOFF-20261016.md) 和当前任务卡为准。

每条按"现象 / 原因 / 解决 / 规则"记录。"规则"是执行模型以后遇到同类情况时应该怎么做。

## 1. 本机工具与环境

### 1.1 没有 `python`、`uv`、`pnpm`
- **现象**：`python: command not found`、`uv: command not found`、`pnpm not found`。
- **原因**：本机只有 `python3`；Python 依赖装在仓库内的私有 venv；Web 依赖装在已有 worktree 的 `apps/web/node_modules`。
- **解决**：用交接文档第 4 节第 7 条的等价命令（venv 内的 `ruff`、`mypy`、`python -m pytest`，以及
  `apps/web/node_modules/.bin/` 下的 `eslint`、`tsc`、`vitest`、`vite`）。
- **规则**：不要安装或升级任何工具和依赖，不要联网下载。

### 1.2 venv 默认导入另一个 worktree 的代码
- **现象**：在新 worktree 里运行测试，`agent_platform_api` 实际从 `.local/worktrees/analyst-autonomy-20261016`
  导入，测的不是当前代码。
- **原因**：该 venv 以可编辑方式安装了另一个 worktree 的包。
- **解决**：每个 shell 都先设置 `export PYTHONPATH=apps/api:apps/api/tests:services/workflow-adapter:.`，
  再用 `python -c "import agent_platform_api; print(agent_platform_api.__file__)"` 确认路径在当前 worktree 内。
- **规则**：交接中写明已做过这项确认。

### 1.3 新 worktree 没有 `node_modules`
- **解决**：`pnpm-lock.yaml` 未改时，建立 `apps/web/node_modules` → `release-v1` worktree 中同一路径的符号链接。
  根目录的 `node_modules` 只有缓存，不需要链接。
- **注意**：`.gitignore` 里的 `node_modules/` 只匹配目录，符号链接会显示为未跟踪文件。
- **规则**：绝不暂存这个链接；lock 文件变化就停止，那属于依赖变更。

### 1.4 执行模型沙箱禁止本地端口与 Docker
- **现象**：全量 pytest 在沙箱中多出约 100 条失败，报
  `PermissionError: [Errno 1] Operation not permitted`（socketserver）和 `owned_fixture_docker_operation_failed`。
- **原因**：沙箱限制。产品代码没有问题。
- **解决**：执行模型只跑 ruff、mypy、指定测试文件和 Vitest；全量 pytest 由评审者在不受限环境运行。
- **规则**：遇到这两类报错，标为"沙箱无法运行"，交给评审者，不要尝试提权或绕过。

## 2. Git 与分支

### 2.1 代码分散在多条分支（已解决）
- **原因**：多个任务各自从不同基点开分支，并行开发同一功能。"已保存 Key 显示"就有两套实现。
- **解决**：建立唯一发布线 `release/v1`，规则见 [`RELEASE-V1-BRANCH`](RELEASE-V1-BRANCH.md)。
- **规则**：
  - 新任务一律从 `release/v1` 开 `codex/<task>-<date>`；
  - 合入由评审者决定并执行；
  - 不在旧分支上提交。

### 2.2 合并冲突的处理方法
- **经验**：先找冲突来自哪个提交（`git log --oneline <base>..<branch> -- <file>`）。如果整批冲突都来自同一个被放弃的
  提交，就按"整批取保留方"处理。只有真正互补的改动才逐块合并（例如两边各加了不同的启动参数）。
- **规则**：执行模型遇到合并冲突，一律 `git merge --abort` 并报告，不要自己解决。

### 2.3 判断"旁支提交是否已被替代"
- **经验**：`git cherry` 显示 `+`，不代表发布线上缺少这个改动；"最后改过同一文件"也不代表已经替代。
- **可靠证据**：
  - 同文件内容差异为 0（`git diff <旁支提交> <发布线提交> -- <files>`）；
  - 或补丁指纹相同（`git patch-id --stable`）。

## 3. 测试

### 3.1 判断失败是不是自己引入的
- **方法**：在改动前的基线（例如 `release/v1` 的当前提交）用完全相同的命令再跑一次，比较失败测试 ID 的集合，
  而不是比较数量。
- **已知存量**（`release/v1` @ `bcdd68e`）：ruff 9 条、mypy 53 条、无数据库时 pytest 5 FAILED + 87 ERROR。
  细节见 `BASELINE-FAILURES-20261016.md`。
- **曾经的例子**：Web 的 `window is not defined` 4 个失败一度被怀疑是新改动导致，在 HEAD 上对照后确认属于
  存量问题（B18）。它在 `release/v1` 上已不再出现。

### 3.2 测试替身里的 `assert` 被生产代码的宽泛 `except` 吞掉
- **现象**：变异测试没有被捕获。替身内部的 `assert` 失败了，但被入口函数的 `except Exception` 吞掉，测试照样通过。
- **解决**：替身只无条件记录调用（例如追加到 `calls` 列表），由测试外层断言 `calls` 的内容。
- **规则**：新写的替身不要在内部做断言。

### 3.3 测试里写死的数量会过期
- **例子**：`tests/test_offline_bundle_check.py` 断言迁移清单是 64 项，而当前是 68 项。
- **规则**：发现这类失败时只记录为"测试期望过期"，修改需要单独一张卡，并说明新数值的来源。

## 4. 数据库与迁移

### 4.1 一条写入同时被两个数据库守卫拦截（A4-M）
- **现象**：Analyst Turn 失败后一直停在 `generating` / `result_pending`。
- **原因**：失败处理的同一事务要经过两道守卫：
  1. 0041 `analyst_failure_guard` 不允许失败迁移时修改其他字段，因此拒绝新增的 `failure` 字段；
  2. 0035 `analyst_message_guard` 不允许失败的 Turn 带助手消息。

  第一道先拒绝，第二道根本没被执行到，两者报的还是同一个错误码。最初只诊断出第二道。
- **解决**：附加迁移 0074 同时放宽两道守卫，各只放开一个精确的情形；并用一次性 PostgreSQL 的集成测试
  复现真实的事件顺序。
- **规则**：
  - 涉及数据库守卫的问题，必须在一次性数据库上复现完整事务，不能只看代码推理；
  - 任何迁移都需要 CR 批准。

### 4.2 不要假设列名
- **现象**：`analyst_turns` 没有 `created_at` 列，排序报错。
- **解决**：这类信息存在 `payload` 里，用 `ORDER BY payload->>'created_at'`。
- **规则**：写 SQL 前先查 `information_schema.columns`。

### 4.3 端口
- `55433` 属于其他项目，绝不触碰。
- `55432` 被一次性测试容器占用，CI 的 `infra/compose.s1-test.yaml` 也用这个端口。
- **规则**：执行模型不启动数据库，也不设置任何 DSN。

## 5. Analyst 与模型调用

### 5.1 Analyst 不知道平台规则
- **现象**：陌生 Business 的 Wave-1 基线为 0/5。模型不知道编译规则和角色 ID，导致提案反复失败。
- **解决**（CR-S6-ANALYST-AUTONOMY-001）：
  - 共享可执行规则；
  - 把角色目录和规则指引放进模型上下文；
  - 确定性规整；
  - 让失败的 Turn 带回结构化原因。

  修复后重跑为 4/5。
- **规则**：
  - 改进 Analyst 只能通过版本化的通用指引（`apps/api/agent_platform_api/analyst/guidance.py`）；
  - 不针对单个用例写逻辑；
  - 改规则必须同时提升版本号。

### 5.2 TEST 就绪要求状态模型，但指引没说（F9）
- **解决**：CR-002 F9-A，在指引中写明"至少一个状态、恰好一个初始状态，TEST 就绪需要状态模型"（卡 T1.1）。

### 5.3 必填字段在启动时全部校验（F10）
- **现象**：U5 启动时报 `required_business_field`。审批人才会填写的字段被标成了必填。
- **原因**：`runtime/fields.py` 的 `validate_fields` 在启动时和每次任务动作时都会检查全部必填字段。
- **解决**：
  - 短期：CR-002 F10-A，在指引中写明"`required` 表示发起时必须填写"；
  - 长期：F10-B，运行时按节点校验必填字段。F10-B 尚未批准实现。

### 5.4 无法区分模型输出是"JSON 格式错误"还是"Schema 不匹配"
- **原因**：DSH 把两者都归为 `invalid_content`，且不保留响应正文。
- **解决**：在校验器中增加只记录失败类别、字段路径和结构特征的私有诊断，不记录任何内容值。
- **规则**：
  - 绝不读取或打印 provider 的请求/响应正文；
  - 诊断只能是结构性的。

### 5.5 真实调用的纪律
- 每次尝试上限为 1，不自动重试，结果状态为 unknown 时不重发。
- 执行模型不发起真实模型调用，除非卡里明确写了调用次数上限并经 Human 批准。

## 6. 本地运行环境（API / Web / Keycloak）

### 6.1 页面提示"企业认证校验失败，请重新登录"
- **原因**：与账号和 Keycloak 都无关。API 是挂在一条临时命令下启动的，命令结束后 API 进程随之退出；登录回调需要
  API 换取会话，所以报错。
- **解决**：在常驻后台终端里启动 API，确认 `https://localhost:19444/health` 返回 200。
- **规则**：执行模型不启动或重启 API。

### 6.2 API 启动时 TLS 自检失败，浏览器报 Error Code -202
- **原因**：本地服务证书过期。
- **解决**：
  - 用原 CA、原私钥、原 CSR 原地重签证书（必须保持 inode，Keycloak 是 bind mount）；
  - 浏览器只在该标签页内忽略证书错误，不改系统信任。

  步骤见交接文档第 8.2 节。
- **注意**：Web 进程在证书续签前就已启动，仍在提供旧证书，重启后才会更新。

### 6.3 launcher 启动时报 `prepared_file_changed`
- **原因**：私有 launcher 在启动时校验 `prepared.json` 中记录的若干私有文件的 sha256。
- **解决**：修改这些文件后同步更新哈希（交接文档第 8.1 节）。
- **规则**：执行模型不修改 `.local` 下的任何准入或启动文件。

### 6.4 私有配置文件被读取器静默拒绝
- **现象**：读取结果为 `None`，没有报错信息。
- **原因**：读取器要求文件为 0600、单链接、属主为当前用户，所在目录为 0700。
- **规则**：执行模型不创建或修改这类文件。

### 6.5 运行中的 Web 不是某个分支的检出
- **事实**：`19443` 由 `tmp/web-release-1b16110` 镜像提供，修复是通过补丁同步进去的；API 运行的是
  `.local/agent-intent-20261015/api-release-<commit>/candidate` 中的候选副本。
- **规则**：
  - 合入 `release/v1` 不会自动改变正在运行的服务；
  - 部署到本地运行环境属于 C 类操作。

## 7. 浏览器验收

### 7.1 CDP 报 "Execution context was destroyed"
- **原因**：页面刷新或跳转时脚本上下文被销毁。
- **解决**：等页面重新加载后再执行；逐个调用，不要在一段脚本中跨越页面刷新。

### 7.2 刷新后第二个角色绑定丢失（U2）
- **解决**：刷新后重新定义辅助函数、逐个重新绑定，然后读回确认。
- **规则**：每个写操作都要读回服务端事实进行确认，不以界面提示为准。

### 7.3 登录与账号
- 只由 Human 本人登录，不创建替代账号，不在自动化里输入密码。
- 测试数据一律使用虚构数据，并标注"（虚构）"。

## 8. 流程

- **停止报告是正常结果。** T0.4 第一次因沙箱限制停止，属于正确执行；后续由评审者补齐证据再返工。
- **结论只写有证据的部分。** 无法证明的写"未知"或"需 Human 决定"。历史通过记录不等于当前通过。
- **交接必须与实际一致。** 评审者会逐条核对分支、提交、文件范围、受保护路径，并亲自重跑检查。
