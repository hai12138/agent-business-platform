# 部署参考（详细说明）

本文说明如何用离线安装包在一台服务器上安装、更新、回滚和维护平台。命令行工具是 `abp`（POSIX shell 脚本，随安装包提供，只依赖 Docker、compose 插件和常见命令行工具，不需要 Python）。

## 1. 服务器要求

- 架构：x86_64（amd64）或 arm64，Linux。
- 软件：Docker Engine 与 `docker compose` 插件（不是旧的 `docker-compose` 命令）。
  - 实际验证用的版本：Docker Engine 29.8.2，compose 插件 5.5.1（在 arm64 的 Docker Desktop 上）。
  - 平台依赖的功能：compose 文件使用多个 `--env-file`、`depends_on` 的 `service_completed_successfully`、`network_mode: none`、命名卷。这些需要较新的 compose v2（建议 2.24 及以上）；更低版本没有验证过。
- 资源（建议）：8 核 CPU、32 GB 内存、200 GB 磁盘。
  - 完整包包含平台、后台任务、DSH 沙箱、浏览器沙箱、边缘代理、PostgreSQL、Keycloak、Flowable 和知识引擎（RAGFlow、Elasticsearch、MySQL、MinIO、NATS、Kvrocks）。全部运行时本机实测约 4 GB 内存（Elasticsearch 约 1.5 GB），完整包 2.9–3.1 GB；数据随使用增长。
- 网络：服务器不需要访问镜像仓库；镜像都在安装包里。申请证书（acme 方式）时需要能访问证书机构。

## 2. 端口

- 443：HTTPS，唯一必须对外开放的端口。
- 80：只在证书方式为 `acme` 时需要（证书申请和跳转）。其余方式 80 端口不使用。
- 其他服务（数据库、Keycloak、Flowable 等）只在 Docker 内部网络里，不对外。端口可以用 `--port-https`、`--port-http` 改；监听地址默认 `0.0.0.0`，可用 `--bind` 改。

## 3. 安装

安装包有两种：

- 完整包 `abp-full-<版本>-<架构>.tar`：含全部镜像，首次安装和第三方组件版本变化时使用。
- 更新包 `abp-app-<版本>-<架构>.tar`：只含平台和边缘代理两个镜像，日常更新使用。

先从包里取出 `abp`，再安装（默认安装目录 `/opt/abp`，可在命令前加 `ABP_HOME=/data/abp` 改）：

```sh
tar -xf abp-full-0.1.0-amd64.tar abp
sudo sh ./abp install abp-full-0.1.0-amd64.tar --domain platform.example.com --tls file \
  --cert /path/to/cert.pem --key /path/to/key.pem
```

参数：

| 参数 | 说明 |
|---|---|
| `--domain` | 访问用的域名（也可以是 `localhost` 做本机试用）。 |
| `--tls file\|acme\|internal` | 证书方式，见下。 |
| `--cert`、`--key` | `file` 方式的证书和私钥（PEM）。 |
| `--email` | `acme` 方式申请证书用的邮箱。 |
| `--port-https`、`--port-http` | 对外端口，默认 443 和 80。 |
| `--bind` | 监听地址，默认 `0.0.0.0`。 |

缺少的参数：在终端里会逐项询问；非交互运行会直接报错。已经安装过的目录会拒绝再次安装。

证书三种方式：

- `file`（默认）：自己提供证书和私钥，安装时复制到 `config/tls/`。
- `acme`：Caddy 自动向证书机构申请和续期。需要域名是公网域名、解析到本机，并开放 80 和 443。
- `internal`：Caddy 自带的内部 CA 签发，浏览器会提示不受信任，只适合试用。

安装做的事：校验安装包（每个文件的 SHA-256、架构与本机一致）→ 导入镜像 → 生成全部密钥（数据库密码、Keycloak 管理员密码等，保存在 `config/secrets/`，不显示）→ 启动，先执行数据库迁移和身份初始化 → 检查健康 → 打印访问地址。

