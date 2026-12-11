# 本地打部署包

本文说明在开发机上打离线部署包：**全量包**（首次安装、跨基础版本升级）和**补丁包**（只含变化的镜像层，日常更新）。服务器上的安装与升级见 [README.md](README.md)，命令与原理细节见 [REFERENCE.md](REFERENCE.md)。

打包工具是 `tools/release/build_bundle.py`，以下命令都在仓库根目录执行。

## 1. 准备

- **代码已提交**：打包只取已提交的代码（`git archive HEAD`）。打包涉及的路径（`apps/api`、`apps/web`、`migrations`、`infra/deploy`、`tools/deploy` 等）有未提交修改时会拒绝：`uncommitted changes in packaged paths`。未跟踪的文件不影响打包。
- **工具**：
  - `git`、`python3`、`uv`（导出锁定的 Python 依赖）；
  - Docker 和 `docker buildx`。构建使用固定时间戳（`SOURCE_DATE_EPOCH` + `rewrite-timestamp=true`），需要支持该选项的 buildx（已验证 buildx 0.37.2 / BuildKit 0.33.1）；
  - 打另一种架构的包（如在 ARM 机器上打 amd64）需要 Docker 的跨架构构建支持（Docker Desktop 自带）。
- **本地制品**：DSH、网关和日历制品取自本地安装目录 `.local`（可用环境变量 `ABP_LOCAL` 指向别的目录），每个文件都按 `infra/deploy/artifacts.lock.json` 校验，不一致就停止。换一台机器打包时，先把下列目录复制到同样的相对位置：
  - `.local/s5-forwarding-review-fixed-install/`
  - `.local/local-system-completion-20261104/l08/step7z-20261118/r4-artifact/artifact/`（`agent-host.mjs`、`deny-network.sb`）
  - `.local/core-chain-20261015/dsh/model-host.mjs`
  - `.local/s6-opening-linux-20261008/`（`opening_hours_py-*.whl`、`pytz-*.whl`）
- **网络**：构建时要拉取基础镜像（Python、Node、Caddy）。全量包还要按 `infra/deploy/release-images.lock.json` 里的摘要拉取第三方镜像（PostgreSQL、Keycloak、Flowable、RAGFlow、Elasticsearch、MySQL、MinIO、NATS、Kvrocks）。
- **磁盘**：每个全量包约 3 GB，构建过程中临时目录 `<输出目录>/work-<版本>-<架构>/` 还会再占几 GB，成功后自动删除。
- **建议先跑检查**：发布前跑与改动相关的测试、类型检查和构建；改了基线或 `AGENTS.md` 时运行 `python tools/validate_baseline.py`。

## 2. 版本号

- 用 `主.次.修订`（如 `1.0.10`）。新版本必须比服务器上的版本高，`abp upgrade` 会拒绝同版本或更低版本（`--force` 可强制）。
- 补丁的版本不能等于它的基础版本。
- 演练用的临时版本可以带后缀（如 `1.0.10-rc1`），正式交付前用正式版本号重新打。

## 3. 全量包

```sh
VERSION=1.0.10
OUT=.local/release/$VERSION
python3 tools/release/build_bundle.py --arch amd64 --kind full --version "$VERSION" --out "$OUT"
python3 tools/release/build_bundle.py --arch arm64 --kind full --version "$VERSION" --out "$OUT"
```

- 产物：`$OUT/abp-full-<版本>-amd64.tar`（x86 服务器）和 `abp-full-<版本>-arm64.tar`（ARM 服务器）。命令成功时最后一行打印产物路径。
- 包内：平台、边缘代理、浏览器沙箱和全部第三方镜像，以及 `compose.yaml`、`abp`、`abp.env.example`、`images.env`、`manifest.json` 和包内的 `SHA256SUMS`。
- `images.env` 为每个第三方镜像记录层指纹（`ABP_*_LAYERS`），补丁包和服务器升级都靠它核对第三方镜像。
- `--commit` 可选，只能等于当前检出的提交（用于确认打的是哪个提交）。
- **全量包要保留**：它是之后补丁包的基础。不要删除作为补丁基础的全量包。

## 4. 补丁包

补丁包以一个**全量包**为基础，只放基础版本里没有的镜像层；没有变化的镜像（通常是浏览器沙箱）不放。

```sh
VERSION=1.0.10
BASE=1.0.5                       # 服务器所在版本线的全量包版本
OUT=.local/release/$VERSION
for ARCH in amd64 arm64; do
  python3 tools/release/build_bundle.py --arch "$ARCH" --kind patch --version "$VERSION" \
    --base-bundle ".local/release/$BASE/abp-full-$BASE-$ARCH.tar" --out "$OUT"
done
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

## 5. 什么时候必须出全量包

- 首次安装（`abp install` 只接受全量包）。
- 第三方镜像版本变化（打补丁会被拒绝）。
- 换一个新的基础版本线：例如镜像构建方式变化后，旧全量包的层与新构建不再一致，就重新出一个全量包作为新的基础，并告知服务器先升级到这个全量包。
- 服务器所在版本线的全量包已经丢失。

## 6. 交付

每个版本的输出目录里放：

1. 安装包本身（全量包或补丁包，两种架构）。
2. `SHA256SUMS`：
   ```sh
   cd "$OUT" && shasum -a 256 abp-*.tar > SHA256SUMS && shasum -a 256 -c SHA256SUMS
   ```
3. `部署步骤.md`：
   - 全量包：复制 `docs/deploy/README.md`；
   - 补丁包：写清楚适用的服务器版本（基础版本及其补丁）、约 3 GB 临时磁盘、上传与校验、`tar -xf <补丁包> abp` 后 `sudo sh ./abp upgrade <补丁包>`、回滚 `sudo abp rollback`，以及本次修改内容。

服务器端校验：`sha256sum -c SHA256SUMS --ignore-missing`。

## 7. 发布前自查

- [ ] 改动已提交，`git status` 中打包路径没有未提交修改。
- [ ] 相关测试、类型检查、构建已通过。
- [ ] 版本号比服务器当前版本高。
- [ ] 补丁包的基础全量包存在、架构对应，并且就是服务器所在版本线的全量包。
- [ ] 两种架构都已打包，`SHA256SUMS` 校验通过，`部署步骤.md` 已写。
- [ ] 重要版本先在本机演练：用一个单独的安装目录（`ABP_HOME`）和端口装基础全量包，再用补丁升级，检查 `abp status`、健康检查和本次修改的功能，最后清理演练环境。

## 8. 常见错误

| 提示 | 原因与处理 |
|---|---|
| `uncommitted changes in packaged paths` | 打包路径有未提交修改，提交后再打 |
| `artifact differs from artifacts.lock.json: …` | `.local`（或 `ABP_LOCAL`）里的制品缺失或不一致，按第 1 节复制正确的制品 |
| `--kind patch needs --base-bundle (and only a patch uses it)` | 补丁要给 `--base-bundle`；全量包不能给 |
| `--base-bundle must be a full bundle` | 基础只能是全量包，不能是补丁包 |
| `--base-bundle is for …, expected …` | 基础包架构和要打的补丁不一致 |
| `--base-bundle records no layer fingerprints …` | 基础全量包太旧（1.0.4 及以前），换用新的全量包作为基础 |
| `the third-party images changed since the base bundle …` | 第三方镜像变化，改打全量包 |
| `the patch version equals the base version` | 补丁版本号不能等于基础版本 |
| `--commit must be the checked-out commit …` | `--commit` 只能是当前检出的提交 |
| `… is <架构>, expected <架构>` | 构建出的镜像架构不对，检查 buildx 的跨架构支持 |
