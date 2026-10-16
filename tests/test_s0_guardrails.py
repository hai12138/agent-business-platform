from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tools.validate_s0 import FLOWABLE_TABLE_REFERENCE

ROOT = Path(__file__).resolve().parents[1]


def test_s0_validator_passes() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "validate_s0.py")],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "RESULT: PASS_WITH_LIMITATIONS" in result.stdout


@pytest.mark.parametrize(
    ("text", "expected_match"),
    [
        ("SELECT * FROM ACT_RU_TASK", True),
        ("ACT_HI_PROCINST", True),
        ('"ACT_RE_PROCDEF"', True),
        ("public.ACT_GE_BYTEARRAY", True),
        ("(ACT_ID_USER)", True),
        ("DSH_ARTIFACT_MANIFEST", False),
        ("EXACT_SEMVER", False),
        ("CONTACT_EMAIL", False),
        ("IMPACT_LEVEL", False),
    ],
)
def test_flowable_table_reference(text: str, expected_match: bool) -> None:
    assert (FLOWABLE_TABLE_REFERENCE.search(text) is not None) is expected_match
