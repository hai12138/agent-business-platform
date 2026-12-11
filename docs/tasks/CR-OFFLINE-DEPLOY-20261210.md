# CR-OFFLINE-DEPLOY：知识库默认启用、HTTP 访问与内网模型（变更请求，已批准）

依据：用户 2026-12-10“知识库需要后台启动吗？并且需要命令指定模型？我希望我们是默认就启动的。同时我希望我们支持
http 方式访问，因为后期可能涉及到私有化部署，私有化部署没有网络，只能通过 http 方式访问”。同日用户选择：
知识库用“页面按钮启用”；HTTP 用“`--http` 可选”（默认仍为 HTTPS）；“允许登记的内网地址”的模型。
本文只写相对路径。继承 `CR-DEPLOY-CONTAINER-20261209.md`。

## 1. 现状（2026-12-10 只读核查）

- **知识库**：知识引擎（RAGFlow 等）安装后已在运行，但平台的“接线”要在服务器上执行
  `abp knowledge enable --admin <登录名> --embedding-model <名称>`（`tools/deploy/init_content.py`）：建 RAGFlow 服务用户与令牌、
  两个外发目的地与一条外发策略（记在该管理员名下）、在 RAGFlow 登记向量模型、写事实文件与运行配置，然后关闭 RAGFlow
  公开注册并重启平台。平台只在启动时读取知识配置。
- **HTTP**：不可用。浏览器在非 HTTPS 的非本机地址上不提供 `crypto.subtle` 与 `crypto.randomUUID`（登录 PKCE 与约 130 处
  编号 / 校验值依赖）；`oidc.ts`、`oidc-renewal.ts` 只接受 https（本机回环除外）；访客 Cookie `secure=True`；
  前端模型密钥只在 HTTPS 页面提交；Keycloak 领域 `sslRequired: external`；入口只支持 file / acme / internal 三种证书方式。
- **内网模型**：模型配置 `location=local` 只允许 `http://` 本机回环；`cloud` 要求 https 且全部解析地址为公网
  （`is_global`）。内网地址（10/8、172.16/12、192.168/16）一律拒绝，离线部署无法调用任何模型。相关检查分布在
  `model_governance/domain.py`、`provider_boundary.py`、`provider_execution/{destination,domain,configured_model,probe_confirmation}.py`、
  `model_approvals/service.py`、`content_provider/{domain,transport}.py`、`tools/deploy/init_content.py` 与前端
  `ManualModelProbe.tsx`、`data/content-live-v2.ts`。
- **顺带发现的缺陷**：`infra/deploy/compose.yaml` 中 platform-db、keycloak-db、keycloak、flowable-db、flowable、platform、edge
  没有重启策略，服务器重启后这些服务不会自动起来。

## 2. 方案

### 2.1 知识库默认启用（K）

1. **安装 / 升级时自动完成与模型无关的部分**（`init_content` 拆为两段）：RAGFlow 服务用户、会话、API 令牌、provider 编号，
   写入 `content/ragflow-service.json`、`content/engine-token`；随后关闭 RAGFlow 公开注册（`ABP_RAGFLOW_REGISTER=0`）并重建 ragflow。
   已启用的安装跳过。这一段不建任何批准记录。
2. **管理员在页面上选择向量模型完成启用**：“系统设置 → 模型配置”中，类型为 Embedding、已配置密钥的模型显示
   “设为知识库向量模型”。确认框写明：知识库文档会发送到该模型地址；平台将重启约 1 分钟；启用后不能在页面上更换。
   确认后由平台执行第二段（外发目的地与策略、RAGFlow 登记、事实文件、运行配置、启用标记），批准人记为点按钮的管理员，
   理由“知识库启用：平台管理员 <登录名> 在模型配置页面确认”。完成后平台自行优雅退出，由重启策略拉起并加载知识配置；
   页面显示“平台重启中”并轮询，恢复后显示“知识库向量模型：<名称>（已启用）”。
3. 接口只对容器安装、且第一段已完成时可用，权限与模型配置写入相同；本地开发运行环境不出现按钮、行为不变。
4. `abp knowledge enable` 保留为服务器上的备用方式（与按钮共用同一实现），部署说明不再作为必需步骤。
   `abp status` 显示“知识库：等待设置向量模型 / 已启用”。
5. 更换向量模型仍只能用 `abp knowledge enable --rebuild`（不在本变更范围）。

### 2.2 HTTP 访问（H）

