"""Compile a bounded executable artifact; never deploy user XML verbatim."""

import re
from dataclasses import dataclass

from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.executable import require_executable
from agent_platform_api.business.plugin_qualification import PluginQualificationPort

from .graph import DeploymentNotReady as DeploymentNotReady


@dataclass(frozen=True)
class CompiledWorkflow:
    xml: str
    process_key: str


def compile_workflow(
    blueprint: Blueprint,
    process_key: str,
    plugin_qualification: PluginQualificationPort | None = None,
) -> CompiledWorkflow:
    graph = require_executable(blueprint, plugin_qualification)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,159}", process_key):
        raise DeploymentNotReady("invalid platform process key")
    return CompiledWorkflow(graph.compile(process_key), process_key)
