#!/bin/sh
# One command to build the offline bundles from a fresh clone.
#
#   tools/release/build.sh full  <version> [--arch amd64|arm64|all] [--out DIR]
#   tools/release/build.sh patch <version> --base <full bundle.tar> [--arch amd64|arm64] [--out DIR]
#
# Default arch: this machine's; a patch uses its base bundle's. Default out: .local/release/<version>/.
# Writes abp-<kind>-<version>-<arch>.tar, SHA256SUMS and 部署步骤.md. Needs: git, python3 (>= 3.10), uv,
# docker + buildx. See docs/deploy/BUILD.md.
set -eu

die() { echo "build.sh: $*" >&2; exit 1; }
usage() { sed -n '2,9p' "$0" >&2; exit 2; }

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

[ $# -ge 2 ] || usage
KIND="$1"; VERSION="$2"; shift 2
case "$KIND" in full|patch) ;; *) usage ;; esac
ARCH=""; BASE=""; OUT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --arch) [ $# -ge 2 ] || usage; ARCH="$2"; shift 2 ;;
    --base) [ $# -ge 2 ] || usage; BASE="$2"; shift 2 ;;
    --out) [ $# -ge 2 ] || usage; OUT="$2"; shift 2 ;;
    *) usage ;;
  esac
done
[ -n "$OUT" ] || OUT="$ROOT/.local/release/$VERSION"
case "$VERSION" in [0-9]*.[0-9]*.[0-9]*) ;; *) die "版本号应为 主.次.修订，例如 1.0.15（演练可加后缀，如 1.0.15-rc1）" ;; esac

# ---- preflight ----------------------------------------------------------------------------------
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "必须在 git 克隆出来的代码目录里运行（git clone 后再打包）"
command -v python3 >/dev/null 2>&1 || die "缺少 python3（需要 3.10 或更高）"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || die "python3 版本过低，需要 3.10 或更高"
command -v uv >/dev/null 2>&1 || die "缺少 uv（用来导出锁定的 Python 依赖）；安装方法见 docs/deploy/BUILD.md"
command -v docker >/dev/null 2>&1 || die "缺少 docker"
docker info >/dev/null 2>&1 || die "docker 没有运行或当前用户无权使用；macOS/Windows 请先启动 Docker Desktop"
docker buildx version >/dev/null 2>&1 || die "缺少 docker buildx；请安装或升级 Docker（Docker Desktop 自带）"
PACKAGED="apps/api/agent_platform_api apps/api/pyproject.toml apps/api/uv.lock services/workflow-adapter services/dsh-gateway/model-validation tools/local_runtime tools/local_acceptance tools/deploy migrations infra/local-acceptance infra/deploy contracts package.json pnpm-lock.yaml pnpm-workspace.yaml apps/web"
if [ -n "$(git status --porcelain --untracked-files=no -- $PACKAGED)" ]; then
  git status --short -- $PACKAGED >&2
  die "打包路径有未提交的修改（上面列出）；请先提交再打包"
fi

host_arch() {
  case "$(uname -m)" in
    x86_64|amd64) echo amd64 ;;
    aarch64|arm64) echo arm64 ;;
    *) die "不支持的本机架构 $(uname -m)；请用 --arch 指定" ;;
  esac
}

BASE_VERSION=""
if [ "$KIND" = patch ]; then
  [ -n "$BASE" ] || die "补丁包需要 --base <同架构的全量包.tar>"
  [ -f "$BASE" ] || die "找不到基础全量包：$BASE"
  info=$(python3 tools/release/bundle_notes.py info "$BASE") || die "无法读取基础包（不是 abp 安装包？）：$BASE"
  base_arch=${info#arch=}; base_arch=${base_arch%% *}
  BASE_VERSION=${info#*version=}; BASE_VERSION=${BASE_VERSION%% *}
  if [ -z "$ARCH" ]; then ARCH="$base_arch"; fi
  [ "$ARCH" != all ] || die "补丁包一次只打一种架构（--arch amd64 或 arm64）"
  [ "$ARCH" = "$base_arch" ] || die "基础包是 $base_arch，与 --arch $ARCH 不一致"
else
  [ -z "$BASE" ] || die "--base 只用于补丁包"
  if [ -z "$ARCH" ]; then ARCH=$(host_arch); fi
fi
case "$ARCH" in
  amd64|arm64) ARCHS="$ARCH" ;;
  all) [ "$KIND" = full ] || die "--arch all 只用于全量包"; ARCHS="amd64 arm64" ;;
  *) die "--arch 只能是 amd64、arm64 或 all" ;;
esac

mkdir -p "$OUT"
free_gb=$(df -Pk "$OUT" | awk 'NR==2 {print int($4 / 1048576)}')
need=5
if [ "$KIND" = full ]; then need=15; fi
[ "$free_gb" -ge "$need" ] || die "输出目录所在磁盘剩余 ${free_gb} GB，$KIND 包需要至少 ${need} GB"

# ---- build --------------------------------------------------------------------------------------
for arch in $ARCHS; do
  echo "build.sh: 打包 $KIND $VERSION ($arch) …"
  if [ "$KIND" = patch ]; then
    python3 tools/release/build_bundle.py --arch "$arch" --kind patch --version "$VERSION" --base-bundle "$BASE" --out "$OUT"
  else
    python3 tools/release/build_bundle.py --arch "$arch" --kind full --version "$VERSION" --out "$OUT"
  fi
done

if [ -n "$BASE_VERSION" ]; then
  python3 tools/release/bundle_notes.py write "$OUT" "$KIND" "$VERSION" --base-version "$BASE_VERSION"
else
  python3 tools/release/bundle_notes.py write "$OUT" "$KIND" "$VERSION"
fi
echo "build.sh: 完成。输出目录：$OUT"
ls -l "$OUT"/abp-*.tar "$OUT"/SHA256SUMS
