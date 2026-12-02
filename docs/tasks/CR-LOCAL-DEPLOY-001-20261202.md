# CR-LOCAL-DEPLOY-001：本地部署步骤固化（方案，待批准）

依据：交接文档第 3 节与第 7 节第 6 条。批准前不改代码、不动运行环境。本文只写相对路径与名称，不含本机绝对路径与任何密钥。

## 1. 现状（2026-12-02 只读核查）

- **后端运行目录**（`.local/agent-intent-20261015/api-release-ad176c16ebb4-wom/candidate`）是仓库的一份旧副本，每次手工复制改动文件进去：
  - 应用代码 `apps/api/agent_platform_api` 与 HEAD 逐字节一致（4 个文件仅格式不同，语法树相同）；
  - 其余 409 个不同的文件全部是仓库文件的历史版本，没有在运行目录里手改过的文件；
  - 运行目录缺 0078–0110 迁移文件、`third_party` 等（当前运行不读取），其 `pyproject.toml` / `uv.lock` 比仓库旧，但运行用的 Python 环境与仓库锁文件一致。
- **前端运行目录**（`tmp/web-release-…`）与仓库 `apps/web` 基本一致；`package.json` 较旧（缺 `echarts`），`node_modules` 是指向 6 个旧发布目录的符号链接链，`echarts` 为手工链接。
- **`serve_agent.py`**（不在仓库）是启动入口：模型网关、工作进程监管、会话分发、对旧目录中外部代码的引用与启动时打补丁。C2–D 阶段在其中手工加了 4 处：分析投影循环、分析模型工作线程、分析模型调用端口、读取浏览器沙箱配置；它的哈希登记在 `prepared.json`，每次改动都要手工更新。
- **迁移**：没有记录“哪些迁移已在运行库执行”的地方，0111–0121 都是手工执行（执行前各有完整备份）。
- **`tools/local_acceptance/api.py`** 中读取浏览器环境变量的代码在本地启动器模式下拿不到输入（启动器只放行固定的环境变量，带入这些变量反而会被拒绝启动），已由 `serve_agent.py` 直接读 `.local/browser/sandbox.json` 代替。
- 以往的加载记录（`.local/stage-*/load-*`）只有文件清单与备份，没有脚本。

## 2. 方案（分三步，本次只做 6a、6b）

### 6a 一条命令完成一次部署：`tools/local_deploy.py`（仅标准库）

- 本机配置 `.local/deploy-profile.json`（不入库；仓库只放 `infra/local-acceptance/deploy-profile.example.json`）：后端运行目录、前端运行目录、平台库容器名 / 库名 / 账号名（口令不写，用容器内认证）、备份目录。
- `plan`（默认，只读）：
  1. 只部署**已提交的 HEAD**：要同步的路径有未提交改动即拒绝；
  2. 列出要同步的文件：`apps/api/agent_platform_api/**`、`apps/api/pyproject.toml`、`apps/api/uv.lock`、`migrations/**`、`infra/local-acceptance/*.json`、`apps/web/src/**`、`apps/web/package.json`（不含测试）；
  3. 保护手工改动：运行目录中某文件与仓库不同、且**不是该文件的任何历史版本**时，停止并列出（防止覆盖运行目录里的手改）；
  4. 列出待执行的迁移（见 6a-迁移记录）与将要重启的服务。
- `apply`（需显式参数）：
  1. 有待执行迁移时先 `pg_dump` 完整备份（放 `.local/deploy/<时间>/`），每个迁移在单独事务内执行、失败即停；
  2. 复制文件，原文件备份到同一目录，写清单（路径、前后哈希）；
  3. 按配置重启（调用现有 `start-platform` 的 stop / start），检查健康地址、工作进程启动事件（沙箱、分析启用）和会话分发无报错；
  4. 任一步失败即停止并报告，不自动回滚数据库。
- `rollback <时间>`：按清单把文件恢复为备份并重启；数据库只能用对应备份手工恢复（先征得同意）。
- **迁移记录**：见待决事项 1。

