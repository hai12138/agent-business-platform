"""Installed qualification port; absent issuers remain fail closed."""

from dataclasses import dataclass
from typing import Protocol

from .domain import Blueprint


@dataclass(frozen=True)
class PluginQualificationFact:
    key: str
    qualified: bool
    detail: str


class PluginQualificationPort(Protocol):
    def facts(self, blueprint: Blueprint) -> tuple[PluginQualificationFact, ...]: ...


def require_plugin_qualification(
    blueprint: Blueprint, qualification: PluginQualificationPort | None
) -> None:
    if blueprint.schema_version != "5":
        return
    facts = () if qualification is None else qualification.facts(blueprint)
    if not facts or not all(fact.qualified for fact in facts):
        raise ValueError("plugin_runtime_qualification_required")
