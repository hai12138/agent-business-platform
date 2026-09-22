"""Source guard for the platform's REST-only Workflow boundary (not runtime evidence)."""

from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = re.compile(
    r"\bACT_[A-Z_]+\b|org\.flowable\.|jdbc:|\bDriverManager\b|"
    r"\b(?:from|import)\s+flowable\b"
)
DOMAIN_IMPORT = re.compile(r"(?:from|import).*\b(?:flowable|workflow_adapter)\b", re.IGNORECASE)


def violations(path: str, source: str) -> list[str]:
    # Infrastructure wiring and Spike documents are outside scanned production roots.
    # The adapter still may NOT import JDBC/Java or query private tables.
    patterns = [PRIVATE]
    if path.startswith("apps/api/agent_platform_api/business/"):
        patterns.append(DOMAIN_IMPORT)
    return [
        f"{path}:{number}"
        for number, line in enumerate(source.splitlines(), 1)
        if any(pattern.search(line) for pattern in patterns)
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        for bad in (
            "select * from ACT_RU_TASK",
            "import org.flowable.engine.TaskService;",
            "jdbc:postgresql://flowable-db/db",
            "from flowable import engine",
        ):
            assert violations("modules/example.py", bad)
        assert violations(
            "apps/api/agent_platform_api/business/example.py", "import workflow_adapter"
        )
        assert not violations("modules/example.py", "artifact_revision = 1")
        print("PASS: workflow boundary negative and false-positive fixtures")
        return 0
    result = subprocess.run(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "apps",
            "services",
            "modules",
            "migrations",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    findings: list[str] = []
    count = 0
    for name in sorted(set(result.stdout.splitlines())):
        path = ROOT / name
        if path.suffix not in {".py", ".java", ".ts", ".tsx", ".js", ".mjs", ".sql"}:
            continue
        if name == "services/workflow-adapter/smoke.py":
            # Gate orchestrator inspects engine's JDBC configuration/log marker, never uses JDBC.
            continue
        findings.extend(violations(name, path.read_text(encoding="utf-8")))
        count += 1
    for finding in findings:
        print("FAIL: " + finding)
    print(f"{'FAIL' if findings else 'PASS'}: {count} code files; REST-only Workflow boundary")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
