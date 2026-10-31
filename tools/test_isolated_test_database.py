"""Ownership opt-in cannot repurpose a retained target or arbitrary database name."""

from types import SimpleNamespace
from typing import cast

import pytest
from psycopg.conninfo import make_conninfo

from tools import isolated_test_database as module
from tools.analyst_owned_postgres import OwnedPg


@pytest.fixture(autouse=True)
def no_ambient_mode(monkeypatch):
    monkeypatch.delenv("ABP_OWNED_TEST_POSTGRES", raising=False)
    monkeypatch.setattr(module, "owned_postgres", lambda: pytest.fail("no Docker may start"))


def test_default_does_not_create_or_consume_an_inherited_database():
    assert not module.owned_mode()
    with module.isolated_test_database("irrelevant", "protected-target") as target:
        assert target is None


@pytest.mark.parametrize("value", ["", "0", "true", "yes", "2"])
def test_invalid_opt_in_fails_closed(monkeypatch, value):
    monkeypatch.setenv("ABP_OWNED_TEST_POSTGRES", value)
    with pytest.raises(ValueError, match="owned_test_mode_invalid"):
        module.owned_mode()


@pytest.mark.parametrize("inherited", ["", "postgresql://localhost/protected"])
def test_owned_mode_rejects_any_inherited_target_before_start(monkeypatch, inherited):
    monkeypatch.setenv("ABP_OWNED_TEST_POSTGRES", "1")
    with (
        pytest.raises(ValueError, match="rejects_inherited_target"),
        module.isolated_test_database("security_directory_test", inherited),
    ):
        pytest.fail("inherited target must not be yielded")


@pytest.mark.parametrize("name", ["postgres", "local_acceptance_platform", "production",
                                  "model_form_v2_test_../x", "security_maintenance_case_x"])
def test_only_explicit_test_database_names_are_allowed(monkeypatch, name):
    monkeypatch.setenv("ABP_OWNED_TEST_POSTGRES", "1")
    with (
        pytest.raises(ValueError, match="name_invalid"),
        module.isolated_test_database(name, None),
    ):
        pytest.fail("unowned database must not be yielded")


def test_target_and_backup_require_current_exact_container_identity():
    calls = []
    raw = make_conninfo(host="localhost", hostaddr="127.0.0.1", port="61023",
                       user="analyst_synthetic_test", dbname="analyst_synthetic_test",
                       password="synthetic-test-only")
    target = SimpleNamespace(dsn=raw, endpoint="unix:///synthetic/docker.sock",
                             container_id="a" * 64, verify=lambda: calls.append("verified"))
    owned = module.OwnedTestDatabase(cast(OwnedPg, target), "security_directory_test")
    owned.validate(owned.dsn)
    for changed in ({"host": "other"}, {"port": "55434"}, {"user": "local_platform"},
                    {"dbname": "local_acceptance_platform"}, {"hostaddr": "192.0.2.1"}):
        with pytest.raises(ValueError, match="target_mismatch"):
            owned.validate(make_conninfo(owned.dsn, **changed))
    assert owned.docker_exec(interactive=True) == [
        "docker", "--host", "unix:///synthetic/docker.sock", "exec", "-i", "a" * 64,
    ]
    assert calls == ["verified"]
    def reject():
        raise ValueError("ownership_lost")
    target.verify = reject
    with pytest.raises(ValueError, match="ownership_lost"):
        owned.docker_exec()
