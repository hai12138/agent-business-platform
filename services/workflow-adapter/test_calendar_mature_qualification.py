"""Synthetic provenance guards; no native/unpromoted candidate import."""

import hashlib
import zipfile
from pathlib import Path

import calendar_mature_qualification as qualification
import pytest


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path.resolve()
    folder = root / ".local" / "owned"
    site = folder / "candidate-site"
    site.mkdir(parents=True)
    wheel = folder / "synthetic.whl"
    files = {"fixture/__init__.py": b"never_imported = True\n", "fixture/native.so": b"synthetic non-executable bytes"}
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
            path = site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
    monkeypatch.setattr(qualification, "ROOT", root)
    monkeypatch.setattr(qualification, "PINS", {"opening": {wheel.name: hashlib.sha256(wheel.read_bytes()).hexdigest()}})
    return folder


def test_exact_native_and_python_inventory_without_import(source: Path) -> None:
    assert qualification.verified_site(source, "opening") == source / "candidate-site"


@pytest.mark.parametrize("mutation", ["wheel", "python", "binary", "extra", "bytecode", "source_symlink", "wheel_symlink", "site_symlink"])
def test_rejects_changed_or_unverified_specimen(source: Path, mutation: str) -> None:
    site = source / "candidate-site"
    if mutation == "wheel":
        (source / "synthetic.whl").write_bytes(b"changed")
    elif mutation in ("python", "binary"):
        (site / "fixture" / ("__init__.py" if mutation == "python" else "native.so")).write_bytes(b"changed")
    elif mutation in ("extra", "bytecode"):
        (site / ("extra.py" if mutation == "extra" else "cached.pyc")).write_bytes(b"unverified")
    elif mutation == "source_symlink":
        (site / "link.py").symlink_to(site / "fixture/__init__.py")
    elif mutation == "wheel_symlink":
        wheel = source / "synthetic.whl"
        wheel.rename(source / "moved.whl")
        wheel.symlink_to(source / "moved.whl")
    elif mutation == "site_symlink":
        site.rename(source / "moved-site")
        site.symlink_to(source / "moved-site", target_is_directory=True)
    with pytest.raises(ValueError):
        qualification.verified_site(source, "opening")


@pytest.mark.parametrize("entry", ["../escape.py", "/escape.py", "startup.pth", "cached.pyc", "fixture/native.so"])
def test_rejects_unsafe_archive_entries_even_with_matching_hash(source: Path, entry: str) -> None:
    wheel = source / "synthetic.whl"
    with zipfile.ZipFile(wheel, "a") as archive:
        if entry == "fixture/native.so":
            item = zipfile.ZipInfo("native-link.so")
            item.external_attr = (0o120777 << 16)
            archive.writestr(item, b"fixture/native.so")
        else:
            archive.writestr(entry, b"untrusted")
    qualification.PINS["opening"][wheel.name] = hashlib.sha256(wheel.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="unsafe_candidate_source"):
        qualification.verified_site(source, "opening")


def test_directory_outside_owned_boundary_rejects_before_artifact_read(source: Path) -> None:
    with pytest.raises(ValueError, match="owned_ignored_directory_required"):
        qualification.verified_site(source.parents[1], "opening")


@pytest.mark.parametrize("minutes", [-1, 0, True, 1.5, 10**100])
def test_uniform_due_entry_rejects_duration_before_dependency_access(minutes: object) -> None:
    row = qualification.fixture("weekday")
    row["minutes"] = minutes
    with pytest.raises(ValueError, match="^unsupported_duration_bound$"):
        qualification.opening_due(None, Path("not-read"), row)


@pytest.mark.parametrize("start", ["1969-12-31T23:59:00+00:00", "2038-01-01T00:00:00+00:00", "2040-01-01T09:00:00+00:00", "2026-10-08T16:00:00"])
def test_uniform_due_entry_rejects_unsupported_date_before_dependency_access(start: str) -> None:
    row = qualification.fixture("weekday")
    row["start"] = start
    with pytest.raises(ValueError, match="^unsupported_date_range$"):
        qualification.opening_due(None, Path("not-read"), row)


@pytest.mark.parametrize("key", ["", "/etc/localtime", "../outside", "Europe/../UTC", "./UTC", "Europe//Paris", "Europe/Paris/", "Europe\\Paris"])
def test_zone_key_rejects_before_read(tmp_path: Path, key: str) -> None:
    with pytest.raises(ValueError, match="^invalid_timezone_key$"):
        qualification.fixed_zone(tmp_path, key)


def test_zone_source_rejects_symlink(tmp_path: Path) -> None:
    root = tmp_path / "pytz/zoneinfo"
    root.mkdir(parents=True)
    (root / "UTC").symlink_to(tmp_path / "outside")
    with pytest.raises(ValueError, match="^invalid_timezone_source$"):
        qualification.fixed_zone(tmp_path, "UTC")


def test_missing_fixed_zone_never_falls_back_to_host(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        qualification.fixed_zone(tmp_path, "UTC")
