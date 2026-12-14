# 本地打部署包

本文说明在开发机上打离线部署包：**全量包**（首次安装、跨基础版本升级）和**补丁包**（只含变化的镜像层，日常更新）。服务器上的安装与升级见 [README.md](README.md)，命令与原理细节见 [REFERENCE.md](REFERENCE.md)。

`git clone` 之后，**一条命令**就能打包，不需要手工复制任何文件：

```sh
tools/release/build.sh full 1.0.15 --arch all                                  # 全量包（amd64 和 arm64）
tools/release/build.sh patch 1.0.15 --base <基础全量包.tar>                      # 补丁包
```

Windows 上直接在 PowerShell 里用 `tools\release\build.ps1`（见下文，不需要 WSL）。

## 1. 准备

打包只取**已提交**的代码（`git archive HEAD`）；DSH、网关等预编译程序文件已经提交在仓库的 `infra/deploy/artifacts/` 里，Python wheel 在打包时从 PyPI 下载并校验，所以拉取代码后就能打包。

### macOS / Linux

- `git`、`python3`（3.10 或更高）、`uv`（导出锁定的 Python 依赖，安装见 uv 官方文档）；
- Docker 和 `docker buildx`。构建使用固定时间戳（`SOURCE_DATE_EPOCH` + `rewrite-timestamp=true`），需要支持该选项的 buildx（已验证 buildx 0.37.2 / BuildKit 0.33.1）；
- 打另一种架构的包（如在 ARM 机器上打 amd64）需要 Docker 的跨架构构建支持（Docker Desktop 自带）；
- **网络**：构建时要拉取基础镜像（Python、Node、Caddy），下载 wheel（PyPI）。全量包还要按 `infra/deploy/release-images.lock.json` 里的摘要拉取第三方镜像（PostgreSQL、Keycloak、Flowable、RAGFlow、Elasticsearch、MySQL、MinIO、NATS、Kvrocks）；
- **磁盘**：全量包输出目录所在磁盘至少 15 GB 空闲（每个包约 3 GB，临时目录 `<输出目录>/work-<版本>-<架构>/` 再占几 GB，成功后自动删除）；补丁包至少 5 GB。

```sh
git clone <仓库地址> agent-business-platform && cd agent-business-platform
git checkout <要发布的提交或标签>
```

### Windows 10/11（直接在 Windows 上构建，不需要 WSL）

1. 安装 Docker Desktop（WSL2 后端）、Python 3.10 或更高（`py -3` 或 `python` 能运行）、`uv`（例如 `pip install uv`）、`git`；
2. 用 `git clone` 克隆到任意 Windows 目录（构建内容取自 `git archive`，不受换行转换设置影响）；
3. 在仓库根目录的 PowerShell 里：

```powershell
.\tools\release\build.ps1 full 1.0.15 --arch all
.\tools\release\build.ps1 patch 1.0.15 --base D:\bundles\abp-full-1.0.14-amd64.tar --arch amd64
powershell -ExecutionPolicy Bypass -File .\tools\release\build.ps1 full 1.0.15      # 脚本未签名时
```

