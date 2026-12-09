# CR-DEPLOY-CONTAINER：容器化一键部署到服务器（x86_64 / arm64）（变更请求，待批准）

依据：用户 2026-12-08 提出、2026-12-09 要求开始；同日决定：
1. 版本更新用**离线安装包**（服务器不需要访问镜像仓库）；
2. 依赖**使用当前本地运行的版本**（模型网关、知识引擎及其组件、DSH 网关制品等），不先关闭依赖门槛；
3. HTTPS 证书**两种都支持**：部署时提供证书文件，或有公网域名时自动申请；
4. 初版之后会多次迭代，更新到服务器要方便。

本文只写相对路径，不含密钥。

## 1. 现状（2026-12-09 只读核查，详见 `.local/plan-20261209/` 三份报告）

- **依赖服务已是容器、两种架构都有**：PostgreSQL、Keycloak、Flowable、LiteLLM、浏览器沙箱、RAGFlow（ragflow、
  Elasticsearch、MySQL、MinIO 分支 silo、NATS、Kvrocks）本机都以 arm64 容器运行；上游每个镜像都同时提供 amd64 与 arm64。
  但多数锁定的是单一架构的摘要（`infra/images.lock` 记 amd64，`infra/images.arm64-dev.lock.json` 记 arm64，
  LiteLLM 只记了 arm64），需要按同一版本补齐另一架构的摘要。
- **平台自身不是容器**：API、后台任务、DSH 网关由 `tools/local_runtime/serve.py` 在本机运行，网页由 Vite 开发服务器提供。
  启动读 `.local/runtime-profile.json` 里二十多个本机文件，并在启动时替换部分代码完成组装。
- **在 Linux 容器里不能直接运行的部分（阻断项）**：
  1. 智能体会话的 DSH 子进程与离线 DSH 模型宿主用 macOS `sandbox-exec` 断网运行（`agent/agent_session_host.py`、
     `provider_execution/dsh_offline.py`），仓库里没有 Linux 对应实现；
  2. 本地验收工具里有“必须是 arm64 Mac”的检查，地址（localhost:19443–19445）、领域名、两个命名用户写成常量；
  3. 全新安装时**没有工具能生成**：知识引擎事实文件及其引用的平台记录、模型策略编号（现手填在配置里）、
     Keycloak 两个服务客户端（人员名称读取、身份管理）、模型密钥主密钥、RAGFlow 接口令牌、Flowable 连接文件、
     操作员批准记录与配置校验值；
  4. `PLATFORM_PUBLIC_BASE_URL` 不在 API 进程允许的环境变量里，当前启动方式下传不进去；
  5. 连接器示例（虚构的 specimen 数据库）被配置校验为必填。
- **已有可复用的**：`tools/local_runtime/install.py`（按哈希校验的迁移链全新安装、部署记录表）、`tools/local_deploy.py`
  （只部署已提交版本、迁移前备份、失败回滚）、Keycloak 领域与首个管理员初始化脚本（目前只针对本地固定项目）、
  DSH 网关的可复现构建（`services/dsh-gateway/forwarding/build.py`）。

## 2. 方案

### 2.1 服务器上的组成（一个 docker compose 项目 `abp`）

| 服务 | 镜像 | 说明 |
|---|---|---|
| `edge` | **新增：Caddy**（官方镜像，按摘要锁定）+ 网页静态文件 | 唯一对外端口 443（80 只做跳转和证书申请）。提供网页、把 `/api` 转给平台、把 `/auth` 转给 Keycloak；证书用文件或自动申请 |
| `platform` | **新增：`abp-platform`** | API + DSH 网关 + 后台任务（保持现有的进程结构：API 进程监管一个后台任务子进程与网关子进程） |
| `dsh-sandbox` | `abp-platform`（同一镜像，不同入口） | **无网络**（`network_mode: none`）、只读根目录；通过共享卷里的 Unix 套接字接收平台的请求并运行 DSH 子进程，替代 macOS `sandbox-exec` 的断网隔离 |
| `migrate` | `abp-platform`（一次性任务） | 执行迁移链，记部署记录表 |
| `platform-db`、`keycloak`、`keycloak-db`、`flowable`、`flowable-db` | 现有锁定镜像 | 只在内部网络可见 |
| `model-gateway` | LiteLLM（现用版本） | 只在内部网络可见 |
| `browser-sandbox` | 现有构建 | 只在内部网络可见 |
| `ragflow` 及 `es01`、`mysql`、`minio`、`nats`、`kvrocks` | 现用版本 | 只在内部网络可见 |

