"""Prepare an isolated Chrome invocation; opening it is an explicit Human operation."""

import json
import os
import subprocess
from pathlib import Path

from .launch import ROOT, SafeParser

CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
MARKER = {"project": "local_acceptance_manual", "purpose": "dedicated browser profile"}


def invocation(root: Path = ROOT) -> tuple[list[str], Path]:
    profile = root / ".local/chrome-local-acceptance-manual"
    if profile.is_symlink() or profile.resolve() != profile:
        raise ValueError("canonical_browser_profile_required")
    return [
        str(CHROME),
        "--user-data-dir=" + str(profile),
        "--disable-sync",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
        "chrome://certificate-manager",
    ], profile


def prepare(profile: Path) -> None:
    if profile.is_symlink() or profile.resolve() != profile:
        raise ValueError("canonical_browser_profile_required")
    # Chrome can hand the request to an existing process with an unsafe environment.
    # Stale locks are also refused; only the Human may resolve them.
    if any(
        (profile / name).exists() or (profile / name).is_symlink()
        for name in ("SingletonLock", "SingletonSocket", "SingletonCookie")
    ):
        raise ValueError("dedicated_browser_profile_occupied")
    marker = profile / ".local-acceptance-owner.json"
    if profile.exists():
        if (
            not profile.is_dir()
            or profile.stat().st_uid != os.getuid()
            or profile.stat().st_mode & 0o077
            or marker.is_symlink()
            or not marker.is_file()
            or json.loads(marker.read_text()) != MARKER
        ):
            raise ValueError("dedicated_owned_browser_profile_required")
        return
    profile.mkdir(mode=0o700)
    if profile.resolve() != profile:
        raise ValueError("canonical_browser_profile_required")
    with open(
        marker, "x", opener=lambda path, flags: os.open(path, flags, 0o600)
    ) as stream:
        json.dump(MARKER, stream)


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--open-by-human", action="store_true")
        args = parser.parse_args(argv)
        arguments, profile = invocation()
        if not args.open_by_human:
            print("chrome_profile_plan_only; no browser opened or trust changed")
            return 0
        if not CHROME.is_file():
            raise ValueError("installed_chrome_required")
        prepare(profile)
        environment = {
            name: os.environ[name]
            for name in (
                "HOME",
                "USER",
                "LOGNAME",
                "PATH",
                "LANG",
                "LC_CTYPE",
                "TMPDIR",
            )
            if name in os.environ
        }
        # No SSLKEYLOGFILE, loader/debug flags, proxy or existing Chrome profile inherited.
        subprocess.Popen(
            arguments,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        print(
            "dedicated_chrome_started; import public CA manually; do not use macOS Keychain links"
        )
        return 0
    except Exception:  # noqa: BLE001 -- bounded local errors only
        print("dedicated_chrome_not_started")
        return 2
