# 部署步骤

一台服务器、一个安装包、一条命令。更多细节见 [部署参考](REFERENCE.md)。Windows 10/11 上用 Docker Desktop 部署，见 [Windows 部署步骤](WINDOWS.md)。

## 0. 准备

- **服务器**：Linux，x86_64；建议 8 核、32 GB 内存、200 GB 磁盘。
- **Docker**：Docker Engine 和 compose 插件，`docker compose version` 显示 2.24 或更高。
- **域名**：一个解析到服务器的域名，例如 `ai.example.com`；防火墙开放 443。
- **证书**，二选一：
  - 有证书文件：准备好 `cert.pem`、`key.pem`；
  - 没有证书文件：服务器能访问公网，并同时开放 80 端口，安装时自动申请。
- **安装包**：把 `abp-full-1.0.5-amd64.tar` 和 `SHA256SUMS` 上传到服务器的同一个目录。

## 1. 安装

```sh
sha256sum -c SHA256SUMS --ignore-missing        # 应显示 OK
tar -xf abp-full-1.0.5-amd64.tar abp

# 有证书文件
sudo sh ./abp install abp-full-1.0.5-amd64.tar --domain ai.example.com --tls file --cert cert.pem --key key.pem
# 或：自动申请证书
sudo sh ./abp install abp-full-1.0.5-amd64.tar --domain ai.example.com --tls acme --email you@example.com
```

几分钟后屏幕会打印访问地址。安装目录默认是 `/opt/abp`；要装到别的目录，在命令前加目录，例如 `sudo ABP_HOME=/data/abp sh ./abp install …`。安装会记住这个目录并创建 `abp` 命令，之后所有命令都是 `sudo abp …`，不用再写目录。如果提示 `sudo: abp: command not found`（部分 CentOS / RHEL 系统），改用 `sudo /usr/local/bin/abp …`。

数据库和知识库数据在 Docker 数据目录，默认 `/var/lib/docker`；要放到别的磁盘，安装平台前在 `/etc/docker/daemon.json` 设置 `data-root`。

## 2. 改管理员密码并登录

```sh
sudo abp admin-password      # 输入两次新密码
```

用浏览器打开 `https://ai.example.com`，用 `admin` 和新密码登录。

## 3. 配置模型

在平台里打开 **系统设置 → 模型配置**：
- 添加对话模型并填写 API 密钥，智能体才能回答；
- 再添加一个 **文本向量** 模型并填写 API 密钥，第 4 步要用它。

添加模型只需填写配置和 API 密钥，点 **测试连接** 通过即可使用：保存模型时平台自动记录使用批准（固定解析到的地址、对话/分析/智能体用途都可用、不设到期）。表单里的“费用统计（可选）”只用于统计费用，不填则按 0 记录、仍统计词元用量。模型列表中选中模型后可 **删除**：API 密钥被销毁，历史对话和用量记录保留；被智能体使用、作为默认模型或知识库向量模型的模型不能删除。

**推理参数（业务分析助手使用最高推理）**：对话模型的“高级设置”里有 **推理参数**，业务分析助手调用该模型时按它打开最高推理（连接测试也按它发送）；智能体对话等其他调用不带推理参数。选厂商预设会自动填写：

| 厂商 / 预设 | 取值 | 发送的参数 |
|---|---|---|
| 阿里百炼（通义千问，兼容模式根地址） | 通义千问 | `enable_thinking: true` |
| OpenAI 兼容（通用） | OpenAI 推理强度 | `reasoning_effort: "high"` |
| 本地模型（vLLM） | vLLM 模板 | `chat_template_kwargs: {enable_thinking: true}` |
| 本地模型（Ollama） | Ollama | `think: true` |
| 智谱 GLM / DeepSeek 兼容接入 | GLM / DeepSeek 兼容 | `thinking: {type: "enabled"}` |
| 不支持推理的模型 | 不支持推理 | 不发送；业务分析的产出质量可能下降（页面会提示） |

业务分析助手的输出格式不符合平台要求时，平台会带着问题清单自动再调用一次修正（多一次计费，最多一次）。DeepSeek 官方接口固定使用最高推理，不需要填写。开启推理时请求为流式，业务分析助手最长等待 600 秒，推理内容不保存、不展示。阿里百炼的对话模型走 OpenAI 兼容方式，可用于业务分析助手；向量、重排、视觉模型保持原来的方式。

**Linux 服务器上的隔离校验**：DeepSeek 官方接口的调用在一个没有网络的隔离容器（`dsh-sandbox`）里组装请求。启动前平台检查该容器里只有回环网卡、没有路由、没有非回环 IPv6；检查不通过时调用会明确失败（“当前服务器不支持该模型的隔离校验”），不会改用直连。

## 4. 启用知识库

