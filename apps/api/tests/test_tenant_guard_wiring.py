from __future__ import annotations

import ast
from pathlib import Path

MANAGES_TENANCY = True
BASE = Path(__file__).resolve().parents[1] / "agent_platform_api"
# Every production construction of these must receive the cross-tenant guard.
GUARDED = {
    "ModelingService",
    "RuntimeDependencyValidator",
    "AgentAssemblyService",
    "AgentRuntimeAdministration",
    "AccessApplication",
}
SITES = ("main.py", "authorization/configuration.py")


def _calls(path: Path, names: set[str]) -> list[tuple[str, int, set[str]]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names:
            found.append((node.func.id, node.lineno, {k.arg for k in node.keywords if k.arg}))
    return found


def test_every_production_construction_receives_the_reference_guard() -> None:
    seen: set[str] = set()
    for site in SITES:
        for name, line, keywords in _calls(BASE / site, GUARDED):
            seen.add(name)
            assert "references" in keywords, f"{site}:{line} {name}(...) lacks references="
    assert seen == GUARDED, f"constructions not found: {GUARDED - seen}"


def test_modeling_service_rebuilds_keep_the_guard() -> None:
    sites = [c for c in _calls(BASE / "main.py", {"ModelingService"})]
    assert len(sites) >= 3 and all("references" in keywords for _n, _l, keywords in sites)


def test_dependency_validator_fallbacks_are_completed_by_composition() -> None:
    text = (BASE / "agent/composition.py").read_text(encoding="utf-8")
    assert "runtime_dependencies.references = Guard(PostgresReferenceTenants(dsn))" in text