首次登录：打开安装结束时打印的地址，使用内置管理员 `admin`，初始密码 `admin123`（见 CR-PLATFORM-SIMPLIFY-001 A3）。**登录前先运行 `abp admin-password` 修改密码**（在服务器上执行，输入两次新密码）。

## 4. 安装后配置

- 在平台的“模型”页添加模型和 API 密钥，之后智能体才能调用模型。安装包不含任何模型密钥。
- 业务、智能体、渠道等按产品使用说明配置。

### 启用知识库

知识引擎随安装包一起启动，但平台需要一次启用步骤。先在“模型”页添加一个**嵌入模型**（公网 https 地址）并保存它的 API 密钥，然后运行：

```sh
sudo abp knowledge enable --admin admin --embedding-model "<模型名称>"
```

`--admin` 是批准启用的平台管理员的登录名（运行命令的人和这位管理员共同承担这一步的责任，系统记录会写明由其批准）。命令会创建知识引擎的服务账号和令牌、两条数据外发目标和一条外发策略、并在知识引擎里登记嵌入模型，然后关闭知识引擎的公开注册并重启平台。创建的记录列在屏幕上和 `logs/knowledge-enable-<时间>.log` 里（不含密钥）。模型不存在、未启用、不是嵌入模型或没有保存密钥时，命令会拒绝并提示先去“模型”页配置。

启用后请做一次验证：新建知识库，上传一个小文档，等待处理完成，再做一次检索测试。

## 4.1 放在已有反向代理（Nginx）后面

`abp install … --behind-proxy`（写入 `config/abp.env` 的 `ABP_BEHIND_PROXY=1`）：

- 公开地址固定为 `https://<域名>`，不带端口，与 `--port-https` 无关；Keycloak 主机名、登录回调地址、微信链接、网页配置都由它生成。
- 未指定时默认 `--bind 127.0.0.1 --port-https 8443 --port-http 8080 --tls internal`（Nginx 到平台这一跳使用平台自带的内部证书）。也可用 `--tls file`；`--tls acme` 会被拒绝，因为域名证书由前面的代理管理。
- 边缘代理（Caddy）信任私有地址和本机来源的 `X-Forwarded-*` 头；Nginx 需要传递 `Host`、`X-Forwarded-For`、`X-Forwarded-Proto`、`X-Forwarded-Host`，并对上游使用 `proxy_ssl_server_name on; proxy_ssl_name $host;`，使 SNI 等于域名。
- 平台的文件上传请求最大约 70 MB（单文件 50 MB 的 base64 编码），Nginx 的 `client_max_body_size` 设为 200m 足够。
- 没有使用 WebSocket；回答预览是 `POST /api/v1/turn-streams` 的事件流，Nginx 需要 `proxy_buffering off`（平台也返回 `X-Accel-Buffering: no`）。
- `abp status` 显示 `behind proxy: yes, local https://127.0.0.1:8443`。
- 演练用环境变量 `ABP_PUBLIC_URL_OVERRIDE` 可在安装时覆盖公开地址（仅供演练，不用于正式部署）。

## 4.2 HTTP 方式、知识库启用和模型地址

