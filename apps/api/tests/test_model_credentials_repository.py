"""Pure lifecycle and SQL source checks only; never PostgreSQL integration evidence."""

import ast
import re
from datetime import UTC, datetime, timedelta
from itertools import product
from pathlib import Path
from typing import NoReturn
from uuid import uuid4

import pytest

from agent_platform_api.model_credentials.domain import (
    PROVISION_REASON,
    REVOKE_REASON,
    CommandReceipt,
    ConnectionTest,
    CredentialError,
)
from agent_platform_api.model_credentials.ports import CredentialRepository
from agent_platform_api.model_credentials.repository import (
    PostgresCredentialRepository,
    _require_reason,
    _require_test_transition,
)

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
    assert "event.actor_id != record.owner_id" in source
