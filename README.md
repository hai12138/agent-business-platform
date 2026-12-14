# Agent业务产出平台

让业务人员用对话把一个业务流程说清楚，平台据此生成可审阅、可发布的业务模型（流程、表单、规则、角色），再由智能体按已发布的模型办事，并通过企业微信、飞书、ClawBot、微信等渠道交付给最终用户。

当前产品包含：

- **身份与组织**：内置管理员、多组织、角色与权限、按组织隔离的数据和审计；
- **模型配置**：DeepSeek、阿里百炼、OpenAI 兼容和本地模型，对话、向量、重排、视觉各类型，统一经内置的 LiteLLM 模型网关调用，保存即批准，按词元统计用量和费用；
- **业务分析助手**：对话式业务建模（用模型的最高推理），生成提案、人工确认、自动修正一轮；
- **知识库**：上传文档、向量化与检索（RAGFlow 知识引擎），智能体和业务分析助手可引用；
- **流程与规则**：流程引擎（Flowable）、数据表单、审批与规则、数据集与问数；
- **智能体**：可发布的智能体、工具与能力、会话与测试、浏览器沙箱；
- **渠道发布**：企业微信、飞书、ClawBot、微信等渠道的接入与发布。

## 本地测试（一条命令）

拉取代码后，一条命令从当前工作区构建镜像并在本机运行整个平台，浏览器打开 `http://localhost:8080`。

| 系统 | 前提 |
|---|---|
| macOS / Linux | Docker（含 buildx，给 Docker 16 GB 以上内存）、Python 3.10+、[uv](https://docs.astral.sh/uv/)、git |
| Windows 10/11 | Docker Desktop（WSL2 后端，给 WSL 16 GB 以上内存）；**安装一个 WSL 发行版（如 Ubuntu），并在 Docker Desktop → Settings → Resources → WSL integration 里打开它**；Python 3.10+（`py -3` 或 `python`）、uv、git |

```sh
./local.sh up                 # macOS / Linux：检查环境 → 构建镜像 → 首次安装 / 之后升级 → 打印地址和管理员密码
./local.sh status             # 各服务状态与健康检查
./local.sh logs edge --tail 50
./local.sh down               # 停止（数据保留，再 up 即可）
./local.sh admin-password     # 修改管理员密码
./local.sh reset              # 删除本地测试的全部数据（容器、卷、安装目录），需要输入 RESET 确认
```

```powershell
.\local.ps1 up                # Windows PowerShell（也可双击 / 运行 local.cmd up）
.\local.ps1 up -InstallDir D:\abp-local -Port 8080 -Distro Ubuntu    # 可选参数
.\local.ps1 status
.\local.ps1 logs edge --tail 50
.\local.ps1 down
.\local.ps1 reset
```

- **首次构建较慢**（拉取基础镜像、第三方镜像和依赖，十几分钟到更久）；之后只重建变化的层，改动后再次 `up` 即是升级：先备份，数据保留，失败自动回滚。
- 构建内容取自当前**已跟踪**文件（含未提交的修改）；新增文件需要先 `git add`。
- **登录**：管理员账号 `admin`，首次 `up` 会随机生成密码并打印，同时保存在安装目录的 `local-admin.txt`（macOS / Linux 默认 `~/.abp-local`，Windows 默认 `D:\abp-local`，没有 D 盘用 `C:\abp-local`）。修改密码：`./local.sh admin-password`（Windows：`.\local.ps1 admin-password`）。
- 只监听本机（`127.0.0.1`），明文 HTTP，仅用于本地测试；项目名 `abp-local`，不会影响其他 Docker 项目。
- 知识库的向量模型需要你自己在“系统设置 → 模型配置”里添加（要有真实的模型服务和密钥），见 [部署步骤](docs/deploy/README.md) 第 3、4 节。

## 打部署包

全量包和补丁包，一条命令（macOS / Linux 和 Windows 都直接在本机构建，不需要 WSL）：

```sh
tools/release/build.sh full 1.0.15 --arch all
tools/release/build.sh patch 1.0.15 --base <基础全量包.tar>
```

```powershell
.\tools\release\build.ps1 full 1.0.15 --arch all
```

详见 [docs/deploy/BUILD.md](docs/deploy/BUILD.md)。

## 服务器部署

Linux 服务器和 Windows 10/11（Docker Desktop + WSL）的离线安装、升级、回滚、备份：见 [docs/deploy/README.md](docs/deploy/README.md)，命令与原理见 [docs/deploy/REFERENCE.md](docs/deploy/REFERENCE.md)。

## 使用手册与硬件建议

- [用户功能手册](docs/manual/user-guide.md)：各功能怎么用、四个版本的功能差异、当前限制。
- [硬件配置建议](docs/manual/hardware.md)：公有云版、小主机版、主力机版、大型机版的硬件配置，以及 20 并发的研究结论。

## 开发验证

固定工具链：Node.js `24.13.0`、pnpm `10.28.2`、Python `3.12.7`、uv `0.11.7`（版本文件 `.node-version`、`.python-version`）。所有直接依赖使用精确版本，镜像使用不可变 digest。

```sh
corepack enable
pnpm install --frozen-lockfile
pnpm run ci                                   # Web：lint + typecheck + test + build
uv sync --project apps/api --locked --all-groups
uv run --project apps/api ruff check apps/api tests tools
uv run --project apps/api mypy apps/api/agent_platform_api apps/api/tests
python tools/validate_baseline.py             # 改了 docs/baseline 或 AGENTS.md 时
```

Python 测试里有一批要用隔离的 PostgreSQL（与 CI 相同）：

```sh
docker compose -f infra/compose.s1-test.yaml up -d --wait
S1_TEST_DATABASE_URL=postgresql://s1_identity_test:s1-identity-test-only@127.0.0.1:55432/s1_identity_test \
  uv run --project apps/api pytest apps/api/tests tests
```

`infra/compose.yaml` 与 `.env.example` 只用于工程基线的校验（`docker compose --env-file .env.example -f infra/compose.yaml config`），不是运行平台的方式；运行平台用上面的 `local` 命令或部署包。

## 目录说明

| 目录 | 内容 |
|---|---|
| `apps/web` | 浏览器应用（React + TypeScript + Vite） |
| `apps/api` | 平台 API 与后台任务（FastAPI，Python），含模型网关、业务分析、智能体、知识库等 |
| `services/` | 工作流、身份、DSH 网关与智能体会话等适配层 |
| `contracts/` | 跨进程的版本化契约 |
| `migrations/` | 数据库迁移 |
| `infra/deploy/` | 部署：`compose.yaml`、`abp`（安装/升级/运维脚本）、`abp.ps1`（Windows 入口）、镜像构建文件、预编译工件 |
| `infra/` 其余 | 测试数据库、浏览器沙箱、Keycloak 主题、本地验收配置 |
| `tools/release/` | 打包（`build.py`、`build_bundle.py`）；`tools/deploy/` 容器内的部署工具 |
| `docs/` | 基线（`docs/baseline`）、决策（`docs/adr`）、部署文档（`docs/deploy`）、使用手册（`docs/manual`）、变更请求与任务记录（`docs/tasks`） |
| `third_party/` | 第三方镜像、许可证与留存规则 |
| 根目录脚本 | `local.sh` / `local.ps1` / `local.cmd`：本地一条命令运行 |

改动前先读 [AGENTS.md](AGENTS.md)（工作约定）和 `docs/baseline/README.md`。
