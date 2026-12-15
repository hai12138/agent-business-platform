# 部署步骤

一台服务器、一个安装包、一条命令。更多细节见 [部署参考](REFERENCE.md)。Windows 10/11 见本文的“Windows 10/11 部署”一节；制作安装包见 [BUILD.md](BUILD.md)。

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

**推理参数（业务分析助手使用最高推理）**：业务分析助手调用模型时一律打开该模型的最高推理，其他调用不带推理参数。**DeepSeek 官方和阿里百炼由平台内置的模型网关（LiteLLM）自动处理，不需要填写，页面也不显示这一项**；OpenAI 兼容（通用）、本地模型和自定义供应商的对话模型，在“高级设置”里有 **推理参数**，按它告诉网关该后端怎么打开最高推理。选厂商预设会自动填写：

| 厂商 / 预设 | 取值 | 发送的参数 |
|---|---|---|
| OpenAI 兼容（通用） | OpenAI 推理强度 | `reasoning_effort: "high"` |
| 本地模型（vLLM） | vLLM 模板 | `chat_template_kwargs: {enable_thinking: true}` |
| 本地模型（Ollama） | Ollama | `think: true` |
| 智谱 GLM / DeepSeek 兼容接入 | GLM / DeepSeek 兼容 | `thinking: {type: "enabled"}` |
| 不支持推理的模型 | 不支持推理 | 不发送；业务分析的产出质量可能下降（页面会提示） |

业务分析助手的输出格式不符合平台要求时，平台会带着问题清单自动再调用一次修正（多一次计费，最多一次）。开启推理时请求为流式，业务分析助手最长等待 600 秒，推理内容不保存、不展示。模型类型在新建表单里按模型 ID 自动识别（含 `embedding` 为文本向量，含 `rerank` 为重排，含 `vl` / `vision` 为视觉，其余为对话），可手动修改。连接测试按类型做一次最小调用（对话、向量、重排），失败时显示厂商返回的原因。

**模型调用方式**：所有模型调用（连接测试、业务分析助手、智能体对话、知识库向量与重排、意图识别等内部调用）都由平台内置的模型网关（LiteLLM，作为程序库运行，不是额外的容器，运行时不联网下载任何东西）发出。调用前平台仍按原规则检查地址：云端模型必须是 HTTPS 且解析结果全部为公网地址，本地模型必须落在批准的地址范围内；每次调用只发一次，不自动重试；API 密钥只在调用时解密并作为参数传入，不写日志。

**连接测试失败的原因**：页面先给出中文原因，其后显示模型服务返回的原文（已去除密钥、最长 300 字），例如：

| 提示 | 含义与处理 |
|---|---|
| API 密钥无效 | 密钥错误或无权限，重新填写密钥 |
| 模型不存在，或该模型不支持此类型的调用 | 检查模型 ID 和模型类型（例如把向量模型当作对话模型保存） |
| 请求参数被模型服务拒绝 | 参数、长度或内容策略问题，看后面的原文 |
| 模型服务限流，请稍后再试 | 稍后重试 |
| 模型服务内部错误 / 连接模型服务超时 | 服务方故障或网络慢；结果可能未知，不会自动重发 |
| 无法连接到模型服务 / 解析结果不符合安全规则 | 检查服务器网络、DNS 和模型地址 |

只有请求已经发出、又没有收到任何响应时才显示“结果未知”。

## 4. 启用知识库

知识引擎随平台自动准备好。在 **系统设置 → 模型配置** 里选中第 3 步添加的文本向量模型，点 **设为知识库向量模型**，确认后平台会重启约 1 分钟，页面恢复后显示“知识库向量模型：<名称>（已启用）”。启用后不能在页面上更换。多个组织时全平台共用一个知识引擎，归属最早创建的组织（各组织的知识库权限仍分别管理）。

启用后验证一次：新建知识库 → 上传一个小文档 → 等它处理完成 → 用检索测试搜一句文档里的话。

## 内网里的模型

模型在内网（私有化部署）时，在模型配置里把位置选 **本地**，地址填模型服务器的内网地址（如 `http://192.168.1.20:8000/v1`，OpenAI 兼容模型填到 `/v1` 为止）。不要填 Docker 内部地址（172.x），这类地址会被拒绝。**模型服务装在平台所在的这台服务器上时**，填 `http://host.docker.internal:11434/v1`（端口按实际，Ollama 默认 11434），并让它监听所有地址（Ollama：`OLLAMA_HOST=0.0.0.0`）；`127.0.0.1` / `localhost` 指的是平台容器自己，连不到宿主机上的服务（页面会给出提示）。其他机器上的模型服务填它的内网地址。模型 ID 可以带冒号，例如 `qwen3:8b`、`mimo-v2.6:9b`。内网用 HTTPS 时，模型服务的证书必须是受信任的。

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

## Windows 10/11 部署（WSL2 + Docker Desktop，离线）