1. `abp install --http`：入口不使用证书，只监听 HTTP 端口（默认 80，可用 `--port-http`），对外地址 `http://<地址>[:端口]`。
   与 `--tls`、`--cert/--key`、`--email`、`--behind-proxy` 互斥（Nginx 场景继续用 `--behind-proxy`）。默认仍为 HTTPS。
2. 只在 `--http` 安装时放开：Keycloak 领域 `sslRequired: none`；访客 Cookie 不带 `Secure`；前端在 `config.js` 标记
   `transport: "http"` 后，接受同源 http 的登录地址，并允许在 HTTP 页面提交模型密钥（显示“当前通过 HTTP 访问，密钥会以明文在网络中传输”）。
   HTTPS 安装的现有检查不变。
3. 前端所有 `crypto.subtle.digest`、`crypto.randomUUID` 改用共享函数：浏览器提供时用原生实现，否则用项目内的 SHA-256 / SHA-1
   实现与基于 `crypto.getRandomValues` 的 UUIDv4；复制到剪贴板在不可用时退回选中文本复制。结果与原生实现逐字节一致。
4. 部署说明写明：HTTP 方式下登录密码、令牌、模型密钥以明文传输，只用于可信内网。

### 2.3 内网模型（I）

1. `location=local`（数据不出本单位）的模型地址允许 http 或 https，主机为本机回环、内网地址（10/8、172.16/12、192.168/16、
   100.64/10、fc00::/7）或解析结果全部属于这些范围的主机名；`cloud` 不变（https 且全部为公网地址）。
2. 两类都禁止：链路本地（169.254/16、fe80::/10，含云元数据地址）、组播、未指定、保留地址、解析结果混合公网与内网；
   以及**平台容器自身直连网段**（Docker 内部网络，防止通过模型地址访问数据库、Keycloak、RAGFlow 等内部服务）。
3. 已有的“按批准时解析的地址固定连接”保持不变；http 默认端口 80。一个共享判断函数供后端各检查点使用，前端对应检查同步。
4. 内网 HTTPS 只接受受信任证书；自签名内网证书（导入自定义根证书）不在本变更范围。

### 2.4 重启策略（R）

上述 7 个服务加 `restart: unless-stopped`，服务器重启后全部自动恢复（也是 2.1 平台自行重启的前提）。

## 3. 不变的内容

公网 HTTPS、ACME、证书文件、`--behind-proxy` 的行为；云模型的外发规则；平台权限模型；已有记录与校验值。

## 4. 实施与验证

- 分三次提交：R+K、H、I；随后更新基线（架构、访问控制中关于 HTTPS 与模型外发地址的条款）、`docs/deploy/README.md`、
  `docs/deploy/REFERENCE.md`，出 1.0.4 安装包。
- 本机演练：用本机局域网 IP 以 `--http` 全新安装（非本机地址，浏览器为非安全上下文）：登录、录入模型密钥、内网 http 假模型
  （对话与向量，不产生外部调用）、页面按钮启用知识库、上传与检索、访客页、平台重启后自动恢复；另做一次 HTTPS `--behind-proxy`
  回归。x86 实机运行仍待服务器验证。

## 5. 结果（2026-12-10，已实现）

- 提交：R+K `571c5799`，H `fa4415ee`，I `5eb29595`，演练中发现的修复见其后提交（http issuer 选择加入、知识启用服务延迟构建、容器 profile 标记、向量调用地址按根地址派生为 `/embeddings`）。
- 本机演练（arm64，`--http`，局域网 IP，浏览器 `isSecureContext=false`）：登录、HTTP 密钥警告、按钮启用（确认框 → “平台重启中…” → 已启用）、假向量模型（http 根地址）处理并发布、检索返回原文；`http://ragflow:9380/v1`、`http://platform:19444/v1` 解析被拒，`169.254.169.254` 在登记时被拒。
- 设计补充：向量模型以根地址保存，调用时派生 `…/embeddings`，安装事实保留保存的地址；容器内无法访问 Mac 局域网 IP，演练用 `host.docker.internal`。
- 未验证：x86 实机；内网 HTTPS（需受信任证书）；访客页的 HTTP 演练与对话模型探测的浏览器演练见交接报告。


## 补充（2026-12-11，用户决定）

全平台共用一个知识引擎，第二个及之后的组织也正式使用。知识库启用不再要求单租户：知识引擎和嵌入模型服务两个数据来源以及平台级外发策略归属“平台共享资源所有者”组织——已存在的平台级外发策略所属的组织，没有则取最早创建的已启用组织（`persistence/platform_owner.py`）；模型批准创建的平台策略使用同一规则。各组织的知识库权限与知识库本身仍按组织分别管理；没有已启用组织时仍拒绝启用。
