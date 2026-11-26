"""One place that decides which model reference an agent configuration selects."""

from __future__ import annotations

from agent_platform_api.business.domain import ResourceReference

from .domain import AgentConfiguration


def resolve_agent_model(configuration: AgentConfiguration) -> ResourceReference | None:
    """The registered model chosen directly, else the legacy policy used only as a selector.

    The returned reference is what every execution path resolves; a policy never contributes
    limits. `model` is a registry reference; `model_policy` (hidden direct-model policy or a
    legacy policy revision) is what admission rows and frozen guards still record.
    """
    return configuration.model or configuration.model_policy


def agent_policy_reference(configuration: AgentConfiguration) -> ResourceReference | None:
    """The policy revision recorded in admissions and compared by the database guards."""
    return configuration.model_policy


def has_model(configuration: AgentConfiguration) -> bool:
    return resolve_agent_model(configuration) is not None