平台的镜像都是 Linux 容器。在 Windows 10/11 上由 **Docker Desktop（WSL2 后端）** 运行，安装脚本 `abp.ps1` 在专用的 WSL 发行版 `abp` 里执行同一个 `abp`，所有命令和参数与上文 Linux 部署相同。默认安装到 `D:\abp`。

> Windows Server 不在支持范围。Docker Desktop 对大型企业有商业使用许可要求（员工超过 250 人或年收入超过 1000 万美元需要付费订阅），请先确认贵单位的许可情况。

> **安装包要求**：Windows 上第一次安装必须用 **1.0.14 或更高版本的全量包**（包含 `abp.ps1` 和 `abp` 对 Docker Desktop 的兼容修正，提交 `02584bb9` 之后构建）。更早的全量包（如 1.0.5）不能用于首次安装。全量包和补丁包的制作见 [BUILD.md](BUILD.md)（含在 Windows 的 WSL 里构建）。

### W0. 硬件建议

- 64 位 Windows 10（22H2）或 Windows 11，CPU 支持虚拟化并已在 BIOS 中开启。
- 内存建议 **32 GB**，其中给 WSL2 留 **16 GB**（至少 12 GB）；SSD；`D:` 盘空闲 100 GB 以上（安装包大小的 3 倍用于升级时的临时文件）。
- Docker Desktop 的磁盘镜像默认在 `C:`，请在安装后改到 `D:`（见 W3）。

### W1. 在能上网的电脑上下载（离线准备清单）

| 文件 | 来源 |
|---|---|
| WSL 离线安装包 `wsl.<版本>.x64.msi`（ARM 电脑用 arm64 版本） | GitHub 项目 microsoft/WSL 的 Releases 页面 |
| Ubuntu 22.04 的 WSL rootfs（`*.rootfs.tar.gz`） | Canonical 的 cloud-images 网站 WSL 目录 |
| Docker Desktop 离线安装程序 `Docker Desktop Installer.exe` | Docker 官网 |
| 平台安装包 `abp-full-<版本>-amd64.tar` 和 `SHA256SUMS` | 平台发布方 |

把它们和平台安装包里的 `abp.ps1`（在 tar 里，也可由 `tar -xf <安装包> abp.ps1` 取出）拷到目标机器，例如 `D:\setup\`。校验安装包：

```powershell
Get-FileHash D:\setup\abp-full-1.0.5-amd64.tar -Algorithm SHA256     # 与 SHA256SUMS 里的值一致
```

### W2. 启用 Windows 功能并安装 WSL

用 **管理员 PowerShell**：

```powershell
dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
Restart-Computer
```

重启后安装 WSL 离线包并设为 WSL2：

```powershell
msiexec /i D:\setup\wsl.<版本>.x64.msi /qn
wsl --set-default-version 2
```

### W3. 安装 Docker Desktop

运行 `Docker Desktop Installer.exe`，选择 **WSL 2 backend**，安装完成后启动一次，跳过登录。在 **Settings** 里：

- General：勾选 **Start Docker Desktop when you sign in**；
- Resources → Advanced（WSL2 模式下没有此页时跳过）：**Disk image location** 改到 `D:\docker`。

### W4. 准备专用发行版 `abp`

脚本没有签名，用下面的方式运行（管理员 PowerShell，在 `abp.ps1` 所在目录）：

```powershell
powershell -ExecutionPolicy Bypass -File .\abp.ps1 prepare -RootFs D:\setup\ubuntu-22.04-wsl-amd64.rootfs.tar.gz
```

它把 rootfs 导入为发行版 `abp`（存放在 `D:\abp\wsl`），并写好 `/etc/wsl.conf`（默认用户 root；`/mnt` 自动挂载带 `metadata`，使 `chmod` 生效）。已经存在名为 `abp` 的发行版时会拒绝执行，不会自动删除。

然后打开 Docker Desktop → **Settings → Resources → WSL integration**，为 **abp** 打开开关，点 **Apply & restart**。

### W5. 检查环境

```powershell
powershell -ExecutionPolicy Bypass -File .\abp.ps1 check
```

检查项：管理员权限；WSL2；发行版 `abp`；其中的 `docker` 和 `docker compose`；Docker 可用内存 ≥ 12 GiB（建议 16 GiB）；`vm.max_map_count` ≥ 262144；端口未被占用；安装目录所在磁盘空间；`C:` 剩余空间。

内存或 `vm.max_map_count` 不够时，脚本会询问是否写入 `%UserProfile%\.wslconfig`（`memory=16GB`，`kernelCommandLine = sysctl.vm.max_map_count=262144`）。写入前会备份原文件，并保留其中其他设置。写入后执行：

```powershell
wsl --shutdown
```

再重启 Docker Desktop，重新运行 `check`。

### W6. 安装

```powershell
# 有域名和证书文件（证书用 --cert/--key 给出 Windows 路径，脚本会自动转换）
powershell -ExecutionPolicy Bypass -File .\abp.ps1 install D:\setup\abp-full-1.0.5-amd64.tar --domain ai.example.com --tls file --cert D:\setup\cert.pem --key D:\setup\key.pem

