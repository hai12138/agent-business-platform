# ruff: noqa: E501
"""Builds a runtime directory from a committed tree and verifies it against its build manifest.

stdlib only. `build()` writes two trees under the output directory, `api/` (the candidate root the
launcher puts on sys.path) and `web/` (the release the Vite service runs), each with a
`BUILD-MANIFEST.json` that names the commit and the sha256 of every file. Sources are read with
`git show <commit>:<path>`, never from the working tree, and no link points into another release
directory. `verify_build()` is what the launcher runs at start instead of hash pins."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

MANIFEST_NAME = "BUILD-MANIFEST.json"
FORMAT = "local-runtime-build/1"
API_INCLUDE = (
    "apps/api/agent_platform_api/",
    "apps/api/pyproject.toml",
    "apps/api/uv.lock",
    "tools/local_acceptance/",
    "tools/local_runtime/",
    "infra/local-acceptance/",
    "migrations/",
    "services/workflow-adapter/workflow_adapter.py",
)
WEB_INCLUDE = (
    "apps/web/package.json",
    "apps/web/index.html",
    "apps/web/tsconfig.json",
    "apps/web/vite.config.ts",
    "apps/web/vite.local-acceptance.config.mjs",
    "apps/web/public/",
    "apps/web/src/",
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
)
EXCLUDE = re.compile(
    r"(^|/)(__pycache__/|test_[^/]*\.py$|[^/]*\.test\.[^/]*$|conftest\.py$|tests?/|\.DS_Store$)"
)
IGNORED_AT_VERIFY = ("node_modules", "__pycache__", ".pnpm-store")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
Runner = Callable[[Sequence[str], Path], "subprocess.CompletedProcess[bytes]"]


class BuildError(Exception):
    pass


def _run(args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(list(args), cwd=cwd, capture_output=True, check=False)


def _git(repo: Path, *args: str) -> bytes:
    done = _run(["git", *args], repo)
    if done.returncode != 0:
        raise BuildError(
            "git "
            + " ".join(args[:2])
            + " failed: "
            + done.stderr.decode("utf-8", "replace").strip()[:200]
        )
    return done.stdout


def selected(paths: Sequence[str], include: Sequence[str]) -> list[str]:
    return sorted(
        p
        for p in paths
        if any(p == i or (i.endswith("/") and p.startswith(i)) for i in include)
        and not EXCLUDE.search(p)
    )


def _write_tree(
    repo: Path, commit: str, files: Sequence[str], root: Path, prefix_strip: str = ""
) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in files:
        data = _git(repo, "show", f"{commit}:{path}")
        relative = (
            path[len(prefix_strip) :] if prefix_strip and path.startswith(prefix_strip) else path
        )
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        hashes[relative] = hashlib.sha256(data).hexdigest()
    return hashes


def _manifest(root: Path, kind: str, commit: str, hashes: dict[str, str]) -> None:
    (root / MANIFEST_NAME).write_text(
        json.dumps(
            {
                "format": FORMAT,
                "kind": kind,
                "commit": commit,
                "built_at": datetime.now(UTC).isoformat(),
                "files": dict(sorted(hashes.items())),
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def build(
    repo: Path,
    out: Path,
    commit: str = "HEAD",
    *,
    install_web: bool = True,
    run: Runner = _run,
    pnpm: Sequence[str] | None = None,
    store_dir: Path | None = None,
    log: Callable[[str], None] = print,
) -> dict[str, str]:
    """Writes `out/api` and `out/web`; returns their roots. `out` must not exist yet."""
    if out.exists():
        raise BuildError("the output directory already exists: " + str(out))
    resolved = _git(repo, "rev-parse", "--verify", commit + "^{commit}").decode().strip()
    if not COMMIT.match(resolved):
        raise BuildError("unexpected commit id")
    listing = [
        p
        for p in _git(repo, "ls-tree", "-r", "--name-only", "-z", resolved)
        .decode("utf-8")
        .split("\0")
        if p
    ]
    api_files, web_files = selected(listing, API_INCLUDE), selected(listing, WEB_INCLUDE)
    if (
        "apps/api/agent_platform_api/main.py" not in api_files
        or "apps/web/package.json" not in web_files
    ):
        raise BuildError("the commit does not hold the runtime sources")
    out.mkdir(parents=True)
    api, web = out / "api", out / "web"
    api.mkdir()
    web.mkdir()
    _manifest(api, "api", resolved, _write_tree(repo, resolved, api_files, api))
    log(f"api: {len(api_files)} files")
    web_hashes = _write_tree(repo, resolved, web_files, web)
    _manifest(web, "web", resolved, web_hashes)
    log(f"web: {len(web_files)} files")
    if install_web:
        tool = list(pnpm) if pnpm else (["pnpm"] if shutil.which("pnpm") else ["corepack", "pnpm"])
        store = ["--store-dir", str(store_dir)] if store_dir else []
        done = run([*tool, "install", "--frozen-lockfile", "--offline", *store], web)
        if done.returncode != 0:
            raise BuildError(
                "pnpm install failed: " + done.stderr.decode("utf-8", "replace").strip()[-300:]
            )
        log("web: dependencies installed from the offline store")
    return {"commit": resolved, "api": str(api), "web": str(web)}


def verify_build(root: Path) -> dict[str, str]:
    """Every listed file must hash as recorded, nothing else may be present, and there are no links
    (other than inside node_modules). Returns the manifest's commit and kind."""
    try:
        manifest = json.loads((root / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise BuildError("build manifest missing or unreadable: " + str(root)) from None
    if (
        manifest.get("format") != FORMAT
        or not COMMIT.match(str(manifest.get("commit")))
        or not isinstance(manifest.get("files"), dict)
    ):
        raise BuildError("build manifest is not valid")
    recorded: dict[str, str] = manifest["files"]
    present: set[str] = set()
    for current, directories, names in os.walk(root, followlinks=False):
        directories[:] = [d for d in directories if d not in IGNORED_AT_VERIFY]
        for name in names:
            path = Path(current) / name
            relative = path.relative_to(root).as_posix()
            if relative == MANIFEST_NAME:
                continue
            if path.is_symlink():
                raise BuildError("symbolic link in the build: " + relative)
            present.add(relative)
        for directory in directories:
            if (Path(current) / directory).is_symlink():
                raise BuildError("symbolic link in the build: " + directory)
    if missing := sorted(set(recorded) - present):
        raise BuildError("build file missing: " + missing[0])
    if extra := sorted(present - set(recorded)):
        raise BuildError("file not in the build manifest: " + extra[0])
    for relative, digest in recorded.items():
        if hashlib.sha256((root / relative).read_bytes()).hexdigest() != digest:
            raise BuildError("build file changed: " + relative)
    return {"commit": manifest["commit"], "kind": str(manifest.get("kind", ""))}