- `abp install --http`：写入 `ABP_TLS_MODE=none`、`ABP_INSECURE_HTTP=1`，入口只监听 HTTP 端口，公开地址 `http://<地址>[:端口]`；Keycloak 领域 `sslRequired=none`，访客 Cookie 不带 `Secure`，`config.js` 带 `transport: "http"`（前端据此接受同源 http 登录、在 HTTP 页面提交模型密钥并显示明文警告）。与 `--tls/--cert/--key/--email/--port-https/--behind-proxy` 互斥。
- 知识库：`abp install/upgrade` 自动完成与模型无关的部分（知识引擎服务账号与令牌，并关闭 RAGFlow 公开注册）；管理员在 模型配置 点 “设为知识库向量模型”（`POST /v1/knowledge-setup`）完成其余部分，平台随后自行重启。`abp knowledge enable --admin <登录名> --embedding-model <名称>`（`--rebuild`）保留为服务器上的备用方式。`abp status` 的知识库一行：`enabled` / `等待在模型配置中设置向量模型` / `not ready`。
- 模型地址策略（所有模型与向量调用共用）：云端模型 = https + 公网地址；本地模型 = http 或 https + 回环或内网地址（10/8、172.16/12、192.168/16、100.64/10、fc00::/7）。两类都拒绝链路本地（含 169.254.169.254）、组播、未指定、保留地址、公网与内网混合的解析结果，以及平台容器自身直连的 Docker 网络（防止访问数据库、Keycloak、RAGFlow 等内部服务）。向量模型保存为根地址（`…/v1`）时，调用 `…/v1/embeddings`。内网 HTTPS 只接受受信任证书。
- 智能体对话使用的模型：`deepseek-chat/1`（DeepSeek 官方接口）或 `openai-compatible/1` 的 Chat 模型。会话步骤由 DSH 子进程构造请求（子进程无网络，请求里的 `https://api.deepseek.com/chat/completions` 只是固定的帧地址），平台校验后按模型登记的根地址加 `/chat/completions`（已是完整地址时不再追加）发出；`location=local` 的 http 地址用固定地址的 HTTP 连接，其他用 HTTPS。发出前去掉 DeepSeek 专有字段 `thinking`。要求：流式输出、`stream_options.include_usage`（用量以流式 `usage` 为准，缺失则本轮结果记为未知）、函数调用。vLLM 需 `--enable-auto-tool-choice` 与对应解析器；Ollama 需支持工具调用的模型。
- 重启策略：platform-db、keycloak-db、keycloak、flowable-db、flowable、platform、edge 均为 `restart: unless-stopped`，服务器重启后自动恢复。

## 4.3 数据源、数据集与问数

- 数据源运行默认开启（`PLATFORM_CAPABILITY_RUNTIME=enabled`，`PLATFORM_INTEGRATION_SETTINGS={}`），不需要再写环境变量。
- 数据源的密码、令牌、API Key 在页面录入，用独立主密钥 `source-credentials.key`（密钥卷，0600，仅由安装和升级的 `init` 在缺失时生成，不会覆盖；不与模型密钥、站点密钥共用）加密后存进平台数据库。有该数据源管理权限的人可以在页面点“显示”查看明文，每次查看都有审计记录。丢失这个密钥文件会使已录入的凭据无法解密，需重新录入；它随密钥卷一起备份。
- 出网许可在页面由管理员填写主机和端口，平台解析并固定地址；运维仍可用 `PLATFORM_INTEGRATION_SETTINGS` 的 `network_permits` 登记，两者合并生效。
- 内网（10/8、172.16/12、192.168/16 和本机）的 PostgreSQL / MySQL 可选“不加密”；公网地址必须校验证书。
- 数据集与问数的同步结果存放在同一 PostgreSQL 服务里的独立库 `platform_analytics`（角色 `analytics_writer`、`analytics_reader`，口令在密钥卷的 `analytics-writer.dsn`、`analytics-reader.dsn`）。`init` 每次启动幂等创建库、表结构和角色；该库不在 `abp backup` 内（可通过重新同步重建），口令文件在密钥卷里。

## 5. 目录和文件

