"""Only fake Chrome process creation; no browser, trust or Human data is used."""

import json
import os
from pathlib import Path

import pytest

from tools.local_acceptance import chrome


def test_default_plan_does_not_create_profile_or_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chrome, "invocation", lambda: (["fake"], tmp_path / "profile"))
    monkeypatch.setattr(
        chrome.subprocess, "Popen", lambda *a, **k: pytest.fail("process started")
    )
    assert chrome.main([]) == 0
    assert not (tmp_path / "profile").exists()


def test_explicit_entry_uses_fixed_private_profile_and_closed_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    (root / ".local").mkdir()
    arguments, profile = chrome.invocation(root)
    executable = root / "synthetic-chrome"
    executable.touch()
    monkeypatch.setattr(chrome, "CHROME", executable)
    monkeypatch.setattr(chrome, "invocation", lambda: (arguments, profile))
    monkeypatch.setenv("SSLKEYLOGFILE", "/synthetic/keylog")
    monkeypatch.setenv("DYLD_INSERT_LIBRARIES", "/synthetic/loader")
    monkeypatch.setenv("HTTP_PROXY", "http://synthetic.invalid")
    calls: list[tuple[object, dict[str, object]]] = []
    monkeypatch.setattr(
        chrome.subprocess, "Popen", lambda args, **kwargs: calls.append((args, kwargs))
    )
    assert chrome.main(["--open-by-human"]) == 0
    assert profile.stat().st_mode & 0o077 == 0
    assert (
        json.loads((profile / ".local-acceptance-owner.json").read_text())
        == chrome.MARKER
    )
    assert (profile / ".local-acceptance-owner.json").stat().st_mode & 0o077 == 0
    args, kwargs = calls[0]
    assert args == arguments and "--disable-sync" in arguments
    assert kwargs["env"] == {
        name: os.environ[name]
        for name in ("HOME", "USER", "LOGNAME", "PATH", "LANG", "LC_CTYPE", "TMPDIR")
        if name in os.environ
    }
    assert arguments[-1] == "chrome://certificate-manager"


@pytest.mark.parametrize(
    "fault",
    [
        "unmarked",
        "public",
        "wrong_marker",
        "ancestor_symlink",
        "profile_symlink",
        "SingletonLock",
        "SingletonSocket",
        "SingletonCookie",
    ],
)
def test_unsafe_or_occupied_profile_is_refused(tmp_path: Path, fault: str) -> None:
    root = tmp_path.resolve()
    (root / ".local").mkdir()
    _, profile = chrome.invocation(root)
    chrome.prepare(profile)
    if fault == "unmarked":
        (profile / ".local-acceptance-owner.json").rename(profile / "synthetic-backup")
    elif fault == "public":
        profile.chmod(0o755)
    elif fault == "wrong_marker":
        (profile / ".local-acceptance-owner.json").write_text("{}")
    elif fault in ("ancestor_symlink", "profile_symlink"):
        target = profile if fault == "profile_symlink" else profile.parent
        moved = root / "moved"
        target.rename(moved)
        target.symlink_to(moved)
    else:
        # A dangling Chrome lock symlink must also count as occupied.
        (profile / fault).symlink_to(root / "nonexistent-process")
    with pytest.raises(ValueError):
        chrome.prepare(profile)
