"""Runs the PowerShell logic tests of infra/deploy/abp.ps1 when pwsh is installed (skipped otherwise)."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PWSH = shutil.which("pwsh") or next(
    (str(path) for path in [ROOT / ".local/tools/pwsh/pwsh"] if path.exists()), None
)


@pytest.mark.skipif(PWSH is None, reason="pwsh is not installed")
def test_abp_ps1_logic() -> None:
    result = subprocess.run(
        [str(PWSH), "-NoProfile", "-File", str(ROOT / "tools/deploy/test_abp_ps1.ps1")],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "all passed" in result.stdout


def test_abp_ps1_is_shipped_byte_exact() -> None:
    data = (ROOT / "infra/deploy/abp.ps1").read_bytes()
    assert data.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