`build.ps1` 用本机 Python 运行 `tools/release/build.py`，参数原样转发；输出默认在 `.\.local\release\<版本>\`。也可以直接运行 `py -3 tools\release\build.py full 1.0.15`。

## 2. 一条命令打包

```sh
tools/release/build.sh full  <版本> [--arch amd64|arm64|all] [--out 目录]
tools/release/build.sh patch <版本> --base <全量包.tar> [--arch amd64|arm64] [--out 目录]
tools/release/build.sh patch <版本> --base-info <基础清单.json> [--out 目录]     # 见“没有基础全量包时”
```

- 默认架构是本机架构（补丁取基础包的架构，两者必须一致）；`--arch all` 只用于全量包，在同一个输出目录里打两个包，共用一个 `SHA256SUMS`。
- 默认输出目录 `.local/release/<版本>/`，里面是 `abp-<种类>-<版本>-<架构>.tar`、`SHA256SUMS` 和 `部署步骤.md`（Linux 和 Windows 的安装/升级命令，由 `tools/release/deploy-steps.template.md` 生成）。
- 开始前会检查：在 git 克隆里、打包路径没有未提交修改、`docker info`、`docker buildx`、`uv`、Python（≥ 3.10）、磁盘空间；补丁还会检查基础包（架构、版本顺序、第三方镜像是否变化），这些检查由 `build.py` 和 `build_bundle.py` 完成。打包逻辑是跨平台的 Python（`tools/release/build.py`、`build_context.py`、`build_bundle.py`），`build.sh`、`build.ps1` 只是调用它。
- **补丁的基础全量包从哪里来**：补丁只适用于由这个全量包（或以它为基础的补丁）装出来的服务器。所以**每个发布过的全量包都要保留**（连同 `SHA256SUMS`），以后打补丁时用 `--base` 指向它。别人手里没有这个全量包时，只能重新打一个全量包作为新的基础。
- **预编译文件**：`infra/deploy/artifacts/`（网关、智能体会话宿主、DeepSeek 模型宿主）随代码提交，打包时按 `infra/deploy/artifacts.lock.json` 的 SHA-256 校验，不一致就拒绝。营业时间计算用的三个 wheel 从 PyPI 下载到 `.local/build-cache/wheels/` 并按锁定的 SHA-256 校验，校验通过的缓存会重复使用。
- **离线打包**：把三个 wheel 文件（文件名与 `artifacts.lock.json` 里一致）放进一个目录，`ABP_WHEEL_DIR=<目录> tools/release/build.sh …`。第三方镜像和基础镜像也要事先拉到本机 Docker。
- **验证产物**：`cd <输出目录> && sha256sum -c SHA256SUMS`（macOS 用 `shasum -a 256 -c SHA256SUMS`）。

## 3. 版本号

- 用 `主.次.修订`（如 `1.0.15`）。新版本必须比服务器上的版本高，`abp upgrade` 会拒绝同版本或更低版本（`--force` 可强制）。
- 补丁的版本不能等于它的基础版本。
- 演练用的临时版本可以带后缀（如 `1.0.15-rc1`），正式交付前用正式版本号重新打。

## 4. 全量包

```sh
tools/release/build.sh full 1.0.15 --arch all        # 两种架构，同一个输出目录
```

- 产物：`$OUT/abp-full-<版本>-amd64.tar`（x86 服务器）和 `abp-full-<版本>-arm64.tar`（ARM 服务器）。命令成功时最后一行打印产物路径。
- 包内：平台、边缘代理、浏览器沙箱和全部第三方镜像，以及 `compose.yaml`、`abp`、`abp.env.example`、`images.env`、`manifest.json` 和包内的 `SHA256SUMS`。
- `images.env` 为每个第三方镜像记录层指纹（`ABP_*_LAYERS`），补丁包和服务器升级都靠它核对第三方镜像。
- - **全量包要保留**：它是之后补丁包的基础。不要删除作为补丁基础的全量包。

## 5. 补丁包

补丁包以一个**全量包**为基础，只放基础版本里没有的镜像层；没有变化的镜像（通常是浏览器沙箱）不放。

```sh
tools/release/build.sh patch 1.0.15 --base .local/release/1.0.5/abp-full-1.0.5-amd64.tar    # 架构取自基础包
tools/release/build.sh patch 1.0.15 --base .local/release/1.0.5/abp-full-1.0.5-arm64.tar
```

- 产物：`$OUT/abp-patch-<版本>-<架构>.tar`，通常只有几 MB。
- **基础包的要求**（不满足就拒绝打包）：
  - 必须是全量包，并且架构和要打的补丁一致；
  - 必须记录了第三方镜像的层指纹（1.0.5 及以后的全量包才有；1.0.4 及以前的不能作为基础）；
  - 第三方镜像版本（`release-images.lock.json`）自基础包以来没有变化。变了就要打全量包。
- **服务器上能装哪个补丁**：服务器当前版本的"基础版本"要等于补丁的基础版本。装的是全量包时，基础版本就是它自己的版本；装过补丁时，基础版本是那个补丁的基础版本。例如以 1.0.5 为基础的补丁，可以装在 1.0.5 上，也可以装在已经打过其他 1.0.5 补丁（如 1.0.7）的服务器上。
- **补丁里的 `abp` 要一起用**：服务器上先执行 `tar -xf <补丁包> abp`，再用 `sudo sh ./abp upgrade <补丁包>`，因为补丁流程本身也可能在新版本里有修正。
- **查看补丁内容**：`tar -xOf <补丁包> patch/patch.list` 列出每个镜像是 `patched`（有变化，补丁里有 `patch/<镜像>.patch.tar`）还是 `unchanged`（不打包，升级时只重新打标签），以及组装后应有的完整层列表；`tar -tvf <补丁包>` 查看各镜像补丁的大小。
- 依赖或基础镜像变化时，变化的层会自动放进补丁，补丁会变大但仍然正确。补丁接近全量包大小时，直接发全量包更省事。

### 没有基础全量包时：用服务器上的基础清单

基础全量包丢了也可以打补丁：在**已安装的服务器**上导出一份“基础清单”（一个 JSON，只有版本、镜像名、镜像编号、各层摘要，没有密钥），在打包机上用它代替 `--base`。

```sh
# 服务器上（root；ABP_HOME 可指定安装目录，默认读 /etc/abp/home，再默认 /opt/abp）
sudo sh base_info.sh > base-info.json        # 脚本在仓库的 tools/release/base_info.sh，复制到服务器即可，只需要 docker
sudo abp base-info > base-info.json          # 装了带这个子命令的版本之后，效果相同