数据都在命名卷里；配置与密钥在服务器的 `/opt/abp/config/`（`abp.env` + 安装时生成的 `secrets/`，权限 0600），不进镜像。

### 2.2 镜像构建（在开发机上，`tools/release/`）

- 只从**已提交的版本**构建（沿用 `local_deploy.py` 的规则），镜像标签为“版本号-提交号”。
- `abp-platform`：基础镜像为官方 Python 3.12（按摘要锁定，新增）；按 `apps/api/uv.lock` 带哈希安装；带 Node 24.13.0
  （已有锁定）与 DSH 网关、会话、模型宿主制品（从 DSH 冻结提交 `ddefc45f` 构建，记录制品 SHA-256）；带日历组件的锁定 wheel。
- `abp-edge`：用锁定的 Node 镜像执行 `pnpm` 构建网页，产物复制进锁定的 Caddy 镜像。
- 用 `docker buildx` 同时构建 `linux/amd64` 与 `linux/arm64`。

### 2.3 离线安装包与“一条命令”

- **完整包** `abp-full-<版本>-<架构>.tar`：全部镜像（约 10 GB 以上，浏览器沙箱、模型网关、知识引擎占大头）+ compose 文件 +
  命令行工具 `abp` + 清单（每个文件的 SHA-256、每个镜像的摘要）。**首次安装和依赖版本变化时才需要。**
- **更新包** `abp-app-<版本>-<架构>.tar`：只含 `abp-platform`、`abp-edge` 两个镜像 + compose 文件 + `abp` + 清单，
  预计几百 MB。**日常迭代只传这个。**
- 服务器只需要 Docker 与 compose 插件；`abp` 是 POSIX shell 脚本，不需要 Python。命令：
  - `abp install <完整包>`：校验清单 → 导入镜像 → 交互填写域名、证书方式（文件 / 自动申请）→ 生成全部密钥 →
    启动依赖 → 执行迁移 → 初始化 Keycloak 领域与客户端，内置管理员按 [CR-PLATFORM-SIMPLIFY-001](CR-PLATFORM-SIMPLIFY-001-20261106.md) A3 自动创建（`admin`，初始密码见该记录，可在平台内修改）→ 初始化 RAGFlow 与接口令牌、
    写入知识引擎的平台记录 → 启动平台 → 健康检查。
  - `abp upgrade <更新包或完整包>`：校验清单 → 导入镜像 → **备份**平台库（及 Keycloak、Flowable 库）→ 停平台 →
    执行待执行的迁移 → 换新镜像启动 → 健康检查。**任一步失败自动回到旧镜像，若迁移已执行则用刚才的备份恢复**
    （此时平台已停，不会丢新数据）。
  - `abp rollback`：回到上一个版本。若上次升级执行过迁移，需要用升级前的备份恢复，会丢失升级后产生的数据，
    执行前要求输入确认。
  - `abp status`、`abp logs <服务>`、`abp backup`、`abp restore <备份>`、`abp cert`（更换证书文件）。
- 保留最近 3 个版本的镜像与备份，旧的由 `abp prune` 清理（需确认）。

### 2.4 平台启动入口的改造（应用代码）

1. **容器启动方式**：新增容器模式的运行配置生成（取代本机路径的 `runtime-profile.json`）：所有路径为容器内固定路径，
   密钥从 `/run/abp/secrets/` 读取；去掉 Mac 专用检查与本地固定常量（地址、领域名、用户名改为配置）。