知识引擎随平台自动准备好。在 **系统设置 → 模型配置** 里选中第 3 步添加的文本向量模型，点 **设为知识库向量模型**，确认后平台会重启约 1 分钟，页面恢复后显示“知识库向量模型：<名称>（已启用）”。启用后不能在页面上更换。多个组织时全平台共用一个知识引擎，归属最早创建的组织（各组织的知识库权限仍分别管理）。

启用后验证一次：新建知识库 → 上传一个小文档 → 等它处理完成 → 用检索测试搜一句文档里的话。

## 内网里的模型

模型在内网（私有化部署）时，在模型配置里把位置选 **本地**，地址填模型服务器的内网地址（如 `http://192.168.1.20:8000/v1`，OpenAI 兼容模型填到 `/v1` 为止）。不要填 `127.0.0.1`，也不要填 Docker 内部地址（172.x），这类地址会被拒绝。内网用 HTTPS 时，模型服务的证书必须是受信任的。

智能体对话要求模型服务提供 OpenAI 兼容的 `/chat/completions`，并支持流式输出、`stream_options.include_usage` 和函数调用（tools）。vLLM 需开启工具调用（`--enable-auto-tool-choice` 及对应的 `--tool-call-parser`）；Ollama 需选用支持工具调用的模型。阿里百炼的对话模型在“模型配置”里选 “OpenAI-compatible”，地址填 `https://dashscope.aliyuncs.com/compatible-mode/v1`。

## 服务器已有 Nginx 时

如果服务器上的 Nginx 已经占用 443 并管理多个域名，让平台只在本机监听，由 Nginx 转发：

```sh
sudo sh ./abp install abp-full-1.0.5-amd64.tar --domain ai.example.com --behind-proxy
```

平台只监听 `127.0.0.1:8443`，访问地址是 `https://ai.example.com`（不带端口）。这个域名的证书在 Nginx 里配置，不用交给 abp。在 Nginx 里新增（域名、证书路径换成自己的）：

```nginx
server {
    listen 443 ssl;
    server_name ai.example.com;
    ssl_certificate     /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    client_max_body_size 200m;

    location / {
        proxy_pass https://127.0.0.1:8443;
        proxy_ssl_server_name on;
        proxy_ssl_name $host;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-Host $host;
        proxy_buffering off;
        proxy_read_timeout 600s;
        proxy_send_timeout 600s;
    }
}
```

然后 `sudo nginx -t && sudo nginx -s reload`，再用浏览器打开 `https://ai.example.com`。

## 没有域名 / 离线内网：HTTP 方式

没有域名和证书、只在可信内网里用时，可以用 HTTP 方式安装：

```sh
sudo sh ./abp install abp-full-1.0.5-amd64.tar --http --domain 192.168.1.10
# 可选：--port-http 8080 指定端口（默认 80）
```

`--domain` 填服务器的 IP 或内网名，用 `http://<地址>` 访问。**登录密码、令牌和模型密钥都会以明文在网络中传输**，只用于可信内网；`--http` 不能和 `--tls`、`--cert`、`--key`、`--email`、`--behind-proxy` 一起用。

## 日常维护

| 要做的事 | 命令 |
|---|---|
| 查看状态 | `sudo abp status` |
| 升级到新版本 | `sudo abp upgrade <新安装包.tar>`（完整包或补丁包） |
| 回到上一个版本 | `sudo abp rollback` |
| 备份 | `sudo abp backup --offline` |
| 恢复备份 | `sudo abp restore <安装目录>/backups/<时间>` |
| 更换证书 | `sudo abp cert 新cert.pem 新key.pem` |
| 查看日志 | `sudo abp logs platform --tail 100` |

- **从 1.0.4 升级到 1.0.5**：用 1.0.5 完整包（`sudo abp upgrade abp-full-1.0.5-<架构>.tar`）。1.0.5 之后的版本提供补丁包，基础版本为上一个完整包的版本。
- **升级**：升级前会先停服务并自动备份，升级失败会自动回到旧版本。升级期间平台暂停几分钟。
- **补丁包**（`abp-patch-<版本>-<架构>.tar`，通常只有几十到一百多 MB）：只包含相对上一个版本变化的镜像层，用法相同：`sudo abp upgrade abp-patch-<版本>-<架构>.tar`。前提是服务器当前安装的版本正是补丁的基础版本（补丁说明里写明）；否则（跨版本、第三方组件有变化、镜像被改动过）命令会提示“需要全量包”，并且不做任何改动，请改用完整包。组装镜像需要临时磁盘空间，约为平台镜像大小的 3 倍（在安装目录的 `tmp/` 下）。首次安装、跨版本升级仍使用完整包。
- **回滚、恢复**：会丢失之后写入的数据，命令会要求再次确认。
- **备份范围**：备份不包含知识库里上传的原文件，原文件的备份方法见 [部署参考](REFERENCE.md) 第 8 节。备份目录要另存到安全的地方。

## 出问题时

1. 先运行 `sudo abp status`，看哪个服务不正常。
2. 再运行 `sudo abp logs <服务名> --tail 200`。
3. 把这两条命令的输出发给我。