# 打包机上
tools/release/build.sh patch 1.1.2 --base-info base-info.json
```

- 清单描述的是服务器**当前安装**的发布（全量包，或以某个全量包为基础的补丁，例如 1.1.1，基础版本 1.0.5）：补丁相对于服务器上现有的镜像层打包，所以通常比相对原始全量包的补丁**更小**，并且一定能在那台服务器当前的镜像上组装（`abp upgrade` 就是从已安装的镜像加补丁层）。新补丁记录的基础版本仍是清单里的基础版本（1.0.5），所以和其他以 1.0.5 为基础的补丁可以接着装。
- 检查和 `--base` 一样：架构一致、第三方镜像没有变化（否则要出全量包）、新版本号不能等于已安装版本。
- 清单里镜像编号对应的是 `docker image inspect` 的 `Id`；在 containerd 镜像存储的服务器上它不等于镜像配置摘要，此时即使镜像没变也会当作“有变化”处理，补丁里多放一个很小的配置，结果仍然正确。
- 仍建议**把每个发布过的全量包保存在 `.local` 之外**（对象存储、共享盘等）：有全量包时可以用 `--base`，也可以用 `tools/release/build_bundle.py` 里的 `describe_bundle` 从全量包生成同样的清单。

## 6. 什么时候必须出全量包

- 首次安装（`abp install` 只接受全量包）。
- 第三方镜像版本变化（打补丁会被拒绝）。
- 换一个新的基础版本线：例如镜像构建方式变化后，旧全量包的层与新构建不再一致，就重新出一个全量包作为新的基础，并告知服务器先升级到这个全量包。
- 服务器所在版本线的全量包已经丢失。

## 7. 交付

每个版本的输出目录里放：

1. 安装包本身（全量包或补丁包，两种架构）。
2. `SHA256SUMS`（`build.sh` 自动生成）。
3. `部署步骤.md`（`build.sh` 自动生成：全量包是安装和升级命令，补丁包写明适用的基础版本、约 3 GB 临时磁盘、校验、`tar -xf <补丁包> abp` 后 `sudo sh ./abp upgrade <补丁包>`、回滚，以及 Windows 命令）。补丁包的"本次修改内容"可以在文件末尾自己补充。

服务器端校验：`sha256sum -c SHA256SUMS --ignore-missing`。

## 8. 发布前自查

- [ ] 改动已提交，`git status` 中打包路径没有未提交修改。
- [ ] 相关测试、类型检查、构建已通过。
- [ ] 版本号比服务器当前版本高。
- [ ] 补丁包的基础全量包存在、架构对应，并且就是服务器所在版本线的全量包。
- [ ] 两种架构都已打包，`SHA256SUMS` 校验通过，`部署步骤.md` 已补充本次修改。
- [ ] 重要版本先在本机演练：用一个单独的安装目录（`ABP_HOME`）和端口装基础全量包，再用补丁升级，检查 `abp status`、健康检查和本次修改的功能，最后清理演练环境。

## 9. 高级：直接调用 build_bundle.py（以及本地构建）

`build.sh` 只是加了检查和说明文件；需要时可以直接调用底层工具（仓库根目录执行）：

```sh
python3 tools/release/build_bundle.py --arch amd64 --kind full --version 1.0.15 --out .local/release/1.0.15
python3 tools/release/build_bundle.py --arch arm64 --kind patch --version 1.0.15 \
  --base-bundle .local/release/1.0.5/abp-full-1.0.5-arm64.tar --out .local/release/1.0.15