2. **断网隔离**：会话宿主与离线模型宿主的“启动子进程”抽象为一个接口：Mac 继续用 `sandbox-exec`；容器里改为请求
   `dsh-sandbox` 服务。帧协议不变，测试覆盖两种实现。
3. **模型策略不再手填**：智能体使用的模型策略从平台库里已启用的模型策略读取（安装后由管理员在“模型”页配置模型与密钥）。
4. **全新安装缺的初始化工具**：Keycloak 服务客户端、模型密钥主密钥、站点凭据密钥、RAGFlow 令牌与知识引擎记录、
   Flowable 连接、启动批准记录，全部由 `abp install` 生成；连接器示例改为可选。
5. `PLATFORM_PUBLIC_BASE_URL` 由 `abp.env` 的域名生成并传入平台；Keycloak 的对外地址、回调地址同样由域名生成。

### 2.5 本地开发环境

本机现有运行方式保持不变（继续用于开发和实测）。容器方案先在本机用**独立的项目名和端口**演练，不碰现有容器和数据。
本机是否改为也用容器运行，演练通过后再定。

## 3. 依赖记录（按用户决定）

- 初版发布组合 = 本地当前运行的版本，按摘要锁定，**每个镜像同时记录 amd64 与 arm64 的摘要**（同一版本），写入新的
  `infra/release-images.lock.json`；不升级任何版本。
- LiteLLM、RAGFlow 仍是基线里的“候选”依赖，DSH 网关正式制品门槛、内部镜像仓库门槛均未关闭。本变更**授权在平台自己的
  服务器部署中使用上述版本**，并在 `DEPENDENCY_BASELINE.md` 记为已知限制；对外交付客户前是否关闭这些门槛另行决定。
- **新增依赖**（随本变更批准）：Caddy（反向代理与证书）与官方 Python 3.12 基础镜像，实施时从官方来源确定确切版本与摘要，
  写入清单、许可证清单与第三方声明，不使用 `latest`。

## 4. 分步实施

| 步骤 | 内容 | 验证 |
|---|---|---|
| D0 | 本机演练：用现有代码构建 arm64 镜像，在独立项目里尝试全新安装，记录每个缺口 | 演练记录 |
| D1 | 两个平台镜像与 compose；补齐两种架构的摘要锁 | 本机 arm64 起全部服务，健康检查通过 |
| D2 | 启动入口改造（2.4 的 1–5），含 `dsh-sandbox` | 相关单元测试；容器内智能体对话、问数、知识检索、浏览器能力可用；本机现有运行方式不受影响 |
| D3 | `abp` 命令：install / upgrade / rollback / status / backup / restore | 本机独立项目：全新安装 → 升级到含新迁移的版本 → 人为制造升级失败自动回滚 → 手动回滚 |
| D4 | 离线包构建（完整包、更新包，两种架构）与清单校验 | amd64 镜像在本机模拟运行启动检查；**真正的 x86 服务器实测需要你提供一台服务器** |
| D5 | 证书：文件方式与自动申请方式 | 文件方式本机验证；自动申请需要公网域名与 80/443 端口，在服务器上验证 |
| D6 | 部署说明（中文）：服务器要求、安装、更新、回滚、备份 | 按说明在服务器上从零安装一遍 |

D2 与 [CR-SINGLE-ENVIRONMENT](CR-SINGLE-ENVIRONMENT-20261209.md) 同时进行，各自改动的文件不重叠；如有重叠，先完成的一方提交后
另一方再改。

## 5. 待决事项

1. **服务器的初始数据**：全新安装（空系统，管理员上线后重新配置模型、知识库、业务、智能体），还是把本机现有数据（含测试数据）
   迁移过去？建议全新安装；如需迁移，另做一个“导出 / 导入”步骤。
2. **服务器规格**：知识引擎（Elasticsearch、RAGFlow）与浏览器沙箱较重，建议至少 8 核 CPU、32 GB 内存、200 GB 磁盘。
   你计划的服务器配置是？
3. 批准本变更请求（含新增 Caddy 与 Python 基础镜像、依赖门槛的已知限制记录、2.4 的应用代码改造）后开始 D0。

