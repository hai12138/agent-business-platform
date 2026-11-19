# Agent业务产出平台

Agent业务产出平台的工程仓库。Phase 4 / S0 只建立可复现的工程基线，不包含采购、工单或其他业务功能。

## 工程入口

- `apps/web`: React + TypeScript + Vite 浏览器应用基线。
- `apps/api`: FastAPI 平台 API 基线。
- `services/*`: Workflow、DSH Runtime 与 Identity 的平台自有 Adapter seam。
- `modules`: 后续业务模块的保留位置；S0 不包含业务语义。
- `contracts`: 跨进程、跨运行时的版本化平台契约。
- `infra`: 按 digest 固定的本地 PostgreSQL、Keycloak、Flowable 环境。
- `third_party`: 第三方镜像、许可证与镜像留存规则。
- `docs/adr`: Phase 1–3 已冻结决策的工程记录。

## 本地启动

一条命令启动全部平台服务（先 `docker start` 已有容器，再按顺序启动 API 启动器与 Web；已健康的服务会跳过）：

- macOS / Linux：`./start-platform.sh`（`./start-platform.sh status` 只检查不启动）
- Windows PowerShell：`./start-platform.ps1`
- Windows cmd / 双击：`start-platform.cmd`

机器相关的路径、证书与容器名放在本机配置 `.local/start-profile.json`（已被 git 忽略；也可用 `--profile` 或环境变量 `ABP_START_PROFILE` 指定）。格式见 `infra/local-acceptance/start-profile.example.json`。

## 固定工具链

- Node.js `24.13.0`
- pnpm `10.28.2`
- Python `3.12.7`
- uv `0.11.7`

所有直接依赖使用精确版本，容器使用不可变 digest。禁止 `latest`、`^`、`~` 和开放版本范围。

## 验证

```powershell
corepack enable
pnpm install --frozen-lockfile
pnpm run ci
uv sync --project apps/api --locked --all-groups
uv run --project apps/api ruff check apps/api
uv run --project apps/api mypy apps/api/agent_platform_api apps/api/tests
uv run --project apps/api pytest apps/api/tests tests
python tools/validate_s0.py
docker compose --env-file .env.example -f infra/compose.yaml config
```

本地运行基础设施前复制 `.env.example` 为 `.env` 并替换其中所有仅供本地使用的占位值。不得提交 `.env` 或真实 secret。

完整验收与边界见 `docs/tasks/S0-engineering-baseline.md`。
