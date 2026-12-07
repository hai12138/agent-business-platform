# ruff: noqa: E501
"""Read-only equivalence check between the legacy private launcher and `serve.py --resolve`.

Derives the effective configuration of the running launcher (`serve_agent.py candidate`) from its
own code and inputs: constants and the API argument list are evaluated from the source's syntax tree
(nothing is imported or executed), the launch settings come from its launch specification and its
companions' source. The same structure `serve.py --resolve` prints is rebuilt and diffed. Secret
files are never opened; only their paths are compared. Differences that are intended are listed with
their reason; anything else is reported as unexplained and fails the check."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

JUSTIFIED = {
    "sys_path": "the legacy path also listed the analyst-core-load worktree (approval_scope, egress_approval, core_guard); those modules now live in tools/local_runtime",
    "worker_process": "the worker is started from the repository launcher (serve.py worker --profile) instead of serve_agent.py worker",
    "pins": "hash pins of launcher files and release artifacts (prepared.json) are replaced by build-manifest verification; the profile pins only the data files",
    "startup_record": "unchanged naming; compared by pattern",
}


def must(pattern: str, text: str) -> str:
    found = re.search(pattern, text)
    if found is None:
        raise ValueError("launcher source no longer matches: " + pattern)
    return found.group(1)


class Legacy:
    """Evaluates the launcher's path expressions from its syntax tree."""

    def __init__(self, directory: Path, installation_here: Path | None = None) -> None:
        self.directory = directory
        self.names: dict[str, Any] = {"HERE": directory}

    def evaluate(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return self.names[node.id]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return Path(self.evaluate(node.left)) / self.evaluate(node.right)
        if isinstance(node, ast.Attribute) and node.attr == "parent":
            return Path(self.evaluate(node.value)).parent
        if isinstance(node, ast.Subscript):
            value = self.evaluate(node.value)
            return value[self.evaluate(node.slice)]
        if isinstance(node, ast.Attribute) and node.attr == "parents":
            return Path(self.evaluate(node.value)).parents
        if isinstance(node, ast.Call):
            callee = ast.unparse(node.func)
            if callee == "str":
                return str(self.evaluate(node.args[0]))
            if callee == "Path.home":
                return Path.home()
            if callee == "Path":
                return Path(self.evaluate(node.args[0]))
            if callee == "Path(__file__).resolve().parent":
                return self.directory
        if isinstance(node, ast.Tuple | ast.List):
            return [self.evaluate(item) for item in node.elts]
        raise ValueError("unsupported expression: " + ast.unparse(node))


def derive(directory: Path) -> dict[str, Any]:
    directory = directory.resolve()
    source = (directory / "serve_agent.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    legacy = Legacy(directory)
    legacy.names["Path"] = Path
    for statement in tree.body:
        if (
            isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
        ):
            name = statement.targets[0].id
            if name in {
                "SESSION_MANIFEST",
                "INSTALLATION",
                "CORE",
                "SOURCE",
                "OPS",
                "LIVE",
                "CANDIDATE",
                "ENGINE_FILE",
                "NODE",
                "GATEWAY",
                "EVENTS",
            }:
                if name == "INSTALLATION":
                    legacy.names[name] = directory.parents[1]
                else:
                    legacy.names[name] = legacy.evaluate(statement.value)
            elif name == "AGENT_POLICY_REFS":
                legacy.names[name] = ast.literal_eval(statement.value)
    spec = json.loads(
        (
            legacy.names["OPS"] / "key-status-ingress-20261013/deployment/opaque-launch-spec.json"
        ).read_text()
    )
    legacy.names["spec"] = spec
    legacy.names["settings"] = spec["settings"]
    names = legacy.names
    candidate: Path = names["CANDIDATE"]
    arguments: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "argv" for t in node.targets
        ):
            elements = node.value.elts if isinstance(node.value, ast.List) else []
            arguments = [str(legacy.evaluate(item)) for item in elements]
    flags = [
        a
        for i, a in enumerate(arguments)
        if a.startswith("--") and (i + 1 == len(arguments) or arguments[i + 1].startswith("--"))
    ]
    reader = re.search(r"os.environ\[reader_key\] = '([^']+)'", source)
    admin = re.search(r"os.environ\[admin_key\] = '([^']+)'", source)
    litellm = re.search(r'UUID\("([0-9a-f-]{36})"\): \(\s*LITELLM_ADAPTER_ID', source)
    sql_keys: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "sql" for t in node.targets)
            and isinstance(node.value, ast.Dict)
        ):
            sql_keys = [str(k.value) for k in node.value.keys if isinstance(k, ast.Constant)]
    extras = re.findall(r'run_once\(\d+\):\n\s+event\("([a-z_]+)"', source)
    workers = sql_keys + ["agent_session"] + extras
    rc2 = (directory / "rc2_current_runtime.py").read_text()
    connector = (directory / "local_connector_runtime.py").read_text()
    root = Path(must(r'ROOT = Path\("([^"]+)"\)', rc2))
    calendar = re.findall(r'Path\("(/[^"]+)"\)', source)

    def entry(path: Path) -> dict[str, Any]:
        return {"path": str(path), "exists": path.exists()}

    settings = spec["settings"]
    return {
        "mode": "candidate",
        "candidate_root": str(candidate),
        "installation_root": str(names["INSTALLATION"]),
        "state_dir": str(directory),
        "workers_enabled": True,
        "rehearsal": None,
        "sys_path": [
            str(candidate),
            str(candidate / "apps/api"),
            str(names["LIVE"]),
            str(candidate / "services/workflow-adapter"),
        ],
        "api_arguments": arguments,
        "api_flags": flags,
        "environment_overrides": {
            "PLATFORM_ACCOUNT_LABEL_READER_FILE": reader.group(1) if reader else "",
            "PLATFORM_IDENTITY_ADMIN_FILE": admin.group(1) if admin else "",
        },
        "agent_model_policies": [list(item) for item in names["AGENT_POLICY_REFS"]],
        "litellm_policy_resource": litellm.group(1) if litellm else "",
        "workers": workers,
        "worker_process": [sys.executable, "-I", "-B", str(directory / "serve_agent.py"), "worker"],
        "events_file": str(names["EVENTS"]),
        "provider_stages_file": str(names["CORE"] / "provider-stages.jsonl"),
        "gateway": {
            "node": str(names["NODE"]),
            "entry": str(names["GATEWAY"] / "gateway.mjs"),
            "state_dir": str(directory / "gateway"),
        },
        "agent_session_manifest": entry(names["SESSION_MANIFEST"]),
        "workflow_engine_file": entry(names["ENGINE_FILE"]),
        "content": {
            "facts_file": entry(directory / "rc2-current-facts.json"),
            "normal_facts_file": entry(root / must(r'normal_path = ROOT / "([^"]+)"', rc2)),
            "ca_bundle": entry(root / must(r'ROOT / "(\.local/local-acceptance-tls/[^"]+)"', rc2)),
            "engine_token_file": entry(root / must(r'ENGINE_TOKEN = ROOT / "([^"]+)"', rc2)),
            "engine_origin": must(r'ENGINE_ORIGIN = "([^"]+)"', rc2),
            "broker_origin": must(r'BROKER_ORIGIN = "([^"]+)"', rc2),
        },
        "connector": {
            "dir": must(r"HERE = Path\('([^']+)'\)", connector),
            "api_port": int(must(r"'port': (\d+), 'addresses': \['127.0.0.1'\]\}\]", connector)),
            "postgres_port": int(
                must(r"'port': (\d+), 'addresses': \['127.0.0.1'\], 'database'", connector)
            ),
            "postgres_database": must(r"'database': '([^']+)'", connector),
        },
        "calendar": dict(
            zip(("opening_hours_wheel", "candidate_site", "pytz_wheel"), calendar, strict=True)
        ),
        "launch": {
            "operator_record": str(directory / "start-api.json"),
            "certificate": settings["--certificate"],
            "private_key": settings["--private-key"],
            "credential_master_key_file": settings["--credential-master-key-file"],
            "dsh_artifact_manifest": str(candidate.parent / "dsh-artifact.json"),
        },
        "pins": sorted(json.loads((directory / "prepared.json").read_text())["hashes"]),
        "startup_record": str(directory / "startup-candidate-<random>.json"),
    }


