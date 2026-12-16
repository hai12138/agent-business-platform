# ruff: noqa: E501
"""An embedding input whose first dispatch ended unknown must not shut that exact text out for ever."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import psycopg
import pytest
from pydantic import SecretStr
from test_access_postgres import DSN
from test_knowledge_execution import budget as make_budget
from test_knowledge_execution import command as make_command

from agent_platform_api.content.execution_broker import NormalKnowledgeBroker
from agent_platform_api.content.execution_domain import ExecutionBudget, ExecutionCommand
from agent_platform_api.content.execution_repository import PostgresKnowledgeExecution
from agent_platform_api.content_provider.domain import BrokerError, canonical, sha

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = "platform_knowledge_execution"
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture(scope="module")
def database() -> Iterator[str]:
    assert DSN is not None
    name = "abp_embed_" + uuid4().hex[:8]
    dsn = DSN.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    sys.path.insert(0, str(ROOT))
    try:
        from tools.deploy.migrate import migrate

        migrate(dsn, out=lambda _line: None)
        yield dsn
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


class Authority:
    def require(self, command: ExecutionCommand, budget: ExecutionBudget) -> None: ...
    def inputs(self, command: ExecutionCommand, inputs: tuple[str, ...]) -> None: ...
    def secret(self, budget: ExecutionBudget) -> SecretStr:
        return SecretStr("synthetic-no-real-provider-key")


class Provider:
    calls = 0
    lose = False

    def send(
        self, admission: Any, body: bytes, secret: SecretStr, *, before_send: Callable[[], float]
    ) -> bytes:
        before_send()
        self.calls += 1
        if self.lose:
            raise TimeoutError("synthetic_response_loss")
        value = json.loads(body)
        return canonical({
            "object": "list", "model": value["model"],
            "data": [{"object": "embedding", "index": i, "embedding": [0.1, 0.2]} for i, _ in enumerate(value["input"])],
            "usage": {"total_tokens": 2},
        })  # fmt: skip


class Scene:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.repo = PostgresKnowledgeExecution(dsn)
        self.budget = make_budget()
        self.engine = uuid4()
        self.provider, self.token = Provider(), SecretStr("synthetic-engine-credential")
        self.broker = NormalKnowledgeBroker(
            self.repo, engine_id=self.engine, token_sha256=sha(self.token.get_secret_value().encode()),
            model_handle="normal-embedding", authority=Authority(), transport=self.provider,
        )  # fmt: skip
        with psycopg.connect(dsn) as c:
            c.execute("SET session_replication_role = replica")
            c.execute(
                f"INSERT INTO {SCHEMA}.budget (id,owner_id,generation_id,idempotency_key,payload,event_id) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    self.budget.id,
                    self.budget.owner_id,
                    self.budget.generation_id,
                    self.budget.idempotency_key,
                    json.dumps(self.budget.model_dump(mode="json")),
                    uuid4(),
                ),
            )

    def start(self) -> ExecutionCommand:
        value = make_command(self.budget).model_copy(update={"engine_id": self.engine})
        with psycopg.connect(self.dsn) as c:
            c.execute("SET session_replication_role = replica")
            c.execute(
                f"INSERT INTO {SCHEMA}.command (id,actor_id,asset_id,generation_id,budget_id,engine_id,idempotency_key,payload,status,revision,event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'running',2,%s)",
                (
                    value.id,
                    value.actor_id,
                    value.asset_id,
                    value.generation_id,
                    value.budget_id,
                    value.engine_id,
                    value.idempotency_key,
                    json.dumps(value.model_dump(mode="json")),
                    uuid4(),
                ),
            )
            for revision, status in ((1, "queued"), (2, "running")):
                state = {
                    "command_id": str(value.id),
                    "revision": revision,
                    "status": status,
                    "diagnostic_code": None,
                    "result": None,
                    "created_at": value.created_at.isoformat(),
                }
                c.execute(
                    f"INSERT INTO {SCHEMA}.state (command_id,revision,payload,event_id) VALUES (%s,%s,%s,%s)",
                    (value.id, revision, json.dumps(state), uuid4()),
                )
        return value

    def embed(self, *texts: str) -> bytes:
        return self.broker.execute(
            self.token,
            self.engine,
            canonical({"model": "normal-embedding", "input": list(texts)}),
            uuid4(),
        )

    def retire(self, command: UUID, status: str) -> None:
        state = self.repo.state(command)
        if status == "failed":
            self.repo.abandon(command, "run_failed")
        self.repo.transition(
            command,
            state.revision,
            cast(Any, status),
            diagnostic_code=None if status == "completed" else "x",
        )

    def count(self, table: str, command: UUID) -> int:
        with psycopg.connect(self.dsn) as c:
            column = "command_id"
            row = c.execute(
                f"SELECT count(*) FROM {SCHEMA}.{table} WHERE {column}=%s", (command,)
            ).fetchone()
        assert row is not None
        return int(row[0])


@pytest.fixture
def scene(database: str) -> Scene:
    return Scene(database)


CHUNKS = ("第一段：设备报修流程说明。", "第二段：谁来审批。", "第三段：完成后的归档。")


def test_a_text_whose_first_dispatch_was_unknown_can_be_embedded_by_a_later_command(
    scene: Scene,
) -> None:
    first = scene.start()
    assert scene.embed("file-title.txt")  # the title succeeds
    scene.provider.lose = True
    with pytest.raises(BrokerError, match="unknown"):
        scene.embed(*CHUNKS)  # the chunk batch ends unknown (lost answer)
    assert scene.provider.calls == 2
    scene.retire(first.id, "failed")  # the run was given up on: 重新处理

    second = scene.start()
    scene.provider.lose = False
    body = scene.embed(
        *CHUNKS
    )  # before the fix: refused at once (503 content_provider_unknown), no dispatch
    assert len(json.loads(body)["data"]) == 3
    assert scene.provider.calls == 3
    assert scene.count("dispatch", second.id) == 1
    # the title of the first command is reused, not charged again
    assert scene.embed("file-title.txt")
    assert scene.provider.calls == 3


def test_a_succeeded_dispatch_of_the_same_text_is_reused_by_the_next_command_without_a_new_charge(
    scene: Scene,
) -> None:
    first = scene.start()
    scene.provider.lose = True
    with pytest.raises(BrokerError):
        scene.embed(*CHUNKS)
    scene.retire(first.id, "failed")
    second = scene.start()
    scene.provider.lose = False
    scene.embed(*CHUNKS)
    scene.retire(second.id, "completed")
    third = scene.start()
    calls = scene.provider.calls
    assert len(json.loads(scene.embed(*CHUNKS))["data"]) == 3
    assert scene.provider.calls == calls  # reused, never re-sent
    assert scene.count("embedding_reuse", third.id) == 1


def test_within_one_command_an_unknown_input_is_never_sent_again(
    scene: Scene, caplog: pytest.LogCaptureFixture
) -> None:
    scene.start()
    scene.provider.lose = True
    for _ in range(3):
        with pytest.raises(BrokerError, match="unknown"):
            scene.embed(*CHUNKS)
    assert scene.provider.calls == 1
    assert any(
        "knowledge_embedding_outcome_unknown class=TimeoutError" in line for line in caplog.messages
    )
    assert any(
        "knowledge_embedding_refused code=knowledge_dispatch_unknown" in line
        for line in caplog.messages
    )
