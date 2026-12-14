<!--full-->
# @VERSION@ 全量包安装（首次安装 / 跨版本升级）

文件：`abp-full-@VERSION@-<架构>.tar`（架构：@ARCHS@）和 `SHA256SUMS`。x86 服务器用 amd64，ARM 服务器用 arm64。完整说明见部署文档 `docs/deploy/README.md`。

## Linux 服务器

```sh
# 上传安装包和 SHA256SUMS 到服务器同一目录
sha256sum -c SHA256SUMS --ignore-missing        # 应显示 OK
tar -xf abp-full-@VERSION@-@ARCH@.tar abp          # 使用安装包自带的 abp
# 有域名和证书文件
sudo sh ./abp install abp-full-@VERSION@-@ARCH@.tar --domain ai.example.com --tls file --cert cert.pem --key key.pem
# 或：没有域名、只在可信内网里用（HTTP）
sudo sh ./abp install abp-full-@VERSION@-@ARCH@.tar --http --domain 192.168.1.10
```

已经安装过的服务器（包括以 1.0.5 等旧全量包为基础、装过补丁的）升级到这个版本：`sudo sh ./abp upgrade abp-full-@VERSION@-@ARCH@.tar`；升级前会停服务并自动备份，失败自动回滚。之后的补丁以这个全量包为基础。

## Windows 10/11（Docker Desktop，WSL2）

先按部署文档的 Windows 一节准备好 WSL 发行版 `abp` 和 Docker Desktop，再在管理员 PowerShell 里：

```powershell
Get-FileHash .\abp-full-@VERSION@-amd64.tar -Algorithm SHA256         # 与 SHA256SUMS 一致
tar -xf .\abp-full-@VERSION@-amd64.tar abp.ps1
powershell -ExecutionPolicy Bypass -File .\abp.ps1 check
powershell -ExecutionPolicy Bypass -File .\abp.ps1 install .\abp-full-@VERSION@-amd64.tar --http --domain 192.168.1.10
```

- 全量包要保留：之后的补丁包以它为基础。
<!--/full-->
<!--patch-->
# @VERSION@ 补丁升级（基础版本 @BASE@）

<!--onbase-->前提：服务器当前运行 @BASE@，或任何以 @BASE@ 为基础的补丁版本（`sudo abp status` 里的 release）；<!--/onbase--><!--oninstalled-->前提：**服务器当前运行 @INSTALLED@**（基础版本 @BASE@；`sudo abp status` 里的 release）。这个补丁只含相对 @INSTALLED@ 镜像新增的层，不能装在其他版本上；<!--/oninstalled-->安装目录所在磁盘有约 3 GB 空闲（组装镜像的临时文件，在 `<安装目录>/tmp`）。补丁只含变化的镜像层（几 MB）；升级前会停服务并自动备份，失败自动回滚。

## Linux 服务器

```sh
# 上传 abp-patch-@VERSION@-<架构>.tar 和 SHA256SUMS 到服务器同一目录（x86 服务器用 amd64）
sha256sum -c SHA256SUMS --ignore-missing
tar -xf abp-patch-@VERSION@-@ARCH@.tar abp          # 使用补丁自带的 abp
sudo sh ./abp upgrade abp-patch-@VERSION@-@ARCH@.tar
sudo abp status
```

## Windows 10/11

```powershell
tar -xf .\abp-patch-@VERSION@-amd64.tar abp.ps1
powershell -ExecutionPolicy Bypass -File .\abp.ps1 upgrade .\abp-patch-@VERSION@-amd64.tar
```

- 如果提示“需要全量包”，说明服务器不是 <!--onbase-->@BASE@ 版本线<!--/onbase--><!--oninstalled-->@INSTALLED@<!--/oninstalled-->或镜像被改动过，请改用全量包。
- 回滚：`sudo abp rollback`（Windows：`abp.ps1 rollback`）。
<!--/patch-->
