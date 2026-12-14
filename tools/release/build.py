"""One command to build the offline bundles from a fresh clone (standard library only; Windows, macOS, Linux).

    python tools/release/build.py full  <version> [--arch amd64|arm64|all] [--out DIR]
    python tools/release/build.py patch <version> --base <full bundle.tar> [--arch amd64|arm64] [--out DIR]
    python tools/release/build.py patch <version> --base-info <base-info.json> [--out DIR]   (descriptor of the installed release, see base_info.sh)

Default arch: this machine's (a patch uses its base bundle's). Default out: .local/release/<version>/.
Writes abp-<kind>-<version>-<arch>.tar, SHA256SUMS and 部署步骤.md. Needs git, Python >= 3.10, uv,
docker with buildx. See docs/deploy/BUILD.md.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.release import build_bundle, build_context, bundle_notes

VERSION = re.compile(r"^\d+\.\d+\.\d+")


def die(message: str) -> None:
    print(f"build: {message}", file=sys.stderr)
    raise SystemExit(1)


def host_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "amd64"
    if machine in ("aarch64", "arm64"):
        return "arm64"
    die(f"不支持的本机架构 {machine}；请用 --arch 指定")
    raise AssertionError


def probe(*command: str) -> bool:
    try:
        return subprocess.run(command, capture_output=True, check=False).returncode == 0
    except OSError:
        return False


def preflight() -> None:
    """Environment checks with Chinese fix hints; shared with local.ps1 / local.sh through build_bundle."""
    if sys.version_info < (3, 10):  # noqa: UP036 - the tool runs on older host Pythons
        die("Python 版本过低，需要 3.10 或更高")
    if shutil.which("git") is None or not probe(
        "git", "rev-parse", "--is-inside-work-tree"
    ):
        die("必须在 git 克隆出来的代码目录里运行（git clone 后再打包）")
    if shutil.which("uv") is None:
        die("缺少 uv（用来导出锁定的 Python 依赖）；安装方法见 docs/deploy/BUILD.md")
    if shutil.which("docker") is None:
        die("缺少 docker")
    if not probe("docker", "info"):
        die("docker 没有运行或当前用户无权使用；macOS/Windows 请先启动 Docker Desktop")
    if not probe("docker", "buildx", "version"):
        die("缺少 docker buildx；请安装或升级 Docker（Docker Desktop 自带）")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="build", description=__doc__.splitlines()[0])
    parser.add_argument("kind", choices=("full", "patch"))
    parser.add_argument("version")
    parser.add_argument("--arch", choices=("amd64", "arm64", "all"))
    parser.add_argument("--base", type=Path)
    parser.add_argument("--base-info", type=Path)
    parser.add_argument("--out", type=Path)
    arguments = parser.parse_args(argv)
    kind, version = arguments.kind, arguments.version
    if not VERSION.match(version):
        die("版本号应为 主.次.修订，例如 1.0.15（演练可加后缀，如 1.0.15-rc1）")
    out = (arguments.out or ROOT / ".local/release" / version).resolve()
    preflight()
    try:
        build_context.check_clean(ROOT)
    except build_context.ContextError as error:
        print(error, file=sys.stderr)
        die("打包路径有未提交的修改（上面列出）；请先提交再打包")
    base_version = None
    installed_version = None
    arch = arguments.arch
    if kind == "patch":
        if (arguments.base is None) == (arguments.base_info is None):
            die(
                "补丁包需要 --base <同架构的全量包.tar> 或 --base-info <服务器上导出的基础清单.json>（二选一）"
            )
        try:
            if arguments.base is not None:
                if not arguments.base.is_file():
                    die(f"找不到基础全量包：{arguments.base}")
                env = bundle_notes.read_env(arguments.base)
                base_arch, base_version = env["ABP_ARCH"], env["ABP_VERSION"]
            else:
                document = json.loads(arguments.base_info.read_text())
                env = document["env"]
                base_arch = env["ABP_ARCH"]
                base_version = env.get("ABP_BASE_VERSION") or env["ABP_VERSION"]
                installed_version = env["ABP_VERSION"]
        except (SystemExit, OSError, ValueError, KeyError, TypeError) as error:
            die(
                f"无法读取基础包或基础清单（不是 abp 安装包 / base_info 输出？）：{error}"
            )
        arch = arch or base_arch
        if arch == "all":
            die("补丁包一次只打一种架构（--arch amd64 或 arm64）")
        if arch != base_arch:
            die(f"基础是 {base_arch}，与 --arch {arch} 不一致")
    else:
        if arguments.base is not None or arguments.base_info is not None:
            die("--base / --base-info 只用于补丁包")
        arch = arch or host_arch()
    arches = ["amd64", "arm64"] if arch == "all" else [arch]
    out.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(out).free // (1 << 30)
    need = 15 if kind == "full" else 5
    if free_gb < need:
        die(f"输出目录所在磁盘剩余 {free_gb} GB，{kind} 包需要至少 {need} GB")
    for each in arches:
        print(f"build: 打包 {kind} {version} ({each}) …", flush=True)
        try:
            build_bundle.build(
                ROOT,
                each,
                kind,
                version,
                out,
                "HEAD",
                arguments.base.resolve() if arguments.base else None,
                arguments.base_info.resolve() if arguments.base_info else None,
            )
        except (build_bundle.BundleError, build_context.ContextError) as error:
            die(str(error))
    bundle_notes.write(out, kind, version, base_version, installed_version)
    print(f"build: 完成。输出目录：{out}")
    for path in sorted(out.glob("abp-*.tar")) + [out / "SHA256SUMS"]:
        print(f"  {path.stat().st_size:>14,}  {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
