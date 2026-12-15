"""The connection-test read carries the provider completion's failure code, only when finite."""

from contextlib import contextmanager
from typing import Any
from uuid import uuid4

import pytest

from agent_platform_api.model_credentials import repository as module
from agent_platform_api.model_credentials.domain import ConnectionTest
from agent_platform_api.provider_boundary import ProviderBoundaryError


class Result:
    def __init__(self, row: tuple[Any, ...] | None) -> None:
        self.row = row

    def fetchone(self) -> tuple[Any, ...] | None:
        return self.row


def repository(monkeypatch: pytest.MonkeyPatch, rows: dict[str, tuple[Any, ...] | None]):
    class Connection:
        def execute(self, sql: str, params: object = None) -> Result:
            for needle, row in rows.items():
                if needle in sql:
                    return Result(row)
            return Result(None)

    @contextmanager
    def fake(dsn: str, **_: object):
        yield Connection()

    monkeypatch.setattr(module, "platform_connection", fake)
    return module.PostgresCredentialRepository("dsn")


def test_failure_code_comes_from_the_non_passed_completion_of_that_claim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    present = {"to_regclass": ("platform_provider_execution.completion",)}
    found = repository(monkeypatch, {**present, "failure_code": ("provider_destination_denied",)})
    assert found._failure_code(uuid4()) == "provider_destination_denied"
    assert repository(monkeypatch, {**present, "failure_code": None})._failure_code(uuid4()) is None
    assert (
        repository(monkeypatch, {**present, "failure_code": ("Not A Code",)})._failure_code(uuid4())
        is None
    )
    assert repository(monkeypatch, {"to_regclass": (None,)})._failure_code(uuid4()) is None


def test_the_public_test_shape_includes_failure_code_only_when_present() -> None:
    base = {
        "id": uuid4(), "registry_id": uuid4(), "registry_revision": 2, "credential_generation": uuid4(),
        "status": "blocked", "code": "connection_test_denied", "attempt_count": 0,
        "created_at": "2026-12-11T00:00:00Z", "completed_at": "2026-12-11T00:00:01Z",
    }  # fmt: skip
    assert "failure_code" not in ConnectionTest.model_validate(base).model_dump(mode="json")
    shown = ConnectionTest.model_validate({**base, "failure_code": "provider_connect_failed"})
    assert shown.model_dump(mode="json")["failure_code"] == "provider_connect_failed"
    with pytest.raises(ValueError):
        ConnectionTest.model_validate({**base, "failure_code": "Bad Code"})


@pytest.mark.parametrize(
    ("error", "status", "expected"),
    [
        (ProviderBoundaryError("provider_invalid_key"), "blocked", "invalid_key"),
        (ProviderBoundaryError("provider_model_unsupported"), "blocked", "provider_rejected"),
        (ProviderBoundaryError("provider_request_rejected"), "blocked", "provider_rejected"),
        (ProviderBoundaryError("provider_rate_limited"), "blocked", "provider_rejected"),
        (ProviderBoundaryError("provider_timeout", outcome_unknown=True), "unknown", "timeout"),
        (RuntimeError("boom"), "unknown", "unknown"),
        (
            ProviderBoundaryError("provider_service_error", outcome_unknown=True),
            "unknown",
            "unknown",
        ),
        (ProviderBoundaryError("provider_destination_denied"), "blocked", None),
    ],
)
def test_only_an_unknown_outcome_is_reported_as_unknown(
    error: Exception, status: str, expected: str | None
) -> None:
    from agent_platform_api.provider_execution.domain import diagnostic_of

    assert diagnostic_of(error, status) == expected


def test_the_measured_dimensions_come_from_the_passed_completion_and_only_when_finite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    present = {"to_regclass": ("platform_provider_execution.completion",)}
    assert (
        repository(monkeypatch, {**present, "measured_dimensions": ("1024",)})._measured_dimensions(
            uuid4()
        )
        == 1024
    )
    for bad in (None, ("abc",), ("123456",), (None,)):
        rows = {**present, "measured_dimensions": bad}
        assert repository(monkeypatch, rows)._measured_dimensions(uuid4()) is None
    assert repository(monkeypatch, {"to_regclass": (None,)})._measured_dimensions(uuid4()) is None


def test_a_passed_test_shows_the_measured_dimensions_and_rejects_nonsense() -> None:
    base = {
        "id": uuid4(), "registry_id": uuid4(), "registry_revision": 2, "credential_generation": uuid4(),
        "status": "blocked", "code": "connection_test_denied", "attempt_count": 0,
        "created_at": "2026-12-11T00:00:00Z", "completed_at": "2026-12-11T00:00:01Z",
    }  # fmt: skip
    assert "measured_dimensions" not in ConnectionTest.model_validate(base).model_dump(mode="json")
    shown = ConnectionTest.model_validate({**base, "measured_dimensions": 1024})
    assert shown.model_dump(mode="json")["measured_dimensions"] == 1024
    for wrong in (0, 70000, "1024", True):
        with pytest.raises(ValueError):
            ConnectionTest.model_validate({**base, "measured_dimensions": wrong})
