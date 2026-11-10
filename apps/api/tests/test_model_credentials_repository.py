"""Pure lifecycle and SQL source checks only; never PostgreSQL integration evidence."""

import ast
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from itertools import product
from pathlib import Path
from typing import NoReturn
from uuid import UUID, uuid4

import pytest
from psycopg.sql import Composable
from psycopg.types.json import Jsonb

from agent_platform_api.model_credentials.domain import (
    PROVISION_REASON,
    REVOKE_REASON,
    CommandReceipt,
    ConnectionTest,
    CredentialBinding,
    CredentialError,
)
from agent_platform_api.model_credentials.ports import CredentialRepository
from agent_platform_api.model_credentials.repository import (
    PostgresCredentialRepository,
    _require_reason,
    _require_test_transition,
)
from agent_platform_api.model_governance.domain import MetadataRecord, ModelConfiguration

_ROOT = Path(__file__).resolve().parents[3]
_NAMES = (
    "accepted",
    "fence",
    "unknown_done",
    "passed",
    "failed",
    "blocked_before",
    "blocked_after",
)
_ALLOWED = {
    ("none", "accepted"),
    ("accepted", "fence"),
    ("accepted", "blocked_before"),
    *(
        ("fence", name)
        for name in (
            "unknown_done",
            "passed",
            "failed",
            "blocked_after",
        )
    ),
}