## 6. 用户决定（2026-12-09）

1. 批准本变更请求（含新增 Caddy 与 Python 基础镜像、依赖门槛记为已知限制、2.4 的应用代码改造），开始 D0。
2. 服务器全新安装；首个账号沿用已确定的内置管理员（CR-PLATFORM-SIMPLIFY-001 A3）。
3. 服务器暂定 x86_64；arm64 包同样构建，本机验证。

## 7. D0 演练结论与据此确定的做法（2026-12-09）

演练记录在本机 `.local/plan-20261209/d0-report.md`（不入库）。要点：

- 两个平台镜像（arm64：平台 773 MB、网页 93 MB）都能构建，amd64 也能构建（本机模拟）。新增镜像确定为
  `python:3.12.7-slim-bookworm` 与 Caddy 2.11.8（2.11.9 发布不足 7 天，未用），摘要记在 `infra/deploy/release-images.lock.json`。
- **LiteLLM 不进部署**：本地的模型网关容器只是占位进程，平台运行没有用到它（`ProcessExchange` 只在测试里构造；
  `agent.litellm_policy_resource` 只是旧证据的身份标识）。部署不带它，安装包少约 1.8 GB。
- 启动入口：`serve.py` 的组装逻辑抽成共用函数，本机入口照旧，容器入口 `tools/deploy/serve_container.py` 不经过本地验收启动器
  （无操作员批准记录、无 Mac 检查、无环境变量白名单再启动）。
- 平台在内部网络照旧用 TLS（安装时生成内部 CA 与 `platform` 证书），对外证书由 Caddy 负责（文件 / 自动申请 / 内部三种）。
- Keycloak：令牌 `iss` 仍对比对外地址，平台访问 Keycloak 走内部地址 `KEYCLOAK_INTERNAL_BASE_URL`；容器领域名 `abp`，
  客户端与内置管理员由 `tools/deploy/init_identity.py` 初始化（内置管理员仍由原有的 `DefaultAdminInitializer` 创建）。
- 网页的统一登录地址改为运行时读取（`/config.js`），换域名不需要重新构建。
- 迁移 `tools/deploy/migrate.py`：空库全新安装，已安装的库只执行缺的迁移，已执行迁移的哈希不符则拒绝。
- 断网沙箱：`dsh-sandbox` 容器（无网络）通过共享卷里的 Unix 套接字运行 DSH 子进程；启动器与 `sandbox-exec` 参数形式相同，
  只接受两种已知的启动形式与镜像内校验过哈希的制品；连接断开即结束子进程。
- DSH 制品与日历组件：按用户“使用当前本地版本”的决定，复制本地已验证的制品，SHA-256 记在 `infra/deploy/artifacts.lock.json`。

## 8. 知识库在全新安装上的启用（2026-12-09 决定）

- 知识引擎与平台的连接配置（引擎描述与准入记录、出域目的地与规则、处理配置、事实文件与校验值、RAGFlow 租户与模型配置）
  在本机是历史上由操作员手工生成的。全新安装由部署人员在“模型”页配置好嵌入模型与 API 密钥后，执行
  `abp knowledge enable --admin <登录名> --embedding-model <模型名>` 生成；部署人员执行命令并指定批准的管理员，即为人工批准，
  生成的记录都记为该管理员批准。出域规则只允许两个目的地：内部知识引擎与所选嵌入模型的服务商地址，数据分级为 Internal。
- 引擎描述的 `dependency_digest`：原值的计算方式没有记录，代码也不拿它与任何内容比对。容器安装中定义为：
  对 `{"arch": <架构>, "images": {名称: 该架构摘要}}`（取 `infra/deploy/release-images.lock.json` 中知识引擎的 6 个镜像）的
  规范 JSON（键排序、无空白、UTF-8）计算 SHA-256。本机已有记录中的原值不变。
- 平台与知识引擎在容器中通过服务名互相访问；地址与 TLS 主机名校验在容器模式下改为配置的内部服务名，本机仍只允许 `localhost`。
