from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
EXACT_SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?$")
PYTHON_PIN = re.compile(r"^[A-Za-z0-9_.-]+(?:\[[^]]+\])?==[0-9][0-9A-Za-z.+-]*$")
DIGEST_REFERENCE = re.compile(r"^[^\s]+:[^\s]+@sha256:[0-9a-f]{64}$")
FLOWABLE_TABLE_REFERENCE = re.compile(r"(?<![A-Za-z0-9_])ACT_")


class Report:
    def __init__(self) -> None:
        self.failures: list[str] = []
        self.limitations: list[str] = []

    def check(self, condition: bool, message: str) -> None:
        if condition:
            print(f"PASS: {message}")
        else:
            self.failures.append(message)
            print(f"FAIL: {message}")

    def limitation(self, message: str) -> None:
        self.limitations.append(message)
        print(f"PASS_WITH_LIMITATIONS: {message}")


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def validate() -> int:
    report = Report()
    required_directories = [
        "apps/web",
        "apps/api",
        "services/workflow-adapter",
        "services/dsh-gateway",
        "services/identity-adapter",
        "modules",
        "contracts",
        "migrations",
        "infra",
        "third_party",
        "tests",
        "docs/adr",
        "docs/tasks",
    ]
    report.check(
        all((ROOT / directory).is_dir() for directory in required_directories),
        "required repository structure exists",
    )

    required_files = [
        "THIRD_PARTY_MANIFEST.yaml",
        "THIRD_PARTY_NOTICES.md",
        "LICENSE_INVENTORY.md",
        "infra/images.lock",
        "infra/mirror-manifest.yaml",
        "pnpm-lock.yaml",
        "apps/api/uv.lock",
        ".env.example",
        "docs/tasks/S0-engineering-baseline.md",
    ]
    report.check(
        all((ROOT / file_name).is_file() for file_name in required_files),
        "required manifests, locks, environment example, and task record exist",
    )

    for package_file in ["package.json", "apps/web/package.json"]:
        package = json.loads(read(package_file))
        dependency_values = [
            *package.get("dependencies", {}).values(),
            *package.get("devDependencies", {}).values(),
        ]
        report.check(
            all(EXACT_SEMVER.fullmatch(value) for value in dependency_values),
            f"{package_file} uses exact dependency versions",
        )

    root_package = json.loads(read("package.json"))
    report.check(
        root_package.get("packageManager") == "pnpm@10.28.2",
        "pnpm package-manager version is exact",
    )

    pyproject = tomllib.loads(read("apps/api/pyproject.toml"))
    python_dependencies = [
        *pyproject["project"]["dependencies"],
        *pyproject["dependency-groups"]["dev"],
    ]
    report.check(
        all(PYTHON_PIN.fullmatch(value) for value in python_dependencies),
        "Python direct dependencies use exact versions",
    )
    report.check(
        pyproject["project"]["requires-python"] == "==3.12.7",
        "Python runtime version is exact",
    )

    compose = read("infra/compose.yaml")
    image_lock = read("infra/images.lock")
    locked_references = re.findall(r"^\s+reference:\s+(\S+)$", image_lock, re.MULTILINE)
    report.check(
        len(locked_references) == 3
        and all(
            DIGEST_REFERENCE.fullmatch(reference) for reference in locked_references
        ),
        "image lock contains three exact digest references",
    )
    report.check(
        all(reference in compose for reference in locked_references),
        "Compose references match the image lock",
    )
    report.check(":latest" not in compose.lower(), "Compose forbids latest images")

    # The repository owner removed the GitHub Actions pipeline (2026-12-18); a workflow added
    # later must still pin its actions to immutable commit SHAs.
    workflows = sorted((ROOT / ".github/workflows").glob("*.y*ml"))
    action_pins = [
        pin
        for path in workflows
        for pin in re.findall(
            r"uses:\s+[^@\s]+@([^\s#]+)", path.read_text(encoding="utf-8")
        )
    ]
    report.check(
        all(re.fullmatch(r"[0-9a-f]{40}", pin) for pin in action_pins),
        "CI actions, if any, use immutable commit SHAs",
    )

    manifest = read("THIRD_PARTY_MANIFEST.yaml")
    frozen_markers = [
        "version: 8.0.0",
        "version: 18.28.0",
        "ddefc45fbc7f8e46dd73185e68295696d1297887",
        "version: 26.7.4",
        "version: 1.43.0",
        "63a3d1228870250e859ccd94133fe478821093f71dd37f05e0baa0c6fea26623",
    ]
    report.check(
        all(marker in manifest for marker in frozen_markers),
        "verified Phase 3 versions and hashes are preserved",
    )
    report.check(
        manifest.count("status: candidate_pin") == 2
        and "name: LiteLLM" in manifest
        and "name: RAGFlow" in manifest,
        "LiteLLM and RAGFlow remain unconsumed candidates",
    )

    code_roots = [ROOT / "apps", ROOT / "services", ROOT / "modules"]
    code_suffixes = {".py", ".ts", ".tsx", ".js", ".mjs", ".java", ".sql"}
    code_files = [
        path
        for code_root in code_roots
        for path in code_root.rglob("*")
        if path.is_file()
        and path.suffix in code_suffixes
        and not {".venv", "node_modules", "dist"}.intersection(path.parts)
    ]
    report.check(
        all(
            FLOWABLE_TABLE_REFERENCE.search(path.read_text(encoding="utf-8")) is None
            for path in code_files
        ),
        "production code has no Flowable ACT_* table references",
    )

    report.limitation("organization mirror targets are pending")
    report.limitation(
        "LiteLLM has no selected pin; RAGFlow v1.0.0-rc2 is selected and remains unconsumed pending GATE-DEP-01"
    )
    gateway_pin_path = ROOT / "services" / "dsh-gateway" / "artifact.lock.json"
    gateway_pin = json.loads(gateway_pin_path.read_text(encoding="utf-8"))
    report.check(
        bool(re.fullmatch(r"[0-9a-f]{64}", gateway_pin.get("sha256", "")))
        and f"gateway_sha256: {gateway_pin['sha256']}" in manifest
        and gateway_pin.get("source_commit")
        == "ddefc45fbc7f8e46dd73185e68295696d1297887"
        and gateway_pin.get("source_tag") == "dsh-v0.1.6-alpha.2"
        and gateway_pin.get("runtime") == "node@24.13.0",
        "DSH Gateway immutable artifact/source/runtime pin matches manifest",
    )
    print(
        "INFO: GATE-DSH-01 evidence is in docs/tasks/GATE-DSH-01-reproducible-gateway.md; "
        "this static check does not rebuild or execute the artifact"
    )
    print(
        "INFO: Flowable GATE-WF-01 current REST/Compose acceptance is recorded in "
        "docs/tasks/GATE-WF-01-flowable-rest-smoke.md; this static validator does not rerun it"
    )

    if report.failures:
        print(f"RESULT: FAIL ({len(report.failures)} failed checks)")
        return 1
    if report.limitations:
        print(
            f"RESULT: PASS_WITH_LIMITATIONS ({len(report.limitations)} recorded limitations)"
        )
        return 0
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(validate())