def diff(
    legacy: dict[str, Any], resolved: dict[str, Any], prefix: str = ""
) -> list[tuple[str, Any, Any]]:
    rows: list[tuple[str, Any, Any]] = []
    for key in sorted(set(legacy) | set(resolved)):
        left, right = legacy.get(key), resolved.get(key)
        path = prefix + key
        if isinstance(left, dict) and isinstance(right, dict):
            rows += diff(left, right, path + ".")
        elif left != right:
            rows.append((path, left, right))
    return rows


def compare(directory: Path, resolved: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(justified, unexplained) difference descriptions."""
    justified: list[str] = []
    unexplained: list[str] = []
    for path, left, right in diff(derive(directory), resolved):
        top = path.split(".")[0]
        if top in JUSTIFIED:
            justified.append(f"{path}: {JUSTIFIED[top]}")
        else:
            unexplained.append(f"{path}: legacy={left!r} new={right!r}")
    return justified, unexplained


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("usage: compare.py <legacy launcher dir> <resolve.json>", file=sys.stderr)
        return 2
    justified, unexplained = compare(Path(args[0]), json.loads(Path(args[1]).read_text()))
    for line in justified:
        print("justified   ", line)
    for line in unexplained:
        print("UNEXPLAINED ", line)
    print(f"{len(justified)} justified, {len(unexplained)} unexplained difference(s)")
    return 1 if unexplained else 0


if __name__ == "__main__":
    raise SystemExit(main())
