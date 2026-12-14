# CR-LOCAL-ONE-COMMAND：拉取代码后一条命令构建镜像并本地运行（含 Windows）（变更请求，已批准）

依据：用户 2026-12-14 提供的 Windows 本地启动排查记录（1.0.15 时期）：按首页 README 无法一键启动；`start-platform` 的示例配置是占位；
打包要求在 WSL 里另行克隆并安装 uv、打开 Docker 集成。用户要求：“windows系统拉取我们的git仓库代码后，可以有脚本进行打包镜像、运行镜像，本地化启动测试”。
用户选择：构建在 Windows 上直接进行，运行借用现有 WSL 发行版执行 `abp`；删除旧的 `start-platform`。本文只写相对路径。

## 方案

1. 打包脚本改为跨平台 Python：`tools/release/build_context.sh` 改写为 `tools/release/build_context.py`，`tools/release/build.sh` 的逻辑改写为
   `tools/release/build.py`；`build.sh` / `build.ps1` 只是调用 `build.py` 的薄封装。Windows 上直接用本机 Python ≥ 3.10、uv 与 Docker Desktop
   打包，不再经过 WSL。构建内容仍来自 `git archive`，不受 Windows 换行转换影响。
2. 新增本地构建类型 `build_bundle.py --kind local`：按本机架构构建平台、edge、browser-sandbox 镜像，内容取自当前工作区已跟踪文件
   （`git stash create` 生成的临时提交，未修改则用 HEAD；新文件需先 `git add`）；第三方镜像按锁定摘要拉取并打本地标签；输出一个不含镜像
   tar 的发布目录（`compose.yaml`、`abp`、`images.env` 等），版本号形如 `0.0.0-local.<UTC 时间>`。
3. `abp install|upgrade` 接受这种本地发布目录：镜像已在本机时跳过解包与 `docker load`，只核对镜像存在；新增 `abp stop` / `abp start`。
4. 根目录一条命令脚本 `local.ps1`（Windows，另有可双击的 `local.cmd`）与 `local.sh`（macOS / Linux）：
   `up`（检查环境 → 本地构建 → 首次以 HTTP 模式安装到本机 `http://localhost:8080`，之后按升级替换，数据保留）、`status`、`logs <服务>`、
   `down`、`reset`（删除本地测试数据，需输入确认词）。Windows 默认安装目录 `D:\abp-local`，运行时通过 `abp.ps1 -Distro <现有发行版>`
   在 WSL 里执行 `abp`，检查 Docker Desktop 的 WSL 集成并给出设置指引。
5. 删除 `start-platform.sh`、`start-platform.ps1`、`start-platform.cmd`、`tools/start_platform.py` 及其测试与示例配置，并清理引用。
6. 重写根目录 `README.md`：平台简介、本地测试（各系统前提与 `local` 命令）、打部署包（链接 `docs/deploy/BUILD.md`）、服务器部署
   （链接 `docs/deploy/README.md`）、开发验证命令、目录说明。更新 `BUILD.md` 中 Windows 打包部分（不再需要 WSL）。

## 不变的内容

部署包与补丁包格式、服务器部署方式、镜像内容。

## 验证

macOS 上实际执行 `local.sh up`（构建 + 安装 + 健康检查 + 改动后再次 `up` 升级）、`down`、`reset`；`local.ps1` / `build.ps1` 做语法检查与模拟测试；
打包脚本单元测试。Windows 上的实际运行由用户执行一次。

## 结果（实现）

- **打包改为跨平台 Python**：`tools/release/build_context.py`（`git archive` + `tarfile`、`uv export`、预编译文件与网关目录校验、wheel）、`tools/release/build.py`（检查 uv / docker / buildx / 磁盘 / 干净工作区，调用 `build_bundle.build`，写 `SHA256SUMS` 与 `部署步骤.md`）；
  `build.sh` 只是 `exec python3 build.py`，`tools/release/build.ps1` 直接用本机 `py -3` / `python` 运行（不再经过 WSL）。`build_context.sh` 已删除。
- **`build_bundle.py --kind local`**：取当前工作区已跟踪文件（有修改时用 `git stash create` 的提交，不动 stash 列表，否则 HEAD），构建平台 / edge / browser-sandbox 镜像（`abp-*:0.0.0-local.<UTC 时间>-<架构>`，加载进本机 Docker），第三方镜像本机没有时按锁定摘要拉取，
  运行镜像启动自检，输出不含镜像 tar 的发布目录（默认 `.local/release/local/`，每次替换），`images.env` 里 `ABP_KIND=local`（沿用现有的 `ABP_KIND` 字段，没有新增 `ABP_BUNDLE_KIND`）；只保留最近 2 个本地版本的镜像标签。
- **`abp`**：`install` / `upgrade` 接受本地发布目录（只核对镜像都在本机，不解包、不 `docker load`；备份、迁移、健康检查、自动回滚不变）；新增 `abp stop`、`abp start`、`abp destroy [--yes]`（输入 `DESTROY` 确认，只对该 compose 项目执行 `down -v`）。
  `abp` 本身不要求 root：只有写 `/etc/abp/home` 和 `/usr/local/bin/abp` 两处在没权限时只给出警告，本地运行把记录和命令链接指到安装目录里（`ABP_HOME_RECORD`、`ABP_BIN_LINK`），macOS 和 Linux 都不需要 sudo。
- **`local.ps1` / `local.cmd` / `local.sh`**：`up`、`status`、`logs`、`down`、`admin-password`、`reset`（输入 `RESET`）；`up` 首次安装（`--http --domain localhost --port-http 8080 --bind 127.0.0.1`，项目名 `abp-local`），之后升级；首次安装后生成随机管理员密码并经 `abp admin-password --stdin` 设置，打印并保存到安装目录的 `local-admin.txt`。
  Windows 经 `abp.ps1 -Local -Distro <发行版> -Project abp-local` 在现有 WSL 发行版里执行 `abp`：`-Local` 不要求管理员权限、不写 `%ProgramData%\abp\home`；检查 Docker Desktop 的 WSL 集成并给出设置路径。
- **删除**：`start-platform.sh/.ps1/.cmd`、`tools/start_platform.py` 及测试、`start-profile.example.json`。`tools/local_deploy.py`（旧的本机部署工具）仍引用旧启动器，未改动。
- **发现并修复**：RAGFlow 的两个入口脚本在 git 索引里是 100644（仓库 `core.fileMode=false`，此前的包靠工作区文件的可执行位），从全新克隆构建会得到起不来的 RAGFlow（`exec ./entrypoint.sh: permission denied`）；索引改为 100755，打包时也对 `ragflow/*.sh` 显式设置可执行位。
- 验证见 `.local/local-one-command-evidence/`（macOS：全新克隆 `./local.sh up` → 修改后再次 `up` 升级 → `status`/`logs`/`down`/再次 `up`/`abp start` → `reset`）。Windows 上的实际运行由用户执行一次。
