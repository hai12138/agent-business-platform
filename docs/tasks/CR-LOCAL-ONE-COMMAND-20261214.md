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