**安装目录的确定与命令链接。** 每条命令按顺序确定安装目录：环境变量 `ABP_HOME`（显式指定）> 安装记录 `/etc/abp/home` > 默认 `/opt/abp`。`abp install` 把安装目录的绝对路径写入 `/etc/abp/home`（目录 0755、文件 0644、一行），并创建链接 `/usr/local/bin/abp` → `<安装目录>/current/abp`；链接经过 `current`，所以升级和回滚会自动切换命令版本。一台服务器只装一套：记录指向的目录已有安装时，在另一个目录再装会被拒绝（“这台服务器已经安装在 <目录>”）。`abp status` 会打印使用的安装目录。演练或测试可用环境变量 `ABP_HOME_RECORD`、`ABP_BIN_LINK` 改记录和链接的位置（无权限写入时只警告，之后用 `ABP_HOME=<目录>` 或 `<安装目录>/current/abp` 运行）。

安装目录（下称 `ABP_HOME`）下：

- `releases/<版本>/`：每个版本的 compose 文件、清单、`abp` 副本。
- `current`：指向当前版本的链接。
- `config/abp.env`（0600）：非密钥配置；`config/secrets/`（0700）：密钥；`config/tls/`：证书。
- `backups/<UTC 时间>/`：备份（三个数据库的 `pg_dump` 文件、`config.tar`、版本记录）。
- `logs/`：`install`、`upgrade`、`rollback`、`restore`、`backup`、`cert` 命令的 compose 输出。

## 6. 更新

```sh
tar -xf abp-app-0.1.1-amd64.tar abp   # 可选：用新版本自带的 abp
sudo abp upgrade abp-app-0.1.1-amd64.tar
```

- 版本号必须比当前新；同版本或更低版本会拒绝（`--force` 可强制）。
- 更新包要求第三方镜像（PostgreSQL、Keycloak、Flowable）已经加载且与更新包一致，否则提示“需要完整安装包”，请改用完整包。
- 过程：校验 → 导入镜像 → **停止服务** → 备份三个数据库和配置 → 切换到新版本 → 启动（先执行待执行的迁移）→ 检查健康。备份在停止服务之后做，所以备份之后不会有丢失的写入。
- **自动回滚**：任一步失败（迁移失败、服务起不来、健康检查超时），`abp` 自动停止服务、从刚才的备份恢复三个数据库、切回旧版本并启动，命令以非零状态退出并说明已自动回滚。更新期间服务会中断。
- 健康检查最长等待 300 秒，可用环境变量 `ABP_HEALTH_SECONDS` 改。

### 补丁包（只传变化的层）

`abp-patch-<版本>-<架构>.tar` 由 `tools/release/build_bundle.py --kind patch --base-bundle <基础版本的完整包>` 生成，只含相对基础版本新增的镜像层、镜像配置、迁移和 `abp` 脚本。

- 用法：`sudo abp upgrade abp-patch-<版本>-<架构>.tar`。前提：已安装版本等于补丁的基础版本（`images.env` 的 `ABP_BASE_VERSION`），第三方镜像与基础版本逐层一致（按 `ABP_*_LAYERS` 层列表指纹校验，不比较镜像编号）。否则提示“需要全量包，或先升级到 <基础版本>”，在备份、停服务之前退出，当前版本不受影响。
- 过程：对每个变化的镜像，在已安装的平台镜像里运行补丁自带的 `assemble_patch.py`，用已安装镜像的旧层加补丁里的新层组装完整镜像归档（按未压缩层的 sha256 即 diff id 匹配并逐层校验），`docker load` 后要求层列表与补丁清单完全一致；没有变化的镜像只重新打标签。之后的备份、迁移、健康检查、失败自动回滚和 `abp rollback` 与完整包相同。
- 临时磁盘：约为平台镜像大小的 3 倍（`<安装目录>/tmp`），成功后清理。
- 构建使用固定时间戳（`SOURCE_DATE_EPOCH` 与 `rewrite-timestamp`），同一份依赖层在不同次构建里编号不变，补丁才只含代码层。
- 完整包仍用于首次安装、跨版本升级和第三方组件变化；`abp install` 只接受完整包。完整包里的第三方镜像记录层指纹（`ABP_*_LAYERS`），没有指纹的旧完整包（1.0.4 及以前）不能作为补丁基础。

### 模型：保存即批准与删除

