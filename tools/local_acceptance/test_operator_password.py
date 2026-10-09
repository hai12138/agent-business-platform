"""Synthetic input files only; no Human password or service is used."""

import json
import warnings
from pathlib import Path

import pytest

from tools.local_acceptance import operator_password
from tools.local_acceptance.test_initialization import approval
from tools.local_acceptance.test_security import profile


@pytest.mark.parametrize("fault", [None, "missing", "symlink", "public", "newline"])
def test_only_explicit_private_new_bootstrap_input_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str | None
) -> None:
    monkeypatch.setattr(operator_password, "ROOT", tmp_path.resolve())
    path = operator_password.password_path(profile())
    path.parent.mkdir(parents=True)
    if fault != "missing":
        path.write_text(
            "synthetic-only-password" + ("\n" if fault == "newline" else "")
        )
        path.chmod(0o600)
    if fault == "symlink":
        other = path.with_name("synthetic-target")
        path.rename(other)
        path.symlink_to(other)
    elif fault == "public":
        path.chmod(0o644)
    if fault is None:
        assert (
            operator_password.bootstrap_password(profile()) == "synthetic-only-password"
        )
    else:
        with pytest.raises(ValueError):
            operator_password.bootstrap_password(profile())


def test_terminal_entry_writes_private_file_without_echo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(operator_password, "ROOT", tmp_path.resolve())
    monkeypatch.setattr(operator_password.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        operator_password.getpass, "getpass", lambda *a: "synthetic-password-only"
    )
    configuration, record = tmp_path / "profile", tmp_path / "approval"
    configuration.write_text(json.dumps(profile()))
    record.write_text(json.dumps(approval("start_isolated_local_services")))
    assert (
        operator_password.main(
            ["--profile", str(configuration), "--operator-record", str(record)]
        )
        == 0
    )
    path = operator_password.password_path(profile())
    assert path.stat().st_mode & 0o077 == 0
    assert path.parent.stat().st_mode & 0o077 == 0
    assert operator_password.bootstrap_password(profile()) == "synthetic-password-only"
    assert capsys.readouterr().out == "local_bootstrap_input_saved\n"


@pytest.mark.parametrize("fault", ["echo_fallback", "ancestor_symlink"])
def test_unsafe_terminal_or_ancestor_never_stores_password(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fault: str,
) -> None:
    monkeypatch.setattr(operator_password, "ROOT", tmp_path.resolve())
    monkeypatch.setattr(operator_password.sys.stdin, "isatty", lambda: True)
    path = operator_password.password_path(profile())
    target = tmp_path / "redirected"
    if fault == "ancestor_symlink":
        path.parent.parent.parent.mkdir(parents=True)
        target.mkdir()
        path.parent.parent.symlink_to(target)

    def prompt(*args: object) -> str:
        if fault == "ancestor_symlink":
            pytest.fail("password requested through symlink ancestor")
        warnings.warn(
            "synthetic echo fallback", operator_password.getpass.GetPassWarning
        )
        pytest.fail("continued to echoed input")

    monkeypatch.setattr(operator_password.getpass, "getpass", prompt)
    configuration, record = tmp_path / "profile", tmp_path / "approval"
    configuration.write_text(json.dumps(profile()))
    record.write_text(json.dumps(approval("start_isolated_local_services")))
    assert (
        operator_password.main(
            ["--profile", str(configuration), "--operator-record", str(record)]
        )
        == 2
    )
    assert not path.exists() and (not target.exists() or list(target.iterdir()) == [])
    assert capsys.readouterr().out == "local_bootstrap_input_not_saved\n"
