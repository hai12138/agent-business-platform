import os

import pytest
from psycopg.conninfo import conninfo_to_dict
from test_access_postgres import validated_test_dsn

SYNTHETIC_DSN = "postgresql://s1_identity_test:synthetic-test-only@127.0.0.1:55432/s1_identity_test"


@pytest.fixture(autouse=True)
def no_inherited_libpq_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("S1_TEST_ARM64_DEV", raising=False)
    for name in tuple(os.environ):
        if name.upper().startswith("PG"):
            monkeypatch.delenv(name)


def test_valid_disposable_target_is_pinned_to_exact_loopback_address() -> None:
    effective = conninfo_to_dict(validated_test_dsn(SYNTHETIC_DSN))
    assert {key: effective[key] for key in ("host", "hostaddr", "port", "dbname", "user")} == {
        "host": "127.0.0.1",
        "hostaddr": "127.0.0.1",
        "port": "55432",
        "dbname": "s1_identity_test",
        "user": "s1_identity_test",
    }


@pytest.mark.parametrize(
    "query",
    [
        "host=unrelated.example.test",
        "hostaddr=192.0.2.10",
        "port=5432",
        "dbname=unrelated",
        "user=other",
        "service=production",
        "options=-csearch_path=public",
        "host=127.0.0.1&port=55432",
    ],
)
def test_query_parameters_cannot_redirect_destructive_test_migrations(query: str) -> None:
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(SYNTHETIC_DSN + "?" + query)


@pytest.mark.parametrize(
    "dsn",
    [
        SYNTHETIC_DSN + "#unexpected",
        SYNTHETIC_DSN.replace("127.0.0.1", "localhost"),
        SYNTHETIC_DSN.replace("55432", "5432"),
        SYNTHETIC_DSN.replace("/s1_identity_test", "/other"),
        SYNTHETIC_DSN.replace("s1_identity_test:", "other:"),
        "service=production",
        "not-a-connection-string",
    ],
)
def test_unknown_or_ambiguous_targets_are_rejected_without_connecting(dsn: str) -> None:
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(dsn)


@pytest.mark.parametrize(
    "name",
    ["PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGSERVICE", "PGSERVICEFILE"],
)
def test_ambient_libpq_configuration_cannot_override_the_validated_target(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setenv(name, "synthetic-override")
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(SYNTHETIC_DSN)


def test_arm_development_target_requires_explicit_mode_and_preserves_default_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_dsn = SYNTHETIC_DSN.replace("55432", "55433")
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(arm_dsn)
    monkeypatch.setenv("S1_TEST_ARM64_DEV", "1")
    assert conninfo_to_dict(validated_test_dsn(arm_dsn))["port"] == "55433"
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(SYNTHETIC_DSN)
    for invalid in (arm_dsn + "?service=production", arm_dsn.replace("55433", "5432")):
        with pytest.raises(ValueError, match="disposable"):
            validated_test_dsn(invalid)
    monkeypatch.setenv("PGHOST", "synthetic-override")
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(arm_dsn)


@pytest.mark.parametrize("mode", ["0", "true", "", "55434"])
def test_unknown_arm_development_modes_fail_closed(
    monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    monkeypatch.setenv("S1_TEST_ARM64_DEV", mode)
    with pytest.raises(ValueError, match="disposable"):
        validated_test_dsn(SYNTHETIC_DSN)
