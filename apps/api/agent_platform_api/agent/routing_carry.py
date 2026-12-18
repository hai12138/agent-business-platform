"""A version differing from an earlier one only by channels keeps that version's routing test."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from agent_platform_api.business.version import snapshot_hash

from .domain import AgentVersion
from .routing_evaluation_domain import AgentRoutingEvaluationRun

CARRY_SEARCH_VERSIONS = 10


class _CompletedRuns(Protocol):
    def latest_completed(
        self, agent_version_id: UUID, agent_hash: str
    ) -> AgentRoutingEvaluationRun | None: ...


@dataclass(frozen=True)
class RoutingRun:
    run: AgentRoutingEvaluationRun
    version: AgentVersion
    carried: bool


def routing_signature(version: AgentVersion) -> str:
    """Everything the routing test depends on: the whole configuration except the channels, and
    every assembled capability (publication, candidate, digest, versions)."""
    configuration = version.configuration.model_dump(mode="json")
    configuration.pop("channel_intent", None)
    return snapshot_hash(
        {
            "configuration": configuration,
            "capabilities": [item.model_dump(mode="json") for item in version.capabilities],
        }
    )


def routing_run(
    repository: _CompletedRuns,
    version: AgentVersion,
    versions: Callable[[], Sequence[AgentVersion]],
) -> RoutingRun | None:
    """The version's own latest completed run; failing that, the latest completed run of the
    newest earlier version of the same agent (at most 10 looked at) with the same signature."""
    own = repository.latest_completed(version.id, version.integrity_hash)
    if own is not None:
        return RoutingRun(own, version, False)
    earlier = sorted(
        (item for item in versions() if item.id != version.id and item.revision < version.revision),
        key=lambda item: item.revision,
        reverse=True,
    )[:CARRY_SEARCH_VERSIONS]
    if not earlier:
        return None
    signature = routing_signature(version)
    for older in earlier:
        if routing_signature(older) != signature:
            continue
        run = repository.latest_completed(older.id, older.integrity_hash)
        if run is not None:
            return RoutingRun(run, older, True)
    return None
