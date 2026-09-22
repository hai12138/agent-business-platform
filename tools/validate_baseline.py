from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs" / "baseline"

REQUIRED_FILES = (
    "README.md",
    "PRODUCT_BASELINE.md",
    "DOMAIN_MODEL.md",
    "ARCHITECTURE_BASELINE.md",
    "UI_BASELINE.md",
    "FROZEN_UI_RULES.md",
    "TECH_STACK.md",
    "DEPENDENCY_BASELINE.md",
    "V1_DOD.md",
    "EXECUTION_PROTOCOL.md",
)

REQUIRED_TEXT: dict[str, tuple[str, ...]] = {
    "PRODUCT_BASELINE.md": (
        "No fixed Business list or Business Template",
        "Business AI",
        "Business Role",
        "Business Permission Policy",
        "Published Business Capability",
        "Conversation Context",
        "Data Egress Policy",
        "WeCom",
        "Feishu",
    ),
    "ARCHITECTURE_BASELINE.md": (
        "Control Plane",
        "Runtime Plane",
        "Transactional Outbox",
        "Business Timeline",
        "Technical Trace",
        "Audit Log",
    ),
    "UI_BASELINE.md": (
        "P3nNWP4bZcvk4AezStR52E",
        "36 formal page groups / 169 formal product boards",
        "CONFLICT REPORT",
    ),
    "FROZEN_UI_RULES.md": (
        "新增知识需求",
        "No Business Template",
        "Agent Builder",
        "Business Workflow",
        "same exact version",
        "frontend-f9-antidrift.mjs",
    ),
    "TECH_STACK.md": (
        "GATE-WF-01",
        "GATE-DSH-01",
        "GATE-DEP-01",
        "Internal mirror gate",
        "OPA",
        "Kafka",
    ),
    "V1_DOD.md": (
        "Real procurement",
        "Real work order",
        "Third unprepared Business",
        "Automated PASS",
        "Human Visual Approval Pending",
        "Real Integration Pending",
        "Blocked",
    ),
    "EXECUTION_PROTOCOL.md": (
        "Change Request",
        "Mandatory stop conditions",
        "Never push automatically",
        "PASS_WITH_LIMITATIONS",
    ),
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def main() -> int:
    failures: list[str] = []

    for name in REQUIRED_FILES:
        path = BASELINE / name
        if not path.is_file():
            failures.append(f"missing baseline file: docs/baseline/{name}")

    agents_path = ROOT / "AGENTS.md"
    if not agents_path.is_file():
        failures.append("missing AGENTS.md")
        agents = ""
    else:
        agents = read(agents_path)

    for name in REQUIRED_FILES:
        reference = f"docs/baseline/{name}"
        if reference not in agents:
            failures.append(f"AGENTS.md does not reference {reference}")

    readme_path = BASELINE / "README.md"
    if readme_path.is_file():
        readme = read(readme_path)
        priority_markers = (
            "P0 — Frozen Baseline",
            "P1 — Figma Formal Boards",
            "P2 — Contracts and schemas",
            "P3 — Current production code",
            "P4 — Mock and test data",
            "P5 — Model assumptions",
        )
        positions = [readme.find(marker) for marker in priority_markers]
        if -1 in positions or positions != sorted(positions):
            failures.append("docs/baseline/README.md has an incomplete priority order")

    for name, needles in REQUIRED_TEXT.items():
        path = BASELINE / name
        if not path.is_file():
            continue
        content = read(path)
        for needle in needles:
            if needle not in content:
                failures.append(f"docs/baseline/{name} is missing required text: {needle}")

    supporting_paths = (
        ROOT / "docs" / "adr" / "README.md",
        ROOT / "docs" / "frontend" / "FROZEN-UI-RULES.md",
        ROOT / "docs" / "frontend" / "FIGMA_IMPLEMENTATION_MAP.md",
        ROOT / "tools" / "frontend-f9-antidrift.mjs",
    )
    for path in supporting_paths:
        if not path.is_file():
            failures.append(f"missing supporting evidence: {path.relative_to(ROOT)}")

    if failures:
        print("FAIL")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("PASS")
    print(f"- {len(REQUIRED_FILES)} canonical baseline files present")
    print("- AGENTS.md references every baseline file")
    print("- Source-of-Truth order and frozen guardrails are present")
    print("- ADR, F9 rule, Figma map and anti-drift evidence links exist")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
