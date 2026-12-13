# CR-DEPLOY-WINDOWS：Windows 10/11 离线 Docker 部署（变更请求，已批准）

依据：用户 2026-12-11：“部署方式帮我再添加一份，windows系统的docker部署和脚本，默认安装到D:/abp/”。
用户选择：方案 A（PowerShell 入口复用现有 `abp`）、目标 Windows 10/11（Docker Desktop，WSL2 后端）、安装时完全离线。
本文只写相对路径。

## 1. 约束

- 平台镜像都是 Linux 容器；Windows 10/11 上由 Docker Desktop 的 WSL2 后端运行。Windows Server 不在本次范围。
- 现有 `infra/deploy/abp` 是 POSIX sh 脚本，只依赖 docker、compose 插件和 coreutils；数据在 Docker 卷里，
  安装目录只放配置、发布、备份和日志。
- 安装机完全离线：WSL、Linux 发行版、Docker Desktop 都要用事先下载的离线文件安装。

## 2. 方案

1. 新增 `infra/deploy/abp.ps1`（随全量包和补丁包一起发布，放在包的顶层，与 `abp` 并列）。它在专用的 WSL 发行版
   `abp` 里以 root 执行同一个 `abp`，安装、升级、补丁、回滚、备份、状态等命令和参数与 Linux 一致。
   - 默认安装目录 `D:\abp`（WSL 内 `/mnt/d/abp`），可用 `-InstallDir` 指定；安装目录记录在
     `%ProgramData%\abp\home`，之后的命令自动沿用。
   - Windows 路径参数（安装包、证书、备份目录）自动转换为 WSL 路径。
2. `abp.ps1 prepare -RootFs <Ubuntu WSL rootfs.tar.gz>`：离线导入专用发行版 `abp`（存放在 `<安装目录>\wsl`），
   写入 `/etc/wsl.conf`（默认用户 root；`/mnt` 自动挂载启用 `metadata`，使 chmod 生效）。之后在 Docker Desktop
   “Resources → WSL integration”中为 `abp` 打开集成。
3. 安装前检查（`abp.ps1 check`，install 时也会自动执行）：管理员权限；WSL2 可用；发行版 `abp` 存在；在其中能执行
   `docker version` 和 `docker compose version`；Docker 可用内存 ≥ 12 GiB（建议 16 GiB）；`vm.max_map_count` ≥
   262144；所需端口未被占用；安装目录所在磁盘剩余空间足够。不满足时给出具体处理办法。内存和 `vm.max_map_count`
   可经确认后写入 `%UserProfile%\.wslconfig`（`memory=`、`kernelCommandLine = sysctl.vm.max_map_count=262144`），
   需要执行 `wsl --shutdown` 并重启 Docker Desktop 才生效。
4. 安装目录访问控制：用 `icacls` 去掉继承，只保留 Administrators、SYSTEM 和当前安装用户（Docker Desktop 以该用户
   读取挂载的配置文件）的完全控制权限。
5. `abp` 的通用修正（Linux 行为不变）：compose 的 `-f` 和发布目录使用 `current` 解析后的实际发布目录
   `releases/<版本>`，不依赖 Docker Desktop 跟随 `current` 链接。
6. 新增文档 `docs/deploy/WINDOWS.md`（与 `README.md` 同级）：硬件建议；离线准备清单（Windows 功能、WSL 离线安装包、
   Ubuntu WSL rootfs、Docker Desktop 离线安装程序、平台全量包）；按步骤安装；升级、补丁、回滚；开机自启
   （Docker Desktop 需要“登录时启动”，机器重启后需用户登录）；Docker Desktop 磁盘镜像建议放在 D 盘；
   常见问题。注明 Docker Desktop 的商业使用许可要求。

## 3. 不变的内容

Linux 部署方式、安装包与补丁包格式、镜像内容、平台配置与安全规则。

## 4. 验证

- 本地没有 Windows 环境：`abp.ps1` 只能做语法检查和路径转换等逻辑的脚本测试；`abp` 的修正用现有部署测试覆盖。
- 实际安装需用户在 Windows 10/11 机器上按 `WINDOWS.md` 完成一次，结果反馈后修正。
