"""Human-only terminal entry for the newly approved temporary bootstrap account."""

from __future__ import annotations

import getpass
import json
import os
import sys
import warnings
from pathlib import Path
from typing import Any

from .launch import ROOT, SafeParser, approval_for_action, parse_local_launch_profile


def password_path(profile: dict[str, Any]) -> Path:
    return (
        ROOT
        / ".local/local-acceptance-input"
        / str(profile["resources"]["project"])
        / "bootstrap-password"
    )


def validate_password(value: str) -> None:
    if (
        not 12 <= len(value) <= 200
        or any(char in value for char in "\r\n'$")
        or any(ord(char) < 32 or ord(char) == 127 for char in value)
    ):
        raise ValueError("bounded_bootstrap_password_required")


def bootstrap_password(profile: dict[str, Any]) -> str:
    path = password_path(profile)
    if (
        path.is_symlink()
        or path.resolve() != path
        or not path.is_file()
        or path.stat().st_uid != os.getuid()
        or path.stat().st_mode & 0o077
        or path.stat().st_size > 800
    ):
        raise ValueError("human_bootstrap_password_required")
    value = path.read_text()
    validate_password(value)
    return value


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--operator-record", type=Path, required=True)
        args = parser.parse_args(argv)
        profile = parse_local_launch_profile(args.profile.read_text())
        approval_for_action(
            json.loads(args.operator_record.read_text()),
            profile["resources"]["project"],
            "start_isolated_local_services",
        )
        path = password_path(profile)
        if (
            not sys.stdin.isatty()
            or path.exists()
            or path.is_symlink()
            or path.resolve() != path
        ):
            raise ValueError("fresh_human_terminal_entry_required")
        with warnings.catch_warnings():
            # getpass otherwise falls back to echoed input after this warning.
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass(
                "Set local-bootstrap password (12–200 characters): "
            )
            validate_password(value)
            if value != getpass.getpass("Confirm local-bootstrap password: "):
                raise ValueError("password_confirmation_mismatch")
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=False)
        if path.resolve() != path or path.parent.stat().st_mode & 0o077:
            raise ValueError("private_canonical_input_directory_required")
        with open(
            path,
            "x",
            encoding="utf-8",
            opener=lambda name, flags: os.open(name, flags, 0o600),
        ) as stream:
            stream.write(value)
        print("local_bootstrap_input_saved")
        return 0
    except Exception:  # noqa: BLE001 -- never expose entered material or local paths
        print("local_bootstrap_input_not_saved")
        return 2
