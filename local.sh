#!/bin/sh
# local.sh - one command to build the images from this working tree and run the whole platform locally
# (macOS / Linux with Docker).
#
#   ./local.sh up      [--dir DIR] [--port 8080]
#   ./local.sh status | logs <service> [--tail N] | down | admin-password | reset [--yes]
#
# up    : check the environment -> build the images (tracked files of the working tree; new files need
#         `git add`) -> first run: install (plain HTTP, this machine only); later runs: upgrade, data kept
# down  : stop the containers (data kept; `up` starts them again)
# reset : delete everything of this local test (containers, volumes, the install directory)
# Needs: Docker (with buildx), Python 3.10+, uv, git.
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="${ABP_LOCAL_HOME:-$HOME/.abp-local}"
PORT=8080
PROJECT=abp-local

die() { echo "local: $*" >&2; exit 1; }
say() { echo "local: $*"; }

[ $# -ge 1 ] || { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
VERB="$1"; shift
while [ $# -gt 0 ]; do
  case "$1" in
    --dir) [ $# -ge 2 ] || die "--dir needs a directory"; DIR="$2"; shift 2 ;;
    --port) [ $# -ge 2 ] || die "--port needs a number"; PORT="$2"; shift 2 ;;
    *) break ;;
  esac
done
case "$PORT" in ''|*[!0-9]*) die "--port must be a number" ;; esac

# one install record and no command link per local home: nothing outside it is written
abp() {  # abp <args...>: the installed release's abp, or the repo's before the first install
  script="$DIR/current/abp"
  [ -e "$script" ] || script="$HERE/infra/deploy/abp"
  ABP_HOME="$DIR" ABP_PROJECT="$PROJECT" ABP_HOME_RECORD="$DIR/home.record" ABP_BIN_LINK="$DIR/abp.link" sh "$script" "$@"
}
installed() { [ -e "$DIR/config/abp.env" ]; }

preflight() {
  command -v python3 >/dev/null 2>&1 || die "需要 Python 3.10 或更高（python3）"
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || die "python3 版本过低，需要 3.10 或更高"
  command -v uv >/dev/null 2>&1 || die "缺少 uv（见 docs/deploy/BUILD.md）"
  command -v docker >/dev/null 2>&1 || die "缺少 docker：请安装并启动 Docker"
  docker info >/dev/null 2>&1 || die "Docker 没有运行或当前用户无权使用；macOS 请先启动 Docker Desktop"
  docker buildx version >/dev/null 2>&1 || die "缺少 docker buildx"
}

random_password() { od -An -N8 -tx1 /dev/urandom | tr -d ' \n'; }

case "$VERB" in
  up)
    preflight
    say "构建镜像（首次需要较长时间：拉取基础镜像并构建）…"
    started=$(date +%s)
    (cd "$HERE" && python3 tools/release/build_bundle.py --kind local)
    say "构建完成，用时 $(( $(date +%s) - started )) 秒"
    release="$HERE/.local/release/local"
    mkdir -p "$DIR"
    if installed; then
      abp upgrade "$release"
    else
      abp install "$release" --http --domain localhost --port-http "$PORT" --bind 127.0.0.1
      password=$(random_password)
      printf '%s\n' "$password" | abp admin-password --stdin
      ( umask 077; printf '账号：admin\n密码：%s\n' "$password" > "$DIR/local-admin.txt" )
      say "管理员账号：admin  密码：${password}（也保存在 ${DIR}/local-admin.txt；以后可用 ${DIR}/current/abp admin-password 修改）"
    fi
    say "已就绪：http://localhost:${PORT}"
    ;;
  status) installed || die "${DIR} 里没有本地安装；先运行 ./local.sh up"; abp status ;;
  admin-password) installed || die "${DIR} 里没有本地安装；先运行 ./local.sh up"; abp admin-password "$@" ;;
  logs) installed || die "${DIR} 里没有本地安装；先运行 ./local.sh up"; abp logs "$@" ;;
  down) installed || die "${DIR} 里没有本地安装；先运行 ./local.sh up"; abp stop ;;
  reset)
    say "将删除本地测试的全部数据：项目 ${PROJECT} 的容器和数据卷，以及目录 ${DIR}"
    if [ "${1:-}" != "--yes" ]; then
      [ -t 0 ] || die "需要确认：加 --yes，或在终端里运行"
      printf "输入 RESET 确认: "; read -r answer
      [ "$answer" = RESET ] || die "未确认，已取消"
    fi
    if installed; then abp destroy --yes; fi
    rm -rf "$DIR"
    say "已删除。"
    ;;
  *) die "未知命令 $VERB（up | status | logs | down | admin-password | reset）" ;;
esac
