# ruff: noqa: E501
"""Helpers for the cut-over to the repository launcher: profile rewriting, build bookkeeping.

stdlib only. Every rewrite is a pure function over the parsed JSON; `atomic_write_json` replaces a
file in one step and keeps its permission bits, so a profile is never half written."""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

STATE_NAME = "state.json"


class CutoverError(Exception):
    pass


def atomic_write_json(path: Path, value: Any, mode: int | None = None) -> None:
    mode = mode if mode is not None else (os.stat(path).st_mode & 0o777 if path.exists() else 0o600)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def service(raw: dict[str, Any], name: str) -> dict[str, Any]:
    for item in raw.get("services", []):
        if item.get("name") == name:
            return item  # type: ignore[no-any-return]
    raise CutoverError(f"start profile has no {name} service")


def api_uses_legacy_launcher(raw: dict[str, Any]) -> bool:
    return any(str(part).endswith("serve_agent.py") for part in service(raw, "api")["argv"])


def api_launcher(raw: dict[str, Any]) -> str:
    for part in service(raw, "api")["argv"]:
        if str(part).endswith(("serve_agent.py", "serve.py")):
            return str(part)
    raise CutoverError("the api service does not run a known launcher")


def web_root_of(raw: dict[str, Any]) -> Path:
    """The web release directory: the web service runs inside `<release>/apps/web`."""
    cwd = Path(service(raw, "web")["cwd"])
    if cwd.parts[-2:] != ("apps", "web"):
        raise CutoverError("the web service does not run in <release>/apps/web")
    return cwd.parents[1]


def rewrite_start_profile(
    raw: dict[str, Any],
    *,
    new_web: Path,
    serve: Path | None = None,
    runtime_profile: Path | None = None,
) -> dict[str, Any]:
    """Points the web service at `new_web`; with `serve` the api service runs the repository
    launcher (same interpreter and isolation flags, new build, runtime profile)."""
    result: dict[str, Any] = json.loads(json.dumps(raw))
    old_web = str(web_root_of(result))

    def move(value: Any) -> Any:
        """Only whole paths below the old release move; no substring is ever rewritten."""
        if isinstance(value, str):
            if value == old_web or value.startswith(old_web + "/"):
                return str(new_web) + value[len(old_web) :]
            return value
        if isinstance(value, list):
            return [move(item) for item in value]
        if isinstance(value, dict):
            return {key: move(item) for key, item in value.items()}
        return value

    web = service(result, "web")
    web["argv"] = move(web["argv"])
    web["cwd"] = move(web["cwd"])
    web["env"] = move(web.get("env", {}))
    if serve is not None:
        if runtime_profile is None:
            raise CutoverError("a runtime profile is needed for the repository launcher")
        api = service(result, "api")
        api["argv"] = [
            api["argv"][0],
            "-I",
            "-B",
            str(serve),
            "candidate",
            "--profile",
            str(runtime_profile),
        ]
    return result


def rewrite_runtime_profile(raw: dict[str, Any], new_api: Path) -> dict[str, Any]:
    """The live runtime profile: workers on, live ports and database, the new build."""
    if "rehearsal" in raw:
        raise CutoverError("a rehearsal profile cannot be the live runtime profile")
    result: dict[str, Any] = json.loads(json.dumps(raw))
    result.pop("workers", None)
    result["candidate_root"] = str(new_api)
    return result


def rewrite_deploy_profile(
    raw: dict[str, Any], *, api_root: Path, web_root: Path, runtime: dict[str, Any] | None = None
) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(json.dumps(raw))
    result["api_root"], result["web_root"] = str(api_root), str(web_root)
    if runtime is not None:
        result["runtime"] = runtime
    return result


def discover_store(repo: Path) -> Path | None:
    """The pnpm store the repository's own node_modules were installed from."""
    try:
        text = (repo / "node_modules/.modules.yaml").read_text(encoding="utf-8")
    except OSError:
        return None
    found = re.search(r"^storeDir: (.+)$", text, re.MULTILINE)
    return Path(found.group(1).strip()) if found else None


def pnpm_available() -> bool:
    return shutil.which("pnpm") is not None or shutil.which("corepack") is not None


class Builds:
    """`<builds_dir>/state.json`: the current build, the previous one (for rollback) and the history."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.path = directory / STATE_NAME

    def load(self) -> dict[str, Any]:
        try:
            value: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
            return value
        except (OSError, ValueError):
            return {"current": None, "previous": None, "history": []}

    def record(self, api: Path, web: Path) -> dict[str, Any]:
        state = self.load()
        entry = {"api": str(api), "web": str(web)}
        if state["current"] != entry:
            state["previous"] = state["current"]
            state["current"] = entry
            state["history"] = [*state["history"], entry]
        self.directory.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self.path, state, 0o600)
        return state

    def prune(self, keep: int) -> list[Path]:
        """Removes old builds beyond `keep`; the current and previous build always stay."""
        state = self.load()
        protected = {Path(x["api"]).parent for x in (state["current"], state["previous"]) if x}
        removed: list[Path] = []
        builds = sorted((p for p in self.directory.iterdir() if p.is_dir()), key=lambda p: p.name)
        for build in builds[: max(len(builds) - keep, 0)]:
            if build not in protected:
                shutil.rmtree(build)
                removed.append(build)
        return removed
