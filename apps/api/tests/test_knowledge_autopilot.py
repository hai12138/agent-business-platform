"""CR-KNOWLEDGE-SIMPLIFY-20261207: auto-process captures, starts without a budget and publishes."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.autopilot import KnowledgeAutopilot


class Memory(KnowledgeAutopilot):
    def __init__(self, *args: Any) -> None:
        super().__init__("", *args)
        self.rows: dict[tuple[Any, int], dict[str, Any]] = {}

    def _row(self, asset_id: Any, revision: int) -> Any:
        return self.rows.get((asset_id, revision))

    def _open(self) -> Any:
        return [r for r in self.rows.values() if r["state"] == "processing"]

    def _save(self, asset_id: Any, revision: int, actor: Any, **kw: Any) -> Any:
        row = {"asset_id": asset_id, "source_revision": revision, "actor_id": actor,
               "generation_id": kw.get("generation"), "command_id": kw.get("command"),
               "publication_id": kw.get("publication"), "state": kw["state"],
               "error_code": kw.get("error")}  # fmt: skip
        self.rows[(asset_id, revision)] = row
        return row


ASSET, GEN, CMD, PUB = (uuid.uuid4() for _ in range(4))
ACTOR = Subject(uuid.uuid4(), SubjectKind.HUMAN)


def services(
    status: str = "completed", choices: int = 1, diagnostic: str | None = None
) -> tuple[Any, Any, Any, list[Any]]:
    calls: list[Any] = []
    from agent_platform_api.content.configuration import ExactConfigurationReference

    exact = ExactConfigurationReference.model_validate(
        {"id": str(uuid.uuid4()), "revision": 1, "sha256": "b" * 64}
    )
    ref = SimpleNamespace(reference=lambda: exact)
    configurations = SimpleNamespace(
        options=lambda a, actor, t: (2, [ref] * choices),
        capture=lambda a, body, actor, t: (
            calls.append(("capture", body)) or SimpleNamespace(id=GEN)
        ),
    )
    execution = SimpleNamespace(
        start=lambda a, body, actor, t: (
            calls.append(("start", body)) or SimpleNamespace(command=SimpleNamespace(id=CMD))
        ),
        read=lambda a, c, actor, t: SimpleNamespace(
            state=SimpleNamespace(status=status, diagnostic_code=diagnostic)
        ),
    )
    report = SimpleNamespace(digest=lambda: "a" * 64)

    class Tx:
        def __enter__(self) -> None: ...
        def __exit__(self, *a: Any) -> None: ...

    publications = SimpleNamespace(
        repository=SimpleNamespace(transaction=Tx),
        report=lambda c, actor, t, publish, read_only: report,
        publish=lambda a, body, actor, t: (
            calls.append(("publish", body)) or SimpleNamespace(id=PUB)
        ),
    )
    return configurations, execution, publications, calls


def test_request_starts_without_a_budget_and_is_idempotent_per_revision() -> None:
    configurations, execution, publications, calls = services()
    pilot = Memory(configurations, execution, publications)
    first = pilot.request(ASSET, ACTOR)
    again = pilot.request(ASSET, ACTOR)
    assert first["state"] == "processing" and again["command_id"] == CMD
    starts = [b for k, b in calls if k == "start"]
    assert len(starts) == 1 and starts[0].budget_id is None and starts[0].kind == "process"


def test_completed_processing_is_published_and_failures_are_recorded() -> None:
    configurations, execution, publications, calls = services()
    pilot = Memory(configurations, execution, publications)
    pilot.request(ASSET, ACTOR)
    assert pilot.tick() == 1 and pilot.rows[(ASSET, 2)]["state"] == "published"
    published = [b for k, b in calls if k == "publish"][0]
    assert published.command_id == CMD and published.expected_revision == 2
    configurations, execution, publications, _ = services(status="failed")
    failing = Memory(configurations, execution, publications)
    failing.request(ASSET, ACTOR)
    failing.tick()
    assert failing.rows[(ASSET, 2)]["state"] == "failed"
    assert failing.rows[(ASSET, 2)]["error_code"] == "processing_failed"
    configurations, execution, publications, _ = services(choices=0)
    assert (
        Memory(configurations, execution, publications).request(ASSET, ACTOR)["error_code"]
        == "no_configuration"
    )


def test_agent_retrieval_uses_the_newest_published_revision_never_an_older_one() -> None:
    from agent_platform_api.agent.domain import ResourceReference
    from agent_platform_api.content.agent_retrieval import AgentKnowledgeRetrieval

    asked: list[int] = []
    publications = SimpleNamespace(
        latest_revision=lambda asset: latest,
        by_version=lambda asset, revision: asked.append(revision) or revision,
    )
    retrieval = AgentKnowledgeRetrieval.__new__(AgentKnowledgeRetrieval)
    retrieval.publications = publications  # type: ignore[assignment]
    reference = ResourceReference(resource_id=ASSET, version="2")
    for latest, expected in ((3, 3), (None, 2), (1, 2)):
        retrieval.publication(reference)
        assert asked[-1] == expected


def test_a_failed_command_keeps_its_specific_reason() -> None:
    configurations, execution, publications, _ = services(
        status="failed", diagnostic="knowledge_embedding_failed"
    )
    pilot = Memory(configurations, execution, publications)
    pilot.request(ASSET, ACTOR)
    pilot.tick()
    assert pilot.rows[(ASSET, 2)]["error_code"] == "knowledge_embedding_failed"


def test_a_processing_row_shows_the_progress_the_processor_last_saw() -> None:
    from agent_platform_api.content import progress_board
    from agent_platform_api.content.autopilot import with_progress

    row = {"state": "processing", "command_id": CMD}
    assert with_progress(row)["progress"] is None  # type: ignore[index]
    progress_board.record(CMD, progress_board.Progress(42, "parsing"))
    assert with_progress(row)["progress"] == {"percent": 42, "stage": "parsing"}  # type: ignore[index]
    assert with_progress({**row, "state": "failed"}) == {**row, "state": "failed"}
    assert with_progress(None) is None
    progress_board.clear(CMD)


class Latest(Memory):
    def latest(self, asset_id: Any) -> Any:
        rows = [r for (a, _), r in self.rows.items() if a == asset_id]
        return max(rows, key=lambda r: r["source_revision"]) if rows else None


def test_stopping_a_processing_run_is_recorded_never_published_and_restartable() -> None:
    configurations, execution, publications, calls = services()
    pilot = Latest(configurations, execution, publications)
    pilot.request(ASSET, ACTOR)
    stopped = pilot.stop(ASSET, ACTOR)
    assert stopped is not None and stopped["state"] == "failed"
    assert stopped["error_code"] == "stopped_by_user" and stopped["command_id"] == CMD
    assert pilot.tick() == 0 and not [k for k, _ in calls if k == "publish"]
    again = pilot.request(ASSET, ACTOR)
    assert again["state"] == "processing" and len([k for k, _ in calls if k == "start"]) == 2


def test_stopping_changes_nothing_that_is_not_processing_and_needs_read_authority() -> None:
    configurations, execution, publications, _ = services()
    pilot = Latest(configurations, execution, publications)
    assert pilot.stop(ASSET, ACTOR) is None
    pilot.request(ASSET, ACTOR)
    pilot.tick()
    published = pilot.stop(ASSET, ACTOR)
    assert published is not None and published["state"] == "published"

    def denied(*_args: Any) -> Any:
        raise PermissionError("denied")

    configurations, execution, publications, _ = services()
    configurations.options = denied
    guarded = Latest(configurations, execution, publications)
    guarded.rows[(ASSET, 2)] = {"state": "processing", "source_revision": 2}
    try:
        guarded.stop(ASSET, ACTOR)
    except PermissionError:
        pass
    else:
        raise AssertionError("stop must authorize first")
    assert guarded.rows[(ASSET, 2)]["state"] == "processing"
