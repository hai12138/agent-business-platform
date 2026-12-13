# Windows 10/11 部署步骤（离线，Docker Desktop）

平台的镜像都是 Linux 容器。在 Windows 10/11 上由 **Docker Desktop（WSL2 后端）** 运行，安装脚本 `abp.ps1` 在专用的 WSL 发行版 `abp` 里执行同一个 `abp`，所有命令和参数与 [Linux 部署](README.md) 相同。默认安装到 `D:\abp`。

> Windows Server 不在支持范围。Docker Desktop 对大型企业有商业使用许可要求（员工超过 250 人或年收入超过 1000 万美元需要付费订阅），请先确认贵单位的许可情况。

## 0. 硬件建议

- 64 位 Windows 10（22H2）或 Windows 11，CPU 支持虚拟化并已在 BIOS 中开启。
- 内存建议 **32 GB**，其中给 WSL2 留 **16 GB**（至少 12 GB）；SSD；`D:` 盘空闲 100 GB 以上（安装包大小的 3 倍用于升级时的临时文件）。
- Docker Desktop 的磁盘镜像默认在 `C:`，请在安装后改到 `D:`（见第 4 步）。

## 1. 在能上网的电脑上下载（离线准备清单）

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

## 2. 启用 Windows 功能并安装 WSL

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

## 3. 安装 Docker Desktop

运行 `Docker Desktop Installer.exe`，选择 **WSL 2 backend**，安装完成后启动一次，跳过登录。在 **Settings** 里：

- General：勾选 **Start Docker Desktop when you sign in**；
- Resources → Advanced（WSL2 模式下没有此页时跳过）：**Disk image location** 改到 `D:\docker`。

## 4. 准备专用发行版 `abp`

脚本没有签名，用下面的方式运行（管理员 PowerShell，在 `abp.ps1` 所在目录）：

```powershell
powershell -ExecutionPolicy Bypass -File .\abp.ps1 prepare -RootFs D:\setup\ubuntu-22.04-wsl-amd64.rootfs.tar.gz
```

它把 rootfs 导入为发行版 `abp`（存放在 `D:\abp\wsl`），并写好 `/etc/wsl.conf`（默认用户 root；`/mnt` 自动挂载带 `metadata`，使 `chmod` 生效）。已经存在名为 `abp` 的发行版时会拒绝执行，不会自动删除。

然后打开 Docker Desktop → **Settings → Resources → WSL integration**，为 **abp** 打开开关，点 **Apply & restart**。

## 5. 检查环境

```powershell
powershell -ExecutionPolicy Bypass -File .\abp.ps1 check
```

检查项：管理员权限；WSL2；发行版 `abp`；其中的 `docker` 和 `docker compose`；Docker 可用内存 ≥ 12 GiB（建议 16 GiB）；`vm.max_map_count` ≥ 262144；端口未被占用；安装目录所在磁盘空间；`C:` 剩余空间。

内存或 `vm.max_map_count` 不够时，脚本会询问是否写入 `%UserProfile%\.wslconfig`（`memory=16GB`，`kernelCommandLine = sysctl.vm.max_map_count=262144`）。写入前会备份原文件，并保留其中其他设置。写入后执行：

```powershell
wsl --shutdown
```

再重启 Docker Desktop，重新运行 `check`。

## 6. 安装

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
- 所有参数和 Linux 一致，参数含义见 [部署步骤](README.md)；路径参数（安装包、证书、备份目录）可以直接写 Windows 路径。需要交互输入的内容不要在提示里输入 Windows 路径，请用参数给出。
- 第一次安装要在 `/mnt/d` 上解压和写入大量文件，比 Linux 慢，请耐心等待。

安装完成后，屏幕会打印访问地址。之后的命令可以用 `D:\abp\current\abp.ps1`，例如：

```powershell
powershell -ExecutionPolicy Bypass -File D:\abp\current\abp.ps1 admin-password      # 改管理员密码
```

## 7. 升级、补丁、回滚、备份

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

补丁包的基础版本必须与已安装版本一致，规则同 [Linux 部署](README.md)。

## 8. 防火墙、开机自启

- 从其他电脑访问时，需要在 Windows Defender 防火墙放行所选端口（以 443 和 80 为例，端口按实际填写）：

```powershell
New-NetFirewallRule -DisplayName "ABP HTTPS" -Direction Inbound -Protocol TCP -LocalPort 443 -Action Allow
New-NetFirewallRule -DisplayName "ABP HTTP" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```

- **开机自启**：Docker Desktop 在用户登录后才启动，平台容器随它恢复。机器重启后需要有用户登录（可设置自动登录，或使用单位允许的方式让该账号登录）；登录后等待 Docker Desktop 显示 Running，平台会在 1–2 分钟内恢复。

## 9. 常见问题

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
| 重启后访问不了 | 登录 Windows，等 Docker Desktop 启动完成（见第 8 步） |