@pytest.fixture(autouse=True)
def no_database_or_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> NoReturn:
        raise AssertionError("DB/network forbidden in pure repository checks")

    monkeypatch.setattr("psycopg.connect", forbidden)
    monkeypatch.setattr("socket.create_connection", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def states() -> dict[str, ConnectionTest]:
    now = datetime.now(UTC)
    base = ConnectionTest(
        id=uuid4(),
        registry_id=uuid4(),
        registry_revision=2,
        credential_generation=uuid4(),
        status="accepted",
        created_at=now,
    )
    end = now + timedelta(seconds=1)
    return {
        "accepted": base,
        "fence": base.model_copy(update={"status": "unknown", "attempt_count": 1}),
        "unknown_done": base.model_copy(
            update={
                "status": "unknown",
                "attempt_count": 1,
                "completed_at": end,
                "code": "connection_test_unknown",
            }
        ),
        "passed": base.model_copy(
            update={
                "status": "passed",
                "attempt_count": 1,
                "completed_at": end,
                "evidence_kind": "synthetic_transport",
            }
        ),
        "failed": base.model_copy(
            update={
                "status": "failed",
                "attempt_count": 1,
                "completed_at": end,
                "evidence_kind": "synthetic_transport",
                "code": "connection_test_failed",
            }
        ),
        "blocked_before": base.model_copy(
            update={
                "status": "blocked",
                "completed_at": end,
                "code": "connection_test_denied",
            }
        ),
        "blocked_after": base.model_copy(
            update={
                "status": "blocked",
                "attempt_count": 1,
                "completed_at": end,
                "code": "connection_test_denied",
            }
        ),
    }


@pytest.mark.parametrize(("before", "after"), tuple(product(("none", *_NAMES), _NAMES)))
def test_attempt_fence_matrix(before: str, after: str) -> None:
    rows = states()
    previous = None if before == "none" else rows[before]
    if (before, after) in _ALLOWED:
        _require_test_transition(previous, rows[after])
    else:
        with pytest.raises(CredentialError, match="^connection_test_conflict$"):
            _require_test_transition(previous, rows[after])


@pytest.mark.parametrize(
    "fault",
    (
        "missing_evidence",
        "missing_attempt",
        "past_completion",
        "free_text_code",
        "wrong_status_code",
        "missing_failure_code",
        "code_on_success",
    ),
)
def test_invalid_evidence_and_codes_never_reach_sql(fault: str) -> None:
    rows = states()
    result = rows["passed"]
    if fault == "missing_evidence":
        result = result.model_copy(update={"evidence_kind": None})
    elif fault == "missing_attempt":
        result = rows["unknown_done"].model_copy(update={"attempt_count": 0})
    elif fault == "past_completion":
        result = result.model_copy(
            update={
                "completed_at": result.created_at - timedelta(seconds=1),
            }
        )
    elif fault == "free_text_code":
        result = result.model_copy(update={"code": "never_persist_user_supplied_text"})
    elif fault == "wrong_status_code":
        result = rows["failed"].model_copy(update={"code": "connection_test_unknown"})
    elif fault == "missing_failure_code":
        result = rows["failed"].model_copy(update={"code": None})
    else:
        result = result.model_copy(update={"code": "connection_test_failed"})
    with pytest.raises(CredentialError, match="^connection_test_conflict$"):
        _require_test_transition(rows["fence"], result)


@pytest.mark.parametrize(
    ("operation", "reason"),
    (
        ("provision", PROVISION_REASON),
        ("revoke", REVOKE_REASON),
        ("test", None),
    ),
)
def test_only_fixed_server_reasons_are_accepted(operation: str, reason: str | None) -> None:
    _require_reason(operation, reason)


@pytest.mark.parametrize(
    ("operation", "reason"),
    (
        ("provision", "user supplied text"),
        ("provision", None),
        ("revoke", PROVISION_REASON),
        ("test", "user supplied text"),
        ("unknown", None),
    ),
)
def test_arbitrary_audit_text_rejected(operation: str, reason: str | None) -> None:
    with pytest.raises(CredentialError, match="^credential_denied$"):
        _require_reason(operation, reason)


def test_constructor_and_rejected_receipt_do_not_connect() -> None:
    concrete = PostgresCredentialRepository("postgresql://local-acceptance.invalid/test")
    repository: CredentialRepository = concrete
    assert concrete.models.dsn == concrete.dsn
    receipt = CommandReceipt(
        uuid4(),
        uuid4(),
        "provision",
        uuid4(),
        1,
        uuid4(),
        2,
        "untrusted audit reason",
    )
    with pytest.raises(CredentialError, match="^credential_denied$"):
        repository.save_command(receipt)


def test_sql_draft_has_closed_metadata_tables_and_deferred_source_guards() -> None:
    """This inspects text. It deliberately does not parse/execute PostgreSQL DDL."""
    text = (_ROOT / "tools/local_acceptance/integration/model_credentials_storage.sql").read_text()
    ddl = re.sub(r"--[^\n]*", "", text)
    tables = set(re.findall(r"CREATE TABLE platform_model_credentials\.([a-z_]+)", ddl))
    assert tables == {
        "owner",
        "generation",
        "binding_revision",
        "connection_test",
        "test_revision",
        "command_receipt",
        "outbox",
    }
    assert not re.search(
        r"\b(bytea|password|secret_value|secret_hash|fingerprint|request_digest|request_body|CASCADE)\b",
        ddl,
        re.I,
    )
    assert "REFERENCES platform_model_governance.registry_revision" in ddl
    assert "NEW.current_revision<=OLD.current_revision" in ddl
    assert "target.revision IS DISTINCT FROM NEW.current_revision" in ddl
    assert "OLD.completed_at IS NOT NULL" in ddl
    assert ddl.count("CREATE CONSTRAINT TRIGGER") == 2
    assert "reason IS NOT DISTINCT FROM 'TEST credential provisioned'" in ddl
    assert "reason IS NOT DISTINCT FROM 'TEST credential revoked'" in ddl
    assert "code IS NOT DISTINCT FROM 'connection_test_denied'" in ddl
    assert "code IS NOT DISTINCT FROM 'connection_test_failed'" in ddl
    assert "code IS NOT DISTINCT FROM 'connection_test_unknown'" in ddl


def test_unknown_fence_cannot_refund_consumed_attempt_when_blocked() -> None:
    rows = states()
    with pytest.raises(CredentialError, match="^connection_test_conflict$"):
        _require_test_transition(rows["fence"], rows["blocked_before"])
    _require_test_transition(rows["fence"], rows["blocked_after"])


def test_nullable_sql_status_fields_use_explicit_null_safe_comparisons() -> None:
    """Source guard against SQL UNKNOWN acceptance; this is not a SQL execution test."""
    text = (_ROOT / "tools/local_acceptance/integration/model_credentials_storage.sql").read_text()
    ddl = re.sub(r"--[^\n]*", "", text)
    assert not re.search(r"\b(?:code|evidence_kind|reason)\s*=\s*'", ddl)
    for table in ("connection_test", "test_revision"):
        body = ddl.split(f"CREATE TABLE platform_model_credentials.{table} (", 1)[1]
        body = body.split("\n);", 1)[0]
        assert "code IS NOT DISTINCT FROM 'connection_test_denied'" in body
        assert "code IS NOT DISTINCT FROM 'connection_test_failed'" in body
        assert "code IS NOT DISTINCT FROM 'connection_test_unknown'" in body
        assert "evidence_kind IS NOT DISTINCT FROM 'synthetic_transport'" in body
        assert ") IS TRUE)" in body
    receipt = ddl.split("CREATE TABLE platform_model_credentials.command_receipt (", 1)[1]
    receipt = receipt.split("\n);", 1)[0]
    assert "reason IS NOT DISTINCT FROM 'TEST credential provisioned'" in receipt
    assert "reason IS NOT DISTINCT FROM 'TEST credential revoked'" in receipt
    assert "reason IS NULL" in receipt
    assert "OLD.status='unknown' AND NEW.completed_at IS NOT NULL AND NEW.attempt_count=1" in ddl


def test_committed_read_and_worker_attribution_have_explicit_boundaries() -> None:
    path = _ROOT / "apps/api/agent_platform_api/model_credentials/repository.py"
    source = path.read_text()
    tree = ast.parse(source)
    methods = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    committed = ast.get_source_segment(source, methods["committed_binding"])
    assert committed is not None
    assert "connection.read_only = True" in committed
    assert "connect_timeout=3" in committed
    assert "statement_timeout" in committed and "lock_timeout" in committed
    assert "platform_connection(" not in committed
    assert 'event.actor_kind != "human"' in source
    assert 'event.actor_id != (record.requested_by or record.owner_id)' in source


class _Cursor:
    def __init__(self, row: dict[str, object] | None = None, *, rowcount: int = 1) -> None:
        self.row, self.rowcount = row, rowcount

    def fetchone(self) -> dict[str, object] | None:
        return self.row


class _MetadataDatabase:
    """Small command-port fake, exercising both real repository implementations.

    It captures SQL arguments and models the rows used by binding commands. It does
    not execute DDL, triggers, security latches or PostgreSQL transaction semantics.
    """

    def __init__(self, reference: str | None, *, disabled: bool = False) -> None:
        now = datetime.now(UTC)
        self.binding = CredentialBinding(
            uuid4(),
            2,
            uuid4(),
            uuid4(),
            uuid4(),
            "synthetic",
            "old-model",
            "https://synthetic.invalid/v1",
            now,
            now + timedelta(minutes=30),
        )
        self.record = MetadataRecord(
            id=self.binding.registry_id,
            revision=5,
            selected_revision=5,
            configuration=ModelConfiguration(
                name="Synthetic revised model",
                provider="synthetic",
                model_id="new-model",
                endpoint="https://changed.invalid/v2",
                type="Chat",
                location="cloud",
                environment="TEST",
                credential_reference=reference,
            ),
            disabled=disabled,
            actor_id=self.binding.owner_id,
            trace_id=uuid4(),
            reason="synthetic metadata edit",
            created_at=now,
            updated_at=now,
        )
        self.head_revision = self.binding.registry_revision
        self.generations = {self.binding.generation: self.binding}
        self.commands: dict[tuple[object, object], dict[str, object]] = {}
        self.writes: list[tuple[str, tuple[object, ...]]] = []
        self.reject_registry_cas = False

    @contextmanager
    def connection(self, _dsn: str, **_kwargs: object) -> Iterator["_MetadataDatabase"]:
        yield self

    def execute(self, query: str | Composable, parameters: Sequence[object]) -> _Cursor:
        statement = query if isinstance(query, str) else query.as_string()
        args = tuple(parameters)
        if statement.startswith("SELECT a.id"):
            assert args == (None, self.record.id)
            row = self.record.model_dump()
            row["environment"] = "TEST"
            return _Cursor(row)
        if "SELECT g.registry_id" in statement:
            assert args == (self.record.id,)
            return _Cursor(asdict(self.binding))
        if statement.startswith("SELECT actor_id,idempotency_key"):
            return _Cursor(self.commands.get((args[0], args[1])))
        if statement.startswith('UPDATE "platform_model_governance"."registry"'):
            assert args[3:] == (self.record.id, self.record.revision)
            if self.reject_registry_cas:
                return _Cursor(rowcount=0)
            self.record = self.record.model_copy(
                update={
                    "revision": args[0],
                    "disabled": args[1],
                    "updated_at": args[2],
                }
            )
        elif statement.startswith('INSERT INTO "platform_model_governance"."registry_revision"'):
            payload = args[2]
            assert isinstance(payload, Jsonb)
            self.record = self.record.model_copy(
                update={
                    "selected_revision": args[1],
                    "configuration": ModelConfiguration.model_validate(payload.obj),
                    "actor_id": args[4],
                    "trace_id": args[5],
                    "reason": args[6],
                }
            )
        elif statement.startswith("UPDATE platform_model_credentials.owner"):
            assert args[1:] == (self.record.id, self.binding.owner_id, self.head_revision)
            assert isinstance(args[0], int)
            self.head_revision = args[0]
        elif statement.startswith("INSERT INTO platform_model_credentials.generation "):
            (
                generation,
                registry,
                owner,
                session,
                provider,
                model,
                endpoint,
                created,
                expires,
                revision,
            ) = args
            assert isinstance(generation, UUID) and generation not in self.generations
            assert (
                isinstance(registry, UUID) and isinstance(owner, UUID) and isinstance(session, UUID)
            )
            assert (
                isinstance(provider, str) and isinstance(model, str) and isinstance(endpoint, str)
            )
            assert (
                isinstance(created, datetime)
                and isinstance(expires, datetime)
                and isinstance(revision, int)
            )
            self.generations[generation] = CredentialBinding(
                registry,
                revision,
                generation,
                owner,
                session,
                provider,
                model,
                endpoint,
                created,
                expires,
            )
        elif statement.startswith("INSERT INTO platform_model_credentials.binding_revision "):
            generation = args[2]
            assert (
                isinstance(generation, UUID)
                and isinstance(args[1], int)
                and isinstance(args[3], bool)
            )
            self.binding = replace(
                self.generations[generation], registry_revision=args[1], revoked=args[3]
            )
        elif statement.startswith("INSERT INTO platform_model_credentials.command_receipt "):
            names = (
                "actor_id",
                "idempotency_key",
                "operation",
                "registry_id",
                "expected_revision",
                "generation",
                "registry_revision",
                "reason",
                "test_id",
            )
            self.commands[args[0], args[1]] = dict(zip(names, args, strict=True))
        else:
            assert statement.startswith(
                (
                    "INSERT INTO platform_model_credentials.outbox ",
                    "INSERT INTO platform_model_governance.outbox ",
                )
            ), statement
        self.writes.append((statement, args))
        return _Cursor()


def _repository_with_database(
    monkeypatch: pytest.MonkeyPatch,
    reference: str | None,
    *,
    disabled: bool = False,
) -> tuple[PostgresCredentialRepository, _MetadataDatabase]:
    database = _MetadataDatabase(reference, disabled=disabled)
    for module in (
        "agent_platform_api.model_credentials.repository",
        "agent_platform_api.persistence.model_governance_repository",
    ):
        monkeypatch.setattr(module + ".platform_connection", database.connection)
    return PostgresCredentialRepository("postgresql://synthetic.invalid/test"), database


def _replacement(database: _MetadataDatabase) -> CredentialBinding:
    config = database.record.configuration
    assert isinstance(config, ModelConfiguration)
    return replace(
        database.binding,
        generation=uuid4(),
        registry_revision=database.record.revision + 1,
        provider=config.provider,
        model_id=config.model_id,
        endpoint=config.endpoint,
    )


@pytest.mark.parametrize("reference", [None, "credential://another/registry/reference"])
@pytest.mark.parametrize("disabled", [False, True])
def test_repository_revoke_after_reference_drift_preserves_current_configuration(
    monkeypatch: pytest.MonkeyPatch,
    reference: str | None,
    disabled: bool,
) -> None:
    repository, database = _repository_with_database(monkeypatch, reference, disabled=disabled)
    before, previous = database.record, database.binding
    revoked = replace(previous, registry_revision=6, revoked=True)
    trace = uuid4()
    requester = uuid4()
    with repository.transaction():
        result = repository.revoke(revoked, 5, REVOKE_REASON, trace, requester)
        receipt = CommandReceipt(
            previous.owner_id,
            uuid4(),
            "revoke",
            before.id,
            5,
            previous.generation,
            6,
            REVOKE_REASON,
        )
        repository.save_command(receipt)
    assert result.configuration == before.configuration
    assert result.disabled is disabled and result.revision == result.selected_revision == 6
    assert result.actor_id == previous.owner_id and result.trace_id == trace
    assert database.binding == revoked and database.head_revision == 6
    assert len(database.generations) == 1
    assert repository.command(receipt.actor_id, receipt.idempotency_key) == receipt
    assert sum("outbox " in sql for sql, _ in database.writes) == 2
    revision_write = next(
        args
        for statement, args in database.writes
        if statement.startswith("INSERT INTO platform_model_credentials.binding_revision ")
    )
    assert revision_write[8] == requester


@pytest.mark.parametrize("reference", [None, "credential://another/registry/reference"])
def test_repository_reprovision_after_reference_drift_binds_only_fresh_generation(
    monkeypatch: pytest.MonkeyPatch,
    reference: str | None,
) -> None:
    repository, database = _repository_with_database(monkeypatch, reference)
    previous = database.binding
    replacement = _replacement(database)
    requester = uuid4()
    result = repository.provision(replacement, 5, PROVISION_REASON, uuid4(), requester)
    assert isinstance(result.configuration, ModelConfiguration)
    assert result.configuration.credential_reference == replacement.reference
    assert replacement.reference not in (reference, previous.reference)
    assert result.revision == 6 and database.head_revision == 6
    assert database.binding == replacement
    assert database.generations[previous.generation] == previous
    assert replacement.owner_id == previous.owner_id
    assert replacement.endpoint == "https://changed.invalid/v2"
    revision_write = next(
        args
        for statement, args in database.writes
        if statement.startswith("INSERT INTO platform_model_credentials.binding_revision ")
    )
    assert revision_write[8] == requester


@pytest.mark.parametrize("reference", [None, "credential://another/registry/reference"])
@pytest.mark.parametrize("operation", ["provision", "revoke"])
@pytest.mark.parametrize("failure", ["owner", "stale", "wrong_binding", "cas_race"])
def test_repository_reference_recovery_cannot_bypass_owner_revision_or_source(
    monkeypatch: pytest.MonkeyPatch,
    reference: str | None,
    operation: str,
    failure: str,
) -> None:
    repository, database = _repository_with_database(monkeypatch, reference)
    binding = (
        _replacement(database)
        if operation == "provision"
        else replace(database.binding, registry_revision=6, revoked=True)
    )
    expected = 5
    code = "credential_revision_conflict"
    if failure == "owner":
        binding = replace(binding, owner_id=uuid4())
        code = "credential_denied"
    elif failure == "stale":
        expected = 4
    elif failure == "wrong_binding":
        binding = (
            replace(binding, endpoint="https://wrong.invalid")
            if operation == "provision"
            else replace(binding, generation=uuid4())
        )
        code = "credential_generation_conflict"
    else:
        database.reject_registry_cas = True
    method = repository.provision if operation == "provision" else repository.revoke
    reason = PROVISION_REASON if operation == "provision" else REVOKE_REASON
    with pytest.raises(CredentialError, match="^" + code + "$"):
        method(binding, expected, reason, uuid4(), uuid4())
    assert database.writes == [] and database.record.revision == 5


@pytest.mark.parametrize("reference", [None, "credential://another/registry/reference"])
def test_repository_reference_drift_does_not_allow_provision_for_disabled_registry(
    monkeypatch: pytest.MonkeyPatch,
    reference: str | None,
) -> None:
    repository, database = _repository_with_database(monkeypatch, reference, disabled=True)
    with pytest.raises(CredentialError, match="^credential_test_only$"):
        repository.provision(_replacement(database), 5, PROVISION_REASON, uuid4(), uuid4())
    assert database.writes == [] and database.record.disabled


def test_sql_revoke_preserves_current_metadata_instead_of_rebinding_old_reference() -> None:
    text = (_ROOT / "tools/local_acceptance/integration/model_credentials_storage.sql").read_text()
    guard = text.split("CREATE FUNCTION platform_model_credentials.binding_guard()", 1)[1]
    guard = guard.split("END; $$;", 1)[0]
    assert "revision=NEW.registry_revision-1" in guard
    assert "NOT NEW.revoked AND source.configuration->>'credential_reference'" in guard
    assert "source.configuration IS DISTINCT FROM previous_registry.configuration" in guard
