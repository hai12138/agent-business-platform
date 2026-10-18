from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import pytest
from test_security_directory_service import ACTOR, ISSUER, Fixture

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.persistence import account_label_repository as module
from agent_platform_api.persistence.account_label_repository import PostgresAccountLabelRepository


class Database:
    def __init__(self) -> None:
        self.rows: list[tuple[object, ...]] = [("human",)]
        self.calls: list[tuple[str, tuple[object, ...]]] = []
        self.observations: list[tuple[object, ...]] = []
        self.active = False
        self.fail = False

    @contextmanager
    def connection(self, dsn: str) -> Iterator["Database"]:
        self.observations.append(("connect", dsn))
        self.active = True
        try:
            yield self
        finally:
            self.active = False
            self.observations.append(("close",))

    def execute(self, statement: str, parameters: tuple[object, ...]) -> "Database":
        self.observations.append(("query", self.active))
        self.calls.append((statement, parameters))
        if self.fail:
            raise RuntimeError("private storage failure")
        return self

    def fetchall(self) -> list[tuple[object, ...]]:
        return self.rows


@pytest.fixture
def setup(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Fixture, Database, PostgresAccountLabelRepository]:
    facts, database = Fixture(monkeypatch), Database()
    monkeypatch.setattr(module, "platform_connection", database.connection)
    return facts, database, PostgresAccountLabelRepository("synthetic-not-connected", facts.access)


def test_exact_parameterized_read_and_resolution_share_transaction(
    setup: tuple[Fixture, Database, PostgresAccountLabelRepository], monkeypatch: pytest.MonkeyPatch
) -> None:
    facts, database, source = setup
    external = "bound' OR TRUE --"
    database.rows = [(external,)]

    def trust() -> tuple[str, str]:
        database.observations.append(("trust", database.active))
        return "TEST", ISSUER

    def resolve(issuer: str, subject: str) -> Subject:
        database.observations.append(("resolve", database.active, issuer, subject))
        return Subject(ACTOR, SubjectKind.HUMAN)

    monkeypatch.setattr(facts.store, "trust_configuration", trust)
    monkeypatch.setattr(facts.directory, "resolve", resolve)
    assert source.subject(ACTOR) == external
    assert database.observations == [
        ("connect", "synthetic-not-connected"), ("trust", True), ("query", True),
        ("resolve", True, ISSUER, external), ("close",),
    ]
    statement, parameters = database.calls[0]
    assert parameters == (ACTOR, ISSUER)
    assert external not in statement and ISSUER not in statement
    sql = " ".join(statement.split())
    assert sql.startswith("SELECT binding.subject ") and sql.endswith("LIMIT 2")
    assert all(f"{name}.status = 'enabled'" in sql for name in ("human", "provider", "binding"))
    assert "platform_access." not in sql and "keycloak" not in sql
    assert len(database.calls) == 1 and not database.active


@pytest.mark.parametrize("rows", [[], [("a",), ("b",)], [(123,)]])
def test_missing_ambiguous_or_invalid_sources_do_not_resolve(
    setup: tuple[Fixture, Database, PostgresAccountLabelRepository],
    monkeypatch: pytest.MonkeyPatch,
    rows: list[tuple[object, ...]],
) -> None:
    facts, database, source = setup
    database.rows = rows
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(facts.directory, "resolve", lambda *args: calls.append(args))
    assert source.subject(ACTOR) is None
    assert calls == []


@pytest.mark.parametrize(
    "resolved",
    [None, Subject(ACTOR, SubjectKind.SERVICE), Subject(UUID(int=999), SubjectKind.HUMAN)],
)
def test_typed_resolution_must_match_the_same_human(
    setup: tuple[Fixture, Database, PostgresAccountLabelRepository],
    monkeypatch: pytest.MonkeyPatch,
    resolved: Subject | None,
) -> None:
    facts, _, source = setup
    monkeypatch.setattr(facts.directory, "resolve", lambda *_: resolved)
    assert source.subject(ACTOR) is None


@pytest.mark.parametrize("configuration", [("TEST", None), ("PROD", ISSUER)])
def test_current_trust_is_rechecked_without_source_queries(
    setup: tuple[Fixture, Database, PostgresAccountLabelRepository],
    monkeypatch: pytest.MonkeyPatch,
    configuration: tuple[str, str | None],
) -> None:
    facts, database, source = setup
    assert source.subject(ACTOR) == "human"
    monkeypatch.setattr(facts.store, "trust_configuration", lambda: configuration)
    assert source.subject(ACTOR) is None
    assert len(database.calls) == 1


@pytest.mark.parametrize("boundary", ["trust", "query", "resolve"])
def test_storage_and_resolver_failures_are_not_successful_unavailable(
    setup: tuple[Fixture, Database, PostgresAccountLabelRepository],
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    facts, database, source = setup

    def fail(*args: object) -> None:
        raise RuntimeError("private storage failure")

    if boundary == "trust":
        monkeypatch.setattr(facts.store, "trust_configuration", fail)
    elif boundary == "query":
        database.fail = True
    else:
        monkeypatch.setattr(facts.directory, "resolve", fail)
    with pytest.raises(RuntimeError, match="storage failure"):
        source.subject(ACTOR)