# 没有域名和证书、只在可信内网里用：HTTP 方式
powershell -ExecutionPolicy Bypass -File .\abp.ps1 install D:\setup\abp-full-1.0.5-amd64.tar --http --domain 192.168.1.10

# 前面已有 Nginx / IIS 反向代理
powershell -ExecutionPolicy Bypass -File .\abp.ps1 install D:\setup\abp-full-1.0.5-amd64.tar --behind-proxy --domain ai.example.com
```

- 默认安装到 `D:\abp`；换目录用 `-InstallDir E:\abp`。安装目录记录在 `%ProgramData%\abp\home`，之后的命令自动沿用。
- 安装目录会去掉继承的权限，只保留 Administrators、SYSTEM 和当前用户。
- 所有参数和 Linux 一致，参数含义见上文各节；路径参数（安装包、证书、备份目录）可以直接写 Windows 路径。需要交互输入的内容不要在提示里输入 Windows 路径，请用参数给出。
- 第一次安装要在 `/mnt/d` 上解压和写入大量文件，比 Linux 慢，请耐心等待。

安装完成后，屏幕会打印访问地址。之后的命令可以用 `D:\abp\current\abp.ps1`，例如：

```powershell
powershell -ExecutionPolicy Bypass -File D:\abp\current\abp.ps1 admin-password      # 改管理员密码
```

### W7. 升级、补丁、回滚、备份

| 要做的事 | 命令（在 `abp.ps1` 前加 `powershell -ExecutionPolicy Bypass -File`） |
|---|---|
| 升级或打补丁 | `.\abp.ps1 upgrade D:\setup\abp-patch-<版本>-amd64.tar`（使用新安装包里的 `abp.ps1`） |
| 回到上一个版本 | `.\abp.ps1 rollback` |
| 状态 / 日志 | `.\abp.ps1 status` / `.\abp.ps1 logs platform --tail 100` |
| 备份 | `.\abp.ps1 backup --offline` |
| 恢复备份 | `.\abp.ps1 restore D:\abp\backups\<时间>` |
| 更换证书 | `.\abp.ps1 cert D:\setup\new-cert.pem D:\setup\new-key.pem` |
| 清理旧版本 | `.\abp.ps1 prune` |
| 启用知识库 | `.\abp.ps1 knowledge enable --admin <登录名> --embedding-model <模型名>` |

补丁包的基础版本必须与已安装版本一致，规则同上文 Linux 部分。

### W8. 防火墙、开机自启

- 从其他电脑访问时，需要在 Windows Defender 防火墙放行所选端口（以 443 和 80 为例，端口按实际填写）：

```powershell
New-NetFirewallRule -DisplayName "ABP HTTPS" -Direction Inbound -Protocol TCP -LocalPort 443 -Action Allow
New-NetFirewallRule -DisplayName "ABP HTTP" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```

- **开机自启**：Docker Desktop 在用户登录后才启动，平台容器随它恢复。机器重启后需要有用户登录（可设置自动登录，或使用单位允许的方式让该账号登录）；登录后等待 Docker Desktop 显示 Running，平台会在 1–2 分钟内恢复。

### W9. 常见问题

| 现象 | 处理 |
|---|---|
| `check` 提示发行版 abp 里不能使用 docker | 启动 Docker Desktop，并在 Settings → Resources → WSL integration 为 abp 打开集成，Apply & restart |
| 提示需要管理员权限 | 右键 PowerShell，选择“以管理员身份运行” |
| 脚本无法运行 / 提示未签名 | 用 `powershell -ExecutionPolicy Bypass -File .\abp.ps1 …` 运行 |
| Docker 可用内存不足 | 按提示写入 `.wslconfig`，`wsl --shutdown` 后重启 Docker Desktop |
| `vm.max_map_count` 太小（知识库引擎起不来） | 同上；也可手动在 `.wslconfig` 的 `[wsl2]` 下加 `kernelCommandLine = sysctl.vm.max_map_count=262144` |
| 端口被占用（常见是 IIS 占用 80/443） | 停止占用的程序，或安装时用 `--port-https` / `--port-http` 换端口 |
| 找不到磁盘 D: | 用 `-InstallDir C:\abp` 指定其他目录 |
| `C:` 空间不足 | 把 Docker Desktop 的磁盘镜像位置改到 `D:`（Settings → Resources） |
| 安装很慢 | 首次在 `/mnt/d` 上写入大量文件较慢，属正常；确认杀毒软件没有逐个扫描安装目录 |
| 重启后访问不了 | 登录 Windows，等 Docker Desktop 启动完成（见 W8） |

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