- 保存即批准：有模型配置权限且有批准权限的管理员保存模型（新增或修改）时，平台在同一操作里记录使用批准：固定当时解析到的地址（地址策略不变）、连接测试/业务分析/智能体三种用途、不设到期、理由“保存模型配置时自动批准”。地址暂时解析失败或账号没有批准权限时，保存仍成功，测试连接时会自动再试一次。修改模型后旧批准变为“过期”，下次保存或测试连接时按同样的价格自动重新批准；批准人失去权限时同样会被重新批准。
- 费用统计（可选）：币种、输入单价、输出单价（分/百万词元）和价格依据；不填按 0，只统计词元用量、不计金额。单次与总额度上限沿用最小值。
- 删除：模型详情里的“删除模型”。先撤销该模型的凭据并销毁加密的 API 密钥，模型登记行保留为“已删除”的标记（历史对话、调用台账、用量和审计仍显示原名称），不再出现在列表、选择器、默认模型中，同名可以重新创建。被智能体（当前版本或已发布版本）使用、作为用途默认模型或知识库向量模型时拒绝，并说明原因。权限沿用模型的“停用”权限。

## 7. 回滚

```sh
sudo abp rollback
```

回到上一个版本，并恢复上次更新前的备份。**更新之后写入的数据会丢失。** 命令要求输入 `ROLLBACK` 确认；`--yes` 跳过确认。

## 8. 备份与恢复

- `abp backup`：在线备份，服务继续运行，数据库之间可能不是同一时刻的一致状态，适合例行备份。
- `abp backup --offline`：先停止服务，备份后重新启动，得到一致的恢复点。
- `abp restore <备份目录>`：停止服务，删除并重建三个数据库后从备份恢复，切回备份时的版本并启动。备份之后写入的数据会丢失。要求输入 `RESTORE` 确认（`--yes` 跳过）。

备份内容：三个数据库、知识引擎的 MySQL（知识库、文档元数据）、配置目录、以及存放生成的密钥/内部 CA/知识库启用文件的密钥卷。**不包含**：MinIO 里上传的原始文件和 Elasticsearch 索引。MinIO 数据在卷 `<项目名>_minio_data` 里，需要时在停止服务后用 `docker run --rm -v <卷>:/v alpine tar -C /v -cf - .` 另行快照；Elasticsearch 索引可通过重新处理文档重建。

备份文件含全部数据和密钥，请保存到安全位置。

## 9. 更换证书

只适用于 `file` 方式：

```sh
sudo abp cert /path/to/new-cert.pem /path/to/new-key.pem
```

命令先检查证书和私钥匹配，再替换并重启边缘代理；不匹配时拒绝，原证书不变。

## 10. 查看状态与日志

- `abp status`：当前版本、各服务状态、健康检查。
- `abp logs <服务> [--tail N]`：服务名有 `edge`、`platform`、`dsh-sandbox`、`keycloak`、`flowable`、`platform-db`、`keycloak-db`、`flowable-db`、`migrate`、`init`。

## 11. 清理

`abp prune`：保留最新的 3 个备份，并删除较旧的发布目录和镜像；当前版本和可回滚的上一个版本不会删除。要求输入 `PRUNE` 确认（`--yes` 跳过）。

## 12. 当前限制

- 知识库的端到端检索（上传、处理、检索）还没有用真实的公网嵌入模型验证；启用步骤本身已在安装环境中验证。
- 知识引擎的备份只含 MySQL，不含 MinIO 文件和 Elasticsearch 索引（见第 8 节）。
- 自动申请证书（`acme`）尚未在真实服务器上验证。
- x86（amd64）镜像已构建并检查架构，但尚未在真实 x86 服务器上运行。
- 模型相关的启动检查在没有配置模型策略时记录为 `not_configured`，需管理员在“模型”页配置。
- 内置管理员的初始密码是固定的文档值，必须在首次登录后修改。