```

`--kind local`（本机运行用，不生成镜像 tar，见仓库根目录 README 的“本地测试”）、`--kind app`（全量包去掉第三方镜像）和 `--commit`（只能等于当前检出的提交）只在这里可用。直接调用不会生成 `SHA256SUMS` 和 `部署步骤.md`。

## 10. 常见错误

| 提示 | 原因与处理 |
|---|---|
| `uncommitted changes in packaged paths` | 打包路径有未提交修改，提交后再打 |
| `artifact differs from artifacts.lock.json: …` | `infra/deploy/artifacts/` 里的文件被改动（常见原因：在 Windows 目录里克隆，换行被转换）；在 Linux/WSL 文件系统里重新克隆，不要手改 |
| `fetch_wheels: cannot download … from PyPI` | 打包机访问不了 PyPI；把三个 wheel 放到一个目录，设置 `ABP_WHEEL_DIR=<目录>`，或换一台能联网的机器先打一次（缓存在 `.local/build-cache/wheels/`） |
| `fetch_wheels: … differs from artifacts.lock.json` | 下载或 `ABP_WHEEL_DIR` 里的 wheel 与锁定的哈希不一致，换正确的文件 |
| `打包路径有未提交的修改` | 提交后再打 |
| `缺少 docker buildx` | 安装或升级 Docker（Docker Desktop 自带 buildx） |
| `输出目录所在磁盘剩余 … GB` | 清理磁盘，或用 `--out` 指定空间更大的目录 |
| `--kind patch needs --base-bundle (and only a patch uses it)` | 补丁要给 `--base-bundle`；全量包不能给 |
| `--base-bundle must be a full bundle` | 基础只能是全量包，不能是补丁包 |
| `--base-bundle is for …, expected …` | 基础包架构和要打的补丁不一致 |
| `--base-bundle records no layer fingerprints …` | 基础全量包太旧（1.0.4 及以前），换用新的全量包作为基础 |
| `the third-party images changed since the base bundle …` | 第三方镜像变化，改打全量包 |
| `the patch version equals the base version` | 补丁版本号不能等于基础版本 |
| `--commit must be the checked-out commit …` | `--commit` 只能是当前检出的提交 |
| `… is <架构>, expected <架构>` | 构建出的镜像架构不对，检查 buildx 的跨架构支持 |
