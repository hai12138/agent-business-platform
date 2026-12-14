"""Runs the PowerShell logic tests of tools/release/build.ps1 when pwsh is installed (skipped otherwise)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PWSH = shutil.which("pwsh") or next(
    (str(path) for path in [ROOT / ".local/tools/pwsh/pwsh"] if path.exists()), None
)


@pytest.mark.skipif(PWSH is None, reason="pwsh is not installed")
@pytest.mark.parametrize("script", ["test_build_ps1.ps1", "test_local_ps1.ps1"])
def test_powershell_logic(script: str) -> None:
    result = subprocess.run(
        [
            str(PWSH),
            "-NoProfile",
            "-File",
            str(ROOT / "tools/release" / script),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "all passed" in result.stdout