### 6b 把 `serve_agent.py` 里的手工改动收回仓库

- 仓库新增 `tools/local_acceptance/worker_extras.py`：分析投影循环、分析模型工作线程与调用端口、浏览器沙箱接入（由 `browser/wiring.py` 自行发现 `.local/browser/sandbox.json`）。
- `serve_agent.py` 最后改一次：4 处手工代码换成调用上述模块，更新 `prepared.json` 哈希（改前备份）。此后新增工作进程能力只改仓库代码，随 6a 部署。
- 删去 `tools/local_acceptance/api.py` 中无效的浏览器环境变量读取（行为不变）。

### 6c 以后单独立项（本次不做）

从仓库全新构建运行目录与前端依赖（按锁文件安装、去掉符号链接链）、`serve_agent.py` 依赖的旧目录外部代码收回或替换、旧发布目录与启动记录清理。原因：当前启动依赖多个旧目录与仓库外代码，牵涉面大，需要单独设计与演练。

## 3. 验证

- 单元测试：变更清单计算、未提交改动拒绝、“非历史版本”保护、迁移待执行判断、清单与回滚。
- 演练：先对一个复制出来的临时运行目录执行 `plan` / `apply` / `rollback`（不连运行库）；再对真实运行目录执行一次 `plan`，结果应为“无待同步文件、无待执行迁移”。
- 6b：改造后的 `serve_agent.py` 重启，启动事件与改造前一致（沙箱、分析投影、分析模型工作线程均启用），会话分发无报错；不调用模型。

## 4. 待决事项

1. **迁移执行记录放哪里**：
   - A（推荐）：平台库新增记录表（迁移 0122，只记文件名、校验值、执行时间），首次按当前实际状态补记 0001–0121；以后 `apply` 据此判断待执行迁移。记录与数据同在一库，随备份走。
   - B：放在本机私有文件 `.local/deploy/applied-migrations.json`，不改数据库结构；但与数据库实际状态可能不一致（例如用备份恢复后）。
2. 范围：本次只做 6a、6b，6c 以后单独立项，是否同意？
3. 只允许部署已提交的 HEAD（有未提交改动即拒绝），是否同意？

## 5. 用户决定（2026-12-02）

1. 迁移执行记录采用 A：平台库记录表（迁移 0122）。
2. 本次只做 6a、6b；6c 以后单独立项。
3. 只允许部署已提交的 HEAD。

## 6. 执行记录（2026-12-02）

- 提交：`c7c80d6`（`tools/local_deploy.py`、迁移 0122、`agent_platform_api/launcher_extras.py`、删除 `api.py` 中无效的浏览器变量读取）。
- 验证：新增 21 项测试通过（含临时库上的 0122 与补记、迁移失败不留记录）；工具相关既有测试 355 通过、10 失败、3 跳过，与干净基线一致。
- 本机配置：`.local/deploy-profile.json`（0600，含重启检查）；`.local/deploy-profile-norestart.json`（不重启）。
- 运行库：执行前核对清单中迁移建立的 235 张表全部存在；`ledger-init --platform-through 121 --analytics-through 2`（备份 `.local/deploy/20261202T102648Z/`）补记平台 117 条、分析 2 条，0122 记为 deploy。
- 部署：`apply`（不重启）同步 85 个文件（4 个仅格式不同的旧文件、旧版 `pyproject.toml` / `uv.lock` / 前端 `package.json`、缺失的 0078–0110 迁移文件与 0122、`launcher_extras.py`），清单 `.local/deploy/20261202T102710Z/`。
- 6b：`serve_agent.py` 四处手工代码换成调用 `launcher_extras`（改前备份 `.local/deploy/serve-agent-6b/`），更新 `prepared.json` 中的哈希；随后 `apply` 重启并检查通过：沙箱、分析投影、分析模型工作线程均启用，无会话分发错误，健康检查 200。
- 发现未改：全新安装 `tools/local_acceptance/migrate.py` 固定只认 75 条迁移，与现有 118 条的清单不符，全新安装当前不可用（属 6c）。
