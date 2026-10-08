"""Candidate safety guards run without importing or downloading candidate code."""

import hashlib
import zipfile
from pathlib import Path

import calendar_candidate_qualification as candidate
import pytest


@pytest.fixture
def artifact(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / ".local" / "owned"
    site = folder / "candidate-site"
    site.mkdir(parents=True)
    wheel = folder / "synthetic.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("synthetic.py", "value = 1\n")
    (site / "synthetic.py").write_text("value = 1\n")
    monkeypatch.setattr(candidate, "ROOT", tmp_path)
    monkeypatch.setattr(
        candidate, "PINS", {wheel.name: hashlib.sha256(wheel.read_bytes()).hexdigest()}
    )
    return folder


def test_exact_artifact_and_source_pass(artifact: Path) -> None:
    assert candidate.validated_site(artifact) == artifact / "candidate-site"


@pytest.mark.parametrize(
    "change,expected",
    [
        ("wheel", "candidate_artifact_hash_mismatch"),
        ("source", "candidate_source_changed_after_acquisition"),
        ("extra", "unexpected_candidate_source"),
        ("bytecode", "unverified_candidate_bytecode"),
        ("symlink", "unsafe_candidate_source"),
    ],
)
def test_changed_or_injected_candidate_rejected(
    artifact: Path, change: str, expected: str
) -> None:
    site = artifact / "candidate-site"
    if change == "wheel":
        with (artifact / "synthetic.whl").open("ab") as stream:
            stream.write(b"tampered")
    elif change == "source":
        (site / "synthetic.py").write_text("value = 2\n")
    elif change == "extra":
        (site / "shadow.py").write_text("raise AssertionError('never import')\n")
    elif change == "bytecode":
        (site / "synthetic.pyc").write_bytes(b"unverified")
    else:
        (site / "shadow.py").symlink_to(site / "synthetic.py")
    with pytest.raises(ValueError, match=expected):
        candidate.validated_site(artifact)


def test_candidate_directory_outside_owned_root_rejected(
    artifact: Path, tmp_path: Path
) -> None:
    with pytest.raises(ValueError, match="owned_ignored_candidate_directory_required"):
        candidate.validated_site(tmp_path)


@pytest.mark.parametrize("name", ["../escape.py", "startup.pth"])
def test_archive_traversal_or_startup_injection_rejected(
    artifact: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    wheel = artifact / "synthetic.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(name, "never executed\n")
    monkeypatch.setattr(
        candidate, "PINS", {wheel.name: hashlib.sha256(wheel.read_bytes()).hexdigest()}
    )
    with pytest.raises(ValueError, match="unsafe_candidate_source"):
        candidate.validated_site(artifact)
