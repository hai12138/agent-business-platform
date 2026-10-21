"""Owned core wiring only: all Docker, database, network and process calls are mocked."""

import errno
import hashlib
import os
import socket
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import psycopg
import pytest

from tools import analyst_core_offline as offline
from tools import analyst_core_supervisor as supervisor
from tools import analyst_owned_postgres as pg

PROOF = "ANALYST_CORE_OWNED_PROOF"
LEGACY = "postgresql://s1_identity_test@127.0.0.1:55432/s1_identity_test"


@pytest.fixture
def case(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(os, "environ", {})
    monkeypatch.setattr(pg, "_docker", MagicMock(side_effect=AssertionError("unexpected Docker")))
    monkeypatch.setattr(psycopg, "connect", MagicMock(side_effect=AssertionError("unexpected DB")))
    verify = MagicMock()
    monkeypatch.setattr(pg.OwnedPg, "verify", verify)
    parent = tmp_path.resolve()
    parent.chmod(0o700)
    target = pg.OwnedPg("unix:///synthetic/docker.sock", "a" * 64,
                       "abp-analyst-test-" + "b" * 32, "c" * 32,
                       "sha256:" + "d" * 64, 49199, "e" * 64)
    source, control, profile = parent / "target.json", parent / "control", parent / "legacy.sb"
    pg.write_owned_postgres(source, target)
    control.mkdir(mode=0o700)
    profile.write_text(supervisor.PG_PROFILE)
    verify.reset_mock()
    return SimpleNamespace(target=target, source=source, control=control, profile=profile,
                           verify=verify, parent=parent)


def test_legacy_exact_target_and_profile_remain_required(case: SimpleNamespace) -> None:
    os.environ["S1_TEST_DATABASE_URL"] = LEGACY
    assert supervisor.prepare_database(None, case.profile, case.control) == (LEGACY, case.profile, {})
    assert not case.verify.called and list(case.control.iterdir()) == []


@pytest.mark.parametrize("fault", ["missing_profile", "profile", "missing_dsn", "dsn"])
def test_legacy_rejects_other_targets(case: SimpleNamespace, fault: str) -> None:
    os.environ["S1_TEST_DATABASE_URL"] = LEGACY if fault != "dsn" else "synthetic-invalid"
    if fault == "missing_dsn":
        del os.environ["S1_TEST_DATABASE_URL"]
    if fault == "profile":
        case.profile.write_text(supervisor.DSH_PROFILE)
    with pytest.raises(ValueError):
        supervisor.prepare_database(None, None if fault == "missing_profile" else case.profile,
                                    case.control)
    assert not case.verify.called and list(case.control.iterdir()) == []


@pytest.mark.parametrize("external_profile", [True, False])
def test_owned_refuses_external_profile_or_inherited_dsn(
    case: SimpleNamespace, external_profile: bool,
) -> None:
    if not external_profile:
        os.environ["S1_TEST_DATABASE_URL"] = LEGACY
    with pytest.raises(ValueError):
        supervisor.prepare_database(case.source, case.profile if external_profile else None,
                                    case.control)
    assert not case.verify.called and list(case.control.iterdir()) == []


def prepare(case: SimpleNamespace) -> tuple[str, Path, dict[str, str]]:
    return supervisor.prepare_database(case.source, None, case.control)


def test_owned_proof_profile_and_environment_are_exact(case: SimpleNamespace) -> None:
    before = dict(os.environ)
    dsn, profile, environment = prepare(case)
    assert case.verify.called and os.environ == before
    assert profile.read_text() == supervisor.PG_PROFILE.replace("localhost:55432", "localhost:49199")
    assert profile.stat().st_mode & 0o777 == 0o600
    assert environment == {PROOF: str(case.control / "owned-target.json")}
    assert pg.read_owned_metadata(Path(environment[PROOF])) == pg.read_owned_metadata(case.source)
    assert dsn == case.target.dsn and supervisor.SLOTS == 3
    assert not {PROOF, "S1_TEST_DATABASE_URL"} & supervisor.expected_environment(
        case.parent, case.parent / "python").keys()
    with pytest.raises(FileExistsError):
        prepare(case)


@pytest.mark.parametrize("fault", [None, "dsn", "missing_dsn", "PGHOST", "pgport", "proof"])
def test_inner_derives_only_the_proved_target_without_docker(
    case: SimpleNamespace, fault: str | None,
) -> None:
    dsn, _, environment = prepare(case)
    os.environ.update(environment | {"S1_TEST_DATABASE_URL": dsn})
    case.verify.side_effect = AssertionError("inner must not verify Docker")
    if fault == "dsn":
        os.environ["S1_TEST_DATABASE_URL"] = LEGACY
    elif fault == "missing_dsn":
        del os.environ["S1_TEST_DATABASE_URL"]
    elif fault in ("PGHOST", "pgport"):
        os.environ[fault] = ""
    elif fault == "proof":
        Path(environment[PROOF]).chmod(0o644)
    if fault:
        with pytest.raises(ValueError):
            offline.owned_database_dsn()
    else:
        assert offline.owned_database_dsn() == dsn


@pytest.mark.parametrize("owned", [False, True])
def test_boundary_checks_all_required_denials(monkeypatch: pytest.MonkeyPatch, owned: bool) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    channel = MagicMock()
    channel.__enter__.return_value = channel
    channel.connect_ex.return_value = errno.EPERM
    monkeypatch.setattr(socket, "socket", lambda: channel)
    offline.boundary(owned)
    targets = [("192.0.2.1", 443), ("127.0.0.1", 55434)]
    assert [call.args[0] for call in channel.connect_ex.call_args_list] == targets + (
        [("127.0.0.1", 55432), ("127.0.0.1", 55433)] if owned else [])
    channel.connect_ex.return_value = errno.ECONNREFUSED
    with pytest.raises(ValueError, match="denial is absent"):
        offline.boundary(owned)


@pytest.mark.parametrize("readback", [False, True])
def test_driver_and_fresh_readback_share_owned_proof(
    case: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, readback: bool,
) -> None:
    dsn, _, environment = prepare(case)
    os.environ.update(environment | {"S1_TEST_DATABASE_URL": dsn})
    case.verify.side_effect = AssertionError("inner must not verify Docker")
    boundary, observed = MagicMock(), SimpleNamespace(options=None, inherited=None)
    monkeypatch.setattr(offline, "boundary", boundary)
    root, bundle = Path(__file__).resolve().parents[1], case.parent / "bundle"
    bundle.write_bytes(b"synthetic bundle")
    arguments = ["driver", "--root", str(root), "--node", str(bundle), "--bundle", str(bundle),
                 "--bundle-sha256", hashlib.sha256(bundle.read_bytes()).hexdigest(),
                 "--evidence", str(case.parent / "evidence")]

    def run(arguments: list[str], **kwargs: Any) -> int:
        config = SimpleNamespace()
        kwargs["plugins"][0].pytest_configure(config)
        observed.options = config.analyst_core_options
        return 0

    def fresh(path: Path) -> int:
        observed.inherited = (path, offline.owned_database_dsn(), os.environ[PROOF])
        return 0

    monkeypatch.setattr(pytest, "main", run)
    monkeypatch.setattr(offline, "readback", fresh)
    monkeypatch.setattr(sys, "argv", arguments + (["--readback", str(bundle)] if readback else []))
    assert offline.main() == 0
    boundary.assert_called_once_with(True)
    if readback:
        assert observed.inherited == (bundle, dsn, environment[PROOF])
    else:
        assert observed.options["owned_dsn"] == dsn
