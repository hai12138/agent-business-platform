import psycopg
import pytest

from agent_platform_api.provider_execution.diagnostics import report_background_failure


def test_only_class_name_and_sqlstate_are_written(capsys: pytest.CaptureFixture[str]) -> None:
    class Private(RuntimeError):
        sqlstate = "23514"

    report_background_failure(Private("secret business id 123 payload"))
    report_background_failure(ValueError("another secret"))
    report_background_failure(psycopg.errors.CheckViolation("provider business admission mismatch"))
    lines = capsys.readouterr().err.splitlines()
    assert lines == [
        "provider background failure: Private sqlstate=23514",
        "provider background failure: ValueError",
        "provider background failure: CheckViolation sqlstate=23514",
    ]
    assert all("secret" not in line and "mismatch" not in line for line in lines)
