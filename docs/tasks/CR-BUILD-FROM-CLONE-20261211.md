# CR-BUILD-FROM-CLONE：拉取代码后一条命令打全量包和补丁包（含 Windows WSL）（变更请求，已批准）

依据：用户 2026-12-11：“给一个将代码拉取到本地后，可以直接执行的打全量包和升级包的脚本和说明就好，后续会在windows系统拉取全量代码，
本地进行构建，统一放到我们之前的部署文档和打包文档中吧”。用户选择：预编译程序文件“提交进仓库”；Windows 上“在 WSL 里构建”。
本文只写相对路径。

## 1. 现状

`tools/release/build_context.sh` 从 `.local/` 复制几项已校验的预编译文件（网关、智能体会话宿主、DeepSeek 模型宿主、
营业时间计算用的 Python wheel），全新拉取的代码没有 `.local/`，无法打包。

## 2. 方案

1. 预编译程序文件提交进仓库 `infra/deploy/artifacts/`：网关目录（含许可证与来源说明）、`agent-session/agent-host.mjs` 与
   `deny-network.sb`、`model-host/model-host.mjs`。`.gitattributes` 标为二进制，打包时按 `infra/deploy/artifacts.lock.json`
   的 SHA-256 校验，不一致即拒绝打包。来源与构建方式不变（仍是 DEPENDENCY_BASELINE 中尚未可复现构建的已知差距）。
2. Python wheel（`opening_hours_py` 两种架构、`pytz`）是 PyPI 公开包，不提交：打包时从 PyPI 下载到 `.local/build-cache/`，
   按锁定的 SHA-256 校验；已有缓存且校验通过则不再下载。
3. 一条命令打包 `tools/release/build.sh`：
   - `build.sh full <版本> [--arch amd64|arm64|all]`
   - `build.sh patch <版本> --base <同架构全量包.tar> [--arch amd64|arm64]`
   默认架构为本机架构；输出到 `.local/release/<版本>/`，同时生成 `SHA256SUMS` 和 `部署步骤.md`。开始前检查：
   打包路径无未提交修改、docker 与 buildx、uv、python3、磁盘空间。
4. Windows：在 WSL 的 Ubuntu 里 `git clone` 并执行 `build.sh`（不要在 Windows 目录里克隆，换行转换会破坏校验）。
   `tools/release/build.ps1` 从 PowerShell 调用 WSL 里的 `build.sh`，参数原样转发。
5. 文档统一：Windows 部署并入 `docs/deploy/README.md`，打包（含 Windows WSL 构建）并入 `docs/deploy/BUILD.md`，
   删除单独的 `docs/deploy/WINDOWS.md` 并更新引用。

## 3. 不变的内容

安装包与补丁包的格式和内容、镜像构建方式、已有的 `build_bundle.py` 参数。

## 4. 验证

从一个全新克隆（不含 `.local/`）用 `build.sh` 打一个 arm64 补丁包（基础为 1.0.5 全量包），磁盘允许时再打一个 arm64 全量包；
核对镜像中的预编译文件与锁定哈希一致。Windows/WSL 上的实际构建需用户执行一次。
