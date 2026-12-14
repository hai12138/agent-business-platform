"""Assembles the docker build contexts from a git revision (standard library only; Windows, macOS, Linux).

    python tools/release/build_context.py <output-dir> [--ref REV] [--no-clean-check]

platform context: <output-dir>; web context: <output-dir>/../webctx. The sources come from `git archive`
(committed bytes, no line-ending conversion), together with the committed prebuilt artifacts under
infra/deploy/artifacts and the pinned calendar wheels (PyPI, cached under .local/build-cache or $ABP_WHEEL_DIR).
Every artifact must match infra/deploy/artifacts.lock.json and the gateway directory its own
contents.sha256.json, or no context is made. Release builds refuse uncommitted changes in the packaged paths.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.release import fetch_wheels

SOURCE_PATHS = (
    "apps/api/agent_platform_api",
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "services/workflow-adapter",
    "services/dsh-gateway/model-validation",
    "tools/local_runtime",
    "tools/local_acceptance",
    "tools/deploy",
    "migrations",
    "infra/local-acceptance",
    "infra/deploy/release-images.lock.json",
    "contracts",
)
CLEAN_PATHS = (
    "apps/api/agent_platform_api",
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "services/workflow-adapter",
    "services/dsh-gateway/model-validation",
    "tools/local_runtime",
    "tools/local_acceptance",
    "tools/deploy",
    "migrations",
    "infra/local-acceptance",
    "infra/deploy",
    "contracts",
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    "apps/web",
)
WEB_PATHS = ("package.json", "pnpm-lock.yaml", "pnpm-workspace.yaml", "apps/web")
EDGE_FILES = ("infra/deploy/Caddyfile", "infra/deploy/edge-entrypoint.sh")
ARTIFACT_DIRS = ("gateway", "agent-session", "model-host")
LOCKED = {
    "agent-host": "artifacts/agent-session/agent-host.mjs",
    "agent-session-profile": "artifacts/agent-session/deny-network.sb",
    "model-host": "artifacts/model-host/model-host.mjs",
    "gateway": "artifacts/gateway/gateway.mjs",
    "opening-hours-aarch64": "artifacts/calendar/opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_aarch64.manylinux2014_aarch64.whl",
    "opening-hours-x86_64": "artifacts/calendar/opening_hours_py-2.1.4-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    "pytz": "artifacts/calendar/pytz-2026.5-py2.py3-none-any.whl",
    "host-runner": "src/services/dsh-gateway/model-validation/host-runner.mjs",
    "model-validation-profile": "src/services/dsh-gateway/model-validation/deny-network.sb",
    "canonical-hash": "src/services/dsh-gateway/model-validation/canonical_hash.py",
}


class ContextError(Exception):
    pass


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    if result.returncode != 0:
        raise ContextError(
            f"git {args[0]} failed: {result.stderr.decode(errors='replace').strip()}"
        )
    return result.stdout


def archive(root: Path, ref: str, paths: tuple[str, ...], dest: Path) -> None:
    """`git archive` of paths at ref, extracted by tarfile (no tar binary, no shell)."""
    data = git(root, "archive", ref, *paths)
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as bundle:
        if hasattr(tarfile, "data_filter"):
            bundle.extractall(dest, filter="data")
        else:  # pragma: no cover - Python without the extraction filters
            for member in bundle.getmembers():
                target = (dest / member.name).resolve()
                if dest.resolve() not in target.parents and target != dest.resolve():
                    raise ContextError(f"unsafe archive member {member.name}")
            bundle.extractall(dest)


def check_clean(root: Path) -> None:
    status = git(
        root, "status", "--porcelain", "--untracked-files=no", "--", *CLEAN_PATHS
    )
    if status.strip():
        raise ContextError("uncommitted changes in packaged paths:\n" + status.decode())


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_artifacts(out: Path) -> None:
    lock = {
        item["name"]: item
        for item in json.loads((out / "artifacts.lock.json").read_text())["artifacts"]
    }
    for name, relative in LOCKED.items():
        path = out / relative
        if not path.is_file() or digest(path) != lock[name]["sha256"]:
            raise ContextError(f"artifact differs from artifacts.lock.json: {name}")
    gateway = out / "artifacts/gateway"
    listed = json.loads((gateway / "contents.sha256.json").read_text())
    for name, expected in listed.items():
        path = gateway / name
        if not path.is_file():
            raise ContextError(f"gateway artifact file missing: {name}")
        if digest(path) != expected:
            raise ContextError(
                f"gateway artifact file differs from contents.sha256.json: {name}"
            )


def make_context(
    root: Path, out: Path, *, ref: str = "HEAD", clean_check: bool = True
) -> Path:
    if clean_check:
        check_clean(root)
    if shutil.which("uv") is None:
        raise ContextError(
            "uv is required (python dependencies are exported from the lock)"
        )
    if out.exists():
        shutil.rmtree(out)
    (out / "src").mkdir(parents=True)
    archive(root, ref, SOURCE_PATHS, out / "src")
    exported = subprocess.run(
        [
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--no-emit-project",
            "--format",
            "requirements-txt",
        ],
        cwd=root / "apps/api",
        capture_output=True,
        check=False,
    )
    if exported.returncode != 0:
        raise ContextError(
            "uv export failed: " + exported.stderr.decode(errors="replace").strip()
        )
    (out / "requirements.txt").write_bytes(exported.stdout)
    staged = out / "staged"
    archive(root, ref, ("infra/deploy/artifacts",), staged)
    for name in ARTIFACT_DIRS:
        shutil.copytree(
            staged / "infra/deploy/artifacts" / name, out / "artifacts" / name
        )
    shutil.rmtree(staged)
    try:
        fetch_wheels.fetch_wheels(out / "artifacts/calendar")
    except fetch_wheels.WheelError as error:
        raise ContextError(str(error)) from None
    shutil.copy2(root / "infra/deploy/artifacts.lock.json", out / "artifacts.lock.json")
    verify_artifacts(out)
    web = out.parent / "webctx"
    if web.exists():
        shutil.rmtree(web)
    archive(root, ref, WEB_PATHS + EDGE_FILES, web)
    for name in EDGE_FILES:
        shutil.move(str(web / name), str(web / Path(name).name))
    print(
        "artifacts match artifacts.lock.json; gateway contents match contents.sha256.json"
    )
    print(f"context ready: {out} {web}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--no-clean-check", action="store_true")
    arguments = parser.parse_args(argv)
    try:
        make_context(
            ROOT,
            arguments.output.resolve(),
            ref=arguments.ref,
            clean_check=not arguments.no_clean_check,
        )
    except (ContextError, OSError) as error:
        print(f"build_context: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
